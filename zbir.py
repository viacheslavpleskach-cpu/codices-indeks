#!/usr/bin/env python3
"""Збирач індексу CODICES (précis конституційних і міжнародних судів, Венеційська комісія Ради Європи).

Автор: В'ячеслав Плескач
Версія 1.1.0 (14.12.2026): повні тексти рішень (англійською й українською) в окремій БД codices_teksty.sqlite

Що робить:
  1. Перелік юрисдикцій і précis — POST /api/search за кожною юрисдикцією сторінками по 100.
  2. Картки — GET /api/precis/{id}; у кеш (gzip) іде лише потрібне: без опису суду і службового
     блоку precisStatus (там дані користувачів сайту).
  3. Довідник тезауруса — GET /api/thesaurus.
  4. Повні тексти рішень мовами --movy-tekstiv (типово eng,ukr) — GET /api/staticFiles/<шлях із картки>;
     сирий HTML у кеш (gzip), у БД — очищений текст.
  5. Індекс SQLite з FTS5 (codices.sqlite), БД повних текстів (codices_teksty.sqlite) і meta.json — з кешу.

Правила запитів: не більше 1 запиту на секунду (пауза рахується від початку попереднього запиту),
User-Agent без даних власника, повтор на помилках, кеш — повторно картки не завантажуються
(крім поступового оновлення найстаріших, --onovyty-starshi).

Структура відповідей API перевіряється; якщо вона змінилася, збирач зупиняється з повідомленням.

Запуск (повний збір, кеш у ./kesh, індекс у ./vykhid):
  python3 -I zbir.py --kesh kesh --vykhid vykhid --limit-khv 330
Лише кілька юрисдикцій (перевірка):
  python3 -I zbir.py --kesh kesh --vykhid vykhid --kraini ukr,lat
Код виходу: 0 — індекс повний; 3 — зібрано не все (вичерпано ліміт часу), треба ще запуск;
            2 — помилка або змінилася структура API.
"""
import argparse
import datetime as dt
import gzip
import hashlib
import html
import json
import lzma
import os
import re
import shutil
import sqlite3
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

VERSIIA = "1.2.0"
API = "https://codices.coe.int/api"
SAIT = "https://codices.coe.int/codices/documents/precis/"
UA = "SDI-research/1.0"
INTERVAL = 1.0           # не частіше 1 запиту на секунду (від початку попереднього)
SKHEMA_VERSIIA = 1
# Юрисдикції, які проєкт СДІ повністю ігнорує (правило користувача від 14.12.2026): не збираються,
# не потрапляють в індекс і повні тексти, навіть якщо їх явно вказано в --kraini.
VYKLIUCHENI = frozenset({"rus", "blr"})  # Російська Федерація, Білорусь
DZHERELO = ("CODICES, Європейська комісія «За демократію через право» (Венеційська комісія), "
            "Рада Європи — https://codices.coe.int")
DZHERELO_ENG = ("CODICES, European Commission for Democracy through Law (Venice Commission), "
                "Council of Europe — https://codices.coe.int")

KLIUCHI_POSHUKU = {"hasMoreChildren", "searchResult", "countryFilters"}
KLIUCHI_RIADKA = {"id", "type", "title"}
KLIUCHI_KARTKY = {"id", "referenceCode", "country", "decisionDate", "precisTranslations",
                  "thesaurus", "alphaIndex", "fullTexts", "lastModifiedDate", "court"}
KLIUCHI_PEREKLADU = {"title", "headNote", "summary", "courtName", "decisionNumber"}
KLIUCHI_TEZAURUSA = {"indexNumber", "children", "thesaurusTranslations", "level"}
KLIUCHI_KRAINY = {"countryCode", "countryTranslation", "continent"}

stat = {"zapyty": 0, "bajty": 0, "povtory": 0}
_ostannii = [0.0]


def log(*a):
    print(*a, flush=True)


class ZminaAPI(SystemExit):
    pass


def perevir(obj, kliuchi, de):
    if not isinstance(obj, dict):
        raise ZminaAPI(f"СТОП: змінилася структура відповіді API ({de}): очікувався об'єкт, отримано {type(obj).__name__}")
    brak = kliuchi - set(obj)
    if brak:
        raise ZminaAPI(f"СТОП: змінилася структура відповіді API ({de}): немає ключів {sorted(brak)}")


