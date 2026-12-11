"""Zutaten aus Mealie-Rezepten (API-Form) in Planer-Bedarf umwandeln. Reine Funktionen, ohne Netzwerk."""
from __future__ import annotations

from datetime import date

from .planner import Need


def unit_text(unit: dict | None) -> str | None:
    if not unit:
        return None
    return (unit.get("abbreviation") or unit.get("name") or "").strip() or None


def scale_of(entry: dict) -> float:
    """Mengenfaktor des Wochenplan-Eintrags (Mealie: recipeScale); fehlt er oder ist er unbrauchbar, 1."""
    try:
        f = float(entry.get("recipeScale") or 1)
    except (TypeError, ValueError):
        return 1.0
    return f if f > 0 else 1.0


def needs_from_recipe(cook_date: date, recipe_name: str, detail: dict, scale: float = 1.0) -> list[Need]:
    """Bedarf aus den Zutaten; Mengen werden mit dem Faktor des Wochenplan-Eintrags multipliziert.

    Zutaten ohne verknüpfte Zutat (nur Freitext) lassen sich nicht umrechnen und bleiben, wie sie stehen."""
    out: list[Need] = []
    for ing in detail.get("recipeIngredient") or []:
        food = ing.get("food") or {}
        name = (food.get("name") or "").strip()
        unparsed = not name
        if unparsed:
            # Keine Zutat verknüpft ("1 Handvoll Kräuter"): Notiz oder Anzeigetext als Name
            name = (ing.get("note") or ing.get("display") or ing.get("originalText") or "").strip()
        if not name:
            continue
        label = (food.get("label") or {}).get("name") or None
        try:
            qty = float(ing.get("quantity") or 0) or None
            if qty and not unparsed:
                qty *= scale
        except (TypeError, ValueError):
            qty = None
        out.append(
            Need(
                food=name,
                quantity=qty,
                unit=unit_text(ing.get("unit")),
                label=label,
                on_hand=bool(food.get("onHand")),
                recipe=recipe_name,
                cook_date=cook_date,
                unparsed=unparsed,
            )
        )
    return out
