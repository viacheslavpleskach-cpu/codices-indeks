"""Одночасні процеси в одному кеші (codices.py 1.7.1): перший запуск, читач проти оновлення, зайнятий кеш.

Автор: В'ячеслав Плескач. 21.12.2026. Без мережі: випуски штучні; лише там, де є fork і fcntl (Linux, macOS).
"""
import contextlib
import hashlib
import importlib.util
import io
import json
import lzma
import multiprocessing as mp
import os
import sqlite3
import tempfile
import time
import unittest
from unittest.mock import patch

KORIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def modul(kesh):
    os.environ["CODICES_CACHE"] = kesh
    s = importlib.util.spec_from_file_location("codices_zamok", os.path.join(KORIN, "codices.py"))
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def vypusk(mitka):
    with tempfile.TemporaryDirectory() as t:
        c = sqlite3.connect(os.path.join(t, "x"))
        c.execute("CREATE TABLE precis(v TEXT)")
        c.execute("INSERT INTO precis VALUES (?)", (mitka,))
        c.commit()
        c.close()
        with open(os.path.join(t, "x"), "rb") as f:
            b = lzma.compress(f.read())
    return {"codices.sqlite.xz": b, "meta.json": json.dumps({"zibrano": mitka, "sha256_xz": hashlib.sha256(b).hexdigest()}).encode()}


def robota(q, kesh, fajly, razy):
    """razy оновлень (fajly — черга випусків) або читань без мережі (fajly = None) → перелік («випуск бази», «випуск meta»)."""
    rez = []
    with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
        for i in range(razy):
            m = modul(kesh)

            def urlopen(req, timeout=None):
                if not fajly:
                    raise OSError("немає мережі")
                time.sleep(0.01)
                return contextlib.closing(io.BytesIO(fajly[i % len(fajly)][req.full_url.rsplit("/", 1)[1]]))
            try:
                with patch.object(m.urllib.request, "urlopen", urlopen):
                    ok = m.onovyty(prymusovo=bool(fajly) and len(fajly) > 1)
                c = sqlite3.connect(m.f_db())
                rez.append((c.execute("SELECT v FROM precis").fetchone()[0], m.lok_meta()["zibrano"]) if ok else None)
                c.close()
            except BaseException as e:  # noqa: BLE001
                rez.append(repr(e)[:200])
            if getattr(m, "_zamok_keshu", None):
                m._zamok_keshu[1].close()
    q.put(rez)


@unittest.skipUnless("fork" in mp.get_all_start_methods() and importlib.util.find_spec("fcntl"), "потрібні fork і fcntl")
class Zamok(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.kesh = os.path.join(t.name, "k")
        self.ctx = mp.get_context("fork")

    def procesy(self, *argy):
        q = self.ctx.SimpleQueue()
        pp = [self.ctx.Process(target=robota, args=(q, self.kesh, *a)) for a in argy]
        for p in pp:
            p.start()
        rez = [q.get() for _ in pp]
        for p in pp:
            p.join()
        return [x for r in rez for x in r]

    def test_odnochasnyi_pershyi_zapusk(self):
        self.assertEqual(self.procesy(*[([vypusk("v1")], 1)] * 6), [("v1", "v1")] * 6)

    def test_chytach_i_onovlennia(self):
        v = [vypusk("v1"), vypusk("v2")]
        self.procesy((v[:1], 1))
        for x in self.procesy((v, 25), (v, 25), (None, 40), (None, 40)):
            self.assertIsInstance(x, tuple, x)
            self.assertEqual(x[0], x[1])

    def test_zipsovanyi_meta_json(self):
        """Втрата живлення могла лишити meta.json порожнім чи обрізаним (на codices.py 1.7.1 кожна команда тоді падала, доки кеш не
        вилучать вручну): без мережі — відмова, з мережею — цілий випуск."""
        v = [vypusk("v1")]
        for vmist in (b"", b'{"zibrano": "v', b"[]", bytes(50)):
            with self.subTest(vmist=vmist):
                self.procesy((v, 1))
                with open(os.path.join(self.kesh, "meta.json"), "wb") as f:
                    f.write(vmist)
                bez_merezhi = self.procesy((None, 1))[0]
                self.assertTrue(bez_merezhi is None or "SystemExit" in bez_merezhi, bez_merezhi)
                self.assertEqual(self.procesy((v, 1)), [("v1", "v1")])

    def test_zainiatyi_kesh(self):
        a = modul(self.kesh)
        os.makedirs(self.kesh)
        a.zamknuty()
        self.addCleanup(lambda: a._zamok_keshu[1].close())
        b = modul(self.kesh)
        b.zamknuty()                                     # два спільні — можна
        with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit):
            b.zamknuty(True, strok=0)
        self.addCleanup(lambda: b._zamok_keshu[1].close())


if __name__ == "__main__":
    unittest.main()
