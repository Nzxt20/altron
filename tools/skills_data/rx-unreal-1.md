# область: Unreal Engine — рецепты

### импорт-модели-телефона-из-blender
name: Unreal: импортировать модель телефона из Blender
keys: импорт телефона, fbx из blender, glb в unreal, модель смартфона, масштаб fbx, import phone
desc: Телефон в Unreal с верным размером и материалами.
when: Сделал телефон в Blender и хочешь снять его в Unreal.
steps:
1. В Blender: Apply All Transforms (`Cmd+A`), Unit Scale 1, размер в метрах (телефон ~0.15 м).
2. File > Export > FBX, Path Mode Copy, Apply Scalings: FBX Units Scale, Smooth Groups/Normals.
3. В Content Browser: Import (или перетащи FBX), включи Import Materials и Import Textures.
4. Combine Meshes выключи, если нужны отдельные части (экран, рамка).
5. Проверь размер рядом с манекеном (1 ед. = 1 см).
6. Материалы замени на свои Material Instance (стекло, металл).
errors:
- телефон гигантский или крошечный: в Blender не применён Scale, или Unit Scale ≠ 1
- чёрные грани: нормали, в Blender `Shift+N`
check:
- Phone рядом с Mannequin выглядит ~15 см

### hdri-освещение-в-unreal
name: Unreal: свет от HDRI для продукта
keys: hdri unreal, hdri backdrop, hdri освещение, студийный свет, sky light hdri, отражения
desc: Телефон освещён и отражает студийное HDRI.
when: Нужен мягкий реалистичный свет и отражения на корпусе.
steps:
1. Включи плагин HDRI Backdrop (Edit > Plugins), перезапусти редактор.
2. Скачай бесплатный `.hdr` (Poly Haven, CC0), перетащи в Content Browser.
3. Add Actor > HDRI Backdrop, в Details > Cubemap выбери HDRI.
4. Поставь Intensity ~1–2 и поверни Z-вращением, пока блик не ляжет на рамку.
5. Дополнительно: Sky Light > Source Type SLS Specified Cubemap с тем же HDRI.
6. Убери Directional Light, если не нужен резкий солнечный свет.
errors:
- фон HDRI видно в кадре и он мешает: поставь камеру ближе или закрой фон Cyclorama/чёрным планом
- свет плоский: добавь Rect Light как контровой
check:
- на рамке телефона есть мягкий длинный блик

### camera-rig-rail-для-телефона
name: Unreal: камера на рельсах вокруг телефона
keys: camera rig rail, рельсы камеры, слайдер, облёт телефона, dolly shot, camera rail
desc: Плавный проезд камеры вдоль или вокруг продукта.
when: Нужен кинематографичный слайдер по телефону.
steps:
1. Add Actor > Cinematic > Camera Rig Rail.
2. Двигай Spline-точки рельса, задай изгиб.
3. Добавь Cine Camera Actor, перетащи его в иерархии на рельс как дочерний.
4. В Details рельса: Current Position on Rail 0 → 1.
5. В Sequencer добавь рельс (+ Track > Actor To Sequencer), ключ на Current Position: 0 на кадре 0, 1 в конце.
6. Правой кнопкой по ключам: Interpolation Cubic (Auto) для плавного старта и конца.
errors:
- камера дёргается в конце: линейная интерполяция, замени на Cubic
- смотрит мимо: включи Look at Tracking у камеры на телефон
check:
- на превью проезд плавный, телефон в центре кадра

### глубина-резкости-cinecamera
name: Unreal: глубина резкости у CineCamera
keys: dof unreal, глубина резкости, боке, фокус камеры, cine camera focus, размытие фона
desc: Телефон в фокусе, фон красиво размыт.
when: Нужен киношный вид с размытым фоном.
steps:
1. Выбери Cine Camera Actor, в Current Aperture поставь 1.4–2.8.
2. Focal Length 50–85 мм для продукта, сенсор Super 35.
3. В Focus Settings: Focus Method — Tracking, Actor to Track — телефон.
4. Включи Draw Debug Focus Plane и проверь, что плоскость на нужной грани.
5. Для финала в Post Process Volume: Depth of Field оставь, Method — Cinematic.
6. Мелкую деталь фокусируй вручную через Manual Focus Distance + ключ в Sequencer.
errors:
- всё резко: диафрагма слишком большая (f/8+), уменьши
- фокус уплыл: Tracking выключен или цель не та
check:
- в Cinematic Viewport камера чётко держит лого, фон мыльный

