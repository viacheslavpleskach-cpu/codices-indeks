"""Офлайн-тести розбору повних текстів і дат (без мережі й індексу).

Автор: В'ячеслав Плескач
Запуск: python3 -I -m unittest discover -s tests -p "test_*.py"
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

import codices  # noqa: E402
import zbir  # noqa: E402


class Koduvannia(unittest.TestCase):
    def test_ukrainskyi_windows_1251_poznachenyi_1252(self):
        # українські файли CODICES позначено windows-1252, а насправді — windows-1251
        b = '<html><head><meta charset="windows-1252"></head><p>Незалежність суддів</p></html>'.encode("cp1251")
        self.assertIn("Незалежність суддів", zbir.tekst_z_html(zbir.dekoduvaty(b, "ukr")))

    def test_utf8_maie_perevahu(self):
        b = "<p>Конституційний Суд — рішення</p>".encode("utf-8")
        self.assertEqual(zbir.tekst_z_html(zbir.dekoduvaty(b, "ukr")), "Конституційний Суд — рішення")

    def test_angliiskyi_1252_i_sutnosti(self):
        b = "<p>Satversmes tiesa &#275; – court’s</p>".encode("cp1252")
        self.assertEqual(zbir.tekst_z_html(zbir.dekoduvaty(b, "eng")), "Satversmes tiesa ē – court’s")

    def test_bom_utf16(self):
        b = "<p>Тест</p>".encode("utf-16")
        self.assertEqual(zbir.tekst_z_html(zbir.dekoduvaty(b, "ukr")), "Тест")


class RozbirHtml(unittest.TestCase):
    def test_abzatsy_i_perenosy_dzherela(self):
        h = "<html><head><style>p{}</style></head><body><p>Перший\nрядок   абзацу</p><p>Другий<br>рядок</p></body></html>"
        self.assertEqual(zbir.tekst_z_html(h), "Перший рядок абзацу\n\nДругий\nрядок")

    def test_skrypty_i_komentari_vyluchaiutsia(self):
        self.assertEqual(zbir.tekst_z_html("<script>var x=1;</script><!-- c --><p>Текст</p>"), "Текст")


class Daty(unittest.TestCase):
    def test_data_ua(self):
        self.assertEqual(codices.data_ua("2015-11-12"), "12.11.2015")

    def test_data_ne_zaznachena(self):
        self.assertEqual(codices.data_ua("0001-01-01"), "дата не зазначена")
        self.assertEqual(codices.data_ua(""), "дата не зазначена")


if __name__ == "__main__":
    unittest.main()
