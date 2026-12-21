# область: Blender — рецепты объектов и сцен

### наушники-вкладыши-и-кейс
name: Наушники-вкладыши и зарядный кейс в Blender
keys: наушники, airpods, tws, вкладыши, кейс для наушников, earbuds, 3d наушники
desc: Пара вкладышей и кейс с откидной крышкой, готовые к рендеру.
when: Нужен предмет для обзорного ролика или превью.
steps:
1. Кейс: Cube, Tab, Bevel (Ctrl+B) с радиусом 8 мм, масштаб примерно 60x45x22 мм. Верх отрежь Bisect или Loop Cut и отдели (P).
2. Крышку поверни вокруг оси шарнира: Origin на кромку (Shift+Right Click, Set Origin), потом R X 100.
3. Вкладыш: UV Sphere, Proportional Editing (O) вытяни ножку, Subdivision.
4. Сетку динамика: Inset и Extrude внутрь.
5. Материалы: матовый пластик (Roughness 0.35), светодиод Emission 3.
6. Второй вкладыш: Mirror по X. Фаски обязательны.
errors:
- Крышка вращается криво: Origin не на оси шарнира.
- Блики рваные: Shade Auto Smooth плюс Bevel.
check:
- Видны мелкие фаски на всех кромках.
- Крышка открывается без пересечения с корпусом.

### умные-часы-с-ремешком
name: Умные часы с ремешком в Blender
keys: смарт часы, apple watch, умные часы, ремешок, watch 3d
desc: Корпус со стеклом, колёсиком и изогнутым ремешком.
when: Нужны часы в кадре для ролика или превью.
steps:
1. Корпус: Cube 45x38x11 мм (Unit Scale 0.001), Bevel 1 мм.
2. Экран: выдели верхнюю грань, Inset, Extrude на 0.2 мм; материал глянцевого чёрного стекла, Roughness 0.05.
3. Колёсико: Cylinder 7 мм, Array с насечкой Displace или Bevel; поставь сбоку.
4. Ремешок: Plane, Subdivide, Solidify 1.5 мм; согни Simple Deform (Bend) на 200 градусов или Curve Modifier.
5. Ремешок силикон: Roughness 0.5, Sheen. Дырочки Boolean (Difference) цилиндрами.
6. На экран положи картинку циферблата через Emission.
errors:
- Ремешок пересекает корпус: сдвинь по Y и проверь Bend.
- Стекло чёрное и плоское: добавь HDRI или окно-софтбокс.
check:
- Циферблат читается, виден блик по краю стекла.

### ноутбук-с-открытой-крышкой
name: Ноутбук с открытой крышкой в Blender
keys: ноутбук, macbook, laptop, шарнир крышки, открытый ноутбук
desc: Ноутбук с крышкой под углом 110 градусов, экраном и клавиатурой.
when: Нужен ноутбук для сцены или превью.
steps:
1. База: Cube 31x22x1.6 см, Bevel 3 мм. Крышка — копия 31x22x0.6 см, Origin на задний край шарнира.
2. Крышку наклони: R X -110 (при Origin на шарнире).
3. Экран: Plane чуть меньше, чёрная рамка, Emission 1 для картинки; Roughness 0.1.
4. Клавиши: одна кнопка, Array 14 по X и 5 по Y, Bevel; можно взять готовые из Poly Haven (CC0).
5. Тачпад: Inset вниз на 0.3 мм; логотип: Plane с Alpha.
6. Мелкий зазор между экраном и базой не закрывай полностью.
errors:
- Крышка вращается вокруг центра: Origin не на шарнире.
- Экран пересвечен: снизь Emission до 0.5–1.
check:
- Угол 100–115 градусов, пальцами видны клавиши.

### коробка-от-телефона-с-надписью
name: Коробка от телефона с надписью в Blender
keys: коробка телефона, упаковка, box, unboxing, распаковка 3d
desc: Белая коробка с крышкой, фасками и печатью логотипа.
when: Ролик «распаковка» или превью упаковки.
steps:
1. Низ коробки: Cube 8x16x4 см; крышка Cube на 2 мм больше, Solidify 1.5 мм, края со Bevel.
2. Между ними зазор 0.5 мм, чтобы крышка снималась.
3. Материал картона: Roughness 0.7, Noise Bump 0.05, чуть тёплый белый.
4. Надпись: Add Text, Extrude 0.1 мм, или картинку логотипа на Plane (Alpha Over) с Shrinkwrap.
5. Печать: цвет в Base Color через Image Texture, Roughness 0.4 отдельно от картона.
6. Анимация: крышка вверх по Z Keyframe (I).
errors:
- Текст мерцает: подними Offset у Shrinkwrap или Extrude 0.1 мм.
- Крышка не снимается: зазор меньше 0.2 мм.
check:
- Видно толщину картона на разрезе.

