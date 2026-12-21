# область: моушн-дизайн — продвинутый

### slider-control-и-pick-whip
name: Slider Control и Pick Whip
keys: slider control, pick whip, expression controls, управление выражением, единый ползунок, контроллер
desc: Один ползунок управляет десятком параметров сразу.
when: Когда одну величину (скорость, размер, интенсивность) надо менять в нескольких местах.
steps:
1. Создай Null, назови `CTRL`.
2. Effect > Expression Controls > Slider Control, переименуй в `Amount`.
3. На нужном свойстве нажми Option+клик по секундомеру.
4. Протяни Pick Whip (спираль) на `Amount`.
5. Домножай: `s = effect("Amount")("Slider"); s*2`.
6. Добавь Checkbox Control для включения/выключения эффекта: `if(effect("On")("Checkbox")==1) ...`.
errors:
- Выражение красное: слой или контрол переименован — перетяни Pick Whip заново.
- Ползунок в слое с тем же именем в другом слое: давай контролам уникальные имена.
check:
- Двигаешь один ползунок — меняются все привязанные свойства.

### linear-и-ease-в-выражениях
name: linear() и ease() в выражениях
keys: linear, ease, easeIn, easeOut, remap, переназначение диапазона, interpolation expression
desc: Значение плавно переходит из одного диапазона в другой без ключей.
when: Когда параметр зависит от другого параметра (слайдер, время, позиция).
steps:
1. Option+клик по секундомеру нужного свойства.
2. Время в значение: `linear(time, 0, 2, 0, 100)` — за 2 секунды от 0 до 100.
3. Со сглаживанием: `ease(time, 0, 2, 0, 100)`; `easeIn` — мягкий старт, `easeOut` — мягкий финиш.
4. От слайдера: `s=effect("Amount")("Slider"); linear(s, 0, 100, 20, 80)`.
5. Для массивов (позиция): `linear(time,0,1,[0,0],[960,540])`.
6. Выход за границы обрезается — значения не улетят.
errors:
- Анимация не идёт: t1 и t2 перепутаны местами, поставь t1 меньше t2.
- Резкий скачок: для 2D позиции передай массивы, не числа.
check:
- Значение стартует и стопорится ровно в нужных секундах.

### задержка-и-шлейф-valueAtTime
name: Задержка и шлейф через valueAtTime
keys: valueAtTime, задержка, delay, шлейф, следование, lag expression, хвост
desc: Слой повторяет движение другого слоя с задержкой.
when: Хвост за объектом, цепочка частей, эхо-плашки.
steps:
1. Продублируй слой, который повторяет движение.
2. Option+клик по Position дубля.
3. Введи: `thisComp.layer("Лидер").transform.position.valueAtTime(time-0.1)`.
4. Для цепочки используй `index`: `time-(index-1)*0.05`.
5. Для вращения и масштаба делай то же с их свойствами.
6. Меняй задержку 0.05–0.2 с по вкусу.
errors:
- Следует без задержки: забыл `.valueAtTime(...)` — вставь после Pick Whip.
- Слой улетает за начало: в первые кадры значение берётся до старта, обрежь по `Math.max(0,time-d)`.
check:
- Дубль идёт по тому же пути, но на 3–6 кадров позже.

### каскад-через-index
name: Каскад через index
keys: index, каскад, смещение по слоям, stagger, волна, цепочка
desc: Много слоёв стартуют по очереди с равным шагом без ручного сдвига.
when: Строка иконок, список, сетка карточек.
steps:
1. Выдели слои, поставь их друг под другом в нужном порядке.
2. Анимируй первый слой ключами, остальные пусть повторяют: Copy/Paste ключей.
3. На Opacity или Position каждого слоя поставь `value` + `index` через `valueAtTime`.
4. Например `thisComp.layer(1).transform.opacity.valueAtTime(time-(index-1)*0.08)`.
5. Шаг 0.05–0.1 с — быстрый ритм, 0.15 — размеренный.
6. Для сетки используй `index%5` (колонка) и `Math.floor(index/5)` (строка).
errors:
- Порядок обратный: переверни слои или используй `(thisComp.numLayers-index)`.
- Слой-контроллер тоже сдвигается: исключи его, поставь выше и считай `index-2`.
check:
- Слои вступают по очереди с одинаковым интервалом.

