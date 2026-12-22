"""End-to-end browser acceptance in an isolated process on a private test port."""

import io
import os
import tempfile
import threading
import time
from pathlib import Path

import uvicorn
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from PIL import Image
from playwright.sync_api import expect, sync_playwright

from foliograph import bundle
from foliograph.store import Vault


def accessibility(page):
    axe = (
        Path(__file__).resolve().parents[1]
        / "frontend/node_modules/axe-core/axe.min.js"
    )
    page.evaluate(axe.read_text(encoding="utf8") + "\n;void 0")
    findings = page.evaluate("""async () => (await axe.run(document, {
      runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa']}
    })).violations.map(v=>[v.id,v.nodes.slice(0,4).map(n=>n.target)])""")
    assert not findings, findings


def run(root):
    expect.set_options(timeout=45000)
    os.environ["FOLIO_HOME"] = str(root)
    os.environ["FOLIO_PORT"] = "18766"
    key = Ed25519PrivateKey.generate()
    buf = io.BytesIO()
    Image.new("RGB", (48, 48), "red").save(buf, "PNG")
    with Vault(root) as vault:
        parent = vault.add(io.BytesIO(buf.getvalue()), "base.png", key=key)
        server = uvicorn.Server(
            uvicorn.Config(
                "foliograph.api:api", host="127.0.0.1", port=18766, log_level="warning"
            )
        )
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        try:
            for _ in range(150):
                if server.started:
                    break
                time.sleep(0.1)
            if not server.started:
                raise RuntimeError("Port unavailable")
            with sync_playwright() as pw:
                browser = (
                    pw.webkit.launch(headless=True)
                    if os.getenv("FOLIO_TEST_WEBKIT") == "1"
                    else pw.chromium.launch(channel="msedge", headless=True)
                )
                page = browser.new_page()
                page.set_default_timeout(45000)
                page.goto("http://127.0.0.1:18766")
                expect(page.get_by_text("Valid signature", exact=True)).to_be_visible()
                accessibility(page)
                page.get_by_text("Check C2PA offline", exact=True).click()
                expect(page.get_by_role("status")).to_contain_text(
                    "No embedded manifest", timeout=35000
                )
                page.get_by_role("button", name="Import asset", exact=True).focus()
                page.keyboard.press("Enter")
                expect(page.get_by_title("Close")).to_be_focused()
                accessibility(page)
                page.keyboard.press("Escape")
                expect(page.get_by_role("button", name="Import asset")).to_be_focused()
                page.keyboard.press("Enter")
                form = page.get_by_role("dialog")
                file = root / "edited.png"
                Image.new("RGB", (32, 32), "blue").save(file)
                form.locator("input[type=file]").set_input_files(file)
                form.locator("summary").click()
                form.get_by_role("checkbox").check()
                expect(form.get_by_role("checkbox")).to_be_checked()
                assert form.locator("form").evaluate(
                    "el=>new FormData(el).getAll('parent')"
                ) == [parent]
                form.get_by_text("Save draft").click()
                expect(form).to_be_hidden()
                expect(page.get_by_text("Unsigned draft", exact=True)).to_be_visible()
                draft = vault.items()[0]
                assert [i["version_id"] for i in draft["inputs"]] == [parent], draft
                version = draft["outputs"][0]["version_id"]
                reviewed, _ = vault.get(version)
                manifest = vault.sign(version, key, reviewed)
                page.reload()
                expect(page.get_by_text("Unknown signer", exact=True)).to_be_visible()
                expect(
                    page.get_by_text("Declared scope complete", exact=True)
                ).to_be_visible()
                page.get_by_role("button", name="Evidence", exact=True).click()
                with page.expect_download() as dl:
                    form.get_by_text("Download ZIP").click()
                zip_path = root / "proof.zip"
                dl.value.save_as(zip_path)
                report = bundle.inspect(zip_path, {}, manifest)
                assert report["anchored"] and len(report["claims"]) == 2
                form.locator("input[type=file]").set_input_files(zip_path)
                form.locator("[name=expected]").fill(manifest)
                form.get_by_text("Verify bundle").click()
                page.once("dialog", lambda dialog: dialog.accept())
                form.get_by_text("Import reviewed bundle").click()
                expect(form).to_be_hidden()
                assert len(vault.items()) == 2
                path = vault.path("blobs", draft["outputs"][0]["blob_digest"])
                path.write_bytes(b"changed copy")
                page.reload()
                expect(page.get_by_text("Mismatch", exact=True)).to_be_visible()
                path.write_bytes(file.read_bytes())
                vault.path("claims", vault.get(parent)[1]).unlink()
                page.reload()
                expect(page.get_by_text("Incomplete", exact=True)).to_be_visible()
                browser.close()
                print(
                    "Isolated capture, signing, reload, export, anchored commit, mismatch and missing ancestor passed"
                )
        finally:
            server.should_exit = True
            thread.join(10)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        # Windows runners can spell TEMP using an 8.3 alias. Resolve only
        # this newly created test directory before passing it to the vault.
        run(Path(tmp).resolve(strict=True))
