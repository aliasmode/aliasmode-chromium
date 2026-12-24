"""Two answers of the browser process that a page can time: the state of the LanguageDetector model and the battery.

Google Chrome runs the tests too when CHROME_BIN names one, or google-chrome is on the PATH.
"""

from __future__ import annotations

import os
import secrets
import shutil
import subprocess

import pytest

import harness


@pytest.fixture(params=["ours", "google-chrome"])
def chrome(request, binary, monkeypatch):
    if request.param == "ours":
        # As an application starts this build: without a value for each key the first tab has a bar about them.
        for name in ("GOOGLE_API_KEY", "GOOGLE_DEFAULT_CLIENT_ID", "GOOGLE_DEFAULT_CLIENT_SECRET"):
            monkeypatch.setenv(name, "no")
        return binary
    path = os.environ.get("CHROME_BIN") or shutil.which("google-chrome") or shutil.which("chrome")
    if not path:
        pytest.skip("Google Chrome is not installed (set CHROME_BIN)")
    return path


def _read(server, chrome, page, folder, timeout=45):
    token = secrets.token_hex(8)
    process = subprocess.Popen(
        [chrome, f"--user-data-dir={folder}", "--no-first-run", "--no-default-browser-check", "--headless=new",
         *(["--no-sandbox"] if harness._sandbox_unavailable() else []), f"{server.origin}/{page}?token={token}"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        return server.wait(token, timeout)
    finally:
        process.terminate()
        process.wait(timeout=15)


def test_the_language_model_arrives_in_the_first_launch_and_stays(server, record, chrome, tmp_path):
    first, second = (_read(server, chrome, "language-detector.html", tmp_path) for _ in range(2))
    record.update(first=first, second=second)
    assert [answer for _, answer in first["seen"]] == ["downloadable", "available"]
    assert 5000 < first["seen"][1][0] < 25000
    for launch in (first, second):
        assert launch["found"]["detectedLanguage"] == "fr" and launch["found"]["confidence"] > 0.9
    # The model of the first launch is on the disk: the page of the next one waits for no download.
    assert second["seen"][-1][1] == "available" and second["seen"][-1][0] < 3000


def test_the_first_battery_answer_takes_a_way_to_the_browser(server, record, chrome, tmp_path):
    answer = _read(server, chrome, "battery.html", tmp_path)
    record.update(answer)
    assert answer["tasks"] > 1
