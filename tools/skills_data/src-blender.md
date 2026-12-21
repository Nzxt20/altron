# область: конспект Blender Manual (CC BY-SA 4.0)


### cycles-vyborka-i-adaptivnyj-shum
name: Cycles: Sampling и Noise Threshold
keys: сэмплы, samples, noise threshold, адаптивная выборка, шум рендера, cycles
desc: Число сэмплов и автоостановка там, где шума уже нет.
when: Рендер Cycles шумный или долгий.
src: https://docs.blender.org/manual/en/latest/render/cycles/render_settings/sampling.html (CC BY-SA 4.0)
steps:
1. Render → Sampling: Render (Max) Samples — путей на пиксель; больше = чище, дольше.
2. Viewport (Max) Samples = 0 — бесконечная выборка в окне.
3. Включи Noise Threshold: чистые пиксели перестают считаться.
4. Типично 0.1–0.001: меньше = качество выше, рендер дольше; 0 = Cycles подберёт сам.
5. Min Samples = 0: минимум по порогу. Time Limit: 0 = без лимита.
errors:
- Только поднимать сэмплы: волосы и фон получают поровну.
- Time Limit срабатывает раньше нужных сэмплов.
check:
- Рендер кончился раньше Max Samples.
- Время упало при том же виде.

### cycles-denoise-shumopodavlenie
name: Cycles: Denoise и пассы
keys: denoise, шумоподавление, OpenImageDenoise, OptiX, albedo, чистый кадр
desc: Убирает шум после рендера без роста сэмплов.
when: Нужен чистый кадр при малом числе сэмплов.
src: https://docs.blender.org/manual/en/latest/render/cycles/render_settings/sampling.html (CC BY-SA 4.0)
steps:
1. Render → Sampling → Denoising: Denoise (Render) для финала, Denoise (Viewport) для окна.
2. Denoiser: OpenImageDenoise (Intel, обычно лучшее качество); OptiX — только NVIDIA.
3. Passes: минимум Albedo (None размывает); Albedo + Normal — точнее.
4. Prefilter: None — детали и скорость при чистых пассах; Accurate детальнее Fast, но дольше.
5. Quality (OIDN): High / Balanced / Fast. Use GPU быстрее, но нужна видеопамять.
errors:
- Passes None на 16–32 сэмплах: текстуры мылятся.
- Prefilter None при шумных пассах.
check:
- Мелкие текстуры и края не размазаны.
- Ровные стены без пятен.

### cycles-otskoki-i-fireflies
name: Cycles: Light Paths, отскоки, светлячки
keys: bounces, отскоки света, fireflies, светлячки, clamping, caustics
desc: Лимиты отскоков и зажим ярких пикселей.
when: На рендере белые точки или сцена считается долго.
src: https://docs.blender.org/manual/en/latest/render/cycles/render_settings/light_paths.html (CC BY-SA 4.0)
steps:
1. Render → Light Paths → Max Bounces: Total, Diffuse, Glossy, Transmission, Volume, Transparent (отдельно). 0 = только прямой свет.
2. Clamping: Direct Light и Indirect Light ограничивают яркость сэмпла, 0.0 = выкл. Непрямой даёт больше светлячков.
3. Filter Glossy выше 0.0 размывает блики; старт 1.0.
4. Caustics: снимай Reflective / Refractive, если шумят.
5. Подними Roughness: блик крупнее, легче найти.
errors:
- Сильный Clamp: лампы и блики тускнеют.
- Много Transparent-слоёв: каждый считает шейдер.
check:
- Белые точки ушли, лампы яркие.
- Сравни со старыми настройками.

