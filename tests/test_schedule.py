import json
from datetime import date, timedelta

from fastapi.testclient import TestClient

from app import main, schedule

DO = date(2026, 12, 10)  # Donnerstag
FR = date(2026, 12, 11)


def test_weekday_default_and_exception():
    data = {"wochentage": {"Do": "Aldi", "Sa": "Supermarkt"}, "tage": {"2026-12-17": ""}, }
    r = schedule.resolve(data, date(2026, 12, 7), 14)
    assert r == {"2026-12-10": "Aldi", "2026-12-12": "Supermarkt", "2026-12-19": "Supermarkt"}  # 17.12. entfällt


def test_legacy_format(tmp_path):
    p = tmp_path / "s.json"
    p.write_text(json.dumps({"2026-12-10": "Aldi"}))
    d = schedule.load(p)
    assert schedule.store_on(d, DO) == "Aldi" and d["wochentage"] == {}


def test_set_day_removes_redundant_exception():
    d = {"wochentage": {"Do": "Aldi"}, "tage": {}}
    schedule.set_day(d, DO, "Supermarkt")
    assert d["tage"] == {"2026-12-10": "Supermarkt"}
    schedule.set_day(d, DO, "Aldi")  # wieder Standard
    assert d["tage"] == {}
    schedule.set_day(d, DO, None)  # an diesem Donnerstag kein Einkauf
    assert d["tage"] == {"2026-12-10": ""}
    schedule.set_day(d, FR, None)  # Freitag hat keinen Standard: keine Ausnahme nötig
    assert "2026-12-11" not in d["tage"]


def test_load_broken_file(tmp_path):
    p = tmp_path / "s.json"
    p.write_text("{kaputt")
    assert schedule.load(p) == {"wochentage": {}, "tage": {}, "ohne_einkauf": []}
    assert schedule.load(tmp_path / "gibtsnicht.json") == {"wochentage": {}, "tage": {}, "ohne_einkauf": []}


def test_api_roundtrip(tmp_path, monkeypatch):
    f = tmp_path / "shopping.json"
    monkeypatch.setattr(main, "SHOPPING_FILE", f)
    monkeypatch.setattr(main, "DATA_DIR", tmp_path)

    async def no_entries(*a, **k):
        return []

    monkeypatch.setattr(main.mealie, "mealplan", no_entries)
    c = TestClient(main.app)
    assert c.post("/api/wochentage", json={"wochentage": {"Do": "Aldi", "Sa": "Supermarkt"}}).status_code == 200
    assert c.post("/api/einkauf", json={"date": "2026-12-17", "store": ""}).status_code == 200
    saved = json.loads(f.read_text())
    assert saved["wochentage"] == {"Do": "Aldi", "Sa": "Supermarkt"} and saved["tage"] == {"2026-12-17": ""}
    page = c.get("/woche?start=2026-12-07").text
    assert "Einkauf bei Aldi" in page and "Einkauf im Supermarkt" in page
    assert page.count("Einkauf bei Aldi") == 1  # 17.12. wurde abgesagt, liegt aber außerhalb der Woche: nur der 10.12.


def test_api_validation(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "SHOPPING_FILE", tmp_path / "s.json")
    c = TestClient(main.app)
    assert c.post("/api/einkauf", json={"date": "kein-datum", "store": "Aldi"}).status_code == 422
    assert c.post("/api/einkauf", json={"date": "2026-12-10", "store": "Lidl"}).status_code == 422
    assert c.post("/api/wochentage", json={"wochentage": {"Xx": "Aldi"}}).status_code == 422
    assert not (tmp_path / "s.json").exists()  # nichts geschrieben


def test_kiosk_and_print_have_no_editing_controls(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "SHOPPING_FILE", tmp_path / "s.json")
    c = TestClient(main.app)
    assert "data-day=" not in c.get("/woche?demo=1&kiosk=1").text
    assert "<select data-date" not in c.get("/woche?demo=1").text  # kein Dropdown mehr im Plan


def test_skip_day_roundtrip_and_effect(tmp_path, monkeypatch):
    f = tmp_path / "shopping.json"
    monkeypatch.setattr(main, "SHOPPING_FILE", f)
    c = TestClient(main.app)
    assert c.post("/api/ohne-einkauf", json={"date": "2026-12-12", "skip": True}).status_code == 200
    assert json.loads(f.read_text())["ohne_einkauf"] == ["2026-12-12"]
    assert c.post("/api/ohne-einkauf", json={"date": "nix", "skip": True}).status_code == 422
    assert c.post("/api/ohne-einkauf", json={"date": "2026-12-12", "skip": False}).status_code == 200
    assert json.loads(f.read_text())["ohne_einkauf"] == []


