"""Офлайн-тести побудови БД конституцій і законів (codices_akty.sqlite) без мережі.

Автор: В'ячеслав Плескач
Запуск: python3 -I -m unittest discover -s tests -p "test_*.py"
"""
import gzip
import json
import os
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

import zbir  # noqa: E402

KONST = {
    "constitutionId": "c1", "country": "lat", "version": 1, "isLastVersion": True, "validityDate": "2024-03-26T16:47:33",
    "languages": ["eng", "fra"],
    "constitutionTranslations": {"eng": {"title": "Constitution (Satversme)", "titleNote": ""}},
    "nodes": [{"order": 1, "children": [], "constitutionStructure": {
        "constitutionNodeId": "s6",
        "constitutionStructureTranslations": {"eng": {"title": "Section 6 Courts", "note": "Amended on 15 October 1998", "text": ""}},
        "constitutionArticles": [
            {"id": "a83", "order": 1, "thesaurus": [{"indexNumber": "5.3.13.14"}],
             "constitutionArticleTranslations": {"eng": {"title": "83.", "text": "Judges shall be independent.", "note": ""},
                                                 "fra": {"title": "83.", "text": "Les juges sont indépendants.", "note": ""}}},
            {"id": "a84", "order": 2, "thesaurus": [],
             "constitutionArticleTranslations": {"fra": {"title": "84.", "text": "Seulement en français."}}}]}}]}
KONST_FRA = {"constitutionId": "c2", "country": "lux", "version": 1, "isLastVersion": True, "validityDate": "2024-01-04",
             "languages": ["fra"], "constitutionTranslations": {"fra": {"title": "Constitution du Luxembourg"}},
             "nodes": [{"order": 1, "children": [], "constitutionStructure": {
                 "constitutionNodeId": "x", "constitutionStructureTranslations": {"fra": {"title": "Chapitre I"}},
                 "constitutionArticles": [{"id": "l1", "order": 1, "constitutionArticleTranslations": {
                     "fra": {"title": "Art. 1", "text": "Texte"}}}]}}]}
ZAKON = {"id": "z1", "country": "lat", "languages": ["eng"],
         "lawTranslations": {"eng": {"title": "Constitutional Court Law", "note": "As amended on 2019"}},
         "lawStructures": [
             {"id": "p1", "parentId": None, "index": 1, "order": 0, "level": 0,
              "lawStructureTranslations": {"eng": {"title": "Chapter I", "text": ""}}},
             {"id": "p2", "parentId": "p1", "index": 2, "order": 0, "level": 0,
              "lawStructureTranslations": {"eng": {"title": "Section 1", "text": "The Court is independent."}}}]}


class PobudovaAktiv(unittest.TestCase):
    def test_bd_aktiv(self):
        with tempfile.TemporaryDirectory() as t:
            kesh, vykhid = os.path.join(t, "kesh"), os.path.join(t, "vykhid")
            for d in (KONST, KONST_FRA):
                f = zbir.shliakh_aktu(kesh, d["constitutionId"])
                os.makedirs(os.path.dirname(f), exist_ok=True)
                with gzip.open(f, "wt", encoding="utf-8") as fo:
                    json.dump(d, fo)
            m = zbir.pobuduvaty_akty(kesh, vykhid, [KONST, KONST_FRA], [ZAKON])
            self.assertEqual((m["konstytutsii"], m["zakony"], m["statei"]), (2, 1, 3))
            # конституція лише французькою — береться французькою; у документі з англійською французькі статті не беруться
            self.assertEqual(len(m["fra"]), 1)
            con = sqlite3.connect(os.path.join(vykhid, "codices_akty.sqlite"))
            r = con.execute("SELECT nazva, tekst, rozdil FROM vuzol WHERE vyd = 'stattia' AND akt_id = 'c1'").fetchall()
            self.assertEqual(r, [("83.", "Judges shall be independent.", "Section 6 Courts")])
            self.assertEqual(con.execute("SELECT kod FROM vuzol_tezaurus").fetchall(), [("5.3.13.14",)])
            self.assertEqual(con.execute("SELECT rik_zmin, zmineno, url FROM akt WHERE id = 'c1'").fetchone(),
                             ("1998", "2024-03-26", "https://codices.coe.int/codices/documents/constitution/c1"))
            self.assertEqual(con.execute("SELECT rozdil FROM vuzol WHERE vuzol_id = 'p2'").fetchone(), ("Chapter I",))
            self.assertEqual(con.execute("SELECT mova FROM akt ORDER BY id").fetchall(), [("eng",), ("fra",), ("eng",)])
            self.assertEqual(con.execute("SELECT count(*) FROM vuzol WHERE tekst LIKE 'Seulement%'").fetchone()[0], 0)
            n = con.execute("SELECT count(*) FROM vuzol_poshuk WHERE vuzol_poshuk MATCH 'independent'").fetchone()[0]
            self.assertEqual(n, 2)


if __name__ == "__main__":
    unittest.main()
