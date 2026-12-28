"""Aufbereitung der Wochenansicht: Mealie-Einträge -> Tage mit Gerichten (ohne Netzwerk, gut testbar)."""
from __future__ import annotations

import os
import re
from urllib.parse import urlparse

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


# Rezepte mit einem dieser Tags brauchen Vorbereitung am Vortag (Marinieren, Einweichen, Teig ...)
NDR_TAGS = frozenset(t.strip().lower() for t in os.getenv("NDR_TAGS", "NDR,NDR Ernährungsdocs,Ernährungsdocs").split(",") if t.strip())
QUICK_TAGS = frozenset(t.strip().lower() for t in os.getenv("SCHNELL_TAGS", "Quick,Schnell").split(",") if t.strip())
QUICK_MAX_MIN = int(os.getenv("SCHNELL_MINUTEN", "20") or 20)


def parse_minutes(text) -> int | None:
    """Gesamtzeit aus Mealie als Minuten. Versteht "20 Min.", "35 Minutes", "1 Hour 5 Minutes", "1 Std 30", "PT1H20M", "45".
    Leer oder nicht lesbar: None (dann gilt das Rezept nicht als schnell)."""
    t = str(text or "").strip().lower()
    if not t:
        return None
    m = re.fullmatch(r"p(?:t)?(?:(\d+)d)?(?:(\d+)h)?(?:(\d+)m)?(?:\d+s)?", t)  # ISO 8601
    if m and any(m.groups()):
        d, h, mi = (int(x or 0) for x in m.groups())
        return d * 1440 + h * 60 + mi
    if re.fullmatch(r"\d+", t):
        return int(t)
    total, found = 0, False
    for num, unit in re.findall(r"(\d+(?:[.,]\d+)?)\s*([a-zäöü.]*)", t):
        n = float(num.replace(",", "."))
        if unit.startswith(("h", "std", "stu")):
            total += n * 60
        elif unit.startswith(("d", "tag")):
            total += n * 1440
        elif unit == "" or unit.startswith("m"):
            total += n
        else:
            return None
        found = True
    return round(total) if found else None


NDR_HOST = "ndr.de"  # Rückfall: Original-Link des Rezepts zeigt auf ndr.de


def is_ndr_url(url) -> bool:
    host = (urlparse(str(url or "").strip()).hostname or "").lower()
    return host == NDR_HOST or host.endswith("." + NDR_HOST)


def labels(recipe: dict) -> set[str]:
    """Namen aller Tags und Kategorien eines Rezepts (klein geschrieben): Mealie trennt beides, die Marken gelten für beides."""
    out = set()
    for key in ("tags", "recipeCategory"):
        out |= {str(t.get("name", "")).strip().lower() for t in (recipe.get(key) or []) if isinstance(t, dict)}
    return out


def format_minutes(mins: int) -> str:
    """65 -> "1 Std. 5 Min.", 35 -> "35 Min.", 120 -> "2 Std."."""
    h, m = divmod(int(mins), 60)
    return " ".join(x for x in (f"{h} Std." if h else "", f"{m} Min." if m else "") if x)


def recipe_minutes(recipe: dict) -> int | None:
    """Dauer vom Start bis zum fertigen Gericht: Gesamtzeit, sonst Vorbereitung + Kochen + Ruhen (soweit eingetragen)."""
    total = parse_minutes(recipe.get("totalTime"))
    if total:
        return total
    parts = [parse_minutes(recipe.get(k)) for k in ("prepTime", "cookTime", "performTime")]
    summed = sum(p for p in parts if p)
    return summed or None


def time_text(recipe: dict) -> str:
    """Zeit für die Übersicht, einheitlich formatiert. Nicht lesbare Angaben (z. B. "über Nacht") bleiben als Text stehen."""
    mins = recipe_minutes(recipe)
    if mins:
        return format_minutes(mins)
    return str(recipe.get("totalTime") or "").strip() if parse_minutes(recipe.get("totalTime")) is None else ""


