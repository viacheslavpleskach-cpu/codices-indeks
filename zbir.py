#!/usr/bin/env python3
"""Збирач індексу CODICES (précis конституційних і міжнародних судів, Венеційська комісія Ради Європи).

Автор: В'ячеслав Плескач
Версія 1.5.0 (20.12.2026, аудит «Судова практика у документах ВРП», № 22): повнота окремо для переліку (розбіжність із
лічильником сайту за юрисдикціями), карток (найстаріша перевірка) і текстів (найстаріше завантаження, застарілі) — у
meta.json → povnota; «povnyi» — лише коли повні всі три (публікація — коли зібрано всі картки й тексти: розбіжність
переліку з лічильником сайту не зупиняє випуск, а позначається). Повний текст за тим самим шляхом завантажується знову,
коли картку précis змінено (lastModifiedDate новіший за записаний під час завантаження тексту), або старший за
TEKST_STROK_DNIV; облік — kesh/teksty_meta.json; невдале повторне завантаження не видаляє наявного тексту.
Версія 1.4.1 (14.12.2026): конституції й закони без англійського тексту — французькою (akt.mova); закони, які перелік
віддає без перекладу, дочитуються окремо (GET /law/{id}).
Версія 1.4.0 (14.12.2026): конституції й закони — окрема БД codices_akty.sqlite (крок akty; --bez-aktiv — пропустити).
Версія 1.3.0 (14.12.2026): схема індексу 2 — посилання précis на справи ЄСПЛ (espl_posylannia), українські назви
рубрик тезауруса (dovidnyky/tezaurus_ukr.csv → tezaurus.nazva_ukr), французькі повні тексти там, де немає
англійського чи українського (--movy-zapasni), час появи précis (dodano) і novi.json для сповіщень.
Версія 1.2.0 (14.12.2026): юрисдикції Російської Федерації та Білорусі не збираються (правило проєкту СДІ)
Версія 1.1.0 (14.12.2026): повні тексти рішень (англійською й українською) в окремій БД codices_teksty.sqlite

Що робить:
  1. Перелік юрисдикцій і précis — POST /api/search за кожною юрисдикцією сторінками по 100.
  2. Картки — GET /api/precis/{id}; у кеш (gzip) іде лише потрібне: без опису суду і службового
     блоку precisStatus (там дані користувачів сайту).
  3. Довідник тезауруса — GET /api/thesaurus.
  4. Повні тексти рішень мовами --movy-tekstiv (типово eng,ukr), а мовами --movy-zapasni (типово fra) — лише
     тоді, коли тексту основними мовами немає; GET /api/staticFiles/<шлях із картки>;
     сирий HTML у кеш (gzip), у БД — очищений текст.
  5. Індекс SQLite з FTS5 (codices.sqlite), БД повних текстів (codices_teksty.sqlite), meta.json і novi.json
     (précis, що з'явилися за останні 60 днів, з рубриками) — з кешу. Під час побудови розбираються посилання
     précis на справи ЄСПЛ і додаються українські назви рубрик тезауруса.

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
import csv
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

VERSIIA = "1.5.0"
API = "https://codices.coe.int/api"
SAIT = "https://codices.coe.int/codices/documents/precis/"
UA = "SDI-research/1.0"
INTERVAL = 1.0           # не частіше 1 запиту на секунду (від початку попереднього)
SKHEMA_VERSIIA = 2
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

TUT = os.path.dirname(os.path.abspath(__file__))
F_TEZ_UKR = os.path.join(TUT, "dovidnyky", "tezaurus_ukr.csv")
NOVI_DNIV = 60
TEKST_STROK_DNIV = 365   # повний текст, старший за стільки днів, завантажується знову (поступово, у межах --onovyty-maks)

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
        log(f"  УВАГА {krajina}: у переліку {len(set(ids))}, у лічильнику сайту {ochikuvano} (позначається в meta.json → "
            "povnota.perelik)")
    return list(dict.fromkeys(ids))


def povnota_zboru(ids_za_krainamy, lichylnyky, brakuie_kartok, brakuie_tekstiv, kesh, vsi, teksty_meta):
    """Повнота окремо для переліку, карток і текстів (аудит № 22: раніше «povnyi» означав лише, що опрацьовано всі вже
    відомі ID, а розбіжність із лічильником сайту лише журналювалася)."""
    rozb = {kr: {"u_pereliku": len(set(ids)), "lichylnyk_saitu": lichylnyky.get(kr)}
            for kr, ids in ids_za_krainamy.items()
            if lichylnyky.get(kr) is not None and len(set(ids)) != lichylnyky.get(kr)}
    chasy = [os.path.getmtime(shliakh_kartky(kesh, p)) for p in vsi if os.path.exists(shliakh_kartky(kesh, p))]
    naistarisha = dt.datetime.fromtimestamp(min(chasy), dt.timezone.utc).date().isoformat() if chasy else None
    zav = [x.get("zavantazheno") for x in (teksty_meta or {}).values() if x.get("zavantazheno")]
    mezha = (dt.date.today() - dt.timedelta(days=TEKST_STROK_DNIV)).isoformat()
    return {
        "perelik": {"povne": not rozb, "u_pereliku": sum(len(set(x)) for x in ids_za_krainamy.values()),
                    "lichylnyk_saitu": sum(v for k, v in lichylnyky.items() if k in ids_za_krainamy and v is not None),
                    "rozbizhnosti": rozb},
        "kartky": {"povne": brakuie_kartok == 0, "brakuie": brakuie_kartok, "naistarisha_perevirka": naistarisha},
        "teksty": {"povne": brakuie_tekstiv == 0, "brakuie": brakuie_tekstiv, "naistarishyi": min(zav) if zav else None,
                   "zastarili": sum(1 for z in zav if z < mezha), "strok_dniv": TEKST_STROK_DNIV},
    }


def povnyi_indeks(povnota):
    return all(x.get("povne") for x in povnota.values())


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


# ---------- посилання на ЄСПЛ (6.1) ----------
# Джерела: поле «Cross-references» précis (перш за все), headnote і summary — лише речення з явною згадкою ЄСПЛ.
# Номер заяви береться лише в контексті ЄСПЛ: у блоці «European Court of Human Rights:», після «Application no.» /
# «Requête n°» або поруч із назвою справи «X v. Y»; номери офіційних вісників, регламентів і рішень інших судів — ні.
ESPL_MARKER = re.compile(
    r"(?i)European\s+Court\s+of\s+Human\s+Rights|\bECtHR\b|\bECHR\b|\bEur\.?\s*Ct\.?\s*H\.?\s*R\b|"
    r"European\s+Commission\s+of\s+Human\s+Rights|Strasbourg\s+Court|"
    r"Cour\s+europ[ée]enne\s+des\s+droits\s+de\s+l.homme|\bCEDH\b|\bCour\s+EDH\b|"
    r"Commission\s+europ[ée]enne\s+des\s+droits\s+de\s+l.homme")
# «Article 6 ECHR», «Protocol No. 1 ECHR» — це Конвенція, а не Суд
ESPL_KONVENTSIIA = re.compile(
    r"(?i)(?:\b(?:Art(?:icle)?s?|§)\.?\s*[\d§.,()\s]*(?:(?:and|or|et|in\s+conjunction\s+with)\s*[\d§.,()\s]+)*"
    r"(?:of\s+(?:the\s+)?|de\s+la\s+)?|\bProtocols?\s+No\.?\s*\d+\s*(?:to\s+(?:the\s+)?)?)(?:ECHR|CEDH)\b")
ESPL_ZAGOLOVOK = re.compile(
    r"(?i)^(?:(?:decisions?|judg(?:e)?ments?|case-law|jurisprudence|see)\s+(?:of\s+|de\s+)?(?:the\s+|la\s+)?)?"
    r"(?:European\s+Court\s+of\s+Human\s+Rights|ECtHR|ECHR|European\s+Commission\s+of\s+Human\s+Rights|"
    r"Cour\s+europ[ée]enne\s+des\s+droits\s+de\s+l.homme|CEDH|Commission\s+europ[ée]enne\s+des\s+droits\s+de\s+l.homme)"
    r"(?:\s*\([^)]{0,40}\))?\s*:?\s*$")
ESPL_NOMER_KONTEKST = re.compile(
    r"(?i)(?:\bnos?\b\.?|\bn[°º]s?\.?|\bapplications?\b(?:\s+nos?\b\.?)?|\bapp\.\s*nos?\b\.?|\brequ[êe]tes?\b(?:\s+n[°º]s?\.?)?|"
    r"\breq\.\s*n?[°º]?)\s*:?\s*((?:\d{1,6}\s*/\s*(?:(?:19|20)\d{2}|\d{2})(?![\d/])"
    r"(?:\s*(?:,|\band\b|\bet\b|&|;)(?:\s*(?:,|\band\b))?\s*(?=\d{1,6}\s*/\s*\d{2}))?)+)")
ESPL_NOMER_HOLYI = re.compile(r"(?<![\d/.\-])(\d{3,6})\s*/\s*(\d{2})(?![\d/])")
ESPL_NOMER = re.compile(r"(\d{1,6})\s*/\s*(?:19|20)?(\d{2})(?![\d/])")
ESPL_DATA = re.compile(r"\b(\d{1,2})\s*[./]\s*(\d{1,2})\s*[./]\s*((?:19|20)\d{2})\b")
ESPL_KOD = re.compile(r"\b(ECH-\d{4}-[0-9A-Z]{1,2}-\d{3})\b")
_SL = r"[A-ZÀ-ÖØ-ÞŁŚŻŹĆŃČŠŽ][\w'’.&\-À-ÿ]*|\(\w[\w\s.]*\)|\"[^\"]{1,40}\"|“[^”]{1,40}”"
_ZV = r"and|of|the|de|des|du|la|le|les|et|al\.|others|other|for|on|behalf|von|van|der|den|da|di|y|i|&"
ESPL_SPRAVA = re.compile(
    rf"((?:{_SL})(?:,?\s+(?:{_SL}|{_ZV})){{0,12}}?\s+(?:v\.?|c\.|vs\.?)\s+"
    r"(?:the\s+|l[ae']\s*)?[A-ZÀ-ÖČŠŽ][\w'’.\-À-ÿ]*(?:\s+(?:and\s+)?[A-Z][\w'’.\-À-ÿ]*){0,6})")
ESPL_NE_TE = re.compile(r"(?i)gazette|novine|journal\s+officiel|regulation|directive|\(EEC\)|\(EC\)|\(EU\)|official|"
                        r"\blaw\s+no|\bact\s+no|decree|bulletin|constitutional\s+court|supreme\s+court|\bU-[IVX]+-")
ESPL_RECHENNIA = re.compile(r"(?<!\sv\.)(?<!\sc\.)(?<!\bno\.)(?<!nos\.)(?<!\b[A-Z]\.)(?<!Art\.)(?<!para\.)(?<!pp\.)"
                            r"(?<!\bp\.)(?<!\bal\.)(?<!\bdec\.)(?<!\bdéc\.)(?<=[.])\s+(?=[A-Z(«\"])")


def espl_chystyi(t):
    t = re.sub(r"(?i)<br\s*/?>|</p>|</li>|</div>|</tr>", "\n", t or "")
    t = re.sub(r"<[^>]+>", "", t)
    return html.unescape(t).replace("\xa0", " ").replace("­", " ").replace("\t", " ")


def espl_marker(t):
    return ESPL_MARKER.search(ESPL_KONVENTSIIA.sub(" ", t))


def espl_data(t):
    m = ESPL_DATA.search(t)
    if not m:
        return None
    d, mi, r = int(m.group(1)), int(m.group(2)), int(m.group(3))
    return f"{r:04d}-{mi:02d}-{d:02d}" if 1 <= d <= 31 and 1 <= mi <= 12 else None


def espl_nomery_poz(t, v_bloku):
    """[(nomer, pozytsiia)] — як espl_nomery, з місцем у тексті."""
    z = []
    for m in ESPL_NOMER_KONTEKST.finditer(t):
        if not v_bloku:
            pered = t[max(0, m.start() - 160):m.start()]
            zaiava = re.match(r"(?i)applic|app\.|requ|req\.", m.group(0))
            if not (zaiava or re.search(r"\s(?:v\.?|c\.|vs\.?)\s", pered)) or ESPL_NE_TE.search(t[max(0, m.start() - 60):m.start()]):
                continue
        z += [(f"{int(x.group(1))}/{x.group(2)}", m.start(1) + x.start()) for x in ESPL_NOMER.finditer(m.group(1))]
    if v_bloku and not z:
        z = [(f"{int(x.group(1))}/{x.group(2)}", x.start()) for x in ESPL_NOMER_HOLYI.finditer(t)]
    bachyv, rez = set(), []
    for n, p in z:
        if n not in bachyv:
            bachyv.add(n)
            rez.append((n, p))
    return rez


def espl_vytiah(p, v_bloku):
    """Фрагмент → [(nomer, nazva, data, kod_ech)]; кілька справ в одному фрагменті розводяться:
    до номера — найближча назва «X v. Y» перед ним."""
    chyst = ESPL_MARKER.sub(lambda m: " " * len(m.group(0)), ESPL_KONVENTSIIA.sub(lambda m: " " * len(m.group(0)), p))
    spravy = [(m.start(), m.end(), m.group(1)) for m in ESPL_SPRAVA.finditer(chyst)]
    nomery = espl_nomery_poz(p, v_bloku)
    kod = ESPL_KOD.search(p)
    if v_bloku and len(spravy) <= 1:
        nazva = espl_nazva(chyst.lstrip(" ,:-"))
        data = espl_data(p)
        return [(n, nazva, data, kod.group(1) if kod else None) for n, _ in nomery] or \
            ([(None, nazva, data, kod.group(1) if kod else None)] if (nazva or kod) else [])
    rez = []
    for n, poz in nomery:
        pered = [s for s in spravy if s[1] <= poz and poz - s[1] < 250]
        s = pered[-1] if pered else (spravy[0] if len(spravy) == 1 else None)
        nastupna = min([x[0] for x in spravy if x[0] > poz] + [len(p)])
        vikno = p[(s[0] if s else max(0, poz - 120)):nastupna]
        k = ESPL_KOD.search(vikno)
        rez.append((n, espl_nazva(s[2]) if s else None, espl_data(vikno), k.group(1) if k else None))
    if not nomery:
        for i, s in enumerate(spravy):
            vikno = p[s[0]:(spravy[i + 1][0] if i + 1 < len(spravy) else len(p))]
            k = ESPL_KOD.search(vikno)
            if v_bloku or k or len(spravy) == 1:
                rez.append((None, espl_nazva(s[2]), espl_data(vikno), k.group(1) if k else None))
        if not rez and kod:
            rez.append((None, None, espl_data(p), kod.group(1)))
    return rez


def espl_nomery(t, v_bloku):
    """Номери заяв у фрагменті: у блоці ЄСПЛ — будь-які «no. N/РР» (або голі N/РР, якщо інших немає);
    поза блоком — лише після «Application no.» / «Requête» або поруч із назвою справи «X v. Y»."""
    z = []
    for m in ESPL_NOMER_KONTEKST.finditer(t):
        if not v_bloku:
            pered = t[max(0, m.start() - 160):m.start()]
            zaiava = re.match(r"(?i)applic|app\.|requ|req\.", m.group(0))
            if not (zaiava or re.search(r"\s(?:v\.?|c\.|vs\.?)\s", pered)) or ESPL_NE_TE.search(t[max(0, m.start() - 60):m.start()]):
                continue
        z += [f"{int(a)}/{b}" for a, b in ESPL_NOMER.findall(m.group(1))]
    if v_bloku and not z:
        z = [f"{int(a)}/{b}" for a, b in ESPL_NOMER_HOLYI.findall(t)]
    return list(dict.fromkeys(z))


def espl_nazva(t):
    t = re.sub(r"[\x00-\x1f]", " ", t)
    t = re.sub(r"^[\s\-–—•·*\d.)\"“”«»']+", "", t).strip()
    t = ESPL_KOD.sub("", t)
    t = re.sub(r"\[\s*[A-Za-zА-Яа-я]{1,3}\s*\]?", " ", t)
    t = re.sub(r"(?i)^(?:see\s+(?:also\s+)?)?(?:the\s+)?(?:(?:Grand\s+Chamber\s+)?(?:judg(?:e)?ment|decision|arr[êe]t|d[ée]cision)s?"
               r"(?:\s+of\s+(?:the\s+)?[A-Z][\w\s]*?Human\s+Rights)?\s*(?:of|du)?\s*"
               r"(?:\d{1,2}\s*[./]\s*\d{1,2}\s*[./]\s*\d{2,4}|\d{1,2}\s+\w+\s+\d{4})?\s*,?\s*)?"
               r"(?:in\s+(?:the\s+)?|dans\s+l.affaire\s+)?(?:case\s+of\s+|affaire\s+)?", "", t).strip()
    t = re.sub(r"(?i)^.{0,80}?\b(?:case\s+of|affaire)\s+(?=[A-ZÀ-Ö])", "", t)
    m = re.search(r"(?i),?\s*(?:\(\s*d[ée]c\.?\s*\)|\[\s*GC\s*\]|\bnos?\b\.?\s*\d|\bn[°º]|\bapplications?\b|\brequ[êe]te|"
                  r"\b\d{1,2}\s*[./]\s*\d{1,2}\s*[./]\s*\d{4}|\bjudg(?:e)?ment\b|\barr[êe]t\b|\bdecision\b|\bSeries\b|"
                  r"\bSpecial\s+Bulletin\b|\bBulletin\b|\bReports\b|\(\s*\d{4}\s*\)|\b\d{1,2}\s+[A-Z][a-z]+\s+\d{4}|"
                  r"\(\s*application|\bECHR\s+\d{4})", t)
    if m:
        t = t[:m.start()]
    t = re.sub(r"\s+", " ", t).strip(" ,;:.()[]-–")
    return t[:200] if len(t) >= 3 and len(re.findall(r"[A-Za-zÀ-ÿ]", t)) >= 2 else None


def espl_z_bloku(t):
    """Поле «Cross-references»: → [(nomer, nazva, data, kod_ech, sposib, riadok)]."""
    rez, v_bloku, poperedni = [], False, []
    for riadok in espl_chystyi(t).split("\n"):
        r = riadok.strip()
        if not r:
            continue
        if ESPL_ZAGOLOVOK.match(r):
            v_bloku, poperedni = True, []
            continue
        if (r.endswith(":") or (len(r) < 100 and not re.match(r"[-–—•·*]", r) and not re.search(r"\d", r)
                                and re.match(r"(?i)(?:the\s+)?(?:[\w.]+\s+){0,4}(?:court|tribunal|council|commission|committee|"
                                             r"conseil|cour|other|previous|decisions?|case-law|legal\s+norms)", r))) \
                and len(r) < 140 and not ESPL_SPRAVA.search(r) and not ESPL_NOMER.search(r):
            v_bloku, poperedni = False, []
            continue
        if not v_bloku and not espl_marker(r):
            continue
        # продовження попереднього пункту: «Bulletin 1999/3 [ECH-1999-3-009].»
        kod = ESPL_KOD.search(r)
        if v_bloku and poperedni and kod and re.match(r"(?i)(?:special\s+)?bulletin\b", r):
            for i in poperedni:
                if not rez[i][3]:
                    rez[i] = rez[i][:3] + (kod.group(1),) + rez[i][4:]
            continue
        poperedni = []
        for p in [c for c in re.split(r";\s*(?=-?\s*[A-ZÀ-Ö])", r) if c.strip()] or [r]:
            if not v_bloku and not espl_marker(p):
                continue
            vytiah = espl_vytiah(p, v_bloku)
            if v_bloku and poperedni and len(vytiah) == 1 and vytiah[0][0] is None and vytiah[0][1] is None and vytiah[0][3]:
                for i in poperedni:
                    if not rez[i][3]:
                        rez[i] = rez[i][:3] + (vytiah[0][3],) + rez[i][4:]
                continue
            novi = []
            for n, nazva, data, kod in vytiah:
                novi.append(len(rez))
                rez.append((n, nazva, data, kod, "blok" if v_bloku else "tekst", re.sub(r"\s+", " ", p).strip()[:500]))
            poperedni = novi or poperedni
    return rez


def espl_z_tekstu(t):
    """Headnote, summary: речення з явною згадкою ЄСПЛ і номером заяви чи кодом ECH-…"""
    rez = []
    for rech in ESPL_RECHENNIA.split(re.sub(r"\s+", " ", espl_chystyi(t))):
        if not espl_marker(rech):
            continue
        if not (espl_nomery_poz(rech, False) or ESPL_KOD.search(rech)):
            continue
        for n, nazva, data, kod in espl_vytiah(rech, False):
            if n or kod:
                rez.append((n, nazva, data, kod, "tekst", rech.strip()[:500]))
    return rez


def espl_posylannia(pereklady):
    """Сирі посилання précis на ЄСПЛ: англійська версія précis (інакше — перша наявна)."""
    t = pereklady.get("eng") or next(iter(pereklady.values()), {})
    vsi = espl_z_bloku(t.get("crossReference") or "")
    for pole in ("headNote", "summary"):
        vsi += espl_z_tekstu(t.get(pole) or "")
    return vsi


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
  shliakh_eng TEXT, shliakh_fra TEXT, prymitka_eng TEXT, nazva_ukr TEXT, shliakh_ukr TEXT);
CREATE TABLE tezaurus_precis(precis_id TEXT, kod TEXT, PRIMARY KEY(precis_id, kod));
CREATE TABLE pokazhchyk(precis_id TEXT, mova TEXT, poriadok INTEGER, lantsiuh TEXT);
CREATE INDEX i_precis_kod ON precis(kod);
CREATE INDEX i_precis_krajina ON precis(krajina, data);
CREATE INDEX i_precis_dodano ON precis(dodano);
CREATE INDEX i_tez_kod ON tezaurus_precis(kod);
CREATE TABLE espl_posylannia(precis_id TEXT, nomer TEXT, nazva TEXT, data TEXT, kod_ech TEXT, sposib TEXT,
  riadok TEXT);
CREATE INDEX i_espl_nomer ON espl_posylannia(nomer);
CREATE INDEX i_espl_kod ON espl_posylannia(kod_ech);
CREATE INDEX i_espl_precis ON espl_posylannia(precis_id);
CREATE VIRTUAL TABLE poshuk USING fts5(nazva, headnote, summary, pokazhchyk, tezaurus,
  content='pereklad', content_rowid='rowid', tokenize='unicode61 remove_diacritics 2');
"""


