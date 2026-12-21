# область: реалистичные 3D-сцены

### blender-edinicy-i-import-modeli
name: Blender: единицы сцены и импорт модели
keys: blender, единицы, масштаб, import fbx, glb, gltf, размер модели, scale
desc: Модель нужного размера в метрической сцене.
when: Начинаешь сцену или модель пришла слишком большой или маленькой.
steps:
1. Scene Properties > Units: Unit System Metric, Unit Scale 1.0, Length Meters.
2. Output Properties: 1920×1080, 30 fps (или 24).
3. File > Import > FBX (.fbx) или glTF 2.0 (.glb/.gltf).
4. Открой панель N > Item > Dimensions: танк ~ 7–10 м длиной, самолёт-истребитель ~ 15 м, телефон ~ 0.15 м.
5. Масштаб: Cmd+A (Object) > Scale; Cmd+A > Rotation.
6. Overlays > Face Orientation: синий — нормальная сторона; красные грани разверни (Shift+N).
errors:
- Масштаб 100 раз больше из-за сантиметров в FBX.
- Не применён Scale: ломаются модификаторы и материалы.
check:
- Dimensions соответствуют реальному размеру, граней красных нет.

### blender-pbr-materialy
name: Blender: PBR-материалы в Principled BSDF
keys: pbr, principled bsdf, base color, roughness, metallic, normal map, материал, текстуры
desc: Реалистичный материал по текстурам.
when: Нужно покрасить металл, краску, резину, пластик.
steps:
1. Shading workspace; на материале нода Principled BSDF.
2. Base Color — текстура с цветовым пространством sRGB.
3. Roughness, Metallic — текстуры в Non-Color.
4. Normal: Normal Map нода (Non-Color), Strength 0.5–1, в Normal Principled.
5. Метал: Metallic 1, Roughness 0.3–0.6; краска: Metallic 0, Roughness 0.4–0.7; резина: Roughness 0.8–0.95.
6. Добавь Bump мелкого рельефа, Mapping/UV — масштаб без растяжки.
errors:
- Roughness / Normal в sRGB: пластик и неверные блики.
- Roughness 0 или 1 везде: картинка «CG».
check:
- На 3 разных HDRI материал выглядит правдоподобно.

### blender-hdri-osveshchenie
name: Blender: HDRI-освещение
keys: hdri, environment texture, освещение, небо, world, отражения
desc: Реалистичный свет и отражения от снимка неба.
when: Сцена на улице или нужны естественные блики.
steps:
1. World Properties > Surface > Color > Environment Texture, выбери .hdr/.exr (бесплатно: Poly Haven).
2. Strength 1.0, повышай или понижай по экспозиции.
3. Поворот: ноды Texture Coordinate + Mapping, Rotation Z, ищи солнце под нужным углом.
4. Тени: солнце 25–45° над горизонтом — мягкий объём.
5. Фон не нужен: Render Properties > Film > Transparent; либо Light Path скрывает HDRI от камеры.
6. Для сложной сцены добавь Sun Light, Strength 3–5.
errors:
- Прямой яркий солнечный HDRI без ориентации: тень не в ту сторону.
- Низкое разрешение HDRI (меньше 4K): размытые отражения.
check:
- Тени ложатся под одним углом на все объекты.

### blender-trehtochechnyj-svet
name: Blender: трёхточечный свет
keys: three point lighting, key light, fill, rim, студийный свет, area light, контровой
desc: Студийная схема света с объёмом.
when: Нужна студийная сцена или продуктовый рендер.
steps:
1. Key: Area Light под 45° сбоку от камеры и выше, размер 1–2 м; сила по экспозиции.
2. Fill: Area Light с противоположной стороны, 30–50 % от Key.
3. Rim (контровой): сзади-сбоку, чтобы контур отделился от фона.
4. Большой источник = мягкая тень; уменьшение = жёсткая.
5. Цвет Key тёплый (4500–5500 K), Rim холодный.
6. Рендер: смотри в Rendered view, правь по очереди.
errors:
- Fill равен Key: плоско.
- Слишком маленькие источники: острые тени.
check:
- Видны форма, контур и мягкая тень.

