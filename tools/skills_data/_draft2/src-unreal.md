# область: конспект Unreal Engine docs (открытый доступ)

### ue5-lumen-vklyuchit
name: Lumen: включить GI и отражения
keys: lumen, глобальное освещение, отражения unreal, ue5 свет, dynamic gi
desc: Включает динамическое GI и отражения Lumen.
when: Свет в UE5 не отскакивает или проект из UE4.
src: https://dev.epicgames.com/documentation/en-us/unreal-engine/lumen-global-illumination-and-reflections-in-unreal-engine (открытый доступ, © Epic Games)
steps:
1. Project Settings → Engine → Rendering → Global Illumination: Dynamic Global Illumination Method = Lumen.
2. Reflection Method = Lumen (ставится вместе с GI).
3. Включится Generate Mesh Distance Fields (для Software RT); перезапусти редактор.
4. В новых проектах Lumen уже есть; проекты из UE4 не переключаются сами.
5. Static-лампы не работают. Directional, Sky, Point, Spot, Rect — работают.
errors:
- Лампа Mobility Static: в Lumen не светит.
- Нет перезапуска.
check:
- Яркая стена даёт цветной отскок на соседей.
- Свет проникает в комнату.

### ue5-lumen-nastrojki-trassirovki
name: Lumen: Hardware RT и режимы трассировки
keys: lumen качество, hardware ray tracing, hit lighting, software ray tracing
desc: Настройки Lumen: качество и нагрузка.
when: Lumen шумит или съедает FPS.
src: https://dev.epicgames.com/documentation/en-us/unreal-engine/lumen-global-illumination-and-reflections-in-unreal-engine (открытый доступ, © Epic Games)
steps:
1. Use Hardware Ray Tracing when available: если железо умеет, иначе Software.
2. Software Ray Tracing Mode: Detail Tracing (качественнее) или Global Tracing (быстрее).
3. Ray Lighting Mode: Surface Cache (быстро) или Hit Lighting for Reflections (дороже).
4. Post Process Volume: Lumen Scene Lighting Quality, Scene Detail, Scene View Distance.
5. Мелкие яркие эмиссивные пятна шумят.
errors:
- Hit Lighting для GI: GPU сильно дороже.
- Большой Scene View Distance.
check:
- Мелочь попадает в расчёт.
- Кадр стабилен.

### ue5-nanite-vklyuchit
name: Nanite: включить на мешах
keys: nanite, виртуальная геометрия, высокополигональная модель, lod, enable nanite support
desc: Как включить Nanite для мешей.
when: Много сложных мешей, нет времени на LOD.
src: https://dev.epicgames.com/documentation/en-us/unreal-engine/nanite-virtualized-geometry-in-unreal-engine (открытый доступ, © Epic Games)
steps:
1. При импорте отметь Build Nanite.
2. Пачка ассетов: выдели в Content Browser, ПКМ → Nanite → Enable.
3. Один меш: Nanite Settings → Enable Nanite Support (у Geometry Collection — Enable Nanite).
4. Без Lightmass отключи Generate Lightmap UVs: лишнее время и данные.
5. Нужен SSD; на больших проектах помогает общий DDC.
errors:
- Generate Lightmap UVs на плотных мешах.
- Ждать пользу на небе: один простой крупный меш.
check:
- Nanite Triangles visualization показывает кластеры.
- Вблизи детали сохраняются без LOD.

### ue5-nanite-ogranicheniya
name: Nanite: ограничения материалов и деформации
keys: nanite ограничения, nanite материал, masked opaque, morph targets, world position offset
desc: Что Nanite не принимает.
when: Меш с Nanite отображается дефолтным материалом.
src: https://dev.epicgames.com/documentation/en-us/unreal-engine/nanite-virtualized-geometry-in-unreal-engine (открытый доступ, © Epic Games)
steps:
1. Материалы: только Blend Mode Opaque или Masked; иначе дефолтный материал и предупреждение в Output Log.
2. Двигать можно: перемещение, поворот, неравномерный масштаб на весь меш.
3. World Position Offset работает, но ограниченно.
4. Morph Targets не поддерживаются.
5. Несколько UV и vertex colors — можно.
6. Wireframe-чекбокс не поддерживается.
errors:
- Translucent-материал на Nanite-меше: заменится дефолтным.
- Morph Targets на Nanite-меше.
check:
- В Output Log нет предупреждений Nanite.
- Материал как задуман.

