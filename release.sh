#!/usr/bin/env bash
# Release of the version that is ALREADY on GitHub's main branch.
#
# Workflow (since 0.19.1): the version is built and pushed to main by Claude;
# you only run
#     git pull          (or: git fetch origin && git merge --ff-only origin/main)
#     bash release.sh   (Mac: ./release.sh - Windows: Git Bash, bash release.sh)
# `bash release.sh wikidata` repeats ONLY the Wikidata step for a version that
# is already released (after an interrupted run).
# This script commits NOTHING. It reads the version from
# cammello/constants.py, checks that your folder is exactly origin/main, tags
# that commit, pushes the tag, creates the GitHub release (which starts the
# builds in GitHub Actions) and registers the version on Wikidata (P348).
# The same script runs on macOS and on Windows (Git Bash).
set -euo pipefail

REPO_URL="https://github.com/krichel89/Cammello"
REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Every failure is reported with its line, never silently.
trap 'echo; echo "FEHLER in release.sh, Zeile ${LINENO}: ${BASH_COMMAND}" >&2' ERR

# Windows (Git Bash) closes the window the moment the script ends, so an error
# can not be read. Keep the window open at the end (only in a real terminal)
# and write everything to a log outside the repo.
RELEASE_LOG="${HOME}/cammello-release.log"
exec > >(tee "$RELEASE_LOG") 2>&1
trap 'rc=$?; echo; echo "Ende (Code ${rc}). Log: ${RELEASE_LOG}"; if [ -t 0 ]; then read -r -p "Enter zum Schliessen ... " _ || true; fi' EXIT

cd "$REPO_DIR"

# --- Version and notes file come from the code, nothing is typed in here ----
VERSION="$(sed -n "s/^__version__ = '\([^']*\)'.*/\1/p" cammello/constants.py | head -n 1)"
[ -n "$VERSION" ] || { echo "FEHLER: keine __version__ in cammello/constants.py gefunden." >&2; exit 1; }
# 0.19.1 -> notes_0191.md, 0.18.34 -> notes_01834.md (dots removed)
NOTES_FILE="notes_${VERSION//./}.md"

echo "== Cammello release v${VERSION}"
echo "   Ordner: ${REPO_DIR}"

MODE="${1:-release}"
case "$MODE" in
  release|wikidata) ;;
  *) echo "FEHLER: unbekannter Modus '${MODE}'. Erlaubt: (nichts) oder 'wikidata'." >&2; exit 1 ;;
esac

if [ "$MODE" = "wikidata" ]; then
  # Only the Wikidata step, for a version that is ALREADY released (e.g. the
  # first attempt was interrupted by Wikidata's maxlag). No tag, no release.
  echo "   Modus: nur Wikidata P348 nachholen."
  command -v git >/dev/null 2>&1 || { echo "FEHLER: git nicht gefunden." >&2; exit 1; }
  git ls-remote --exit-code --tags origin "refs/tags/v${VERSION}" >/dev/null 2>&1 || {
    echo "FEHLER: Tag v${VERSION} gibt es auf GitHub noch nicht - erst releasen (bash release.sh)." >&2
    exit 1; }
else
# --- Preconditions: stop with a clear sentence before anything is changed ----
command -v git >/dev/null 2>&1 || { echo "FEHLER: git nicht gefunden." >&2; exit 1; }
command -v gh >/dev/null 2>&1 || {
  echo "FEHLER: GitHub-CLI 'gh' nicht gefunden." >&2
  echo "        Mac: brew install gh   Windows: winget install GitHub.cli" >&2
  echo "        danach einmalig: gh auth login" >&2
  exit 1; }
gh auth status >/dev/null 2>&1 || {
  echo "FEHLER: 'gh' ist nicht angemeldet. Einmalig: gh auth login" >&2; exit 1; }
BRANCH="$(git rev-parse --abbrev-ref HEAD)"
[ "$BRANCH" = "main" ] || { echo "FEHLER: Du bist auf Branch '${BRANCH}', nicht auf main." >&2; exit 1; }
git fetch --quiet origin main --tags
if ! git diff --quiet || ! git diff --cached --quiet; then
  echo "FEHLER: Es gibt lokale, nicht committete Aenderungen. Release nur vom sauberen main." >&2
  echo "        Sichern oder verwerfen (git stash / git checkout -- .), dann nochmal." >&2
  exit 1
fi
LOCAL="$(git rev-parse HEAD)"
REMOTE="$(git rev-parse origin/main)"
if [ "$LOCAL" != "$REMOTE" ]; then
  if git merge-base --is-ancestor "$LOCAL" "$REMOTE"; then
    echo "FEHLER: Dein Ordner ist hinter GitHub. Erst: git pull" >&2
  else
    echo "FEHLER: Dein Ordner hat Commits, die nicht auf GitHub sind (oder weicht ab)." >&2
    echo "        Release nur von dem, was auf origin/main liegt." >&2
  fi
  exit 1
