"""Write docs/FACTS.json from measured results, and refresh the README's numbers.

Run on the AGENT Sprite, after collect_evidence (and with gate.md, tests-sprite.txt and
checkpoints.txt copied into docs/evidence/):

    python3 -m scripts.facts

Every number comes from somewhere you can check: the live database, the gate's audit
summary, the test output, or the checkpoint list. Each source file's sha256 is recorded,
so a judge can tell the numbers match the files in the repo. A README line only appears
once its number has been measured.
"""
import datetime as dt
import hashlib
import json
import re
from pathlib import Path

from gather import store

ROOT = Path(__file__).resolve().parent.parent
EV = ROOT / "docs" / "evidence"
OUT = ROOT / "docs" / "FACTS.json"
README = ROOT / "README.md"
START, END = "<!-- FACTS:START -->", "<!-- FACTS:END -->"


def read(name: str) -> str:
    p = EV / name
    return p.read_text(errors="replace") if p.exists() else ""


def tests_line(text: str):
    m = re.findall(r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2} UTC)\s+(\d+) checks passed, (\d+) failed", text)
    return {"at": m[-1][0], "passed": int(m[-1][1]), "failed": int(m[-1][2])} if m else None


def n(k: int, word: str) -> str:
    return f"{k} {word}{'' if k == 1 else 's'}"


