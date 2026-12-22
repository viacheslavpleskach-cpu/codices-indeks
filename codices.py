#!/usr/bin/env python3
"""Пошук практики конституційних і міжнародних судів в індексі CODICES (скіл «praktyka-codices»).

Автор: В'ячеслав Плескач
Версія 1.7.4 (22.12.2026, самоперевірка після аудиту практики): після невдалої активації нового випуску кожен запуск
  попереджає, що індекс старий (раніше наступні 6 год — мовчки); meta.json випуску не того типу — попередній комплект, а не
  AttributeError; кеш карток zhyvo — тимчасовий файл свій у кожного процесу (раніше — збої одночасних запусків).
Версія 1.7.3 (22.12.2026, рецензія раунду 5, Н25 — патч аудитора): lokalni.json, що містить не словник (список, null, рядок,
  число), — як відсутній; раніше — AttributeError.
Версія 1.7.2 (22.12.2026, аудит практики, пакет раунду 5): порожній чи обрізаний meta.json у кеші (втрата живлення) — індекс
  завантажується знову, без мережі — відмова; раніше кожна команда падала, доки кеш не вилучать вручну.
Версія 1.7.1 (21.12.2026, аудит «Судова практика у документах ВРП», живі сценарії пакета раунду 5):
  tekst --mova: коли тексту запитаною мовою немає, прямо сказано, якої мови немає і яка показана (раніше — лише позначка
  «(fra)» у заголовку); tekst --shukaty: «показано місця» — лише коли місця знайдено; літера «İ» (турецькі й
  азербайджанські назви) більше не зсуває показаний фрагмент (у нижньому регістрі вона займає два знаки — зсув до 126
  знаків, 59 із 5 928 текстів); попередження про повноту — без зайвого «;»; indeks: зіпсована локальна база без доступу до релізу —
  відмова й код 1; кілька одночасних процесів — замок кешу: один завантажує, інші чекають і беруть готове (раніше
  з чотирьох одночасних перших запусків три падали, а читач міг дістати базу й meta.json різних випусків; indeks: раніше після попередження друкувався звичайний опис індексу з кодом 0; пошук і картки й тоді зупинялися).
Версія 1.7.0 (20.12.2026, аудит «Судова практика у документах ВРП», рецензія раунду 3):
  Н4 — zhyvo: картка з кешу проходить ту саму перевірку, що й відповідь API (pereviryty_kartku: UUID чи точний код,
       обов'язкові id і referenceCode, виключена юрисдикція), до показу й до запису в кеш; чужа чи неповна картка
       з кешу — запит до API, виключена — зупинка;
  Н5 — кеш до 1.6.0 без перевіреного стану (lokalni.json) не підписується як цілий за неперевіреним SHA архіву —
       завантажується знову;
  № 24 — перехресні посилання на précis виключених юрисдикцій (RUS-…, BLR-…) у kartka / zhyvo не друкуються.
Версія 1.6.0 (20.12.2026, аудит «Судова практика у документах ВРП», етап 4):
  № 22 — повнота індексу окремо для переліку (розбіжність із лічильником сайту), карток і текстів — у попередженні й indeks;
  № 23 — espl і poshuk --espl: точні посилання (за номером заяви чи кодом ECH) окремо від припущень за назвою справи,
         які в лічбу не входять; назва, якою названо різні заяви, — неоднозначна, припущенням не стає; zhyvo — лише
         точний код précis (неоднозначний префікс — помилка з кандидатами) і перевірка, що API повернув запитаний UUID;
  № 32 — SHA-256 обов'язковий для кожного файла релізу; локальний файл перевіряється на зміну; новий індекс
         активується лише після перевірки (інакше — попередній);
  № 33 — один клієнт для codices.coe.int: пауза ≥ 1 с перед кожним запитом, обмежені повтори на 429/5xx
         (Retry-After), зупинка на блокуванні, кеш zhyvo на 24 год;
  № 34 — нуль збігів --tekst: кількості за ширшими варіантами запиту.
Версія 1.4.1 (14.12.2026): porivniannia --tekst (рубрика АБО фраза), мова документа (французькою — де немає англійської)
Версія 1.4.0 (14.12.2026): конституції й закони (akty, akt, porivniannia, poshuk --de akty, kartka --akty)
Версія 1.3.0 (14.12.2026): посилання на справи ЄСПЛ (команда espl, poshuk --espl, блок у kartka), українські назви
рубрик тезауруса (пошук і вивід), французькі повні тексти (там, де немає англійського чи українського),
novi --do / --tezaurus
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
  tezaurus <слово або код>                   рубрики тезауруса з кількістю précis (з підрубриками); слово —
                                             англійською, французькою чи українською
  krainy [слово]                             юрисдикції з кількістю précis
  novi --z РРРР-ММ-ДД [--do …] [--tezaurus …] précis, що з'явилися в індексі з дати (включно) до дати (не включно)
  espl <номер заяви | назва | ECH-…> [--kontynent] [--z-espl] [--vyvid]
                                             précis, що посилаються на справу ЄСПЛ (за державою і датою)
  espl --naichastishi [--kontynent] [--limit] найчастіше цитовані справи ЄСПЛ
  akty [--krajina] [--typ konstytutsiia|zakon] [--slovo]   перелік конституцій і законів (окрема БД, завантажується
                                             при першій потребі; Україна — лише «npa-redaktsii»)
  akt <юрисдикція | id> [--typ] [--stattia "83"] [--shukaty "фраза"] [--vyvid f.txt|f.xlsx]
                                             текст конституції чи закону, статті або фрагментів
  porivniannia --tezaurus <код> [--tekst "фраза"] [--kontynent] [--vyvid r.xlsx]
                                             статті конституцій з рубрикою АБО фразою — порівняльна таблиця
  poshuk --de akty --tekst … [--krajina] [--kontynent] [--tezaurus] [--typ]   пошук у статтях конституцій і законів
  kartka <код> --akty                        + статті конституції держави з тими самими рубриками
  zhyvo <код або id>                         картка напряму з API (якщо в індексі ще немає)
  tekst <код> [--mova eng|ukr|fra] [--shukaty "фраза"] [--kontekst 400] [--vyvid f.txt]
                                             повний текст рішення або фрагменти з контекстом
                                             (БД повних текстів завантажується окремо, при першій потребі)

Фільтри poshuk: --tekst (FTS5: "фраза", AND, OR, NOT, префікс*), --pole (nazva, headnote, summary,
pokazhchyk, tezaurus), --de precis|povnyi (де шукати --tekst), --krajina ukr,lat, --kontynent Europe, --vid/--do (дата рішення),
--tezaurus 4.7.4.1.6 (з підрубриками), --pokazhchyk "слово", --sud "слово", --mova eng|fra, --espl <номер заяви>,
--limit. Повні тексти: --mova-tekstu eng|ukr|fra (французькі — лише для précis без англійського й українського тексту).
Українські назви рубрик — неофіційний переклад власника ресурсу; оригінальні назви не змінено.
"""
import argparse
import contextlib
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
import urllib.error
import urllib.parse
import urllib.request

VERSIIA = "1.7.4"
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
HUDOC_PIDKAZKA = 'python3 -I <тека скіла praktyka-espl>/scripts/hudoc.py meta --zaiava {}'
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


def perevir_meta(m):
    """→ m, якщо meta.json випуску має очікувану будову; інакше ValueError. До 1.7.4 рядок, число чи список замість словника
    (також у «teksty» й «akty») давали AttributeError замість роботи з попереднім цілим комплектом."""
    if not isinstance(m, dict) or not m:
        raise ValueError("meta.json випуску — порожній або не словник")
    chastyny = [m, *(m.get(k) or {} for k in ("teksty", "akty"))]
    if not all(isinstance(x, dict) and isinstance(x.get("rozmir_xz", 0), (int, float)) for x in chastyny) or \
            not isinstance(m.get("zibrano", ""), str):
        raise ValueError("у meta.json випуску дата збирання, розмір чи опис частини — не того типу")
    return m


def lok_meta():
    """meta.json локального комплекту; None — файла немає або він зіпсований (порожній чи обрізаний після втрати живлення):
    тоді комплект завантажується знову, а без мережі — відмова."""
    try:
        with open(f_meta(), encoding="utf-8") as f:
            return perevir_meta(json.load(f))
    except (FileNotFoundError, ValueError):
        return None


def zavantazhyty(url, shliakh):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=900) as r, open(shliakh + ".tmp", "wb") as f:
        shutil.copyfileobj(r, f, 1 << 20)
    os.replace(shliakh + ".tmp", shliakh)


class KomplektNeAktyvovano(Exception):
    """Новий файл релізу не перевірено — не активується (лишається попередній)."""