### зарядный-кабель-curve-bevel
name: Зарядный кабель из кривой в Blender
keys: кабель, провод, usb-c, зарядка, curve bevel, шнур
desc: Гибкий кабель с разъёмами по Bezier-кривой.
when: Нужен провод, лежащий или свисающий в кадре.
steps:
1. Add, Curve, Bezier; в Edit Mode протяни Extrude (E) и согни по сцене.
2. Curve properties, Geometry, Bevel, Round: Depth 0.0015 м, Resolution 6.
3. Включи Fill Caps, Shade Smooth.
4. Разъём: Cube с Bevel, Parent к концу кривой через Hook (Ctrl+H) или Object Constraint Follow Path.
5. Материал оболочки: белый ПВХ Roughness 0.45.
6. Чтобы кабель лежал на столе: Shrinkwrap на стол с Offset 1.5 мм.
errors:
- Кабель плоский: проверь Bevel Depth больше нуля.
- Скручен: у точек Curve Tilt, сбрось Alt+T.
check:
- Нет резких углов, разъёмы сидят на концах.

### стакан-с-водой
name: Стакан с водой в Blender
keys: стакан, вода, стекло, жидкость, glass of water, water glass
desc: Прозрачный стакан с водой и верным преломлением.
when: Нужна реалистичная жидкость в стекле.
steps:
1. Стакан: Cylinder, удали верх, Solidify 3 мм, Bevel на кромке, Subdivision.
2. Вода: копия внутренней поверхности, сдвинутая вниз на 2 мм от стекла (внутри стакана, не касаясь).
3. Стекло: Principled, Transmission 1, Roughness 0, IOR 1.45.
4. Вода: Transmission 1, IOR 1.33, Roughness 0.
5. Между водой и стеклом оставь зазор-воздух 0.1 мм или зеркальную общую грань, иначе чёрные пятна.
6. Cycles, Light Paths, Max Bounces Transmission 12.
errors:
- Чёрный стакан: мало Transmission bounces или нет HDRI.
- Белые пятна: Clamp Indirect 10 в Cycles.
check:
- Через воду видно искажение фона.

### кружка-кофе-с-паром
name: Кружка кофе с паром в Blender
keys: кружка, кофе, пар, coffee mug, steam, чашка
desc: Керамическая кружка с кофе и паром над ней.
when: Уютная сцена или рекламный кадр.
steps:
1. Кружка: Cylinder, Solidify 4 мм, Bevel; ручка из Bezier Curve с Bevel Depth 0.6 см.
2. Керамика: Principled, Roughness 0.1, Coat 0.5.
3. Кофе: Plane в кружке на 1 см ниже края, Roughness 0.05, Base Color тёмно-коричневый.
4. Пар: Quick Smoke на плоскости над кофе, Flow слабый, Temperature 1, Density небольшая.
5. Кадр 30–80: Bake Data.
6. Рендер Cycles; Volume Max Steps 32.
errors:
- Пар как облако: слабее Flow и меньше Resolution Divisions сразу.
- Медленно: используй Eevee и маленькое Domain.
check:
- Пар тонкий и поднимается, а не торчит столбом.

### книга-с-раскрытыми-страницами
name: Открытая книга со страницами в Blender
keys: книга, страницы, book, листание, раскрытая книга
desc: Книга с изогнутыми страницами и обложкой, одним листом можно листать.
when: Историческая или образовательная сцена.
steps:
1. Обложка: два Cube 15x22x0.3 см и корешок.
2. Блок страниц: Cube 14x21 с Subdivide по X, толщина 2 см.
3. Изгиб: Lattice или Simple Deform Bend 60 градусов.
4. Лист для листания: Plane Subdivide 20, Solidify 0.2 мм, Armature не нужен, Bend с Keyframe на значение.
5. Материал бумаги: белый с кремом, Roughness 0.8, Subsurface 0.1, текст — Image Texture.
6. Закладка: Plane с Cloth или Curve.
errors:
- Страницы пересекаются: подними Solidify или раздвинь на 0.1 мм.
- Страницы светятся плоско: добавь Subsurface.
check:
- Страницы изогнуты и кромка видна слоями.

