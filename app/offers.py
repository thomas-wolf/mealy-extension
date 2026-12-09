"""Wochenangebote (Edeka) holen, zwischenspeichern und tolerant einlesen.

Die Schnittstelle ist inoffiziell (kein Vertrag): Feldnamen können sich ändern. Darum liest der Parser
mehrere übliche Feldnamen und sucht die Liste selbst. Sieht die Antwort ganz anders aus, zeigt /angebote
einen Hinweis, und /angebote/roh liefert den Anfang der echten Antwort zur Fehlersuche.
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import asdict, dataclass
from pathlib import Path

import httpx

EDEKA_URL = "https://www.edeka.de/eh/service/eh/offers/"  # mit Schrägstrich: ohne leitet Edeka per 301 dorthin um
CACHE_HOURS = 12
RAW_HEAD = 4000

TITLE = ("titel", "title", "name", "headline", "produktname", "bezeichnung")
PRICE = ("preis", "price", "angebotspreis", "currentPrice")
WAS = ("uvp", "statt", "streichpreis", "originalPrice", "preisAlt", "wasPrice")
UNIT = ("basicPrice", "grundpreis", "unitPrice", "preisZusatz")
VALID_TO = ("gueltig_bis", "gueltigBis", "validTo", "valid_to", "gueltig_bis_long")
LIST_KEYS = ("docs", "offers", "items", "angebote", "data", "results")


class OffersError(Exception):
    pass


@dataclass
class Offer:
    title: str
    price: float | None = None
    was: float | None = None
    unit_price: str | None = None
    valid_to: str | None = None


def _first(d: dict, keys) -> object | None:
    for k in keys:
        if d.get(k) not in (None, ""):
            return d[k]
    return None


def _num(x) -> float | None:
    if isinstance(x, (int, float)) and not isinstance(x, bool):
        return float(x)
    if isinstance(x, str):
        m = re.search(r"\d+(?:[.,]\d+)?", x.replace(" ", ""))
        if m:
            return float(m.group(0).replace(",", "."))
    return None


def _find_list(payload):
    """Erste Liste von Objekten mit einem Titelfeld; bekannte Schlüssel zuerst."""
    def ok(v):
        return isinstance(v, list) and any(isinstance(i, dict) and _first(i, TITLE) for i in v)

    if ok(payload):
        return payload
    if isinstance(payload, dict):
        for k in LIST_KEYS:
            if ok(payload.get(k)):
                return payload[k]
        for v in payload.values():
            found = _find_list(v)
            if found:
                return found
    return None


def parse_offers(payload) -> list[Offer]:
    out = []
    for item in _find_list(payload) or []:
        if not isinstance(item, dict):
            continue
        title = _first(item, TITLE)
        if not isinstance(title, str) or not title.strip():
            continue
        unit = _first(item, UNIT)
        valid = _first(item, VALID_TO)
        out.append(Offer(
            title=title.strip(),
            price=_num(_first(item, PRICE)),
            was=_num(_first(item, WAS)),
            unit_price=str(unit).strip() if unit is not None else None,
            valid_to=str(valid)[:10] if valid is not None else None,
        ))
    return out


async def fetch_edeka(market_id: str, limit: int = 999) -> tuple[list[Offer], str]:
    """Angebote des Markts holen. Gibt (Angebote, Anfang der Rohantwort) zurück."""
    try:
        async with httpx.AsyncClient(timeout=20, follow_redirects=True) as c:
            r = await c.get(EDEKA_URL, params={"limit": limit, "marketId": market_id},
                            headers={"Accept": "application/json, */*;q=0.8", "Accept-Language": "de-DE,de;q=0.9", "User-Agent": "speiseplan/1.0 (privater Hausgebrauch)"})
    except httpx.HTTPError as e:
        raise OffersError(f"Edeka nicht erreichbar ({e.__class__.__name__})") from e
    if r.status_code != 200:
        raise OffersError(f"Edeka antwortete mit Status {r.status_code}")
    head = r.text[:RAW_HEAD]
    try:
        offers = parse_offers(r.json())
    except ValueError as e:
        raise OffersError("Edeka-Antwort ist kein JSON") from e
    if not offers:
        raise OffersError("Keine Angebote in der Antwort gefunden (Format geändert?). Siehe /angebote/roh")
    return offers, head


async def get_offers(market_id: str, cache_file: Path, fetch=fetch_edeka, force: bool = False, now=time.time) -> dict:
    """{"offers": [...], "fetched": epoch, "market": id, "raw": str}. Cache bis CACHE_HOURS alt."""
    try:
        cached = json.loads(cache_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cached = None
    fresh = cached and cached.get("market") == market_id and now() - cached.get("fetched", 0) < CACHE_HOURS * 3600
    if fresh and not force:
        return {**cached, "offers": [Offer(**o) for o in cached["offers"]]}
    try:
        offers, raw = await fetch(market_id)
    except OffersError:
        if cached and cached.get("market") == market_id:  # lieber alte Angebote als gar keine
            return {**cached, "offers": [Offer(**o) for o in cached["offers"]], "stale": True}
        raise
    data = {"market": market_id, "fetched": now(), "raw": raw, "offers": [asdict(o) for o in offers]}
    try:
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        cache_file.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass  # ohne Cache weiterarbeiten
    return {**data, "offers": offers}
