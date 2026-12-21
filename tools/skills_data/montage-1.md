# область: видеомонтаж

### resolve-nastrojki-proekta
name: DaVinci Resolve: настройки проекта
keys: resolve, project settings, разрешение, частота кадров, fps, timeline color space, настройки проекта
desc: Проект с верным разрешением, fps и цветовым пространством с первого клипа.
when: Создаёшь новый проект или ролик выходит не в том fps.
steps:
1. Project Settings (шестерёнка справа внизу) > Master Settings.
2. Timeline resolution: 1920×1080 (или 3840×2160 для 4K); для Shorts — 1080×1920 (Mismatch resolution ставь после).
3. Timeline frame rate = fps исходников (чаще 30 или 25, кино 24). Меняй до первого клипа: на готовом таймлайне не поменять.
4. Playback frame rate = тот же.
5. Color Management: для Rec.709-съёмки — Color science DaVinci YRGB, Timeline color space Rec.709 Gamma 2.4.
6. Сохрани как пресет: Save as User Preset.
errors:
- Разный fps таймлайна и исходников: дрожание.
- Менять fps после начала монтажа.
check:
- Таймлайн совпадает с большинством клипов, лишних Mismatch нет.

### resolve-media-pool-i-proksi
name: Media Pool, bins и proxy
keys: media pool, bin, proxy, optimized media, медиа, тормозит 4K, организация
desc: Упорядоченный проект и плавное воспроизведение тяжёлых файлов.
when: Много клипов или 4K/H.265 тормозит.
steps:
1. Создай bins: ПКМ в Media Pool > New Bin: 01_Видео, 02_Звук, 03_Музыка, 04_Графика.
2. Импорт: Cmd+I или перетащи папку из Finder.
3. Цвет-метки и Smart Bins (Keywords) для поиска.
4. Тяжёлые клипы: ПКМ > Generate Proxy Media (Playback > Proxy Mode > Half).
5. Для слабого кадра/гаммы — Generate Optimized Media (ProRes/DNxHR).
6. Перед экспортом выключи Proxy Mode.
errors:
- Экспорт с включённым Proxy: мыло в итоге.
- Свалка клипов без папок.
check:
- Воспроизведение без пропуска кадров, Proxy Mode выключен перед Deliver.

### resolve-chernovoj-montazh-i-klavishi
name: Черновой монтаж и клавиши резки
keys: cut page, edit page, Cmd+B, ripple delete, горячие клавиши, нарезка, blade
desc: Быстрая нарезка первого варианта ролика на клавишах.
when: Из сырого материала нужно собрать черновик.
steps:
1. Страница Edit; клипы в таймлайн перетаскиванием; I и O — метки куска в Source Viewer.
2. J/K/L — просмотр назад/стоп/вперёд; повтор J/L ускоряет.
3. Cmd+B — разрез на плейхеде; Delete — удалить с дырой, Shift+Delete — Ripple Delete без дыры.
4. N — включить/выключить прилипание (snapping).
5. A — Selection, B — Blade, T — Trim.
6. Сначала выкинь лишнее, потом порядок, потом детали.
errors:
- Delete вместо Ripple Delete: остаются дыры.
- Резать по музыке до чернового порядка.
check:
- Черновик собран целиком, без дыр и чёрных кадров.

### resolve-j-l-skleyki
name: J- и L-склейки
keys: j cut, l cut, split edit, склейка со звуком, перекрытие звука, диалог
desc: Звук входит раньше картинки или остаётся после неё — монтаж не рубит речь.
when: Диалог или закадр, где хочется мягкий переход между планами.
steps:
1. На Edit page выключи Linked Selection (кнопка со скрепкой над таймлайном).
2. Либо оставь включённым и зажми Option, чтобы выделить только аудио клипа.
3. L-склейка: тяни край аудио первого клипа вправо, картинка уже сменилась.
4. J-склейка: тяни аудио второго клипа влево, звук входит раньше картинки.
5. Длина нахлёста 0.2–1 с; на стыке добавь Cross Fade (Cmd+T) на аудио.
errors:
- Забыть вернуть Linked Selection: потом аудио уезжает отдельно.
- Слишком длинный нахлёст — слова накладываются.
check:
- Прослушай стык: нет щелчка, речь не повторяется.

