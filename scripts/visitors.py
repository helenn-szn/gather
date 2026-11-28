"""See who signed up on the public page, and stop an event if someone misuses it.

    python3 -m scripts.visitors              # hosts and their events
    python3 -m scripts.visitors --pause 12   # Uncle Gus stops working on event 12
"""
import sys
import time

from gather import events, store


def main() -> None:
    store.init()
    if len(sys.argv) == 3 and sys.argv[1] == "--pause" and sys.argv[2].isdigit():
        err = events.pause(int(sys.argv[2]))
        print(f"Paused event {sys.argv[2]}." + (f" (gate: {err})" if err else " The gate no longer lets Gus email its guests."))
        return
    hosts = store.list_hosts()
    print(f"{len(hosts)} visitor host(s). Signups in the last 24 hours: {store.signups_since(86400)}\n")
    for h in hosts:
        when = time.strftime("%d %b %H:%M", time.localtime(h["created_at"]))
        print(f"host {h['id']:>3}  {h['name']:<24} signed up {when}  ip {h['ip'] or '?'}")
        for e in store.list_events(h["id"]):
            gs = store.guests(e["id"])
            print(f"           event {e['id']:>3}  {e.get('status', 'draft'):<7} {e.get('name', '')[:40]:<40} "
                  f"{len(gs)} guest(s): {', '.join(g['email'] or g['name'] for g in gs)[:90]}")
    mine = store.list_events(0)
    print(f"\nYour own events: {len(mine)} ({sum(1 for e in mine if e.get('status') == 'live')} live)")


if __name__ == "__main__":
    main()
