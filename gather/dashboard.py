"""Live host dashboard, served from the Sprite on port 8080.

Open it at https://<your-sprite-url>/?key=<DASHBOARD_KEY>
Every request needs a key, because the page shows guest names and emails.
DASHBOARD_KEY is the Sprite owner's. With PUBLIC_SIGNUP=1, anyone opening
the URL can start their own space: they get their own private key and only
ever see their own events, guests, activity and memories.
Guest-written text is inserted with textContent in the browser, never as HTML.

The host can also create events, add guests and launch from here
(see gather/events.py). Uncle Gus's AI can't reach these endpoints.
"""
import hmac
import json
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import agent, budget, calendar_links, config, events, groups, photos, potluck, santa, store, themes

PAGE_FILE = Path(__file__).parent / "dashboard.html"
WELCOME_FILE = Path(__file__).parent / "welcome.html"
ASSETS = Path(__file__).parent.parent / "assets"
_gate_cache = {"at": 0.0, "data": None}
_ai_uses: dict[int, list[float]] = {}
VISITOR_AI_PER_HOUR = events._env_int("VISITOR_AI_PER_HOUR", 20)  # food plans for signed-up hosts


def _ai_allowed(host: dict) -> bool:
    if host["owner"]:
        return True
    now = time.time()
    uses = [t for t in _ai_uses.get(host["id"], []) if now - t < 3600]
    if len(uses) >= VISITOR_AI_PER_HOUR:
        _ai_uses[host["id"]] = uses
        return False
    _ai_uses[host["id"]] = uses + [now]
    return True


def _fetch_gate_stats() -> None:
    try:
        import requests
        from . import gate_sign
        body = json.dumps({"nonce": secrets.token_hex(8)}).encode()
        r = requests.post(config.gate_url() + "/stats", data=body, timeout=5,
                          headers=gate_sign.sign(config.gate_secret(), body))
        _gate_cache["data"] = r.json() if r.ok else {"error": f"gate answered {r.status_code}"}
    except Exception as exc:
        _gate_cache["data"] = {"error": f"gate unreachable: {exc.__class__.__name__}"}
    finally:
        _gate_cache["busy"] = False


def gate_stats() -> dict | None:
    """Allowed/blocked counts from the policy gate. Refreshed in the background every
    10 seconds, so the dashboard never waits on the gate Sprite."""
    if not config.gate_url():
        return None
    if time.time() - _gate_cache["at"] > 10 and not _gate_cache.get("busy"):
        _gate_cache["at"], _gate_cache["busy"] = time.time(), True
        if _gate_cache["data"] is None:
            _fetch_gate_stats()  # first time: wait once so the page has numbers
        else:
            threading.Thread(target=_fetch_gate_stats, daemon=True).start()
    return _gate_cache["data"]


def _summary(ev: dict, active_id: int | None) -> dict:
    """active: Uncle Gus is looking after it (any number of events can be)."""
    gs = store.guests(ev["id"])
    return {"id": ev["id"], "name": ev.get("name"), "type": ev.get("type") or "dinner",
            "type_label": themes.label_for(ev),
            "date": ev.get("date"), "date_iso": events.iso_of(ev), "time": ev.get("time"),
            "location": ev.get("location"), "status": events.status_of(ev, gs),
            "active": ev.get("status") == "live", "invited": len(gs),
            "coming": sum(1 for g in gs if g["status"] == "attending"),
            "headcount": sum(g["party_size"] for g in gs if g["status"] == "attending")}


def _upcoming(event: dict, guests: list[dict]) -> list[dict]:
    out = []
    quiet = [g for g in guests if g["status"] == "invited" and not g["last_inbound_at"]
             and g["followups_sent"] < config.max_followups()]
    if quiet:
        wait = config.followup_after_minutes() * 60
        due = min((g["last_outbound_at"] or g["invited_at"] or time.time()) + wait for g in quiet)
        out.append({"at": max(due, time.time()), "text": f"Gus nudges {len(quiet)} quiet guest(s)",
                    "sub": "Automatic, by email or Telegram"})
    for key, text, sub in (("rsvp_iso", "RSVPs close", "Gus sends you the final list"),
                           ("date_iso", event.get("name") or "The event", event.get("time") or "")):
        if key == "date_iso" and not event.get(key) and events.iso_of(event):
            event = {**event, "date_iso": events.iso_of(event)}
        if event.get(key):
            try:
                out.append({"at": time.mktime(time.strptime(event[key], "%Y-%m-%d")), "text": text, "sub": sub})
            except ValueError:
                pass
    return sorted(out, key=lambda x: x["at"])