### resolve-multikamera-i-sinhron
name: Мультикамера и синхрон по звуку
keys: multicam, синхронизация, auto sync audio, две камеры, waveform, внешний микрофон
desc: Несколько камер и внешний звук синхронны, переключение на лету.
when: Снял телефоном и камерой или записал голос отдельно.
steps:
1. Отдельный микрофон: выдели видео и аудио в Media Pool > ПКМ > Auto Sync Audio > Based on Waveform.
2. Две камеры: выдели клипы > ПКМ > Create New Multicam Clip Using Selected Clips, Angle Sync = Audio.
3. Положи multicam-клип на таймлайн, в Source Viewer выбери режим Multicam.
4. Воспроизводи и кликай угол — это нарезка; затем правь стыки.
5. Аудио оставь от микрофона, камерный звук приглуши.
errors:
- Нет общего звука между камерами: синхрон не найдётся.
- Забыть хлопок/метку при съёмке.
check:
- Губы совпадают на всей длине, а не только в начале.

### resolve-skorost-retime-i-stabilizaciya
name: Скорость, Retime и стабилизация
keys: retime, speed ramp, optical flow, slow motion, замедление, стабилизация, stabilizer
desc: Плавные замедления, разгоны и спокойная картинка с рук.
when: Нужен слоу-мо, эффект ускорения или тряска в кадре.
steps:
1. Клип > Cmd+R (Retime Controls) > стрелки скорости; Retime Curve для плавного ramp.
2. Для плавности: Inspector > Retime and Scaling > Retime Process = Optical Flow.
3. Слоу-мо хорошо из 60/120 fps при 30 fps таймлайна.
4. Speed ramp: добавь Speed Point на кривой, поменяй скорость до/после и сгладь точки.
5. Стабилизация: Color page > Tracker > Stabilizer > Stabilize; Mode Perspective/Similarity/Translation, Smooth 0.2–0.5.
6. Включи Zoom, если появились края.
errors:
- Optical Flow на тонких деталях даёт артефакты.
- Сильная стабилизация даёт «плавание» кадра.
check:
- Замедление без ступенек, края кадра не видны.

### resolve-cvetokorrekciya-po-nodam
name: Цветокоррекция по нодам
keys: color page, ноды, scopes, баланс белого, контраст, насыщенность, waveform, parade
desc: Правильный свет и цвет одним набором нод.
when: Клип слишком тёмный, жёлтый или плоский.
steps:
1. Page Color; Workspace > Video Scopes — Waveform, Parade, Vectorscope.
2. Node 1 (Alt+S — новая нода): баланс белого пипеткой по серому и экспозиция Gain/Lift.
3. Waveform: тени около 0–5 %, свет до 95–100 %; не вылезай за них.
4. Node 2: контраст (Contrast, Pivot 0.435) и насыщенность (Sat 50 по умолчанию, 55–60 мягко).
5. Node 3 — стиль; потом Copy нод на остальные клипы (Cmd+C / Alt+V).
6. Сравни до/после: Cmd+D для отключения градации.
errors:
- Крутить стиль до баланса белого.
- Пересвет в Waveform выше 100 %.
check:
- Parade ровный, кожа лежит на линии кожи вектороскопа.

### resolve-log-lut-color-space-transform
name: LOG-съёмка и LUT
keys: log, lut, color space transform, cst, apple log, s-log, плоская картинка
desc: Плоское LOG-видео превращено в корректный Rec.709 без выжженных цветов.
when: Снимал в LOG (iPhone Apple Log, камера S-Log/C-Log).
steps:
1. Узнай профиль съёмки (Apple Log, S-Log3, Canon Log и т.д.).
2. Color page > Effects > ResolveFX Color > Color Space Transform на Node 1.
3. Input Color Space и Input Gamma — профиль камеры; Output — Rec.709 и Gamma 2.4.
4. Включи Tone Mapping и Gamut Mapping — меньше выжигов.
5. Вместо CST можно LUT: ПКМ на ноде > LUT, но лучше официальный LUT производителя.
6. Затем балансируй как обычный клип.
errors:
- LUT от другого профиля: цвета уезжают.
- Два преобразования подряд (CST + LUT): пересвет.
check:
- Чёрные не серые, свет не обрезан в Waveform.

