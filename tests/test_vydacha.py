"""Видача команд codices.py на штучній базі: реквізити, дослівний текст, номери статей, попередження про мову, вік і повноту.

Автор: В'ячеслав Плескач. 22.12.2026. Без мережі. Самоперевірка після аудиту практики: ці функції (картка, текст, акти,
порівняння, посилання на ЄСПЛ) не виконував жоден офлайн-тест, тож вада в них дала б хибний реквізит або цитату непомітно.
Схему баз створює zbir.py, дані вигадано.
"""
import contextlib
import csv
import datetime as dt
import importlib.util
import io
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

KORIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, KORIN)
import zbir  # noqa: E402

_s = importlib.util.spec_from_file_location("codices_vydacha", os.path.join(KORIN, "codices.py"))
C = importlib.util.module_from_spec(_s)
_s.loader.exec_module(C)

P = [  # id, код, держава, суд, палата, дата, номер, публікація, додано, повні тексти
    ("p1", "LAT-2019-1-003", "lat", "Constitutional Court", "En banc", "2019-04-30", "2018-08-03", "Latvijas <i>Vēstnesis</i>", "2026-12-14",
     [("eng", "lat/lat-1.htm"), ("lav", "lat/lat-1-lav.htm")]),
    ("p2", "EST-2010-2-007", "est", "Supreme Court", None, "2010-06-15", "3-4-1-1-10", None, "2026-12-20", [("lav", "est/x.htm")]),
    ("p3", "RUS-2008-2-002", "rus", "Constitutional Court RU", None, "2008-05-20", "6", None, "2026-12-20", []),
    ("p4", "ECH-2016-2-006", "ech", "European Court of Human Rights", "Grand Chamber", "2016-06-23", "20261/12", None, "2026-12-14", []),
]
T = [  # précis, мова, назва, headnote, summary, додаткове, посилання
    ("p1", "eng", "Case on <b>judges</b>", "Judges must be independent.", "I. The applicant judge.<br/>II. The Court held.", "Dissent: one.",
     "- LTU-2006-1-002;\n- RUS-2008-2-002;\n- Baka v. Hungary, no. 20261/12."),
    ("p1", "fra", "Affaire des juges", "Les juges doivent être indépendants.", "Résumé.", None, None),
    ("p2", "fra", "Affaire estonienne", "Rémunération des juges.", "Résumé estonien.", None, None),
    ("p3", "eng", "Judges case RU", "Judges RU.", "RU.", None, None),
    ("p4", "eng", "Baka v. Hungary", "Removal of a judge.", "GC.", None, None),
]
TEZ = [("4", None, 1, "Institutions", "", "Institutions", "", "", "Інституції", "Інституції"),
       ("4.7", "4", 2, "Judicial bodies", "", "Institutions - Judicial bodies", "", "", "Судові органи", "Інституції - Судові органи"),
       ("4.7.4", "4.7", 3, "Organisation", "", "Institutions - Judicial bodies - Organisation", "", "", "", ""),
       ("4.70", "4", 2, "Other", "", "Institutions - Other", "", "", "Інше", "Інституції - Інше")]
AKTY = [("a" * 36, "konstytutsiia", "lat", "Constitution (Satversme)", "2024-03-26", "1998", "eng", 3),
        ("b" * 36, "zakon", "lat", "Constitutional Court Law", "2023-01-10", None, "eng", 1),
        ("c" * 36, "konstytutsiia", "est", "Constitution de l'Estonie", "2022-02-02", None, "fra", 1),
        ("d" * 36, "konstytutsiia", "ukr", "Constitution of Ukraine", "2022-02-02", None, "eng", 1),
        ("e" * 36, "konstytutsiia", "rus", "Constitution RU", "2022-02-02", None, "eng", 1)]
