# область: моделирование в Blender

### blender-навигация-на-mac
name: Навигация в Blender на Mac
keys: навигация, трекпад, emulate numpad, 3 button mouse, орбита, view, как крутить сцену
desc: Удобно вращать, двигать и приближать вид на MacBook без мыши.
when: Только начал в Blender, трекпад или мышь без средней кнопки.
steps:
1. Edit → Preferences → Input: включи Emulate Numpad (цифры верхнего ряда = Numpad) и при необходимости Emulate 3 Button Mouse.
2. Трекпад: два пальца — вращение, Shift + два пальца — сдвиг, Ctrl + два пальца или щипок — зум.
3. С Emulate 3 Button: Option+ЛКМ — орбита, Shift+Option+ЛКМ — сдвиг, Ctrl+Option+ЛКМ — зум.
4. Виды: 1 — спереди, 3 — сбоку, 7 — сверху, Ctrl+1/3/7 — с обратной стороны; 5 — перспектива/ортогональный.
5. View → Frame Selected вернёт выделенное в центр.
errors:
- Цифры не работают: не включён Emulate Numpad — включи в Input.
- Потерялся в пустоте: View → Frame All (Home).
check:
- Виды спереди/сверху переключаются цифрами, вращение плавное.

### blender-клавиши-g-r-s
name: Базовые клавиши G, R, S и оси
keys: g r s, переместить, повернуть, масштаб, ось x y z, трансформ, точное значение
desc: Быстро двигать, вращать и масштабировать объекты по осям и точным числам.
when: Любое перемещение объектов и элементов меша.
steps:
1. Выдели объект ЛКМ, нажми G (move), R (rotate) или S (scale), двигай мышью, ЛКМ — подтвердить, Esc — отмена.
2. После клавиши жми X, Y или Z — движение только по оси; Shift+X — по всем, кроме X.
3. Вводи число сразу: G, X, 0.5, Return — сдвиг на 0.5 м; R, Z, 90 — поворот на 90°.
4. Tab переключает Object Mode и Edit Mode; A — выделить всё, Option+A — снять выделение.
5. Shift+D — дубликат, X или Delete — удалить, Cmd+Z — отмена.
errors:
- Объект «улетел»: Esc до подтверждения или Cmd+Z.
- Масштаб ломает пропорции: после S вводи одно число для всех осей, а не ось.
check:
- G, X, 1, Return сдвигает ровно на 1 м вдоль X (видно в N-панели).

### blender-режим-редактирования
name: Edit Mode: вершины, рёбра, грани
keys: edit mode, vertex, edge, face, выделение, select, tab, меш
desc: Править форму меша на уровне вершин, рёбер и граней.
when: Нужно изменить форму объекта, а не просто двигать его целиком.
steps:
1. Выбери объект, Tab — вход в Edit Mode.
2. Режимы выделения: 1 — вершины, 2 — рёбра, 3 — грани (верхний ряд клавиш).
3. Shift+ЛКМ добавляет к выделению, B — рамка, C — выделение кистью, Option+ЛКМ по ребру — петля рёбер.
4. Ctrl+I — инвертировать выделение, H — скрыть, Option+H — показать.
5. Mesh → Clean Up → Merge by Distance сливает дубли вершин.
6. Tab — выход; правки применяются.
errors:
- Выделяются только видимые элементы: включи X-Ray (Option+Z), чтобы выбрать насквозь.
- Дубли вершин и странные тени: Merge by Distance (M → By Distance).
check:
- Статистика (Overlays → Statistics) показывает выбранные вершины/грани.

