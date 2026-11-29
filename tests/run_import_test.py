import os as _os
ROOT = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))  # the project folder
import json, os, sys, threading, time, urllib.request
D="http://127.0.0.1:8782"
os.environ.update({"AGENTMAIL_GATEWAY":"http://127.0.0.1:8770/am","TELEGRAM_GATEWAY":"http://127.0.0.1:8770/tg","OPENROUTER_GATEWAY":"http://127.0.0.1:8770/or","OPENROUTER_CHAT_PATH":"/v1/chat/completions","AGENTMAIL_INBOX":"uncle-gather@agentmail.to","HOST_NAME":"Helen","DASHBOARD_KEY":"k","DASHBOARD_PORT":"8782","TELEGRAM_BOT_USERNAME":"b","PUBLIC_SIGNUP":"1","VISITOR_GUESTS":"5"})
sys.path.insert(0,ROOT); os.chdir(ROOT)
if os.path.exists("gather.db"): os.remove("gather.db")
from gather import dashboard, store
store.init(); threading.Thread(target=dashboard.serve, daemon=True).start(); time.sleep(.5)
# test files: a spreadsheet, a Word document, an old .xls
import openpyxl, docx
os.makedirs("/tmp/imp", exist_ok=True)
wb = openpyxl.Workbook(); ws = wb.active
ws.append(["First Name", "Last Name", "Phone", "Email Address"]); ws.append(["Ada", "Obi", "0803", "ada.obi@gmail.com"])
ws.append(["Kofi", "Mensah", "", "KOFI@yahoo.com"]); ws.append(["No", "Email", "123", ""]); wb.save("/tmp/imp/guests.xlsx")
d = docx.Document(); d.add_paragraph("Guest list for Friendsgiving"); d.add_paragraph("1. Aunt Bisi - bisi@mail.com")
d.add_paragraph("• Uncle James <james.okoro@outlook.com>")
t = d.add_table(rows=2, cols=2); t.cell(0, 0).text = "Ngozi"; t.cell(0, 1).text = "ngozi@x.com"; t.cell(1, 0).text = "Femi"; t.cell(1, 1).text = "femi_ade99@x.com"
d.save("/tmp/imp/list.docx"); open("/tmp/imp/bad.xls", "wb").write(b"\xd0\xcf\x11\xe0junk")
fails=[]
def check(c,l): print(("PASS " if c else "FAIL ")+l); (fails.append(l) if not c else None)
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b=p.chromium.launch(); pg=b.new_page(viewport={"width":390,"height":844}, is_mobile=True, has_touch=True)
    errs=[]; pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto(D+"/?key=k#new"); pg.wait_for_timeout(1000)
    pg.fill('input[name="name"]',"Friendsgiving"); pg.fill('input[name="date_iso"]',"2026-12-24"); pg.click("text=Next: add guests"); pg.wait_for_timeout(1000)
    pg.set_input_files('input[type=file]', "/tmp/imp/list.docx"); pg.wait_for_timeout(1500)
    check(pg.locator("text=Found 4 guests in list.docx").count()==1, "docx preview shows 4 guests")
    pg.locator('input[aria-label="Name for femi_ade99@x.com"]').fill("Femi Adeyemi")
    pg.locator('button[aria-label="Leave out ngozi@x.com"]').click(); pg.wait_for_timeout(200)
    pg.screenshot(path="/tmp/imp_preview.jpg", type="jpeg", quality=80, full_page=True)
    pg.click("text=Add 3 guests"); pg.wait_for_timeout(1500)
    ev=store.list_events()[0]; gs={g["email"]:g["name"] for g in store.guests(ev["id"])}
    check(gs=={"bisi@mail.com":"Aunt Bisi","james.okoro@outlook.com":"Uncle James","femi_ade99@x.com":"Femi Adeyemi"}, f"edited names saved, left-out guest skipped: {gs}")
    pg.set_input_files('input[type=file]', "/tmp/imp/list.docx"); pg.wait_for_timeout(1500)
    check(pg.locator("text=Found 1 guest in list.docx").count()==1 and pg.locator("text=3 people are already on your list").count()==1, "re-upload: only the new one, others marked already added")
    pg.click("text=Cancel"); pg.wait_for_timeout(300)
    pg.click("text=or paste a list"); pg.fill("textarea", "Ada <a@x.com>, Kofi <k@x.com>"); pg.click("text=Read this list"); pg.wait_for_timeout(1200)
    check(pg.locator("text=Found 2 guests in your list").count()==1, "pasted list goes through the same reader")
    pg.click("text=Add 2 guests"); pg.wait_for_timeout(1200)
    check(len(store.guests(ev["id"]))==5, "pasted guests added")
    # guests page, xlsx with a missing-email line
    pg.goto(D+f"/?key=k#guests"); pg.wait_for_timeout(1200)
    pg.set_input_files('input[type=file]', "/tmp/imp/guests.xlsx"); pg.wait_for_timeout(1500)
    check(pg.locator("text=Found 2 guests in guests.xlsx").count()==1 and pg.locator("text=1 line had no email").count()==1, "guests page: xlsx read, line without email reported")
    pg.click("text=Add 2 guests"); pg.wait_for_timeout(1500)
    check(len(store.guests(ev["id"]))==7, "added from guests page")
    pg.set_input_files('input[type=file]', "/tmp/imp/bad.xls"); pg.wait_for_timeout(1200)
    check(pg.locator("text=can't read .xls").count()>=1, "old .xls explained")
    # visitor cap (VISITOR_GUESTS=5 here)
    key = json.loads(urllib.request.urlopen(urllib.request.Request(D+"/api/signup", data=b'{"name":"Vee"}', headers={"Content-Type":"application/json"})).read())["key"]
    vp=b.new_page(viewport={"width":1200,"height":900}); vp.goto(D+f"/?key={key}#new"); vp.wait_for_timeout(1000)
    vp.fill('input[name="name"]',"V party"); vp.fill('input[name="date_iso"]',"2026-12-24"); vp.click("text=Next: add guests"); vp.wait_for_timeout(1000)
    big="\n".join(f"Guest {i}, g{i}@x.com" for i in range(9)); open("/tmp/imp/big.csv","w").write("Name,Email\n"+big)
    vp.set_input_files('input[type=file]', "/tmp/imp/big.csv"); vp.wait_for_timeout(1500)
    check(vp.locator("text=only the first 5 can be added").count()==1 and vp.locator("text=Add 5 guests").count()==1, "visitor cap explained in preview")
    vp.click("text=Add 5 guests"); vp.wait_for_timeout(1200)
    vev=[e for e in store.list_events() if e.get("owner")][0]
    check(len(store.guests(vev["id"]))==5, "visitor got 5")
    other = json.loads(urllib.request.urlopen(urllib.request.Request(D+"/api/signup", data=b'{"name":"Zed"}', headers={"Content-Type":"application/json"})).read())["key"]
    try:
        urllib.request.urlopen(urllib.request.Request(D+f"/api/events/{vev['id']}/guests/import?key={other}", data=b'{"text":"a@x.com"}', headers={"Content-Type":"application/json"})); code=200
    except urllib.error.HTTPError as e: code=e.code
    check(code==404, "can't import into someone else's event")
    check(not errs, f"no JS errors {errs}")
    b.close()
print("ALL PASS" if not fails else f"FAILED {fails}")
