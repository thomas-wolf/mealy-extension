"""Einkaufsliste nach Google Keep schreiben (inoffiziell über gkeepapi).

Keep hat keine offizielle API zum Ändern von Notizen. gkeepapi nutzt die App-Schnittstelle und
kann bei Google-Änderungen ausfallen. Darum gibt es immer den Text-Weg (/einkauf/text) als Rückfall.

Einrichtung (nur auf dem Pi, nie ins Repo): KEEP_USER=<Google-Adresse>, KEEP_MASTER_TOKEN=<Master-Token>.
"""
from __future__ import annotations

import os

TITLE_PREFIX = "Einkauf "


class KeepError(Exception):
    pass


def configured() -> bool:
    return bool(os.getenv("KEEP_USER") and os.getenv("KEEP_MASTER_TOKEN"))


def note_title(section: dict) -> str:
    from .week import WEEKDAYS
    t = section["trip"]
    return f"{TITLE_PREFIX}{WEEKDAYS[t.day.weekday()]} {t.day.day}.{t.day.month}. {t.store}"


def items(section: dict) -> list[str]:
    """Positionen in Laden-Reihenfolge (Abteilungen stehen schon sortiert in den Gruppen)."""
    return [line.text() for _, lines in section["groups"] for line in lines if not line.have]


def as_text(section: dict) -> str:
    """Zum Kopieren: Titel, dann je Abteilung eine Überschrift und die Positionen."""
    out = [note_title(section)]
    for label, lines in section["groups"]:
        lines = [l for l in lines if not l.have]  # "Hab ich schon" steht nicht auf dem Zettel
        if not lines:
            continue
        out.append("")
        out.append(label)
        out += [f"- {l.text()}" for l in lines]
    return "\n".join(out) + "\n"


def sync_note(keep, title: str, wanted: list[str]) -> dict:
    """Checkliste mit diesem Titel anlegen oder angleichen.

    Schon abgehakte Positionen bleiben abgehakt, wenn sie weiter gebraucht werden. Was nicht mehr
    gebraucht wird, verschwindet, Neues kommt dazu. Die Reihenfolge ist die Laden-Reihenfolge.
    """
    note = next((n for n in keep.find(query=title, archived=False, trashed=False) if n.title == title), None)
    created = note is None
    checked: set[str] = set()
    if created:
        note = keep.createList(title, [])
    else:
        checked = {i.text for i in note.items if i.checked}
        for i in list(note.items):
            i.delete()
    # Keep zeigt absteigend nach "sort" an: die erste Position bekommt den höchsten Wert.
    for idx, text in enumerate(wanted):
        note.add(text, checked=text in checked, sort=(len(wanted) - idx) * 1_000_000)
    keep.sync()
    return {"title": title, "count": len(wanted), "created": created}


def export(section: dict) -> dict:
    """Blockierend (Netzwerk): im Threadpool aufrufen."""
    try:
        import gkeepapi
    except ImportError as e:
        raise KeepError("gkeepapi ist nicht installiert") from e
    keep = gkeepapi.Keep()
    try:
        keep.authenticate(os.environ["KEEP_USER"], os.environ["KEEP_MASTER_TOKEN"], sync=True)
        return sync_note(keep, note_title(section), items(section))
    except Exception as e:  # gkeepapi wirft je nach Fehler sehr verschiedene Typen
        raise KeepError(f"Keep-Export fehlgeschlagen: {e}") from e
