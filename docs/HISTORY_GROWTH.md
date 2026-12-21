# Рост канала History Shorts — правила и анализ (05.12.2026)

Читают: Альтрон (долгая память, docs/), core/yt_growth.py, core/videomap.py, core/history_channel.py. Данные агента роста — memory/history/growth.json, темы аудита — memory/history/seed_topics.json, веса по данным — memory/history/videomap_mix.json.

Команды: «отчёт по каналу истории» / «как растёт канал истории» — отчёт; «проанализируй канал истории» — запустить анализ сейчас. Руками: venv/bin/python core/yt_growth.py run|show.


## Образцы: маленькие быстрорастущие каналы и приёмы хитов (07.12.2026)

хозяин 07.12: «используй YouTube-агента и при создании видео — вирусные ролики, как у нишевых каналов с 60–108 роликами и ~20 тыс. подписчиков».

**Как искал.** yt-dlp без входа в аккаунт, с паузами: хиты 24 хэштегов ниши → 210 каналов → страница канала (подписчики, число видео) → вкладка /shorts. Порог: Shorts ≤ 130, подписчиков ≥ 10 000, английский язык, наша ниша. По 3 главных ролика-выброса каждого канала: дата, длина, первые 9 секунд звука (локальный whisper), кадры на 0,1 и 1,5 с. Данные: `memory/history/growth.json` → `small_wins`.

