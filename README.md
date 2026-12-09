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

## Angebote und Rezeptvorschläge (Edeka)
- `/angebote`: die Wochenangebote deines Edeka-Markts (`EDEKA_MARKET_ID`), mit Markierung der Zutaten, die auf deiner Einkaufsliste stehen. Einmal alle 12 Stunden abgerufen und in `speiseplan-data/angebote.json` zwischengespeichert; „Neu laden“ erzwingt einen Abruf. Schlägt der Abruf fehl, bleiben die alten Angebote mit Hinweis stehen.
- `/vorschlaege`: deine eigenen Mealie-Rezepte, geordnet nach der Zahl der Zutaten im Angebot (ohne Rezepte, die schon im Plan stehen). Nur eigene Rezepte, also nichts „aus freier Wildbahn“.
- **Ungeprüft:** Die Edeka-Schnittstelle (`edeka.de/eh/service/eh/offers`) ist inoffiziell und wurde nur gegen eine erfundene Beispielantwort getestet (`tests/fixtures`). Findet die Seite keine Angebote, zeigt `/angebote/roh` den Anfang der echten Antwort, dann passe ich den Parser an.
- Die Zuordnung Zutat ↔ Angebot arbeitet mit Wortstämmen (`app/matching.py`): „Möhren“ trifft „Bio Speisemöhren“, „Milchschnitte“ nicht für „Milch“, aber „Buttermilch“ für „Milch“. Das ist eine Vermutung, keine Garantie.
- `MEALIE_PUBLIC_URL` (z. B. `https://raspi:9925`) macht Rezeptnamen und Bilder zu Links nach Mealie: in der Wochenansicht (neuer Tab, nicht im Kiosk) und bei den Vorschlägen. Der Pfad ist `MEALIE_RECIPE_PATH`, Standard `/g/home/r/{slug}` (Gruppenname `home`; heißt deine Mealie-Gruppe anders, hier anpassen).

## Hab ich schon
Auf `/einkauf` hakst du eine Position mit dem Kästchen ab: „Hab ich schon“. Sie wird durchgestrichen, bleibt auf allen Geräten abgehakt (gespeichert in `speiseplan-data/vorhanden.json`, alte Tage räumt die App nach 7 Tagen weg) und fehlt beim Kopieren und beim Export nach Keep. Nochmal anklicken nimmt den Haken zurück.

## Einkaufsliste weitergeben
- **Text kopieren** (an jedem Einkaufstag auf `/einkauf`, geht immer): Liste in Laden-Reihenfolge mit Abteilungs-Überschriften zum Einfügen oder Teilen. Auch direkt: `/einkauf/text?date=2026-12-10`.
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
- Fleisch steht in einem eigenen Block „Beim Metzger", der Rest nach dem Rundgang des Ladens („Supermarkt" = Edeka-Reihenfolge, Aldi = Entwurf).
- Eigene Werte in `speiseplan-data/` (alle optional): `haltbarkeit.json` (`{"namensteil": tage}`), `abteilungen.json`
  (`{"namensteil": "Abteilung"}`), `laeden.json` (`{"Aldi": ["Obst/Gemüse/Salat", "..."]}`).
- Annahme: Mengen gelten für die im Rezept angegebene Portionszahl, es wird nicht umgerechnet.