### blender-extrude-inset-bevel-loop-cut
name: Extrude, Inset, Bevel, Loop Cut
keys: extrude, inset, bevel, loop cut, выдавливание, фаска, добавить петлю, e i ctrl+b ctrl+r
desc: Четыре главных инструмента, из которых собирается большинство форм.
when: Строишь форму из куба или плоскости в Edit Mode.
steps:
1. Extrude: выдели грань, E, потяни или введи число (E, 0.02, Return); по оси — E, Z.
2. Inset: выдели грань, I, ввод ширины (0.01); Shift+I — Inset по каждой грани отдельно: нужно I, затем клавиша I.
3. Bevel: выдели рёбра, Ctrl+B, колесо или Shift — число сегментов; ширина 0.002–0.005 м даёт блик на краю.
4. Loop Cut: Ctrl+R, наведи на ребро, колесо — число петель, ЛКМ — потом ПКМ, чтобы зафиксировать посередине.
5. Cmd+Z, если «улетело»; подстраивай в панели Adjust Last Operation.
errors:
- Extrude создаёт лишнюю грань внутри: после выдавливания жми Esc/ПКМ, не двигая — удали или смёрджи.
- Bevel не виден: ширина слишком мала — подними или уменьши Segments.
check:
- У куба скруглённые края ловят блик; Loop Cut идёт ровной петлёй.

### blender-модификатор-mirror
name: Mirror — симметричное моделирование
keys: mirror, зеркало, симметрия, modifier, clipping, bisect
desc: Моделируешь половину, вторая достраивается сама.
when: Предмет симметричен: телефон, машина, лицо, мебель.
steps:
1. Выдели объект, Properties → Modifiers (гаечный ключ) → Add Modifier → Generate → Mirror.
2. Origin объекта поставь на ось симметрии (Object → Set Origin → Origin to 3D Cursor).
3. Включи Bisect X и Flip X, чтобы срезать лишнее с другой стороны; Clipping — вершины на оси не уходят за неё.
4. Удали половину граней по центру, работай в Edit Mode, а вторая половина повторяет.
5. Перед экспортом: Ctrl/Cmd+A → ... либо в меню модификатора Apply.
errors:
- Шов посередине: включи Clipping и Merge, подвинь вершины к оси.
- Зеркалит не туда: ось выбирается в Axis (X/Y/Z), origin не на центре.
check:
- Правка слева мгновенно видна справа, посередине нет щели.

### blender-subdivision-surface
name: Subdivision Surface — сглаживание формы
keys: subdivision, subsurf, ctrl+1, сглаживание, level viewport, render, crease
desc: Грубый меш превращается в гладкую плавную поверхность.
when: Нужна органичная форма без видимых граней.
steps:
1. Add Modifier → Generate → Subdivision Surface, или Cmd+1 (уровень 1), Cmd+2 (уровень 2).
2. Level Viewport 1–2 для работы, Render 2–3 для финала.
3. Острые края держи поддерживающими петлями (Ctrl+R) близко к ребру, либо Shift+E — Crease.
4. Поверх включи Shade Smooth (ПКМ по объекту).
5. Модификатор Subdivision ставь после Mirror/Bevel, но до Boolean не нужен.
errors:
- Форма «сдулась»: нет поддерживающих петель — добавь рядом с краями.
- Тормоза: большой Level Viewport — оставь 1.
check:
- Куб с петлями у краёв даёт закруглённый, но чёткий объект.

### blender-модификатор-bevel
name: Модификатор Bevel для фасок
keys: bevel modifier, фаска, закругление краёв, limit method, angle, weight, harden normals
desc: Закруглённые края без ручной правки меша.
when: Хард-сёрфейс: корпус, мебель, любой жёсткий предмет.
steps:
1. Add Modifier → Generate → Bevel.
2. Limit Method → Angle (30°): фаски только на острых рёбрах.
3. Width 0.001–0.005 м, Segments 2–3.
4. Включи Shade Smooth и Harden Normals (в Shading, нужен Auto Smooth в старых версиях; в 4.1+ — Smooth by Angle).
5. Для выборочных краёв: Limit Method → Weight, в Edit Mode Shift+E (вес Bevel) на нужных рёбрах.
errors:
- Грязные тени на фасках: включи Shade Smooth и Harden Normals.
- Фаска разной ширины: сначала примени масштаб (Cmd+A → Scale).
check:
- Края ловят тонкий блик, объект не выглядит «кубом из CG».

