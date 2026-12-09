from app.categories import category_for
from app.stores import DEFAULT_LAYOUTS, layout_for
from app.planner import Need, Trip, order_lines, plan_shopping
from datetime import date


def test_category_examples():
    assert category_for("Zwiebel") == "Obst/Gemüse/Salat"
    assert category_for("Suppengrün") == "Obst/Gemüse/Salat"
    assert category_for("Berglinsen") == "Konserven"
    assert category_for("Gemüsebrühe") == "Gewürze"
    assert category_for("Paprikapulver") == "Gewürze"  # nicht "paprika" = Gemüse
    assert category_for("Olivenöl") == "Öl"
    assert category_for("Balsamico") == "Öl"
    assert category_for("Frischkäse") == "Milchprodukte"  # nicht "käse"
    assert category_for("Feta") == "Käse"
    assert category_for("Kokosmilch") == "Asia & Feinkost"
    assert category_for("Gehackte Tomaten") == "Konserven"  # nicht "tomate"
    assert category_for("Tomaten") == "Obst/Gemüse/Salat"
    assert category_for("Eier") == "Eier" and category_for("Reis") == "Konserven"  # "ei" nicht in "Reis"
    assert category_for("Wiener Würstchen") == "Frischetheke"
    assert category_for("Hackfleisch") == "Beim Metzger" and category_for("Hähnchenbrust") == "Beim Metzger"
    assert category_for("Backpapier") == "Sonstiges"


def test_layout_aliases_and_unknown():
    assert layout_for("Supermarkt") == DEFAULT_LAYOUTS["Edeka"]
    assert layout_for("edeka")[:2] == ["Beim Metzger", "Obst/Gemüse/Salat"]
    assert layout_for("Unbekannt") == []


def test_plan_orders_by_edeka_rundgang():
    d = date(2026, 12, 9)
    needs = [Need(f, 1, None, None, False, "R", d) for f in ["Käse", "Nudeln", "Zwiebel", "Eier", "Backpapier", "Lachs", "Rindergulasch"]]
    p = plan_shopping(needs, [Trip(d, "Supermarkt")], d)
    out = order_lines(p.trips[0].lines, layout_for("Supermarkt"))
    assert [l.food for l in out] == ["Rindergulasch", "Zwiebel", "Eier", "Nudeln", "Lachs", "Käse", "Backpapier"]
