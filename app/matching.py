"""Zutat <-> Angebotstitel: einfaches Zuordnen über Wortstämme (reine Funktionen, ohne Netzwerk).

Grundidee: Wir nehmen das letzte Wort der Zutat (im Deutschen das Grundwort: "rote Beete" -> "beete"),
bilden einen groben Stamm und suchen ihn in den Wörtern des Angebotstitels. Zusammensetzungen wie
"Speisemöhren" (Zutat: "Möhren") zählen, "Milchschnitte" für "Milch" nicht.
"""
from __future__ import annotations

import re

_UMLAUT = str.maketrans({"ä": "a", "ö": "o", "ü": "u", "ß": "s"})
_ENDINGS = ("en", "n", "e", "s")
MIN_STEM = 4
MIN_TAIL_WORD = 5  # kürzere Wörter ("Reis") nicht in Zusammensetzungen suchen ("Milchreis")


def norm(text: str) -> str:
    return re.sub(r"[^a-z ]+", " ", text.lower().translate(_UMLAUT))


def head_word(food: str) -> str | None:
    """Grundwort der Zutat: Text vor Komma/Klammer, letztes Wort mit mindestens vier Buchstaben."""
    first = re.split(r"[,(]", food, maxsplit=1)[0]
    words = norm(first).split()
    return words[-1] if words and len(words[-1]) >= MIN_STEM else None


def stem(word: str) -> str:
    for end in _ENDINGS:
        if word.endswith(end) and len(word) - len(end) >= MIN_STEM + 1:
            return word[: -len(end)]
    return word


def matches(food: str, offer_title: str) -> bool:
    head = head_word(food)
    if not head:
        return False
    st = stem(head)
    for token in norm(offer_title).split():
        start = token.find(st)
        while start != -1:
            remainder = len(token) - (start + len(st))
            if start == 0 and remainder <= 4:
                return True
            if start >= 3 and remainder <= 3 and len(head) >= MIN_TAIL_WORD:
                return True
            start = token.find(st, start + 1)
    return False
