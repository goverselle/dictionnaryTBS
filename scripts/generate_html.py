#!/usr/bin/env python3
"""
Génère un fichier HTML formaté à partir du dictionnaire TBS.

Usage:
    python scripts/generate_html.py

Produit : output/dictionnaire_tbs.html
"""

import json
import re
from html import escape as html_escape
from pathlib import Path
from datetime import datetime

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from qb_parse import split_quasibloc, RIGHT  # noqa: E402


MOIS_FR = ['janvier', 'février', 'mars', 'avril', 'mai', 'juin',
           'juillet', 'août', 'septembre', 'octobre', 'novembre', 'décembre']

def format_date_fr(date_str):
    """Convertit '2026-05-03' en '3 mai 2026' (avec l'heure courante), ou
    '2026-05-03T20:13' en '3 mai 2026 à 20h13'. L'heure, quand elle est notée,
    départage les mots modifiés le même jour (« dernières modifications »)."""
    if not date_str:
        return ""
    try:
        from datetime import datetime
        if "T" in date_str:
            d = datetime.strptime(date_str, "%Y-%m-%dT%H:%M")
            return f"{d.day} {MOIS_FR[d.month-1]} {d.year} à {d.hour}h{d.minute:02d}"
        d = datetime.strptime(date_str, "%Y-%m-%d")
        now = datetime.now()
        return f"{d.day} {MOIS_FR[d.month-1]} {d.year} à {now.hour}h{now.minute:02d}"
    except:
        return date_str


def colorize_formula(text):
    """Colore X/Z en rouge, Y/W en vert, DC/PT/NEG en gras."""
    def _repl(m):
        v = m.group(0)
        if v in ('X', 'Z'):
            return f'<span class="var-xz">{v}</span>'
        if v in ('Y', 'W'):
            return f'<span class="var-yw">{v}</span>'
        if v in ('DC', 'PT', 'NEG'):
            return f'<span class="conn">{v}</span>'
        return v
    return re.sub(r'\b(DC|PT|NEG|[XYZW])\b', _repl, text)


# Cellules : l'argument (ou les arguments) que le mot vise dans l'aspect
CELL_LABELS = {
    "adjectif": "Domaine d'application",
    "verbe": "Sujet",
    "nom": "Désigné",
}


def _affiche(h):
    return h.replace(" (NOM)", "").lower()


def _cellules_nom(h):
    """La cellule du nom (aspect de catégorie nom), ex. « X », « BLOC »."""
    for a in _ENTRIES_BY_HW.get(h, {}).get("signification", {}).get("interne", []):
        if a.get("categorie") == "nom":
            return ", ".join(a.get("cellules") or []) or None
    return None


def _aspect_nu(a):
    t = a.replace("*", "").replace("PERF(", "PERF (")
    return " ".join(t.split())


def _meme_aspect(entries):
    """Entrées qui ont exactement le même aspect (cellules non comptées) et ne sont pas liées par nom_de.
    { HEADWORD: [(autre, cellule de l'autre), ...] }"""
    par_aspect = {}
    for e in entries:
        for a in e["signification"]["interne"]:
            if a.get("aspect"):
                par_aspect.setdefault(_aspect_nu(a["aspect"]), []).append((e["headword"], ", ".join(a.get("cellules") or []) or None))
    lies = {frozenset((e["headword"], e["nom_de"])) for e in entries if e.get("nom_de")}
    out = {}
    for groupe in par_aspect.values():
        for h, _ in groupe:
            for h2, c2 in groupe:
                if h2 != h and frozenset((h, h2)) not in lies and (h2, c2) not in out.get(h, []):
                    out.setdefault(h, []).append((h2, c2))
    return out


def _cell_designe(cat, hw, letter, info):
    """Ce que la cellule désigne, en quelques mots : « ce qui est dangereux »."""
    info = info or {}
    if info.get("designe"):
        return info["designe"]
    mot = hw.lower()
    if letter == "BLOC":
        return "toute la situation"
    if cat == "adjectif":
        return f"ce qui est {mot}"
    if cat == "nom":
        return f"ce que nomme « {mot} »"
    if cat == "verbe":
        return f"celui qui fait l'action de « {mot} »"
    return f"l'argument visé par « {mot} »"


def _cell_attrs(cat, hw, letter, info):
    info = info or {}
    vals = {
        "data-cell": letter,
        "data-hw": hw.lower(),
        "data-cat": cat,
        "data-designe": _cell_designe(cat, hw, letter, info),
        "data-ex": info.get("exemple", ""),
        "data-val": info.get("remplie_par", ""),
        "data-expl": info.get("explication", ""),
    }
    return " ".join(f'{k}="{html_escape(v, quote=True)}"' for k, v in vals.items())


def render_cells(text, item, hw):
    """Formule avec ses cellules encadrées. Sans cellules déclarées, les
    lettres marquées *X* sont encadrées sans catégorie."""
    cells = [c for c in (item.get("cellules") or []) if c != "BLOC"]
    cat = item.get("categorie", "")
    if not cells:
        cells = sorted(set(re.findall(r"\*([XYZW])\*", text)))
    text = text.replace("*", "")
    if not cells:
        return colorize_formula(text)
    # nom et article remplissent la cellule ; adjectif et verbe la laissent libre
    kind = "cell--nom" if cat in ("nom", "article") else "cell--libre"
    infos = item.get("cellules_exemples") or {}

    def _repl(m):
        v = m.group(0)
        if v in cells:
            n = cells.index(v) + 1
            return (f'<span class="cell {kind} cell-{n}" tabindex="0" role="button" '
                    f'{_cell_attrs(cat, hw, v, infos.get(v))}>{v}</span>')
        if v in ('X', 'Z'):
            return f'<span class="var-xz">{v}</span>'
        if v in ('Y', 'W'):
            return f'<span class="var-yw">{v}</span>'
        return f'<span class="conn">{v}</span>'
    return re.sub(r'\b(DC|PT|NEG|[XYZW])\b', _repl, text)


_ENTRIES_BY_HW = {}  # headword → entrée (héritage « est un »)
_MEME_ASPECT = {}  # headword → [(autre, cellule)] : même aspect, sans lien nom_de
_SAME_ASPECT = {}   # aspect normalisé → [(headword, cellules)]


def _item_cells(item):
    cells = item.get("cellules") or sorted(set(re.findall(r"\*([XYZW])\*", item.get("aspect", ""))))
    return list(cells)


def build_same_aspect_index(entries):
    _SAME_ASPECT.clear()
    for e in entries:
        for item in e.get("signification", {}).get("interne", []):
            cells = _item_cells(item)
            if cells:
                key = _normalize_aspect_for_match(item.get("aspect", ""))
                _SAME_ASPECT.setdefault(key, []).append((e["headword"], cells))


def _same_aspect_attr(item, hw):
    """« Même aspect, autre regard » : les mots qui ont le même aspect et une
    autre cellule. Vide s'il n'y en a pas."""
    mine = _item_cells(item)
    key = _normalize_aspect_for_match(item.get("aspect", ""))
    others = [(h, c) for h, c in _SAME_ASPECT.get(key, []) if h != hw and c != mine]
    if not mine or not others:
        return ""
    data = {"aspect": item["aspect"].replace("*", ""),
            "mots": [{"hw": hw, "cells": mine}] + [{"hw": h, "cells": c} for h, c in others]}
    return f' data-same="{html_escape(json.dumps(data, ensure_ascii=False), quote=True)}"'


