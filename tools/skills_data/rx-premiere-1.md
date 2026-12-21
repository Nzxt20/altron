# область: Premiere Pro — рецепты

### premiere-автосубтитры-speech-to-text
name: Premiere Pro: автосубтитры (Speech to Text)
keys: автосубтитры premiere, speech to text, транскрипция, captions premiere
desc: Субтитры по речи на таймлайне за пару минут.
when: Нужны субтитры к ролику без ручного набора.
steps:
1. Window → Text → вкладка Transcript → Transcribe.
2. Выбери язык речи, Transcribe (модель скачается; Uzbek может быть слабее).
3. Поправь слова в тексте.
4. Create captions, выбери стиль и длину строки (≈32 знака).
5. Captions появятся отдельной дорожкой.
6. Стиль задай в Essential Graphics.
errors:
- язык не поддерживается: транскрибируй на русском, правь вручную или SRT
- слова с ошибками: правь в Transcript, не на дорожке
check:
- субтитры совпадают с речью

### premiere-auto-reframe-вертикаль
name: Premiere Pro: Auto Reframe в вертикаль 9:16
keys: auto reframe, вертикальное видео, shorts из горизонтального, reframe sequence
desc: Копия ролика в 9:16 с автослежением за объектом.
when: Горизонтальный ролик нужен для Shorts.
steps:
1. Выдели секвенцию в Project.
2. Sequence → Auto Reframe Sequence.
3. Aspect ratio: Vertical 9:16.
4. Motion Tracking: Default, при быстром действии Faster.
5. Create — появится новая секвенция.
6. Проверь кадры: ручной Position правь в Effect Controls.
errors:
- объект выходит из кадра: правь Position ключами вручную
- титры обрезаны: пересними их под 9:16
check:
- главный объект в центре во всех кадрах

### premiere-remix-музыки-под-длину
name: Premiere Pro: Remix музыки под длину ролика
keys: remix, подогнать музыку под длину, music duration, Essential Sound
desc: Трек сам подгоняется под нужную длину без обрыва.
when: Музыка короче или длиннее видео.
steps:
1. Поставь трек на аудиодорожку.
2. Window → Essential Sound → Music.
3. Открой Duration → Remix.
4. Включи Remix, задай Target Duration.
5. Выбери Segment Variation: Longer/Shorter.
6. Послушай стык, при необходимости смени вариант.
errors:
- слышен шов: сдвинь Target на пару секунд
- мало длины: используй трек с чёткой структурой без вокала
check:
- конец трека совпадает с последним кадром

### premiere-morph-cut-склейка-пауз
name: Premiere Pro: Morph Cut на прыжке речи
keys: morph cut, прыжок в речи, jump cut сгладить, склейка говорящей головы
desc: Плавная склейка без прыжка лица.
when: Вырезал оговорку, видно скачок.
steps:
1. Сделай разрез на оговорке и удали кусок.
2. Effects → Video Transitions → Dissolve → Morph Cut.
3. Перетащи на стык.
4. Дождись анализа в Effect Controls.
5. Длительность 5–12 кадров.
6. Проверь по кадрам на лице.
errors:
- лицо дёргается: смени на Cross Dissolve или перекрой b-roll
- не анализируется: нужна статичная камера
check:
- на стыке лицо не прыгает

### premiere-essential-graphics-шаблон-титра
name: Premiere Pro: шаблон титра Essential Graphics
keys: essential graphics, шаблон титра, motion graphics template, mogrt
desc: Свой титр, который меняется одним текстом.
when: Нужен одинаковый титр для серии роликов.
steps:
1. Window → Essential Graphics → Edit → New Layer → Text.
2. Напиши текст, задай шрифт и размер.
3. Добавь Rectangle подложкой, привяжи Responsive Design — Position.
4. Layer → Export as Motion Graphics Template.
5. Назови: «Титр-нижний».
6. Дальше правь текст на таймлайне.
errors:
- шрифт пропал: поставь тот же шрифт на другом Mac
- подложка не следует: включи Pin to
check:
- меняется текст, фон подстраивается

