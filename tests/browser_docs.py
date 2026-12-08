#!/usr/bin/env python3
"""Browser test of the three kinds of page in Marin Docs, over HTTP with Playwright.

- A Personnel Management Regulations page: the Interactive and Original text tabs, the Required/Permitted and topic
  filter chips, Share.
- A Standard operating procedure page: the Text and Flow tabs (and the arrow keys), the flow steps that expand, the
  Download menu with its HTML and JSON files, Share.
- A Public engagement plan page: Share and the PDF link.
On every page: no console errors, every button has a name, icon-only buttons have a tooltip, nothing visible runs off
the edge at desktop and phone width.  Needs Playwright for Python with Chromium.  Run: python3 tests/browser_docs.py
"""
from __future__ import annotations

import json
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
SOP = "sop/airfield-inspection-and-hazard-identification.html"
GUIDE = "public-engagement-plan/glossary.html"
OVERFLOW = """() => [...document.querySelectorAll('body *')]
    .filter((e) => !e.closest('.visually-hidden') && e.getBoundingClientRect().right > innerWidth + 1 && getComputedStyle(e).position !== 'fixed' && !e.closest('pre, table, .flow-chart, [class*=chart]'))
    .map((e) => e.tagName + '.' + e.className).slice(0, 5)"""


def require(condition, message):
    if not condition:
        raise AssertionError(message)


class Handler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


PAGE = 'main marin-actions[context="page"]'


def choose(page, group, action, item):
    """Open an action button's menu in `group` and choose `item` (a selector inside the menu)."""
    page.click(f"{group} [data-marin-action={action}]")
    page.click(f"{group} [data-marin-action={action}] + .menu-panel {item}")


def said(page, group, words):
    page.wait_for_function(f"() => document.querySelector('{group} .action-status')?.textContent === {words!r}")


def common(page, name, url):
    unnamed = page.evaluate("""() => [...document.querySelectorAll('button, [role=button], a.action-button')]
        .filter((b) => !(b.getAttribute('aria-label') || b.textContent || '').trim()).map((b) => b.outerHTML.slice(0, 90))""")
    require(not unnamed, f"{name}: every button has a name: {unnamed}")
    tips = page.evaluate("""() => [...document.querySelectorAll('.action-button')].filter((b) => !(b.textContent || '').trim() && !b.title).length""")
    require(tips == 0, f"{name}: icon-only buttons have a tooltip")
    require(page.locator(PAGE).count() == 1 and page.locator(f"{PAGE} [data-marin-action=share]").count() == 1, f"{name}: one page group, with Share")
    choose(page, PAGE, "share", "button[data-share=link]")
    said(page, PAGE, "Link copied.")
    require(page.evaluate("navigator.clipboard.readText()").split("#")[0].rstrip("/") == url.rstrip("/"), f"{name}: Share copies the page link")
    require(not page.evaluate(OVERFLOW), f"{name}: nothing visible runs off the edge at 1200 px: {page.evaluate(OVERFLOW)}")
    page.set_viewport_size({"width": 390, "height": 800})
    page.wait_for_timeout(200)
    require(not page.evaluate(OVERFLOW), f"{name}: nothing visible runs off the edge at 390 px: {page.evaluate(OVERFLOW)}")
    page.set_viewport_size({"width": 1200, "height": 900})


def tabs(page, name, first, second, first_panel, second_panel):
    require(page.get_attribute(first, "aria-selected") == "true" and page.is_visible(first_panel) and page.is_hidden(second_panel), f"{name}: starts on the first tab")
    page.click(second)
    require(page.get_attribute(second, "aria-selected") == "true" and page.get_attribute(first, "aria-selected") == "false", f"{name}: clicking selects the tab")
    require(page.is_visible(second_panel) and page.is_hidden(first_panel), f"{name}: the panels swap")
    page.focus(second)
    page.keyboard.press("ArrowLeft")
    require(page.get_attribute(first, "aria-selected") == "true" and page.is_visible(first_panel), f"{name}: arrow keys move between tabs")