### ue5-sequencer-level-sequence
name: Sequencer: Level Sequence и Actor
keys: sequencer, level sequence, секвенсор, кинематограф, анимация камеры, cinematics
desc: Создать и открыть кино-последовательность.
when: Нужно анимировать камеру или сцену по таймлайну.
src: https://dev.epicgames.com/documentation/en-us/unreal-engine/unreal-engine-sequencer-movie-tool-overview (открытый доступ, © Epic Games)
steps:
1. Cinematics → Add Level Sequence: появятся Asset и Actor.
2. Asset хранит треки, камеры, ключи; Actor привязывает его к уровню.
3. Открыть: Cinematics → sequence, Open Level Sequence или Window → Cinematics → Sequencer.
4. Playback: Auto Play, Loop, Play Rate, Restore State, Pause at End.
5. Cinematic: Hide Player, Hide Hud.
errors:
- Открыть sequence вне уровня с ним: unbound.
- Без Restore State акторы остаются в последней позе.
check:
- Sequence играет.
- Акторы привязаны.

### ue5-mrq-antialiasing-vysokoe-kachestvo
name: Movie Render Queue: Anti-Aliasing
keys: movie render queue, mrq, рендер кадров, temporal samples, spatial samples, warm up
desc: Сэмплы MRQ для чистого кадра без TAA.
when: Финальный рендер с motion blur.
src: https://dev.epicgames.com/documentation/en-us/unreal-engine/rendering-high-quality-frames-with-movie-render-queue-in-unreal-engine (открытый доступ, © Epic Games)
steps:
1. Включи плагин Movie Render Pipeline; открой Window → Cinematics → Movie Render Queue.
2. + Render — добавь sequence.
3. Anti-aliasing: Spatial Sample Count 1, Temporal Sample Count 64.
4. Override Anti Aliasing Mode — Enabled, Method — None.
5. Render Warm Up Count и Engine Warm Up Count 120: время устояться экспозиции.
6. Тестируй на нескольких кадрах.
errors:
- Оставить TAA: ghosting на быстром движении.
- Сразу максимум без теста.
check:
- Motion blur гладкий.
- Первый кадр с верной экспозицией.

### ue5-mrq-formaty-vyvoda
name: Movie Render Queue: форматы и альфа
keys: mrq формат, exr, png sequence, прозрачный фон unreal, alpha channel, jpg превью
desc: Формат кадров и получение альфы.
when: Кадры для монтажа или композа.
src: https://dev.epicgames.com/documentation/en-us/unreal-engine/rendering-high-quality-frames-with-movie-render-queue-in-unreal-engine (открытый доступ, © Epic Games)
steps:
1. Output Format: .bmp (без сжатия), .jpg [8bit] (lossy, превью), .png [8bit], .exr [16bit] (lossless, HDR, для композа).
2. Альфа — только .png и .exr.
3. Project Settings → Engine → Rendering → Postprocessing → Enable alpha channel support in post processing (experimental) → Linear color space only.
4. Можно выбрать несколько форматов.
5. UMG-виджеты — отдельным .png или .exr.
errors:
- Ждать альфу в .jpg или .bmp.
- Не включить опцию в Project Settings.
check:
- В кадре есть канал Alpha.
- Размер файлов соответствует формату.

### ue5-material-instance
name: Material Instance и параметры
keys: material instance, инстанс материала, scalar parameter, vector parameter
desc: Базовый материал с параметрами и дешёвые варианты.
when: Нужно много вариантов одного материала.
src: https://dev.epicgames.com/documentation/en-us/unreal-engine/creating-and-using-material-instances-in-unreal-engine (открытый доступ, © Epic Games)
steps:
1. В родителе: S + ЛКМ — Scalar Parameter, V + ЛКМ — Vector; или ПКМ → Convert to Parameter.
2. Уникальные имена (BaseColor, Roughness); у Roughness Slider Min 0, Max 1.
3. Apply и Save.
4. ПКМ по материалу → Create Material Instance; двойной клик откроет редактор.
5. Отметь параметр галкой, меняй значение; стрелка вернёт дефолт.
6. Группы: поле Group в Details родителя.
errors:
- Параметра нет в родителе: в инстансе его не будет.
- Одинаковые имена.
check:
- Инстанс меняет цвет и шероховатость.
- Параметры сгруппированы.