def tezaurus_ukr():
    """Неофіційні українські назви рубрик (dovidnyky/tezaurus_ukr.csv; переклад власника ресурсу)."""
    if not os.path.exists(F_TEZ_UKR):
        return {}
    with open(F_TEZ_UKR, encoding="utf-8", newline="") as f:
        return {r["kod"].strip(): r["nazva_ukr"].strip() for r in csv.DictReader(f, delimiter=";") if r.get("nazva_ukr")}


def tezaurus_vuzly(derevo, ukr=None):
    vuzly = []
    ukr = ukr or {}

    def obkhid(n, batko, sh_eng, sh_fra, sh_ukr):
        perevir(n, KLIUCHI_TEZAURUSA, "thesaurus")
        tr = n.get("thesaurusTranslations") or {}
        e = (tr.get("eng") or {}).get("text") or ""
        f = (tr.get("fra") or {}).get("text") or ""
        u = ukr.get(n["indexNumber"], "")
        se = f"{sh_eng} - {e}" if sh_eng else e
        sf = f"{sh_fra} - {f}" if sh_fra else f
        su = f"{sh_ukr} - {u or e}" if sh_ukr else (u or e)
        vuzly.append((n["indexNumber"], batko, n.get("level"), e, f, se, sf,
                      (tr.get("eng") or {}).get("note") or "", u, su))
        for c in n.get("children") or []:
            obkhid(c, n["indexNumber"], se, sf, su)

    for n in derevo:
        obkhid(n, None, "", "", "")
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
    return [(pid,) + z for z in espl_posylannia(tr)]


