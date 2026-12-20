"""Аудит «Судова практика у документах ВРП», етап 4 (20.12.2026): № 22, 23, 32, 33, 34 у codices-indeks.

Критерії закриття — рецензія раунду 2 (розд. 2). Офлайн: мережу, час і сон підмінено.
Автор: В'ячеслав Плескач
Запуск: python3 -I -m unittest discover -s tests -p "test_*.py"
"""
import contextlib
import gzip
import hashlib
import io
import json
import lzma
import os
import shutil
import sqlite3
import sys
import tempfile
import time
import types
import unittest
import urllib.error
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

import codices  # noqa: E402
import zbir  # noqa: E402


# ---------- № 22: повнота переліку, карток і текстів; текст за тим самим шляхом після зміни картки ----------
class Povnota22(unittest.TestCase):
    def setUp(self):
        self.kesh = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.kesh, ignore_errors=True)

    def kartka(self, pid, zmineno, shliakh="ger/ger-2010-1-001.htm"):
        f = zbir.shliakh_kartky(self.kesh, pid)
        os.makedirs(os.path.dirname(f), exist_ok=True)
        with gzip.open(f, "wt", encoding="utf-8") as fo:
            json.dump({"id": pid, "referenceCode": "GER-2010-1-001", "lastModifiedDate": zmineno,
                       "fullTexts": [{"fullTextTranslations": {"eng": {"filePath": shliakh}}}]}, fo)

    def tekst(self, sh, dniv_tomu=0):
        f = zbir.shliakh_tekstu(self.kesh, sh)
        os.makedirs(os.path.dirname(f), exist_ok=True)
        with gzip.open(f, "wb") as fo:
            fo.write(b"<html>old</html>")
        t = time.time() - dniv_tomu * 86400
        os.utime(f, (t, t))

    def test_zmina_kartky_za_tym_samym_shliakhom(self):
        self.kartka("a1", "2026-12-10T08:00:00")
        sh = "ger/ger-2010-1-001.htm"
        self.tekst(sh)
        zapysy = zbir.tekst_zapysy(self.kesh, ["a1"], ["eng"])
        tm = {sh: {"zavantazheno": "2026-01-02", "kartka_zmineno": "2026-01-01T00:00:00"}}
        self.assertEqual(zbir.teksty_do_onovlennia(self.kesh, zapysy, tm), [sh])
        tm[sh]["kartka_zmineno"] = "2026-12-10T08:00:00"
        self.assertEqual(zbir.teksty_do_onovlennia(self.kesh, zapysy, tm), [])

    def test_staryi_tekst_za_strokom(self):
        self.kartka("a1", "")
        sh = "ger/ger-2010-1-001.htm"
        self.tekst(sh, dniv_tomu=zbir.TEKST_STROK_DNIV + 5)
        zapysy = zbir.tekst_zapysy(self.kesh, ["a1"], ["eng"])
        self.assertEqual(zbir.teksty_do_onovlennia(self.kesh, zapysy, {}), [sh])

    def test_rozbizhnist_z_lichylnykom_saitu(self):
        p = zbir.povnota_zboru(ids_za_krainamy={"ger": ["a1", "a2"], "lat": ["b1"]}, lichylnyky={"ger": 3, "lat": 1},
                               brakuie_kartok=0, brakuie_tekstiv=0, kesh=self.kesh, vsi=["a1", "a2", "b1"],
                               teksty_meta={})
        self.assertFalse(p["perelik"]["povne"])
        self.assertEqual(p["perelik"]["rozbizhnosti"], {"ger": {"u_pereliku": 2, "lichylnyk_saitu": 3}})
        self.assertTrue(p["kartky"]["povne"])
        self.assertFalse(zbir.povnyi_indeks(p))

    def test_kliient_poperedzhaie(self):
        m = {"zibrano": "2026-12-19T00:00:00", "precis": 10, "povnyi": False,
             "povnota": {"perelik": {"povne": False, "rozbizhnosti": {"ger": {"u_pereliku": 2, "lichylnyk_saitu": 3}}},
                         "kartky": {"povne": True, "naistarisha_perevirka": "2026-09-01"},
                         "teksty": {"povne": True, "naistarishyi": "2025-01-01", "zastarili": 4}}}
        t = codices.povnota_tekst(m)
        self.assertIn("лічильник", t)
        self.assertIn("ger", t)
        self.assertIn("2026-09-01", t)


