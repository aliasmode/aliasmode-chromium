"""The zone stays the profile's when the computer's own zone changes.

The test changes the zone of the computer it runs on, so it runs only where
APOSTATE_CHANGE_ZONE=1 says that it may (a throwaway runner).
"""

from __future__ import annotations

import os
import subprocess
import sys
import time

import pytest

import harness

READ = """async () => {
    const zone = () => Intl.DateTimeFormat().resolvedOptions().timeZone;
    const url = URL.createObjectURL(new Blob([`postMessage((${zone})())`]));
    const worker = await new Promise((done) => { new Worker(url).onmessage = (e) => done(e.data); });
    return {page: zone(), worker, offset: new Date().getTimezoneOffset()};
}"""


def change_zone(to: str) -> None:
    if sys.platform == "win32":
        import ctypes

        names = {"Asia/Tokyo": "Tokyo Standard Time", "Etc/UTC": "UTC"}
        subprocess.run(["tzutil", "/s", names[to]], check=True)
        ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x1E, 0, 0, 2, 1000, None)
    elif sys.platform == "darwin":
        subprocess.run(["sudo", "-n", "systemsetup", "-settimezone", to.replace("Etc/UTC", "GMT")], check=True)
    else:
        subprocess.run(["sudo", "-n", "ln", "-sfn", f"/usr/share/zoneinfo/{to}", "/etc/localtime"], check=True)


@pytest.mark.skipif(os.environ.get("APOSTATE_CHANGE_ZONE") != "1", reason="changes the computer's zone")
def test_zone_stays_the_profile_zone(binary, pytestconfig, record):
    import apostate

    browser = apostate.launch(
        fingerprint="42", geoip=False, locale=harness.LOCALE, timezone="Asia/Kolkata",
        headless=not pytestconfig.getoption("--headed"), binary_path=binary,
    )
    try:
        page = browser.new_page()
        before = page.evaluate(READ)
        change_zone("Asia/Tokyo")
        time.sleep(5)
        after = page.evaluate(READ)
        later = browser.new_page().evaluate(READ)
    finally:
        change_zone("Etc/UTC")
        browser.close()
    record.update(before=before, after=after, later=later)
    assert before["offset"] == -330, before
    assert before == after == later, (before, after, later)
