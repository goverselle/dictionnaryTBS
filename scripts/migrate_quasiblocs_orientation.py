#!/usr/bin/env python3
"""
Migration des quasi-blocs externes vers la notation de Carel (Parler, pp. 41-46).

Le mot décrit est le segment fixe, hors parenthèse :
- ``x (y)`` : mot à gauche (converses ``x DC y`` / ``x PT NEG y``) ;
- ``(x) y`` : mot à droite (transposés ``x DC y`` / ``NEG x PT y``).

Pour chaque quasi-bloc ``x (y)`` d'une entrée :
- headword dans x seulement : rien ne change ;
- headword dans y seulement : réécrit en ``(x) y``. Les exemples en « donc »
  restent ; les exemples en « pourtant » (converses ``x pourtant NEG y``,
  qui n'illustrent plus le quasi-bloc) sont retirés du JSON et placés dans
  data/revue_quasiblocs.md, pour qu'on leur trouve un transposé ;
- headword dans les deux segments ou dans aucun : rien ne change, le cas
  est signalé.

Le fichier de revue liste aussi les quasi-blocs ``x (y)`` sans exemple en
« donc ».

Usage :
    python3 scripts/migrate_quasiblocs_orientation.py          # dry-run
    python3 scripts/migrate_quasiblocs_orientation.py --apply  # écriture
"""

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from qb_parse import split_quasibloc, join_quasibloc, LEFT, RIGHT  # noqa: E402
from extract_quasiblocs import segment_words, normalize_pronominal  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DICT_PATH = ROOT / "data" / "dictionnaire.json"
REVIEW_PATH = ROOT / "data" / "revue_quasiblocs.md"


def connector(ex: dict) -> str:
    """« donc », « pourtant » ou « autre », d'après l'ea (à défaut, la phrase)."""
    for text in (ex.get("ea", ""), ex.get("phrase", "")):
        t = text.lower()
        if re.search(r"\bpourtant\b", t):
            return "pourtant"
        if re.search(r"\bdonc\b", t):
            return "donc"
    return "autre"


def side_of(headword: str, x: str, y: str) -> str:
    hw = normalize_pronominal(headword.upper())
    in_x, in_y = hw in segment_words(x), hw in segment_words(y)
    if in_x and in_y:
        return "deux"
    if in_x:
        return "gauche"
    if in_y:
        return "droite"
    return "aucun"


def migrate(entries):
    rewritten, moved, ambiguous, unparsed, no_donc = [], [], [], [], []
    for e in entries:
        hw = e["headword"]
        for item in e.get("signification", {}).get("externe", []) or []:
            qb = item.get("quasibloc", "")
            parsed = split_quasibloc(qb)
            if not parsed:
                unparsed.append((hw, qb))
                continue
            x, y, form = parsed
            if form == RIGHT:
                continue
            side = side_of(hw, x, y)
            if side in ("deux", "aucun"):
                ambiguous.append((hw, qb, side))
            if side != "droite":
                if not any(connector(ex) == "donc" for ex in item.get("exemples", [])):
                    no_donc.append((hw, qb, item.get("exemples", [])))
                continue
            new_qb = join_quasibloc(x, y, RIGHT)
            keep, out = [], []
            for ex in item.get("exemples", []):
                (out if connector(ex) == "pourtant" else keep).append(ex)
            item["quasibloc"] = new_qb
            item["exemples"] = keep
            rewritten.append((hw, qb, new_qb, keep))
            for ex in out:
                moved.append((hw, new_qb, ex))
    return rewritten, moved, ambiguous, unparsed, no_donc


def review_md(rewritten, moved, no_donc) -> str:
    md = ["# Revue des quasi-blocs (notation de Carel)\n",
          "Rien de ce fichier n'est dans le JSON tant que ce n'est pas validé.\n"]
    md.append(f"\n## 1. Exemples en « pourtant » retirés des quasi-blocs réécrits en (x) y ({len(moved)})\n")
    md.append("Ce sont des converses (x pourtant NEG y). Un transposé (NEG x pourtant y) est proposé à côté.\n")
    for hw, qb, ex in moved:
        md.append(f"\n### {hw} — {qb}\n")
        md.append(f"- retiré : « {ex.get('phrase', '')} » → ea « {ex.get('ea', '')} »\n")
        md.append("- proposition (transposé) : à rédiger\n")
    md.append(f"\n## 2. Quasi-blocs réécrits restés sans exemple ({sum(1 for r in rewritten if not r[3])})\n")
    for hw, _old, new, keep in rewritten:
        if not keep:
            md.append(f"- {hw} — {new}\n")
    md.append(f"\n## 3. Quasi-blocs x (y) sans exemple en « donc » ({len(no_donc)})\n")
    md.append("À vérifier : la parenthèse contient-elle bien ce qui suit DC ?\n")
    for hw, qb, exs in no_donc:
        md.append(f"\n- **{hw}** — {qb}\n")
        for ex in exs:
            md.append(f"  - « {ex.get('phrase', '')} » → ea « {ex.get('ea', '')} »\n")
        if not exs:
            md.append("  - (aucun exemple)\n")
    return "".join(md)


def main(apply: bool) -> int:
    entries = json.loads(DICT_PATH.read_text(encoding="utf-8"))
    rewritten, moved, ambiguous, unparsed, no_donc = migrate(entries)
    print(f"Quasi-blocs réécrits en (x) y : {len(rewritten)}")
    for hw, old, new, _keep in rewritten:
        print(f"  {hw:22} {old}  →  {new}")
    print(f"\nExemples en « pourtant » déplacés vers la revue : {len(moved)}")
    print(f"\nCas ambigus (mot dans les deux segments ou dans aucun) : {len(ambiguous)}")
    for hw, qb, side in ambiguous:
        print(f"  [{side}] {hw:22} {qb}")
    print(f"\nQuasi-blocs illisibles : {len(unparsed)}")
    for hw, qb in unparsed:
        print(f"  {hw:22} {qb!r}")
    print(f"\nQuasi-blocs x (y) sans exemple en « donc » : {len(no_donc)}")
    if apply:
        tmp = DICT_PATH.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(entries, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(DICT_PATH)
        REVIEW_PATH.write_text(review_md(rewritten, moved, no_donc), encoding="utf-8")
        print(f"\n✓ Écrit : {DICT_PATH}\n✓ Revue : {REVIEW_PATH}")
    else:
        print("\n(dry-run — ajoute --apply pour écrire)")
    return 0


if __name__ == "__main__":
    sys.exit(main("--apply" in sys.argv))