### blender-модификатор-solidify
name: Solidify — толщина для плоскости
keys: solidify, толщина, thickness, оболочка, стена, стекло
desc: Плоскости превращаются в тело с толщиной.
when: Листы, стёкла, панели, стены, чашки из плоскостей.
steps:
1. Add Modifier → Generate → Solidify.
2. Thickness: стекло 0.004 м, стена 0.1–0.2 м, дверь 0.04 м.
3. Offset: -1 внутрь, 0 по центру, +1 наружу.
4. Check Even Thickness включить для ровных углов.
5. Нормали должны смотреть наружу: Mesh → Normals → Recalculate Outside (Shift+N).
errors:
- Толщина в другую сторону: смени Offset или инвертируй нормали.
- Углы утолщаются странно: включи Even Thickness.
check:
- Видна ровная толщина у края плоскости в любом ракурсе.

### blender-модификатор-array
name: Array — повторение объектов
keys: array, массив, повтор, relative offset, constant offset, object offset, curve
desc: Копии в ряд с равным шагом: ограда, ступени, клавиши, плитка.
when: Много одинаковых элементов в ряд или по кривой.
steps:
1. Add Modifier → Generate → Array, Count — количество.
2. Relative Offset X=1.0 — вплотную; 1.1 — зазор 10%.
3. Для точного шага включи Constant Offset: Distance X 0.6 м.
4. Для кольца: Object Offset → пустышка Empty (Add → Empty), поверни её на 360°/N.
5. Fit Type → Fit Curve — повтор по кривой; Merge склеит стыки.
errors:
- Копии наезжают: Relative Offset 1.0 и размеры не применены (Cmd+A → Scale).
- Хочу править каждую копию: Apply модификатор.
check:
- Ряд из N одинаковых элементов с равным шагом.

### blender-модификатор-boolean
name: Boolean и чистка после него
keys: boolean, вырез, difference, union, intersect, exact, fast, bool tool
desc: Вырезать отверстия, объединять и пересекать формы.
when: Окна, порты, отверстия, сложные срезы.
steps:
1. Создай объект-резак (куб), Display As → Wire.
2. На основном объекте Add Modifier → Generate → Boolean, Operation Difference, Object — резак.
3. Solver Exact для чистоты, Fast — для быстрого превью.
4. Примени модификатор (Apply), удали резак.
5. Чистка: Edit Mode, Mesh → Clean Up → Merge by Distance, затем Select → Select All by Trait → Faces by Sides >4 и дочисти n-угольники вручную.
errors:
- Дыры и странные тени: нормали развёрнуты — Shift+N.
- Вырез не работает: у резака есть дыры; сделай его замкнутым.
check:
- Отверстие чистое, нет нестыкующихся граней вокруг; кромку можно фаской.

### blender-моделирование-по-референсу
name: Моделирование по референсу и чертежу
keys: reference, референс, blueprint, чертёж, background image, ортографические виды
desc: Точная форма по картинке, совпадающая с размерами.
when: Делаешь телефон, машину, мебель по фото или чертежу.
steps:
1. Add → Image → Reference, выбери картинку.
2. Перейди в ортовид (1 — спереди, 3 — сбоку), перемести и масштабируй картинку: известный размер совпадает с метрами (например 0.1467 м высота).
3. Opacity в Properties → Object Data (Empty) → 0.4 и Depth → Back.
4. Блокируй выбор: в Outliner отключи стрелку выбора для референса.
5. Обводи форму вершинами и добавляй Mirror.
6. Для двух видов ставь картинки перпендикулярно.
errors:
- Пропорции плывут: фото с перспективы — бери ортогональные виды или чертёж.
- Референс мешает: уменьши Opacity и спрячь его перед рендером.
check:
- Контур модели совпадает с чертежом в ортовидах 1/3/7.

### blender-правильная-топология
name: Правильная топология: квады и поддерживающие рёбра
keys: топология, quads, n-gon, tris, edge flow, support loops, чистая сетка
desc: Аккуратная сетка, которая хорошо сглаживается и анимируется.
when: Модель будет сглаживаться, деформироваться или идти в скульпт.
steps:
1. Держи четырёхугольники (quads), n-угольники (5+ сторон) убирай там, где поверхность изгибается.
2. Рёбра идут по форме, а не поперёк (edge flow).
3. Полюса (вершины с 3 или 5 рёбрами) — на плоских местах, не на изгибах.
4. Поддерживающие петли (Ctrl+R) ставь близко к краям для острых углов под Subdivision.
5. Проверка: Overlays → Statistics, режим Face Orientation и Select → Select All by Trait → Faces by Sides.
errors:
- Складки при сглаживании: n-угольники или треугольники на изгибе — перестрой в квады (Ctrl+E).
- Плотная сетка в плоском: Dissolve Edges (Ctrl+X).
check:
- Subdivision не даёт перекосов, блики идут плавно.

