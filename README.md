# Speiseplan-Dienst

Wochenübersicht aus dem Mealie-Wochenplan: Kiosk-Display und Druckansicht. Läuft neben Mealie (Compose-Dienst `speiseplan`).

| Adresse | Zweck |
|---|---|
| `http://raspi:8090/woche` | Wochenansicht (Mo–So), mit Zurück/Weiter, 7/14 Tage, Drucken |
| `http://raspi:8090/woche?kiosk=1` | Kiosk: rollierend ab heute, ohne Bedienelemente, lädt alle 5 Minuten neu |
| `…?kiosk=1&days=14&theme=dark` | 14 Tage, dunkel (`theme=light\|dark\|auto`) |
| `…&demo=1` | Beispieldaten ohne Mealie |
| `http://raspi:8090/einkauf` | Einkaufslisten pro Einkaufstag und Laden (14 Tage ab heute), nach Rundgang sortiert, mit Haltbarkeits-Warnungen |

Drucken: Seite öffnen, „Drucken“ (A4 quer, schwarz auf weiß, mit kleinen Fotos, wo es eins gibt, eine Seite pro 7 Tage).

## Einrichtung
1. In Mealie unter Benutzerprofil → API-Token einen Token anlegen.
2. In `~/config/.env` eintragen: `MEALIE_TOKEN=...` (nicht ins Repo).
3. `docker compose up -d --build speiseplan`
4. Einkaufstage einstellen, zwei Wege (beide wirken zusammen):
   - In der App unter `/woche`: je Tag ein Feld „Einkauf" für Ausnahmen und ein Häkchen „Auf Einkaufsliste" (abwählen: Mahlzeiten dieses Tages kommen nicht auf die Liste, z. B. bei Gästen oder Reste-Tagen; in der Datei als `"ohne_einkauf": ["2026-12-12"]`), darunter „Feste Einkaufstage" für jede Woche (z. B. Do = Aldi, Sa = Supermarkt). Im Kiosk- und Druckmodus nicht sichtbar.
   - Oder direkt in `~/config/speiseplan-data/shopping.json`:
     `{"wochentage": {"Do": "Aldi", "Sa": "Supermarkt"}, "tage": {"2026-12-24": "Supermarkt", "2026-12-17": ""}}`
     (`tage` überschreibt den Wochentag, `""` = an diesem Tag kein Einkauf. Das alte Format `{"2026-12-10": "Aldi"}` wird weiter gelesen.)

5. Keep-Export (optional, später): `KEEP_USER` (Google-Adresse) und `KEEP_MASTER_TOKEN` in `~/config/.env` eintragen, Container neu starten. Das Token nie in Chat oder Repo.

