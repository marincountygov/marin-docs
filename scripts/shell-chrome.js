// The MarinOS shell around every page of Marin Docs below the home page (guides, PMRs, SOPs): the shell header (the app's name and
// its About and Updates), the page's content as the default tab, the About, Security and Updates sections, and the shell footer,
// which holds the feedback link. It is what Marin Budget does on its inner pages, and what the Marin Docs home page has.
//
//   shellBody(depth, contentHtml)   the markup from the skip link to the feedback button, for a page `depth` folders below the root
//
// The generators (build-guide.js, build-pmrs.js) call these when they write a page. A page written by hand copies the markup of one that exists.
"use strict";

const ICON = '<svg viewBox="0 0 24 24"><path d="M6 22a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h8a2.4 2.4 0 0 1 1.704.706l3.588 3.588A2.4 2.4 0 0 1 20 8v12a2 2 0 0 1-2 2z"/><path d="M14 2v5a1 1 0 0 0 1 1h5"/><path d="M10 9H8"/><path d="M16 13H8"/><path d="M16 17H8"/></svg>';
const ABOUT = "Marin Docs holds the County’s operational information, including the Personnel Management Regulations and the Engage Marin Playbook.";

const rootOf = (depth) => (depth ? "../".repeat(depth) : "./");
const depthOf = (file) => file.split("/").length - 1;

// title-heading="false": the page has its own title, which is its one h1, so the app name is plain text that still links home.
const { appDescription } = require("../vendor/marinos/description.js");
const APP_DESCRIPTION = appDescription(require("path").join(__dirname, ".."));
const header = () => `<marin-app-header app-name="Marin Docs" app-description="${APP_DESCRIPTION.replace(/&/g, "&amp;").replace(/"/g, "&quot;")}" title-heading="false"><template data-icon>${ICON}</template></marin-app-header>`;
const info = (root) => `<marin-app-info app-name="Marin Docs" repo="marin-docs" security-src="${root}security.json" security-contact-url="${root}.well-known/security.txt"><template data-about><p>${ABOUT}</p></template></marin-app-info>`;
const footer = () => '<marin-app-footer app-name="Marin Docs"></marin-app-footer>';

function shellBody(depth, content, mainClass = "page") {
  const root = rootOf(depth);
  return `<a class="skip-link" href="#main">Skip to main content</a><marin-os-banner></marin-os-banner>${header()}` +
    `<main id="main" class="${mainClass}" tabindex="-1"><div id="app-status-message" class="visually-hidden" role="status" aria-live="polite"></div><div id="start" data-tab-section="start">${content}</div>${info(root)}</main>${footer()}`;
}

// The attributes the body needs: data-app-root sends the shell's app-name link and its marin.yml lookup to the app's root.
const bodyAttrs = (depth) => ` data-app-id="marin-docs" data-app-root="${rootOf(depth)}"`;

module.exports = { shellBody, bodyAttrs, depthOf };