### blender-сглаживание-и-нормали
name: Shade Smooth, Auto Smooth, нормали
keys: shade smooth, auto smooth, нормали, smooth by angle, recalculate normals, face orientation
desc: Убрать граненость на гладких поверхностях и починить тёмные пятна.
when: Объект выглядит гранёным или в тенях пятна.
steps:
1. ПКМ по объекту → Shade Smooth (в Blender 4.1+ Object → Shade Auto Smooth/Smooth by Angle, 30°).
2. Нормали наружу: Edit Mode, A, Shift+N (Recalculate Outside).
3. Проверка: Overlays → Face Orientation — синий снаружи, красный внутри.
4. Развёрнутые отдельные грани: Mesh → Normals → Flip.
5. В Blender 4.1+ Auto Smooth заменён на модификатор Smooth by Angle (Object → Shade Auto Smooth).
errors:
- Пятна и чёрные полосы: нормали смотрят внутрь — Shift+N.
- Крупные грани «ломаются»: добавь Bevel или поддерживающие петли.
check:
- Overlay Face Orientation — всё синее; блики плавные.

### blender-origin-и-pivot
name: Origin и Pivot Point
keys: origin, pivot, точка вращения, 3d cursor, set origin, transform pivot
desc: Управлять точкой, вокруг которой вращается и масштабируется объект.
when: Дверь вращается не вокруг петли, масштаб «уезжает».
steps:
1. Object Mode: Object → Set Origin → Origin to 3D Cursor / Origin to Geometry.
2. 3D-курсор: Shift+ПКМ ставит курсор, Shift+C возвращает его в центр.
3. Edit Mode: выдели вершину → Shift+S → Cursor to Selected, затем Set Origin.
4. Pivot Point (меню наверху вьюпорта, клавиша точка): Median Point, Individual Origins, 3D Cursor.
5. Для вращения двери — origin на петлю.
errors:
- Объект вращается вокруг центра сцены: pivot не на нужной точке.
- Origin поплыл после Apply: проверь Set Origin и применение трансформаций.
check:
- Дверь поворачивается вокруг петли, колесо — вокруг оси.

### blender-привязки-snapping
name: Snapping — привязки
keys: snapping, привязка, magnet, snap to vertex, increment, grid, shift+tab
desc: Точно сажать объекты на вершины, рёбра и сетку.
when: Нужна точность стыков и выравнивания.
steps:
1. Включи магнит в шапке 3D-вьюпорта или Shift+Tab (временно: держи Ctrl при перетаскивании).
2. Snap To: Vertex, Edge, Face, Increment.
3. Для шага сетки — Increment, на 0.1 м или меньше.
4. Включи Snap With: Closest/Center; Align Rotation to Target для установки на поверхность.
5. Для точных значений вводи цифры: G, X, 0.05.
errors:
- Не цепляется: включён не тот Snap To или слишком далеко — выбери Vertex.
- Объект переехал в другую точку: Snap Base.
check:
- Куб встаёт ровно на вершину другого объекта.

### blender-точные-размеры-n-панель
name: Измерения и точные размеры (N-панель)
keys: размеры, dimensions, n панель, измерить, measure, масштаб в метрах, tool measure
desc: Задать и проверить размеры в метрах и миллиметрах.
when: Модель должна совпасть с реальным размером.
steps:
1. Включи N в 3D Viewport → вкладка Item → Dimensions X/Y/Z.
2. Scene Properties → Units: Unit System Metric, Unit Scale 1.0, Length — Millimeters или Meters.
3. Введи размеры: например 0.0715 м ширина.
4. Масштаб вводи только после Apply Scale (Cmd+A → Scale).
5. Ruler: Toolbar → Measure, перетащи линию; Overlays → Measurement (в Edit Mode) показывает длины рёбер.
errors:
- Размеры «не те»: масштаб не применён, Dimensions смешаны с Scale.
- Unit Scale не 1: размеры показываются неверно — верни 1.
check:
- В N-панели размер равен реальному; измерение линейкой совпадает.

