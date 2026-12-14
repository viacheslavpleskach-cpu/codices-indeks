#!/usr/bin/env python3
"""Пошук практики конституційних і міжнародних судів в індексі CODICES (скіл «praktyka-codices»).

Автор: В'ячеслав Плескач
Версія 1.2.0 (14.12.2026): юрисдикції Російської Федерації (rus) і Білорусі (blr) повністю виключено
— їх немає в жодній команді (правило проєкту СДІ); 1.1.0 — повні тексти рішень (tekst, poshuk --de povnyi)

Індекс (SQLite + FTS5) збирає репозиторій viacheslavpleskach-cpu/codices-indeks і публікує в релізі
«indeks»; скрипт сам завантажує його в ~/.cache/codices (CODICES_CACHE) і далі працює локально.

Джерело даних: CODICES, Європейська комісія «За демократію через право» (Венеційська комісія),
Рада Європи — https://codices.coe.int. Некомерційна неофіційна копія для освітніх і дослідницьких цілей.

Команди:
  indeks [--onovyty]                         стан індексу; завантажити або оновити
  poshuk [фільтри] [--vyvid r.tsv|r.xlsx]    вибірка précis
  kartka <код CODICES або id> [--mova fra]   précis повністю
  tezaurus <слово або код>                   рубрики тезауруса з кількістю précis (з підрубриками)
  krainy [слово]                             юрисдикції з кількістю précis
  novi --z РРРР-ММ-ДД                        précis, що з'явилися в індексі після дати
  zhyvo <код або id>                         картка напряму з API (якщо в індексі ще немає)
  tekst <код> [--mova eng|ukr] [--shukaty "фраза"] [--kontekst 400] [--vyvid f.txt]
                                             повний текст рішення або фрагменти з контекстом
                                             (БД повних текстів завантажується окремо, при першій потребі)

Фільтри poshuk: --tekst (FTS5: "фраза", AND, OR, NOT, префікс*), --pole (nazva, headnote, summary,
pokazhchyk, tezaurus), --de precis|povnyi (де шукати --tekst), --krajina ukr,lat, --kontynent Europe, --vid/--do (дата рішення),
--tezaurus 4.7.4.1.6 (з підрубриками), --pokazhchyk "слово", --sud "слово", --mova eng|fra, --limit.
"""
import argparse
import csv
import datetime as dt
import hashlib
import json
import lzma
import os
import re
import shutil
import sqlite3
import sys
import textwrap
import time
import urllib.request

VERSIIA = "1.2.0"
RELIZ = "https://github.com/viacheslavpleskach-cpu/codices-indeks/releases/download/indeks"
API = "https://codices.coe.int/api"
SAIT = "https://codices.coe.int/codices/documents/precis/"
UA = "SDI-research/1.0"
KESH = os.path.expanduser(os.environ.get("CODICES_CACHE", "~/.cache/codices"))
# Юрисдикції, які проєкт СДІ повністю ігнорує (правило користувача від 14.12.2026): не шукаються, не
# показуються, не рахуються в тезаурусі й переліку юрисдикцій, картки й тексти не видаються.
VYKLIUCHENI = ("rus", "blr")  # Російська Федерація, Білорусь
VYKL_SQL = "p.krajina NOT IN ('rus', 'blr')"
VYKL_POVIDOMLENNIA = "Юрисдикції Російської Федерації та Білорусі виключено з роботи (правило проєкту СДІ)."
DZHERELO = ("Джерело: CODICES, Європейська комісія «За демократію через право» (Венеційська комісія), "
            "Рада Європи — https://codices.coe.int")


def log(*a):
    print(*a, file=sys.stderr, flush=True)


# ---------- індекс ----------
def f_db():
    return os.path.join(KESH, "codices.sqlite")


def f_meta():
    return os.path.join(KESH, "meta.json")


def f_db_t():
    return os.path.join(KESH, "codices_teksty.sqlite")


def lok_meta():
    return json.load(open(f_meta(), encoding="utf-8")) if os.path.exists(f_meta()) else None


def zavantazhyty(url, shliakh):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=900) as r, open(shliakh + ".tmp", "wb") as f:
        shutil.copyfileobj(r, f, 1 << 20)
    os.replace(shliakh + ".tmp", shliakh)