OWNER = {"id": 0, "name": None, "owner": True}


def _owner_host() -> dict:
    return {**OWNER, "name": config.host_name()}


def state(event_id: int | None = None, host: dict | None = None) -> dict:
    host = host or _owner_host()
    mine = store.list_events(host["id"])
    live = [e for e in mine if e.get("status") == "live"]
    active = max(live, key=lambda e: e.get("launched_at") or 0) if live else None
    active_id = active["id"] if active else None
    all_events = [_summary(e, active_id) for e in mine]
    ids = [e["id"] for e in mine]
    event = next((e for e in mine if e["id"] == event_id), None) if event_id else None
    event = event or active or (mine[0] if mine else None)
    gate = gate_stats()
    if gate and not host["owner"]:
        gate = {k: v for k, v in gate.items() if k in ("allowed", "blocked", "error")}  # no other hosts' details
    base = {"events": all_events, "active_id": active_id, "bot": agent.bot_username(),
            "gate": gate, "flags": store.open_flags(ids, host["owner"]),
            "activity": store.recent_activity(60, ids, host["owner"]),
            "themes": {k: {"label": t["label"], "colors": t["colors"], "accessory": t["accessory"],
                           "emoji": t["emoji"]} for k, t in themes.THEMES.items()},
            "host_name": host["name"], "now": time.time(),
            "viewer": {"visitor": not host["owner"], "limits": events.VISITOR_LIMITS}}
    if not event:
        return base | {"event": None}
    guests = store.guests(event["id"])
    counts = {s: 0 for s in ("new", "invited", "attending", "maybe", "declined")}
    dietary: dict[str, int] = {}
    food: dict[str, list] = {}
    for g in guests:
        counts[g["status"]] = counts.get(g["status"], 0) + 1
        if g["status"] == "attending":
            for d in g["dietary"]:
                dietary[d] = dietary.get(d, 0) + 1
        if g["bringing"]:
            food.setdefault(g.get("bring_category") or "other", []).append(
                {"who": g["name"], "item": g["bringing"]})
    grp = groups.group(event)
    return base | {
        "event": {k: event.get(k) for k in ("id", "name", "host_name", "date", "date_iso", "time",
                                             "location", "budget", "rsvp_by", "rsvp_iso", "type", "type_label")}
                 | {"food": event.get("food", "home")}
                 | {"details": (event.get("details") or {}).get("good to know", ""),
                    "address": (event.get("confirmed_only") or {}).get("address", ""),
                    "status": events.status_of(event, guests), "active": event.get("status") == "live",
                    "date_iso": events.iso_of(event)},
        "theme": themes.get(event.get("type")) | {"key": themes.get(event.get("type"))["key"],
                                                   "label": themes.label_for(event)},
        "host_code": event.get("host_code"),
        "group": grp and {"title": grp["title"], "approved": grp["approved"],
                          "declined": grp["declined"],
                          "joined": sum(1 for g in guests if g["group_joined"])},
        "counts": counts,
        "headcount": sum(g["party_size"] for g in guests if g["status"] == "attending"),
        "dietary": dietary,
        "food": food, "food_limits": potluck.LIMITS, "potluck_sorted": int(store.get_kv(f"potluck_sorted:{event['id']}", "0") or 0),
        "upcoming": _upcoming(event, guests),
        "santa": santa.summary(event),
        "serve_default": _serve_default(event),
        "budget": budget.summary(event, sum(g["party_size"] for g in guests if g["status"] == "attending")),
        "expected": _expected(guests),
        "food_plan": budget.plan_summary(event, _expected(guests), dietary),
        "photos": photos.summary(event),
        "calendar": calendar_links.links(event),
        "guests": [{
            "id": g["id"], "name": g["name"], "email": g["email"], "status": g["status"],
            "channel": "telegram" if g["telegram_chat_id"] else ("email" if g["email"] else "none"),
            "party_size": g["party_size"], "dietary": g["dietary"], "likes": g.get("likes") or [], "bringing": g["bringing"],
            "followups": min(g["followups_sent"], config.max_followups()),
            "telegram_link": agent.telegram_link(g), "last_heard": g["last_inbound_at"],
            "in_group": bool(g["group_joined"]),
        } for g in guests],
    }


def _expected(guests: list[dict]) -> int:
    """People to plan for: confirmed (with plus-ones), plus anyone not yet answered, plus the host."""
    return (sum(g["party_size"] for g in guests if g["status"] == "attending")
            + sum(1 for g in guests if g["status"] in ("new", "invited", "maybe")) + 1)


