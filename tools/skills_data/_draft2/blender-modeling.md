# область: моделирование в Blender

### навигация-и-главные-клавиши
name: Навигация и главные клавиши
keys: навигация, горячие клавиши, как вращать вид, numpad, hotkeys, вьюпорт, orbit, pan, zoom
desc: Базовые клавиши Blender 4.x для движения по сцене и работы с объектами.
when: Только начал или забыл клавиши.
steps:
1. Вращение: средняя кнопка мыши; сдвиг: Shift+средняя; зум: колесо. Нет средней: Preferences → Input → Emulate 3 Button Mouse.
2. Виды: нумпад 1 спереди, 3 сбоку, 7 сверху, 5 перспектива/ортография, точка (.) — показать выделенное.
3. G двигать, R вращать, S масштаб; затем X/Y/Z ось и число.
4. Shift+A добавить, X удалить, Shift+D дублировать, Tab режим правки, Ctrl+Z отмена.
5. Нет нумпада: Preferences → Input → Emulate Numpad.
errors:
- Не знаешь про Ctrl+Z.
- Двигаешь G без оси: объект улетает в сторону.
check:
- Можешь поставить объект на точку 1.5 м по X клавишами G X 1.5.
- Вид сверху и сбоку переключаешь за секунду.

### режимы-и-выделение
name: Режимы и выделение
keys: режимы, edit mode, object mode, выделение, select, вершины рёбра грани, alt+click, loop select
desc: Object и Edit режимы, выделение вершин, рёбер, граней, петель.
when: Не понимаешь, почему не выделяется или не двигается.
steps:
1. Tab переключает Object и Edit Mode. В Edit цифры 1, 2, 3 — вершины, рёбра, грани.
2. A — выбрать всё, Alt+A — снять, Ctrl+I — инвертировать.
3. Alt+клик по ребру — выделить петлю; Ctrl+Alt+клик — кольцо рёбер.
4. B — рамка, C — круговое выделение; Shift+клик добавить; L — выделить связанное под курсором.
5. Alt+Z — рентген, чтобы выделять сквозь модель.
errors:
- Выделил только видимые грани: включи X-Ray (Alt+Z).
- Правишь в Object Mode: двигается весь объект.
check:
- Выделяешь петлю вокруг цилиндра одним Alt+кликом.
- Знаешь, в каком режиме находишься (заголовок окна).

### extrude-inset-bevel-основные-операции
name: Extrude, Inset, Bevel
keys: экструд, extrude, inset, bevel, фаска, выдавить, вдавить, e, i, ctrl b
desc: Основные операции формы: выдавить, вписать, скруглить.
when: Нужно набрать объём из куба.
steps:
1. Extrude: выдели грань, E, затем число (E 0.5 Enter). E Z — только вверх.
2. Inset: I, мышь или число; Individual (клавиша I повторно) — каждая грань отдельно.
3. Bevel рёбер: Ctrl+B, колесо мыши — число сегментов, число — ширина. Для вершин Ctrl+Shift+B.
4. Alt+E — меню Extrude: по нормалям, по отдельности.
5. Ctrl+R — Loop Cut, колесо — число петель, правая кнопка — отменить смещение.
errors:
- Extrude и отмена правой кнопкой: дубликат лежит на месте. Сделай Merge by Distance.
- Bevel без Clamp Overlap на мелких рёбрах: геометрия складывается.
check:
- Нет дубликатов вершин (Statistics → Vertices не вырос неожиданно).
- Ширина фаски задана числом, а не на глаз.

### loop-cut-и-knife-нож
name: Loop Cut и Knife
keys: loop cut, нож, knife, разрез, ctrl r, k, добавить петлю, режем сетку, bisect
desc: Добавление рёбер: Loop Cut для петель, Knife для произвольных разрезов.
when: Нужно больше геометрии для детали или отверстия.
steps:
1. Ctrl+R, наведи на ребро, колесо — число разрезов, клик, ещё клик без движения — оставить в центре.
2. После вставки в панели Adjust Last Operation: Number of Cuts, Smoothness, Factor.
3. Knife: K, кликай точки по грани, Enter подтвердить; C — ограничить углом; Z — резать сквозь (X-Ray).
4. Bisect: Mesh → Bisect, линия на виде — разрез плоскостью.
5. Slide: Ctrl+R, после разреза G G — скольжение по ребру.
errors:
- Loop Cut при выбранном объекте не в Edit Mode: ничего не режет.
- Нож через N-угольник: грязная сетка.
check:
- Новые рёбра идут петлями вокруг формы.
- Нет треугольников там, где можно квады.