def onovyty(prymusovo=False, tykho=False):
    os.makedirs(KESH, exist_ok=True)
    perev = os.path.join(KESH, ".perevireno")
    lok = lok_meta()
    if (not prymusovo and lok and os.path.exists(f_db()) and os.path.exists(perev)
            and time.time() - os.path.getmtime(perev) < 6 * 3600):
        return True
    try:
        req = urllib.request.Request(f"{RELIZ}/meta.json", headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=60) as r:
            viddal = json.loads(r.read().decode("utf-8"))
    except Exception as e:  # noqa: BLE001
        if not tykho:
            log(f"Реліз індексу недоступний ({e}); {'працюю з локальним індексом' if os.path.exists(f_db()) else 'локального індексу немає'}.")
        return os.path.exists(f_db())
    open(perev, "w").close()
    if not prymusovo and lok and os.path.exists(f_db()) and lok.get("sha256_xz") == viddal.get("sha256_xz"):
        return True
    log(f"Завантажую індекс CODICES від {viddal.get('zibrano', '?')[:10]} "
        f"({viddal.get('rozmir_xz', 0) / 1e6:.0f} МБ; одноразово)…")
    xz = os.path.join(KESH, "codices.sqlite.xz")
    zavantazhyty(f"{RELIZ}/codices.sqlite.xz", xz)
    h = hashlib.sha256()
    with open(xz, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    if viddal.get("sha256_xz") and h.hexdigest() != viddal["sha256_xz"]:
        os.remove(xz)
        raise SystemExit("Індекс пошкоджено під час завантаження (SHA-256 не збігається) — повторіть пізніше.")
    with lzma.open(xz, "rb") as fi, open(f_db() + ".tmp", "wb") as fo:
        shutil.copyfileobj(fi, fo, 1 << 20)
    os.replace(f_db() + ".tmp", f_db())
    os.remove(xz)
    json.dump(viddal, open(f_meta(), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return True


def onovyty_teksty():
    """БД повних текстів (окремий файл релізу) — завантажити, якщо її немає або вона застаріла."""
    m = lok_meta() or {}
    t = m.get("teksty")
    if not t:
        raise SystemExit("У поточному індексі немає повних текстів (реліз без codices_teksty.sqlite.xz). "
                         "Повні тексти — за посиланням із команди kartka.")
    mitka = os.path.join(KESH, ".teksty_sha")
    if os.path.exists(f_db_t()) and os.path.exists(mitka) and open(mitka).read().strip() == t.get("sha256_xz"):
        return
    log(f"Завантажую повні тексти CODICES ({t.get('rozmir_xz', 0) / 1e6:.0f} МБ; одноразово)…")
    xz = f_db_t() + ".xz"
    zavantazhyty(f"{RELIZ}/codices_teksty.sqlite.xz", xz)
    h = hashlib.sha256()
    with open(xz, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    if t.get("sha256_xz") and h.hexdigest() != t["sha256_xz"]:
        os.remove(xz)
        raise SystemExit("Файл повних текстів пошкоджено під час завантаження (SHA-256 не збігається) — повторіть пізніше.")
    with lzma.open(xz, "rb") as fi, open(f_db_t() + ".tmp", "wb") as fo:
        shutil.copyfileobj(fi, fo, 1 << 20)
    os.replace(f_db_t() + ".tmp", f_db_t())
    os.remove(xz)
    open(mitka, "w").write(t.get("sha256_xz", ""))


def pryiednaty_teksty(con):
    onovyty_teksty()
    con.execute("ATTACH DATABASE ? AS t", (f"file:{f_db_t()}?mode=ro",))


def vik(m):
    try:
        z = dt.datetime.fromisoformat(m["zibrano"].replace("Z", "+00:00"))
        return (dt.datetime.now(dt.timezone.utc) - z).days
    except Exception:  # noqa: BLE001
        return None


def zjednannia():
    if not onovyty(tykho=False):
        raise SystemExit("Індексу немає й завантажити його не вдалося — дію зупинено (див. повідомлення вище).")
    m = lok_meta() or {}
    v = vik(m)
    if v is not None and v > 10:
        log(f"УВАГА: індекс старший за 10 днів (зібрано {m.get('zibrano', '?')[:10]}).")
    if m and not m.get("povnyi", True):
        log(f"УВАГА: індекс неповний (бракує карток: {m.get('brakuie', '?')}; юрисдикцій: {m.get('yurysdyktsii', '?')}).")
    con = sqlite3.connect(f"file:{f_db()}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    return con, m


def pidpys(m):
    return f"{DZHERELO}. Індекс від {str(m.get('zibrano', '?'))[:10]}, précis: {m.get('precis', '?')}."


# ---------- допоміжне ----------
def chystyi(t):
    if not t:
        return ""
    t = re.sub(r"(?i)<br\s*/?>", "\n", t)
    t = re.sub(r"(?i)</p>", "\n\n", t)
    t = re.sub(r"<[^>]+>", "", t)
    import html
    return re.sub(r"\n{3,}", "\n\n", html.unescape(t)).strip()


def data_ua(d):
    if not d or d.startswith("0001"):
        return "дата не зазначена"
    try:
        return dt.date.fromisoformat(d).strftime("%d.%m.%Y")
    except Exception:  # noqa: BLE001
        return d or ""


def znaity(con, kod):
    r = con.execute("SELECT * FROM precis WHERE kod = ? OR id = ?", (kod.upper(), kod.lower())).fetchone()
    if not r:
        r = con.execute("SELECT * FROM precis WHERE upper(kod) = upper(?)", (kod,)).fetchone()
    return r


def vyvesty(riadky, kolonky, shliakh):
    if shliakh.endswith(".xlsx"):
        try:
            import openpyxl
            from openpyxl.styles import Font
        except ImportError:
            raise SystemExit("Для .xlsx потрібен openpyxl: python3 -m pip install -q --break-system-packages openpyxl")
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "CODICES"
        ws.append(kolonky)
        for c in ws[1]:
            c.font = Font(bold=True)
        for r in riadky:
            ws.append([r.get(k, "") for k in kolonky])
        if "url" in kolonky:
            j = kolonky.index("url") + 1
            for i in range(2, ws.max_row + 1):
                c = ws.cell(i, j)
                if c.value:
                    c.hyperlink = c.value
        shyryny = {"kod": 18, "data": 11, "krajina": 9, "sud": 28, "nomer": 16, "nazva": 70, "headnote": 90,
                   "tezaurus": 40, "url": 30}
        for j, k in enumerate(kolonky, 1):
            ws.column_dimensions[openpyxl.utils.get_column_letter(j)].width = shyryny.get(k, 18)
        ws.freeze_panes = "A2"
        dz = wb.create_sheet("Джерело")
        dz.append([DZHERELO])
        dz.append(["Некомерційна неофіційна копія для освітніх і дослідницьких цілей; актуальні дані — codices.coe.int."])
        wb.save(shliakh)
    else:
        with open(shliakh, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=kolonky, delimiter="\t", extrasaction="ignore")
            w.writeheader()
            for r in riadky:
                w.writerow({k: (str(r.get(k, "")).replace("\n", " ").replace("\t", " ")) for k in kolonky})
    log(f"Записано: {shliakh} ({len(riadky)} рядків)")


# ---------- команди ----------
def vykliuchenyi_kod(kod):
    """True, якщо код CODICES (RUS-2008-2-002) чи код юрисдикції належить виключеній юрисдикції."""
    return (kod or "").strip().split("-")[0].lower() in VYKLIUCHENI


def k_indeks(a):
    onovyty(prymusovo=a.onovyty)
    m = lok_meta()
    if not m:
        raise SystemExit("Локального індексу немає.")
    print(f"Індекс CODICES: зібрано {m.get('zibrano')}, précis {m.get('precis')}, юрисдикцій {m.get('yurysdyktsii')}, "
          f"повний: {m.get('povnyi')}, вік {vik(m)} дн.; файл {f_db()}")
    print(pidpys(m))


def umovy_poshuku(a, con):
    umovy, par = [VYKL_SQL], []
    if a.krajina:
        k = [x.strip().lower() for x in a.krajina.split(",") if x.strip()]
        if any(x in VYKLIUCHENI for x in k):
            log(f"{VYKL_POVIDOMLENNIA} Пропущено: {', '.join(x for x in k if x in VYKLIUCHENI)}")
            k = [x for x in k if x not in VYKLIUCHENI]
            if not k:
                raise SystemExit(VYKL_POVIDOMLENNIA)
        umovy.append(f"p.krajina IN ({','.join('?' * len(k))})")
        par += k
    if a.kontynent:
        umovy.append("p.krajina IN (SELECT kod FROM krainy WHERE lower(kontynent) LIKE ?)")
        par.append(f"%{a.kontynent.lower()}%")
    if a.vid:
        umovy.append("p.data >= ?")
        par.append(a.vid)
    if a.do:
        umovy.append("p.data <= ?")
        par.append(a.do)
    if a.tezaurus:
        kody = [x.strip() for x in a.tezaurus.split(",") if x.strip()]
        sub = " OR ".join("(kod = ? OR kod LIKE ?)" for _ in kody)
        umovy.append(f"p.id IN (SELECT precis_id FROM tezaurus_precis WHERE {sub})")
        for k in kody:
            par += [k, k + ".%"]
    if a.pokazhchyk:
        umovy.append("p.id IN (SELECT precis_id FROM pokazhchyk WHERE lantsiuh LIKE ?)")
        par.append(f"%{a.pokazhchyk}%")
    if a.sud:
        umovy.append("p.sud LIKE ?")
        par.append(f"%{a.sud}%")
    return umovy, par


def riadok(con, p, mova="eng", snipet=None):
    t = con.execute("SELECT * FROM pereklad WHERE precis_id = ? AND mova = ?", (p["id"], mova)).fetchone() \
        or con.execute("SELECT * FROM pereklad WHERE precis_id = ?", (p["id"],)).fetchone()
    tez = [r[0] for r in con.execute("SELECT kod FROM tezaurus_precis WHERE precis_id = ? ORDER BY kod", (p["id"],))]
    povni = json.loads(p["povni_teksty"] or "[]")
    return {"kod": p["kod"], "data": p["data"], "krajina": p["krajina"], "sud": p["sud"], "nomer": p["nomer"],
            "nazva": chystyi(t["nazva"]) if t else "", "headnote": chystyi(t["headnote"]) if t else "",
            "tezaurus": "; ".join(tez), "povni_movy": ",".join(sorted({x["mova"] for x in povni})),
            "fragment": snipet or "", "dodano": p["dodano"], "id": p["id"], "url": p["url"]}


KOLONKY = ["kod", "data", "krajina", "sud", "nomer", "nazva", "headnote", "tezaurus", "povni_movy", "fragment",
           "dodano", "id", "url"]


def k_poshuk(a):
    con, m = zjednannia()
    umovy, par = umovy_poshuku(a, con)
    if a.tekst and a.de == "povnyi":
        pryiednaty_teksty(con)
        mova_um = "AND tk.mova = ?" if a.mova_tekstu else ""
        sql = (f"SELECT p.*, tk.mova AS m, bm25(tekst_poshuk) AS r, snippet(tekst_poshuk, 0, '[', ']', '…', 24) AS s "
               f"FROM t.tekst_poshuk JOIN t.tekst tk ON tk.id = tekst_poshuk.rowid JOIN precis p ON p.id = tk.precis_id "
               f"WHERE tekst_poshuk MATCH ? {mova_um} {''.join(' AND ' + u for u in umovy)} ORDER BY r")
        try:
            rows = con.execute(sql, [a.tekst] + ([a.mova_tekstu] if a.mova_tekstu else []) + par).fetchall()
        except sqlite3.OperationalError as e:
            raise SystemExit(f"Помилка в запиті --tekst ({e}). Синтаксис FTS5: \"фраза\", AND, OR, NOT, NEAR(...), префікс*, дужки.")
        bachyv, vybir = set(), []
        for r in rows:
            if r["id"] in bachyv:
                continue
            bachyv.add(r["id"])
            vybir.append((r, f"[{r['m']}] " + chystyi(r["s"])))
    elif a.tekst:
        q = a.tekst
        if a.pole:
            q = f"{{{' '.join(a.pole.split(','))}}} : ({q})"
        mova_um = "AND t.mova = ?" if a.mova else ""
        sql = (f"SELECT p.*, t.mova AS m, bm25(poshuk, 3.0, 2.0, 1.0, 1.5, 1.0) AS r, "
               f"snippet(poshuk, -1, '[', ']', '…', 16) AS s "
               f"FROM poshuk JOIN pereklad t ON t.rowid = poshuk.rowid JOIN precis p ON p.id = t.precis_id "
               f"WHERE poshuk MATCH ? {mova_um} {''.join(' AND ' + u for u in umovy)} ORDER BY r")
        try:
            rows = con.execute(sql, [q] + ([a.mova] if a.mova else []) + par).fetchall()
        except sqlite3.OperationalError as e:
            raise SystemExit(f"Помилка в запиті --tekst ({e}). Синтаксис FTS5: \"фраза\", AND, OR, NOT, префікс*, дужки.")
        bachyv, vybir = set(), []
        for r in rows:
            if r["id"] in bachyv:
                continue
            bachyv.add(r["id"])
            vybir.append((r, chystyi(r["s"])))
    else:
        sql = f"SELECT p.* FROM precis p {'WHERE ' + ' AND '.join(umovy) if umovy else ''} ORDER BY p.data DESC"
        vybir = [(r, None) for r in con.execute(sql, par)]
    vsogo = len(vybir)
    if a.limit and not a.vyvid:
        vybir = vybir[:a.limit]
    riadky = [riadok(con, r, a.mova or "eng", s) for r, s in vybir]
    if a.vyvid:
        vyvesty(riadky, KOLONKY, a.vyvid)
    else:
        for x in riadky:
            print(f"{x['kod']} | {data_ua(x['data'])} | {x['sud']} | № {x['nomer']}")
            print(f"   {x['nazva'][:300]}")
            if x["fragment"]:
                print(f"   … {x['fragment'][:300]}")
            print(f"   тезаурус: {x['tezaurus'][:200]} | повні тексти: {x['povni_movy'] or 'немає'} | {x['url']}")
    log(f"Знайдено: {vsogo}" + (f", показано {len(riadky)}" if len(riadky) < vsogo else ""))
    log(pidpys(m))


def druk_kartky(d, mova, m=None, z_api=False):
    print(f"{d['kod']} — {d['sud']} ({d['krajina_nazva']}), рішення від {data_ua(d['data'])} № {d['nomer']}")
    if d.get("palata"):
        print(f"Склад/палата: {d['palata']}")
    if d.get("publikatsiia"):
        print(f"Офіційна публікація: {chystyi(d['publikatsiia'])}")
    t = d["pereklady"].get(mova) or next(iter(d["pereklady"].values()), {})
    print(f"\nНазва ({mova}): {chystyi(t.get('nazva'))}")
    for nazva, k in (("Headnote", "headnote"), ("Summary", "summary"), ("Додаткова інформація", "dodatkovo"),
                     ("Перехресні посилання", "posylannia")):
        v = chystyi(t.get(k))
        if v:
            print(f"\n{nazva}:\n{v}")
    if d["tezaurus"]:
        print("\nТезаурус:")
        for kod, nazva in d["tezaurus"]:
            print(f"  {kod} {nazva}")
    if d["pokazhchyk"]:
        print("\nКлючові слова (алфавітний покажчик):")
        for x in d["pokazhchyk"]:
            print(f"  {x}")
    print("\nПовні тексти: " + ("; ".join(f"{x['mova']}: https://codices.coe.int/api/staticFiles/{x['shliakh']}"
                                         for x in d["povni"]) or "немає"))
    print(f"Сторінка précis: {d['url']}")
    print("\n" + (f"{DZHERELO} (запит до API {dt.date.today():%d.%m.%Y})." if z_api else pidpys(m or {})))


def k_kartka(a):
    con, m = zjednannia()
    p = znaity(con, a.kod)
    if p and vykliuchenyi_kod(p["krajina"]):
        raise SystemExit(VYKL_POVIDOMLENNIA)
    if not p:
        raise SystemExit(f"У індексі немає {a.kod}. Якщо précis новий — спробуйте: zhyvo {a.kod}")
    kr = con.execute("SELECT * FROM krainy WHERE kod = ?", (p["krajina"],)).fetchone()
    per = {r["mova"]: dict(r) for r in con.execute("SELECT * FROM pereklad WHERE precis_id = ?", (p["id"],))}
    tez = [(r["kod"], r["shliakh_eng"]) for r in con.execute(
        "SELECT tp.kod, t.shliakh_eng FROM tezaurus_precis tp LEFT JOIN tezaurus t ON t.kod = tp.kod "
        "WHERE tp.precis_id = ? ORDER BY tp.kod", (p["id"],))]
    pok = [r[0] for r in con.execute("SELECT lantsiuh FROM pokazhchyk WHERE precis_id = ? AND mova = ? ORDER BY poriadok",
                                     (p["id"], a.mova))]
    d = dict(p)
    d.update({"krajina_nazva": kr["nazva_eng"] if kr else p["krajina"], "pereklady": per, "tezaurus": tez,
              "pokazhchyk": pok, "povni": json.loads(p["povni_teksty"] or "[]")})
    druk_kartky(d, a.mova, m)


def k_tezaurus(a):
    con, m = zjednannia()
    q = a.zapyt.strip()
    if re.fullmatch(r"\d+(\.\d+)*", q):
        rows = con.execute("SELECT * FROM tezaurus WHERE kod = ? OR kod LIKE ? ORDER BY kod", (q, q + ".%")).fetchall()
    else:
        rows = con.execute("SELECT * FROM tezaurus WHERE nazva_eng LIKE ? OR nazva_fra LIKE ? OR prymitka_eng LIKE ? "
                           "ORDER BY kod", (f"%{q}%",) * 3).fetchall()
    if not rows:
        raise SystemExit(f"Рубрик за «{q}» не знайдено (тезаурус англійською й французькою; спробуйте англійське слово).")
    for r in rows[:a.limit]:
        n = con.execute("SELECT count(DISTINCT tp.precis_id) FROM tezaurus_precis tp JOIN precis p ON p.id = tp.precis_id "
                        f"WHERE (tp.kod = ? OR tp.kod LIKE ?) AND {VYKL_SQL}",
                        (r["kod"], r["kod"] + ".%")).fetchone()[0]
        vidstup = ("  " * max((r["riven"] or 1) - (rows[0]["riven"] or 1), 0) + "· ") if re.fullmatch(r"\d+(\.\d+)*", q) else ""
        print(f"{vidstup}{r['kod']}  {r['shliakh_eng'] if not vidstup else r['nazva_eng']}  — précis: {n}")
    if len(rows) > a.limit:
        log(f"Показано {a.limit} з {len(rows)} рубрик (--limit)")


def k_krainy(a):
    con, m = zjednannia()
    q = f"%{(a.slovo or '').lower()}%"
    for r in con.execute("SELECT k.*, (SELECT count(*) FROM precis p WHERE p.krajina = k.kod) n, "
                         "(SELECT max(data) FROM precis p WHERE p.krajina = k.kod) ost FROM krainy k "
                         "WHERE k.kod NOT IN ('rus', 'blr') AND (lower(k.kod) LIKE ? OR lower(k.nazva_eng) LIKE ? OR lower(k.nazva_fra) LIKE ?) "
                         "ORDER BY k.kontynent, k.nazva_eng", (q, q, q)):
        print(f"{r['kod']}\t{r['nazva_eng']}\t{r['kontynent']}\tprécis: {r['n']}\tостаннє рішення: {data_ua(r['ost'])}")


def k_novi(a):
    con, m = zjednannia()
    poch = m.get("pochatok_dodano")
    if poch and a.z < poch:
        log(f"Увага: облік появи précis ведеться з {poch}; усе, що було на той день, має дату появи {poch}.")
    rows = con.execute(f"SELECT * FROM precis p WHERE dodano > ? AND {VYKL_SQL} ORDER BY dodano DESC, data DESC", (a.z,)).fetchall()
    riadky = [riadok(con, r) for r in rows]
    if a.vyvid:
        vyvesty(riadky, KOLONKY, a.vyvid)
    else:
        for x in riadky:
            print(f"{x['dodano']} | {x['kod']} | {data_ua(x['data'])} | {x['sud']} | {x['nazva'][:200]}")
    log(f"Нових précis після {a.z}: {len(riadky)}")
    log(pidpys(m))


def api_get(shliakh, dani=None):
    tilo = json.dumps(dani).encode() if dani is not None else None
    zag = {"User-Agent": UA, "Accept": "application/json"}
    if tilo:
        zag["Content-Type"] = "application/json"
    req = urllib.request.Request(f"{API}/{shliakh}", data=tilo, headers=zag, method="POST" if tilo else "GET")
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read())


def k_zhyvo(a):
    kod = a.kod.strip()
    if vykliuchenyi_kod(kod):
        raise SystemExit(VYKL_POVIDOMLENNIA)
    if re.fullmatch(r"[0-9a-fA-F-]{36}", kod):
        pid = kod.lower()
    else:
        krajina = kod.split("-")[0].lower()
        d = api_get("search", {"Text": "", "Type": "PRECIS", "Country": krajina, "ReferenceCode": kod.upper(),
                               "Page": 0, "Size": 10, "CountryFilterList": [], "ThesaurusFilterList": [],
                               "TreePathList": []})
        time.sleep(1)
        zbig = [r for r in d.get("searchResult", []) if r.get("type") == "PRECIS"
                and (r.get("title") or "").upper().startswith(kod.upper())]
        if not zbig:
            raise SystemExit(f"API не знайшов précis {kod}.")
        pid = zbig[0]["id"]
    d = api_get(f"precis/{pid}")
    if vykliuchenyi_kod(d.get("referenceCode")) or vykliuchenyi_kod(str(d.get("country") or "")):
        raise SystemExit(VYKL_POVIDOMLENNIA)
    tr = d.get("precisTranslations") or {}
    osn = tr.get("eng") or next(iter(tr.values()), {})
    karta = {
        "kod": d.get("referenceCode"), "sud": osn.get("courtName"), "krajina_nazva": osn.get("countryName"),
        "data": (d.get("decisionDate") or "")[:10], "nomer": osn.get("decisionNumber"), "palata": osn.get("chamber"),
        "publikatsiia": osn.get("officialPublication"), "url": SAIT + d["id"],
        "pereklady": {m: {"nazva": x.get("title"), "headnote": x.get("headNote"), "summary": x.get("summary"),
                          "dodatkovo": x.get("additionnalInformation"), "posylannia": x.get("crossReference")}
                      for m, x in tr.items()},
        "tezaurus": [(t.get("indexNumber"), ((t.get("thesaurusTranslations") or {}).get("eng") or {}).get("text"))
                     for t in d.get("thesaurus") or []],
        "pokazhchyk": [" - ".join(x.get("word", "") for x in sorted(al.get("taxon") or [], key=lambda x: x.get("order", 0)))
                       for al in d.get("alphaIndex") or [] if al.get("languageCode") == a.mova],
        "povni": [{"mova": mv, "shliakh": t["filePath"].replace("\\", "/").lower()}
                  for ft in d.get("fullTexts") or [] for mv, t in (ft.get("fullTextTranslations") or {}).items()
                  if t.get("filePath")],
    }
    druk_kartky(karta, a.mova, z_api=True)


def k_tekst(a):
    con, m = zjednannia()
    p = znaity(con, a.kod)
    if p and vykliuchenyi_kod(p["krajina"]):
        raise SystemExit(VYKL_POVIDOMLENNIA)
    if not p:
        raise SystemExit(f"У індексі немає {a.kod}.")
    pryiednaty_teksty(con)
    rows = con.execute("SELECT * FROM t.tekst WHERE precis_id = ? ORDER BY mova", (p["id"],)).fetchall()
    if a.mova:
        rows = [r for r in rows if r["mova"] == a.mova] or rows
    if not rows:
        povni = json.loads(p["povni_teksty"] or "[]")
        raise SystemExit(f"Повного тексту англійською чи українською для {p['kod']} в індексі немає. "
                         + ("Є іншими мовами: " + "; ".join(f"{x['mova']}: https://codices.coe.int/api/staticFiles/{x['shliakh']}"
                                                          for x in povni) if povni else "На сайті повного тексту немає."))
    r = rows[0]
    zag = (f"{p['kod']} — {p['sud']}, рішення від {data_ua(p['data'])} № {p['nomer']}; повний текст ({r['mova']}): "
           f"https://codices.coe.int/api/staticFiles/{r['shliakh']}")
    t = r["tekst"]
    if a.shukaty:
        slova = [w for w in re.findall(r"\w+", a.shukaty.lower()) if w]
        fraza = a.shukaty.strip().strip('"').lower()
        tl = t.lower()
        mistsia = [mt.start() for mt in re.finditer(re.escape(fraza), tl)]
        if not mistsia and slova:
            mistsia = [mt.start() for mt in re.finditer(re.escape(slova[0]), tl)
                       if all(w in tl[max(0, mt.start() - a.kontekst): mt.start() + a.kontekst] for w in slova)]
        print(zag)
        if not mistsia:
            print(f"«{a.shukaty}» у тексті не знайдено (пошук без урахування регістру; спробуйте окремі слова).")
            return
        ost = -1
        n = 0
        for poz in mistsia:
            if poz < ost:
                continue
            n += 1
            poch = max(t.rfind("\n", 0, max(0, poz - a.kontekst)) + 1, ost)
            kin = t.find("\n", poz + a.kontekst)
            kin = len(t) if kin < 0 else kin
            ost = kin
            print(f"\n— фрагмент {n} (символ {poz}) —\n{t[poch:kin].strip()}")
        log(f"Збігів: {len(mistsia)}, показано фрагментів: {n}")
    elif a.vyvid:
        open(a.vyvid, "w", encoding="utf-8").write(zag + "\n\n" + t + "\n\n" + DZHERELO + "\n")
        log(f"Записано: {a.vyvid} ({len(t)} символів)")
    else:
        print(zag + "\n")
        print(t)
    log(pidpys(m))


def main():
    ap = argparse.ArgumentParser(description="Пошук в індексі CODICES", formatter_class=argparse.RawDescriptionHelpFormatter,
                                 epilog=textwrap.dedent(__doc__))
    sp = ap.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("indeks")
    s.add_argument("--onovyty", action="store_true")
    s.set_defaults(f=k_indeks)
    s = sp.add_parser("poshuk")
    s.add_argument("--tekst")
    s.add_argument("--pole", help="nazva,headnote,summary,pokazhchyk,tezaurus")
    s.add_argument("--de", choices=["precis", "povnyi"], default="precis", help="де шукати --tekst: précis чи повні тексти")
    s.add_argument("--mova-tekstu", choices=["eng", "ukr"], help="мова повного тексту (з --de povnyi)")
    s.add_argument("--krajina")
    s.add_argument("--kontynent")
    s.add_argument("--vid")
    s.add_argument("--do")
    s.add_argument("--tezaurus")
    s.add_argument("--pokazhchyk")
    s.add_argument("--sud")
    s.add_argument("--mova", choices=["eng", "fra"])
    s.add_argument("--limit", type=int, default=30)
    s.add_argument("--vyvid")
    s.set_defaults(f=k_poshuk)
    s = sp.add_parser("kartka")
    s.add_argument("kod")
    s.add_argument("--mova", default="eng", choices=["eng", "fra"])
    s.set_defaults(f=k_kartka)
    s = sp.add_parser("tezaurus")
    s.add_argument("zapyt")
    s.add_argument("--limit", type=int, default=60)
    s.set_defaults(f=k_tezaurus)
    s = sp.add_parser("krainy")
    s.add_argument("slovo", nargs="?")
    s.set_defaults(f=k_krainy)
    s = sp.add_parser("novi")
    s.add_argument("--z", required=True)
    s.add_argument("--vyvid")
    s.set_defaults(f=k_novi)
    s = sp.add_parser("tekst")
    s.add_argument("kod")
    s.add_argument("--mova", choices=["eng", "ukr"])
    s.add_argument("--shukaty")
    s.add_argument("--kontekst", type=int, default=400)
    s.add_argument("--vyvid")
    s.set_defaults(f=k_tekst)
    s = sp.add_parser("zhyvo")
    s.add_argument("kod")
    s.add_argument("--mova", default="eng", choices=["eng", "fra"])
    s.set_defaults(f=k_zhyvo)
    a = ap.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
