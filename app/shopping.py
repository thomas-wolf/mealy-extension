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


_FRAC = {0.25: "¼", 0.5: "½", 0.75: "¾"}


def fmt_qty(q: float) -> str:
    """1.5 -> "1½", 0.5 -> "½", 2.0 -> "2", 0.3333 -> "0,33"."""
    q = round(q, 2)
    whole, frac = int(q), round(q - int(q), 2)
    if frac == 0:
        return str(whole)
    if frac in _FRAC:
        return f"{whole}{_FRAC[frac]}" if whole else _FRAC[frac]
    return f"{q:g}".replace(".", ",")


def ingredient_groups(detail: dict, scale: float = 1.0) -> list[dict]:
    """Zutaten fürs Anzeigefenster: [{"title": str|None, "items": [str, ...]}], Mengen mit dem Faktor des Wochenplans.

    Abschnitts-Überschriften ("Für die Soße") stehen in Mealie als title an der ersten Zutat der Gruppe."""
    groups: list[dict] = []
    for ing in detail.get("recipeIngredient") or []:
        title = (ing.get("title") or "").strip() or None
        if title or not groups:
            groups.append({"title": title, "items": []})
        food = ing.get("food") or {}
        name = (food.get("name") or "").strip()
        note = (ing.get("note") or "").strip()
        if name:
            parts = []
            try:
                q = float(ing.get("quantity") or 0)
            except (TypeError, ValueError):
                q = 0.0
            if q:
                parts.append(fmt_qty(q * scale))
            if unit_text(ing.get("unit")):
                parts.append(unit_text(ing.get("unit")))
            parts.append(name)
            text = " ".join(parts) + (f", {note}" if note else "")
        else:
            text = (ing.get("display") or ing.get("originalText") or note or "").strip()
        if text:
            groups[-1]["items"].append(text)
    return [g for g in groups if g["items"]]
