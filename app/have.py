"""\"Hab ich schon\": abgehakte Positionen je Einkaufstag, auf dem Pi gespeichert (gilt für alle Geräte).

Datei (JSON): {"2026-12-10": ["möhren", "milch"]}. Alte Tage werden beim Schreiben entfernt.
"""
from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

KEEP_DAYS = 7


def key(food: str) -> str:
    return food.strip().lower()


def load(path: Path | str) -> dict[str, set[str]]:
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError
    except (OSError, ValueError):
        return {}
    return {d: {key(f) for f in foods if isinstance(f, str)} for d, foods in raw.items() if isinstance(foods, list)}


def to_json(data: dict[str, set[str]], today: date) -> dict[str, list[str]]:
    limit = (today - timedelta(days=KEEP_DAYS)).isoformat()
    return {d: sorted(f) for d, f in sorted(data.items()) if f and d >= limit}


def set_have(data: dict[str, set[str]], day: str, food: str, have: bool) -> None:
    foods = data.setdefault(day, set())
    (foods.add if have else foods.discard)(key(food))