### premiere-мультикамера
name: Premiere Pro: мультикамера по звуку
keys: multi-camera, мультикам, синхронизация по звуку, Create Multi-Camera Source Sequence
desc: Несколько камер переключаются на лету.
when: Снимал интервью на 2+ камеры.
steps:
1. Выдели клипы в Project.
2. Правая кнопка → Create Multi-Camera Source Sequence.
3. Synchronize Point: Audio.
4. Drop it в секвенцию.
5. Окно Program → Toggle Multi-Camera View.
6. Играй и кликай камеры, потом Flatten Multi-Camera.
errors:
- рассинхрон: используй хлопок или таймкод
- мало памяти: сделай прокси
check:
- переключения на нужных репликах, звук без скачков

### premiere-ducking-музыки
name: Premiere Pro: ducking музыки под голос
keys: ducking, приглушить музыку, auto ducking, Essential Sound
desc: Музыка сама тише, когда говоришь.
when: Фоновая музыка перебивает речь.
steps:
1. Выдели дорожку с голосом → Essential Sound → Dialogue.
2. Выдели музыку → Music.
3. Включи Ducking.
4. Ducking Against: Dialogue clips.
5. Sensitivity 5–6, Duck Amount −15…−20 dB.
6. Generate Keyframes.
errors:
- музыка нервно прыгает: подними Fade и Sensitivity
- не работает: назначь тип клипам
check:
- в паузах музыка возвращается плавно

### premiere-warp-стабилизатор
name: Premiere Pro: Warp Stabilizer для тряски
keys: warp stabilizer, стабилизация, тряска, стабилизировать видео
desc: Сглаженный кадр из рук.
when: Снимал на ходу без стабилизатора.
steps:
1. Effects → Distort → Warp Stabilizer на клип.
2. Дождись Analyzing и Stabilizing.
3. Stabilization: Smoothness 50%.
4. Method: Position, Scale, Rotation.
5. Framing: Stabilize, Crop, Auto-scale (обрежет края).
6. Для ровного шага Result: Smooth Motion.
errors:
- волны и «желе»: поставь Method Position
- сильный кроп: снизь Smoothness до 30%
check:
- кадр стабилен, края не плывут

### premiere-экспорт-h264-youtube
name: Premiere Pro: экспорт H.264 для YouTube
keys: экспорт, export, youtube preset, H.264, bitrate
desc: Файл для заливки на YouTube с хорошим качеством.
when: Монтаж готов, нужна выдача.
steps:
1. `⌘M` — Export Settings.
2. Format: H.264, Preset: YouTube 1080p Full HD.
3. Bitrate: VBR 2 pass, Target 12–16 Mbps.
4. Включи Use Maximum Render Quality (на Mac с VideoToolbox — Hardware).
5. Output Name и место сохранения.
6. Export (или Queue для Media Encoder).
errors:
- большой файл: снизь Target до 10 Mbps
- мыльно: включи Maximum Render Quality
check:
- файл открывается, звук AAC 320 kbps

### premiere-прокси-для-4k
name: Premiere Pro: прокси для тяжёлых клипов
keys: proxy, прокси, тормозит 4k, Ingest Settings, Attach Proxies
desc: Лёгкие копии клипов для плавного монтажа.
when: 4K и HEVC с iPhone тормозят.
steps:
1. Project → выдели клипы → Proxy → Create Proxies.
2. Format: H.264, Preset: 1280×720 Low Resolution Proxy.
3. Destination: рядом с проектом.
4. Включи кнопку Toggle Proxies в Program.
5. При экспорте включи Use Proxies выключенным.
errors:
- в экспорте мыльно: выключи Use Proxies в Export Settings
- прокси потерялись: Proxy → Attach Proxies
check:
- воспроизведение без пропуска кадров

