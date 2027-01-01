"""JavaScript in a PDF has the zone of the profile, not the one of the computer (0301).

A page cannot read what a document computes, but it can measure how long the document is busy: here a tenth of a second for
each half hour of the time of day that the document writes for a moment in winter and for one in summer. The other
document is busy for as long as the time of day that the page writes.
"""

from __future__ import annotations

import os

import pytest

import harness

WINTER, SUMMER = 1799137200000, 1782980400000  # 08:20 in UTC on 2027-01-05 and on 2026-07-02
READ = """async (moments) => {
    const pdf = (script) => {
        const objects = ["<</Type/Catalog/OpenAction 4 0 R/Pages 2 0 R>>", "<</Type/Pages/Kids[3 0 R]/Count 1>>",
            "<</Type/Page/Parent 2 0 R/MediaBox[0 0 300 300]>>", `<</S/JavaScript/JS(${script.replace(/[()]/g, "\\\\$&")})>>`];
        let text = "%PDF-1.7\\n";
        const places = objects.map((object, i) => { const at = text.length; text += `${i + 1} 0 obj\\n${object}\\nendobj\\n`; return at; });
        const table = places.map((at) => `${String(at).padStart(10, "0")} 00000 n \\n`).join("");
        text += `xref\\n0 5\\n0000000000 65535 f \\n${table}trailer<</Size 5/Root 1 0 R>>\\nstartxref\\n${text.length}\\n%%EOF`;
        return URL.createObjectURL(new Blob([text], {type: "application/pdf"}));
    };
    const busy = (script) => new Promise((resolve, reject) => {
        const embed = document.createElement("embed"), start = performance.now();
        const end = () => { clearTimeout(late); removeEventListener("message", heard); embed.remove(); };
        const heard = (event) => { if (event.data?.type === "getSelectedTextReply") { end(); resolve(performance.now() - start); } };
        const late = setTimeout(() => { end(); reject(new Error("the document never answers")); }, 20000);
        addEventListener("message", heard);
        embed.type = "application/pdf"; embed.src = pdf(script); document.body.append(embed);
        embed.postMessage({type: "getSelectedText"}, "*");  // one question: a second answer would end the next document
    });
    const wait = (halves) => `var h=${halves};var t=Date.now()+300+h*100;while(Date.now()<t){}`;
    const hours = {page: [], document: []};
    await busy(wait("0"));
    for (const moment of moments) {
        const date = new Date(moment), hour = date.getHours() + date.getMinutes() / 60;
        const same = await busy(wait(2 * hour));
        const time = await busy(wait(`2*util.printd("HH",new Date(${moment}))+util.printd("MM",new Date(${moment}))/30`));
        hours.page.push(hour);
        hours.document.push(hour + (time - same) / 200);
    }
    return hours;
}"""


@pytest.mark.parametrize("zone", ["America/Chicago", "Asia/Kolkata"])
def test_a_document_has_the_zone_of_the_page(binary, server, tmp_path, record, zone):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        context = playwright.chromium.launch_persistent_context(
            str(tmp_path), executable_path=binary, headless=True, env={**os.environ, "TZ": "Asia/Tokyo"},
            args=harness.switches(harness.Launch("windows", "42", timezone=zone)))
        page = context.pages[0]
        page.goto(f"{server.origin}/frame.html")
        for _ in range(4):  # other work on the computer can make one of the documents slower
            record.update(page.evaluate(READ, [WINTER, SUMMER]))
            if record["document"] == pytest.approx(record["page"], abs=1):
                break
        context.close()
    assert record["page"] == pytest.approx({"America/Chicago": [2 + 1 / 3, 3 + 1 / 3], "Asia/Kolkata": [13 + 5 / 6] * 2}[zone])
    assert record["document"] == pytest.approx(record["page"], abs=1), record
