"""Creating and launching events from the host dashboard.

Flow: create (draft) -> add guests -> launch. Launching makes the event live
(Uncle Gus looks after every live event at once), tells the policy gate the
new guest lists, and sends the invitations in the background.

Each event belongs to a host: 0 is the Sprite's owner, others signed up on
the public page and have limits (see VISITOR_LIMITS).

Only the dashboard (each host with their own private key) calls these.
Uncle Gus's AI has no way to call them, so a tricked agent can't add
someone to the guest list.
"""
import datetime as dt
import json
import re
import secrets
import threading
import time

from . import config, store, themes

EMAIL_RE = re.compile(r"^[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+$")
TEXT_LIMITS = {"name": 80, "time": 60, "location": 120, "address": 200, "details": 1500,
               "budget": 30, "host_name": 40}


class FormError(ValueError):
    pass


# Hosts who signed up on the public page get real emails sent for them, so
# keep their use small. The Sprite owner (host 0) has no limits.
def _env_int(name: str, default: int) -> int:
    import os
    try:
        return max(1, int(os.environ.get(name, default)))
    except ValueError:
        return default


# Change these in .env: VISITOR_EVENTS, VISITOR_GUESTS, VISITOR_LAUNCHES_PER_DAY
VISITOR_LIMITS = {"events": _env_int("VISITOR_EVENTS", 10), "guests": _env_int("VISITOR_GUESTS", 30),
                  "launches_per_day": _env_int("VISITOR_LAUNCHES_PER_DAY", 10)}


def visitor_launches_today_limit() -> int:
    """All visitors together, per day (env VISITOR_DAILY_LAUNCHES)."""
    return _env_int("VISITOR_DAILY_LAUNCHES", 100)


def _new_host_code() -> str:
    used = {str(e.get("host_code", "")).upper() for e in store.list_events()}
    while True:
        code = secrets.token_hex(3).upper()
        if code not in used:
            return code


def _clean(form: dict, key: str) -> str:
    return str(form.get(key) or "").strip()[:TEXT_LIMITS.get(key, 200)]


def _nice_date(iso: str, with_year: bool = True) -> str:
    d = dt.date.fromisoformat(iso)
    return d.strftime("%A %-d %B %Y" if with_year else "%A %-d %B")


def event_data(form: dict, old: dict | None = None) -> dict:
    """Turn the New-event form into the event record (raises FormError)."""
    name = _clean(form, "name")
    if not name:
        raise FormError("Give the event a name.")
    etype = form.get("type") if form.get("type") in themes.THEMES else "dinner"
    type_label = str(form.get("type_label") or "").strip()[:40]
    if etype == "other" and not type_label:
        raise FormError("Say what kind of event it is (for example: baby shower).")
    date_iso = str(form.get("date_iso") or "").strip()
    try:
        nice = _nice_date(date_iso)
    except ValueError:
        raise FormError("Pick a date.")
    data = dict(old or {})
    data.update({
        "type": etype, "type_label": type_label if etype == "other" else "", "name": name, "date": nice, "date_iso": date_iso,
        "time": _clean(form, "time"), "location": _clean(form, "location"),
        "host_name": _clean(form, "host_name") or (old or {}).get("host_name") or config.host_name(),
        "budget": _clean(form, "budget"),
        "details": {"good to know": _clean(form, "details")} if _clean(form, "details") else {},
        "confirmed_only": {"address": _clean(form, "address")} if _clean(form, "address") else {},
    })
    rsvp = str(form.get("rsvp_iso") or "").strip()
    if rsvp:
        try:
            data["rsvp_by"], data["rsvp_iso"] = _nice_date(rsvp, with_year=False), rsvp
        except ValueError:
            raise FormError("The RSVP date isn't valid.")
    else:
        data.pop("rsvp_by", None), data.pop("rsvp_iso", None)
    tz = str(form.get("timezone") or "").strip()[:40]
    if re.fullmatch(r"[A-Za-z]+(?:/[A-Za-z0-9_+\-]+){1,2}", tz):
        data["timezone"] = tz
    food = str(form.get("food") or "").strip()
    data["food"] = food if food in ("home", "out", "catered") else data.get("food", "home")
    data.setdefault("status", "draft")
    if not data.get("host_code"):
        data["host_code"] = _new_host_code()
    return data