### авто-плашка-sourceRectAtTime
name: Авто-плашка под текст через sourceRectAtTime
keys: sourceRectAtTime, плашка под текст, авто размер, text box, lower third динамический, background auto
desc: Плашка сама подстраивается под длину текста.
when: Титры, подписи, ярлыки с меняющимся текстом.
steps:
1. Создай текстовый слой и Shape layer с прямоугольником.
2. У прямоугольника Option+клик по Size.
3. Введи: `t=thisComp.layer("Text").sourceRectAtTime(time,false); [t.width+60, t.height+30]`.
4. На Position формы: `t=thisComp.layer("Text").sourceRectAtTime(); [t.left+t.width/2, t.top+t.height/2]+thisComp.layer("Text").transform.position`.
5. Скругли углы: Roundness 12–20.
6. Анимируй появление размера слева направо.
errors:
- Плашка смещена: у текста не по центру якорь — считай через `t.left` и `t.top` как выше.
- Не растёт при анимации текста: передай `time`.
check:
- Меняешь текст — плашка тут же повторяет ширину.

### posterizeTime-и-random
name: posterizeTime и random
keys: posterizeTime, random, seedRandom, дрожание, на двойках, шум, wiggle по кадрам
desc: Дрожание и случайности с «рисованным» ритмом и повторяемым результатом.
when: Нужен stop-motion вид или управляемый хаос.
steps:
1. Дрожание на 8 кадров/с: `posterizeTime(8); wiggle(3,20)`.
2. Свойство прыгает случайно каждый кадр: `random(0,100)`.
3. Закрепи случайность: `seedRandom(index,true); random(0,100)` — у каждого слоя своё, но одно и то же при рендере.
4. Для повторяемой выбирай фиксированный seed, не time.
5. Растяни до диапазона: `random([0,0],[1920,1080])`.
6. `posterizeTime(12)` для всей композиции в stylized-стиле.
errors:
- Каждый рендер разный: забыт `seedRandom(...,true)`.
- Дёргается слишком часто: понижай fps в `posterizeTime`, 6–12.
check:
- Дрожание «ступенчатое» и одинаковое при повторном рендере.

### bounce-и-overshoot-выражением
name: Отскок и пружина выражением (bounce, overshoot)
keys: bounce, overshoot, пружина, инерция, spring expression, отскок, колебание
desc: Объект после остановки пружинит и затухает без десятка ключей.
when: Появление иконок, логотипов, плашек с живым «качением».
steps:
1. Поставь 2 ключа Scale (0 и 100).
2. На Scale: Option+клик, введи: `n=0; if(numKeys>0){n=nearestKey(time).index; if(key(n).time>time) n--} if(n>0){t=time-key(n).time; v=velocityAtTime(key(n).time-.001); amp=0.1; freq=3; decay=6; value+v*amp*Math.sin(freq*t*2*Math.PI)/Math.exp(decay*t)}else value`.
3. amp — сила, freq — частота, decay — затухание.
4. Ставь на Slider Controls для быстрой подстройки.
5. Для отскока мяча — аналогично на Position с `Math.abs(...)`.
errors:
- Не качается: у последнего ключа нулевая скорость (стоит Easy Ease) — сделай его линейным или вытяни скорость в Graph Editor.
- Бесконечно трясётся: подними decay до 8–10.
check:
- После остановки 2–3 затухающих колебания.

### essential-properties-и-мастер-композиции
name: Essential Properties и мастер-композиции
keys: essential properties, master properties, мастер-композиция, шаблон, настройки композиции, template
desc: Из одной композиции — множество вариантов без дублирования проектов.
when: Много похожих титров, плашек, заставок.
steps:
1. Собери композицию-шаблон (например, титр).
2. Открой Essential Graphics (Window > Essential Graphics) и добавь Source Text, цвет, размер.
3. Либо правь Essential Properties: Option+клик по свойству вложенной комп — Add to Essential Graphics.
4. Положи комп в основную и правь свойства прямо в таймлайне (`Master Properties` в Effect Controls).
5. Дублируй вложенную комп (Option+drag) — все ссылаются на один шаблон.
6. Правка шаблона обновляет все копии.
errors:
- Свойство не выносится: нельзя вынести эффект без слоя; выноси параметры слоя.
- Правка меняет все копии: используй Essential Properties для различий, шаблон — для общего.
check:
- Меняешь цвет и текст в копии — шаблон и другие копии не меняются.

