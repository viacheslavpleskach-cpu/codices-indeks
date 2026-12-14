# codices-indeks — індекс précis CODICES

Автор: В'ячеслав Плескач

Некомерційний індекс précis (стислих викладів рішень) конституційних і міжнародних судів із бази
**CODICES** Венеційської комісії Ради Європи. Індекс шукає за юрисдикцією, датою рішення, рубрикою
тезауруса, алфавітним покажчиком, текстом précis (англійською й французькою) і текстом рішень
(повні тексти англійською й українською). Ним користується
скіл «praktyka-codices» плагіна [sdi-tools](https://github.com/viacheslavpleskach-cpu/sdi-tools).

## Джерело й умови використання

- **Джерело даних:** CODICES, Європейська комісія «За демократію через право» (Венеційська комісія),
  Рада Європи — https://codices.coe.int.
  *Source: CODICES, European Commission for Democracy through Law (Venice Commission), Council of Europe.*
- Це **неофіційна копія**. Вона не пов'язана з Радою Європи і не схвалена нею. Актуальні й офіційні
  дані — лише на сайті CODICES.
- База **некомерційна** й призначена для освітніх і дослідницьких цілей. Її відтворення ґрунтується на
  [умовах сайтів Ради Європи](https://www.coe.int/en/web/portal/disclaimer): інформаційне й освітнє
  використання, з посиланням на джерело, безоплатно.
- **Комерційне використання даних із цього репозиторію суворо заборонено.** Для будь-якого іншого
  використання, ніж зазначене вище, потрібен дозвіл Ради Європи.
- Дані зберігаються без змін. До індексу не потрапляють описи судів і службові відомості сайту
  (зокрема про користувачів).

## Що в репозиторії

| Файл | Призначення |
|---|---|
| `zbir.py` | збирач: перелік précis за юрисдикціями, картки, тезаурус, повні тексти (`--movy-tekstiv eng,ukr`) → SQLite з FTS5 і `meta.json` |
| `codices.py` | пошук в індексі (копія — у sdi-tools, скіл «praktyka-codices») |
| `.github/workflows/zbirka.yml` | процес «Збірка індексу CODICES» (запуск вручну; щотижневе оновлення — згодом) |

Індекс — у релізі [`indeks`](https://github.com/viacheslavpleskach-cpu/codices-indeks/releases/tag/indeks):
`codices.sqlite.xz` (précis), `codices_teksty.sqlite.xz` (повні тексти; скрипт завантажує його лише тоді, коли потрібні тексти)
і `meta.json` (дата збору, кількість précis і текстів, повнота, SHA-256).

## Збір

- API `https://codices.coe.int/api` (без ключа): `POST /search` — перелік précis юрисдикції сторінками по 100;
  `GET /precis/{id}` — картка; `GET /thesaurus`, `GET /country` — довідники.
- **Не більше 1 запиту на секунду**, власний User-Agent `SDI-research/1.0`, повтор на помилках,
  кеш карток (картка не завантажується вдруге).
- Перше заповнення — ≈13 тис. карток, ≈4 години. Якщо одного запуску не вистачило, процес сам запускає
  наступний; реліз публікується лише з повним індексом.
- Картки зберігаються в кеші Actions (`codices-kesh-<номер запуску>`); після збереження нового кешу попередні видаляються, тож кеш завжди один (≈120 МБ).
- Повні тексти — `GET /staticFiles/<шлях із картки>`; у кеші — сирий HTML. Кодування: `<meta charset>` ненадійний
  (українські файли позначено windows-1252, а насправді windows-1251), тому BOM → UTF-8 → windows-1251 для
  кирилиці, інакше windows-1252; далі — HTML-сутності. Файл, якого немає на сайті, повторно запитується через 30 днів.
- Структура відповідей API перевіряється. Якщо вона змінилася, збір зупиняється з повідомленням (код 2).
- `--onovyty-starshi N` поступово перезавантажує картки, старші за N днів (не більше `--onovyty-maks` за запуск),
  щоб підхопити виправлення на сайті.

```bash
python3 -I zbir.py --kesh kesh --vykhid vykhid --kraini ukr,lat   # пробний збір кількох юрисдикцій
python3 -I zbir.py --kesh kesh --vykhid vykhid --limit-khv 320    # повний збір
```

## Схема індексу (версія 1)

| Таблиця | Зміст |
|---|---|
| `precis` | id, код CODICES (`kod`), юрисдикція, суд, палата, дата рішення, номер, офіційна публікація, мови précis, дата зміни на сайті, дата появи в індексі (`dodano`), посилання, шляхи повних текстів |
| `pereklad` | précis кожною мовою: назва, headnote, summary, додаткова інформація, перехресні посилання, покажчик і тезаурус текстом |
| `tezaurus` | дерево тезауруса: код, батьківський код, рівень, назви англійською й французькою, повний шлях |
| `tezaurus_precis`, `pokazhchyk` | рубрики тезауруса précis; ланцюжки алфавітного покажчика |
| `krainy` | юрисдикції: назви, континент, кількість précis на сайті |
| `poshuk` | FTS5 над `pereklad` (`unicode61 remove_diacritics 2`) |
| `meta` | дата збору, повнота, джерело, умови |
| `codices_teksty.sqlite`: `tekst`, `tekst_poshuk` | повні тексти рішень (precis_id, код, мова, шлях, очищений текст) і FTS5 над ними |

## Пошук

```bash
python3 -I codices.py indeks --onovyty
python3 -I codices.py poshuk --tekst '"judicial independence" OR (judge* AND disciplin*)' --krajina ukr,lat
python3 -I codices.py poshuk --tezaurus 4.7.4.1.6 --kontynent Europe --vid 2015-01-01 --vyvid r.xlsx
python3 -I codices.py kartka LAT-2016-1-002
python3 -I codices.py tezaurus discipline
python3 -I codices.py novi --z 2026-12-01
python3 -I codices.py poshuk --de povnyi --tekst 'NEAR(judge disciplinary, 5)' --mova-tekstu eng
python3 -I codices.py tekst LAT-2016-1-002 --shukaty "independence of the court"
python3 -I codices.py zhyvo UKR-2020-3-018      # картка напряму з API
```
