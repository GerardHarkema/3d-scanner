"""Vertaling van teksten die Python zelf op papier zet, met dezelfde bestanden als de app.

De app geeft de gekozen taal door in de omgevingsvariabele SCANNER_TAAL. Zonder die variabele
is alles Nederlands. De Nederlandse tekst is de sleutel in web/talen/<code>.json.
"""
import json
import os
from functools import lru_cache
from pathlib import Path

MAP = Path(__file__).resolve().parent / "web" / "talen"


def talen():
    """Alle beschikbare talen: {code: naam}."""
    return {p.stem: json.loads(p.read_text(encoding="utf-8"))["naam"] for p in sorted(MAP.glob("*.json"))}


@lru_cache
def _teksten(code):
    try:
        return json.loads((MAP / f"{code}.json").read_text(encoding="utf-8"))["teksten"]
    except (OSError, ValueError, KeyError):
        return {}


def t(tekst, **waarden):
    return _teksten(os.environ.get("SCANNER_TAAL", "nl")).get(tekst, tekst).format(**waarden)