def zapysaty_espl(con, syri):
    """Посилання на ЄСПЛ: доповнити записи лише з кодом [ECH-…] номером заяви й назвою з précis ЄСПЛ
    (якщо його номер — номер заяви), прибрати повтори в межах précis (перевага — блоку «Cross-references»)."""
    ech = {r[0]: (r[1] or "", r[2] or "") for r in con.execute(
        "SELECT p.kod, p.nomer, t.nazva FROM precis p LEFT JOIN pereklad t ON t.precis_id = p.id AND t.mova = 'eng' "
        "WHERE p.krajina = 'ech'")}
    rez, bachyv = [], {}
    for pid, nomer, nazva, data, kod, sposib, riadok in syri:
        nomery = [nomer]
        if kod and kod in ech:
            n_ech, nazva_ech = ech[kod]
            if not nazva and nazva_ech:
                nazva = re.sub(r"\s*\[[^\]]*\]\s*$", "", espl_chystyi(nazva_ech)).strip() or None
            if not nomer and re.fullmatch(r"\s*\d{1,6}/\d{2}(?:\s*(?:,|and|et)\s*\d{1,6}/\d{2})*\s*", n_ech):
                nomery = [f"{int(a)}/{b}" for a, b in ESPL_NOMER.findall(n_ech)]
        b = bachyv.setdefault(pid, set())
        for n in nomery:
            kliuchi = {x for x in (n and "n:" + n, kod and not n and "k:" + kod,
                                   nazva and not n and "z:" + nazva.lower()) if x}
            if kliuchi & b or not kliuchi:
                continue
            b |= kliuchi
            if n and kod:
                b.add("k:" + kod)
            if n and nazva:
                b.add("z:" + nazva.lower())
            rez.append((pid, n, nazva, data, kod, sposib, riadok))
    con.executemany("INSERT INTO espl_posylannia VALUES(?,?,?,?,?,?,?)", rez)
    return {"riadkiv": len(rez), "precis": len({r[0] for r in rez}), "z_nomerom": sum(1 for r in rez if r[1]),
            "nomeriv": len({r[1] for r in rez if r[1]})}


