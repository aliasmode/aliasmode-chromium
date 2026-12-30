"""The mouse and the wheel that a DevTools client drives look like a mouse of the claimed system.

Stock Chrome makes every wheel step a scroll of its own: one notch for any distance, one jump, always
cancelable. A press without a force has the pressure 0, and a pointer stands on any fraction of a pixel.
"""

from __future__ import annotations

import pytest

import harness

PAGE = """<!doctype html><body style="height:20000px;margin:0"><script>
  window.log = { wheel: [], scroll: [], end: [] };
  addEventListener("wheel", (e) => log.wheel.push([e.deltaY, e.wheelDeltaY, e.cancelable, e.timeStamp]), { passive: false });
  addEventListener("scroll", () => log.scroll.push(scrollY));
  addEventListener("scrollend", () => log.end.push(performance.now()));
</script>"""

# Pixels in one tick, and whether the page glides.
SYSTEMS = {"windows": (100, True), "linux": (120, True), "macos": (40, False)}


def test_a_scripted_wheel_step_is_a_wheel_step_of_the_claimed_system(persona, binary, record, tmp_path):
    from playwright.sync_api import sync_playwright

    tick, glides = SYSTEMS[persona]
    with sync_playwright() as playwright:
        context = playwright.chromium.launch_persistent_context(
            str(tmp_path), executable_path=binary, headless=True, no_viewport=True,
            args=harness.switches(harness.Launch(persona, "42")))
        page = context.pages[0]
        page.set_content(PAGE)
        page.mouse.move(300, 300)
        page.mouse.wheel(0, 3 * tick)
        page.wait_for_timeout(200)
        page.mouse.wheel(0, tick)
        page.wait_for_function("log.end.length", timeout=5000)
        page.mouse.wheel(0, -tick)
        page.wait_for_function("log.end.length > 1", timeout=5000)
        log = page.evaluate("log")
        context.close()
    record.update(log)
    assert [step[:3] for step in log["wheel"]] == [[3 * tick, -360, True], [tick, -120, False], [-tick, 120, True]]
    assert max(log["scroll"]) == 4 * tick and log["scroll"][-1] == 3 * tick
    assert any(place % tick for place in log["scroll"]) == glides, log["scroll"]  # seen on its way, also by a slow computer
    assert [log["end"][0] - log["wheel"][1][3] > 450, log["end"][1] - log["wheel"][2][3] > 450] == [True, True]


@pytest.mark.parametrize("ratio", [1, 1.25])
def test_a_scripted_press_is_the_press_of_a_mouse(binary, record, tmp_path, ratio):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        context = playwright.chromium.launch_persistent_context(
            str(tmp_path), executable_path=binary, headless=True, no_viewport=True,
            args=[*harness.switches(harness.Launch("windows", "42")), f"--force-device-scale-factor={ratio}"])
        page = context.pages[0]
        page.set_content("""<!doctype html><script>window.log = [];
          for (const type of ["pointermove", "pointerdown", "pointerup"])
            addEventListener(type, (e) => log.push([type, e.clientX * devicePixelRatio, e.clientY * devicePixelRatio, e.pressure]));
        </script>""")
        client = context.new_cdp_session(page)
        for kind in ("mouseMoved", "mousePressed", "mouseReleased"):
            client.send("Input.dispatchMouseEvent", {"type": kind, "x": 351.05, "y": 216.5, "clickCount": 1,
                                                     "button": "none" if kind == "mouseMoved" else "left"})
        log = page.evaluate("log")
        context.close()
    record.update(log=log)
    assert [(kind, pressure) for kind, _, _, pressure in log] == [("pointermove", 0), ("pointerdown", 0.5), ("pointerup", 0)]
    places = [place for _, x, y, _ in log for place in (x, y)]
    assert all(abs(place - round(place)) < 0.001 for place in places), places
    assert abs(places[0] - 351.05 * ratio) <= 0.51 and abs(places[1] - 216.5 * ratio) <= 0.51, places


def test_a_client_s_script_is_not_a_person(binary, record, tmp_path):
    """Playwright runs every script as if a person had clicked. The page got no event for that."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        context = playwright.chromium.launch_persistent_context(
            str(tmp_path), executable_path=binary, headless=True,
            args=harness.switches(harness.Launch("windows", "42")))
        page = context.pages[0]
        page.set_content("<button>x</button>")
        page.evaluate("1")
        read = "[navigator.userActivation.hasBeenActive, navigator.userActivation.isActive]"
        before = page.evaluate(read)
        opened = page.evaluate("!!window.open('about:blank')")
        page.click("button")
        after = page.evaluate(read)
        context.close()
    record.update(before=before, opened=opened, after=after)
    assert (before, opened, after) == ([False, False], True, [True, True])


def test_a_client_s_choice_is_the_choice_of_a_person(binary, record, tmp_path):
    """Playwright sets a list or a date by a script, which sends both events itself."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        context = playwright.chromium.launch_persistent_context(
            str(tmp_path), executable_path=binary, headless=True,
            args=harness.switches(harness.Launch("windows", "42")))
        page = context.pages[0]
        page.set_content("""<!doctype html><select><option>a<option>b</select><input type="date"><script>
          window.log = [];
          for (const type of ["input", "change"])
            addEventListener(type, (e) => log.push([e.target.localName, type, e.isTrusted, document.activeElement === e.target]));
        </script>""")
        page.select_option("select", "b")
        page.fill("input", "2020-02-03")
        by_client = page.evaluate("log.splice(0)")
        by_page = page.evaluate("document.querySelector('select').dispatchEvent(new Event('change', { bubbles: true })), log")
        context.close()
    record.update(by_client=by_client, by_page=by_page)
    assert by_client == [[control, kind, True, True] for control in ("select", "input") for kind in ("input", "change")]
    assert by_page == [["select", "change", False, False]]
