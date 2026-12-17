"""Reihenfolge der Abteilungen im Laden (Rundgang von vorn nach hinten).

Fleisch kaufen sie meist beim Metzger: eigener Block "Beim Metzger" ganz oben. Edeka: von dir vorgegeben. Aldi: Entwurf nach dem neuen Aldi-Süd-Konzept (Obst/Gemüse und Frische am Eingang),
in jeder Filiale anders, bitte nach dem ersten Einkauf anpassen (Override-Datei, siehe load_overrides()).
"""
from __future__ import annotations

import json
from pathlib import Path

from . import categories as c

DEFAULT_LAYOUTS: dict[str, list[str]] = {
    "Edeka": [c.METZGER, c.OBST, c.EIER, c.GEWUERZE, c.NUESSE, c.OEL, c.FRUEHSTUECK, c.BACKEN, c.MUESLI, c.REIS, c.NUDELN, c.KONSERVEN,
              c.FRISCHE, c.ASIA, c.TOAST, c.TK, c.FISCH, c.MILCH, c.MILCHPROD, c.KAESE],
    "Aldi": [c.METZGER, c.OBST, c.FRISCHE, c.FISCH, c.MILCH, c.MILCHPROD, c.KAESE, c.EIER, c.REIS, c.NUDELN, c.KONSERVEN, c.ASIA, c.OEL,
             c.GEWUERZE, c.NUESSE, c.FRUEHSTUECK, c.BACKEN, c.MUESLI, c.TOAST, c.TK],
}
# REWE Online: Lieferung, kein Rundgang. Gleiche Gruppierung wie bei Edeka, aber Fleisch kommt auch von REWE (kein Metzger).
DEFAULT_LAYOUTS["REWE Online"] = list(DEFAULT_LAYOUTS["Edeka"])
RELABEL = {"rewe online": {c.METZGER: "Fleisch"}}
ALIASES = {"supermarkt": "Edeka"}  # im Speiseplan heißt der Laden "Supermarkt"


def load_overrides(path: Path | str | None) -> dict[str, list[str]]:
    if not path:
        return {}
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return {str(k): [str(x) for x in v] for k, v in data.items()}
    except (OSError, ValueError, AttributeError, TypeError):
        return {}


def layout_for(store: str, layouts: dict[str, list[str]] | None = None) -> list[str]:
    layouts = layouts if layouts is not None else DEFAULT_LAYOUTS
    name = ALIASES.get(store.lower(), store)
    for key, order in layouts.items():
        if key.lower() == name.lower():
            return order
    return []


def relabel(store: str, label: str) -> str:
    """Überschrift der Abteilung im jeweiligen Laden (z. B. "Beim Metzger" heißt online "Fleisch")."""
    return RELABEL.get(store.lower(), {}).get(label, label)
