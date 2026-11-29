"""Dietary needs vs food wishes vs corrections, and a potluck clash Gus sorts out on his own."""
import os as _os
ROOT = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))  # the project folder
import json, os, sys, threading, time, urllib.request
G = "http://127.0.0.1:8770"; D = "http://127.0.0.1:8793"
os.environ.update({"AGENTMAIL_GATEWAY": G + "/am", "TELEGRAM_GATEWAY": G + "/tg", "OPENROUTER_GATEWAY": G + "/or",
    "OPENROUTER_CHAT_PATH": "/v1/chat/completions", "AGENTMAIL_INBOX": "uncle-gather@agentmail.to", "HOST_NAME": "Helen",
    "DASHBOARD_KEY": "k", "DASHBOARD_PORT": "8793", "FOLLOWUP_AFTER_MINUTES": "999", "TELEGRAM_BOT_USERNAME": "unclegather_bot"})
sys.path.insert(0, ROOT); os.chdir(ROOT)
if os.path.exists("gather.db"): os.remove("gather.db")
from gather import agent, dashboard, diet, store
store.init()
threading.Thread(target=dashboard.serve, daemon=True).start(); time.sleep(0.5)

fails = []
def check(c, l):
    print(("PASS " if c else "FAIL ") + l)
    if not c: fails.append(l)
def call(p, b=None):
    r = urllib.request.Request(D + p + ("&" if "?" in p else "?") + "key=k", data=None if b is None else json.dumps(b).encode(),
                               headers={"Content-Type": "application/json"}, method="GET" if b is None else "POST")
    return json.loads(urllib.request.urlopen(r).read())
def post(p, b): urllib.request.urlopen(urllib.request.Request(G + p, data=json.dumps(b).encode(), headers={"Content-Type": "application/json"}))
def fake(): return json.loads(urllib.request.urlopen(G + "/control/state").read())
def email(frm, text): post("/control/email", {"from": frm, "text": text}); agent.tick()
def g(name): return next(x for x in store.guests(eid) if x["name"] == name)

# ---- the safety net on its own ----
needs, wishes = diet.split(["chicken", "chips", "Peanut allergy", "halal", "no pork", "egg fried rice"])
check(needs == ["peanut allergy", "halal", "no pork"] and wishes == ["chicken", "chips", "egg fried rice"], "liked foods never count as restrictions")
check(diet.same("nuts", "nut allergy") and diet.same("vegetarian", "vegetarian") and not diet.same("vegan", "vegetarian"), "corrections match the recorded item")

eid = call("/api/events", {"name": "Friendsgiving", "type": "dinner", "date_iso": "2026-12-24", "time": "7:00 PM",
                           "location": "Helen's", "food": "home", "budget": "$200"})["id"]
call(f"/api/events/{eid}/guests", {"guests": [
    {"name": "Ada", "email": "ada@x.com"}, {"name": "Bayo", "email": "bayo@x.com"}, {"name": "Kofi", "email": "kofi@x.com"},
    {"name": "Dami", "email": "dami@x.com"}, {"name": "Efe", "email": "efe@x.com"}, {"name": "Femi", "email": "femi@x.com"}]})
call(f"/api/events/{eid}/launch", {}); time.sleep(2.5)

# ---- 1. a preference is not a restriction ----
email("Dami <dami@x.com>", "I'm coming! I'd love chicken and chips.")
check(g("Dami")["dietary"] == [] and g("Dami")["likes"] == ["chicken", "chips"], "'I'd love chicken and chips' is a wish, not a dietary need")
# ---- 2. an allergy is a restriction ----
email("Efe <efe@x.com>", "I'm coming, but I'm allergic to peanuts.")
check(g("Efe")["dietary"] == ["peanut allergy"] and g("Efe")["likes"] == [], "'allergic to peanuts' is recorded as a dietary need")
# ---- 3. a correction updates the record ----
email("Femi <femi@x.com>", "I'm coming! I'm vegetarian.")
check(g("Femi")["dietary"] == ["vegetarian"], "vegetarian recorded")
email("Femi <femi@x.com>", "Sorry, correction: I'm actually not vegetarian, I got mixed up.")
check(g("Femi")["dietary"] == [], "a correction removes the wrong item")
check(any("corrected their dietary needs: removed vegetarian" in a["text"] for a in store.recent_activity(80)), "the host sees the correction in the feed")
s = call(f"/api/state?event={eid}")
dami = next(x for x in s["guests"] if x["name"] == "Dami")
check(dami["likes"] == ["chicken", "chips"] and "chicken" not in s["dietary"], "dashboard: wishes shown apart from dietary needs")
call(f"/api/events/{eid}/budget/plan", {})
plan = json.loads(store.get_kv(f"plan:{eid}") or "{}")
check("Guests would love: chicken, chips" in json.dumps(plan), "the food planner hears what guests would love")

# ---- old records get cleaned up ----
bad = store.add_guest(eid, "Old Record", "old@x.com"); store.update_guest(bad, dietary=["chicken", "chips", "vegetarian"])
with store.db() as c: c.execute("DELETE FROM kv WHERE key='diet_split_v1'")
store.init()
old = store.guest_by_id(bad)
check(old["dietary"] == ["vegetarian"] and old["likes"] == ["chicken", "chips"], "upgrade moves liked foods out of old dietary records")

# ---- 4. a potluck clash Gus sorts out without the host ----
email("Ada <ada@x.com>", "I'm coming, bringing drinks.")
email("Bayo <bayo@x.com>", "Coming! bringing soda.")
code = g("Kofi")["invite_code"]
post("/control/tg", {"chat_id": 901, "name": "Kofi", "text": f"/start {code}"}); agent.tick()
post("/control/tg", {"chat_id": 901, "name": "Kofi", "text": "I'm coming, bringing juice."}); agent.tick()
tg_to_kofi = [m for m in fake()["tg_sent"] if str(m.get("chat_id")) == "901"]
suggested = any("Kofi's juice makes 3 drinks; suggested dessert" in a["text"] for a in store.recent_activity(80))
check(g("Kofi")["bringing"] == "juice" and suggested and len(tg_to_kofi) >= 3,
      "third drinks offer on Telegram: Gus replies, then suggests dessert on Telegram")
before = call(f"/api/state?event={eid}")["food"]
check(any(i["item"] == "juice" for i in before.get("drinks", [])), "menu before: juice under drinks")
post("/control/tg", {"chat_id": 901, "name": "Kofi", "text": "Sure, I'll bring cake instead."}); agent.tick()
check(g("Kofi")["bringing"] == "cake" and g("Kofi")["bring_category"] == "dessert", "Kofi's reply switches him to cake (dessert)")
s = call(f"/api/state?event={eid}")
check(any(i["item"] == "cake" and i["who"] == "Kofi" for i in s["food"].get("dessert", []))
      and not any(i["item"] == "juice" for i in s["food"].get("drinks", [])), "menu after: cake under dessert, juice gone")
check(s["potluck_sorted"] == 1, "Food page counts 1 clash sorted for the host")
check(any(a["text"].startswith("Potluck sorted: Kofi swapped juice for cake (dessert)") for a in s["activity"]), "host's feed: 'Potluck sorted… nothing for you to do'")
check(not [f for f in s["flags"] if "Kofi" in (f.get("guest") or "")], "nothing landed in Needs you: the host never stepped in")
print("\nALL PASS" if not fails else f"\nFAILED: {fails}")
