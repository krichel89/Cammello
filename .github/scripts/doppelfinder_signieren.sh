#!/bin/bash
# Signieren und bei Apple beglaubigen: doppelfinder_signieren.sh dist/Doppelfinder.app
#
# Nach sign.sh aus krichel89/Doppelfinder, mit Absicht als Kopie: was die
# Geheimnisse zu sehen bekommt, soll in DIESEM Repository stehen und sich
# nicht durch eine Änderung in Doppelfinder austauschen lassen.
set -euo pipefail
APP="$1"
TMP="$(mktemp -d)"
KEYCHAIN="$TMP/build.keychain-db"
trap 'security delete-keychain "$KEYCHAIN" >/dev/null 2>&1 || true; rm -rf "$TMP"' EXIT

need() { for n in "$@"; do [ -n "${!n:-}" ] || { echo "::error::Geheimnis $n fehlt im Repo."; exit 1; }; done; }
need MACOS_CERT_P12 MACOS_CERT_PASSWORD MACOS_SIGN_IDENTITY \
     MACOS_NOTARY_APPLE_ID MACOS_NOTARY_PASSWORD MACOS_NOTARY_TEAM_ID

# Zertifikat in einen Wegwerf-Schlüsselbund.
PW="$(openssl rand -hex 24)"
printf '%s' "$MACOS_CERT_P12" | base64 --decode > "$TMP/cert.p12"
security create-keychain -p "$PW" "$KEYCHAIN"
security set-keychain-settings -lut 21600 "$KEYCHAIN"
security unlock-keychain -p "$PW" "$KEYCHAIN"
security list-keychains -d user -s "$KEYCHAIN" $(security list-keychains -d user | tr -d '"')
security import "$TMP/cert.p12" -k "$KEYCHAIN" -P "$MACOS_CERT_PASSWORD" -T /usr/bin/codesign
rm -f "$TMP/cert.p12"
security set-key-partition-list -S apple-tool:,apple:,codesign: -s -k "$PW" "$KEYCHAIN" >/dev/null

# Die App enthält nur ein Programm, keine Bibliotheken: ein Aufruf genügt.
codesign --force --timestamp --options runtime --sign "$MACOS_SIGN_IDENTITY" "$APP"
codesign --verify --strict --verbose=2 "$APP"
echo "Signiert mit Developer ID"

CRED=(--apple-id "$MACOS_NOTARY_APPLE_ID" --password "$MACOS_NOTARY_PASSWORD" --team-id "$MACOS_NOTARY_TEAM_ID")
field() { python3 -c 'import json,sys;print(json.load(open(sys.argv[1])).get(sys.argv[2],""))' "$1" "$2"; }

ditto -c -k --keepParent "$APP" "$TMP/app.zip"
xcrun notarytool submit "$TMP/app.zip" "${CRED[@]}" --output-format json > "$TMP/submit.json" \
  || { echo "::error::Einreichen bei Apple gescheitert."; cat "$TMP/submit.json"; exit 1; }
ID="$(field "$TMP/submit.json" id)"
[ -n "$ID" ] || { echo "::error::Apple hat keine Vorgangsnummer geliefert."; exit 1; }
echo "Eingereicht: $ID"

# Nicht "submit --wait": das bricht beim ersten Netzhänger ab. Apple braucht manchmal Stunden.
STATUS=""; MISSES=0; END=$((SECONDS + 14400))
while [ "$SECONDS" -lt "$END" ]; do
  sleep 30
  if ! xcrun notarytool info "$ID" "${CRED[@]}" --output-format json > "$TMP/info.json" 2>/dev/null; then
    MISSES=$((MISSES + 1))
    [ "$MISSES" -lt 30 ] || { echo "::error::Apples Dienst ist nicht erreichbar."; exit 1; }
    continue
  fi
  MISSES=0
  STATUS="$(field "$TMP/info.json" status)"
  [ "$STATUS" = "In Progress" ] || break
done
echo "Ergebnis: ${STATUS:-unbekannt}"
if [ "$STATUS" = "In Progress" ]; then
  echo "::error::Apple hat nach 4 Stunden nicht entschieden ($ID). Lauf später neu starten."
  exit 1
fi
if [ "$STATUS" != "Accepted" ]; then
  xcrun notarytool log "$ID" "${CRED[@]}" || true
  echo "::error::Apple hat die App abgelehnt."
  exit 1
fi
xcrun stapler staple "$APP"
xcrun stapler validate "$APP"
spctl --assess --type execute --verbose=2 "$APP"
echo "Beglaubigt und Ticket angeheftet"
