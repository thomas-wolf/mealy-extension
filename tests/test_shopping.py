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


def test_scale_applies_to_linked_ingredients_only():
    from app import shopping as sh, week
    detail = {"recipeIngredient": [
        {"quantity": 300, "unit": {"abbreviation": "g"}, "food": {"name": "Linsen"}},
        {"quantity": 0, "food": {"name": "Salz"}},
        {"note": "1 Handvoll Kräuter", "quantity": 1},  # nicht verknüpft
    ]}
    from datetime import date
    n = sh.needs_from_recipe(date(2026, 12, 9), "Eintopf", detail, 4 / 3)
    assert round(n[0].quantity, 2) == 400.0 and n[1].quantity is None and n[2].quantity == 1
    assert sh.scale_of({"recipeScale": 1.3333}) > 1.33 and sh.scale_of({}) == 1.0
    assert sh.scale_of({"recipeScale": "x"}) == 1.0 and sh.scale_of({"recipeScale": 0}) == 1.0
    assert week.portions_text(3.0, 4 / 3) == "4 Portionen"
    assert week.portions_text(3.0, 1) == "" and week.portions_text(0, 2) == "" and week.portions_text(4, 0.25) == "1 Portion"
    assert week.portions_text(3, 1.2) == "3,5 Portionen"


def test_week_shows_portions(monkeypatch, tmp_path):
    from app import main
    monkeypatch.setattr(main, "SHOPPING_FILE", tmp_path / "s.json")
    e = [{"date": "2026-12-08", "entryType": "dinner", "recipeId": "r", "recipeScale": 4 / 3,
          "recipe": {"id": "r", "name": "Eintopf", "slug": "eintopf", "recipeServings": 3.0}}]

    async def plan(*a, **k):
        return e

    monkeypatch.setattr(main.mealie, "mealplan", plan)
    assert "4 Portionen" in TestClient(main.app).get("/woche?start=2026-12-07").text


def test_zutatengruppen_skaliert_mit_ueberschriften():
    from app.shopping import fmt_qty, ingredient_groups
    assert [fmt_qty(x) for x in (2, 1.5, 0.5, 0.25, 1.25, 0.3333)] == ["2", "1½", "½", "¼", "1¼", "0,33"]
    detail = {"recipeIngredient": [
        {"quantity": 200, "unit": {"abbreviation": "g"}, "food": {"name": "Mehl"}, "note": "gesiebt", "title": "Teig"},
        {"quantity": 1, "unit": None, "food": {"name": "Ei"}, "note": ""},
        {"quantity": 0, "unit": None, "food": None, "note": "", "display": "1 Handvoll Kräuter", "title": "Soße"},
        {"quantity": 0, "unit": None, "food": None, "note": "", "display": ""},
    ]}
    g = ingredient_groups(detail, 1.5)
    assert g == [{"title": "Teig", "items": ["300 g Mehl, gesiebt", "1½ Ei"]}, {"title": "Soße", "items": ["1 Handvoll Kräuter"]}]
    assert ingredient_groups({}) == [] and ingredient_groups({"recipeIngredient": [{"food": {"name": "Salz"}}]}) == [{"title": None, "items": ["Salz"]}]