### cycles-film-filtr-i-prozrachnyj-fon
name: Cycles: Film, Pixel Filter, прозрачный фон
keys: film, pixel filter, прозрачный фон, transparent, blackman-harris, стекло, alpha
desc: Яркость, сглаживание пикселей и прозрачный фон.
when: Нужен рендер с альфой или иная чёткость.
src: https://docs.blender.org/manual/en/latest/render/cycles/render_settings/film.html (CC BY-SA 4.0)
steps:
1. Render → Film → Exposure меняет яркость данных; Exposure в Color Management — на view transform.
2. Pixel Filter → Type: Box (нет фильтра), Gaussian (мягкий), Blackman-Harris (по умолчанию).
3. Width: меньше = чётче, больше = мягче.
4. Включи Transparent — фон прозрачный.
5. Transparent Glass делает стекло прозрачным; Roughness Threshold оставляет шероховатое непрозрачным.
errors:
- Transparent включён, формат RGB: альфа потеряна.
- Путают два Exposure.
check:
- В Image Editor включи альфу: фон прозрачный.
- Кромки не рваные.

### cycles-performance-pamyat-i-tajly
name: Cycles: Performance, память и Tile Size
keys: tile size, out of memory, нехватка памяти, texture cache, tx файлы, threads, bvh
desc: Потоки, память и кэш текстур.
when: Cycles падает по памяти или долго стартует.
src: https://docs.blender.org/manual/en/latest/render/cycles/render_settings/performance.html (CC BY-SA 4.0)
steps:
1. Render → Performance: пресеты Default, Faster Render (больше памяти), Lower Memory (медленнее).
2. Threads Mode: Auto-Detect или Fixed.
3. Tile Size по умолчанию 2048; при нехватке памяти 1024 или 512.
4. Texture Cache → Auto Generate: .tx-файлы в blender_tx/; меньше памяти, больше диска.
5. Из командной строки: blender scene.blend --command maketx.
errors:
- Compact BVH ради скорости: он экономит ОЗУ, но медленнее.
- Забыть про место на диске под .tx.
check:
- Рендер дошёл до конца без Out of Memory.
- Сцена с текстурами стартует быстрее.

### eevee-sampling-i-teni
name: Eevee: Sampling и тени
keys: eevee, сэмплы eevee, тени eevee, jittered shadows, shadow rays, temporal reprojection
desc: Сэмплы и лучи теней в Eevee.
when: Тени Eevee шумят или рендер медленный.
src: https://docs.blender.org/manual/en/latest/render/eevee/render_settings/sampling.html (CC BY-SA 4.0)
steps:
1. Render → Sampling: Viewport Samples (0 = бесконечно) и Render Samples; сглаживание идёт по сэмплам (TAA).
2. Temporal Reprojection снижает шум в движении, но может дать ghosting.
3. Jittered Shadows в окне включай вручную, в финале они всегда.
4. Shadows → Rays: больше лучей = меньше шума; Steps: больше = мягче, дороже.
5. Resolution — процент разрешения shadow map; Light Threshold ниже = быстрее.
errors:
- Поднимать Render Samples, когда шумят тени: растить Rays.
- Volumetric Shadows без нужды: очень дорого.
check:
- Тени чистые на тест-кадре.
- Время кадра терпимо.

### eevee-raytracing-nastrojki
name: Eevee: Raytracing
keys: eevee raytracing, screen trace, light probe, отражения eevee, thickness
desc: Точный непрямой свет в Eevee и его настройка.
when: Отражения или GI в Eevee артефактят.
src: https://docs.blender.org/manual/en/latest/render/eevee/render_settings/raytracing.html (CC BY-SA 4.0)
steps:
1. Render → Raytracing: включи; без него запасной путь на light probes.
2. Method: Light Probe (дёшево, нужны ручные пробы) или Screen-Trace (по глубине, за экраном — пробы).
3. Resolution ниже = быстрее и размыто.
4. Precision выше = точнее, но дистанция короче. Thickness выше = меньше пропусков, отражения тянутся.
5. Backface против утечек света. Denoising: Spatial Reuse, Temporal Accumulation, Bilateral Filter — меньше шума, больше размытия.
errors:
- Большой Thickness: размазано.
- Ждать в Screen-Trace отражений того, чего нет на экране.
check:
- Отражения без пропусков.
- В анимации нет мерцания.

