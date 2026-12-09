"""Speiseplan-Dienst: Wochenübersicht (Kiosk + Druck) auf Basis des Mealie-Wochenplans."""
from __future__ import annotations

import asyncio
import json
import os
from datetime import date, timedelta
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from . import demo
from .mealie import Mealie, MealieError
from . import planner as pl
from . import schedule
from . import categories, have, keep_export, matching, offers as offers_mod, suggest, shelf_life, shopping, stores
from .week import build_days, monday_of, range_label

BASE = Path(__file__).parent
MEALIE_URL = os.getenv("MEALIE_URL", "http://mealie:9000")
MEALIE_TOKEN = os.getenv("MEALIE_TOKEN", "")
FORCE_DEMO = os.getenv("DEMO", "") == "1"
MEALIE_RECIPE_PATH = os.getenv("MEALIE_RECIPE_PATH", "/g/home/r/{slug}")  # Pfad eines Rezepts in der Mealie-Oberfläche
MEALIE_PUBLIC_URL = os.getenv("MEALIE_PUBLIC_URL", "").rstrip("/")  # z. B. https://raspi:9925, für Links zu Rezepten
EDEKA_MARKET_ID = os.getenv("EDEKA_MARKET_ID", "")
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
        shopping = shopping_for(first, days)
        try:
            entries = await mealie.mealplan(first, first + timedelta(days=days - 1))
        except MealieError as e:
            entries, error = [], str(e)
    skip = set() if use_demo else schedule.skipped_days(schedule.load(SHOPPING_FILE))
    day_list = build_days(first, days, entries, shopping, today, skip)
    nav = lambda d, n=days: f"/woche?start={d.isoformat()}&days={n}" + ("&demo=1" if use_demo else "")  # noqa: E731
    ctx = {
        "days": day_list,
        "label": range_label(day_list),
        "kiosk": bool(kiosk),
        "theme": theme if theme in ("light", "dark", "auto") else "auto",
        "error": error,
        "demo": use_demo,
        "bilder": bool(bilder),
        "recipe_base": "" if (kiosk or use_demo or not MEALIE_PUBLIC_URL) else MEALIE_PUBLIC_URL + MEALIE_RECIPE_PATH,
        "prev_url": nav(first - timedelta(days=days)),
        "next_url": nav(first + timedelta(days=days)),
        "today_url": nav(default_start if not kiosk else today),
        "toggle_days_url": nav(first, 14 if days == 7 else 7),
        "toggle_days_label": "14 Tage" if days == 7 else "7 Tage",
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
        needs += shopping.needs_from_recipe(d, name, detail)

    trips = [pl.Trip(date.fromisoformat(k), v) for k, v in shop.items() if _valid_date(k) and first <= date.fromisoformat(k) <= end]
    for n in needs:
        n.label = n.label or categories.category_for(n.food, cats)
    plan = pl.plan_shopping(needs, trips, max(today, first), shelf)
    sections = []
    for tl in plan.trips:
        order = stores.layout_for(tl.trip.store, layouts) if tl.trip else []
        lines = pl.order_lines(tl.lines, order)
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
           "no_trips": not trips, "keep_enabled": keep_export.configured()}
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


async def _offers_or_error(use_demo: bool, force: bool = False):
    """(Angebote, Hinweistext, Daten) – ohne Markt-ID oder bei Fehler leere Liste plus Hinweis."""
    if use_demo:
        return demo.demo_offers(), None, {}
    if not EDEKA_MARKET_ID:
        return [], "EDEKA_MARKET_ID ist nicht gesetzt (in ~/config/.env eintragen).", {}
    try:
        data = await offers_mod.get_offers(EDEKA_MARKET_ID, DATA_DIR / "angebote.json", fetch=offers_mod.fetch_edeka, force=force)
    except offers_mod.OffersError as e:
        return [], str(e), {}
    note = "Angebote evtl. veraltet (Abruf fehlgeschlagen)." if data.get("stale") else None
    return data["offers"], note, data