def pobuduvaty(kesh, vykhid, ids_za_krainamy, krainy_dovidnyk, lichylnyky, tezaurus_derevo, dodano, povnyi, pochatok,
               povnota=None):
    os.makedirs(vykhid, exist_ok=True)
    db = os.path.join(vykhid, "codices.sqlite")
    if os.path.exists(db):
        os.remove(db)
    con = sqlite3.connect(db)
    con.executescript(SKHEMA)
    ukr = tezaurus_ukr()
    vuzly = tezaurus_vuzly(tezaurus_derevo, ukr)
    con.executemany("INSERT OR IGNORE INTO tezaurus VALUES(?,?,?,?,?,?,?,?,?,?)", vuzly)
    bez_ukr = [v[0] for v in vuzly if not v[8]]
    if bez_ukr:
        log(f"УВАГА: рубрик без української назви (dovidnyky/tezaurus_ukr.csv): {len(bez_ukr)} — {', '.join(bez_ukr[:20])}")
    vsogo, brak, espl = 0, 0, []
    for kr, ids in ids_za_krainamy.items():
        k = krainy_dovidnyk.get(kr, {})
        con.execute("INSERT INTO krainy VALUES(?,?,?,?,?)",
                    (kr, k.get("eng"), k.get("fra"), k.get("kontynent"), lichylnyky.get(kr)))
        for pid in ids:
            d = chytaty_kartku(kesh, pid)
            if d is None:
                brak += 1
                continue
            espl += zapysaty(con, d, dodano.get(pid))
            vsogo += 1
    espl_stat = zapysaty_espl(con, espl)
    log(f"Посилання на ЄСПЛ: {espl_stat}")
    zibrano = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
    meta = {"zibrano": zibrano, "precis": vsogo, "brakuie": brak, "yurysdyktsii": len(ids_za_krainamy),
            "povnyi": povnyi and brak == 0, "povnota": povnota or {}, "skhema": SKHEMA_VERSIIA, "zbir_versiia": VERSIIA,
            "pochatok_dodano": pochatok, "dzherelo": DZHERELO, "source": DZHERELO_ENG,
            "umovy": ("Некомерційна неофіційна копія для освітніх і дослідницьких цілей; комерційне використання "
                      "заборонено; не пов'язана з Радою Європи і не схвалена нею; актуальні дані — codices.coe.int."),
            "tezaurus_ukr": {"rubryk": len(vuzly), "bez_ukr": len(bez_ukr),
                             "prymitka": ("Українські назви рубрик — неофіційний переклад власника ресурсу; "
                                          "оригінальні назви не змінено.")},
            "espl": espl_stat}
    for k, v in meta.items():
        con.execute("INSERT INTO meta VALUES(?,?)", (k, json.dumps(v, ensure_ascii=False)))
    con.commit()
    con.execute("INSERT INTO poshuk(poshuk) VALUES('optimize')")
    con.commit()
    meta["novi"] = zapysaty_novi(con, vykhid, zibrano, pochatok)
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