### blender-kamera-i-glubina-rezkosti
name: Blender: камера и глубина резкости
keys: камера, фокусное, dof, depth of field, f-stop, sensor, объектив, 85 мм
desc: Кинематографичная камера с мягким фоном.
when: Настраиваешь кадр.
steps:
1. Camera Properties > Lens: Focal Length 35 мм общий, 50 мм нейтральный, 85 мм портрет и крупно.
2. Sensor Fit: Auto; Sensor Size 36 мм (full frame) для знакомой перспективы.
3. Depth of Field: включи; Focus Object — модель; F-Stop 2.8–5.6.
4. Высота камеры — уровень глаз (1.5–1.7 м) для масштабного вида; низкая камера даёт мощь.
5. Safe Areas и Composition Guides: правило третей.
6. Не используй FOV больше 70° для техники.
errors:
- Слишком широкий угол: искажения техники.
- DOF слишком сильный: модель похожа на макет.
check:
- Масштаб читается на глаз, фокус на главной части.

### blender-animaciya-kamery-po-puti
name: Blender: камера по траектории
keys: camera path, follow path, track to, анимация камеры, пролёт, curve, orbit
desc: Плавный пролёт или облёт вокруг техники.
when: Нужен пролёт, облёт, наезд.
steps:
1. Add > Curve > Path, нарисуй форму в Edit Mode.
2. Выдели камеру > Constraints > Follow Path > Target = Path.
3. Curve Data > Path Animation: Frames 240 (8 с при 30 fps); для старта-финала — Evaluation Time.
4. Add > Empty в центре цели; камера > Constraint Track To (To: -Z, Up: Y).
5. Curve > Path Animation > Evaluation Time ключи, Graph Editor: сглади (Shift+E > Ease).
6. Лёгкая тряска — Noise модификатор F-curve (strength 0.01–0.03).
errors:
- Линейная скорость: механический вид.
- Резкий ввод траектории: рывок камеры.
check:
- Старт и стоп плавные, цель в кадре на всём пути.

### blender-cycles-kachestvo-metal
name: Blender: Cycles, сэмплы, denoise, Metal
keys: cycles, samples, denoise, openimagedenoise, metal, gpu, mac, шум, отрендерить в блендере, рендер в блендере
desc: Чистый рендер на GPU Мака за разумное время.
when: Нужен финальный физически точный рендер.
steps:
1. Render Properties > Render Engine: Cycles, Device: GPU Compute.
2. Если GPU не виден: Edit > Preferences > System > Cycles Render Devices > Metal.
3. Samples: Viewport 32–64; Render 128–512; включи Noise Threshold 0.01.
4. Denoise: OpenImageDenoise (для рендера), включи Denoise.
5. Light Paths: Max Bounces 8–12 общие; Clamp Indirect 5–10 убирает «светлячки».
6. Рендер 1 кадр сначала, затем анимацию.
errors:
- 2048 сэмплов на каждый кадр: долго без смысла.
- Denoise на 16 сэмплах: пластилин.
check:
- Тёмные зоны без зерна и «светлячков» на 100 %.

### blender-eevee-bystrye-previu
name: Blender: Eevee для быстрых превью
keys: eevee, превью, быстрый рендер, viewport, raytracing, наброски
desc: Быстрая проверка кадров и композиции.
when: Нужно быстро подобрать камеру, тайминг и цвет.
steps:
1. Render Engine: EEVEE.
2. В 4.2+ включи Raytracing для отражений и GI (если нужна точность), иначе выключи для скорости.
3. Samples 16–64; Shadows мягкие, Soft Shadows включены.
4. Используй для раскадровки, тайминга камеры и блокинга света.
5. Финал для реализма — Cycles.
6. Если картинки разные, подгони World и Light.
errors:
- Сдавать Eevee-финал техники без проверки отражений.
- Сравнивать цвет без одинакового Color Management.
check:
- Тайминг и композиция утверждены, финал в Cycles отличается мало.