### principled-osnovnye-vhody
name: Principled BSDF: Roughness, Metallic, IOR
keys: principled bsdf, pbr материал, roughness, metallic, ior, base color, шероховатость
desc: Основные входы универсального PBR-шейдера.
when: Собираешь реалистичный материал.
src: https://docs.blender.org/manual/en/latest/render/shader_nodes/shader/principled.html (CC BY-SA 4.0)
steps:
1. Base Color — цвет для diffuse, subsurface, metal, transmission.
2. Roughness: 0.0 — резкое отражение, 1.0 — диффузное.
3. Metallic: 0.0 — диэлектрик (база + блик сверху), 1.0 — металл, цвет Base Color, без diffuse.
4. IOR: обычно 1.0–4.0; по умолчанию 1.5 — подходит для стекла.
5. Alpha: 1.0 — непрозрачно, привязывают к Alpha у Image Texture. Текстуры из Substance Painter — прямо в входы.
errors:
- Metallic 0.5 «для полуметалла»: чаще нужно 0 или 1.
- Roughness 0 везде: нереальное зеркало.
check:
- Материал убедителен при разном освещении.
- У металла нет серого diffuse.

### principled-subsurface-kozha-vosk
name: Principled BSDF: Subsurface
keys: subsurface, подповерхностное рассеяние, кожа, воск, sss, random walk
desc: Мягкое рассеяние под поверхностью для кожи, воска, молока.
when: Материал должен мягко светиться изнутри.
src: https://docs.blender.org/manual/en/latest/render/shader_nodes/shader/principled.html (CC BY-SA 4.0)
steps:
1. Subsurface → Weight: смесь diffuse и подповерхности; обычно 0 или 1.
2. Method: Random Walk (Cycles) — точно, для замкнутых мешей; Random Walk (Skin) — кожа; Christensen-Burley — приближение.
3. Radius по RGB (X,Y,Z → R,G,B): у кожи красный глубже; Scale — множитель.
4. Anisotropy (Cycles): 0 — равномерно, плюс — вперёд; у кожи измерено 0.8.
5. IOR подповерхности (Cycles) отдельно от глобального.
errors:
- Random Walk на меше с дырами или перекрытием граней: артефакты.
- Weight 0.5 «для мягкости».
check:
- Края теней мягкие, форма читается.
- Нет чёрных пятен у швов.

### cvet-view-transform-agx
name: Color Management: Views, AgX, Exposure
keys: agx, filmic, view transform, ACES, khronos pbr neutral, false color, пересвет
desc: Какой View выбрать для фотореалистичного света.
when: Пересветы, блёклые или кислотные цвета.
src: https://docs.blender.org/manual/en/latest/render/color_management/displays_views.html (CC BY-SA 4.0)
steps:
1. Color Management → View: AgX — 16.5 стопов динамики, обесцвечивает пересветы как плёнка.
2. Filmic устарел, его заменил AgX.
3. Standard — без доп. преобразования: для видео с готовым looком.
4. ACES 1.3 / 2.0 — киностандарты; Khronos PBR Neutral — продукт, цвета верны.
5. Exposure в стопах: результат = значение × 2^exposure. Gamma — лишь творческая правка. False Color — карта яркости.
errors:
- Standard при сильном свете: цветные пересветы.
- Raw для финала: он для проверки.
check:
- На False Color главный объект в зелёно-жёлтой зоне.
- Лампы не кислотные.

### cvet-display-hdr-i-wide-gamut
name: Color Management: Display P3, HDR
keys: display p3, wide gamut, HDR рендер, rec.2100, rec.2020, sRGB, ACEScg
desc: Какой Display выбрать под экран: sRGB, P3 или HDR.
when: Рендер под Mac, HDR-экран или ТВ.
src: https://docs.blender.org/manual/en/latest/render/color_management/displays_views.html (CC BY-SA 4.0)
steps:
1. Display — пространство экрана: sRGB везде; Display P3 — широкая гамма Apple и новых мониторов.
2. Rec.1886 — старые ТВ; Rec.2020 шире P3.
3. Для wide gamut ставь рабочее пространство ACEScg или Linear Rec.2020.
4. HDR: Rec.2100 PQ (до 10000 nit), Rec.2100 HLG (до 1000 nit); есть Views на 500, 1000, 2000, 4000 nits.
5. HDR масштабируется с яркостью экрана; для полного диапазона яркость часто снижают.
errors:
- Выбрать P3, а отдать как sRGB: цвета поплывут.
- HDR оценивать на SDR.
check:
- На нужном устройстве яркие цвета не режутся.
- Рабочее пространство подходит к Display.