### premiere-замена-голоса-enhance-speech
name: Premiere Pro: Enhance Speech голоса
keys: enhance speech, улучшение голоса, шумоподавление premiere, голос студийный
desc: Голос чище, как из студии.
when: Запись с шумом комнаты.
steps:
1. Выдели клип с голосом.
2. Window → Essential Sound → Dialogue.
3. Включи Enhance Speech (качество Mix Amount).
4. Mix Amount 70–90%.
5. Для эха включи Reduce Reverb, для шума — Reduce Noise.
errors:
- голос звучит робототехнически: снизь Mix Amount
- не применяется: проверь тип клипа Dialogue
check:
- шума не слышно на фоне речи

### premiere-text-based-editing
name: Premiere Pro: монтаж по тексту (Text-Based Editing)
keys: text based editing, монтаж по транскрипту, вырезать слова, transcript editing
desc: Удаляешь слова в тексте — удаляется видео.
when: Интервью нужно быстро прорядить.
steps:
1. Window → Workspaces → Text-Based Editing.
2. Transcribe в панели Text.
3. Выдели фразу в тексте.
4. Insert или Overwrite — клип попадёт на таймлайн.
5. Remove Pauses — выберет паузы.
6. Delete — вырезает в видео.
errors:
- нет Text-Based Editing: обнови Premiere
- удаляет лишнее: Edit → Undo `⌘Z`
check:
- речь связная, паузы убраны

### premiere-lumetri-цвет-базово
name: Premiere Pro: Lumetri базовая цветокоррекция
keys: lumetri color, цвет, баланс белого, цветокоррекция premiere
desc: Ровный цвет клипа без цветового шума.
when: Кадр жёлтый или тусклый.
steps:
1. Workspace → Color.
2. Lumetri Color → Basic Correction.
3. Если Log — выбери Input LUT.
4. White Balance: пипеткой на белое.
5. Exposure, Contrast, Whites, Blacks на гистограмме.
6. Saturation 100–110.
errors:
- пересвет: убавь Highlights
- кожа оранжевая: правь Tint
check:
- Waveform в пределах 0–100

### premiere-speed-ramp-time-remapping
name: Premiere Pro: speed ramp (Time Remapping)
keys: speed ramp, time remapping, замедление, плавное ускорение
desc: Плавный переход скорости для динамики.
when: Нужен эффектный момент с разгоном.
steps:
1. Right click на fx клипа → Time Remapping → Speed.
2. `⌘` + клик по линии — ставит ключ.
3. Перетяни ключ вверх/вниз по высоте скорости.
4. Раздели ключ на половинки для плавного перехода.
5. Включи Optical Flow в Effect Controls при замедлении.
errors:
- рывки: растяни разделитель между половинками
- артефакты: используй 60 fps исходник
check:
- скорость меняется без скачка

### premiere-scene-edit-detection
name: Premiere Pro: Scene Edit Detection
keys: scene edit detection, разрезать по сценам, разбить клип, склеенный ролик
desc: Длинный клип сам режется на сцены.
when: Скачан готовый ролик одним файлом.
steps:
1. Положи клип на таймлайн.
2. Правая кнопка → Scene Edit Detection.
3. Включи Apply a cut at each detected edit.
4. Analyze.
5. Проверь разрезы и удали лишние.
errors:
- пропущены склейки: разрежи вручную `⌘K`
- лишние разрезы из-за вспышек: удали
check:
- каждый разрез = смена сцены

### premiere-маска-и-tracking
name: Premiere Pro: маска с трекингом (размытие номера)
keys: mask tracking, размыть лицо, blur, трекинг маски
desc: Размытие следует за объектом.
when: Нужно скрыть номер, лицо или экран.
steps:
1. Effects → Gaussian Blur на клип.
2. В Effect Controls нажми Create ellipse mask.
3. Подгони маску под объект.
4. Mask Path → Track Selected Mask Forward.
5. Увеличь Mask Feather, Blurriness 80+.
6. Проверь по кадрам.
errors:
- маска уезжает: ставь ключи вручную
- видны края: подними Feather
check:
- объект скрыт на всём отрезке

