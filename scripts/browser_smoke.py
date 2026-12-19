import os, subprocess, sys, tempfile, time, socket
from pathlib import Path
import httpx
from playwright.sync_api import sync_playwright
token="local-browser-test-"+"x"*35
with socket.socket() as sock:
 sock.bind(("127.0.0.1",0))
 port=str(sock.getsockname()[1])
base="http://127.0.0.1:"+port
with tempfile.TemporaryDirectory() as d:
 env=dict(os.environ, SECOND_BRAIN_TOKEN=token, SECOND_BRAIN_DB=str(Path(d)/"db.sqlite3"))
 proc=subprocess.Popen([sys.executable,"-m","uvicorn","second_brain.api:create_app","--factory","--host","127.0.0.1","--port",port],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 try:
  for _ in range(60):
   try:
    if httpx.get(base+"/health",trust_env=False).status_code==200: break
   except httpx.HTTPError: time.sleep(.15)
  else: raise RuntimeError("Server unavailable")
  with sync_playwright() as p:
   browser=p.chromium.launch()
   page=browser.new_page(viewport={"width":1440,"height":920})
   errors=[];page.on("pageerror",lambda e: errors.append(str(e)))
   page.on("dialog",lambda dialog:dialog.accept())
   page.goto(base+"/")
   page.locator("#token").fill("incorrect")
   page.locator("#unlock-form button").click()
   page.get_by_text("Invalid token or session expired.").wait_for()
   page.locator("#token").fill(token)
   page.locator("#unlock-form button").click()
   page.locator("#workspace").wait_for()
   page.locator("#new-note").click()
   page.locator("#title").fill("Test robotics idea")
   page.locator("#kind").select_option("idea")
   page.locator("#project").fill("Engineering")
   page.locator("#tags").fill("Robotics, Test")
   page.locator("#body").fill("# Heading\n**bold** and `code`\n<script>alert(1)</script>")
   page.locator("#pin").click();page.locator("#favorite").click()
   page.locator("#preview-tab").click()
   assert page.locator("#preview h1").inner_text()=="Heading"
   assert page.locator("#preview strong").inner_text()=="bold"
   assert page.locator("#preview script").count()==0
   page.locator("#save").click()
   page.get_by_text("Saved locally.").wait_for()
   page.locator("#list .note-card").wait_for()
   page.locator("[data-view=idea]").click()
   page.locator("#list .note-card").filter(has_text="Test robotics idea").wait_for()
   page.locator("#search").fill("unmatched")
   page.get_by_text("No matching knowledge.").wait_for()
   page.locator("#search").fill("")
   page.locator("#list .note-card").wait_for()
   page.locator("#list .note-card").click()
   page.locator("#title").fill("Updated robotics idea")
   page.locator("#save").click()
   page.get_by_text("Saved locally.").wait_for()
   page.locator("#list .note-card").filter(has_text="Updated robotics idea").wait_for()
   page.locator("[data-view=activity]").click()
   page.get_by_text("Updated · Updated robotics idea").wait_for()
   page.locator("[data-view=all]").click()
   page.locator("#list .note-card").wait_for()
   page.set_viewport_size({"width":390,"height":844})
   assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
   page.locator("#delete").click()
   page.get_by_text("Make room for ideas.").wait_for()
   page.locator("#lock").click()
   page.locator("#gate").wait_for()
   assert page.locator("#body").input_value()==""
   assert not errors,errors
   browser.close()
   print("PASS Chromium end-to-end: invalid token, unlock, create, markdown escaping, classification, filters, edit, activity, responsive width, delete, lock")
 finally:
  proc.terminate();proc.wait(timeout=10)