### ue5-directional-light-solnce
name: Directional Light: солнце
keys: directional light, солнце, source angle, lux, мягкие тени солнца, mobility
desc: Настройка солнца через Directional Light.
when: Нужен свет и тени солнца.
src: https://dev.epicgames.com/documentation/en-us/unreal-engine/directional-lights-in-unreal-engine (открытый доступ, © Epic Games)
steps:
1. Directional Light — бесконечно далёкий источник, тени параллельны.
2. Mobility: Static (запечённый), Stationary (часть теней запечена), Movable (динамический, медленнее).
3. Intensity в люксах; Light Color; Use Temperature и Temperature (белый — 6500K).
4. Source Angle по умолчанию 0.5357 (угол солнца); больше = мягче тени.
5. Cast Shadows, Indirect Lighting Intensity; Affects World выключает свет совсем.
errors:
- Specular Scale и Diffuse Scale не равны 1: нефизично.
- Static-солнце вместе с Lumen.
check:
- Тени параллельны, мягкость по углу.
- Яркость в люксах разумна.

### ue5-sky-atmosphere-solnce
name: Sky Atmosphere: небо и закат
keys: sky atmosphere, небо, закат, рассвет, атмосфера, rayleigh, mie, atmosphere sun light
desc: Физичное небо, связанное с солнцем.
when: Нужно небо и время суток.
src: https://dev.epicgames.com/documentation/en-us/unreal-engine/sky-atmosphere-component-in-unreal-engine (открытый доступ, © Epic Games)
steps:
1. Place Actors → Sky Atmosphere.
2. Directional Light → Atmosphere Sun Light; Atmosphere Sun Light Index: 0 — Солнце, 1 — Луна.
3. Добавь Sky Light, чтобы небо освещало сцену.
4. Ctrl + L с мышью двигает индекс 0, Ctrl + Shift + L — индекс 1.
5. Rayleigh — мелкие частицы (синее небо), Mie — крупные (ореол); Scale и Mie Anisotropy.
6. По умолчанию Multiscattering = 1, Ground Albedo = 0.4 (linear).
errors:
- Нет Atmosphere Sun Light: небо не следует за лампой.
- Нет Sky Light: слабый свет неба.
check:
- Закат меняет цвет при движении солнца.
- Тени и небо согласованы.

### ue5-avtoeksponirovanie
name: Auto Exposure и EV100
keys: экспозиция unreal, auto exposure, histogram, manual exposure, ev100, exposure compensation
desc: Режимы экспозиции и как считается яркость.
when: Яркость мигает или нужна фиксированная экспозиция.
src: https://dev.epicgames.com/documentation/en-us/unreal-engine/auto-exposure-in-unreal-engine (открытый доступ, © Epic Games)
steps:
1. Режимы: Histogram (по умолчанию, 64 бина), Basic, Manual.
2. Histogram и Basic приводят среднюю яркость к середине серого; Manual — фиксированная.
3. Exposure = 1 / 2^(EV100 + Exposure Compensation). С Apply Physical Camera Exposure: EV100 = log2(Aperture² / Shutter Speed × 100 / ISO).
4. Exposure Compensation даёт множитель 2^ExpComp; есть Curve и Metering Mask.
errors:
- Auto Exposure в кино-шоте: яркость плавает.
- Путать Compensation (Settings) и (Curve).
check:
- HDR (Eye Adaptation) показывает стабильный EV100.
- Первый кадр той же яркости.

