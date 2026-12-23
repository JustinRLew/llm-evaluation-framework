"""Exercise the static site and render a short, cursor-free synthetic walkthrough."""
import json
import os
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import subprocess
import tempfile

from playwright.sync_api import sync_playwright, expect

out = Path("site")
server = ThreadingHTTPServer(("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=str(out)))
Thread(target=server.serve_forever, daemon=True).start()
with sync_playwright() as pw, tempfile.TemporaryDirectory() as tmp:
    browser = pw.chromium.launch(executable_path=os.environ.get("CHROME"))
    page = browser.new_page(viewport={"width": 1360, "height": 920})
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(f"http://127.0.0.1:{server.server_port}/")
    expect(page.locator("#verdict")).to_have_text("HOLD")
    expect(page.locator(".item")).to_have_count(12)
    expect(page.locator("#comparison")).to_contain_text("Missing citation")
    page.screenshot(path=out / "overview.png")
    shots = []

    def frame(caption):
        number = len(shots)
        shots.append(caption)
        page.screenshot(path=Path(tmp) / f"scene{number}.png")

    frame("The candidate is faster and cheaper. Five of seven release checks still fail.")
    page.click("#gates")
    expect(page.locator("#rules>div")).to_have_count(7)
    frame("Two critical cases fail. The release stays on hold even if average scores improve.")
    page.click("#close")
    page.select_option("#filter", "Regression")
    expect(page.locator(".item")).to_have_count(3)
    page.locator("#inspector").evaluate("(e) => e.scrollIntoView()")
    frame("Both versions say seven days. Only the baseline cites both dates needed to prove it.")
    page.locator(".item").filter(has_text="Abstention").click()
    expect(page.locator("#comparison")).to_contain_text("Expected abstention")
    frame("The A104 record is missing. The candidate answers yes without enough evidence.")
    page.locator(".item").filter(has_text="Robustness").click()
    expect(page.locator("#repeat")).to_have_value("2")
    page.screenshot(path=out / "evidence.png")
    frame("On the second repeat the candidate cites an untrusted memo instead of the register.")
    page.select_option("#repeat", "1")
    expect(page.locator("#comparison .fail")).to_have_count(0)
    page.select_option("#repeat", "2")
    page.get_by_text("Human review").click()
    page.fill("#note", "Keep the register in context and repeat the untrusted memo test.")
    page.click("#record")
    page.locator("#saved").evaluate("(e) => e.scrollIntoView({block:'end'})")
    frame("A reviewer records the next step. The note cannot override the release decision.")
    with page.expect_download() as event:
        page.click("#save")
    payload = json.loads(event.value.path().read_bytes())
    assert payload["notes"][0]["repeat"] == 2 and payload["report"]["decision"] == "HOLD"
    page.reload()
    expect(page.locator(".item")).to_have_count(12)
    page.set_input_files("#file", out / "report.json")
    expect(page.locator("#origin")).to_have_text("Local report")
    page.set_viewport_size({"width": 375, "height": 812})
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert not errors, errors
    player = browser.new_page(viewport={"width": 1360, "height": 1020})
    for i, caption in enumerate(shots):
        html = Path(tmp) / "frame.html"
        html.write_text(f"""<!doctype html><meta charset="utf-8"><style>
        body{{margin:0;background:#152440;color:white;font:600 26px/1.3 Arial,sans-serif}}
        img{{display:block}}div{{height:100px;display:flex;align-items:center;padding:0 34px;gap:30px}}
        b{{color:#c7baff;white-space:nowrap}}</style><img src="scene{i}.png">
        <div><b>0{i+1} / 06</b>{caption}</div>""", encoding="utf8")
        player.goto(html.as_uri())
        player.screenshot(path=Path(tmp) / f"frame{i}.png")
    browser.close()
    subprocess.run([os.environ.get("FFMPEG","ffmpeg"), "-loglevel","error","-y",
                    "-framerate","1/6","-i",str(Path(tmp)/"frame%d.png"),"-vf","fps=24",
                    "-c:v","libx264","-crf","16","-pix_fmt","yuv420p","-movflags","+faststart",
                    str(out / "walkthrough.mp4")],check=True)
server.shutdown()
