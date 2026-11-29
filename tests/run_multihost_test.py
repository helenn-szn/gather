"""Public sign-up: several hosts, several live events at once, nothing leaks between them (not shipped)."""
import os as _os
ROOT = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))  # the project folder
import json, os, sys, threading, time, urllib.request
G = "http://127.0.0.1:8770"; D = "http://127.0.0.1:8776"
os.environ.update({"AGENTMAIL_GATEWAY": G+"/am", "TELEGRAM_GATEWAY": G+"/tg", "OPENROUTER_GATEWAY": G+"/or",
    "OPENROUTER_CHAT_PATH": "/v1/chat/completions", "AGENTMAIL_INBOX": "uncle-gather@agentmail.to", "HOST_NAME": "Helen",
    "DASHBOARD_KEY": "k", "DASHBOARD_PORT": "8776", "FOLLOWUP_AFTER_MINUTES": "999", "TELEGRAM_BOT_USERNAME": "unclegather_bot",
    "PUBLIC_SIGNUP": "1", "PINECONE_GATEWAY": G+"/pcb", "PINECONE_INDEX": "gather-guests"})
sys.path.insert(0, ROOT); os.chdir(ROOT)
if os.path.exists("gather.db"): os.remove("gather.db")
from gather import agent, dashboard, events, outbox, store
from gather.gate_policy import Policy
store.init()
threading.Thread(target=dashboard.serve, daemon=True).start(); time.sleep(0.5)

def call(p, b=None, key="k", raw=False):
    url = D + p + (("&" if "?" in p else "?") + "key=" + key if key else "")
    r = urllib.request.Request(url, data=None if b is None else json.dumps(b).encode(),
                               headers={"Content-Type": "application/json", "X-Forwarded-For": call.ip},
                               method="GET" if b is None else "POST")
    try:
        data = urllib.request.urlopen(r).read()
        return data.decode() if raw else json.loads(data)
    except urllib.error.HTTPError as e:
        body = e.read()
        try: extra = json.loads(body or b"{}")
        except ValueError: extra = {"text": body.decode()}
        return {"_status": e.code, **extra}
call.ip = "1.1.1.1"
def fake(): return json.loads(urllib.request.urlopen(G+"/control/state").read())
def post(p, b): urllib.request.urlopen(urllib.request.Request(G+p, data=json.dumps(b).encode(), headers={"Content-Type": "application/json"}))
fails = []
def check(c, l):
    print(("PASS " if c else "FAIL ")+l)
    if not c: fails.append(l)
def wait_sent(n, t=8):
    end = time.time() + t
    while time.time() < end and len([s for s in fake()["sent"] if s["type"] == "send"]) < n: time.sleep(0.2)

# ---- the public page and sign-up ----
page = call("/", key=None, raw=True)
check(isinstance(page, str) and "Start planning" in page and "/api/signup" in page, "public page served without a key")
check(call("/api/state", key=None).get("_status") == 401, "state still needs a key")
png = urllib.request.urlopen(D + "/uncle-gus-dinner.png")
check(png.status == 200 and png.headers["Content-Type"] == "image/png", "Gus's picture is public")
check(call("/api/signup", {"name": "Bot", "website": "spam.com"}, key=None).get("_status") == 400, "honeypot refused")
check(call("/api/signup", {"name": "  "}, key=None).get("_status") == 400, "name needed")
ada = call("/api/signup", {"name": "Ada"}, key=None)["key"]
bo = call("/api/signup", {"name": "Bo"}, key=None)["key"]
check(ada.startswith("g-") and ada != bo, "each visitor gets their own key")
for i in range(3): call("/api/signup", {"name": f"x{i}"}, key=None)
check(call("/api/signup", {"name": "x9"}, key=None).get("_status") == 429, "6th sign-up from one IP in a day refused")
call.ip = "2.2.2.2"
check(call("/api/signup", {"name": "Cy"}, key=None).get("key"), "another IP can still sign up")
check(call("/api/state", key="g-made-up").get("_status") == 401, "made-up key refused")
s_ada = call("/api/state", key=ada)
check(s_ada["host_name"] == "Ada" and s_ada["viewer"]["visitor"] and s_ada["events"] == [], "Ada sees her own empty space")
check(call("/api/state")["viewer"]["visitor"] is False, "owner is not a visitor")

