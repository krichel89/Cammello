# Cammello 0.19.5 – Notizen

## Neu

- **Titel aus der Kampagnen-JSON:** Der Name im Dropdown kommt aus `display.headerLabel`. Bei `{{Vorlage|Titel}}` ist es das letzte Argument (z. B. „Dakar Biennial 2026“), bei Klartext der Text selbst. Fehlt oder ist unbrauchbar, bleibt der Seitenname. Unveränderte Dateien bekommen den neuen Namen beim nächsten Start von selbst.

## Behoben

- **Listenseite `Commons:Cammello/campaigns` toleranter gelesen:** Jeder Link `[[Campaign:Name]]` zählt, egal wo er steht (Aufzählung, Tabelle, Fließtext, auch mit führendem Doppelpunkt). HTML-Kommentare werden ignoriert. Nur wenn kein solcher Link da ist, gelten Aufzählungszeilen mit dem Namen als Klartext.
- Die Fehlermeldung bei einer Seite ohne Kampagnen nennt jetzt die Schreibweise.