### exponential-height-fog
name: Unreal: туман Exponential Height Fog
keys: exponential height fog, туман unreal, дымка, volumetric fog, атмосфера, лучи света
desc: Лёгкая дымка с глубиной и лучами света в кадре.
when: Сцена выглядит пустой и плоской.
steps:
1. Add Actor > Visual Effects > Exponential Height Fog.
2. Fog Density 0.01–0.03, Fog Height Falloff 0.2.
3. Fog Inscattering Color — тёплый или холодный по сцене.
4. Включи Volumetric Fog, View Distance 6000–10000.
5. Для лучей поставь Directional Light > Light Shaft Bloom/Occlusion или используй Volumetric Scattering Intensity выше 1.
6. Start Distance 300–1000 см, чтобы близкий передний план оставался чистым.
errors:
- всё белое: Density слишком большая, уменьши в 10 раз
- лучей нет: у света выключен Cast Volumetric Shadow и Volumetric Scattering Intensity 0
check:
- далёкие объекты светлее и мягче, ближние чёткие

### рендер-4k-movie-render-queue
name: Unreal: рендер 4K в Movie Render Queue
keys: movie render queue 4k, рендер 4к, render 3840x2160, mrq настройки, финальный рендер
desc: Готовый файл 3840x2160 с чистым сглаживанием.
when: Нужен финальный 4K для YouTube.
steps:
1. Включи плагин Movie Render Queue (Edit > Plugins), перезапусти.
2. Window > Cinematics > Movie Render Queue, добавь свой Level Sequence кнопкой +Render.
3. Нажми Unsaved Config, добавь Deferred Rendering, Output.
4. В Output: Output Resolution 3840 x 2160, укажи папку.
5. Anti-aliasing: Spatial Sample 1, Temporal Sample 8–16, Override Anti-Aliasing Method — None.
6. Нажми Render (Local), проверь первый кадр на лёгком пресете.
errors:
- рендер вылетает по памяти: уменьши Temporal Samples, поставь Scalability Epic
- мерцание теней: подними Warm Up Frames до 32
check:
- первый кадр 3840x2160, без лесенки по краям

### png-секвенция-из-unreal
name: Unreal: рендер PNG-секвенции
keys: png sequence, секвенция кадров, рендер в png, exr, прозрачный фон, кадры для davinci
desc: Папка с PNG-кадрами для монтажа без потери качества.
when: Видеокодек портит картинку или нужен альфа-канал.
steps:
1. В Movie Render Queue нажми Settings > + Setting > PNG Sequence [8bit].
2. Убери стандартный Apple/Video-output, чтобы не рендерить дважды.
3. В Output: Frame Rate 24 или 30, Frame Number Offset 0.
4. Для альфы: Deferred Rendering > Accumulator Includes Alpha и Disable Tone Curve выключи.
5. В Output Directory задай `{project_dir}/Renders/{sequence_name}`.
6. Render, затем импортируй секвенцию в DaVinci: Media > Import > Image Sequence.
errors:
- нет альфы: включена Lumen/экранное отражение сквозь фон, рендери отдельным слоем
- мало места: переходи на ProRes через ffmpeg после рендера
check:
- кадры идут подряд без пропусков, имена с номерами

### ночная-сцена-с-фонарями
name: Unreal: ночная сцена с уличными фонарями
keys: ночь unreal, фонари, ночная сцена, street lamp, point light, spot light ночью
desc: Ночная улица с тёплыми фонарями и тёмным небом.
when: Нужен вечерний или ночной кадр.
steps:
1. Выключи или сильно приглуши Directional Light (Intensity 0.1) и сними Atmosphere Sun Light.
2. Sky Light Intensity 0.2–0.5 и тёмно-синий оттенок.
3. Под каждым фонарём поставь Point/Spot Light: цвет 3000K, Intensity 1000–3000 cd.
4. Включи Cast Shadows и Source Radius 5–10 для мягкости.
5. В материале лампы подними Emissive, чтобы стекло светилось.
6. В Post Process: Auto Exposure Min/Max EV100 около 1–3, добавь лёгкий Bloom и немного Fog.
errors:
- ночь серая: Sky Light слишком яркий, Exposure не зафиксирован
- шум в тенях: подними Lumen Scene Quality
check:
- фонари дают чёткие конусы света, небо тёмное

