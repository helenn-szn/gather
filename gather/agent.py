"""Uncle Gus's main loop: invite, listen, answer, chase.

One `tick()` checks email, checks Telegram, then sends any follow-ups due.
`scripts/run_agent.py` calls it forever as a Sprite service.
"""
import time

from . import calendar_links, config, groups, llm, memory, outbox, photos, potluck, store, uncle
from .channels import IncomingMessage, email, telegram

_bot_username: str | None = None


def bot_username() -> str | None:
    global _bot_username
    if _bot_username is None:
        _bot_username = config.telegram_bot_username()
        if not _bot_username:
            try:
                _bot_username = telegram.whoami().get("username", "")
            except Exception as exc:  # Telegram is optional
                store.activity("info", f"Couldn't look up the Telegram bot: {exc}")
                _bot_username = ""
    return _bot_username or None


def telegram_link(guest: dict) -> str | None:
    name = bot_username()
    return f"https://t.me/{name}?start={guest['invite_code']}" if name else None


# ---------- invitations ----------
def invite_all(event_id: int | None = None) -> None:
    event = store.event_by_id(event_id) if event_id else store.current_event()
    if not event:
        print("No event yet. Run: python3 -m scripts.setup_event event.json")
        return
    with store.for_event(event["id"]):
        _invite_all(event)


def _invite_all(event: dict) -> None:
    for guest in store.guests(event["id"]):
        if guest["status"] != "new":
            continue
        link = telegram_link(guest)
        if not guest["email"]:
            store.activity("info", f"{guest['name']} has no email. Share their Telegram link: {link}")
            continue
        remembered = memory.recall(event, guest, "dietary needs, what they brought, preferences")
        if remembered:
            store.activity("memory", f"Remembered {guest['name']} from a past event")
        text = llm.write_invitation(uncle.facts_for(event, guest), guest["name"], link, remembered)
        from . import themes
        subject = f"You're invited: {event.get('name', 'a gathering')} {themes.get(event.get('type'))['emoji']}"
        if outbox.send_to_guest(guest["id"], text, subject=subject, kind="invitation"):
            store.update_guest(guest["id"], status="invited", invited_at=time.time())


# ---------- incoming ----------
def _reply(guest: dict, msg: IncomingMessage, event: dict) -> None:
    was = guest["status"]
    text = uncle.handle_guest_message(event, guest, msg)
    if msg.channel == "telegram":
        outbox.send_to_guest(guest["id"], text, channel="telegram", kind="reply")
    else:
        outbox.send_to_guest(guest["id"], text, reply_ref=msg.reply_ref,
                             channel="email", kind="reply")
    now = store.guest_by_id(guest["id"])
    if now.get("bringing") and now["bringing"] != guest.get("bringing"):
        potluck.resolved(event, now)  # took Gus's suggestion? then the host hears it's sorted
        nudge = potluck.check(event, now)  # too many of the same kind of dish?
        if nudge:
            outbox.send_to_guest(guest["id"], nudge, channel=msg.channel,
                                 reply_ref=msg.reply_ref if msg.channel == "email" else None,
                                 kind="potluck")
    if was != "attending" and now["status"] == "attending":
        calendar_links.send_to(event, now, channel=msg.channel)  # "add to calendar" links
        groups.share_link(event, now)  # just confirmed: send their group link


def _event_for_email(msg: IncomingMessage, live: list[dict]):
    """Which live event (and guest) an email belongs to."""
    found = [(ev, g) for ev in live if (g := store.guest_by_email(ev["id"], msg.sender_id))]
    if len(found) <= 1:
        return found[0] if found else (None, None)
    by_thread = store.get_kv(f"thread:{msg.thread_id}") if msg.thread_id else None
    for ev, g in found:
        if by_thread and str(ev["id"]) == by_thread:
            return ev, g
    subject = (msg.subject or "").lower()
    for ev, g in found:
        if ev.get("name") and ev["name"].lower() in subject:
            return ev, g
    return max(found, key=lambda p: p[1]["last_outbound_at"] or 0)


def process_email(live: list[dict]) -> None:
    if isinstance(live, dict):
        live = [live]
    for msg in email.fetch_new(list(store.seen_ids("email"))):
        store.mark_seen("email", msg.reply_ref)
        event, guest = _event_for_email(msg, live)
        if not guest:
            # Not on any guest list: never answer (this also ignores newsletters,
            # welcome emails and anyone trying to talk Gus into things).
            store.activity("ignored", f"Ignored email from {msg.sender_id} (not on the guest list)")
            continue
        with store.for_event(event["id"]):
            _handle_email(event, guest, msg)