def create(form: dict, owner: int = 0, default_host_name: str | None = None) -> int:
    if owner and len(store.list_events(owner)) >= VISITOR_LIMITS["events"]:
        raise FormError(f"You can have up to {VISITOR_LIMITS['events']} events on this demo.")
    if default_host_name and not str(form.get("host_name") or "").strip():
        form = {**form, "host_name": default_host_name}
    data = event_data(form)
    data["owner"] = owner
    event_id = store.create_event(data)
    with store.for_event(event_id):
        store.activity("info", f"Draft event created: {form.get('name')}")
    return event_id


def update(event_id: int, form: dict) -> None:
    old = store.event_by_id(event_id)
    if not old:
        raise FormError("No such event.")
    new = event_data(form, {k: v for k, v in old.items() if k not in ("id", "created_at")})
    store.update_event(event_id, **new)


def add_guests(event_id: int, rows: list[dict]) -> list[str]:
    """Add guests; each row is {name, email?}. Returns problems, if any."""
    current = store.guests(event_id)
    problems, have = [], {g["email"] for g in current if g["email"]}
    event = store.event_by_id(event_id) or {}
    room = VISITOR_LIMITS["guests"] - len(current) if store.owner_of(event) else 200
    for row in rows[:200]:
        if room <= 0:
            problems.append(f"This demo allows up to {VISITOR_LIMITS['guests']} guests per event.")
            break
        name = str(row.get("name") or "").strip()[:60]
        email = str(row.get("email") or "").strip().lower()[:120]
        if not name:
            problems.append("A guest needs a name.")
            continue
        if email and not EMAIL_RE.match(email):
            problems.append(f"{name}: '{email}' doesn't look like an email.")
            continue
        if email and email in have:
            problems.append(f"{email} is already on the list.")
            continue
        store.add_guest(event_id, name, email or None)
        have.add(email)
        room -= 1
    return problems


def iso_of(event: dict) -> str:
    """The event date as YYYY-MM-DD, also for events made from event.json."""
    if event.get("date_iso"):
        return event["date_iso"]
    for fmt in ("%A %d %B %Y", "%d %B %Y", "%A, %d %B %Y", "%B %d, %Y"):
        try:
            return dt.datetime.strptime(str(event.get("date", "")).strip(), fmt).date().isoformat()
        except ValueError:
            pass
    return ""


def status_of(event: dict, guests: list[dict]) -> str:
    """draft / live / done, for the events list."""
    if event.get("status") in ("done", "paused"):
        return event["status"]
    try:
        if dt.date.fromisoformat(iso_of(event)) < dt.date.today():
            return "done"
    except ValueError:
        pass
    if event.get("status") == "live" or any(g["status"] != "new" for g in guests):
        return "live"
    return "draft"


def event_links_and_contacts(evs: list[dict]) -> tuple[list[str], list[str]]:
    """Links and email addresses the host wrote into these events (details, location...):
    the only ones, besides Gather's own, that Uncle Gus may put in a message."""
    from .gate_policy import EMAIL_RE, URL_RE
    keep = {k: v for e in evs for k, v in e.items() if k not in ("host_code", "owner")}
    blob = json.dumps(keep, ensure_ascii=False)
    links = sorted({u.rstrip(".,;:!?") for u in URL_RE.findall(blob) if u.lower().startswith("http")})
    guests = {g["email"] for e in evs for g in store.guests(e["id"]) if g["email"]}
    contacts = sorted({m.lower() for m in EMAIL_RE.findall(blob)} - guests)
    return links, contacts