### ue5-fbx-import-parametry
name: Импорт FBX: параметры
keys: import fbx, импорт модели unreal, fbx import options, collision, lod, normals, lightmap uv
desc: Какие галки FBX Import Options влияют на меш.
when: Импортируешь модель из Blender или Maya.
src: https://dev.epicgames.com/documentation/en-us/unreal-engine/fbx-import-options-reference-in-unreal-engine (открытый доступ, © Epic Games)
steps:
1. Импорт через Content Browser: окно подстраивается под тип файла.
2. Auto Generate Collision не нужен, если коллизия есть в FBX.
3. Generate Lightmap UVs — для Static-света.
4. Normal Import Method: Compute Normals, Import Normals, Import Normals and Tangents; MikkTSpace или Built-in.
5. Import Mesh LODs берёт LOD из файла; Remove Degenerates держи включённым.
errors:
- Не проверить Normal Import Method.
- Generate Lightmap UVs «просто так».
check:
- В Static Mesh Editor видны коллизия и LOD.
- Затенение как в исходнике.

### ue5-landscape-bystryj-start
name: Landscape: создать и скульптить
keys: landscape, ландшафт, рельеф, sculpt, paint, manage, world partition
desc: Основы создания ландшафта в UE5.
when: Строишь открытую местность.
src: https://dev.epicgames.com/documentation/en-us/unreal-engine/landscape-quick-start-guide-in-unreal-engine (открытый доступ, © Epic Games)
steps:
1. File → New Level → Basic, удали пол.
2. Modes → Landscape → Manage → Create (настройки по умолчанию).
3. Подними PlayerStart по Z.
4. Режимы: Manage (создание, импорт/экспорт), Sculpt (форма), Paint (слои материала).
5. ЛКМ — поднять высоту или вес слоя; Shift + ЛКМ — опустить; Ctrl + Z / Ctrl + Y.
6. Ctrl + 1 — закладка камеры, клавиша 1 возвращает.
errors:
- PlayerStart внизу: игрок под ландшафтом.
- Paint без слоёв в материале.
check:
- Персонаж ходит по ландшафту.
- Закладка возвращает общий вид.

### ue5-niagara-osnovy
name: Niagara: система, эмиттер, модули
keys: niagara, частицы, vfx, эффекты, emitter, particle spawn, particle update
desc: Из чего состоит эффект Niagara.
when: Нужно собрать эффект частиц.
src: https://dev.epicgames.com/documentation/en-us/unreal-engine/overview-of-niagara-effects-for-unreal-engine (открытый доступ, © Epic Games)
steps:
1. ПКМ в Content Browser → FX → Niagara System; шаблоны помогут начать.
2. Ядро: Systems, Emitters, Modules, Parameters.
3. Система — контейнер, эмиттеры рождают частицы.
4. Группы эмиттера: Emitter Spawn, Emitter Update, Particle Spawn, Particle Update, Event Handler, Render.
5. Модули идут сверху вниз; внутри — граф или HLSL (CustomHLSL).
6. Renderer: Sprite (2D) или Mesh.
errors:
- Меняющееся со временем — в Particle Spawn вместо Particle Update.
- Нет Renderer: частиц не видно.
check:
- Частицы видны в окне системы.
- Модули в нужных группах.

### ue5-scalability-nastrojki
name: Scalability: производительность
keys: scalability, оптимизация unreal, fps, r.screenpercentage, sg.shadowquality, view distance
desc: Переменные качества для баланса FPS и картинки.
when: Проект тормозит.
src: https://dev.epicgames.com/documentation/en-us/unreal-engine/scalability-reference-for-unreal-engine (открытый доступ, © Epic Games)
steps:
1. Меню Viewport Performance and Scalability — быстрые пресеты BaseScalability.ini.
2. Resolution Scale: r.ScreenPercentage 10–100 (-1 = 100%); UI не масштабируется.
3. View Distance: множитель r.ViewDistanceScale (1.0 по умолчанию).
4. Anti-aliasing: r.PostProcessAAQuality 0–6; 0 выкл., выше 6 без эффекта.
5. Группы sg.ShadowQuality, sg.PostProcessQuality, sg.TextureQuality: 0 (Low) – 3 (Epic).
errors:
- Низкий r.ScreenPercentage без AA: мыло.
- Менять группы без замера FPS до и после.
check:
- FPS вырос при том же кадре.
- Тени и текстуры приемлемы.
