"""Einkaufstage: feste Wochentage als Standard plus Ausnahmen für einzelne Daten.

Datei (JSON), alles optional:
  {"wochentage": {"Do": "Aldi", "Sa": "Supermarkt"},   # jede Woche
   "tage": {"2026-12-24": "Supermarkt", "2026-12-17": ""}}  # Ausnahme; "" = an diesem Tag kein Einkauf
  Dazu "ohne_einkauf": ["2026-12-12"]  # Mahlzeiten dieses Tages kommen nicht auf die Einkaufsliste
Ältere Form {"2026-12-10": "Aldi"} (nur Daten) wird weiter gelesen.
"""
from __future__ import annotations

import json
import os
import tempfile
from datetime import date, timedelta
from pathlib import Path

WD = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
STORES = ["Aldi", "Supermarkt", "REWE Online"]  # REWE Online nur auf ausdrückliche Wahl, nie als Vorgabe


def _is_date(s: str) -> bool:
    try:
        date.fromisoformat(s)
        return True
    except ValueError:
        return False


def load(path: Path | str) -> dict:
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError
    except (OSError, ValueError):
        return {"wochentage": {}, "tage": {}, "ohne_einkauf": []}
    wochentage = {k: str(v) for k, v in (raw.get("wochentage") or {}).items() if k in WD and v}
    tage = {k: str(v or "") for k, v in (raw.get("tage") or {}).items() if _is_date(k)}
    for k, v in raw.items():  # alte Form: Datum -> Laden
        if _is_date(k) and isinstance(v, str):
            tage.setdefault(k, v)
    ohne = sorted({k for k in (raw.get("ohne_einkauf") or []) if isinstance(k, str) and _is_date(k)})
    return {"wochentage": wochentage, "tage": tage, "ohne_einkauf": ohne}


def save(path: Path | str, data: dict) -> None:
    """Atomar schreiben, damit ein Absturz mitten im Schreiben die Datei nicht kaputt macht."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=p.parent, prefix=".shopping-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2, sort_keys=True)
        os.replace(tmp, p)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def store_on(data: dict, d: date) -> str | None:
    iso = d.isoformat()
    if iso in data["tage"]:
        return data["tage"][iso] or None
    return data["wochentage"].get(WD[d.weekday()]) or None


def resolve(data: dict, start: date, days: int) -> dict[str, str]:
    out = {}
    for i in range(days):
        d = start + timedelta(days=i)
        s = store_on(data, d)
        if s:
            out[d.isoformat()] = s
    return out


def set_day(data: dict, d: date, store: str | None) -> None:
    """Einkauf für ein Datum setzen. Entspricht das dem Wochentag-Standard, entfällt die Ausnahme."""
    default = data["wochentage"].get(WD[d.weekday()]) or None
    iso = d.isoformat()
    if (store or None) == default:
        data["tage"].pop(iso, None)
    else:
        data["tage"][iso] = store or ""


def set_weekdays(data: dict, mapping: dict[str, str]) -> None:
    data["wochentage"] = {k: v for k, v in mapping.items() if k in WD and v}


def skipped_days(data: dict) -> set[str]:
    return set(data.get("ohne_einkauf", []))


def set_skip(data: dict, d: date, skip: bool) -> None:
    """Tag aus der Einkaufsplanung nehmen (skip=True) oder wieder aufnehmen."""
    days = skipped_days(data)
    (days.add if skip else days.discard)(d.isoformat())
    data["ohne_einkauf"] = sorted(days)
