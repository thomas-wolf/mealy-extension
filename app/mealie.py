"""Schlanker Mealie-Client (nur lesend)."""
from __future__ import annotations

import asyncio
import time
from datetime import date

import httpx

RECIPE_TTL = 300.0  # Sekunden, Rezepte ändern sich selten


class MealieError(Exception):
    pass


class Mealie:
    def __init__(self, base_url: str, token: str, timeout: float = 8.0):
        self.base = base_url.rstrip("/")
        self.headers = {"Authorization": f"Bearer {token}"} if token else {}
        self.timeout = timeout
        self._recipes: dict[str, tuple[float, dict]] = {}

    async def _get(self, path: str, **params):
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as c:
                r = await c.get(f"{self.base}{path}", params=params or None, headers=self.headers)
        except httpx.HTTPError as e:
            raise MealieError(f"Mealie nicht erreichbar ({e.__class__.__name__})") from e
        if r.status_code in (401, 403):
            raise MealieError("Mealie lehnt den API-Token ab (401/403). Token prüfen.")
        return r

    async def mealplan(self, start: date, end: date) -> list[dict]:
        r = await self._get("/api/households/mealplans", start_date=start.isoformat(), end_date=end.isoformat(), perPage=-1)
        if r.status_code != 200:
            raise MealieError(f"Mealie antwortete mit Status {r.status_code}")
        data = r.json()
        return data.get("items", []) if isinstance(data, dict) else data

    async def recipe(self, slug: str) -> dict:
        hit = self._recipes.get(slug)
        if hit and time.monotonic() - hit[0] < RECIPE_TTL:
            return hit[1]
        r = await self._get(f"/api/recipes/{slug}")
        if r.status_code != 200:
            raise MealieError(f"Rezept {slug}: Mealie antwortete mit Status {r.status_code}")
        data = r.json()
        self._recipes[slug] = (time.monotonic(), data)
        return data

    async def add_sources(self, entries: list[dict]) -> None:
        """Ergänzt den Original-Link (orgURL), falls die Mealplan-Antwort ihn nicht mitliefert.

        Nur für Rezepte ohne NDR-Tag und ohne orgURL-Feld; Rezepte sind 5 Minuten zwischengespeichert.
        Fehler beim Nachladen sind egal: Dann fehlt nur die NDR-Marke.
        """
        from .week import NDR_TAGS

        def todo(e: dict) -> bool:
            rec = e.get("recipe")
            if not isinstance(rec, dict) or not rec.get("slug") or "orgURL" in rec:
                return False
            tags = {str(t.get("name", "")).strip().lower() for t in (rec.get("tags") or []) if isinstance(t, dict)}
            return not (tags & NDR_TAGS)

        pending = [e for e in entries if todo(e)]
        slugs = list(dict.fromkeys(e["recipe"]["slug"] for e in pending))
        results = await asyncio.gather(*(self.recipe(sl) for sl in slugs), return_exceptions=True)
        urls = {sl: (r.get("orgURL") if isinstance(r, dict) else None) for sl, r in zip(slugs, results)}
        for e in pending:
            e["recipe"]["orgURL"] = urls.get(e["recipe"]["slug"])

    async def image(self, recipe_id: str) -> tuple[bytes, str] | None:
        try:
            r = await self._get(f"/api/media/recipes/{recipe_id}/images/min-original.webp")
        except MealieError:
            return None
        if r.status_code != 200:
            return None
        return r.content, r.headers.get("content-type", "image/webp")
