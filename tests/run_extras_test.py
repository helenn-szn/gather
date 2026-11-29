"""Calendar links, Secret Santa, cooking plan, photos, gate rules (not shipped)."""
import os as _os
ROOT = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))  # the project folder
import json, os, sys, threading, time, urllib.request
G = "http://127.0.0.1:8770"; D = "http://127.0.0.1:8775"
os.environ.update({"AGENTMAIL_GATEWAY": G+"/am", "TELEGRAM_GATEWAY": G+"/tg", "OPENROUTER_GATEWAY": G+"/or",
    "OPENROUTER_CHAT_PATH": "/v1/chat/completions", "AGENTMAIL_INBOX": "uncle-gather@agentmail.to", "HOST_NAME": "Helen",
    "DASHBOARD_KEY": "k", "DASHBOARD_PORT": "8775", "FOLLOWUP_AFTER_MINUTES": "999", "TELEGRAM_BOT_USERNAME": "unclegather_bot",
    "MAX_MESSAGES_PER_GUEST_PER_HOUR": "20"})
sys.path.insert(0, ROOT); os.chdir(ROOT)
if os.path.exists("gather.db"): os.remove("gather.db")
import shutil; shutil.rmtree("photos", ignore_errors=True)
from gather import agent, calendar_links, dashboard, photos, santa, store, uncle
from gather.gate_policy import Policy
photos._url_ok = lambda u: u.startswith("http")
store.init()
threading.Thread(target=dashboard.serve, daemon=True).start(); time.sleep(0.5)

def call(p, b=None):
    sep = "&" if "?" in p else "?"
    r = urllib.request.Request(D+p+sep+"key=k", data=None if b is None else json.dumps(b).encode(),
                               headers={"Content-Type": "application/json"}, method="GET" if b is None else "POST")
    try: return json.loads(urllib.request.urlopen(r).read())
    except urllib.error.HTTPError as e:
        raw = e.read()
        try: return {"_status": e.code, **json.loads(raw)}
        except ValueError: return {"_status": e.code}
def post(p, b): urllib.request.urlopen(urllib.request.Request(G+p, data=json.dumps(b).encode(), method="POST",
                                                              headers={"Content-Type": "application/json"}))
def fake(): return json.loads(urllib.request.urlopen(G+"/control/state").read())
fails = []
def check(c, l):
    print(("PASS " if c else "FAIL ")+l)
    if not c: fails.append(l)

# calendar parsing
ev = {"name": "X", "date_iso": "2026-12-20", "time": "6:00 p.m. (dinner at 7)", "location": "Helen's", "type": "holiday"}
s, e = calendar_links.start_end(ev); check(s.hour == 18 and e.hour == 21, "6:00 p.m. -> 18:00-21:00")
check(calendar_links.start_end({**ev, "time": "7"})[0].hour == 19, "'7' means evening")
check(calendar_links.start_end({**ev, "time": "noon-ish"})[1] is None, "no time -> all day")
lk = calendar_links.links({**ev, "timezone": "Africa/Lagos", "confirmed_only": {"address": "12 Elm"}}, {"status": "attending"})
check("20261220T180000%2F20261220T210000" in lk["google"] and "ctz=Africa%2FLagos" in lk["google"] and "12+Elm" in lk["google"], "google link has dates, tz, private address for confirmed")
check("12+Elm" not in calendar_links.links({**ev, "confirmed_only": {"address": "12 Elm"}}, {"status": "invited"})["google"], "address hidden until confirmed")

eid = call("/api/events", {"type": "holiday", "name": "Christmas Dinner", "date_iso": "2026-12-20", "time": "6 p.m.",
                           "location": "Helen's", "address": "12 Elm", "timezone": "Africa/Lagos"})["id"]
check(store.event_by_id(eid)["timezone"] == "Africa/Lagos", "timezone saved")
names = ["Ann", "Bo", "Cy", "Di"]
call(f"/api/events/{eid}/guests", {"guests": [{"name": n, "email": f"{n.lower()}@x.com"} for n in names]})
check(call(f"/api/events/{eid}/santa", {"budget": "$20"}).get("_status") == 400, "santa refused before launch (not Gus's event)")
call(f"/api/events/{eid}/launch", {}); time.sleep(2)
for n in names:
    post("/control/email", {"from": f"{n} <{n.lower()}@x.com>", "text": "I'm in! Count me coming."})