### resolve-kozha-i-kvalifikator
name: Кожа и квалификатор
keys: qualifier, HSL, кожа, лицо, skin tone, vectorscope, выделить цвет
desc: Естественный цвет кожи и точечная правка отдельных цветов.
when: Лицо желтит, краснит или нужно усилить один цвет.
steps:
1. Новая нода (Alt+S) > Qualifier > HSL, пипетка по коже.
2. Включи Highlight (Cmd+H) и подкрути Hue/Sat/Lum, пока матка чистая.
3. Matte Finesse: Blur Radius 5–10, Clean Black/White по месту; Denoise 2–4.
4. Нажми Alt+O (Outside) только если нужна противоположная часть.
5. Положи кожу на линию Skin Tone на векторскопе.
6. Правь мягко: Sat ±5, Hue до ±5.
errors:
- Резкий край маски: видна «рамка» на лице.
- Тянуть кожу в оранжевый.
check:
- Лицо не отличается по цвету от рук и шеи.

### resolve-titry-text-plus
name: Титры в Resolve (Text+)
keys: титры, text+, fusion, lower third, заголовок, надпись
desc: Чистый заголовок и нижняя плашка в едином стиле.
when: Нужны подписи, названия или плашка с именем.
steps:
1. Effects > Titles > Text+: перетащи на дорожку выше видео.
2. Inspector: Font, Size, Color; для читаемости Shading > Outline 1–3 или Drop Shadow.
3. Положение: нижняя треть, отступ от края 5–8 %; не ближе к низу, чем плашка YouTube.
4. Нижняя плашка: Text+ + прямоугольник Fusion или готовый Lower Third из Titles; длительность 3–4 с.
5. Скопируй стиль на другие титры: Cmd+C, затем Alt+V (Paste Attributes).
errors:
- Мелкий белый текст без контура на светлом фоне.
- Три разных шрифта в одном ролике.
check:
- Текст читается на экране телефона, стиль одинаков во всех титрах.

### resolve-subtitry-srt
name: Субтитры в Resolve и файл SRT
keys: субтитры, subtitles, srt, captions, автосубтитры, closed captions
desc: Субтитры в ролике или отдельный SRT для YouTube.
when: Нужны субтитры к речи.
steps:
1. Timeline > Create Subtitles from Audio (функция может быть только в Studio; в Free — вручную).
2. Вручную: ПКМ слева от дорожек > Add Subtitle Track, затем на дорожке ПКМ > Add Subtitle.
3. Исправь имена, бренды и числа; одна строка до ~42 знаков, максимум 2 строки.
4. Показ каждой фразы минимум 1–1.5 с.
5. SRT: Deliver > Subtitle Settings > Export As Separate File. Вжигание: Burn Into Video.
6. На YouTube загрузи SRT в Studio > Субтитры.
errors:
- Не проверить автоперевод имён и моделей телефонов.
- Вжечь субтитры, когда нужен переключаемый файл.
check:
- Каждая строка читается за время показа, имена верны.

### resolve-fairlight-zvuk-i-shum
name: Звук на Fairlight и шумоподавление
keys: fairlight, звук, громкость, дб, компрессор, шумоподавление, voice isolation, музыка под голос
desc: Чистый голос около −12…−6 dB и музыка под ним.
when: Голос тихий, шумный или музыка заглушает слова.
steps:
1. Page Fairlight; голос — пик −12…−6 dB, средняя около −14 LUFS для YouTube.
2. Компрессор: Dynamics > Compressor, Ratio 3:1, Threshold −20 dB, Attack 10 мс, Release 100 мс.
3. EQ: срез ниже 80 Гц на голосе (High-pass).
4. Шум: Effects > Noise Reduction; Voice Isolation — только Studio (платная). Бесплатно: Noise Reduction + высокий срез.
5. Музыка на голос: −20…−25 dB; на паузах поднимай на 4–6 dB.
6. На мастере Limiter −1 dB.
errors:
- Пики выше 0 dB: хруст.
- Музыка ровно на уровне голоса.
check:
- Метр Loudness около −14 LUFS, голос слышен на телефоне.