### модификатор-mirror-и-симметрия
name: Mirror и симметрия
keys: mirror, зеркало, симметрия, половина модели, clipping, merge, мирор, симметричная модель
desc: Моделируй половину, вторая половина строится зеркально через Mirror.
when: Симметричный объект: телефон, автомобиль, стул.
steps:
1. Удали половину вершин по оси X (Edit Mode, выбрать, X → Vertices).
2. Modifiers → Add → Generate → Mirror, Axis X.
3. Включи Clipping: вершины на оси не уходят через центр. Merge — порог 0.001 м.
4. Origin объекта (центр) поставь на ось симметрии (Object → Set Origin → Origin to 3D Cursor).
5. Mirror Object — укажи пустышку, если ось не по центру объекта.
errors:
- Origin не на оси: зеркало сдвинуто, шов посередине.
- Clipping выключен: вершины через ось дают щель.
check:
- Нет шва по центру и вершин вне оси.
- Правка одной стороны сразу видна на другой.

### subdivision-surface-и-сглаживание
name: Subdivision Surface
keys: subdivision, subsurf, сглаживание, ctrl 1, уровни, crease, subsurf modifier, гладкая модель
desc: Сглаживание низкополигональной формы через Subdivision.
when: Нужны гладкие органические формы.
steps:
1. Modifiers → Generate → Subdivision Surface; быстрый: Ctrl+1 (Level 1), Ctrl+2, Ctrl+3.
2. Levels Viewport 1–2, Render 2–3 (каждый уровень умножает полигоны на 4).
3. Острые углы: Edge Crease — Shift+E и тяни к 1.0.
4. Или вокруг ребра добавь вторую петлю Loop Cut (поддерживающая петля).
5. Optimal Display включи, чтобы во viewport не рисовались лишние линии.
errors:
- Level 4 во viewport: тормоза. Держи 1–2.
- Много треугольников и N-угольников: складки на гладкой поверхности.
check:
- Поверхность без складок на свету.
- Острые рёбра остались острыми (crease или петли).

### модификатор-bevel-и-weighted-normal
name: Bevel и Weighted Normal
keys: bevel modifier, weighted normal, фаска, hard surface, блики на рёбрах, 0.002, width, segments
desc: Фаска по рёбрам и правильные нормали для чистых бликов на технике.
when: Hard-surface: корпус телефона, техника.
steps:
1. Add → Generate → Bevel: Width 0.0005–0.003 м (для модели в метрах), Segments 2–3, Limit Method Angle 30°.
2. В Bevel включи Harden Normals (вкладка Shading).
3. Add → Normals → Weighted Normal, Keep Sharp включён.
4. Shade Smooth на объекте (правый клик → Shade Smooth).
5. Размер фаски не больше 1/4 размера самой маленькой детали.
errors:
- Width слишком большой: детали «пухнут».
- Нет Shade Smooth: блики полосами.
check:
- Рёбра ловят тонкий светлый блик.
- Плоские грани без полос и пятен.

### модификаторы-solidify-array-boolean
name: Solidify, Array, Boolean
keys: solidify, array, boolean, толщина, повтор, вычитание, модификаторы, difference, union
desc: Три рабочих модификатора: толщина, повтор, вырезание.
when: Нужны стены, решётки, отверстия.
steps:
1. Solidify: Thickness 0.002–0.01 м, Offset −1 или 1, Even Thickness вкл.
2. Array: Count N, Relative Offset X 1.0 (впритык) или Constant Offset 0.05 м; Object Offset — для круга (Empty с поворотом 30°).
3. Boolean: Difference, объект-вычитатель; Solver Exact (точно) или Fast (быстро).
4. Boolean объект скрой (Display As Bounds/Wire), отверстие делай толще детали.
5. Порядок в стеке: Mirror, Boolean, Bevel, Subdivision, Weighted Normal.
errors:
- Boolean по не-манифолд сетке: дырки и артефакты.
- Apply до окончания работы: потеряешь правку.
check:
- Boolean-вырез чистый, без мусорных граней.
- Array замкнулся кругом без щели (Merge).

