import os as _os
ROOT = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))  # the project folder
import json, os, subprocess, sys, urllib.request
G = "http://127.0.0.1:8770"
os.environ.update({"AGENTMAIL_GATEWAY": G+"/am", "TELEGRAM_GATEWAY": G+"/tg", "OPENROUTER_GATEWAY": G+"/or",
    "OPENROUTER_CHAT_PATH": "/v1/chat/completions", "AGENTMAIL_INBOX": "uncle-gather@agentmail.to",
    "DASHBOARD_KEY": "k", "FOLLOWUP_AFTER_MINUTES": "999", "TELEGRAM_BOT_USERNAME": "unclegather_bot"})
sys.path.insert(0, ROOT); os.chdir(ROOT)
if os.path.exists("gather.db"): os.remove("gather.db")
def post(p, b):
    r = urllib.request.Request(G+p, data=json.dumps(b).encode(), headers={"Content-Type": "application/json"}, method="POST")
    return json.loads(urllib.request.urlopen(r).read())
def state(): return json.loads(urllib.request.urlopen(G+"/control/state").read())
fails=[]
def check(c, l):
    print(("PASS " if c else "FAIL ")+l)
    if not c: fails.append(l)
subprocess.run([sys.executable, "-m", "scripts.setup_event", "event.example.json"], capture_output=True)
from gather import agent, store
ev = store.current_event()
agent.invite_all()
GROUP = {"id": -1001, "type": "supergroup", "title": "crew"}
post("/control/tgraw", {"message": {"message_id": 1, "chat": GROUP, "from": {"id": 2, "first_name": "Helen"}, "text": f"/connect {ev['host_code']}"}})
post("/control/email", {"from": "Tunmise <host@example.com>", "text": "I'm coming and bringing white wine."})
post("/control/email", {"from": "Friend Two <friend.two@example.com>", "text": "I'm coming and bringing beer."})
agent.tick(0)
tg = [g for g in store.guests(ev["id"]) if not g["email"]][0]
store.update_guest(tg["id"], status="attending", telegram_user_id="777", group_joined=1)
n0 = len(state()["tg_sent"])
post("/control/tgraw", {"message": {"message_id": 30, "chat": GROUP, "from": {"id": 999, "first_name": "Stranger"}, "text": "I'm bringing juice"}})
post("/control/tgraw", {"message": {"message_id": 31, "chat": GROUP, "from": {"id": 777, "first_name": "Bisi"}, "text": "lol can't wait"}})
post("/control/tgraw", {"message": {"message_id": 32, "chat": GROUP, "from": {"id": 777, "first_name": "Bisi"}, "text": "I'm bringing juice!"}})
agent.tick(0)
b = store.guest_by_id(tg["id"])
check(b["bringing"] == "juice" and b["bring_category"] == "drinks", "guest's unmentioned group message recorded (juice, drinks)")
check(store.guest_by_email(ev["id"], "friend.two@example.com")["bringing"] == "beer", "email contribution recorded")
new = [m for m in state()["tg_sent"][n0:] if str(m["chat_id"]) == "-1001"]
check(len(new) == 1 and new[0].get("reply_parameters", {}).get("message_id") == 32, "one duplicate nudge, replying to the juice message")
check(any(a["kind"] == "potluck" and "suggested dessert" in a["text"] for a in store.recent_activity()), "nudge suggests the least-covered category (dessert)")
check(any(a["kind"] == "potluck" for a in store.recent_activity()), "duplicate logged on dashboard feed")
check(all("Stranger" not in a["text"] for a in store.recent_activity()), "non-guest's group message ignored")
post("/control/tgraw", {"message": {"message_id": 40, "chat": GROUP, "from": {"id": 777, "first_name": "Bisi"}, "text": "@unclegather_bot what's the dress code?"}})
agent.tick(0)
check(any("GROUP chat" in p for p in state()["llm"][-3:]), "group replies ask the model for 1-3 short sentences")
print("\nALL PASSED" if not fails else f"{len(fails)} FAILED: {fails}")
