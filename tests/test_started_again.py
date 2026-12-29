"""The computer does not start the browser again without the command line of its profile (0282).

An installed web app made shortcuts with the folder of the profile and nothing else, so its sessions opened without the
persona and the proxy. The taskbar of Windows starts the bare program: from a pinned window, for a middle click on the
button of a running one, and for the program's name in its menu.
"""

from __future__ import annotations

import ctypes
import os
import subprocess
import sys
import time

import pytest

import harness

APP_USER_MODEL = "{9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3}"
PREVENT_PINNING, APP_ID = 9, 5


def guid(text: str) -> ctypes.Array:
    value = (ctypes.c_byte * 16)()
    ctypes.oledll.ole32.CLSIDFromString(text, ctypes.byref(value))
    return value


def browser_windows(pid: int) -> list[int]:
    """The windows of the program that have an app id, as each browser window does."""
    from ctypes import wintypes

    user, found = ctypes.windll.user32, []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def look(window, _):
        owner, name = wintypes.DWORD(), ctypes.create_unicode_buffer(40)
        user.GetWindowThreadProcessId(wintypes.HWND(window), ctypes.byref(owner))
        user.GetClassNameW(wintypes.HWND(window), name, 40)
        if owner.value == pid and name.value == "Chrome_WidgetWin_1" and window_property(window, APP_ID):
            found.append(window)
        return True

    user.EnumWindows(look, 0)
    return found


def window_property(window: int, number: int) -> int:
    """The first 16 bits of a System.AppUserModel property of a window; 0 when it has none."""
    from ctypes import wintypes

    class Key(ctypes.Structure):
        _fields_ = [("format", ctypes.c_byte * 16), ("id", wintypes.DWORD)]

    class Variant(ctypes.Structure):
        _fields_ = [("type", ctypes.c_ushort), ("reserved", ctypes.c_ushort * 3), ("value", ctypes.c_ushort), ("rest", ctypes.c_byte * 14)]

    ctypes.oledll.ole32.CoInitialize(None)
    store, value = ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))(), Variant()
    ctypes.oledll.shell32.SHGetPropertyStoreForWindow(
        wintypes.HWND(window), ctypes.byref(guid("{886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99}")), ctypes.byref(store))
    get_value = ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)(store.contents[5])
    get_value(store, ctypes.byref(Key(guid(APP_USER_MODEL), number)), ctypes.byref(value))
    return value.value


@pytest.mark.skipif(sys.platform != "win32", reason="the taskbar of Windows")
def test_the_taskbar_does_not_start_the_browser_again(binary, server, record, tmp_path):
    process = subprocess.Popen(
        [binary, *harness.switches(harness.Launch("windows", "42")), f"--user-data-dir={tmp_path}", "--no-first-run",
         "--no-default-browser-check", "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        deadline = time.time() + 40
        while not (windows := browser_windows(process.pid)) and time.time() < deadline:
            time.sleep(0.5)
        record["not for pinning"] = [window_property(window, PREVENT_PINNING) != 0 for window in windows]
    finally:
        process.terminate()
        process.wait(timeout=20)
    assert record["not for pinning"] == [True]


@pytest.mark.skipif(sys.platform != "linux", reason="Linux makes shortcuts with tools of the PATH, which the test takes the place of")
def test_an_installed_web_app_leaves_nothing_on_the_computer(binary, server, record, tmp_path):
    from playwright.sync_api import sync_playwright

    home, tools, app = tmp_path / "home", tmp_path / "tools", f"{server.cross_origin}/web-app.html"
    (home / "Desktop").mkdir(parents=True)
    tools.mkdir()
    for name in ("xdg-desktop-menu", "xdg-icon-resource", "xdg-mime"):
        (tools / name).write_text(f'#!/bin/sh\necho "$0 $*" >> {home}/asked\n')
        (tools / name).chmod(0o755)
    with sync_playwright() as playwright:
        context = playwright.chromium.launch_persistent_context(
            str(tmp_path / "profile"), executable_path=binary, args=harness.switches(harness.Launch("windows", "42")),
            env={**os.environ, "HOME": str(home), "XDG_DATA_HOME": f"{home}/data", "PATH": f"{tools}:{os.environ['PATH']}"})
        try:
            page = context.pages[0]
            page.goto(app)
            session = context.new_cdp_session(page)
            session.send("PWA.install", {"manifestId": app, "installUrlOrBundleUrl": app})
            record["installed"] = session.send("PWA.getOsAppState", {"manifestId": app})
        finally:
            context.close()
    record["desktop"] = [path.read_text() for path in (home / "Desktop").iterdir()]
    record["asked"] = (home / "asked").read_text().splitlines() if (home / "asked").exists() else []
    assert record["desktop"] == record["asked"] == []
