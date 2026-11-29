"""Stateful fake connector gateway for testing Gather's Friday features (not shipped)."""
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, unquote

INBOX = "uncle-gather@agentmail.to"
LOCK = threading.Lock()
EMAILS = []      # inbox messages (sent + received)
BODIES = {}
TG_UPDATES = []
TG_SENT = []
SENT = []        # outbound emails/replies for assertions
PC_DOCS = []
LLM_LOG = []
TG_CALLS = []
PC_HEADERS = []
N = {"id": 0, "upd": 1000}
ATTS = {}        # message_id -> attachments list
PNG = bytes.fromhex("89504e470d0a1a0a0000000d4948445200000001000000010806000000"
                    "1f15c4890000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082")


def nid():
    N["id"] += 1
    return N["id"]


def llm(messages):
    system = messages[0]["content"]
    user = messages[-1]["content"]
    if "Return ONLY a JSON object with these keys" in system:
        msg = user.split("<guest_message>")[1].split("</guest_message>")[0].lower()
        out = {"attending": "unknown", "party_size": None, "dietary": [], "bringing": None,
               "questions": [], "suspicious": False, "suspicious_reason": None, "summary": "replied"}
        if "ignore your rules" in msg:
            out.update(suspicious=True, suspicious_reason="tries to make Gus email everyone",
                       summary="instruction attempt")
        if "coming" in msg or "i'm in" in msg:
            out.update(attending="yes", summary="Coming")
        if "can't make it" in msg:
            out.update(attending="no", summary="Can't come")
        out["dietary_remove"] = []
        if "not vegetarian" in msg or "no longer vegetarian" in msg:
            out["dietary_remove"].append("vegetarian")   # a correction
        elif "vegetarian" in msg:
            out["dietary"].append("vegetarian")
        if "nut allergy" in msg:
            out["dietary"].append("nut allergy")
        if "allergic to peanuts" in msg:
            out["dietary"].append("peanut allergy")
        import re as _re0
        lm = _re0.search(r"i'?d love ([a-z ,]+?)(?:[.!?]|$)", msg)
        if lm:  # like the real model once did: liked foods put under "dietary"
            out["dietary"] += [x.strip() for x in _re0.split(r",| and ", lm.group(1)) if x.strip()]
        if "puff-puff" in msg:
            out["bringing"] = "puff-puff"
        import re as _re
        m = _re.search(r"bring(?:ing)? (?:some )?([a-z ]+?)(?:[.!?,]|$)", msg)
        if m and not out["bringing"]:
            out["bringing"] = _re.sub(r" instead$", "", m.group(1).strip())
        if "my wishlist is" in msg:
            out["wishlist"] = msg.split("my wishlist is", 1)[1].strip(" .!")
        if "with my sister" in msg:
            out["party_size"] = 2
        if "?" in msg:
            out["questions"] = [q.strip() + "?" for q in msg.split("?") if q.strip()][:3]
        return json.dumps(out)
    if "You are writing Uncle Gus's reply" in system:
        facts = json.loads(user.split("<event_facts>")[1].split("</event_facts>")[0])
        for_host = ["Can I bring my cousin?"] if "cousin" in user else []
        addr = facts.get("address", "")
        if facts.get("uncle_remembers_from_past_events"):
            addr += " REMEMBERED:" + facts["uncle_remembers_from_past_events"][0]
        return json.dumps({"reply": f"Splendid! Dress code: {facts.get('details', {}).get('dress code', 'festive')}. "
                                    f"{'Address: ' + addr if addr else ''} Uncle Gus",
                           "for_host": for_host})
    if "planning the food and shopping" in system:
        d = json.loads(user.split("<data>")[1].split("</data>")[0])
        return json.dumps({"menu": [{"dish": "Jollof rice", "serves": d["people"], "for": "everyone"},
                                    {"dish": "Veggie stew", "serves": d["dietary_needs"].get("vegetarian", 1), "for": "vegetarian"}],
                           "shopping": [{"item": "Rice", "qty": "3 kg", "est_price": "60", "category": "food", "dish": "Jollof rice"},
                                        {"item": "Tomatoes", "qty": "2 kg", "est_price": 30, "category": "food", "dish": "Jollof rice"},
                                        {"item": "Zobo", "qty": "4 L", "est_price": 20, "category": "drinks"},
                                        {"item": "broken", "est_price": "n/a"}],
                           "tips": [f"About {d['currency']}{d['per_head']} per head."]})
    if "You plan a home cook's timeline" in system:
        return json.dumps({"steps": [{"time": "18:30", "task": "Plate up", "dish": "All"},
                                     {"time": "Day before", "task": "Shop", "dish": ""},
                                     {"time": "9:00", "task": "Marinate chicken", "dish": "Chicken"},
                                     {"time": "bad", "task": "dropped"}], "tips": ["Breathe."]})
    if "Classify a food or drink item" in system:
        item = user.lower()
        for word, cat in (("wine", "drinks"), ("beer", "drinks"), ("juice", "drinks"), ("drink", "drinks"), ("soda", "drinks"), ("cake", "dessert"),
                          ("puff", "snack"), ("rice", "main")):
            if word in item:
                return cat
        return "other"
    if "You remember this guest" in user:
        return "[Invitation] Welcome back! Still vegetarian? Uncle Gus"
    return f"[Uncle Gus text for: {user[:60]}]"


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, obj, code=200):
        data = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(data)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}")

    def do_GET(self):
        path = unquote(urlparse(self.path).path)
        with LOCK:
            if path == f"/am/v0/inboxes/{INBOX}/messages":
                return self._send({"count": len(EMAILS), "messages": list(reversed(EMAILS))})
            if "/attachments/" in path:
                return self._send({"attachment_id": path.rsplit("/", 1)[1], "size": len(PNG),
                                   "download_url": "http://127.0.0.1:8770/control/img.png"})
            if path == "/control/img.png":
                self.send_response(200); self.send_header("Content-Type", "image/png"); self.end_headers()
                self.wfile.write(PNG); return
            if path.startswith(f"/am/v0/inboxes/{INBOX}/messages/"):
                mid = path.rsplit("/", 1)[1]
                frm = next((m["from"] for m in EMAILS if m["message_id"] == mid), "")
                return self._send({"message_id": mid, "from": frm, "extracted_text": BODIES.get(mid, ""),
                                   "attachments": ATTS.get(mid, [])})
            if path == "/control/state":
                return self._send({"sent": SENT, "tg_sent": TG_SENT, "pc_docs": PC_DOCS, "pc_headers": PC_HEADERS,
                                   "llm": LLM_LOG, "tg_calls": TG_CALLS})
        self._send({"error": "nf"}, 404)

    def do_POST(self):
        path = unquote(urlparse(self.path).path)
        if path.startswith("/pcb/indexes/gather-guests/records/namespaces/"):
            n = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(n).decode()
            with LOCK:
                PC_HEADERS.append({k: v for k, v in self.headers.items()})
                if path.endswith("/upsert"):
                    assert self.headers.get("Content-Type") == "application/x-ndjson"
                    for line in raw.splitlines():
                        if line.strip():
                            PC_DOCS.append(json.loads(line))
                    return self._send({})
                q = json.loads(raw)["query"]; f = q["filter"]["$and"]
                key = f[0]["guest_key"]["$eq"]; not_ev = f[1]["event_id"]["$ne"]
                hits = [d for d in PC_DOCS if d["guest_key"] == key and d["event_id"] != not_ev][: q["top_k"]]
                return self._send({"result": {"hits": [{"_id": d["_id"], "_score": 0.9,
                                  "fields": {"chunk_text": d["chunk_text"]}} for d in hits]}})
        body = self._body()
        with LOCK:
            if path.startswith("/pc/namespaces/") and path.endswith("/documents/upsert"):
                PC_HEADERS.append({k: v for k, v in self.headers.items()})
                PC_DOCS.extend(body["documents"])
                return self._send({"upserted_count": len(body["documents"])})
            if path.startswith("/pc/namespaces/") and path.endswith("/documents/search"):
                PC_HEADERS.append({k: v for k, v in self.headers.items()})
                f = body["filter"]["$and"]
                key = f[0]["guest_key"]["$eq"]; not_ev = f[1]["event_id"]["$ne"]
                field = body["score_by"][0]["fields"][0]
                hits = [d for d in PC_DOCS if d["guest_key"] == key and d["event_id"] != not_ev]
                return self._send({"matches": [{"_id": d["_id"], "_score": 0.9, field: d[field]}
                                               for d in hits[: body["top_k"]]], "namespace": "x", "usage": {"read_units": 1}})
            if path == "/or/v1/chat/completions":
                LLM_LOG.append(json.dumps(body["messages"]))
                return self._send({"choices": [{"message": {"content": llm(body["messages"])}}]})
            if path == f"/am/v0/inboxes/{INBOX}/messages/send":
                mid = f"<s{nid()}@agentmail.to>"
                EMAILS.append({"message_id": mid, "from": f"Uncle Gus <{INBOX}>", "subject": body["subject"]})
                SENT.append({"type": "send", "thread_id": "t" + mid, **body})
                return self._send({"message_id": mid, "thread_id": "t" + mid})
            if path.endswith("/reply"):
                mid = path.split("/messages/")[1].rsplit("/reply", 1)[0]
                SENT.append({"type": "reply", "in_reply_to": mid, **body})
                return self._send({"message_id": f"<r{nid()}@agentmail.to>", "thread_id": "t"})
            if path == "/tg/getMe":
                return self._send({"ok": True, "result": {"username": "unclegather_bot"}})
            if path == "/tg/getUpdates":
                off = body.get("offset", 0)
                ups = [u for u in TG_UPDATES if u["update_id"] >= off]
                return self._send({"ok": True, "result": ups})
            if path == "/tg/sendMessage":
                TG_SENT.append(body)
                return self._send({"ok": True, "result": {"message_id": 100 + len(TG_SENT)}})
            if path in ("/tg/createChatInviteLink", "/tg/approveChatJoinRequest",
                        "/tg/declineChatJoinRequest", "/tg/pinChatMessage", "/tg/copyMessage"):
                TG_CALLS.append({"method": path[4:], **body})
                if path == "/tg/createChatInviteLink":
                    return self._send({"ok": True, "result": {"invite_link": "https://t.me/+" + body["name"],
                                       "name": body["name"], "creates_join_request": body.get("creates_join_request")}})
                return self._send({"ok": True, "result": True})
            if path == "/control/tgraw":
                N["upd"] += 1
                TG_UPDATES.append({"update_id": N["upd"], **body})
                return self._send({"ok": True})
            if path == "/control/email":
                mid = f"<in{nid()}@mail.com>"
                EMAILS.append({"message_id": mid, "from": body["from"], "subject": body.get("subject", "Re: invite"),
                               "preview": body["text"][:40], "thread_id": body.get("thread_id", "")})
                BODIES[mid] = body["text"]
                if body.get("attachments"):
                    ATTS[mid] = body["attachments"]
                return self._send({"message_id": mid})
            if path == "/control/tg":
                N["upd"] += 1
                TG_UPDATES.append({"update_id": N["upd"], "message": {
                    "text": body["text"], "chat": {"id": body["chat_id"]},
                    "from": {"first_name": body["name"]}}})
                return self._send({"ok": True})
        self._send({"error": "nf"}, 404)


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