| Канал | Подписчики | Видео | Медиана просмотров | Shorts в неделю | Активен | Подписчиков на 1000 просмотров | Тип и ниша |
|---|---|---|---|---|---|---|---|
| [Curiously Coded](https://www.youtube.com/@InSites_CuriouslyCoded) | 141 000 | 124 | 28 000 | 3.9 | 2026-03 → 2026-11 | 6.26 | голос en, топ-3; загадки авиации, серия |
| [GlitchNova3D](https://www.youtube.com/@GlitchNova3D) | 17 300 | 30 | 5 500 | 5.2 | 2026-10 → 2026-11 | 0.75 | голос en, 3D; как это работает / как изобрели |
| [3D ARTA](https://www.youtube.com/@3Darta) | 15 800 | 72 | 410 000 | 1.4 | 2025-12 → 2026-12 | 0.23 | голос en, 3D-разрезы; военная техника: как устроено |
| [The Interesting Past](https://www.youtube.com/@theinterestingpast) | 15 100 | 56 | 46 000 | 3.4 | 2025-04 → 2025-08 | 0.5 | голос en, фото+слова; курьёзы: странные предметы войны |
| [Blipstory](https://www.youtube.com/@blipstory) | 10 900 | 55 | 37 000 | 2.2 | 2026-06 → 2026-12 | 0.85 | голос en, 3D-сценки; курьёзы и быт Рима |
| [Operation Safa](https://www.youtube.com/@operationsafa) | 87 500 | 53 | 47 000 | 4.9 | 2026-09 → 2026-11 | 0.52 | без голоса  текст en, реальные кадры; военные случаи / спецоперации |
| [Curiosity Flash](https://www.youtube.com/@Curiosityflash-b1s) | 37 200 | 41 | 16 000 | 11.0 | 2026-11 → 2026-12 | 12.05 | без голоса  текст en; как это работает / как делают |
| [Mimy Aviation](https://www.youtube.com/@MimyAviation) | 25 700 | 53 | 115 000 | 2.8 | 2026-08 → 2026-12 | 0.82 | без голоса  текст en; история авиации: тогда и сейчас |
| [Military StoriesYT](https://www.youtube.com/@MilitaryStoriesYT) | 18 800 | 68 | 26 000 | 7.0 | 2026-09 → 2026-12 | 0.39 | без голоса  текст en, реальные кадры; военные случаи |

Не включены: каналы на хинди/урду с английскими названиями (Sarfira Factube, Annu Facts 3D, The Independent Bro, Ishfaq The Xplainer); каналы чуть выше порога по числу роликов (Vibrant History 152 тыс. / 139 Shorts, Impetus 37,8 тыс. / 137); Chatarra Heroica (7 роликов, хит 5 млн, но только 4 890 подписчиков).

**Что видно по цифрам.**
- Просмотры Shorts плохо превращаются в подписчиков: у образцов 0,2–1 подписчик на 1000 просмотров. 20 тыс. подписчиков = примерно 20–70 млн просмотров, то есть нужны несколько роликов-миллионников, а не много средних.
- Исключение — серия с участием зрителей: Curiously Coded («Top 3 flights…», «Part 4: flights YOU mentioned in the comments») — 6 подписчиков на 1000 просмотров.
- Хиты сидят гроздьями: один удачный предмет или формат канал повторяет 5–7 раз (Tiger I/II у 3D ARTA, вещи Второй мировой у The Interesting Past, быт Рима у Blipstory).
- Никто из образцов не выкладывает 5 роликов в день: 1–7 в неделю. Наши 5 в день — решение хозяина, не менял.
- Длина хитов: 17–30 с у роликов про предмет или деталь, 45–65 с (до 103 с) у сюжетных историй. У нас сейчас около 40 с.
- Названия хитов короче наших и без двоеточия: медиана 34–47 символов, «The Mickey Mouse Gas Mask», «The Tree That Almost Started WW3».

**Хиты и их первые слова.**
- **Curiously Coded** — «Top 3 Mysterious Flights That Never Came Back 👀✈️» 5.0 млн (×178.6 к медиане), 49 с. Первые слова: «These are the top three planes that disappeared mysteriously.»
- **Curiously Coded** — «Top 3 Largest Aircraft Ever Built… Shouldn’t Even Fly 😳✈️» 4.7 млн (×167.9 к медиане), 46 с. Первые слова: «These are the top three largest aircraft ever built.»
- **GlitchNova3D** — «How Electrical Outlets Work🤔» 23.0 млн (×4181.8 к медиане), 24 с. Первые слова: «Oh»
- **GlitchNova3D** — «How Mr. Potato Head Was Invented🤔» 0.0 млн (×5.8 к медиане), 30 с. Первые слова: «He pushed two plastic eyes into a real potato, then stuck a nose below them, and added a mustache and a hat.»
- **3D ARTA** — «The Tiger II’s Hidden Grenade Launcher» 8.8 млн (×21.5 к медиане), 20 с. Первые слова: «The Tiger II had a weapon you could easily miss.»
- **3D ARTA** — «How Did the Tiger I Gunner Turn the Turret With His Feet?» 8.1 млн (×19.8 к медиане), 29 с. Первые слова: «The Tiger's gunner turned the turret with his foot, but the original pedal had a problem.»
- **The Interesting Past** — «The Mickey Mouse Gas Mask 🤯» 9.9 млн (×215.2 к медиане), 20 с. Первые слова: «The Mickey Mouse gas mask looked playful, but it had a terrifying backstory.»
- **The Interesting Past** — «The Nazi Belt Buckle Gun 🤯» 9.3 млн (×202.2 к медиане), 20 с. Первые слова: «If SS officers were about to be captured, they had one last trick up their sleeve.»
- **Blipstory** — «How Romans Solved The Women Problem 💃» 2.9 млн (×78.4 к медиане), 66 с. Первые слова: «The city had no women because it was full of runaway slaves, bandits, and guys nobody wanted around.»
- **Blipstory** — «The Tree That Almost Started WW3 🪵» 2.2 млн (×59.5 к медиане), 103 с. Первые слова: «This tree almost started World War III, and yes, it's a true story.»
- **Operation Safa** — «Not Every Shot Goes as Planned» 77.0 млн (×1638.3 к медиане), 48 с. Без голоса: факт одной фразой текстом в кадре.
- **Operation Safa** — «Expectation vs Reality: Tactical Operator Edition» 31.0 млн (×659.6 к медиане), 11 с. Без голоса: факт одной фразой текстом в кадре.
- **Curiosity Flash** — «This Is How a Professional Baseball Is Made» 1.1 млн (×68.8 к медиане), 22 с. Без голоса: факт одной фразой текстом в кадре.
- **Curiosity Flash** — «What Happens When a Dam Releases Years of Water?» 0.4 млн (×27.9 к медиане), 31 с. Без голоса: факт одной фразой текстом в кадре.
- **Mimy Aviation** — «Aircraft Then vs Now: The Untold Stories! ✈️💔» 9.7 млн (×84.3 к медиане), 16 с. Без голоса: факт одной фразой текстом в кадре.
- **Mimy Aviation** — «AIRCRAFT THEN vs NOW: Gone But Never Forgotten! ❤️‍🩹✈️» 3.9 млн (×33.9 к медиане), 16 с. Без голоса: факт одной фразой текстом в кадре.
- **Military StoriesYT** — «The incredible accuracy of the Turkish soldie» 24.0 млн (×923.1 к медиане), 11 с. Без голоса: факт одной фразой текстом в кадре.
- **Military StoriesYT** — «A ceremony that could have ended in tragedy…» 8.1 млн (×311.5 к медиане), 9 с. Без голоса: факт одной фразой текстом в кадре.

**Первый кадр хитов (по кадрам на 0,1 и 1,5 с).** Сам предмет крупно с первой же секунды, без заставки и логотипа; подпись из 1–3 слов (имя предмета или парадокс), слова озвучки появляются по одному; главная деталь выделена красной стрелкой или красным свечением; у 3D-каналов — разрез машины с экипажем внутри; у каналов без голоса — факт одной фразой в шапке кадра.

### Приёмы (`yt_growth.TRICKS0`, в `growth.json` → `tricks`)
1. **hidden_part** (странная деталь знаменитой машины; техника 3D) — ONE famous machine + ONE odd part, feature or crew action that can be SEEN on a 3D model from outside.
   Название: `The [Machine]'s Hidden [Part] / How Did the [Machine] Crew [Do X] With [odd means]?`. Первая фраза: `The [machine] had a [part] you could easily miss.`. Первый кадр: the machine close-up, the part glowing red; label = machine name or the part (2-3 words).
   Примеры: The Tiger II's Hidden Grenade Launcher 8.8M; How Did the Tiger I Gunner Turn the Turret With His Feet? 8.1M (3D ARTA, median 410K).
2. **why_design** (почему так сделано; любой ролик) — a visible strange design or decision that turns out to have a logical reason.
   Название: `Why Did [X] [strange thing]? / Why [X] Were Built to [odd verb]`. Первая фраза: `[X] [did the strange thing] on purpose, because [teaser of the reason].`. Первый кадр: the strange feature itself + a 2-4 word question: WHY NO TURRET?.
   Примеры: Why Did the Tiger II Get a New Turret? 3.5M; Why Did Germany Put Tiger Turrets on Concrete Blocks? 2.3M; Why Roman Spears Were Built to Bend 499K (13x median).
3. **how_works** (как это работает; техника 3D) — a weapon or machine does something that looks impossible; show the mechanism step by step.
   Название: `How [X] Works / This [weapon] [impossible ability]. How?`. Первая фраза: `start with the action itself, no setup: This [weapon] [goes through 60 metres of rock].`. Первый кадр: the mechanism in motion, cutaway; label = the ability + HOW?.
   Примеры: How Electrical Outlets Work 23M (GlitchNova3D); How The Molotov Cocktail Works 723K (16x); How Artillery Triggers Controlled Avalanches 144K (9x).
4. **odd_object** (странный предмет с тёмной историей; истории) — ONE small object that looks harmless, funny or ordinary + its real dark or clever purpose (gadgets, spy tools, wartime items).
   Название: `The [Odd Adjective] [Object] (3-6 words, no colon, no year)`. Первая фраза: `The [object] looked [playful], but it had a [terrifying] backstory.`. Первый кадр: the object alone on a plain background from the first frame; label = its name in 2-4 words.
   Примеры: The Mickey Mouse Gas Mask 9.9M (215x median); The Nazi Belt Buckle Gun 9.3M; The Genius Jerry Can Design 1.8M (The Interesting Past).
5. **almost** (мелочь, которая чуть не…; любой ролик) — one tiny thing (a tree, a pig, a typo, a bear) that almost caused a huge disaster or war.
   Название: `The [Thing] That Almost [Started WW3]`. Первая фраза: `This [thing] almost [started World War III], and yes, it's a true story.`. Первый кадр: the tiny thing with a red arrow on it; label: THIS [THING] -> [WORLD WAR III].
   Примеры: The Tree That Almost Started WW3 2.2M (59x, Blipstory); our Pig War 1859 — best story on our channel.
6. **daily_life** (быт прошлого глазами зрителя; истории) — how people of one famous culture solved a relatable everyday problem (money, hair, marriage, food, army training); may address the viewer as 'you'.
   Название: `How [Romans] Solved [relatable problem] / Your First [Week] in [the Roman Army]`. Первая фраза: `start in the middle of the problem: The city had no women, because it was full of runaway slaves and bandits.`. Первый кадр: one person of that era close-up; label = 1-2 words: WOMEN / BLOND HAIR.
   Примеры: How Romans Solved The Women Problem 2.9M (78x); Romans' Obsession with Blond Hair 1.5M; How Some Romans Made Their Millions 1.3M (Blipstory).
7. **second_life** (военная вещь в обычной жизни; истории) — a wartime object or invention that became an everyday item the viewer may own or use.
   Название: `[WW2 thing] Became [everyday item] / The Genius [Object] Design`. Первая фраза: `Some [WW2 things] were turned into [everyday items], and you might even own one yourself.`. Первый кадр: the object then and now side by side; label = the object name.
   Примеры: World War 2 Ammo Boxes Became Everyday Items 2.2M (48x); WW2 Helmets Became Cooking Pots 1.3M; The Genius P-38 Tool 1.2M.
8. **series** (серия по своему хиту; любой ролик) — a NEW angle on a machine, object or people that already was a hit on OUR channel (another part, another paradox); put the new angle in the topic head (e.g. 'Tirpitz smoke screen: ...'); at most 1 topic in 5.
   Название: `same subject name first + the new angle`. Первая фраза: `name the already-known subject in the first 3 words, then the new paradox`. Первый кадр: the same hero object, a different part highlighted.
   Примеры: 3D ARTA: 6 of its 7 top hits are Tiger I/II; Curiously Coded: 'Top 3 ... flights' x7, 'Part 4: flights YOU mentioned in the comments' 2.3M; Mimy Aviation: 'Aircraft Then vs Now' x6.
9. **self_own** (сам себе враг; любой ролик; свой, не из образцов) — a machine, army or person defeats itself in an absurd way.
   Название: `This [object] [did the impossible to itself]. Why?`. Первая фраза: `This [object] [shot itself down / sank itself].`. Первый кадр: the object + 2-4 words of the paradox: SHOT ITSELF DOWN.
   Примеры: This tank used to hit itself. Why? 5.0M (Chatarra Heroica, 7 videos); our 'This Jet Shot Itself Down. How?'.
10. **one_who** (человек против невозможного; истории; свой, не из образцов) — one person with an impossible record or survival (for survival, spies and mystery rubrics).
   Название: `The [person] Who [paradox]`. Первая фраза: `He [did the impossible thing], and [twist].`. Первый кадр: the person's face or silhouette; label = the record in numbers: 29 YEARS.
   Примеры: The Soldier Who Fought WW2 Until 1974 (YouTube autocomplete: 'the soldier who...').

### Формулы для сценария (`growth.json` → `script`)
- Первая фраза: Первая фраза = название, сказанное как факт: предмет назван в первых 3–5 словах. В той же фразе поворот через but / because / and yes («…looked playful, but it had a terrifying backstory»; «This tree almost started World War III, and yes, it's a true story»). До 14 слов. Не с даты («In 1944…»), не с приветствия, не с «Did you know». Можно задеть зрителя: «…and you might even own one yourself».
- Название: 20–50 символов, 4–9 слов, без двоеточия и без года: «The Mickey Mouse Gas Mask», «The Tree That Almost Started WW3», «Why Roman Spears Were Built to Bend». Предмет назван прямо (Tiger II, Romans, gas mask) + одно странное слово (Hidden, Almost, Genius, Obsession) или вопрос How/Why. В конце можно один эмодзи по эмоции (🤯 😱).
- Первый кадр: thumb = 1–3 слова крупно: имя предмета или сам парадокс («THIS TREE», «Mickey Mouse Gas Mask», «WHY NO TURRET?»), не повтор названия целиком. С первой секунды в кадре сам предмет крупно: без заставки, логотипа и общего плана. В запросах картинок и prompt первой сцены — предмет крупным планом; главная деталь выделена (красная стрелка или свечение).
- Нельзя: Explained, Story of, History of, Documentary; целые войны и эпохи; списки «10 facts»; двоеточие и год в начале названия.
- Концовка: Последняя сцена: вопрос «Which [machine/object] next? Comment» — у канала-образца с серией по комментариям 6 подписчиков на 1000 просмотров против 0,2–1 у остальных.
- Длина: Хиты образцов: 17–30 с (предмет или деталь), 45–65 с (сюжетная история).

### Что изменено в коде (07.12)
- `core/yt_growth.py`: `small_wins` (образцы; раз в неделю `small_refresh()` перепроверяет цифры и свежие хиты, они идут в суточное решение `decide()`), `discover()` — поиск новых образцов вручную (`yt_growth.py discover`, ~10 минут, только показывает), `tricks()`, `brief(topic)` — кусок подсказки сценария, `viral_score()` / `score_folder()` — оценка 1–10 названия и первой фразы (цепочка `story_check`, один вызов; без мозга — по правилам), `trick_stats()` — наши средние просмотры по приёмам. Поля `small_wins`, `tricks`, `script` переживают суточный пересчёт.
- `core/videomap.py`: `_ask()` требует у каждой темы приём (`trick`) и черновик названия (`title_idea`), темы без приёма и широкие обзоры (`_broad()`: «History of», «Explained», целая война или эпоха, списки) отсекаются; приём `series` разрешает новый угол на свой хит (`_dup(..., series=True)`); после сборки `make_item()` пишет в пункт `viral` и `viral_why` (ничего не блокирует); `refresh_ideas()` перечитывает карту перед записью и не трогает темы с пометкой «хозяин».
- Оценки копятся в `memory/history/viral.jsonl` — через 2–3 недели можно сверить оценку с просмотрами.
- CLI: `yt_growth.py small | discover | tricks | score "<название>" "<первая фраза>" | score <папка ролика>`.
- `core/history_channel.py` НЕ менялся (файл был занят другим чатом). Патч: в `script()` после блока SEO добавить `prompt += "\n" + yt_growth.brief(topic, motion)` — точный текст в заметке `history-viral-agent-2026-12-07.md`.

**Что не проверено.** CTR и удержание образцов (это видно только владельцу канала). Возраст каналов — по дате самого старого из оставшихся Shorts; удалённые ролики не видны (Curiosity Flash: 37 тыс. подписчиков при 26 днях и 3 млн просмотров — похоже на перепрофилированный старый канал). Число видео у Curiously Coded, Mimy Aviation и Operation Safa — по вкладкам Shorts и Videos, подпись страницы не разобралась. Первые слова — только у каналов с английским голосом.

---

## Анализ 05.12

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