@app.get("/angebote", response_class=HTMLResponse)
async def angebote(request: Request, refresh: int = 0, days: int = 14):
    use_demo = FORCE_DEMO or request.query_params.get("demo") == "1"
    offers, notice, data = await _offers_or_error(use_demo, force=bool(refresh))
    first = date.today()
    sections, _, error, _ = await compute_lists(first, max(1, min(days, 28)), use_demo)
    planned = []  # Zutaten auf dem Einkaufszettel, die im Angebot sind
    for sec in sections:
        for _, lines in sec["groups"]:
            for line in lines:
                o = suggest.best_offer(line.food, offers)
                if o and not line.have:
                    planned.append({"line": line, "offer": o, "trip": sec["trip"]})
    matched = {p["offer"].title for p in planned}
    from .week import WEEKDAYS, MONTHS
    ctx = {"planned": planned, "offers": sorted(offers, key=lambda o: (o.title not in matched, o.title.lower())), "matched": matched,
           "notice": notice or error, "demo": use_demo, "days": days, "fetched": data.get("fetched"),
           "weekdays": WEEKDAYS, "months": MONTHS, "market": EDEKA_MARKET_ID}
    return templates.TemplateResponse(request, "angebote.html", ctx)


@app.get("/angebote/roh", response_class=Response)
async def angebote_roh():
    """Anfang der echten Edeka-Antwort zur Fehlersuche (wenn die Seite keine Angebote findet)."""
    if not EDEKA_MARKET_ID:
        raise HTTPException(503, "EDEKA_MARKET_ID ist nicht gesetzt")
    try:
        _, raw = await offers_mod.fetch_edeka(EDEKA_MARKET_ID, limit=5)
    except offers_mod.OffersError as e:
        # Format unbekannt: trotzdem den Rohtext zeigen, falls zwischengespeichert
        try:
            raw = json.loads((DATA_DIR / "angebote.json").read_text(encoding="utf-8")).get("raw", "")
        except (OSError, ValueError):
            raise HTTPException(502, str(e))
    return Response(raw, media_type="text/plain; charset=utf-8")


@app.get("/vorschlaege", response_class=HTMLResponse)
async def vorschlaege(request: Request, days: int = 14):
    """Eigene Mealie-Rezepte, sortiert nach Zutaten im Angebot (ohne schon geplante)."""
    use_demo = FORCE_DEMO or request.query_params.get("demo") == "1"
    offers, notice, _ = await _offers_or_error(use_demo)
    items: list[suggest.Suggestion] = []
    error = None
    if offers:
        today = date.today()
        try:
            if use_demo:
                names = [n for n in demo._ING]
                summaries = [{"name": n, "slug": n, "rating": None} for n in names]
                planned = set()
            else:
                summaries = await mealie.recipes()
                planned = {(e.get("recipe") or {}).get("slug") for e in await mealie.mealplan(today, today + timedelta(days=days - 1))}
            sem = asyncio.Semaphore(5)

            async def one(sm):
                if sm.get("slug") in planned:
                    return None
                async with sem:
                    detail = demo.demo_detail(sm["name"]) if use_demo else await mealie.recipe(sm["slug"])
                return suggest.score_recipe(sm["name"], sm["slug"], sm.get("rating"), detail, offers)

            results = await asyncio.gather(*(one(s) for s in summaries), return_exceptions=True)
            for r in results:
                if isinstance(r, MealieError):
                    error = error or str(r)
                elif isinstance(r, Exception):
                    raise r
                elif r:
                    items.append(r)
        except MealieError as e:
            error = str(e)
    ctx = {"items": suggest.rank(items), "notice": notice or error, "demo": use_demo, "mealie_url": MEALIE_PUBLIC_URL, "recipe_path": MEALIE_RECIPE_PATH}
    return templates.TemplateResponse(request, "vorschlaege.html", ctx)