def gate_policy_body(extra: dict | None = None) -> dict:
    """Everything the gate needs: every live event's guest emails (with the
    event's theme for the email header) and every live event's group code."""
    evs = {e["id"]: e for e in store.live_events()}
    if extra:
        evs[extra["id"]] = extra
    themes_by_email, codes = {}, []
    for ev in evs.values():
        if ev.get("host_code"):
            codes.append(str(ev["host_code"]).upper())
        for g in store.guests(ev["id"]):
            if g["email"]:
                themes_by_email.setdefault(g["email"], ev.get("type") or "dinner")
    links, contacts = event_links_and_contacts(list(evs.values()))
    newest = max(evs.values(), key=lambda e: e.get("launched_at") or 0) if evs else {}
    return {"emails": sorted(themes_by_email), "themes": themes_by_email,
            "host_codes": sorted(set(codes)), "links": links, "contacts": contacts,
            # older gates only read these two:
            "host_code": newest.get("host_code", ""), "theme": newest.get("type") or "dinner",
            "event": f"{len(evs)} live event(s)", "nonce": secrets.token_hex(8)}


def sync_gate(event: dict | None = None) -> str | None:
    """Tell the policy gate who may get email now. Returns an error, or None."""
    if not config.gate_url():
        return None
    import requests
    from . import gate_sign
    payload = gate_policy_body(event)
    body = json.dumps(payload).encode()
    try:
        r = requests.post(config.gate_url() + "/policy", data=body, timeout=15,
                          headers=gate_sign.sign(config.gate_secret(), body))
        if not r.ok:
            return f"gate answered {r.status_code}: {r.text[:200]}"
    except Exception as exc:
        return f"gate unreachable: {exc}"
    with store.for_event(event["id"] if event else None):
        n = len(store.guests(event["id"])) if event else 0
        store.activity("gate", f"Policy gate updated: {n} guest(s) of {event.get('name')} can get email"
                       if event else f"Policy gate updated: {len(payload['emails'])} guest email(s)")
    return None


def _visitor_launch_check(event: dict) -> str | None:
    owner = store.owner_of(event)
    if not owner:
        return None
    day = time.time() - 86400
    mine = [e for e in store.list_events(owner) if (e.get("launched_at") or 0) > day]
    if len(mine) >= VISITOR_LIMITS["launches_per_day"]:
        return f"You can launch {VISITOR_LIMITS['launches_per_day']} events a day on this demo."
    everyone = [e for e in store.list_events() if store.owner_of(e) and (e.get("launched_at") or 0) > day]
    if len(everyone) >= visitor_launches_today_limit():
        return "Uncle Gus has hosted a lot of demo events today. Please try again tomorrow."
    return None


def launch(event_id: int) -> str | None:
    """Make this event live, update the gate, send invitations. Returns an error or None."""
    event = store.event_by_id(event_id)
    if not event:
        return "No such event."
    if not store.guests(event_id):
        return "Add at least one guest first."
    if event.get("status") != "live":
        err = _visitor_launch_check(event)
        if err:
            return err
    err = sync_gate(event)
    if err:
        return f"Couldn't update the policy gate ({err}). Nothing was sent."
    store.update_event(event_id, status="live", launched_at=time.time())
    store.set_active_event(event_id)
    with store.for_event(event_id):
        store.activity("info", f"Launched {event.get('name')}: Uncle Gus is sending the invitations")

    def send():
        from . import agent
        try:
            agent.invite_all(event_id)
        except Exception as exc:
            with store.for_event(event_id):
                store.activity("info", f"Sending invitations failed: {exc}")
    threading.Thread(target=send, daemon=True).start()
    return None


def switch(event_id: int) -> str | None:
    """Resume a paused event (Gus looks after every live event at once)."""
    event = store.event_by_id(event_id)
    if not event:
        return "No such event."
    if status_of(event, store.guests(event_id)) == "draft":
        return "Launch this event first."
    store.update_event(event_id, status="live")
    err = sync_gate(store.event_by_id(event_id))
    if err:
        store.update_event(event_id, status=event.get("status"))
        return f"Couldn't update the policy gate ({err})."
    store.set_active_event(event_id)
    with store.for_event(event_id):
        store.activity("info", f"Uncle Gus is looking after {event.get('name')} again")
    return None


def pause(event_id: int) -> str | None:
    """Stop Gus working on an event (used by scripts/visitors.py to stop abuse)."""
    event = store.event_by_id(event_id)
    if not event:
        return "No such event."
    store.update_event(event_id, status="paused")
    return sync_gate()
