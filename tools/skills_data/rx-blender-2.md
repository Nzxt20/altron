# область: Blender — рецепты объектов и сцен

### древний-свиток-пергамент
name: Древний свиток-пергамент в Blender
keys: свиток, пергамент, scroll, старая бумага, парчмент
desc: Скрученный свиток с состаренным краем.
when: Исторический ролик, титры.
steps:
1. Plane 30x40 см, Subdivide 40, Solidify 0.5 мм.
2. Изгиб по краям: Simple Deform, Bend 60 градусов или Curve Modifier на спираль.
3. Материал: Image Texture старой бумаги (ambientCG CC0), Roughness 0.8.
4. Рваные края: Displace с Noise Texture, или Boolean с неровной кривой.
5. Закопчённость: Color Ramp по расстоянию от края через Geometry, Pointiness или Ambient Occlusion.
6. Текст: картинка с каллиграфией поверх, Multiply.
errors:
- Края гладкие: подними Subdivide и Noise Scale.
- Слишком яркая бумага: Value 0.6 в Base Color.
check:
- Края темнее центра, поверхность не идеально плоская.

### античная-колонна
name: Античная колонна в Blender
keys: колонна, античная, ionic, doric, column, греческая
desc: Колонна с каннелюрами, базой и капителью.
when: Античная или историческая сцена.
steps:
1. Ствол: Cylinder 32 сегмента, радиус 0.4 м, высота 5 м, чуть сужай кверху (S в Edit Mode).
2. Каннелюры: Inset и Extrude внутрь каждой второй грани, или Array с Boolean цилиндрами.
3. База: два Cylinder с Bevel.
4. Капитель: Cube с Bevel, волюты (завитки) — Curve со Spin или Image Plane.
5. Материал мрамора: Voronoi плюс Noise, Roughness 0.4, Subsurface 0.05.
6. Размножь Array 6 штук с шагом 3 м.
errors:
- Ствол как труба: нужен entasis, расширь середину на 3 процента.
- Мрамор плоский: добавь Bump и пыль в нижней части.
check:
- Видны желобки и пропорция 1:8–1:10 ширины к высоте.

### меч-для-исторической-сцены
name: Меч для исторической сцены в Blender
keys: меч, клинок, sword, рукоять, оружие
desc: Прямой меч с клинком, гардой и рукоятью.
when: Историческая или рыцарская сцена.
steps:
1. Клинок: Plane, Extrude вдоль, Mirror X; Solidify 4 мм, Bevel для кромок.
2. Долы (канавка): Inset и Extrude внутрь по центру.
3. Гарда: Cube Scale 20x2x2 см, Bevel.
4. Рукоять: Cylinder 9 см, Array кольца кожи или Displace.
5. Навершие: UV Sphere со сжатием.
6. Материал: Metallic 1, Roughness 0.3, Anisotropic 0.5 вдоль клинка; царапины Noise.
errors:
- Клинок кривой: Mirror без Clipping; включи Clipping.
- Лезвие мёртвое: добавь Bevel на кромку для блика.
check:
- Длина клинка около 80–90 см для одноручного.

### щит-для-исторической-сцены
name: Круглый щит в Blender
keys: щит, shield, круглый щит, викинг, древний щит
desc: Деревянный щит с металлическим умбоном и ободом.
when: Средневековая или античная сцена.
steps:
1. Диск: Cylinder 80 см, высота 1.5 см, 48 сегментов.
2. Лёгкая вогнутость: Proportional Edit по центру, S.
3. Умбон: UV Sphere половина, Scale Z 0.5, на центре.
4. Обод: Torus, или Extrude края и Bevel.
5. Дерево: Wave Texture плюс Noise в Bump, окраска красной краской по маске.
6. Металл: Metallic 1 Roughness 0.4, потёртость Noise.
errors:
- Щит плоский как тарелка: добавь вмятины, Sculpt Draw.
- Дерево слишком ровное: Noise Distortion 2.
check:
- Умбон блестит, дерево потёртое по краю.

### карта-рельеф-из-heightmap
name: Карта-рельеф из heightmap в Blender
keys: heightmap, рельеф, карта высот, терраин, местность, displacement
desc: Объёмный рельеф местности из чёрно-белой карты высот.
when: Историческая карта, маршрут похода.
steps:
1. Plane 10x10 м, Subdivide Modifier, Simple 7 или Edit Mode Subdivide.
2. Displace Modifier, Texture New, Image Open: heightmap (16-bit PNG лучше).
3. Strength 0.5, Midlevel 0.
4. Материал: цветная карта из того же источника, UV по Plane.
5. Для данных: NASA SRTM, Copernicus DEM (проверь лицензию), или Terrarium tiles.
6. Water: Plane на уровне моря, Principled Transmission.
errors:
- Рельеф ступенчатый: 8-bit; бери 16-bit.
- Слишком высокие горы: Strength 0.2.
check:
- Горы и реки читаются, цвет совпадает с высотой.