### blender-realnaya-zemlya-i-landshaft
name: Blender: реалистичная земля
keys: земля, ландшафт, terrain, displacement, грунт, трава, scan, текстуры земли
desc: Земля, на которой техника выглядит настоящей.
when: Сцена на поле, дороге, в пустыне.
steps:
1. Add > Plane, Scale 200 м; Subdivision (Adaptive в Cycles: Object Data > Adaptive Subdivision) для рельефа.
2. Материал: PBR-скан земли (Poly Haven, CC0); Displacement нода и Material > Settings > Displacement: Displacement and Bump.
3. Масштаб текстуры: камень ~ 5–15 см; Mapping Scale без повторов (ставь Texture Bombing или 2 слоя разных масштабов).
4. Смешай 2–3 материала (грязь, песок, трава) по Noise/Vertex Paint.
5. Добавь камни, траву через Geometry Nodes (см. рассеивание).
6. Следы гусениц и колёс — Displace и Bump.
errors:
- Повторяющаяся плитка.
- Идеально ровная земля.
check:
- На средней дистанции нет видимого повтора и «ровного стола».

### blender-dym-pyl-ogon
name: Blender: дым, пыль и огонь (основы)
keys: дым, огонь, пыль, mantaflow, quick smoke, fire, взрыв, volume
desc: Базовый объёмный дым и огонь.
when: Выстрел, выхлоп, пыль из-под гусениц.
steps:
1. Выдели объект-источник > Object > Quick Effects > Quick Smoke (или Quick Smoke + Fire в Flow Type).
2. Domain: Resolution Divisions 64 для превью, 128–200 для финала.
3. Time: Cache > Bake Data; не двигай домен после запуска.
4. Огонь: Flow Type Fire и Smoke, Fuel 1–1.5; Material: Principled Volume с Blackbody.
5. Пыль малого масштаба: частицы или Noise-объём; размер Domain минимально необходимый.
6. Рендер в Cycles, добавь свет и смещение камеры.
errors:
- Огромный домен и 512 деление: часы выпекания.
- Дым без света: плоское пятно.
check:
- Выпекается за разумное время, края дыма без блоков.

### blender-skater-geometry-nodes
name: Blender: рассеивание объектов (Geometry Nodes)
keys: scatter, geometry nodes, трава, камни, instance on points, distribute points, растительность
desc: Тысячи камней, травы и кустов без тормозов.
when: Нужно заполнить землю камнями или травой.
steps:
1. Выбери землю, добавь модификатор Geometry Nodes, New.
2. Ноды: Distribute Points on Faces (Density 5–50) > Instance on Points.
3. Instance: Collection Info (collection с несколькими вариантами) с Pick Instance.
4. Rotation: Random Value Z 0–360°; Scale Random 0.7–1.3.
5. Маска: Vertex Group плотность или Noise Texture.
6. Не делай Realize Instances без нужды: инстансы экономят память.
errors:
- Один объект на все точки: видно повтор.
- Realize Instances на миллионе точек.
check:
- Рассеивание без повторяющихся рядов, сцена не тормозит.

### blender-iznos-i-gryaz-na-tehnike
name: Blender: износ и грязь на технике
keys: износ, грязь, ржавчина, edge wear, ambient occlusion, pointiness, царапины, weathering
desc: Потёртости и грязь на технике по форме.
when: Техника выглядит новой.
steps:
1. В материале добавь Geometry > Pointiness (Cycles) или Ambient Occlusion через Bevel/AO ноды.
2. ColorRamp: сузь диапазон, получится маска краёв.
3. Маской смешай краску с металлом/ржавчиной (Mix Shader).
4. Грязь внизу: Normal Z через Geometry > Normal, внизу темнее, сверху пыль.
5. Noise Texture + Bump для царапин и неоднородной Roughness 0.4–0.8.
6. Подтёки и пятна — Decal-текстуры.
errors:
- Грязь одинаковой плотностью везде.
- Ржавчина по всей плоскости, не по краям.
check:
- Износ в местах, где человек трогал, и в углублениях.

### blender-render-sekvenciej-i-sborka
name: Blender: рендер секвенцией и сборка
keys: render animation, png sequence, exr, секвенция, ffmpeg, сборка видео
desc: Надёжный рендер, который не пропадает при сбое.
when: Финальный рендер анимации.
steps:
1. Output Properties > Output: путь /render/shot01/frame_####, формат PNG 16-bit (или OpenEXR).
2. Включи Overwrite выключено + Placeholders: рендер можно продолжить после сбоя.
3. Render > Render Animation (Cmd+F12).
4. Resolve: File > Import Media > выбери первый файл, включи Image Sequence.
5. Или `ffmpeg -framerate 30 -i frame_%04d.png -c:v libx264 -crf 14 -pix_fmt yuv420p out.mp4`.
6. EXR сохраняй для цвета; PNG для скорости.
errors:
- Рендер сразу в MP4: сбой — всё заново.
- Разный fps в Blender и в Resolve.
check:
- Количество кадров = длительность × fps, чёрных кадров нет.