def check_sop(browser, base):
    context = browser.new_context(viewport={"width": 1200, "height": 900}, permissions=["clipboard-read", "clipboard-write"], accept_downloads=True)
    page = context.new_page()
    problems = []
    page.on("pageerror", lambda e: problems.append(str(e)))
    page.on("console", lambda m: problems.append(m.text) if m.type == "error" and "404" not in m.text else None)
    url = base + SOP
    page.goto(url)
    page.wait_for_selector("#view-tab-text")
    tabs(page, "SOP", "#view-tab-text", "#view-tab-flow", "#text-view", "#flow-view")
    page.click("#view-tab-flow")
    toggles = page.locator("#flow-view [aria-expanded]")
    require(toggles.count() >= 1, "SOP: the flow view has steps that open")
    first = toggles.first
    first.click()
    require(first.get_attribute("aria-expanded") == "true", "SOP: a flow step opens")
    first.click()
    require(first.get_attribute("aria-expanded") == "false", "SOP: and closes again")
    page.click("#view-tab-text")

    # Download menu: Text, HTML, Markdown and the document's JSON.
    toggle = page.locator(f"{PAGE} [data-marin-action=download]")
    require(toggle.get_attribute("aria-expanded") == "false", "SOP: the menu starts closed")
    toggle.click()
    items = page.locator(f"{PAGE} [data-marin-action=download] + .menu-panel button").all_text_contents()
    require(toggle.get_attribute("aria-expanded") == "true" and items == ["Text", "HTML", "Markdown", "JSON"], f"SOP: the menu opens with the files: {items}")
    page.keyboard.press("Escape")
    require(toggle.get_attribute("aria-expanded") == "false", "SOP: Escape closes the menu")
    toggle.click()
    with page.expect_download() as info:
        page.click(f"{PAGE} [data-marin-action=download] + .menu-panel button[data-format=json]")
    data = json.loads(Path(info.value.path()).read_text(encoding="utf-8"))
    require(data.get("@type") or data.get("@graph"), "SOP: the JSON download is the document's JSON-LD")
    require(info.value.suggested_filename == SOP.split("/")[-1].replace(".html", ".json"), f"SOP: the JSON file is named for the page: {info.value.suggested_filename}")
    said(page, PAGE, "JSON file downloaded.")
    common(page, "SOP", url)
    require(not problems, f"SOP: console or page errors: {problems}")
    context.close()


def check_guide(browser, base):
    context = browser.new_context(viewport={"width": 1200, "height": 900}, permissions=["clipboard-read", "clipboard-write"])
    page = context.new_page()
    problems = []
    page.on("pageerror", lambda e: problems.append(str(e)))
    page.on("console", lambda m: problems.append(m.text) if m.type == "error" and "404" not in m.text else None)
    url = base + GUIDE
    page.goto(url)
    page.wait_for_selector(f"{PAGE} [data-marin-action=share]")
    require(page.locator("a.action-button[href$='.pdf']").count() == 0, "Guide: no PDF link (the source PDF is internal)")
    common(page, "Guide", url)
    # The page's own title is its one h1; the app name is plain text that still links home.
    visible = page.eval_on_selector_all("h1", "els => els.filter(e => e.getClientRects().length).map(e => e.className)")
    require(visible == ["doc-title"], f"Guide: the page title is the one visible h1: {visible}")
    require(page.eval_on_selector(".app-title", "e => e.tagName") == "P" and page.locator(".app-title a.app-title__link").count() == 1, "Guide: the app name is plain text that links home")
    require(not problems, f"Guide: console or page errors: {problems}")
    context.close()


