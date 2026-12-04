// The formats only Marin Docs has, added to the shell's action buttons (<marin-actions>, App Shell 2.21.2): the JSON of a page
// and of a whole guide or manual, and the citation of a regulation or one of its sections. The shell draws the buttons, does
// Text, HTML and Markdown, Share, Bookmark and Print, and says what happened. The generators put the details on the group:
//   data-json-label        the page's own JSON-LD, named so in the Download menu ("JSON (this page)")
//   data-guide-json        the address of the whole set's JSON, with data-guide-json-label and data-guide-name (its file name)
//   data-citation-base     the manual a citation names, with data-citation-prefix and data-citation-effective
// A section's group (context="section", data-section-id) cites that section.
// Some pages load this before the shell (both deferred), so it runs once the page has loaded.
const marinDocActions = () => {
  "use strict";

  const page = document.querySelector('main marin-actions[context="page"]');
  const cite = page?.dataset.citationBase ? page.dataset : null;

  const pageJson = () => {
    const script = document.querySelector('script[type="application/ld+json"]');
    if (!script) throw new Error("This page has no JSON-LD.");
    return script.textContent;
  };

  async function guideJson(address) {
    const response = await fetch(address);
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    return response.text();
  }

  // The citation holds only what the page already says: the manual, the document or section as it is headed, the effective
  // date when the data has one, the address, and the day it was copied.
  //   County of Marin, Personnel Management Regulations, PMR 24.3 Formal Grievance (effective 2005-01). https://…/pmr-24.html#24-3 (accessed 2026-11-24).
  // `sectionId` names the section; without it, the section the address points at, or the whole document when it points at none.
  function citation(sectionId) {
    const { citationBase: base, citationPrefix: prefix = "", citationEffective: effective } = cite;
    const id = sectionId || (location.hash.length > 1 ? decodeURIComponent(location.hash.slice(1)) : "");
    const target = id ? document.getElementById(id) : null;
    const heading = target && target.matches("h2") ? [...target.childNodes].filter((n) => !(n.nodeType === 1 && n.matches(".heading-anchor"))).map((n) => n.textContent).join("").trim() : "";
    const numbered = /^\d+(\.\d+)*\s/.test(heading); // "24.3 Formal Grievance" is a section; "Source" is not
    const what = numbered ? `${prefix} ${heading}`.trim() : (document.querySelector("article h1")?.textContent || document.title).trim();
    const accessed = new Date().toLocaleDateString("en-CA");
    const url = `${location.origin}${location.pathname}${numbered ? `#${id}` : ""}`;
    return `${base}, ${what}${effective ? ` (effective ${effective})` : ""}. ${url} (accessed ${accessed}).`;
  }

  if (page) {
    const formats = {};
    const downloads = [];
    const { jsonLabel, guideJson: guideAddress, guideJsonLabel, guideName } = page.dataset;
    if (jsonLabel) {
      formats.json = jsonLabel === "JSON" ? pageJson : { label: jsonLabel, as: "json", make: pageJson };
      downloads.push("json");
    }
    if (guideAddress && guideJsonLabel) {
      formats["guide-json"] = { label: guideJsonLabel, as: "json", fileName: `${guideName}-structured-data`, make: () => guideJson(guideAddress) };
      downloads.push("guide-json");
    }
    if (downloads.length) formats["download:extra"] = downloads;
    if (cite) {
      formats.citation = () => citation("");
      formats["copy:extra"] = ["citation"];
    }
    if (Object.keys(formats).length) marinActions(page, { formats });
  }

  if (cite) {
    document.querySelectorAll('main marin-actions[context="section"][data-section-id]').forEach((group) => {
      marinActions(group, { formats: { citation: () => citation(group.dataset.sectionId), "copy:extra": ["citation"] } });
    });
  }
};
if (typeof window.marinActions === "function") marinDocActions();
else document.addEventListener("DOMContentLoaded", marinDocActions, { once: true });
