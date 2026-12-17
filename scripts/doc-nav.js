// The document set outline: the left navigation of every kind of document in Marin Docs (guide pages, PMRs, SOPs).
// One function, so the three kinds cannot drift apart. The standard is written in marin-ui/docs/components.md ("Document set outline").
//
//   renderDocNav({ label, set, groups, collapse })
//     label     the accessible name of the navigation ("Guide outline", "Personnel Management Regulations")
//     set       { name, href } the set's title, linking to its list page (left out when the first group already links to the set's start)
//     groups    [{ name, items: [{ label, href, current }] }]; a group with no name is a plain list
//     search    { src }: adds the shell's search box under the set title. src is the set's search file (see build-search-index.js).
//     collapse  true: each group is a <details> and only the group that holds the current document is open (a long set);
//               false: every group is open, headed by its name
//
// Plain HTML: the outline and its details elements work without JavaScript. Exactly one item should be current; it is marked aria-current="page".
// On a phone, ../doc-nav-toggle.js closes the outline behind a button that names the set and the current document; without it, it stays open.
"use strict";

const esc = (s) => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

function renderDocNav({ label, set, groups, collapse = false, search }) {
  const list = (g) => `<ul>${g.items.map((i) => `<li><a href="${esc(i.href)}"${i.current ? ' aria-current="page"' : ""}>${esc(i.label)}</a></li>`).join("")}</ul>`;
  const body = groups.map((g) => {
    if (!g.name) return `<div>${list(g)}</div>`;
    if (!collapse) return `<div><h2>${esc(g.name)}</h2>${list(g)}</div>`;
    return `<details${g.items.some((i) => i.current) ? " open" : ""}><summary>${esc(g.name)}</summary>${list(g)}</details>`;
  }).join("");
  const title = set ? `<p class="doc-nav__set"><a href="${esc(set.href)}">${esc(set.name)}</a></p>` : "";
  const box = search ? `<marin-search mode="nav" src="${esc(search.src)}" for="#doc-nav-groups" label="Search ${esc(set ? set.name : label)}"></marin-search>` : "";
  // Every page with an outline sits one folder down (pmrs/, sop/, a guide's folder), so the script is one level up.
  return `<aside class="doc-nav" aria-label="${esc(label)}">${title}${box}<div class="doc-nav__groups" id="doc-nav-groups">${body}</div></aside>` +
    `<script src="../doc-nav-toggle.js" defer></script>`;
}

module.exports = { renderDocNav };