## Ansichten und Vorbereitung am Vortag
- `/woche` zeigt standardmäßig die **nächsten sieben Tage ab heute** (auch im Kiosk). Oben umschalten auf **Woche** (Kalenderwoche Mo–So, gut für den Ausdruck an den Kühlschrank) oder **14 Tage** (ab heute). Der alte Parameter `?days=14` geht weiter. Direkt: `/woche?modus=7|woche|14`.
- **NDR-Rezepte:** Rezepte mit dem Mealie-Schlagwort (Tag oder Kategorie) `NDR Ernährungsdocs` (auch `NDR` oder `Ernährungsdocs`) bekommen am Gericht eine blaue Marke „NDR Ernährungsdocs“, auch im Kiosk und im Druck (dort als Rahmen). Fehlt das Schlagwort, reicht ein Original-Link auf `ndr.de` (die Quell-URL des Rezepts in Mealie). Fehlt sie in der Wochenplan-Antwort, wird sie einmal pro Rezept nachgeladen (5 Minuten zwischengespeichert). Andere Schlagwörter stellst du mit `NDR_TAGS=NDR,Ernährungsdocs` ein (ersetzt die Vorgabe), durch Komma getrennt, Groß- und Kleinschreibung egal.
- **Zeit am Gericht:** Unter dem Titel steht die Dauer vom Start bis zum fertigen Gericht, einheitlich als „35 Min.“ oder „1 Std. 5 Min.“. Grundlage ist die Gesamtzeit des Rezepts in Mealie; fehlt sie, rechnet die App Vorbereitungs-, Koch- und Ruhezeit zusammen. Hat das Rezept in Mealie gar keine Zeit (bei Chefkoch-Importen oft der Fall), bleibt die Zeile leer.
- **Schnelle Küche:** Rezepte mit dem Schlagwort (Tag oder Kategorie) `Quick` oder `Schnell` oder mit einer Gesamtzeit von höchstens 20 Minuten bekommen eine grüne Marke „Schnelle Küche“ (nur Rezepte, keine Freitext-Notizen). Die Zeit versteht „20 Min.“, „20 Minutes“, „1 Hour 5 Minutes“ und `PT20M`; eine leere oder unlesbare Zeit zählt nicht. Einstellbar mit `SCHNELL_TAGS=Quick,Schnell` und `SCHNELL_MINUTEN=20`.
- **Vortag-Hinweis:** Rezepte, die in Mealie das Schlagwort (Tag oder Kategorie) `Vorbereitung am Vortag` tragen (`Vortag` geht auch), zeigen am Gericht „Am Vortag vorbereiten“. Am Tag davor steht in der Kachel „Für morgen vorbereiten: …“. Das gilt auch im Kiosk und im Druck. Andere Tags (etwa `Marinieren`, `Einweichen`) stellst du mit `VORTAG_TAGS=Vorbereitung am Vortag,Marinieren` ein (ersetzt die Vorgabe), durch Komma getrennt, Groß- und Kleinschreibung egal.
- **Wartezeit:** Die Rezepttexte werden nach Schritten durchsucht, bei denen man warten muss (Teig gehen lassen, marinieren, einweichen, durchziehen, ruhen, kühl stellen, auftauen). Gezählt wird, wenn ein solches Stichwort zusammen mit „über Nacht“ oder einer Dauer ab 30 Minuten im selben Satz steht. Ab 8 Stunden gilt es als über Nacht und löst den Vortag-Hinweis aus („Am Vortag vorbereiten: Einweichen“). Kürzere Wartezeiten zeigt das Gericht als „Wartezeit: Teig gehen lassen, 1 Std.“. Das ist eine Heuristik und kann danebenliegen; verlässlich ist nur das Schlagwort.
- **Zutaten:** Klick auf die Zeitzeile („45 Min. · Zutaten“) oder Rechtsklick auf das Gericht (am Handy langes Drücken) öffnet die Zutaten mit Gruppen, auf die Portionen umgerechnet, plus die erkannten Wartezeiten. Im Kiosk und im Druck gibt es das nicht.
- **Dauer fehlt?** Die Zeit kommt aus Mealie (Gesamtzeit, sonst Vorbereiten + Kochen + Ruhen). Chefkoch-Importe bringen oft keine Zeiten mit; dann steht keine Dauer da, bis du die Gesamtzeit im Rezept einträgst.

## Links nach Mealie
Rezeptnamen und Bilder in der Wochenansicht sind Links nach Mealie (neuer Tab, nicht im Kiosk). Mit `MEALIE_PUBLIC_PORT` (z. B. `9925`) übernimmt der Link den Hostnamen, unter dem du die Seite geöffnet hast: `http://raspi:8090` führt zu `https://raspi:9925`, `http://raspi.local:8090` zu `https://raspi.local:9925` (wichtig für Geräte, die nur `.local` auflösen, etwa Android; Caddy muss beide Namen bedienen). Alternativ legt `MEALIE_PUBLIC_URL` (z. B. `https://raspi:9925`) eine feste Adresse fest, sie hat Vorrang. Der Pfad ist `MEALIE_RECIPE_PATH`, Standard `/g/home/r/{slug}` (Gruppenname `home`).

