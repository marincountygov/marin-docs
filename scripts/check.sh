#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
SHELL_DIR="$ROOT_DIR/../marin-app-shell"
RUN_BROWSER=0
case "${1:-}" in
  '') ;;
  --browser) RUN_BROWSER=1 ;;
  -h|--help)
    printf 'Usage: bash scripts/check.sh [--browser]\n'
    exit 0
    ;;
  *) printf 'Unknown option: %s\n' "$1" >&2; exit 2 ;;
esac
command -v python3 >/dev/null 2>&1 || { printf 'ERROR: Python 3 is required.\n' >&2; exit 1; }

bash -n "$ROOT_DIR/scripts/check.sh"
# Every page must carry the content and referrer policy that security.json declares.
python3 "$ROOT_DIR/scripts/sync-security-meta.py" --check
python3 "$ROOT_DIR/tests/test_security_meta.py"
if [[ -f "$SHELL_DIR/scripts/install.py" ]]; then
  python3 "$SHELL_DIR/scripts/install.py" --check "$ROOT_DIR"
else
  printf 'SKIP: marin-app-shell is not next to this repo; shell integrity was not checked.\n' >&2
fi
# The audit ships with the shell release; use the installed copy so it matches the installed shell.
if [[ -f "$ROOT_DIR/vendor/marinos/audit-buttons.py" ]]; then
  python3 "$ROOT_DIR/vendor/marinos/audit-buttons.py" "$ROOT_DIR" --fail
else
  printf 'SKIP: vendor/marinos/audit-buttons.py is missing (shell older than 1.18.0); the button audit was not run.\n' >&2
fi
# An h1 has one of two sizes (Marin UI 1.41.0); this lists app CSS that sets its own size and must list nothing.
python3 "$ROOT_DIR/vendor/marinos/audit-h1.py" "$ROOT_DIR" --fail
# Outside code must be on the approved list (marin-digital-standards/security/dependencies.md). GitHub runs this on every pull request too.
if [[ -f "$ROOT_DIR/../marin-app-shell/scripts/audit-dependencies.py" && -f "$ROOT_DIR/../marin-digital-standards/security/approved-dependencies.json" ]]; then
  python3 "$ROOT_DIR/../marin-app-shell/scripts/audit-dependencies.py" "$ROOT_DIR" --fail
else
  printf 'SKIP: marin-app-shell and marin-digital-standards are not next to this repo; outside code was not checked.\n' >&2
fi
python3 "$ROOT_DIR/vendor/marinos/audit-footer.py" "$ROOT_DIR" --fail
python3 "$ROOT_DIR/vendor/marinos/audit-header.py" "$ROOT_DIR" --fail
python3 "$ROOT_DIR/vendor/marinos/audit-links.py" "$ROOT_DIR" --fail
# Copy, Download, Share, Bookmark, Print, RSS and Expand come from <marin-actions> on every page (App Shell 2.21.0); it must list nothing.
python3 "$ROOT_DIR/vendor/marinos/audit-actions.py" "$ROOT_DIR" --fail
python3 "$ROOT_DIR/vendor/marinos/audit-descriptions.py" "$ROOT_DIR" --fail
# No chart library: the shell draws every chart (App Shell 3.13.0).
python3 "$ROOT_DIR/vendor/marinos/audit-charts.py" "$ROOT_DIR" --fail
# Every MarinOS address comes from the catalog (App Shell 3.14.0); this lists one written by hand and must list nothing.
python3 "$ROOT_DIR/vendor/marinos/audit-hosts.py" "$ROOT_DIR" --fail
# Search comes from <marin-search> (App Shell 2.26.0); this lists search code of the app's own and must list nothing.
python3 "$ROOT_DIR/vendor/marinos/audit-search.py" "$ROOT_DIR" --fail
# The Engage Marin Playbook uses the steps layout; its steps come from the shell.
python3 "$ROOT_DIR/vendor/marinos/audit-steps.py" "$ROOT_DIR" --fail
# Card styles come from Marin UI (1.42.0); this lists copies and redrawn card surfaces and must list nothing.
python3 "$ROOT_DIR/vendor/marinos/audit-cards.py" "$ROOT_DIR" --fail
# Lists copy, download, file reading and upload code the app does itself; it must list nothing.
if [[ -f "$ROOT_DIR/vendor/marinos/audit-shared-helpers.py" ]]; then
  python3 "$ROOT_DIR/vendor/marinos/audit-shared-helpers.py" "$ROOT_DIR" --fail
fi

# Lists a hand-written filter column and a filters.json that breaks the schema. This app has neither, so it must list nothing.
if [[ -f "$ROOT_DIR/vendor/marinos/audit-filter-column.py" ]]; then
  python3 "$ROOT_DIR/vendor/marinos/audit-filter-column.py" "$ROOT_DIR" --fail
fi
# Heading levels, form field names and the main landmark (App Shell 2.11.0); it must list no problems.
python3 "$ROOT_DIR/vendor/marinos/audit-a11y.py" "$ROOT_DIR" --fail
# Install and offline files (App Shell 3.16.0): sw.js, the manifest and icons must match marin.yml pwa: and the pages.
python3 "$ROOT_DIR/vendor/marinos/audit-pwa.py" "$ROOT_DIR" --fail
# The home page cards match home.json (App Shell 2.17.0).
python3 "$ROOT_DIR/vendor/marinos/build-home.py" "$ROOT_DIR" --check

if command -v node >/dev/null 2>&1; then
  node --check "$ROOT_DIR/scripts/build-guide.js"
  node --check "$ROOT_DIR/scripts/build-pmrs.js"
  node --check "$ROOT_DIR/scripts/build-search-index.js"
  node --check "$ROOT_DIR/scripts/doc-nav.js"
  node --check "$ROOT_DIR/scripts/doc-pager.js"
  node --check "$ROOT_DIR/scripts/doc-details.js"
  node --check "$ROOT_DIR/scripts/html-text.js"
  node --check "$ROOT_DIR/scripts/build-sop-nav.js"
  node --check "$ROOT_DIR/scripts/sop-list.js"
  node --check "$ROOT_DIR/scripts/shell-chrome.js"
  node "$ROOT_DIR/scripts/build-search-index.js" --check
  node --check "$ROOT_DIR/scripts/guide-schema.js"
  node --check "$ROOT_DIR/scripts/stamp-updated-dates.js"
  node --check "$ROOT_DIR/sop/flow-view.js"
  python3 "$ROOT_DIR/tests/test_generated.py"
else
  printf 'SKIP: Node is unavailable; the generator and generated pages were not checked.\n' >&2
fi

if [[ "$RUN_BROWSER" == 1 ]]; then
  python3 "$ROOT_DIR/tests/browser_docs.py"
  python3 "$ROOT_DIR/tests/browser_search.py"
  # Install, offline and updates, shared by every app (App Shell 3.16.2). axe-core comes from the shell next to this repo.
  # An empty array is "unbound" under set -u in bash 3.2 (the bash macOS ships), so it is expanded only when it has items.
  PWA_ARGS=()
  AXE="$ROOT_DIR/../marin-app-shell/tests/vendor/axe-core/axe.min.js"
  [[ -f "$AXE" ]] && PWA_ARGS+=(--axe "$AXE")
  python3 "$ROOT_DIR/vendor/marinos/browser-pwa.py" "$ROOT_DIR" ${PWA_ARGS[@]+"${PWA_ARGS[@]}"}
else
  printf 'SKIP: Browser tests not requested; run with --browser to include them.\n'
fi
printf 'Requested checks completed successfully.\n'