### blender-cvetovoe-upravlenie
name: Blender: цветовое управление (AgX/Filmic)
keys: color management, agx, filmic, view transform, exposure, look, hdr, кинематографичный цвет
desc: Мягкий переход в свет и естественные цвета.
when: Рендер выглядит пересвеченным и «цифровым».
steps:
1. Render Properties > Color Management > View Transform: AgX (4.x) или Filmic (старые версии).
2. Look: Medium High Contrast или None; Exposure 0, Gamma 1.
3. Display Device sRGB; смотри на Rec.709-мониторе.
4. Экспонируй сцену по свету, не по Exposure.
5. Для Resolve сохраняй OpenEXR (линейный), там делай тон.
6. Не меняй View Transform между кадрами анимации.
errors:
- Standard вместо AgX: пересвет и грубые цвета.
- Грейд в Blender и снова в Resolve: двойная кривая.
check:
- Свет в Waveform не обрезан, цвета не кислотные.

### blender-optimizaciya-tyazheloj-sceny
name: Blender: оптимизация тяжёлой сцены
keys: оптимизация, тормозит blender, simplify, persistent data, instances, память, viewport
desc: Тяжёлая сцена рендерится и не падает по памяти.
when: Сцена тормозит или Blender вылетает.
steps:
1. Render Properties > Simplify: Render Max Subdivision 1–2, Texture Limit 2048 px для не главных объектов.
2. Performance > Final Render > Persistent Data: включить для анимации.
3. Копии заменяй Linked Duplicates (Alt+D) и инстансами.
4. Скрой невидимое: иконка камеры/экрана в Outliner.
5. Viewport Display: Bounding Box для тяжёлых объектов.
6. Уменьши Samples, оставь Noise Threshold; крупный Denoise.
7. Для планирования используй Eevee.
errors:
- Текстуры 8K на всех объектах.
- Subdivision Level 4 везде.
check:
- Один кадр рендерится за 2–10 минут и не падает.

### blender-produktovyj-render-telefona
name: Blender: продуктовый рендер телефона
keys: телефон, продуктовый рендер, студийный свет, отражения, стекло, turntable, product shot
desc: Чистая студийная картинка телефона с отражениями.
when: Нужна заставка или картинка устройства.
steps:
1. Сцена: Plane (бесшовный фон), телефон на нём; камера 85–100 мм, F-Stop 8.
2. Свет: Key — большой Area Light 1.5–2 м, Rim — две вертикальные полосы по бокам.
3. Отражения: градиентный HDRI или белые панели; стекло — Roughness 0.05, IOR 1.45, Coat Weight 1.
4. Металл рамки: Metallic 1, Roughness 0.2–0.3, лёгкий Bevel (0.05–0.2 мм).
5. Экран — Emission Strength 1–3 с скриншотом.
6. Turntable: Empty-вращение 360° за 240 кадров, Interpolation Linear.
errors:
- Рамка без Bevel: нет бликов по краям.
- Пальцы и пыль на экране забыли добавить, либо наоборот слишком чистый кадр.
check:
- Отражения очерчивают форму, текст на экране читается.

### unreal-proekt-dlya-kino
name: Unreal Engine: проект для кино
keys: unreal engine, ue5, lumen, nanite, проект, film, mac, настройки проекта
desc: Проект, готовый к кинорендеру.
when: Создаёшь сцену для ролика.
steps:
1. Epic Games Launcher > Unreal Engine 5.x > Launch; New Project > Film/Video & Live Events > Blank.
2. Project Settings > Engine > Rendering: Dynamic GI = Lumen, Reflections = Lumen, Virtual Shadow Maps включены.
3. Включи Nanite на статичных мешах (Details > Enable Nanite).
4. Mac: Lumen работает программным трассированием; аппаратного Ray Tracing нет, учитывай ограничения версии.
5. Единицы: 1 unit = 1 см; сцена в реальных размерах.
6. Сохрани уровень (Cmd+S) и Content-структуру: Maps, Meshes, Materials, Sequences.
errors:
- Блоки и шейдеры компилируются при каждом запуске: оставь время.
- Игровой шаблон вместо Film.
check:
- В Viewport включён Lumen, нет ошибок шейдеров.