def test_skipped_meals_not_on_list(tmp_path, monkeypatch):
    import asyncio
    from app import demo
    f = tmp_path / "shopping.json"
    monkeypatch.setattr(main, "SHOPPING_FILE", f)
    monkeypatch.setattr(main, "DATA_DIR", tmp_path)
    first = date.today()
    entries = [e for e in demo.demo_entries(first, 14) if e.get("recipe")]
    names = {e["recipeId"]: e["recipe"]["name"] for e in entries}

    async def plan(*a, **k):
        return entries

    async def recipe(slug):
        return demo.demo_detail(names[slug])

    monkeypatch.setattr(main.mealie, "mealplan", plan)
    monkeypatch.setattr(main.mealie, "recipe", recipe)
    data = schedule.load(f)
    schedule.set_day(data, first, "Aldi")
    schedule.save(f, data)

    def total():
        sections, *_ = asyncio.run(main.compute_lists(first, 14, False))
        return sum(s["count"] for s in sections)

    before = total()
    assert before > 0
    data = schedule.load(f)
    for e in entries:
        schedule.set_skip(data, date.fromisoformat(e["date"]), True)
    schedule.save(f, data)
    assert total() == 0


def test_days_open_menu_when_editable(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "SHOPPING_FILE", tmp_path / "s.json")

    async def no_entries(*a, **k):
        return []

    monkeypatch.setattr(main.mealie, "mealplan", no_entries)
    c = TestClient(main.app)
    page = c.get("/woche?start=2026-12-07").text
    assert page.count('class="day editable') == 7 and 'id="daymenu"' in page
    assert 'class="day editable' not in c.get("/woche?start=2026-12-07&kiosk=1").text


def test_recipe_links_and_menu_distinguished(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "SHOPPING_FILE", tmp_path / "s.json")
    monkeypatch.setattr(main, "MEALIE_PUBLIC_URL", "https://raspi:9925")
    entries = [{"date": "2026-12-08", "entryType": "dinner", "recipeId": "r1",
                "recipe": {"id": "r1", "name": "Schinkennudeln", "slug": "schinkennudeln", "image": "x"}}]

    async def plan(*a, **k):
        return entries

    monkeypatch.setattr(main.mealie, "mealplan", plan)
    c = TestClient(main.app)
    page = c.get("/woche?start=2026-12-07").text
    assert page.count('href="https://raspi:9925/g/home/r/schinkennudeln"') == 2  # Bild und Name
    assert 'target="_blank"' in page and 'rel="noopener"' in page
    assert 'e.target.closest("a, button")' in page  # Linkklick öffnet nicht das Einkaufsmenü
    assert "raspi:9925" not in c.get("/woche?start=2026-12-07&kiosk=1").text  # Kiosk: keine Links
    monkeypatch.setattr(main, "MEALIE_PUBLIC_URL", "")
    assert "/g/home/r/" not in c.get("/woche?start=2026-12-07").text  # ohne URL keine Links


def test_view_modes_and_vortag_in_page(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "SHOPPING_FILE", tmp_path / "s.json")
    seen = []

    async def plan(first, last):
        seen.append((first, last))
        return []

    monkeypatch.setattr(main.mealie, "mealplan", plan)
    c = TestClient(main.app)
    today = date.today()
    c.get("/woche")
    assert seen[-1] == (today, today + timedelta(days=7))  # 7 Tage ab heute (+1 Tag für den Vortag-Hinweis)
    c.get("/woche?modus=woche")
    assert seen[-1][0] == today - timedelta(days=today.weekday())
    c.get("/woche?modus=14")
    assert seen[-1] == (today, today + timedelta(days=14))
    c.get("/woche?days=14")  # alter Parameter
    assert seen[-1][1] == today + timedelta(days=14)
    page = c.get("/woche").text
    assert 'aria-current="page">7 Tage' in page and ">Woche<" in page and ">14 Tage<" in page
    assert "Für morgen vorbereiten" in c.get("/woche?demo=1").text  # Demo enthält ein Vortag-Rezept


