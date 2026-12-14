#!/usr/bin/env python3
"""Регресійні приклади індексу CODICES і скрипта codices.py.

Автор: В'ячеслав Плескач
Версія 1.2.0 (14.12.2026): БД конституцій і законів (codices_akty.sqlite) — якщо є в теці індексу.
Версія 1.1.0 (14.12.2026): лічильник результатів задається в прикладі (поле lichylnyk, типово «Знайдено: N»)

Проганяє запити з tests/pryklady.json через codices.py на заданому індексі й перевіряє:
наявність очікуваних кодів précis і фраз, відсутність заборонених (зіпсоване кодування, Traceback),
мінімальну кількість знайденого, код виходу. Мережа не потрібна: індекс береться з теки.

  python3 -I tests/pryklady.py --indeks vykhid                 # у процесі збірки, перед публікацією релізу
  python3 -I tests/pryklady.py --indeks ~/.cache/codices        # у чаті, після змін codices.py
  python3 -I tests/pryklady.py --indeks ~/.cache/codices --skrypt <шлях до копії codices.py>

Код виходу: 0 — усі приклади пройшли; 1 — є збої (перелік у виводі).
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile

TUT = os.path.dirname(os.path.abspath(__file__))


def pidhotuvaty_kesh(indeks, tymch):
    """Тимчасова тека кешу codices.py з посиланнями на файли індексу — щоб скрипт не звертався до релізу."""
    for f in ("codices.sqlite", "codices_teksty.sqlite", "meta.json", "codices_akty.sqlite"):
        dzh = os.path.join(indeks, f)
        if not os.path.exists(dzh):
            if f == "codices_akty.sqlite":
                continue  # конституції й закони — необов'язкові (P19–P20 тоді не пройдуть)
            raise SystemExit(f"У теці {indeks} немає {f}")
        os.symlink(os.path.abspath(dzh), os.path.join(tymch, f))
    open(os.path.join(tymch, ".perevireno"), "w").close()
    meta = json.load(open(os.path.join(indeks, "meta.json"), encoding="utf-8"))
    with open(os.path.join(tymch, ".teksty_sha"), "w") as f:
        f.write((meta.get("teksty") or {}).get("sha256_xz", ""))
    with open(os.path.join(tymch, ".akty_sha"), "w") as f:
        f.write((meta.get("akty") or {}).get("sha256_xz", ""))


def main():
    ap = argparse.ArgumentParser(description="Регресійні приклади codices.py")
    ap.add_argument("--indeks", required=True, help="тека з codices.sqlite, codices_teksty.sqlite, meta.json")
    ap.add_argument("--skrypt", default=os.path.join(TUT, "..", "codices.py"))
    ap.add_argument("--pryklady", default=os.path.join(TUT, "pryklady.json"))
    a = ap.parse_args()
    pryklady = json.load(open(a.pryklady, encoding="utf-8"))
    zboi = []
    with tempfile.TemporaryDirectory() as tymch:
        pidhotuvaty_kesh(os.path.expanduser(a.indeks), tymch)
        env = dict(os.environ, CODICES_CACHE=tymch, PYTHONIOENCODING="utf-8")
        for p in pryklady:
            r = subprocess.run([sys.executable, "-I", a.skrypt] + p["args"], capture_output=True,
                               text=True, env=env, timeout=600)
            vyvid = r.stdout + "\n" + r.stderr
            problemy = []
            if r.returncode != p.get("kod_vykhodu", 0):
                problemy.append(f"код виходу {r.returncode}, очікувано {p.get('kod_vykhodu', 0)}")
            for s in p.get("mistyt", []):
                if s not in vyvid:
                    problemy.append(f"немає «{s}»")
            for s in p.get("ne_mistyt", []):
                if s in vyvid:
                    problemy.append(f"є заборонене «{s}»")
            if "min_znaideno" in p:
                m = re.search(p.get("lichylnyk", r"Знайдено: (\d+)"), vyvid)
                n = int(m.group(1)) if m else 0
                if n < p["min_znaideno"]:
                    problemy.append(f"знайдено {n}, очікувано щонайменше {p['min_znaideno']}")
            stan = "OK" if not problemy else "ЗБІЙ: " + "; ".join(problemy)
            print(f"{p['id']} {p['nazva']}: {stan}", flush=True)
            if problemy:
                zboi.append(p["id"])
                print("   " + vyvid.strip().replace("\n", "\n   ")[:1500])
    print(f"Підсумок: {len(pryklady) - len(zboi)} з {len(pryklady)} прикладів пройшли" +
          (f"; збої: {', '.join(zboi)}" if zboi else ""))
    return 1 if zboi else 0


if __name__ == "__main__":
    sys.exit(main())
