"""Wartezeiten im Rezepttext erkennen: Teig geht, Fleisch mariniert, Bohnen weichen über Nacht ein.

Reine Textauswertung ohne Netzwerk. Ein Satz zählt nur, wenn er eine Warte-Tätigkeit nennt UND entweder "über Nacht"
(o. ä.) oder eine Dauer ab 30 Minuten enthält. Kurze Ruhezeiten ("5 Minuten ruhen lassen") bleiben außen vor.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass

MIN_WAIT = 30  # Minuten; darunter ist es keine Wartezeit, die man einplanen muss
OVERNIGHT_MIN = 480  # ab 8 Stunden Dauer gilt es wie "über Nacht"

# (Muster, Name der Tätigkeit)
ACTIONS = [
    (r"gehen lassen|aufgehen|aufgegangen|gehen zu lassen", "Teig gehen lassen"),
    (r"marinier|einlegen|eingelegt|einlegt", "Marinieren"),
    (r"einweichen|einweichung|quellen", "Einweichen"),
    (r"ziehen lassen|durchgezogen", "Durchziehen lassen"),
    (r"ruhen|rasten", "Ruhen lassen"),
    (r"kühl stellen|kaltstellen|kalt stellen|kühlstellen|im kühlschrank|durchkühlen|fest werden|anziehen lassen", "Kühl stellen"),
    (r"auftauen|antauen", "Auftauen"),
]
# "vom Vortag" (Reste) ist keine Vorbereitung, daher nicht dabei
OVERNIGHT = re.compile(r"über nacht|über die nacht|am vortag|am abend (?:zuvor|vorher|davor)|einen tag (?:zuvor|vorher|davor)|am tag zuvor", re.I)

_NUM_WORDS = {"ein": "1", "eine": "1", "einer": "1", "zwei": "2", "drei": "3", "vier": "4", "fünf": "5", "sechs": "6",
              "sieben": "7", "acht": "8", "neun": "9", "zehn": "10", "zwölf": "12"}
_WORD_RE = re.compile(r"\b(" + "|".join(_NUM_WORDS) + r")\b(?=\s*(?:-|–|bis|stunden?|std|minuten?|min|tage?n?)\b)", re.I)
_DURATION = re.compile(
    r"(\d+(?:[.,]\d+)?)(?:\s*(?:-|–|bis)\s*(\d+(?:[.,]\d+)?))?\s*(stunden?|std\.?|h|minuten?|min\.?|tage?n?)(?![a-zäöü])", re.I
)


@dataclass
class Wait:
    what: str  # "Teig gehen lassen"
    label: str  # "über Nacht" oder "2–3 Std."
    minutes: int  # Obergrenze der Dauer; bei "über Nacht" 720
    overnight: bool
    text: str  # der Satz aus dem Rezept


def _num(s: str) -> float:
    return float(s.replace(",", "."))


def _fmt(n: float) -> str:
    return f"{n:g}".replace(".", ",")


def _duration(sentence: str) -> tuple[int, str] | None:
    """Längste Dauer im Satz: (Minuten der Obergrenze, Anzeige wie "2–3 Std.")."""
    s = _WORD_RE.sub(lambda m: _NUM_WORDS[m.group(1).lower()], sentence)
    s = re.sub(r"(?:eine\s+)?halbe[nr]?\s+stunde", "0,5 Stunden", s, flags=re.I)
    s = re.sub(r"(?:eine\s+)?viertel\s+stunde", "15 Minuten", s, flags=re.I)
    best: tuple[int, str] | None = None
    for m in _DURATION.finditer(s):
        lo, hi, unit = _num(m.group(1)), (_num(m.group(2)) if m.group(2) else None), m.group(3).lower()
        top = hi if hi is not None else lo
        if unit.startswith(("stunde", "std", "h")):
            factor, short = 60, "Std."
        elif unit.startswith("min"):
            factor, short = 1, "Min."
        else:
            factor, short = 1440, "Tag" if top == 1 else "Tage"
        mins = round(top * factor)
        label = f"{_fmt(lo)}–{_fmt(hi)} {short}" if hi is not None else f"{_fmt(lo)} {short}"
        if best is None or mins > best[0]:
            best = (mins, label)
    return best


def _sentences(text: str) -> list[str]:
    # Nach Satzende oder Zeilenumbruch trennen; "ca." und Dezimalkommas bleiben heil
    parts = re.split(r"(?<=[.!?])(?<!ca\.)(?<!z\.B\.)\s+|\n+", text)
    return [p.strip() for p in parts if p and p.strip()]


def find_waits(steps: list[str]) -> list[Wait]:
    """Alle Wartezeiten der Rezeptschritte, die längste zuerst."""
    found: list[Wait] = []
    for step in steps:
        for sent in _sentences(step or ""):
            low = sent.lower()
            what = next((name for pat, name in ACTIONS if re.search(pat, low)), None)
            dur = _duration(sent)
            over = bool(OVERNIGHT.search(sent))
            if over:
                found.append(Wait(what or "Vorbereiten", "über Nacht", 720, True, sent))
            elif what and dur and dur[0] >= MIN_WAIT:
                found.append(Wait(what, dur[1], dur[0], dur[0] >= OVERNIGHT_MIN, sent))
    found.sort(key=lambda w: w.minutes, reverse=True)
    return found


def steps_of(detail: dict) -> list[str]:
    """Texte der Zubereitungsschritte eines Mealie-Rezepts (Titel, Kurztext und Text)."""
    out = []
    for st in detail.get("recipeInstructions") or []:
        if isinstance(st, dict):
            out.append(" ".join(str(st.get(k) or "") for k in ("title", "summary", "text")).strip())
    return out


def best_wait(detail: dict) -> dict | None:
    waits = find_waits(steps_of(detail))
    return asdict(waits[0]) if waits else None