### precompose-и-структура-проекта
name: Precompose и структура сложного проекта
keys: precompose, прекомпоз, структура проекта, организация, вложенные композиции, nest
desc: Сложный проект читается, не тормозит и не ломается.
when: Больше 30 слоёв или несколько сцен в одном ролике.
steps:
1. Cmd+Shift+C — Precompose; выбирай Move all attributes, чтобы эффекты ушли внутрь.
2. Одна сцена — одна комп: `01_Intro`, `02_Specs`, `03_Outro`.
3. Папки в Project: `Comps`, `Footage`, `Assets`, `Render`.
4. Главная композиция только собирает сцены и звук.
5. Цвета меток слоёв: текст жёлтый, форма синяя, камера красная.
6. Reduce Project и Collect Files в конце.
errors:
- Эффект «залип» на самой комп: переведи в Leave all attributes, если нужна маска или поворот снаружи.
- Хаос в именах: переименуй (Enter) слои по роли.
check:
- Новая сцена открывается и читается без поиска нужного слоя.

### shape-layers-merge-offset-wiggle-zigzag
name: Shape Layers: Merge, Offset, Wiggle, Zig Zag
keys: merge paths, offset paths, wiggle paths, zig zag, pucker bloat, shape operators, модификаторы фигур
desc: Живые фигуры из простых форм без плагинов.
when: Фоны, логотипы, органика, детализированные иконки.
steps:
1. Shape layer: добавь Add > Merge Paths, режим Subtract/Intersect/Exclude Intersections.
2. Add > Offset Paths — расширь/сузь контур, Line Join = Round.
3. Add > Wiggle Paths: Size 4–10, Detail 4, Points Smooth — «рисованная» неровность.
4. Add > Zig Zag: Ridges per segment 6, Points = Corner — волна или пила.
5. Pucker & Bloat ±20 — лепестки.
6. Модификаторы идут сверху вниз, порядок меняет результат.
errors:
- Merge Paths не действует: он должен стоять ниже путей группы.
- Wiggle Paths тормозит: понизь Detail.
check:
- Форма меняется параметрами, а не ручной правкой вершин.

### морфинг-фигур-path
name: Морфинг фигур через Path
keys: морфинг, shape morph, path animation, mask path, первая вершина, set first vertex, transformation
desc: Одна форма плавно превращается в другую.
when: Иконки-трансформеры, логотипы, смена состояний.
steps:
1. Нарисуй две фигуры с одинаковым числом вершин (Pen tool).
2. Выбери Path первой, секундомер на Path, поставь ключ.
3. Скопируй Path второй фигуры (клик по Path > Cmd+C), перейди во времени вперёд, вставь в Path первой (Cmd+V).
4. Кликни правой кнопкой по вершине > Set First Vertex, если крутится странно.
5. Добавь Easy Ease на Path и 12–20 кадров на переход.
6. Для разного числа вершин добавь точки на одной (Add Vertex).
errors:
- Фигура перекручивается: Set First Vertex на ближайших точках.
- Складки: разное число вершин, добавь точки.
check:
- Переход чистый, без перекручивания и складок.

### жидкая-анимация-и-капли
name: Жидкая анимация и «капли»
keys: metaball, капли, жидкость, gaussian blur, simple choker, turbulent displace, liquid, gooey
desc: Круги вязко сливаются, как жидкость.
when: Фоны, переходы, анимированные акценты.
steps:
1. На Shape layer нарисуй круги и анимируй их положение.
2. Сложи слой в Precomp (Cmd+Shift+C).
3. Добавь Gaussian Blur 30–50.
4. Добавь Simple Choker, Choke Matte ~ 80–140: края возвращаются резкими, формы «липнут».
5. Для жидкого края — Turbulent Displace (Amount 15, Size 60).
6. Сверху градиент или Fractal Noise, режим Overlay.
errors:
- Мутные границы: Choker слишком слабый, увеличивай Choke Matte.
- Контур дрожит: у Turbulent Displace включи Pinning.
check:
- Круги при сближении слипаются, при расхождении тянут перемычку.

### свечение-без-плагинов
name: Свечение и глоу без плагинов
keys: glow, свечение, bloom, неон, штатный глоу, blur add, lightsaber
desc: Мягкое свечение без Glow и Deep Glow.
when: Неон, HUD, огни, светящийся текст.
steps:
1. Эффект Glow даёт базу: Threshold 60%, Radius 30–60, Intensity 1.2.
2. Для сильнее: Duplicate слой, режим Add (или Screen), Gaussian Blur 20–60.
3. Третий слой: Blur 100–200, Opacity 30–50 % — широкое свечение.
4. Glow Colors = A & B Colors для цветного ореола.
5. Добавь Exposure +0.5 после Glow.
6. Работай в 16 bpc — иначе полосы.
errors:
- Свечение серое: слой не светлый, подними Brightness перед Glow.
- Полосы на градиентах: 16/32 bpc и Add Noise 1–2 %.
check:
- Яркие места дают мягкое равномерное сияние без ступенек.