### лампа-с-абажуром
name: Настольная лампа с абажуром в Blender
keys: лампа, абажур, светильник, lamp, лампочка внутри
desc: Лампа с тканевым абажуром, светящимся изнутри.
when: Уютный интерьер или ночная сцена.
steps:
1. Основа: Cylinder, Spin профиля через Screw или Subdivision.
2. Абажур: Cone без дна, Solidify 1.5 мм, верх открыт.
3. Материал ткани: Translucent BSDF плюс Diffuse (Mix Shader 0.5), белый кремовый.
4. Внутри: Point Light 20 Вт, Radius 3 см, цвет 2700 К (Blackbody).
5. Лампочку Emission 30, но скрыта внутри.
6. Включи Cycles Light Paths: Transmission Bounces 8.
errors:
- Абажур чёрный: нет Translucent или свет не внутри.
- Лампочка видна в кадре как пятно: Emission слишком сильный, снизь.
check:
- Абажур светится изнутри тёплым светом.

### комнатное-растение-в-горшке
name: Комнатное растение в горшке в Blender
keys: растение, цветок, фикус, горшок, houseplant, листья
desc: Растение с листьями и керамическим горшком.
when: Интерьер должен выглядеть живым.
steps:
1. Горшок: Cylinder, Scale верх, Solidify, Bevel; материал керамика Roughness 0.4.
2. Земля: тёмная плоскость с Noise Bump.
3. Лист: Plane, Subdivide, Proportional Edit изгиб, Solidify 1 мм; текстура листа CC0 с ambientCG или Poly Haven.
4. Стебель: Curve с Bevel 0.5 см.
5. Размножь листья: Array по кривой или Geometry Nodes Instance on Points с Random Rotation.
6. Subsurface 0.1 и жёлтоватый оттенок на краю листа.
errors:
- Листья одинаковые: добавь рандом по Scale и Rotation.
- Свет проходит насквозь: Subsurface уменьши до 0.05.
check:
- Листья разной высоты и угла.

### кирпичная-стена-с-швами
name: Кирпичная стена со швами в Blender
keys: кирпич, кирпичная стена, brick wall, швы, кладка
desc: Реалистичная кирпичная стена с глубиной швов.
when: Фон для сцены, улица, лофт.
steps:
1. Plane 4x3 м, Subdivide 20, Displace Modifier для швов.
2. Материал: PBR кирпичи с Poly Haven (CC0), Color, Roughness, Normal, Displacement.
3. Включи Cycles, Settings, Displacement: Displacement Only или Displacement and Bump.
4. Subdivision Surface (Adaptive Subdivision), Experimental Feature Set.
5. Тайлинг: Mapping Scale 1.5, плюс Noise Texture для вариаций цвета.
6. Свет: боковой, чтобы швы давали тени.
errors:
- Стена плоская: Displacement не включён в Settings.
- Видны повторы: Noise в Color Mix.
check:
- Швы глубокие, тень видна в углублениях.

### мокрый-асфальт-с-лужами
name: Мокрый асфальт с лужами в Blender
keys: мокрый асфальт, лужи, дорога, wet road, отражения
desc: Тёмная дорога с лужами и мягкими отражениями огней.
when: Ночная сцена, дождь, город.
steps:
1. Plane 20x20 м, материал асфальта ambientCG (CC0).
2. Roughness: Color Ramp от 0.1 до 0.7 по Noise Texture (Scale 3).
3. Лужи: Noise Texture плюс Color Ramp как маска, где маска белая — Roughness 0.02.
4. Ещё Bump 0.2 для зерна.
5. Свет: Area Light синий и оранжевая лампа сзади.
6. Включи Cycles или Eevee Raytracing для отражений.
errors:
- Нет отражений: мало светящихся объектов в кадре.
- Зеркало как лёд: добавь границу луж через Color Ramp.
check:
- Видны отражения огней в лужах, вокруг асфальт матовый.

