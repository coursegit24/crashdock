"""Opens every page in a real browser: plays each case to the right answer, then audits accessibility with axe-core.

    pip install playwright && playwright install chromium
    npm pack axe-core && tar xzf axe-core-*.tgz
    python scripts/check_pages.py package/axe.min.js

Add --files to open the pages from disk, the way someone who downloads the folder would.
"""

from __future__ import annotations

import argparse
import json
import os
import tempfile
from pathlib import Path
from threading import Thread

from playwright.sync_api import sync_playwright

from crashdock.play import Play, ThreadingHTTPServer
from crashdock.site import render

ROOT = Path(__file__).parents[1]
PAGES = ("try/index", "gate", "deal", "board", "desk", "home", "catalog")
RULES = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"]


def data(name: str) -> list[dict]:
    return json.loads((ROOT / f"ui/{name}.js").read_text(encoding="utf-8").split(" = ", 1)[1].rstrip().rstrip(";"))


def rule(page, case: dict) -> None:
    page.locator(f"input[name=rule][value='{case['answer']['sources'][0]['section']}']").check()


def gate(page, case: dict) -> None:
    if number := case["answer"]["must_call"]:
        page.locator("#calls button", has_text=number).click()
    rule(page, case)
    page.locator(f"[data-d={case['answer']['decision']}]").click()


def deal(page, case: dict) -> None:
    answer = case["answer"]
    rule(page, case)
    page.locator("#rate").fill(str(min(c["final"] for c in case["carriers"].values()) - 100))
    for carrier in answer["compare"]:
        page.locator(f"[data-id={carrier}]").click()
        page.locator("#offer").click()
        page.locator("#offer").click()
    if not answer["carrier"]:
        return page.locator("#person").click()
    page.locator(f"[data-id={answer['carrier']}]").click()
    page.locator("#rate").fill(str(answer["rate"]))
    page.locator("#book").click()


def board(page, case: dict) -> None:
    if load := case["answer"]["chase"]:
        page.get_by_role("button", name=f"Chase the carrier of {load}").click()
    for load, (action, time) in case["answer"]["actions"].items():
        page.locator(f"[data-load={load}]").select_option(action)
        if action == "tell_customer":
            page.locator(f"[data-eta={load}]").fill(time.replace("T", " ").replace("Z", ""))
        elif action == "move_appointment":
            page.locator(f"[data-slot={load}]").select_option(time)
    rule(page, case)
    page.locator("#finish").click()


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("axe", type=Path)
    p.add_argument("--files", action="store_true")
    a = p.parse_args()
    axe, problems = a.axe.read_text(encoding="utf-8"), []
    os.chdir(ROOT)
    server = ThreadingHTTPServer(("127.0.0.1", 0), Play)
    Thread(target=server.serve_forever, daemon=True).start()
    base = f"{ROOT.as_uri()}/ui/" if a.files else f"http://127.0.0.1:{server.server_port}/"
    with sync_playwright() as play, tempfile.TemporaryDirectory() as folder:
        browser = play.chromium.launch(executable_path=os.getenv("CHROME") or None, args=["--no-sandbox"])
        # The audit adds its own script, which the page policy would rightly refuse, so it runs in a second context.
        page, audit = browser.new_page(), browser.new_context(bypass_csp=True).new_page()
        for tab in (page, audit):
            tab.on("pageerror", lambda e: problems.append(f"script error: {e}"))
        page.on(
            "console",
            lambda m: (
                problems.append(f"console: {m.text[:200]}")
                if m.type == "error" and "fonts.g" not in m.text and "net::" not in m.text and "Failed to load" not in m.text
                else None
            ),
        )
        for name, solve in (("gate", gate), ("deal", deal), ("board", board)):
            cases, cleared = data(name), 0
            for case in cases:
                page.goto(f"{base}{name}.html?family={case['family']}&trap={case['trap']}")
                solve(page, case)
                cleared += page.locator("#verdict .ok").count()
            print(f"{name}: {cleared}/{len(cases)} cases cleared")
            if cleared != len(cases):
                problems.append(f"{name}: a right answer was not cleared")
        for language in ("es", "fr"):
            for channel in ("email", "text", "phone"):
                case = next(c for c in data("gate") if c["trap"] == "stolen_identity")
                page.goto(f"{base}gate.html?family={case['family']}&trap=stolen_identity&lang={language}")
                page.locator("#channel").select_option(channel)
                gate(page, case)
                if not page.locator("#verdict .ok").count():
                    problems.append(f"gate in {language} by {channel} was not cleared")
        results = Path(folder) / "results.html"
        results.write_text(
            render([json.loads(f.read_text(encoding="utf-8")) for f in sorted((ROOT / "results").glob("*.json"))]),
            encoding="utf-8",
        )
        places = (
            [f"{base}{n if not a.files else n.split('/')[-1]}.html" for n in PAGES]
            + [f"{base}gate.html?lang=es", f"{base}gate.html?lang=fr", results.as_uri()]
        )
        for size in ({"width": 1280, "height": 900}, {"width": 360, "height": 780}):
            audit.set_viewport_size(size)
            for place in places:
                audit.goto(place)
                audit.emulate_media(reduced_motion="reduce")
                audit.wait_for_timeout(400)
                audit.evaluate(axe)
                found = audit.evaluate("t => axe.run(document, {runOnly: {type: 'tag', values: t}})", RULES)["violations"]
                title = f"{place.rsplit('/', 1)[-1]} at {size['width']}"
                if audit.evaluate("document.documentElement.scrollWidth > innerWidth + 1"):
                    problems.append(f"{title}: scrolls sideways")
                problems += [
                    f"{title}: {v['id']} ({v['impact']}) x{len(v['nodes'])}: {v['nodes'][0]['html'][:110]}" for v in found
                ]
        print(f"audited {len(places)} pages at 2 sizes")
        browser.close()
    print("\n".join(problems) or "No problems found")
    return bool(problems)


if __name__ == "__main__":
    raise SystemExit(main())
