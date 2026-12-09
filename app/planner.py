"""Einkaufsplanung: Zutaten der geplanten Gerichte den Einkaufstagen zuordnen (reine Logik, ohne Netzwerk).

Regeln
- Zutaten, die "immer vorhanden" sind (Mealie: onHand) oder zu STAPLES gehören (Salz, Pfeffer, Wasser), kommen nicht auf die Liste.
- Jede Zutat wird dem letzten Einkaufstag zugeordnet, der am oder vor dem Kochtag liegt (frisch ist besser).
- Ist die Haltbarkeit kürzer als der Abstand zwischen Einkauf und Kochen, bleibt die Zutat trotzdem auf der Liste,
  bekommt aber eine Warnung. Gibt es gar keinen Einkaufstag davor, steht sie unter "Ohne Einkaufstag".
- Gleiche Zutaten mit gleicher Einheit werden pro Einkauf addiert.
- Gerichte vor "heute" werden ignoriert.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date

from .categories import category_for
from .shelf_life import shelf_life_days
from .week import WEEKDAYS

NO_LABEL = "Sonstiges"
# Immer vorhanden, auch ohne Häkchen "verfügbar" in Mealie (nur ganze Wörter, in Kleinbuchstaben).
STAPLES = {"salz", "pfeffer", "wasser"}


@dataclass
class Need:
    food: str
    quantity: float | None
    unit: str | None
    label: str | None
    on_hand: bool
    recipe: str
    cook_date: date
    unparsed: bool = False  # keine Zutat in Mealie verknüpft, Name stammt aus dem Freitext


@dataclass
class Trip:
    day: date
    store: str


@dataclass
class Line:
    food: str
    quantity: float | None
    unit: str | None
    label: str
    recipes: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    unparsed: bool = False
    have: bool = False  # "Hab ich schon": in der Einkaufsansicht abgehakt

    def text(self) -> str:
        q = fmt_qty(self.quantity)
        return " ".join(p for p in (q, self.unit, self.food) if p)


@dataclass
class TripList:
    trip: Trip | None  # None = "Ohne Einkaufstag"
    lines: list[Line] = field(default_factory=list)


@dataclass
class Plan:
    trips: list[TripList]
    skipped_on_hand: list[str]
    warnings: list[str]


def fmt_qty(q: float | None) -> str:
    if not q:
        return ""
    return str(int(q)) if float(q).is_integer() else f"{q:.2f}".rstrip("0").rstrip(".").replace(".", ",")


def is_staple(name: str) -> bool:
    words = name.lower().replace(",", " ").replace("(", " ").replace(")", " ").split()
    return bool(words) and all(w in STAPLES or w in {"und", "oder", "frisch", "gemahlen", "schwarz", "aus", "der", "mühle"} for w in words) and any(w in STAPLES for w in words)


def _day(d: date) -> str:
    return f"{WEEKDAYS[d.weekday()]}, {d.day}.{d.month}."


def plan_shopping(needs: list[Need], trips: list[Trip], today: date, shelf_table: dict[str, int] | None = None) -> Plan:
    usable = sorted((t for t in trips if t.day >= today), key=lambda t: t.day)
    buckets: dict[date | None, dict[tuple, Line]] = defaultdict(dict)
    skipped: list[str] = []
    warnings: list[str] = []

    for n in sorted(needs, key=lambda n: n.cook_date):
        if n.cook_date < today:
            continue  # liegt in der Vergangenheit, dafür wird nicht mehr eingekauft
        if n.on_hand or is_staple(n.food):
            if n.food not in skipped:
                skipped.append(n.food)
            continue
        before = [t for t in usable if t.day <= n.cook_date]
        trip = before[-1] if before else None
        key_day = trip.day if trip else None
        line = buckets[key_day].setdefault(
            (n.food.lower(), (n.unit or "").lower()),
            Line(food=n.food, quantity=None, unit=n.unit, label=n.label or category_for(n.food), unparsed=n.unparsed),
        )
        if n.quantity:
            line.quantity = (line.quantity or 0) + n.quantity
        if n.recipe not in line.recipes:
            line.recipes.append(n.recipe)

        if trip is None:
            msg = f"{n.food} ({n.recipe}, {_day(n.cook_date)}): kein Einkaufstag davor."
            line.warnings.append(msg)
            warnings.append(msg)
            continue
        days = shelf_life_days(n.food, shelf_table)
        gap = (n.cook_date - trip.day).days
        if days is not None and gap > days:
            msg = (f"{n.food} hält etwa {days} Tage, wird aber {gap} Tage nach dem Einkauf ({_day(trip.day)}) "
                   f"gebraucht ({n.recipe}, {_day(n.cook_date)}).")
            line.warnings.append(msg)
            warnings.append(msg)

    result = [TripList(trip=t, lines=list(buckets[t.day].values())) for t in usable if t.day in buckets]
    if None in buckets:
        result.append(TripList(trip=None, lines=list(buckets[None].values())))
    return Plan(trips=result, skipped_on_hand=skipped, warnings=warnings)


def order_lines(lines: list[Line], layout: list[str]) -> list[Line]:
    """Sortiert Zeilen nach der Reihenfolge der Kategorien im Laden; Unbekanntes ans Ende, dann alphabetisch."""
    rank = {name.lower(): i for i, name in enumerate(layout)}
    return sorted(lines, key=lambda l: (rank.get(l.label.lower(), len(rank)), l.label.lower(), l.food.lower()))