### дождь-niagara-обзор
name: Unreal: дождь через Niagara (обзор)
keys: дождь unreal, niagara rain, капли, rain particle, шторм, мокрый асфальт
desc: Дождь в кадре и мокрые поверхности.
when: Нужна дождливая атмосфера.
steps:
1. Content Browser: Add > FX > Niagara System и шаблон Fountain либо возьми бесплатный Rain из Fab.
2. Размести систему над камерой, Spawn Rate 1500–4000, скорость вниз 2000–3000 см/с.
3. Размер частицы вытянут по Z, прозрачность Material с Translucent.
4. Следуй за камерой: прикрепи (attach) систему к камере.
5. Асфальт: в материале уменьши Roughness (0.1–0.3) и подними Specular.
6. Добавь Exponential Height Fog и тёмное небо.
errors:
- капли не видны на светлом фоне: затемни небо и добавь контровой свет
- падает FPS: уменьши Spawn Rate и Scalability
check:
- при движении камеры дождь остаётся вокруг неё

### отражающий-пол
name: Unreal: глянцевый отражающий пол
keys: отражающий пол, глянцевый пол, reflective floor, зеркальный пол, lumen reflections, studio floor
desc: Пол отражает телефон как глянцевый студийный стол.
when: Нужна красивая подставка для продукта.
steps:
1. Создай Plane (Shapes > Plane), масштабируй до 10x10 м.
2. Material: Base Color тёмно-серый, Metallic 0, Specular 0.5, Roughness 0.05–0.15.
3. Project Settings > Reflections: Reflection Method — Lumen.
4. Для сложных отражений включи Hardware Ray Tracing (если Mac поддерживает) или Lumen Detail Traces.
5. В Post Process подними Lumen Reflections Quality на 2–4.
6. Добавь Rect Light сверху — он даст длинный блик на полу.
errors:
- отражение шумное: подними Quality, добавь Temporal Samples при рендере
- пол зеркало без текстуры выглядит стерильно: подмешай лёгкий Normal-шум
check:
- видно перевёрнутое отражение телефона с лёгким размытием

### вращение-объекта-sequencer
name: Unreal: вращение телефона в Sequencer
keys: вращение объекта, turntable, sequencer rotation, крутить телефон, поворотный стол, rotate keyframe
desc: Телефон делает плавный оборот на 360°.
when: Нужен turntable-ролик.
steps:
1. Cinematics > Add Level Sequence, назови `Turntable`.
2. Перетащи телефон в Sequencer, добавь Transform.
3. На кадре 0 поставь ключ Rotation Z = 0 (иконка ключа рядом с полем).
4. Подвинь на конец (например кадр 240 при 24 к/с), Rotation Z = 360, ключ.
5. Правый клик по кривой: Interpolation > Linear, чтобы скорость была ровной.
6. Для петли: поставь Playback Range ровно в 240 кадров.
errors:
- останавливается и рывок: оставлена кубическая интерполяция, нужна Linear
- телефон вращается вокруг угла: pivot не в центре, поправь точку опоры
check:
- в Cinematic Viewport оборот ровный, без пауз

### древний-город-из-fab
name: Unreal: древний город из бесплатных ассетов Fab
keys: fab бесплатные ассеты, древний город, самарканд unreal, quixel megascans, лицензия fab, ancient city
desc: Набор ассетов для исторического кадра с проверенной лицензией.
when: Нужен исторический город без ручного моделирования.
steps:
1. Открой Fab (в Epic Games Launcher или Window > Fab), фильтр Price: Free.
2. Ищи: Medieval, Ancient Town, Middle East.
3. Перед добавлением открой страницу ассета: поле License. Для YouTube нужна коммерческая лицензия (Standard или CC-BY).
4. Add to Project, затем собери улицу из модульных стен, дверей, куполов.
5. Для Самарканда: добавь свои бирюзовые купола и голубую плитку через Material Instance.
6. Землю покрой Megascans-текстурами, добавь пыль и дымку.
errors:
- ассет запрещён для коммерции: убери и найди CC0/Standard-замену
- стиль разный: единая палитра материалов
check:
- у каждого ассета в списке указана лицензия

### светящийся-экран-телефона
name: Unreal: светящийся экран телефона
keys: экран телефона unreal, emissive экран, светящийся дисплей, emissive material, screen material
desc: Экран телефона светится картинкой или видео.
when: Нужно показать интерфейс на экране.
steps:
1. Создай Material, назови `M_Screen`, Shading Model — Unlit или Default Lit.
2. Добавь Texture Sample (картинка экрана) и подключи в Emissive Color.
3. Умножь на Scalar Parameter `Brightness` (старт 3–10).
4. Для видео: Media Plate или File Media Source + Media Texture вместо Texture Sample.
5. Создай Material Instance и назначь на материал экрана в мешe.
6. Включи Bloom в Post Process (Intensity 0.3) и убедись, что Lumen считает свет от Emissive.
errors:
- экран пересвечен: Brightness слишком большой или авто-экспозиция скачет
- видео не играет: нет Media Player в Sequencer, добавь Media Track
check:
- экран даёт мягкий свет на рамку и пол