def check_engage_marin(browser, base):
    """The Engage Marin pages: the shell's page group (Copy, Download, Share, Bookmark, Print) with the guide's JSON in Download."""
    context = browser.new_context(viewport={"width": 1200, "height": 900}, permissions=["clipboard-read", "clipboard-write"], accept_downloads=True)
    page = context.new_page()
    problems = []
    page.on("pageerror", lambda e: problems.append(str(e)))
    url = base + "engage-marin/moderation.html"
    page.goto(url)
    page.wait_for_selector(f"{PAGE} [data-marin-action=share]")
    require("structured-data.json" not in page.inner_text("article.content"), "Engage Marin: no Data section on the page")
    require(page.locator(PAGE).evaluate("el => el.previousElementSibling.className") == "doc-updated", "Engage Marin: the actions sit below the date")
    order = page.eval_on_selector_all(f"{PAGE} .action-group > *", "els => els.map(e => (e.querySelector('[data-marin-action]') || e).dataset.marinAction)")
    require(order == ["copy", "download", "share", "bookmark", "print"], f"Engage Marin: action order: {order}")
    choose(page, PAGE, "copy", "button[data-format=text]")
    said(page, PAGE, "Copied as text.")
    html = page.evaluate("async () => { const [item] = await navigator.clipboard.read(); return await (await item.getType('text/html')).text(); }")
    require(html.startswith("<h1>Moderation</h1>") and "style=" not in html and "class=" not in html and "<strong" not in html and "Bookmark" not in html, f"Engage Marin: rich copy is clean HTML: {html[:120]}")
    choose(page, PAGE, "copy", "button[data-format=markdown]")
    said(page, PAGE, "Copied as Markdown.")
    require(page.evaluate("navigator.clipboard.readText()").startswith("# Moderation\n\nEngage Marin uses automated tools"), "Engage Marin: Markdown copy")
    page.click(f"{PAGE} [data-marin-action=download]")
    items = page.locator(f"{PAGE} [data-marin-action=download] + .menu-panel button").all_text_contents()
    require(items == ["Text", "HTML", "Markdown", "JSON (this page)", "JSON (whole guide)"], f"Engage Marin: Download options: {items}")
    page.keyboard.press("Escape")
    for fmt, name in (("text", "moderation.txt"), ("html", "moderation.html"), ("markdown", "moderation.md"), ("json", "moderation.json"), ("guide-json", "engage-marin-structured-data.json")):
        page.click(f"{PAGE} [data-marin-action=download]")
        with page.expect_download() as info:
            page.click(f"{PAGE} [data-marin-action=download] + .menu-panel button[data-format={fmt}]")
        require(info.value.suggested_filename == name, f"Engage Marin: {fmt} downloads as {name}: {info.value.suggested_filename}")
    said(page, PAGE, "JSON file downloaded.")
    require(not problems, f"Engage Marin: console or page errors: {problems}")
    context.close()


def check_pager(browser, base):
    """Previous has its arrow to the left of the text, and Next has its arrow to the right."""
    page = browser.new_page(viewport={"width": 1200, "height": 900})
    page.goto(base + "engage-marin/moderation.html")
    prev = page.locator(".doc-pager__prev .doc-pager__direction")
    nxt = page.locator(".doc-pager__next .doc-pager__direction")
    require(prev.evaluate("el => el.firstElementChild && el.firstElementChild.tagName") == "svg" and prev.inner_text().strip() == "Previous", "Pager: Previous has the arrow to the left of its text")
    require(nxt.evaluate("el => el.lastElementChild && el.lastElementChild.tagName") == "svg" and nxt.inner_text().strip() == "Next", "Pager: Next has the arrow to the right of its text")
    require(page.locator(".doc-pager svg").evaluate_all("els => els.every((e) => e.getAttribute('aria-hidden') === 'true')"), "Pager: the arrows are hidden from assistive technology")
    gap = page.evaluate("() => { const links = [...document.querySelectorAll('.doc-nav li a')]; return links.slice(2, 5).map((a, i) => a.getBoundingClientRect().top - links[i + 1].getBoundingClientRect().top); }")
    require(all(g < 36 for g in gap), f"Guide outline: link rows are close together: {gap}")
    page.close()