### unreal-import-modelej-i-fab
name: Unreal Engine: импорт моделей и Fab
keys: импорт, fbx, megascans, fab, quixel, ассеты, import
desc: Модели и материалы в проекте в верном масштабе.
when: Нужна техника, окружение или текстуры.
steps:
1. FBX: перетащи в Content Browser, Import Uniform Scale 1; проверь размер (1 unit = 1 см).
2. Материалы импортируй вместе, Normal Map — Compression Normalmap.
3. Fab: Window > Fab, добавь в библиотеку, Add to Project; проверь условия лицензии (часть Megascans бесплатна).
4. Nanite на высокополигональных моделях; LOD — для остальных.
5. Проверь масштаб рядом с манекеном ~180 см.
errors:
- Модель в метрах без масштаба 100.
- Lightmap UV и Nanite перепутаны для статики.
check:
- Модель правильного размера, текстуры без чёрных пятен.

### unreal-landshaft
name: Unreal Engine: ландшафт
keys: landscape, ландшафт, рельеф, material, layer blend, sculpt, поле
desc: Реалистичный рельеф под технику.
when: Нужна поверхность земли для сцены.
steps:
1. Режим Landscape > Manage > New: Sections 63×63, Components 8×8 (для старта), Scale Z 100.
2. Sculpt: Smooth, Erosion, Noise для естественного рельефа; перепады мягкие.
3. Материал: Landscape Layer Blend (Weight-Blend) 2–4 слоя: земля, трава, камень, песок.
4. Landscape Coords для масштаба текстур; Macro Variation убирает повтор.
5. Paint слои кистью; для дорог и колей — отдельный слой.
6. Foliage Tool: трава и камни.
errors:
- Огромный Landscape ради маленькой сцены.
- Один тайлинг без вариаций: видна плитка.
check:
- Горизонт без повторяющегося рисунка, склоны не гладкие.

### unreal-osveshchenie-i-atmosfera
name: Unreal Engine: освещение и небо
keys: directional light, sky atmosphere, sky light, exponential height fog, солнце, туман, свет
desc: Естественный дневной свет с воздухом и дымкой.
when: Сцена на открытом воздухе.
steps:
1. Добавь Directional Light, включи Atmosphere Sun Light; угол по Y/Z — солнце низко для золотого света.
2. Add Sky Atmosphere и Sky Light (Real Time Capture вкл).
3. Exponential Height Fog: Fog Density 0.01–0.03, Volumetric Fog включён.
4. Volumetric Clouds — по желанию.
5. Лёгкая дымка вдали даёт глубину (атмосферная перспектива).
6. Для яркости: Post Process > Exposure.
errors:
- Два Directional Light с Atmosphere включёнными.
- Нет тумана: сцена как макет.
check:
- Тени мягко ложатся, дальний план светлее и холоднее.

### unreal-sequencer-semka-sceny
name: Unreal Engine: Sequencer — съёмка сцены
keys: sequencer, level sequence, camera cut, cinematic, кадры, съёмка, таймлайн
desc: Анимируемая сцена с камерой и монтажом внутри Unreal.
when: Нужно снять сцену для ролика.
steps:
1. Cinematics > Add Level Sequence, сохрани в Sequences.
2. Frame Rate 30 (или 24); Start/End по длительности ролика.
3. + Camera Cut Track > Add Cine Camera.
4. Перетащи актёров техники в Sequencer, добавь Transform-трек.
5. Ключи на старте и конце; в Curve Editor убери линейность.
6. Просмотр: нажми значок камеры у Camera Cut, двигай камеру через Pilot.
errors:
- Анимация без Camera Cut: рендерится не с той камеры.
- Разный fps проекта и секвенции.
check:
- Воспроизведение секвенции без обрывов, камера та же.

