# Speiseplan-Dienst

Wochenübersicht aus dem Mealie-Wochenplan: Kiosk-Display und Druckansicht. Läuft neben Mealie (Compose-Dienst `speiseplan`).

| Adresse | Zweck |
|---|---|
| `http://raspi:8090/woche` | Wochenansicht (Mo–So), mit Zurück/Weiter, 7/14 Tage, Drucken |
| `http://raspi:8090/woche?kiosk=1` | Kiosk: rollierend ab heute, ohne Bedienelemente, lädt alle 5 Minuten neu |
| `…?kiosk=1&days=14&theme=dark` | 14 Tage, dunkel (`theme=light\|dark\|auto`) |
| `…&demo=1` | Beispieldaten ohne Mealie |

Drucken: Seite öffnen, „Drucken“ (A4 quer, schwarz auf weiß, ohne Fotos, eine Seite pro 7 Tage).

## Einrichtung
1. In Mealie unter Benutzerprofil → API-Token einen Token anlegen.
2. In `~/config/.env` eintragen: `MEALIE_TOKEN=...` (nicht ins Repo).
3. `docker compose up -d --build speiseplan`
4. Einkaufstage (optional) in `~/config/speiseplan-data/shopping.json`:
   `{"2026-12-10": "Aldi", "2026-12-14": "Supermarkt"}`

## Entwicklung
```bash
cd speiseplan && python -m venv .venv && .venv/bin/pip install -r requirements.txt
DEMO=1 .venv/bin/uvicorn app.main:app --reload   # http://localhost:8000/woche
.venv/bin/python -m pytest
```
Annahme zur Mealie-API: `GET /api/households/mealplans?start_date&end_date` und Rezeptbilder unter
`/api/media/recipes/<id>/images/min-original.webp`. Weicht die Version ab, zeigt die Seite die Fehlermeldung statt zu brechen.