def check_steps(browser, base):
    """The Playbook is one page in the shell's steps layout: the steps in the left column, one at a time, with the shell's Next and Previous.
    The old step and box addresses forward to it, and the pages outside the process keep the document layout."""
    page = browser.new_page(viewport={"width": 1200, "height": 900})
    problems = []
    page.on("pageerror", lambda e: problems.append(str(e)))
    page.goto(base + "engage-marin/index.html")
    require(page.locator("h1.doc-title").inner_text() == "Engage Marin Playbook" and "Quick start" not in page.inner_text("body"), "Steps: the page is the Playbook")
    labels = page.locator("nav.steps[data-steps] li a .step-name").all_inner_texts()
    require(labels == ["1. Plan", "2. Create", "3. Partner", "4. Launch", "5. Monitor", "6. Organize", "7. Update", "8. Close"], f"Steps: the eight steps in order: {labels}")
    require(page.locator("nav.steps a[aria-current=step] .step-name").inner_text() == "1. Plan" and page.locator("section.step:visible").count() == 1, "Steps: the first step is current and is the only one shown")
    page.click("nav.steps a:has-text('Partner')")
    require(page.url.endswith("#partner") and page.locator("nav.steps a[aria-current=step] .step-name").inner_text() == "3. Partner", "Steps: choosing a step opens it and marks it")
    require(page.locator("nav.steps a:has-text('Plan') .step-state").inner_text() == "Completed" and page.locator("nav.steps a:has-text('Close') .step-state").inner_text() == "Up next", "Steps: the steps before are completed and the ones after are up next")
    boxes = page.locator("section.step:visible .step-box h3").all_inner_texts()
    require(boxes == ["Why partners matter", "Community partners"], f"Steps: the pages of the step are its boxes: {boxes}")
    require(page.locator(".steps-toc-holder a").all_inner_texts() and "Community partners" in " ".join(page.locator(".steps-toc-holder a").all_inner_texts()), "Steps: On this page lists the boxes")
    page.click("section.step:visible .steps-pager [data-next-step]")
    require(page.url.endswith("#launch"), f"Steps: Next goes to the next step: {page.url}")
    page.goto(base + "engage-marin/campaigns.html")
    page.wait_for_url("**/index.html#create-campaigns")
    require(page.locator("nav.steps a[aria-current=step] .step-name").inner_text() == "2. Create" and page.locator("#create-campaigns").is_visible(), "Steps: an old page address forwards to its box")
    page.goto(base + "engage-marin/create.html")
    page.wait_for_url("**/index.html#create")
    require(page.locator("nav.steps a[aria-current=step] .step-name").inner_text() == "2. Create", "Steps: an old step address forwards to the step")
    ref = page.locator("aside .steps-reference a").all_inner_texts()
    require(ref == ["About Engage Marin", "How it works", "Example engagement", "Content limits", "Community guidelines", "Moderation", "Brand assets", "Before you begin", "Links", "Learn"], f"Steps: the reference pages are listed under the steps: {ref}")
    page.goto(base + "engage-marin/moderation.html")
    require(page.locator("nav.doc-steps").count() == 0 and page.locator(".doc-nav").count() == 1 and page.locator("nav.breadcrumb-nav").count() == 0 and page.locator("marin-app-header").count() == 1, "A reference page has the document layout, the shell header and no breadcrumb")
    require(page.locator(".doc-nav h2:has-text('Playbook') + ul a").inner_text() == "Engage Marin Playbook", "A reference page's menu leads back to the Playbook")
    require(not problems, f"Steps: page errors: {problems}")
    page.close()


