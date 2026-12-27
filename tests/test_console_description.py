"""Describing a value for a DevTools protocol client leaves the page as it was.

After Runtime.enable the browser describes every value that the page logs and
every error that it throws. Each case runs on a page without that command and
on a page with it: what the page counts and reads must be the same. Stock Chrome is the
control. It calls the page while it describes most of these values, which
shows that the cases measure what they say.
"""

from __future__ import annotations

import os
import shutil
from concurrent.futures import ThreadPoolExecutor

import pytest

import harness

# Each case returns [calls of hit(), a value the page reads afterwards].
SETUP = """
globalThis.calls = 0;
globalThis.hit = () => { calls++; };
globalThis.define = (object, name, descriptor) =>
    Object.defineProperty(object, name, {__proto__: null, configurable: true, ...descriptor});
globalThis.getter = (object, name) => Object.getOwnPropertyDescriptor(object, name).get;
// Logs what make() gives while Error.prepareStackTrace counts its calls, then reads the stack.
globalThis.formatted = (make, error = (value) => value) => {
    const value = make();
    Error.prepareStackTrace = () => { hit(); return 'page'; };
    try {
        console.debug(value);
        const during = calls;
        return [during, error(value).stack, calls];
    } finally { delete Error.prepareStackTrace; }
};
globalThis.replaced = (object, name, body) => {
    const old = Object.getOwnPropertyDescriptor(object, name);
    define(object, name, {get() { hit(); return old ? old.value : undefined; }, set() { hit(); }});
    try { body(); } finally {
        if (old) Object.defineProperty(object, name, old); else delete object[name];
    }
};
// Logs make(element) while the element has no style yet, then starts a transition. One runs
// only if something in between updated the style of the page.
globalThis.styled = (make, log = console.debug) => {
    const element = document.body.appendChild(document.createElement('div'));
    element.style.cssText = 'opacity: 0; transition: opacity 1s';
    log(make(element));
    element.style.opacity = 1;
    const running = element.getAnimations().length;
    element.remove();
    return [calls, running];
};
// Setting the property updates the style too, so it comes before styled().
globalThis.plugin = (name) => {
    const element = document.body.appendChild(document.createElement(name));
    element.x = 1;
    const result = styled(() => element);
    element.remove();
    return result;
};
globalThis.later = (ms) => new Promise((done) => setTimeout(done, ms));
document.body.innerHTML = '<ul id=list><li>1<li>2</ul>';
"""

STACK = {
    "an error": "formatted(() => new Error('m'))",
    "a captured stack": "formatted(() => { const o = {}; Error.captureStackTrace(o); return o; })",
    "in an object": "formatted(() => ({e: new Error('m')}), (o) => o.e)",
    "in an array": "formatted(() => [new Error('m')], (a) => a[0])",
    "in a map": "formatted(() => new Map([[1, new Error('m')]]), (m) => m.get(1))",
    "a cause": "formatted(() => new Error('m', {cause: new Error('c')}), (e) => e.cause)",
    "in a private field": "formatted(() => new (class { #e = new Error('m'); get e() { return this.#e; } }), (o) => o.e)",
    "a rejected promise": """(() => { const error = new Error('m');
        return formatted(() => { const p = Promise.reject(error); p.catch(() => 0); return p; }, () => error); })()""",
    "behind a proxy": "formatted(() => new Proxy(new Error('m'), {}), () => new Error('n'))",
    "under another name": """formatted(() => { const e = new Error('m'), get = getter(e, 'stack');
        delete e.stack; return define(e, 'x', {get}); }, (e) => ({stack: e.x}))""",
    "in console.error": """(() => { const e = new Error('m'); Error.prepareStackTrace = () => { hit(); return 'page'; };
        console.error(e); delete Error.prepareStackTrace; return [calls, e.stack.split('\\n')[0]]; })()""",
    "the function set after the call": """(() => { const e = new Error('m'); console.debug(e);
        Error.prepareStackTrace = () => 'page'; const {stack} = e; delete Error.prepareStackTrace; return [calls, stack]; })()""",
    "the name set after the call": """(() => { const e = new Error('m'); console.debug(e); e.name = 'Other';
        return [calls, e.stack.split('\\n')[0]]; })()""",
    "an accessor in its place": """(() => { const e = new Error('m'); define(Error, 'prepareStackTrace', {get: hit});
        console.debug(e); delete Error.prepareStackTrace; return [calls]; })()""",
    "uncaught": """(async () => { setTimeout(() => { Error.prepareStackTrace = hit; throw new Error('uncaught'); });
        await later(100); delete Error.prepareStackTrace; return [calls]; })()""",
    "a rejection": """(async () => { Error.prepareStackTrace = hit; Promise.reject(new Error('rejected'));
        await later(100); delete Error.prepareStackTrace; return [calls]; })()""",
}