def _handle_email(event: dict, guest: dict, msg: IncomingMessage) -> None:
    saved = photos.save_email_photos(event, guest, msg.reply_ref, msg.attachments) if msg.attachments else 0
    if saved and len(msg.text.strip()) < 40:
        # Just photos (maybe "here you go!"): say thanks without bothering the model.
        outbox.send_to_guest(guest["id"], f"Got {saved} photo{'s' if saved > 1 else ''}, thank you! "
                             "They're in the album now. Nobody's blinking in them, as far as I can tell."
                             "\n\nUncle Gus", reply_ref=msg.reply_ref,
                             channel="email", kind="photos")
        store.update_guest(guest["id"], last_inbound_at=time.time())
        return
    _reply(guest, msg, event)


def _event_for_group(chat_id, live: list[dict]):
    for ev in live:
        info = groups.group(ev)
        if info and info["chat_id"] == str(chat_id):
            return ev
    return None


def _event_for_private(chat_id, live: list[dict]):
    found = [(ev, g) for ev in live if (g := store.guest_by_telegram(ev["id"], str(chat_id)))]
    if not found:
        return None, None
    return max(found, key=lambda p: max(p[1]["last_outbound_at"] or 0, p[1]["last_inbound_at"] or 0))


def process_telegram(live: list[dict], wait_seconds: int) -> None:
    if isinstance(live, dict):
        live = [live]
    offset = int(store.get_kv("telegram_offset", "0"))
    updates, offset = telegram.fetch_updates(offset, wait_seconds=wait_seconds)
    store.set_kv("telegram_offset", str(offset))
    for u in updates:
        try:
            _telegram_update(u, live)
        except Exception as exc:  # one bad update must not stop the rest
            store.activity("info", f"Telegram update failed: {exc}")


def _telegram_update(u: dict, live: list[dict]) -> None:
    if "chat_join_request" in u:
        ev = _event_for_group(u["chat_join_request"]["chat"]["id"], live)
        if ev:
            with store.for_event(ev["id"]):
                groups.handle_join_request(ev, u["chat_join_request"])
    elif "my_chat_member" in u:
        m = u["my_chat_member"]
        if m["chat"].get("type") in ("group", "supergroup") and \
                m.get("new_chat_member", {}).get("status") in ("member", "administrator"):
            groups.handle_bot_added(_event_for_group(m["chat"]["id"], live), m["chat"])
    elif "message" in u:
        msg = u["message"]
        in_group = msg["chat"].get("type") in ("group", "supergroup")
        text = msg.get("text", "")
        if in_group and text.startswith("/connect"):
            parts = text.split(maxsplit=1)
            code = parts[1].strip().upper() if len(parts) > 1 else ""
            ev = next((e for e in live if code and str(e.get("host_code", "")).upper() == code), None)
            with store.for_event(ev["id"] if ev else None):
                groups.connect(ev, msg["chat"], code)
            return
        if in_group:
            ev = _event_for_group(msg["chat"]["id"], live)
            if not ev:
                return
            with store.for_event(ev["id"]):
                if msg.get("photo"):
                    _telegram_photo(ev, msg)
                elif text:
                    groups.handle_group_message(ev, msg)
            return
        if msg.get("photo"):
            ev, guest = _event_for_private(msg["chat"]["id"], live)
            if not ev:
                store.activity("ignored", "Ignored a Telegram photo from someone who isn't a linked guest")
                return
            with store.for_event(ev["id"]):
                _telegram_photo(ev, msg)
            return
        if text:
            incoming = telegram.as_incoming(msg)
            ev = None
            if text.startswith("/start"):
                parts = text.split(maxsplit=1)
                g = store.guest_anywhere(parts[1]) if len(parts) > 1 else None
                ev = next((e for e in live if g and e["id"] == g["event_id"]), None)
            if not ev:
                ev, _ = _event_for_private(msg["chat"]["id"], live)
            if not ev:
                _private_telegram(None, incoming)
                return
            with store.for_event(ev["id"]):
                _private_telegram(ev, incoming)