def check_reference_pages(browser, base):
    """The pages outside the steps: Links and Learn are in the Reference group, and their links open the right places."""
    page = browser.new_page(viewport={"width": 1200, "height": 900})
    page.goto(base + "engage-marin/links.html")
    require(page.locator(".doc-nav a[aria-current=page]").inner_text() == "Links" and page.locator("h1.doc-title").inner_text() == "Links", "Links: the page is in the Reference group")
    hrefs = page.locator("article.content a[href^='https://']").evaluate_all("els => els.map((e) => e.getAttribute('href'))")
    require(hrefs == ["https://engage.marincounty.gov", "https://engage.marincounty.gov/about/community-guidelines"], f"Links: the Engage Marin links: {hrefs}")
    # engage.marincounty.gov is this site (App Shell 2.20.0): same tab, no new-tab or outside-site words.
    require(page.locator("article.content a[target]").count() == 0, "Links: the Engage Marin links open in the same tab")
    require(not any("new tab" in x or "external site" in x for x in page.locator("article.content a[href^='https://']").all_inner_texts()), "Links: no new-tab or outside-site words")
    page.goto(base + "engage-marin/learn.html")
    items = page.locator(".doc-nav h2:has-text('Reference') + ul li").all_inner_texts()
    require(page.locator(".doc-nav a[aria-current=page]").inner_text() == "Learn" and items[-2:] == ["Links", "Learn"], f"Learn: the page is in the Reference group, after Links: {items}")
    cards = page.locator("article.content .guide-quick-links .guide-quick-links__question").all_inner_texts()
    require(cards == ["Engage Marin 101", "Engage Marin 101 notes", "Engage Marin 101 slides", "Engage Marin 101 quiz"], f"Learn: the course and its three parts: {cards}")
    hrefs = page.locator("article.content .guide-quick-links a").evaluate_all("els => els.map((e) => e.getAttribute('href'))")
    require(hrefs[0].endswith("/marin-learn/?set=engage-marin-101") and "view=read&resource=engage-marin-101-notes" in hrefs[1] and "view=slides&resource=engage-marin-101-slides" in hrefs[2] and "view=quiz&resource=engage-marin-101-quiz" in hrefs[3], f"Learn: each card goes to its part of the course: {hrefs}")
    page.close()


def check_print(browser, base):
    """Printing a guide page, a regulation or an SOP prints the document: no navigation, search, actions or pager; the text fills the page;
    a link to another site shows its address; and Print is its own button in the page group."""
    pages = {"a regulation": "pmrs/pmr-24.html", "a guide page": "engage-marin/moderation.html", "an SOP": "sop/airfield-inspection-and-hazard-identification.html"}
    for kind, path in pages.items():
        context = browser.new_context(viewport={"width": 1000, "height": 800})
        try:
            page = context.new_page()
            page.goto(base + path)
            page.wait_for_selector("marin-app-header .app-header")
            page.evaluate("() => { window.__prints = 0; window.print = () => { window.__prints += 1; }; }")
            require(page.locator(f"{PAGE} [data-marin-action=download] + .menu-panel button", has_text="Print").count() == 0, f"{kind}: Print is not in the Download menu")
            page.click(f"{PAGE} [data-marin-action=print]")
            require(page.evaluate("window.__prints") == 1, f"{kind}: Print opens the print dialog")
            page.emulate_media(media="print")
            for selector in (".doc-nav", "marin-actions", ".toc", ".app-header", ".app-footer"):
                require(page.locator(selector).count() == 0 or not page.locator(selector).first.is_visible(), f"{kind}: {selector} is left off the print")
            if page.locator(".doc-pager").count():
                require(not page.locator(".doc-pager").first.is_visible(), f"{kind}: the pager is left off the print")
            widths = page.evaluate("() => { const r = document.querySelector('article').getBoundingClientRect(); return [r.left, r.width]; }")
            require(widths[1] > 900 and widths[0] < 40, f"{kind}: the text fills the page: {widths}")
            if page.locator("article a[href^=http]").count():
                after = page.evaluate("getComputedStyle(document.querySelector('article a[href^=http]'), '::after').content")
                require("http" in after, f"{kind}: a link to another site shows its address: {after}")
        finally:
            context.close()