# ---- events for two hosts ----
form = lambda n, t="dinner": {"name": n, "type": t, "date_iso": "2026-12-24", "time": "7pm", "location": "Lagos", "food": "home"}
A = call("/api/events", form("Helen's Dinner"))["id"]
call(f"/api/events/{A}/guests", {"guests": [{"name": "Tunde", "email": "tunde@x.com"}, {"name": "Sam", "email": "shared@x.com"}]})
B = call("/api/events", form("Ada's Birthday", "birthday"), key=ada)["id"]
check(store.event_by_id(B)["owner"] > 0 and store.event_by_id(B)["host_name"] == "Ada", "Ada's event is hers, signed by her name")
call(f"/api/events/{B}/guests", {"guests": [{"name": "Ike", "email": "ike@x.com"}, {"name": "Sam", "email": "shared@x.com"}]}, key=ada)
check(store.event_by_id(A)["host_code"] != store.event_by_id(B)["host_code"], "each event has its own group code")

# ---- nobody can touch someone else's event ----
check(call(f"/api/events/{B}/launch", {}, key=bo).get("_status") == 404, "Bo can't launch Ada's event")
check(call(f"/api/events/{A}/guests", {"name": "Evil", "email": "evil@x.com"}, key=ada).get("_status") == 404, "Ada can't add guests to Helen's event")
check(call(f"/api/events/{B}/remembered", key=bo).get("_status") == 404, "Bo can't read Ada's memories")
check(call(f"/api/events/{A}", {"name": "pwned", "date_iso": "2026-12-24"}, key=ada).get("_status") == 404, "Ada can't edit Helen's event")
s_bo = call(f"/api/state?event={B}", key=bo)
check(s_bo["event"] is None and s_bo["events"] == [], "Bo can't view Ada's event")
check([e["id"] for e in call("/api/state")["events"]] == [A], "Helen sees only her event")

# ---- launch both: Gus looks after both at once ----
check(call(f"/api/events/{A}/launch", {}).get("ok"), "Helen launches")
check(call(f"/api/events/{B}/launch", {}, key=ada).get("ok"), "Ada launches")
wait_sent(4)
sends = [s for s in fake()["sent"] if s["type"] == "send"]
check(sorted(s["to"] for s in sends) == ["ike@x.com", "shared@x.com", "shared@x.com", "tunde@x.com"], "all four invitations sent")
check({e["id"] for e in store.live_events()} == {A, B}, "two live events at once")
bday = [s for s in sends if "Birthday" in s["subject"]]
check(len(bday) == 2 and all("🎂" in s["subject"] or "Birthday" in s["subject"] for s in bday), "Ada's invitations are about her event")

# ---- replies find the right event ----
post("/control/email", {"from": "Ike <ike@x.com>", "text": "I'm coming! I'm vegetarian."})
shared_b = next(s for s in sends if s["to"] == "shared@x.com" and "Birthday" in s["subject"])
post("/control/email", {"from": "Sam <shared@x.com>", "text": "I'm coming, bringing jollof.", "thread_id": shared_b["thread_id"],
                        "subject": "Re: " + shared_b["subject"]})
agent.tick()
gB = {g["name"]: g for g in store.guests(B)}; gA = {g["name"]: g for g in store.guests(A)}
check(gB["Ike"]["status"] == "attending" and gB["Ike"]["dietary"] == ["vegetarian"], "Ike's reply landed in Ada's event")
check(gB["Sam"]["status"] == "attending" and gB["Sam"]["bringing"] == "jollof", "shared guest's reply routed by thread to Ada's event")
check(gA["Sam"]["status"] == "invited" and not gA["Sam"]["bringing"], "Helen's copy of the shared guest untouched")
shared_a = next(s for s in sends if s["to"] == "shared@x.com" and "Dinner" in s["subject"])
post("/control/email", {"from": "Sam <shared@x.com>", "text": "Can't make it, sorry.", "thread_id": shared_a["thread_id"],
                        "subject": "Re: " + shared_a["subject"]})
agent.tick()
check(store.guest_by_id(gA["Sam"]["id"])["status"] == "declined" and store.guest_by_id(gB["Sam"]["id"])["status"] == "attending",
      "same guest, other thread: Helen's event")
post("/control/email", {"from": "Stranger <who@x.com>", "text": "hello?"})
agent.tick()

