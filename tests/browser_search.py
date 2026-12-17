#!/usr/bin/env python3
"""Browser test of Marin Docs' search, served over HTTP from this repository: the box on the home page, the results page
(search.html), the search on the regulations' list page and in the left navigation, and the lists they read (search-sources.json).

The App Shell tests <marin-search> itself. This checks what is Docs' own: the box covers the home cards, Enter opens the results
page, results sit under Marin Docs then Marin Pulse, a shared link brings the search back, a list that fails to load says so, a
set's search covers and gives back its cards or navigation, the searched words are marked on the page a result opens, and nothing
scrolls sideways at 320 px or logs an error.

Needs Playwright for Python and Chromium:  python3 -m pip install playwright && python3 -m playwright install chromium
Run:  python3 tests/browser_search.py
"""
from __future__ import annotations

from functools import partial
import json
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
SITES = {site["id"]: site["url"] for site in json.loads((ROOT / "vendor/marinos/sites.json").read_text(encoding="utf-8"))}  # the catalog copy the shell ships


class Handler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def wait_until(page, expression, timeout=10000):
    """Poll with evaluate: the page's Content Security Policy refuses the string evaluation wait_for_function does."""
    waited = 0
    while waited <= timeout:
        if page.evaluate(f"() => Boolean({expression})"):
            return
        page.wait_for_timeout(100)
        waited += 100
    raise AssertionError(f"Timed out waiting for: {expression}")


def searched(page, query):
    """Wait for the count line of this search, and give the count."""
    wait_until(page, f"(document.querySelector('marin-search marin-results')?.lineText?.() || '').endsWith('“{query}”')")
    return int(page.evaluate("document.querySelector('marin-search marin-results').lineText()").split()[0].replace(",", ""))


def hrefs(page):
    return page.eval_on_selector_all("marin-search a[data-search-result]", "els => els.map(e => e.href)")


