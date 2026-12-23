"""document.lastModified is a local time in the zone Date uses, never in the computer's own."""

from __future__ import annotations

import pytest

import harness


@pytest.mark.parametrize("zone", ["Asia/Kolkata", "America/St_Johns"])
def test_last_modified_is_in_the_profile_zone(binary, pytestconfig, record, zone):
    import apostate

    browser = apostate.launch(
        fingerprint="42", geoip=False, locale=harness.LOCALE, timezone=zone,
        headless=not pytestconfig.getoption("--headed"), binary_path=binary,
    )
    try:
        # A document without a Last-Modified header answers the current time.
        read = browser.new_page().evaluate("""() => {
            const xml = new DOMParser().parseFromString('<a/>', 'text/xml');
            return {page: document.lastModified, xml: xml.lastModified, date: String(new Date()),
                    late: [document, xml].map((d) => Date.now() - new Date(d.lastModified).getTime())};
        }""")
    finally:
        browser.close()
    record.update(read=read)
    assert all(-1000 <= late < 5000 for late in read["late"]), read