def zapyt(shliakh, dani=None, sprob=4, syryi=False):
    url = f"{API}/{shliakh}"
    tilo = json.dumps(dani).encode() if dani is not None else None
    zag = {"User-Agent": UA, "Accept": "application/json"}
    if tilo:
        zag["Content-Type"] = "application/json"
    for sproba in range(sprob):
        chekaty = INTERVAL - (time.monotonic() - _ostannii[0])
        if chekaty > 0:
            time.sleep(chekaty)
        _ostannii[0] = time.monotonic()
        try:
            req = urllib.request.Request(url, data=tilo, headers=zag, method="POST" if tilo else "GET")
            with urllib.request.urlopen(req, timeout=120) as v:
                syri = v.read()
            stat["zapyty"] += 1
            stat["bajty"] += len(syri)
            return syri if syryi else json.loads(syri)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            pomylka = f"HTTP {e.code}"
        except Exception as e:  # noqa: BLE001
            pomylka = str(e)[:120]
        stat["povtory"] += 1
        if sproba == sprob - 1:
            raise SystemExit(f"Помилка запиту {shliakh}: {pomylka}")
        log(f"  повтор {sproba + 1} ({pomylka})")
        time.sleep(10 * (sproba + 1))


# ---------- перелік ----------
def poshuk_storinka(krajina, storinka, rozmir=100):
    d = zapyt("search", {"Text": "", "Type": "PRECIS", "Country": krajina, "Page": storinka, "Size": rozmir,
                         "CountryFilterList": [], "ThesaurusFilterList": [], "TreePathList": []})
    perevir(d, KLIUCHI_POSHUKU, "search")
    return d


def yurysdyktsii():
    d = poshuk_storinka("", 0, 10)
    return {f["code"]: f["count"] for f in d["countryFilters"]}


def perelik(krajina, ochikuvano):
    ids, st = [], 0
    while True:
        d = poshuk_storinka(krajina, st)
        for r in d["searchResult"]:
            perevir(r, KLIUCHI_RIADKA, "search.searchResult")
            if r["type"] == "PRECIS":
                ids.append(r["id"])
        if not d["hasMoreChildren"] or not d["searchResult"]:
            break
        st += 1
    if ochikuvano is not None and len(set(ids)) != ochikuvano:
        log(f"  УВАГА {krajina}: у переліку {len(set(ids))}, у лічильнику сайту {ochikuvano}")
    return list(dict.fromkeys(ids))


# ---------- картки ----------
def shliakh_kartky(kesh, pid):
    return os.path.join(kesh, "kartky", pid[:2], pid + ".json.gz")


def zavantazhyty_kartku(kesh, pid):
    d = zapyt(f"precis/{pid}")
    if d is None:
        return False
    perevir(d, KLIUCHI_KARTKY, f"precis/{pid}")
    for x in (d.get("precisTranslations") or {}).values():
        perevir(x, KLIUCHI_PEREKLADU, f"precis/{pid}.precisTranslations")
    for k in ("courtDescription", "precisStatus"):
        d.pop(k, None)
    f = shliakh_kartky(kesh, pid)
    os.makedirs(os.path.dirname(f), exist_ok=True)
    with gzip.open(f + ".tmp", "wt", encoding="utf-8") as fo:
        json.dump(d, fo, ensure_ascii=False)
    os.replace(f + ".tmp", f)
    return True


def chytaty_kartku(kesh, pid):
    f = shliakh_kartky(kesh, pid)
    if not os.path.exists(f):
        return None
    with gzip.open(f, "rt", encoding="utf-8") as fi:
        return json.load(fi)


