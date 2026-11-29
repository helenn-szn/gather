"""Summarise the policy gate's audit log into docs/evidence/gate.md, with emails hidden.

Run on the GATE Sprite:

    python3 -m scripts.gate_evidence

The gate appends one line to gate_audit.jsonl for every message it lets through
and everything it refuses. The agent Sprite can't read or change this file.
"""
import datetime as dt
import json
import re
import socket
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AUDIT = ROOT / "gate_audit.jsonl"
OUT = ROOT / "docs" / "evidence" / "gate.md"
EMAIL = re.compile(r"[A-Za-z0-9._%+\-']+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")


def hide(s: str, seen: dict) -> str:
    def mail(m):
        e = m.group(0)
        if e.lower().endswith(("example.com", "agentmail.to")):
            return e
        seen.setdefault(e.lower(), f"guest{len(seen) + 1}@hidden")
        return seen[e.lower()]
    s = EMAIL.sub(mail, str(s))
    s = re.sub(r"(chat_id[=: ]+)-?\d+", r"\1[chat]", s)
    s = re.sub(r"-100\d{6,}", "[group]", s)
    return s


def when(t) -> str:
    return dt.datetime.fromtimestamp(float(t), dt.timezone.utc).strftime("%d %b %H:%M UTC")


def main() -> None:
    rows = []
    if AUDIT.exists():
        for line in AUDIT.read_text().splitlines():
            try:
                rows.append(json.loads(line))
            except ValueError:
                pass
    seen: dict = {}
    allowed = [r for r in rows if r.get("allowed")]
    blocked = [r for r in rows if not r.get("allowed")]
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    L = ["# Evidence from the policy gate Sprite", "",
         f"Collected **{now}** on `{socket.gethostname()}` from `gate_audit.jsonl` by `python3 -m scripts.gate_evidence`.",
         "Email addresses are replaced with guest1@hidden and so on.", ""]
    if rows:
        L += [f"Log covers **{when(rows[0]['at'])}** to **{when(rows[-1]['at'])}**.", "",
              "| | Let through | Refused |", "|---|---|---|"]
        for svc in sorted({r.get("service") or "?" for r in rows}):
            L.append(f"| {svc} | {sum(1 for r in allowed if r.get('service') == svc)} | "
                     f"{sum(1 for r in blocked if r.get('service') == svc)} |")
        L += [f"| **All** | **{len(allowed)}** | **{len(blocked)}** |", "",
              "## Why things were refused", "", "| Reason | Times |", "|---|---|"]
        reasons = Counter(re.sub(r"\S+@\S+", "<address>", hide(r.get("reason", ""), seen))[:110] for r in blocked)
        for reason, n in reasons.most_common(12):
            L.append(f"| {reason} | {n} |")
        L += ["", "## Last 15 refusals (raw log lines)", "", "```"]
        for r in blocked[-15:]:
            L.append(hide(json.dumps({k: r[k] for k in ("at", "service", "method", "path", "allowed", "reason") if k in r}), seen))
        L += ["```", "", "## Last 10 messages let through (raw log lines)", "", "```"]
        for r in allowed[-10:]:
            L.append(hide(json.dumps({k: r[k] for k in ("at", "service", "method", "path", "allowed", "reason") if k in r}), seen))
        L += ["```", ""]
    else:
        L += ["The audit log is empty: nothing has gone through this gate yet.", ""]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(L))
    print(f"Wrote {OUT}: {len(allowed)} allowed, {len(blocked)} refused, {len(seen)} addresses hidden.")


if __name__ == "__main__":
    main()