### туман-в-комнате-volume
name: Туман в комнате (Volume) в Blender
keys: туман, volume, объёмный свет, haze, дымка, volume scatter
desc: Лёгкая дымка во всём помещении.
when: Нужна атмосфера и видимые лучи света.
steps:
1. Add, Cube на всю комнату, Origin по центру.
2. Material, Surface убери, Volume: Volume Scatter, Density 0.02, Anisotropy 0.3.
3. Либо World: Volume Scatter с Density 0.005 для сцены на улице.
4. В Cycles: Volume Step Rate 1, Max Steps 1024.
5. Свет Spot или Area с Volume Scatter 1.
6. Для неоднородности: Noise Texture на Density, Scale 2.
errors:
- Всё белое: Density слишком большая, делай 0.01–0.03.
- Дольше рендер: Max Bounces Volume 2 и Noise Threshold 0.05.
check:
- Видны лучи, а контраст кадра остаётся.

### лучи-света-через-окно
name: Лучи света через окно в Blender
keys: god rays, лучи света, свет из окна, световые лучи, sun beams
desc: Видимые лучи солнца через окно в пыльной комнате.
when: Кадр, где свет должен читаться в воздухе.
steps:
1. Sun Light с углом 2 градуса, Strength 5, направь в окно.
2. Жалюзи или рама отбрасывают рёбрышки: Plane с Array.
3. Комнату заполни Volume Scatter Cube Density 0.03.
4. Cycles, Volume Samples увеличить, Denoise включить.
5. Тёплый свет: Blackbody 5500 К, фон светлее.
6. Пыль: Geometry Nodes Distribute Points in Volume, мелкие Emission-точки.
errors:
- Лучей нет: Density мала или Sun не попадает в проём.
- Шумно: поднимай Samples и Denoise Optix/OIDN.
check:
- Рёбра лучей видны, пыль мерцает в свете.

### неоновая-вывеска
name: Неоновая вывеска в Blender
keys: неон, вывеска, neon sign, светящаяся надпись, glow
desc: Светящаяся неоновая надпись с ореолом.
when: Фон канала, ночной город.
steps:
1. Add Text, Convert to Curve, Bevel Depth 0.01 м, Resolution 8.
2. Материал Emission, цвет розовый, Strength 20.
3. Задняя часть: тёмная панель, лёгкий Roughness 0.3.
4. Compositor, Glare, Bloom, Threshold 1.
5. В Eevee включи Bloom (в 4.2+ через Compositor Glare).
6. Лёгкое мерцание: Noise на Strength Driver.
errors:
- Нет свечения: Compositor не включён (Use Nodes).
- Текст плоский: Bevel Depth равен нулю.
check:
- Есть яркий ядро и мягкий ореол вокруг.

### экран-с-видео-текстурой
name: Экран с видео-текстурой в Blender
keys: видео на экране, video texture, movie texture, экран телевизора, анимированный экран
desc: Плоскость экрана, где играет видео.
when: Нужно показать запись экрана на телефоне или мониторе в 3D.
steps:
1. Plane по размеру экрана, UV по всей плоскости.
2. Shader: Image Texture, Open, выбери mp4 или последовательность.
3. Source: Movie, Frames: длина видео, Start 1, Auto Refresh включи.
4. Подключи Color в Emission Color, Strength 1.
5. Поверх стекло: тонкий Plane с Glossy Roughness 0.05.
6. Картинку смотри в Material Preview, финал Cycles.
errors:
- Видео не идёт: Auto Refresh выключен.
- Серо: Color Space sRGB и Emission 1, не 5.
check:
- Видео движется при перемотке по таймлайну.

### отражающий-пол-студии
name: Отражающий пол студии в Blender
keys: глянцевый пол, отражение, studio floor, reflective floor, пол с отражением
desc: Глянцевый пол, на котором виден предмет с отражением.
when: Продуктовая сцена.
steps:
1. Plane 10x10 м.
2. Principled, Base Color серый 0.05, Roughness 0.1, Metallic 0.
3. Для мягкого отражения: Roughness 0.2 с размытием.
4. Cycles: Light Paths, Glossy 4.
5. Добавь Bump шума, чтобы не выглядело идеальным.
6. Softbox Area Light сверху, чтобы отражение читалось.
errors:
- Отражение слишком чёткое: Roughness 0.15.
- Пол пересвечен: Strength лампы ниже.
check:
- Тень и отражение предмета видны на полу.