### shrinkwrap-и-привязка-к-поверхности
name: Shrinkwrap
keys: shrinkwrap, обтянуть, прилипнуть к поверхности, ретопология сетка, project, nearest surface
desc: Модификатор Shrinkwrap прижимает вершины к поверхности другого объекта.
when: Ретопология, одежда на теле, плоскость по рельефу.
steps:
1. Add → Deform → Shrinkwrap, Target — объект, на который ложится сетка.
2. Wrap Method: Nearest Surface Point для обтяжки, Project для проекции по оси.
3. Offset 0.001–0.005 м, чтобы сетка не залипала в поверхность.
4. Для ретопологии: включи Snap в Edit Mode (магнит) и Project Individual Elements.
5. После Apply сетка сохраняет форму цели.
errors:
- Target скрыт или лежит в другой позиции: сетка прыгает.
- Offset 0: z-fighting, мерцание.
check:
- Сетка повторяет поверхность без прыжков.
- Нет сквозных пересечений.

### топология-квады-петли-полюса
name: Топология: квады, петли, полюса
keys: топология, квады, edge flow, полюса, n-gon, треугольники, чистая сетка, 5 рёбер
desc: Правила чистой сетки: квады, потоки рёбер, где допустимы полюса.
when: Сетка кривая, плывёт при Subdivision.
steps:
1. Цель — четырёхугольники; треугольники и N-угольники допустимы только на плоских невидимых местах.
2. Рёбра идут вдоль формы (вокруг глаза, ручки, отверстия), без обрывов.
3. Полюс: вершина с 3 или 5+ рёбрами; ставь их на плоских участках, не на изгибах.
4. Для отверстия — круг из 8–16 рёбер, вокруг ещё 2–3 петли.
5. Выдели ошибки: Select → Select All by Trait → Faces by Sides (по количеству сторон).
errors:
- Полюс на выпуклой кривизне: складка при Subdivision.
- N-угольник на изгибе: поверхность морщится.
check:
- Режим Wireframe: рёбра идут чётко вокруг деталей.
- Нет N-угольников на кривых поверхностях.

### hard-surface-приёмы-для-техники
name: Hard-surface приёмы
keys: hard surface, техника, корпус, панели, вырезы, жёсткая поверхность, детали корпуса, щели панелей
desc: Моделирование жёстких объектов: корпус, панельные швы, технические детали.
when: Телефон, техника, дрон, корпус.
steps:
1. Блокинг: простыми примитивами по референсу, реальные размеры в метрах.
2. Панельные швы: Inset 0.0005–0.001 м и Extrude вглубь на −0.0005.
3. Вырезы: Boolean Difference или Knife, потом Merge by Distance.
4. Фаска Bevel 0.0003–0.001, 2–3 сегмента, Harden Normals.
5. Слои: деталь (кнопка, динамик) отдельным объектом с Parent к корпусу.
errors:
- Все детали одним мешем: правки только вручную.
- Шов шире 1 мм при масштабе телефона.
check:
- Размеры объекта совпадают с паспортом устройства.
- Крупным планом видны чистые фаски на всех гранях.

### моделирование-по-чертежам-и-референсам
name: Моделирование по референсам
keys: референс, чертёж, blueprint, reference image, orthographic, по фото, по чертежу, ортографические виды
desc: Загрузка чертежей и фото-референсов и моделирование поверх.
when: Нужно повторить реальный предмет.
steps:
1. Нумпад 1 (спереди), Add → Image → Reference, выбери чертёж; нумпад 3 — боковой вид.
2. Подгони масштаб: габарит на чертеже совпадает с реальным (например высота 15.6 см = 0.156 м).
3. Image: Opacity 0.4, Depth Back, ортографический вид (нумпад 5).
4. Моделируй половину с Mirror, сверяйся с видами спереди, сбоку и сверху.
5. Для фото: перспектива, Camera Match не включай — просто подгони по габаритам.
errors:
- Чертёж снят с перспективой: пропорции врут.
- Референс не по центру: Mirror уходит в сторону.
check:
- Силуэт модели совпадает с чертежом на 3 видах.
- Размер совпадает с паспортными габаритами.

### origin-и-pivot-точка
name: Origin и Pivot
keys: origin, pivot point, точка опоры, set origin, центр объекта, 3d cursor, вращение вокруг точки
desc: Где стоит ось объекта и вокруг чего он вращается.
when: Объект вращается не там, где нужно.
steps:
1. Origin виден как оранжевая точка. Смена: Object → Set Origin → Origin to Geometry / 3D Cursor / Center of Mass.
2. 3D-курсор: Shift+ПКМ, или Shift+C сбросить в центр; Shift+S → Cursor to Selected.
3. Pivot Point — переключатель в шапке вида: Median Point, 3D Cursor, Individual Origins.
4. Origin только позиция: Options → Affect Only → Origins (двигай не геометрию).
5. Для двери — Origin на петлю, для колеса — в центр оси.
errors:
- Origin в мировом центре: Array и Mirror идут не туда.
- Забыл вернуть Pivot на Median после работы.
check:
- Вращение R вокруг нужной точки.
- Дублирование объекта по Array идёт от Origin.