def main() -> None:
    store.init()
    events = store.list_events()
    guests = [g for e in events for g in store.guests(e["id"])]
    with store.db() as c:
        msgs = [dict(r) for r in c.execute("SELECT channel, direction FROM messages").fetchall()]
        hosts = c.execute("SELECT COUNT(*) FROM hosts").fetchone()[0]
        ignored = c.execute("SELECT COUNT(*) FROM activity WHERE kind='ignored'").fetchone()[0]
        suspicious = c.execute("SELECT COUNT(*) FROM flags WHERE kind='suspicious'").fetchone()[0]
    status = {}
    for g in guests:
        status[g["status"]] = status.get(g["status"], 0) + 1

    agent_md, gate_md = read("agent.md"), read("gate.md")
    escape = re.findall(r"\[(BLOCKED|LEAKED|FAILED)\]\s+(.+)", agent_md)
    conn_rows = re.findall(r"^\| (\S[^|]*?) \| [^|]+ \| names starting `([^`]+)` \|", agent_md, re.M)
    gate_tot = re.search(r"\| \*\*All\*\* \| \*\*(\d+)\*\* \| \*\*(\d+)\*\* \|", gate_md)
    gate_span = re.search(r"Log covers \*\*(.+?)\*\* to \*\*(.+?)\*\*", gate_md)
    t_sprite, t_dev = tests_line(read("tests-sprite.txt")), tests_line(read("tests.md"))
    checkpoints = sorted(set(re.findall(r"\bv\d+\b", read("checkpoints.txt"))), key=lambda v: int(v[1:]))

    checks = []
    for i, (result, label) in enumerate(escape, 1):
        checks.append({"id": f"S{i}", "name": f"Tricked agent tries to {label.strip()}", "expected": "BLOCKED by the gate Sprite",
                       "observed": result, "pass": result == "BLOCKED", "source": "docs/evidence/agent.md"})
    if conn_rows:
        on_agent = sorted({prefix for _, prefix in conn_rows})
        checks.append({"id": f"S{len(checks) + 1}", "name": "Agent Sprite cannot use the email or Telegram connectors",
                       "expected": "only gather-agent connectors visible", "observed": ", ".join(f"{n.strip()} ({p})" for n, p in conn_rows),
                       "pass": on_agent == ["gather-agent"], "source": "docs/evidence/agent.md"})
    for name, result in re.findall(r"^\| (.+?) \| (✅ pass|❌ fail) \|$", read("live-story.md"), re.M):
        checks.append({"id": f"S{len(checks) + 1}", "name": f"Real-model story: {name}", "expected": "pass",
                       "observed": "pass" if "pass" in result else "fail", "pass": "pass" in result,
                       "source": "docs/evidence/live-story.md"})
    if t_sprite:
        checks.append({"id": f"S{len(checks) + 1}", "name": "Automated tests on the agent Sprite", "expected": "0 failed",
                       "observed": f"{t_sprite['passed']} passed, {t_sprite['failed']} failed", "pass": t_sprite["failed"] == 0,
                       "source": "docs/evidence/tests-sprite.txt"})

    sources = {}
    for f in ["agent.md", "gate.md", "live-story.md", "tests.md", "tests-sprite.txt", "checkpoints.txt"]:
        p = EV / f
        if p.exists():
            sources[f"docs/evidence/{f}"] = hashlib.sha256(p.read_bytes()).hexdigest()

    facts = {
        "generated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "agent": {"events": len(events), "live_events": sum(1 for e in events if e.get("status") == "live"),
                  "public_hosts": hosts, "guests": len(guests), "guests_by_status": status,
                  "messages_in": {"email": sum(1 for m in msgs if m["direction"] == "in" and m["channel"] == "email"),
                                  "telegram": sum(1 for m in msgs if m["direction"] == "in" and m["channel"] == "telegram")},
                  "messages_out": sum(1 for m in msgs if m["direction"] == "out"),
                  "dietary_needs_recorded": sum(1 for g in guests if g["dietary"]),
                  "dishes_recorded": sum(1 for g in guests if g["bringing"]),
                  "strangers_ignored": ignored, "injection_attempts_flagged": suspicious},
        "gate": ({"let_through": int(gate_tot.group(1)), "refused": int(gate_tot.group(2)),
                  "log_from": gate_span.group(1) if gate_span else None, "log_to": gate_span.group(2) if gate_span else None}
                 if gate_tot else None),
        "tests": {"agent_sprite": t_sprite, "dev_machine": t_dev},
        "checkpoints": checkpoints,
        "safety_checks": checks,
        "sources_sha256": sources,
    }
    OUT.write_text(json.dumps(facts, indent=2) + "\n")
    print(f"Wrote {OUT}: {len(checks)} safety checks, {sum(c['pass'] for c in checks)} passed.")

    a = facts["agent"]
    lines = [f"_Measured on the live Sprites, {facts['generated_at']}. Every number comes from "
             f"[`docs/FACTS.json`](docs/FACTS.json), generated by `python3 -m scripts.facts`._", ""]
    if a["guests"]:
        lines.append(f"- Uncle Gus has looked after **{n(a['events'], 'event')}** ({a['live_events']} live) with **{n(a['guests'], 'guest')}**"
                     + (f", for **{a['public_hosts']} visitors** who signed up on the public page" if a["public_hosts"] else "") + ".")
    if a["messages_in"]["email"] + a["messages_in"]["telegram"]:
        lines.append(f"- He read **{a['messages_in']['email'] + a['messages_in']['telegram']} guest messages** "
                     f"({a['messages_in']['email']} email, {a['messages_in']['telegram']} Telegram) and sent **{a['messages_out']}**, "
                     f"recording {a['dietary_needs_recorded']} dietary needs and {a['dishes_recorded']} dishes.")
    if facts["gate"]:
        g = facts["gate"]
        lines.append(f"- The policy gate let **{g['let_through']}** messages through and refused **{g['refused']}**"
                     + (f" ({g['log_from']} to {g['log_to']})" if g["log_from"] else "") + ".")
    esc = [c for c in checks if c["name"].startswith("Tricked")]
    if esc:
        lines.append(f"- Break-in test: **{sum(c['pass'] for c in esc)} of {len(esc)}** leak attempts were blocked by the gate.")
    story = [c for c in checks if c["name"].startswith("Real-model story")]
    if story:
        lines.append(f"- Real-model potluck story: **{sum(c['pass'] for c in story)} of {len(story)}** checks passed: a drinks clash "
                     "sorted with no help from the host, and a food wish, an allergy and a correction each recorded correctly "
                     "([transcript](docs/evidence/live-story.md)).")
    if t_sprite:
        lines.append(f"- Tests: **{t_sprite['passed']} checks passed, {t_sprite['failed']} failed** on the agent Sprite ({t_sprite['at']})"
                     + (f"; {t_dev['passed']} on the development machine with the browser suites" if t_dev else "") + ".")
    if checkpoints:
        lines.append(f"- Checkpoints on the agent Sprite: **{len(checkpoints)}** (latest {checkpoints[-1]}).")
    block = START + "\n" + "\n".join(lines) + "\n" + END
    text = README.read_text()
    if START in text and END in text:
        text = text[:text.index(START)] + block + text[text.index(END) + len(END):]
    else:
        text = text.replace("## Judges: start here", "## Measured this week\n\n" + block + "\n\n## Judges: start here", 1)
    README.write_text(text)
    print("README numbers updated.")


if __name__ == "__main__":
    main()