def render_aspect_formula(item, hw):
    inner = render_cells(item["aspect"], item, hw)
    same = _same_aspect_attr(item, hw)
    if "BLOC" in (item.get("cellules") or []):
        info = (item.get("cellules_exemples") or {}).get("BLOC")
        attrs = _cell_attrs(item.get("categorie", ""), hw, "BLOC", info)
        return (f'<div class="formula"{same}><span class="cell-bloc" tabindex="0" role="button" '
                f'{attrs}>{inner}</span></div>')
    return f'<div class="formula"{same}>{inner}</div>'


def _render_presuppose(entry):
    """L'aspect hérité par tous les noms : dire Y présuppose que Y est (quasi-bloc marqué presuppose = "tous les noms", dans ÊTRE)."""
    if not any(a.get("categorie") == "nom" for a in entry["signification"].get("interne") or []):
        return ""
    mot = re.sub(r"\s*\(.*", "", entry["headword"].lower())
    nom = (entry.get("herite_quasibloc") or {}).get("nom") or (
        "l'" + mot if mot[0] in "aeiouyhéèêâîôû" else ("la " if entry.get("genre") == "f" else "le ") + mot)
    html = ""
    for parent, e in _ENTRIES_BY_HW.items():
        for q in e.get("signification", {}).get("externe", []):
            if q.get("presuppose") != "tous les noms":
                continue
            aspect = re.sub(r"^(.*) \((.*)\)$", r"\1 DC \2", q["quasibloc"])
            verbe = "existent" if nom.startswith("les ") else "existe"
            item = {**q, "cellules_exemples": {"Y": {"designe": f"ce que désigne « {mot} »", "exemple": f"on dit « {nom} »", "remplie_par": nom}}}
            html += ('<div class="section-title">Aspect hérité</div>\n<div class="quasibloc">\n'
                     f'<div class="fondateurs">Hérité de : <span class="tree-label tree-label--entry" data-entry="{parent}">{_affiche(parent)}</span>, comme tous les noms</div>\n'
                     f'<div class="formula">{render_cells(aspect, item, entry["headword"])}</div>\n'
                     f'<div class="exemple"><span class="ea">{nom[0].upper() + nom[1:]} {verbe}, donc on dit « {nom} ».</span></div>\n</div>\n')
    return html


def _render_qb_herite(entry):
    """« Quasi-bloc hérité » : le nom remplit le Y du quasi-bloc de son parent
    (champ herite_quasibloc = {"de": "ÊTRE", "nom": "le livre"})."""
    h = entry.get("herite_quasibloc")
    if not h:
        return ""
    parent, nom = h["de"], h["nom"]
    qbs = [q for q in _ENTRIES_BY_HW.get(parent, {}).get("signification", {}).get("externe", [])
           if q.get("categorie") == "nom" and q.get("cellules") and not q.get("presuppose")]
    if nom.startswith("les "):
        pron, verbe = "les", "existent"
    else:
        feminin = nom.startswith("la ") or (nom.startswith("l'") and entry.get("genre") == "f")
        pron, verbe = ("la" if feminin else "le"), "existe"
    sujet = nom[0].upper() + nom[1:]
    html = ""
    for q in qbs:
        item = {**q, "cellules_exemples": {c: {"designe": f"ce que désigne « {nom.split(' ')[-1].split(chr(39))[-1]} »",
                                               "exemple": f"{nom} {verbe}", "remplie_par": nom} for c in q["cellules"]}}
        html += ('<div class="section-title">Quasi-bloc hérité</div>\n<div class="quasibloc">\n'
                 f'<div class="fondateurs">Hérité de : <span class="tree-label tree-label--entry" '
                 f'data-entry="{parent}">{_affiche(parent)}</span></div>\n'
                 f'<div class="formula">{render_cells(q["quasibloc"], item, entry["headword"])}</div>\n')
        for ea in (f"{sujet} {verbe}, donc on {pron} voit.", f"{sujet} {verbe}, pourtant on ne {pron} voit pas."):
            html += f'<div class="exemple"><span class="ea">{ea}</span></div>\n'
        html += '</div>\n'
    return html


def _render_herite_precise(entry):
    """Quasi-bloc hérité et précisé par le nom : X AVOIR Y (X POUVOIR FAIRE W) → X AVOIR Y (X POUVOIR MANGER Y).
    Champ herite_precise : [{de, general, quasibloc?, precise?, nom, donc, pourtant}] ; sans quasibloc, la formule générale."""
    html = ""
    for h in entry.get("herite_precise") or []:
        parent, nom = h["de"], h["nom"]
        q = next((q for q in _ENTRIES_BY_HW.get(parent, {}).get("signification", {}).get("externe", [])
                  if q["quasibloc"] == h["general"]), None)
        if not q:                         # le parent n'a plus ce quasi-bloc : rien à hériter
            continue
        item = {"categorie": "nom", "cellules": ["Y"], "cellules_exemples": {"Y": {
            "designe": f"ce que désigne « {_affiche(entry['headword'])} »", "exemple": f"{h['donc']}" if h.get("avant") else f"quelqu'un a {nom}", "remplie_par": nom}}}
        avant = h.get("avant") or f"Quelqu'un a {nom}"
        precise = f' · précisé : FAIRE → {h["precise"]}' if h.get("precise") else ""
        html += ('<div class="section-title">Quasi-bloc hérité</div>\n<div class="quasibloc">\n'
                 f'<div class="fondateurs">Hérité de : <span class="tree-label tree-label--entry" '
                 f'data-entry="{parent}">{_affiche(parent)}</span>{precise}</div>\n'
                 f'<div class="formula">{render_cells(h.get("quasibloc") or h["general"], item, entry["headword"])}</div>\n')
        for ea in (f"{avant}, donc {h['donc']}.", f"{avant}, pourtant {h['pourtant']}."):
            html += f'<div class="exemple"><span class="ea">{ea}</span></div>\n'
        html += '</div>\n'
    return html


def _facon_de_faire(verbe):
    """MANGER est-il une façon de FAIRE ? (champ est_un, de proche en proche)"""
    vus = set()
    while verbe and verbe not in vus:
        vus.add(verbe)
        verbe = re.sub(r" [XYZW]$", "", _ENTRIES_BY_HW.get(verbe, {}).get("est_un") or "")
        if verbe == "FAIRE":
            return True
    return False


def _precisent(headword, quasibloc):
    """Les mots qui précisent un quasi-bloc « A (X POUVOIR FAIRE W) » : [(mot, verbe ou None)].
    Soit par héritage (herite_precise), soit parce que leur aspect est A DC X POUVOIR V, V façon de FAIRE (DENTS : MORDRE)."""
    m = re.match(r"^([^()]+) \((X POUVOIR) FAIRE W\)$", quasibloc.replace("*", ""))
    out = {}
    for h, e in _ENTRIES_BY_HW.items():
        for x in e.get("herite_precise") or []:
            if x["de"] == headword and x["general"] == quasibloc:
                out[h] = x.get("precise")
        for a in e.get("signification", {}).get("interne", []) if m else []:
            asp = a.get("aspect", "").replace("*", "")
            debut = f"{m.group(1)} DC {m.group(2)} "
            if h not in out and asp.startswith(debut):
                v = re.sub(r"( (DE|À|AVEC|SUR|DANS))?( [XYZW])?$", "", asp[len(debut):])
                if _facon_de_faire(v):
                    out[h] = v
    return sorted(out.items())