### ночное-небо-со-звёздами
name: Ночное небо со звёздами в Blender
keys: звёзды, ночное небо, stars, milky way, млечный путь
desc: Небо с тысячами звёзд и слабым Млечным Путём.
when: Ночные кадры, интро.
steps:
1. World, Environment Texture: HDRI ночного неба (Poly Haven CC0).
2. Или процедурно: Noise Texture, Scale 500, Color Ramp, Position 0.9 даёт точки.
3. Strength Emission 3–5 для звёзд.
4. Млечный путь: большой Noise Scale 2, Color Ramp, Mix.
5. Лунный свет: Sun, Strength 0.1, синий.
6. Exposure -1 для ночи.
errors:
- Звёзды пропадают в рендере: Pixel Filter 0.5 и Strength повыше.
- Полоса Млечного Пути видна швом: Mapping Wrap.
check:
- Звёзды разного размера и яркости, небо не чёрное.

### огонь-симуляция-обзорно
name: Огонь (симуляция) в Blender
keys: огонь, fire, пламя, quick smoke, симуляция огня, костёр
desc: Простой огонь с дымом через Quick Smoke.
when: Костёр, свеча, факел.
steps:
1. Выдели объект, Object, Quick Effects, Quick Smoke, или Physics, Fluid, Type Flow, Fire.
2. Domain Cube, Resolution 128 для превью, 256 финал.
3. Flow: Flow Type Fire, Temperature 1.5.
4. Cache: Bake Data.
5. Материал Domain: Principled Volume, Blackbody Intensity 1.
6. Поставь Point Light оранжевый над огнём.
errors:
- Огонь как шар: Vorticity 0.3.
- Долго печётся: меньше Resolution.
check:
- Пламя тянется вверх, цвет от жёлтого к красному.

### рендер-с-прозрачным-фоном-png
name: Рендер с прозрачным фоном PNG в Blender
keys: прозрачный фон, png alpha, film transparent, rgba, без фона
desc: PNG предмета без фона для монтажа.
when: Предмет нужен для превью или Resolve.
steps:
1. Render Properties, Film, Transparent.
2. Output Properties, File Format PNG, Color RGBA, 16 бит.
3. Cycles: Denoise включи.
4. World можно оставить HDRI, он не видится, но освещает.
5. F12, потом Image, Save As.
6. Тень на полу: Shadow Catcher (Object, Visibility, Shadow Catcher).
errors:
- Серый фон: Transparent не включён или формат RGB.
- Белая кайма: Color Management Filmic/AgX, поставь Standard при необходимости.
check:
- В просмотре картинки виден шахматный фон.

### столешница-из-досок
name: Деревянная столешница из досок в Blender
keys: столешница, деревянный стол, доски, wood table, стол
desc: Стол из нескольких досок разных оттенков.
when: Фон для предмета.
steps:
1. Plane 1.6x0.8 м, Array 8 досок по Y с зазором 1 мм.
2. Solidify 3 см, Bevel 1.5 мм.
3. Материал: дерево Poly Haven (CC0), Mapping по каждой доске своя Object Info Random.
4. Random в Hue/Value через Color Ramp.
5. Roughness 0.4, Coat 0.2.
6. Ножки: Cube с Bevel.
errors:
- Все доски одинаковы: Object Info, Random в Mapping.
- Текстура растянута: UV Unwrap или Box Mapping.
check:
- Видны отдельные доски с разными прожилками.

### свеча-с-пламенем
name: Свеча с пламенем в Blender
keys: свеча, candle, пламя, огонь свечи, воск
desc: Восковая свеча с тёплым светом.
when: Историческая сцена, уют.
steps:
1. Цилиндр 3 см, Bevel верх, углубление вокруг фитиля.
2. Воск: Subsurface 0.3, Radius тёплый, Roughness 0.3.
3. Фитиль: тонкий Curve чёрный.
4. Пламя: UV Sphere, Scale Z 2, Emission 15, градиент Color Ramp по высоте.
5. Свет: Point 5 Вт, 1800 К.
6. Мерцание: Noise на Scale и Light Strength Driver.
errors:
- Пламя стеклянное: Emission не Principled, Strength 10+.
- Воск тёмный: Subsurface выше.
check:
- Воск слегка просвечивает у пламени.