### blender-коллекции-и-организация
name: Коллекции и организация сцены
keys: collections, коллекции, outliner, организация, hide, exclude, naming
desc: Порядок в сцене: группы, имена, видимость.
when: В сцене десятки объектов и всё перемешано.
steps:
1. Outliner → ПКМ → New Collection; M — переместить выделенное в коллекцию.
2. Имена с префиксом: wall_01, sofa_main, light_key.
3. Глазок скрывает во вьюпорте, камера — на рендере, Exclude (галочка) убирает полностью.
4. Цвет коллекции: ПКМ → Set Color Tag.
5. Link в другой файл: File → Link/Append для библиотеки моделей.
errors:
- Не видно на рендере: выключена иконка камеры в Outliner.
- Дубли объектов-данных: Outliner → Orphan Data → Purge.
check:
- Outliner читается за пять секунд, нужное находится по имени.

### blender-применение-масштаба
name: Apply Scale и трансформации
keys: apply scale, ctrl+a, применить масштаб, transform, rotation scale, неравномерный масштаб
desc: Сбросить масштаб и вращение в 1, чтобы модификаторы работали правильно.
when: После масштабирования объекта в Object Mode.
steps:
1. Выдели объект.
2. Cmd+A → All Transforms (или Scale).
3. Проверь в N-панели: Scale 1, 1, 1.
4. Для связанных копий (Alt+D) сперва Make Single User (Object → Relations).
5. Только потом ставь Bevel, Solidify, Array.
errors:
- Bevel/Solidify разной толщины по осям: масштаб не применён.
- Apply недоступен: объект с общей геометрией — Make Single User.
check:
- Scale 1,1,1, размеры в Dimensions заданы реальными.

### blender-uv-развёртка
name: UV-развёртка: швы, Unwrap, Smart UV
keys: uv, unwrap, seam, шов, smart uv project, checker, растяжение, uv editor
desc: Развернуть модель на плоскость для текстуры без растяжений.
when: Нужны картинные текстуры или запекание.
steps:
1. Рабочая область UV Editing; Edit Mode, выбери рёбра → Ctrl+E → Mark Seam (шов).
2. Выдели всё (A) → U → Unwrap; для простых форм — U → Smart UV Project.
3. Создай картинку в Image Editor: New → Generated Type → UV Grid (проверка растяжений).
4. Квадраты сетки должны быть ровными; плотность одинакова везде.
5. Pack: UV → Pack Islands.
errors:
- Растяжение: добавь швы в неприметных местах, повтори Unwrap.
- Швы заметны на текстуре: прячь их в углах и снизу.
check:
- Checker-текстура равномерная на всех гранях, острова не пересекаются.

### blender-текстурирование-картинкой
name: Текстурирование картинкой
keys: image texture, текстура, base color, normal map, roughness, pbr карта, poly haven
desc: Наложить фото-текстуру на модель с картой нормалей и шероховатости.
when: Есть PBR-набор текстур (дерево, бетон, ткань).
steps:
1. Shader Editor: Shift+A → Texture → Image Texture → открыть Base Color.
2. Roughness: Image Texture в режиме Non-Color → вход Roughness.
3. Normal: Image Texture Non-Color → Normal Map → Normal; Strength 1.
4. Mapping: Texture Coordinate → Mapping, Scale 1–5 для повтора.
5. Для UV-текстуры — выходы UV; для процедурной поверхности — Object или Generated.
errors:
- Нормали выглядят вогнутыми: карта OpenGL/DirectX не та — переверни зелёный канал.
- Текстура растянута: нет UV или плохой Mapping.
check:
- Поверхность показывает рельеф и корректный блик в Rendered.