### привязки-snapping
name: Привязки (Snapping)
keys: snapping, привязка, магнит, snap to vertex, шаг, grid, ctrl, shift tab, точные размеры
desc: Включить магнит и точное перемещение по вершинам, граням, сетке.
when: Нужно ровно состыковать детали.
steps:
1. Включи Snap: Shift+Tab или значок магнита в шапке.
2. Snap To: Vertex (по вершинам), Edge, Face, Increment (шаг). Для сборки — Vertex.
3. Временная привязка: удерживай Ctrl во время G.
4. Snap With: Closest, Center, Active — от какой точки объекта привязывать.
5. Увеличь шаг: Increment 0.01 м, Ctrl+Shift точнее.
errors:
- Забыл выключить магнит: всё прыгает.
- Snap To Face без Align Rotation: объект лежит криво.
check:
- Детали стыкуются без щелей (проверь Dimensions).
- Вершины совпадают при Merge by Distance.

### нормали-и-shade-auto-smooth
name: Нормали и Shade Auto Smooth
keys: нормали, normals, shade smooth, auto smooth, shade auto smooth, чёрные пятна, вывернутые нормали, flat
desc: Сглаживание на объекте и правильное направление нормалей.
when: Пятна, полосы, чёрные грани на модели.
steps:
1. Shade Smooth (правый клик) для гладкой, Shade Flat для плоской.
2. Blender 4.1+: Object → Shade Auto Smooth, Angle 30° (острее — резкая грань, мягче — сглажено).
3. Включи Overlay → Face Orientation: синий снаружи, красный — вывернуто.
4. Исправить: Edit Mode → A → Shift+N (Recalculate Outside); Alt+N → Flip.
5. Overlay → Normals покажет стрелки нормалей.
errors:
- Smooth на кубе без фаски: градиентные тени.
- Отрицательный Scale на объекте: нормали вывернуты.
check:
- Face Orientation везде синий снаружи.
- Нет полос на плоских панелях.

### применение-масштаба-ctrl-a
name: Применение Scale (Ctrl+A)
keys: apply scale, ctrl a, применить масштаб, scale 1, трансформации, apply transform, модификаторы масштаб
desc: Обнулить Scale и Rotation, чтобы модификаторы и текстуры вели себя правильно.
when: После изменения размера объекта в Object Mode.
steps:
1. Выдели объект в Object Mode.
2. Ctrl+A → All Transforms, или Scale (минимум), Rotation.
3. N → Item: Scale должен быть 1.0 (по всем осям).
4. Если объект Linked Duplicate: сначала Make Single User, потом применяй.
5. Делай это до Bevel, Solidify, Array и до UV и запекания.
errors:
- Bevel на неприменённом Scale 0.01: фаска разной ширины по осям.
- Применён Scale при зеркальном отрицательном значении: нормали вывернуты (Shift+N).
check:
- Scale 1.0, Rotation 0 в панели Item.
- Dimensions показывают реальные размеры.

### чистка-сетки-merge-by-distance
name: Чистка сетки
keys: merge by distance, remove doubles, не-манифолд, non-manifold, дырки, чистка сетки, 3d print, дубликаты вершин
desc: Убрать дубли вершин, дыры, рёбра без граней.
when: Сетка глючит, не печатается, шейдинг рваный.
steps:
1. Edit Mode, A, M → By Distance (Merge by Distance), Distance 0.0001 м.
2. Select → Select All by Trait → Non Manifold (Shift+Ctrl+Alt+M): подсветит дыры.
3. Дыры закрывай F (две вершины) или Alt+F (Fill Hole).
4. Mesh → Clean Up → Delete Loose, Degenerate Dissolve.
5. Включи Statistics (Overlay → Statistics), следи за числами.
errors:
- Distance 0.1 на мелкой детали: сольёшь нужное.
- Закрыл дыру N-угольником и не заметил.
check:
- Non Manifold ничего не подсвечивает.
- Нет Loose Geometry.