### градиенты-и-зерно
name: Градиенты и зерно для «дорогого» вида
keys: gradient ramp, зерно, grain, noise, banding, дорого, film grain, add grain
desc: Фон выглядит глубоким и киношным, без полос.
when: Любые гладкие фоны и титры, которые кажутся «пластиковыми».
steps:
1. Solid + Effect > Generate > Gradient Ramp; цвета близкие по яркости.
2. Добавь второй радиальный градиент (Radial Ramp), режим Overlay.
3. Поверх: Fractal Noise, Contrast 150, Blending Mode Soft Light, Opacity 8–15 %.
4. Или Effect > Noise & Grain > Add Grain, Intensity 0.3.
5. Зерно анимируй: `Evolution` = `time*100`.
6. Применяй на корректирующем слое над сценой.
errors:
- Полосы (banding): 16 bpc + шум 1–2 %.
- Зерно ест текст: опусти Opacity и убери зерно с самого текста.
check:
- При увеличении видно мелкую «плёнку», полос нет.

### set-matte-и-матты
name: Set Matte, альфа и лума-матты
keys: set matte, luma matte, alpha matte, inverted matte, track matte, использовать слой как маску
desc: Форма или текст вырезают изображение без дублирования слоёв.
when: Видео внутри текста, маска по яркости, быстрые вырезы.
steps:
1. Для матта слой над: включи столбец Track Matte (F4).
2. Alpha Matte — по прозрачности, Luma Matte — по яркости; Inverted — наоборот.
3. Альтернатива: Effect > Channel > Set Matte, Take Matte From Layer.
4. Для текста, мелькающего по градиенту, используй Luma и анимируй градиент.
5. Скрой слой-матт (глаз) — он остаётся в силе.
6. Один матт на несколько слоёв: Precompose или Duplicate.
errors:
- Всё пропало: матт выключен глазом — в новых версиях это нормально, проверь режим.
- Края рваные: у матта добавь Feather 1–3 px.
check:
- Видео видно только внутри формы, края чистые.

### обводка-от-руки
name: Обводка и анимация «от руки»
keys: hand drawn, от руки, boil, line boil, wiggle paths, текстура линии, рисованный стиль
desc: Линии выглядят нарисованными карандашом, а не векторными.
when: Объясняющие вставки, схемы, доска.
steps:
1. Shape layer с Stroke; Line Cap Round.
2. Добавь Wiggle Paths: Size 3, Detail 3, Wiggles/Second 8.
3. Анимируй рисование Trim Paths End с Easy Ease.
4. На корректирующий слой: Roughen Edges, Border 3, Scale 150, Evolution = `time*40`.
5. Эффект Turbulent Displace Amount 4 — лёгкий «дрожащий» контур.
6. Чтобы дрожание шло по кадрам: `posterizeTime(8)` на Evolution.
errors:
- Выглядит грязно: уменьши Amount и Border.
- Дрожит слишком быстро: 6–10 fps хватит.
check:
- Линия слегка «дышит», как в рисованной анимации.

### puppet-pin-и-риг-duik
name: Puppet Pin и риг в Duik
keys: puppet pin, duik, риг, персонаж, ik, character rig, bones, анимация персонажа
desc: Плоский персонаж или объект двигается за ключевые точки.
when: Простая анимация персонажа, флага, ткани, талисмана.
steps:
1. Puppet Pin Tool (Cmd+P): ставь точки на суставах слоя.
2. Анимируй точки Position, остальное деформируется.
3. Puppet Starch Tool фиксирует участки, чтобы не плыли.
4. Для скелета: бесплатный Duik Angela — Rigging > Bones/IK и Controllers.
5. Разбей персонажа на слои (рука, предплечье, кисть) и родительствуй через Parent.
6. Анимацию Pin делай на 2–3 ключа с Easy Ease.
errors:
- Резина уходит: добавь Starch на неподвижное.
- IK выворачивает: сначала подпусти сустав (Bend), потом анимируй.
check:
- Конечность гнётся в суставе, остальное не плывёт.