def check_citation(browser, base):
    """Copy, then Citation: the citation of the section the address points at, or of the regulation when it points at none; only what the page
    already says (the manual, the heading, the effective date when the data has one), the address and the day it was copied."""
    import datetime
    import json
    graph = json.loads((ROOT / "pmrs/data/regulations.jsonld").read_text(encoding="utf-8"))["@graph"]
    chapters = [n for n in graph if n.get("codificationLevel") == "chapter"]
    has = lambda n: any(i.get("propertyID") == "local:pmr-effective-date-as-written" for i in n.get("identifier", []))
    without = next(n for n in chapters if not has(n))["legislationIdentifier"].replace("PMR", "").strip()
    today = datetime.date.today().isoformat()
    context = browser.new_context(viewport={"width": 1000, "height": 800})
    context.grant_permissions(["clipboard-read", "clipboard-write"], origin=base.rstrip("/"))
    try:
        page = context.new_page()

        def cite(path):
            page.goto(base + path)
            page.wait_for_selector(f"{PAGE} [data-marin-action=copy]")
            choose(page, PAGE, "copy", "button[data-format=citation]")
            said(page, PAGE, "Citation copied.")
            return page.evaluate("navigator.clipboard.readText()"), page.locator(f"{PAGE} .action-status:not(.action-status--alert)").inner_text()

        text, status = cite("pmrs/pmr-24.html#24-3")
        require(text == f"County of Marin, Personnel Management Regulations, PMR 24.3 Formal Grievance (effective 2005-01). {base}pmrs/pmr-24.html#24-3 (accessed {today}).", f"A section: {text!r}")
        require(status == "Citation copied.", f"The status says it was copied: {status!r}")
        text, _ = cite("pmrs/pmr-24.html")
        require(text == f"County of Marin, Personnel Management Regulations, PMR 24: Grievance Procedure (effective 2005-01). {base}pmrs/pmr-24.html (accessed {today}).", f"The regulation: {text!r}")
        text, _ = cite("pmrs/pmr-24.html#source")
        require("PMR 24: Grievance Procedure" in text and "#source" not in text and "PMR 24.3" not in text, f"A heading that is not a numbered section cites the regulation: {text!r}")
        text, _ = cite(f"pmrs/pmr-{without}.html")
        require("effective" not in text and text.startswith("County of Marin, Personnel Management Regulations, PMR "), f"No effective date in the data, none in the citation: {text!r}")
    finally:
        context.close()


def check_glossary(browser, base):
    """The glossary: reached from a regulation's navigation, found by a search of the manual, its menu has no citation, and a term's link opens
    the section that defines it."""
    context = browser.new_context(viewport={"width": 1100, "height": 800})
    try:
        page = context.new_page()
        page.goto(base + "pmrs/pmr-24.html")
        page.wait_for_selector("marin-app-header .app-header")
        page.locator(".doc-nav summary", has_text="Reference").click()
        page.locator(".doc-nav a", has_text="Glossary").click()
        page.wait_for_url("**/pmrs/glossary.html")
        require(page.locator("h1").inner_text() == "Glossary" and page.locator(".doc-nav a[aria-current=page]").inner_text() == "Glossary", "The glossary opens from the navigation and is marked there")
        require(page.locator("dl.doc-glossary dt").count() >= 20, "The terms are listed")
        page.click(f"{PAGE} [data-marin-action=copy]")
        require(page.locator(f"{PAGE} [data-marin-action=copy] + .menu-panel button").all_text_contents() == ["Text", "HTML", "Markdown"], "The glossary has no citation")
        page.keyboard.press("Escape")
        page.fill(".doc-nav marin-search input", "anniversary")
        page.wait_for_selector(".doc-nav a[data-search-result]")
        require(page.locator(".doc-nav a[data-search-result]", has_text="Anniversary Date").count() == 1, "A search of the manual finds the term")
        page.goto(base + "pmrs/glossary.html")
        page.locator("a.doc-glossary__source").first.click()
        page.wait_for_url("**/pmrs/pmr-2.html#2-1")
        require(page.locator("[id='2-1']").is_visible(), "A term's link opens the section that defines it")
    finally:
        context.close()


