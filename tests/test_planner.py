from datetime import date

from app.planner import Need, Trip, fmt_qty, order_lines, plan_shopping
from app.shelf_life import shelf_life_days

D = lambda day: date(2026, 12, day)  # noqa: E731
TODAY = D(9)


def need(food, cook, qty=1, unit=None, label="Obst & Gemüse", on_hand=False, recipe="Eintopf", **kw):
    return Need(food, qty, unit, label, on_hand, recipe, D(cook), **kw)


def test_shelf_life_lookup():
    assert shelf_life_days("Rote Bete") == 14  # nicht "bete"
    assert shelf_life_days("Feldsalat") == 3
    assert shelf_life_days("Lachsfilet") == 4 and shelf_life_days("Fisch") == 1  # Lachs abgepackt, sonstiger Fisch frisch
    assert shelf_life_days("Reis") is None  # "ei" darf nicht in "Reis" treffen
    assert shelf_life_days("Eier") == 21 and shelf_life_days("Ei") == 21
    assert shelf_life_days("Hackfleisch gemischt") == 2
    assert shelf_life_days("Suppengrün") == 6
    assert shelf_life_days("Olivenöl") is None


def test_on_hand_skipped_and_summed():
    needs = [
        need("Zwiebel", 10, on_hand=True),
        need("Linsen", 10, 150, "g", label="Vorrat"),
        need("Linsen", 11, 100, "g", label="Vorrat", recipe="Dal"),
    ]
    p = plan_shopping(needs, [Trip(D(9), "Aldi")], TODAY)
    assert p.skipped_on_hand == ["Zwiebel"]
    (tl,) = p.trips
    assert tl.lines[0].quantity == 250 and tl.lines[0].recipes == ["Eintopf", "Dal"]
    assert not p.warnings


def test_latest_trip_before_cooking():
    trips = [Trip(D(9), "Aldi"), Trip(D(12), "Supermarkt")]
    needs = [need("Möhren", 11), need("Möhren", 14, recipe="Curry")]
    p = plan_shopping(needs, trips, TODAY)
    assert [t.trip.day for t in p.trips] == [D(9), D(12)]
    assert p.trips[0].lines[0].recipes == ["Eintopf"] and p.trips[1].lines[0].recipes == ["Curry"]


def test_short_shelf_life_warns_but_keeps_item():
    p = plan_shopping([need("Feldsalat", 13, recipe="Gratin")], [Trip(D(9), "Aldi")], TODAY)
    assert p.trips[0].lines[0].food == "Feldsalat"
    assert len(p.warnings) == 1 and "3 Tage" in p.warnings[0] and "4 Tage" in p.warnings[0]


def test_fresh_enough_no_warning():
    p = plan_shopping([need("Kürbis", 20)], [Trip(D(9), "Aldi")], TODAY)
    assert p.warnings == []


def test_no_trip_before_cooking():
    p = plan_shopping([need("Zucchini", 10)], [Trip(D(12), "Aldi")], TODAY)
    assert p.trips[-1].trip is None and "kein Einkaufstag davor" in p.warnings[0]


def test_past_trips_ignored():
    p = plan_shopping([need("Zucchini", 10)], [Trip(D(5), "Aldi")], TODAY)
    assert p.trips[-1].trip is None


def test_unparsed_item_without_food_still_listed():
    n = need("Handvoll Kräuter", 10, qty=None, label=None, unparsed=True)
    p = plan_shopping([n], [Trip(D(9), "Aldi")], TODAY)
    line = p.trips[0].lines[0]
    assert line.unparsed and line.label == "Obst/Gemüse/Salat" and line.text() == "Handvoll Kräuter"


def test_order_lines_by_store_layout():
    p = plan_shopping(
        [need("Linsen", 10, label="Vorrat"), need("Möhren", 10), need("Milch", 10, label="Kühlregal"), need("Zimt", 10, label="Gewürze")],
        [Trip(D(9), "Aldi")], TODAY,
    )
    out = order_lines(p.trips[0].lines, ["Obst & Gemüse", "Kühlregal", "Vorrat"])
    assert [l.food for l in out] == ["Möhren", "Milch", "Linsen", "Zimt"]  # Unbekanntes (Gewürze) ans Ende


def test_fmt_qty():
    assert fmt_qty(150) == "150" and fmt_qty(0.5) == "0,5" and fmt_qty(0) == "" and fmt_qty(None) == ""


def test_salt_and_pepper_always_skipped():
    needs = [need("Salz", 10, qty=0, label="Gewürze"), need("Pfeffer", 10, qty=0, label="Gewürze"),
             need("Pfeffer aus der Mühle", 10, qty=0, label="Gewürze"), need("Pfefferminze", 10), need("Salzkartoffeln", 10)]
    p = plan_shopping(needs, [Trip(D(9), "Aldi")], TODAY)
    assert {"Salz", "Pfeffer", "Pfeffer aus der Mühle"} <= set(p.skipped_on_hand)
    assert [l.food for l in p.trips[0].lines] == ["Pfefferminze", "Salzkartoffeln"]  # Namensteile zählen nicht


def test_past_meals_ignored():
    p = plan_shopping([need("Zucchini", 8), need("Möhren", 10)], [Trip(D(9), "Aldi")], TODAY)
    assert [l.food for l in p.trips[0].lines] == ["Möhren"] and p.warnings == []