### blender-процедурные-материалы
name: Процедурные материалы: Noise, ColorRamp, Bump
keys: procedural, noise texture, color ramp, bump, процедурная текстура, цвет, шум
desc: Материал без картинок, который не повторяется и не растягивается.
when: Нужна грязь, дерево, камень без внешних файлов.
steps:
1. Shift+A → Texture → Noise Texture, Scale 5–20, Detail 8.
2. Добавь Converter → Color Ramp, сузь диапазон и выбери два цвета.
3. Выход Color Ramp → Base Color Principled BSDF.
4. Для рельефа: Noise → Vector → Bump (Strength 0.2) → Normal.
5. Mix Shader / Mix Color с маской Noise добавит пятна.
errors:
- Всё слишком контрастно: сузь Color Ramp и снизь Fac.
- Шум на одном масштабе: добавь второй Noise с другим масштабом.
check:
- Поверхность неоднородна вблизи и издали, рельеф ловит свет.

### blender-запекание-текстур-bake
name: Запекание текстур (Bake)
keys: bake, запекание, cycles bake, normal map bake, ao, diffuse, high to low
desc: Перенести детали и свет в текстуры для Unreal или лёгких сцен.
when: Нужны карты нормалей, AO или цвет из сложного материала.
steps:
1. Render Engine → Cycles. Создай пустую Image Texture (2048×2048) в материале, выбери её ноду (не подключай).
2. Render Properties → Bake → Bake Type: Normal / Diffuse (только Color) / Roughness / AO.
3. Для high→low: Selected to Active включить, Cage Extrusion 0.02 м.
4. Нажми Bake, сохрани: Image → Save As (PNG / EXR).
5. Подключи запечённую картинку обратно в материал.
errors:
- Чёрный результат: нет UV или не выбрана нода с картинкой.
- Швы на карте нормалей: подними Margin и проверь Cage.
check:
- Низкополигональная модель выглядит как высокополигональная.

### blender-hard-surface-телефон
name: Hard surface: корпус телефона по размерам
keys: hard surface, телефон, корпус, смартфон, phone model, iphone, размеры, скругления
desc: Реалистичный корпус смартфона с точными размерами и скруглёнными краями.
when: Делаешь модель телефона для рендера или обзора.
steps:
1. Найди размеры производителя (например высота 0.1466 м, ширина 0.0715 м, толщина 0.0078 м); Unit Scale 1, метры.
2. Куб, примени размеры в N-панели Dimensions, потом Cmd+A → Scale.
3. Добавь Bevel (0.006 м, 4 сегмента); скруглённые углы — Vertex Bevel (Ctrl+Shift+B) в Edit Mode.
4. Вырез под экран: Inset (I) на передней грани, Extrude внутрь на −0.0005 м.
5. Камера: Cylinder + Boolean; кнопки — маленькие Extrude с Bevel.
6. Subdivision не нужен: держи Bevel + Smooth by Angle.
errors:
- Края «пластилиновые»: слишком высокий Bevel или нет Harden Normals.
- Размеры не сходятся: масштаб не применён — Cmd+A.
check:
- Габариты в N-панели совпадают с паспортными; края ловят тонкий блик.

### blender-простое-здание
name: Простое здание: стены, окна, крыша
keys: здание, дом, building, фасад, окна, крыша, архитектура, extrude этажи
desc: Коробка здания с этажами, окнами и крышей по размерам.
when: Нужен фон-город или простой дом для сцены.
steps:
1. Куб, Dimensions: 10 × 8 × 3 м на этаж; Apply Scale.
2. Этажи: Loop Cut по высоте (по 3 м), окна — Inset (I) граней по 1.2×1.5 м.
3. Вдавить окна Extrude на −0.15 м; вставить стекло — Plane внутрь.
4. Крыша: верхняя грань → Extrude + Scale (S) до острого конька, или отдельный Prism.
5. Фасадные детали: Array для балконов и колонн.
6. Для массы зданий — Array/Geometry Nodes и разные материалы.
errors:
- Окна разные: используй Array по одному окну и Constant Offset.
- Здание «игрушечное»: добавь толщину стен, карнизы и мелкий декор.
check:
- Этаж 3 м, окна ровные по горизонтали, у фасада есть глубина.

