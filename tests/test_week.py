from datetime import date

from fastapi.testclient import TestClient

from app import week
from app.main import app

TODAY = date(2026, 12, 9)  # Mittwoch


def entry(d, kind="dinner", title=None, recipe=None, text=""):
    e = {"date": d, "entryType": kind, "title": title or "", "text": text}
    if recipe:
        e["recipeId"], e["recipe"] = "r1", {"id": "r1", "name": recipe, "totalTime": "30 Min.", "image": "x"}
    return e


def test_monday_of():
    assert week.monday_of(TODAY) == date(2026, 12, 7)
    assert week.monday_of(date(2026, 12, 7)) == date(2026, 12, 7)
    assert week.monday_of(date(2026, 12, 13)) == date(2026, 12, 7)


def test_build_days_basic():
    days = week.build_days(date(2026, 12, 7), 7, [entry("2026-12-09", recipe="Eintopf")], {"2026-12-10": "Aldi"}, TODAY)
    assert [d.weekday for d in days][:3] == ["Montag", "Dienstag", "Mittwoch"]
    assert days[2].is_today and not days[1].is_today
    assert days[1].is_past and not days[3].is_past
    assert days[2].meals[0].title == "Eintopf" and days[2].meals[0].has_image
    assert days[3].shop == "Aldi" and days[0].shop is None
    assert days[0].meals == []  # Tag ohne Kochen bleibt leer


def test_meal_order_and_freitext():
    es = [entry("2026-12-09", "dinner", title="Pizza"), entry("2026-12-09", "lunch", title="Brotzeit", text="Kochbuch S. 12")]
    d = week.build_days(TODAY, 1, es, {}, TODAY)[0]
    assert [m.kind_label for m in d.meals] == ["Mittag", "Abendessen"]
    assert d.meals[0].title == "Brotzeit" and d.meals[0].note == "Kochbuch S. 12"


def test_broken_entries_ignored():
    es = [{"date": "kaputt"}, {"entryType": "dinner"}, entry("2026-12-09")]  # kein Titel, kein Text
    assert week.build_days(TODAY, 1, es, {}, TODAY)[0].meals == []


def test_month_boundary_label():
    days = week.build_days(date(2026, 12, 28), 7, [], {}, TODAY)
    assert week.range_label(days) == "28. Dez – 3. Jan"
    days = week.build_days(date(2026, 12, 7), 7, [], {}, TODAY)
    assert week.range_label(days) == "7.–13. Dez"


def test_demo_page_renders():
    c = TestClient(app)
    r = c.get("/woche?demo=1&start=2026-12-07")
    assert r.status_code == 200
    assert "Speiseplan" in r.text and "Einkauf bei Aldi" in r.text
    assert "Kein Kochen geplant" in r.text or "Heute bleibt die Küche kalt" in r.text


def test_kiosk_has_no_controls_and_refreshes():
    r = TestClient(app).get("/woche?demo=1&kiosk=1")
    assert 'http-equiv="refresh"' in r.text and "Drucken" not in r.text


def test_mealie_down_shows_message_not_crash(monkeypatch):
    from app import main
    from app.mealie import MealieError

    async def boom(*a, **k):
        raise MealieError("Mealie nicht erreichbar (ConnectError)")

    monkeypatch.setattr(main.mealie, "mealplan", boom)
    r = TestClient(app).get("/woche")
    assert r.status_code == 200 and "Mealie nicht erreichbar" in r.text


def test_demo_image_and_missing_image():
    c = TestClient(app)
    assert c.get("/img/demo-3").headers["content-type"].startswith("image/svg")
    assert c.get("/img/demo-x").status_code == 404


