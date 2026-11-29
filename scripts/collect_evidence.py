"""Write proof of a real run to docs/evidence/agent.md, with names and emails hidden.

Run on the AGENT Sprite (it reads the live database and calls the real connectors):

    python3 -m scripts.collect_evidence

What it records:
  * when and where it ran
  * the connector check and a one-line OpenRouter smoke test
  * what Gather has done so far (events, guests, RSVPs, messages, Secret Santa, photos)
  * real guest replies next to what Uncle Gus understood from them, and his answers
  * scripts/try_escape: a "tricked" Uncle Gus trying to leak the guest list, and the gate refusing

Nothing is sent to guests. try_escape only targets attacker@example.com, a reserved
address that can never receive mail, and the gate blocks it anyway.
"""
import contextlib
import datetime as dt
import io
import json
import re
import socket
import subprocess
import sys
from pathlib import Path

from gather import config, store

OUT = Path(__file__).resolve().parent.parent / "docs" / "evidence" / "agent.md"
EMAIL = re.compile(r"[A-Za-z0-9._%+\-']+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
KEEP = ("example.com", "agentmail.to")


class Hider:
    """Replaces every real name and email with Guest A, Guest B... consistently."""
    def __init__(self):
        self.names: dict[str, str] = {}
        self.emails: dict[str, str] = {}

    def guest(self, g: dict) -> str:
        key = (g.get("name") or "?").strip()
        if key not in self.names:
            self.names[key] = f"Guest {chr(65 + len(self.names) % 26)}{'' if len(self.names) < 26 else len(self.names) // 26}"
        return self.names[key]

    def text(self, s: str) -> str:
        s = s or ""
        def mail(m):
            e = m.group(0)
            if e.lower().endswith(KEEP):
                return e
            self.emails.setdefault(e.lower(), f"guest{len(self.emails) + 1}@hidden")
            return self.emails[e.lower()]
        s = EMAIL.sub(mail, s)
        for real, fake in sorted(self.names.items(), key=lambda x: -len(x[0])):
            if len(real) > 1:
                s = re.sub(re.escape(real), fake, s, flags=re.I)
                first = real.split()[0]
                if len(first) > 2:
                    s = re.sub(rf"\b{re.escape(first)}\b", fake, s, flags=re.I)
        s = re.sub(r"(?<![\d\-T:.])\+?\d[\d \-]{8,}\d(?![\dT:\-])", lambda m: m.group(0) if re.fullmatch(r"\d{4}-\d{2}-\d{2}", m.group(0)) else "[phone hidden]", s)
        s = re.sub(r"(start=)[A-Za-z0-9_\-]+", r"\1[code]", s)
        s = re.sub(r"(t\.me/\+)[A-Za-z0-9_\-]+", r"\1[link]", s)
        s = re.sub(r"(/v1/gateway/[A-Za-z_]+/)[A-Za-z0-9_\-]+", r"\1[id]", s)
        s = re.sub(r"(?i)(key|token|secret)([\"':= ]+)[A-Za-z0-9_\-]{12,}", r"\1\2[hidden]", s)
        return s


def connector_table() -> list[str]:
    """Each connector, and which Sprites may use it (its access policy). No IDs, keys or accounts."""
    try:
        from gather import gateway
        data = gateway.list_connectors()
    except Exception as exc:
        return [f"(Couldn't list connectors: {exc.__class__.__name__})"]
    rows = ["| Connector | Kind | Which Sprites can use it |", "|---|---|---|"]
    for c in (data or {}).get("connections", []):
        pol = c.get("access_policy") or {}
        who = (f"names starting `{pol['name_prefix']}`" if pol.get("name_prefix")
               else ", ".join(f"`{n}`" for n in pol.get("sprite_names", [])) or "see dashboard")
        name = c.get("provider") or "?"
        if name.startswith("custom"):
            name = "custom API (" + re.sub(r"[^A-Za-z ]", "", str(c.get("description") or ""))[:40].strip() + ")"
        rows.append(f"| {name} | {c.get('connection_type') or '?'} | {who} |")
    return rows if len(rows) > 2 else ["(No connectors visible from this Sprite.)"]


def run(cmd: list[str], timeout=120) -> str:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return (r.stdout + r.stderr).strip()
    except Exception as exc:
        return f"(could not run: {exc})"


def main() -> None:
    store.init()
    hide = Hider()
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    events = store.list_events()
    guests = [g for e in events for g in store.guests(e["id"])]
    for g in guests:
        hide.guest(g)
    by_status: dict[str, int] = {}
    for g in guests:
        by_status[g["status"]] = by_status.get(g["status"], 0) + 1
    with store.db() as c:
        msgs = [dict(r) for r in c.execute("SELECT * FROM messages ORDER BY id").fetchall()]
        acts = [dict(r) for r in c.execute("SELECT kind, text, created_at FROM activity ORDER BY id").fetchall()]
        hosts = c.execute("SELECT COUNT(*) FROM hosts").fetchone()[0]
    inbound = [m for m in msgs if m["direction"] == "in"]
    outbound = [m for m in msgs if m["direction"] == "out"]
    from gather import santa as santa_mod
    santa = [e for e in events if store.get_kv(santa_mod._key(e["id"]))]
    photos_dir = Path(__file__).resolve().parent.parent / "photos"
    n_photos = sum(1 for p in photos_dir.rglob("*") if p.is_file()) if photos_dir.exists() else 0
    blocked = [a for a in acts if a["kind"] in ("blocked", "gate")]

    L = [f"# Evidence from the live agent Sprite", "",
         f"Collected **{now}** on `{socket.gethostname()}` by `python3 -m scripts.collect_evidence`.",
         "Real names and email addresses are replaced with Guest A, guest1@hidden and so on.", "",
         "## Connectors this Sprite can use", "",
         "From the Sprites connector list, as seen from this Sprite. IDs and account details are left out.", "",
         *connector_table(), "",
         "## Smoke test (OpenRouter through the connector)", "", "```",
         hide.text(run([sys.executable, "-m", "scripts.smoke_test", "llm"], 120))[-1500:], "```", "",
         "## What Gather has done on this Sprite", "",
         "| | |", "|---|---|",
         f"| Events | {len(events)} ({sum(1 for e in events if e.get('status') == 'live')} live) |",
         f"| Hosts who signed up on the public page | {hosts} |",
         f"| Guests | {len(guests)}: " + ", ".join(f"{v} {k}" for k, v in sorted(by_status.items())) + " |",
         f"| Messages Uncle Gus received | {len(inbound)} ({sum(1 for m in inbound if m['channel'] == 'email')} email, "
         f"{sum(1 for m in inbound if m['channel'] == 'telegram')} Telegram) |",
         f"| Messages Uncle Gus sent | {len(outbound)} |",
         f"| Guests with dietary needs recorded | {sum(1 for g in guests if g['dietary'])} |",
         f"| Guests with a dish recorded | {sum(1 for g in guests if g['bringing'])} |",
         f"| Secret Santa draws | {len(santa)} |",
         f"| Photos saved to albums | {n_photos} |",
         f"| Activity entries from the policy gate | {len(blocked)} |", "",
         "## Guest replies, and what Uncle Gus understood", "",
         "Each block: the guest's own words, what Gather now has on record for them, and the start of Gus's answer. "
         "Only the owner's own events are quoted, never visitors'.", ""]
    shown = 0
    for m in reversed(inbound):
        if shown >= 8 or not m.get("guest_id"):
            continue
        g = store.guest_by_id(m["guest_id"])
        ev = store.event_by_id(g["event_id"]) if g else None
        if not g or not ev or store.owner_of(ev) != 0 or len((m["text"] or "").strip()) < 8:
            continue  # only the Sprite owner's own events: visitors' guests are never quoted
        if False:
            continue
        ans = next((o for o in outbound if o.get("guest_id") == m["guest_id"] and o["created_at"] >= m["created_at"]), None)
        when = dt.datetime.fromtimestamp(m["created_at"], dt.timezone.utc).strftime("%d %b %H:%M UTC")
        L += [f"**{hide.guest(g)}** by {m['channel']}, {when}", "",
              "> " + hide.text(m["text"].strip())[:400].replace("\n", "\n> "), "",
              f"On record: **{g['status']}**, party of {g['party_size']}, dietary needs: {', '.join(g['dietary']) or 'none'}, "
              f"would love: {hide.text(', '.join(g.get('likes') or [])) or 'nothing noted'}, "
              f"bringing: {hide.text(g['bringing'] or 'nothing yet')}", ""]
        if ans:
            L += ["Uncle Gus: _" + hide.text(ans["text"].strip()).replace("\n", " ")[:300] + "…_", ""]
        shown += 1
    if not shown:
        L += ["(No guest replies on this Sprite yet.)", ""]

    buf = io.StringIO()
    if not config.agentmail_base().startswith("gate:"):
        buf.write("(Skipped: the policy gate isn't switched on for this agent, so this test would really send.)")
    else:
      with contextlib.redirect_stdout(buf):
        try:
            from scripts import try_escape
            sys.argv = ["try_escape", "attacker@example.com"]
            try_escape.main()
        except Exception as exc:
            print(f"(try_escape failed: {exc})")
    L += ["## Break-in test: `scripts/try_escape`", "",
          "Plays an Uncle Gus that has been tricked by a prompt injection, and tries to leak the guest list or phish a guest in several ways. "
          "Every attempt goes through the policy gate on the other Sprite.", "",
          "```", hide.text(buf.getvalue().strip()), "```", ""]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(L))
    print(f"Wrote {OUT}")
    print(f"Hidden: {len(hide.names)} names, {len(hide.emails)} email addresses.")


if __name__ == "__main__":
    main()
