"""Automated Playwright walkthrough video recorder for the Track 1 Coding Task Factory."""

from __future__ import annotations

import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import imageio_ffmpeg
import uvicorn
from playwright.sync_api import Page, sync_playwright

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from factory.server import create_app  # noqa: E402


def start_server(port: int = 8765) -> uvicorn.Server:
    app = create_app(project_root=PROJECT_ROOT)
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    time.sleep(1.5)
    return server


def _capture_span(page: Page, frame_dir: Path, counter: list[int], steps: int, delay_ms: int = 120) -> None:
    for _ in range(steps):
        counter[0] += 1
        page.screenshot(path=str(frame_dir / f"frame_{counter[0]:04d}.png"))
        page.wait_for_timeout(delay_ms)


def record_walkthrough(output_mp4: Path, port: int = 8765) -> Path:
    output_mp4.parent.mkdir(parents=True, exist_ok=True)
    server = start_server(port=port)
    url = f"http://127.0.0.1:{port}/"

    with tempfile.TemporaryDirectory(prefix="demo_rec_") as tmpdir:
        frame_dir = Path(tmpdir) / "frames"
        frame_dir.mkdir(parents=True, exist_ok=True)
        counter = [0]

        with sync_playwright() as p:
            chrome_exe = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")
            if chrome_exe.is_file():
                browser = p.chromium.launch(executable_path=str(chrome_exe), headless=True)
            else:
                browser = p.chromium.launch(channel="msedge", headless=True)

            context = browser.new_context(viewport={"width": 1280, "height": 720})
            page = context.new_page()
            page.goto(url, wait_until="networkidle")
            page.wait_for_timeout(900)
            _capture_span(page, frame_dir, counter, steps=12)

            # 1. Overview tab: sweep constellation canvas, hover SVG axis ring, & 3D tilt cards
            for mx, my in ((420, 260), (640, 320), (960, 380), (640, 260)):
                page.mouse.move(mx, my, steps=6)
                _capture_span(page, frame_dir, counter, steps=3, delay_ms=90)
            page.mouse.click(640, 260)
            _capture_span(page, frame_dir, counter, steps=6)
            page.mouse.wheel(0, 360)
            page.mouse.move(360, 480, steps=6)
            _capture_span(page, frame_dir, counter, steps=8)
            page.mouse.move(880, 480, steps=6)
            _capture_span(page, frame_dir, counter, steps=8)
            page.mouse.wheel(0, -360)
            _capture_span(page, frame_dir, counter, steps=4)

            # 2. Task Inspector tab: browse tasks & showcase colorized unified diff
            page.get_by_role("button", name="Inspector").click()
            page.wait_for_timeout(450)
            _capture_span(page, frame_dir, counter, steps=8)
            for tab_name in ("task_toml", "patch", "dockerfile", "tests", "instruction"):
                btn = page.get_by_role("button", name=tab_name, exact=True)
                if btn.count() > 0:
                    btn.first.click()
                    page.wait_for_timeout(250)
                    _capture_span(page, frame_dir, counter, steps=10 if tab_name == "patch" else 6)

            # 3. Evidence tab: expand Mutant Drill-Down row & view Rejected/Auto-Repaired log
            page.get_by_role("button", name="Evidence").click()
            page.wait_for_timeout(450)
            _capture_span(page, frame_dir, counter, steps=6)
            first_row = page.locator("tbody tr").first
            if first_row.count() > 0:
                first_row.click()
                page.wait_for_timeout(300)
                _capture_span(page, frame_dir, counter, steps=12)
            page.mouse.wheel(0, 360)
            _capture_span(page, frame_dir, counter, steps=8)

            # 4. Pipeline Runner tab: show SSE stream & adapter/provider controls
            page.get_by_role("button", name="Pipeline").click()
            page.wait_for_timeout(450)
            _capture_span(page, frame_dir, counter, steps=10)

            # Back to Overview
            page.get_by_role("button", name="Overview").click()
            page.wait_for_timeout(450)
            _capture_span(page, frame_dir, counter, steps=8)

            context.close()
            browser.close()

        server.should_exit = True

        ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
        subprocess.run(
            [
                ffmpeg_exe,
                "-y",
                "-framerate",
                "8",
                "-i",
                str(frame_dir / "frame_%04d.png"),
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                str(output_mp4),
            ],
            capture_output=True,
            check=True,
        )
    return output_mp4


if __name__ == "__main__":
    out = PROJECT_ROOT / "output" / "demo" / "walkthrough_demo.mp4"
    res = record_walkthrough(out)
    print(f"Recorded walkthrough video: {res} ({res.stat().st_size} bytes)")