GETTERS = {
    "Error.prototype.name": "(replaced(Error.prototype, 'name', () => console.debug(new Error('m'))), [calls])",
    "Error.prototype.message": "(replaced(Error.prototype, 'message', () => console.debug(new Error())), [calls])",
    "HTMLCollection.prototype.length": "(replaced(HTMLCollection.prototype, 'length', () => console.debug(list.children)), [calls])",
    "NodeList.prototype.length": "(replaced(NodeList.prototype, 'length', () => console.debug(list.childNodes)), [calls])",
    "Object.prototype.get": "(replaced(Object.prototype, 'get', () => console.debug(list.children)), [calls])",
    "the length of an array method": """(() => { const o = {get length() { hit(); return 0; }};
        console.debug(define(o, 'x', {get: Array.prototype.join})); return [calls]; })()""",
    "the flags of a RegExp": """(() => { const r = /a/; define(r, 'global', {get: hit}); define(r, 'x', {get: getter(RegExp.prototype, 'flags')});
        console.debug(r); return [calls]; })()""",
    "an array method that removes": """(() => { const o = {0: 1, length: 1};
        console.debug(define(o, 'x', {get: Array.prototype.pop})); return [calls, o.length]; })()""",
    "click": """(() => { const b = document.createElement('button'); b.onclick = hit;
        console.debug(define(b, 'x', {get: HTMLElement.prototype.click})); return [calls]; })()""",
    "layout": "styled((e) => define(e, 'x', {get: getter(HTMLElement.prototype, 'offsetWidth')}))",
    "Request": """(() => { const old = window.Request; window.Request = {[Symbol.hasInstance]: hit};
        console.debug(define({}, 'body', {get: Array.prototype.at})); window.Request = old; return [calls]; })()""",
    "a column of a table": "(replaced(Array.prototype, 0, () => console.table({a: 1}, 'a')), [calls])",
    "the columns of a table": """(() => { const columns = define(['a'], 1, {get() { hit(); return 'b'; }});
        console.table([{a: 1}], columns); return [calls]; })()""",
}

# Objects whose own properties the browser computes when they are listed or read.
COMPUTED = {
    "a computed style": "styled((e) => getComputedStyle(e))",
    "the style of a pseudo-element": "styled((e) => getComputedStyle(e, '::before'))",
    "a computed style behind a proxy": "styled((e) => new Proxy(getComputedStyle(e), {}))",
    "a computed style in a map": "styled((e) => new Map([[1, getComputedStyle(e)]]))",
    "a computed style in a table": "styled((e) => getComputedStyle(e), console.table)",
    "a computed style map": "styled((e) => e.computedStyleMap())",
    "the selection": "styled(() => getSelection())",
    "an embed element": "plugin('embed')",
    "an object element": "plugin('object')",
}

CASES = {**{f"stack: {name}": code for name, code in STACK.items()},
         **{f"getter: {name}": code for name, code in GETTERS.items()},
         **{f"computed: {name}": code for name, code in COMPUTED.items()}}


def _stock() -> str | None:
    return os.environ.get("CHROME_BIN") or shutil.which("google-chrome") or shutil.which("chrome")


def _evaluate(session, expression):
    answer = session.send("Runtime.evaluate", {"expression": expression, "awaitPromise": True, "returnByValue": True})
    assert "exceptionDetails" not in answer, answer
    return answer["result"].get("value")


def _open(browser, server, domains):
    """A page with a protocol session, and the console and exception events the session gets."""
    page = browser.new_page()
    page.goto(f"{server.origin}/frame.html")
    session = page.context.new_cdp_session(page)
    events: list = []
    session.on("Runtime.consoleAPICalled", lambda event: events.append(event["args"]))
    session.on("Runtime.exceptionThrown", lambda event: events.append([event["exceptionDetails"].get("exception")]))
    for domain in domains:
        session.send(f"{domain}.enable")
    _evaluate(session, SETUP)
    return page, session, events


def _run_cases(browser, server, domains):
    page, session, _ = _open(browser, server, domains)
    try:
        return {name: _evaluate(session, f"calls = 0, {code}") for name, code in CASES.items()}
    finally:
        page.close()


