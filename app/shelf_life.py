"""Haltbarkeit frischer Lebensmittel (Tage zwischen Einkauf und Kochen).

Konservative Richtwerte für Lagerung im Kühlschrank bzw. kühl und dunkel. Treffer über Namensteile
(längster Treffer gewinnt, z. B. "rote bete" vor "bete"). Unbekannte Zutaten gelten als unkritisch (None).
Eigene Werte: JSON-Datei {"namensteil": tage}, siehe load_overrides().
"""
from __future__ import annotations

import json
from pathlib import Path

DEFAULT_DAYS: dict[str, int] = {
    # Blattgemüse, Kräuter, Beeren: kurz
    "feldsalat": 3, "rucola": 3, "salat": 3, "spinat": 3, "mangold": 4, "pak choi": 4,
    "petersilie": 5, "schnittlauch": 4, "basilikum": 3, "dill": 4, "koriander": 4, "minze": 4, "kräuter": 4,
    "himbeere": 2, "erdbeere": 3, "heidelbeere": 4, "beeren": 3, "weintraube": 5, "trauben": 5,
    "champignon": 4, "pilz": 4, "pfifferling": 2, "spargel": 3,
    # Gemüse: mittel
    "zucchini": 6, "gurke": 6, "tomate": 6, "paprika": 7, "aubergine": 6, "brokkoli": 5, "blumenkohl": 6,
    "fenchel": 6, "erbsenschoten": 4, "zuckerschote": 4, "bohnen": 4, "mais": 5, "avocado": 4,
    "lauch": 10, "porree": 10, "staudensellerie": 10, "suppengrün": 6, "radieschen": 6,
    "wirsing": 10, "spitzkohl": 8,
    # Wurzelgemüse, Kohl, Kürbis, Kartoffeln: lang
    "möhre": 14, "karotte": 14, "sellerie": 14, "rote bete": 14, "rotkohl": 14, "weißkohl": 14, "kohlrabi": 10,
    "pastinake": 14, "petersilienwurzel": 14, "kürbis": 30, "süßkartoffel": 21, "kartoffel": 21,
    "zwiebel": 30, "knoblauch": 30, "ingwer": 14,
    # Obst
    "apfel": 14, "birne": 7, "banane": 5, "zitrone": 14, "limette": 14, "orange": 14, "mandarine": 10,
    # Fleisch, Fisch, Frisches aus der Kühltheke
    "hackfleisch": 2, "hack": 2, "hähnchen": 2, "hühnchen": 2, "pute": 2, "geflügel": 2, "fisch": 1,
    "lachs": 4,  # abgepackt 4 bis 7 Tage (MHD beachten), frisch von der Theke nur etwa 1 Tag
    "garnelen": 1, "rind": 3, "schwein": 3, "schnitzel": 2, "bratwurst": 3, "wiener": 7, "schinken": 5, "aufschnitt": 5,
    "tofu": 7, "sahne": 7, "frischkäse": 14, "quark": 10, "joghurt": 10, "feta": 14, "mozzarella": 7, "ei": 21, "eier": 21,
}


def load_overrides(path: Path | str | None) -> dict[str, int]:
    """Eigene Haltbarkeiten ({"namensteil": tage}); fehlende/kaputte Datei = keine Überschreibungen."""
    if not path:
        return {}
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return {str(k).lower(): int(v) for k, v in data.items()}
    except (OSError, ValueError, AttributeError):
        return {}


def shelf_life_days(name: str, table: dict[str, int] | None = None) -> int | None:
    """Haltbarkeit in Tagen für eine Zutat, None = nicht kritisch/unbekannt."""
    table = table if table is not None else DEFAULT_DAYS
    n = name.lower()
    # "ei" als eigenes Wort, sonst träfe es "Reis", "Eintopf" usw.
    words = set(n.replace(",", " ").replace("(", " ").replace(")", " ").split())
    best: tuple[int, int] | None = None
    for key, days in table.items():
        hit = (key in words) if len(key) <= 3 else (key in n)
        if hit and (best is None or len(key) > best[0]):
            best = (len(key), days)
    return best[1] if best else None
