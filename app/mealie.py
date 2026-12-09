"""Schlanker Mealie-Client (nur lesend)."""
from __future__ import annotations

from datetime import date

import httpx


class MealieError(Exception):
    pass


class Mealie:
    def __init__(self, base_url: str, token: str, timeout: float = 8.0):
        self.base = base_url.rstrip("/")
        self.headers = {"Authorization": f"Bearer {token}"} if token else {}
        self.timeout = timeout

    async def mealplan(self, start: date, end: date) -> list[dict]:
        params = {"start_date": start.isoformat(), "end_date": end.isoformat(), "perPage": -1}
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as c:
                r = await c.get(f"{self.base}/api/households/mealplans", params=params, headers=self.headers)
        except httpx.HTTPError as e:
            raise MealieError(f"Mealie nicht erreichbar ({e.__class__.__name__})") from e
        if r.status_code in (401, 403):
            raise MealieError("Mealie lehnt den API-Token ab (401/403). Token prüfen.")
        if r.status_code != 200:
            raise MealieError(f"Mealie antwortete mit Status {r.status_code}")
        data = r.json()
        return data.get("items", []) if isinstance(data, dict) else data

    async def image(self, recipe_id: str) -> tuple[bytes, str] | None:
        url = f"{self.base}/api/media/recipes/{recipe_id}/images/min-original.webp"
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as c:
                r = await c.get(url, headers=self.headers)
        except httpx.HTTPError:
            return None
        if r.status_code != 200:
            return None
        return r.content, r.headers.get("content-type", "image/webp")
