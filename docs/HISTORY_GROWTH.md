# Рост канала History Shorts — правила и анализ (05.12.2026)

Читают: Альтрон (долгая память, docs/), core/yt_growth.py, core/videomap.py, core/history_channel.py. Данные агента роста — memory/history/growth.json, темы аудита — memory/history/seed_topics.json, веса по данным — memory/history/videomap_mix.json.

Команды: «отчёт по каналу истории» / «как растёт канал истории» — отчёт; «проанализируй канал истории» — запустить анализ сейчас. Руками: venv/bin/python core/yt_growth.py run|show.


Данные yt_dash (05.12 вечер): 19 подписчиков, 13 420 просмотров, 22 публичных ролика (01–05.12).
Studio в панели браузера открыт под другим аккаунтом (403) — CTR/удержание не брал.

- Техника (14 роликов): в среднем ~790 просмотров (Tirpitz 1457, Bismarck 1386, Maus 1242, T-90A 1218, First Submarine 1205).
- Истории (8): в среднем ~360. Хит только курьёз Pig War 1859 (1370), Mary Celeste 593.
- Провал — обзорные «широкие» названия: American Civil War 56, Shortest War 68, Boss Tweed 63, Great Fire 158, Stalingrad Explained 392.
- Ниша (Chatarra Heroica, Zack D. Films и т. п.): хит = один парадокс про одну вещь/человека, вопрос в названии, 4–9 слов, петля.

Изменения в коде:
- `core/videomap.py`: STORY-рубрики (курьёз 28 / загадка 24 / выживание 18 / шпионы-побег 16 / древний мир 14 %) для 3 фото-слотов;
  2 моушн-слота — техника с парадоксом. `_analytics()` даёт и хиты, и провалы. `mix_review()` раз в неделю
  (из tick) переставляет веса по просмотрам → `memory/videomap_mix.json`; CLI `videomap.py mix`.
- `core/history_channel.py`: название 35–55 символов «Имя: парадокс/вопрос», запрет Explained/Story of/History of; первая фраза — парадокс.

Ниша (yt-dlp --flat-playlist, последние 60 Shorts): Chatarra «This tank used to hit itself. Why?» 2,9M; Simple History медиана 17,5K, хиты — странные детали оружия (Maus outrun by jogging soldier 379K); Kings and Generals медиана 65K, хиты «Why…?» про Рим/странные законы (1,1M, 423K); The History Guy медиана 172K, короткие названия. Вывод: «Why…?»-вопрос, 20–55 символов, одна странная деталь.

## Агент роста `core/yt_growth.py` (05.12, работает)
- Шаг из демона yt_channel (каждые 5 мин проверяет; запуск раз в 24 ч, 8–23 Ташкента, не во время сборки).
- yt_dash (свои) + yt-dlp (6 каналов: ChatarraHeroica1, SimpleHistory, KingsandGenerals, TheHistoryGuyChannel, HistoryMatters, zackdfilms) → Sonnet → `memory/history/growth.json` (w, hooks, title_tpl, comp, report).
- `videomap.mix()` берёт growth.json (<3 сут), иначе `videomap_mix.json`. `_ask` добавляет крючки недели и свежие хиты конкурентов.
- Каждый день обновляет темы только дня +3 (refresh_ideas(day, day)) — тема переписывается один раз, перед окном сборки 72 ч.
- Отчёт: лог + уведомление Мака + growth.json["report"]. В Телеграм не шлёт (нужно «да» хозяина).
- Вручную: `venv/bin/python core/yt_growth.py run|show`; `videomap.py mix`.
- 05.12: `ideas 2026-12-06` обновил 111 тем, relayout ok. Selftest 114/115 (падает «экран» — слово «ошибк» в описании экрана, не связано).
- Заметил: на 06.12 15:00 стоят error+postponed, на 19:00 hold+postponed (relayout не двигает error/hold) — если hold одобрят, будет 2 ролика в одно время.

## Применён аудит TubeAlfred (05.12 поздно)
- history_channel: title 25–55, ключевое слово в первых 3 словах, без года в начале и #shorts; description 1 предложение; tags 5–8;
  хэштеги «#history #shorts #ниша #Объект» (`_niche()`: militaryhistory/ancientrome/ancientegypt/ancienthistory/coldwar/ww2history/historymystery/weirdhistory).
- `memory/history/seed_topics.json` — 20 тем из аудита; `videomap._ask` подмешивает ещё не сделанные. Обновлены темы 10–13.12 (20 шт, Onoda, USS Barb, U-1206, Fitzgerald…).
- НЕ менял длину (аудит советует 28–45 с, сейчас 60–100 с) — решение за хозяином, это меняет формат/VIDEO_GUIDE.
- 05.12: длина Shorts сокращена до ~40 с (SHORT_SEC в history_channel, motion тоже), петля в сценарии, VIDEO_GUIDE обновлён.

