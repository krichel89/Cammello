# Cammello 0.19.0 – Notizen

Testversion (ungerade Minor-Stelle). Neu: Kampagnen kommen mit dem Download.

## Neu

- **Kampagnen-Dateien im Programm:** Jede Kampagne ist eine eigene `.cammello`-Datei (gleiches Format wie `workflows.toml`) in `cammello/assets/campaigns/`. Beim Start kopiert Cammello die Dateien **einmal** nach `~/Cammello/workflows.d/`. Eine vorhandene Datei wird nie überschrieben, du kannst sie also bearbeiten. Was du gelöscht hast, kommt nicht wieder: `workflows.d/campaigns_seen.txt` merkt sich jeden Namen, der je kopiert wurde.
- **Erste Kampagnen:** Dak'Art 2026 (Dakar Biennale) und Frankfurter Buchmesse 2026.
- **Dropdown:** oben die Standard-Workflows aus `workflows.toml`, dann ein Trennstrich, darunter die Kampagnen, die neueste zuerst. Sortiert wird nach dem Feld `date` in der Datei (`"2026"`, `"2026-11"` oder `"2026-11-24"`); Dateien ohne Datum stehen am Ende, bei gleichem Datum nach Dateiname.
- **Datei > Kampagnen-Ordner öffnen…** zeigt `workflows.d`. Dort bearbeitest oder löschst du eine Kampagne.

## Geändert

- **„Workflow aus Datei laden…“, Ziehen aufs Fenster und Doppelklick sind weg.** Der Lader selbst bleibt im Code (mit Tests), ist aber aus der Oberfläche nicht mehr erreichbar.
- Die Beispieldateien liegen jetzt unter `cammello/assets/campaigns/` (vorher `workflows_examples/`).

## Zu wissen

- **Korrigierte Kampagne:** Weil vorhandene Dateien nie überschrieben werden, erreicht eine korrigierte Fassung bestehende Nutzer nur unter **neuem Dateinamen** (und neuem `key`, sonst gilt der alte).
- **Dakar:** In Wikidata steht für die Ausgabe nur „2026“. Der Monat im Feld `date` (2026-11) ist geraten, bitte prüfen. Der Vorlagenname `{{WikiPortraits Dakar Biennale 2026}}` ist von dir übernommen und nicht gegen Commons geprüft.
- **Nur im Benutzerordner:** Kopiert wird nur, wenn `workflows.toml` am Standardort liegt. Mit `CAMMELLO_WORKFLOWS` (Tests, Support) passiert nichts; `CAMMELLO_NO_CAMPAIGNS=1` schaltet es ebenfalls aus.
- **Dateityp-Verknüpfung:** Mac und Windows kennen `.cammello` weiter als Dateityp (aus 0.18.29). Ein Doppelklick startet Cammello, lädt aber nichts mehr. Entscheidung offen: Verknüpfung aus `build.yml` und `make_bundle_types.py` entfernen?

## Nicht gebaut

- EXIF-/IPTC-Filter für den Commons-Export (vorgemerkt).
- Handbuchseiten: Abschnitt „Campaigns“ neu gefasst (siehe `Handbuch_Kampagnen.wiki`), noch einzufügen.