# ---- what each host sees ----
s_ada = call("/api/state", key=ada); s_helen = call("/api/state")
ada_text = json.dumps(s_ada["activity"]) + json.dumps(s_ada["flags"])
check("tunde" not in ada_text.lower() and "Helen's Dinner" not in ada_text and "who@x.com" not in ada_text, "Ada's feed has nothing of Helen's or strangers'")
check(any("Ike" in a["text"] for a in s_ada["activity"]), "Ada's feed shows her guests")
check(not any("Ike" in a["text"] for a in s_helen["activity"]), "Helen's feed doesn't show Ada's guests")
check(any("who@x.com" in a["text"] for a in s_helen["activity"]), "Helen (owner) sees ignored strangers")
check("recent_blocks" not in (s_ada.get("gate") or {}), "visitors don't get the gate's details")
check(s_ada["event"]["id"] == B and s_ada["counts"]["attending"] == 2, "Ada's dashboard shows her RSVPs")

# ---- memory stays per host ----
ns = {h.get("path", "") for h in []}
docs = fake()["pc_docs"]
check(any(d["event_id"] == str(B) for d in docs), "memories saved for Ada's guests")
reqs = json.dumps(fake()["pc_headers"])
# namespaces are in the request path; check via store of urls in the fake isn't kept, so check memory._ns directly
from gather import memory
check(memory._ns(store.event_by_id(B)).endswith(f"-host{store.event_by_id(B)['owner']}") and memory._ns(store.event_by_id(A)) == memory._ns({"owner": 0}),
      "each host's memories in their own namespace")

# ---- gate gets every live event ----
pb = events.gate_policy_body()
check(set(pb["emails"]) == {"tunde@x.com", "shared@x.com", "ike@x.com"}, "gate allowlist = all live guests")
check(set(pb["host_codes"]) == {store.event_by_id(A)["host_code"], store.event_by_id(B)["host_code"]}, "gate knows both group codes")
check(pb["themes"]["ike@x.com"] == "birthday" and pb["themes"]["tunde@x.com"] == "dinner", "email theme per guest")
pol = Policy({"inbox": "uncle-gather@agentmail.to", **pb})
pol.observe_updates({"result": [{"message": {"text": "/connect " + store.event_by_id(B)["host_code"], "chat": {"id": -500, "type": "group"}}}]})
check("-500" in pol.groups, "gate unlocks a visitor's group with their code")
d = pol.check("agentmail", "POST", "/v0/inboxes/uncle-gather@agentmail.to/messages/send", None, {"to": "ike@x.com", "subject": "s", "text": "hi"})
check(d.allowed and d.addr == "ike@x.com", "gate allows a visitor's guest and knows who it's for")
old = Policy({"inbox": "uncle-gather@agentmail.to", "emails": ["a@x.com"], "host_code": "ABC123"})
old.observe_updates({"result": [{"message": {"text": "/connect abc123", "chat": {"id": -7, "type": "group"}}}]})
check("-7" in old.groups, "older gate.json with one code still works")

# ---- Telegram: each host's group goes to their event ----
post("/control/tgraw", {"message": {"text": "/connect " + store.event_by_id(B)["host_code"], "chat": {"id": -500, "type": "group", "title": "Ada party"}, "from": {"id": 1}}})
agent.tick()
check((store.get_kv(f"group:{B}") or "").find("-500") > 0 and not store.get_kv(f"group:{A}"), "visitor's group connected to her event only")
post("/control/tgraw", {"message": {"text": "/connect WRONG1", "chat": {"id": -501, "type": "group", "title": "x"}, "from": {"id": 1}}})
agent.tick()
check(not any("-501" in (store.get_kv(f"group:{e}") or "") for e in (A, B)), "wrong code connects nothing")

# ---- limits ----
many = [{"name": f"G{i}", "email": f"g{i}@x.com"} for i in range(40)]
r = call(f"/api/events/{B}/guests", {"guests": many}, key=ada)
check(len(store.guests(B)) == 30 and any("up to 30" in p for p in r["problems"]), "visitor capped at 30 guests")
for i in range(9): call("/api/events", form(f"More{i}"), key=ada)
check("up to 10 events" in call("/api/events", form("Eleven"), key=ada).get("error", ""), "visitor capped at 10 events")
r = call(f"/api/events/{A}/guests", {"guests": many})
check(len(store.guests(A)) == 42, "owner has no guest cap")
cy = call("/api/signup", {"name": "Cy2"}, key=None)["key"]
for i in range(10):
    e = call("/api/events", form(f"C{i}"), key=cy)["id"]
    call(f"/api/events/{e}/guests", {"name": "Z", "email": f"z{i}@x.com"}, key=cy)
    res = call(f"/api/events/{e}/launch", {}, key=cy)