fi
[ -f "$NOTES_FILE" ] || { echo "FEHLER: ${NOTES_FILE} fehlt im Repo." >&2; exit 1; }
grep -q "^## ${VERSION} " CHANGELOG.md || {
  echo "FEHLER: CHANGELOG.md hat keinen Abschnitt '## ${VERSION}'." >&2; exit 1; }
if git ls-remote --exit-code --tags origin "refs/tags/v${VERSION}" >/dev/null 2>&1; then
  echo "FEHLER: Tag v${VERSION} gibt es auf GitHub schon - Version bereits released." >&2
  exit 1
fi
echo "   Voraussetzungen ok (git, gh angemeldet, main = origin/main, Version ${VERSION})."

echo "== 1/3 Tag v${VERSION}"
# A local tag from an earlier, aborted run is replaced (it was never pushed -
# the remote check above guarantees that).
git tag -d "v${VERSION}" >/dev/null 2>&1 || true
git tag -a "v${VERSION}" -m "v${VERSION}"
echo "== 2/3 Tag zu GitHub schicken"
git push origin "v${VERSION}"

# Keep the release body to a short REFERENCE (a couple of links) so the
# download assets stay as close to the top of the release page as possible -
# GitHub renders the notes body ABOVE the "Assets" section, so a full notes
# text pushes the binaries down. The detailed notes live in the repo at the
# tag (${NOTES_FILE}) and in the changelog.
echo "== 3/3 GitHub-Release (startet die Builds in GitHub Actions)"
gh release create "v${VERSION}" \
  --title "v${VERSION}" \
  --notes "📄 Release notes: [${NOTES_FILE}](${REPO_URL}/blob/v${VERSION}/${NOTES_FILE})  ·  Full changelog: [CHANGELOG.md](${REPO_URL}/blob/v${VERSION}/CHANGELOG.md)"

fi

# --- Wikidata: register the new version as P348 -----------------------------
QID="Q140509313"
URL="https://github.com/krichel89/Cammello/releases/tag/v${VERSION}"
OLD_RANK="normal"   # existing versions; the new one becomes "preferred"
# Wikidata refuses writes while its replication lag is above `maxlag`
# (default 5 s) - on a busy day that meant 30+ retries. A handful of single
# edits may wait out a much higher lag; wikibase-cli documents 100 for that
# (it is meant to be avoided for long batch queues, not for this).
# Override with: WD_MAXLAG=20 bash release.sh wikidata
MAXLAG="${WD_MAXLAG:-100}"
# Wrapped so a Wikidata hiccup (or a missing wikibase-cli) never aborts the
# already-published release - remove the "if"/"|| echo" wrapper for a strict
# run. One-time setup: npm install -g wikibase-cli &&
#                      wd config credentials https://www.wikidata.org
if command -v wd >/dev/null 2>&1; then
  {
    # 1) Demote all existing version statements EXCEPT the new one.
    #    (select != $VERSION keeps a re-run from demoting the version it just
    #     promoted.)
    wd data "$QID" --props claims \
      | jq -r --arg v "$VERSION" \
          '.claims.P348[]? | select(.mainsnak.datavalue.value != $v) | .id' \
      | while read -r guid; do
          [ -n "$guid" ] && wd update-claim "$guid" --rank "$OLD_RANK" \
            --maxlag "$MAXLAG" --summary "demote superseded software version"
        done
    # 2) Add the new version as preferred (date + reference URL, see
    #    template) - but ONLY if it is not recorded yet. Without this guard a
    #    RE-RUN at the same version (e.g. after a failed platform build, as
    #    with the Windows job of 0.16.1) creates a SECOND, identical P348
    #    statement. Step 1 above cannot catch that: it deliberately skips
    #    the current version so it does not demote what it just promoted.
    if wd data "$QID" --props claims \
         | jq -e --arg v "$VERSION" \
             '.claims.P348[]? | select(.mainsnak.datavalue.value == $v)' \
             >/dev/null; then
      echo "NOTE: Wikidata already lists version ${VERSION} - not adding it again."
    else
      wd edit-entity ./wikidata_version.js "$QID" "$VERSION" "$URL" \
        --maxlag "$MAXLAG" --summary "add software version ${VERSION}"
    fi
  } || echo "WARNING: Wikidata P348 update failed - run it manually (see release.sh)."
else
  echo "NOTE: wikibase-cli (wd) not installed - skipping Wikidata P348 update."
  echo "      npm install -g wikibase-cli && wd config credentials https://www.wikidata.org"
fi

echo
echo "FERTIG: v${VERSION} ist released."
echo "Builds: ${REPO_URL}/actions"
