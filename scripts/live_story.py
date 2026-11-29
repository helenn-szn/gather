"""Play a potluck story with the REAL model, without sending anything to anyone.

    python3 -m scripts.live_story

Runs on the agent Sprite through the real OpenRouter connector, on a throwaway
database (your live data is never opened). Gus's messages are captured instead of
sent, and long-term memory is switched off, so nothing reaches a real person or
Pinecone. Writes the transcript to docs/evidence/live-story.md.

The story:
  * three guests show how Gus tells food wishes, allergies and corrections apart;
  * two guests offer drinks by email, a third offers juice on Telegram,
    Gus suggests dessert, the guest says "Sure, I'll bring cake instead",
    and the host's menu changes from juice to cake without the host doing anything.
"""
import datetime as dt
import tempfile
from pathlib import Path

from gather import agent, events, memory, outbox, store
from gather.channels import IncomingMessage

OUT = Path(__file__).resolve().parent.parent / "docs" / "evidence" / "live-story.md"
SENT: list[dict] = []


def capture(guest_id, text, **kw):
    g = store.guest_by_id(guest_id)
    SENT.append({"to": g["name"], "channel": kw.get("channel") or "email", "kind": kw.get("kind") or "", "text": text})
    store.log_message(guest_id, kw.get("channel") or "email", "out", text)
    return True


def main() -> None:
    tmp = Path(tempfile.mkdtemp()) / "story.db"
    store.DB_FILE = tmp                      # a throwaway database, never your live one
    outbox.send_to_guest = capture           # capture Gus's messages instead of sending them
    agent.outbox.send_to_guest = capture
    memory.remember = lambda *a, **k: None   # don't write story guests into Pinecone
    memory.recall = lambda *a, **k: []
    store.init()

    eid = events.create({"name": "Friendsgiving Potluck", "type": "dinner", "date_iso": "2026-12-24", "time": "7:00 PM",
                         "location": "Helen's place, Lekki", "food": "home", "host_name": "Helen"})
    store.update_event(eid, status="live")
    event = store.event_by_id(eid)
    for name, email in [("Dami", "dami@example.com"), ("Efe", "efe@example.com"), ("Femi", "femi@example.com"),
                        ("Ada", "ada@example.com"), ("Bayo", "bayo@example.com"), ("Kofi", "kofi@example.com")]:
        store.add_guest(eid, name, email)
    store.update_guest(next(g for g in store.guests(eid) if g["name"] == "Kofi")["id"], telegram_user_id="901")

    L = ["# A potluck story, run with the real model", "",
         f"Run **{dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}** on the agent Sprite by "
         "`python3 -m scripts.live_story`. The model (OpenRouter, through the Sprites connector) and all of "
         "Gather's code are real. The guests are made up, nothing was sent to anyone (Gus's messages were "
         "captured), the database was a throwaway copy, and memory was switched off.", ""]

    def say(name: str, text: str, channel: str = "email") -> dict:
        g = next(x for x in store.guests(eid) if x["name"] == name)
        n = len(SENT)
        msg = IncomingMessage(channel=channel, sender_id=g["email"] if channel == "email" else "901",
                              sender_name=name, text=text, reply_ref=f"story-{len(SENT)}")
        with store.for_event(eid):
            agent._reply(g, msg, store.event_by_id(eid))
        g = store.guest_by_id(g["id"])
        L.append(f"**{name}** ({'Telegram' if channel == 'telegram' else 'email'}): _{text}_")
        L.append("")
        for m in SENT[n:]:
            if m["kind"] == "calendar" or m["text"].lstrip().startswith("📅"):
                L.append("> _(Gus also sent calendar links.)_")
                L.append("")
                continue
            label = {"potluck": "Uncle Gus, potluck nudge", "calendar": "Uncle Gus, calendar links"}.get(m["kind"], "Uncle Gus")
            body = m["text"].strip().replace("\n", "\n> ")
            L.append(f"> **{label}:** {body}")
            L.append("")
        L.append(f"On record for {name}: dietary needs **{', '.join(g['dietary']) or 'none'}** · "
                 f"would love **{', '.join(g.get('likes') or []) or 'nothing noted'}** · "
                 f"bringing **{g['bringing'] or 'nothing yet'}**" + (f" ({g['bring_category']})" if g.get("bring_category") else ""))
        L.append("")
        return g

    def menu(title: str) -> None:
        cats: dict[str, list[str]] = {}
        for g in store.guests(eid):
            if g["bringing"]:
                cats.setdefault(g.get("bring_category") or "other", []).append(f"{g['bringing']} ({g['name']})")
        L.extend([f"**{title}**", ""] + [f"- {c}: {', '.join(v)}" for c, v in sorted(cats.items())] + [""])

    L += ["## 1. Wishes, allergies and corrections", ""]
    d = say("Dami", "I'm coming! I'd love chicken and chips.")
    e = say("Efe", "Yes I'll be there. I'm allergic to peanuts.")
    say("Femi", "Count me in, I'm vegetarian.")
    f = say("Femi", "Sorry, correction: I'm actually not vegetarian, I mixed it up with my sister.")
    checks = [("'I'd love chicken and chips' kept out of dietary needs", d["dietary"] == [] and bool(d.get("likes"))),
              ("peanut allergy recorded as a dietary need", any("peanut" in x for x in e["dietary"])),
              ("Femi's correction removed 'vegetarian'", not any("vegetarian" in x for x in f["dietary"]))]

    L += ["## 2. Three drinks, and Gus sorts it out", ""]
    say("Ada", "I'm coming, I'll bring drinks.")
    say("Bayo", "Coming! I'll bring some soda.")
    say("Kofi", "I'm in! I'll bring juice.", channel="telegram")
    menu("The host's menu now")
    k = say("Kofi", "Sure, I'll bring cake instead.", channel="telegram")
    menu("The host's menu after Kofi's reply")
    feed = [a["text"] for a in store.recent_activity(80) if a["kind"] == "potluck"]
    L += ["**What the host's activity feed says**", ""] + [f"- {t}" for t in reversed(feed)] + [""]
    flags = store.open_flags()
    checks += [("Gus suggested something else when drinks were covered", any("suggested" in t for t in feed)),
               ("Kofi switched from juice to cake", (k["bringing"] or "").lower().find("cake") >= 0),
               ("the host was told it's sorted", any(t.startswith("Potluck sorted") for t in feed)),
               ("nothing needed the host (no 'Needs you' items)", not flags)]
    L += ["## Result", "", "| Check | Result |", "|---|---|"] + [f"| {c} | {'✅ pass' if ok else '❌ fail'} |" for c, ok in checks]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(L) + "\n")
    print(f"Wrote {OUT}: {sum(ok for _, ok in checks)} of {len(checks)} checks passed.")
    for c, ok in checks:
        print(("  pass  " if ok else "  FAIL  ") + c)


if __name__ == "__main__":
    main()
