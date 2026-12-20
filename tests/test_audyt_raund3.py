"""Аудит «Судова практика у документах ВРП», рецензія раунду 3 (20.12.2026): Н4, Н5, № 24 і стійкість активації (Н6).

Автор: В'ячеслав Плескач. Тести аудитора (Praktyka_R3_tests.py, extra.py: test_N4_cached_uuid, test_code_cache,
test_N5_untrusted), перенесені в репозиторій, і чотири сценарії № 24 (раунд 2). На codices.py 1.6.0 падають Н4, Н5 і
№ 24 (перехресні посилання); стійкість активації (Н6) — позитивний контроль: обрив між заміною файла й записом стану
не дає прийняти змішаний комплект (повторне завантаження), тож змін у codices.py для Н6 не потрібно.
"""
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

import codices  # noqa: E402

UUID_A = "11111111-1111-1111-1111-111111111111"
UUID_B = "22222222-2222-2222-2222-222222222222"


def kartka(pid, kod, posylannia=""):
    return {"id": pid, "referenceCode": kod, "country": (kod or "")[:3].lower(), "decisionDate": "2010-01-01",
            "precisTranslations": {"eng": {"title": "T", "headNote": "H", "summary": "S", "courtName": "C",
                                           "decisionNumber": "1", "crossReference": posylannia}},
            "thesaurus": [], "alphaIndex": [], "fullTexts": []}