def zapysaty_novi(con, vykhid, zibrano, pochatok):
    """novi.json — précis, що з'явилися в індексі за останні NOVI_DNIV днів, з рубриками (для сповіщень);
    précis першого збору (dodano = день початку обліку) — не нові."""
    mezha = max((dt.date.today() - dt.timedelta(days=NOVI_DNIV)).isoformat(), (pochatok or "") + "T")
    novi = []
    for r in con.execute("SELECT p.id, p.kod, p.krajina, p.data, p.sud, p.nomer, p.dodano, p.url, t.nazva FROM precis p "
                         "LEFT JOIN pereklad t ON t.precis_id = p.id AND t.mova = 'eng' WHERE p.dodano >= ? "
                         "ORDER BY p.dodano DESC, p.data DESC", (mezha,)):
        tez = [x[0] for x in con.execute("SELECT kod FROM tezaurus_precis WHERE precis_id = ? ORDER BY kod", (r[0],))]
        novi.append({"kod": r[1], "krajina": r[2], "data": r[3], "sud": r[4], "nomer": r[5], "dodano": r[6],
                     "nazva": espl_chystyi(r[8] or "").strip(), "tezaurus": tez, "url": r[7]})
    with open(os.path.join(vykhid, "novi.json"), "w", encoding="utf-8") as f:
        json.dump({"zibrano": zibrano, "z": mezha, "dniv": NOVI_DNIV, "precis": novi, "dzherelo": DZHERELO},
                  f, ensure_ascii=False, indent=1)
    return {"z": mezha, "kilkist": len(novi)}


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


def tekst_zapysy(kesh, ids, movy, zapasni=()):
    """(precis_id, kod, mova, shliakh) для повних текстів потрібних мов; мовами `zapasni` — лише якщо
    тексту жодною з основних мов у précis немає."""
    zapysy = []
    for pid in ids:
        d = chytaty_kartku(kesh, pid)
        if not d:
            continue
        usi = [(mova, t["filePath"].replace("\\", "/").lower()) for ft in d.get("fullTexts") or []
               for mova, t in (ft.get("fullTextTranslations") or {}).items() if t.get("filePath")]
        osnovni = [(m, sh) for m, sh in usi if m in movy]
        vybrani = osnovni or [(m, sh) for m, sh in usi if m in zapasni]
        zapysy += [(pid, d.get("referenceCode"), m, sh) for m, sh in vybrani]
    return zapysy


def shliakh_tekstu(kesh, sh):
    return os.path.join(kesh, "teksty", sh + ".gz")


def teksty_do_onovlennia(kesh, zapysy, teksty_meta, maks=None):
    """Шляхи наявних у кеші повних текстів, які треба завантажити знову: картку précis змінено після завантаження
    тексту (той самий шлях — інший документ) або текст старший за TEKST_STROK_DNIV. Найстаріші — першими."""
    mezha = time.time() - TEKST_STROK_DNIV * 86400
    zmina = {}
    for pid, _, _, sh in zapysy:
        d = chytaty_kartku(kesh, pid) or {}
        z = (d.get("lastModifiedDate") or "")[:19]
        zmina[sh] = max(zmina.get(sh, ""), z)
    rez = []
    for sh, z in zmina.items():
        f = shliakh_tekstu(kesh, sh)
        if not os.path.exists(f):
            continue
        zap = (teksty_meta or {}).get(sh) or {}
        if (zap.get("kartka_zmineno") and z and z > zap["kartka_zmineno"]) or os.path.getmtime(f) < mezha:
            rez.append((os.path.getmtime(f), sh))
    rez = [sh for _, sh in sorted(rez)]
    return rez[:maks] if maks else rez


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


# ---------- конституції й закони (6.6) ----------
# GET /constitution — перелік усіх конституцій (останні версії, без тексту); GET /constitution/{constitutionId} —
# документ: розділи (constitutionStructure) і статті (constitutionArticles) з перекладами і рубриками тезауруса на рівні
# статті. GET /law?page=N — закони сторінками по 20 разом зі структурою (lawStructures: плоский перелік вузлів із
# parentId); рубрик тезауруса в законах немає. Увага: x-Pagination.totalPages занижене на 1 — гортаємо, доки є записи.
# validityDate — дата запису чи оновлення документа в CODICES, а не дата чинності редакції (крок 0, 14.12.2026);
# про редакцію свідчать примітки «Amended on …». Мова документа — англійська, а якщо англійського тексту немає —
# французька (рішення власника 14.12.2026). Перелік законів (/law?page=N) віддає лише англійські переклади: закон без
# них дочитується окремо (GET /law/{id}). Конституцію і закони України скрипт codices.py не видає («npa-redaktsii»).
SAIT_AKT = "https://codices.coe.int/codices/documents/{}/{}"
KLIUCHI_KONST_SPYSOK = {"constitutionId", "version", "validityDate", "country", "constitutionTranslations"}
KLIUCHI_KONST = {"constitutionId", "nodes", "country", "constitutionTranslations"}
KLIUCHI_ZAKON = {"id", "country", "lawStructures", "lawTranslations"}