class ZbirMain22(unittest.TestCase):
    """zbir.main() на підміненому API (без мережі): перелік із розбіжністю, зміна картки — текст завантажується знову,
    meta.json → povnota; публікація (код 0) — бо всі картки й тексти зібрано, але povnyi = false."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.zminena = False
        self.teksty = []

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def api(self, shliakh, dani=None, sprob=4, syryi=False):
        if shliakh == "country":
            return [{"countryCode": "ger", "countryTranslation": {"eng": {"name": "Germany"}}, "continent": {}}]
        if shliakh == "thesaurus":
            return [{"indexNumber": "1", "children": [], "thesaurusTranslations": {"eng": {"text": "T"}}, "level": 1}]
        if shliakh == "search":
            if dani.get("Country") == "":
                return {"hasMoreChildren": False, "searchResult": [], "countryFilters": [{"code": "ger", "count": 2}]}
            return {"hasMoreChildren": False, "countryFilters": [],
                    "searchResult": [{"id": "a1", "type": "PRECIS", "title": "GER-2010-1-001"}]}
        if shliakh.startswith("precis/"):
            return {"id": "a1", "referenceCode": "GER-2010-1-001", "country": "ger", "decisionDate": "2010-01-01",
                    "precisTranslations": {"eng": {"title": "T", "headNote": "H", "summary": "S", "courtName": "C",
                                                   "decisionNumber": "1"}},
                    "thesaurus": [], "alphaIndex": [], "court": "c1",
                    "lastModifiedDate": "2026-12-10T08:00:00" if self.zminena else "2026-01-01T00:00:00",
                    "fullTexts": [{"fullTextTranslations": {"eng": {"filePath": "ger/a.htm"}}}]}
        if shliakh.startswith("staticFiles/"):
            self.teksty.append(shliakh)
            return b"<html><p>Text v%d</p></html>" % len(self.teksty)
        raise AssertionError(shliakh)

    def zapusk(self, *dod):
        with patch.object(zbir, "zapyt", self.api), patch.object(sys, "argv", [
                "zbir.py", "--kesh", f"{self.tmp}/kesh", "--vykhid", f"{self.tmp}/vykhid", "--bez-aktiv", *dod]), \
                contextlib.redirect_stdout(io.StringIO()):
            return zbir.main()

    def test_main(self):
        self.assertEqual(self.zapusk(), 0)
        m = json.load(open(f"{self.tmp}/vykhid/meta.json", encoding="utf-8"))
        self.assertFalse(m["povnyi"])
        self.assertEqual(m["povnota"]["perelik"]["rozbizhnosti"], {"ger": {"u_pereliku": 1, "lichylnyk_saitu": 2}})
        self.assertTrue(m["povnota"]["kartky"]["povne"] and m["povnota"]["teksty"]["povne"])
        self.assertEqual(len(self.teksty), 1)
        self.zminena = True   # картку précis змінено на сайті; збирач перечитує її (тут — кеш картки видалено)
        os.remove(zbir.shliakh_kartky(f"{self.tmp}/kesh", "a1"))
        self.assertEqual(self.zapusk(), 0)
        self.assertEqual(len(self.teksty), 2, "картку змінено — текст за тим самим шляхом завантажено знову")
        tm = json.load(open(f"{self.tmp}/kesh/teksty_meta.json", encoding="utf-8"))
        self.assertEqual(tm["ger/a.htm"]["kartka_zmineno"], "2026-12-10T08:00:00")


# ---------- синтетичний індекс CODICES ----------
def sintetychnyi(teka):
    con = sqlite3.connect(os.path.join(teka, "codices.sqlite"))
    con.executescript(zbir.SKHEMA)
    precis = [("p1", "FRA-2001-1-001", "fra"), ("p2", "GER-2002-1-001", "ger"), ("p3", "LAT-2003-1-001", "lat"),
              ("p4", "LTU-2004-1-001", "ltu"), ("p5", "POL-2005-1-001", "pol"), ("p6", "SLO-2006-1-001", "slo")]
    for pid, kod, kr in precis:
        con.execute("INSERT INTO precis(id, kod, krajina, sud, data, nomer, povni_teksty, url) VALUES (?,?,?,?,?,?,?,?)",
                    (pid, kod, kr, "Court", "2001-01-01", "1", "[]", "u"))
        con.execute("INSERT INTO pereklad(precis_id, mova, nazva, headnote, summary) VALUES (?,?,?,?,?)",
                    (pid, "eng", f"Title {kod}", "Independence of judges and disciplinary liability", "s"))
    con.execute("INSERT INTO poshuk(poshuk) VALUES('rebuild')")
    con.executemany("INSERT INTO espl_posylannia VALUES (?,?,?,?,?,?,?)", [
        ("p1", "28541/95", "Pellegrin v. France", None, None, "blok", ""),
        ("p2", None, "Pellegrin v. France", None, None, "tekst", ""),          # припущення: та сама назва, без номера
        ("p3", "12345/06", "Smith v. the United Kingdom", None, None, "blok", ""),
        ("p4", "99999/07", "Smith v. the United Kingdom", None, None, "blok", ""),  # та сама назва — інша заява
        ("p5", None, "Smith v. the United Kingdom", None, None, "tekst", ""),   # неоднозначна назва — не припущення
    ])
    con.commit()
    con.close()
    json.dump({"zibrano": "2026-12-19T00:00:00", "precis": 6, "povnyi": True},
              open(os.path.join(teka, "meta.json"), "w"))


class ZIndeksom(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.stare = (codices.KESH, codices.onovyty)
        codices.KESH = self.tmp
        sintetychnyi(self.tmp)
        codices.onovyty = lambda *a, **k: True

    def tearDown(self):
        codices.KESH, codices.onovyty = self.stare
        shutil.rmtree(self.tmp, ignore_errors=True)

    def vykonaty(self, f, **kw):
        a = types.SimpleNamespace(**{"tekst": None, "pole": None, "de": "precis", "krajina": None, "kontynent": None,
                                     "vid": None, "do": None, "tezaurus": None, "pokazhchyk": None, "sud": None,
                                     "mova": None, "mova_tekstu": None, "espl": None, "limit": 30, "vyvid": None,
                                     "naichastishi": False, "z_espl": False, "zapyt": None, **kw})
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            f(a)
        return out.getvalue(), err.getvalue()


# ---------- № 23: точні посилання окремо від припущень за назвою ----------
class Espl23(ZIndeksom):
    def test_prypushchennia_ne_v_lichbi(self):
        v, e = self.vykonaty(codices.k_espl, zapyt="28541/95")
        self.assertIn("FRA-2001-1-001", v)
        self.assertNotIn("GER-2002-1-001", v.split("Припущення")[0])
        self.assertIn("Précis, що посилаються: 1", e)
        self.assertIn("за назвою", e)
        self.assertIn("GER-2002-1-001", e + v)

    def test_odnakovi_nazvy_riznykh_zaiav(self):
        v, e = self.vykonaty(codices.k_espl, zapyt="12345/06")
        self.assertIn("LAT-2003-1-001", v)
        self.assertNotIn("POL-2005-1-001", v + e.split("неоднозначн")[0])
        self.assertIn("Précis, що посилаються: 1", e)
        self.assertIn("неоднозначн", e)

    def test_poshuk_espl_tochnyi(self):
        v, e = self.vykonaty(codices.k_poshuk, espl="28541/95")
        self.assertIn("Знайдено: 1", e)


# ---------- № 34: нуль збігів ----------
class Nul34(ZIndeksom):
    def test_nul_z_rozshyrenniam(self):
        _, e = self.vykonaty(codices.k_poshuk, tekst='"independence of the judges"')
        self.assertIn("Знайдено: 0", e)
        self.assertRegex(e, r"розширення.*: [1-9]")


# ---------- № 23 (zhyvo), 33: точний код, чужий UUID, один клієнт на домен ----------
class Vidpovid:
    def __init__(self, dani):
        self.dani = dani

    def read(self):
        return self.dani

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def pomylka(kod, zag=None):
    return urllib.error.HTTPError("u", kod, "x", zag or {}, io.BytesIO(b""))


def kartka_api(pid, kod):
    return json.dumps({"id": pid, "referenceCode": kod, "country": kod[:3].lower(), "decisionDate": "2010-01-01",
                       "precisTranslations": {"eng": {"title": "T", "headNote": "H", "summary": "S", "courtName": "C",
                                                      "decisionNumber": "1"}},
                       "thesaurus": [], "alphaIndex": [], "fullTexts": []}).encode()


class Zhyvo23_33(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.stare = codices.KESH
        codices.KESH = self.tmp
        codices.KLIENT.skynuty()
        self.chas, self.zapyty = [100.0], []

    def tearDown(self):
        codices.KESH = self.stare
        shutil.rmtree(self.tmp, ignore_errors=True)

    def zapusk(self, vidpovidi, kod):
        def urlopen(req, timeout=None):
            self.zapyty.append((req.full_url, self.chas[0]))
            v = vidpovidi.pop(0)
            if isinstance(v, Exception):
                raise v
            return Vidpovid(v)

        def spaty(s):
            self.chas[0] += s
        a = types.SimpleNamespace(kod=kod, mova="eng")
        with patch.object(codices.urllib.request, "urlopen", urlopen), patch.object(codices, "_chas", lambda: self.chas[0]), \
                patch.object(codices, "_spaty", spaty), contextlib.redirect_stdout(io.StringIO()) as out, \
                contextlib.redirect_stderr(io.StringIO()):
            codices.k_zhyvo(a)
        return out.getvalue()

    def poshuk(self, *kody):
        return json.dumps({"searchResult": [{"id": f"id-{k}", "type": "PRECIS", "title": f"{k} a) Country / b) Court"}
                                            for k in kody]}).encode()

    def test_tochnyi_kod_i_interval(self):
        v = [self.poshuk("GER-2010-1-0012", "GER-2010-1-001"), kartka_api("id-GER-2010-1-001", "GER-2010-1-001")]
        out = self.zapusk(v, "GER-2010-1-001")
        self.assertIn("GER-2010-1-001", out)
        self.assertIn("id-GER-2010-1-001", self.zapyty[1][0])
        self.assertGreaterEqual(self.zapyty[1][1] - self.zapyty[0][1], codices.INTERVAL_API - 1e-9)

    def test_neodnoznachnyi_prefiks(self):
        with self.assertRaises(SystemExit) as k:
            self.zapusk([self.poshuk("GER-2010-1-0012", "GER-2010-1-0013")], "GER-2010-1-001")
        self.assertIn("GER-2010-1-0012", str(k.exception))

    def test_chuzhyi_uuid(self):
        pid = "0123abcd-0000-0000-0000-000000000001"
        with self.assertRaises(SystemExit) as k:
            self.zapusk([kartka_api("ffffffff-0000-0000-0000-000000000009", "GER-2010-1-001")], pid)
        self.assertIn("інший", str(k.exception))

    def test_429_i_blokuvannia(self):
        v = [pomylka(429, {"Retry-After": "3"}), self.poshuk("GER-2010-1-001"),
             kartka_api("id-GER-2010-1-001", "GER-2010-1-001")]
        self.zapusk(v, "GER-2010-1-001")
        self.assertEqual(len(self.zapyty), 3)
        self.assertGreaterEqual(self.zapyty[1][1] - self.zapyty[0][1], 3)
        codices.KLIENT.skynuty()
        self.zapyty = []
        with self.assertRaises(SystemExit) as k:
            self.zapusk([pomylka(403)] + [b"x"] * 3, "GER-2010-1-002")
        self.assertIn("заблоковано", str(k.exception))
        self.assertEqual(len(self.zapyty), 1)

    def test_mezha_povtoriv(self):
        with self.assertRaises(SystemExit):
            self.zapusk([pomylka(503) for _ in range(10)], "GER-2010-1-001")
        self.assertEqual(len(self.zapyty), codices.MAKS_SPROB)


# ---------- № 32: обов'язковий хеш, зміна локального файла, старий кеш під тим самим тегом ----------
class Khesh32(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.reliz = os.path.join(self.tmp, "reliz")
        os.makedirs(self.reliz)
        self.stare = (codices.KESH, codices.zavantazhyty)
        codices.KESH = os.path.join(self.tmp, "kesh")
        self.zbii = set()

        def zavantazhyty(url, shliakh):
            n = url.rsplit("/", 1)[1]
            if n in self.zbii:
                raise OSError("обрив")
            shutil.copy(os.path.join(self.reliz, n), shliakh)
        codices.zavantazhyty = zavantazhyty
        self.vydaty(b"DB-1", "2026-12-18")

    def vydaty(self, vmist, zibrano, bez_khesha=False):
        xz = os.path.join(self.reliz, "codices.sqlite.xz")
        with lzma.open(xz, "wb") as f:
            f.write(vmist)
        m = {"zibrano": zibrano, "precis": 1, "povnyi": True}
        if not bez_khesha:
            m["sha256_xz"] = hashlib.sha256(open(xz, "rb").read()).hexdigest()
        json.dump(m, open(os.path.join(self.reliz, "meta.json"), "w"))

    def tearDown(self):
        codices.KESH, codices.zavantazhyty = self.stare
        shutil.rmtree(self.tmp, ignore_errors=True)

    def onovyty(self, prymusovo=True):
        def urlopen(req, timeout=None):
            return Vidpovid(open(os.path.join(self.reliz, "meta.json"), "rb").read())
        with patch.object(codices.urllib.request, "urlopen", urlopen), contextlib.redirect_stderr(io.StringIO()):
            return codices.onovyty(prymusovo=prymusovo)

    def test_bez_khesha(self):
        self.onovyty()
        self.vydaty(b"DB-2", "2026-12-19", bez_khesha=True)
        self.onovyty()
        self.assertEqual(open(codices.f_db(), "rb").read(), b"DB-1")
        self.assertEqual(codices.lok_meta()["zibrano"], "2026-12-18")

    def test_zminenyi_lokalnyi_fail(self):
        self.onovyty()
        open(codices.f_db(), "wb").write(b"PIDMINENO")
        self.onovyty(prymusovo=False)
        self.assertEqual(open(codices.f_db(), "rb").read(), b"DB-1")

    def test_staryi_kesh_pid_tym_samym_tegom(self):
        self.onovyty()
        self.vydaty(b"DB-2", "2026-12-19")
        os.utime(os.path.join(codices.KESH, ".perevireno"), (0, 0))
        self.onovyty(prymusovo=False)
        self.assertEqual(open(codices.f_db(), "rb").read(), b"DB-2")

    def test_obryv(self):
        self.onovyty()
        self.vydaty(b"DB-2", "2026-12-19")
        self.zbii = {"codices.sqlite.xz"}
        self.onovyty()
        self.assertEqual(open(codices.f_db(), "rb").read(), b"DB-1")
        self.assertEqual(codices.lok_meta()["zibrano"], "2026-12-18")


if __name__ == "__main__":
    unittest.main()