### студийный-фон-циклорама
name: Unreal: бесшовный студийный фон
keys: циклорама, бесшовный фон, студийный фон, white studio, infinite background, backdrop
desc: Фон без стыка, как в продуктовой съёмке.
when: Нужен чистый белый или тёмный фон.
steps:
1. Создай Plane для пола и вертикальный Plane сзади.
2. Соедини плавным изгибом: Modeling Mode > Edit > Bevel/PolyEdit или импортируй готовую кривую из Blender.
3. Материал: Base Color серый 0.1–0.8, Roughness 0.4–0.6.
4. Отключи `Cast Shadow` у задней стенки, чтобы не было полосы.
5. Освети тремя Rect Light: ключ, заполняющий, контровой.
6. Выровняй Exposure вручную (Manual, EV 8–10).
errors:
- видна линия стыка: изгиб слишком резкий, увеличь радиус
- пол сливается с фоном: добавь градиент через Material
check:
- горизонта не видно, фон плавно уходит в тень

### мягкий-свет-rect-light
name: Unreal: софтбокс через Rect Light
keys: rect light, софтбокс, мягкий свет, продуктовый свет, area light, key light
desc: Мягкий свет с красивым бликом на стекле.
when: Нужен студийный свет вместо солнца.
steps:
1. Add Actor > Lights > Rect Light.
2. Source Width 100, Source Height 150, поставь рядом с телефоном.
3. Intensity 5–20 cd (Temperature 5500K), Barn Door Angle 80.
4. Направь свет сбоку-сверху, чтобы блик лёг на рамку, а не на экран.
5. Добавь вторую Rect Light слабее для заполнения и контровую сзади.
6. Включи Cast Shadows, Source Texture можно задать картинкой окна для формы отражения.
errors:
- блик на экране мешает: передвинь свет выше или поверни рамку
- тени жёсткие: увеличь размер источника
check:
- на стекле блик с понятной формой софтбокса

### сумерки-смена-времени-суток
name: Unreal: смена времени суток в Sequencer
keys: смена времени суток, закат, рассвет, sun rotation, day night, анимация солнца
desc: Солнце плавно уходит за горизонт, небо меняется.
when: Нужен таймлапс заката в ролике.
steps:
1. Поставь Directional Light, включи Atmosphere Sun Light, добавь Sky Atmosphere и Sky Light.
2. Включи Real Time Capture у Sky Light.
3. Перетащи Directional Light в Sequencer, добавь Transform.
4. Ключ Rotation Y: например −45° в начале, +5° в конце.
5. Добавь Fog и Volumetric Cloud для красивого заката.
6. Экспозицию зафиксируй Manual или ограничь Min/Max EV100.
errors:
- небо не меняется: Sky Light не обновляется, включи Real Time Capture
- кадр темнеет рывками: Auto Exposure ловит скачок, зафиксируй
check:
- цвет неба меняется плавно с белого до оранжевого

### fade-in-и-fade-out-sequencer
name: Unreal: плавное затемнение в Sequencer
keys: fade in, fade out, затемнение, fade track, плавное появление, переход
desc: Начало и конец ролика плавно уходят из чёрного.
when: Нужен мягкий вход и выход.
steps:
1. В Sequencer нажми + Track > Fade Track.
2. Значение 1 = чёрный, 0 = прозрачный.
3. Кадр 0: ключ 1.0, кадр 24: ключ 0.0.
4. В конце ролика: ключ 0.0 за 24 кадра до конца, затем 1.0 на последнем.
5. Цвет можно изменить через Fade Color.
6. Проверь в Cinematic Viewport.
errors:
- fade не виден в рендере: Fade Track должен быть на мастер-Sequence
- чёрная вспышка в начале: ключ 0.0 стоит не на том кадре
check:
- кадр 0 чёрный, затем плавно открывается