def _entry_categories(entry):
    cats = []
    for item in entry.get("signification", {}).get("interne", []):
        c = item.get("categorie")
        if c and c not in cats:
            cats.append(c)
    return cats


# Icône « vérifié par CamemBERT » (liste, en-tête d'entrée, titre de section)
VERIF_ICON = (
    '<span class="verif-icon" title="Aspect vérifié par CamemBERT">'
    '<svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true">'
    '<circle cx="8" cy="8" r="7" fill="#2a7a2a"/>'
    '<path d="M4.6 8.3l2.2 2.2 4.6-4.8" fill="none" stroke="#fff" stroke-width="2" '
    'stroke-linecap="round" stroke-linejoin="round"/></svg></span>'
)

# Chemins
ROOT_DIR = Path(__file__).parent.parent
DATA_DIR = ROOT_DIR / "data"
TEMPLATES_DIR = ROOT_DIR / "templates"
OUTPUT_DIR = ROOT_DIR / "output"

DICTIONNAIRE_PATH = DATA_DIR / "dictionnaire.json"
TYPES_PATH = DATA_DIR / "types_criteres.json"
TEMPLATE_PATH = TEMPLATES_DIR / "template.html"
OUTPUT_PATH = OUTPUT_DIR / "dictionnaire_tbs.html"


def load_data():
    with open(DICTIONNAIRE_PATH, "r", encoding="utf-8") as f:
        entries = json.load(f)
    with open(TYPES_PATH, "r", encoding="utf-8") as f:
        types_criteres = json.load(f)
    with open(TEMPLATE_PATH, "r", encoding="utf-8") as f:
        template = f.read()
    return entries, types_criteres, template


def generate_toc_letters(by_letter):
    html = ""
    for letter in sorted(by_letter.keys()):
        html += f'<a href="#letter-{letter}">{letter}</a>\n'
    return html


def generate_toc_words(sorted_entries):
    html = ""
    for entry in sorted_entries:
        headword = entry["headword"]
        html += f'<a href="#entry-{headword}">{headword}</a>\n'
    return html


def generate_word_network(sorted_entries):
    tokens = []
    for entry in sorted_entries:
        tokens.append(entry["headword"])
    return "  ·  ".join(tokens * 6)


def _entry_tags(entry):
    """Détermine les tags d'un mot : paradoxal, normatif (DC), transgressif (PT)."""
    is_paradoxal = bool(entry.get("paradoxal"))
    aspects = []
    for item in entry.get("signification", {}).get("interne", []):
        aspects.append(item.get("aspect", ""))
    for item in entry.get("signification", {}).get("externe", []):
        aspects.append(item.get("quasibloc", ""))
    joined = " ".join(aspects)
    has_dc = bool(re.search(r'\bDC\b', joined))
    has_pt = bool(re.search(r'\bPT\b', joined))
    return is_paradoxal, has_dc, has_pt


def _entry_fondateurs(entry):
    """Extrait (fondateur1, fondateur2) depuis le premier aspect interne."""
    aspects = entry.get("signification", {}).get("interne", [])
    if aspects:
        return aspects[0].get("fondateur1", ""), aspects[0].get("fondateur2", "")
    return "", ""


def _all_fondateur_pairs(entry):
    """Retourne toutes les paires (f1, f2) distinctes des aspects internes."""
    pairs = []
    for asp in entry.get("signification", {}).get("interne", []):
        f1, f2 = asp.get("fondateur1", ""), asp.get("fondateur2", "")
        if (f1, f2) not in pairs:
            pairs.append((f1, f2))
    return pairs


def generate_sidebar(by_letter):
    """Liste cliquable des mots, groupés par lettre, pour le panneau gauche."""
    html = ""
    for letter in sorted(by_letter.keys()):
        html += f'<div class="sb-group" data-letter="{letter}">\n'
        html += f'  <div class="sb-letter">{letter}</div>\n'
        for entry in by_letter[letter]:
            hw = entry["headword"]
            f1, f2 = _entry_fondateurs(entry)
            hint = f"{f1} — {f2}" if f1 and f2 else ""
            is_paradoxal, has_dc, has_pt = _entry_tags(entry)
            paradox = ' <span class="sb-paradox">⇄</span>' if is_paradoxal else ""
            verif = VERIF_ICON if entry.get("verification") else ""
            fondateurs_text = f"{f1} | {f2}"
            cats, cells, multi = _entry_cat_cells(entry)
            html += (
                f'  <a class="sb-word" data-entry="{hw}"'
                f' data-paradoxal="{str(is_paradoxal).lower()}"'
                f' data-normatif="{str(has_dc).lower()}"'
                f' data-transgressif="{str(has_pt).lower()}"'
                f' data-fondateurs="{fondateurs_text}"'
                f' data-cats="{" ".join(cats)}"'
                f' data-cells="{" ".join(cells)}"'
                f' data-multi="{str(multi).lower()}">'
                f'<span class="sb-word-name">{hw}{paradox}{verif}</span>'
                f'<span class="sb-word-hint">{hint}</span>'
                f'</a>\n'
            )
        html += '</div>\n'
    return html


CATEGORIES = [("adjectif", "Adjectifs"), ("nom", "Noms"), ("verbe", "Verbes"), ("article", "Articles")]


def _entry_cat_cells(entry):
    """Catégories, cellules, et « plusieurs cellules dans un même aspect »."""
    cats, cells, multi = [], [], False
    for item in entry.get("signification", {}).get("interne", []):
        c = item.get("categorie")
        if c and c not in cats:
            cats.append(c)
        cs = item.get("cellules") or []
        if len([x for x in cs if x != "BLOC"]) > 1:
            multi = True
        for x in cs:
            if x not in cells:
                cells.append(x)
    return cats, cells, multi


def generate_cat_filters(entries):
    """Boutons de filtre par catégorie ; nombres tirés des données."""
    infos = [_entry_cat_cells(e) for e in entries]
    n_cat = {k: sum(1 for c, _, _ in infos if k in c) for k, _ in CATEGORIES}
    n_none = sum(1 for c, _, _ in infos if not c)
    h = '<div class="cat-filters" role="group" aria-label="Filtrer par catégorie">\n'
    h += f'  <button class="cat-btn cat-btn--active" data-cat="" aria-pressed="true">Tous ({len(entries)})</button>\n'
    for k, label in CATEGORIES:
        h += f'  <button class="cat-btn" data-cat="{k}" aria-pressed="false">{label} ({n_cat[k]})</button>\n'
    h += f'  <button class="cat-btn" data-cat="none" aria-pressed="false">À classer ({n_none})</button>\n'
    h += '</div>\n<div class="filter-result"><span id="filter-count"></span>'
    h += '<button class="filter-clear" id="filter-clear" hidden>Effacer les filtres</button></div>\n'
    return h


def _build_decomp_map(entries):
    m = {}
    for e in entries:
        f1, f2 = _entry_fondateurs(e)
        if f1 or f2:
            m[e["headword"]] = (f1, f2)
    return m


_ASPECT_PREFIX_RE = re.compile(r'^\s*(PERF\s*\(\s*)?(NEG\s+)?(.*?)(\s*\))?\s*$')


