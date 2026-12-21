"""Команда tekst: мова, якої немає; повідомлення про місця; «İ» не зсуває фрагмент; рядок про повноту (codices.py 1.7.1).

Автор: В'ячеслав Плескач. 21.12.2026. Без мережі: штучні бази індексу й текстів.
"""
import contextlib
import importlib.util
import io
import os
import sqlite3
import types
import unittest
from unittest.mock import patch

KORIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_s = importlib.util.spec_from_file_location("codices_tekst", os.path.join(KORIN, "codices.py"))
codices = importlib.util.module_from_spec(_s)
_s.loader.exec_module(codices)

TR = "İ" * 30 + "\n" + "вступ\n" * 40 + "The İstanbul judge was dismissed.\n" + "кінець\n" * 40


class Tekst(unittest.TestCase):
    def zapusk(self, teksty, mova=None, shukaty=None, kontekst=5):
        con = sqlite3.connect(":memory:")
        con.row_factory = sqlite3.Row
        con.execute("ATTACH DATABASE ':memory:' AS t")
        con.execute("CREATE TABLE t.tekst(id INTEGER PRIMARY KEY, precis_id TEXT, kod TEXT, mova TEXT, shliakh TEXT, tekst TEXT)")
        for m, x in teksty.items():
            con.execute("INSERT INTO t.tekst(precis_id, kod, mova, shliakh, tekst) VALUES ('p','FRA-1',?,'f',?)", (m, x))
        p = {"id": "p", "kod": "FRA-1", "krajina": "fra", "sud": "Суд", "data": "2026-02-18", "nomer": "1", "povni_teksty": "[]"}
        a = types.SimpleNamespace(kod="FRA-1", mova=mova, shukaty=shukaty, kontekst=kontekst, vyvid=None)
        out, err = io.StringIO(), io.StringIO()
        with patch.object(codices, "zjednannia", lambda: (con, {})), patch.object(codices, "znaity", lambda c, k: p), \
                patch.object(codices, "pryiednaty_teksty", lambda c: None), contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(err):
            codices.k_tekst(a)
        return out.getvalue(), err.getvalue()

    def test_movy_nemaie(self):
        out, err = self.zapusk({"fra": "Le juge"}, mova="eng")
        self.assertIn("повний текст (fra)", out)
        self.assertIn("тексту мовою «eng» для FRA-1 в індексі немає", out + err)

    def test_mova_ie(self):
        out, err = self.zapusk({"eng": "The judge", "fra": "Le juge"}, mova="eng")
        self.assertIn("The judge", out)
        self.assertNotIn("УВАГА", out + err)

    def test_nema_zbihiv_bez_superechnosti(self):
        out, err = self.zapusk({"fra": "Le juge"}, shukaty="indépendance")
        self.assertIn("не знайдено", out)
        self.assertNotIn("показано місця", out + err)

    def test_slova_poruch(self):
        out, err = self.zapusk({"eng": "judge was dismissed"}, shukaty="dismissed judge", kontekst=50)
        self.assertIn("показано місця", out + err)
        self.assertIn("judge was dismissed", out)

    def test_turetska_i(self):
        out, _ = self.zapusk({"eng": TR}, shukaty="istanbul judge")
        self.assertIn("The İstanbul judge was dismissed.", out)
        out, _ = self.zapusk({"eng": TR}, shukaty="was dismissed")
        self.assertIn("The İstanbul judge was dismissed.", out)

    def test_povnota_bez_zaivoho_znaka(self):
        err = io.StringIO()
        m = {"povnyi": True, "povnota": {"kartky": {"naistarisha_perevirka": "2026-12-14"}}}
        with patch.object(codices, "onovyty", lambda **k: True), patch.object(codices, "lok_meta", lambda: m), \
                patch.object(codices, "f_db", lambda: ":memory:"), patch.object(codices.sqlite3, "connect", lambda *a, **k: sqlite3.Connection(":memory:")), \
                contextlib.redirect_stderr(err), contextlib.redirect_stdout(err):
            codices.zjednannia()
        self.assertIn("Увага щодо повноти: найстаріша", err.getvalue())

    def test_indeks_zipsovana_baza(self):
        out = io.StringIO()
        for tsilyi in (False, True):
            with patch.object(codices, "onovyty", lambda **k: tsilyi), patch.object(codices, "lok_meta", lambda: {"zibrano": "2026-12-20"}), \
                    contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                if tsilyi:
                    codices.k_indeks(types.SimpleNamespace(onovyty=False))
                else:
                    with self.assertRaises(SystemExit):
                        codices.k_indeks(types.SimpleNamespace(onovyty=False))
                    self.assertEqual(out.getvalue(), "")
        self.assertIn("Індекс CODICES: зібрано 2026-12-20", out.getvalue())


if __name__ == "__main__":
    unittest.main()
