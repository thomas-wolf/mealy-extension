"""Speiseplan-Dienst: Wochenübersicht (Kiosk + Druck) auf Basis des Mealie-Wochenplans."""
from __future__ import annotations

import asyncio
import json
import os
import re
from datetime import date, timedelta
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Request
from pydantic import BaseModel
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from . import demo
from .mealie import Mealie, MealieError
from . import planner as pl
from . import schedule
from . import categories, have, keep_export, shelf_life, shopping, stores
from .week import build_days, monday_of, range_label

BASE = Path(__file__).parent
MEALIE_URL = os.getenv("MEALIE_URL", "http://mealie:9000")
MEALIE_TOKEN = os.getenv("MEALIE_TOKEN", "")
FORCE_DEMO = os.getenv("DEMO", "") == "1"
MEALIE_RECIPE_PATH = os.getenv("MEALIE_RECIPE_PATH", "/g/home/r/{slug}")  # Pfad eines Rezepts in der Mealie-Oberfläche
REWE_SEARCH_URL = os.getenv("REWE_SUCHE_URL", "https://www.rewe.de/suche/produkte?search={q}")  # Suche im REWE-Onlineshop, {q} = Suchbegriff
MEALIE_PUBLIC_URL = os.getenv("MEALIE_PUBLIC_URL", "").rstrip("/")  # fester Mealie-Link, z. B. https://raspi:9925; sonst gilt MEALIE_PUBLIC_PORT
MEALIE_PUBLIC_PORT = os.getenv("MEALIE_PUBLIC_PORT", "")  # z. B. 9925: Link nimmt den Hostnamen, unter dem die Seite geöffnet wurde (raspi, raspi.local, ...)
SHOPPING_FILE = Path(os.getenv("SHOPPING_FILE", "/data/shopping.json"))
DATA_DIR = Path(os.getenv("DATA_DIR", "/data"))  # optionale Überschreibungen: haltbarkeit.json, abteilungen.json, laeden.json

app = FastAPI(title="Speiseplan")
app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")
templates = Jinja2Templates(directory=BASE / "templates")
mealie = Mealie(MEALIE_URL, MEALIE_TOKEN)
_image_cache: dict[str, tuple[bytes, str]] = {}


def shopping_for(first: date, days: int) -> dict[str, str]:
    """Einkaufstage im Zeitraum: feste Wochentage plus Ausnahmen aus der Datei."""
    return schedule.resolve(schedule.load(SHOPPING_FILE), first, days)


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


MODES = {"7": ("7 Tage", 7), "woche": ("Woche", 7), "14": ("14 Tage", 14)}