def _serve_default(event: dict) -> str:
    se = calendar_links.start_end(event)
    if se and se[1]:
        start = se[0]
        return f"{(start.hour + 1) % 24:02d}:{start.minute:02d}"
    return "19:00"


def _photo_zip(event: dict) -> bytes:
    import io
    import zipfile
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:
        for p in photos.summary(event)["email"]:
            path = photos.file_path(event["id"], p["file"])
            if path:
                z.write(path, f"{p['guest']}-{p['file']}")
    return buf.getvalue()


def remembered(event_id: int) -> list[dict]:
    """What Gus remembers about this event's guests from earlier events (for the review step)."""
    from . import memory
    event = store.event_by_id(event_id)
    out = []
    for g in store.guests(event_id)[:20]:
        notes = memory.recall(event, g, "dietary needs, what they brought, preferences", k=2)
        if notes:
            out.append({"name": g["name"], "notes": notes})
    return out


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # keep the service log quiet
        pass

    def _host(self) -> dict | None:
        """Who is asking: the Sprite owner (DASHBOARD_KEY), a signed-up host, or nobody."""
        qs = parse_qs(urlparse(self.path).query)
        given = (qs.get("key") or [""])[0] or self.headers.get("X-Dashboard-Key", "")
        if given and hmac.compare_digest(given.encode(), config.dashboard_key().encode()):
            return _owner_host()
        h = store.host_by_token(given) if config.public_signup() else None
        return {"id": h["id"], "name": h["name"], "owner": False} if h else None

    def _authorized(self) -> bool:
        self.host = self._host()
        return self.host is not None

    def _own(self, event_id: int) -> dict | None:
        ev = store.event_by_id(event_id)
        return ev if ev and store.owner_of(ev) == self.host["id"] else None

    def _ip(self) -> str:
        fwd = self.headers.get("Fly-Client-IP") or (self.headers.get("X-Forwarded-For") or "").split(",")[0]
        return (fwd or self.client_address[0]).strip()[:64]

    def _signup(self, body: dict):
        if body.get("website"):  # hidden field only bots fill in
            return self._json(400, {"error": "Something went wrong."})
        name = " ".join(str(body.get("name") or "").split())[:40]
        if not name:
            return self._json(400, {"error": "Tell Uncle Gus your name."})
        ip = self._ip()
        if store.signups_since(86400, ip) >= 5 or store.signups_since(86400) >= config.signups_per_day():
            return self._json(429, {"error": "Lots of people are trying Gather today. Please try again tomorrow."})
        host_id, token = store.create_host(name, ip)
        store.activity("info", f"New host signed up on the public page: {name} (host {host_id})")
        self._remember(token)
        return self._json(200, {"ok": True, "key": token})

    def _public_png(self, path: str) -> bool:
        import re
        m = re.fullmatch(r"/uncle-gus(?:-([a-z]+))?\.png", path)
        f = ASSETS / f"uncle-gus-{m.group(1) or 'dinner'}.png" if m else None
        if not f or not f.exists():
            return False
        self._bytes(f.read_bytes(), "image/png")
        return True

    def _cookie_key(self) -> str:
        from http.cookies import SimpleCookie
        try:
            c = SimpleCookie(self.headers.get("Cookie") or "")
        except Exception:
            return ""
        return c["gather_key"].value if "gather_key" in c else ""

    def _remember(self, token: str) -> None:
        """Visitors stay signed in on this device for a year (their own key, nothing else)."""
        self._extra = [("Set-Cookie", f"gather_key={token}; Max-Age=31536000; Path=/; HttpOnly; Secure; SameSite=Lax")]

    def _redirect(self, to: str) -> None:
        self.send_response(302)
        self.send_header("Location", to)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _send(self, code: int, body: str, ctype: str = "text/html; charset=utf-8"):
        data = body.encode()
        self.send_response(code)
        for k, v in getattr(self, "_extra", []):
            self.send_header(k, v)
        self._extra = []
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _bytes(self, data: bytes, ctype: str, filename: str | None = None) -> None:
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "private, max-age=3600")
        self.send_header("X-Content-Type-Options", "nosniff")
        if filename:
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _json(self, code: int, obj) -> None:
        self._send(code, json.dumps(obj), "application/json")

    def _body(self, limit: int = 64000) -> dict:
        length = min(int(self.headers.get("Content-Length") or 0), limit)
        try:
            data = json.loads(self.rfile.read(length) or b"{}")
            return data if isinstance(data, dict) else {}
        except ValueError:
            return {}

    def do_GET(self):
        url = urlparse(self.path)
        if url.path.startswith("/uncle-gus") and self._public_png(url.path):
            return
        if not self._authorized():
            if url.path == "/" and config.public_signup() and WELCOME_FILE.exists():
                saved = self._cookie_key()
                if saved and "new" not in parse_qs(url.query, keep_blank_values=True) and store.host_by_token(saved):
                    from urllib.parse import quote
                    return self._redirect("/?key=" + quote(saved))  # welcome back: straight to your events
                return self._send(200, WELCOME_FILE.read_text())
            return self._send(401, "<h1>Uncle Gus says: you need the dashboard key.</h1>"
                                   "<p>Open this page as <code>/?key=YOUR_DASHBOARD_KEY</code>.</p>")
        if url.path == "/":
            token = (parse_qs(url.query).get("key") or [""])[0]
            if not self.host["owner"] and token.startswith("g-"):
                self._remember(token)
            return self._send(200, PAGE_FILE.read_text())
        if url.path == "/api/state":
            ev = (parse_qs(url.query).get("event") or [""])[0]
            return self._json(200, state(int(ev) if ev.isdigit() else None, self.host))
        parts = url.path.strip("/").split("/")
        if len(parts) >= 3 and parts[0] in ("api", "photos") and parts[1 if parts[0] == "photos" else 2].isdigit():
            if not self._own(int(parts[1 if parts[0] == "photos" else 2])):
                return self._send(404, "Not found")
        if len(parts) == 4 and parts[:2] == ["api", "events"] and parts[3] == "remembered" and parts[2].isdigit():
            return self._json(200, {"remembered": remembered(int(parts[2]))})
        if len(parts) == 3 and parts[0] == "photos" and parts[1].isdigit():
            path = photos.file_path(int(parts[1]), parts[2])
            if path:
                ext = path.suffix.lstrip(".")
                return self._bytes(path.read_bytes(), {"jpg": "image/jpeg", "heic": "image/heic"}.get(ext, f"image/{ext}"))
        if len(parts) == 4 and parts[:2] == ["api", "events"] and parts[3] == "photos.zip" and parts[2].isdigit():
            ev = store.event_by_id(int(parts[2]))
            if ev:
                return self._bytes(_photo_zip(ev), "application/zip", f"gather-photos-{ev['id']}.zip")
        self._send(404, "Not found")

    def do_POST(self):
        path = urlparse(self.path).path
        if path == "/api/signup" and config.public_signup():
            return self._signup(self._body())
        if not self._authorized():
            return self._json(401, {})
        body = self._body(5_000_000 if path.endswith("/guests/import") else 64000)
        parts = path.strip("/").split("/")
        try:
            if path == "/api/announce":
                text = str(body.get("text") or "").strip()
                eid = body.get("event")
                event = self._own(int(eid)) if str(eid).isdigit() else None
                if not event:  # older pages: the host's most recently launched live event
                    live = [e for e in store.list_events(self.host["id"]) if e.get("status") == "live"]
                    event = max(live, key=lambda e: e.get("launched_at") or 0) if live else None
                with store.for_event(event["id"] if event else None):
                    ok = bool(text and event and event.get("status") == "live"
                              and groups.announce(event, text[:1500]))
                return self._json(200 if ok else 400, {"ok": ok})
            if len(parts) == 4 and parts[:2] == ["api", "flags"] and parts[3] == "resolve":
                fid = int(parts[2])
                fev = store.flag_event(fid)
                if (fev is None and not self.host["owner"]) or (fev is not None and not self._own(fev)):
                    return self._json(404, {"error": "not found"})
                store.resolve_flag(fid)
                return self._json(200, {"ok": True})
            if path == "/api/events":
                return self._json(200, {"ok": True, "id": events.create(
                    body, owner=self.host["id"],
                    default_host_name=None if self.host["owner"] else self.host["name"])})
            if len(parts) >= 3 and parts[:2] == ["api", "events"] and parts[2].isdigit():
                eid = int(parts[2])
                if not self._own(eid):
                    return self._json(404, {"error": "No such event."})
                with store.for_event(eid):
                    return self._event_action(eid, parts, body)
        except events.FormError as exc:
            return self._json(400, {"error": str(exc)})
        except (ValueError, KeyError) as exc:
            return self._json(400, {"error": f"Bad request: {exc}"})
        self._json(404, {"error": "not found"})

    def _import_guests(self, eid: int, body: dict):
        """Read an uploaded guest list (or pasted text). Nothing is added yet: the host checks it first."""
        import base64
        from . import guest_import
        try:
            if body.get("text"):
                name, data = "pasted", str(body["text"])[:500_000].encode()
            else:
                name, data = str(body.get("filename") or "")[:120], base64.b64decode(str(body.get("data") or ""), validate=False)
            found = guest_import.read(name, data)
        except guest_import.ImportError_ as exc:
            return self._json(400, {"error": str(exc)})
        except Exception:
            return self._json(400, {"error": "Gus couldn't read that file. Try saving it as .csv or .xlsx."})
        have = {g["email"] for g in store.guests(eid) if g["email"]}
        for g in found["guests"]:
            g["have"] = g["email"] in have
        return self._json(200, {"ok": True, **found})

    def _event_action(self, eid: int, parts: list[str], body: dict):
        """Everything under /api/events/{id}/... (ownership already checked)."""
        action = parts[3] if len(parts) > 3 else "update"
        if action == "update":
            events.update(eid, body)
            return self._json(200, {"ok": True})
        if action == "guests" and len(parts) == 5 and parts[4] == "import":
            return self._import_guests(eid, body)
        if action == "guests" and len(parts) == 4:
            rows = body.get("guests") if isinstance(body.get("guests"), list) else [body]
            return self._json(200, {"ok": True, "problems": events.add_guests(eid, rows)})
        if action == "guests" and len(parts) == 6 and parts[5] == "remove":
            g = store.guest_by_id(int(parts[4]))
            if not g or g["event_id"] != eid:
                return self._json(404, {"error": "No such guest."})
            if g["status"] != "new":
                return self._json(400, {"error": "Gus has already invited this guest."})
            store.remove_guest(g["id"])
            return self._json(200, {"ok": True})
        event = store.event_by_id(eid)
        if not event:
            return self._json(404, {"error": "No such event."})
        is_active = event.get("status") == "live"
        if action in ("santa", "photos") and not is_active:
            return self._json(400, {"error": "Launch this event first."})
        if action == "santa":
            sub = parts[4] if len(parts) > 4 else "draw"
            if sub == "draw":
                err = santa.draw(event, str(body.get("budget") or ""), str(body.get("note") or ""))
                return self._json(400 if err else 200, {"ok": not err, "error": err})
            if sub == "retell":
                return self._json(200, {"ok": True, "sent": santa.tell_missing(event)})
            if sub == "reset":
                santa.reset(event)
                return self._json(200, {"ok": True})
        wants_ai = action == "budget" and len(parts) > 4 and parts[4] == "plan"
        if wants_ai and not _ai_allowed(self.host):
            return self._json(429, {"error": "That's a lot of plans this hour. Try again a bit later."})
        if action == "food":
            f = str(body.get("food") or "")
            if f not in ("home", "out", "catered"):
                return self._json(400, {"error": "Pick home, out or catered."})
            store.update_event(eid, food=f)
            return self._json(200, {"ok": True})
        if action == "budget":
            sub = parts[4] if len(parts) > 4 else "add"
            try:
                if sub == "add":
                    budget.add(event, body.get("what"), body.get("amount"), str(body.get("category") or ""))
                elif sub == "remove":
                    budget.remove(event, str(body.get("id") or ""))
                elif sub == "total":
                    budget.set_total(event, body.get("total"))
                elif sub == "plan":
                    gs = store.guests(eid)
                    diet: dict[str, int] = {}
                    for g in gs:
                        if g["status"] == "attending":
                            for d in g["dietary"]:
                                diet[d] = diet.get(d, 0) + 1
                    n = budget.parse_amount(body.get("people"))
                    loved = sorted({w for g in gs if g["status"] == "attending" for w in (g.get("likes") or [])})
                    wishes = str(body.get("wishes") or "")
                    if loved:
                        wishes = (wishes + " " if wishes else "") + "Guests would love: " + ", ".join(loved) + "."
                    budget.make_plan(event, int(n) if n is not None else _expected(gs), diet,
                                     [g["bringing"] for g in gs if g["bringing"] and g["status"] == "attending"],
                                     wishes)
                elif sub == "shop":
                    budget.mark_bought(event, str(body.get("id") or ""), bool(body.get("bought")), body.get("actual"))
            except ValueError as exc:
                return self._json(400, {"error": str(exc)})
            return self._json(200, {"ok": True})
        if action == "photos" and len(parts) > 4 and parts[4] == "ask":
            return self._json(200, {"ok": True, "asked": photos.ask_guests(event)})
        if action in ("launch", "switch"):
            err = (events.launch if action == "launch" else events.switch)(eid)
            return self._json(400 if err else 200, {"ok": not err, "error": err})
        return self._json(404, {"error": "not found"})


def serve() -> None:
    server = ThreadingHTTPServer(("0.0.0.0", config.dashboard_port()), Handler)
    store.activity("info", f"Dashboard running on port {config.dashboard_port()}")
    server.serve_forever()