### world-hdri-osveshchenie-ibl
name: World: HDRI и Environment Texture
keys: HDRI, world, окружение, environment texture, equirectangular, фон неба
desc: Освещение сцены HDR-картинкой через мир.
when: Нужен естественный свет и отражения из панорамы.
src: https://docs.blender.org/manual/en/latest/render/lights/world.html (CC BY-SA 4.0)
steps:
1. World → Surface: шейдер Background (Color и Strength — сила света).
2. Для HDRI бери Environment Texture, не Image Texture: верная проекция.
3. Поддерживаются Equirectangular и Mirror Ball.
4. Мир считается бесконечно далёким: на объекты светит, обратного влияния нет.
5. World → Volume заполняет пространство; тогда Surface мира и Sun не действуют. Для тумана лучше объект-объём.
errors:
- Image Texture вместо Environment Texture: искажённое небо.
- World Volume для дымки: пропадают небо и Sun.
check:
- Отражения на металле показывают панораму.
- Тени идут от яркого места HDRI.

### svet-point-spot-lamp
name: Лампы: Point, Spot, Power, Radius, Blend
keys: point light, spot light, лампа, прожектор, power, radius, blend, мягкие тени
desc: Основные параметры точечной и прожекторной ламп.
when: Расставляешь свет в сцене.
src: https://docs.blender.org/manual/en/latest/render/lights/light_object.html (CC BY-SA 4.0)
steps:
1. Общие: Temperature (Kelvin), Color, Exposure (множитель 2^exposure), Normalize.
2. Normalize включён: мощность не растёт с размером; выключен — большая лампа светит сильнее.
3. Point светит во все стороны. Radius > 0 даёт мягкие тени и блики, при той же Power лампа тусклее.
4. Spot: Angle от 1.0° до 180.0°.
5. Blend 0–1 — мягкость края конуса; 0.0 — резкий край. На тени объектов не влияет.
errors:
- Увеличил Radius и стало тускло: подними Power.
- Blend для смягчения теней: не работает.
check:
- Край пятна плавный, тени по размеру лампы.
- Экспозиция кадра в норме.

### kamera-obektiv-fokus-shift
name: Камера: Focal Length, Shift, Clip
keys: фокусное расстояние, focal length, ортографическая, shift камеры, clip start
desc: Тип камеры, фокусное, сдвиг и отсечение.
when: Настраиваешь кадр, особенно интерьер.
src: https://docs.blender.org/manual/en/latest/render/cameras.html (CC BY-SA 4.0)
steps:
1. Camera → Lens → Type: Perspective, Orthographic, Panoramic.
2. Focal Length: больше мм = зум и меньше FOV (можно в Field of View).
3. Orthographic: размер не зависит от расстояния; работает Orthographic Scale.
4. Shift двигает точки схода: вертикали остаются вертикальными, в отличие от наклона камеры.
5. Clip Start/End — что видно напрямую; вне них объекты всё равно светят.
6. Dolly Zoom: приближай камеру, уменьшая Focal Length.
errors:
- Наклон камеры вместо Shift: завал вертикалей.
- Малый Clip Start: проблемы точности.
check:
- Стены параллельны краям кадра.
- Нужное не обрезано Clip.

### kamera-glubina-rezkosti-dof
name: Камера: Depth of Field, F-Stop, Blades
keys: глубина резкости, dof, depth of field, f-stop, боке, focus distance, focus object
desc: Размытие вне фокуса и форма боке.
when: Нужен кинематографичный размытый фон.
src: https://docs.blender.org/manual/en/latest/render/cameras.html (CC BY-SA 4.0)
steps:
1. Camera → Depth of Field: включи.
2. Focus Object — выбери объект (Distance отключится) или задай Focus Distance.
3. Замер: наведи на Focus Distance, нажми E, ЛКМ по точке во вьюпорте.
4. Aperture → F-Stop: ниже = сильнее размытие.
5. Blades: минимум 3 (треугольное боке); Ratio ниже 1.0 — горизонтальное искажение, выше — вертикальное.
6. Show → Limits показывает фокус.
errors:
- Фокус на ближний край: нужное мылится.
- Не включена DoF-галка.
check:
- Лицо или продукт резкие, фон мягкий.
- Форма боке нужная.

