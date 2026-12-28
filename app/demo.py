"""Beispieldaten für ?demo=1 und für Tests/Screenshots (kein Mealie nötig)."""
from __future__ import annotations

from datetime import date, timedelta

# (Mittag/Abendessen-Titel, Zeit) – bewusst nah an echtem Familien-Speiseplan
_DINNERS = [
    ("Deftiger Erbsen-Linsen-Kräutereintopf", "45 Min."),
    ("Bayerische Schinkennudeln", "30 Min."),
    ("Ofengemüse mit Feta und Kräuterquark", "50 Min."),
    None,  # kein Kochen
    ("Spaghetti mit Zucchini-Zitronen-Soße", "20 Min."),
    ("Kürbissuppe mit Kernöl", "40 Min."),
    ("Linsen-Dal mit Reis", "35 Min."),
    ("Kartoffelgratin mit Feldsalat", "60 Min."),
    ("Wirsing-Hack-Pfanne", "30 Min."),
    ("Tomatensuppe mit Grillkäse-Brot", "30 Min."),
    ("Pizza vom Blech", "70 Min."),
    ("Rotkohl, Klöße und Bratwurst", "75 Min."),
    ("Gemüsecurry mit Kichererbsen", "35 Min."),
    ("Reste-Tag", ""),
]


# Erkannte Wartezeiten (so liefert sie Mealie.enrich aus dem Rezepttext)
_DEMO_WAITS = {
    10: {"what": "Teig gehen lassen", "label": "1 Std.", "minutes": 60, "overnight": False, "text": "Den Teig abdecken und 1 Stunde gehen lassen."},
    6: {"what": "Einweichen", "label": "über Nacht", "minutes": 720, "overnight": True, "text": "Die Linsen über Nacht in Wasser einweichen."},
}


def demo_entries(start: date, count: int) -> list[dict]:
    out = []
    for i in range(count):
        d = start + timedelta(days=i)
        meal = _DINNERS[i % len(_DINNERS)]
        if meal is None:
            continue
        title, time = meal
        if title == "Reste-Tag":
            out.append({"date": d.isoformat(), "entryType": "dinner", "title": title, "text": "Was der Kühlschrank hergibt"})
            continue
        out.append(
            {
                "date": d.isoformat(),
                "entryType": "dinner",
                "recipeId": f"demo-{i}",
                "recipe": {"id": f"demo-{i}", "name": title, "totalTime": time, "image": "demo",
                           "tags": ([{"name": "Vorbereitung am Vortag"}] if i == 2 else []) + ([{"name": "NDR Ernährungsdocs"}] if i == 1 else []) + ([{"name": "Schnell"}] if i == 5 else []),
                           **({"orgURL": "https://www.ndr.de/ratgeber/gesundheit/rezept-demo,rezept1.html"} if i == 4 else {}),
                           **({"_wait": _DEMO_WAITS[i]} if i in _DEMO_WAITS else {})},
                "_demo_image": i,
            }
        )
        if d.weekday() == 5:  # Samstag: zusätzlich Mittagessen als Freitext
            out.append({"date": d.isoformat(), "entryType": "lunch", "title": "Brot, Aufschnitt, Rohkost", "text": "aus dem Kochbuch: Brotzeit"})
    return out


def demo_shopping(start: date) -> dict[str, str]:
    return {
        start.isoformat(): "Aldi",
        (start + timedelta(days=4)).isoformat(): "Supermarkt",
        (start + timedelta(days=8)).isoformat(): "Aldi",
    }


_PALETTE = [("#cfe8d5", "#7fbf92"), ("#f6d9c9", "#e59a76"), ("#e6dcf2", "#a58bd0"), ("#fbe9a6", "#e8b923"), ("#cfe3f1", "#76a9cf")]


def demo_svg(n: int) -> str:
    a, b = _PALETTE[n % len(_PALETTE)]
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 260"><defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">'
        f'<stop offset="0" stop-color="{a}"/><stop offset="1" stop-color="{b}"/></linearGradient></defs>'
        f'<rect width="400" height="260" fill="url(#g)"/><circle cx="200" cy="135" r="86" fill="#fff" fill-opacity=".85"/>'
        f'<circle cx="200" cy="135" r="62" fill="{b}" fill-opacity=".55"/></svg>'
    )


# Zutaten der Demo-Gerichte in Mealie-Form: (Menge, Einheit, Zutat, immer vorhanden)
_ING = {
    "Deftiger Erbsen-Linsen-Kräutereintopf": [(1, None, "Zwiebel", True), (1, None, "Suppengrün", False), (150, "g", "Berglinsen", False),
                                              (1, "l", "Gemüsebrühe", False), (150, "g", "Erbsen", False), (3, "EL", "Balsamico", False), (0, None, "Salz", False)],
    "Bayerische Schinkennudeln": [(250, "g", "Nudeln", False), (150, "g", "Schinken", False), (4, None, "Eier", False), (1, None, "Zwiebel", True)],
    "Ofengemüse mit Feta und Kräuterquark": [(1, None, "Zucchini", False), (2, None, "Paprika", False), (200, "g", "Feta", False), (250, "g", "Quark", False), (1, "Bund", "Petersilie", False)],
    "Spaghetti mit Zucchini-Zitronen-Soße": [(400, "g", "Spaghetti", False), (2, None, "Zucchini", False), (1, None, "Zitrone", False), (100, "g", "Parmesan", False)],
    "Kürbissuppe mit Kernöl": [(1, None, "Kürbis", False), (1, None, "Zwiebel", True), (200, "ml", "Sahne", False), (1, "l", "Gemüsebrühe", False)],
    "Linsen-Dal mit Reis": [(200, "g", "Berglinsen", False), (250, "g", "Basmatireis", False), (1, "Dose", "Kokosmilch", False), (1, None, "Ingwer", False), (2, "EL", "Kurkuma", False)],
    "Kartoffelgratin mit Feldsalat": [(1, "kg", "Kartoffeln", False), (200, "ml", "Sahne", False), (100, "g", "Gouda", False), (150, "g", "Feldsalat", False)],
    "Wirsing-Hack-Pfanne": [(1, None, "Wirsing", False), (400, "g", "Hackfleisch", False), (1, None, "Zwiebel", True)],
    "Tomatensuppe mit Grillkäse-Brot": [(1, "Dose", "Gehackte Tomaten", False), (4, "Scheiben", "Toastbrot", False), (200, "g", "Halloumi", False)],
    "Pizza vom Blech": [(500, "g", "Mehl", False), (1, None, "Hefe", False), (200, "g", "Mozzarella", False), (1, "Dose", "Passierte Tomaten", False)],
    "Rotkohl, Klöße und Bratwurst": [(1, None, "Rotkohl", False), (4, None, "Bratwurst", False), (1, "Packung", "Klöße", False)],
    "Gemüsecurry mit Kichererbsen": [(1, "Dose", "Kichererbsen", False), (1, None, "Blumenkohl", False), (1, "Dose", "Kokosmilch", False), (250, "g", "Basmatireis", False)],
}


def demo_detail(name: str) -> dict:
    items = _ING.get(name, [])
    return {
        "recipeIngredient": [
            {"quantity": q, "unit": {"abbreviation": u} if u else None, "food": {"name": f, "onHand": oh, "label": None}, "note": "", "display": f}
            for (q, u, f, oh) in items
        ]
        + ([{"quantity": 1, "unit": {"name": "Handvoll"}, "food": None, "note": "Kräuter", "display": "1 Handvoll Kräuter"}] if name.startswith("Deftiger") else [])
    }