agent.tick(0)
sent = fake()["sent"]
cal = [m for m in sent if "calendar.google.com" in m.get("text", "")]
check(len(cal) == 4, f"each confirmed guest got calendar links ({len(cal)})")
post("/control/email", {"from": "Ann <ann@x.com>", "text": "Still coming, so excited"}); agent.tick(0)
check(len([m for m in fake()["sent"] if "calendar.google.com" in m.get("text", "")]) == 4, "calendar sent only once")

# Secret Santa
check(call(f"/api/events/{eid}/santa", {"budget": "$20", "note": "Open after dinner"}).get("ok"), "santa drawn")
st = santa.state(store.event_by_id(eid)); pairs = {int(a): b for a, b in st["pairs"].items()}
check(len(pairs) == 4 and all(a != b for a, b in pairs.items()) and sorted(pairs.values()) == sorted(pairs), "valid draw, nobody draws themselves")
msgs = [m for m in fake()["sent"] if "You're buying a gift for" in m.get("text", "")]
check(len(msgs) == 4 and all("$20" in m["text"] for m in msgs), "everyone told privately with budget")
gs = {g["name"]: g for g in store.guests(eid)}
check(len(st["told"]) == 4, "told list complete")
check(call(f"/api/events/{eid}/santa", {}).get("_status") == 400, "can't draw twice")
ann = gs["Ann"]; giver = next(a for a, b in pairs.items() if b == ann["id"]); giver_email = store.guest_by_id(giver)["email"]
post("/control/email", {"from": "Ann <ann@x.com>", "text": "My wishlist is a red scarf"}); agent.tick(0)
psst = [m for m in fake()["sent"] if "Psst" in m.get("text", "")]
check(psst and psst[-1].get("to") == giver_email and "red scarf" in psst[-1]["text"], "wishlist passed quietly to Ann's Santa only")
f = uncle.facts_for(store.event_by_id(eid), store.guest_by_id(giver))
check(f["secret_santa"]["you_are_buying_for"] == "Ann" and "red scarf" in f["secret_santa"]["their_wishlist"], "giver's facts know their giftee")
check("secret_santa" not in uncle.facts_for(store.event_by_id(eid), None), "group facts carry no santa info")
sm = call("/api/state")["santa"]; check(sm["drawn"] and len(sm["players"]) == 4, "dashboard santa summary")
check(call(f"/api/events/{eid}/santa/reset", {}).get("ok") and not santa.state(store.event_by_id(eid)), "reset")

