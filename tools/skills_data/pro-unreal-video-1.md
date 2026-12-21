# область: Unreal Engine для роликов

### ue-сцена-исторического-ролика-пайплайн
name: Unreal: сцена исторического ролика
keys: историческая сцена, ролик в unreal, пайплайн, поле боя, ассеты, fab, quixel, сцена для ролика
desc: Порядок сборки одной сцены от референса до шота без переделок.
when: Начинаешь новый исторический ролик в Unreal Engine 5.
steps:
1. Референсы: 5–8 картин эпохи, подпиши палитру и время суток.
2. Новый проект Film/Video & Live Events; на Mac без трассировки лучей.
3. Блокинг: серые кубы и манекены, камера 1.6 м; ритм шотов в Sequencer.
4. Только потом ассеты: Fab > Add to Project; сначала главный план, фон последним.
5. Свет: один Directional Light, Sky Atmosphere, Exponential Height Fog.
6. Финал: Post Process, затем рендер через Movie Render Queue.
errors:
- Начать с ассетов и тратить вечер на траву вне кадра.
- Забыть про масштаб: 1 единица = 1 см.
check:
- Шот собран только из того, что в кадре.
- Проба 5 секунд в 1080p без артефактов.

### ue-fab-quixel-ассеты-лицензия
name: Unreal: Fab, Quixel и лицензии ассетов
keys: fab, quixel, megascans, бесплатные ассеты, лицензия, ассеты для ролика, монетизация
desc: Где брать ассеты и что проверить в лицензии, чтобы не получить страйк.
when: Берёшь модели и сканы для ролика, который пойдёт на YouTube.
steps:
1. fab.com или Window > Fab в редакторе; фильтр Free.
2. Читай лицензию на карточке: для монетизируемого ролика нужно разрешение коммерческого использования.
3. Megascans живут на Fab; бесплатность в 2026 не уверен, смотри цену на карточке.
4. Нажми Add to Project, выбери проект; файлы лягут в Content.
5. Веди таблицу: название, автор, лицензия, ссылка.
errors:
- Брать ассет с лицензией Personal или Non-commercial в монетизируемый ролик.
- Использовать скан вне Unreal, когда лицензия только на Unreal.
check:
- На каждый ассет есть строка с лицензией.
- Условия перепроверены на дату рендера.

### ue-ландшафт-и-растительность-поле-боя
name: Unreal: ландшафт и foliage для поля боя
keys: ландшафт, foliage, трава, поле боя, деревья, landscape, painting, scatter
desc: Выразительное поле с травой, камнями и деревьями без тормозов.
when: Нужен открытый ландшафт для сражения.
steps:
1. Modes > Landscape > Manage > Create: 1009×1009; в Sculpt лепи формы холмов.
2. Material: слои Grass, Dirt, Rock с Landscape Layer Blend; краску ведёшь в Paint.
3. Modes > Foliage: перетащи меш травы, Density 100–300, Scale 0.8–1.3, Align to Normal.
4. Деревья и камни ставь по слою, чтобы не росли на дороге.
5. Включи Nanite для камней; для травы — Cull Distance Start/End 3000/6000.
6. 3–4 вариации меша, повороты случайные.
errors:
- Однородная трава одного размера — выглядит ковром.
- Foliage на всю карту: тормоза.
check:
- Нет повторяющихся узоров в кадре.
- FPS в зоне шота стабилен.

### ue-metahuman-персонаж-требования
name: Unreal: MetaHuman для персонажа
keys: metahuman, человек, персонаж, лицо, герой ролика, бригада, mesh to metahuman, одежда
desc: Реалистичный человек в кадре: что нужно и подводные камни.
when: Нужен узнаваемый герой или крупный план лица.
steps:
1. Нужны Epic-аккаунт и плагин MetaHuman в UE 5.x.
2. Создай героя в MetaHuman Creator (облако или встроенный редактор в новых версиях) и добавь в проект.
3. Комфортно: GPU от 8 ГБ VRAM, 32 ГБ RAM; на Mac медленнее, точных цифр не знаю.
4. Одежду эпохи ставь отдельными мешами.
5. В Sequencer добавь Control Rig на лицо или аудио-анимацию голоса (Audio to Facial Animation).
6. Для крупного плана включи LOD0 вручную: r.ForceLOD 0.
errors:
- Оставить авто-LOD: лицо мылится на крупном плане.
- Десять героев сразу: проект раздувается.
check:
- В крупном плане видны поры.
- Лицо не дёргается.