### modifikator-bevel-faski
name: Modifier Bevel: фаски без разрушения
keys: bevel, фаска, скругление рёбер, bevel modifier, width, segments, weighted bevel
desc: Скругляет рёбра неразрушающим модификатором.
when: Рёбра слишком острые и не ловят блики.
src: https://docs.blender.org/manual/en/latest/modeling/modifiers/generate/bevel.html (CC BY-SA 4.0)
steps:
1. Add Modifier → Generate → Bevel. Affect: Edges или Vertices.
2. Width Type: Offset, Width, Depth, Percent, Absolute.
3. Width — размер, Segments — число петель; для скругления 3 и больше.
4. Limit Method: Angle — только острые рёбра; Weight — атрибут bevel_weight_edge; Vertex Group — ребро, если обе вершины в группе.
5. Profile: Superellipse (Shape) или Custom Profile.
errors:
- Limit Method None: скруглены все рёбра.
- Segments 1 на круглую форму: получится срез.
check:
- Блики идут вдоль рёбер мягкой линией.
- Стыки без артефактов.

### modifikator-boolean-vychitanie
name: Modifier Boolean: Union, Difference, Intersect
keys: boolean, вычитание, булева операция, отверстие, difference, exact solver
desc: Вырезание и слияние мешей модификатором.
when: Нужно вырезать отверстие или соединить тела.
src: https://docs.blender.org/manual/en/latest/modeling/modifiers/generate/booleans.html (CC BY-SA 4.0)
steps:
1. Add Modifier → Generate → Boolean; Operation: Intersect, Union, Difference.
2. Operand Type: Object или Collection.
3. Solver: Float — быстро, без перекрытий; Exact — лучший, медленный; Manifold — обычно быстрейший, только manifold.
4. Exact: Materials (Index Based / Transfer), Self Intersection; Hole Tolerant — лишь при ошибках на не-manifold.
5. Резак покажи как Wire.
errors:
- Manifold solver на меше с дырами: не работает вообще.
- Float на перекрытиях.
check:
- Отверстие чистое, без лишних граней.
- Оригиналы целы (модификатор не применён).

### modifikator-array-povtory
name: Modifier Array: линия, круг, кривая
keys: array, массив, повтор объектов, забор, колонны, по кругу, realize instances
desc: Размножает геометрию в линию, круг или по кривой.
when: Нужен забор, колоннада, ступени, колёса.
src: https://docs.blender.org/manual/en/latest/modeling/modifiers/generate/array.html (CC BY-SA 4.0)
steps:
1. Add Modifier → Generate → Array. Shape: Line, Circle, Curve, Transform.
2. Line: Offset Method — Relative (по bbox), Offset (фикс.) или Endpoint.
3. Count Method: Count или Distance.
4. Circle: Radius, Central Axis, Full или Arc (Sweep Angle). Align Rotation ставит копии по касательной.
5. Randomize: Offset, Rotation, Scale, Flipping, Seed.
6. Realize Instances нужен перед Merge и булевыми.
errors:
- Merge без Realize Instances: не работает.
- Relative на объекте со сдвинутым центром: шаг не тот.
check:
- Шаг ровный, без зазоров.
- Seed меняет раскладку.