# cooking plan removed
check(call(f"/api/events/{eid}/cooking", {"dishes": "Jollof rice", "serve_at": "19:00"}).get("_status") == 404, "cooking plan is gone")
check("cooking" not in call("/api/state"), "no cooking in state")
check(call("/api/state")["serve_default"] == "19:00", "serve time defaults to an hour after start")
# food plan
check(call(f"/api/events/{eid}/food", {"food": "out"}).get("ok") and call("/api/state")["event"]["food"] == "out", "switch to eating out")
f = uncle.facts_for(store.event_by_id(eid), None); check("eating out" in f.get("food", "").lower() and "food" not in [k for k in f if k == "food_plan"], "facts say eating out")
from gather import llm
captured = []
orig = llm.uncle_says; llm.uncle_says = lambda t: captured.append(t) or "x"
llm.write_invitation(f, "Ann", None); llm.uncle_says = orig
check("Don't ask them to bring food" in captured[0] and "what they could bring" not in captured[0], "eating-out invitations don't ask for dishes")
captured.clear(); llm.uncle_says = lambda t: captured.append(t) or "x"
llm.write_invitation(uncle.facts_for({**store.event_by_id(eid), "food": "home"}, None), "Ann", None); llm.uncle_says = orig
check("what they could bring" in captured[0], "home cooking invitations do ask")
call(f"/api/events/{eid}/food", {"food": "home"})
e9 = call("/api/events", {"type": "dinner", "name": "Out", "date_iso": "2027-01-01", "food": "catered"})["id"]
check(store.event_by_id(e9)["food"] == "catered", "food choice saved from the form")
# budget
check(call(f"/api/events/{eid}/budget/total", {"total": "₦250,000"}).get("ok"), "set budget")
check(call(f"/api/events/{eid}/budget/add", {"what": "Turkey", "amount": "40,000", "category": "food"}).get("ok"), "add expense")
call(f"/api/events/{eid}/budget/add", {"what": "Wine", "amount": "₦15000.50", "category": "drinks"})
check(call(f"/api/events/{eid}/budget/add", {"what": "", "amount": "5"}).get("_status") == 400, "needs a description")
check(call(f"/api/events/{eid}/budget/add", {"what": "x", "amount": "abc"}).get("_status") == 400, "needs an amount")
b = call("/api/state")["budget"]
check(b["currency"] == "₦" and b["total"] == 250000 and b["spent"] == 55000.5 and b["left"] == 194999.5, "totals right")
check(b["by_category"] == {"food": 40000, "drinks": 15000.5} and b["people"] == 5, "by category, people incl. host")
call(f"/api/events/{eid}/budget/remove", {"id": b["items"][0]["id"]})
check(call("/api/state")["budget"]["spent"] == 40000, "remove expense")
# food & shopping plan
call(f"/api/events/{eid}/budget/total", {"total": "$200"})
check(call(f"/api/events/{eid}/budget/plan", {"people": "", "wishes": "Jollof is a must"}).get("ok"), "plan made")
fp = call("/api/state")["food_plan"]; st0 = call("/api/state")
check(fp["made_for"]["people"] == st0["expected"] and fp["per_head"] == round(200 / st0["expected"], 2), "planned for the expected headcount, per head right")
check(len(fp["shopping"]) == 3 and fp["estimate"] == 110 and fp["within"] and fp["menu"][1]["for"] == "vegetarian", "list parsed, bad item dropped, estimate within budget")
plan_prompt = [l for l in fake()["llm"] if "planning the food and shopping" in l][-1]
check("Jollof is a must" in plan_prompt and '\\"currency\\": \\"$\\"' in plan_prompt or '"currency": "$"' in plan_prompt.replace('\\"', '"'), "wishes and currency passed as data")
rice = fp["shopping"][0]["id"]
check(call(f"/api/events/{eid}/budget/shop", {"id": rice, "bought": True, "actual": "55"}).get("ok"), "tick bought with actual price")
st1 = call("/api/state")
check(st1["budget"]["spent"] == 40055 and any(e.get("from_list") == rice for e in st1["budget"]["items"]), "bought item logged as spending")
tom = fp["shopping"][1]["id"]; call(f"/api/events/{eid}/budget/shop", {"id": tom, "bought": True, "actual": ""})
check(call("/api/state")["budget"]["spent"] == 40085, "blank price uses the estimate")
call(f"/api/events/{eid}/budget/shop", {"id": rice, "bought": False})
check(call("/api/state")["budget"]["spent"] == 40030 and call("/api/state")["food_plan"]["bought_count"] == 1, "un-tick removes the spending")
sitem = next(e for e in call("/api/state")["budget"]["items"] if e.get("from_list") == tom)
call(f"/api/events/{eid}/budget/remove", {"id": sitem["id"]})
check(call("/api/state")["food_plan"]["bought_count"] == 0, "deleting the spending un-ticks the list")
check(call(f"/api/events/{eid}/budget/plan", {"people": "0"}).get("_status") == 400, "bad headcount refused")
store.add_guest(eid, "Late Larry", "larry@x.com")
check(any("now expecting" in c for c in call("/api/state")["food_plan"]["changed"]), "plan notices headcount change")
check("budget" not in uncle.facts_for(store.event_by_id(eid), store.guest_by_email(eid, "ann@x.com")), "budget never in guest facts")

# photos
r = call(f"/api/events/{eid}/photos/ask", {}); check(r["asked"] == 4, "asked 4 guests for photos")
check(call(f"/api/events/{eid}/photos/ask", {})["asked"] == 0, "not asked twice")
post("/control/email", {"from": "Bo <bo@x.com>", "text": "Here you go!", "attachments": [
    {"attachment_id": "att1", "filename": "a.png", "content_type": "image/png", "size": 70},
    {"attachment_id": "att2", "filename": "doc.pdf", "content_type": "application/pdf", "size": 70}]})
