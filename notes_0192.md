# Cammello 0.19.2 – Notizen

Testversion (ungerade Minor-Stelle). Der alte Weg ist zurück: Jeder kann eine Kampagnen-Datei weitergeben.

## Neu

- **Kampagnen-Datei laden:** Datei > „Workflow aus Datei laden…“, die Datei aufs Fenster ziehen, Doppelklick auf eine `.cammello`-Datei („Öffnen mit“) oder Start mit der Datei als Argument. Cammello zeigt zuerst, was die Datei setzt, und fragt nach. Die Datei landet in `~/Cammello/workflows.d/`, neben den mitgelieferten Kampagnen.
- Eine so geladene Kampagne gilt als benutzt: Auch eine ältere verschwindet nicht gleich wieder aus dem Dropdown (siehe 0.19.1).

## Zu wissen

- Mitgelieferte Kampagnen kommen weiter mit dem Download (0.19.0); „Kampagnen-Ordner öffnen…“ bleibt.
- Das automatische Holen neuer Kampagnen aus GitHub ohne neue Version ist nicht gebaut.
- Eine Kampagne weiterzugeben heißt: die `.cammello`-Datei schicken (Mail, Chat, Wiki). Der Empfänger lädt sie wie oben.