def _parse_aspect(aspect):
    """Parse un aspect 'A [DC|PT] B' en (neg1, seg1, conn, neg2, seg2).
    Retourne None si non parsable (ex. aspect avec plusieurs connecteurs ou PERF complexe)."""
    if not aspect:
        return None
    # On cherche le premier connecteur DC ou PT au niveau top (pas imbriqué dans des parenthèses)
    depth = 0
    tokens = re.split(r'(\s+)', aspect.strip())
    parts = []
    conn = None
    conn_idx = -1
    i = 0
    raw = aspect.strip()
    # Approche simple : rechercher " DC " et " PT " et prendre la première occurrence hors parenthèses
    best = None
    for m in re.finditer(r'\s(DC|PT)\s', raw):
        # vérifier niveau de parenthèses avant la position
        d = 0
        for ch in raw[:m.start()]:
            if ch == '(':
                d += 1
            elif ch == ')':
                d -= 1
        if d == 0:
            best = m
            break
    if not best:
        return None
    left = raw[:best.start()].strip()
    conn = best.group(1)
    right = raw[best.end():].strip()

    def _strip_neg(s):
        s = s.strip()
        if s.startswith("NEG "):
            return True, s[4:].strip()
        # Cas « X NEG VERBE ... » (NEG entre variable et verbe) : équivalent logique à
        # « NEG X VERBE ... ». On extrait le bit NEG et on garde le segment sans NEG.
        m = re.match(r"^([XYZW])\s+NEG\s+(.*)$", s)
        if m:
            return True, f"{m.group(1)} {m.group(2)}".strip()
        return False, s

    neg1, seg1 = _strip_neg(left)
    neg2, seg2 = _strip_neg(right)
    return (neg1, seg1, conn, neg2, seg2)


def _format_aspect_parts(n1, seg1, conn, n2, seg2):
    p1 = ("NEG " + seg1) if n1 else seg1
    p2 = ("NEG " + seg2) if n2 else seg2
    return f"{p1} {conn} {p2}"


def _simplify_negation(formula):
    """Pousse NEG à l'intérieur des parenthèses PERF(...) et annule les doubles NEG.
    Ex. : NEG PERF (NEG X SAVOIR Y) → PERF (X SAVOIR Y)
         NEG PERF (X ÊTRE)         → PERF (NEG X ÊTRE)
         NEG NEG X SAVOIR Y        → X SAVOIR Y
    """
    def _push(match):
        inner = match.group(1).strip()
        if inner.startswith("NEG "):
            return f"PERF ({inner[4:]})"
        return f"PERF (NEG {inner})"

    prev = None
    while prev != formula:
        prev = formula
        formula = re.sub(r"\bNEG\s+PERF\s*\(\s*(.*?)\s*\)", _push, formula)
        formula = re.sub(r"\bNEG\s+NEG\s+", "", formula)
    return formula


def _normalize_aspect_for_match(aspect):
    """Normalise un aspect pour comparaison entre entrées : supprime astérisques, espaces
    multiples, et convertit « X NEG VERBE » en « NEG X VERBE » pour équivalence logique."""
    if not aspect:
        return ""
    s = aspect.replace("*", "")
    s = re.sub(r"\s+", " ", s).strip().upper()
    # NEG après variable → NEG avant variable
    s = re.sub(r"\b([XYZW])\s+NEG\s+", r"NEG \1 ", s)
    return s


def _compute_carre(aspect, square_value=None):
    """Retourne un dict avec les 4 coins du carré argumentatif : corner1..corner4.
    - square_value (1-4) : position imposée de l'entrée dans le carré (si fournie).
    - Sinon : heuristique (DC non-canonique → flip seg2 ; PT non-canonique → flip seg1)."""
    parsed = _parse_aspect(aspect)
    if not parsed:
        return None
    n1, seg1, conn, n2, seg2 = parsed

    # Layout d'après Carel, Parler (2023) p. 47-49 :
    #   PT en haut, DC en bas ; colonnes = converses ; diagonales = transposés.
    # square_value = position visuelle dans la grille 2×2 en ordre de lecture :
    #   1 = haut-gauche  (A PT NEG B)
    #   2 = haut-droite  (NEG A PT B)
    #   3 = bas-gauche   (A DC B)
    #   4 = bas-droite   (NEG A DC NEG B)
    # Correspondance avec la numérotation canonique utilisée en interne :
    VISUAL_TO_CANONICAL = {1: 4, 2: 3, 3: 1, 4: 2}

    if square_value in VISUAL_TO_CANONICAL:
        canonical = VISUAL_TO_CANONICAL[square_value]
        if canonical == 1:
            base_n1, base_n2 = n1, n2
        elif canonical == 2:
            base_n1, base_n2 = not n1, not n2
        elif canonical == 3:
            base_n1, base_n2 = not n1, n2
        else:  # 4
            base_n1, base_n2 = n1, not n2
        entry_corner_num = canonical
    else:
        # Heuristique
        aligned = (n1 == n2)
        canonical = (aligned and conn == "DC") or (not aligned and conn == "PT")
        if canonical:
            base_n1, base_n2 = False, False
            rel_n1, rel_n2 = n1, n2
        else:
            if conn == "DC":
                # flip seg2
                base_n1, base_n2 = False, True
                rel_n1, rel_n2 = n1, not n2
            else:
                # flip seg1
                base_n1, base_n2 = True, False
                rel_n1, rel_n2 = not n1, n2
        # (rel_n1, rel_n2) → corner number
        rel_pos = {
            (False, False): 1,
            (True, True): 2,
            (True, False): 3,
            (False, True): 4,
        }
        entry_corner_num = rel_pos[(rel_n1, rel_n2)]

    def _side(is_neg, bare):
        return ("NEG " + bare) if is_neg else bare

    # Pour chaque coin, on calcule (neg1_display, neg2_display) = base_neg XOR corner_offset
    corner_offsets = {
        1: (False, False),  # base
        2: (True, True),    # both flipped
        3: (True, False),   # neg1 flipped
        4: (False, True),   # neg2 flipped
    }
    corner_conns = {1: "DC", 2: "DC", 3: "PT", 4: "PT"}

    corners = {}
    for k in (1, 2, 3, 4):
        o1, o2 = corner_offsets[k]
        d1 = base_n1 ^ o1
        d2 = base_n2 ^ o2
        raw = _side(d1, seg1) + " " + corner_conns[k] + " " + _side(d2, seg2)
        corners[f"corner{k}"] = _simplify_negation(raw)
    corners["entry_corner"] = f"corner{entry_corner_num}"
    return corners


def _build_aspect_index(entries):
    """Index : aspect normalisé → liste de headwords qui l'ont dans leur signification interne."""
    idx = {}
    for e in entries:
        for item in e.get("signification", {}).get("interne", []):
            asp = item.get("aspect", "")
            key = _normalize_aspect_for_match(_simplify_negation(asp.replace("*", "")))
            if key:
                idx.setdefault(key, []).append(e["headword"])
    return idx


def _build_operator_map(entries):
    """Extrait DC/PT de l'aspect interne principal de chaque entrée."""
    m = {}
    for e in entries:
        for item in e.get("signification", {}).get("interne", []):
            aspect = item.get("aspect", "")
            if re.search(r'\bDC\b', aspect):
                m[e["headword"]] = "DC"
                break
            if re.search(r'\bPT\b', aspect):
                m[e["headword"]] = "PT"
                break
    return m