### blender-кривые-трубы-и-3d-текст
name: Кривые, трубы и 3D-текст
keys: curve, bevel, труба, кабель, провод, text, 3d текст, extrude text, convert to mesh
desc: Трубы, кабели и объёмные надписи из кривых и текста.
when: Кабель, трубопровод, логотип или надпись в 3D.
steps:
1. Add → Curve → Bezier/Path; Edit Mode — двигай точки, Tab выход.
2. Object Data (Curve) → Geometry → Bevel → Depth 0.01 м — получилась труба; Fill Caps для торцов.
3. Для профиля: Bevel → Object → своя кривая-профиль.
4. Текст: Add → Text, Tab — редактирование, Properties → Font; Extrude 0.02, Bevel Depth 0.002.
5. Object → Convert → Mesh перед запеканием и экспортом.
errors:
- Труба перекручена: Twist Mode Minimum или Tilt (Ctrl+T).
- Русский текст не отображается: загрузи шрифт с кириллицей (Font → Regular).
check:
- Труба повторяет путь, надпись объёмная и читается.

### blender-скульптинг-и-ретопология
name: Скульптинг и ретопология — основы
keys: sculpt, скульптинг, dyntopo, multires, ретопология, retopology, quad remesher, shrinkwrap
desc: Лепить форму кистями, затем получить чистую сетку.
when: Органика, камень, лицо, ткань; нужна лёгкая модель.
steps:
1. Переключи Mode на Sculpt Mode; кисти Draw, Clay Strips, Smooth (Shift), Grab.
2. Для детализации: Add Modifier → Multiresolution → Subdivide несколько раз, либо Dyntopo (Ctrl+D).
3. F — размер кисти, Shift+F — сила; X — симметрия.
4. Ретопология: Object → Quick Effects не нужен; Object → Remesh или Add Modifier → Remesh (Voxel 0.01 м) — быстро; вручную — Shrinkwrap + Poly Build.
5. Запеки детали в карту нормалей (Bake).
errors:
- Меш «рваный»: Dyntopo слишком сильный — Smooth и увеличь Detail Size.
- Тяжёлый файл: оставь Multires на уровне 2–3 для рендера.
check:
- Лёгкая сетка выглядит как детальная скульптура с картой нормалей.

### blender-риггинг-простого-механизма
name: Риггинг простого механизма: parent и constraints
keys: parent, constraints, башня танка, колёса, rig, empty, child of, track to
desc: Связать детали, чтобы башня танка и колёса двигались как в жизни.
when: Нужна простая механика без скелета: машина, танк, дверь.
steps:
1. Выдели деталь, затем главный объект (Shift, активный последним), Ctrl+P → Object (Keep Transform).
2. Origin каждой части поставь на ось вращения.
3. Башня: Rotate по Z вокруг своего origin; ствол — вращение по X, ограничь в Object Constraint → Limit Rotation.
4. Колёса: Copy Rotation от Empty или Driver (ПКМ по полю Rotation → Add Driver).
5. Для слежения за целью: Add Constraint → Track To.
errors:
- Деталь «срывается» после parent: родитель в другом положении — Ctrl+P → Keep Transform.
- Вращение в неверной точке: сначала поставь origin.
check:
- Поворот корпуса увлекает башню; башня вращается отдельно вокруг своей оси.

### blender-анимация-ключами-и-graph-editor
name: Анимация ключами и Graph Editor
keys: keyframe, ключевые кадры, анимация, graph editor, timeline, интерполяция, ease
desc: Двигать объекты ключами и плавно править скорость кривыми.
when: Нужно простое движение камеры или объекта.
steps:
1. Тайм-лайн снизу; ползунок на кадр 1, наведи на значение и жми I (вставить ключ) → Location/Rotation/Scale.
2. Перейди на кадр 120, сдвинь объект, снова I.
3. FPS: Output Properties → Frame Rate 24 или 30; диапазон Start/End.
4. Graph Editor (смена Editor Type): выдели ключи, V → Bezier и Shift+E → Ease In/Out, чтобы движение разгонялось и тормозило.
5. Space — воспроизвести превью.
errors:
- Движение рывками: линейная интерполяция — ставь Bezier.
- Ключ не ставится: поле закрашено жёлтым? Уже ключ; зелёное — анимировано.
check:
- Объект плавно стартует и замедляется, видно по кривой.

