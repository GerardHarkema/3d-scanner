#!/usr/bin/env python3
"""Controleert of elke taal in web/talen alle teksten van de app vertaalt.

Zoekt de Nederlandse teksten op in web/*.js, web/index.html en de Python-bestanden waarvan de app
berichten toont. Meldt wat er ontbreekt, wat niet meer gebruikt wordt en waar de waarden tussen
accolades niet kloppen.
"""
import ast
import json
import re
from pathlib import Path

CODE = Path(__file__).resolve().parent
WEB = CODE / "web"
# functies waarvan de teksten in de app terechtkomen
PYTHON = {"app.py": None, "mat.py": None, "reconstrueer.py": None, "reconstrueer_vrij.py": None,
          "meerbeeld.py": None, "ruimte_model.py": None, "ruimte_volgen.py": None, "volgen.py": None,
          "tafel.py": None, "ruimte_plattegrond.py": None, "ruimte_freecad.py": None,
          "scannen.py": ("advies", "advies_plato"), "scannen_vrij.py": ("advies", "begin"),
          "ruimte_scannen.py": ("advies",), "hoog.py": None, "oakd.py": None}
MELDERS = {"print", "SystemExit", "Weiger", "ValueError", "t", "dieptekaarten", "voeg_samen", "lees", "RuntimeError", "OSError"}
# app.py: alleen voor wie de app vanuit een terminal start
TERMINAL = {"open_venster", "meld_tabblad", "maak_snelkoppeling", "main"}
WAARDE = "\x01"
# geen tekst voor in de app, of (de laatste) in twee vormen vertaald
NIET = ("attachment;", "Te veel vellen", WAARDE + "_plattegrond.pdf, .png en .FCStd")


def stukken(k):
    """De tekst van een uitdrukking, met WAARDE op de plek van ingevulde waarden, of None."""
    if isinstance(k, ast.Constant) and isinstance(k.value, str):
        return k.value
    if isinstance(k, ast.JoinedStr):
        return "".join(d.value if isinstance(d, ast.Constant) else WAARDE for d in k.values)
    return None


def python_teksten():
    for bestand, alleen in PYTHON.items():
        boom = ast.parse((CODE / bestand).read_text(encoding="utf-8"))
        for f in ast.walk(boom):
            if not isinstance(f, ast.FunctionDef) or (alleen and f.name not in alleen) or f.name in TERMINAL:
                continue
            for k in ast.walk(f):
                kandidaten = []
                if isinstance(k, ast.Call) and getattr(k.func, "id", "") in MELDERS:
                    kandidaten = k.args
                elif isinstance(k, ast.Return) and (alleen or f.name in ("leg_uit", "advies")):
                    kandidaten = [k.value.elts[0]] if isinstance(k.value, ast.Tuple) else [k.value]
                elif isinstance(k, ast.keyword) and k.arg == "melding" or isinstance(k, ast.Tuple) and len(k.elts) == 2:
                    kandidaten = [k.value] if isinstance(k, ast.keyword) else k.elts[1:]
                for s in filter(None, map(stukken, kandidaten)):
                    s = s.strip("\r\n").removeprefix("LET OP: ").replace(", dan spatie", ", en start dan de opname")
                    if re.search(r"[A-Za-z]{3}.* .*[a-z]{2}|^Goed", s) and not s.endswith(f"{WAARDE}/{WAARDE}") and not s.startswith(NIET):
                        yield bestand, s


def patroon(sleutel):
    return re.compile("(.+?)".join(re.escape(d) for d in re.split(r"\{\w+\}", sleutel)), re.S)


def main():
    js = "".join((WEB / b).read_text(encoding="utf-8") for b in ("app.js", "viewer.js"))
    vast = set(re.findall(r"\bt\('([^']*)'", js))
    tabel = "".join(re.findall(r"const (?:SOORT|STAPPEN|MATTEN) = \{.*?\};|\[\['schuin'.*?\]\]", js, re.S))
    vast |= {s for s in re.findall(r"'([^']*)'", tabel) if re.match(r"[A-Z]", s)}
    html = (WEB / "index.html").read_text(encoding="utf-8")
    vast |= set(re.findall(r"data-t>([^<]+)<", html))
    berichten = set(python_teksten())
    assert len(vast) > 100 and len(berichten) > 60, "Teksten niet gevonden: is de code verbouwd?"
    fouten = 0
    for pad in sorted((WEB / "talen").glob("*.json")):
        d = json.loads(pad.read_text(encoding="utf-8"))
        assert d["naam"] and d["opmaak"], f"{pad.name}: naam of opmaak ontbreekt"
        teksten = d["teksten"]
        if pad.stem == "nl":
            continue
        mis = [f"ontbreekt: {s}" for s in sorted(vast - teksten.keys())]
        for bestand, s in sorted(berichten):
            if not any(patroon(k).fullmatch(s) for k in teksten if re.sub(r"\{\w+\}", "", k).strip()):
                mis.append(f"ontbreekt ({bestand}): {s.replace(WAARDE, '{…}')}")
        for k, v in teksten.items():
            if sorted(re.findall(r"\{\w+\}", k)) != sorted(re.findall(r"\{\w+\}", v)) or not v.strip():
                mis.append(f"waarden kloppen niet: {k}")
        print(f"{pad.name} ({d['naam']}): {len(teksten)} teksten, {len(mis)} problemen")
        print("".join(f"  {m}\n" for m in mis), end="")
        fouten += len(mis)
    assert not fouten, "Niet alle talen zijn compleet"
    print("GESLAAGD")


if __name__ == "__main__":
    main()
