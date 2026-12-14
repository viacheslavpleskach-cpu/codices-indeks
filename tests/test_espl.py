"""Офлайн-тести розбору посилань précis на справи ЄСПЛ, запасних мов повних текстів і українського тезауруса.

Автор: В'ячеслав Плескач
Запуск: python3 -I -m unittest discover -s tests -p "test_*.py"
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

import zbir  # noqa: E402


def blok(t):
    return [(z[0], z[1], z[2], z[3], z[4]) for z in zbir.espl_z_bloku(t)]


class BlokCrossReferences(unittest.TestCase):
    def test_typovyi_riadok(self):
        r = blok("European Court of Human Rights:<br>- <I>Haas v. Switzerland</I>, no. 31322/07, 20.01.2011;")
        self.assertEqual(r, [("31322/07", "Haas v. Switzerland", "2011-01-20", None, "blok")])

    def test_kilka_nomeriv_i_and_koma(self):
        r = blok("European Court of Human Rights:\n- Vinter and Others v. the United Kingdom, nos. 66069/09, 130/10 and, "
                 "3896/10, 09.07.2013;")
        self.assertEqual([x[0] for x in r], ["66069/09", "130/10", "3896/10"])
        self.assertTrue(all(x[1] == "Vinter and Others v. the United Kingdom" for x in r))

    def test_kod_ech_i_prodovzhennia_riadka(self):
        r = blok("European Court of Human Rights:\n- <I>Pellegrin v. France</I>, no. 28541/95, 08.12.1999;\n"
                 "Bulletin 1999/3 [ECH-1999-3-009].")
        self.assertEqual(r, [("28541/95", "Pellegrin v. France", "1999-12-08", "ECH-1999-3-009", "blok")])

    def test_kod_pislia_kraphy_z_komoiu(self):
        r = blok("European Court of Human Rights:\n– Klass and others v. Germany, no. 5029/71, 06.09.1978, Vol. 28, Series A; "
                 "Special Bulletin ? Leading cases ECHR [ECH-1978-S-004].")
        self.assertEqual(r, [("5029/71", "Klass and others v. Germany", "1978-09-06", "ECH-1978-S-004", "blok")])

    def test_rik_chotyrma_tsyframy(self):
        r = blok("European Court of Human Rights:\n- Segerstedt-Wiberg and others v. Sweden, no. 62332/2000, 06.06.2006;")
        self.assertEqual(r[0][0], "62332/00")

    def test_bez_nomera_sudzhennia_z_datoiu(self):
        r = blok("European Court of Human Rights:\n  Judgment of 19.06.2001 in case of Zwierzynski v. Poland, Reports 2001-VI.")
        self.assertEqual(r, [(None, "Zwierzynski v. Poland", "2001-06-19", None, "blok")])

    def test_zagolovok_bez_dvokrapky_i_kinets_bloku(self):
        t = ("European Court of Human Rights\n- Denisov v. Ukraine, no.76639/11, 25/09/2018;\n"
             "Court of Justice of the European Union\n- C-377/98, Kingdom of the Netherlands v. European Parliament, 09.10.2001.")
        r = blok(t)
        self.assertEqual([x[0] for x in r], ["76639/11"])

    def test_inshyi_blok_ne_espl(self):
        r = blok("Constitutional Court:\n- no. 15-rp/2004, 02.11.2004;\nSupreme Court:\n- Smith v. Jones, no. 123/04;")
        self.assertEqual(r, [])

    def test_vilnyi_riadok_iz_zhadkoiu_espl(self):
        r = blok("- European Court of Human Rights, Devlin v. United Kingdom, Decision no. 29545/95, dated 30.10.2001.")
        self.assertEqual(r, [("29545/95", "Devlin v. United Kingdom", "2001-10-30", None, "tekst")])

    def test_stattia_konventsii_ne_sud(self):
        # «Article 9 ECHR» — це Конвенція; справи Верховного суду США — не ЄСПЛ
        r = blok("The Court cited: Article 9 ECHR; United States v. Lee, 455 U.S. 252; Braunfeld v. Brown, 366 U.S. 599.")
        self.assertEqual(r, [])


class VilnyiTekst(unittest.TestCase):
    def test_dvi_spravy_v_odnomu_rechenni(self):
        t = ("The Court referred to Rotaru v. Romania [GC], no. 28341/95, paragraph 46, ECHR 2000-V; and Weber and Saravia "
             "v. Germany (dec.), no. 54934/00 of the European Court of Human Rights.")
        r = {z[0]: z[1] for z in zbir.espl_z_tekstu(t)}
        self.assertEqual(r, {"28341/95": "Rotaru v. Romania", "54934/00": "Weber and Saravia v. Germany"})

    def test_nomer_visnyka_ne_zaiava(self):
        t = ("The Court considered Article 8 of the Convention for the Protection of Human Rights (Narodne novine, nos. 18/97, "
             "6/99) and the case-law of the European Court of Human Rights in Application no. 43447/98.")
        self.assertEqual([z[0] for z in zbir.espl_z_tekstu(t)], ["43447/98"])

    def test_rehlament_ies_ne_zaiava(self):
        t = ("The European Court of Human Rights has held so; see also Regulation (EEC) no. 1612/68 of the Council.")
        self.assertEqual(zbir.espl_z_tekstu(t), [])


class ZapasniMovy(unittest.TestCase):
    def setUp(self):
        self._chytaty = zbir.chytaty_kartku
        kartky = {
            "a": {"referenceCode": "FRA-1", "fullTexts": [{"fullTextTranslations": {"fra": {"filePath": "fra\\FRA\\a.htm"}}}]},
            "b": {"referenceCode": "BEL-1", "fullTexts": [{"fullTextTranslations": {"fra": {"filePath": "fra/bel/b.htm"},
                                                                                   "eng": {"filePath": "eng/bel/b.htm"}}}]},
        }
        zbir.chytaty_kartku = lambda kesh, pid: kartky.get(pid)

    def tearDown(self):
        zbir.chytaty_kartku = self._chytaty

    def test_fra_lyshe_koly_inshoi_movy_nemaie(self):
        z = zbir.tekst_zapysy("k", ["a", "b"], ["eng", "ukr"], ["fra"])
        self.assertEqual(z, [("a", "FRA-1", "fra", "fra/fra/a.htm"), ("b", "BEL-1", "eng", "eng/bel/b.htm")])

    def test_dekoduvannia_fra_1252(self):
        b = '<p>Décision n° 2026 – la loi précitée, œuvre, façon</p>'.encode("cp1252")
        self.assertEqual(zbir.tekst_z_html(zbir.dekoduvaty(b, "fra")), "Décision n° 2026 – la loi précitée, œuvre, façon")


class TezaurusUkr(unittest.TestCase):
    def test_usi_rubryky_maiut_pereklad(self):
        ukr = zbir.tezaurus_ukr()
        self.assertGreaterEqual(len(ukr), 807)
        self.assertEqual(ukr["4.7.4.1.6.2"], "Дисциплінарна відповідальність")

    def test_shliakh_ukr(self):
        derevo = [{"indexNumber": "4", "level": 1, "thesaurusTranslations": {"eng": {"text": "Institutions"}},
                   "children": [{"indexNumber": "4.7", "level": 2, "thesaurusTranslations": {"eng": {"text": "Judicial bodies"}},
                                 "children": []}]}]
        v = zbir.tezaurus_vuzly(derevo, {"4": "Інституції", "4.7": "Судові органи"})
        self.assertEqual(v[1][8:], ("Судові органи", "Інституції - Судові органи"))


if __name__ == "__main__":
    unittest.main()