agent.tick(0)
ps = call("/api/state")["photos"]
check(len(ps["email"]) == 1 and ps["email"][0]["guest"] == "Bo", "image saved, pdf ignored")
check(any("1 photo" in m.get("text", "") for m in fake()["sent"]), "thank-you sent")
img = urllib.request.urlopen(f"{D}/photos/{eid}/{ps['email'][0]['file']}?key=k").read()
check(img[:4] == b"\x89PNG", "photo served on dashboard")
try:
    urllib.request.urlopen(f"{D}/photos/{eid}/{ps['email'][0]['file']}?key=bad"); check(False, "photo needs key")
except urllib.error.HTTPError as e: check(e.code == 401, "photo needs key")
check(call(f"/photos/{eid}/..%2Fgather.db").get("_status") == 404, "no path tricks")
z = urllib.request.urlopen(f"{D}/api/events/{eid}/photos.zip?key=k").read(); check(z[:2] == b"PK", "zip download")
# telegram photo -> copied into group
grp = {"id": -100500, "type": "supergroup", "title": "Xmas crew"}
post("/control/tgraw", {"message": {"message_id": 1, "chat": grp, "from": {"id": 9}, "text": "/connect " + store.event_by_id(eid)["host_code"]}})
agent.tick(0)
bo = store.guest_by_email(eid, "bo@x.com"); store.update_guest(bo["id"], telegram_chat_id="777", preferred_channel="telegram")
post("/control/tgraw", {"message": {"message_id": 55, "chat": {"id": 777, "type": "private"}, "from": {"id": 777}, "photo": [{"file_id": "F"}]}})
agent.tick(0)
cm = [c for c in fake()["tg_calls"] if c["method"] == "copyMessage"]
check(cm and str(cm[0]["chat_id"]) == "-100500" and cm[0]["from_chat_id"] == 777 and cm[0]["message_id"] == 55, "Telegram photo copied into the group")
check(call("/api/state")["photos"]["telegram"] == 1, "telegram photo counted")

# gate rules
p = Policy({"inbox": "uncle-gather@agentmail.to", "emails": ["a@x.com"], "host_code": "ABC", "groups": ["-100500"]})
check(p.check("agentmail", "GET", "/v0/inboxes/uncle-gather%40agentmail.to/messages/m1/attachments/a1", None, None).allowed, "gate: read own attachment")
check(not p.check("agentmail", "GET", "/v0/inboxes/other%40x.com/messages/m1/attachments/a1", None, None).allowed, "gate: other inbox attachment blocked")
check(not p.check("agentmail", "DELETE", "/v0/inboxes/uncle-gather%40agentmail.to/messages/m1/attachments/a1", None, None).allowed, "gate: no deleting")
check(p.check("telegram", "POST", "copyMessage", None, {"chat_id": "-100500", "from_chat_id": 777, "message_id": 5}).allowed, "gate: copy photo to connected group")
check(not p.check("telegram", "POST", "copyMessage", None, {"chat_id": "-999", "from_chat_id": 777, "message_id": 5}).allowed, "gate: unknown group blocked")
check(not p.check("telegram", "POST", "copyMessage", None, {"chat_id": "-100500", "from_chat_id": -5, "message_id": 5}).allowed, "gate: copying from other groups blocked")
check(not p.check("telegram", "POST", "copyMessage", None, {"chat_id": "-100500", "from_chat_id": 7, "message_id": 5, "caption": "x"}).allowed, "gate: no extra fields")

# pages render
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    b = pw.chromium.launch(); pg = b.new_page(viewport={"width": 1440, "height": 950})
    errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    for name in ["santa", "budget", "photos", "guests"]:
        pg.goto(f"{D}/?key=k#{name}"); pg.wait_for_timeout(900); pg.screenshot(path=f"/tmp/x_{name}.png", full_page=True)
    r2 = call(f"/api/events/{eid}/santa", {"budget": "$20"}); check(r2.get("ok"), "redraw after reset: " + str(r2))
    pg.goto(f"{D}/?key=k#santa"); pg.reload(); pg.wait_for_timeout(1200); pg.screenshot(path="/tmp/x_santa2.png", full_page=True)
    check(pg.locator("text=Peek at the pairs").count() == 1, "drawn view shows host tools")
    check(not errs, "no JS errors: " + "; ".join(errs[:3]))
    b.close()
print("\nFAILED:" if fails else "\nALL PASSED", fails)