### premiere-ключевые-кадры-zoom
name: Premiere Pro: плавный зум на ключевых кадрах
keys: зум, keyframes, scale, ease, плавный наезд
desc: Мягкий наезд на деталь телефона.
when: Нужно показать камеру или кнопку крупно.
steps:
1. Выдели клип → Effect Controls → Scale.
2. На начале нажми секундомер.
3. Передвинь на 2–3 сек, Scale 130–150.
4. Выдели ключи → правая кнопка → Ease In/Out.
5. Position подгони в центр детали.
6. Проверь плавность `Space`.
errors:
- рывок в конце: включи Bezier и Ease Out
- мыльно: используй исходник 4K
check:
- наезд без дрожи

### premiere-отмена-фона-chroma-ultra-key
name: Premiere Pro: зелёный фон Ultra Key
keys: ultra key, хромакей, зелёный фон, убрать фон
desc: Прозрачный фон за ведущим.
when: Снимал на зелёной ткани.
steps:
1. Effects → Video Effects → Keying → Ultra Key.
2. Key Color: пипеткой по зелёному.
3. Output: Alpha Channel — смотри маску.
4. Настрой Matte Generation и Matte Cleanup.
5. Spill Suppression убирает зелень на контуре.
6. Output: Composite.
errors:
- дырки в лице: снизь Tolerance
- зелёный край: добавь Spill Suppression
check:
- края чистые, без зелёной каймы

### premiere-лимитер-громкость-loudness
name: Premiere Pro: громкость −14 LUFS
keys: loudness, LUFS, громкость, loudness radar, нормализация
desc: Голос и музыка на уровне YouTube.
when: Перед экспортом.
steps:
1. Выдели всё аудио.
2. Window → Essential Sound → Loudness → Auto-Match.
3. Target: −14 LUFS, Peak −1 dBTP.
4. Либо Effects → Hard Limiter −1 dB на мастер.
5. Проверь Loudness Radar.
errors:
- музыка громче голоса: подними голос на дорожке
- клиппинг: снизь Hard Limiter
check:
- итог около −14 LUFS

### premiere-adjustment-layer
name: Premiere Pro: Adjustment Layer для общего грейда
keys: adjustment layer, корректирующий слой, общий цвет, look
desc: Один слой даёт общий вид на несколько клипов.
when: Нужен единый цвет или зернистость.
steps:
1. Project → New Item → Adjustment Layer.
2. Перетащи на дорожку над клипами.
3. Растяни на нужный участок.
4. Добавь Lumetri, Look или Grain.
5. Для изменения силы — Opacity слоя.
errors:
- не влияет на нижние: проверь порядок дорожек
- слишком сильно: снизь Opacity
check:
- общий вид одинаков для клипов

### premiere-пресет-экспорта-и-media-encoder
name: Premiere Pro: очередь в Media Encoder
keys: media encoder, очередь экспорта, queue, фоновый рендер
desc: Рендер идёт в фоне, пока монтируешь.
when: Нужно сделать несколько версий.
steps:
1. `⌘M` → настрой пресеты.
2. Нажми Queue (вместо Export).
3. Откроется Adobe Media Encoder.
4. Добавь вертикальную версию.
5. Нажми Start Queue.
6. Продолжай монтаж.
errors:
- не запускается: установи Media Encoder в Creative Cloud
- долго: включи Hardware Encoding
check:
- все файлы появились в папке выдачи

### premiere-audio-clip-mixer-и-fade
name: Premiere Pro: Crossfade и fade музыки
keys: constant power, fade, fade out музыка, затухание аудио
desc: Музыка тихо уходит в конце.
when: Резкий обрыв трека.
steps:
1. Effects → Audio Transitions → Crossfade → Constant Power.
2. Перетащи на конец музыкального клипа.
3. Растяни до 2–3 сек.
4. Для начала так же перетащи на старт.
5. Для склейки двух треков — между ними.
errors:
- слышен щелчок: растяни на 1 сек
- не затухает: проверь запас хвоста клипа
check:
- затухание плавное на конце
