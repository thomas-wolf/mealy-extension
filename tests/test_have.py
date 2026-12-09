import json
from datetime import date, timedelta

from fastapi.testclient import TestClient

from app import have, keep_export, main
from app import planner as pl


def test_set_and_prune(tmp_path):
    d = {}
    have.set_have(d, "2026-12-10", "Möhren ", True)
    have.set_have(d, "2026-12-10", "Milch", True)
    have.set_have(d, "2026-12-10", "milch", False)
    assert have.to_json(d, date(2026, 12, 10)) == {"2026-12-10": ["möhren"]}
    old = (date(2026, 12, 10) - timedelta(days=30)).isoformat()
    have.set_have(d, old, "x", True)
    assert old not in have.to_json(d, date(2026, 12, 10))


def test_load_broken(tmp_path):
    p = tmp_path / "v.json"
    p.write_text("{kaputt")
    assert have.load(p) == {}
    assert have.load(tmp_path / "gibtsnicht.json") == {}


def test_api_roundtrip_and_export_skips_have(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DATA_DIR", tmp_path)
    c = TestClient(main.app)
    day = date.today().isoformat()
    assert c.post("/api/vorhanden", json={"date": day, "food": "Möhren", "have": True}).status_code == 200
    assert json.loads((tmp_path / "vorhanden.json").read_text()) == {day: ["möhren"]}
    assert c.post("/api/vorhanden", json={"date": "nix", "food": "x", "have": True}).status_code == 422
    assert c.post("/api/vorhanden", json={"date": day, "food": " ", "have": True}).status_code == 422
    a = pl.Line("Möhren", 500, "g", "Obst/Gemüse/Salat", have=True)
    b = pl.Line("Milch", 1, "l", "Milch")
    sec = {"trip": pl.Trip(date.today(), "Aldi"), "groups": [("Obst/Gemüse/Salat", [a]), ("Milch", [b])], "count": 2}
    assert keep_export.items(sec) == ["1 l Milch"]
    t = keep_export.as_text(sec)
    assert "Möhren" not in t and "Obst" not in t and "Milch" in t  # leere Abteilung entfällt


def test_page_marks_have(tmp_path, monkeypatch):
    import asyncio
    from app import demo, schedule
    monkeypatch.setattr(main, "DATA_DIR", tmp_path)
    monkeypatch.setattr(main, "SHOPPING_FILE", tmp_path / "s.json")
    first = date.today()
    entries = [e for e in demo.demo_entries(first, 14) if e.get("recipe")]
    names = {e["recipeId"]: e["recipe"]["name"] for e in entries}

    async def plan(*a, **k):
        return entries

    async def recipe(slug):
        return demo.demo_detail(names[slug])

    monkeypatch.setattr(main.mealie, "mealplan", plan)
    monkeypatch.setattr(main.mealie, "recipe", recipe)
    data = schedule.load(tmp_path / "s.json")
    schedule.set_day(data, first, "Aldi")
    schedule.save(tmp_path / "s.json", data)
    sections, *_ = asyncio.run(main.compute_lists(first, 14, False))
    line = next(l for s in sections if s["trip"] for _, ls in s["groups"] for l in ls)
    c = TestClient(main.app)
    assert 'class="box"' in c.get("/einkauf").text
    c.post("/api/vorhanden", json={"date": first.isoformat(), "food": line.food, "have": True})
    sections, *_ = asyncio.run(main.compute_lists(first, 14, False))
    again = next(l for s in sections if s["trip"] for _, ls in s["groups"] for l in ls if l.food == line.food)
    assert again.have
    assert 'aria-checked="true"' in c.get("/einkauf").text