V = [  # акт, вид, розділ, назва, текст, примітка, рубрики
    ("a" * 36, "rozdil", "", "Section 6 Courts", "", "Amended 1998", []),
    ("a" * 36, "stattia", "Section 6 Courts", "83.", "Judges shall be independent.", "", ["4.7.4"]),
    ("a" * 36, "stattia", "Section 6 Courts", "84.", "Judges are appointed by the Saeima.", "", ["4.70"]),
    ("a" * 36, "stattia", "Section 6 Courts", "8.", "Budget of the courts.", "", []),
    ("b" * 36, "stattia", "Chapter I", "Section 1", "The Court is independent.", "", ["4.7"]),
    ("c" * 36, "stattia", "Titre XIII", "Article 146", "La justice est indépendante.", "", ["4.7"]),
    ("d" * 36, "stattia", "", "Article 126", "Judges independent UA.", "", ["4.7"]),
    ("e" * 36, "stattia", "", "Article 120", "Judges independent RU.", "", ["4.7"])]
POVNYI = ("1. Перший рядок рішення.\n" + "вступ\n" * 60 + "7. A judge may not be dismissed for the content of a decision.\n8. Next point.\n"
          + "далі\n" * 60 + "19. A judge may not be dismissed without a hearing.\n" + "кінець\n" * 60)