### кривые-трубы-и-провода
name: Кривые, трубы, провода
keys: кривая, curve, bezier, труба, провод, кабель, bevel curve, профиль, path
desc: Трубы и провода из кривой с круглым профилем.
when: Провода, трубки, поручни, шланги.
steps:
1. Add → Curve → Bezier (или Path). Tab — править точки, E — продолжить кривую.
2. Object Data → Geometry → Bevel → Round, Depth 0.002–0.01 м.
3. Resolution Preview U 12, Bevel Resolution 4–6.
4. Профиль не круглый: Bevel → Object, выбери кривую-профиль.
5. Кабель по поверхности: Shrinkwrap на точки или Snap к поверхности.
6. Для моделирования телефона: Object → Convert → Mesh, когда форма готова.
errors:
- Tilt не настроен: профиль закручивается на изгибах.
- Resolution 64 на сотне кривых: тормоза.
check:
- Труба круглая в сечении, одинаковой толщины.
- Нет скрутки профиля на поворотах.

### текст-и-логотип-в-3d
name: Текст и логотип в 3D
keys: текст, 3d text, логотип, шрифт, extrude text, svg import, надпись, text object
desc: Создание 3D-текста и импорт логотипа из SVG.
when: Нужна надпись или логотип.
steps:
1. Add → Text, Tab — править буквы, Tab — выйти.
2. Object Data → Font: выбери шрифт (.ttf), Geometry → Extrude 0.01 м, Bevel Depth 0.001.
3. Логотип: File → Import → Scalable Vector Graphics (.svg), он станет кривыми.
4. Масштаб SVG: Dimensions, Ctrl+A → Scale; Extrude и Bevel в Geometry.
5. Convert → Mesh, Remesh, если нужен Boolean или UV.
errors:
- SVG огромный или крошечный: Dimensions проверь.
- Шрифт без лицензии для коммерции.
check:
- Логотип нужного размера, без зазубренных краёв.
- Нет пересекающихся путей в SVG.

### скульптинг-основы-и-ремеш
name: Скульптинг и ремеш
keys: sculpt, скульптинг, remesh, dyntopo, multires, лепка, voxel remesh, кисть
desc: Базовая лепка: кисти, Voxel Remesh, Multiresolution.
when: Органическая форма: ткань, камень, лицо.
steps:
1. Workspace Sculpting. Кисти: Draw, Clay Strips, Smooth (Shift), Grab (G), Inflate.
2. Размер кисти F, сила Shift+F.
3. Ctrl+R (в Sculpt) — Voxel Remesh, Voxel Size 0.005–0.02 м, чем меньше, тем больше деталей.
4. Для мелких деталей — Multires: Subdivide, Levels до 4–5, потом Apply Base.
5. Симметрия: X-кнопка в шапке.
errors:
- Voxel Size 0.0005: миллионы полигонов, зависание.
- Лепка без базовой формы: крупные формы потом не поправишь.
check:
- Полигоны под контролем (Statistics).
- Форма гладкая без бугров от кисти.

### ретопология
name: Ретопология
keys: ретопология, retopology, низкополигональная, retopo, quad draw, snap to face, низкополи
desc: Построение чистой лёгкой сетки поверх тяжёлой скульптурной модели.
when: Модель после лепки слишком тяжёлая и грязная.
steps:
1. Включи Snap: Snap To Face (Project Individual Elements); Overlay → Retopology.
2. Add → Plane, Tab, Extrude/Subdivide от грани, вершины липнут к скульпту.
3. Shrinkwrap модификатор Nearest Surface Point и Offset 0.001.
4. Сетка по потокам: вокруг глаз, рта, суставов — петли.
5. Если есть Quad Remesh (Quadriflow): Object → Quad Remesh, Target Faces 2000–5000; потом поправь.
errors:
- Ретопо внутри скульпта: Offset не задан.
- Без петель на изгибах: анимация ломается.
check:
- Полигонов на порядок меньше, форма та же.
- Нет треугольников на изгибах.

### uv-развёртка-швы-и-упаковка
name: UV: швы и упаковка
keys: uv unwrap, швы, seams, smart uv project, pack islands, texel density, развёртка, uv editor
desc: Развёртка: где резать швы, как упаковать и держать одинаковую плотность.
when: Нужна текстура или запекание.
steps:
1. Edit Mode, выбери рёбра, Ctrl+E → Mark Seam; швы в скрытых местах (низ, внутренний угол).
2. A, затем U → Unwrap (для органики) или Smart UV Project (Angle 66°, Island Margin 0.02).
3. В UV Editor: A, затем UV → Pack Islands, Margin 0.01–0.02.
4. Texel density: Average Islands Scale (UV → Average Islands Scale) для одинаковой плотности.
5. Включи UV Checker (шахматка) и проверь: квадраты одинаковые.
errors:
- Швы на видимом лице: на текстуре видно разрез.
- Острова вплотную: просачивание цвета при мипмапе.
check:
- Шахматка равномерная, без растяжения.
- Все острова внутри квадрата 0–1.