### unreal-cine-camera
name: Unreal Engine: Cine Camera Actor
keys: cine camera, focal length, aperture, focus, глубина резкости, объектив
desc: Кинематографичная камера с фокусом и боке.
when: Нужен кадр как у кино.
steps:
1. Add Cine Camera Actor; Filmback Preset Super 35mm.
2. Current Focal Length 35–85 мм; Current Aperture f/2.8–5.6.
3. Focus Settings > Manual Focus Distance или Tracking Focus на актёре.
4. Show > Debug Focus Plane: проверь, где фокус.
5. Высота камеры 1.5–1.7 м (1.5–2 м для техники), лёгкое смещение.
6. Нет DoF для широких пролётов: возьми f/8.
errors:
- Апертура f/1.2: часть техники в мыле.
- Широкий угол 14 мм: искажения.
check:
- Главный объект резкий, фон мягкий, Debug Focus Plane совпадает.

### unreal-animaciya-tehniki
name: Unreal Engine: анимация техники в Sequencer
keys: анимация техники, transform, curve editor, колёса, скорость, танк, самолёт
desc: Правдоподобное движение техники по сцене.
when: Танк едет, самолёт пролетает.
steps:
1. Добавь актёра в Sequencer > Transform.
2. Скорость = расстояние/время; танк 20–40 км/ч ≈ 550–1100 см/с.
3. Ключи старта, середины и конца; в Curve Editor ease-in и ease-out.
4. Наклон вперёд при торможении, лёгкий крен на повороте.
5. Колёса/катки вращай ключами Rotation по дистанции (длина окружности).
6. Лёгкая вибрация корпуса через Noise (Shake).
errors:
- Линейная скорость: «робот».
- Скольжение колёс.
check:
- Колёса и гусеницы не скользят по земле, масса чувствуется.

### unreal-niagara-pyl-i-dym
name: Unreal Engine: Niagara — пыль и дым
keys: niagara, пыль, дым, particles, эффекты, vfx, частицы
desc: Пыль из-под техники и дым выстрела.
when: Нужны частицы поверх сцены.
steps:
1. Content Browser > Niagara System > New from Template (спрайтовый дым/пыль).
2. Sprite Renderer с текстурой дыма в Flipbook (SubUV).
3. Spawn Rate 50–200/с; Lifetime 2–5 с; Size 100–300 см, растёт со временем.
4. Alpha: плавно появляется и исчезает; цвет под цвет грунта.
5. Привяжи эмиттер к колёсам или гусеницам; выключи там, где техника стоит.
6. Добавь Velocity по ветру и немного Noise.
errors:
- Слишком много частиц: тормоза.
- Однообразный дым с резкой границей.
check:
- Пыль следует за техникой и растворяется, нет резкого края.

### unreal-movie-render-queue
name: Unreal Engine: Movie Render Queue
keys: movie render queue, mrq, рендер, exr, png, anti-aliasing, warm up
desc: Финальный рендер секвенции в кинокачестве.
when: Сцена готова, нужны кадры.
steps:
1. Включи плагин Movie Render Queue; Window > Cinematics > Movie Render Queue.
2. + Render > выбери Level Sequence; Settings: Deferred Rendering.
3. Anti-aliasing: Spatial Sample 1, Temporal Sample 8–16, Override Anti-Aliasing.
4. Engine Warm Up Frame Count 32–64 (убирает мерцание Lumen и Niagara).
5. Output: Image Sequence .exr (16-bit) или .png; Resolution 1920×1080.
6. Render (Local); кадры собери в Resolve.
errors:
- Мерцание в первых кадрах: нет warm-up.
- Рендер через Render Movie: хуже качество.
check:
- Кадры без шума и мерцания, 30 fps, нужное разрешение.

### unreal-post-process-volume
name: Unreal Engine: Post Process Volume
keys: post process, exposure, bloom, film grain, vignette, пост-обработка, камера
desc: Фотореалистичная пост-обработка кадра.
when: Картинка яркая, чистая и «игровая».
steps:
1. Add Post Process Volume, Infinite Extent (Unbound).
2. Exposure: Min и Max EV100 равны, одно значение — без «дыхания» экспозиции.
3. Bloom Intensity 0.2–0.5; лёгкая Vignette 0.2–0.4.
4. Film Grain и Chromatic Aberration 0.1–0.3 по ощущению (если нет — добавь в Resolve).
5. Color Grading: Contrast чуть выше, Saturation 0.9.
6. Sharpen и Lens Flare — минимум.
errors:
- Auto Exposure «дышит» в кадре.
- Bloom такой, что всё светится.
check:
- Картинка без пересвета, зерно еле заметно.