@pytest.fixture
def ours(binary, pytestconfig):
    import apostate

    browser = apostate.launch(
        fingerprint="42", geoip=False, locale=harness.LOCALE, timezone=harness.TIMEZONE,
        headless=not pytestconfig.getoption("--headed"), binary_path=binary,
    )
    browser.new_page()  # With a window, the browser ends with its last page.
    yield browser
    browser.close()


def _differences(without, with_client):
    return {name: [without[name], with_client[name]] for name in without if without[name] != with_client[name]}


@pytest.mark.parametrize("domains", [["Runtime"], ["Runtime", "Debugger"]], ids="-".join)
def test_a_client_does_not_change_what_the_page_reads(ours, server, record, domains):
    without = _run_cases(ours, server, [])
    record.update(without=without)
    assert without["stack: an error"] == [0, "page", 1]
    different = _differences(without, _run_cases(ours, server, domains))
    record.update(different=different)
    assert different == {}


def _stock_cases(path, server, headed):
    from patchright.sync_api import sync_playwright

    with sync_playwright() as driver:
        browser = driver.chromium.launch(
            executable_path=path, headless=not headed, chromium_sandbox=not harness._sandbox_unavailable())
        try:
            return _run_cases(browser, server, ["Runtime"])
        finally:
            browser.close()


def test_stock_chrome_calls_the_page(ours, server, record, pytestconfig):
    path = _stock()
    if not path:
        pytest.skip("Google Chrome is not installed (set CHROME_BIN)")
    # Patchright's own session has Runtime enabled in every page of stock Chrome. Without a client
    # stock answers as ours does: read in a Chrome 160 that nothing was attached to.
    without = _run_cases(ours, server, [])
    with ThreadPoolExecutor(1) as other:  # the driver of our browser has the event loop of this thread
        with_client = other.submit(_stock_cases, path, server, pytestconfig.getoption("--headed")).result()
    record.update(without=without, with_client=with_client)
    assert with_client["stack: an error"] == [1, "page", 1]
    assert set(_differences(without, with_client)) == set(CASES)


def test_the_client_gets_useful_text(ours, server, record):
    page, session, events = _open(ours, server, ["Runtime"])
    try:
        _evaluate(session, """(async () => {
            const named = () => new TypeError('message', {cause: new RangeError('reason')});
            Error.prepareStackTrace = () => 'page';
            console.debug(named(), new DOMException('stopped', 'AbortError'), {a: 1, get b() { return 2; }}, [1, 'x'],
                          list.children, document.querySelector('ul'), getComputedStyle(list));
            delete Error.prepareStackTrace;
            setTimeout(() => { throw new Error('uncaught'); });
            await later(100);
        })()""")
        page.wait_for_timeout(200)
        logged, thrown = events
    finally:
        page.close()
    record.update(logged=[value.get("description") for value in logged], thrown=thrown)
    error, dom_error, plain, array, collection, element, style = logged
    assert error["description"].startswith("TypeError: message\n    at named ("), error
    cause = {p["name"]: p.get("value", "") for p in error["preview"]["properties"]}["cause"]
    assert cause.startswith("RangeError: reason\n    at named ("), cause
    assert dom_error["description"].startswith("AbortError: stopped"), dom_error
    assert [(p["name"], p["type"], p.get("value")) for p in plain["preview"]["properties"]][0] == ("a", "number", "1")
    assert [p["value"] for p in array["preview"]["properties"]] == ["1", "x"]
    assert collection["description"] == "HTMLCollection(2)"
    assert [p["value"] for p in collection["preview"]["properties"]] == ["li", "li"]
    assert element["description"] == "ul#list"
    # Its properties are for a client that asks for them.
    assert style["description"] == "CSSStyleDeclaration"
    assert style["preview"]["overflow"] and style["preview"]["properties"] == [], style
    assert thrown[0]["description"].startswith("Error: uncaught\n    at "), thrown


@pytest.mark.parametrize("domains,rows", [(["Runtime"], False), (["Runtime", "Debugger"], True)], ids=["Runtime", "Debugger"])
def test_the_cells_of_a_table_are_for_devtools(ours, server, record, domains, rows):
    page, session, events = _open(ours, server, domains)
    try:
        _evaluate(session, "console.table([{a: 1}, {a: 2}])")
        page.wait_for_timeout(200)
        preview = events[0][0]["preview"]["properties"]
    finally:
        page.close()
    record.update(preview=preview)
    assert [p["value"] for p in preview] == ["Object", "Object"]
    assert all(("valuePreview" in p) is rows for p in preview), preview