## Hab ich schon
Auf `/einkauf` hakst du eine Position mit dem Kästchen ab: „Hab ich schon“. Sie wird durchgestrichen, bleibt auf allen Geräten abgehakt (gespeichert in `speiseplan-data/vorhanden.json`, alte Tage räumt die App nach 7 Tagen weg) und fehlt beim Kopieren und beim Export nach Keep. Nochmal anklicken nimmt den Haken zurück.

## Einkaufsliste weitergeben
- **Text kopieren** (an jedem Einkaufstag auf `/einkauf`, geht immer): Eine Position pro Zeile in Laden-Reihenfolge, ohne Titel, Abteilungen und Leerzeilen (Keep übernimmt so jede Zeile als eigenen Eintrag). Auch direkt: `/einkauf/text?date=2026-12-10`.
- **Nach Keep**: legt pro Einkaufstag eine Checkliste „Einkauf Donnerstag 10.12. Aldi“ an, Positionen in Laden-Reihenfolge. Ein erneuter Export gleicht dieselbe Liste an: schon abgehakte Positionen bleiben abgehakt, nicht mehr nötige verschwinden. Der Knopf erscheint nur, wenn Keep eingerichtet ist.
- Keep nutzt die inoffizielle Bibliothek `gkeepapi` und kann bei Google-Änderungen ausfallen. Dann bleibt „Text kopieren“.

## Entwicklung
```bash
cd speiseplan && python -m venv .venv && .venv/bin/pip install -r requirements.txt
DEMO=1 .venv/bin/uvicorn app.main:app --reload   # http://localhost:8000/woche
.venv/bin/python -m pytest
```
Annahme zur Mealie-API: `GET /api/households/mealplans?start_date&end_date` und Rezeptbilder unter
`/api/media/recipes/<id>/images/min-original.webp`. Weicht die Version ab, zeigt die Seite die Fehlermeldung statt zu brechen.

## Einkaufsliste: Regeln und eigene Anpassungen
- Zutaten mit Häkchen „verfügbar" in Mealie sowie Salz, Pfeffer und Wasser stehen nie auf der Liste.
- Jede Zutat kommt auf den letzten Einkaufstag am oder vor dem Kochtag. Hält sie kürzer als der Abstand, gibt es eine Warnung.
- **REWE Online** ist als dritter Laden wählbar (Tagesmenü und feste Wochentage), aber nie vorbelegt: Es gilt nur, wo du ihn ausdrücklich einträgst. Die Liste ist wie bei Edeka gruppiert, Fleisch heißt dort „Fleisch“ statt „Beim Metzger“. Jede Position hat einen Link „bei REWE suchen“ (öffnet die REWE-Suche in einem neuen Tab, im Druck und nach „Hab ich schon“ ausgeblendet). Die Such-Adresse stellst du bei Bedarf mit `REWE_SUCHE_URL` ein, `{q}` ist der Suchbegriff (Vorgabe `https://www.rewe.de/suche/produkte?search={q}`). Eine automatische Übergabe in den REWE-Warenkorb gibt es nicht.
- Fleisch steht in einem eigenen Block „Beim Metzger", der Rest nach dem Rundgang des Ladens („Supermarkt" = Edeka-Reihenfolge, Aldi = Entwurf).
- Eigene Werte in `speiseplan-data/` (alle optional): `haltbarkeit.json` (`{"namensteil": tage}`), `abteilungen.json`
  (`{"namensteil": "Abteilung"}`), `laeden.json` (`{"Aldi": ["Obst/Gemüse/Salat", "..."]}`).
- Mengen werden mit dem Faktor des Wochenplan-Eintrags in Mealie (`recipeScale`) multipliziert, also genau so, wie du ihn dort beim Planen einstellst. Fehlt der Faktor, gilt 1. Zutaten, die nur als Freitext im Rezept stehen (nicht mit einer Zutat verknüpft), lassen sich nicht umrechnen. In der Wochenansicht steht „4 Portionen“ am Gericht, wenn der Faktor von 1 abweicht.