def sha_failu(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def vidbytok(p):
    st = os.stat(p)
    return [st.st_size, st.st_mtime_ns]


def lok_stan():
    p = os.path.join(KESH, "lokalni.json")
    try:
        with open(p, encoding="utf-8") as f:
            state = json.load(f)
        return state if isinstance(state, dict) else {}
    except (FileNotFoundError, ValueError):
        return {}


def zapysaty_stan(st):
    tmp = os.path.join(KESH, f"lokalni.json.{os.getpid()}.tmp")   # спільний замок можуть тримати кілька процесів
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(st, f, indent=1)
    os.replace(tmp, os.path.join(KESH, "lokalni.json"))


def lok_tsilyi(db, ochikuvanyi_xz):
    """Локальна БД db цила і з комплекту ochikuvanyi_xz (аудит № 32): SHA-256 розпакованого файла збігається із записаним
    під час завантаження; перераховується, коли змінилися розмір чи час зміни."""
    if not os.path.exists(db) or not ochikuvanyi_xz:
        return False
    st = lok_stan()
    z = st.get(os.path.basename(db))
    if not isinstance(z, dict) or z.get("sha256_xz") != ochikuvanyi_xz or not z.get("sha256"):
        return False
    if z.get("vidbytok") == vidbytok(db):
        return True
    if sha_failu(db) != z["sha256"]:
        log(f"Локальний файл {os.path.basename(db)} змінено після завантаження (SHA-256 інший) — буде завантажено знову.")
        return False
    z["vidbytok"] = vidbytok(db)
    zapysaty_stan(st)
    return True


def zavantazhyty_bd(nazva_xz, ochikuvanyi_xz, db, opys):
    """Завантажити <nazva_xz>, перевірити SHA-256 і лише тоді замінити db (без хешу в meta.json — не береться)."""
    if not ochikuvanyi_xz:
        raise KomplektNeAktyvovano(f"у meta.json релізу немає SHA-256 для {nazva_xz}")
    log(f"Завантажую {opys}…")
    xz = db + ".xz"
    try:
        zavantazhyty(f"{RELIZ}/{nazva_xz}", xz)
        if sha_failu(xz) != ochikuvanyi_xz:
            raise KomplektNeAktyvovano(f"{nazva_xz} пошкоджено під час завантаження (SHA-256 не збігається)")
        with lzma.open(xz, "rb") as fi, open(db + ".tmp", "wb") as fo:
            shutil.copyfileobj(fi, fo, 1 << 20)
        os.replace(db + ".tmp", db)
    finally:
        for x in (xz, db + ".tmp"):
            if os.path.exists(x):
                os.remove(x)
    st = lok_stan()
    st[os.path.basename(db)] = {"sha256_xz": ochikuvanyi_xz, "sha256": sha_failu(db), "vidbytok": vidbytok(db)}
    zapysaty_stan(st)


_zamok_keshu = None        # (шлях, відкритий файл) — замок кешу цього процесу


def zamknuty(vykliuchnyi=False, strok=900):
    """Замок кешу між процесами (fcntl.flock на {KESH}/.zamok). Спільний тримається до кінця процесу: поки він читає бази,
    інший процес не замінить комплект; виключний — на час завантаження й заміни. Невдала зміна замка звільняє
    попередній (flock), тож два процеси, що чекають виключного, один одного не блокують. Без fcntl (Windows) — без замка."""
    global _zamok_keshu
    try:
        import fcntl
    except ImportError:
        return
    p = os.path.join(KESH, ".zamok")
    if _zamok_keshu is None or _zamok_keshu[0] != p:
        if _zamok_keshu:
            _zamok_keshu[1].close()
        _zamok_keshu = (p, open(p, "a+b"))
    kinets, skazano = time.time() + strok, False
    while True:
        try:
            fcntl.flock(_zamok_keshu[1], (fcntl.LOCK_EX if vykliuchnyi else fcntl.LOCK_SH) | fcntl.LOCK_NB)
            return
        except OSError:
            if time.time() > kinets:
                raise SystemExit(f"Кеш індексу {KESH} понад {strok // 60} хв зайнятий іншим процесом — дію зупинено; дочекайтеся "
                                 "його завершення й повторіть.")
            if not skazano:
                log("Чекаю: індекс оновлює або читає інший процес…")
                skazano = True
            time.sleep(0.1)


def _svizhyi_i_tsilyi():
    perev, lok = os.path.join(KESH, ".perevireno"), lok_meta()
    return bool(lok and os.path.exists(f_db()) and os.path.exists(perev) and time.time() - os.path.getmtime(perev) < 6 * 3600
                and lok_tsilyi_abo_staryi_stan(f_db(), lok.get("sha256_xz")))


def onovyty(prymusovo=False, tykho=False):
    """Перевірка й оновлення індексу під замком кешу; після повернення процес тримає спільний замок (1.7.1)."""
    os.makedirs(KESH, exist_ok=True)
    zamknuty()
    if not prymusovo and _svizhyi_i_tsilyi():
        return True
    zamknuty(True)      # інший процес міг щойно оновити індекс — _onovyty перевіряє все спочатку
    try:
        return _onovyty(prymusovo, tykho)
    finally:
        zamknuty()


def _onovyty(prymusovo=False, tykho=False):
    perev = os.path.join(KESH, ".perevireno")
    lok = lok_meta()
    if not prymusovo and _svizhyi_i_tsilyi():
        return True
    try:
        req = urllib.request.Request(f"{RELIZ}/meta.json", headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=60) as r:
            viddal = perevir_meta(json.loads(r.read().decode("utf-8")))
    except Exception as e:  # noqa: BLE001
        tsilyi = bool(lok) and lok_tsilyi_abo_staryi_stan(f_db(), lok.get("sha256_xz"))
        if not tykho or (os.path.exists(f_db()) and not tsilyi):
            log(f"Реліз індексу недоступний ({e}); " + ("працюю з локальним індексом." if tsilyi else
                "локального індексу немає або його змінено після завантаження — дію зупинено."))
        return tsilyi
    if not prymusovo and lok and lok.get("sha256_xz") == viddal.get("sha256_xz") and \
            lok_tsilyi_abo_staryi_stan(f_db(), lok.get("sha256_xz")):
        open(perev, "w").close()
        return True
    try:
        if prymusovo or not lok_tsilyi(f_db(), viddal.get("sha256_xz")):
            zavantazhyty_bd("codices.sqlite.xz", viddal.get("sha256_xz"), f_db(),
                            f"індекс CODICES від {viddal.get('zibrano', '?')[:10]} ({viddal.get('rozmir_xz', 0) / 1e6:.0f} МБ; одноразово)")
    except (KomplektNeAktyvovano, OSError, ValueError, lzma.LZMAError) as e:
        with contextlib.suppress(OSError):      # інакше наступні 6 год старий індекс читався б без попередження (1.7.4)
            os.remove(perev)
        if lok and lok_tsilyi(f_db(), lok.get("sha256_xz")):
            log(f"Новий індекс CODICES від {viddal.get('zibrano', '?')[:10]} не активовано ({e}); працюю з попереднім від "
                f"{lok.get('zibrano', '?')[:10]}.")
            return True
        raise SystemExit(f"Індекс CODICES не завантажено ({e}) — дію зупинено; назвіть користувачу дію і причину.")
    tmp = f_meta() + ".tmp"
    json.dump(viddal, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(tmp, f_meta())
    open(perev, "w").close()
    return True


def lok_tsilyi_abo_staryi_stan(db, sha_xz):
    """Старий кеш без перевіреного стану потребує повторного завантаження."""
    return lok_tsilyi(db, sha_xz)


def pid_vykliuchnym(klyuch, db, zavantazhennia):
    """Дозавантажити частину klyuch (teksty, akty) під виключним замком, якщо її немає чи вона не з цього випуску. Поки
    процес чекав замка, інший міг замінити весь індекс — тоді вже відкрита база précis застаріла: зупинка."""
    m = lok_meta() or {}
    if lok_tsilyi(db, (m.get(klyuch) or {}).get("sha256_xz")):
        return
    zamknuty(True)
    try:
        if (lok_meta() or {}).get("sha256_xz") != m.get("sha256_xz"):
            raise SystemExit("Індекс щойно оновив інший процес — повторіть команду.")
        zavantazhennia()
    finally:
        zamknuty()


def onovyty_teksty():
    """БД повних текстів (окремий файл релізу) — завантажити, якщо її немає або вона застаріла."""
    pid_vykliuchnym("teksty", f_db_t(), _onovyty_teksty)


def _onovyty_teksty():
    m = lok_meta() or {}
    t = m.get("teksty")
    if not t:
        raise SystemExit("У поточному індексі немає повних текстів (реліз без codices_teksty.sqlite.xz). "
                         "Повні тексти — за посиланням із команди kartka.")
    mitka = os.path.join(KESH, ".teksty_sha")
    if os.path.exists(mitka) and open(mitka).read().strip() == t.get("sha256_xz"):
        lok_tsilyi_abo_staryi_stan(f_db_t(), t.get("sha256_xz"))   # кеш до 1.6.0
        os.remove(mitka)
    if lok_tsilyi(f_db_t(), t.get("sha256_xz")):
        return
    try:
        zavantazhyty_bd("codices_teksty.sqlite.xz", t.get("sha256_xz"), f_db_t(),
                        f"повні тексти CODICES ({t.get('rozmir_xz', 0) / 1e6:.0f} МБ; одноразово)")
    except (KomplektNeAktyvovano, OSError, ValueError, lzma.LZMAError) as e:
        raise SystemExit(f"Повні тексти не завантажено ({e}) — повторіть пізніше; назвіть користувачу дію і причину.")


def f_db_a():
    return os.path.join(KESH, "codices_akty.sqlite")


def onovyty_akty():
    """БД конституцій і законів (окремий файл релізу) — завантажити, якщо її немає або вона застаріла."""
    pid_vykliuchnym("akty", f_db_a(), _onovyty_akty)


def _onovyty_akty():
    m = lok_meta() or {}
    t = m.get("akty")
    if not t:
        raise SystemExit("У поточному індексі немає конституцій і законів (реліз без codices_akty.sqlite.xz). "
                         "Оновіть індекс (indeks --onovyty) або повторіть після найближчої збірки.")
    mitka = os.path.join(KESH, ".akty_sha")
    if os.path.exists(mitka) and open(mitka).read().strip() == t.get("sha256_xz"):
        lok_tsilyi_abo_staryi_stan(f_db_a(), t.get("sha256_xz"))   # кеш до 1.6.0
        os.remove(mitka)
    if lok_tsilyi(f_db_a(), t.get("sha256_xz")):
        return
    try:
        zavantazhyty_bd("codices_akty.sqlite.xz", t.get("sha256_xz"), f_db_a(),
                        f"конституції й закони CODICES ({t.get('rozmir_xz', 0) / 1e6:.0f} МБ; одноразово)")
    except (KomplektNeAktyvovano, OSError, ValueError, lzma.LZMAError) as e:
        raise SystemExit(f"Конституції й закони не завантажено ({e}) — повторіть пізніше; назвіть користувачу дію і причину.")


def pryiednaty_akty(con):
    onovyty_akty()
    con.execute("ATTACH DATABASE ? AS a", (f"file:{f_db_a()}?mode=ro",))


ZASTEREZHENNIA_AKTY = ("Тексти конституцій і законів — неофіційні переклади з CODICES (англійською, а де її немає — "
                       "французькою); можуть не враховувати пізніших змін "
                       "(«у CODICES з» — дата запису, а не чинності редакції; «зміни до» — найпізніший рік у примітках "
                       "«Amended…»). Перед цитуванням звірити з офіційним джерелом держави. Конституцію і закони України — "
                       "лише зі скіла «npa-redaktsii».")
TYPY_AKTIV = {"konstytutsiia": "конституція", "zakon": "закон"}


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
        log(f"УВАГА: індекс неповний (бракує карток: {m.get('brakuie', '?')}; юрисдикцій: {m.get('yurysdyktsii', '?')})"
            + povnota_tekst(m) + ".")
    elif m and povnota_tekst(m):
        log("Увага щодо повноти: " + povnota_tekst(m).lstrip("; ") + ".")
    con = sqlite3.connect(f"file:{f_db()}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    con.create_function("bez_diakrytyky", 1, bez_diakrytyky, deterministic=True)
    return con, m


def povnota_tekst(m):
    """Повнота за meta.json → povnota (аудит № 22): перелік проти лічильника сайту, найстаріша перевірка карток і текстів."""
    p = (m or {}).get("povnota") or {}
    dod = []
    pr = p.get("perelik") or {}
    if pr and not pr.get("povne", True):
        dod.append("перелік розходиться з лічильником сайту — " + ", ".join(
            f"{k}: {v.get('u_pereliku')} з {v.get('lichylnyk_saitu')}" for k, v in (pr.get("rozbizhnosti") or {}).items()))
    k = p.get("kartky") or {}
    if k.get("naistarisha_perevirka"):
        dod.append(f"найстаріша перевірка картки précis — {k['naistarisha_perevirka']}")
    t = p.get("teksty") or {}
    if t.get("naistarishyi"):
        dod.append(f"найстаріший повний текст — {t['naistarishyi']}" + (f" (старших за {t.get('strok_dniv')} дн.: "
                                                                          f"{t['zastarili']})" if t.get("zastarili") else ""))
    return ("; " + "; ".join(dod)) if dod else ""


def pidpys(m):
    return f"{DZHERELO}. Індекс від {str(m.get('zibrano', '?'))[:10]}, précis: {m.get('precis', '?')}."


def ye_tablytsia(con, nazva):
    return con.execute("SELECT 1 FROM sqlite_master WHERE name = ?", (nazva,)).fetchone() is not None


def ye_kolonka(con, tablytsia, kolonka):
    return any(r[1] == kolonka for r in con.execute(f"PRAGMA table_info({tablytsia})"))


def vymahaie_skhemu2(con, shcho):
    if not ye_tablytsia(con, "espl_posylannia"):
        raise SystemExit(f"{shcho}: потрібен індекс схеми 2 (з 14.12.2026). Оновіть: indeks --onovyty "
                         "(якщо реліз ще старий — повторіть після найближчої збірки).")


def rubryky(con, kody):
    """«код українська назва (англійська назва)» для списку кодів."""
    if not kody:
        return []
    ukr = ye_kolonka(con, "tezaurus", "nazva_ukr")
    rez = []
    for k in kody:
        r = con.execute(f"SELECT nazva_eng{', nazva_ukr' if ukr else ''} FROM tezaurus WHERE kod = ?", (k,)).fetchone()
        if not r:
            rez.append(k)
            continue
        e = chystyi(r[0])
        u = chystyi(r[1]) if ukr and r[1] else ""
        rez.append(f"{k} {u} ({e})" if u else f"{k} {e}")
    return rez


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
    teka_dlia(shliakh)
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
                   "tezaurus": 30, "rubryky": 60, "espl": 30, "url": 30}
        for j, k in enumerate(kolonky, 1):
            ws.column_dimensions[openpyxl.utils.get_column_letter(j)].width = shyryny.get(k, 18)
        ws.freeze_panes = "A2"
        dz = wb.create_sheet("Джерело")
        dz.append([DZHERELO])
        dz.append(["Некомерційна неофіційна копія для освітніх і дослідницьких цілей; актуальні дані — codices.coe.int."])
        dz.append(["Українські назви рубрик тезауруса — неофіційний переклад власника ресурсу; оригінальні назви не змінено."])
        wb.save(shliakh)
    else:
        with open(shliakh, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=kolonky, delimiter="\t", extrasaction="ignore")
            w.writeheader()
            for r in riadky:
                w.writerow({k: (str(r.get(k, "")).replace("\n", " ").replace("\t", " ")) for k in kolonky})
    log(f"Записано: {shliakh} ({len(riadky)} рядків)")


# ---------- перевірка введення (з 19.12.2026; ті самі правила — у hudoc.py і cjeu.py) ----------
def data_iso(s, nazva="--vid"):
    """Дата РРРР-ММ-ДД, ДД.ММ.РРРР чи РРРР → РРРР-ММ-ДД; неіснуюча дата чи інший формат — помилка (раніше фільтр
    мовчки зникав: дати порівнювалися як рядки, і «01.01.2020» пропускала все)."""
    if not s:
        return s
    t = s.strip()
    m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", t)
    if m:
        r, mi, d = m.groups()
    elif re.fullmatch(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", t):
        d, mi, r = t.split(".")
    elif re.fullmatch(r"\d{4}", t):
        r, mi, d = t, "12" if nazva == "--do" else "1", "31" if nazva == "--do" else "1"
    else:
        raise SystemExit(f"{nazva}: «{s}» — дата має бути РРРР-ММ-ДД, ДД.ММ.РРРР або РРРР")
    try:
        return dt.date(int(r), int(mi), int(d)).isoformat()
    except ValueError:
        raise SystemExit(f"{nazva}: «{s}» — такої дати немає")


def teka_dlia(shliakh):
    """Створює теку для файла виводу (раніше — FileNotFoundError з traceback)."""
    d = os.path.dirname(os.path.abspath(shliakh or "."))
    if shliakh and not os.path.isdir(d):
        os.makedirs(d, exist_ok=True)


DEFISY = str.maketrans({"\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2013": "-", "\u00ad": ""})
APOSTROFY = str.maketrans({c: "'" for c in "’ʼ`´‘′"})


def fts_zapyt(q):
    """Запит FTS5: слова з дефісом, апострофом чи косою рискою поза лапками беруться в лапки (FTS5 читає «self-government»
    як стовпець «government», а «judge's» — як помилку синтаксису); нерозривні дефіси й варіанти апострофа зводяться."""
    q = (q or "").translate(DEFISY).translate(APOSTROFY)
    chastyny = re.split(r'("[^"]*")', q)
    for i, ch in enumerate(chastyny):
        if i % 2:
            continue
        chastyny[i] = re.sub(r"(?<![\w\"])(\w+(?:[-'/]\w+)+)(\*?)(?![\w\"])",
                             lambda m: f'"{m.group(1)}"' + m.group(2), ch)
    return "".join(chastyny)


def bez_diakrytyky(s):
    """Для порівняння назв: «Ástráðsson» → «astradsson» (ð, þ, ø, ł, đ, ß — теж)."""
    import unicodedata
    s = (s or "").lower().translate(str.maketrans({"ð": "d", "þ": "th", "ø": "o", "ł": "l", "đ": "d", "ß": "ss", "æ": "ae", "œ": "oe"}))
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


KONTYNENTY = {"Europe": ["europa", "європа", "eu"], "Americas": ["america", "америка"], "Africa": ["африка"],
              "Asia": ["азія", "азия"]}
POLIA = ("nazva", "headnote", "summary", "pokazhchyk", "tezaurus")


def pereviryty_argumenty(a):
    """Невідомі значення фільтрів — помилка з переліком, а не «Знайдено: 0»; дати й запит — до канонічної форми."""
    for nazva in ("vid", "do", "z"):
        if getattr(a, nazva, None):
            setattr(a, nazva, data_iso(getattr(a, nazva), "--" + nazva))
    if getattr(a, "vid", None) and getattr(a, "do", None) and a.vid > a.do:
        raise SystemExit(f"--vid {a.vid} пізніше за --do {a.do}")
    if getattr(a, "tekst", None):
        a.tekst = fts_zapyt(a.tekst)
    if getattr(a, "pole", None):
        zaivi = [x for x in a.pole.split(",") if x.strip() and x.strip() not in POLIA]
        if zaivi:
            raise SystemExit(f"--pole: «{', '.join(zaivi)}» — можливі: {', '.join(POLIA)}")
    potribna_bd = any(getattr(a, x, None) for x in ("krajina", "kontynent", "tezaurus"))
    if not potribna_bd:
        return
    con, _ = zjednannia()
    if getattr(a, "kontynent", None):
        dozv = [r[0] for r in con.execute("SELECT DISTINCT kontynent FROM krainy WHERE kontynent IS NOT NULL ORDER BY 1")]
        z = a.kontynent.strip().lower()
        kanon = next((d for d in dozv if d.lower() == z), None) or next((k for k, v in KONTYNENTY.items() if z in v), None)
        if not kanon:
            raise SystemExit(f"--kontynent: «{a.kontynent}» — можливі: {', '.join(dozv)}")
        a.kontynent = kanon
    if getattr(a, "krajina", None):
        kody = {r[0]: r[1] for r in con.execute("SELECT kod, nazva_eng FROM krainy")}
        za_nazvoiu = {bez_diakrytyky(v): k for k, v in kody.items() if v}
        vyhid = []
        for x in [x.strip() for x in a.krajina.split(",") if x.strip()]:
            k = x.lower()
            if k in kody or k in VYKLIUCHENI:
                vyhid.append(k)
            elif bez_diakrytyky(x) in za_nazvoiu:
                vyhid.append(za_nazvoiu[bez_diakrytyky(x)])
            else:
                raise SystemExit(f"--krajina: «{x}» — немає такого коду CODICES; знайти код: krainy {x}")
        a.krajina = ",".join(vyhid)
    if getattr(a, "tezaurus", None):
        for k in [x.strip() for x in a.tezaurus.split(",") if x.strip()]:
            if not con.execute("SELECT 1 FROM tezaurus WHERE kod = ? OR kod LIKE ? LIMIT 1", (k, k + ".%")).fetchone():
                raise SystemExit(f"--tezaurus: рубрики «{k}» немає; знайти код: tezaurus <слово>")


# ---------- команди ----------
def vykliuchenyi_kod(kod):
    """True, якщо код CODICES (RUS-2008-2-002) чи код юрисдикції належить виключеній юрисдикції."""
    return (kod or "").strip().split("-")[0].lower() in VYKLIUCHENI


def k_indeks(a):
    tsilyi = onovyty(prymusovo=a.onovyty)
    m = lok_meta()
    if not m:
        raise SystemExit("Локального індексу немає.")
    if not tsilyi:
        raise SystemExit("Локальну базу індексу пошкоджено чи змінено, а реліз недоступний — індексом користуватися не можна "
                         "(див. повідомлення вище). Назвіть користувачу дію (завантаження релізу) і причину.")
    print(f"Індекс CODICES: зібрано {m.get('zibrano')}, précis {m.get('precis')}, юрисдикцій {m.get('yurysdyktsii')}, "
          f"повний: {m.get('povnyi')}, вік {vik(m)} дн.; файл {f_db()}")
    p = m.get("povnota") or {}
    if p:
        print("Повнота: " + "; ".join(f"{n} — {'так' if p.get(k, {}).get('povne') else 'НІ'}" for k, n in
                                       (("perelik", "перелік (лічильник сайту)"), ("kartky", "картки"), ("teksty", "тексти")))
              + povnota_tekst(m))
    else:
        print("Повнота: у meta.json цього індексу немає поділу на перелік, картки й тексти (збірка до 1.5.0) — "
              "«повний» означає лише, що опрацьовано всі відомі ID.")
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
    if getattr(a, "espl", None):
        vymahaie_skhemu2(con, "--espl")
        u, pr = umova_espl(a.espl)
        umovy.append(f"p.id IN (SELECT precis_id FROM espl_posylannia e WHERE {u})")
        par += pr
    return umovy, par


def nomery_zaiav(zapyt):
    """Номери заяв із запиту («28541/95, 30210/96») або None, якщо запит — не номери."""
    q = re.sub(r"(?i)\b(?:no|nos)\.\s*|№\s*", "", zapyt.strip()).translate(DEFISY)
    if re.fullmatch(r"\d{1,6}\s*[/-]\s*(?:\d{2}|\d{4})(\s*,\s*\d{1,6}\s*[/-]\s*(?:\d{2}|\d{4}))*", q):
        return [f"{int(a)}/{b[-2:]}" for a, b in re.findall(r"(\d{1,6})\s*[/-]\s*(\d{4}|\d{2})", q)]
    return None


def prypushchennia_za_nazvoiu(con, nomery, dod="", par=()):
    """Посилання без номера заяви, назва яких збігається з назвою, під якою CODICES наводить запитані заяви (аудит № 23).
    Це припущення, а не точне посилання: у лічбу не входить. Назву, під якою в індексі є й інші номери заяв, —
    неоднозначна (різні справи з однією назвою) і припущенням не стає. → (рядки précis, неоднозначні назви)."""
    mitky = ",".join("?" * len(nomery))
    nazvy = {r[0] for r in con.execute(f"SELECT DISTINCT lower(nazva) FROM espl_posylannia WHERE nomer IN ({mitky}) "
                                       "AND nazva IS NOT NULL", nomery)}
    neodn = {r[0] for r in con.execute(f"SELECT DISTINCT lower(nazva) FROM espl_posylannia WHERE nomer IS NOT NULL "
                                       f"AND nomer NOT IN ({mitky}) AND nazva IS NOT NULL", nomery)} & nazvy
    odn = sorted(nazvy - neodn)
    rows = []
    if odn:
        rows = con.execute(
            "SELECT p.*, e.nazva AS e_nazva FROM espl_posylannia e JOIN precis p ON p.id = e.precis_id WHERE e.nomer IS NULL "
            f"AND lower(e.nazva) IN ({','.join('?' * len(odn))}) AND p.id NOT IN (SELECT precis_id FROM espl_posylannia "
            f"WHERE nomer IN ({mitky})){dod} ORDER BY p.krajina, p.data", [*odn, *nomery, *par]).fetchall()
    bachyv, rez = set(), []
    for r in rows:
        if r["id"] not in bachyv:
            bachyv.add(r["id"])
            rez.append(r)
    return rez, sorted(neodn)


def umova_espl(zapyt):
    """Справа ЄСПЛ за номером заяви (кілька — через кому), кодом CODICES ECH-… чи частиною назви. Для номерів —
    лише точні посилання (з 1.6.0: посилання лише за назвою — окремо, prypushchennia_za_nazvoiu)."""
    q = re.sub(r"(?i)\b(?:no|nos)\.\s*|№\s*", "", zapyt.strip()).translate(DEFISY)
    n = nomery_zaiav(zapyt)
    if n:
        return f"e.nomer IN ({','.join('?' * len(n))})", n
    if re.fullmatch(r"(?i)ECH-\d{4}-[0-9A-Z]{1,2}-\d{3}", q):
        return "(e.kod_ech = ? OR e.nomer IN (SELECT nomer FROM espl_posylannia WHERE kod_ech = ? AND nomer IS NOT NULL))", \
            [q.upper(), q.upper()]
    return "bez_diakrytyky(e.nazva) LIKE ?", [f"%{bez_diakrytyky(q)}%"]


def riadok(con, p, mova="eng", snipet=None):
    t = con.execute("SELECT * FROM pereklad WHERE precis_id = ? AND mova = ?", (p["id"], mova)).fetchone() \
        or con.execute("SELECT * FROM pereklad WHERE precis_id = ?", (p["id"],)).fetchone()
    tez = [r[0] for r in con.execute("SELECT kod FROM tezaurus_precis WHERE precis_id = ? ORDER BY kod", (p["id"],))]
    povni = json.loads(p["povni_teksty"] or "[]")
    espl = []
    if ye_tablytsia(con, "espl_posylannia"):
        espl = [r[0] for r in con.execute("SELECT coalesce(nomer, kod_ech, nazva) FROM espl_posylannia WHERE precis_id = ? "
                                          "ORDER BY rowid", (p["id"],))]
    return {"kod": p["kod"], "data": p["data"], "krajina": p["krajina"], "sud": p["sud"], "nomer": p["nomer"],
            "nazva": chystyi(t["nazva"]) if t else "", "headnote": chystyi(t["headnote"]) if t else "",
            "tezaurus": "; ".join(tez), "rubryky": "; ".join(rubryky(con, tez)), "espl": "; ".join(espl),
            "povni_movy": ",".join(sorted({x["mova"] for x in povni})),
            "fragment": snipet or "", "dodano": p["dodano"], "id": p["id"], "url": p["url"]}


KOLONKY = ["kod", "data", "krajina", "sud", "nomer", "nazva", "headnote", "tezaurus", "rubryky", "espl", "povni_movy",
           "fragment", "dodano", "id", "url"]


def k_poshuk(a):
    con, m = zjednannia()
    umovy, par = umovy_poshuku(a, con)
    if a.de == "akty":
        return poshuk_akty(a, con, m)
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
    if getattr(a, "espl", None) and nomery_zaiav(a.espl):
        pr, neodn = prypushchennia_za_nazvoiu(con, nomery_zaiav(a.espl), " AND " + VYKL_SQL)
        if pr or neodn:
            log(f"Поза вибіркою: précis, що згадують справу лише за назвою (припущення, без номера заяви) — {len(pr)}"
                + (f"; неоднозначні назви (ними названо й інші заяви): {'; '.join(neodn)}" if neodn else "")
                + " — команда espl покаже їх окремо.")
    if vsogo == 0 and a.tekst and a.de != "akty":
        diagnostyka_nulia(con, a, umovy, par)
    log(pidpys(m))


SLUZHBOVI = {"the", "and", "for", "with", "from", "that", "this", "des", "les", "dans", "pour", "par", "une", "aux", "sur", "est"}


def rozshyrennia(q):
    """Ширші варіанти запиту FTS5 на випадок нуля (аудит № 34): слова через AND; основи слів із *."""
    slova = [w for w in re.findall(r"[^\W\d_]+", re.sub(r"\b(?:AND|OR|NOT|NEAR)\b", " ", q or ""))
             if len(w) > 2 and w.lower() not in SLUZHBOVI]
    if not slova:
        return []
    varianty = [("слова запиту через AND", " AND ".join(slova)),
                ("основи слів із *", " AND ".join(w[:max(5, len(w) - 3)] + "*" if len(w) > 5 else w + "*" for w in slova))]
    rez, bachyv = [], {q}
    for opys, z in varianty:
        if z not in bachyv:
            bachyv.add(z)
            rez.append((opys, z))
    return rez


def diagnostyka_nulia(con, a, umovy, par):
    """Нуль збігів --tekst: що дають ширші варіанти запиту в тому самому місці пошуку (précis чи повні тексти)."""
    povni = a.de == "povnyi"
    log(f"Нуль збігів у {'повних текстах' if povni else 'текстах précis'} за запитом. Перш ніж стверджувати, що практики "
        "немає, — ширші варіанти, інша мова (французькі précis і тексти), рубрика тезауруса (--tezaurus), "
        + ("précis (--de precis)" if povni else "повні тексти (--de povnyi)") + ":")
    for opys, z in rozshyrennia(a.tekst):
        try:
            if povni:
                k = con.execute("SELECT count(DISTINCT tk.precis_id) FROM t.tekst_poshuk JOIN t.tekst tk ON tk.id = "
                                "tekst_poshuk.rowid JOIN precis p ON p.id = tk.precis_id WHERE tekst_poshuk MATCH ?"
                                + "".join(" AND " + u for u in umovy), [z, *par]).fetchone()[0]
            else:
                k = con.execute("SELECT count(DISTINCT t.precis_id) FROM poshuk JOIN pereklad t ON t.rowid = poshuk.rowid "
                                "JOIN precis p ON p.id = t.precis_id WHERE poshuk MATCH ?"
                                + "".join(" AND " + u for u in umovy), [z, *par]).fetchone()[0]
        except sqlite3.OperationalError:
            k = "помилка запиту"
        log(f"  розширення «{opys}» ({z}): {k} précis")


VYKL_POSYLANNIA = re.compile(r"\b(?:" + "|".join(x.upper() for x in VYKLIUCHENI) + r")-\d{4}-\d+-\d+", re.I)


def bez_vykliuchenykh_posylan(v):
    """Рядки «Cross-references» з кодом précis виключеної юрисдикції (RUS-…, BLR-…) — пропустити (№ 24, рецензія
    раунду 3); рішення ЄСПЛ проти цих держав («… v. Russia») лишаються. На індексі 20.12.2026 таких рядків немає —
    захист на випадок появи в нових précis. → (текст, кількість пропущених рядків)."""
    ryadky = v.split("\n")
    zalysh = [r for r in ryadky if not VYKL_POSYLANNIA.search(r)]
    return "\n".join(zalysh).strip(), len(ryadky) - len(zalysh)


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
        if v and k == "posylannia":
            v, propushcheno = bez_vykliuchenykh_posylan(v)
            if propushcheno:
                log(f"{VYKL_POVIDOMLENNIA} Пропущено перехресних посилань на précis цих юрисдикцій: {propushcheno}.")
        if v:
            print(f"\n{nazva}:\n{v}")
    if d["tezaurus"]:
        print("\nТезаурус:")
        for kod, nazva in d["tezaurus"]:
            print(f"  {kod} {nazva}")
    if d.get("espl"):
        print("\nПосилання на ЄСПЛ (розпізнано автоматично з «Cross-references», headnote і summary):")
        for e in d["espl"]:
            chastyny = [x for x in (e["nazva"], e["nomer"] and f"заява № {e['nomer']}", data_ua(e["data"]) if e["data"] else "",
                                    e["kod_ech"]) if x]
            print(f"  {', '.join(chastyny)}")
        nomery = [e["nomer"] for e in d["espl"] if e["nomer"]]
        if nomery:
            print("  Рішення ЄСПЛ (скіл «praktyka-espl»): " + HUDOC_PIDKAZKA.format(",".join(dict.fromkeys(nomery))))
    if d["pokazhchyk"]:
        print("\nКлючові слова (алфавітний покажчик):")
        for x in d["pokazhchyk"]:
            print(f"  {x}")
    print("\nПовні тексти: " + ("; ".join(f"{x['mova']}: https://codices.coe.int/api/staticFiles/{x['shliakh']}"
                                         for x in d["povni"]) or "немає"))
    print(f"Сторінка précis: {d['url']}")
    print("\n" + (f"{DZHERELO} (запит до API {dt.date.today():%d.%m.%Y})." if z_api else pidpys(m or {})))


def k_kartka(a):
    if vykliuchenyi_kod(a.kod):  # з індексу після збірки 1.2.0+ їх немає взагалі — відповідь та сама
        raise SystemExit(VYKL_POVIDOMLENNIA)
    con, m = zjednannia()
    p = znaity(con, a.kod)
    if p and vykliuchenyi_kod(p["krajina"]):
        raise SystemExit(VYKL_POVIDOMLENNIA)
    if not p:
        raise SystemExit(f"У індексі немає {a.kod}. Якщо précis новий — спробуйте: zhyvo {a.kod}")
    kr = con.execute("SELECT * FROM krainy WHERE kod = ?", (p["krajina"],)).fetchone()
    per = {r["mova"]: dict(r) for r in con.execute("SELECT * FROM pereklad WHERE precis_id = ?", (p["id"],))}
    ukr = ye_kolonka(con, "tezaurus", "nazva_ukr")
    tez = [(r["kod"], (f"{r['nazva_ukr']} ({r['shliakh_eng']})" if ukr and r["nazva_ukr"] else r["shliakh_eng"]))
           for r in con.execute(
        f"SELECT tp.kod, t.shliakh_eng{', t.nazva_ukr' if ukr else ''} FROM tezaurus_precis tp "
        "LEFT JOIN tezaurus t ON t.kod = tp.kod WHERE tp.precis_id = ? ORDER BY tp.kod", (p["id"],))]
    espl = [dict(r) for r in con.execute("SELECT nomer, nazva, data, kod_ech FROM espl_posylannia WHERE precis_id = ? "
                                         "ORDER BY rowid", (p["id"],))] if ye_tablytsia(con, "espl_posylannia") else []
    pok = [r[0] for r in con.execute("SELECT lantsiuh FROM pokazhchyk WHERE precis_id = ? AND mova = ? ORDER BY poriadok",
                                     (p["id"], a.mova))]
    d = dict(p)
    d.update({"krajina_nazva": kr["nazva_eng"] if kr else p["krajina"], "pereklady": per, "tezaurus": tez,
              "pokazhchyk": pok, "povni": json.loads(p["povni_teksty"] or "[]"), "espl": espl})
    druk_kartky(d, a.mova, m)
    if getattr(a, "akty", False):
        k_kartka_akty(con, p, [k for k, _ in tez])


def k_kartka_akty(con, p, kody):
    """Статті конституції держави précis з тими самими рубриками тезауруса (за рубрикою, не за посиланням у рішенні)."""
    if p["krajina"] == "ukr":
        print("\nКонституцію України — лише зі скіла «npa-redaktsii».")
        return
    pryiednaty_akty(con)
    if not kody:
        return
    u, par = umova_tezaurusu_vuzla(",".join(kody))
    rows = con.execute(f"{sql_vuzly(con)} WHERE k.krajina = ? AND k.typ = 'konstytutsiia' AND v.vyd = 'stattia' AND {u} "
                       "ORDER BY v.poriadok", [p["krajina"]] + par).fetchall()
    print("\nСтатті конституції цієї держави з тими самими рубриками (за рубрикою тезауруса, не за посиланням у рішенні):")
    if not rows:
        print("  немає (або статті не позначено рубриками)")
    for r in rows[:15]:
        print(f"  {r['nazva']} {r['tekst'][:300]}")
    log(ZASTEREZHENNIA_AKTY)


def k_tezaurus(a):
    con, m = zjednannia()
    q = a.zapyt.strip()
    ukr = ye_kolonka(con, "tezaurus", "nazva_ukr")
    if re.fullmatch(r"\d+(\.\d+)*", q):
        rows = con.execute("SELECT * FROM tezaurus WHERE kod = ? OR kod LIKE ? ORDER BY kod", (q, q + ".%")).fetchall()
        rows.sort(key=lambda r: [int(x) for x in r["kod"].split(".")])
    else:
        # без урахування регістру й для кирилиці (lower() SQLite працює лише з латиницею)
        qf = q.casefold()
        rows = [r for r in con.execute("SELECT * FROM tezaurus").fetchall()
                if any(qf in (r[k] or "").casefold() for k in ("nazva_eng", "nazva_fra", "prymitka_eng")
                       + (("nazva_ukr",) if ukr else ()))]
        rows.sort(key=lambda r: [int(x) for x in r["kod"].split(".")])
    if not rows:
        raise SystemExit(f"Рубрик за «{q}» не знайдено (тезаурус англійською, французькою"
                         f"{' й українською' if ukr else ''}; спробуйте інше слово чи його частину).")
    for r in rows[:a.limit]:
        n = con.execute("SELECT count(DISTINCT tp.precis_id) FROM tezaurus_precis tp JOIN precis p ON p.id = tp.precis_id "
                        f"WHERE (tp.kod = ? OR tp.kod LIKE ?) AND {VYKL_SQL}",
                        (r["kod"], r["kod"] + ".%")).fetchone()[0]
        derevo = bool(re.fullmatch(r"\d+(\.\d+)*", q))
        vidstup = ("  " * max((r["riven"] or 1) - (rows[0]["riven"] or 1), 0) + "· ") if derevo else ""
        eng = chystyi(r["nazva_eng"] if derevo or (ukr and r["nazva_ukr"]) else r["shliakh_eng"])
        u = chystyi((r["nazva_ukr"] if derevo else r["shliakh_ukr"]) or "") if ukr else ""
        print(f"{vidstup}{r['kod']}  {u + ' (' + eng + ')' if u else eng}  — précis: {n}")
    if len(rows) > a.limit:
        log(f"Показано {a.limit} з {len(rows)} рубрик (--limit)")
    if ukr:
        log("Українські назви рубрик — неофіційний переклад власника ресурсу; в дужках — оригінальна назва CODICES.")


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
    if poch and a.z <= poch:
        log(f"Увага: облік появи précis ведеться з {poch}; усе, що було на той день, має дату появи {poch}.")
    umovy, par = ["p.dodano >= ?", VYKL_SQL], [a.z]
    if a.do:
        umovy.append("p.dodano < ?")
        par.append(a.do)
    if a.tezaurus:
        kody = [x.strip() for x in a.tezaurus.split(",") if x.strip()]
        umovy.append("p.id IN (SELECT precis_id FROM tezaurus_precis WHERE "
                     + " OR ".join("(kod = ? OR kod LIKE ?)" for _ in kody) + ")")
        for k in kody:
            par += [k, k + ".%"]
    rows = con.execute(f"SELECT * FROM precis p WHERE {' AND '.join(umovy)} ORDER BY p.dodano DESC, p.data DESC", par).fetchall()
    riadky = [riadok(con, r) for r in rows]
    if a.vyvid:
        vyvesty(riadky, KOLONKY, a.vyvid)
    else:
        for x in riadky:
            print(f"{x['dodano']} | {x['kod']} | {data_ua(x['data'])} | {x['sud']} | {x['nazva'][:200]}")
            print(f"   рубрики: {x['rubryky'][:400]} | {x['url']}")
    log(f"Нових précis з {a.z}" + (f" до {a.do}" if a.do else "") + (f" (рубрики {a.tezaurus})" if a.tezaurus else "")
        + f": {len(riadky)}")
    log(pidpys(m))


def k_espl(a):
    con, m = zjednannia()
    vymahaie_skhemu2(con, "espl")
    umovy, par = [VYKL_SQL], []
    if not a.z_espl:
        umovy.append("p.krajina <> 'ech'")
    if a.kontynent:
        umovy.append("p.krajina IN (SELECT kod FROM krainy WHERE lower(kontynent) LIKE ?)")
        par.append(f"%{a.kontynent.lower()}%")
    dod = "".join(" AND " + u for u in umovy)
    if a.naichastishi:
        # одна справа — кілька номерів заяв (Engel and Others…): номери з одного пункту посилання й однаковий код ECH-…
        # зводяться в одну справу
        batko = {}

        def koren(x):
            while batko.setdefault(x, x) != x:
                batko[x] = batko[batko[x]]
                x = batko[x]
            return x

        rows = con.execute("SELECT e.precis_id, e.nomer, e.kod_ech, e.nazva, e.riadok, p.krajina FROM espl_posylannia e "
                           f"JOIN precis p ON p.id = e.precis_id WHERE 1 = 1 {dod}", par).fetchall()
        punkty, pary = {}, {}
        for r in rows:
            k = ("n:" + r["nomer"]) if r["nomer"] else ("k:" + r["kod_ech"]) if r["kod_ech"] else "z:" + (r["nazva"] or "").lower()
            koren(k)
            if r["nomer"] and r["kod_ech"]:
                pary.setdefault((r["kod_ech"], r["nomer"]), set()).add(r["precis_id"])
            pk = (r["precis_id"], r["riadok"], (r["nazva"] or "").lower())
            if pk in punkty and r["nomer"]:
                batko[koren(punkty[pk])] = koren(k)
            elif r["nomer"]:
                punkty[pk] = k
        # код ECH-… і номер — одна справа, лише якщо так їх поєднали щонайменше два précis (у джерелі трапляються
        # хибні коди при сусідніх справах)
        for (kod, nomer), pr in pary.items():
            if len(pr) >= 2:
                batko[koren("k:" + kod)] = koren("n:" + nomer)
        spravy = {}
        for r in rows:
            k = ("n:" + r["nomer"]) if r["nomer"] else ("k:" + r["kod_ech"]) if r["kod_ech"] else "z:" + (r["nazva"] or "").lower()
            s_ = spravy.setdefault(koren(k), {"precis": set(), "krainy": set(), "nazvy": {}, "nomery": set(), "kody": set()})
            s_["precis"].add(r["precis_id"])
            s_["krainy"].add(r["krajina"])
            if r["nazva"]:
                s_["nazvy"][r["nazva"]] = s_["nazvy"].get(r["nazva"], 0) + 1
            if r["nomer"]:
                s_["nomery"].add(r["nomer"])
            if r["kod_ech"] and (not r["nomer"] or len(pary.get((r["kod_ech"], r["nomer"]), ())) >= 2):
                s_["kody"].add(r["kod_ech"])
        top = sorted(spravy.values(), key=lambda x: (-len(x["precis"]), -len(x["krainy"])))[:a.limit]
        riadky = []
        for i, x in enumerate(top, 1):
            nazva = max(x["nazvy"], key=lambda n: (x["nazvy"][n], -len(n))) if x["nazvy"] else ""
            nomery = ", ".join(sorted(x["nomery"], key=lambda n: (int(n.split("/")[1]) < 50, n)))
            riadky.append({"n": i, "sprava": nazva, "nomery": nomery, "kody_codices": ", ".join(sorted(x["kody"])),
                           "precis": len(x["precis"]), "yurysdyktsii": len(x["krainy"])})
            if not a.vyvid:
                print(f"{i:>3}. {nazva or '—'} | заява № {nomery or '—'}"
                      f"{' | ' + ', '.join(sorted(x['kody'])) if x['kody'] else ''} | précis: {len(x['precis'])}, "
                      f"юрисдикцій: {len(x['krainy'])}")
        if a.vyvid:
            vyvesty(riadky, ["n", "sprava", "nomery", "kody_codices", "precis", "yurysdyktsii"], a.vyvid)
        log("Підрахунок — за справою (номери заяв однієї справи зведено); précis самого ЄСПЛ "
            + ("враховано" if a.z_espl else "не враховано (--z-espl — врахувати)") + ".")
        log(pidpys(m))
        return
    if not a.zapyt:
        raise SystemExit("Вкажіть номер заяви, назву справи чи код ECH-… або --naichastishi.")
    u, pr = umova_espl(a.zapyt)
    rows = con.execute(
        "SELECT p.*, e.nomer AS e_nomer, e.nazva AS e_nazva, e.sposib AS e_sposib FROM espl_posylannia e "
        f"JOIN precis p ON p.id = e.precis_id WHERE {u}{dod} "
        "ORDER BY (SELECT nazva_eng FROM krainy WHERE kod = p.krajina), p.data", pr + par).fetchall()
    bachyv, vybir = set(), []
    for r in rows:
        if r["id"] not in bachyv:
            bachyv.add(r["id"])
            vybir.append(r)
    spravy = sorted({f"{r['e_nazva'] or '—'} (№ {r['e_nomer'] or '—'})" for r in vybir})
    riadky = [dict(riadok(con, r), espl_sprava=f"{r['e_nazva'] or ''} {r['e_nomer'] or ''}".strip()) for r in vybir]
    if a.vyvid:
        vyvesty(riadky, KOLONKY + ["espl_sprava"], a.vyvid)
    else:
        krajina = None
        for r, x in zip(vybir, riadky):
            if r["krajina"] != krajina:
                krajina = r["krajina"]
                kr = con.execute("SELECT nazva_eng FROM krainy WHERE kod = ?", (krajina,)).fetchone()
                print(f"\n{kr[0] if kr else krajina}:")
            print(f"  {x['kod']} | {data_ua(x['data'])} | {x['sud']} | № {x['nomer']}")
            print(f"     {x['nazva'][:200]}")
            print(f"     посилання: {x['espl_sprava']} ({'блок «Cross-references»' if r['e_sposib'] == 'blok' else 'текст précis'}) | {x['url']}")
    log(f"Справи ЄСПЛ за запитом: {'; '.join(spravy[:10])}{' …' if len(spravy) > 10 else ''}")
    log(f"Précis, що посилаються: {len(vybir)}" + (" (точні посилання — за номером заяви)" if nomery_zaiav(a.zapyt) else "")
        + ("" if a.z_espl else " (без précis самого ЄСПЛ; --z-espl — з ними)"))
    if nomery_zaiav(a.zapyt):
        pr, neodn = prypushchennia_za_nazvoiu(con, nomery_zaiav(a.zapyt), dod, par)
        if pr:
            print("\nПрипущення — précis, що згадують справу лише за назвою, без номера заяви (у лічбу не входять; "
                  "перевірити за карткою, чи це та сама справа):")
            for r in pr:
                print(f"  {r['kod']} | {data_ua(r['data'])} | {r['sud']} | за назвою «{r['e_nazva']}» | {r['url']}")
        log(f"Припущень за назвою: {len(pr)} (не враховано)"
            + (f"; неоднозначні назви — ними в індексі названо й інші заяви, тож припущенням не є: {'; '.join(neodn)}"
               if neodn else ""))
    nomery = sorted({r["e_nomer"] for r in vybir if r["e_nomer"]})
    if nomery:
        log("Саме рішення ЄСПЛ (скіл «praktyka-espl»): " + HUDOC_PIDKAZKA.format(",".join(nomery[:5])))
    log("Посилання розпізнано автоматично з полів précis; перевіряйте за карткою (kartka).")
    log(pidpys(m))


INTERVAL_API = 1.0    # с між початками запитів до codices.coe.int (п. 3 інструкції проєкту: ≤ 1 запиту на секунду)
MAKS_SPROB = 3        # спроб на запит; повтори — лише 429 і 5xx
KESH_ZHYVO_GOD = 24
_chas = time.monotonic
_spaty = time.sleep


class Zablokovano(Exception):
    """401, 403, 407, 451 — доступ заборонено: дію зупинити, обхідних шляхів не шукати."""


class Klient:
    """Один клієнт на домен (аудит № 33): пауза INTERVAL_API перед кожним запитом, включно з повторами й другим запитом
    zhyvo; повтори лише на 429/5xx (Retry-After або 2, 6 с), не більше MAKS_SPROB; блокування — Zablokovano."""

    def __init__(self):
        self.ostanni = {}

    def skynuty(self):
        self.ostanni.clear()

    def zapyt(self, url, tilo=None, zag=None, timeout=120):
        domen = urllib.parse.urlsplit(url).hostname or ""
        for sproba in range(MAKS_SPROB):
            chekaty = self.ostanni.get(domen, -1e12) + INTERVAL_API - _chas()
            if chekaty > 0:
                _spaty(chekaty)
            self.ostanni[domen] = _chas()
            req = urllib.request.Request(url, data=tilo, headers=zag or {}, method="POST" if tilo else "GET")
            try:
                with urllib.request.urlopen(req, timeout=timeout) as r:
                    return r.read()
            except urllib.error.HTTPError as e:
                if e.code in (401, 403, 407, 451):
                    raise Zablokovano(f"{domen}: HTTP {e.code}")
                if e.code not in (429, 500, 502, 503, 504) or sproba == MAKS_SPROB - 1:
                    raise
                try:
                    pauza = float((e.headers or {}).get("Retry-After") or 0)
                except (TypeError, ValueError):
                    pauza = 0
                pauza = min(max(pauza, 2 * 3 ** sproba), 60)
            except (urllib.error.URLError, TimeoutError, ConnectionError):
                if sproba == MAKS_SPROB - 1:
                    raise
                pauza = 2 * 3 ** sproba
            _spaty(pauza)
        raise RuntimeError(f"{url}: вичерпано спроби")


KLIENT = Klient()


def api_get(shliakh, dani=None):
    tilo = json.dumps(dani).encode() if dani is not None else None
    zag = {"User-Agent": UA, "Accept": "application/json"}
    if tilo:
        zag["Content-Type"] = "application/json"
    return json.loads(KLIENT.zapyt(f"{API}/{shliakh}", tilo, zag))


def umovy_aktiv(a, alias="k"):
    """Фільтри для актів: юрисдикція, континент, тип; виключені юрисдикції й Україна (npa-redaktsii) — завжди поза вибіркою."""
    umovy = [f"{alias}.krajina NOT IN ({','.join(repr(x) for x in VYKLIUCHENI)}, 'ukr')"]
    par = []
    kr = [x.strip().lower() for x in (getattr(a, "krajina", None) or "").split(",") if x.strip()]
    if "ukr" in kr:
        log("Конституцію і закони України беруть лише зі скіла «npa-redaktsii» (не з CODICES) — Україну пропущено.")
    if any(x in VYKLIUCHENI for x in kr):
        log(VYKL_POVIDOMLENNIA)
    kr = [x for x in kr if x not in VYKLIUCHENI and x != "ukr"]
    if getattr(a, "krajina", None) and not kr:
        raise SystemExit("Немає юрисдикцій для пошуку (див. повідомлення вище).")
    if kr:
        umovy.append(f"{alias}.krajina IN ({','.join('?' * len(kr))})")
        par += kr
    if getattr(a, "kontynent", None):
        umovy.append(f"{alias}.krajina IN (SELECT kod FROM main.krainy WHERE lower(kontynent) LIKE ?)")
        par.append(f"%{a.kontynent.lower()}%")
    if getattr(a, "typ", None):
        umovy.append(f"{alias}.typ = ?")
        par.append(a.typ)
    return umovy, par


def umova_tezaurusu_vuzla(kody_str):
    kody = [x.strip() for x in kody_str.split(",") if x.strip()]
    u = "v.id IN (SELECT vuzol FROM a.vuzol_tezaurus WHERE " + " OR ".join("(kod = ? OR kod LIKE ?)" for _ in kody) + ")"
    par = []
    for k in kody:
        par += [k, k + ".%"]
    return u, par


def nazva_krainy(con, kod):
    r = con.execute("SELECT nazva_eng FROM main.krainy WHERE kod = ?", (kod,)).fetchone()
    return r[0] if r and r[0] else kod


def riadok_aktu(con, r, fragment=None):
    tez = [x[0] for x in con.execute("SELECT kod FROM a.vuzol_tezaurus WHERE vuzol = ? ORDER BY kod", (r["vid"],))]
    return {"krajina": r["krajina"], "derzhava": nazva_krainy(con, r["krajina"]), "typ": TYPY_AKTIV.get(r["typ"], r["typ"]),
            "akt": r["akt_nazva"], "rozdil": r["rozdil"], "stattia": r["nazva"], "tekst": r["tekst"],
            "fragment": fragment or "", "rubryky": "; ".join(rubryky(con, tez)), "u_codices_z": r["zmineno"] or "",
            "zminy_do": r["rik_zmin"] or "", "mova": r["mova"], "url": r["url"]}


KOLONKY_AKTY = ["derzhava", "krajina", "typ", "akt", "rozdil", "stattia", "tekst", "fragment", "rubryky", "u_codices_z",
                "zminy_do", "mova", "url"]


def druk_aktiv(riadky, povnyi_tekst=False):
    krajina = None
    for x in riadky:
        if x["krajina"] != krajina:
            krajina = x["krajina"]
            print(f"\n{x['derzhava']} ({krajina}):")
        print(f"  {x['typ']}{' (французькою)' if x.get('mova') == 'fra' else ''}: {x['akt'][:90]} | {x['stattia'] or '—'}"
              f"{' | розділ: ' + x['rozdil'][:80] if x['rozdil'] else ''}")
        t = x["fragment"] or x["tekst"]
        print("     " + (t if povnyi_tekst else t[:400]).replace("\n", "\n     "))
        if x["rubryky"]:
            print(f"     рубрики: {x['rubryky'][:300]}")
        print(f"     у CODICES з {x['u_codices_z'] or '—'}; зміни до: {x['zminy_do'] or 'не позначено'} | {x['url']}")


SQL_VUZLY_ = ("SELECT v.id AS vid, v.*, k.krajina, k.typ, k.nazva AS akt_nazva, k.zmineno, k.rik_zmin, k.url, {mova} AS mova "
              "FROM a.vuzol v JOIN a.akt k ON k.id = v.akt_id")


def sql_vuzly(con):
    """БД актів до zbir.py 1.4.1 не має колонки akt.mova (усі тексти — англійською)."""
    ye = any(r[1] == "mova" for r in con.execute("PRAGMA a.table_info(akt)"))
    return SQL_VUZLY_.format(mova="k.mova" if ye else "'eng'")


def poshuk_akty(a, con, m):
    pryiednaty_akty(con)
    umovy, par = umovy_aktiv(a)
    umovy.append("v.vyd = 'stattia'")
    if a.tezaurus:
        u, p = umova_tezaurusu_vuzla(a.tezaurus)
        umovy.append(u)
        par += p
    if a.tekst:
        sql = (sql_vuzly(con).replace(" FROM a.vuzol v JOIN", ", snippet(vuzol_poshuk, 1, '[', ']', '…', 24) AS s "
                                       "FROM a.vuzol_poshuk JOIN a.vuzol v ON v.id = vuzol_poshuk.rowid JOIN")
               + f" WHERE vuzol_poshuk MATCH ? AND {' AND '.join(umovy)} ORDER BY bm25(vuzol_poshuk)")
        try:
            rows = con.execute(sql, [a.tekst] + par).fetchall()
        except sqlite3.OperationalError as e:
            raise SystemExit(f"Помилка в запиті --tekst ({e}). Синтаксис FTS5: \"фраза\", AND, OR, NOT, NEAR(...), префікс*, дужки.")
        riadky = [riadok_aktu(con, r, chystyi(r["s"])) for r in rows]
    elif a.tezaurus or a.krajina:
        rows = con.execute(f"{sql_vuzly(con)} WHERE {' AND '.join(umovy)} ORDER BY k.krajina, k.typ, v.akt_id, v.poriadok", par).fetchall()
        riadky = [riadok_aktu(con, r) for r in rows]
    else:
        raise SystemExit("--de akty: потрібен --tekst, --tezaurus або --krajina.")
    vsogo = len(riadky)
    if a.vyvid:
        vyvesty(riadky, KOLONKY_AKTY, a.vyvid)
    else:
        druk_aktiv(riadky[:a.limit])
    log(f"Знайдено статей: {vsogo}" + (f", показано {min(vsogo, a.limit)}" if not a.vyvid and vsogo > a.limit else "")
        + f"; держав: {len({x['krajina'] for x in riadky})}")
    log(ZASTEREZHENNIA_AKTY)
    log(pidpys(m))


def k_akty(a):
    con, m = zjednannia()
    pryiednaty_akty(con)
    umovy, par = umovy_aktiv(a)
    if a.slovo:
        umovy.append("lower(k.nazva) LIKE ?")
        par.append(f"%{a.slovo.lower()}%")
    rows = con.execute(f"SELECT k.* FROM a.akt k WHERE {' AND '.join(umovy)} ORDER BY k.krajina, k.typ, k.nazva", par).fetchall()
    for r in rows:
        print(f"{r['krajina']}\t{nazva_krainy(con, r['krajina'])}\t{TYPY_AKTIV.get(r['typ'], r['typ'])}\t{r['nazva'][:90]}\t"
              f"статей: {r['statei']}\tу CODICES з {r['zmineno'] or '—'}\tзміни до: {r['rik_zmin'] or 'не позначено'}\t{r['id']}")
    log(f"Документів: {len(rows)}. {ZASTEREZHENNIA_AKTY}")


def vybraty_akt(con, a):
    q = a.kod.strip()
    if re.fullmatch(r"[0-9a-fA-F-]{36}", q):
        r = con.execute("SELECT * FROM a.akt WHERE id = ?", (q.lower(),)).fetchone()
        if not r:
            raise SystemExit(f"Документа {q} немає.")
        if r["krajina"] in VYKLIUCHENI:
            raise SystemExit(VYKL_POVIDOMLENNIA)
        if r["krajina"] == "ukr":
            raise SystemExit("Конституцію і закони України беруть лише зі скіла «npa-redaktsii», не з CODICES.")
        return r
    a.krajina = q
    umovy, par = umovy_aktiv(a)
    rows = con.execute(f"SELECT k.* FROM a.akt k WHERE {' AND '.join(umovy)} ORDER BY k.typ, k.statei DESC", par).fetchall()
    if not rows:
        raise SystemExit(f"Для «{q}» документів немає (akty — перелік).")
    if len(rows) > 1:
        log("Документів кілька — показано перший (найбільший); інші — за id:")
        for r in rows[1:]:
            log(f"  {r['id']}  {TYPY_AKTIV.get(r['typ'], r['typ'])}: {r['nazva'][:90]}")
    return rows[0]


def k_akt(a):
    con, m = zjednannia()
    pryiednaty_akty(con)
    k = vybraty_akt(con, a)
    umovy, par = ["v.akt_id = ?"], [k["id"]]
    rows = con.execute(f"{sql_vuzly(con)} WHERE {' AND '.join(umovy)} ORDER BY v.poriadok", par).fetchall()
    if a.stattia:
        def nomer(t):
            t = re.sub(r"(?i)^\s*(article|art\.?|artikel|articolo|artículo|section|sect\.?|стаття|ст\.?|§)\s*", "", t or "")
            return re.split(r"[\s\-–—:]", t.strip(" .:"), maxsplit=1)[0].strip(" .").lower() if t.strip() else ""
        shukane = nomer(a.stattia)
        rows = [r for r in rows if r["vyd"] == "stattia" and nomer(r["nazva"]) == shukane]
    if a.stattia and not rows:
        raise SystemExit(f"Статті «{a.stattia}» у документі не знайдено (номери — як у CODICES, напр. «83» чи «Article 94»).")
    mova = k["mova"] if "mova" in k.keys() else "eng"
    zag = (f"{nazva_krainy(con, k['krajina'])} — {k['nazva']} ({TYPY_AKTIV.get(k['typ'], k['typ'])}"
           f"{', французькою — англійського перекладу в CODICES немає' if mova == 'fra' else ''}); у CODICES з "
           f"{k['zmineno'] or '—'}; зміни до: {k['rik_zmin'] or 'не позначено'}; {k['url']}")
    if a.shukaty:
        fraza = a.shukaty.strip().strip('"').lower()
        rows = [r for r in rows if fraza in f"{r['nazva']} {r['tekst']}".lower()]
        if not rows:
            raise SystemExit(f"«{a.shukaty}» у документі не знайдено.")
    riadky = [riadok_aktu(con, r) for r in rows if r["vyd"] == "stattia" or a.stattia or not a.shukaty]
    if a.vyvid:
        if a.vyvid.endswith((".tsv", ".xlsx")):
            vyvesty(riadky, KOLONKY_AKTY, a.vyvid)
        else:
            with open(a.vyvid, "w", encoding="utf-8") as f:
                f.write(zag + "\n\n")
                for r in rows:
                    f.write((f"\n{r['nazva']}\n" if r["vyd"] == "rozdil" else f"{r['nazva']} ") + (r["tekst"] or "") + "\n")
                f.write("\n" + ZASTEREZHENNIA_AKTY + "\n" + DZHERELO + "\n")
            log(f"Записано: {a.vyvid}")
    else:
        print(zag)
        for r in rows:
            if r["vyd"] == "rozdil":
                print(f"\n== {r['nazva']} ==" + (f"  [{r['prymitka']}]" if r["prymitka"] else ""))
                if r["tekst"]:
                    print(r["tekst"])
            else:
                tez = rubryky(con, [x[0] for x in con.execute("SELECT kod FROM a.vuzol_tezaurus WHERE vuzol = ?", (r["vid"],))])
                print(f"\n{r['nazva']}" + (f"  [{r['prymitka']}]" if r["prymitka"] else ""))
                print(r["tekst"])
                if tez:
                    print("   рубрики: " + "; ".join(tez))
    log(ZASTEREZHENNIA_AKTY)
    log(pidpys(m))


def k_porivniannia(a):
    con, m = zjednannia()
    pryiednaty_akty(con)
    if not a.tezaurus and not a.tekst:
        raise SystemExit("porivniannia: потрібен --tezaurus, --tekst або обидва (тоді — рубрика АБО фраза).")
    umovy, par = umovy_aktiv(a)
    umovy.append("v.vyd = 'stattia'")
    abo, par_abo = [], []
    if a.tezaurus:
        u, p = umova_tezaurusu_vuzla(a.tezaurus)
        abo.append(u)
        par_abo += p
    if a.tekst:
        abo.append("v.id IN (SELECT rowid FROM a.vuzol_poshuk WHERE vuzol_poshuk MATCH ?)")
        par_abo.append(a.tekst)
    umovy.append("(" + " OR ".join(abo) + ")")
    try:
        rows = con.execute(f"{sql_vuzly(con)} WHERE {' AND '.join(umovy)} ORDER BY k.krajina, k.typ, v.akt_id, v.poriadok",
                           par + par_abo).fetchall()
    except sqlite3.OperationalError as e:
        raise SystemExit(f"Помилка в запиті --tekst ({e}). Синтаксис FTS5: \"фраза\", AND, OR, NOT, NEAR(...), префікс*, дужки.")
    riadky = []
    for r in rows:
        x = riadok_aktu(con, r)
        kody = [k for k in x["rubryky"].split("; ") if k] if a.tezaurus else []
        za_rubr = bool(a.tezaurus) and any(k.split(" ")[0] == t or k.split(" ")[0].startswith(t + ".")
                                           for k in kody for t in a.tezaurus.split(","))
        x["pidstava"] = "рубрика" if za_rubr else "текст"
        riadky.append(x)
    if a.vyvid:
        vyvesty(riadky, KOLONKY_AKTY + ["pidstava"], a.vyvid)
    else:
        druk_aktiv(riadky, povnyi_tekst=a.povnyi)
    derzhavy = sorted({x["derzhava"] for x in riadky})
    log(f"Порівняння ({'рубрика ' + a.tezaurus if a.tezaurus else ''}{' АБО ' if a.tezaurus and a.tekst else ''}"
        f"{'текст ' + a.tekst if a.tekst else ''}): держав {len(derzhavy)}, статей {len(riadky)}"
        + (f"; за рубрикою {sum(1 for x in riadky if x['pidstava'] == 'рубрика')}, лише за текстом "
           f"{sum(1 for x in riadky if x['pidstava'] == 'текст')}" if a.tezaurus and a.tekst else "")
        + (f" ({', '.join(derzhavy[:25])}{' …' if len(derzhavy) > 25 else ''})" if derzhavy else ""))
    if not a.tekst:
        log("Рубрики тезауруса є лише в частини статей (≈ 13 %): держави без позначених статей тут не з'являються — "
            "додайте --tekst (рубрика АБО фраза), напр. --tekst '\"independen* of judges\" OR \"judicial independence\"'.")
    log(ZASTEREZHENNIA_AKTY)
    log(pidpys(m))


def zhyvo_kartka(kod):
    """Картка précis з API за точним кодом чи UUID (аудит № 23): код — лише точний збіг referenceCode (префікс, що
    підходить до кількох précis, — помилка з кандидатами); UUID — відповідь API має бути саме цим précis."""
    uuid = re.fullmatch(r"[0-9a-fA-F-]{36}", kod)
    if uuid:
        pid = kod.lower()
    else:
        krajina = kod.split("-")[0].lower()
        d = api_get("search", {"Text": "", "Type": "PRECIS", "Country": krajina, "ReferenceCode": kod.upper(),
                               "Page": 0, "Size": 10, "CountryFilterList": [], "ThesaurusFilterList": [],
                               "TreePathList": []})
        kandydaty = [r for r in (d or {}).get("searchResult", []) if r.get("type") == "PRECIS"
                     and (r.get("title") or "").upper().startswith(kod.upper())]
        tochni = [r for r in kandydaty if re.split(r"[\s:,]", (r.get("title") or "").strip(), 1)[0].upper() == kod.upper()]
        if not tochni:
            if kandydaty:
                raise SystemExit(f"Код {kod} неповний чи неоднозначний — у API його точного збігу немає; кандидати: "
                                 + ", ".join(re.split(r"\s", r.get("title", ""), 1)[0] for r in kandydaty[:10])
                                 + ". Вкажіть повний код précis.")
            raise SystemExit(f"API не знайшов précis {kod}.")
        if len(tochni) > 1:
            raise SystemExit(f"API повернув кілька précis з кодом {kod} — вкажіть UUID: "
                             + ", ".join(r.get("id", "") for r in tochni))
        pid = tochni[0]["id"]
    d = api_get(f"precis/{pid}")
    if not d:
        raise SystemExit(f"API не знайшов précis {kod}.")
    if (d.get("id") or "").lower() != pid.lower():
        raise SystemExit(f"API повернув інший précis ({d.get('id')}), ніж запитано ({pid}) — картку не показано.")
    if not uuid and (d.get("referenceCode") or "").upper() != kod.upper():
        raise SystemExit(f"API повернув précis {d.get('referenceCode')}, а запитано {kod} — картку не показано.")
    return d


def pereviryty_kartku(kod, d):
    """Однакова перевірка перед кешуванням і перед видачею."""
    if not isinstance(d, dict):
        raise ValueError("пошкоджена картка")
    pid, ref = d.get("id"), d.get("referenceCode")
    if not all(isinstance(v, str) and v.strip() for v in (pid, ref)):
        raise ValueError("відсутній ідентифікатор або код précis")
    if vykliuchenyi_kod(ref) or vykliuchenyi_kod(str(d.get("country") or "")):
        raise SystemExit(VYKL_POVIDOMLENNIA)
    actual = pid if re.fullmatch(r"[0-9a-fA-F-]{36}", kod) else ref
    if actual.casefold() != kod.casefold():
        raise ValueError("отримано інший précis")


def k_zhyvo(a):
    kod = a.kod.strip()
    if vykliuchenyi_kod(kod):
        raise SystemExit(VYKL_POVIDOMLENNIA)
    f_k = os.path.join(KESH, "zhyvo", re.sub(r"[^\w.-]", "_", kod.upper()) + ".json")
    try:
        if time.time() - os.path.getmtime(f_k) < KESH_ZHYVO_GOD * 3600:
            with open(f_k, encoding="utf-8") as fh:
                d = json.load(fh)
            pereviryty_kartku(kod, d)
            log(f"zhyvo: з кешу (до {KESH_ZHYVO_GOD} год)")
        else:
            raise OSError
    except (OSError, ValueError):
        try:
            d = zhyvo_kartka(kod)
            pereviryty_kartku(kod, d)
        except Zablokovano as e:
            raise SystemExit(f"Доступ до CODICES заблоковано ({e}) — дію зупинено. Назвіть користувачу дію (zhyvo {kod}) "
                             "і причину; обхідних шляхів не шукати.")
        except (urllib.error.URLError, RuntimeError, OSError, ValueError) as e:
            raise SystemExit(f"API CODICES недоступний ({e}) — повторіть пізніше; назвіть користувачу дію і причину.")
        os.makedirs(os.path.dirname(f_k), exist_ok=True)
        tmp = f"{f_k}.{os.getpid()}.tmp"        # своя назва в кожного процесу (1.7.4)
        with open(tmp, "w", encoding="utf-8") as fo:
            json.dump(d, fo, ensure_ascii=False)
        os.replace(tmp, f_k)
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


def nyzhnii(t):
    """Нижній регістр зі збереженням довжини: «İ».lower() — два знаки, і позиції збігів зсувалися б відносно тексту."""
    return t.replace("\u0130", "i").lower()


def k_tekst(a):
    if vykliuchenyi_kod(a.kod):  # з індексу після збірки 1.2.0+ їх немає взагалі — відповідь та сама
        raise SystemExit(VYKL_POVIDOMLENNIA)
    con, m = zjednannia()
    p = znaity(con, a.kod)
    if p and vykliuchenyi_kod(p["krajina"]):
        raise SystemExit(VYKL_POVIDOMLENNIA)
    if not p:
        raise SystemExit(f"У індексі немає {a.kod}.")
    pryiednaty_teksty(con)
    rows = con.execute("SELECT * FROM t.tekst WHERE precis_id = ? ORDER BY mova", (p["id"],)).fetchall()
    if a.mova and rows:
        potribni = [r for r in rows if r["mova"] == a.mova]
        if not potribni:
            log(f"УВАГА: тексту мовою «{a.mova}» для {p['kod']} в індексі немає — показано текст мовою «{rows[0]['mova']}». "
                "У звіті назвіть мову фактично використаного тексту.")
        rows = potribni or rows
    if not rows:
        povni = json.loads(p["povni_teksty"] or "[]")
        raise SystemExit(f"Повного тексту англійською, українською чи французькою для {p['kod']} в індексі немає. "
                         + ("Є іншими мовами: " + "; ".join(f"{x['mova']}: https://codices.coe.int/api/staticFiles/{x['shliakh']}"
                                                          for x in povni) if povni else "На сайті повного тексту немає."))
    r = rows[0]
    zag = (f"{p['kod']} — {p['sud']}, рішення від {data_ua(p['data'])} № {p['nomer']}; повний текст ({r['mova']}): "
           f"https://codices.coe.int/api/staticFiles/{r['shliakh']}")
    t = r["tekst"]
    if a.shukaty:
        slova = [w for w in re.findall(r"\w+", nyzhnii(a.shukaty)) if w]
        fraza = nyzhnii(a.shukaty.strip().strip('"')).translate(DEFISY).translate(APOSTROFY)
        tl = nyzhnii(t).translate(str.maketrans({"\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2013": "-", "\u00ad": " "})).translate(APOSTROFY)
        mistsia = [mt.start() for mt in re.finditer(re.escape(fraza), tl)]
        if not mistsia and slova:
            mistsia = [mt.start() for mt in re.finditer(re.escape(slova[0]), tl)
                       if all(w in tl[max(0, mt.start() - a.kontekst): mt.start() + a.kontekst] for w in slova)]
            if mistsia:
                log(f"Точної фрази «{a.shukaty}» у тексті немає; показано місця, де поруч є всі її слова "
                    f"(це не цитата фрази — перед цитуванням прочитати фрагмент).")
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
    s.add_argument("--de", choices=["precis", "povnyi", "akty"], default="precis",
                   help="де шукати --tekst: précis, повні тексти рішень чи статті конституцій і законів")
    s.add_argument("--typ", choices=["konstytutsiia", "zakon"], help="з --de akty: лише конституції чи лише закони")
    s.add_argument("--mova-tekstu", choices=["eng", "ukr", "fra"], help="мова повного тексту (з --de povnyi)")
    s.add_argument("--krajina")
    s.add_argument("--kontynent")
    s.add_argument("--vid")
    s.add_argument("--do")
    s.add_argument("--tezaurus")
    s.add_argument("--pokazhchyk")
    s.add_argument("--sud")
    s.add_argument("--mova", choices=["eng", "fra"])
    s.add_argument("--espl", help="précis, що посилаються на справу ЄСПЛ: номер заяви, код ECH-… чи частина назви")
    s.add_argument("--limit", type=int, default=30)
    s.add_argument("--vyvid")
    s.set_defaults(f=k_poshuk)
    s = sp.add_parser("kartka")
    s.add_argument("kod")
    s.add_argument("--akty", action="store_true", help="додати статті конституції держави з тими самими рубриками")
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
    s.add_argument("--z", required=True, help="з дати (включно), РРРР-ММ-ДД")
    s.add_argument("--do", help="до дати (не включно), РРРР-ММ-ДД")
    s.add_argument("--tezaurus", help="лише précis цих рубрик (з підрубриками; кілька — через кому)")
    s.add_argument("--vyvid")
    s.set_defaults(f=k_novi)
    s = sp.add_parser("espl")
    s.add_argument("zapyt", nargs="?", help="номер заяви (28541/95), код ECH-… чи частина назви справи")
    s.add_argument("--naichastishi", action="store_true", help="найчастіше цитовані справи ЄСПЛ")
    s.add_argument("--kontynent")
    s.add_argument("--z-espl", action="store_true", help="враховувати й précis самого ЄСПЛ")
    s.add_argument("--limit", type=int, default=30)
    s.add_argument("--vyvid")
    s.set_defaults(f=k_espl)
    s = sp.add_parser("tekst")
    s.add_argument("kod")
    s.add_argument("--mova", choices=["eng", "ukr", "fra"])
    s.add_argument("--shukaty")
    s.add_argument("--kontekst", type=int, default=400)
    s.add_argument("--vyvid")
    s.set_defaults(f=k_tekst)
    s = sp.add_parser("akty")
    s.add_argument("--krajina")
    s.add_argument("--kontynent")
    s.add_argument("--typ", choices=["konstytutsiia", "zakon"])
    s.add_argument("--slovo", help="частина назви документа")
    s.set_defaults(f=k_akty)
    s = sp.add_parser("akt")
    s.add_argument("kod", help="код юрисдикції (lat) або id документа з akty")
    s.add_argument("--typ", choices=["konstytutsiia", "zakon"], default="konstytutsiia")
    s.add_argument("--stattia", help="номер статті, як у CODICES: «83», «Article 94»")
    s.add_argument("--shukaty", help="лише статті з цією фразою")
    s.add_argument("--vyvid", help="файл .txt (текст) або .tsv/.xlsx (таблиця статей)")
    s.set_defaults(f=k_akt, kontynent=None)
    s = sp.add_parser("porivniannia")
    s.add_argument("--tezaurus", help="рубрика тезауруса (з підрубриками; кілька — через кому)")
    s.add_argument("--tekst", help="фраза FTS5 у статтях; разом із --tezaurus — рубрика АБО фраза")
    s.add_argument("--kontynent")
    s.add_argument("--krajina")
    s.add_argument("--typ", choices=["konstytutsiia", "zakon"])
    s.add_argument("--povnyi", action="store_true", help="на екрані — повний текст статей")
    s.add_argument("--vyvid")
    s.set_defaults(f=k_porivniannia)
    s = sp.add_parser("zhyvo")
    s.add_argument("kod")
    s.add_argument("--mova", default="eng", choices=["eng", "fra"])
    s.set_defaults(f=k_zhyvo)
    a = ap.parse_args()
    pereviryty_argumenty(a)
    a.f(a)


if __name__ == "__main__":
    main()
