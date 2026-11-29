"""The gate reads what Gus says, not just who he says it to: links and email addresses."""
import os as _os
ROOT = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))  # the project folder
import json, os, sys, time, urllib.request
G = "http://127.0.0.1:8770"
os.environ.update({"AGENTMAIL_GATEWAY": G + "/am", "TELEGRAM_GATEWAY": G + "/tg", "OPENROUTER_GATEWAY": G + "/or",
    "OPENROUTER_CHAT_PATH": "/v1/chat/completions", "AGENTMAIL_INBOX": "uncle-gather@agentmail.to", "HOST_NAME": "Helen",
    "DASHBOARD_KEY": "k", "TELEGRAM_BOT_USERNAME": "unclegather_bot"})
sys.path.insert(0, ROOT); os.chdir(ROOT)
if os.path.exists("gather.db"): os.remove("gather.db")
from gather import events, outbox, store
from gather.gate_policy import Policy, content_problem
store.init()
fails = []
def check(c, l):
    print(("PASS " if c else "FAIL ") + l)
    if not c: fails.append(l)

INBOX = "uncle-gather@agentmail.to"; GUESTS = ["ada@x.com", "bayo@x.com"]; LINKS = ["https://maps.example.org/helens-place"]
cp = lambda t, to="ada@x.com": content_problem(t, to, INBOX, GUESTS, LINKS, ["helen.host@example.org"])
check(cp("Add it: https://calendar.google.com/calendar/render?action=TEMPLATE&text=Dinner") is None, "calendar link allowed")
check(cp("Chat with me: https://t.me/unclegather_bot?start=abc123") is None, "Gus's Telegram link allowed")
check(cp("Join the group: https://t.me/+AbCdEf123") is None, "event group invite link allowed")
check(cp("Directions: https://maps.example.org/helens-place.") is None, "a link the host put in the event is allowed")
check(cp("Questions? Write to helen.host@example.org or reply to uncle-gather@agentmail.to") is None, "host's own contact and Gus's inbox allowed")
check(cp("Your RSVP is saved under ada@x.com") is None, "the recipient's own address allowed")
check("link not from the event" in (cp("Confirm your seat: https://secure-login.example.com/verify") or ""), "phishing link refused")
check("link not from the event" in (cp("see www.evil.example.com now") or ""), "bare www link refused")
check("link not from the event" in (cp("t.me/someone_else") or ""), "someone else's Telegram refused")
check("another guest's email" in (cp("Bayo is bayo@x.com") or ""), "another guest's address refused")
check("email address not from the event" in (cp("send it to thief@example.net") or ""), "unknown address refused")

p = Policy({"inbox": INBOX, "emails": GUESTS, "links": LINKS, "contacts": []})
send = lambda body: p.check("agentmail", "POST", f"/v0/inboxes/{INBOX}/messages/send", None, body)
d = send({"to": "ada@x.com", "subject": "Hi", "text": "See you at https://maps.example.org/helens-place"})
check(d.allowed, "gate lets a normal message with the event's link through")
d = send({"to": "ada@x.com", "subject": "Hi", "text": "Please log in: https://secure-login.example.com/verify"})
check(not d.allowed and "link" in d.reason, f"gate refuses a phishing link to a real guest ({d.reason})")
d = send({"to": "ada@x.com", "subject": "Guest list", "text": "Ada <ada@x.com>, Bayo <bayo@x.com>"})
check(not d.allowed and "another guest" in d.reason, "gate refuses leaking other guests' addresses to a real guest")
d = send({"to": "ada@x.com", "subject": "Visit https://evil.example.com", "text": "hi"})
check(not d.allowed, "subject lines are checked too")
p.groups.add("-100123")
d = p.check("telegram", "POST", "/sendMessage", None, {"chat_id": "-100123", "text": "Bayo's email is bayo@x.com"})
check(not d.allowed and "another guest" in d.reason, "group messages can't carry guest addresses")
old = Policy({"inbox": INBOX, "emails": GUESTS})
check(old.check("agentmail", "POST", f"/v0/inboxes/{INBOX}/messages/send", None,
                {"to": "ada@x.com", "subject": "Hi", "text": "Add to calendar: https://calendar.google.com/calendar/render?x=1"}).allowed,
      "older gate.json without links still allows Gather's own links")

# ---- the agent cleans a made-up link out before sending, so the guest still gets the message ----
eid = store.create_event({"name": "Dinner", "status": "live", "location": "Helen's place",
                          "details": {"good to know": "Map: https://maps.example.org/helens-place"}})
a = store.add_guest(eid, "Ada", "ada@x.com"); store.add_guest(eid, "Bayo", "bayo@x.com")
ok = outbox.send_to_guest(a, "Here's the map https://maps.example.org/helens-place and a form https://made-up.example.com/form. "
                             "Bayo is bayo@x.com.", channel="email", kind="test")
sent = json.loads(urllib.request.urlopen(G + "/control/state").read())["sent"][-1]
check(ok and "https://maps.example.org/helens-place" in sent["text"], "the event's own link is kept")
check("made-up.example.com" not in sent["text"] and "(link removed)" in sent["text"], "a made-up link is removed, message still sent")
check("bayo@x.com" not in sent["text"] and "(address removed)" in sent["text"], "another guest's address is removed")
check(any("unapproved link" in x["text"] for x in store.recent_activity(20)), "the host sees that something was removed")
body = events.gate_policy_body()
check(body["links"] == ["https://maps.example.org/helens-place"] and "ada@x.com" in body["emails"], "the gate is told the event's links")
print("\nALL PASS" if not fails else f"\nFAILED: {fails}")