### тряска-камеры-camera-shake
name: Unreal: лёгкая ручная тряска камеры
keys: camera shake, тряска камеры, handheld, ручная камера, shake sequencer
desc: Кадр выглядит как снятый с рук.
when: Нужен живой документальный эффект.
steps:
1. Выбери камеру в Sequencer, + Track > Camera Shake.
2. Нажми + рядом с Shake и выбери класс (например Perlin Noise Camera Shake).
3. Задай Scale 0.2–0.5, Play Rate 1.
4. Перетащи полосу на нужные кадры, края можно растянуть для плавного старта.
5. Для продукта не используй, для экшн-сцен подойдёт.
6. Проверь, чтобы тряска не ломала горизонт.
errors:
- тошнит: Scale слишком большая, поставь 0.1–0.3
- нет эффекта: Shake не назначен камере или нет полосы на таймлайне
check:
- кадр слегка дрожит, но объект на месте

### камеры-и-склейки-camera-cuts
name: Unreal: несколько камер и склейки
keys: camera cuts, несколько камер, склейка, смена ракурса, multi camera, монтаж в sequencer
desc: Ролик из нескольких ракурсов в одном Sequence.
when: Нужна смена планов без внешнего монтажа.
steps:
1. Добавь две-три Cine Camera Actor с разными ракурсами.
2. В Sequencer + Track > Camera Cuts Track, затем + Camera Cut и выбери первую камеру.
3. Двигай плейхед и нажимай + Camera Cut для следующей камеры.
4. Растягивай и подрезай полосы мышью.
5. Закрепи камеры (кнопка Lock Camera) при подгонке.
6. Для 1 плана на 3–6 секунд.
errors:
- не переключается: камера не привязана к Sequence, перетащи её в Sequencer
- рывок: у камер разная экспозиция, зафиксируй Manual
check:
- в Cinematic Viewport камеры меняются ровно по склейкам

### аудио-в-sequencer
name: Unreal: музыка и звук в Sequencer
keys: аудио sequencer, музыка, audio track, озвучка, звук в рендере, синхронизация
desc: Звуковая дорожка в Sequencer для превью.
when: Нужно проверить ритм монтажа под музыку.
steps:
1. Импортируй `.wav` перетаскиванием в Content Browser.
2. В Sequencer: + Track > Audio Track, затем + Audio и выбери звук.
3. Растяни полосу по таймлайну, проверь превью.
4. Включи Show Waveform, чтобы видеть удары.
5. Подгоняй склейки к пикам музыки.
6. Финальный звук собирай в DaVinci Resolve, не в Unreal.
errors:
- звука нет в рендере: Movie Render Queue по умолчанию не пишет звук, смонтируй в DaVinci
- рассинхрон: частота кадров Sequence ≠ проекту, выставь одну
check:
- пики музыки совпадают с ключевыми кадрами

### вертикальный-ролик-9-16
name: Unreal: вертикальный кадр 9:16 для Shorts
keys: shorts 9:16, вертикальное видео, 1080x1920, portrait render, vertical unreal
desc: Рендер 1080x1920 для Shorts без обрезки.
when: Нужен вертикальный ролик.
steps:
1. В Cine Camera: Constrain Aspect Ratio включи, Aspect Ratio 0.5625.
2. В Cine Camera Settings поставь Filmback > Sensor Width 15.2, Height 27 (приблизительно).
3. В Movie Render Queue > Output: Output Resolution 1080 x 1920.
4. Включи Override Existing и сохрани пресет.
5. В Cinematic Viewport включи Safe Frames.
6. Компонуй объект по центру, оставляя края для интерфейса Shorts.
errors:
- чёрные полосы: Constrain Aspect Ratio выключен
- кадр тесный: уменьши фокусное или отодвинь камеру
check:
- превью в Cinematic Viewport вертикальное, рендер 1080x1920

### быстрый-тестовый-рендер
name: Unreal: быстрый тестовый рендер
keys: тестовый рендер, превью рендера, low res, быстрый preview, test render, render preview
desc: Короткий пробный рендер перед долгим финалом.
when: Нужно быстро проверить анимацию и свет.
steps:
1. В Sequencer выбери диапазон 3–5 секунд (Playback Range).
2. В Movie Render Queue создай пресет `Test` с 1280 x 720 и Spatial Sample 1, Temporal Sample 1.
3. Включи Console Variables при необходимости и поставь `sg.ShadowQuality 2`.
4. Output в `Renders/test`.
5. Render (Local), смотри в QuickTime.
6. Лишь потом переключи на пресет `Final` 4K.
errors:
- в тесте всё работает, в финале ошибки: проверь Warm Up Frames и сэмплы
- слишком долго: сократи диапазон
check:
- тест занял минуты, а не часы