class Osnova(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.stare = codices.KESH
        codices.KESH = self.tmp
        os.makedirs(os.path.join(self.tmp, "zhyvo"))

    def tearDown(self):
        codices.KESH = self.stare
        shutil.rmtree(self.tmp, ignore_errors=True)

    def kesh(self, kod, d):
        f = os.path.join(self.tmp, "zhyvo", kod.upper() + ".json")
        with open(f, "w", encoding="utf-8") as fo:
            json.dump(d, fo)
        return f

    def zhyvo(self, kod, api=None):
        """Виклик zhyvo; api — що повертає zhyvo_kartka (None — API недоступний). → (вивід, чи показано картку, код)"""
        def z(k):
            if api is None:
                raise RuntimeError("мережа вимкнена")
            return api
        out, kod_vykhodu = io.StringIO(), None
        with patch.object(codices, "zhyvo_kartka", z), patch.object(codices, "druk_kartky",
                                                                    wraps=codices.druk_kartky) as show, \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            try:
                codices.k_zhyvo(types.SimpleNamespace(kod=kod, mova="eng"))
            except SystemExit as e:
                kod_vykhodu = str(e)
        return out.getvalue(), show.called, kod_vykhodu


# ---------- Н4: картка з кешу — та сама перевірка, що й відповідь API ----------
class Kesh4(Osnova):
    def test_chuzha_kartka_v_kesi_uuid(self):
        """Кеш за UUID A містить précis B — не показується; API недоступний — зупинка."""
        self.kesh(UUID_A, kartka(UUID_B, "FRA-2025-1-001"))
        _, pokazano, kod = self.zhyvo(UUID_A)
        self.assertFalse(pokazano)
        self.assertIn("недоступний", kod or "")

    def test_kesh_za_kodom(self):
        """Кеш за кодом FRA-2025-1-001: інший код, код виключеної юрисдикції, порожній код — не показуються;
        той самий код — показується (позитивний контроль)."""
        for kod_u_kesi, ochikuvano in (("GER-2025-1-001", False), ("RUS-2025-1-001", False), (None, False),
                                       ("FRA-2025-1-001", True)):
            self.kesh("FRA-2025-1-001", kartka("id-x", kod_u_kesi))
            _, pokazano, _ = self.zhyvo("FRA-2025-1-001")
            self.assertEqual(pokazano, ochikuvano, kod_u_kesi)

    def test_chuzha_kartka_z_api_ne_keshuietsia(self):
        _, pokazano, _ = self.zhyvo("FRA-2025-1-001", api=kartka("id-y", "GER-2025-1-001"))
        self.assertFalse(pokazano)
        self.assertFalse(os.listdir(os.path.join(self.tmp, "zhyvo")))


# ---------- Н5: старий кеш без перевіреного стану не підписується як цілий ----------
class Stan5(unittest.TestCase):
    def test_neperevirenyi_fail(self):
        with tempfile.TemporaryDirectory() as t, patch.object(codices, "KESH", t):
            f = os.path.join(t, "codices.sqlite")
            with open(f, "wb") as fo:
                fo.write(b"broken")
            self.assertFalse(codices.lok_tsilyi_abo_staryi_stan(f, "1" * 64))
            self.assertFalse(os.path.exists(os.path.join(t, "lokalni.json")), "стан не мав з'явитися")


# ---------- № 24: чотири сценарії виключених юрисдикцій (раунд 2) ----------
class Vykl24(Osnova):
    def test_uuid_vykliuchenoi_yurysdyktsii_i_kesh(self):
        """UUID précis Російської Федерації: картка не показується й не кешується; і після цього (кеш порожній),
        і з підкладеним кешем — так само."""
        _, pokazano, kod = self.zhyvo(UUID_A, api=kartka(UUID_A, "RUS-2010-1-001"))
        self.assertFalse(pokazano)
        self.assertEqual(kod, codices.VYKL_POVIDOMLENNIA)
        self.assertFalse(os.listdir(os.path.join(self.tmp, "zhyvo")))
        self.kesh(UUID_A, kartka(UUID_A, "RUS-2010-1-001"))
        _, pokazano, kod = self.zhyvo(UUID_A)
        self.assertFalse(pokazano)
        self.assertEqual(kod, codices.VYKL_POVIDOMLENNIA)

    def test_zmishanyi_perelik(self):
        """--krajina ger,rus,blr — лишається тільки ger, повідомлення про пропущені."""
        a = types.SimpleNamespace(krajina="ger,rus,blr", kontynent=None, vid=None, do=None, tezaurus=None,
                                  pokazhchyk=None, sud=None, espl=None)
        with contextlib.redirect_stderr(io.StringIO()) as err:
            umovy, par = codices.umovy_poshuku(a, None)
        self.assertIn("rus", err.getvalue())
        self.assertNotIn("rus", par)
        self.assertNotIn("blr", par)
        self.assertIn("ger", par)

    def test_posylannia_na_vykliuchenyi_sud(self):
        """У дозволеному précis рядок з кодом précis Російської Федерації пропускається, справа ЄСПЛ проти Росії —
        лишається."""
        pos = "Constitutional Court of Germany:<br/>- GER-2001-1-002<br/>See also: RUS-2008-2-002<br/>" \
              "European Court of Human Rights:<br/>- Zakharov v. Russian Federation (GC), no. 47143/06, 04.12.2015;"
        out, pokazano, _ = self.zhyvo("GER-2010-1-001", api=kartka("id-g", "GER-2010-1-001", pos))
        self.assertTrue(pokazano)
        self.assertNotIn("RUS-2008-2-002", out)
        self.assertIn("Zakharov v. Russian Federation", out)
        self.assertIn("GER-2001-1-002", out)


# ---------- Н6: обрив між заміною файла і записом стану не дає змішаного комплекту ----------
class Aktyvatsiia6(unittest.TestCase):
    def test_obryv_pislia_zaminy_faila(self):
        import hashlib
        import lzma
        with tempfile.TemporaryDirectory() as t, patch.object(codices, "KESH", t):
            db = os.path.join(t, "codices.sqlite")
            with open(db, "wb") as fo:
                fo.write(b"old")
            stary_xz = hashlib.sha256(b"old-xz").hexdigest()
            codices.zapysaty_stan({"codices.sqlite": {"sha256_xz": stary_xz, "sha256": codices.sha_failu(db),
                                                      "vidbytok": codices.vidbytok(db)}})
            novyi = lzma.compress(b"new")
            h = hashlib.sha256(novyi).hexdigest()

            def zav(url, dst):
                with open(dst, "wb") as fo:
                    fo.write(novyi)
            with patch.object(codices, "zavantazhyty", zav), patch.object(codices, "zapysaty_stan",
                                                                          side_effect=OSError("обрив")):
                with self.assertRaises(OSError), contextlib.redirect_stderr(io.StringIO()):
                    codices.zavantazhyty_bd("codices.sqlite.xz", h, db, "тест")
            # файл уже новий, стан — старий: ні новий, ні старий комплект не приймаються — буде повторне завантаження
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertFalse(codices.lok_tsilyi(db, h))
                self.assertFalse(codices.lok_tsilyi(db, stary_xz))


if __name__ == "__main__":
    unittest.main()
