"""Every message Uncle Gus sends goes through here.

Rules checked before anything leaves:
  1. The recipient must be a guest of an event Gus is looking after. Gus can't message
     anyone else, whatever a message or the model says.
  2. Rate limit per guest, so a loop or a manipulated model can't spam.
  3. Message length cap.
Blocked sends are not sent; they're flagged for the host and shown on the
dashboard.

Saturday this check moves to a separate policy-gate Sprite that holds the
only send access, so even a compromised agent process can't skip it.
"""
import time

from . import config, gateway, store
from .channels import email, telegram

MAX_LENGTH = 2500


def _block(guest_id, reason: str) -> bool:
    store.flag("blocked", f"Blocked a message: {reason}", guest_id)
    return False


GROUP_MAX_PER_HOUR = 12          # per event group
ALL_GROUPS_MAX_PER_HOUR = 60     # across every host's groups


def clean_content(event: dict, text: str, recipient: str = "") -> str:
    """Remove any link or email address the gate would refuse (one the model made up, or another
    guest's address), so the guest still gets the rest of the message. The gate checks again."""
    from . import events as _events
    from .gate_policy import EMAIL_RE, URL_RE, content_problem
    links, contacts = _events.event_links_and_contacts([event])
    guests = [g["email"] for g in store.guests(event["id"]) if g["email"]]
    inbox = (config.inbox_id() or "").lower()
    removed = []

    def check_url(m):
        bad = content_problem(m.group(0), recipient, inbox, guests, links, contacts)
        if bad:
            removed.append(m.group(0)[:60])
            return "(link removed)"
        return m.group(0)

    def check_mail(m):
        bad = content_problem(m.group(0), recipient, inbox, guests, links, contacts)
        if bad:
            removed.append(m.group(0))
            return "(address removed)"
        return m.group(0)
    out = EMAIL_RE.sub(check_mail, URL_RE.sub(check_url, text))
    if removed:
        store.activity("blocked", f"Took {len(removed)} unapproved link(s) or address(es) out of a message before sending")
    return out


def send_to_group(event: dict, text: str, reply_to: int | None = None, pin_it: bool = False) -> bool:
    """Post in the event's connected Telegram group, with its own rate limit."""
    import json
    raw = store.get_kv(f"group:{event['id']}")
    if not raw:
        return _block(None, "no Telegram group connected")
    info = json.loads(raw)
    if store.recent_group_outbound(3600, event["id"]) >= GROUP_MAX_PER_HOUR:
        return _block(None, f"more than {GROUP_MAX_PER_HOUR} group messages in an hour")
    if store.recent_group_outbound(3600) >= ALL_GROUPS_MAX_PER_HOUR:
        return _block(None, "Uncle Gus has sent too many group messages this hour")
    text = clean_content(event, text.strip())
    if not text or len(text) > MAX_LENGTH:
        return _block(None, "group message empty or too long")
    try:
        sent = telegram.send(info["chat_id"], text, reply_to=reply_to)
    except gateway.PolicyBlocked as exc:
        return _block(None, f"the policy gate refused a group message ({exc})")
    if pin_it and sent.get("message_id"):
        try:
            telegram.pin(info["chat_id"], sent["message_id"])
        except Exception as exc:
            store.activity("info", f"Couldn't pin the update: {exc}")
    store.log_message(None, f"group:{event['id']}", "out", text)
    return True


def _remember_thread(sent, event: dict) -> None:
    """Note which event an email thread belongs to, so replies find their event
    even when a guest is invited to several."""
    tid = (sent or {}).get("thread_id") if isinstance(sent, dict) else None
    if tid:
        store.set_kv(f"thread:{tid}", str(event["id"]))


def send_to_guest(guest_id: int, text: str, *, subject: str = "A note from Uncle Gus",
                  reply_ref: str | None = None, channel: str | None = None,
                  kind: str = "message") -> bool:
    guest = store.guest_by_id(guest_id)
    event = store.event_by_id(guest["event_id"]) if guest else None

    # Rule 1: only real guests of an event Gus is looking after.
    if not event or event.get("status") != "live":
        return _block(guest_id, "recipient is not on the guest list of a live event")

    # Rule 1b: no links or addresses that aren't from the event (the gate enforces this too).
    text = clean_content(event, text, guest.get("email") or "")

    # Rule 2: rate limit.
    limit = config.max_messages_per_guest_per_hour()
    if store.recent_outbound_count(guest_id, 3600) >= limit:
        return _block(guest_id, f"more than {limit} messages to {guest['name']} in an hour")

    # Rule 3: length.
    text = text.strip()
    if not text:
        return _block(guest_id, "empty message")
    if len(text) > MAX_LENGTH:
        return _block(guest_id, f"message to {guest['name']} too long ({len(text)} chars)")

    channel = channel or guest["preferred_channel"]
    if channel == "telegram" and not guest["telegram_chat_id"]:
        channel = "email"
    if channel == "email" and not guest["email"]:
        return _block(guest_id, f"no way to reach {guest['name']} yet (no email, Telegram not linked)")

    try:
        if channel == "telegram":
            telegram.send(guest["telegram_chat_id"], text)
        elif reply_ref:
            sent = email.reply(reply_ref, text, theme=event.get("type"))
            _remember_thread(sent, event)
        else:
            sent = email.send(guest["email"], subject, text, theme=event.get("type"))
            _remember_thread(sent, event)
    except gateway.PolicyBlocked as exc:
        return _block(guest_id, f"the policy gate refused it ({exc})")

    store.log_message(guest_id, channel, "out", text)
    store.update_guest(guest_id, last_outbound_at=time.time())
    store.activity(kind, f"Sent {kind} to {guest['name']} by {channel}")
    return True
