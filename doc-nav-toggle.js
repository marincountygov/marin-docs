// The document set outline (scripts/doc-nav.js) starts closed on a phone (720px and under), the same way "On this page" does:
// a button at the top of the box opens it. The button names the set and the document being read, so a closed box still says
// where the reader is. On a wider screen CSS hides the button and the outline is always open (doc-nav.css). Without JavaScript
// nothing here runs and the outline stays open, so the plain HTML still works.
(() => {
  "use strict";

  const SVG = "http://www.w3.org/2000/svg";

  // Lucide "chevron-down", drawn like the shell's own icons (24x24, stroke 2).
  function caret() {
    const svg = document.createElementNS(SVG, "svg");
    for (const [name, value] of Object.entries({ viewBox: "0 0 24 24", width: "24", height: "24", fill: "none", stroke: "currentColor",
      "stroke-width": "2", "stroke-linecap": "round", "stroke-linejoin": "round", "aria-hidden": "true", focusable: "false", class: "menu-toggle__caret" })) {
      svg.setAttribute(name, value);
    }
    const path = document.createElementNS(SVG, "path");
    path.setAttribute("d", "m6 9 6 6 6-6");
    svg.append(path);
    return svg;
  }

  function wire(nav) {
    const groups = nav.querySelector(".doc-nav__groups");
    if (!groups || nav.dataset.docNav) return;
    if (!groups.id) groups.id = "doc-nav-groups";
    const set = nav.querySelector(".doc-nav__set")?.textContent.trim() || nav.getAttribute("aria-label") || "Documents";
    const current = nav.querySelector('a[aria-current="page"]')?.textContent.trim();

    const button = document.createElement("button");
    button.type = "button";
    button.className = "toc__toggle doc-nav__toggle";
    button.setAttribute("aria-expanded", "false");
    button.setAttribute("aria-controls", groups.id);
    const words = document.createElement("span");
    words.className = "doc-nav__toggle-words";
    const name = document.createElement("span");
    name.className = "doc-nav__toggle-set";
    name.textContent = set;
    words.append(name);
    if (current) {
      const here = document.createElement("span");
      here.className = "doc-nav__toggle-current";
      here.textContent = current;
      words.append(here);
    }
    button.append(words, caret());
    button.addEventListener("click", () => {
      const open = button.getAttribute("aria-expanded") !== "true";
      button.setAttribute("aria-expanded", String(open));
      nav.dataset.docNav = open ? "open" : "closed";
    });
    nav.prepend(button);
    nav.dataset.docNav = "closed";
  }

  document.querySelectorAll(".doc-nav").forEach(wire);
})();
