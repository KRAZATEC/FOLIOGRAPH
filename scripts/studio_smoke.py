from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright

from foliograph.bundle import inspect

with sync_playwright() as p, TemporaryDirectory() as tmp:
    expect.set_options(timeout=45000)
    browser = p.chromium.launch(
        channel="msedge", headless=True, args=["--enable-unsafe-swiftshader"]
    )
    page = browser.new_page(viewport={"width": 1440, "height": 925})
    page.on("pageerror", lambda e: print(e))
    page.on("console", lambda m: print(m.text[:160]) if m.type == "error" else None)
    page.goto("http://127.0.0.1:18765")
    page.locator(".stage canvas").first.wait_for(timeout=60000)
    page.wait_for_timeout(2000)
    page.screenshot(path="data/studio.png")
    page.get_by_text("Valid signature", exact=True).wait_for(timeout=45000)
    canvas = page.locator(".stage canvas").first
    canvas.focus()
    before = canvas.screenshot()
    canvas.press("ArrowRight")
    assert before != canvas.screenshot()
    canvas.press("Home")
    page.get_by_text("Check declared impact", exact=True).click()
    page.locator("details.impact").wait_for()
    page.get_by_role("button", name="Lab & jobs", exact=True).click()
    page.get_by_text("Run benchmark", exact=True).click()
    page.locator("table tbody tr").nth(2).wait_for(timeout=90000)
    page.screenshot(path="data/lab.png")
    with page.expect_download() as report:
        page.get_by_text("Save report", exact=True).click()
    import json

    assert len(json.loads(report.value.path().read_text())["runs"]) == 3
    page.get_by_title("Close").click()
    page.get_by_text("Find similar meshes", exact=True).click()
    page.locator(".similar button").first.click(timeout=60000)
    page.get_by_text("Surface distance", exact=False).wait_for(timeout=45000)
    page.get_by_role("checkbox", name="Overlay aligned mesh", exact=False).check(
        timeout=20000
    )
    page.locator(".pair canvas").first.wait_for()
    page.wait_for_timeout(1200)
    page.screenshot(path="data/mesh-comparison.png")
    page.get_by_title("Close").click()
    page.get_by_title("Toggle wireframe").click(timeout=5000)
    page.locator(".node").first.click()
    page.get_by_role("button", name="Compare", exact=True).click()
    page.locator(".pair canvas").first.wait_for()
    page.get_by_title("Close").click()
    page.get_by_role("button", name="Evidence", exact=True).click()
    with page.expect_download(timeout=8000) as dl:
        page.get_by_text("Download ZIP").click()
    target = Path(tmp) / "export.zip"
    dl.value.save_as(target)
    assert inspect(target, {})["lineage"] == "COMPLETE_FOR_DECLARED_SCOPE"
    page.locator("input[type=file]").set_input_files(target)
    page.get_by_text("Verify bundle").click()
    expect(page.get_by_role("dialog").locator("pre")).to_contain_text(
        "COMPLETE_FOR_DECLARED_SCOPE", timeout=15000
    )
    page.get_by_title("Close").click()
    page.set_viewport_size({"width": 390, "height": 850})
    page.wait_for_timeout(650)
    assert page.locator(".stage").first.bounding_box()["width"] <= 390
    page.screenshot(path="data/mobile.png", full_page=True)
    assert page.evaluate("document.body.scrollWidth") <= 390
    browser.close()
    print("Studio checks passed")
