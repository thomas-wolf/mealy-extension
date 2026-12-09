"""Aufbereitung der Wochenansicht: Mealie-Einträge -> Tage mit Gerichten (ohne Netzwerk, gut testbar)."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta

WEEKDAYS = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]
WEEKDAYS_SHORT = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
MONTHS = ["Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"]

# Reihenfolge und deutsche Namen der Mealie-Eintragstypen
ENTRY_TYPES = {
    "breakfast": ("Frühstück", 0),
    "lunch": ("Mittag", 1),
    "dinner": ("Abendessen", 2),
    "side": ("Beilage", 3),
    "dessert": ("Nachtisch", 4),
    "snack": ("Snack", 5),
    "drink": ("Getränk", 6),
}


@dataclass
class Meal:
    kind: str
    kind_label: str
    title: str
    note: str = ""
    time: str = ""
    recipe_id: str | None = None
    slug: str | None = None  # für den Link nach Mealie
    has_image: bool = False
    demo_image: int | None = None
    _order: int = 0


@dataclass
class Day:
    date: date
    weekday: str
    weekday_short: str
    day: int
    month: str
    is_today: bool
    is_past: bool
    meals: list[Meal] = field(default_factory=list)
    shop: str | None = None
    skip: bool = False  # Mahlzeiten dieses Tages nicht in die Einkaufsliste


def monday_of(d: date) -> date:
    return d - timedelta(days=d.weekday())


def parse_entry(raw: dict) -> tuple[date, Meal] | None:
    """Ein Eintrag der Mealie-Mealplan-API. Defensiv: fehlende Felder führen nicht zum Absturz."""
    try:
        d = date.fromisoformat(str(raw["date"])[:10])
    except (KeyError, ValueError):
        return None
    kind = str(raw.get("entryType") or "dinner").lower()
    label, order = ENTRY_TYPES.get(kind, (kind.capitalize(), 9))
    recipe = raw.get("recipe") or {}
    title = (recipe.get("name") or raw.get("title") or "").strip()
    note = (raw.get("text") or "").strip()
    if not title and not note:
        return None
    time = str(recipe.get("totalTime") or "").strip()
    rid = raw.get("recipeId") or recipe.get("id")
    return d, Meal(
        kind=kind,
        kind_label=label,
        title=title or note,
        note=note if title else "",
        time=time,
        recipe_id=str(rid) if rid else None,
        slug=(recipe.get("slug") or None) if rid else None,
        has_image=bool(rid and recipe.get("image")),
        demo_image=raw.get("_demo_image"),
        _order=order,
    )


def build_days(start: date, count: int, entries: list[dict], shopping: dict[str, str], today: date, skip: set[str] | frozenset[str] = frozenset()) -> list[Day]:
    by_day: dict[date, list[Meal]] = {}
    for raw in entries:
        parsed = parse_entry(raw)
        if parsed:
            by_day.setdefault(parsed[0], []).append(parsed[1])
    days = []
    for i in range(count):
        d = start + timedelta(days=i)
        meals = sorted(by_day.get(d, []), key=lambda m: m._order)
        days.append(
            Day(
                date=d,
                weekday=WEEKDAYS[d.weekday()],
                weekday_short=WEEKDAYS_SHORT[d.weekday()],
                day=d.day,
                month=MONTHS[d.month - 1],
                is_today=d == today,
                is_past=d < today,
                meals=meals,
                shop=shopping.get(d.isoformat()),
                skip=d.isoformat() in skip,
            )
        )
    return days


def range_label(days: list[Day]) -> str:
    a, b = days[0], days[-1]
    if a.month == b.month:
        return f"{a.day}.–{b.day}. {b.month}"
    return f"{a.day}. {a.month} – {b.day}. {b.month}"
