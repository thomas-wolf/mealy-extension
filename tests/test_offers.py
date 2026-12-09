import asyncio
import json
from datetime import date
from pathlib import Path

from fastapi.testclient import TestClient

from app import main, matching, offers, suggest, demo

FIX = Path(__file__).parent / "fixtures" / "edeka_offers_sample.json"


def sample():
    return offers.parse_offers(json.loads(FIX.read_text(encoding="utf-8")))


def test_parse_tolerant():
    o = sample()
    assert len(o) == 6
    carrots = next(x for x in o if "möhren" in x.title.lower())
    assert carrots.price == 1.49 and carrots.was == 1.99 and carrots.valid_to == "2026-12-12"
    assert next(x for x in o if "Hackfleisch" in x.title).price == 3.99  # "3,99 €" als Text
    # andere Form: Liste direkt, englische Feldnamen
    alt = offers.parse_offers([{"title": "Gurke", "price": "0,59"}, {"nix": 1}])
    assert [(a.title, a.price) for a in alt] == [("Gurke", 0.59)]
    assert offers.parse_offers({"foo": "bar"}) == []


def test_matching():
    t = [o.title for o in sample()]
    m = lambda food: [x for x in t if matching.matches(food, x)]
    assert m("Möhren") == ["Bio Speisemöhren"]
    assert m("Möhre") == ["Bio Speisemöhren"]
    assert m("Hackfleisch") == ["Gut Ponholz Hackfleisch gemischt"]
    assert m("Erdbeeren") == ["Herzstücke Erdbeeren"]
    assert m("Milch") == ["Buttermilch Orange"]  # bekannte Unschärfe: Zusammensetzung am Wortende; keine Milchschnitte
    assert m("Reis") == [] and not matching.matches("Milchreis", "Milchschnitte")
    assert not matching.matches("Öl", "Olivenöl") and matching.head_word("Öl") is None
    assert matching.matches("rote Beete, vorgegart", "Bio Rote Beete")


def test_score_and_rank():
    o = sample()
    detail = demo.demo_detail("Wirsing-Hack-Pfanne")  # Wirsing, Hackfleisch, Zwiebel (vorhanden)
    s = suggest.score_recipe("Wirsing-Hack-Pfanne", "w", 4.0, detail, o)
    assert s.total == 2 and [f for f, _ in s.hits] == ["Hackfleisch"] and s.share == 0.5
    assert suggest.score_recipe("Pizza vom Blech", "p", None, demo.demo_detail("Pizza vom Blech"), o) is None
    better = suggest.Suggestion("A", "a", 3, 2, [("x", o[0]), ("y", o[1])])
    worse = suggest.Suggestion("B", "b", 5, 2, [("x", o[0])])
    assert [x.name for x in suggest.rank([worse, better])] == ["A", "B"]


def test_cache_and_fallback(tmp_path):
    f = tmp_path / "a.json"
    calls = []

    async def ok(market):
        calls.append(market)
        return sample(), "raw"

    async def broken(market):
        raise offers.OffersError("kaputt")

    t = [1000.0]
    now = lambda: t[0]
    run = lambda fetch, **k: asyncio.run(offers.get_offers("1", f, fetch=fetch, now=now, **k))
    assert len(run(ok)["offers"]) == 6 and calls == ["1"]
    run(ok); assert calls == ["1"]  # aus dem Cache
    t[0] += 13 * 3600
    stale = run(broken)  # Abruf scheitert -> alte Daten mit Hinweis
    assert stale["stale"] and len(stale["offers"]) == 6
    assert run(ok, force=True)["offers"] and len(calls) == 2


def test_pages(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DATA_DIR", tmp_path)
    monkeypatch.setattr(main, "SHOPPING_FILE", tmp_path / "s.json")
    c = TestClient(main.app)
    r = c.get("/angebote?demo=1")
    assert r.status_code == 200 and "Speisemöhren" in r.text and "Auf deiner Liste" in r.text
    v = c.get("/vorschlaege?demo=1")
    assert v.status_code == 200 and "Wirsing-Hack-Pfanne" in v.text and "1 von 2" in v.text
    monkeypatch.setattr(main, "EDEKA_MARKET_ID", "")
    assert "EDEKA_MARKET_ID" in c.get("/angebote").text  # ohne Markt: Hinweis statt Absturz