---

## Аудит ниши: History Shorts — SEO / competitor / keyword audit (05.12.2026)

TubeAlfred MCP was not authorized → data collected with yt-dlp (same public fields) + YouTube autocomplete
(suggestqueries ds=yt). No search volume numbers exist in either source — "demand" below = autocomplete presence only.
Raw data: scratchpad of this session (our.jsonl, comp/*.flat, comp/top.jsonl).

## 1. Our channel (26 Shorts, 01–05.12)
Views: top Tirpitz 1457, Bismarck 1386, Pig War 1370, Maus 1242 … bottom Civil War 56, Boss Tweed 63, Karánsebes 66, Shortest War 68.
(Videos are 0–5 days old, so view counts are partly age; treat as direction, not proof.)

What we do now:
- Title: `Name Year: Subtitle` 42–59 chars, Title Case. Almost all are "documentary/explainer" style.
- Description: 200–400 chars SEO prose ("Discover…", "Explore…", "This short history of…") + `#shorts #history` + Source/Images credits.
- Tags: 10–12 long-tail tags (fine, but irrelevant for Shorts reach — see below).

What works / doesn't:
- Works: one concrete object (battleship, Maus) or one absurd event (Pig War). Number in title (188-Ton, 8 Days).
- Doesn't: broad topics (American Civil War, Great Fire, Stalingrad Explained, Shortest War, Story of the Bismarck 210 vs Bismarck 1386).
- Weak words: "Explained", "Story of", "History:", "Discover", "Documentary" — explainer packaging, not a hook.
- The only question-hook title we have ("This Jet Shot Itself Down. How?") got 706 views in its first hours — format is right.
- Problem: "#shorts" in the title wastes characters; descriptions are long and nobody reads them in Shorts feed.

## 2. Competitors (last 80 Shorts each, yt-dlp)
| Channel | median views | title len (median) | top hit |
|---|---|---|---|
| Zack D. Films | 5.05M | 37 | "The Stray Bullet That Changed Direction 😰" 30.8M |
| The History Guy | 148K | 23 | "Why a Pentagon?" 2.9M (3 tags, no hashtags, 74-char desc) |
| Kings and Generals | 65K | 53 | "Why Did Rome Station 30,000 Troops on One Island" 1.1M |
| Simple History | 19.5K | 45 | "Maus Tank: 207-Ton Monster That Had to Swim" 842K |
| Chatarra Heroica | 63K (5 videos) | ~40 | "This tank used to hit itself. Why?" 3.0M, 28 s |
(History Legends checked — current-war news, not our niche, ignored.)

Patterns:
- **Hook formulas of hits**: `Why did X …?` (K&G, History Guy), `This [object] did [impossible thing]. Why?` (Chatarra),
  `The [object] That [paradox]` (Zack D), `[Object]: [one shocking number/detail]` (Simple History).
- **Metadata does not drive Shorts**: the biggest two (Zack D 30M, History Guy 2.9M) have 0–3 tags and empty/tiny descriptions.
  Reach is feed-driven (hook + retention + loop), not search.
- **Length**: biggest hits 28–60 s (Chatarra 28 s, Zack D 31–64 s). Long ones (100–170 s) only work for channels with a big existing base.
- **Hashtags**: K&G uses 3–7 specific CamelCase tags (#RomanBritain #HadriansWall #MilitaryHistory #HistoryShorts);
  Simple History 4–6 (#MausTank #WW2History #MilitaryHistory); Chatarra 2 in title + ~8 in desc.
  `/hashtag/history`, `/hashtag/ww2`, `/hashtag/tanks` are dominated by long-form & cartoons (One Direction, HomeAnimations) —
  broad hashtags give no visibility for a new channel.
- Emoji at end of title (Zack D) — one emoji, matches emotion (😰🤔😮). Optional, cheap to test.

## 3. Keyword ideas (YouTube autocomplete, ds=yt, hl=en)
Strong phrases that match our niche (people type them):
- submarine: "submarine that sank a train", "submarine that went missing", "submarine that imploded/exploded"
- soldier/pilot: "the soldier who didn't know ww2 ended", "the soldier who fought in 3 armies", "the soldier who refused to die",
  "pilot who did the impossible", "pilot who saved the plane"
- plane: "plane that disappeared", "plane that never lands", "plane that crashed"
- disaster: "worst disasters in history", "worst disasters caused by humans", "nuclear accidents in history", "nuclear accident japan 1999"
- ancient: "why did rome fall / leave britain / destroy carthage / not conquer germania", "ancient egypt mystery/secrets"
- mystery: "shipwreck mystery of the edmund fitzgerald", "escape from alcatraz"
- spies: "cold war spy stories / gadgets / technology"
- "weird history shorts", "weird history facts", "weird history medieval"
Dead seeds (polluted by games/movies/music): "this tank", "battleship", "spy who", "escape from", "history".

## 4. RULES for Altron (videomap / history_channel)
**Title formula** (pick one, 25–50 chars, no "#shorts", no Year: prefix unless the year IS the hook):
1. `This [object] [did impossible thing]. Why?` — e.g. "This submarine sank a train. How?"
2. `Why did [actor] [strange action]?` — e.g. "Why did Rome never salt Carthage?"
3. `The [person/object] who/that [paradox]` — reuse autocomplete stems "The soldier who…", "The plane that…", "Submarine that…"
4. `[Object]: [one shocking number]` — only for vehicles (Simple History style): "Maus: 188 tons, outrun by a jogger".
Ban: Explained, Story of, History of, Documentary, Discover, "The Most Bizarre…", lists, whole wars/eras.
Must contain: one concrete object or person + a paradox/contradiction. Put the searchable noun (tank/submarine/pilot/Rome) in the first 3 words.

**Hook (first spoken line, ≤2 s)** = the title paradox said as a fact: "In 1945, an American submarine destroyed a train." Never start with a date or a name alone.
**Length**: 28–45 s target, hard max 59 s. Last line returns to the first shot/phrase (loop).

**Description** (short): 1 sentence with the main keyword phrase + 3–5 hashtags + Source line. Drop "Discover/Explore" prose.
**Hashtags** (3–5 total, first one shows above title):
- always: `#history`, `#shorts`
- + 1 niche: `#militaryhistory` | `#weirdhistory` | `#historymystery` | `#ancientrome` / `#ancientegypt` | `#coldwar` | `#ww2history`
- + 1 specific CamelCase object tag: `#USSBarb`, `#HirooOnoda`, `#MausTank`, `#EdmundFitzgerald`
Never more than 5; never #viral/#fyp spam.
**Tags**: keep 5–8 (object name, object+year, autocomplete phrase); they barely matter — don't spend tokens on 12.

## 5. 20 recommended topics (each: object + paradox; hook = first line)
1. "This soldier fought WW2 until 1974." — Hiroo Onoda, Lubang. Hook: "He kept fighting World War Two for 29 years after it ended." (autocomplete match)
2. "This submarine sank a train. How?" — USS Barb, July 1945, sailors went ashore on Karafuto and mined the rails. (autocomplete match)
3. "A toilet sank this submarine." — U-1206, April 1945, wrong valve sequence flooded the boat.
4. "This submarine sank itself. Why?" — USS Tang, Oct 1944, its last torpedo circled back.
5. "This bomber was found 16 years late." — B-24 "Lady Be Good", lost 1943, found in the Libyan desert 1958.
6. "He survived both atomic bombs." — Tsutomu Yamaguchi, Hiroshima then Nagasaki.
7. "She survived the Titanic — and its sister." — Violet Jessop: Olympic collision 1911, Titanic 1912, Britannic 1916.
8. "This F-15 landed with one wing." — Israeli F-15, 1983 mid-air collision, pilot Zivi Nedivi landed it. (autocomplete "pilot who did the impossible")
9. "A wooden plane outran German fighters." — de Havilland Mosquito.
10. "The spy who invented 27 fake spies." — Juan Pujol García "Garbo", fooled Germany about D-Day, got both an Iron Cross and an MBE.
11. "A dead man fooled Hitler." — Operation Mincemeat, 1943, fake papers on a corpse off Spain.
12. "A gift bugged the US ambassador for 7 years." — "The Thing", Great Seal bug, Moscow 1945–1952, no battery. (cold war spy gadgets)
13. "Why did Rome NOT salt Carthage?" — the salting story is a later myth; what Rome really did in 146 BC. (autocomplete "why did rome destroy carthage")
14. "Who really built the pyramids? They signed it." — workers' gang graffiti like "Friends of Khufu". (ancient egypt secrets)
15. "A 2,000-year-old computer from a shipwreck." — Antikythera mechanism.
16. "The ship that never sent a Mayday." — Edmund Fitzgerald, 1975, last words "We are holding our own." (autocomplete match)
17. "One ship explosion flattened a city." — Halifax, 1917, Mont-Blanc; ~2,000 dead.
18. "A wave of syrup killed 21 people." — Boston Molasses Flood, 1919.
19. "They mixed uranium in buckets." — Tokaimura criticality, Japan 1999. (autocomplete "nuclear accident japan 1999")
20. "The US dropped two nukes on itself." — Goldsboro B-52 crash, 1961; one switch stopped a detonation.

Mix suggestion vs our data: vehicles-with-paradox (2,3,4,5,8,9) for the 2 motion slots; story slots get mystery (5,16), survival (1,6,7),
spies (10,11,12), ancient (13,14,15), disasters (17,18,19,20). Already used: F11F Tiger (don't repeat), Alcatraz, Mary Celeste.
Facts are from general knowledge — the script step must still verify each against a source (Wikipedia link in description) before publishing.