### blender-физика-твёрдых-тел
name: Физика твёрдых тел (Rigid Body)
keys: rigid body, физика, active, passive, падение, симуляция, collision, bake
desc: Предметы падают, сталкиваются и катятся по правилам физики.
when: Падающие коробки, рассыпанные предметы, домино.
steps:
1. Выдели объект → Physics Properties → Rigid Body → Type Active (двигается).
2. Пол: Rigid Body → Passive.
3. Collisions → Shape: Box/Convex Hull; Mass задай в кг (например 1).
4. Space для проигрывания симуляции с кадра 1.
5. Чтобы закрепить результат: Object → Rigid Body → Bake to Keyframes.
6. Нужна точность — Substeps 20 в Scene → Rigid Body World.
errors:
- Предметы проваливаются: Shape не подходит или тонкий пол — делай толще.
- Результат другой при повторе: начни с кадра 1 и запеки (Bake).
check:
- Предметы падают на пол и не проходят сквозь него.

### blender-экспорт-fbx-glb-в-unreal
name: Экспорт FBX/GLB в Unreal
keys: fbx, glb, экспорт, unreal, apply transform, scale, forward axis, gltf
desc: Модель из Blender попадает в Unreal в правильном масштабе и осях.
when: Переносишь ассеты в Unreal Engine.
steps:
1. Apply Scale и Rotation: Cmd+A → All Transforms; Shift+N нормали.
2. File → Export → FBX; в Include отметь Selected Objects.
3. В Transform: Scale 1, Apply Scalings → FBX Units Scale; Forward −Y Forward, Up Z Up (по умолчанию).
4. Geometry: Smoothing → Face или Edge; Apply Modifiers включить.
5. В Unreal: Import, включи Import Materials/Textures, проверь Import Uniform Scale 1.
6. Для web/быстро: File → Export → glTF 2.0 (.glb).
errors:
- Модель в 100 раз больше/меньше: Unreal — сантиметры; проверь Unit Scale.
- Тёмные пятна: нормали или Smoothing.
check:
- В Unreal размер и повороты совпадают с Blender, материалы подтянулись.

### blender-бесплатные-модели-и-лицензии
name: Бесплатные модели и лицензии
keys: poly haven, sketchfab, cc0, лицензия, free models, ambientcg, blenderkit, сток
desc: Откуда брать бесплатные ассеты и не нарушить права.
when: Нужны модели, текстуры или HDRI для сцены.
steps:
1. Poly Haven — модели, текстуры, HDRI под CC0 (свободно, в том числе в коммерции).
2. ambientCG — PBR-текстуры CC0.
3. Sketchfab: открой страницу модели и прочти лицензию (CC BY — укажи автора; NC — нельзя в коммерции).
4. BlenderKit: бесплатные ассеты внутри Blender, проверяй лицензию.
5. Храни в папке источник и лицензию в текстовом файле рядом.
errors:
- Модель NC в платном заказе: замени на CC0 или свою.
- Не указан автор: если лицензия CC BY, в описании ролика напиши автора и ссылку.
check:
- Для каждого чужого ассета известна лицензия, и для заказа она разрешена.

### blender-ошибки-новичка
name: Типичные ошибки новичка и как чинить
keys: ошибки, новичок, не видно объект, чёрный рендер, clip, камера, пропал, баги
desc: Быстрая диагностика самых частых проблем в Blender.
when: Что-то пошло не так: объекта не видно, рендер чёрный.
steps:
1. Пропал объект: Numpad . (View Selected) или Home; проверь глазок в Outliner.
2. Обрезается вид: View → Clip End увеличь (N → View → Clip).
3. Чёрный рендер: нет света или камеры; Scene → Camera; в World включи Background.
4. Всё гранёное: ПКМ → Shade Smooth; тёмные пятна: Shift+N.
5. Тяжело: уменьши Subdivision Viewport и сэмплы превью.
6. Сохраняйся Cmd+S, включи автосейв: Preferences → Save & Load.
errors:
- Модификаторы работают странно: масштаб не применён — Cmd+A.
- Нет изменений на рендере: смотришь не в то окно или объект скрыт на рендере (иконка камеры).
check:
- Рендер F12 даёт ожидаемую картинку, файл сохранён.
