from datetime import date

import gkeepapi
from fastapi.testclient import TestClient

from app import keep_export, main
from app import planner as pl


def section():
    trip = pl.Trip(date(2026, 12, 10), "Aldi")
    a = pl.Line("Möhren", 500, "g", "Obst/Gemüse/Salat")
    b = pl.Line("Milch", 1, "l", "Milch")
    return {"trip": trip, "groups": [("Obst/Gemüse/Salat", [a]), ("Milch", [b])], "count": 2}


def shown(note):
    return [i.text for i in sorted(note.items, key=lambda i: -int(i.sort))]


def offline_keep(monkeypatch):
    k = gkeepapi.Keep()
    monkeypatch.setattr(k, "sync", lambda *a, **kw: None)  # kein Netz
    return k


def test_title_items_text():
    s = section()
    assert keep_export.note_title(s) == "Einkauf Donnerstag 10.12. Aldi"
    assert keep_export.items(s) == ["500 g Möhren", "1 l Milch"]
    assert keep_export.as_text(s) == "500 g Möhren\n1 l Milch\n"  # nur Positionen, je eine Zeile


def test_sync_creates_in_order_then_updates_keeping_checks(monkeypatch):
    k = offline_keep(monkeypatch)
    r = keep_export.sync_note(k, "T", ["a", "b", "c"])
    assert r["created"] and shown(next(k.find(query="T"))) == ["a", "b", "c"]
    note = next(k.find(query="T"))
    next(i for i in note.items if i.text == "b").checked = True
    r = keep_export.sync_note(k, "T", ["a", "b", "d"])  # c fällt weg, d neu
    assert not r["created"]
    note = next(k.find(query="T"))
    got = [(i.text, i.checked) for i in sorted(note.items, key=lambda i: -int(i.sort))]
    assert got == [("a", False), ("b", True), ("d", False)]
    assert len(list(k.find(query="T"))) == 1  # keine Dublette


def test_endpoints(monkeypatch):
    monkeypatch.delenv("KEEP_USER", raising=False)
    monkeypatch.delenv("KEEP_MASTER_TOKEN", raising=False)
    c = TestClient(main.app)
    assert c.post("/api/keep", json={"date": "2026-12-10"}).status_code == 503  # nicht eingerichtet
    r = c.get("/einkauf/text?demo=1&date=" + date.today().isoformat())
    assert r.status_code == 200 and r.text.strip() and "\n\n" not in r.text and not r.text.startswith("Einkauf ")
    assert c.get("/einkauf/text?demo=1&date=nix").status_code == 422
    page = c.get("/einkauf?demo=1").text
    assert "data-copy" in page and 'data-keep="' not in page  # Keep-Knopf nur wenn eingerichtet
    monkeypatch.setenv("KEEP_USER", "a@b.c")
    monkeypatch.setenv("KEEP_MASTER_TOKEN", "x")
    assert 'data-keep="' not in c.get("/einkauf?demo=1").text  # im Demo nie


def test_copy_uses_page_text_not_network():
    page = TestClient(main.app).get("/einkauf?demo=1").text
    assert 'data-text="' in page and "execCommand" in page  # Rückfall für http ohne Zwischenablage-API
    assert 'fetch("/einkauf/text' not in page  # Kopieren ohne Netzwerkaufruf, damit der Klick direkt wirkt
