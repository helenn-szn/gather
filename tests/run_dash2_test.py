"""New dashboard: create event, guests, launch, switch, pages render (not shipped)."""
import os as _os
ROOT = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))  # the project folder
import json, os, sys, threading, time, urllib.request
G = "http://127.0.0.1:8770"; D = "http://127.0.0.1:8774"
os.environ.update({"AGENTMAIL_GATEWAY": G+"/am", "TELEGRAM_GATEWAY": G+"/tg", "OPENROUTER_GATEWAY": G+"/or",
    "OPENROUTER_CHAT_PATH": "/v1/chat/completions", "AGENTMAIL_INBOX": "uncle-gather@agentmail.to", "HOST_NAME": "Helen",
    "DASHBOARD_KEY": "k", "DASHBOARD_PORT": "8774", "FOLLOWUP_AFTER_MINUTES": "999", "TELEGRAM_BOT_USERNAME": "unclegather_bot"})
sys.path.insert(0, ROOT); os.chdir(ROOT)
if os.path.exists("gather.db"): os.remove("gather.db")
from gather import agent, dashboard, store
store.init()
threading.Thread(target=dashboard.serve, daemon=True).start(); time.sleep(0.5)

def call(p, b=None, key="k"):
    sep = "&" if "?" in p else "?"
    r = urllib.request.Request(D+p+sep+"key="+key, data=None if b is None else json.dumps(b).encode(),
                               headers={"Content-Type": "application/json"}, method="GET" if b is None else "POST")
    try: return json.loads(urllib.request.urlopen(r).read())
    except urllib.error.HTTPError as e:
        raw = e.read()
        try: extra = json.loads(raw or b"{}")
        except ValueError: extra = {}
        return {"_status": e.code, **extra}
def fake(): return json.loads(urllib.request.urlopen(G+"/control/state").read())
fails = []
def check(c, l):
    print(("PASS " if c else "FAIL ")+l)
    if not c: fails.append(l)

check(call("/api/state", key="bad").get("_status") == 401, "wrong key refused")
check(call("/api/state")["event"] is None, "empty state ok")
check("Give the event a name" in call("/api/events", {"name": ""}).get("error", ""), "name required")
check("Pick a date" in call("/api/events", {"name": "X"}).get("error", ""), "date required")
r = call("/api/events", {"type": "birthday", "name": "Tola's 30th", "date_iso": "2026-12-06", "time": "7 p.m.",
                         "location": "Rooftop", "address": "12 Elm St", "details": "Wear purple", "rsvp_iso": "2026-12-01"})
eid = r["id"]; ev = store.event_by_id(eid)
check(ev["date"] == "Sunday 6 December 2026" and ev["rsvp_by"] == "Tuesday 1 December" and ev["status"] == "draft", "event record built")
check(ev["confirmed_only"]["address"] == "12 Elm St" and len(ev["host_code"]) == 6, "address private, code made")
p = call(f"/api/events/{eid}/guests", {"guests": [{"name": "Tunmise", "email": "TUNMISE@x.com"}, {"name": "Bad", "email": "nope"},
                                                   {"name": "Dup", "email": "tunmise@x.com"}, {"name": "James"}]})["problems"]
check(len(p) == 2 and len(store.guests(eid)) == 2, "valid added, bad email and duplicate refused")
gid = [g for g in store.guests(eid) if g["name"] == "James"][0]["id"]
check(call(f"/api/events/{eid}/guests/{gid}/remove", {}).get("ok"), "remove guest")
call(f"/api/events/{eid}/guests", {"name": "James"})
s = call(f"/api/state?event={eid}")
check(s["event"]["status"] == "draft" and s["events"][0]["status"] == "draft", "shows as draft")
check(call(f"/api/events/{eid}/switch", {}).get("_status") == 400, "can't switch to a draft")
check(call(f"/api/events/{eid}", {"type": "birthday", "name": "Tola turns 30", "date_iso": "2026-12-06"}).get("ok")
      and store.event_by_id(eid)["name"] == "Tola turns 30", "edit event")
check(call(f"/api/events/{eid}/launch", {}).get("ok"), "launch")
time.sleep(3)
st = fake()
check(any("tunmise@x.com" in json.dumps(m) for m in st.get("sent", st.get("emails_sent", []))) or
      store.guests(eid)[0]["status"] == "invited", "invitation sent to email guest")
