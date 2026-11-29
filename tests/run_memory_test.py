"""Pinecone memory across two events, against fake2.py (not shipped)."""
import os as _os
ROOT = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))  # the project folder
import json, os, subprocess, sys, urllib.request
G = "http://127.0.0.1:8770"
os.environ.update({"AGENTMAIL_GATEWAY": G+"/am", "TELEGRAM_GATEWAY": G+"/tg", "OPENROUTER_GATEWAY": G+"/or",
    "OPENROUTER_CHAT_PATH": "/v1/chat/completions", "AGENTMAIL_INBOX": "uncle-gather@agentmail.to",
    "DASHBOARD_KEY": "k", "FOLLOWUP_AFTER_MINUTES": "999", "PINECONE_GATEWAY": G+os.environ.get("PCPATH","/pc"), "PINECONE_INDEX": os.environ.get("PCINDEX",""), "PINECONE_TEXT_FIELD": os.environ.get("PCFIELD","text")})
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
agent.invite_all()
check(not any("Welcome back" in s["text"] for s in state()["sent"]), "event 1: no memories yet, normal invitation")
post("/control/email", {"from": "Tunmise <host@example.com>", "text": "I'm in! I'm vegetarian and I'll bring puff-puff."})
agent.tick(0)
st = state()
check(len(st["pc_docs"]) == 1 and "vegetarian" in json.dumps(st["pc_docs"][0]) and "puff-puff" in json.dumps(st["pc_docs"][0]),
      "memory saved: vegetarian + puff-puff")
check(st["pc_docs"][0]["guest_key"] == "email:host@example.com", "memory keyed to the guest's email")
check(all(h.get("X-Pinecone-Api-Version") in ("2026-07", "2025-04") for h in st["pc_headers"]), "Pinecone API version header sent")
check(not any("Api-Key" in h for h in st["pc_headers"]), "no Pinecone API key sent from the Sprite")

# event 2, same guest
ev2 = json.load(open("event.example.json"))
ev2["event"]["name"] = "New Year's Eve Party"
json.dump(ev2, open("/tmp/ev2.json", "w"))
out = subprocess.run([sys.executable, "-m", "scripts.setup_event", "/tmp/ev2.json", "--new"], capture_output=True, text=True)
check("Created" in out.stdout, "second event created")
agent.invite_all()
inv = [s for s in state()["sent"] if s.get("to") == "host@example.com" and s["type"] == "send"]
check("Welcome back" in inv[-1]["text"], "event 2 invitation uses memory ('Still vegetarian?')")
post("/control/email", {"from": "Tunmise <host@example.com>", "text": "I'm coming! What's the dress code?"})
agent.tick(0)
rep = [s for s in state()["sent"] if s["type"] == "reply"][-1]["text"]
check("REMEMBERED:At Christmas Dinner" in rep, "event 2 reply draws on Christmas Dinner memory")
check(not any("Friend Two" in json.dumps(d) for d in state()["pc_docs"]), "no memory about silent guests")

# memory off: no gateway -> no errors, no calls
os.environ["PINECONE_GATEWAY"] = ""
from gather import memory
check(memory.recall(store.current_event(), store.guests(store.current_event()["id"])[0], "x") == [], "memory off when not configured")
print("\nALL PASSED" if not fails else f"{len(fails)} FAILED: {fails}")
