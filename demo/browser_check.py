"""Optional offline Chromium smoke check. Pass the built HTML filename."""

import sys
from pathlib import Path

from playwright.sync_api import sync_playwright


def check(browser, html, width, height):
    context = browser.new_context(
        offline=True, reduced_motion="reduce", viewport={"width": width, "height": height}
    )
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("request", lambda req: errors.append(req.url) if req.url != html else None)
    page.goto(html)
    page.set_default_timeout(3000)
    keys = page.keyboard.press
    for title in ["Try two replays", "Testnet 723"]:
        keys("Tab")
        keys("Enter")
        assert title in page.inner_text("dialog")
        keys("Escape")
    page.focus("#start")
    keys("Enter")
    page.wait_for_selector("#results")
    assert "40.45%" in page.inner_text("#outcome")
    page.locator("input").first.focus()
    keys("Space")
    assert page.is_hidden("#results")
    page.click("#start")
    page.wait_for_selector("#results")
    assert page.inner_text("#table").count("50%") == 2
    for i in range(4):
        page.locator("#tabs button").nth(i).click()
        for mask in range(16) if width == 1440 else [15]:
            page.evaluate(
                """m => {
                document.querySelectorAll('input').forEach((x,i)=>x.checked=!!(m&1<<i));
                reset()
            }""",
                mask,
            )
            if not mask:
                assert page.is_disabled("#start")
                continue
            page.click("#start")
            page.wait_for_selector("#results")
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            assert page.locator("#table button").count() == mask.bit_count()
            assert page.evaluate("""[...document.querySelectorAll('#table .row')].every(el=>{
                const uid=Number(el.querySelector('small').textContent[6]);
                return el.querySelector('.share').textContent===fmt(100*data.scores[mask][uid][1])+'%'
            })""")
            if mask == 4:
                assert "No winner" in page.inner_text("#outcome")
        for j in range(4):
            page.locator("#table button").nth(j).click()
            assert "module" in page.inner_text("#rtl")
            assert page.evaluate("""document.querySelector('dialog').scrollWidth
                <= document.querySelector('dialog').clientWidth""")
            keys("Escape")
    assert not errors, errors
    context.close()
    print(width, "offline replay OK")


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=sys.argv[2] if len(sys.argv) > 2 else None,
            args=["--disable-background-networking"],
        )
        for size in [(1440, 960), (390, 844), (320, 720), (768, 1024)]:
            check(browser, Path(sys.argv[1]).resolve().as_uri(), *size)
        browser.close()