def shliakh_aktu(kesh, cid):
    return os.path.join(kesh, "akty", "konst", cid + ".json.gz")


def zibraty_akty(kesh, termin):
    """Перелік конституцій, документи (лише нові чи змінені за validityDate/version) і всі закони. → (spysok, zakony, povnyi)"""
    spysok = zapyt("constitution")
    if not isinstance(spysok, list) or not spysok:
        raise ZminaAPI("СТОП: змінилася структура відповіді API (constitution)")
    for x in spysok:
        perevir(x, KLIUCHI_KONST_SPYSOK, "constitution")
    spysok = [x for x in spysok if (x.get("country") or "").lower() not in VYKLIUCHENI]
    f_stan = os.path.join(kesh, "akty", "stan.json")
    stan = json.load(open(f_stan, encoding="utf-8")) if os.path.exists(f_stan) else {}
    zavant, povnyi = 0, True
    for x in spysok:
        cid = x["constitutionId"]
        pidpys = f"{x.get('version')}|{x.get('validityDate')}"
        if os.path.exists(shliakh_aktu(kesh, cid)) and stan.get(cid) == pidpys:
            continue
        if time.monotonic() > termin:
            povnyi = False
            log("Ліміт часу: конституції — зупинено")
            break
        d = zapyt(f"constitution/{cid}")
        if d is None:
            continue
        perevir(d, KLIUCHI_KONST, f"constitution/{cid}")
        f = shliakh_aktu(kesh, cid)
        os.makedirs(os.path.dirname(f), exist_ok=True)
        with gzip.open(f + ".tmp", "wt", encoding="utf-8") as fo:
            json.dump(d, fo, ensure_ascii=False)
        os.replace(f + ".tmp", f)
        stan[cid] = pidpys
        zavant += 1
    os.makedirs(os.path.dirname(f_stan), exist_ok=True)
    json.dump(stan, open(f_stan, "w", encoding="utf-8"))
    zakony, storinka = [], 0
    while povnyi:
        d = zapyt(f"law?page={storinka}")
        if not isinstance(d, dict) or "item2" not in d:
            raise ZminaAPI("СТОП: змінилася структура відповіді API (law)")
        if not d["item2"]:
            break
        for z in d["item2"]:
            perevir(z, KLIUCHI_ZAKON, "law")
        zakony += d["item2"]
        storinka += 1
        if storinka > 200:
            raise ZminaAPI("СТОП: API законів повертає записи без кінця (понад 200 сторінок)")
    zakony = [z for z in zakony if (z.get("country") or "").lower() not in VYKLIUCHENI]
    # закони без англійського перекладу перелік віддає порожніми — дочитати документ (там є французький текст)
    for i, z in enumerate(zakony):
        if z.get("lawTranslations") or any(v.get("lawStructureTranslations") for v in z.get("lawStructures") or []):
            continue
        if time.monotonic() > termin:
            povnyi = False
            log("Ліміт часу: закони — зупинено")
            break
        d = zapyt(f"law/{z['id']}")
        if isinstance(d, dict) and d.get("lawStructures"):
            zakony[i] = {**z, **{k: v for k, v in d.items() if k in ("lawStructures", "lawTranslations", "languages")}}
    log(f"Конституції: {len(spysok)} (завантажено нових чи змінених: {zavant}); закони: {len(zakony)}")
    return spysok, zakony, povnyi


SKHEMA_AKTY = """
CREATE TABLE meta(kliuch TEXT PRIMARY KEY, znachennia TEXT);
CREATE TABLE akt(id TEXT PRIMARY KEY, typ TEXT, krajina TEXT, nazva TEXT, prymitka TEXT, versiia INTEGER,
  ostannia INTEGER, zmineno TEXT, rik_zmin TEXT, movy TEXT, statei INTEGER, url TEXT, mova TEXT);
CREATE TABLE vuzol(id INTEGER PRIMARY KEY, akt_id TEXT, vuzol_id TEXT, batko TEXT, riven INTEGER, poriadok INTEGER,
  vyd TEXT, rozdil TEXT, nazva TEXT, tekst TEXT, prymitka TEXT);
CREATE TABLE vuzol_tezaurus(vuzol INTEGER, kod TEXT, PRIMARY KEY(vuzol, kod));
CREATE INDEX i_akt_krajina ON akt(krajina, typ);
CREATE INDEX i_vuzol_akt ON vuzol(akt_id, poriadok);
CREATE INDEX i_vt_kod ON vuzol_tezaurus(kod);
CREATE VIRTUAL TABLE vuzol_poshuk USING fts5(nazva, tekst, content='vuzol', content_rowid='id',
  tokenize='unicode61 remove_diacritics 2');
"""


def _ch(t):
    return espl_chystyi(t or "").strip()


def _rik_zmin(*teksty):
    """Найпізніший рік у примітках «Amended on …» / «as amended …» — орієнтир редакції (не дата чинності)."""
    roky = []
    for t in teksty:
        for m in re.finditer(r"(?i)amend\w*[^\n]{0,300}", t or ""):
            roky += re.findall(r"\b(?:19|20)\d{2}\b", m.group(0))
    return max(roky) if roky else None