check(res.get("ok"), "10 launches a day allowed")
store.update_event(e, status="draft")
check("10 events a day" in call(f"/api/events/{e}/launch", {}, key=cy).get("error", ""), "11th launch in a day refused")
for _ in range(20): dashboard._ai_allowed({"id": 999, "owner": False})
check(not dashboard._ai_allowed({"id": 999, "owner": False}) and dashboard._ai_allowed({"id": 0, "owner": True}), "AI plans rate-limited for visitors only")

# ---- pausing a misused event ----
events.pause(B)
check(B not in {e["id"] for e in store.live_events()}, "paused event leaves the live list")
check(not outbox.send_to_guest(gB["Ike"]["id"], "hi", kind="test"), "Gus can't message a paused event's guests")
check("ike@x.com" not in events.gate_policy_body()["emails"], "paused event's guests drop off the gate list")
check(call(f"/api/events/{B}/switch", {}, key=ada).get("ok") and B in {e["id"] for e in store.live_events()}, "host can resume")

# ---- flags can't be resolved across hosts ----
with store.for_event(A):
    store.flag("question", "Helen-only question")
fid = store.open_flags([A], False)[0]["id"]
check(call(f"/api/flags/{fid}/resolve", {}, key=ada).get("_status") == 404, "Ada can't resolve Helen's flag")
check(call(f"/api/flags/{fid}/resolve", {}).get("ok"), "Helen can")

# ---- migration from one active event ----
os.remove("gather.db"); store.init()
x = store.create_event({"name": "Old1", "status": "live"}); y = store.create_event({"name": "Old2", "status": "live"})
store.set_active_event(x); store.set_kv("multi_live", "")
with store.db() as c: c.execute("DELETE FROM kv WHERE key='multi_live'")
store.init()
check(store.event_by_id(x)["status"] == "live" and store.event_by_id(y)["status"] == "paused", "upgrade keeps only the active event live")

html = open("gather/dashboard.html").read()
check("Copy my link" in html and 'event: S.event.id' in html and "Resume" in html, "dashboard: visitor banner, announce per event, resume")
w = open("gather/welcome.html").read()
check("innerHTML" not in w and "textContent" in w, "welcome page writes errors as text")
print("\nALL PASS" if not fails else f"\nFAILED: {fails}")

# ---- coming back: cookie and device memory ----
import http.client
call.ip = "3.3.3.3"
conn = http.client.HTTPConnection("127.0.0.1", 8776)
conn.request("POST", "/api/signup", body=json.dumps({"name": "Dee"}), headers={"Content-Type": "application/json", "X-Forwarded-For": "3.3.3.3"})
r = conn.getresponse(); dee = json.loads(r.read())["key"]; ck = r.getheader("Set-Cookie") or ""
check("gather_key=" + dee in ck and "HttpOnly" in ck and "Secure" in ck, "sign-up remembers the visitor with a secure cookie")
conn.request("GET", "/", headers={"Cookie": f"gather_key={dee}"}); r = conn.getresponse(); r.read()
check(r.status == 302 and r.getheader("Location") == "/?key=" + dee, "plain link sends a returning visitor to their own space")
conn.request("GET", "/?new", headers={"Cookie": f"gather_key={dee}"}); r = conn.getresponse(); body = r.read().decode()
check(r.status == 200 and "Start planning" in body, "/?new still shows the start page")
conn.request("GET", "/", headers={"Cookie": "gather_key=g-fake"}); r = conn.getresponse(); r.read()
check(r.status == 200, "a made-up cookie just gets the start page")
conn.request("GET", "/?key=k"); r = conn.getresponse(); r.read()
check(not r.getheader("Set-Cookie"), "owner's key is never put in a cookie")
html = open("gather/dashboard.html").read()
check('id="burger"' in html and "menu-open" in html and 'ME + "last"' in html and 'ME + "draft"' in html, "mobile menu and pick-up-where-you-left-off in the page")
print("\nALL PASS" if not fails else f"\nFAILED: {fails}")