FR_STOP_WORDS = {
    "UN", "UNE", "DES", "DU", "LE", "LA", "LES",
    "DE", "À", "AU", "AUX", "EN", "ET", "OU", "QUE",
}


def _split_primitive(word):
    """Découpe une primitive composée en tokens sémantiques (DEVOIR RENDRE → [DEVOIR, RENDRE]).
    Les verbes pronominaux (SE …, S'…) et les compositions avec ÊTRE restent un seul token.
    Gère aussi les modaux devant un pronominal (DEVOIR SE PASSER → [DEVOIR, SE PASSER])."""
    stripped = word.strip()
    if stripped.startswith("SE ") or stripped.startswith("S'"):
        return [stripped]
    if stripped.startswith("ÊTRE ") or stripped == "ÊTRE":
        return [stripped]
    if stripped.startswith("AVOIR ") or stripped == "AVOIR":
        return [stripped]
    m = re.match(r"^(\w+)\s+(SE\s+.+|S'.+)$", stripped)
    if m:
        return [m.group(1), m.group(2)]
    tokens = [t for t in stripped.split() if t.upper() not in FR_STOP_WORDS]
    return tokens


def _entree_de(word, decomp_map):
    """Entrée du dictionnaire désignée par un fondateur : le mot lui-même, ou l'adjectif
    sans sa copule (ÊTRE ATTENTIF → ATTENTIF, ÊTRE BEAU → BEAU)."""
    if word in decomp_map:
        return word
    if word.startswith("ÊTRE ") and word[5:].strip() in decomp_map:
        return word[5:].strip()
    return None


_MODAL_RE = re.compile(r"^(NEG\s+)?(DEVOIR|POUVOIR|VOULOIR)\s+(.+)$")
# Toutes les entrées, pour relier aussi les mots sans fondateurs (PERDRE…)
_HEADWORDS = set()


def _render_decomp_node(word, decomp_map, op_map, visited, depth, max_depth=6):
    if not word:
        return ''
    # Fondateur modalisé (POUVOIR PERDRE, DEVOIR RENDRE, VOULOIR AVOIR) : toujours décomposé
    # en son modal et son verbe, chacun décomposé à son tour s'il a une entrée.
    m = _MODAL_RE.match(word)
    if m and depth < max_depth:
        label = f'<span class="tree-label tree-label--primitive">{word}</span>'
        kids = "".join(
            f'<li>{_render_decomp_node(w, decomp_map, op_map, visited, depth + 1, max_depth)}</li>'
            for w in (m.group(2), m.group(3).strip())
        )
        return label + f'<ul>{kids}</ul>'
    cle = _entree_de(word, decomp_map)
    if cle is None and word in _HEADWORDS:
        cle = word
    is_entry = cle is not None
    classes = ["tree-label"]
    if is_entry:
        classes.append("tree-label--entry")
    else:
        classes.append("tree-label--primitive")
    attrs = f' class="{" ".join(classes)}"'
    if is_entry:
        attrs += f' data-entry="{cle}"'
    label = f'<span{attrs}>{word}</span>'

    if is_entry and cle in decomp_map and cle not in visited and depth < max_depth:
        f1, f2 = decomp_map[cle]
        v2 = visited | {cle}
        op = op_map.get(cle, "")
        op_attr = f' data-op="{op}"' if op else ''
        children = (
            f'<ul{op_attr}>'
            f'<li>{_render_decomp_node(f1, decomp_map, op_map, v2, depth + 1, max_depth)}</li>'
            f'<li>{_render_decomp_node(f2, decomp_map, op_map, v2, depth + 1, max_depth)}</li>'
            '</ul>'
        )
        return label + children

    # Primitive composée : décomposer en tokens (feuilles)
    if not is_entry and depth < max_depth:
        tokens = _split_primitive(word)
        if len(tokens) >= 2:
            parts = []
            for t in tokens:
                if t in decomp_map:
                    parts.append(
                        f'<li><span class="tree-label tree-label--entry" data-entry="{t}">{t}</span></li>'
                    )
                else:
                    parts.append(
                        f'<li><span class="tree-label tree-label--primitive">{t}</span></li>'
                    )
            return label + f'<ul>{"".join(parts)}</ul>'

    return label


def _render_carre(entry, aspect_item, aspect_index):
    """Rend le carré argumentatif pour un aspect interne donné."""
    aspect = aspect_item.get("aspect", "")
    if not aspect:
        return ""
    square_value = aspect_item.get("square_value")
    carre = _compute_carre(aspect, square_value=square_value)
    if not carre:
        return ""

    entry_hw = entry["headword"]
    entry_corner_key = carre["entry_corner"]

    # Recherche des autres mots qui matchent chaque coin
    def _match_words(corner_text):
        key = _normalize_aspect_for_match(_simplify_negation(corner_text))
        matches = aspect_index.get(key, [])
        return [w for w in matches if w != entry_hw]

    def _cell(corner_key, corner_num):
        text = carre[corner_key]
        colored = colorize_formula(text)
        conn_class = "conn-dc" if " DC " in text else "conn-pt"
        matched = _match_words(text)
        word_links_html = ""
        if matched:
            links = " · ".join(
                f'<span class="carre-word" data-entry="{w}">{w}</span>' for w in matched
            )
            word_links_html = f'<div class="carre-words">{links}</div>'
        is_entry_cell = (corner_key == entry_corner_key)
        entry_mark = f'<div class="carre-entry-mark">→ {entry_hw}</div>' if is_entry_cell else ""
        cls = "carre-cell " + conn_class
        if is_entry_cell:
            cls += " carre-cell--entry"
        return (
            f'<div class="{cls}">'
            f'<div class="carre-num">({corner_num})</div>'
            f'<div class="carre-formula">{colored}</div>'
            f'{entry_mark}'
            f'{word_links_html}'
            f'</div>'
        )

    grid = (
        _cell("corner4", 1) + _cell("corner3", 2) +
        _cell("corner1", 3) + _cell("corner2", 4)
    )
    return f'<div class="carre-argumentatif">{grid}</div>\n'


def _render_decomp_tree(entry, aspect_item, decomp_map, op_map):
    f1 = aspect_item.get("fondateur1", "")
    f2 = aspect_item.get("fondateur2", "")

    def _decomposable(w):
        return bool(w) and (_entree_de(w, decomp_map) is not None or len(_split_primitive(w)) >= 2)

    if not _decomposable(f1) and not _decomposable(f2):
        return ""
    temp_map = dict(decomp_map)
    temp_map[entry["headword"]] = (f1, f2)
    inner = _render_decomp_node(entry["headword"], temp_map, op_map, set(), 0)
    return f'<div class="decomp-tree tree"><ul><li>{inner}</li></ul></div>\n'


PREFIXES_COMPOSÉS = {"DEVOIR", "POUVOIR", "VOULOIR", "ÊTRE", "AVOIR"}


def _build_fondateur_index(entries):
    """Index inversé : mot → liste de headwords dont il est fondateur.
    Gère aussi les fondateurs composés (POUVOIR AMÉLIORER → AMÉLIORER,
    ÊTRE ARGENT → ARGENT, AVOIR ARGENT → ARGENT)."""
    idx = {}
    for e in entries:
        hw = e["headword"]
        for asp in e.get("signification", {}).get("interne", []):
            for key in ("fondateur1", "fondateur2"):
                f = asp.get(key, "").strip()
                if f:
                    idx.setdefault(f, []).append(hw)
                    parts = f.split()
                    if len(parts) >= 2 and parts[0] in PREFIXES_COMPOSÉS:
                        base = " ".join(parts[1:])
                        idx.setdefault(base, []).append(hw)
    for f in idx:
        idx[f] = sorted(set(idx[f]))
    return idx


