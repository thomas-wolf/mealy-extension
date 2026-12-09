"""Rezeptvorschläge aus den eigenen Mealie-Rezepten: je mehr Zutaten diese Woche im Angebot, desto weiter oben."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from . import matching, planner, shopping
from .offers import Offer


@dataclass
class Suggestion:
    name: str
    slug: str
    rating: float
    total: int  # Zutaten, die man kaufen müsste (ohne Vorhandenes)
    hits: list[tuple[str, Offer]] = field(default_factory=list)

    @property
    def share(self) -> float:
        return len(self.hits) / self.total if self.total else 0.0


def best_offer(food: str, offers: list[Offer]) -> Offer | None:
    found = [o for o in offers if matching.matches(food, o.title)]
    if not found:
        return None
    return min(found, key=lambda o: (o.price is None, o.price or 0))


def score_recipe(name: str, slug: str, rating, detail: dict, offers: list[Offer]) -> Suggestion | None:
    needs = [n for n in shopping.needs_from_recipe(date.today(), name, detail) if not (n.on_hand or planner.is_staple(n.food))]
    foods = list(dict.fromkeys(n.food for n in needs))
    if not foods:
        return None
    s = Suggestion(name, slug, float(rating or 0), len(foods))
    for f in foods:
        o = best_offer(f, offers)
        if o:
            s.hits.append((f, o))
    return s if s.hits else None


def rank(items: list[Suggestion], limit: int = 12) -> list[Suggestion]:
    return sorted(items, key=lambda s: (-len(s.hits), -s.share, -s.rating, s.name))[:limit]