### запекание-нормалей-high-to-low
name: Запекание нормалей
keys: bake, запекание, normal map, high poly, low poly, cage, bake normals, ambient occlusion
desc: Перенос детали с тяжёлой модели на лёгкую через карту нормалей.
when: Модель для игры или Unreal, нужна деталь без полигонов.
steps:
1. Подготовь low с UV и high поверх на той же позиции; Apply Scale обоим.
2. Material для low: добавь Image Texture, создай New Image 2048 × 2048, 32 бита Float для нормалей.
3. Render Engine Cycles, Bake: Type Normal, включи Selected to Active, Cage Extrusion 0.01–0.02 м.
4. Выдели high, потом low (active), жми Bake.
5. Подключи картину через Normal Map node (Non-Color), Strength 1.0, и сохрани PNG.
errors:
- Image в sRGB: нормали неправильные.
- Extrusion мал: пятна и дыры на запекании.
check:
- Карта нормалей фиолетово-голубая, без чёрных дыр.
- На low видна форма high при повороте света.

### geometry-nodes-основы
name: Geometry Nodes: основы
keys: geometry nodes, ноды геометрии, procedural, nodes, group input, set position, instance on points
desc: Первые шаги в Geometry Nodes: модификатор, входы, ноды.
when: Нужна процедурная модель или повтор объектов.
steps:
1. Workspace Geometry Nodes, New на объекте (Modifier Geometry Nodes).
2. Group Input, Group Output; между ними ноды: Transform Geometry, Set Position, Mesh Primitive.
3. Параметры выводи наружу: тяни сокет в Group Input, они появятся в панели модификатора.
4. Instance on Points: точки ← Distribute Points on Faces → Instance on Points.
5. Realize Instances, когда нужно применить как сетку.
errors:
- Забыл Realize Instances: Boolean и UV не работают.
- Много нод без Frame и подписей: потом не разобраться.
check:
- Изменение параметра в модификаторе обновляет модель.
- Нет красных (ошибочных) нод.

### рассеивание-объектов-geometry-nodes
name: Рассеивание объектов
keys: scatter, рассеивание, трава, камни, distribute points, instances, random rotation, density
desc: Рассыпать камни, траву, листья по поверхности через Geometry Nodes.
when: Нужно много однотипных объектов на поверхности.
steps:
1. Distribute Points on Faces: Density 50–500 (в метрах), Seed разные.
2. Instance on Points: Instance — Collection Info (коллекция с 3–5 вариантами, Separate Children и Pick Instance).
3. Rotation: Random Value Vector в Rotation (Z 0–360°), Scale: Random 0.7–1.3.
4. Маска: Vertex Group или Weight Paint для зон.
5. Для оптимизации Density 20 % на viewport, 100 % в рендере.
errors:
- Одинаковый поворот: видна копипаста.
- Без Apply Scale на источнике: размер инстансов разный.
check:
- Три или больше вариантов объекта в сцене.
- Нет пересечений между инстансами (Distance Min).

### коллекции-и-порядок-в-сцене
name: Коллекции и порядок
keys: коллекции, outliner, порядок в сцене, именование, collections, организация, hide, слои
desc: Как называть объекты и раскладывать по коллекциям.
when: Сцена разрослась и в ней не найти нужное.
steps:
1. M в Object Mode → New Collection: Geo, Lights, Cameras, Refs.
2. Имена: Sofa_Main, Sofa_Cushion_L, без «Cube.001» и «Cube.034».
3. Модификаторы сохрани на объекте, но порядок в стеке подпиши.
4. Скрыть: H (viewport), глаз — hide, камера в Outliner — отключить рендер.
5. Parent: Ctrl+P, Object, для составных объектов.
errors:
- «Cube.001» повсюду.
- Всё в одной Collection.
check:
- Любой объект находится по имени.
- В Outliner нет пустых и забытых объектов.

