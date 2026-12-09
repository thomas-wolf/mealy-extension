# Speiseplan-Dienst

Wochenübersicht aus dem Mealie-Wochenplan: Kiosk-Display und Druckansicht. Läuft neben Mealie (Compose-Dienst `speiseplan`).

| Adresse | Zweck |
|---|---|
| `http://raspi:8090/woche` | Wochenansicht (Mo–So), mit Zurück/Weiter, 7/14 Tage, Drucken |
| `http://raspi:8090/woche?kiosk=1` | Kiosk: rollierend ab heute, ohne Bedienelemente, lädt alle 5 Minuten neu |
| `…?kiosk=1&days=14&theme=dark` | 14 Tage, dunkel (`theme=light\|dark\|auto`) |
| `…&demo=1` | Beispieldaten ohne Mealie |
| `http://raspi:8090/einkauf` | Einkaufslisten pro Einkaufstag und Laden (14 Tage ab heute), nach Rundgang sortiert, mit Haltbarkeits-Warnungen |

Drucken: Seite öffnen, „Drucken“ (A4 quer, schwarz auf weiß, ohne Fotos, eine Seite pro 7 Tage).

## Einrichtung
1. In Mealie unter Benutzerprofil → API-Token einen Token anlegen.
2. In `~/config/.env` eintragen: `MEALIE_TOKEN=...` (nicht ins Repo).
3. `docker compose up -d --build speiseplan`
4. Einkaufstage einstellen, zwei Wege (beide wirken zusammen):
   - In der App unter `/woche`: je Tag ein Feld „Einkauf" für Ausnahmen, darunter „Feste Einkaufstage" für jede Woche (z. B. Do = Aldi, So = Supermarkt). Im Kiosk- und Druckmodus nicht sichtbar.
   - Oder direkt in `~/config/speiseplan-data/shopping.json`:
     `{"wochentage": {"Do": "Aldi", "So": "Supermarkt"}, "tage": {"2026-12-24": "Supermarkt", "2026-12-17": ""}}`
     (`tage` überschreibt den Wochentag, `""` = an diesem Tag kein Einkauf. Das alte Format `{"2026-12-10": "Aldi"}` wird weiter gelesen.)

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
