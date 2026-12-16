#!/usr/bin/env python3
"""Checks on the pages in this repo that are generated or hand-built, without a browser. Needs Node.

1. The Personnel Management Regulations pages are current: the generator, run in a copy, makes the same pages
   (the "Updated" stamp aside, which a separate script sets from the edit history).
2. No page was left with the generator's placeholder date ("Updated recently").
3. Every page has a language, a title, exactly one h1, and unique ids.
4. Every relative link and file reference in the guide, SOP and home pages lands on a file that exists, and every
   same-page #link has a target.
5. Each SOP page's JSON-LD parses and names its type and title.

Run: python3 tests/test_generated.py
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlparse



def copy_description_inputs(copy: Path) -> None:
    """The generators read the app description (marin.yml), the home cards (home.json), the shell's description.js and its catalog copy (sites.json)."""
    for name in ("marin.yml", "home.json"):
        shutil.copy(ROOT / name, copy / name)
    (copy / "vendor/marinos").mkdir(parents=True, exist_ok=True)
    shutil.copy(ROOT / "vendor/marinos/description.js", copy / "vendor/marinos/description.js")
    shutil.copy(ROOT / "vendor/marinos/sites.json", copy / "vendor/marinos/sites.json")

class _VisibleText(HTMLParser):
    """The text a page shows: everything outside script and style elements."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self._hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self._hidden += 1
        else:
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self._hidden:
            self._hidden -= 1

    def handle_data(self, data):
        if not self._hidden:
            self.parts.append(data)


def visible_text(html: str) -> str:
    parser = _VisibleText()
    parser.feed(html)
    parser.close()
    return "".join(parser.parts)

ROOT = Path(__file__).resolve().parents[1]
GUIDE_FOLDERS = ["engage-marin", "public-engagement-plan"]  # the Playbook, and the Public Engagement Plan (hidden)


def forwarding(page):
    """A page that only forwards to another (the Playbook's old step and box addresses)."""
    return 'http-equiv="refresh"' in page.read_text(encoding="utf-8")


def guide_pages(folder, pattern="*.html"):
    return sorted(p for p in (ROOT / folder).glob(pattern) if not forwarding(p))


PAGES = sorted(p for p in [ROOT / "index.html", ROOT / "search.html", *(p for folder in GUIDE_FOLDERS for p in guide_pages(folder)), *(ROOT / "sop").rglob("*.html")])
UPDATED = re.compile(r'<p class="doc-updated">Updated [^<]*</p>')


def attr_values(html: str, name: str):
    return re.findall(rf'\b{name}="([^"]*)"', html)


class PageTests(unittest.TestCase):
    def test_a_page_below_the_home_page_has_its_own_title_as_its_one_h1(self):
        """The shell draws the app name as an h1 unless the header says title-heading="false". A page below the home page has a
        title of its own (a guide, a regulation, a procedure), so the app name is plain text there and that title is the one h1;
        the home page has no title of its own and keeps the app name as its h1."""
        skip = {"node_modules", "vendor", ".git", "plans"}
        checked = 0
        for path in sorted(ROOT.rglob("*.html")):
            if skip & set(path.relative_to(ROOT).parts):
                continue
            html = path.read_text(encoding="utf-8")
            if "<marin-app-header" not in html:
                continue
            name = path.relative_to(ROOT).as_posix()
            checked += 1
            if name == "index.html":
                self.assertNotIn('title-heading="false"', html, "the home page keeps the app name as its h1")
                self.assertEqual(len(re.findall(r"<h1[\s>]", html)), 0, "the home page has no h1 of its own")
            else:
                self.assertIn('title-heading="false"', html.split("</marin-app-header>")[0], f"{name}: the app name is plain text")
                self.assertEqual(len(re.findall(r"<h1[\s>]", html)), 1, f"{name}: the page's own title is its one h1")
        self.assertGreater(checked, 50, "the pages with the shell header were found")

    def test_pages_found(self):
        self.assertGreaterEqual(len(PAGES), 20)

    def test_guides_are_current(self):
        """Every guide built from Markdown matches what the generator makes from its source and config."""
        guides = sorted(p.parent.parent.name for p in ROOT.glob("*/data/guide.json"))
        self.assertIn("engage-marin", guides)
        with tempfile.TemporaryDirectory() as temp:
            copy = Path(temp) / "repo"
            (copy / "scripts").mkdir(parents=True)
            for script in ("build-guide.js", "guide-schema.js", "doc-nav.js", "doc-pager.js", "shell-chrome.js", "sync-security-meta.py"):
                shutil.copy(ROOT / "scripts" / script, copy / "scripts" / script)
            shutil.copy(ROOT / "security.json", copy / "security.json")
            copy_description_inputs(copy)
            shutil.copytree(ROOT / "schema", copy / "schema")
            for slug in guides:
                shutil.copytree(ROOT / slug, copy / slug)
            result = subprocess.run(["node", "scripts/build-guide.js"], cwd=copy, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            stale = []
            for slug in guides:
                guide = Path(slug)
                for page in sorted([*(ROOT / guide).glob("*.html"), ROOT / guide / "structured-data.json"]):
                    made = copy / guide / page.name
                    if UPDATED.sub("", page.read_text(encoding="utf-8")) != UPDATED.sub("", made.read_text(encoding="utf-8")):
                        stale.append(f"{slug}/{page.name}")
            self.assertEqual(stale, [], f"These files differ from what the generator makes; run node scripts/build-guide.js then node scripts/stamp-updated-dates.js: {stale}")

    def test_a_minimal_guide_builds_from_markdown_and_a_small_config(self):
        """A second guide needs only Markdown and a small config: no lifecycle, limits, terms or links."""
        with tempfile.TemporaryDirectory() as temp:
            copy = Path(temp) / "repo"
            (copy / "scripts").mkdir(parents=True)
            for script in ("build-guide.js", "guide-schema.js", "doc-nav.js", "doc-pager.js", "shell-chrome.js", "sync-security-meta.py"):
                shutil.copy(ROOT / "scripts" / script, copy / "scripts" / script)
            shutil.copy(ROOT / "security.json", copy / "security.json")
            copy_description_inputs(copy)
            shutil.copytree(ROOT / "schema", copy / "schema")
            guide = copy / "handbook"
            (guide / "source").mkdir(parents=True)
            (guide / "data").mkdir()
            (guide / "source/handbook.md").write_text(
                "# Handbook\n\n## Welcome\n\nThis handbook explains how we work.\n\n## Meetings\n\nWe meet weekly.\n\n### Agenda\n\n- Updates\n- Decisions\n\n## Contacts\n\nAsk your supervisor.\n",
                encoding="utf-8")
            (guide / "data/guide.json").write_text(json.dumps({
                "slug": "handbook", "name": "Team Handbook", "description": "How the team works.", "audience": "County of Marin staff",
                "publisher": "County of Marin", "baseUrl": "https://data.marincounty.gov/handbook", "source": "../source/handbook.md",
                "indexPage": "Welcome", "titles": {"Welcome": "Team Handbook"},
                "groups": [{"name": "Overview", "pages": ["Team Handbook"]}, {"name": "Working together", "pages": ["Meetings", "Contacts"]}]}), encoding="utf-8")
            result = subprocess.run(["node", "scripts/build-guide.js", "handbook"], cwd=copy, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(sorted(p.name for p in guide.glob("*.html")), ["contacts.html", "index.html", "meetings.html"])
            home = (guide / "index.html").read_text(encoding="utf-8")
            self.assertIn("Working together", home)
            self.assertIn('href="meetings.html"', home)
            self.assertNotIn("doc-steps", home, "No lifecycle bar when the guide has no lifecycle")
            data = json.loads((guide / "structured-data.json").read_text(encoding="utf-8"))
            self.assertEqual(len(data["@graph"][0]["hasPart"]), 3)
            # A bad config is refused with a plain message.
            (guide / "data/guide.json").write_text(json.dumps({"slug": "handbook"}), encoding="utf-8")
            bad = subprocess.run(["node", "scripts/build-guide.js", "handbook"], cwd=copy, capture_output=True, text=True)
            self.assertNotEqual(bad.returncode, 0)
            self.assertIn('is missing "name"', bad.stderr)

    def test_guide_configs_match_the_schema(self):
        """Each guide's data/guide.json is valid against schema/guide.schema.json, and a bad one is refused."""
        for config in sorted(ROOT.glob("*/data/guide.json")):
            result = subprocess.run(["node", "-e", """
              const { validate } = require('./scripts/guide-schema.js');
              const schema = require('./schema/guide.schema.json');
              const data = require(process.argv[1]);
              const errors = validate(schema, data);
              const bad = validate(schema, { ...data, unexpected: true });
              console.log(JSON.stringify({ errors, refused: bad.length > 0 }));
            """, str(config)], cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            out = json.loads(result.stdout)
            self.assertEqual(out["errors"], [], f"{config.parent.parent.name}: {out['errors']}")
            self.assertTrue(out["refused"], "an unknown setting must be refused")

    def test_engage_marin_structured_data(self):
        data = json.loads((ROOT / "engage-marin/structured-data.json").read_text(encoding="utf-8"))
        graph = {node.get("@type"): node for node in data["@graph"]}
        guide = graph["CreativeWork"]
        pages = guide_pages("engage-marin")
        listed = {part["@id"] for part in guide["hasPart"]}
        for page in pages:
            name = "" if page.name == "index.html" else page.name
            self.assertIn(f"https://data.marincounty.gov/engage-marin/{name}", listed, f"{page.name} is in the guide's hasPart")
        steps = guide["mainEntity"]["step"]
        self.assertEqual([s["name"] for s in steps], ["Plan", "Create", "Partner", "Launch", "Monitor", "Organize", "Update", "Close"])
        for page in pages:
            html = page.read_text(encoding="utf-8")
            blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
            self.assertEqual(len(blocks), 1, f"{page.name}: one JSON-LD block")
            self.assertEqual(json.loads(blocks[0])["@type"], "TechArticle", f"{page.name}: JSON-LD parses")

    def test_the_playbook_is_one_page_in_the_steps_layout(self):
        """The Playbook's steps are the shell's steps layout on one page; the old step and box addresses forward to it."""
        html = (ROOT / "engage-marin" / "index.html").read_text(encoding="utf-8")
        links = re.findall(r'<nav class="steps" data-steps[^>]*><ol>(.*?)</ol>', html, re.S)[0]
        steps = re.findall(r'<a href="#([a-z0-9-]+)">(\d+)\. ([^<]+)</a>', links)
        self.assertEqual([s[2] for s in steps], ["Plan", "Create", "Partner", "Launch", "Monitor", "Organize", "Update", "Close"])
        for step, number, name in steps:
            self.assertRegex(html, rf'<section class="step" id="{step}" aria-labelledby="{step}-heading"><h2 id="{step}-heading">{name}</h2>')
        ids = set(attr_values(html, "id"))
        stubs = [p for p in (ROOT / "engage-marin").glob("*.html") if forwarding(p)]
        self.assertGreater(len(stubs), 8)
        for stub in stubs:
            target = re.search(r'url=index\.html#([^"]+)"', stub.read_text(encoding="utf-8")).group(1)
            self.assertIn(target, ids, f"{stub.name} forwards to #{target}, which is not on the page")
        for step in steps:
            self.assertEqual(len(re.findall(r'<h1[\s>]', html)), 1)

    def test_no_placeholder_dates(self):
        left = [str(p.relative_to(ROOT)) for p in PAGES if "Updated recently" in p.read_text(encoding="utf-8")]
        self.assertEqual(left, [], f"Run node scripts/stamp-updated-dates.js: {left}")

    def test_page_basics(self):
        for page in PAGES:
            html = page.read_text(encoding="utf-8")
            name = str(page.relative_to(ROOT))
            self.assertRegex(html, r'<html[^>]*\blang="en', f"{name}: lang")
            self.assertRegex(html, r"<title>[^<]+</title>", f"{name}: title")
            if page != ROOT / "index.html":  # the app's home page has no page heading of its own
                self.assertEqual(len(re.findall(r"<h1[\s>]", html)), 1, f"{name}: exactly one h1")
            ids = attr_values(html, "id")
            self.assertEqual(sorted({i for i in ids if ids.count(i) > 1}), [], f"{name}: duplicate ids")

    def test_links_and_files_exist(self):
        for page in PAGES:
            html = page.read_text(encoding="utf-8")
            name = str(page.relative_to(ROOT))
            ids = set(attr_values(html, "id"))
            for ref in attr_values(html, "href") + attr_values(html, "src"):
                if not ref or ref.startswith(("data:", "mailto:", "tel:", "javascript:")) or re.match(r"^[a-z]+://", ref):
                    continue
                parsed = urlparse(ref)
                if not parsed.path:
                    if parsed.fragment:
                        self.assertIn(parsed.fragment, ids, f"{name}: #{parsed.fragment} has no target")
                    continue
                target = (page.parent / unquote(parsed.path)).resolve()
                if str(target).startswith(str(ROOT)) and not parsed.path.startswith("/"):
                    ok = target.is_file() or (target.is_dir() and (target / "index.html").is_file())
                    self.assertTrue(ok, f"{name}: {ref} does not exist")

    @staticmethod
    def listed_sop_pages():
        """The SOP pages named by the structured list (sop/sops.json). The others stay in place but are left off every list."""
        graph = json.loads((ROOT / "sop" / "sops.json").read_text(encoding="utf-8"))["@graph"]
        ids = {i["item"]["@id"] for n in graph if "itemListElement" in n for i in n["itemListElement"]}
        listed = []
        for page in sorted((ROOT / "sop").glob("*.html")):
            block = re.search(r'<script type="application/ld\+json">(.*?)</script>', page.read_text(encoding="utf-8"), re.S)
            if block and any(n.get("@id") in ids for n in ([json.loads(block.group(1))] + (json.loads(block.group(1)).get("@graph") or []))):
                listed.append(page)
        return listed

    def test_hidden_pages_ask_search_engines_to_skip_them(self):
        """The SOPs and the Public Engagement Plan stay reachable by address but carry noindex."""
        pages = [*(ROOT / "sop").rglob("*.html"), *(ROOT / "public-engagement-plan").glob("*.html")]
        self.assertGreater(len(pages), 20)
        for page in pages:
            self.assertIn('<meta name="robots" content="noindex">', page.read_text(encoding="utf-8"), f"{page.relative_to(ROOT)}: noindex")

    def test_hidden_collections_are_in_no_list(self):
        """The SOPs and the Public Engagement Plan are hidden: their pages stay, but no search list names them."""
        index = json.loads((ROOT / "search-index.json").read_text(encoding="utf-8"))
        self.assertFalse([e for e in index["entries"] if e["k"] == "SOP" or "public-engagement-plan" in e["h"]])
        self.assertFalse([s["src"] for s in index["sets"] if s["kind"] == "SOP" or "public-engagement-plan" in s["src"]])

    def test_the_shared_stylesheet_imports_files_that_exist(self):
        """docs.css pulls in the shell styles and the navigation styles; a wrong path leaves every document set unstyled."""
        css = ROOT / "docs.css"
        imports = re.findall(r'@import url\("([^"]+)"\)', css.read_text(encoding="utf-8"))
        self.assertTrue(imports)
        for target in imports:
            self.assertTrue((css.parent / target).resolve().is_file(), f"docs.css imports {target}, which does not exist")

    def test_search_files_are_current(self):
        result = subprocess.run(["node", str(ROOT / "scripts" / "build-search-index.js"), "--check"], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_every_document_has_the_set_navigation(self):
        """Each guide page, PMR and SOP has the left navigation (scripts/doc-nav.js), with exactly one current link: its own page."""
        pages = [p for folder in GUIDE_FOLDERS for p in guide_pages(folder)]
        pages += [p for p in (ROOT / "pmrs").glob("pmr-*.html")]
        pages += self.listed_sop_pages()
        self.assertGreater(len(pages), 40)
        for page in sorted(pages):
            html = page.read_text(encoding="utf-8")
            if "data-steps" in html:  # a page in the steps layout has the steps in its left column instead
                continue
            navs = re.findall(r'<aside class="doc-nav".*?</aside>', html, re.S)
            self.assertEqual(len(navs), 1, f"{page.relative_to(ROOT)}: one doc-nav")
            current = re.findall(r'<a href="([^"]+)" aria-current="page"', navs[0])
            self.assertEqual(current, [page.name], f"{page.relative_to(ROOT)}: the current link is its own page")

    def test_the_list_page_and_the_navigation_list_the_same_documents(self):
        """A set's list page (#set-groups) and the left navigation of its documents link the same pages, in the same order."""
        links = lambda html: re.findall(r'<a href="(?:\./)?([^"#]+)"', html)
        for folder, page in (("pmrs", ROOT / "pmrs" / "pmr-1.html"), ("sop", self.listed_sop_pages()[0])):
            index = (ROOT / folder / "index.html").read_text(encoding="utf-8")
            cards = re.search(r'<div class="docs-grid docs-grid--2" id="set-groups">(.*?)</div>(?:<section|<!--/set-groups-->)', index, re.S)
            self.assertTrue(cards, f"{folder}/index.html: the cards of the set")
            nav = re.search(r'<div class="doc-nav__groups" id="doc-nav-groups">(.*?)</aside>', page.read_text(encoding="utf-8"), re.S)
            self.assertTrue(nav, f"{page.relative_to(ROOT)}: the left navigation")
            self.assertTrue(links(cards.group(1)), f"{folder}/index.html: the cards list documents")
            self.assertEqual(links(cards.group(1)), links(nav.group(1)), f"{folder}: the list page and the navigation list the same documents in the same order")

    def test_regulations_link_to_their_neighbours(self):
        """Each PMR page ends with Previous and Next links, in the order of the manual: the first has no Previous, the last no Next."""
        pages = sorted((ROOT / "pmrs").glob("pmr-*.html"), key=lambda p: int(re.search(r"(\d+)", p.stem).group(1)))
        self.assertGreater(len(pages), 20)
        for i, page in enumerate(pages):
            html = page.read_text(encoding="utf-8")
            prev = re.findall(r'class="doc-pager__prev" href="([^"]+)"', html)
            nxt = re.findall(r'class="doc-pager__next" href="([^"]+)"', html)
            self.assertEqual(prev, [pages[i - 1].name] if i else [], f"{page.name}: Previous")
            self.assertEqual(nxt, [pages[i + 1].name] if i < len(pages) - 1 else [], f"{page.name}: Next")

    def test_the_search_list_names_text_files_that_exist(self):
        """search-index.json names the text file of each set (for snippets); each exists and every entry has a name, a place to open and text."""
        doc = json.loads((ROOT / "search-index.json").read_text(encoding="utf-8"))
        self.assertTrue(doc["sets"])
        for entry in doc["sets"]:
            path = ROOT / entry["src"]
            self.assertTrue(path.is_file(), f"{entry['src']} exists")
            for e in json.loads(path.read_text(encoding="utf-8")):
                self.assertTrue(e["n"] and e["h"], f"{entry['src']}: {e}")
                self.assertTrue((path.parent / e["h"].split("#")[0]).is_file(), f"{entry['src']}: {e['h']} opens a page")

    def test_every_search_result_opens_a_place_that_exists(self):
        """Each entry of search-index.json and of every set file it names opens a page, at a heading or term the page has."""
        doc = json.loads((ROOT / "search-index.json").read_text(encoding="utf-8"))
        places = {ROOT / e["h"] for e in doc["entries"]}
        for s in doc["sets"]:
            places |= {(ROOT / s["src"]).parent / e["h"] for e in json.loads((ROOT / s["src"]).read_text(encoding="utf-8"))}
        missing = []
        for place in sorted(places):
            file, _, anchor = str(place).partition("#")
            if not Path(file).is_file() or (anchor and f'id="{anchor}"' not in Path(file).read_text(encoding="utf-8")):
                missing.append(str(place.relative_to(ROOT)))
        self.assertEqual(missing, [], "Fix scripts/build-search-index.js")

    def test_pages_use_the_shell_to_highlight_searched_words(self):
        """The shell marks the words a search kept for the page (marinSearchHighlight); no page carries a script of its own for it."""
        pages = list((ROOT / "pmrs").glob("pmr-*.html")) + [p for folder in GUIDE_FOLDERS for p in guide_pages(folder)] + self.listed_sop_pages()
        for page in pages:
            self.assertNotIn("doc-highlight.js", page.read_text(encoding="utf-8"), page.name)
        self.assertIn("marinSearchHighlight", (ROOT / "vendor" / "marinos" / "marinos.js").read_text(encoding="utf-8"), "the installed shell has the highlighter")
        self.assertFalse((ROOT / "doc-highlight.js").exists() or (ROOT / "search-text.css").exists(), "the copies of the shell's code and styles are gone")

    def build_regulations(self, change=None):
        """Run the regulations generator in a copy of the repo (its data optionally changed by `change(manual, regulations)`) and return the copy."""
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        copy = Path(temp.name) / "repo"
        (copy / "scripts").mkdir(parents=True)
        for script in ("build-pmrs.js", "doc-nav.js", "doc-pager.js", "doc-details.js", "shell-chrome.js", "sync-security-meta.py"):
            shutil.copy(ROOT / "scripts" / script, copy / "scripts" / script)
        shutil.copy(ROOT / "security.json", copy / "security.json")
        shutil.copy(ROOT / "index.html", copy / "index.html")
        copy_description_inputs(copy)
        shutil.copytree(ROOT / "pmrs" / "data", copy / "pmrs" / "data")
        if change:
            manual_file, regulations_file = copy / "pmrs/data/manual.jsonld", copy / "pmrs/data/regulations.jsonld"
            manual, regulations = json.loads(manual_file.read_text(encoding="utf-8")), json.loads(regulations_file.read_text(encoding="utf-8"))
            change(manual, regulations)
            manual_file.write_text(json.dumps(manual), encoding="utf-8")
            regulations_file.write_text(json.dumps(regulations), encoding="utf-8")
        result = subprocess.run(["node", "scripts/build-pmrs.js"], cwd=copy, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return copy

    def test_regulation_pages_are_current(self):
        """The regulation pages are what the generator makes from the data in this repo."""
        copy = self.build_regulations()
        stale = [p.name for p in sorted((ROOT / "pmrs").glob("*.html")) if p.read_text(encoding="utf-8") != (copy / "pmrs" / p.name).read_text(encoding="utf-8")]
        self.assertEqual(stale, [], f"These pages differ from what the generator makes; run node scripts/build-pmrs.js: {stale}")

    def test_last_checked_shows_only_when_the_data_has_a_date(self):
        """The pages show the date the data has (none when it has none); a date on the manual's source shows on every regulation, and a date on one regulation wins for that one."""
        manual = json.loads((ROOT / "pmrs/data/manual.jsonld").read_text(encoding="utf-8"))["@graph"]
        source = next(n for n in manual if n.get("@type") == "LegislationObject")
        date = next((i["value"] for i in source.get("identifier", []) if i.get("propertyID") == "local:pmr-last-checked"), None)
        pages = sorted((ROOT / "pmrs").glob("pmr-*.html"))
        if date:
            self.assertEqual([p.name for p in pages if f"<dt>Last checked</dt><dd>{date}</dd>" not in p.read_text(encoding="utf-8")], [], "every regulation shows the data's date")
        else:
            self.assertEqual([p.name for p in pages if "Last checked" in p.read_text(encoding="utf-8")], [], "the data has no date, so no page shows one")

        def whole_manual(manual, regulations):
            source = next(n for n in manual["@graph"] if n.get("@type") == "LegislationObject")
            source["identifier"] = [i for i in source.get("identifier", []) if i.get("propertyID") != "local:pmr-last-checked"]
            source["identifier"].append({"@type": "PropertyValue", "propertyID": "local:pmr-last-checked", "value": "2026-12-01"})

        copy = self.build_regulations(whole_manual)
        pages = sorted((copy / "pmrs").glob("pmr-*.html"))
        self.assertGreater(len(pages), 20)
        for page in pages:
            self.assertIn("<dt>Last checked</dt><dd>2026-12-01</dd>", page.read_text(encoding="utf-8"), page.name)

        def one_regulation(manual, regulations):
            whole_manual(manual, regulations)
            chapter = next(n for n in regulations["@graph"] if n.get("legislationIdentifier") == "PMR 24")
            chapter.setdefault("identifier", []).append({"@type": "PropertyValue", "propertyID": "local:pmr-last-checked", "value": "2026-12-15"})

        copy = self.build_regulations(one_regulation)
        self.assertIn("<dt>Last checked</dt><dd>2026-12-15</dd>", (copy / "pmrs" / "pmr-24.html").read_text(encoding="utf-8"))
        self.assertIn("<dt>Last checked</dt><dd>2026-12-01</dd>", (copy / "pmrs" / "pmr-23.html").read_text(encoding="utf-8"))

    def test_regulation_details_are_the_data_and_nothing_else(self):
        """Each regulation page shows the rows its data has, in the data's words, and a regulation with no such data has no block."""
        graph = json.loads((ROOT / "pmrs" / "data" / "regulations.jsonld").read_text(encoding="utf-8"))["@graph"]
        chapters = [n for n in graph if n.get("codificationLevel") == "chapter"]
        self.assertGreater(len(chapters), 20)

        def local(node, key):
            return next((i["value"] for i in node.get("identifier", []) if i.get("propertyID") == f"local:pmr-{key}-as-written"), None)

        def checked(node):
            return next((i["value"] for i in node.get("identifier", []) if i.get("propertyID") == "local:pmr-last-checked"), None)

        manual = json.loads((ROOT / "pmrs" / "data" / "manual.jsonld").read_text(encoding="utf-8"))["@graph"]
        source = next(n for n in manual if n.get("@type") == "LegislationObject")

        for node in chapters:
            number = node["legislationIdentifier"].replace("PMR", "").strip()
            html = (ROOT / "pmrs" / f"pmr-{number}.html").read_text(encoding="utf-8")
            expected = [(t, v) for t, v in [("Effective", local(node, "effective-date")), ("Applies from", node.get("legislationDateOfApplicability")),
                                            ("Version dated", node.get("legislationDateVersion")), ("Prepared by", local(node, "prepared-by")),
                                            ("Approved by", local(node, "approved-by")), ("Last checked", checked(node) or checked(source))] if v]
            block = re.search(r'<section class="doc-details".*?</section>', html, re.S)
            if not expected:
                self.assertIsNone(block, f"PMR {number}: no data, no block")
                continue
            shown = re.findall(r"<dt>(.*?)</dt><dd>(.*?)</dd>", block.group(0))
            self.assertEqual(shown, [(t, v.replace("&", "&amp;")) for t, v in expected], f"PMR {number}: the details are the data's")

    def test_regulations_can_be_cited_from_the_data(self):
        """Each regulation's Copy menu has Citation, with the manual's name; the effective date is on the page only where the data has one."""
        graph = json.loads((ROOT / "pmrs" / "data" / "regulations.jsonld").read_text(encoding="utf-8"))["@graph"]
        for node in [n for n in graph if n.get("codificationLevel") == "chapter"]:
            number = node["legislationIdentifier"].replace("PMR", "").strip()
            html = (ROOT / "pmrs" / f"pmr-{number}.html").read_text(encoding="utf-8")
            self.assertIn('<marin-actions context="page" for="article" file-name="pmr-', html, f"PMR {number}: the page group")
            self.assertIn('data-citation-base="County of Marin, Personnel Management Regulations" data-citation-prefix="PMR"', html, f"PMR {number}: the manual")
            effective = next((i["value"] for i in node.get("identifier", []) if i.get("propertyID") == "local:pmr-effective-date-as-written"), None)
            found = re.search(r'data-citation-effective="([^"]*)"', html)
            self.assertEqual(found.group(1) if found else None, effective, f"PMR {number}: the effective date is the data's, or absent")

    def test_the_glossary_is_the_defined_terms_and_each_links_to_its_definition(self):
        """The glossary has every term the data defines, A to Z, each with the data's definition and a link that lands on a heading of the page that defines it."""
        data = json.loads((ROOT / "pmrs" / "data" / "definitions.jsonld").read_text(encoding="utf-8"))["@graph"]
        terms = sorted((n for n in data if n["@type"] == "DefinedTerm"), key=lambda n: n["name"].lower())
        self.assertGreater(len(terms), 20)
        html = (ROOT / "pmrs" / "glossary.html").read_text(encoding="utf-8")
        shown = re.findall(r'<dt id="([^"]+)">(.*?)</dt><dd>(.*?)</dd>', html)
        self.assertEqual([name for _, name, _ in shown], [t["name"] for t in terms], "every term, A to Z")
        for (term_id, _, definition), term in zip(shown, terms):
            self.assertEqual(term_id, term["@id"].split("/")[-1])
            text = re.sub(r"\s*<a [^>]*>[^<]*</a>", "", definition).replace("&amp;", "&").replace("&#39;", "'").replace("&quot;", '"')
            self.assertEqual(text, term["description"], f"{term['name']}: the definition is the data's")
            link = re.search(r'<a class="doc-glossary__source" href="([^"]+)">', definition)
            self.assertIsNotNone(link, f"{term['name']}: a link to where it is defined")
            page, anchor = link.group(1).split("#")
            self.assertIn(f'id="{anchor}"', (ROOT / "pmrs" / page).read_text(encoding="utf-8"), f"{term['name']}: {link.group(1)} lands on a heading")
        letters = re.findall(r'<h2 id="letter-([A-Z])">', html)
        self.assertEqual(letters, sorted(set(t["name"][0].upper() for t in terms)), "a heading for each letter that has a term, in order")
        self.assertEqual(len(re.findall(r'<aside class="doc-nav".*?aria-current="page"[^>]*>Glossary', html, re.S)), 1, "the glossary is marked in its own navigation")

    def test_the_glossary_is_in_every_regulations_navigation_and_on_the_list_page(self):
        for page in sorted((ROOT / "pmrs").glob("pmr-*.html")):
            nav = re.search(r'<aside class="doc-nav".*?</aside>', page.read_text(encoding="utf-8"), re.S).group(0)
            self.assertIn('<summary>Reference</summary><ul><li><a href="glossary.html">Glossary</a></li></ul>', nav, f"{page.name}: Reference, Glossary")
        self.assertIn('<h2 id="reference">Reference</h2><ul><li><a href="./glossary.html">Glossary</a></li></ul>', (ROOT / "pmrs" / "index.html").read_text(encoding="utf-8"))

    def test_every_numbered_section_ends_with_its_own_copy_menu(self):
        """Each numbered section of each regulation ends with the shell's action buttons for that section (Copy with Citation, and Share); none in Source; no separate copy buttons."""
        for page in sorted((ROOT / "pmrs").glob("pmr-*.html")):
            html = page.read_text(encoding="utf-8")
            sections = re.findall(r'<section id="section-([0-9]+-[0-9]+)"><h2 id="\1">', html)
            self.assertTrue(sections, page.name)
            for section_id in sections:
                group = re.search(rf'<marin-actions context="section" for="#section-{section_id}" item="([^"]+)" url="#{section_id}" file-name="pmr-{section_id}" data-section-id="{section_id}"></marin-actions></section>', html)
                self.assertIsNotNone(group, f"{page.name}: {section_id} ends with its actions")
                self.assertEqual(group.group(1), section_id.replace("-", "."), f"{page.name}: {section_id}: named for its number")
            self.assertEqual(html.count("data-section-id="), len(sections), f"{page.name}: one set of actions for each numbered section")
            source = re.search(r'<section><h2 id="source">.*?</section>', html, re.S).group(0)
            self.assertNotIn("marin-actions", source, f"{page.name}: none in Source")
            self.assertNotIn('class="doc-actions"', html, f"{page.name}: none of the older buttons")
            self.assertNotIn("section-actions", html, f"{page.name}: no separate copy buttons")

    def test_html_text_helpers_do_not_leave_a_tag_behind_or_decode_twice(self):
        """The helpers that make plain text out of our pages: one pass of decoding, tags and script text gone, and no tag rebuilt from what was left."""
        script = r"""
        const { decodeEntities, stripTags, removeElements } = require('./scripts/html-text.js');
        const results = {
          once: decodeEntities('&amp;lt;b&amp;gt; &lt;i&gt; Fish &amp; Chips &#39;x&#39; &quot;y&quot;'),
          nested: stripTags('<<script>script>alert(1)</script>'),
          lessThan: stripTags('a < b and c > d'),
          blocks: stripTags('<p>One</p><p>Two</p><style>p{color:red}</style><script>alert(1)</script><!-- note -->end', ' ').replace(/\s+/g, ' ').trim(),
          quoted: stripTags('<a title="x>y">link</a>', ''),
          anchor: stripTags('Heading<a class="heading-anchor" href="#x" aria-label="Link">#</a> and <a href="/y">a real link</a>', ' ', (name, tag) => name === 'a' && tag.includes('class="heading-anchor"')).replace(/\s+/g, ' ').trim(),
          joined: removeElements('<div><scr<script></script>ipt>bad</script>keep</div>', ['script', 'style']),
          kept: removeElements('<p>a</p><script>x</script><p>b</p>', ['script']),
        };
        console.log(JSON.stringify(results));
        """
        out = subprocess.run(["node", "-e", script], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        got = json.loads(out.stdout)
        self.assertEqual(got["once"], "&lt;b&gt; <i> Fish & Chips 'x' \"y\"", "each reference is decoded once: &amp;lt; stays &lt;")
        self.assertNotIn("<script", got["nested"].lower(), "no script tag is rebuilt from what was left")
        self.assertEqual(got["lessThan"], "a < b and c > d", "a < in the text stays")
        self.assertEqual(got["blocks"], "One Two end", "tags, comments, and the text of script and style are dropped")
        self.assertEqual(got["quoted"], "link", "a > inside a quoted attribute does not end the tag")
        self.assertEqual(got["anchor"], "Heading and a real link", "a heading's # anchor is dropped, a real link keeps its text")
        self.assertNotIn("<script", got["joined"].lower(), "removing an element does not join the rest into a new one")
        self.assertEqual(got["kept"], "<p>a</p><p>b</p>", "the rest of the markup is kept")

    def test_sop_navigation_is_current(self):
        result = subprocess.run(["node", str(ROOT / "scripts" / "build-sop-nav.js"), "--check"], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_sop_json_ld(self):
        for page in sorted((ROOT / "sop").glob("*.html")):
            if page.name == "index.html":
                continue  # the list of SOPs, not an SOP
            html = page.read_text(encoding="utf-8")
            blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
            self.assertTrue(blocks, f"{page.name}: JSON-LD block")
            for block in blocks:
                data = json.loads(block)
                node = data if "@type" in data else (data.get("@graph") or [{}])[0]
                self.assertTrue(node.get("@type") and node.get("name"), f"{page.name}: JSON-LD has a type and a name")


if __name__ == "__main__":
    unittest.main()