@app.get("/woche", response_class=HTMLResponse)
async def woche(request: Request, start: str | None = None, modus: str | None = None, days: int = 7, kiosk: int = 0, theme: str = "auto", demo_mode: int = 0, bilder: int = 1):
    """Ansichten: "7" = nächste sieben Tage ab heute (Standard), "woche" = Kalenderwoche Mo-So (zum Ausdrucken
    für den Kühlschrank), "14" = nächste zwei Wochen. `days=14` (alter Parameter) bedeutet modus=14."""
    today = date.today()
    if modus not in MODES:
        modus = "14" if days >= 14 else "7"
    days = MODES[modus][1]
    default_start = monday_of(today) if modus == "woche" else today
    first = parse_date(start, default_start)
    use_demo = FORCE_DEMO or bool(demo_mode) or request.query_params.get("demo") == "1"
    error = None
    if use_demo:
        entries, shopping = demo.demo_entries(first, days + 1), demo.demo_shopping(first)
    else:
        shopping = shopping_for(first, days)
        try:
            # einen Tag mehr holen: Der Hinweis "für morgen vorbereiten" am letzten Tag braucht den Folgetag
            entries = await mealie.mealplan(first, first + timedelta(days=days))
            await mealie.enrich(entries)
        except MealieError as e:
            entries, error = [], str(e)
    skip = set() if use_demo else schedule.skipped_days(schedule.load(SHOPPING_FILE))
    day_list = build_days(first, days, entries, shopping, today, skip)
    demo_q = "&demo=1" if use_demo else ""

    def nav(d, m=modus):
        return f"/woche?modus={m}" + (f"&start={d.isoformat()}" if d else "") + demo_q

    ctx = {
        "days": day_list,
        "label": range_label(day_list),
        "kiosk": bool(kiosk),
        "theme": theme if theme in ("light", "dark", "auto") else "auto",
        "error": error,
        "demo": use_demo,
        "bilder": bool(bilder),
        "recipe_base": "" if (kiosk or use_demo or not mealie_base(request)) else mealie_base(request) + MEALIE_RECIPE_PATH,
        "prev_url": nav(first - timedelta(days=days)),
        "next_url": nav(first + timedelta(days=days)),
        "today_url": nav(None),
        "modes": [(label, nav(None, key), key == modus) for key, (label, _) in MODES.items()],
        "weeks_rows": 2 if days == 14 else 1,
        "stores": schedule.STORES,
        "wd_names": schedule.WD,
        "wd_defaults": schedule.load(SHOPPING_FILE)["wochentage"],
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


def _portions_label(servings, scale: float) -> str:
    try:
        total = round(float(servings or 0) * scale * 2) / 2
    except (TypeError, ValueError):
        return ""
    return f"{shopping.fmt_qty(total)} Portion" + ("" if total == 1 else "en") if total > 0 else ""


@app.get("/api/zutaten")
async def api_zutaten(slug: str = "", scale: float = 1.0, is_demo: int = Query(0, alias="demo"), name: str = ""):
    """Zutaten und erkannte Wartezeiten eines Rezepts für das Fenster in der Wochenansicht."""
    from .waiting import find_waits, steps_of

    scale = min(max(scale, 0.1), 50.0)
    if is_demo:
        detail, title = demo.demo_detail(name), name
        if not detail.get("recipeIngredient"):
            raise HTTPException(404, "Rezept unbekannt")
    else:
        if not re.fullmatch(r"[\w\-]+", slug):
            raise HTTPException(400, "Ungültiger Rezeptname")
        try:
            detail = await mealie.recipe(slug)
        except MealieError as e:
            raise HTTPException(502, str(e))
        title = detail.get("name") or slug
    return {
        "title": title,
        "portions": _portions_label(detail.get("recipeServings"), scale),
        "groups": shopping.ingredient_groups(detail, scale),
        "waits": [{"what": w.what, "label": w.label, "text": w.text} for w in find_waits(steps_of(detail))[:3]],
    }


def mealie_base(request: Request) -> str:
    """Basis-Adresse von Mealie für Rezeptlinks. Fest per MEALIE_PUBLIC_URL, sonst gleicher Hostname wie die aufgerufene Seite
    (so löst auch ein Android-Gerät auf, das nur raspi.local kennt) mit Port MEALIE_PUBLIC_PORT über HTTPS."""
    if MEALIE_PUBLIC_URL:
        return MEALIE_PUBLIC_URL
    host = request.url.hostname or ""
    if not MEALIE_PUBLIC_PORT or not host:
        return ""
    return f"https://[{host}]:{MEALIE_PUBLIC_PORT}" if ":" in host else f"https://{host}:{MEALIE_PUBLIC_PORT}"


def rewe_url(food: str) -> str:
    from urllib.parse import quote
    return REWE_SEARCH_URL.replace("{q}", quote(food))


def _tables():
    """Standardwerte plus eigene Überschreibungen aus /data (fehlende Dateien = Standard)."""
    shelf = {**shelf_life.DEFAULT_DAYS, **shelf_life.load_overrides(DATA_DIR / "haltbarkeit.json")}
    cats = {**categories.DEFAULT_CATEGORIES, **categories.load_overrides(DATA_DIR / "abteilungen.json")}
    layouts = {**stores.DEFAULT_LAYOUTS, **stores.load_overrides(DATA_DIR / "laeden.json")}
    return shelf, cats, layouts


async def compute_lists(first: date, days: int, use_demo: bool):
    """Plan für den Zeitraum: (Abschnitte je Einkaufstag, Plan, Fehlertext, Einkaufstage)."""
    today = date.today()
    end = first + timedelta(days=days - 1)
    error = None
    shelf, cats, layouts = _tables()
    entries: list[dict] = []
    if use_demo:
        entries, shop = demo.demo_entries(first, days), demo.demo_shopping(first)
    else:
        shop = shopping_for(first, days)
        try:
            entries = await mealie.mealplan(first, end)
        except MealieError as e:
            error = str(e)

    skip = set() if use_demo else schedule.skipped_days(schedule.load(SHOPPING_FILE))
    needs: list[pl.Need] = []
    for e in entries:
        if str(e.get("date", ""))[:10] in skip:
            continue  # Tag ist von der Einkaufsplanung ausgenommen
        recipe = e.get("recipe") or {}
        name = recipe.get("name")
        if not name:
            continue
        try:
            d = date.fromisoformat(str(e["date"])[:10])
            detail = demo.demo_detail(name) if use_demo else await mealie.recipe(recipe.get("slug") or e.get("recipeId"))
        except MealieError as err:
            error = error or str(err)
            continue
        except (KeyError, ValueError):
            continue
        needs += shopping.needs_from_recipe(d, name, detail, shopping.scale_of(e))

    trips = [pl.Trip(date.fromisoformat(k), v) for k, v in shop.items() if _valid_date(k) and first <= date.fromisoformat(k) <= end]
    for n in needs:
        n.label = n.label or categories.category_for(n.food, cats)
    plan = pl.plan_shopping(needs, trips, max(today, first), shelf)
    sections = []
    for tl in plan.trips:
        order = stores.layout_for(tl.trip.store, layouts) if tl.trip else []
        lines = pl.order_lines(tl.lines, order)
        if tl.trip:
            for line in lines:
                line.label = stores.relabel(tl.trip.store, line.label)
        groups: list[tuple[str, list[pl.Line]]] = []
        for line in lines:
            if groups and groups[-1][0] == line.label:
                groups[-1][1].append(line)
            else:
                groups.append((line.label, [line]))
        sections.append({"trip": tl.trip, "groups": groups, "count": len(lines)})
    got = {} if use_demo else have.load(DATA_DIR / "vorhanden.json")
    for sec in sections:
        if sec["trip"]:
            foods = got.get(sec["trip"].day.isoformat(), set())
            for _, lines in sec["groups"]:
                for line in lines:
                    line.have = have.key(line.food) in foods
    return sections, plan, error, trips


@app.get("/einkauf", response_class=HTMLResponse)
async def einkauf(request: Request, start: str | None = None, days: int = 14):
    first = parse_date(start, date.today())
    days = max(1, min(days, 28))
    use_demo = FORCE_DEMO or request.query_params.get("demo") == "1"
    sections, plan, error, trips = await compute_lists(first, days, use_demo)
    from .week import WEEKDAYS, MONTHS
    ctx = {"sections": sections, "warnings": plan.warnings, "skipped": plan.skipped_on_hand, "error": error, "demo": use_demo,
           "weekdays": WEEKDAYS, "months": MONTHS, "start": first, "days": days,
           "no_trips": not trips, "keep_enabled": keep_export.configured(), "rewe_url": rewe_url}
    return templates.TemplateResponse(request, "einkauf.html", ctx)


async def _section_for(day: str, start: str | None, days: int, use_demo: bool) -> dict:
    if not _valid_date(day):
        raise HTTPException(422, "Ungültiges Datum")
    d = date.fromisoformat(day)
    first = parse_date(start, min(date.today(), d))
    sections, _, error, _ = await compute_lists(first, max(1, min(days, 28)), use_demo)
    for s in sections:
        if s["trip"] and s["trip"].day == d:
            return s
    if error:
        raise HTTPException(502, error)
    raise HTTPException(404, "Kein Einkaufstag an diesem Datum")


@app.get("/einkauf/text", response_class=Response)
async def einkauf_text(request: Request, date: str, start: str | None = None, days: int = 14):
    """Einkaufsliste eines Einkaufstags als Text (zum Kopieren/Teilen), in Laden-Reihenfolge."""
    use_demo = FORCE_DEMO or request.query_params.get("demo") == "1"
    s = await _section_for(date, start, days, use_demo)
    return Response(keep_export.as_text(s), media_type="text/plain; charset=utf-8")


class KeepIn(BaseModel):
    date: str
    start: str | None = None
    days: int = 14


@app.post("/api/keep")
async def export_keep(body: KeepIn):
    """Liste eines Einkaufstags als Checkliste nach Google Keep schreiben."""
    if not keep_export.configured():
        raise HTTPException(503, "Keep ist nicht eingerichtet (KEEP_USER / KEEP_MASTER_TOKEN)")
    s = await _section_for(body.date, body.start, body.days, FORCE_DEMO)
    try:
        result = await run_in_threadpool(keep_export.export, s)
    except keep_export.KeepError as e:
        raise HTTPException(502, str(e))
    return result


def _valid_date(s: str) -> bool:
    try:
        date.fromisoformat(s)
        return True
    except ValueError:
        return False


class DayIn(BaseModel):
    date: str
    store: str = ""


class WeekdaysIn(BaseModel):
    wochentage: dict[str, str]


def _check_store(store: str) -> None:
    if store and store not in schedule.STORES:
        raise HTTPException(422, f"Unbekannter Laden: {store}")


@app.post("/api/einkauf")
async def set_einkauf(body: DayIn):
    """Einkauf an einem Datum setzen ("" = kein Einkauf an diesem Tag)."""
    if not _valid_date(body.date):
        raise HTTPException(422, "Ungültiges Datum")
    _check_store(body.store)
    data = schedule.load(SHOPPING_FILE)
    schedule.set_day(data, date.fromisoformat(body.date), body.store or None)
    schedule.save(SHOPPING_FILE, data)
    return {"ok": True}


@app.post("/api/wochentage")
async def set_wochentage(body: WeekdaysIn):
    """Feste Einkaufstage pro Wochentag, z. B. {"Do": "Aldi", "Sa": "Supermarkt"}."""
    for k, v in body.wochentage.items():
        if k not in schedule.WD:
            raise HTTPException(422, f"Unbekannter Wochentag: {k}")
        _check_store(v)
    data = schedule.load(SHOPPING_FILE)
    schedule.set_weekdays(data, body.wochentage)
    schedule.save(SHOPPING_FILE, data)
    return {"ok": True}


class SkipIn(BaseModel):
    date: str
    skip: bool


@app.post("/api/ohne-einkauf")
async def set_ohne_einkauf(body: SkipIn):
    """Tag aus der Einkaufsliste nehmen (z. B. Gäste, Restaurant, Reste) oder wieder aufnehmen."""
    if not _valid_date(body.date):
        raise HTTPException(422, "Ungültiges Datum")
    data = schedule.load(SHOPPING_FILE)
    schedule.set_skip(data, date.fromisoformat(body.date), body.skip)
    schedule.save(SHOPPING_FILE, data)
    return {"ok": True}


class HaveIn(BaseModel):
    date: str
    food: str
    have: bool


@app.post("/api/vorhanden")
async def set_vorhanden(body: HaveIn):
    """Position an einem Einkaufstag als "Hab ich schon" abhaken oder wieder öffnen."""
    if not _valid_date(body.date) or not body.food.strip():
        raise HTTPException(422, "Ungültige Angaben")
    path = DATA_DIR / "vorhanden.json"
    data = have.load(path)
    have.set_have(data, body.date, body.food, body.have)
    schedule.save(path, have.to_json(data, date.today()))
    return {"ok": True}
