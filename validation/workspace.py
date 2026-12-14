"""Browser check on a disposable inventory. Approves one claim in that test database."""

import os
import sys

from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    browser = pw.chromium.launch(
        executable_path=os.environ["VALIDATION_BROWSER"],
        args=["--no-sandbox", "--disable-dev-shm-usage"],
    )
    page = browser.new_page(viewport={"width": 1360, "height": 920})
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.set_default_timeout(30000)
    page.goto("http://127.0.0.1:18080/")
    page.wait_for_selector(".row")
    page.set_viewport_size({"width": 390, "height": 844})
    page.locator("#q").fill("jollof")
    page.locator("#more").click()
    page.fill("#budget", "160")
    page.fill("#area", "Osu")
    page.locator("#extra button").click()
    page.locator("#results").get_by_text("Toolo Beefy Jollof", exact=True).click()
    page.wait_for_selector('#info a[href*=".pdf"]')
    page.keyboard.press("Escape")
    page.click("#clear")
    page.select_option("#city", "Kumasi")
    page.wait_for_function('document.querySelectorAll(".row").length===2')
    assert page.locator(".row").count() == 2
    page.click('a[href="#coverage"]')
    page.wait_for_selector(".metric")
    for i in [320, 360, 390, 540, 768, 1200]:
        page.set_viewport_size({"width": i, "height": 840})
        for view in ("explore", "research", "review", "coverage"):
            page.click('nav a[href="#' + view + '"]')
            page.wait_for_selector("#" + view)
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), (
                i,
                view,
            )
    page.click('a[href="#review"]')
    page.locator("#claims > details").first.locator("summary").first.click()
    page.click("[data-action=approved]")
    page.wait_for_function('document.querySelector("#pending").textContent==="23"')
    page.click('a[href="#research"]')
    if "--edge" in sys.argv:
        page.fill('[name="name"]', "Temporary Gallery")
        page.fill('[name="city"]', "Tema")
        page.select_option('[name="type"]', "gallery")
        page.fill('[name="source"]', "https://example.org/")
        page.fill('[name="description"]', "Local textile exhibits")
        page.click("#intake button")
        page.wait_for_selector("#intakeStatus:not(:empty)")
        assert "Saved" in page.inner_text("#intakeStatus")
        page.click('a[href="#review"]')
        page.locator("#claims > details").filter(has_text="Temporary Gallery").locator("summary").first.click()
        page.locator("article").filter(has_text="Temporary Gallery").locator(
            "[data-action=approved]"
        ).click()
        page.wait_for_function('document.querySelector("#pending").textContent==="23"')
        page.reload()
        page.click('a[href="#explore"]')
        page.fill("#q", "Temporary Gallery")
        page.press("#q", "Enter")
        page.locator("#results").get_by_text("Temporary Gallery", exact=True).click()
        page.wait_for_selector("#info a")
    else:
        page.click("#topics button")
        assert page.input_value("#goal") == "Local food"
        api = page.request
        base = "http://127.0.0.1:18080/api/"
        source = api.post(base+"observations", data={"source_url":"https://kitchen.example/menu"}).json()
        claim = api.post(base+"observations/"+source["id"]+"/claims", data={
            "subject":"River Kitchen", "claim_type":"web_research",
            "value":{"text":"Waakye with Beef, Wele & Egg ₵ 125.00 Add to cart",
                     "extracted_attributes":{"page_inspected":True}}
        }).json()
        page.click('a[href="#review"]')
        group = page.locator("#claims > details").filter(has_text="River Kitchen")
        group.locator("summary").first.click()
        group.locator("[data-action=approved]").click()
        page.wait_for_function('!document.querySelector("#claims").textContent.includes("River Kitchen")')
        page.click('a[href="#explore"]')
        page.click('[data-view="claim"]')
        page.fill("#q","waakye beef")
        page.press("#q","Enter")
        page.locator("#results").get_by_text("River Kitchen", exact=True).click()
        page.get_by_text("Save place or dishes", exact=True).click()
        page.fill('#promoteForm [name=city]',"Accra")
        page.check('#dishes input[type=checkbox]')
        page.click("#promoteForm .primary")
        page.wait_for_selector("#promoteDialog",state="hidden")
        page.click("#clear")
        page.click('[data-view="menu_item"]')
        page.locator("#results").get_by_text("Waakye with Beef, Wele & Egg",exact=True).click()
        assert "125" in page.inner_text("#info")
    print("Search, detail, review, research and coverage checks complete. Page errors:", errors)
    assert not errors
    browser.close()
