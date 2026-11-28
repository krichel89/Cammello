# Cammello 0.19.1 – Notizen

Testversion (ungerade Minor-Stelle). Enthält 0.19.0 (Kampagnen im Programm), die nie released wurde – siehe `notes_0190.md`.

## Neu

- **Gegen das Vermüllen:** Eine Kampagne, die laut ihrem Feld `date` älter als ein Jahr ist **und** die du auf diesem Rechner noch nie gewählt hast, steht nicht mehr im Dropdown. Am Ende der Liste steht **„Ältere Kampagnen…“**: Dort wählst du eine aus, sie kommt dauerhaft zurück. Kampagnen ohne `date` verschwinden nie.
- **Benutzte oben:** Kampagnen, die du schon gewählt hast, stehen zuerst (zuletzt benutzte ganz oben), danach die übrigen, neueste zuerst. Eine gerade gewählte oder gespeicherte Kampagne wird nie ausgeblendet.
- Was du gewählt hast, merkt sich Cammello pro Rechner in `~/Cammello/workflow_usage.json`. Löschen der Datei setzt es zurück.

## Geändert

- **`release.sh` ist allgemein** (Mac und Windows/Git Bash) und committet nichts mehr: Version aus `cammello/constants.py`, Notizdatei daraus abgeleitet (0.19.1 → `notes_0191.md`). Der Ablauf ist jetzt: Claude pusht die Version auf `main`, du machst `git pull` und `bash release.sh`. Das Skript bricht ab, wenn dein Ordner nicht genau `origin/main` ist (hinter GitHub, lokale Änderungen, falscher Branch) oder der Tag schon existiert. Dann Tag, GitHub-Release, Wikidata P348 wie bisher.

## Zu wissen

- **Reihenfolge:** Die neue Reihenfolge („benutzte oben“) zeigt sich nach einem Neustart oder **Workflows neu laden**, nicht schon im Moment der Wahl.
- **Nur „date“ zählt:** Ein Datum `"2026"` ohne Monat gilt als 1. Januar 2026, die Kampagne verschwindet also ab Anfang 2027, wenn sie nie gewählt wurde.
- **Bestehende Installationen:** Die zuletzt gewählte Kampagne gilt beim ersten Start als benutzt. Frühere Wahlen sind nicht aufgezeichnet.