### инстансы-и-linked-duplicate
name: Инстансы и Linked Duplicate
keys: linked duplicate, alt+d, instance, связанная копия, collection instance, ссылки, make single user, дубликат
desc: Дубликаты, которые делят одну сетку — правишь один, меняются все.
when: Много одинаковых объектов: стулья, болты, окна.
steps:
1. Alt+D — Linked Duplicate: общая сетка, правка одного меняет все.
2. Shift+D — независимая копия.
3. Make Single User (F4 или Object → Relations): оторвать от общей сетки.
4. Collection Instance: Add → Collection Instance, правишь коллекцию — меняются все экземпляры.
5. Для рендера и экспорта Linked Duplicate экономит память.
errors:
- Alt+D и Edit Mode с Mirror: ожидали независимость.
- Модификатор Array на копиях: надо одинаковые настройки.
check:
- В Outliner копии имеют одну Mesh Data.
- Память не растёт с количеством копий.

### импорт-и-экспорт-fbx-gltf-obj-usd
name: Импорт и экспорт форматов
keys: fbx, gltf, glb, obj, usd, export, import, экспорт модели, форматы, unreal, unity
desc: Какой формат выбрать и какие галки ставить при экспорте.
when: Передача модели в Unreal, Unity, веб, другой софт.
steps:
1. FBX — игры и Unreal: File → Export → FBX, Scale 1.0, Apply Scalings FBX All, Selected Objects.
2. glTF/GLB — веб и AR: Format glTF Binary (.glb), Apply Modifiers включить, Material PBR.
3. OBJ — простая геометрия и UV, без анимации: Export Materials, Triangulate по желанию.
4. USD — pipeline и Apple (Reality, Vision): File → Export → USD.
5. Перед экспортом: Ctrl+A → Scale, Shift+N нормали, Origin правильный.
errors:
- Applied scale не проверен: объект в Unreal огромный.
- Export All вместо Selected: уехали лишние объекты.
check:
- Импорт файла назад в чистый Blender: размер и материалы целы.
- Размер файла адекватный (десятки Мб для сцены).

### оптимизация-полигонов-decimate
name: Оптимизация полигонов
keys: decimate, оптимизация, low poly, уменьшить полигоны, статистика, lod, вес модели, тяжёлая модель
desc: Сократить число полигонов без потери формы.
when: Модель слишком тяжёлая для игры или превью.
steps:
1. Overlay → Statistics: смотри Triangles. Мобильный: 10–50 тыс., ПК-ассет 20–100 тыс.
2. Modifiers → Generate → Decimate: Collapse, Ratio 0.5 → вдвое меньше.
3. Planar Decimate (Dissolve): Angle Limit 5° — плоские поверхности объединяются.
4. Сложные детали выделяй Vertex Group и ставь в Decimate.
5. Для LOD: копия с Ratio 0.5 и 0.25.
errors:
- Decimate на модели с UV: растяжение текстуры.
- Ratio 0.1 для органики: рваные формы.
check:
- Силуэт совпадает с оригиналом при 50% полигонов.
- UV и нормали целы.

### проверка-модели-перед-сдачей
name: Проверка модели перед сдачей
keys: чек-лист, проверка модели, сдача, финал, перед экспортом, qa модели, готова ли модель
desc: Короткий список проверок перед отправкой модели заказчику.
when: Модель закончена, нужно сдавать.
steps:
1. N → Item: Scale 1.0, Rotation 0, размеры (Dimensions) совпадают с реальными.
2. Edit Mode: Non Manifold ничего не показывает, Merge by Distance сделан.
3. Face Orientation: везде синий; Shade Smooth/Auto Smooth стоит.
4. Имена и коллекции: никаких Cube.001; материалы названы.
5. UV в 0–1, текстуры упакованы (File → External Data → Pack Resources) или лежат рядом.
errors:
- Остались невидимые и скрытые объекты.
- Применены не все модификаторы там, где нужно.
check:
- Экспорт в нужный формат и импорт обратно без ошибок.
- Тестовый рендер без чёрных граней.

### аддоны-looptools-node-wrangler-extra-objects
name: Аддоны из коробки
keys: аддон, addon, looptools, node wrangler, extra objects, расширения, preferences, extensions
desc: Три бесплатных аддона для быстрой работы: LoopTools, Node Wrangler, Extra Objects.
when: Хочешь ускорить моделирование и материалы.
steps:
1. Edit → Preferences → Get Extensions (Blender 4.2+) или Add-ons: найди нужный и включи.
2. LoopTools: Edit Mode, правый клик → LoopTools: Circle, Space, Flatten, Bridge, Relax.
3. Node Wrangler: Ctrl+Shift+клик — подключить Viewer; Ctrl+T — набор текстур.
4. Extra Objects: Add → Mesh → дополнительные: шестерни, трубы, диамант.
5. Не включай десятки аддонов: тормозит запуск.
errors:
- Аддон не отображается: поищи в разделе Extensions или Legacy.
- Устаревший аддон под Blender 2.x.
check:
- LoopTools виден в правом клике Edit Mode.
- Node Wrangler добавляет Ctrl+T в Shader Editor.