### modifikator-subdivision-surface
name: Modifier Subdivision Surface
keys: subdivision, subsurf, сабдив, сглаживание, levels viewport render, catmull-clark
desc: Делит грани и сглаживает низкополигональную модель.
when: Нужна гладкая органичная форма из простой сетки.
src: https://docs.blender.org/manual/en/latest/modeling/modifiers/generate/subdivision_surface.html (CC BY-SA 4.0)
steps:
1. Add Modifier → Generate → Subdivision Surface. Catmull-Clark сглаживает; Simple только делит.
2. Levels Viewport — в окне, Render — в финале; Viewport не ставь выше Render.
3. Use Limit Surface ставит вершины как при бесконечном делении; Quality можно снижать.
4. UV Smooth: None, Keep Corners и др.
5. Smooth Shading — другая операция. Править уровни в Sculpt Mode — Multiresolution.
errors:
- Высокие Levels на тяжёлой сетке: зависание.
- Порядок в стеке важен.
check:
- Силуэт гладкий, Crease-рёбра острые.
- Viewport остаётся лёгким.

### uv-redaktor-razvertka
name: UV Editor: UV-развёртка и швы
keys: uv, развёртка, uv editor, seams, швы, текстура тянется
desc: Как устроены UV и как уменьшать искажения.
when: Текстура ложится криво на сложной модели.
src: https://docs.blender.org/manual/en/latest/editors/uv/introduction.html (CC BY-SA 4.0)
steps:
1. UV-карта раскладывает грани 3D на плоскость: U — горизонталь, V — вертикаль.
2. Проекции Box и Sphere годятся только простым формам; для сложных нужна UV-карта.
3. Как у коробки: разрежь по рёбрам (швы, seams) и разложи плоско.
4. Искажение — из-за разной площади граней в UV и 3D; направляй развёртку швами.
5. Грани могут перекрываться и делить кусок текстуры.
6. Header: Sync Selection, Selection Mode; меню UV — Unwrap.
errors:
- Ни одного шва на сложном объекте: растяжки.
- Гнаться за нулевым искажением: не всегда возможно.
check:
- Шахматка: квадраты примерно равны по объекту.
- Швы спрятаны.

### asset-browser-import-mode
name: Asset Browser: Link, Append, Pack
keys: asset browser, ассеты, библиотека ассетов, import method, link append pack
desc: Как подтянуть материалы и объекты из библиотеки ассетов.
when: Используешь свои или чужие ассеты.
src: https://docs.blender.org/manual/en/latest/editors/asset_browser.html (CC BY-SA 4.0)
steps:
1. Новая область → Editor Type → Asset Browser.
2. Import Method (в библиотеках, кроме Current File и Essentials): Follow Asset or Preferences, Link, Append, Pack.
3. Link: только чтение, изменения исходника отразятся везде.
4. Append: копия со всеми зависимостями; три перетаскивания = три независимые копии.
5. Pack: линк плюс упаковка в файл. Instance Collections — коллекция как экземпляр.
errors:
- Править Link-ассет: он заблокирован.
- Append тянет все зависимости (материалы, модификаторы).
check:
- Ассет есть в Outliner в нужном виде.
- Файл открывается на другом ПК.

### geometry-nodes-osnovy
name: Geometry Nodes: основы
keys: geometry nodes, геометри ноды, узлы, group input, group output, node group, процедурное моделирование
desc: Как работает модификатор Geometry Nodes.
when: Начинаешь процедурную модель.
src: https://docs.blender.org/manual/en/latest/modeling/geometry_nodes/introduction.html (CC BY-SA 4.0)
steps:
1. Добавь модификатор Geometry Nodes, настрой узлы в Geometry Node Editor.
2. Дерево узлов привязано к модификатору как Node Group.
3. Геометрия до модификатора приходит в Group Input.
4. Результат из Group Output идёт в следующий модификатор.
5. Работает с: Empties, Meshes, Curves, Point Clouds, Volumes, Instances.
6. Свои операторы из групп — страница Node-Based Tools.
errors:
- Не подключён Group Output: на выходе пусто.
- Не учитывать порядок модификаторов: вход зависит от стека.
check:
- Во вьюпорте результат узлов, не исходный меш.
- Входы группы видны в панели модификатора.

