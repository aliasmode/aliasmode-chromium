"""What only Google's own build of Chrome does, where a page can see it.

Google Chrome runs the same steps when CHROME_BIN names one, or google-chrome is on the PATH.
PlayReady is a part of Windows 11 and needs a graphics card that decodes protected video, so what
a computer answers comes from Google Chrome on that computer. The certificate test and the test of
push messages need the internet and run with --live.
"""

from __future__ import annotations

import contextlib
import os
import re
import shutil
import sys

import pytest

import harness

PLAYREADY = """async () => {
    const answers = {};
    for (const system of ['com.microsoft.playready', 'com.microsoft.playready.recommendation',
                          'com.microsoft.playready.recommendation.3000'])
        for (const robustness of [undefined, '2000', '3000'])
            for (const codec of ['avc1.640028', 'hvc1.1.6.L120.90', 'av01.0.08M.08', 'vp09.00.40.08'])
                answers[`${system} ${robustness} ${codec}`] = await navigator.requestMediaKeySystemAccess(system, [{
                    initDataTypes: ['cenc'],
                    videoCapabilities: [{contentType: `video/mp4; codecs="${codec}"`, robustness}],
                }]).then(() => true, () => false);
    return answers;
}"""

PUSH = """async () => {
    await navigator.serviceWorker.register('/sw.js');
    const registration = await navigator.serviceWorker.ready;
    const keys = await crypto.subtle.generateKey({name: 'ECDSA', namedCurve: 'P-256'}, true, ['sign']);
    const subscription = await registration.pushManager.subscribe({
        userVisibleOnly: true, applicationServerKey: await crypto.subtle.exportKey('raw', keys.publicKey)});
    return new URL(subscription.endpoint).host;
}"""


@contextlib.contextmanager
def _ours(binary, pytestconfig, platform=None, seed="42"):
    import apostate

    browser = apostate.launch(
        fingerprint=seed, fingerprint_platform=platform, geoip=False, locale=harness.LOCALE, timezone=harness.TIMEZONE,
        headless=not pytestconfig.getoption("--headed"), binary_path=binary)
    try:
        yield browser
    finally:
        browser.close()


@contextlib.contextmanager
def _google_chrome(pytestconfig):
    path = os.environ.get("CHROME_BIN") or shutil.which("google-chrome") or shutil.which("chrome")
    if not path:
        pytest.skip("Google Chrome is not installed (set CHROME_BIN)")
    from patchright.sync_api import sync_playwright

    with sync_playwright() as driver:
        browser = driver.chromium.launch(
            executable_path=path, headless=not pytestconfig.getoption("--headed"),
            chromium_sandbox=not harness._sandbox_unavailable())
        try:
            yield browser
        finally:
            browser.close()


@pytest.fixture(params=["ours", "google-chrome"])
def browser(request, binary, pytestconfig):
    with _ours(binary, pytestconfig) if request.param == "ours" else _google_chrome(pytestconfig) as opened:
        yield opened


def _windows_seed(binary, release):
    """The first seed whose Windows profile has this release."""
    for seed in map(str, range(1, 60)):
        report = harness.explain(binary, harness.Launch("windows", seed))
        if re.search(rf"^os_release\s.*\bwindows-{release}\b", report, re.M):
            return seed
    raise AssertionError(f"no seed below 60 has Windows {release}")


def _playready(browser, server):
    page = browser.new_page()
    page.goto(f"{server.origin}/frame.html")
    return page.evaluate(PLAYREADY)


def test_a_page_cannot_open_the_scheme_that_opens_chrome(browser, server, record):
    page = browser.new_page()
    page.goto(f"{server.origin}/frame.html")
    session = page.context.new_cdp_session(page)

    def run(expression):
        return session.send("Runtime.evaluate", {
            "expression": expression, "userGesture": True, "returnByValue": True})["result"].get("value")

    refused = {scheme: run(f"(() => {{ const opened = open('{scheme}:x'); opened?.close(); return opened === null; }})()")
               for scheme in ("google-chrome", "chromium", "no-such-scheme")}
    record.update(refused=refused)
    assert refused == {"google-chrome": True, "chromium": False, "no-such-scheme": False}
    # The browser ends the process of a page that gets past the refusal with its own scheme.
    crashes = []
    page.on("crash", lambda page: crashes.append(page))
    for scheme in refused:
        run(f"location.href = '{scheme}://https://example.com/'")
        page.wait_for_timeout(300)
        assert not crashes, scheme
    assert page.evaluate("location.pathname") == "/frame.html"


@pytest.mark.parametrize("platform,release", [("windows", 10), ("macos", None), ("linux", None)],
                         ids=["windows-10", "macos", "linux"])
def test_other_systems_have_no_playready(binary, pytestconfig, server, record, platform, release):
    seed = _windows_seed(binary, release) if release else "42"
    with _ours(binary, pytestconfig, platform, seed) as browser:
        answers = _playready(browser, server)
    record.update(seed=seed, answers=answers)
    assert not any(answers.values())


def test_windows_11_has_the_playready_of_google_chrome(binary, pytestconfig, server, record):
    if sys.platform != "win32":
        pytest.skip("PlayReady is a part of Windows")
    with _google_chrome(pytestconfig) as browser:
        chrome = _playready(browser, server)
    with _ours(binary, pytestconfig, "windows", _windows_seed(binary, 11)) as browser:
        ours = _playready(browser, server)
    record.update(chrome=chrome, ours=ours)
    assert ours == chrome


def test_chromes_own_pages_open(binary, pytestconfig, record, tmp_path):
    """A build without Google's branding that has a channel (0218) ended the browser at the logo of these pages."""
    import apostate

    context = apostate.launch_persistent_context(
        tmp_path, fingerprint="42", geoip=False, locale=harness.LOCALE, timezone=harness.TIMEZONE,
        headless=not pytestconfig.getoption("--headed"), binary_path=binary)
    titles = {}
    try:
        for name in ("version", "settings/searchEngines", "settings/help", "history", "downloads", "extensions", "bookmarks"):
            page = context.new_page()
            page.goto(f"chrome://{name}", wait_until="domcontentloaded")
            page.wait_for_timeout(200)
            titles[name] = page.title()
            page.close()
    finally:
        context.close()
    record.update(titles=titles)
    assert all(titles.values())


@pytest.mark.live
def test_a_certificate_is_looked_up_in_the_public_logs(browser, record):
    page = browser.new_page()
    session = page.context.new_cdp_session(page)
    session.send("Network.enable")
    answers = []
    session.on("Network.responseReceived", lambda event: answers.append(event["response"]))
    page.goto("https://example.com/", wait_until="commit")
    page.wait_for_timeout(300)
    compliance = answers[0]["securityDetails"]["certificateTransparencyCompliance"]
    record.update(compliance=compliance)
    assert compliance == "compliant"


@pytest.mark.live
def test_a_push_subscription_has_the_address_of_google_chrome(binary, pytestconfig, server, record, tmp_path):
    """Chrome gives the address of a test server on every channel but the stable one (0218)."""
    import apostate

    context = apostate.launch_persistent_context(
        tmp_path, fingerprint="42", geoip=False, locale=harness.LOCALE, timezone=harness.TIMEZONE,
        headless=not pytestconfig.getoption("--headed"), binary_path=binary)
    try:
        context.grant_permissions(["notifications"], origin=server.origin)
        page = context.new_page()
        page.goto(f"{server.origin}/frame.html")
        host = page.evaluate(PUSH)
    finally:
        context.close()
    record.update(host=host)
    assert host == "fcm.googleapis.com"