def test_vortag_hint_and_badge():
    from datetime import date
    from app.week import build_days
    e = [{"date": "2026-12-13", "entryType": "dinner", "recipeId": "r",
          "recipe": {"id": "r", "name": "Lachs", "tags": [{"name": "Vortag"}]}},
         {"date": "2026-12-13", "entryType": "dinner", "recipeId": "q", "recipe": {"id": "q", "name": "Suppe", "tags": []}}]
    days = build_days(date(2026, 12, 12), 2, e, {}, date(2026, 12, 12))
    assert days[0].prep_next == ["Lachs"]  # Samstag: für morgen vorbereiten
    assert days[1].prep_next == [] and any(m.prep for m in days[1].meals)
    # in der Vergangenheit kein Hinweis mehr
    assert build_days(date(2026, 12, 12), 2, e, {}, date(2026, 12, 14))[0].prep_next == []
    # Tag-Schreibweise egal
    e[0]["recipe"]["tags"] = [{"name": " Vorbereitung am VORTAG "}]
    assert build_days(date(2026, 12, 12), 2, e, {}, date(2026, 12, 12))[0].prep_next == ["Lachs"]


def test_ndr_marke():
    from datetime import date
    from app.week import build_days
    e = [{"date": "2026-12-12", "entryType": "dinner", "recipeId": "r",
          "recipe": {"id": "r", "name": "Linsen", "tags": [{"name": " ndr ernährungsdocs "}]}},
         {"date": "2026-12-12", "entryType": "lunch", "recipeId": "q", "recipe": {"id": "q", "name": "Suppe", "tags": [{"name": "Chefkoch"}]}}]
    meals = build_days(date(2026, 12, 12), 1, e, {}, date(2026, 12, 12))[0].meals
    assert {m.title: m.ndr for m in meals} == {"Linsen": True, "Suppe": False}


def test_ndr_marke_per_url_und_tag():
    from app.week import is_ndr_url
    assert is_ndr_url("https://www.ndr.de/ratgeber/x.html") and is_ndr_url("https://ndr.de/a")
    assert not is_ndr_url("https://www.chefkoch.de/rezepte/1") and not is_ndr_url("https://notndr.de/x") and not is_ndr_url(None)
    from datetime import date
    from app.week import build_days
    e = [{"date": "2026-12-12", "entryType": "dinner", "recipeId": "a", "recipe": {"id": "a", "name": "A", "tags": [{"name": "NDR Ernährungsdocs"}]}},
         {"date": "2026-12-12", "entryType": "lunch", "recipeId": "b", "recipe": {"id": "b", "name": "B", "tags": [], "orgURL": "https://www.ndr.de/x"}},
         {"date": "2026-12-12", "entryType": "breakfast", "recipeId": "c", "recipe": {"id": "c", "name": "C", "tags": [], "orgURL": "https://www.chefkoch.de/x"}}]
    m = {x.title: x.ndr for x in build_days(date(2026, 12, 12), 1, e, {}, date(2026, 12, 12))[0].meals}
    assert m == {"A": True, "B": True, "C": False}


def test_add_sources_laedt_nur_fehlende_nach():
    import asyncio
    from app.mealie import Mealie
    m = Mealie("http://x", "t")
    calls = []

    async def fake(slug):
        calls.append(slug)
        if slug == "kaputt":
            raise RuntimeError("boom")
        return {"orgURL": "https://www.ndr.de/r" if slug == "ndr" else "https://chefkoch.de/r"}
    m.recipe = fake
    e = [{"recipe": {"slug": "ndr", "tags": []}}, {"recipe": {"slug": "ck", "tags": []}},
         {"recipe": {"slug": "mit", "tags": [], "orgURL": None}},        # Feld vorhanden -> kein Abruf
         {"recipe": {"slug": "tag", "tags": [{"name": "NDR"}]}},         # Tag reicht -> kein Abruf
         {"recipe": {"slug": "kaputt", "tags": []}}, {"title": "Notiz"}, {"recipe": {"slug": "ndr", "tags": []}}]
    asyncio.run(m.add_sources(e))
    assert sorted(calls) == ["ck", "kaputt", "ndr"]  # ndr nur einmal
    assert e[0]["recipe"]["orgURL"].endswith("ndr.de/r") and e[6]["recipe"]["orgURL"].endswith("ndr.de/r")
    assert e[4]["recipe"]["orgURL"] is None