def check_section_copy(browser, base):
    """At the end of each numbered section: the shell's action buttons scoped to that section, Copy (Text, HTML, Markdown, Citation) and Share, with
    their own status line. No separate copy buttons; the page's own copy leaves the section's actions out; printing leaves them off."""
    import datetime
    today = datetime.date.today().isoformat()
    context = browser.new_context(viewport={"width": 1100, "height": 800})
    context.grant_permissions(["clipboard-read", "clipboard-write"], origin=base.rstrip("/"))
    try:
        page = context.new_page()
        page.goto(base + "pmrs/pmr-24.html")
        page.wait_for_selector(f"{PAGE} [data-marin-action=copy]")
        numbered = page.locator("article section > h2[id]").evaluate_all("els => els.filter((e) => /^[0-9]+-[0-9]+$/.test(e.id)).length")
        require(numbered >= 4 and page.locator("marin-actions[context=section]").count() == numbered, f"One set of actions for each numbered section: {numbered}")
        require(page.locator("section:has(h2#source) marin-actions").count() == 0, "The Source section has none")
        require(page.locator("button", has_text="Copy citation").count() == 0 and page.locator("button", has_text="Copy text").count() == 0, "No separate copy buttons: every copy function is in a Copy menu")
        group = "#section-24-3 marin-actions"
        order = page.eval_on_selector_all(f"{group} .action-group > *", "els => els.map(e => (e.querySelector('[data-marin-action]') || e).dataset.marinAction)")
        require(order == ["copy", "share"], f"A section has Copy and Share: {order}")
        require(page.get_attribute(f"{group} [data-marin-action=copy]", "aria-label") == "Copy 24.3, choose a format", "The section's buttons are named for it")
        page.click(f"{group} [data-marin-action=copy]")
        require(page.locator(f"{group} [data-marin-action=copy] + .menu-panel button").all_text_contents() == ["Text", "HTML", "Markdown", "Citation"], "The section's Copy menu has the standard formats and Citation")
        page.keyboard.press("Escape")
        # Citation: the address names no section, the menu cites its own
        choose(page, group, "copy", "button[data-format=citation]")
        said(page, group, "Citation of 24.3 copied.")
        cited = page.evaluate("navigator.clipboard.readText()")
        require(cited == f"County of Marin, Personnel Management Regulations, PMR 24.3 Formal Grievance (effective 2005-01). {base}pmrs/pmr-24.html#24-3 (accessed {today}).", f"The citation of a section: {cited!r}")
        # Markdown and Text are the shell's: that section alone
        choose(page, group, "copy", "button[data-format=markdown]")
        said(page, group, "Copied 24.3 as Markdown.")
        markdown = page.evaluate("navigator.clipboard.readText()")
        require(markdown.startswith("## 24.3 Formal Grievance") and "Grievance Form" in markdown, f"The Markdown of the section: {markdown[:80]!r}")
        require("24.4 " not in markdown and "Citation" not in markdown and "Copy" not in markdown, "Only that section, and not its actions")
        # the link to the section
        choose(page, group, "share", "button[data-share=link]")
        said(page, group, "Link to 24.3 copied.")
        require(page.evaluate("navigator.clipboard.readText()") == f"{base}pmrs/pmr-24.html#24-3", "Share copies the link to the section")
        require("Citation" not in page.evaluate("marinContentFormats(document.querySelector('article')).text"), "The page's own copy leaves the sections' actions out")
        page.emulate_media(media="print")
        require(not page.locator("marin-actions[context=section]").first.is_visible(), "The actions are left off the print")
    finally:
        context.close()


def main():
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Handler, directory=str(ROOT)))
    Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}/"
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            check_sop(browser, base)
            check_guide(browser, base)
            check_engage_marin(browser, base)
            check_pager(browser, base)
            check_reference_pages(browser, base)
            check_steps(browser, base)
            check_print(browser, base)
            check_citation(browser, base)
            check_glossary(browser, base)
            check_section_copy(browser, base)
        finally:
            browser.close()
            server.shutdown()
    print("Marin Docs browser test (guide and SOP pages): PASS")


if __name__ == "__main__":
    try:
        main()
    except AssertionError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        sys.exit(1)