### каменная-кладка-руины
name: Каменная кладка руин в Blender
keys: камень, руины, stone wall, кладка, ruins
desc: Стена из неровных камней с мхом.
when: Историческая сцена.
steps:
1. Камень: Cube, Subdivide, Displace с Voronoi, Scale 3.
2. Размножь: Geometry Nodes Instance on Points на Plane, Random Scale 0.7–1.2.
3. Или готовая текстура Poly Haven (CC0) + Displacement.
4. Мох: Color по маске Ambient Occlusion вверх по Z.
5. Свет: низкое солнце 20 градусов.
6. Трещины Bump.
errors:
- Камни парят: Shrinkwrap Project Down.
- Много полигонов: instance, не копии.
check:
- Тени между камнями глубокие.

### амфора-глиняный-кувшин
name: Амфора, глиняный кувшин в Blender
keys: амфора, кувшин, ваза, amphora, глина, pottery
desc: Кувшин вращением профиля, с ручками.
when: Античная сцена.
steps:
1. Front view (Numpad 1), Add Curve, нарисуй профиль половины амфоры.
2. Edit Mode, Spin (Alt+R) или Screw Modifier вокруг Z, 32 шага.
3. Ручки: Bezier Curve с Bevel 1 см, Mirror.
4. Shade Smooth, Subdivision.
5. Глина: терракота, Roughness 0.7, Noise Bump.
6. Орнамент: Image Texture по Box Projection.
errors:
- Тёмные швы после Spin: Merge by Distance (M).
- Нормали внутрь: Shift+N.
check:
- Профиль гладкий, нет шва по оси.

### повербанк-с-портами
name: Повербанк с портами в Blender
keys: повербанк, power bank, зарядка, usb порты, аккумулятор
desc: Плоский корпус с USB-C, USB-A и индикаторами.
when: Обзор аксессуаров.
steps:
1. Cube 14x7x1.5 см, Bevel 3 мм.
2. Порты: Boolean Difference прямоугольник 8.5x2.5 мм глубиной 5 мм.
3. Внутри порта тёмный Plane и контакты металл.
4. Индикаторы: 4 маленьких Cylinder, Emission.
5. Материал: пластик Roughness 0.3, текст как Image Plane.
6. Кабель из рецепта кабеля.
errors:
- Boolean ломает фаску: сначала Boolean, потом Bevel.
- Индикаторы не светят: Emission больше 5.
check:
- Порты имеют глубину, не нарисованы.

### bluetooth-колонка-с-сеткой
name: Bluetooth-колонка с сеткой в Blender
keys: колонка, speaker, bluetooth, перфорация, сетка динамика
desc: Цилиндрическая колонка с перфорацией.
when: Обзор колонки.
steps:
1. Cylinder 8 см радиус, высота 18 см, Bevel.
2. Перфорация: Plane с кругами, Array, или Geometry Nodes, Instance on Points.
3. Альфа-сетка: Image Texture с точками в Alpha плюс Transparent BSDF.
4. Или Boolean на сетке цилиндров.
5. Резиновый верх: Roughness 0.6, Bump.
6. Кольцо светодиодов: Torus Emission.
errors:
- Boolean долго: используй Alpha-текстуру.
- Тёмная сетка: добавь тёмный Cylinder внутри.
check:
- Отверстия видны на крупном плане.

### механическая-клавиатура
name: Механическая клавиатура в Blender
keys: клавиатура, keycaps, механика, keyboard, кнопки
desc: Клавиатура с рядами клавиш, подсветкой.
when: Рабочий стол блогера.
steps:
1. Корпус: Cube 36x13x2.5 см, Bevel.
2. Клавиша: Cube 1.8 см, Bevel 1.5 мм, верх вогнутый.
3. Array: 14 по X с зазором 0.2 см, 5 рядов по Y.
4. Разные размеры: Shift, Enter, Space — Scale по X.
5. Подсветка: Emission под клавишами, Alpha слот.
6. Буквы: Text или Image Texture.
errors:
- Клавиши сливаются: зазор 0.2 см.
- Нет блика: Roughness 0.35.
check:
- Клавиши отдельные, на рядах свет.

### студийный-микрофон-на-стойке
name: Студийный микрофон на стойке в Blender
keys: микрофон, mic, стойка, pantograph, студия, microphone
desc: Конденсаторный микрофон с поп-фильтром.
when: Сцена записи голоса.
steps:
1. Корпус: Cylinder 5 см, Bevel, сетка Alpha или Sphere перфорация.
2. Подвес: Torus и Cylinder, Metallic.
3. Стойка: Curve Bevel 1 см, Fix Length.
4. Поп-фильтр: Torus и Plane с Alpha сетки.
5. Материал: Metallic 1, Roughness 0.3.
6. Свет Rim за микрофоном.
errors:
- Сетка чёрная: Alpha Blend Mode Hashed.
- Стойка кривая: Curve Resolution 24.
check:
- Видна сетка и подвес на фоне.