def test_parse_minutes():
    from app.week import parse_minutes as pm
    assert pm("20 Min.") == 20 and pm("35 Minutes") == 35 and pm("45") == 45
    assert pm("1 Hour 5 Minutes") == 65 and pm("1 Std 30 Min") == 90 and pm("PT1H20M") == 80 and pm("PT20M") == 20
    assert pm("1,5 Stunden") == 90 and pm("2 hours") == 120
    assert pm("") is None and pm(None) is None and pm("ein Weilchen") is None and pm("3 Äpfel") is None


def test_schnelle_kueche():
    from datetime import date
    from app.week import build_days
    def rec(i, name, time="", tags=()):
        return {"date": "2026-12-12", "entryType": "dinner", "recipeId": i,
                "recipe": {"id": i, "name": name, "totalTime": time, "tags": [{"name": t} for t in tags]}}
    e = [rec("a", "A", "20 Minutes"), rec("b", "B", "21 Min."), rec("c", "C", "", ["QUICK"]), rec("d", "D", "2 Std", [" schnell "]),
         rec("e", "E", ""), rec("f", "F", "0"),
         {"date": "2026-12-12", "entryType": "dinner", "title": "Pizza essen", "text": "15 Min."}]
    m = {x.title: x.quick for x in build_days(date(2026, 12, 12), 1, e, {}, date(2026, 12, 12))[0].meals}
    assert m == {"A": True, "B": False, "C": True, "D": True, "E": False, "F": False, "Pizza essen": False}


def test_marken_auch_ueber_kategorien():
    from datetime import date
    from app.week import build_days
    r = {"id": "a", "name": "Gyros", "tags": [], "recipeCategory": [{"name": "Schnell"}, {"name": "Fisch"}]}
    q = {"id": "b", "name": "Linsen", "tags": [], "recipeCategory": [{"name": "NDR Ernährungsdocs"}, {"name": "Vortag"}]}
    e = [{"date": "2026-12-16", "entryType": "dinner", "recipeId": "a", "recipe": r},
         {"date": "2026-12-16", "entryType": "lunch", "recipeId": "b", "recipe": q}]
    m = {x.title: x for x in build_days(date(2026, 12, 16), 1, e, {}, date(2026, 12, 16))[0].meals}
    assert m["Gyros"].quick and not m["Gyros"].ndr
    assert m["Linsen"].ndr and m["Linsen"].prep and not m["Linsen"].quick


def test_kochzeit_text():
    from app.week import time_text
    assert time_text({"totalTime": "35 Minutes"}) == "35 Min."
    assert time_text({"totalTime": "PT1H5M"}) == "1 Std. 5 Min." and time_text({"totalTime": "120"}) == "2 Std."
    assert time_text({"totalTime": "über Nacht"}) == "über Nacht"                      # nicht lesbar: als Text behalten
    assert time_text({"totalTime": None, "prepTime": "10 Min.", "cookTime": "PT25M"}) == "35 Min."  # Gesamtzeit fehlt: Summe
    assert time_text({"totalTime": "20 Min.", "prepTime": "5 Min.", "cookTime": "30 Min."}) == "20 Min."  # Gesamtzeit gewinnt
    assert time_text({}) == "" and time_text({"totalTime": "0"}) == ""


def test_schnell_auch_aus_einzelzeiten():
    from datetime import date
    from app.week import build_days
    r = {"id": "a", "name": "A", "tags": [], "prepTime": "5 Min.", "cookTime": "10 Min."}
    e = [{"date": "2026-12-27", "entryType": "dinner", "recipeId": "a", "recipe": r}]
    m = build_days(date(2026, 12, 27), 1, e, {}, date(2026, 12, 27))[0].meals[0]
    assert m.time == "15 Min." and m.quick