def _build_qb_source_index(entries):
    """Index : quasi-bloc normalisé → liste de headwords dont l'aspect interne le lexicalise.
    Pour chaque qb L (R), on cherche les aspects L DC R, L PT R, L DC flip(R), L PT flip(R) ;
    pour chaque qb (L) R, les transposés L DC R et flip(L) PT R."""
    aspect_to_hw = {}
    for e in entries:
        for asp in e.get("signification", {}).get("interne", []):
            key = _normalize_aspect_for_match(asp.get("aspect", ""))
            if key:
                aspect_to_hw.setdefault(key, []).append(e["headword"])

    idx = {}
    for e in entries:
        for qb_item in e.get("signification", {}).get("externe", []):
            qb = qb_item.get("quasibloc", "")
            parsed = split_quasibloc(qb)
            if not parsed:
                continue
            left, right, form = parsed

            def _flip(seg):
                return seg[4:] if seg.startswith("NEG ") else "NEG " + seg
            if form == RIGHT:
                candidates = [f"{left} DC {right}", f"{_flip(left)} PT {right}"]
            else:
                candidates = [f"{left} {conn} {r}" for conn in ("DC", "PT") for r in (right, _flip(right))]
            sources = set()
            for candidate in candidates:
                key = _normalize_aspect_for_match(candidate)
                for hw in aspect_to_hw.get(key, []):
                    sources.add(hw)
            if sources:
                qb_norm = re.sub(r"\s+", " ", qb).strip().lower()
                idx[(e["headword"], qb_norm)] = sorted(sources)
    return idx