### ue-толпы-mass-инстансы
name: Unreal: толпы и армии
keys: толпа, армия, массовка, mass entity, instanced static mesh, ism, солдаты, много персонажей
desc: Как показать сотни воинов, не убив компьютер.
when: Нужен строй или армия на дальнем плане.
steps:
1. Дальний план: Instanced Static Mesh или HISM — один меш, 500+ копий, ручная расстановка.
2. Средний план: Skeletal Mesh с Animation Sharing Plugin или Vertex Animation (VAT) — цикл ходьбы.
3. Стройная армия: Mass Entity (плагин Mass Gameplay) с Traits; включай Mass Crowd для сотен агентов.
4. Для ролика часто проще: 20–30 героев и копии, повёрнутые в разные стороны, плюс туман.
5. LOD и Nanite для мешей.
6. Цвет разный: Custom Primitive Data.
errors:
- Полный Skeletal Mesh на каждого — FPS падает до 5.
- Все воины одной высоты и позы: сразу видно копирование.
check:
- В кадре видно 200+ фигур без сильных просадок.
- Нет одинаковых соседей.

### ue-cine-camera-фокус-диафрагма-сенсор
name: Unreal: Cine Camera, сенсор и диафрагма
keys: cine camera, фокус, диафрагма, сенсор 35 мм, глубина резкости, focus distance, f/2.8, объектив
desc: Настройка камеры как на киноплёнке.
when: Нужен кинематографичный кадр с боке.
steps:
1. Add Cine Camera Actor; Filmback Preset: Super 35mm (24.89×18.67 мм) или 16:9 Digital Film.
2. Focal Length 35 мм общий, 50 мм средний, 85 мм портрет.
3. Aperture f/2.8 для лица, f/5.6–f/8 для пейзажа; Focus Method — Tracking на актёре.
4. Show Focus Plane в Camera Settings проверь, куда попал фокус.
5. Exposure: если автоэкспозиция, Exposure Compensation 0–1.
6. Aspect Ratio 2.39:1 для широкого кино, Constrain Aspect Ratio включить.
errors:
- Фокус на горизонт, а лицо размыто.
- Очень малая диафрагма f/1.4 на дальнем плане — вся сцена мыло.
check:
- Debug Focus Plane лежит на глазах героя.
- Боке плавное, без полос.

### ue-camera-rig-rail-crane
name: Unreal: Camera Rig Rail и Crane
keys: camera rig rail, crane, рельсы, кран, тележка, камера по пути, dolly, spline
desc: Плавный проезд камеры по рельсам и крану.
when: Нужен плавный наезд или облёт без дрожи.
steps:
1. Add Actor > Cine Camera Rig Rail; тяни точки кривой в виде, Spline > Tangent — Auto.
2. Прицепи Cine Camera Actor как дочерний к рельсу, Current Position on Rail 0–1.
3. В Sequencer добавь Rail и анимируй Current Position: ключ 0 в начале, 1 в конце.
4. Easing: клик по ключу > Cubic Auto, чтобы старт и стоп мягкие.
5. Crane Rig: Arm Length 300–500, Rotation Yaw/Pitch, Camera Mount.
6. Для лёгкой ручной дрожи — Camera Shake Pattern Perlin, Amplitude 0.2–0.5.
errors:
- Линейные ключи (Linear): камера дёргается на старте.
- Сильная тряска, которая тошнит.
check:
- Скорость плавная при просмотре в Sequencer.
- Камера не проходит сквозь объекты.

