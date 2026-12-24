"""Optional browser regression. Requires Playwright and Chromium."""
import os, sys
from playwright.sync_api import sync_playwright
base=sys.argv[1] if len(sys.argv)>1 else "http://127.0.0.1:8000"
with sync_playwright() as driver:
    browser=driver.chromium.launch(executable_path=os.getenv("CHROME_BIN"),args=["--no-sandbox"])
    page=browser.new_page(viewport={"width":1440,"height":900})
    errors=[]
    page.on("pageerror",lambda e: errors.append(str(e)))
    page.set_default_timeout(12000)
    page.goto(base,wait_until="networkidle")
    page.wait_for_selector(".card")
    if os.getenv("SNAPS"):page.screenshot(path="../desktop.png")
    print("Guest session, recommendations and cart loaded.",flush=True)
    page.locator("#input").fill("Add D0001")
    page.locator("#send").click()
    page.wait_for_selector(".chatbuttons .primary")
    assert page.locator("#qty").inner_text()=="1"
    page.locator("#input").fill("Make it two")
    page.locator("#send").click()
    page.wait_for_selector(".chatbuttons .primary")
    assert page.locator("#qty").inner_text()=="2"
    if os.getenv("SNAPS"):page.screenshot(path="../review.png")
    page.locator(".chatbuttons .primary").click()
    page.wait_for_selector(".track")
    print("Edited D0001, previewed and confirmed through chat.",flush=True)
    page.locator("nav [data-tab=orders]").click()
    page.wait_for_selector("#history .track")
    page.locator("nav [data-tab=explore]").click()
    page.wait_for_selector(".browse")
    page.locator("[data-menu]").first.click()
    page.wait_for_selector("#content .line")
    page.locator("#close").click()
    page.locator("#location").click()
    page.locator("#pc").select_option("Pune")
    with page.expect_navigation():
        page.locator("#profileForm button").click()
    page.wait_for_selector(".card")
    assert page.locator("#city").inner_text()=="Pune"
    page.set_viewport_size({"width":390,"height":844})
    page.wait_for_timeout(300)
    if os.getenv("SNAPS"):page.screenshot(path="../mobile.png")
    assert page.evaluate("document.body.scrollWidth<=window.innerWidth")
    page.locator("#myCart").click()
    assert page.locator("#basket").is_visible()
    assert not errors,errors
    print("Orders, menu, profile change, mobile layout and drawer passed.")
    browser.close()