def run(page, base):
    # The home page: the best results in place of the cards, and no action buttons.
    page.goto(base)
    box = page.get_by_role("searchbox", name="Search")
    box.wait_for()
    require(page.is_visible("#docs-collections") and not hrefs(page), "The cards show before anyone searches")
    require(box.get_attribute("placeholder") is None, "The box has no placeholder")
    require(page.locator("main marin-actions").count() == 0, "A home page with a search has no action buttons")
    box.fill("health")
    count = searched(page, "health")
    require(count > 8 and len(hrefs(page)) == 8 and not page.is_visible("#docs-collections"), f"The best 8 of {count} replace the cards")
    require(all(h.startswith(base) for h in hrefs(page)), f"This app's own results come first: {hrefs(page)}")
    require(page.inner_text(".app-search__more a") == f"All {count} results", "A link to every result")
    box.press("Escape")
    require(box.input_value() == "" and page.is_visible("#docs-collections"), "Escape brings the cards back")

    # Enter opens the results page: one h1, one search, every result reachable, grouped by kind.
    box.fill("health")
    box.press("Enter")
    page.wait_for_url(f"{base}search.html?q=health")
    require(searched(page, "health") == count, "The results page finds the same results")
    require(page.title() == "health | Search | Marin Docs", f"The tab title has the search: {page.title()}")
    require(page.locator("h1").all_inner_texts() == ["Search"], f"One h1: {page.locator('h1').all_inner_texts()}")
    require(page.get_attribute(".app-title__link", "href") == "./", "The app name links to the home page")
    more = page.locator(".app-search__group button")
    while more.count():
        more.first.click()
    headings = page.locator(".app-search__group h2").all_inner_texts()
    require([h.rsplit(" (", 1)[0] for h in headings] == ["Marin Docs", "Marin Pulse"], f"This app's results come first, then Marin Pulse's: {headings}")
    found = hrefs(page)
    require(len(found) == count == sum(int(h.rsplit("(", 1)[1][:-1]) for h in headings), "Every counted result can be reached")
    own = int(headings[0].rsplit("(", 1)[1][:-1])
    for href in found[:own]:
        require(href.startswith(base), f"Marin Docs results open pages of this site: {href}")
    for href in found[own:]:
        require(href.startswith(SITES["marin-pulse"]), f"Marin Pulse results open Marin Pulse: {href}")

    # A shared link brings the search back, and the hidden collections are not found.
    page.goto(f"{base}search.html?q=grievance")
    searched(page, "grievance")
    require(f"{base}pmrs/pmr-24.html" in hrefs(page), f"A regulation is found: {hrefs(page)}")
    page.goto(f"{base}search.html?q=engagement")
    require(searched(page, "engagement") > 0 and not [h for h in hrefs(page) if "/sop/" in h or "/public-engagement-plan/" in h], "Hidden collections stay out")

    # No match: the way back.
    page.goto(f"{base}search.html?q=zzzzqqxx")
    require(searched(page, "zzzzqqxx") == 0, "Nothing matches")
    require(page.get_by_role("link", name="Marin Docs home page").get_attribute("href") == base, "No match links to the home page")

    # One list that does not load is said; when none load there is no count. Try again reads them.
    page.route("**/data/search-index.json", lambda r: r.fulfill(status=500, body=""))
    page.goto(f"{base}search.html?q=probation")
    searched(page, "probation")
    require("Some results could not load." in page.inner_text(".app-search__results"), "A list that fails is said")
    page.route("**/search-index.json", lambda r: r.fulfill(status=500, body=""))
    page.goto(f"{base}search.html?q=novato")
    wait_until(page, "document.querySelector('marin-search marin-results .results-line')?.innerText.trim() === 'Search could not load.'")
    page.unroute("**/data/search-index.json")
    page.unroute("**/search-index.json")
    page.get_by_role("button", name="Try again").click()
    require(searched(page, "novato") > 0, "Try again brings the results")

    # The regulations' list page: results in place of the cards; Escape brings them back; a result marks the words on its page.
    page.goto(f"{base}pmrs/")
    box = page.get_by_role("searchbox", name="Search")
    box.fill("probation")
    require(searched(page, "probation") > 10 and not page.is_visible("#set-groups"), "The results replace the cards")
    require(page.locator(".app-search--set mark.search-hit").count() > 0, "Results show where the words are")
    box.press("Escape")
    require(page.is_visible("#set-groups") and not hrefs(page), "Escape brings the cards back")
    box.fill("24.3")
    searched(page, "24.3")
    require(hrefs(page)[0] == f"{base}pmrs/pmr-24.html#24-3", f"A section number finds the section first: {hrefs(page)[:3]}")
    box.fill("probation")
    searched(page, "probation")
    page.locator(f'a[data-search-result][href="{base}pmrs/pmr-35.html"]').click()
    page.wait_for_url(f"{base}pmrs/pmr-35.html")
    require(page.locator("article mark.search-hit").count() > 0, "The words are marked on the page")

    # The left navigation of a regulation and of a guide page: names only, in place of the groups.
    for address, word in (("pmrs/pmr-35.html", "probation"), ("engage-marin/moderation.html", "comments")):
        page.goto(base + address)
        box = page.get_by_role("searchbox", name="Search")
        box.fill(word)
        require(searched(page, word) > 0 and not page.is_visible("#doc-nav-groups"), f"{address}: the results replace the navigation")
        require(page.locator(".doc-nav .search-snippet").count() == 0, f"{address}: the navigation lists names only")
        box.press("Escape")
        require(page.is_visible("#doc-nav-groups"), f"{address}: Escape brings the navigation back")

    # Narrow screen.
    page.set_viewport_size({"width": 320, "height": 700})
    for address in ("", "search.html?q=health", "pmrs/", "pmrs/pmr-35.html"):
        page.goto(base + address)
        toggle = page.locator(".doc-nav__toggle")
        if toggle.count():
            # On a phone the outline starts closed behind a button that names the set and the document; it opens the search too.
            require(toggle.get_attribute("aria-expanded") == "false" and not page.is_visible("#doc-nav-groups"), f"{address}: the outline starts closed on a phone")
            require("PMR 35" in toggle.inner_text(), f"{address}: the closed outline names the document being read")
            toggle.click()
            require(toggle.get_attribute("aria-expanded") == "true" and page.is_visible("#doc-nav-groups"), f"{address}: the button opens the outline")
        page.get_by_role("searchbox", name="Search").fill("health")
        searched(page, "health")
        require(page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), f"No horizontal scroll at 320 px: {address or 'home'}")
    page.set_viewport_size({"width": 1200, "height": 800})


def main():
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Handler, directory=str(ROOT)))
    Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}/"
    problems = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        for scheme in ("light", "dark"):
            context = browser.new_context(color_scheme=scheme, viewport={"width": 1200, "height": 800})
            # The shell reads the MarinOS catalog from outside; answer it locally.
            context.route(SITES["marin-os"] + "**", lambda r: r.fulfill(status=200, content_type="application/json", headers={"access-control-allow-origin": "*"}, body="[]"))
            page = context.new_page()
            page.on("pageerror", lambda e: problems.append(str(e)))
            page.on("console", lambda m: problems.append(m.text) if m.type == "error" and "ERR_" not in m.text and "Failed to load resource" not in m.text and "[Marin App Shell] Search:" not in m.text else None)
            run(page, base)
            context.close()
        browser.close()
    server.shutdown()
    require(not problems, f"Console or page errors: {problems}")
    print("Marin Docs search (light and dark): PASS")


if __name__ == "__main__":
    main()
