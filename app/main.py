"""Speiseplan-Dienst: Wochenübersicht (Kiosk + Druck) auf Basis des Mealie-Wochenplans."""
from __future__ import annotations

import json
import os
from datetime import date, timedelta
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from . import demo
from .mealie import Mealie, MealieError
from .week import build_days, monday_of, range_label

BASE = Path(__file__).parent
MEALIE_URL = os.getenv("MEALIE_URL", "http://mealie:9000")
MEALIE_TOKEN = os.getenv("MEALIE_TOKEN", "")
FORCE_DEMO = os.getenv("DEMO", "") == "1"
SHOPPING_FILE = Path(os.getenv("SHOPPING_FILE", "/data/shopping.json"))

app = FastAPI(title="Speiseplan")
app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")
templates = Jinja2Templates(directory=BASE / "templates")
mealie = Mealie(MEALIE_URL, MEALIE_TOKEN)
_image_cache: dict[str, tuple[bytes, str]] = {}


def load_shopping() -> dict[str, str]:
    """Einkaufstage: {"2026-12-10": "Aldi"}. Fehlende oder kaputte Datei = keine Einkaufstage."""
    try:
        data = json.loads(SHOPPING_FILE.read_text(encoding="utf-8"))
        return {str(k): str(v) for k, v in data.items()}
    except (OSError, ValueError, AttributeError):
        return {}


def parse_date(value: str | None, fallback: date) -> date:
    try:
        return date.fromisoformat(value) if value else fallback
    except ValueError:
        return fallback


@app.get("/healthz")
async def healthz():
    return {"ok": True}


@app.get("/")
async def index():
    return RedirectResponse("/woche")


@app.get("/woche", response_class=HTMLResponse)
async def woche(request: Request, start: str | None = None, days: int = 7, kiosk: int = 0, theme: str = "auto", demo_mode: int = 0, bilder: int = 1):
    today = date.today()
    days = 14 if days >= 14 else 7
    # Kiosk: rollierend ab heute. Sonst: Kalenderwoche (Mo-So), damit der Ausdruck an den Kühlschrank passt.
    default_start = today if kiosk else monday_of(today)
    first = parse_date(start, default_start)
    use_demo = FORCE_DEMO or bool(demo_mode) or request.query_params.get("demo") == "1"
    error = None
    if use_demo:
        entries, shopping = demo.demo_entries(first, days), demo.demo_shopping(first)
    else:
        shopping = load_shopping()
        try:
            entries = await mealie.mealplan(first, first + timedelta(days=days - 1))
        except MealieError as e:
            entries, error = [], str(e)
    day_list = build_days(first, days, entries, shopping, today)
    nav = lambda d, n=days: f"/woche?start={d.isoformat()}&days={n}" + ("&demo=1" if use_demo else "")  # noqa: E731
    ctx = {
        "days": day_list,
        "label": range_label(day_list),
        "kiosk": bool(kiosk),
        "theme": theme if theme in ("light", "dark", "auto") else "auto",
        "error": error,
        "demo": use_demo,
        "bilder": bool(bilder),
        "prev_url": nav(first - timedelta(days=days)),
        "next_url": nav(first + timedelta(days=days)),
        "today_url": nav(default_start if not kiosk else today),
        "toggle_days_url": nav(first, 14 if days == 7 else 7),
        "toggle_days_label": "14 Tage" if days == 7 else "7 Tage",
        "weeks_rows": 2 if days == 14 else 1,
    }
    return templates.TemplateResponse(request, "week.html", ctx)


@app.get("/img/{recipe_id}")
async def img(recipe_id: str):
    if recipe_id.startswith("demo-"):
        try:
            n = int(recipe_id.split("-", 1)[1])
        except ValueError:
            return Response(status_code=404)
        return Response(demo.demo_svg(n), media_type="image/svg+xml", headers={"Cache-Control": "public, max-age=86400"})
    if recipe_id not in _image_cache:
        got = await mealie.image(recipe_id)
        if not got:
            return Response(status_code=404)
        _image_cache[recipe_id] = got
    body, ctype = _image_cache[recipe_id]
    return Response(body, media_type=ctype, headers={"Cache-Control": "public, max-age=86400"})
