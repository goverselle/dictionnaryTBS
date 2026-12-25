#!/usr/bin/env python3
"""Tests des deux notations de quasi-bloc, x (y) et (x) y (Carel, Parler, pp. 41-46).

Lancer : python3 tests/test_quasiblocs.py
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from qb_parse import split_quasibloc, join_quasibloc, LEFT, RIGHT  # noqa: E402
from chat import parse_aspect, parse_quasibloc  # noqa: E402
from extract_quasiblocs import build_quasibloc, collect_predicates_by_side  # noqa: E402
from migrate_quasiblocs_orientation import side_of, connector  # noqa: E402


class SplitTest(unittest.TestCase):
    def test_mot_a_gauche(self):
        self.assertEqual(split_quasibloc("NEG Y ÊTRE UTILE (NEG X ACHETER Y)"),
                         ("NEG Y ÊTRE UTILE", "NEG X ACHETER Y", LEFT))

    def test_mot_a_droite(self):
        self.assertEqual(split_quasibloc("(Y ÊTRE UTILE) X ACHETER Y"),
                         ("Y ÊTRE UTILE", "X ACHETER Y", RIGHT))

    def test_perf_a_gauche(self):
        self.assertEqual(split_quasibloc("PERF (X FAIRE Y) (NEG X FAIRE Y)"),
                         ("PERF (X FAIRE Y)", "NEG X FAIRE Y", LEFT))
        self.assertEqual(split_quasibloc("PERF(Z DONNER Y À X) (X DONNER Y À Z)"),
                         ("PERF(Z DONNER Y À X)", "X DONNER Y À Z", LEFT))

    def test_perf_dans_la_parenthese(self):
        self.assertEqual(split_quasibloc("(PERF (X MOURIR)) NEG X VIVRE"),
                         ("PERF (X MOURIR)", "NEG X VIVRE", RIGHT))
        self.assertEqual(split_quasibloc("X VIVRE (PERF (X MOURIR))"),
                         ("X VIVRE", "PERF (X MOURIR)", LEFT))

    def test_perf_seul_n_est_pas_un_quasibloc(self):
        self.assertIsNone(split_quasibloc("PERF (X FAIRE Y)"))
        self.assertIsNone(split_quasibloc("X FAIRE Y"))

    def test_aller_retour(self):
        for qb in ("X FAIRE Y (X AVOIR Y)", "(X FAIRE Y) X AVOIR Y", "(PERF (X MOURIR)) NEG X VIVRE"):
            x, y, form = split_quasibloc(qb)
            self.assertEqual(join_quasibloc(x, y, form), qb)

    def test_chat_lit_les_deux_formes(self):
        # antécédent et conséquent de x DC y, quelle que soit la forme
        self.assertEqual(parse_quasibloc("X FAIRE Y (X AVOIR Y)"), ("X FAIRE Y", "X AVOIR Y"))
        self.assertEqual(parse_quasibloc("(X FAIRE Y) X AVOIR Y"), ("X FAIRE Y", "X AVOIR Y"))
        self.assertEqual(parse_quasibloc("(*X* PASSER) *X* PRENDRE À Z"), ("X PASSER", "X PRENDRE À Z"))


class BuildTest(unittest.TestCase):
    def qb(self, aspect, side):
        return build_quasibloc(parse_aspect(aspect), aspect, side)

    def test_dc(self):
        self.assertEqual(self.qb("Y ÊTRE UTILE DC X ACHETER Y", "L"), "Y ÊTRE UTILE (X ACHETER Y)")
        self.assertEqual(self.qb("Y ÊTRE UTILE DC X ACHETER Y", "R"), "(Y ÊTRE UTILE) X ACHETER Y")

    def test_pt(self):
        self.assertEqual(self.qb("Y ÊTRE UTILE PT X ACHETER Y", "L"), "Y ÊTRE UTILE (NEG X ACHETER Y)")
        self.assertEqual(self.qb("Y ÊTRE UTILE PT X ACHETER Y", "R"), "(NEG Y ÊTRE UTILE) X ACHETER Y")

    def test_double_neg(self):
        self.assertEqual(self.qb("NEG Y ÊTRE GRAVE PT X S'INQUIÉTER DE Y", "R"),
                         "(Y ÊTRE GRAVE) X S'INQUIÉTER DE Y")
        self.assertEqual(self.qb("X VOULOIR Y PT NEG X AVOIR Y", "L"), "X VOULOIR Y (X AVOIR Y)")

    def test_perf(self):
        self.assertEqual(self.qb("PERF (X FAIRE) PT NEG X FAIRE", "R"), "(PERF (NEG X FAIRE)) NEG X FAIRE")
        self.assertEqual(self.qb("PERF (X FAIRE) PT NEG X FAIRE", "L"), "PERF (X FAIRE) (X FAIRE)")

    def test_cote_des_mots(self):
        self.assertEqual(collect_predicates_by_side(parse_aspect("X PAYER À Z DC X AVOIR Y")),
                         [("PAYER", "L"), ("AVOIR", "R")])


class MigrationTest(unittest.TestCase):
    def test_cote_du_mot(self):
        self.assertEqual(side_of("ACHETER", "Y ÊTRE UTILE", "X ACHETER Y"), "droite")
        self.assertEqual(side_of("UTILE", "NEG Y ÊTRE UTILE", "NEG X ACHETER Y"), "gauche")
        self.assertEqual(side_of("PAYER", "X VOULOIR AVOIR Y", "X DEVOIR PAYER W"), "droite")
        self.assertEqual(side_of("S'INQUIÉTER", "NEG Y ÊTRE GRAVE", "NEG X S'INQUIÉTER DE Y"), "droite")
        self.assertEqual(side_of("BESOIN", "Z AVOIR BESOIN DE Y", "X FAIRE Y POUR Z"), "gauche")
        self.assertEqual(side_of("SAVOIR", "PERF (X SAVOIR Y)", "X SAVOIR Y"), "deux")

    def test_connecteur(self):
        self.assertEqual(connector({"phrase": "…", "ea": "C'est grave, donc il s'inquiète."}), "donc")
        self.assertEqual(connector({"phrase": "…", "ea": "C'est grave, pourtant il ne s'inquiète pas."}), "pourtant")
        self.assertEqual(connector({"phrase": "…", "ea": "Si tu peux, tu dois."}), "autre")


if __name__ == "__main__":
    unittest.main(verbosity=1)