### ue-sequencer-шоты-take-recorder
name: Unreal: Sequencer, шоты и Take Recorder
keys: sequencer, шоты, subsequence, take recorder, shot track, мастер последовательность, запись анимации
desc: Структура кино-проекта: мастер, шоты, подсцены.
when: Ролик больше одной сцены.
steps:
1. Cinematics > Add Master Sequence; Shot Track в нём, каждый шот — отдельный Level Sequence.
2. Новый шот: кнопка + рядом с Shots, имя вида sh010_wide, sh020_closeup.
3. Общие вещи (свет, туман) — Subsequence с Subscenes track.
4. Take Recorder: Window > Cinematics > Take Recorder; Add Source > Actor, нажми Record, играй героем и записанное станет шотом.
5. Скорость кино: Frame Rate 24, Playback Range проверь у каждого шота.
6. Менять шоты можно в Tracks, не ломая мастер.
errors:
- Один гигантский Level Sequence: тяжело править.
- Не совпадает частота кадров между шотами.
check:
- Мастер проигрывает все шоты подряд.
- Каждый шот рендерится отдельно.

### ue-movie-render-graph-настройки
name: Unreal: Movie Render Queue/Graph — сэмплы и warm-up
keys: movie render queue, movie render graph, антиалиасинг, сэмплы, warm up, console variables, exr, рендер
desc: Параметры финального рендера: резкость без мерцания.
when: Рендеришь шот финального качества.
steps:
1. Render Settings: Output Resolution 3840×2160, Frame Rate 24.
2. Anti-Aliasing: Spatial 1–2, Temporal 8–16, Override Method None.
3. Engine Warm Up Frame Count 32, Render Warm Up Count 32 — убирает мерцание Lumen и теней.
4. Console Variables: r.MotionBlurQuality 4, r.Lumen.Reflections.Allow 1, r.ScreenPercentage 100.
5. Exports: Image Sequence EXR 16-bit, Compression PIZ.
6. Начни с малого, оцени время кадра.
errors:
- Включить и MRQ-антиалиасинг и TAA одновременно: мыло.
- Не задать warm-up: первые кадры чёрные или тёмные.
check:
- Время кадра записано.
- Нет мерцания теней в 24 кадрах подряд.

### ue-lumen-кино-качество-финал
name: Unreal: Lumen для финальных кадров
keys: lumen, качество, финальные кадры, global illumination, reflections, final gather, lumen scene, r.lumen
desc: Какой Lumen ставить на кинематографичный рендер.
when: Готовишь финальный рендер и видишь шум или пятна.
steps:
1. Post Process Volume > Global Illumination > Method Lumen, Reflections Lumen.
2. Quality: Final Gather Quality 2–4, Scene Detail 2–4 (для шотов).
3. Lumen Scene Lighting Quality 2.
4. Hardware Ray Tracing включай только на RTX и Windows (на Mac не работает так); Software Ray Tracing с Mesh SDF.
5. Console: r.Lumen.ScreenProbeGather.TemporalFilter 1, r.Lumen.TraceMeshSDFs 1.
6. Warm-up в MRQ ≥ 32, чтобы Lumen сошёлся.
errors:
- Эмиссивные источники без Lumen: свет не освещает.
- Мелкие объекты без SDF: тёмные пятна.
check:
- Тени мягкие, нет блуждающих пятен.
- Отражения совпадают с окружением.

### ue-path-tracer-эталонный-рендер
name: Unreal: Path Tracer для эталонных кадров
keys: path tracer, трассировка путей, эталон, фотореализм, samples, денойзер, rtx, ray tracing
desc: Максимально честный свет для 3–5 ключевых кадров.
when: Нужен постер или превью высокого качества.
steps:
1. Project Settings > Rendering: Support Hardware Ray Tracing включить; нужен GPU с RT (в основном Windows).
2. Viewport > Lit > Path Tracing.
3. Post Process Volume > Path Tracer: Samples Per Pixel 256–1024, Max Bounces 8–16.
4. Включи Denoiser, если шум остался.
5. MRQ: Path Tracer render pass, Spatial Samples 1, Temporal 1, шум убирай через Samples Per Pixel.
6. Для всего ролика не используй: время кадра минуты.
errors:
- Включить на Mac: этот режим пока ограничен, перепроверь на своей версии.
- Тысячи сэмплов на каждый кадр ролика.
check:
- Сравни с Lumen: тени и отражения чище.
- Время кадра записано.

