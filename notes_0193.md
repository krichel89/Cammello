# Cammello 0.19.3 – Notizen

Testversion (ungerade Minor-Stelle). Neue Kampagnen kommen von Commons, ohne neue Cammello-Version.

## Neu

- **Datei > „Kampagnen von Commons…“:** Cammello liest die Seite `Commons:Cammello/campaigns` (eine Kampagne je Aufzählungspunkt, als `[[Campaign:Name]]` oder als Klartext). Du hakst an, welche in der Workflow-Liste erscheinen sollen. Abhaken entfernt sie wieder.
- Aus der Kampagnenseite `Campaign:<Name>` übernimmt Cammello: Standard- und automatische Kategorien, den automatischen Wikitext als Vorlagen, die Lizenz (nur wenn die erste nicht CC BY-SA 4.0 ist).
- **„Created during“ und Datum** kommen aus Wikidata: Das Item, dessen Commons-Kategorie (P373) die erste Kategorie der Kampagne ist. Nur bei genau einem Treffer; sonst bleibt das Feld leer und das Protokoll sagt warum.
- Gibt es die Kategorie `Uploaded via Campaign:<Name>`, hängt Cammello sie an die Kategorien an.
- Jede Kampagne ist eine normale Datei in `~/Cammello/workflows.d/` (erste Zeile `# cammello-commons-campaign: <Name>`). Sortierung, Ausblenden alter Kampagnen und eigenes Bearbeiten bleiben wie bisher.

## Zu wissen

- Nicht übernommen werden: eigene Eingabefelder (`fields`), Standard-Beschreibung/-Bildunterschrift/-Koordinaten. Das Protokoll nennt es.
- Ersetzt oder entfernt werden nur Dateien mit der Markierungszeile. Eine selbst erstellte Datei gleichen Namens bleibt unberührt.
- Aus der Sandbox war Commons nicht erreichbar: Der Commons-Teil ist nur gegen nachgebaute Antworten getestet. Bitte einmal live ausprobieren.
- Die Listenseite `Commons:Cammello/campaigns` muss es geben (Name steht in `campaign_sync.LIST_PAGE`).