check(store.current_event()["id"] == eid, "launched event is Gus's event")
s = call("/api/state")
check(s["event"]["status"] == "live" and s["theme"]["key"] == "birthday" and s["upcoming"], "home state: live, theme, upcoming")
gid2 = store.guests(eid)[0]["id"]
check(call(f"/api/events/{eid}/guests/{gid2}/remove", {}).get("_status") == 400, "can't remove invited guest")
# second event
e2 = call("/api/events", {"type": "holiday", "name": "Christmas Dinner", "date_iso": "2026-12-20"})["id"]
call(f"/api/events/{e2}/guests", {"name": "Maya", "email": "maya@x.com"})
call(f"/api/events/{e2}/launch", {}); time.sleep(2)
check(store.current_event()["id"] == e2, "second launch takes over")
check(call(f"/api/events/{eid}/switch", {}).get("ok") and store.current_event()["id"] == eid, "switch back")
check(call(f"/api/events/{eid}/remembered").get("remembered") == [], "remembered endpoint ok without Pinecone")
from gather import uncle
f = uncle.facts_for(store.event_by_id(eid), None)
check(not ({"date_iso", "status", "host_code", "created_at"} & set(f)), "facts hide internal fields")

check("kind of event" in call("/api/events", {"type": "other", "name": "Ada's shower", "date_iso": "2027-03-01"}).get("error", ""), "Other needs a label")
e3 = call("/api/events", {"type": "other", "type_label": "Baby shower", "name": "Ada's shower", "date_iso": "2027-03-01"})["id"]
check(uncle.facts_for(store.event_by_id(e3), None)["event_type"] == "Baby shower", "Other: Gus uses the host's label")
check(any(e["type_label"] == "Baby shower" for e in call("/api/state")["events"]), "events list shows the label")
s3 = call(f"/api/state?event={e3}"); check(s3["theme"]["label"] == "Baby shower" and s3["theme"]["key"] == "other", "theme label override")

# render every page in a real browser
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    b = pw.chromium.launch(); pg = b.new_page(viewport={"width": 1440, "height": 950})
    errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    for name in ["home", "events", "guests", "food", "group", "safety", "activity", "new", f"new/{e2}"]:
        pg.goto(f"{D}/?key=k#{name}"); pg.wait_for_timeout(900)
        pg.screenshot(path=f"/tmp/d_{name.replace('/', '_')}.png", full_page=True)
    # wizard flow in the browser
    pg.goto(f"{D}/?key=k#new"); pg.wait_for_timeout(700)
    pg.click("text=Wedding"); pg.fill("input[name=name]", "Ada & Kofi"); pg.fill("input[name=date_iso]", "2027-02-14")
    pg.click("text=Next: add guests"); pg.wait_for_timeout(800)
    pg.fill("input[name=name]", "Ada"); pg.fill("input[name=email]", "ada@x.com"); pg.click("button:has-text('Add')"); pg.wait_for_timeout(800)
    pg.screenshot(path="/tmp/d_wiz2.png", full_page=True)
    pg.goto(f"{D}/?key=k#events"); pg.goto(f"{D}/?key=k#new"); pg.wait_for_timeout(700); pg.click("button:has-text('Eating out')"); pg.wait_for_timeout(300)
    pg.screenshot(path="/tmp/d_food.png", full_page=True)
    check(pg.locator("text=Gus won't ask guests to bring food").count() == 1, "food choice in the form")
    pg.goto(f"{D}/?key=k#events"); pg.goto(f"{D}/?key=k#new"); pg.wait_for_timeout(700); pg.click("button.type:has-text('Other')"); pg.wait_for_timeout(300)
    pg.screenshot(path="/tmp/d_other.png", full_page=True)
    check(pg.locator("input[name=type_label]").count() == 1, "Other shows the 'what kind' field")
    pg.goto(f"{D}/?key=k#new/" + str([e for e in store.list_events() if e["name"] == "Ada & Kofi"][0]["id"])); pg.wait_for_timeout(800)
    pg.click("text=Next: review"); pg.wait_for_timeout(900); pg.screenshot(path="/tmp/d_wiz3.png", full_page=True)
    check(any(e["name"] == "Ada & Kofi" and e["type"] == "wedding" for e in store.list_events()), "browser wizard created the event")
    check(not errs, "no JS errors: " + "; ".join(errs[:3]))
    b.close()
print("\nFAILED:" if fails else "\nALL PASSED", fails)
