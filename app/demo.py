"""Beispieldaten für ?demo=1 und für Tests/Screenshots (kein Mealie nötig)."""
from __future__ import annotations

from datetime import date, timedelta

# (Mittag/Abendessen-Titel, Zeit) – bewusst nah an echtem Familien-Speiseplan
_DINNERS = [
    ("Deftiger Erbsen-Linsen-Kräutereintopf", "45 Min."),
    ("Bayerische Schinkennudeln", "30 Min."),
    ("Ofengemüse mit Feta und Kräuterquark", "50 Min."),
    None,  # kein Kochen
    ("Spaghetti mit Zucchini-Zitronen-Soße", "25 Min."),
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
                "recipe": {"id": f"demo-{i}", "name": title, "totalTime": time, "image": "demo"},
                "_demo_image": i,
            }
        )
        if d.weekday() == 5:  # Samstag: zusätzlich Mittagessen als Freitext
            out.append({"date": d.isoformat(), "entryType": "lunch", "title": "Brot, Aufschnitt, Rohkost", "text": "aus dem Kochbuch: Brotzeit"})
    return out


def demo_shopping(start: date) -> dict[str, str]:
    return {
        (start + timedelta(days=1)).isoformat(): "Aldi",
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
