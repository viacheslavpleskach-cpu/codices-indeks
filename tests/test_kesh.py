"""Перевірка й заміна локального комплекту (codices.py 1.7.2): коли звертатися до мережі, відмова від непридатного випуску,
замок на час заміни, дозавантаження повних текстів.

Автор: В'ячеслав Плескач. 22.12.2026. Без мережі. Місця, де, за мутаційною перевіркою перед раундом 5 аудиту практики,
вади в коді не помічав жоден тест.
"""
import contextlib
import importlib.util
import io
import json
import os
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_zamok as z  # noqa: E402

BAZA = "codices.sqlite.xz"


class Kesh(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.m = z.modul(os.path.join(t.name, "k"))
        self.addCleanup(lambda: self.m._zamok_keshu and self.m._zamok_keshu[1].close())
        self.zapyty = []

    def onovyty(self, fajly, **kw):
        """→ (результат або текст зупинки, журнал); self.zapyty — файли, по які зверталися."""
        self.zapyty = []

        def urlopen(req, timeout=None):
            n = req.full_url.rsplit("/", 1)[1]
            self.zapyty.append(n)
            if fajly is None or n not in fajly:
                raise OSError("немає мережі")
            return contextlib.closing(io.BytesIO(fajly[n]))
        with patch.object(self.m.urllib.request, "urlopen", urlopen), contextlib.redirect_stderr(io.StringIO()) as e, \
                contextlib.redirect_stdout(io.StringIO()) as o:
            try:
                r = self.m.onovyty(**kw)
            except SystemExit as x:
                r = f"зупинка: {x}"
        return r, e.getvalue() + o.getvalue()

    def baza(self):
        import sqlite3
        c = sqlite3.connect(self.m.f_db())
        try:
            return c.execute("SELECT v FROM precis").fetchone()[0]
        finally:
            c.close()

    def test_koly_zvertatysia_do_merezhi(self):
        v1, v2 = z.vypusk("v1"), z.vypusk("v2")
        self.onovyty(v1)
        self.assertEqual(sorted(self.zapyty), sorted([BAZA, "meta.json"]))
        self.onovyty(v2)                                        # щойно перевірено — без мережі
        self.assertEqual((self.zapyty, self.baza()), ([], "v1"))
        self.onovyty(v1, prymusovo=True)                        # примусово
        self.assertIn("meta.json", self.zapyty)
        davno = time.time() - 7 * 3600
        os.utime(os.path.join(self.m.KESH, ".perevireno"), (davno, davno))
        self.onovyty(v1)                                        # строк минув, випуск той самий — лише meta.json
        self.assertEqual(self.zapyty, ["meta.json"])
        os.utime(os.path.join(self.m.KESH, ".perevireno"), (davno, davno))
        self.onovyty(v2)
        self.assertEqual((self.baza(), self.m.lok_meta()["zibrano"]), ("v2", "v2"))

    def test_neprydatnyi_vypusk(self):
        v1, v2 = z.vypusk("v1"), z.vypusk("v2")
        bez_sha = json.dumps({"zibrano": "v2"}).encode()
        for nazva, zlyi in (("інший вміст", {**v2, BAZA: v1[BAZA]}), ("обрізаний", {**v2, BAZA: v2[BAZA][:-20]}),
                            ("без SHA-256", {**v2, "meta.json": bez_sha}), ("без файла", {"meta.json": v2["meta.json"]})):
            with self.subTest(nazva):
                import shutil
                shutil.rmtree(self.m.KESH, ignore_errors=True)
                self.m._zamok_keshu = self.m._zamok_keshu and self.m._zamok_keshu[1].close()
                r, _ = self.onovyty(zlyi)
                self.assertIn("зупинка", str(r))
                self.assertFalse(os.path.exists(self.m.f_db()))
                self.onovyty(v1)
                r, log = self.onovyty(zlyi, prymusovo=True)
                self.assertNotIn("зупинка", str(r))
                self.assertTrue(r)
                self.assertIn("не активовано", log)
                self.assertEqual((self.baza(), self.m.lok_meta()["zibrano"]), ("v1", "v1"))
                self.assertEqual([x for x in os.listdir(self.m.KESH) if x.endswith((".tmp", ".novyi", ".xz", ".gz"))], [])

    def test_bez_merezhi(self):
        r, _ = self.onovyty(None)
        self.assertTrue(r is False or "зупинка" in str(r), r)
        self.onovyty(z.vypusk("v1"))
        r, log = self.onovyty(None, prymusovo=True)
        self.assertTrue(r and "зупинка" not in str(r), r)
        self.assertIn("працюю з локальним індексом", log)

    def test_stan_ne_slovnyk(self):
        """Рецензія раунду 5, Н25 (reg5.py, test_25_*): зіпсований чи не той JSON у lokalni.json — кешу не довіряти, з
        мережею — цілий випуск."""
        v1 = z.vypusk("v1")
        for vmist in ("", "{", "[]", "null", '"text"', "3"):
            with self.subTest(vmist=vmist):
                self.onovyty(v1, prymusovo=True)
                with open(os.path.join(self.m.KESH, "lokalni.json"), "w", encoding="utf-8") as f:
                    f.write(vmist)
                self.assertEqual(self.m.lok_stan(), {})
                r, _ = self.onovyty(v1, prymusovo=True)
                self.assertNotIn("зупинка", str(r))
                self.assertEqual(self.baza(), "v1")
                self.assertTrue(self.m.lok_stan())

    def test_vidbytok_onovliuietsia(self):
        """Змінився лише час файла: SHA-256 перераховується один раз, далі — за розміром і часом."""
        self.onovyty(z.vypusk("v1"))
        os.utime(self.m.f_db(), (1, 1))
        with patch.object(self.m, "sha_failu", wraps=self.m.sha_failu) as s:
            for _ in range(2):
                self.assertTrue(self.onovyty(None)[0])
                self.assertEqual(self.zapyty, [])
        self.assertEqual(s.call_count, 1)

    @unittest.skipUnless(importlib.util.find_spec("fcntl"), "потрібен fcntl")
    def test_zamok_pid_chas_zaminy(self):
        """Поки комплект замінюють, замок виключний; після повернення чи зупинки — спільний."""
        import fcntl

        def vilnyi(vyd):
            with open(os.path.join(self.m.KESH, ".zamok"), "a+b") as f:
                try:
                    fcntl.flock(f, vyd | fcntl.LOCK_NB)
                    return True
                except OSError:
                    return False
        pid_chas, sproba = [], self.m.zavantazhyty_bd

        def zavantazhyty(*a, **k):
            pid_chas.append(vilnyi(fcntl.LOCK_SH))
            return sproba(*a, **k)
        with patch.object(self.m, "zavantazhyty_bd", zavantazhyty):
            for fajly in (z.vypusk("v1"), {"meta.json": z.vypusk("v2")["meta.json"]}):
                self.onovyty(fajly, prymusovo=True)
                self.assertEqual((vilnyi(fcntl.LOCK_SH), vilnyi(fcntl.LOCK_EX)), (True, False))
        self.assertEqual(set(pid_chas), {False})

    def test_dozavantazhennia_chastyny(self):
        """Повні тексти: беруться один раз; якщо індекс тим часом замінив інший процес — зупинка."""
        v1 = z.vypusk("v1")
        m = json.loads(v1["meta.json"])
        t = z.vypusk("t")[BAZA]
        m["teksty"] = {"sha256_xz": z.hashlib.sha256(t).hexdigest()}
        fajly = {**v1, "meta.json": json.dumps(m).encode(), "codices_teksty.sqlite.xz": t}
        self.onovyty(fajly)
        with patch.object(self.m, "onovyty", lambda **k: self.m.onovyty_teksty()):
            for ochik in (["codices_teksty.sqlite.xz"], []):
                self.assertIsNone(self.onovyty(fajly)[0])
                self.assertEqual(self.zapyty, ochik)
            os.remove(self.m.f_db_t())
            spravzhnii = self.m.zamknuty

            def zamknuty(vykliuchnyi=False, **k):
                spravzhnii(vykliuchnyi, **k)
                if vykliuchnyi:
                    with open(self.m.f_meta(), "w", encoding="utf-8") as f:
                        json.dump({**m, "sha256_xz": "0" * 64}, f)
            with patch.object(self.m, "zamknuty", zamknuty):
                self.assertIn("оновив інший процес", self.onovyty(fajly)[0])
            self.assertEqual(self.zapyty, [])

    def test_stara_baza_lyshe_z_poperedzhenniam(self):
        """Новий випуск не активовано — попередження в КОЖНОМУ наступному запуску, а не лише в першому: до 1.7.4 позначка
        «перевірено» ставилася до активації, і попередній індекс далі читався мовчки (6 год)."""
        v1, v2 = z.vypusk("v1"), z.vypusk("v2")
        for prymusovo in (False, True):
            for nazva, zlyi in (("обрив бази", {**v2, BAZA: v2[BAZA][:-20]}), ("без файла", {"meta.json": v2["meta.json"]})):
                with self.subTest(nazva, prymusovo=prymusovo):
                    self.onovyty(v1, prymusovo=True)
                    if not prymusovo:
                        os.utime(os.path.join(self.m.KESH, ".perevireno"), (1, 1))
                    for zapusk in (1, 2, 3):
                        r, log = self.onovyty(zlyi, prymusovo=prymusovo and zapusk == 1)
                        self.assertTrue(r and "зупинка" not in str(r), r)
                        self.assertIn("не активовано", log, f"запуск {zapusk} — без попередження")
                        self.assertEqual(self.baza(), "v1")
                    r, log = self.onovyty(v2)
                    self.assertEqual((self.baza(), "не активовано" in log), ("v2", False))
                    self.assertEqual(self.onovyty(None)[1], "")       # щойно активовано — без звернення до мережі

    def test_meta_vypusku_ne_toho_typu(self):
        """meta.json випуску — рядок, число, список чи словник із частинами не того типу: як недоступний випуск (з попереднім
        комплектом — попередження щоразу, без нього — зупинка чи відмова), а не AttributeError; так само локальний meta.json."""
        v1, v2 = z.vypusk("v1"), z.vypusk("v2")
        m = json.loads(v2["meta.json"])
        for vmist in ('"text"', "3", "[]", "[1]", "null", "true", "{}", "", "{", {**m, "zibrano": 5}, {**m, "rozmir_xz": "x"}, {**m, "teksty": "x"}, {**m, "akty": {"rozmir_xz": []}}):
            vmist = vmist if isinstance(vmist, str) else json.dumps(vmist)
            with self.subTest(vmist=vmist[:60]):
                import shutil
                shutil.rmtree(self.m.KESH, ignore_errors=True)
                self.m._zamok_keshu = self.m._zamok_keshu and self.m._zamok_keshu[1].close()
                zlyi = {**v2, "meta.json": vmist.encode()}
                r, _ = self.onovyty(zlyi)
                self.assertTrue(r is False or "зупинка" in str(r), r)
                self.onovyty(v1)
                os.utime(os.path.join(self.m.KESH, ".perevireno"), (1, 1))
                for _ in range(2):
                    r, log = self.onovyty(zlyi)
                    self.assertTrue(r and "зупинка" not in str(r), r)
                    self.assertIn("працюю з локальним індексом", log)
                    self.assertEqual(self.baza(), "v1")
                with open(os.path.join(self.m.KESH, "meta.json"), "w", encoding="utf-8") as f:
                    f.write(vmist)
                self.assertIsNone(self.m.lok_meta())
                self.assertNotIn("зупинка", str(self.onovyty(v1)[0]))
                self.assertEqual((self.baza(), self.m.lok_meta()["zibrano"]), ("v1", "v1"))

    def test_kesh_zhyvo_odnochasno(self):
        """Кеш zhyvo: тимчасовий файл — свій у кожного процесу (до 1.7.4 — спільна назва: FileNotFoundError або чужий вміст)."""
        import types
        d = {"id": "a" * 8, "referenceCode": "EST-2020-1-001", "country": "est", "decisionDate": "2020-01-01"}
        nazvy, zamina = [], os.replace

        def replace(src, dst):
            nazvy.append(os.path.basename(src))
            zamina(src, dst)
        a = types.SimpleNamespace(kod="EST-2020-1-001", mova="eng")
        for pid in (111, 222):
            with patch.object(self.m, "zhyvo_kartka", lambda k: d), patch.object(self.m.os, "getpid", lambda p=pid: p), \
                    patch.object(self.m.os, "replace", replace), contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.m.k_zhyvo(a)
            f = os.path.join(self.m.KESH, "zhyvo", "EST-2020-1-001.json")
            with open(f, encoding="utf-8") as fh:
                self.assertEqual(json.load(fh), d)
            os.remove(f)
        self.assertEqual(len(set(nazvy)), 2, nazvy)


if __name__ == "__main__":
    unittest.main()