class Vydacha(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        t = tempfile.TemporaryDirectory()
        cls.addClassCleanup(t.cleanup)
        cls.t = t.name
        con = sqlite3.connect(os.path.join(cls.t, "codices.sqlite"))
        con.executescript(zbir.SKHEMA)
        con.executemany("INSERT INTO krainy VALUES(?,?,?,?,?)", [("lat", "Latvia", "Lettonie", "Europe", 1), ("est", "Estonia", "Estonie", "Europe", 1),
                                                                ("ech", "European Court of Human Rights", "", "", 1), ("rus", "Russia", "", "Europe", 1)])
        con.executemany("INSERT INTO tezaurus VALUES(?,?,?,?,?,?,?,?,?,?)", TEZ)
        for i, kod, kr, sud, pal, data, nomer, publ, dod, povni in P:
            con.execute("INSERT INTO precis VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
                i, kod, kr, "", sud, pal, data, nomer, publ, "", "", dod, "https://codices.coe.int/p/" + i,
                json.dumps([{"mova": m, "shliakh": s} for m, s in povni])))
        for i, m, *x in T:
            rid = con.execute("INSERT INTO pereklad VALUES(?,?,?,?,?,?,?,'','')", (i, m, *x)).lastrowid
            con.execute("INSERT INTO poshuk(rowid, nazva, headnote, summary, pokazhchyk, tezaurus) VALUES(?,?,?,?,'','')", (rid, *x[:3]))
        con.executemany("INSERT INTO tezaurus_precis VALUES(?,?)", [("p1", "4.7.4"), ("p1", "4.70"), ("p2", "4.70"), ("p3", "4.7")])
        con.execute("INSERT INTO pokazhchyk VALUES('p1','eng',1,'Judge - independence')")
        con.executemany("INSERT INTO espl_posylannia VALUES(?,?,?,?,?,?,?)", [
            ("p1", "20261/12", "Baka v. Hungary", "2016-06-23", None, "blok", "r1"), ("p2", None, "Baka v. Hungary", None, None, "tekst", "r2"),
            ("p3", "20261/12", "Baka v. Hungary", None, None, "blok", "r3"), ("p4", "20261/12", "Baka v. Hungary", None, None, "blok", "r4"),
            ("p2", "21722/11", "Oleksandr Volkov v. Ukraine", None, None, "blok", "r5")])
        con.commit(); con.close()
        con = sqlite3.connect(os.path.join(cls.t, "codices_teksty.sqlite"))
        con.executescript("CREATE TABLE tekst(id INTEGER PRIMARY KEY, precis_id TEXT, kod TEXT, mova TEXT, shliakh TEXT, tekst TEXT);"
                          "CREATE VIRTUAL TABLE tekst_poshuk USING fts5(tekst, content='tekst', content_rowid='id', tokenize='unicode61 remove_diacritics 2');")
        for n, x in enumerate([("p1", "LAT-2019-1-003", "eng", "lat/lat-1.htm", POVNYI), ("p1", "LAT-2019-1-003", "fra", "lat/lat-1-fra.htm", "Le juge.")], 1):
            con.execute("INSERT INTO tekst VALUES(?,?,?,?,?,?)", (n, *x))
            con.execute("INSERT INTO tekst_poshuk(rowid, tekst) VALUES(?,?)", (n, x[4]))
        con.commit(); con.close()
        con = sqlite3.connect(os.path.join(cls.t, "codices_akty.sqlite"))
        con.executescript(zbir.SKHEMA_AKTY)
        for i, typ, kr, nazva, zm, rik, mova, n in AKTY:
            con.execute("INSERT INTO akt VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)", (i, typ, kr, nazva, "", 1, 1, zm, rik, mova, n, "https://codices.coe.int/a/" + i[0], mova))
        for n, (akt, vyd, rozdil, nazva, tekst, prym, rub) in enumerate(V, 1):
            con.execute("INSERT INTO vuzol VALUES(?,?,?,?,?,?,?,?,?,?,?)", (n, akt, f"v{n}", "", 1, n, vyd, rozdil, nazva, tekst, prym))
            con.execute("INSERT INTO vuzol_poshuk(rowid, nazva, tekst) VALUES(?,?,?)", (n, nazva, tekst))
            con.executemany("INSERT INTO vuzol_tezaurus VALUES(?,?)", [(n, k) for k in rub])
        con.commit(); con.close()

    def k(self, *argv, meta=None):
        """codices.py argv → (stdout, stderr); SystemExit з текстом — третім."""
        m = {"zibrano": dt.datetime.now(dt.timezone.utc).isoformat(), "precis": 4, "povnyi": True, "povnota": {}, **(meta or {})}
        out, err, kin = io.StringIO(), io.StringIO(), ""
        with patch.object(C, "KESH", self.t), patch.object(C, "onovyty", lambda **k: True), patch.object(C, "lok_meta", lambda: m), \
                patch.object(C, "onovyty_teksty", lambda: None), patch.object(C, "onovyty_akty", lambda: None), \
                patch.object(sys, "argv", ["codices.py", *argv]), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                C.main()
            except SystemExit as e:
                kin = str(e.code)
        return out.getvalue(), err.getvalue(), kin

    # --- précis
    def test_kartka_rekvizyty_i_tekst(self):
        for kod in ("LAT-2019-1-003", "lat-2019-1-003", "p1"):
            o, e, kin = self.k("kartka", kod)
            self.assertEqual(kin, "")
            self.assertTrue(o.startswith("LAT-2019-1-003 — Constitutional Court (Latvia), рішення від 30.04.2019 № 2018-08-03\n"
                                         "Склад/палата: En banc\nОфіційна публікація: Latvijas Vēstnesis\n"), o)
        for r in ("Назва (eng): Case on judges\n\nHeadnote:\nJudges must be independent.\n\nSummary:\nI. The applicant judge.\nII. The Court held.\n\n"
                  "Додаткова інформація:\nDissent: one.\n\nПерехресні посилання:\n- LTU-2006-1-002;\n- Baka v. Hungary, no. 20261/12.\n",
                  "  4.7.4 Institutions - Judicial bodies - Organisation\n  4.70 Інше (Institutions - Other)\n",
                  "  Baka v. Hungary, заява № 20261/12, 23.06.2016\n", "  Judge - independence\n",
                  "Повні тексти: eng: https://codices.coe.int/api/staticFiles/lat/lat-1.htm; lav: https://codices.coe.int/api/staticFiles/lat/lat-1-lav.htm\n",
                  "Сторінка précis: https://codices.coe.int/p/p1\n", "précis: 4."):
            self.assertIn(r, o)
        self.assertNotIn("RUS-2008", o)
        self.assertIn("Пропущено перехресних посилань на précis цих юрисдикцій: 1", e)
        o, _, _ = self.k("kartka", "LAT-2019-1-003", "--mova", "fra")
        self.assertIn("Headnote:\nLes juges doivent être indépendants.\n", o)
        self.assertNotIn("Judges must", o)
        o, _, _ = self.k("kartka", "EST-2010-2-007")
        self.assertIn("рішення від 15.06.2010 № 3-4-1-1-10\n", o)
        self.assertNotIn("Склад/палата", o)

    def test_kartka_vykliuchena_i_vidsutnia(self):
        for kod in ("RUS-2008-2-002", "p3"):
            self.assertEqual(self.k("kartka", kod)[::2], ("", C.VYKL_POVIDOMLENNIA))
        self.assertIn("У індексі немає LAT-1999-1-001", self.k("kartka", "LAT-1999-1-001")[2])

    def test_kartka_zi_statteiamy_konstytutsii(self):
        o, e, _ = self.k("kartka", "LAT-2019-1-003", "--akty")
        self.assertIn("за рубрикою тезауруса, не за посиланням у рішенні):\n  83. Judges shall be independent.\n  84. Judges are appointed by the Saeima.\n", o)
        self.assertNotIn("Budget", o)
        self.assertIn(C.ZASTEREZHENNIA_AKTY, e)

    def kody(self, *argv):
        o, e, kin = self.k("poshuk", *argv)
        return [r.split(" | ")[0] for r in o.split("\n") if " | № " in r], o, e + kin

    def test_poshuk_filtry(self):
        for argv, ochik in (((), ["LAT-2019-1-003", "ECH-2016-2-006", "EST-2010-2-007"]), (("--vid", "2016-06-23", "--do", "2016-06-23"), ["ECH-2016-2-006"]),
                            (("--krajina", "Latvia"), ["LAT-2019-1-003"]), (("--krajina", "rus,est"), ["EST-2010-2-007"]), (("--tezaurus", "4.7"), ["LAT-2019-1-003"]),
                            (("--tezaurus", "4.70"), ["LAT-2019-1-003", "EST-2010-2-007"]), (("--sud", "Supreme"), ["EST-2010-2-007"]),
                            (("--kontynent", "europe"), ["LAT-2019-1-003", "EST-2010-2-007"]), (("--pokazhchyk", "independence"), ["LAT-2019-1-003"]),
                            (("--espl", "20261/12"), ["LAT-2019-1-003", "ECH-2016-2-006"]), (("--limit", "1"), ["LAT-2019-1-003"]),
                            (("--tekst", "judges"), ["LAT-2019-1-003"]), (("--tekst", "juges", "--mova", "fra", "--vid", "2015"), ["LAT-2019-1-003"]),
                            (("--tekst", "independent", "--pole", "nazva"), []), (("--tekst", "dismissed", "--de", "povnyi"), ["LAT-2019-1-003"]),
                            (("--tekst", "dismissed", "--de", "povnyi", "--mova-tekstu", "fra"), [])):
            with self.subTest(argv):
                self.assertEqual(self.kody(*argv)[0], ochik)
        o, e = self.kody("--limit", "1")[1:]
        self.assertIn("LAT-2019-1-003 | 30.04.2019 | Constitutional Court | № 2018-08-03\n   Case on judges\n   тезаурус: 4.7.4; 4.70 | повні тексти: eng,lav | "
                      "https://codices.coe.int/p/p1\n", o)
        self.assertIn("Знайдено: 3, показано 1\n", e)
        self.assertEqual(self.k("poshuk", "--krajina", "rus")[2], C.VYKL_POVIDOMLENNIA)
        self.assertIn("припущення, без номера заяви) — 1", self.kody("--espl", "20261/12")[2])
        self.assertIn("Нуль збігів у текстах précis", self.kody("--tekst", '"judges independent must"')[2])
        self.assertIn(": 1 précis", self.kody("--tekst", '"judges independent must"')[2])
        self.assertIn("немає такого коду CODICES", self.k("poshuk", "--krajina", "xxx")[2])
        self.assertIn("рубрики «9.9» немає", self.k("poshuk", "--tezaurus", "9.9")[2])

    def test_reiestr_tsv(self):
        f = os.path.join(self.t, "nova", "r.tsv")
        self.k("poshuk", "--vyvid", f, "--limit", "1")
        with open(f, encoding="utf-8", newline="") as fh:
            r = list(csv.DictReader(fh, delimiter="\t"))
        self.assertEqual([x["kod"] for x in r], ["LAT-2019-1-003", "ECH-2016-2-006", "EST-2010-2-007"])     # --vyvid — усі, не --limit
        self.assertEqual({k: r[0][k] for k in ("data", "krajina", "sud", "nomer", "nazva", "headnote", "tezaurus", "rubryky", "espl", "povni_movy", "url")},
                         {"data": "2019-04-30", "krajina": "lat", "sud": "Constitutional Court", "nomer": "2018-08-03", "nazva": "Case on judges",
                          "headnote": "Judges must be independent.", "tezaurus": "4.7.4; 4.70", "rubryky": "4.7.4 Organisation; 4.70 Інше (Other)",
                          "espl": "20261/12", "povni_movy": "eng,lav", "url": "https://codices.coe.int/p/p1"})
        self.assertEqual(r[2]["nazva"], "Affaire estonienne")                                             # немає eng — мова, яка є

    def test_novi(self):
        o, e, _ = self.k("novi", "--z", "2026-12-15", meta={"pochatok_dodano": "2026-12-15"})
        self.assertIn("EST-2010-2-007", o)
        self.assertFalse("LAT-2019" in o or "RUS-2008" in o)
        self.assertIn("облік появи précis ведеться з 2026-12-15", e)
        self.assertNotIn("EST-2010-2-007", self.k("novi", "--z", "2026-12-15", "--do", "2026-12-20")[0])

    def test_tezaurus_i_krainy(self):
        o = self.k("tezaurus", "4")[0]
        self.assertEqual([r.split("précis: ")[1] for r in o.strip().split("\n")], ["2", "1", "1", "2"])   # без précis RUS; 4.7 не охоплює 4.70
        self.assertIn("4.70  Інституції - Інше (Other)", self.k("tezaurus", "інше")[0])
        self.assertIn("не знайдено", self.k("tezaurus", "zzz")[2])
        o = self.k("krainy")[0]
        self.assertIn("lat\tLatvia\tEurope\tprécis: 1\tостаннє рішення: 30.04.2019", o)
        self.assertNotIn("Russia", o)

    # --- ЄСПЛ
    def test_espl(self):
        o, e, _ = self.k("espl", "20261/12")
        self.assertIn("\nLatvia:\n  LAT-2019-1-003 | 30.04.2019 | Constitutional Court | № 2018-08-03\n     Case on judges\n     посилання: Baka v. Hungary "
                      "20261/12 (блок «Cross-references») | https://codices.coe.int/p/p1\n", o)
        self.assertIn("  EST-2010-2-007 | 15.06.2010 | Supreme Court | за назвою «Baka v. Hungary» | https://codices.coe.int/p/p2", o)
        self.assertFalse("RUS" in o or "ECH-2016" in o)
        self.assertIn("Précis, що посилаються: 1 (точні посилання — за номером заяви) (без précis самого ЄСПЛ", e)
        self.assertIn("ECH-2016-2-006", self.k("espl", "20261/12", "--z-espl")[0])
        o = self.k("espl", "--naichastishi")[0]
        self.assertIn("  1. Baka v. Hungary | заява № 20261/12 | précis: 1, юрисдикцій: 1", o)
        self.assertIn("Oleksandr Volkov v. Ukraine | заява № 21722/11", o)
        self.assertIn("LAT-2019-1-003", self.k("espl", "baka")[0])

    def test_espl_naichastishi_zvedennia(self):
        """Назва, номер і код CODICES зводяться в одну справу; код, поєднаний з номером лише в одному précis, не приписується."""
        f = os.path.join(self.t, "e.sqlite")
        shutil.copy(os.path.join(self.t, "codices.sqlite"), f)
        con = sqlite3.connect(f)
        con.executemany("INSERT INTO espl_posylannia VALUES(?,?,?,?,?,?,?)", [
            ("p1", "111/55", "First v. A", None, "ECH-2001-1-001", "blok", "x1"), ("p2", "111/55", "First v. A", None, "ECH-2001-1-001", "blok", "x2"), ("p2", None, "First v. A", None,
             "ECH-2001-1-001", "blok", "x3"), ("p1", "222/10", "Second v. B", None, "ECH-2002-2-002", "blok", "x4"), ("p2", "222/10", "Second v. B", None, None, "blok", "x5"),
            ("p2", "333/09", "Second v. B", None, None, "blok", "x5")])
        con.commit(); con.close()
        t = os.path.join(self.t, "n.tsv")
        with patch.object(C, "f_db", lambda: f):
            o = self.k("espl", "--naichastishi")[0]
            self.k("espl", "--naichastishi", "--vyvid", t)
        self.assertIn(" First v. A | заява № 111/55 | ECH-2001-1-001 | précis: 2, юрисдикцій: 2\n", o)
        self.assertIn(" Second v. B | заява № 333/09, 222/10 | précis: 2, юрисдикцій: 2\n".replace("333/09, 222/10", "222/10, 333/09"), o)
        self.assertNotIn("ECH-2002-2-002", o)
        with open(t, encoding="utf-8", newline="") as fh:
            r = {x["sprava"]: x for x in csv.DictReader(fh, delimiter="\t")}
        self.assertEqual({k: r["First v. A"][k] for k in ("nomery", "kody_codices", "precis", "yurysdyktsii")}, {"nomery": "111/55", "kody_codices": "ECH-2001-1-001", "precis": "2", "yurysdyktsii": "2"})

    def test_reiestr_xlsx(self):
        try:
            import openpyxl
        except ImportError:
            self.skipTest("немає openpyxl")
        f = os.path.join(self.t, "r.xlsx")
        self.k("poshuk", "--vyvid", f)
        wb = openpyxl.load_workbook(f)
        r = [[c.value for c in x] for x in wb.worksheets[0].iter_rows()]
        d = [dict(zip(r[0], x)) for x in r[1:]]
        self.assertEqual([(x["kod"], x["data"], x["nomer"], x["url"]) for x in d], [("LAT-2019-1-003", "2019-04-30", "2018-08-03", "https://codices.coe.int/p/p1"),
                         ("ECH-2016-2-006", "2016-06-23", "20261/12", "https://codices.coe.int/p/p4"), ("EST-2010-2-007", "2010-06-15", "3-4-1-1-10", "https://codices.coe.int/p/p2")])
        self.assertIn(C.DZHERELO, [c.value for x in wb.worksheets[1].iter_rows() for c in x])

    # --- повний текст
    def test_tekst_doslivno(self):
        zag = "LAT-2019-1-003 — Constitutional Court, рішення від 30.04.2019 № 2018-08-03; повний текст (eng): https://codices.coe.int/api/staticFiles/lat/lat-1.htm\n"
        o, e, _ = self.k("tekst", "LAT-2019-1-003")
        self.assertEqual(o, zag + "\n" + POVNYI + "\n")
        o, e, _ = self.k("tekst", "LAT-2019-1-003", "--shukaty", "may not be dismissed", "--kontekst", "20")
        self.assertTrue(o.startswith(zag))
        self.assertEqual([r.split("—\n")[1].strip().split("\n")[-1] for r in o.split("— фрагмент ")[1:]],
                         ["7. A judge may not be dismissed for the content of a decision.", "19. A judge may not be dismissed without a hearing."])
        self.assertIn("Збігів: 2, показано фрагментів: 2", e)
        self.assertNotIn("Точної фрази", e)
        o, e, _ = self.k("tekst", "LAT-2019-1-003", "--shukaty", "hearing dismissed", "--kontekst", "60")
        self.assertIn("це не цитата фрази", e)
        self.assertIn("19. A judge", o)
        f = os.path.join(self.t, "t.txt")
        self.k("tekst", "LAT-2019-1-003", "--mova", "fra", "--vyvid", f)
        with open(f, encoding="utf-8") as fh:
            self.assertEqual(fh.read().split("\n\n")[1], "Le juge.")

    def test_tekstu_nemaie(self):
        self.assertIn("Є іншими мовами: lav: https://codices.coe.int/api/staticFiles/est/x.htm", self.k("tekst", "EST-2010-2-007")[2])
        self.assertIn("На сайті повного тексту немає", self.k("tekst", "ECH-2016-2-006")[2])
        self.assertEqual(self.k("tekst", "RUS-2008-2-002")[2], C.VYKL_POVIDOMLENNIA)

    # --- конституції й закони
    def test_akt_stattia(self):
        for nomer, tekst in (("83", "Judges shall be independent."), ("Article 84", "Judges are appointed by the Saeima."), ("8", "Budget of the courts.")):
            o, e, _ = self.k("akt", "lat", "--stattia", nomer)
            self.assertTrue(o.startswith("Latvia — Constitution (Satversme) (конституція); у CODICES з 2024-03-26; зміни до: 1998; https://codices.coe.int/a/a\n"), o)
            self.assertEqual([r for r in o.split("\n")[2:4]], [nomer.split()[-1] + ".", tekst])
            self.assertEqual(o.count(". ") + o.count(".\n"), o.count(".\n"), "показано лише одну статтю")
        self.assertIn("   рубрики: 4.7.4 Organisation\n", self.k("akt", "lat", "--stattia", "83")[0])
        self.assertIn("Статті «99» у документі не знайдено", self.k("akt", "lat", "--stattia", "99")[2])
        o = self.k("akt", "lat")[0]
        self.assertIn("\n== Section 6 Courts ==  [Amended 1998]\n\n83.\nJudges shall", o)
        o = self.k("akt", "lat", "--shukaty", "saeima")[0]
        self.assertTrue("84." in o and "83." not in o)
        self.assertIn("Estonia — Constitution de l'Estonie (конституція, французькою — англійського перекладу в CODICES немає)", self.k("akt", "est")[0])
        self.assertIn("Constitutional Court Law (закон)", self.k("akt", "lat", "--typ", "zakon")[0])

    def test_akt_ukr_i_vykliucheni(self):
        for kod in ("ukr", "d" * 36):
            o, e, kin = self.k("akt", kod)
            self.assertIn("npa-redaktsii", e + kin)
            self.assertFalse(o or not kin)
        for kod in ("rus", "e" * 36):
            o, _, kin = self.k("akt", kod)
            self.assertFalse(o or not kin)
        self.assertIn("немає", self.k("akt", "f" * 36)[2])
        o, e, _ = self.k("poshuk", "--de", "akty", "--tekst", "independent", "--krajina", "rus,lat")   # про пропущені юрисдикції сказано
        self.assertTrue(C.VYKL_POVIDOMLENNIA in e and "83." in o and "Article 1" not in o, e)
        e = self.k("poshuk", "--de", "akty", "--tekst", "independent", "--krajina", "lat")[1]
        self.assertFalse(C.VYKL_POVIDOMLENNIA in e or "Україну" in e)

    def test_akt_u_fail(self):
        f, g = os.path.join(self.t, "a.txt"), os.path.join(self.t, "a.tsv")
        self.k("akt", "lat", "--vyvid", f)
        with open(f, encoding="utf-8") as fh:
            t = fh.read()
        self.assertIn("\nSection 6 Courts\n\n83. Judges shall be independent.\n84. Judges are appointed by the Saeima.\n", t)
        self.assertIn(C.ZASTEREZHENNIA_AKTY, t)
        self.assertTrue(t.startswith("Latvia — Constitution (Satversme) (конституція); у CODICES з 2024-03-26; зміни до: 1998; https://codices.coe.int/a/a\n\n"))
        self.k("akt", "lat", "--vyvid", g)
        with open(g, encoding="utf-8", newline="") as fh:
            r = [x for x in csv.DictReader(fh, delimiter="\t") if x["stattia"] == "83."]
        self.assertEqual([(x["derzhava"], x["typ"], x["akt"], x["rozdil"], x["tekst"], x["mova"], x["zminy_do"]) for x in r],
                         [("Latvia", "конституція", "Constitution (Satversme)", "Section 6 Courts", "Judges shall be independent.", "eng", "1998")])

    def test_porivniannia_i_poshuk_v_aktakh(self):
        o, e, _ = self.k("porivniannia", "--tezaurus", "4.7", "--tekst", "saeima")
        self.assertIn("\nEstonia (est):\n  конституція (французькою): Constitution de l'Estonie | Article 146 | розділ: Titre XIII\n     La justice est indépendante.\n"
                      "     рубрики: 4.7 Судові органи (Judicial bodies)\n     у CODICES з 2022-02-02; зміни до: не позначено | https://codices.coe.int/a/c\n", o)
        self.assertEqual([r.split(" | ")[1] for r in o.split("\n") if ": Const" in r], ["Article 146", "83.", "84.", "Section 1"])
        self.assertIn("держав 2, статей 4; за рубрикою 3, лише за текстом 1", e)
        self.assertIn("потрібен --tezaurus, --tekst", self.k("porivniannia")[2])
        o, e, _ = self.k("poshuk", "--de", "akty", "--tekst", "independent")
        self.assertIn("83.", o)
        self.assertNotIn(" UA.", o + e)
        self.assertNotIn(" RU.", o + e)
        self.assertIn("Знайдено статей: 2; держав: 1", e)
        o = self.k("akty")[0]
        self.assertIn("lat\tLatvia\tконституція\tConstitution (Satversme)\tстатей: 3\tу CODICES з 2024-03-26\tзміни до: 1998\t" + "a" * 36, o)

    # --- вік і повнота
    def test_staryi_i_nepovnyi_indeks(self):
        davno = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=11, hours=1)).isoformat()
        self.assertIn("УВАГА: індекс старший за 10 днів (зібрано " + davno[:10], self.k("krainy", meta={"zibrano": davno})[1])
        svizho = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=10, hours=1)).isoformat()
        self.assertNotIn("старший", self.k("krainy", meta={"zibrano": svizho})[1])
        self.assertIn("УВАГА: індекс неповний (бракує карток: 7; юрисдикцій: 5)", self.k("krainy", meta={"povnyi": False, "brakuie": 7, "yurysdyktsii": 5})[1])
        m = {"povnota": {"perelik": {"povne": False, "rozbizhnosti": {"lat": {"u_pereliku": 1, "lichylnyk_saitu": 2}}},
                         "teksty": {"naistarishyi": "2025-01-01", "zastarili": 4, "strok_dniv": 180}}}
        self.assertIn("перелік розходиться з лічильником сайту — lat: 1 з 2; найстаріший повний текст — 2025-01-01 (старших за 180 дн.: 4)", self.k("krainy", meta=m)[1])


class BezIndeksu(unittest.TestCase):
    def test_zupynka(self):
        """Немає ні індексу, ні мережі — зупинка, а не «Знайдено: 0»."""
        with tempfile.TemporaryDirectory() as t, patch.object(C, "KESH", t), patch.object(C, "onovyty", lambda **k: False), patch.object(sys, "argv", ["codices.py", "poshuk"]), \
                contextlib.redirect_stderr(io.StringIO()), self.assertRaisesRegex(SystemExit, "Індексу немає"):
            C.main()


if __name__ == "__main__":
    unittest.main()