# ---------- індекс ----------
SKHEMA = """
CREATE TABLE meta(kliuch TEXT PRIMARY KEY, znachennia TEXT);
CREATE TABLE krainy(kod TEXT PRIMARY KEY, nazva_eng TEXT, nazva_fra TEXT, kontynent TEXT, precis INTEGER);
CREATE TABLE precis(
  id TEXT PRIMARY KEY, kod TEXT, krajina TEXT, sud_id TEXT, sud TEXT, palata TEXT, data TEXT, nomer TEXT,
  publikatsiia TEXT, movy TEXT, zmineno TEXT, dodano TEXT, url TEXT, povni_teksty TEXT);
CREATE TABLE pereklad(
  precis_id TEXT, mova TEXT, nazva TEXT, headnote TEXT, summary TEXT, dodatkovo TEXT, posylannia TEXT,
  pokazhchyk TEXT, tezaurus TEXT, PRIMARY KEY(precis_id, mova));
CREATE TABLE tezaurus(kod TEXT PRIMARY KEY, batko TEXT, riven INTEGER, nazva_eng TEXT, nazva_fra TEXT,
  shliakh_eng TEXT, shliakh_fra TEXT, prymitka_eng TEXT);
CREATE TABLE tezaurus_precis(precis_id TEXT, kod TEXT, PRIMARY KEY(precis_id, kod));
CREATE TABLE pokazhchyk(precis_id TEXT, mova TEXT, poriadok INTEGER, lantsiuh TEXT);
CREATE INDEX i_precis_kod ON precis(kod);
CREATE INDEX i_precis_krajina ON precis(krajina, data);
CREATE INDEX i_precis_dodano ON precis(dodano);
CREATE INDEX i_tez_kod ON tezaurus_precis(kod);
CREATE VIRTUAL TABLE poshuk USING fts5(nazva, headnote, summary, pokazhchyk, tezaurus,
  content='pereklad', content_rowid='rowid', tokenize='unicode61 remove_diacritics 2');
"""


def tezaurus_vuzly(derevo):
    vuzly = []

    def obkhid(n, batko, sh_eng, sh_fra):
        perevir(n, KLIUCHI_TEZAURUSA, "thesaurus")
        tr = n.get("thesaurusTranslations") or {}
        e = (tr.get("eng") or {}).get("text") or ""
        f = (tr.get("fra") or {}).get("text") or ""
        se = f"{sh_eng} - {e}" if sh_eng else e
        sf = f"{sh_fra} - {f}" if sh_fra else f
        vuzly.append((n["indexNumber"], batko, n.get("level"), e, f, se, sf,
                      (tr.get("eng") or {}).get("note") or ""))
        for c in n.get("children") or []:
            obkhid(c, n["indexNumber"], se, sf)

    for n in derevo:
        obkhid(n, None, "", "")
    return vuzly


def zapysaty(con, d, dodano):
    pid = d["id"]
    tr = d.get("precisTranslations") or {}
    osn = tr.get("eng") or next(iter(tr.values()), {})
    povni = []
    for ft in d.get("fullTexts") or []:
        for mova, t in (ft.get("fullTextTranslations") or {}).items():
            if t.get("filePath"):
                povni.append({"mova": mova, "shliakh": t["filePath"].replace("\\", "/").lower(),
                              "id": ft.get("id")})
    con.execute("INSERT INTO precis VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
        pid, d.get("referenceCode"), d.get("country"), d.get("court"), osn.get("courtName"),
        osn.get("chamber"), (d.get("decisionDate") or "")[:10], osn.get("decisionNumber"),
        osn.get("officialPublication"), ",".join(sorted(tr)), (d.get("lastModifiedDate") or "")[:10],
        dodano, SAIT + pid, json.dumps(povni, ensure_ascii=False)))
    tez = {}
    for t in d.get("thesaurus") or []:
        kod = t.get("indexNumber")
        if not kod:
            continue
        con.execute("INSERT OR IGNORE INTO tezaurus_precis VALUES(?,?)", (pid, kod))
        for mova, x in (t.get("thesaurusTranslations") or {}).items():
            tez.setdefault(mova, []).append(f"{kod} {x.get('text') or ''}")
    pok = {}
    for a in d.get("alphaIndex") or []:
        slova = " - ".join(x.get("word", "") for x in sorted(a.get("taxon") or [], key=lambda x: x.get("order", 0)))
        mova = a.get("languageCode")
        con.execute("INSERT INTO pokazhchyk VALUES(?,?,?,?)", (pid, mova, a.get("order"), slova))
        pok.setdefault(mova, []).append(slova)
    for mova, x in tr.items():
        r = (x.get("title"), x.get("headNote"), x.get("summary"), "\n".join(pok.get(mova, [])),
             "\n".join(tez.get(mova, [])))
        rid = con.execute("INSERT INTO pereklad VALUES(?,?,?,?,?,?,?,?,?)", (
            pid, mova, r[0], r[1], r[2], x.get("additionnalInformation"), x.get("crossReference"),
            r[3], r[4])).lastrowid
        con.execute("INSERT INTO poshuk(rowid, nazva, headnote, summary, pokazhchyk, tezaurus) VALUES(?,?,?,?,?,?)",
                    (rid,) + r)


