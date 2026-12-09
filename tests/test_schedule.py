import json
from datetime import date

from fastapi.testclient import TestClient

from app import main, schedule

DO = date(2026, 12, 10)  # Donnerstag
FR = date(2026, 12, 11)


def test_weekday_default_and_exception():
    data = {"wochentage": {"Do": "Aldi", "So": "Supermarkt"}, "tage": {"2026-12-17": ""}, }
    r = schedule.resolve(data, date(2026, 12, 7), 14)
    assert r == {"2026-12-10": "Aldi", "2026-12-13": "Supermarkt", "2026-12-20": "Supermarkt"}  # 17.12. entfällt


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
    assert schedule.load(p) == {"wochentage": {}, "tage": {}}
    assert schedule.load(tmp_path / "gibtsnicht.json") == {"wochentage": {}, "tage": {}}


def test_api_roundtrip(tmp_path, monkeypatch):
    f = tmp_path / "shopping.json"
    monkeypatch.setattr(main, "SHOPPING_FILE", f)
    monkeypatch.setattr(main, "DATA_DIR", tmp_path)

    async def no_entries(*a, **k):
        return []

    monkeypatch.setattr(main.mealie, "mealplan", no_entries)
    c = TestClient(main.app)
    assert c.post("/api/wochentage", json={"wochentage": {"Do": "Aldi", "So": "Supermarkt"}}).status_code == 200
    assert c.post("/api/einkauf", json={"date": "2026-12-17", "store": ""}).status_code == 200
    saved = json.loads(f.read_text())
    assert saved["wochentage"] == {"Do": "Aldi", "So": "Supermarkt"} and saved["tage"] == {"2026-12-17": ""}
    page = c.get("/woche?start=2026-12-07").text
    assert "Einkauf bei Aldi" in page and "Einkauf bei Supermarkt" in page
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
    assert "data-date" not in TestClient(main.app).get("/woche?demo=1&kiosk=1").text
