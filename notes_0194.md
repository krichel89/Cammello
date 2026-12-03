# Cammello 0.19.4 – Notizen

## Neu

- **Kampagnen beim Start einlesen:** Cammello holt im Hintergrund die Liste `Commons:Cammello/campaigns`. Neue Kampagnen werden hinzugefügt (Hinweis in der Statuszeile), von Cammello geschriebene Dateien aktualisiert – aber nur, wenn du sie nicht bearbeitet hast. Ohne Netz passiert nichts sichtbar.
- Was du im Fenster „Kampagnen von Commons…“ abhakst oder entfernst, kommt nicht von selbst wieder; erneutes Anhaken hebt das auf. Gemerkt in `~/Cammello/commons_campaigns.json`.

## Behoben

- **Anmelde-Schleife „HTTP 401 … Jwt is expired“ nach frischer Autorisierung.** Wenn der Schlüsselbund den alten Eintrag nicht überschreiben oder löschen ließ (auf dem Mac, z. B. Eintrag einer früheren App-Version), las Cammello wieder das alte, tote Token-Paar statt des neuen. Jetzt landet das neue Paar in diesem Fall in den Einstellungen und hat Vorrang vor dem Schlüsselbund-Eintrag.

## Zu wissen

- Ursache nach Logauswertung abgeleitet, nicht am Mac nachgestellt. Steht im Log `keyring store failed` oder `keyring delete failed`, ist das die Bestätigung.
