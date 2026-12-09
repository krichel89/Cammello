# Cammello 0.19.6 – Notizen

## Behoben

- **Falsche Warnung bei `depicts_override=…`:** Die Beschreibungsprüfung meldete eine korrekte Zeile `depicts_override=not_applicable` als „depicts=value mit falschem Trennzeichen“. Der kürzere Schlüssel `depicts` passte zuerst und hielt das `_` für ein falsches Trennzeichen. Korrekte Tags werden jetzt zuerst erkannt und übersprungen. Falsche Trennzeichen (`depicts_Q1`) werden weiter gemeldet.

## Geändert

- **Upload-Log mit Zeit und Tempo:** `✓ Uploaded: "…" (14.8 s, 0.7 MB/s overall)`. Die Zeit umfasst Senden und Verarbeitung durch Commons. So lässt sich „langsame Leitung“ von „langsames Programm“ unterscheiden.

## Zu wissen

- Zum gefühlt langsamen Upload (11 MB in 12–15 s, etwa 0,7–0,9 MB/s) ist im Code nichts Auffälliges: Eine Datei, ein Anfrage-Durchgang, kein Zwischenschritt. Ob es an der Leitung liegt, zeigt das neue Log.