### бесконечный-фон-циклорама
name: Бесконечный фон-циклорама в Blender
keys: циклорама, cyclorama, бесконечный фон, studio backdrop, белый фон
desc: Фон без горизонта, плавный изгиб от пола к стене.
when: Предметная съёмка.
steps:
1. Plane, в Edit Mode потяни задний край вверх Extrude (E Z 5).
2. Выдели ребро изгиба, Bevel (Ctrl+B) радиус 1.5 м, Segments 20.
3. Shade Smooth; Subdivision Surface Levels 2.
4. Материал: Diffuse 0.8 серый или цвет бренда.
5. Свет: два Area сбоку и Rim сверху; без HDRI на фоне.
6. Включи Film, Transparent при необходимости.
errors:
- Видна линия изгиба: увеличь Segments и Shade Smooth.
- Фон серый: поднять Exposure 0.5.
check:
- Нет ни одной видимой грани между полом и стеной.

### падение-предмета-с-физикой
name: Падение предмета с физикой в Blender
keys: падение, rigid body, физика, drop, симуляция падения, bake
desc: Предмет падает на стол и отскакивает.
when: Нужен реалистичный контакт без ручной анимации.
steps:
1. Выдели предмет, Physics, Rigid Body, Type Active.
2. Стол: Rigid Body Passive.
3. Предмет подними над столом, Friction 0.7, Bounciness 0.2.
4. Collision Shape: Convex Hull; для сложных Mesh.
5. Play (Space), Object, Rigid Body, Bake to Keyframes.
6. Сдвинь Time Scale при замедлении.
errors:
- Предмет проваливается: Collision Margin 0 или Shape Mesh.
- Дрожит: подними Substeps и Solver Iterations.
check:
- Предмет останавливается и не дрожит после запечки.

### монета-с-рельефом
name: Монета с рельефом в Blender
keys: монета, coin, рельеф, чеканка, displacement монеты
desc: Круглая монета с рельефным рисунком.
when: Историческая сцена или реклама.
steps:
1. Cylinder 24 мм, глубина 2 мм, Bevel 0.2 мм на кромке.
2. Плоскость лица разбей Subdivide много раз.
3. Нарисуй рельеф картинкой (чёрно-белая карта высоты) через Displace Modifier, Strength 0.3 мм.
4. Или запеки Normal Map с Sculpt.
5. Материал: Metallic 1, Base золотой или бронзовый, Roughness 0.3.
6. Износ: Noise Texture на Roughness.
errors:
- Рельеф нечёткий: мало Subdivide, подними до 6.
- Монета как пластик: Metallic ниже 1.
check:
- Рельеф ловит блик на кромках узора.

### логотип-канала-в-3d
name: Логотип канала в 3D в Blender
keys: логотип 3d, svg в 3d, лого, extrude svg, логотип канала
desc: Плоский логотип из SVG превращён в объёмный с фаской.
when: Заставка канала.
steps:
1. File, Import, Scalable Vector Graphics (.svg).
2. Выдели кривые, Object, Convert, Mesh или оставь Curve.
3. Curve Data, Geometry, Extrude 0.02, Bevel Depth 0.003, Resolution 4.
4. Merge: Ctrl+J при необходимости.
5. Материал: Principled Metallic 1, Roughness 0.25.
6. Вращение: Keyframe по Z.
errors:
- Дыры: Cycles Fill Type Both и очисти Overlaps.
- Слишком тонкий: Extrude 0.05.
check:
- Видна фаска на краю, нет слипшихся букв.

### глобус-с-текстурой-земли
name: Глобус с текстурой Земли в Blender
keys: глобус, земля, текстура земли, earth, planet, nasa
desc: Шар с картой Земли и облаками.
when: Исторический или научный ролик.
steps:
1. UV Sphere 32 сегмента, Shade Smooth.
2. Текстура: NASA Visible Earth/Blue Marble — NASA обычно в общественном достоянии, но проверь страницу Usage и Credit; CC0 запасной — Solar System Scope как CC BY (требует указания).
3. Shader: Image Texture, Equirectangular, Projection Sphere.
4. Roughness 0.5, Bump из карты высот.
5. Облака: вторая сфера на 1% больше, Alpha из текстуры облаков.
6. Атмосфера: Volume или Fresnel Emission голубой.
errors:
- Шов на меридиане: Mapping Wrap Repeat.
- Всё плоское: поставь свет сбоку.
check:
- Материки на месте, терминатор день-ночь виден.