### kompozitor-nodes-pipeline
name: Compositor: узлы и Compositing Pipeline
keys: compositor, композитинг, цветокор узлами, post processing, compositing pipeline, viewer
desc: Как включить композитор и как идёт поток изображения.
when: Нужна постобработка кадра в Blender.
src: https://docs.blender.org/manual/en/latest/compositing/introduction.html (CC BY-SA 4.0)
steps:
1. Открой Compositor, нажми New в заголовке.
2. Включи Compositing Pipeline в Output → Post Processing, иначе рендер игнорирует дерево.
3. Поток: Group Input (Image = пасс Combined) → узлы → Group Output.
4. Расчёт идёт от выходов назад: узлы без связи с Group Output игнорируются.
5. Без Viewer-узла Group Output работает и для превью (Viewport Compositor).
errors:
- Галка Compositing Pipeline выключена: правок нет.
- Узлы висят без связи.
check:
- Финальный кадр содержит правки.
- Результат сохранён из Image Editor или File Output.

### vyvod-render-output-formaty
name: Render Output: путь, формат, видео
keys: output, сохранить рендер, формат вывода, exr, png, ffmpeg, ctrl+f12
desc: Куда и в каком формате сохраняются кадры и видео.
when: Готовишь финальный рендер в файл.
src: https://docs.blender.org/manual/en/latest/render/output/properties/output.html (CC BY-SA 4.0)
steps:
1. Output → Output: F12 — кадр (сохранить вручную), Ctrl+F12 — анимация с автосохранением в File Path.
2. File Path: кадр с 4 нулями (image0001.png); ## задают длину; // — папка blend.
3. Media Type: Image, Multi-Layer EXR, Video. Color: BW, RGB, RGBA.
4. Video: контейнер и кодек должны сочетаться; Autosplit Output делит после 2 GiB.
5. Ферма: общий каталог, Overwrite выкл., Placeholders вкл.
errors:
- Несовместимый контейнер и кодек: ошибка.
- Pixel Density считать качеством: это метаданные.
check:
- Файлы в нужной папке с нужной нумерацией.
- Альфа сохранилась при RGBA.

### cloth-fizicheskie-svojstva
name: Cloth: Physical Properties и Pressure
keys: cloth, ткань, симуляция ткани, stiffness, bending, pressure, шторы
desc: Масса, жёсткость и давление для ткани.
when: Делаешь шторы, скатерть, одеяло, шар.
src: https://docs.blender.org/manual/en/latest/physics/cloth/settings/physical_properties.html (CC BY-SA 4.0)
steps:
1. Physics → Cloth → Physical Properties: Vertex Mass, Air Viscosity (замедляет падение).
2. Bending Model: Linear (старый) или Angular.
3. Stiffness: Tension, Compression, Shear, Bending (больше = крупнее складки); Structural только в Linear. Damping — для каждого.
4. Internal Springs дают объём, как Soft Body.
5. Pressure: Pressure Scale в kPa, Fluid Density в кг/л (вода = 1). Нужен замкнутый меш: дыры гонят дрейф, исключай через Vertex Group.
errors:
- Bending слишком мал: ткань как жидкость.
- Pressure на меше с дырами.
check:
- После Bake складки правдоподобны.
- Шар держит форму.

### cloth-kollizii-i-bake
name: Cloth: Collisions и Bake
keys: cloth collision, self collision, quality, impulse clamping, bake, ткань проходит сквозь
desc: Столкновения ткани без проникновений.
when: Ткань проходит сквозь предмет или взрывается.
src: https://docs.blender.org/manual/en/latest/physics/cloth/settings/collisions.html (CC BY-SA 4.0)
steps:
1. На ткани включи Collisions; на препятствии включи физику Collision (не на ткани).
2. Препятствие должно быть mesh; NURBS и текст — Convert.
3. Quality выше = меньше разрывов, дольше. Distance — дистанция отталкивания: средняя.
4. Impulse Clamping против взрывов в тесноте.
5. Self-Collisions для крупных планов; Friction у шёлка ниже, чем у хлопка.
6. Сохрани blend в папку и сделай Bake.
errors:
- Collision включён на ткани, а не на препятствии.
- Файл не сохранён: кэш негде записать.
check:
- После Bake ткань не рвётся и не проходит сквозь.
- На крупном плане нет самопересечений.

