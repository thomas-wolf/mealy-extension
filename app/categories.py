"""Abteilung einer Zutat (z. B. "Käse", "TK") aus dem Namen. Mealie-Kategorien (Labels) sind bei euch nicht vergeben.

Die Abteilungen entsprechen dem Edeka-Rundgang. Längster Namensteil gewinnt ("gehackte tomaten" vor "tomate").
Eigene Zuordnungen: JSON {"namensteil": "Abteilung"} per load_overrides(), überschreiben die Standardwerte.
"""
from __future__ import annotations

import json
from pathlib import Path

OBST = "Obst/Gemüse/Salat"
EIER = "Eier"
GEWUERZE = "Gewürze"
NUESSE = "Nüsse"
OEL = "Öl"
FRUEHSTUECK = "Frühstück"
MUESLI = "Müsli & Flocken"
REIS = "Reis"
BACKEN = "Zucker & Backen"
NUDELN = "Tomatensoße & Nudeln"
KONSERVEN = "Konserven"
FRISCHE = "Frischetheke"
ASIA = "Asia & Feinkost"
TOAST = "Toast"
TK = "TK"
FISCH = "Fisch"
MILCH = "Milch"
MILCHPROD = "Milchprodukte"
KAESE = "Käse"
METZGER = "Beim Metzger"
SONSTIGES = "Sonstiges"

_GROUPS: dict[str, list[str]] = {
    OBST: ["salat", "rucola", "spinat", "mangold", "pak choi", "kräuter", "petersilie", "schnittlauch", "basilikum", "dill",
           "koriander", "minze", "zucchini", "gurke", "tomate", "paprika", "aubergine", "brokkoli", "blumenkohl", "fenchel",
           "lauch", "porree", "staudensellerie", "sellerie", "suppengrün", "radieschen", "wirsing", "kohl", "kohlrabi", "möhre",
           "karotte", "rote bete", "pastinake", "kürbis", "kartoffel", "zwiebel", "knoblauch", "ingwer", "champignon", "pilz",
           "pfifferling", "spargel", "avocado", "bohnen", "apfel", "birne", "banane", "zitrone", "limette", "orange", "mandarine",
           "beeren", "erdbeere", "himbeere", "heidelbeere", "trauben", "frühlingszwiebel", "zuckerschote", "erbsen"],
    EIER: ["ei", "eier"],
    GEWUERZE: ["paprikapulver", "zimt", "kümmel", "kreuzkümmel", "curry", "oregano", "thymian", "lorbeer", "muskat", "kurkuma",
               "chili", "gewürz", "vanille", "brühe", "rosmarin", "majoran", "cayenne", "senf", "gewürzmischung"],
    NUESSE: ["nuss", "nüsse", "mandel", "walnuss", "cashew", "erdnuss", "haselnuss", "kerne", "rosinen", "pinienkerne"],
    OEL: ["öl", "olivenöl", "rapsöl", "essig", "balsamico"],
    FRUEHSTUECK: ["marmelade", "honig", "nutella", "aufstrich", "kaffee", "tee", "kakao"],
    MUESLI: ["müsli", "haferflocken", "flocken", "cornflakes"],
    NUDELN: ["nudel", "spaghetti", "penne", "pasta", "tagliatelle", "fusilli", "tomatensoße", "tomatensauce", "pesto"],
    KONSERVEN: ["gehackte tomaten", "passierte tomaten", "dose", "konserve", "kidneybohnen", "kichererbsen", "linsen", "thunfisch", "mais"],
    REIS: ["reis", "basmati", "couscous", "bulgur", "risotto", "quinoa"],
    BACKEN: ["mehl", "zucker", "backpulver", "hefe", "vanillezucker", "puderzucker", "speisestärke", "stärke", "backpapier",
             "natron", "gelatine", "kuvertüre", "schokolade"],
    METZGER: ["fleisch", "hack", "hähnchen", "hühnchen", "pute", "geflügel", "schnitzel", "bratwurst", "rind", "schwein",
              "gulasch", "braten", "steak", "kotelett", "speck", "lamm"],
    FRISCHE: ["wurst", "wiener", "schinken", "aufschnitt", "salami"],
    ASIA: ["sojasoße", "sojasauce", "kokosmilch", "reisnudeln", "sesam", "currypaste", "sambal", "oliven", "tofu", "miso"],
    TOAST: ["toast", "brot", "brötchen", "tortilla", "wrap"],
    TK: ["tk", "tiefkühl", "tiefgefroren", "tiefgekühlt", "gefroren", "pizza", "eis"],
    FISCH: ["fisch", "lachs", "garnelen", "forelle", "kabeljau", "seelachs"],
    MILCH: ["milch", "hafermilch", "buttermilch"],
    MILCHPROD: ["joghurt", "quark", "butter", "frischkäse", "sahne", "schmand", "creme fraiche", "crème fraîche", "margarine"],
    KAESE: ["käse", "feta", "mozzarella", "parmesan", "gouda", "emmentaler", "halloumi"],
}
# "kokosmilch" (Asia) schlägt "milch", "frischkäse" (Milchprodukte) schlägt "käse" durch die Längenregel.
DEFAULT_CATEGORIES: dict[str, str] = {key: cat for cat, keys in _GROUPS.items() for key in keys}


def load_overrides(path: Path | str | None) -> dict[str, str]:
    if not path:
        return {}
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return {str(k).lower(): str(v) for k, v in data.items()}
    except (OSError, ValueError, AttributeError):
        return {}


_TK_MARKERS = ("tiefkühl", "tiefgefroren", "tiefgekühlt", "gefroren")


def category_for(name: str, table: dict[str, str] | None = None) -> str:
    table = table if table is not None else DEFAULT_CATEGORIES
    n = name.lower()
    words = set(n.replace(",", " ").replace("(", " ").replace(")", " ").split())
    # Eine TK-Angabe im Namen gewinnt immer ("Erbsen (TK)", "Tiefkühlspinat"), sonst träfe der längere Gemüse-Treffer.
    if "tk" in words or any(m in n for m in _TK_MARKERS):
        return TK
    best: tuple[int, str] | None = None
    for key, cat in table.items():
        hit = (key in words) if len(key) <= 3 else (key in n)
        if hit and (best is None or len(key) > best[0]):
            best = (len(key), cat)
    return best[1] if best else SONSTIGES