def _telegram_photo(event: dict, msg: dict) -> None:
    in_group = msg["chat"].get("type") in ("group", "supergroup")
    if in_group:
        info = groups.group(event)
        if not info or str(msg["chat"]["id"]) != info["chat_id"]:
            return
        guest = store.guest_by_telegram_user(event["id"], str(msg.get("from", {}).get("id", "")))
        photos.save_telegram_photo(event, guest, msg, in_group=True)
        return
    guest = store.guest_by_telegram(event["id"], str(msg["chat"]["id"]))
    if not guest:
        store.activity("ignored", "Ignored a Telegram photo from someone who isn't a linked guest")
        return
    copied = photos.save_telegram_photo(event, guest, msg, in_group=False)
    outbox.send_to_guest(guest["id"], "Lovely, thank you! " + ("I've added it to the group album, front row." if copied
                         else "It's saved for the album, in a place of honour.") + "\n\nUncle Gus", channel="telegram", kind="photos")


def _private_telegram(event: dict | None, msg: IncomingMessage) -> None:
    guest = store.guest_by_telegram(event["id"], msg.sender_id) if event else None
    if msg.text.startswith("/start"):
        parts = msg.text.split(maxsplit=1)
        code = parts[1] if len(parts) > 1 else ""
        linked = store.guest_by_code(event["id"], code) if code and event else None
        if linked:
            store.update_guest(linked["id"], telegram_chat_id=msg.sender_id,
                               preferred_channel="telegram",
                               status="invited" if linked["status"] == "new" else linked["status"],
                               invited_at=linked["invited_at"] or time.time())
            store.activity("info", f"{linked['name']} connected on Telegram")
            outbox.send_to_guest(
                linked["id"],
                f"Ah, {linked['name']}, my dear! Uncle Gus here, {event.get('host_name')}'s assistant "
                f"for {event.get('name')} on {event.get('date')}, and keeper of the guest list. "
                "Are you coming? Any dietary needs"
                + ("" if event.get("food") in ("out", "catered") else ", and what could you bring")
                + "? Ask me anything about the event too. I know everything. Well, everything about this party.",
                channel="telegram", kind="welcome")
            return
        if not guest:
            telegram.send(msg.sender_id, "Hello! I'm Uncle Gus. I only chat with invited "
                          "guests (house rules, and I wrote them). Please use the invite link your host sent you.")
            store.activity("ignored", f"Telegram user {msg.sender_name} has no valid invite link")
            return
    if not guest:
        store.activity("ignored", f"Ignored Telegram message from {msg.sender_name} (not linked to a guest)")
        return
    _reply(guest, msg, event)


# ---------- follow-ups ----------
def run_followups(event: dict) -> None:
    wait = config.followup_after_minutes() * 60
    now = time.time()
    for guest in store.guests(event["id"]):
        if guest["status"] != "invited" or guest["last_inbound_at"]:
            continue  # only chase people who haven't said anything yet
        if not guest["email"] and not guest["telegram_chat_id"]:
            continue  # unreachable until they use their Telegram link
        last = guest["last_outbound_at"] or guest["invited_at"] or now
        if now - last < wait:
            continue
        if guest["followups_sent"] >= config.max_followups():
            if guest["followups_sent"] == config.max_followups():
                store.flag("no_reply", f"{guest['name']} hasn't replied after "
                           f"{guest['followups_sent']} follow-ups. Over to you.", guest["id"])
                store.update_guest(guest["id"], followups_sent=guest["followups_sent"] + 1)
            continue
        attempt = guest["followups_sent"] + 1
        text = llm.write_followup(uncle.facts_for(event, guest), guest["name"], attempt)
        outbox.send_to_guest(guest["id"], text, subject=f"Re: You're invited: {event.get('name')}",
                             kind="follow-up")
        # Count the attempt even if the outbox blocked it, so we never retry in a loop.
        store.update_guest(guest["id"], followups_sent=attempt, last_outbound_at=time.time())


# ---------- loop ----------
def tick(telegram_wait: int = 0) -> None:
    live = store.live_events()
    if not live:
        return
    steps = [("email", lambda: process_email(live)),
             ("telegram", lambda: process_telegram(live, telegram_wait))]
    for ev in live:
        steps.append((f"follow-ups for {ev.get('name')}", lambda ev=ev: _followups_for(ev)))
    for name, step in steps:
        try:
            step()
        except Exception as exc:  # one failing channel must not stop the others
            store.activity("info", f"{name} check failed: {exc}")


def _followups_for(event: dict) -> None:
    with store.for_event(event["id"]):
        run_followups(event)