### объектив-камеры-с-линзами
name: Объектив камеры с линзами в Blender
keys: объектив, lens, камера, камерный блок, линза, стекло линзы
desc: Объектив с кольцами и стеклянными линзами.
when: Обзор камеры или фотоаппарата.
steps:
1. Профиль через Spin, внешний корпус Cylinder.
2. Кольца: Array тонких Cylinder, Bevel.
3. Линза: UV Sphere сплюснутая, Transmission 1, IOR 1.5.
4. Антибликовое покрытие: Coat Tint фиолетовый, Thin Film (4.2+).
5. Диафрагма: Add Circle и повёрнутые лепестки.
6. Красный кант: Emission слабый.
errors:
- Линзы чёрные: нужны Transmission bounces 12.
- Стекло плоское: HDRI с яркими окнами.
check:
- Внутри видны отражения разных цветов.

### капли-дождя-на-стекле
name: Капли дождя на стекле в Blender
keys: капли, дождь, стекло, rain drops, капли на окне
desc: Окно с каплями и размытым фоном города.
when: Атмосферный кадр, шорты.
steps:
1. Plane стекло, Transmission 1, Roughness 0.05.
2. Капли: Geometry Nodes Distribute Points on Faces, Instance UV Sphere Scale 0.3 по Z.
3. Материал капель: Transmission 1, IOR 1.33.
4. Разброс размеров Random Value 0.002–0.008.
5. За окном: HDRI города или огни Emission, Depth of Field.
6. Следы: Streaks Noise в Roughness.
errors:
- Капли чёрные: Transmission Bounces.
- Видны одинаковые: Random Scale.
check:
- Капли преломляют перевёрнутый фон.

### настенные-часы-со-стрелками
name: Настенные часы со стрелками в Blender
keys: часы, clock, стрелки, driver, анимация стрелок
desc: Часы, у которых стрелки идут сами по кадрам.
when: Сцена с течением времени.
steps:
1. Циферблат: Cylinder 30 см диаметр, глубина 3 см.
2. Метки: Array 12 повёрнутых по кругу.
3. Стрелка: Cube узкий, Origin в центр циферблата.
4. Rotation Z: правой кнопкой Add Driver, выражение `-frame/24*6*pi/180` для секундной.
5. Минутная в 60 раз медленнее, часовая в 720.
6. Стекло: тонкий Cylinder Transmission.
errors:
- Стрелка крутится вокруг центра самой себя: Origin.
- Driver красный: выражение с ошибкой, проверь скобки.
check:
- Стрелки идут и соотносятся как 1:60:720.

### песочные-часы-с-песком
name: Песочные часы с песком в Blender
keys: песочные часы, hourglass, песок, particle sand, время
desc: Стеклянная колба и сыплющийся песок.
when: Исторический или тайм-ролик.
steps:
1. Профиль колбы: Curve или Spin, Solidify 3 мм, стекло.
2. Рамка: два Cylinder с Bevel и три стойки.
3. Песок: Rigid Body много сфер или Particle System Hair.
4. Верхняя куча уменьшается: Scale по Keyframe.
5. Нижняя куча растёт: Scale по Keyframe.
6. Материал: Roughness 0.8, жёлтый.
errors:
- Много сфер: симуляция падает, делай Scale анимацию и струю.
- Пересечение: Collision Margin.
check:
- Верх убывает, низ растёт, ровная струя.

### шахматная-доска-и-фигура
name: Шахматная доска и фигура в Blender
keys: шахматы, chess, пешка, доска, фигура
desc: Доска с клетками и пешка вращением профиля.
when: Сцена игры или стратегии.
steps:
1. Plane 40x40 см, Subdivide 8x8, Inset каждой второй клетки.
2. Или Checker Texture, Scale 8.
3. Рамка: четыре бруска с Bevel.
4. Пешка: профиль Spin или Screw 32 шага, Shade Smooth.
5. Материал: слоновая кость и тёмное дерево, Roughness 0.3.
6. Фигуру Array по доске.
errors:
- Клетки не квадратные: Scale Plane равным.
- Фигура тёмная: Subsurface.
check:
- 64 клетки, цвета чередуются, угол с белой клеткой справа.

### гирлянда-лампочек-с-боке
name: Гирлянда лампочек с боке в Blender
keys: гирлянда, лампочки, bokeh, огни, string lights, боке
desc: Провисающая гирлянда с мягким размытием огней.
when: Уютный фон, ночь.
steps:
1. Curve Bezier провисает, Bevel Depth 0.003.
2. Лампочки: Sphere 3 см, Emission 20.
3. Распредели: Array Fit Curve или Geometry Nodes Instance on Curve.
4. Camera: F-Stop 1.4, Focus на передний план.
5. Cycles, Bokeh Blades 7 для формы.
6. Тёплый 2700 К плюс Bloom Compositor.
errors:
- Боке нет: Depth of Field выключено.
- Лампы слишком яркие: Emission 8.
check:
- Дальние лампы превращены в круги.
