from datetime import date

from fastapi.testclient import TestClient

from app.main import app
from app.shopping import needs_from_recipe

D = date(2026, 12, 10)

DETAIL = {  # Form wie bei der Mealie-API (nach eurem Eintopf-Rezept)
    "recipeIngredient": [
        {"quantity": 1, "unit": None, "food": {"name": "Zwiebel", "onHand": True, "label": None}, "note": "", "display": "1 Zwiebel"},
        {"quantity": 150, "unit": {"name": "Gramm", "abbreviation": "g"}, "food": {"name": "Berglinsen", "onHand": False, "label": None}, "note": ""},
        {"quantity": 3, "unit": {"name": "Esslöffel"}, "food": {"name": "Olivenöl", "onHand": False, "label": {"name": "Öl"}}, "note": ""},
        {"quantity": 1, "unit": {"name": "Handvoll"}, "food": None, "note": "Kräuter", "display": "1 Handvoll Kräuter"},
        {"quantity": 0, "unit": None, "food": {"name": "Salz", "onHand": False}, "note": ""},
        {"quantity": None, "unit": None, "food": None, "note": "", "display": ""},
    ]
}


def test_needs_from_recipe():
    n = needs_from_recipe(D, "Eintopf", DETAIL)
    assert [x.food for x in n] == ["Zwiebel", "Berglinsen", "Olivenöl", "Kräuter", "Salz"]  # leere Zeile entfällt
    assert n[0].on_hand and not n[1].on_hand
    assert (n[1].quantity, n[1].unit) == (150, "g")  # Kürzel bevorzugt
    assert n[2].unit == "Esslöffel" and n[2].label == "Öl"
    assert n[3].unparsed and n[3].quantity == 1 and n[3].unit == "Handvoll"
    assert n[4].quantity is None  # Menge 0 = keine Menge


def test_einkauf_demo_page():
    r = TestClient(app).get("/einkauf?demo=1&start=" + date.today().isoformat() + "&days=14")
    assert r.status_code == 200
    t = r.text
    assert "Einkauf bei" not in t and "Aldi" in t and "Supermarkt" in t
    assert "Immer vorhanden, nicht auf der Liste" in t and "Zwiebel" in t
    assert "Beim Metzger" in t and "Hackfleisch" in t
    assert "Handvoll Kräuter" in t


def test_einkauf_mealie_down(monkeypatch):
    from app import main
    from app.mealie import MealieError

    async def boom(*a, **k):
        raise MealieError("Mealie nicht erreichbar (ConnectError)")

    monkeypatch.setattr(main.mealie, "mealplan", boom)
    r = TestClient(app).get("/einkauf")
    assert r.status_code == 200 and "Mealie nicht erreichbar" in r.text