def generate_entries(by_letter, types_criteres, decomp_map, op_map, aspect_index, fondateur_index, qb_source_index):
    html = ""

    for letter in sorted(by_letter.keys()):
        html += f'''
        <div class="letter-header" id="letter-{letter}">
            <span class="letter">{letter}</span>
            <span class="letter-decoration"></span>
        </div>
        '''
        
        for entry in by_letter[letter]:
            headword = entry["headword"]
            paradox_badge = ' <span class="paradox-badge" title="Mot paradoxal">⇄</span>' if entry.get("paradoxal") else ""
            verif_badge = VERIF_ICON if entry.get("verification") else ""
            cats = _entry_categories(entry)
            cat_badge = f' <span class="cat-badge">{" · ".join(cats)}</span>' if cats else ""
            html += f'''
            <div class="entry" id="entry-{headword}">
                <div class="entry-toolbar">
                    <button class="btn-raw" data-hw="{headword}">{{ }} JSON</button>
                    <button class="btn-net" data-hw="{headword}">◉ Réseau</button>
                </div>
                <div class="headword">{headword}{cat_badge}{paradox_badge}{verif_badge}</div>
                <div class="entry-updated">MAJ : {format_date_fr(entry.get("updated", ""))}</div>
            '''
            if entry.get("template_syntaxique"):
                html += (
                    f'<div class="template-syntaxique">'
                    f'Template syntaxique : <span class="formula">'
                    f'{render_cells(entry["template_syntaxique"], (entry["signification"]["interne"] or [{}])[0], headword)}'
                    f'</span></div>\n'
                )
            # Fondateur de
            children = fondateur_index.get(headword, [])
            if children:
                links = " · ".join(
                    f'<span class="tree-label tree-label--entry" data-entry="{w}">{w}</span>'
                    for w in children
                )
                html += '<div class="section-title">Fondateur de</div>\n'
                html += f'<div class="fondateur-de">{links}</div>\n'
            # Dérivation : « Nom de » (champ nom_de du nom) ; sur la fiche du verbe, « Nom », calculé à partir de nom_de
            def _lien(h, cell=None):
                c = f' ({cell})' if cell else ''
                return f'<span class="tree-label tree-label--entry" data-entry="{h}">{_affiche(h)}{c}</span>'
            if entry.get("nom_de") and entry["nom_de"] in _ENTRIES_BY_HW:
                html += '<div class="section-title">Nom de</div>\n'
                html += f'<div class="fondateur-de">{_lien(entry["nom_de"])}</div>\n'
            noms = sorted(e["headword"] for e in _ENTRIES_BY_HW.values() if e.get("nom_de") == headword)
            if noms:
                html += '<div class="section-title">Nom</div>\n'
                html += '<div class="fondateur-de">' + " · ".join(_lien(n, _cellules_nom(n)) for n in noms) + '</div>\n'
            facon = entry.get("est_un")
            if facon and not any(a.get("categorie") == "nom" for a in entry["signification"]["interne"]):
                tete = max((h for h in _ENTRIES_BY_HW if facon == h or facon.startswith(h + " ")), key=len, default=None)
                html += '<div class="section-title">Est une façon de</div>\n'
                html += ('<div class="fondateur-de">' + (f'<span class="tree-label tree-label--entry" data-entry="{tete}">'
                         f'{_affiche(tete)}{facon[len(tete):]}</span>' if tete else facon) + '</div>\n')
            if entry.get("herite"):
                html += '<div class="section-title">Hérite de</div>\n'
                html += f'<div class="fondateur-de">{" · ".join(_lien(h) for h in ([entry["herite"]] if isinstance(entry["herite"], str) else entry["herite"]))}</div>\n'
            if entry.get("pas_facon_de"):
                html += '<div class="section-title">N’est pas une façon de</div>\n'
                html += '<div class="fondateur-de">' + " · ".join(_lien(v) for v in entry["pas_facon_de"]) + '</div>\n'
            memes = _MEME_ASPECT.get(headword, [])
            if memes:
                html += '<div class="section-title">Même aspect</div>\n'
                html += '<div class="fondateur-de">' + " · ".join(_lien(h, c) for h, c in memes) + '</div>\n'


            # Signification interne — chaque aspect avec ses fondateurs, critères, carré, arbre
            if entry["signification"]["interne"]:
                html += '<div class="section-title">Signification interne (aspects)</div>\n'
                for asp_idx, item in enumerate(entry["signification"]["interne"], 1):
                    f1 = item.get("fondateur1", "")
                    f2 = item.get("fondateur2", "")
                    html += '<div class="aspect-group">\n'
                    cat_txt = f' <span class="cat-badge">{item["categorie"]}</span>' if item.get("categorie") else ""
                    html += f'<div class="aspect-num">Aspect {asp_idx}{cat_txt}</div>\n'
                    html += '<div class="aspect">\n'
                    if f1 and f2:
                        html += f'<div class="fondateurs">Termes fondateurs : <span>{f1} — {f2}</span></div>\n'
                    html += render_aspect_formula(item, headword) + '\n'
                    for ex in item["exemples"]:
                        html += f'''<div class="exemple">
                            <span class="phrase">{ex["phrase"]}</span>
                            <span class="ea">{ex["ea"]}</span>
                        </div>\n'''
                    if item.get("note"):
                        html += f'<div class="heritage-note">Note : {item["note"]}</div>\n'
                    html += '</div>\n'
                    # Critères de cet aspect
                    if item.get("criteres"):
                        html += '<div class="criteres">\n'
                        for c in item["criteres"]:
                            type_name = types_criteres.get(str(c["type"]), f"type {c['type']}")
                            html += f'''<div class="critere">
                                <span class="critere-type">{type_name}</span>
                                <span>{c["texte"]}</span>
                            </div>\n'''
                        html += '</div>\n'
                    # Carré argumentatif de cet aspect
                    carre_html = _render_carre(entry, item, aspect_index)
                    if carre_html:
                        html += '<details class="collapsible">\n'
                        html += (
                            '<summary class="collapsible-toggle">Carré argumentatif'
                            '<button class="section-info btn-carre-info" '
                            'title="Rappel du layout (Carel, Parler 2023)">?</button>'
                            '</summary>\n'
                        )
                        html += carre_html
                        html += '</details>\n'
                    # Décomposition en fondateurs de cet aspect
                    decomp_html = _render_decomp_tree(entry, item, decomp_map, op_map)
                    if decomp_html:
                        html += '<details class="collapsible">\n'
                        html += (
                            '<summary class="collapsible-toggle">Décomposition en fondateurs'
                            '<button class="section-info btn-decomp-info" '
                            'title="Approximation">?</button>'
                            '<button class="section-info btn-decomp-fs" '
                            'title="Plein écran">⛶</button>'
                            '</summary>\n'
                        )
                        html += decomp_html
                        html += '</details>\n'
                    html += '</div>\n'

            # Un verbe : « Est une façon de : FAIRE Y » (le premier mot renvoie à son entrée)
            parent = entry.get("est_un")
            est_nom = any(a.get("categorie") == "nom" for a in entry["signification"]["interne"])
            if parent and not est_nom:
                parent = None                     # affiché en haut, sous « Fondateur de »

            # Héritage (« est un ») : l'aspect est lu dans l'entrée parente, jamais recopié
            if parent:
                pe = _ENTRIES_BY_HW.get(parent)
                pa = (pe or {}).get("signification", {}).get("interne", [])
                nom_parent = parent.replace(" (NOM)", "").lower()
                html += '<div class="section-title">Aspect hérité</div>\n'
                html += '<div class="aspect-group"><div class="aspect">\n'
                html += (f'<div class="fondateurs">Est un : <span class="tree-label tree-label--entry" '
                         f'data-entry="{parent}">{nom_parent}</span></div>\n')
                if pa:
                    html += render_aspect_formula(pa[0], parent) + '\n'
                else:
                    html += f'<div class="heritage-note">{parent} n’a pas d’aspect : à compléter.</div>\n'
                html += '</div></div>\n'

            # Quasi-bloc hérité (noms qu'on peut voir) : lu dans l'entrée parente, jamais recopié
            html += _render_presuppose(entry)
            html += _render_qb_herite(entry)
            html += _render_herite_precise(entry)

            # Signification externe
            if entry["signification"]["externe"]:
                html += '<div class="section-title">Signification externe (quasi-blocs)</div>\n'
                for qb_idx, item in enumerate(entry["signification"]["externe"], 1):
                    html += f'<div class="qb-num">Quasi-bloc {qb_idx}</div>\n'
                    html += '<div class="quasibloc">\n'
                    # Un quasi-bloc qui déclare ses cellules les encadre comme un aspect interne
                    formule = (render_cells(item["quasibloc"], item, headword) if item.get("cellules")
                               else colorize_formula(item["quasibloc"]))
                    html += f'<div class="formula">{formule}</div>\n'
                    for ex in item["exemples"]:
                        phrase = f'<span class="phrase">{ex["phrase"]}</span>' if ex.get("phrase") else ""
                        html += f'''<div class="exemple">
                            {phrase}
                            <span class="ea">{ex["ea"]}</span>
                        </div>\n'''
                    qb_norm = re.sub(r"\s+", " ", item["quasibloc"]).strip().lower()
                    sources = qb_source_index.get((headword, qb_norm), [])
                    precisent = [(w, v) for w, v in _precisent(headword, item["quasibloc"]) if w not in sources]
                    if sources or precisent:
                        links = " · ".join(
                            f'<span class="tree-label tree-label--entry" data-entry="{w}">{w}</span>' + (f' ({v})' if v else '')
                            for w, v in [(w, None) for w in sources] + precisent
                        )
                        html += f'<div class="qb-source">Lexicalisé par : {links}</div>\n'
                    html += '</div>\n'

            # Vérification par un modèle de langue (CamemBERT)
            v = entry.get("verification")
            if v:
                html += f'<div class="section-title">Vérification par CamemBERT {VERIF_ICON}</div>\n'
                html += '<details class="collapsible verif">\n'
                html += (f'<summary class="collapsible-toggle">{v["titre"]}'
                         '<button class="section-info btn-verif-info" '
                         'title="Méthode de la vérification">?</button></summary>\n')
                html += '<div class="verif-corps">\n'
                for par in v.get("texte", []):
                    html += f'<p>{par}</p>\n'
                tableaux = v.get("tableaux") or (
                    [{"colonnes": v["colonnes"], "lignes": v["tableau"]}] if v.get("tableau") else [])
                for t in tableaux:
                    if t.get("titre"):
                        html += f'<p>{t["titre"]}</p>\n'
                    html += '<div class="verif-scroll"><table class="verif-table">\n<thead><tr>'
                    html += "".join(f"<th>{c}</th>" for c in t["colonnes"])
                    html += '</tr></thead>\n<tbody>\n'
                    for row in t["lignes"]:
                        cls = f' class="{row["classe"]}"' if row.get("classe") else ""
                        cells = list(row["cellules"])
                        if row.get("aspect"):
                            cells[1] += f'<span class="verif-aspect">{colorize_formula(row["aspect"])}</span>'
                        html += f'<tr{cls}>' + "".join(f"<td>{c}</td>" for c in cells) + '</tr>\n'
                    html += '</tbody></table></div>\n'
                for par in v.get("conclusion", []):
                    html += f'<p>{par}</p>\n'
                html += '</div>\n</details>\n'

            # Nota bene
            if entry.get("nb"):
                html += f'<div class="nb"><span class="nb-label">{entry.get("nb_label", "NB")}</span> {entry["nb"]}</div>\n'


            html += '</div>\n'
    
    return html


def generate_regles():
    """Page « Règles d'analyse » (data/regles.json), une note par analyse : une entrée à part, ouverte par #règles."""
    path = DATA_DIR / "regles.json"
    if not path.exists():
        return ""
    with open(path, encoding="utf-8") as f:
        r = json.load(f)

    def txt(t):
        out = []
        t = t.replace("« ", "«\u00a0").replace(" »", "\u00a0»").replace(" :", "\u00a0:")
        for k, part in enumerate(t.split("`")):
            if k % 2:
                out.append(f'<span class="formula">{colorize_formula(part)}</span>')
            else:
                part = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", part)
                out.append(re.sub(r"\*([^*]+)\*", r"<em>\1</em>", part))
        return "".join(out)

    h = f'<div class="entry regles" id="entry-règles">\n<h2 class="headword">{r["titre"]}</h2>\n'
    for note in r["notes"]:                     # une note par analyse, repliée au départ
        h += f'<details class="regle-note">\n<summary>{txt(note["titre"])}</summary>\n<p>{txt(note["intro"])}</p>\n'
        for i, x in enumerate(note["regles"], 1):
            h += f'<div class="section-title">Règle {i}</div>\n<p class="regle-texte">{txt(x["regle"])}</p>\n'
            if x.get("erreur"):
                h += f'<p class="regle-erreur"><span class="regle-etiquette">Erreur</span>{txt(x["erreur"])}</p>\n'
            if x.get("correction"):
                h += f'<p class="regle-correction"><span class="regle-etiquette">{"Correction" if x.get("erreur") else "Exemple"}</span>{txt(x["correction"])}</p>\n'
            for nom, x_txt in x.get("exemples", []):
                h += f'<p class="regle-correction"><span class="regle-etiquette">{nom}</span>{txt(x_txt)}</p>\n'
        ex = note.get("exemple")
        if ex:
            h += f'<div class="section-title">{txt(ex["titre"])}</div>\n<p>{txt(ex["intro"])}</p>\n<ol class="regle-etapes">\n'
            for mot, t in ex["etapes"]:
                h += f'<li><a href="#{mot}"><em>{mot.lower()}</em></a> : {txt(t)}</li>\n'
            h += f'</ol>\n<p>{txt(ex["resultat"])}</p>\n'
        h += '</details>\n'
    return h + '</div>\n'