### unreal-realizm-masshtab-i-nesovershenstva
name: Unreal Engine: реализм — масштаб и несовершенства
keys: реализм, масштаб, несовершенства, грязь, декали, атмосфера, фотореализм
desc: Сцена, которой верят.
when: Картинка выглядит искусственно.
steps:
1. Масштаб: сравни с человеком 180 см; следи за размером листьев и камней.
2. Несовершенства: Decals грязи, Roughness Variation, потёртые края, следы колёс.
3. Атмосфера: дымка, пыль в воздухе, лучи света (Volumetric Fog).
4. Асимметрия и мелкие объекты в кадре; не располагай по линейке.
5. Лёгкая тряска камеры и неидеальный фокус.
6. Свет: низкое солнце, контровой свет и тень.
errors:
- Идеально чистый корпус.
- Однотонные огромные поверхности.
check:
- Покажи кадр без подписи: он выглядит как фото?

### unreal-proizvoditelnost-na-mac
name: Unreal Engine: производительность на Mac
keys: unreal на mac, тормозит, scalability, apple silicon, производительность, lumen quality
desc: Работа в редакторе без зависаний на Маке.
when: Редактор тормозит.
steps:
1. Установи UE для Apple Silicon (arm64), держи 16+ ГБ ОЗУ (лучше 32).
2. Viewport: Settings > Engine Scalability Settings: Medium/Low для работы; Epic только при рендере.
3. Консоль: `r.ScreenPercentage 50` для превью.
4. Lumen: используй Software Ray Tracing; уменьши Lumen Scene Detail.
5. Закрой Chrome, Blender и лишние приложения; шейдеры компилируются один раз.
6. Финал рендери через Movie Render Queue, не в редакторе.
errors:
- Epic Scalability в работе.
- Хранить проект на медленном внешнем диске.
check:
- Viewport ≥ 20 fps при работе.

### unreal-cvet-v-resolve
name: Цветокоррекция рендера Unreal в Resolve
keys: exr, цвет, resolve, color space transform, кинематографичный цвет, grain, halation
desc: Рендер Unreal в кинематографичном цвете.
when: Кадры из MRQ нужно довести до финала.
steps:
1. Импортируй EXR-секвенцию как Image Sequence, fps как в проекте.
2. Color Space Transform: Input Linear (Rec.709/sRGB), Output Rec.709 Gamma 2.4; включи Tone Mapping.
3. Экспозиция и Contrast, Waveform в пределах 0–95 %.
4. Баланс: тёплый свет, холодные тени (Color Wheels).
5. Добавь Film Grain (Studio) или слой шума, Vignette, лёгкий Halation.
6. Сравни с реальным кадром для согласования.
errors:
- Тонемапинг в Unreal и снова в Resolve: плоско.
- Слишком сильный зерно: мылит.
check:
- Рендер стыкуется с реальными кадрами по цвету.

### unreal-pochemu-multyashno-i-kak-ubrat
name: Почему 3D выглядит мультяшно
keys: мультяшный вид, cg вид, пластик, нереалистично, как сделать реалистично, фотореализм
desc: Список причин «пластикового» вида и их исправление.
when: Рендер выглядит игрушечно.
steps:
1. Масштаб: размеры не те, детали слишком крупные — сверь с реальной моделью.
2. Материалы: Roughness 0.4–0.7, вариации, не 0 и не 1 везде.
3. Свет: один жёсткий источник вместо плоского; добавь контровой и HDRI.
4. Контактные тени и AO под колёсами и вокруг деталей.
5. Камера: 35–85 мм, f/2.8–5.6, лёгкая тряска.
6. Износ, грязь, пыль, дымка; цвет — приглушённый.
7. Фильтры: зерно, виньетка, хроматика — слегка.
errors:
- Слишком насыщенные цвета.
- Идеально ровная геометрия без фасок.
check:
- Кадр без подписи принимают за фото 3 из 5 человек.