### ue-туман-и-объёмные-облака
name: Unreal: туман и объёмные облака
keys: туман, объёмные облака, volumetric cloud, exponential height fog, дымка, утро, рассвет
desc: Лёгкая дымка и небо для настроения эпохи.
when: Нужен рассвет с туманом на поле боя.
steps:
1. Add Exponential Height Fog: Fog Density 0.02–0.05, Fog Height Falloff 0.2–0.5, Volumetric Fog включить.
2. Fog Inscattering Color подбери под рассвет: тёплый оранжевый.
3. Volumetric Fog: View Distance 6000–10000, Albedo светлый.
4. Add Volumetric Cloud, подключи Sky Atmosphere и Directional Light (Atmosphere Sun Light включи).
5. Cloud material: Base Color 1, Extinction Scale 1–3, Layer Bottom Altitude 5–6 км.
6. Лучи света: Volumetric Scattering Intensity 1–3.
errors:
- Густой туман 0.2 и выше: пропадает вся сцена.
- Нет Volumetric Fog в свете: лучей не видно.
check:
- Дальний план светлеет.
- Лучи видны на контровом свете.

### ue-niagara-огонь-и-дым
name: Unreal: огонь и дым в Niagara
keys: niagara, огонь, дым, пожар, взрыв, спрайты, flipbook, fluid, particle
desc: Реалистичный костёр и столб дыма.
when: Нужны горящие здания или костры.
steps:
1. Content Browser > Niagara System > Fountain template; Emitter меняй на Sprite Renderer.
2. Огонь: спрайты с Flipbook 8×8, Lifetime 1–2 с, Spawn Rate 30–60, Color Over Life от жёлтого к чёрному.
3. Дым: Lifetime 6–10 с, Size 100–400, медленно растёт, Alpha гаснет.
4. Для света: Light Renderer, Radius 500–1000, Intensity ~ 20 cd, Color оранжевый, мерцание Noise.
5. Для объёма: Niagara Fluids (плагин) на ближнем плане, спрайты на дальнем.
6. Collision в Niagara: Collision Query включи только если нужно.
errors:
- Один слой спрайтов: огонь как наклейка.
- Дым белого цвета вместо серо-коричневого.
check:
- Свет от огня падает на окружение.
- Дым не повторяется по ритму.

### ue-chaos-разрушения
name: Unreal: разрушения Chaos
keys: chaos, разрушение, geometry collection, fracture, взрыв, обломки, destruction, физика
desc: Как сломать стену или башню в кадре.
when: Нужен обвал или попадание снаряда.
steps:
1. Выбери меш > Fracture Mode (Modes > Fracture) > Create Geometry Collection.
2. Fracture: Voronoi, Site Count 30–100 для стены; Cluster Fracture Level 2.
3. Задай Damage Thresholds: большой — крупные куски, малый — мелкие; Remove on Break 3–5 сек.
4. Field System: Add Master Field, Radial Falloff — сила удара.
5. В Sequencer запусти симуляцию заранее: Chaos Cache — Record and Playback, чтобы рендер совпадал.
6. Пыль и дым добавь Niagara.
errors:
- Симуляция без кэша: каждый запуск разный.
- Слишком мелкая сетка: ПК виснет.
check:
- Обломки падают с реальной скоростью.
- Рендер повторяет симуляцию.

### ue-post-process-плёнка-зерно-виньетка-lut
name: Unreal: плёночный вид через Post Process
keys: плёнка, зерно, виньетка, lut, post process volume, film grain, цветокоррекция, хроматическая аберрация
desc: Настройка Post Process Volume для кинематографичной картинки.
when: Картинка выглядит как игра, а не как кино.
steps:
1. Add Post Process Volume, Infinite Extent (Unbound) включить.
2. Film Grain: Intensity 0.2–0.5 (зерно мельче, не перебор), Highlights Max 1.
3. Vignette Intensity 0.3–0.5.
4. Chromatic Aberration Intensity 0.1–0.3 лишь на краях.
5. Color Grading: LUT Texture 256×16, Color Grading LUT Intensity 1; Temperature 5500–6500.
6. Bloom Intensity 0.3–0.5; Tonemapper Film включён (по умолчанию).
errors:
- Зерно 1.0 и выше: шум вместо плёнки.
- Хроматическая аберрация в центре кадра.
check:
- Кадр выглядит как сканированная плёнка, лица чистые.
- LUT применён без пересветов.