def test_rewe_online_nie_vorausgewaehlt(tmp_path, monkeypatch):
    from app import main, schedule
    assert "REWE Online" in schedule.STORES
    monkeypatch.setattr(main, "SHOPPING_FILE", tmp_path / "s.json")  # leer: nichts gespeichert
    monkeypatch.setattr(main, "DATA_DIR", tmp_path)
    c = TestClient(main.app)

    async def no_entries(*a, **k):
        return []
    monkeypatch.setattr(main.mealie, "mealplan", no_entries)
    t = c.get("/woche").text
    assert "REWE Online" in t  # wählbar ...
    assert "selected" not in t.split("Feste Einkaufstage")[1].split("</details>")[0]  # ... aber in keinem Wochentag vorbelegt
    assert " checked" not in t.split('id="daymenu"')[1].split("</dialog>")[0]  # und im Tagesmenü nichts angekreuzt
    # nur auf ausdrückliche Wahl wird er gespeichert und angenommen
    assert c.post("/api/einkauf", json={"date": "2026-12-19", "store": "REWE Online"}).status_code == 200
    assert schedule.store_on(schedule.load(tmp_path / "s.json"), date(2026, 12, 19)) == "REWE Online"
    assert schedule.store_on(schedule.load(tmp_path / "s.json"), date(2026, 12, 20)) is None


def test_einkauf_rewe_online_mit_suchlink(monkeypatch):
    from app import demo, main
    start = date.today()
    monkeypatch.setattr(demo, "demo_shopping", lambda s: {s.isoformat(): "REWE Online"})
    t = TestClient(main.app).get(f"/einkauf?demo=1&start={start.isoformat()}&days=14").text
    assert "REWE Online" in t and 'class="rsearch"' in t and "https://www.rewe.de/suche/produkte?search=" in t
    assert "bei REWE suchen" in t
    assert "Beim Metzger" not in t and "Hackfleisch" in t and ">Fleisch<" in t  # kein Metzger beim Online-Einkauf
    # bei anderen Läden keine REWE-Links, Metzger bleibt
    monkeypatch.setattr(demo, "demo_shopping", lambda s: {s.isoformat(): "Aldi"})
    t2 = TestClient(main.app).get(f"/einkauf?demo=1&start={start.isoformat()}&days=14").text
    assert 'class="rsearch"' not in t2 and "Beim Metzger" in t2


def test_rezeptlink_folgt_dem_aufgerufenen_hostnamen(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "SHOPPING_FILE", tmp_path / "s.json")
    monkeypatch.setattr(main, "DATA_DIR", tmp_path)
    monkeypatch.setattr(main, "MEALIE_PUBLIC_URL", "")
    monkeypatch.setattr(main, "MEALIE_PUBLIC_PORT", "9925")

    async def one(*a, **k):
        d = date.today().isoformat()
        return [{"date": d, "entryType": "dinner", "recipeId": "r", "recipe": {"id": "r", "name": "Linsen", "slug": "linsen", "tags": []}}]
    monkeypatch.setattr(main.mealie, "mealplan", one)
    monkeypatch.setattr(main.mealie, "enrich", lambda e: _noop())
    c = TestClient(main.app)
    assert 'href="https://raspi.local:9925/g/home/r/linsen"' in c.get("/woche", headers={"host": "raspi.local:8090"}).text
    assert 'href="https://raspi:9925/g/home/r/linsen"' in c.get("/woche", headers={"host": "raspi:8090"}).text
    assert "/g/home/r/linsen" not in c.get("/woche?kiosk=1", headers={"host": "raspi.local:8090"}).text
    monkeypatch.setattr(main, "MEALIE_PUBLIC_URL", "https://mealie.example:1234")  # fester Wert hat Vorrang
    assert 'href="https://mealie.example:1234/g/home/r/linsen"' in c.get("/woche", headers={"host": "raspi.local:8090"}).text
    monkeypatch.setattr(main, "MEALIE_PUBLIC_URL", "")
    monkeypatch.setattr(main, "MEALIE_PUBLIC_PORT", "")  # nichts eingestellt: keine Links
    assert "/g/home/r/linsen" not in c.get("/woche", headers={"host": "raspi.local:8090"}).text


async def _noop():
    return None


def test_zutaten_endpunkt_und_fenster():
    c = TestClient(main.app)
    d = c.get("/api/zutaten?demo=1&name=Bayerische Schinkennudeln&scale=2").json()
    assert d["title"] == "Bayerische Schinkennudeln" and d["groups"] and d["portions"] == ""  # Demo-Rezept ohne Portionsangabe
    assert c.get("/api/zutaten?demo=1&name=Unbekannt").status_code == 404
    assert c.get("/api/zutaten?slug=../../x").status_code == 400
    page = c.get(f"/woche?demo=1&start={date.today().isoformat()}").text
    assert 'class="time-btn"' in page and 'data-demo="1"' in page and 'id="zutaten"' in page
    assert "Wartezeit: " in page or "Am Vortag vorbereiten" in page
    kiosk = c.get(f"/woche?demo=1&kiosk=1&start={date.today().isoformat()}").text
    assert "time-btn" not in kiosk and 'id="zutaten"' not in kiosk and "data-title" not in kiosk
