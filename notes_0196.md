# Cammello 0.19.6 – Notizen

## Neu

- **Umbenennen: Schema „Veranstaltung + Person“** (englisch „Event + person“). Die Veranstaltung tippst du einmal für die ganze Serie in ein eigenes Feld; Cammello merkt sie sich zwischen den Sitzungen. Die Person ist die Bildunterschrift bis zum ersten Komma, also ohne Beruf. Die Nummer zählt je Person ab der Startnummer und wird nur bei Bedarf aufgefüllt (ab 10 Bildern einer Person: 01 … 12). Beispiel: `Málaga Film Festival 2026 - Ángela Cervantes - 1.jpg`. Zeilen ohne Bildunterschrift heißen `Veranstaltung - 1`.

## Behoben

- **„Person and event“ schreibt keine QID mehr in den Dateinamen:** Bisher landete der rohe `created_during`-Wert (z. B. `Q138297215`) im Namen. Jetzt holt Cammello die Bezeichnung bei Wikidata, in der Sprache der Bildunterschrift, sonst die sprachunabhängige Bezeichnung (`mul`). Gibt es keine, fällt die Veranstaltung weg. Gilt auch für den Knopf „Namen aus Beschreibungen“. Die Abfrage läuft einmal pro Sitzung und QID beim Öffnen des Dialogs.

- **Falsche Warnung bei `depicts_override=…`:** Die Beschreibungsprüfung meldete eine korrekte Zeile `depicts_override=not_applicable` als „depicts=value mit falschem Trennzeichen“. Der kürzere Schlüssel `depicts` passte zuerst und hielt das `_` für ein falsches Trennzeichen. Korrekte Tags werden jetzt zuerst erkannt und übersprungen. Falsche Trennzeichen (`depicts_Q1`) werden weiter gemeldet.

## Geändert

- **Upload-Log mit Zeit und Tempo:** `✓ Uploaded: "…" (14.8 s, 0.7 MB/s overall)`. Die Zeit umfasst Senden und Verarbeitung durch Commons. So lässt sich „langsame Leitung“ von „langsames Programm“ unterscheiden.

## Zu wissen

- Zum gefühlt langsamen Upload (11 MB in 12–15 s, etwa 0,7–0,9 MB/s) ist im Code nichts Auffälliges: Eine Datei, ein Anfrage-Durchgang, kein Zwischenschritt. Ob es an der Leitung liegt, zeigt das neue Log.
