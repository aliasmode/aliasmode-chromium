"""A start of the browser does not try to sign in to Windows (0281).

Chrome signs in with an empty password at the first tab of every new profile, to learn whether the account has one. Windows
logs a failed sign-in each time, and ten of them lock the account.
"""

from __future__ import annotations

import subprocess
import sys

import pytest

import harness

SIGN_INS = "{0CCE9215-69AE-11D9-BED3-505054503030}"  # the audit category "Logon", the same in every language
FAILED = """
Get-WinEvent -FilterHashtable @{LogName='Security'; Id=4625; StartTime=[datetime]'%s'} -ErrorAction SilentlyContinue |
  ForEach-Object { ([xml]$_.ToXml()).Event.EventData.Data | Where-Object Name -eq ProcessName | ForEach-Object '#text' }
"""


def powershell(command: str) -> str:
    return subprocess.run(["powershell", "-NoProfile", "-Command", command], capture_output=True, text=True, timeout=60).stdout


@pytest.mark.skipif(sys.platform != "win32", reason="only Windows is asked")
def test_a_new_profile_does_not_try_to_sign_in(server, binary, record):
    if "Failure" not in powershell(f"auditpol /get /subcategory:'{SIGN_INS}' /r"):
        pytest.skip("this computer does not log failed sign-ins, or only an administrator can read the log")
    start = powershell("Get-Date -Format o").strip()
    harness.read_page(server, binary, "memory.html", ["--fingerprint=42"])
    programs = record["failed sign-ins"] = powershell(FAILED % start).splitlines()
    assert binary.lower() not in [program.lower() for program in programs]