def _is_quick_time(recipe: dict) -> bool:
    mins = recipe_minutes(recipe)
    return mins is not None and 0 < mins <= QUICK_MAX_MIN


PREP_TAGS = frozenset(t.strip().lower() for t in os.getenv("VORTAG_TAGS", "Vorbereitung am Vortag,Vortag").split(",") if t.strip())


def portions_text(servings, scale) -> str:
    """"4 Portionen" (Rezeptportionen × Faktor), aber nur wenn der Faktor 1 verlässt, sonst leer."""
    try:
        n, f = float(servings or 0), float(scale or 1)
    except (TypeError, ValueError):
        return ""
    if n <= 0 or f <= 0 or abs(f - 1) < 0.01:
        return ""
    total = round(n * f * 2) / 2  # auf halbe Portionen
    num = str(int(total)) if total == int(total) else str(total).replace(".", ",")
    return f"{num} Portion" + ("" if total == 1 else "en")


@dataclass
class Meal:
    kind: str
    kind_label: str
    title: str
    note: str = ""
    time: str = ""
    recipe_id: str | None = None
    slug: str | None = None  # für den Link nach Mealie
    portions: str = ""  # z. B. "4 Portionen", nur wenn vom Rezept abweichend
    prep: bool = False  # Rezept trägt den Vortag-Tag
    ndr: bool = False  # Rezept trägt den NDR-Tag
    quick: bool = False  # Schnelle Küche: Tag Quick/Schnell oder Gesamtzeit <= QUICK_MAX_MIN
    wait: dict | None = None  # erkannte Wartezeit aus dem Rezepttext: what, label, minutes, overnight, text
    scale: float = 1.0  # Mengenfaktor des Wochenplan-Eintrags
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
    prep_next: list[str] = field(default_factory=list)  # Gerichte von morgen, die heute vorbereitet werden müssen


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
    time = time_text(recipe)
    rid = raw.get("recipeId") or recipe.get("id")
    portions = portions_text(recipe.get("recipeServings"), raw.get("recipeScale"))
    tags = labels(recipe)
    from .shopping import scale_of  # erst hier: shopping -> planner -> week würde sonst im Kreis importieren

    wait = recipe.get("_wait") if rid and isinstance(recipe.get("_wait"), dict) else None
    return d, Meal(
        kind=kind,
        kind_label=label,
        title=title or note,
        note=note if title else "",
        time=time,
        recipe_id=str(rid) if rid else None,
        slug=(recipe.get("slug") or None) if rid else None,
        portions=portions,
        prep=bool(tags & PREP_TAGS) or bool(wait and wait.get("overnight")),
        ndr=bool(tags & NDR_TAGS) or is_ndr_url(recipe.get("orgURL")),
        wait=wait,
        scale=scale_of(raw),
        quick=bool(rid) and (bool(tags & QUICK_TAGS) or _is_quick_time(recipe)),
        has_image=bool(rid and recipe.get("image")),
        demo_image=raw.get("_demo_image"),
        _order=order,
    )


def _prep_text(m: Meal) -> str:
    """"Linseneintopf" oder, wenn aus dem Rezepttext erkannt, "Linseneintopf (Bohnen einweichen)"."""
    return f"{m.title} ({m.wait['what']})" if m.wait and m.wait.get("overnight") and m.wait.get("what") != "Vorbereiten" else m.title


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
        # Hinweis für heute: Was morgen gekocht wird, braucht Vorbereitung (nur heute und später)
        prep_next = [] if d < today else list(dict.fromkeys(_prep_text(m) for m in by_day.get(d + timedelta(days=1), []) if m.prep))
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
                prep_next=prep_next,
            )
        )
    return days


def range_label(days: list[Day]) -> str:
    a, b = days[0], days[-1]
    if a.month == b.month:
        return f"{a.day}.–{b.day}. {b.month}"
    return f"{a.day}. {a.month} – {b.day}. {b.month}"
