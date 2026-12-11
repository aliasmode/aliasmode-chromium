"""Values stock Google Chrome answers that this build answered differently.

Widevine key system access answers as in Google Chrome from the first page of a new profile
(0189), and quoted generic family names resolve as stock resolves them on the host (0099).
"""

from __future__ import annotations

import sys

import pytest


def _checks(page) -> dict:
    checks = page.get("stockParity")
    if not isinstance(checks, dict) or "error" in checks:
        pytest.fail(f"the stock parity probe failed: {checks}")
    return checks


def test_widevine_answers_as_in_google_chrome(case, record):
    if sys.platform == "darwin":
        pytest.skip("Widevine on macOS needs the signed helper (0140)")
    widevine = _checks(case.values["page"])["widevine"]
    record.update(widevine)
    assert widevine["SW_SECURE_CRYPTO"] is True
    assert widevine["SW_SECURE_DECODE"] is True
    assert widevine["HW_SECURE_ALL"] is False


def test_quoted_generic_names_resolve_as_in_stock(case, record):
    fonts = _checks(case.values["page"])["fonts"]
    record.update(fonts=fonts)
    # Stock Chrome answers the name "system-ui" itself on every platform.
    unquoted, quoted = fonts["system-ui"]
    assert quoted == unquoted
    # On Linux, fontconfig answers "serif" and "monospace" with its own faces, and
    # a Linux persona there shows them.
    if sys.platform.startswith("linux") and (case.launch.host_mode or case.launch.persona == "linux"):
        for generic in ("serif", "monospace"):
            unquoted, quoted = fonts[generic]
            assert quoted == unquoted, generic