def pobuduvaty_akty(kesh, vykhid, spysok, zakony):
    os.makedirs(vykhid, exist_ok=True)
    db = os.path.join(vykhid, "codices_akty.sqlite")
    if os.path.exists(db):
        os.remove(db)
    con = sqlite3.connect(db)
    con.executescript(SKHEMA_AKTY)
    lich = {"konstytutsii": 0, "zakony": 0, "statei": 0, "z_rubrykamy": 0, "fra": [], "bez_tekstu": []}

    def vuzol(akt_id, vid, batko, riven, por, vyd, rozdil, nazva, tekst, prym, tez=()):
        rid = con.execute("INSERT INTO vuzol(akt_id, vuzol_id, batko, riven, poriadok, vyd, rozdil, nazva, tekst, prymitka) "
                          "VALUES(?,?,?,?,?,?,?,?,?,?)", (akt_id, vid, batko, riven, por, vyd, rozdil, nazva, tekst, prym)).lastrowid
        con.execute("INSERT INTO vuzol_poshuk(rowid, nazva, tekst) VALUES(?,?,?)", (rid, nazva, tekst))
        for k in tez:
            con.execute("INSERT OR IGNORE INTO vuzol_tezaurus VALUES(?,?)", (rid, k))
        return rid

    for x in spysok:
        f = shliakh_aktu(kesh, x["constitutionId"])
        if not os.path.exists(f):
            continue
        with gzip.open(f, "rt", encoding="utf-8") as fi:
            d = json.load(fi)
        cid = d["constitutionId"]

        def statti(vuzly):
            for n in vuzly:
                yield from (n.get("constitutionStructure") or {}).get("constitutionArticles") or []
                yield from statti(n.get("children") or [])

        mova = "eng" if any(((s.get("constitutionArticleTranslations") or {}).get("eng") or {}).get("text")
                             for s in statti(d.get("nodes") or [])) else "fra"
        tr_all = d.get("constitutionTranslations") or {}
        tr = tr_all.get(mova) or tr_all.get("eng") or tr_all.get("fra") or {}
        por, statei, prymitky = [0], [0], [tr.get("titleNote") or ""]

        def obkhid(vuzly, batko, riven, shliakh):
            for n in sorted(vuzly, key=lambda v: v.get("order") or 0):
                cs = n.get("constitutionStructure") or {}
                sts = cs.get("constitutionStructureTranslations") or {}
                st = sts.get(mova) or sts.get("eng") or sts.get("fra") or {}
                nazva = _ch(st.get("title"))
                prymitky.append(st.get("note") or "")
                novyi = f"{shliakh} / {nazva}" if shliakh and nazva else (nazva or shliakh)
                por[0] += 1
                vuzol(cid, cs.get("constitutionNodeId") or n.get("id"), batko, riven, por[0], "rozdil", shliakh, nazva,
                      _ch(st.get("text")), _ch(st.get("note")))
                for s in sorted(cs.get("constitutionArticles") or [], key=lambda v: v.get("order") or 0):
                    at = (s.get("constitutionArticleTranslations") or {}).get(mova)
                    if not at:
                        continue
                    por[0] += 1
                    statei[0] += 1
                    prymitky.append(at.get("note") or "")
                    tez = [t.get("indexNumber") for t in s.get("thesaurus") or [] if t.get("indexNumber")]
                    lich["z_rubrykamy"] += bool(tez)
                    vuzol(cid, s.get("id"), cs.get("constitutionNodeId"), riven + 1, por[0], "stattia", novyi,
                          _ch(at.get("title")), _ch(at.get("text")), _ch(at.get("note")), tez)
                obkhid(n.get("children") or [], cs.get("constitutionNodeId"), riven + 1, novyi)

        obkhid(d.get("nodes") or [], None, 0, "")
        if not statei[0]:
            con.execute("DELETE FROM vuzol WHERE akt_id = ?", (cid,))
            lich["bez_tekstu"].append(f"{d.get('country')}: {_ch(tr.get('title'))[:80]}")
            continue
        if mova == "fra":
            lich["fra"].append(f"{d.get('country')}: {_ch(tr.get('title'))[:80]}")
        con.execute("INSERT INTO akt VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)", (
            cid, "konstytutsiia", (d.get("country") or "").lower(), _ch(tr.get("title")), _ch(tr.get("titleNote") or tr.get("text")),
            d.get("version"), int(bool(d.get("isLastVersion"))), (d.get("validityDate") or "")[:10], _rik_zmin(*prymitky),
            ",".join(d.get("languages") or []), statei[0], SAIT_AKT.format("constitution", cid), mova))
        lich["konstytutsii"] += 1
        lich["statei"] += statei[0]

    for z in zakony:
        vuzly = z.get("lawStructures") or []
        mova = "eng" if any((v.get("lawStructureTranslations") or {}).get("eng") for v in vuzly) or \
            (z.get("lawTranslations") or {}).get("eng") else "fra"
        trs = z.get("lawTranslations") or {}
        tr = trs.get(mova) or {}
        if not tr and not any((v.get("lawStructureTranslations") or {}).get(mova) for v in vuzly):
            lich["bez_tekstu"].append(f"{z.get('country')} (закон): {z.get('id')}")
            continue
        nazvy = {v["id"]: _ch(((v.get("lawStructureTranslations") or {}).get(mova) or {}).get("title")) for v in vuzly}
        batky = {v["id"]: v.get("parentId") for v in vuzly}

        def shliakh(vid):
            ch, b, i = [], batky.get(vid), 0
            while b and b in nazvy and i < 20:
                ch.append(nazvy[b])
                b, i = batky.get(b), i + 1
            return " / ".join(reversed([c for c in ch if c]))

        statei = 0
        for i, v in enumerate(sorted(vuzly, key=lambda v: (v.get("index") or 0, v.get("order") or 0)), 1):
            t = (v.get("lawStructureTranslations") or {}).get(mova) or {}
            tekst = _ch(t.get("text"))
            vyd = "stattia" if tekst else "rozdil"
            statei += vyd == "stattia"
            vuzol(z["id"], v["id"], v.get("parentId"), v.get("level") or 0, i, vyd, shliakh(v["id"]), _ch(t.get("title")),
                  tekst, _ch(t.get("note")))
        nazva = _ch(tr.get("title")) or next((n for n in nazvy.values() if n), "")
        if mova == "fra":
            lich["fra"].append(f"{z.get('country')} (закон): {nazva[:80]}")
        con.execute("INSERT INTO akt VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)", (
            z["id"], "zakon", (z.get("country") or "").lower(), nazva, _ch(tr.get("note")), None, 1, None,
            _rik_zmin(tr.get("note"), tr.get("header")), ",".join(z.get("languages") or []), statei,
            SAIT_AKT.format("law", z["id"]), mova))
        lich["zakony"] += 1
        lich["statei"] += statei
    zibrano = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
    meta = {"zibrano": zibrano, **lich, "dzherelo": DZHERELO,
            "prymitka": ("Тексти конституцій і законів — неофіційні переклади з CODICES (англійською, а де її немає — "
                         "французькою); можуть не враховувати пізніших змін "
                         "(дата в CODICES — дата запису, не чинності редакції); перед цитуванням звірити з офіційним "
                         "джерелом держави. Україна — лише «npa-redaktsii».")}
    for k, v in meta.items():
        con.execute("INSERT INTO meta VALUES(?,?)", (k, json.dumps(v, ensure_ascii=False)))
    con.commit()
    con.execute("INSERT INTO vuzol_poshuk(vuzol_poshuk) VALUES('optimize')")
    con.commit()
    con.execute("VACUUM")
    con.close()
    xz = db + ".xz"
    with open(db, "rb") as fi, lzma.open(xz, "wb", preset=6) as fo:
        shutil.copyfileobj(fi, fo, 1 << 20)
    meta.update({"rozmir": os.path.getsize(db), "rozmir_xz": os.path.getsize(xz),
                 "sha256_xz": hashlib.sha256(open(xz, "rb").read()).hexdigest()})
    return meta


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
    ap.add_argument("--bez-aktiv", action="store_true", help="не збирати конституції й закони (codices_akty.sqlite)")
    ap.add_argument("--movy-zapasni", default="fra",
                    help="мови повних текстів, які беруться лише тоді, коли тексту основними мовами немає (порожньо — ні)")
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
        # з версії 1.2.0 — дата й час (UTC, до хвилини): для сповіщень про нові précis за точний проміжок
        sohodni = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M")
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
        zapysy, nemaie, brak_t, teksty_meta = [], set(), [], {}
        if movy:
            f_nem = os.path.join(a.kesh, "teksty_nemaie.json")
            nem = json.load(open(f_nem, encoding="utf-8")) if os.path.exists(f_nem) else {}
            mezha_nem = (dt.date.today() - dt.timedelta(days=30)).isoformat()
            nem = {k: v for k, v in nem.items() if v >= mezha_nem}
            zapasni = [m.strip() for m in a.movy_zapasni.split(",") if m.strip()]
            zapysy = tekst_zapysy(a.kesh, vsi, movy, zapasni)
            shliakhy = list(dict.fromkeys(z[3] for z in zapysy))
            brak_t = [sh for sh in shliakhy if sh not in nem and not os.path.exists(shliakh_tekstu(a.kesh, sh))]
            f_tm = os.path.join(a.kesh, "teksty_meta.json")
            teksty_meta = json.load(open(f_tm, encoding="utf-8")) if os.path.exists(f_tm) else {}
            zmina_kartky = {}
            for pid, _, _, sh in zapysy:
                z = ((chytaty_kartku(a.kesh, pid) or {}).get("lastModifiedDate") or "")[:19]
                zmina_kartky[sh] = max(zmina_kartky.get(sh, ""), z)
            onovyty_t = teksty_do_onovlennia(a.kesh, zapysy, teksty_meta, a.onovyty_maks)
            log(f"Повні тексти ({','.join(movy)}; запасні: {','.join(zapasni) or '—'}): {len(shliakhy)}; у кеші: {len(shliakhy) - len(brak_t) - len(nem)}; "
                f"завантажити: {len(brak_t)}; немає на сайті: {len(nem)}")
            log(f"Повні тексти до повторного завантаження (змінено картку чи старші за {TEKST_STROK_DNIV} дн.): "
                f"{len(onovyty_t)}")
            zt = 0
            for i, sh in enumerate(brak_t + onovyty_t, 1):
                if zupyneno or time.monotonic() > termin:
                    zupyneno = True
                    log(f"Ліміт часу: тексти зупинено після {zt}")
                    break
                if zavantazhyty_tekst(a.kesh, sh):
                    teksty_meta[sh] = {"zavantazheno": dt.date.today().isoformat(), "kartka_zmineno": zmina_kartky.get(sh, "")}
                elif sh in onovyty_t:
                    # документа за цим шляхом на сайті більше немає — наявний текст лишається, позначка для звіту
                    teksty_meta.setdefault(sh, {})["nedostupnyi"] = dt.date.today().isoformat()
                else:
                    nem[sh] = dt.date.today().isoformat()
                zt += 1
                if i % 500 == 0:
                    log(f"  тексти: {i}/{len(brak_t) + len(onovyty_t)}, {time.monotonic() - t0:.0f} с")
            for sh in shliakhy:   # тексти до 1.5.0: дата завантаження — за часом файла, зміна картки — невідома
                f = shliakh_tekstu(a.kesh, sh)
                if sh not in teksty_meta and os.path.exists(f):
                    teksty_meta[sh] = {"zavantazheno": dt.date.fromtimestamp(os.path.getmtime(f)).isoformat(),
                                       "kartka_zmineno": zmina_kartky.get(sh, "")}
            json.dump(teksty_meta, open(f_tm + ".tmp", "w", encoding="utf-8"))
            os.replace(f_tm + ".tmp", f_tm)
            json.dump(nem, open(f_nem, "w", encoding="utf-8"))
            nemaie = set(nem)
            brak_t = [sh for sh in shliakhy if sh not in nemaie and not os.path.exists(shliakh_tekstu(a.kesh, sh))]
            log(f"Завантажено текстів: {zt}; бракує: {len(brak_t)}; немає на сайті: {len(nemaie)}")
        akty = None
        if not a.bez_aktiv and not a.kraini:
            akty = zibraty_akty(a.kesh, termin) if not zupyneno else ([], [], False)
            zupyneno = zupyneno or not akty[2]
        zibrano_vse = not zupyneno and zalyshok == 0 and not brak_t and not a.kraini
        povnota = povnota_zboru(ids_za_krainamy, lichylnyky, zalyshok, len(brak_t), a.kesh, vsi, teksty_meta)
        povnyi = zibrano_vse and povnyi_indeks(povnota)
        if zibrano_vse and not povnyi:
            log(f"Перелік розходиться з лічильником сайту: {povnota['perelik']['rozbizhnosti']} — індекс публікується з "
                "позначкою «povnyi: false» (meta.json → povnota)")
        if a.bez_indeksu:
            return 0 if zibrano_vse else 3
        meta = pobuduvaty(a.kesh, a.vykhid, ids_za_krainamy, dovidnyk, lichylnyky, tezaurus_derevo,
                          dodano, povnyi, pochatok, povnota)
        log(f"Індекс: {meta['precis']} précis, {meta['rozmir'] / 1e6:.1f} МБ, xz {meta['rozmir_xz'] / 1e6:.1f} МБ; "
            f"повний: {meta['povnyi']}; час {time.monotonic() - t0:.0f} с")
        if movy:
            meta["teksty"] = pobuduvaty_teksty(a.kesh, a.vykhid, zapysy, nemaie)
            meta["teksty"]["movy_zboru"] = movy
            meta["teksty"]["movy_zapasni"] = zapasni
            with open(os.path.join(a.vykhid, "meta.json"), "w", encoding="utf-8") as f:
                json.dump(meta, f, ensure_ascii=False, indent=1)
            t = meta["teksty"]
            log(f"Повні тексти: {t['kilkist']} {t['movy']}, {t['rozmir'] / 1e6:.1f} МБ, xz {t['rozmir_xz'] / 1e6:.1f} МБ; "
                f"бракує: {t['brakuie']}; час {time.monotonic() - t0:.0f} с")
        if akty and akty[2]:
            meta["akty"] = pobuduvaty_akty(a.kesh, a.vykhid, akty[0], akty[1])
            with open(os.path.join(a.vykhid, "meta.json"), "w", encoding="utf-8") as f:
                json.dump(meta, f, ensure_ascii=False, indent=1)
            k = meta["akty"]
            log(f"Конституції й закони: {k['konstytutsii']} + {k['zakony']}, статей {k['statei']}, "
                f"{k['rozmir'] / 1e6:.1f} МБ, xz {k['rozmir_xz'] / 1e6:.1f} МБ; французькою: {len(k['fra'])}; без тексту: {len(k['bez_tekstu'])}")
        return 0 if (zibrano_vse and meta["brakuie"] == 0) or a.kraini else 3
    except ZminaAPI as e:
        log(str(e))
        return 2


if __name__ == "__main__":
    sys.exit(main())