def generate_html(entries, types_criteres, template):
    # Trier par headword
    sorted_entries = sorted(entries, key=lambda e: e["headword"].lower())
    
    # Grouper par lettre
    by_letter = {}
    for entry in sorted_entries:
        letter = entry["letter"]
        if letter not in by_letter:
            by_letter[letter] = []
        by_letter[letter].append(entry)
    
    # Grouper par bloc (paires de fondateurs uniques)
    by_bloc = {}
    for entry in sorted_entries:
        for f1, f2 in _all_fondateur_pairs(entry):
            fondateurs = f"{f1} — {f2}"
            if fondateurs not in by_bloc:
                by_bloc[fondateurs] = []
            by_bloc[fondateurs].append(entry)
    
    # Remplacements
    html = template
    last_updated = max((e.get("updated", "") for e in entries), default="")
    html = html.replace("{{LAST_UPDATED}}", format_date_fr(last_updated))

    # 5 derniers mots modifiés
    with_dates = [(e["headword"], e.get("updated", "")) for e in entries if e.get("updated")]
    with_dates.sort(key=lambda x: x[1], reverse=True)
    recent_html = ""
    seen = set()
    for hw, d in with_dates:
        if hw in seen:
            continue
        seen.add(hw)
        if len(seen) > 5:
            break
        date_fr = format_date_fr(d).split(" à ")[0] if d else ""
        recent_html += (
            f'<span class="recent-word" data-entry="{hw}">'
            f'{hw}<span class="recent-date">{date_fr}</span></span>\n'
        )
    html = html.replace("{{RECENT_WORDS}}", recent_html)
    html = html.replace("{{ENTRIES_COUNT}}", str(len(entries)))
    html = html.replace("{{LETTERS_COUNT}}", str(len(by_letter)))
    html = html.replace("{{BLOCS_COUNT}}", str(len(by_bloc)))
    build_same_aspect_index(entries)
    html = html.replace("{{CAT_FILTERS}}", generate_cat_filters(sorted_entries))
    html = html.replace("{{REGLES}}", generate_regles())
    html = html.replace("{{SIDEBAR}}", generate_sidebar(by_letter))
    html = html.replace("{{SIDEBAR_LETTERS}}", generate_toc_letters(by_letter))
    decomp_map = _build_decomp_map(entries)
    _HEADWORDS.clear()
    _HEADWORDS.update(e["headword"] for e in entries)
    _ENTRIES_BY_HW.clear()
    _ENTRIES_BY_HW.update({e["headword"]: e for e in entries})
    _MEME_ASPECT.clear()
    _MEME_ASPECT.update(_meme_aspect(entries))
    op_map = _build_operator_map(entries)
    aspect_index = _build_aspect_index(entries)
    fondateur_index = _build_fondateur_index(sorted_entries)
    qb_source_index = _build_qb_source_index(sorted_entries)
    html = html.replace("{{ENTRIES}}", generate_entries(by_letter, types_criteres, decomp_map, op_map, aspect_index, fondateur_index, qb_source_index))
    html = html.replace("{{ENTRIES_JSON}}", json.dumps(
        {e["headword"]: e for e in sorted_entries}, ensure_ascii=False
    ))
    html = html.replace("{{DATE}}", datetime.now().strftime("%d/%m/%Y à %H:%M"))
    
    return html


NETWORK_PATH = OUTPUT_DIR / "tbs_free_network_v2.html"


def update_network_data(entries):
    """Met à jour le fragment tbs_free_network_v2.html avec les nœuds courants.
    Remplace uniquement la ligne `const raw = [...];` ; le reste du HTML est préservé."""
    if not NETWORK_PATH.exists():
        return False

    nodes = []
    seen = set()
    for e in sorted(entries, key=lambda x: x["headword"]):
        hw = e["headword"]
        f1, f2 = _entry_fondateurs(e)
        nodes.append({
            "h": hw,
            "f1": f1,
            "f2": f2,
        })
        seen.add(hw)

    leaf_seen = set()
    for e in entries:
        for f1, f2 in _all_fondateur_pairs(e):
            for f in (f1, f2):
                if f and f not in seen and f not in leaf_seen:
                    nodes.append({"h": f, "f1": "", "f2": ""})
                    leaf_seen.add(f)

    raw_js = "const raw = " + json.dumps(nodes, ensure_ascii=False) + ";"
    html = NETWORK_PATH.read_text(encoding="utf-8")
    html_new, n = re.subn(r"const raw = \[.*?\];", raw_js, html, count=1, flags=re.DOTALL)
    if n == 0:
        return False
    # Assure la présence d'une balise meta charset UTF-8 en tête du fragment
    # (sinon le navigateur peut interpréter les accents en windows-1252).
    if '<meta charset' not in html_new[:200]:
        html_new = '<meta charset="UTF-8">\n' + html_new
    NETWORK_PATH.write_text(html_new, encoding="utf-8")
    return True


def main():
    # Créer le dossier output s'il n'existe pas
    OUTPUT_DIR.mkdir(exist_ok=True)

    entries, types_criteres, template = load_data()
    print(f"Chargé : {len(entries)} entrées")

    html = generate_html(entries, types_criteres, template)

    with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
        f.write(html)

    print(f"✓ Généré : {OUTPUT_PATH}")

    if update_network_data(entries):
        print(f"✓ Mis à jour : {NETWORK_PATH}")

    # Copier dans docs/ pour GitHub Pages
    import shutil
    docs_dir = ROOT_DIR / "docs"
    docs_dir.mkdir(exist_ok=True)
    shutil.copy2(OUTPUT_PATH, docs_dir / "index.html")
    # Corriger le chemin CSS pour docs/
    idx = (docs_dir / "index.html").read_text(encoding="utf-8")
    idx = idx.replace("../templates/style.css", "style.css")
    idx = idx.replace("../templates/mobile.css", "mobile.css")
    (docs_dir / "index.html").write_text(idx, encoding="utf-8")
    shutil.copy2(TEMPLATES_DIR / "style.css", docs_dir / "style.css")
    shutil.copy2(TEMPLATES_DIR / "mobile.css", docs_dir / "mobile.css")
    if NETWORK_PATH.exists():
        shutil.copy2(NETWORK_PATH, docs_dir / "tbs_free_network_v2.html")
    print(f"✓ docs/ mis à jour pour GitHub Pages")


if __name__ == "__main__":
    main()