### циклы-и-бесшовность
name: Циклы и бесшовные петли
keys: loop, цикл, бесшовный, seamless, loopOut, loop animation, фон-петля
desc: Анимация бесконечно повторяется без шва.
when: Фоны, GIF, ленты, экранные заставки.
steps:
1. Анимируй период: первый и последний ключ должны совпадать по значению.
2. Для повтора: `loopOut("cycle")`.
3. Для пинг-понга: `loopOut("pingpong")`.
4. Для бесшовного фона дублируй слой со сдвигом на ширину и двигай оба на 1 ширину за цикл.
5. Рендери ровно длину цикла (Work Area).
6. Для шума: `wiggle` не петлится — используй `Evolution` с `time*360` и Cycle Evolution + Random Seed.
errors:
- Видно прыжок: последний кадр равен первому — убери один кадр из рендера.
- Шум не повторяется: включи Cycle Evolution в Fractal Noise.
check:
- При зацикливании в плеере нет скачка.

### свет-тени-3d-и-renderer
name: Свет, тени 3D-слоёв и Renderer
keys: light, тени, 3d layers, cast shadows, cinema 4d renderer, advanced 3d, extrusion, ray-traced
desc: 3D-слои в AE получают свет, тени и объём.
when: Объёмные тексты, сцены с картами и слоями.
steps:
1. Включи 3D у слоёв (куб).
2. Layer > New > Light: Spot или Point, Intensity 100–150, Falloff.
3. Включи Cast Shadows (в Light Options) и у слоя Material Options > Casts Shadows = On.
4. Shadow Diffusion 10–30 — мягкость.
5. Composition Settings > 3D Renderer: Classic 3D (быстро), Cinema 4D / Advanced 3D (выдавливание, отражения), но медленнее.
6. Для объёма текста: Extrusion Depth на Cinema 4D.
errors:
- Теней нет: нужен слой-приёмник позади и включённый Cast Shadows.
- Предпросмотр тормозит: Fast Previews и Draft 3D.
check:
- Объекты отбрасывают мягкую тень на фоновый слой.

### camera-rig-и-глубина-резкости
name: Camera rig, orbit и глубина резкости
keys: camera rig, orbit, dolly, depth of field, dof, blur level, aperture, focus distance
desc: Плавный облёт сцены камерой с размытием вне фокуса.
when: Облёт продукта, 3D-титры, глубокие сцены.
steps:
1. Создай Null (3D) в центре сцены, назови `Orbit`.
2. Камеру сделай дочерней к Null (Parent).
3. Вращай `Orbit` по Y — камера облетает объект.
4. Dolly: двигай Z камеры или Point of Interest.
5. Camera Settings: Enable Depth of Field, Aperture 40–100, Blur Level 100 %.
6. Focus Distance привяжи через `length(position, thisComp.layer("Объект").position)`.
errors:
- Камера улетает в сторону: родителя Null не в центре, поставь Anchor.
- Всё размыто: поменьше Aperture.
check:
- Объект в фокусе, фон мягко размыт, движение плавное.

### шаблон-проекта-и-нейминг
name: Шаблон проекта и нейминг
keys: шаблон проекта, нейминг, организация, template project, папки, студийный процесс
desc: Каждый новый ролик стартует из готовой структуры.
when: Много однотипных проектов, работа в команде.
steps:
1. Создай пустой проект: папки `00_Main`, `01_Scenes`, `02_Assets`, `03_Audio`, `04_Render`.
2. Заготовь композиции 3840x2160 и 1080x1920 с нужным fps.
3. Имена: `ПРОЕКТ_v01_сцена_действие`; версия растёт при каждом заметном сохранении.
4. Слои: `BG`, `Text_Title`, `FX_Glow`, `CTRL_Master`.
5. Сохрани как `template.aep`, дублируй при старте.
6. Раз в день: File > Increment and Save (Cmd+Option+Shift+S).
errors:
- Потерялись файлы: Collect Files в папку проекта.
- Версии перезаписаны: используй Increment and Save.
check:
- Новый человек открывает и сразу находит нужную сцену.

### разбор-референса-покадрово
name: Разбор референса покадрово
keys: референс, покадровый разбор, reference breakdown, study, повторить работу, reverse engineering
desc: Из любой крутой работы вытягиваешь приёмы и тайминги.
when: Хочешь учиться на лучших работах и повторять стиль.
steps:
1. Скачай референс (свой доступ) и открой в DaVinci/AE.
2. Иди по кадрам стрелками, фиксируй: длительность сцен, переходы, кадры на движение.
3. Выпиши: шрифт, цвета, фон, фактуры, эффекты.
4. Определи где изинг, где пауза (hold), где вторичное движение.
5. Пересобери сцену с нуля, затем сравни рядом (Split View).
6. Вынеси 3 приёма в свой шаблон.
errors:
- Копируешь поверхность: ищи причину — ритм, иерархия, контраст.
- Не хватает деталей: замедли 25 %.
check:
- Ты воспроизвёл сцену и объяснил, почему она работает.