### ue-атмосфера-эпохи-цвет-и-свет
name: Unreal: атмосфера эпохи — цвет и свет
keys: атмосфера эпохи, цветовая палитра, свет свечи, золотой час, историческая атмосфера, мрачный, средневековье
desc: Свет и палитра для конкретной эпохи.
when: Сцена выглядит современно.
steps:
1. Выбери палитру из референса: 3 основных цвета + акцент; Средневековье — землистые, тёплые.
2. Directional Light: Intensity 6–10 lux (кино — меньше), Temperature 4500–5500 K, угол солнца 10–20° на рассвете.
3. Sky Light Intensity 0.5–1, Source Type SLS Captured Scene.
4. Внутри: свечи — Point Light, Temperature 1800–2200 K, Intensity 5–20 cd, затухание Inverse Squared.
5. Убери современные детали: провода, пластик, ровные линии.
6. Пыль в воздухе: Niagara частицы, Alpha 0.1.
errors:
- Белый чистый свет в средневековье.
- Все поверхности идеально чистые.
check:
- Скриншот рядом с референсом совпадает по цвету.
- Нет вещей из другого века.

### ue-импорт-из-blender-fbx-glb
name: Unreal: импорт из Blender без ломки
keys: импорт из blender, fbx, glb, datasmith, масштаб, оси, материалы, экспорт blender
desc: Модель из Blender в Unreal с верным масштабом и материалами.
when: Модель в Unreal громадная, повёрнутая или без текстур.
steps:
1. Blender: Apply All Transforms (Cmd+A), единицы Metric, Unit Scale 1.
2. Export FBX: Forward -Y, Up Z, Apply Scalings: FBX Units Scale, Smoothing: Face.
3. Для текстур используй Path Mode: Copy и галочка Embed Textures.
4. В Unreal: Import — Combine Meshes выкл. при нужде, Import Materials и Textures включить.
5. Для нормали: Normal Import Method — Import Normals, Generate Lightmap UVs выкл. при Nanite.
6. Альтернатива: glTF через Interchange или Datasmith.
errors:
- Применить Scale 0.01 и потерять его при экспорте.
- Материалы Cycles не переносятся: переделай в Unreal.
check:
- Размер совпадает с эталоном 1 м = 100 см.
- Текстуры на месте.

### ue-производительность-на-mac
name: Unreal: производительность на Mac
keys: mac, apple silicon, производительность unreal, тормозит, metal, nanite, lumen mac, fps
desc: Как держать Unreal живым на Apple Silicon.
when: Редактор тормозит на MacBook или Mac Studio.
steps:
1. Project Settings > Platforms > Mac: Metal, Shader Model 6; ray tracing не включай.
2. Edit > Editor Preferences > Performance: Use Less CPU when in Background выкл. при рендере.
3. Scalability: Epic для рендера, High — для работы; ограничь Screen Percentage 70–100.
4. Nanite и Lumen используй, но проверь в Stat GPU; Virtual Shadow Maps — тяжёлые.
5. Шейдеры: первая компиляция долгая, не закрывай редактор.
6. Закрой Safari и Chrome: остаётся больше unified memory.
errors:
- Включить Hardware Ray Tracing на Mac.
- Открыть сразу весь Fab-проект.
check:
- Stat Unit показывает Game и Draw ниже 33 мс.
- Нет swap на диск в Activity Monitor.