### link-append-fajly
name: Link и Append между blend-файлами
keys: link, append, подключить файл, библиотека, library override, collection instance
desc: Переиспользование объектов и материалов из другого файла.
when: Нужен объект или материал из чужого .blend.
src: https://docs.blender.org/manual/en/latest/files/linked_libraries/link_append.html (CC BY-SA 4.0)
steps:
1. File → Link… — ссылка: изменения источника придут при перезагрузке; не редактируется.
2. File → Append… — копия без связи.
3. Link: цепь в Outliner.
4. Instance Collections вкл.: коллекция — один двигаемый объект; выкл. — виден состав, доступны Library Overrides.
5. Active Collection — куда добавить, иначе в «Linked Data»/«Appended Data». Blend можно перетащить в окно.
errors:
- Двигать Link-объект: заблокирован.
- Неиспользуемый linked-блок пропадает.
check:
- В Outliner виден источник.
- Объект редактируется или нет — как задумано.

### sobrat-fajl-pack-resources
name: Упаковка файла: Pack Resources
keys: pack resources, упаковать текстуры, отправить blend, unpack, потерялись текстуры
desc: Положить текстуры внутрь .blend и отправить один файл.
when: Передаёшь проект и не хочешь потерять текстуры.
src: https://docs.blender.org/manual/en/latest/files/blend/packed_data.html (CC BY-SA 4.0)
steps:
1. File → External Data → Pack Resources: файлы помечаются, запись при следующем сохранении.
2. Automatically Pack Resources держит всё упакованным; blend должен быть сохранён.
3. Один файл — значок коробки у пути.
4. Pack Linked Libraries упаковывает и библиотеки.
5. Unpack Resources: в текущую папку или оригинальное место, с перезаписью или без.
6. Видео из Sequence Editor и Movie Clips упаковать нельзя.
errors:
- Не сохранил файл: упаковки нет.
- Unpack с перезаписью затирает файлы.
check:
- Значок коробки у путей текстур.
- На другом ПК текстуры на месте.

### edinicy-masshtab-sceny
name: Единицы сцены: Unit System, Unit Scale
keys: единицы, unit scale, метры, миллиметры, imperial, metric, масштаб сцены, separate units
desc: Метрика, шкала и вывод единиц в сцене.
when: Модели получаются неправильного размера.
src: https://docs.blender.org/manual/en/latest/scene_layout/scene/properties.html (CC BY-SA 4.0)
steps:
1. Scene → Units → Unit System: None, Metric, Imperial.
2. Unit Scale меняет только показ в интерфейсе, физика его не учитывает.
3. Separate Units: 2m 28.5cm вместо 2.285m.
4. Length: Adaptive по величине или фикс Meters/Centimeters/Feet; Rotation: Degrees/Radians.
5. Метрика: mm = 0.001 м, cm = 0.01, km = 1000; имперская: inch = 0.0254 м, foot = 0.3048.
errors:
- Менять Unit Scale ради физики: она не учитывает.
- Импорт в cm в сцену в m без проверки размера.
check:
- Дверь в N-панели имеет реальный размер.
- Единицы одинаковы во всех полях.

### principled-sloi-i-thin-wall
name: Principled BSDF: слои, Coat, Sheen, Thin Wall
keys: coat, sheen, thin film, thin wall, лак, ткань пыль
desc: Слои Principled и когда включать Thin Wall.
when: Нужен лак, пыль на ткани или тонкая бумага.
src: https://docs.blender.org/manual/en/latest/render/shader_nodes/shader/principled.html (CC BY-SA 4.0)
steps:
1. База: смесь metal, diffuse, subsurface, transmission; сверху блик (specular).
2. Thin Film — радужный слой над metal, transmission, specular.
3. Coat — глянцевое покрытие над базой (лак).
4. Sheen — самый верхний слой: ворс или пыль на ткани.
5. Emission светит из-под Coat и Sheen.
6. Thin Wall: плита нулевой толщины — бумага, листья, стекло окна. В Eevee Thickness = 0, Thickness Mode = Slab.
errors:
- Thin Wall на объёмном объекте.
- Subsurface Radius/Scale/Method при Thin Wall не работают.
check:
- Лак даёт блик поверх базы.
- Бумага просвечивает, а не как объём.