def pobuduvaty(kesh, vykhid, ids_za_krainamy, krainy_dovidnyk, lichylnyky, tezaurus_derevo, dodano, povnyi, pochatok):
    os.makedirs(vykhid, exist_ok=True)
    db = os.path.join(vykhid, "codices.sqlite")
    if os.path.exists(db):
        os.remove(db)
    con = sqlite3.connect(db)
    con.executescript(SKHEMA)
    con.executemany("INSERT OR IGNORE INTO tezaurus VALUES(?,?,?,?,?,?,?,?)", tezaurus_vuzly(tezaurus_derevo))
    vsogo, brak = 0, 0
    for kr, ids in ids_za_krainamy.items():
        k = krainy_dovidnyk.get(kr, {})
        con.execute("INSERT INTO krainy VALUES(?,?,?,?,?)",
                    (kr, k.get("eng"), k.get("fra"), k.get("kontynent"), lichylnyky.get(kr)))
        for pid in ids:
            d = chytaty_kartku(kesh, pid)
            if d is None:
                brak += 1
                continue
            zapysaty(con, d, dodano.get(pid))
            vsogo += 1
    zibrano = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
    meta = {"zibrano": zibrano, "precis": vsogo, "brakuie": brak, "yurysdyktsii": len(ids_za_krainamy),
            "povnyi": povnyi and brak == 0, "skhema": SKHEMA_VERSIIA, "zbir_versiia": VERSIIA,
            "pochatok_dodano": pochatok, "dzherelo": DZHERELO, "source": DZHERELO_ENG,
            "umovy": ("Некомерційна неофіційна копія для освітніх і дослідницьких цілей; комерційне використання "
                      "заборонено; не пов'язана з Радою Європи і не схвалена нею; актуальні дані — codices.coe.int.")}
    for k, v in meta.items():
        con.execute("INSERT INTO meta VALUES(?,?)", (k, json.dumps(v, ensure_ascii=False)))
    con.commit()
    con.execute("INSERT INTO poshuk(poshuk) VALUES('optimize')")
    con.commit()
    con.execute("VACUUM")
    con.close()
    xz = db + ".xz"
    with open(db, "rb") as fi, lzma.open(xz, "wb", preset=6) as fo:
        shutil.copyfileobj(fi, fo, 1 << 20)
    meta["rozmir"] = os.path.getsize(db)
    meta["rozmir_xz"] = os.path.getsize(xz)
    meta["sha256_xz"] = hashlib.sha256(open(xz, "rb").read()).hexdigest()
    with open(os.path.join(vykhid, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)
    return meta


# ---------- повні тексти ----------
MOVY_KYRYLYTSI = ("ukr", "rus", "bul", "srb", "mkd", "blr")


def dekoduvaty(b, mova):
    """Кодування файлів CODICES: <meta charset> ненадійний (українські файли позначено windows-1252,
    а насправді windows-1251), тому: BOM → UTF-8, якщо валідний → windows-1251 для кирилиці, інакше windows-1252."""
    if b[:3] == b"\xef\xbb\xbf":
        return b[3:].decode("utf-8", "replace")
    if b[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return b.decode("utf-16", "replace")
    try:
        return b.decode("utf-8")
    except UnicodeDecodeError:
        return b.decode("cp1251" if mova in MOVY_KYRYLYTSI else "cp1252", "replace")


def tekst_z_html(t):
    t = re.sub(r"(?is)<(script|style|head)\b.*?</\1>", " ", t)
    t = re.sub(r"(?is)<!--.*?-->", " ", t)
    t = re.sub(r"\s+", " ", t)
    t = re.sub(r"(?i)<br\s*/?>", "\n", t)
    t = re.sub(r"(?i)</(p|div|h[1-6]|li|tr|table|blockquote)>", "\n\n", t)
    t = re.sub(r"(?i)</t[dh]>", " \t ", t)
    t = re.sub(r"<[^>]+>", " ", t)
    t = html.unescape(t).replace("\xa0", " ")
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r" *\n *", "\n", t)
    return re.sub(r"\n{2,}", "\n\n", t).strip()


def tekst_zapysy(kesh, ids, movy):
    """(precis_id, kod, mova, shliakh) для повних текстів потрібних мов."""
    zapysy = []
    for pid in ids:
        d = chytaty_kartku(kesh, pid)
        if not d:
            continue
        for ft in d.get("fullTexts") or []:
            for mova, t in (ft.get("fullTextTranslations") or {}).items():
                if mova in movy and t.get("filePath"):
                    zapysy.append((pid, d.get("referenceCode"), mova, t["filePath"].replace("\\", "/").lower()))
    return zapysy


def shliakh_tekstu(kesh, sh):
    return os.path.join(kesh, "teksty", sh + ".gz")


def zavantazhyty_tekst(kesh, sh):
    b = zapyt("staticFiles/" + urllib.parse.quote(sh), syryi=True)
    if b is None:
        return False
    f = shliakh_tekstu(kesh, sh)
    os.makedirs(os.path.dirname(f), exist_ok=True)
    with gzip.open(f + ".tmp", "wb") as fo:
        fo.write(b)
    os.replace(f + ".tmp", f)
    return True


def pobuduvaty_teksty(kesh, vykhid, zapysy, nemaie):
    db = os.path.join(vykhid, "codices_teksty.sqlite")
    if os.path.exists(db):
        os.remove(db)
    con = sqlite3.connect(db)
    con.executescript("""
CREATE TABLE tekst(id INTEGER PRIMARY KEY, precis_id TEXT, kod TEXT, mova TEXT, shliakh TEXT, tekst TEXT);
CREATE INDEX i_tekst_kod ON tekst(kod);
CREATE INDEX i_tekst_precis ON tekst(precis_id);
CREATE VIRTUAL TABLE tekst_poshuk USING fts5(tekst, content='tekst', content_rowid='id',
  tokenize='unicode61 remove_diacritics 2');
""")
    movy, brak = {}, 0
    for pid, kod, mova, sh in zapysy:
        f = shliakh_tekstu(kesh, sh)
        if not os.path.exists(f):
            brak += 0 if sh in nemaie else 1
            continue
        with gzip.open(f, "rb") as fi:
            t = tekst_z_html(dekoduvaty(fi.read(), mova))
        if not t:
            continue
        rid = con.execute("INSERT INTO tekst(precis_id, kod, mova, shliakh, tekst) VALUES(?,?,?,?,?)",
                          (pid, kod, mova, sh, t)).lastrowid
        con.execute("INSERT INTO tekst_poshuk(rowid, tekst) VALUES(?,?)", (rid, t))
        movy[mova] = movy.get(mova, 0) + 1
    con.commit()
    con.execute("INSERT INTO tekst_poshuk(tekst_poshuk) VALUES('optimize')")
    con.commit()
    con.execute("VACUUM")
    con.close()
    xz = db + ".xz"
    with open(db, "rb") as fi, lzma.open(xz, "wb", preset=6) as fo:
        shutil.copyfileobj(fi, fo, 1 << 20)
    return {"kilkist": sum(movy.values()), "movy": movy, "brakuie": brak, "nemaie_na_saiti": len(nemaie),
            "rozmir": os.path.getsize(db), "rozmir_xz": os.path.getsize(xz),
            "sha256_xz": hashlib.sha256(open(xz, "rb").read()).hexdigest()}


def main():
    ap = argparse.ArgumentParser(description="Збирач індексу CODICES")
    ap.add_argument("--kesh", default="kesh", help="тека кешу карток (зберігається між запусками)")
    ap.add_argument("--vykhid", default="vykhid", help="тека для codices.sqlite, codices.sqlite.xz, meta.json")
    ap.add_argument("--kraini", default="", help="коди юрисдикцій через кому (типово — усі)")
    ap.add_argument("--limit-khv", type=float, default=330, help="ліміт часу на завантаження карток, хв")
    ap.add_argument("--onovyty-starshi", type=int, default=0,
                    help="перезавантажити картки, старші за N днів (0 — ні)")
    ap.add_argument("--onovyty-maks", type=int, default=1500, help="не більше стількох оновлень за запуск")
    ap.add_argument("--bez-indeksu", action="store_true", help="лише збір у кеш")
    ap.add_argument("--movy-tekstiv", default="eng,ukr", help="мови повних текстів через кому (порожньо — без текстів)")
    a = ap.parse_args()
    t0 = time.monotonic()
    termin = t0 + a.limit_khv * 60
    os.makedirs(a.kesh, exist_ok=True)
    try:
        # довідники
        krainy = zapyt("country")
        if not isinstance(krainy, list) or not krainy:
            raise ZminaAPI("СТОП: змінилася структура відповіді API (country)")
        dovidnyk = {}
        for k in krainy:
            perevir(k, KLIUCHI_KRAINY, "country")
            tr = k.get("countryTranslation") or {}
            kont = ((k.get("continent") or {}).get("continentTranslations") or {}).get("eng", {}).get("name")
            dovidnyk[k["countryCode"]] = {"eng": (tr.get("eng") or {}).get("name"),
                                          "fra": (tr.get("fra") or {}).get("name"), "kontynent": kont}
        tezaurus_derevo = zapyt("thesaurus")
        if not isinstance(tezaurus_derevo, list) or not tezaurus_derevo:
            raise ZminaAPI("СТОП: змінилася структура відповіді API (thesaurus)")
        tezaurus_vuzly(tezaurus_derevo)  # перевірка структури

        lichylnyky = yurysdyktsii()
        kody = [k.strip().lower() for k in a.kraini.split(",") if k.strip()] or sorted(lichylnyky)
        propushcheno = [k for k in kody if k in VYKLIUCHENI]
        kody = [k for k in kody if k not in VYKLIUCHENI]
        if propushcheno:
            log(f"Виключені юрисдикції не збираються: {', '.join(propushcheno)}")
        log(f"Юрисдикцій із précis: {len(lichylnyky)}, précis за лічильниками сайту: {sum(lichylnyky.values())}; "
            f"збираю: {len(kody)}")
        ids_za_krainamy = {}
        for kr in kody:
            ids_za_krainamy[kr] = perelik(kr, lichylnyky.get(kr))
        vsi = [p for ids in ids_za_krainamy.values() for p in ids]
        log(f"Перелік: {len(vsi)} précis, {stat['zapyty']} запитів, {time.monotonic() - t0:.0f} с")

        # дата першої появи в переліку (для команди novi)
        f_dod = os.path.join(a.kesh, "dodano.json")
        dodano = json.load(open(f_dod, encoding="utf-8")) if os.path.exists(f_dod) else {}
        pochatok = dodano.pop("_pochatok", None) or dt.date.today().isoformat()
        sohodni = dt.date.today().isoformat()
        for p in vsi:
            dodano.setdefault(p, sohodni)

        # картки: спершу відсутні, потім найстаріші (поступове оновлення)
        brak = [p for p in vsi if not os.path.exists(shliakh_kartky(a.kesh, p))]
        stari = []
        brak_mn = set(brak)
        if a.onovyty_starshi:
            mezha = time.time() - a.onovyty_starshi * 86400
            stari = sorted((os.path.getmtime(shliakh_kartky(a.kesh, p)), p) for p in vsi
                           if p not in brak_mn and os.path.getmtime(shliakh_kartky(a.kesh, p)) < mezha)
            stari = [p for _, p in stari[:a.onovyty_maks]]
        log(f"Карток у кеші: {len(vsi) - len(brak)}; завантажити: {len(brak)}; оновити: {len(stari)}")
        zrobleno, znykly, zupyneno = 0, 0, False
        for i, p in enumerate(brak + stari, 1):
            if time.monotonic() > termin:
                zupyneno = True
                log(f"Ліміт часу: зупинено після {zrobleno} карток")
                break
            if not zavantazhyty_kartku(a.kesh, p):
                znykly += 1
            zrobleno += 1
            if i % 500 == 0:
                log(f"  картки: {i}/{len(brak) + len(stari)}, {time.monotonic() - t0:.0f} с")
        json.dump({"_pochatok": pochatok, **dodano}, open(f_dod, "w", encoding="utf-8"))
        zalyshok = sum(1 for p in vsi if not os.path.exists(shliakh_kartky(a.kesh, p)))
        log(f"Завантажено карток: {zrobleno} (не знайдено на сервері: {znykly}); бракує: {zalyshok}; "
            f"запитів усього: {stat['zapyty']}, {stat['bajty'] / 1e6:.0f} МБ, повторів: {stat['povtory']}")

        # повні тексти (лише після всіх карток; відсутні на сайті — у переліку, повтор через 30 днів)
        movy = [m.strip() for m in a.movy_tekstiv.split(",") if m.strip()]
        zapysy, nemaie, brak_t = [], set(), []
        if movy:
            f_nem = os.path.join(a.kesh, "teksty_nemaie.json")
            nem = json.load(open(f_nem, encoding="utf-8")) if os.path.exists(f_nem) else {}
            mezha_nem = (dt.date.today() - dt.timedelta(days=30)).isoformat()
            nem = {k: v for k, v in nem.items() if v >= mezha_nem}
            zapysy = tekst_zapysy(a.kesh, vsi, movy)
            shliakhy = list(dict.fromkeys(z[3] for z in zapysy))
            brak_t = [sh for sh in shliakhy if sh not in nem and not os.path.exists(shliakh_tekstu(a.kesh, sh))]
            log(f"Повні тексти ({','.join(movy)}): {len(shliakhy)}; у кеші: {len(shliakhy) - len(brak_t) - len(nem)}; "
                f"завантажити: {len(brak_t)}; немає на сайті: {len(nem)}")
            zt = 0
            for i, sh in enumerate(brak_t, 1):
                if zupyneno or time.monotonic() > termin:
                    zupyneno = True
                    log(f"Ліміт часу: тексти зупинено після {zt}")
                    break
                if not zavantazhyty_tekst(a.kesh, sh):
                    nem[sh] = dt.date.today().isoformat()
                zt += 1
                if i % 500 == 0:
                    log(f"  тексти: {i}/{len(brak_t)}, {time.monotonic() - t0:.0f} с")
            json.dump(nem, open(f_nem, "w", encoding="utf-8"))
            nemaie = set(nem)
            brak_t = [sh for sh in shliakhy if sh not in nemaie and not os.path.exists(shliakh_tekstu(a.kesh, sh))]
            log(f"Завантажено текстів: {zt}; бракує: {len(brak_t)}; немає на сайті: {len(nemaie)}")
        povnyi = not zupyneno and zalyshok == 0 and not brak_t and not a.kraini
        if a.bez_indeksu:
            return 0 if povnyi else 3
        meta = pobuduvaty(a.kesh, a.vykhid, ids_za_krainamy, dovidnyk, lichylnyky, tezaurus_derevo,
                          dodano, povnyi, pochatok)
        log(f"Індекс: {meta['precis']} précis, {meta['rozmir'] / 1e6:.1f} МБ, xz {meta['rozmir_xz'] / 1e6:.1f} МБ; "
            f"повний: {meta['povnyi']}; час {time.monotonic() - t0:.0f} с")
        if movy:
            meta["teksty"] = pobuduvaty_teksty(a.kesh, a.vykhid, zapysy, nemaie)
            meta["teksty"]["movy_zboru"] = movy
            with open(os.path.join(a.vykhid, "meta.json"), "w", encoding="utf-8") as f:
                json.dump(meta, f, ensure_ascii=False, indent=1)
            t = meta["teksty"]
            log(f"Повні тексти: {t['kilkist']} {t['movy']}, {t['rozmir'] / 1e6:.1f} МБ, xz {t['rozmir_xz'] / 1e6:.1f} МБ; "
                f"бракує: {t['brakuie']}; час {time.monotonic() - t0:.0f} с")
        return 0 if meta["povnyi"] or a.kraini else 3
    except ZminaAPI as e:
        log(str(e))
        return 2


if __name__ == "__main__":
    sys.exit(main())