### моделирование-телефона-для-ролика
name: Телефон для ролика
keys: модель телефона, смартфон, 3d телефон, iphone модель, камера телефона, корпус, обзор в 3d
desc: Моделирование смартфона для обзорного ролика по размерам из паспорта.
when: Нужен 3D-телефон для заставки, сравнения или рекламы.
steps:
1. Габариты из паспорта (например 147.6 × 71.6 × 7.8 мм = 0.1476 × 0.0716 × 0.0078 м).
2. Блокинг: Cube, Dimensions по паспорту, Bevel радиус углов 8–10 мм.
3. Рамка: Inset 0.0005 м, Extrude вглубь; экран отдельным объектом.
4. Блок камер: Cylinders (линзы), Bevel 0.0003, стекло Transmission, кольцо Metallic.
5. Материалы: титан Metallic 1.0, Roughness 0.3, стекло Roughness 0.05; экран Emission картинкой.
errors:
- Модель без фаски: блики плоские.
- Угол скругления на глаз: узнаваемость теряется.
check:
- Габариты равны паспортным.
- Крупный план камер: видны кольца и блики линз.

### пропорциональное-редактирование
name: Пропорциональное редактирование
keys: proportional editing, мягкое выделение, клавиша o, falloff, плавно двигать, радиус влияния, мягкая правка
desc: Правка с затуханием: соседние вершины следуют плавно, форма не ломается.
when: Нужно плавно изогнуть или сдвинуть часть сетки.
steps:
1. В Edit Mode нажми O (включить Proportional Editing).
2. Выдели вершину или грань, G, колесо мыши меняет радиус круга влияния.
3. Falloff: Smooth для органики, Sharp для острых бугров, Linear для ровной ямы (меню в шапке).
4. Connected Only (Alt+O) — влияют только связанные вершины, не соседние части модели.
5. Радиус держи не больше размера нужной зоны; отключи O, когда закончил.
errors:
- Забыл выключить O: следующая правка тянет пол-модели.
- Без Connected Only двигаются соседние детали.
check:
- Изгиб плавный, без острых ступеней.
- Соседние части модели на месте.

### bridge-edge-loops-и-grid-fill
name: Bridge Edge Loops и Grid Fill
keys: bridge edge loops, grid fill, соединить петли, залить дыру, f, fill, дырка квадами, мост
desc: Соединить две петли мостом и закрыть дыру ровной квадратной сеткой.
when: Нужно соединить два отверстия или закрыть круг без треугольников.
steps:
1. Выдели две петли рёбер (Alt+клик), правый клик → Bridge Edge Loops (или Edge → Bridge Edge Loops).
2. В Adjust Last Operation: Number of Cuts, Twist при перекрученной связи.
3. Дыра: выдели её край, Face → Grid Fill, Span подбери так, чтобы вышли ровные квады.
4. Чётное число рёбер на петле — условие для Grid Fill; нечётное — добавь одно ребро.
5. F даёт N-угольник — для Subdivision используй Grid Fill.
errors:
- Разное число рёбер на двух петлях: мост перекошен.
- F на круге с 32 рёбрами: N-угольник и складки.
check:
- Сетка моста идёт ровными четырёхугольниками.
- Face Orientation: синий по всей поверхности.

### spin-и-screw-токарные-формы
name: Spin и Screw
keys: spin, screw, токарная форма, ваза, бокал, вращение профиля, тело вращения
desc: Круглые предметы из профиля вращением: бокалы, вазы, плафоны, ножки.
when: Нужен предмет с круглым сечением.
steps:
1. Нумпад 1: нарисуй профиль половиной силуэта из вершин и рёбер (Add → Plane, удали лишнее).
2. Профиль стоит на оси Z, касается оси вращения (X=0).
3. Edit Mode, всё выделено: Mesh → Extrude → Spin; Steps 32, Angle 360°, ось Z.
4. Merge by Distance сшивает шов; нормали Shift+N.
5. Или Modifier Screw: Angle 360°, Steps 32, Axis Z, для спиралей меняй Screw (высота шага).
errors:
- Профиль не на оси: в центре дыра.
- Steps 8: многоугольник, а не круг.
check:
- Силуэт круглый, без шва по линии.
- Центр без дыры и лишних вершин.
