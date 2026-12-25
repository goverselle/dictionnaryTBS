#!/usr/bin/env python3
"""
Lecture des quasi-blocs externes (notation de Carel, Parler, pp. 41-46).

La parenthèse marque le segment qui varie ; le mot décrit est le segment
fixe, hors parenthèse :

- ``x (y)`` : le mot est à gauche ; le quasi-bloc regroupe les converses
  ``x DC y`` et ``x PT NEG y``.
- ``(x) y`` : le mot est à droite ; le quasi-bloc regroupe les transposés
  ``x DC y`` et ``NEG x PT y``.

Dans les deux formes, ``x`` est l'antécédent et ``y`` le conséquent de
l'aspect normatif ``x DC y``.

Les parenthèses de ``PERF (...)`` ne comptent pas : la parenthèse du
quasi-bloc est un groupe de premier niveau qui n'est pas précédé de PERF.
"""

import re
from typing import List, Optional, Tuple

LEFT = "x(y)"    # mot à gauche, parenthèse à droite
RIGHT = "(x)y"   # mot à droite, parenthèse à gauche


def _top_groups(s: str) -> List[Tuple[int, int]]:
    """Positions (ouvrante, fermante) des groupes parenthésés de premier
    niveau qui ne sont pas précédés de PERF."""
    groups, depth, start = [], 0, None
    for i, ch in enumerate(s):
        if ch == "(":
            if depth == 0:
                start = i
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth < 0:
                return []
            if depth == 0:
                if not re.search(r"PERF\s*$", s[:start]):
                    groups.append((start, i))
    return groups if depth == 0 else []


def split_quasibloc(qb: str) -> Optional[Tuple[str, str, str]]:
    """``x (y)`` → ``(x, y, LEFT)`` ; ``(x) y`` → ``(x, y, RIGHT)``.
    Retourne ``None`` si la chaîne n'a pas l'une des deux formes."""
    if not qb:
        return None
    s = re.sub(r"\s+", " ", qb).strip()
    groups = _top_groups(s)
    if not groups:
        return None
    a, b = groups[-1]
    if b == len(s) - 1 and s[:a].strip():
        return s[:a].strip(), s[a + 1:b].strip(), LEFT
    a, b = groups[0]
    if a == 0 and s[b + 1:].strip():
        return s[1:b].strip(), s[b + 1:].strip(), RIGHT
    return None


def join_quasibloc(x: str, y: str, form: str) -> str:
    return f"{x} ({y})" if form == LEFT else f"({x}) {y}"
