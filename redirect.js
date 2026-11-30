// Sends an old address to its new page, keeping any search text and section.
location.replace(document.querySelector('link[rel="canonical"]').href.split("#")[0] + location.search + location.hash);