### ue-рендер-4k-за-ночь
name: Unreal: рендер 4K за ночь
keys: рендер за ночь, 4k, очередь рендера, командная строка, сколько займёт, не засыпать, batch
desc: Запуск длинного рендера, который не упадёт утром.
when: Нужно отрендерить 1–5 минут ролика ночью.
steps:
1. Замерь время одного кадра 4K: 5 кадров, средний результат. Умножь на число кадров.
2. Если >5 минут/кадр — снижай Temporal Sample Count или рендери шоты отдельно.
3. MRQ: Output EXR 16-bit, Overwrite Existing выкл., при падении запусти снова с места остановки.
4. Командная строка: UnrealEditor-Cmd проект.uproject карта -game -MoviePipelineConfig=... без окна.
5. Mac: caffeinate -dimsu ночью и подключи зарядку.
6. Лог в файл и проверка утром: нет ли чёрных кадров.
errors:
- Поставить всё в одну очередь без сохранения: падение — всё заново.
- Mac засыпает.
check:
- Количество EXR равно длине × fps.
- Нет чёрных и дублированных кадров.

### ue-перенос-в-davinci-resolve
name: Unreal: из рендера в DaVinci Resolve
keys: davinci resolve, exr, цветокоррекция, импорт рендера, aces, rec709, последовательность exr, звук
desc: Сборка EXR-кадров в Resolve с правильным цветом.
when: Отрендерил последовательность и нужно собрать ролик.
steps:
1. Resolve: Media > правой на папку > Import as Image Sequence; Frame Rate 24.
2. Project Settings > Color Management: DaVinci YRGB Color Managed, Input Color Space Linear или sRGB по рендеру Unreal.
3. Output Color Space Rec.709 Gamma 2.4 для YouTube.
4. Звук отдельно: Fairlight, музыка и фоновые шумы.
5. Накладки: Resolve Fusion для титров и карты.
6. Delivery: H.264 или H.265, 4K, Quality Restrict 40–60 Мбит/с.
errors:
- Linear EXR без преобразования: картинка тёмная.
- Frame rate проекта 30, а рендер 24.
check:
- Цвет в Resolve совпадает с предпросмотром Unreal.
- Нет скачков в шотах.

### ue-масштаб-кадра-и-композиция-для-кино
name: Unreal: композиция кадра для кино
keys: композиция, правило третей, глубина кадра, передний план, кино кадр, широкий план, ракурс
desc: Приёмы, которые делают сцену Unreal кинематографичной.
when: Кадр плоский и скучный.
steps:
1. Три слоя глубины: передний план (камень, ветка), средний (герой), фон (горы в тумане).
2. Правило третей включи в Camera Overlay (Show > Composition).
3. Низкая камера 0.5–1 м делает героя значимым; высокая — делает его мелким.
4. Линии ведут взгляд: дорога, строй, река.
5. Не центрируй героя без причины; оставь воздух по взгляду.
6. Тайминг шота 3–6 секунд; на панораме — 8–10.
errors:
- Камера на уровне глаз без переднего плана.
- Одинаковый ракурс на каждом шоте.
check:
- В кадре видны три слоя глубины.
- Герой читается без подписи.

### ue-освещение-интерьера-и-ночи
name: Unreal: ночь и свет костра в кадре
keys: ночь, костёр, лунный свет, ночная сцена, контровой свет, rim light, ночной кадр
desc: Тёмная сцена, где всё видно, но темнота настоящая.
when: Ночной шот выглядит чёрным или плоским.
steps:
1. Directional Light как луна: Intensity 0.1–0.3 lux, Temperature 7000–8000 K.
2. Sky Light Intensity 0.2–0.5; без звёзд будет серо — добавь Sky Atmosphere ночью.
3. Костёр: Point Light 2000 K, Intensity 20–100 cd, Source Radius 20–40.
4. Контровой свет: Rect Light за героем, Temperature 6500 K, Intensity 5–10.
5. Auto Exposure выключи, Exposure Compensation подбери вручную (−1…+2).
6. Добавь лёгкий туман 0.01.
errors:
- Подсветить «с камеры»: сцена становится плоской.
- Auto Exposure поднимает ночь до дня.
check:
- Лицо читается, тени глубокие, не серые.
- Огонь отбрасывает мерцающие тени.