### resolve-eksport-youtube-deliver
name: Экспорт для YouTube
keys: deliver, экспорт, h.264, h.265, битрейт, render, youtube preset
desc: Файл для YouTube без лишнего веса и потери качества.
when: Ролик готов, нужно выгрузить файл.
steps:
1. Page Deliver > пресет YouTube или Custom Export; формат MP4, кодек H.264.
2. 1080p: Quality Restrict 12–16 Мбит/с (30 fps); 4K: 45–60 Мбит/с. H.265 меньше, но проверь совместимость.
3. Resolution и Frame rate = таймлайн; Key Frames Automatic.
4. Audio: AAC, 320 kbps; Export Audio включён.
5. Выбери Render at Source Resolution; Add to Render Queue > Render All.
6. Proxy Mode выключи; открой файл и проверь.
errors:
- Низкий битрейт: блоки на тенях.
- Забыть Export Audio.
check:
- Файл открывается, звук синхронен, YouTube Studio не ругается.

### resolve-vertikalnye-shorts-1080x1920
name: Вертикальные Shorts 1080×1920
keys: shorts, reels, вертикальное видео, 9:16, reframe, экспорт shorts
desc: Вертикальный ролик 9:16 до 60 секунд, готовый к Shorts.
when: Нужно нарезать горизонтальный ролик в Shorts.
steps:
1. Новый таймлайн: Project Settings > Timeline resolution 1080×1920.
2. Перенеси клип; Inspector > Zoom/Position — лицо по центру, поднято на 10–15 %.
3. Или ПКМ на клипе > Smart Reframe (Studio, платная).
4. Субтитры — крупно, в безопасной зоне: не ниже 15 % от низа.
5. Deliver: MP4, H.264, 1080×1920, 30 fps, 10–15 Мбит/с.
6. Длительность до 60 секунд.
errors:
- Горизонтальный кадр с чёрными полосами.
- Текст под кнопками интерфейса Shorts.
check:
- Ролик в телефоне: ничего не закрыто интерфейсом.

### ae-dinamicheskaya-svyaz-s-montazhkoj
name: Обмен AE и монтажки
keys: dynamic link, after effects, premiere, resolve, ProRes, обмен, round trip
desc: Анимацию из After Effects без потери качества в монтаж.
when: Клип нужно доработать эффектами в After Effects.
steps:
1. Premiere Pro: ПКМ на клипе > Replace With After Effects Composition (Dynamic Link).
2. Resolve Dynamic Link не поддерживает: выгрузи клип в ProRes 422 HQ (Deliver > QuickTime > ProRes).
3. В AE импортируй, работай, Composition > Add to Render Queue: Output Module QuickTime, ProRes 422 HQ (или 4444 с альфой).
4. Верни файл в Media Pool Resolve и положи на таймлайн.
5. Не меняй fps и размер при обмене.
errors:
- Конвертация в H.264 в середине цепочки.
- Разный fps в AE и в монтажке.
check:
- Длина и fps совпадают, качество без блоков.

### ae-keylight-hromakey
name: Хромакей в After Effects (Keylight)
keys: chroma key, keylight, зелёный фон, хромакей, spill, зелёный экран
desc: Чистая вырезка человека или предмета с зелёного фона.
when: Снял на зелёный фон.
steps:
1. Effect > Keying > Keylight (1.2) на слой.
2. Screen Colour — пипетка на зелёный фон (Alt+click усреднит область).
3. View = Screen Matte: белое — объект, чёрное — фон.
4. Screen Matte: Clip Black 5–15, Clip White 85–95; убери дырки.
5. Screen Shrink/Grow 0–−1, Screen Pre-blur 0.5–1 для шума.
6. Убери зелёную кайму: Despill Bias / Advanced Spill Suppressor.
7. Положи на новый фон, включи View = Final Result.
errors:
- Неровный свет фона: матка гуляет.
- Слишком жёсткая маска: «зубчатый» край.
check:
- Край без зелёной каймы на тёмном и светлом фоне.
