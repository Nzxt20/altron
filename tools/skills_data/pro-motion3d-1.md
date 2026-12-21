# область: моушн-3D: After Effects + Blender

### выбор-blender-или-3d-слои-ae
name: Что делать в Blender, а что в AE
keys: blender или after effects, 3d слои ae, когда нужен blender, плоские 3d, настоящий 3d, выбор программы, 3д в блендере или в афтер эффектс
desc: Правило выбора: настоящий объём в Blender, плоская графика с камерой в AE.
when: Задача с 3D и надо решить, где собирать.
steps:
1. Плоские карточки, текст, параллакс с камерой: 3D-слои в AE, Renderer Classic 3D.
2. Объём с фаской, отражения, преломления, тени от предметов: Blender.
3. Вращение предмета вокруг оси со светом: Blender.
4. Фон, титры, свечение, цвет: всегда AE.
5. Если в AE делаешь выдавливание (Cinema 4D renderer), смотри время рендера: больше 10 с/кадр, переходи в Blender.
errors:
- Пытаешься в AE сделать отражение стекла: выглядит картонно.
- Весь титр в Blender ради одной рамки: потеря времени.
check:
- Есть ответ: нужна ли физичность света.
- Время кадра в выбранной программе меньше 10 с.

### экспорт-камеры-blender-в-ae-jsx
name: Камера из Blender в AE файлом .jsx
keys: экспорт камеры, blender to after effects, jsx, камера в ae, addon after effects, перенос камеры, камера из блендера в афтер
desc: Аддон экспортирует камеру и объекты в сценарий .jsx; запускается в AE.
when: Нужен общий ракурс в 3D и композите.
steps:
1. Edit, Preferences, Add-ons: найди «After Effects» (бесплатный, не везде встроен: в 4.x ищи и в Extensions).
2. Не нашёл: используй проверенное бесплатное расширение из каталога Extensions или перенеси ключи вручную.
3. Установи кадры: Frame Start/End, Frame Rate под AE.
4. File, Export, Adobe After Effects (.jsx), укажи камеру и нужные Empty.
5. В AE: File, Scripts, Run Script File, выбери .jsx.
errors:
- Скрипт не запускается: AE Settings, Scripting, Allow Scripts to Write Files.
- Другой fps: ключи съезжают.
check:
- Камера в AE даёт тот же кадр, что в Blender.
- Число ключей равно числу кадров.

### трекинг-камеры-в-blender-solve
name: Трекинг камеры в Blender
keys: motion tracking, трекинг, solve camera, movie clip editor, трекер маркеров, track camera
desc: Восстанавливаем движение камеры по видео.
when: В живое видео нужно вставить 3D.
steps:
1. Switch to Movie Clip Editor, Open, выбери ролик.
2. Detect Features, чтобы набрать 30–50 маркеров.
3. Ctrl+T отслеживает вперёд, Alt+Shift+T назад; удали маркеры, что уехали.
4. Tracking Settings: Keyframe 25, Refine: Focal Length.
5. Solve Camera Motion: Solve Error должен быть ниже 0.5 px.
errors:
- Маркеры по движущимся предметам: ломают решение.
- Фокусное неизвестно: ошибка выше 1 px.
check:
- Solve Error меньше 0.5.
- Тестовый куб стоит на полу без плавания.

### трекинг-blender-сцена-пол-и-масштаб
name: Сцена из трекинга: пол, ось, масштаб
keys: set floor, set origin, set scale, setup tracking scene, пол в трекинге, масштаб трекинга
desc: После Solve задаём пол и размер, чтобы 3D встал в сцену.
when: Трекинг решён, нужно ставить объекты.
steps:
1. Solve Camera, затем Scene Setup: Setup Tracking Scene.
2. Выдели 3 маркера на полу, Set Floor.
3. Один маркер в центр: Set Origin.
4. Два маркера с известным расстоянием: Set Scale.
5. Свяжи Background: Set as Background.
errors:
- Маркеры пола не в одной плоскости: пол наклонён.
- Нет масштаба: падение предметов выглядит мультяшно.
check:
- Куб лежит на полу без дрожи.
- Размеры похожи на реальные (стол 0,75 м).

### перенос-трекинга-в-ae-камера
name: Трекинг Blender в AE: что взять
keys: трекинг в ae, камера из блендера, 3d camera tracker ae, перенос трекинга, фон видео
desc: Два пути: рендерить в Blender поверх плейта или повторить камеру в AE.
when: Видео уже отсняты и тебе нужен композитинг в AE.
steps:
1. Лучше всего рендерить 3D в Blender с прозрачным фоном (Film, Transparent).
2. Плейт кладёшь в AE на низ, рендер сверху.
3. Если нужна камера в AE: экспорт .jsx, камера плюс Null.
4. Альтернатива бесплатная: Effect, Track Camera (3D Camera Tracker) прямо в AE.
5. Совпадение проверь по маркеру на пересечении.
errors:
- Плейт обрезан или растянут: рендер не совпадает.
- Разные fps: скольжение.
check:
- Объект не скользит на 5 секундах.
- Размер кадра плейта и рендера одинаков.

### проходы-рендера-diffuse-glossy-ao
name: Проходы: сборка в AE
keys: render passes, diffuse, glossy, ao, shadow, слои рендера, компоновка проходов, multilayer
desc: Рендер разбит на слои света, чтобы подправить цвет в AE.
when: Нужна гибкая настройка света после рендера.
steps:
1. View Layer, Passes, Light: Diffuse (Direct, Indirect, Color), Glossy, Transmission, Emission, Ambient Occlusion.
2. Output: OpenEXR MultiLayer, Float Half (16).
3. В AE открой EXR как Composition, слои разложатся.
4. Слои Diffuse, Glossy, Emission суммируй режимом Add; не Normal.
5. AO и Shadow ставь режим Multiply с прозрачностью 30–60%.
errors:
- Diffuse без Color-прохода: пятна без текстур.
- Слои в Normal: картинка не совпадает с рендером.
check:
- Сумма проходов совпадает с Combined.
- Слой AO не затемняет блики.

### cryptomatte-маски-объектов-в-ae
name: Cryptomatte: выбрать объект маской
keys: cryptomatte, маска объекта, id маски, извлечь предмет, object index, маска материала
desc: Выбор объекта по имени из рендера без ручной маски.
when: Нужно перекрасить или заблюрить один объект.
steps:
1. View Layer, Passes, Cryptomatte: включи Object и Material.
2. Рендери в EXR MultiLayer.
3. В AE: Effect, Cryptomatte, Layer: слой с проходом.
4. Пипеткой кликни объект: попадёт в Matte Name.
5. Результат выведи в альфу и используй как маску под цвет или блюр.
errors:
- Эффекта нет в старом AE: поставь бесплатный плагин Cryptomatte.
- Сглаживание на краях: включи Matte Only и проверь края.
check:
- Выбранный объект подсвечен в Matte Only.
- Края без пикселей соседних предметов.

### exr-multilayer-и-линейный-цвет
name: EXR и линейный цвет
keys: exr, openexr, linear, 32 bit, линейная работа, scene linear, half float, 32 bpc
desc: Рендер в линейном EXR, чтобы AE считал свет честно.
when: Складываешь свечение, блики и 3D в AE.
steps:
1. Output: OpenEXR MultiLayer, Color Depth Float Half.
2. Codec: ZIP (без потерь) для кадров, DWAA если мало места.
3. В AE: File, Project Settings, Depth 32 bits per channel (Float).
4. Включи Linearize Working Space и Blend Colors Using 1.0 Gamma.
5. Интерпретацию EXR оставь Linear, не меняй.
errors:
- Работа в 8 bpc: полосы на градиентах и пережоги.
- Gamma 1.0 не включена: свечение серое.
check:
- Яркие места держат детали выше 1.0.
- Свечение смешивается без грязной каймы.

### agx-aces-ocio-в-ae
name: AgX или ACES: цвет без расхождений
keys: agx, aces, ocio, управление цветом, view transform, ae color management, фильмик
desc: Один просмотровый цвет для Blender и AE через OCIO.
when: В AE цвет не совпадает с Blender.
steps:
1. Blender 4.x: Render, Color Management, View Transform AgX (по умолчанию).
2. В EXR пиши линейные данные, он преобразование не хранит.
3. AE (версия с OCIO): Project Settings, Color Management, укажи OCIO config.
4. Конфиг Blender лежит в папке datafiles/colormanagement внутри Blender.
5. Display transform в AE: AgX или sRGB, как в Blender.
errors:
- В AE старый конфиг: цвет ярче, контраст другой.
- Рендер PNG с AgX и EXR вперемешку.
check:
- Серая карта одинаковая в обеих программах.
- Белый не уходит в жёлтый.

### альфа-premultiplied-в-ae
name: Альфа: premultiplied и тёмная кайма
keys: альфа, premultiplied, straight, тёмная кайма, ореол, interpret footage, прозрачность рендера
desc: Правильно читаем альфу, чтобы не было каймы.
when: На краях рендера чёрная или белая кайма.
steps:
1. Blender: Film, Transparent; Output Color: RGBA.
2. Blender пишет Premultiplied (Alpha: Premultiplied по умолчанию в EXR).
3. AE: правый клик по футажу, Interpret Footage, Main.
4. Alpha: Premultiplied, Matted With Color: Black.
5. Иногда Guess: проверь края на цветном фоне.
errors:
- Straight выбрано, а файл premultiplied: чёрный ореол.
- Двойная предмножка: края темнее.
check:
- На белом фоне нет чёрной обводки.
- На чёрном фоне нет светлой каймы.

### 3d-текст-и-логотип-в-blender
name: 3D-текст и логотип для заставки
keys: 3d текст, логотип в 3d, svg в blender, выдавить, фаска, bevel, заставка с логотипом
desc: Логотип из вектора или текст превращается в объёмный объект.
when: Нужна заставка с блестящим логотипом.
steps:
1. Логотип: File, Import, Scalable Vector Graphics (.svg), в Illustrator сохрани контуры.
2. Текст: Shift+A, Text, Tab правит, Geometry: Extrude 0.05, Bevel Depth 0.01, Resolution 8.
3. Object, Convert, Mesh для выбора материалов.
4. Масштаб Ctrl+A, Scale: иначе фаска неровная.
5. Материал: Principled BSDF, Metallic 1, Roughness 0.2, HDRI из World.
errors:
- Контуры SVG с пересечениями: дыры.
- Фаска слишком большая: съедает буквы.
check:
- Края ловят блики по всему контуру.
- Нормали наружу: включи Face Orientation.

### облёт-телефона-кривая-скорости
name: Облёт телефона: плавная кривая
keys: облёт камеры, product shot, orbit, graph editor, ease in out, камера вокруг телефона
desc: Камера кружится вокруг предмета с мягким стартом и концом.
when: Нужен продуктовый кадр телефона на 5–6 секунд.
steps:
1. Add, Empty в центр телефона, камера Track To на Empty.
2. Родитель камеры — второй Empty, вращай его по Z от 0° до 120°.
3. Ключи на кадрах 1 и 144 при 24 fps.
4. Graph Editor: выдели ключи, V, Auto Clamped; ручки подправь на ease in/out.
5. Для бесшовного цикла: Shift+E, Make Cyclic.
errors:
- Linear: камера дёргается на старте.
- Камера вращается вокруг камеры, а не предмета.
check:
- Скорость в Graph Editor плавно растёт и падает.
- Телефон всё время в центре кадра.

### motion-blur-в-рендере-или-ae
name: Motion blur: где делать
keys: motion blur, размытие движения, shutter, vector pass, 180 градусов, размытие в рендере
desc: Размытие считаем в рендере, а не после, если есть быстрое движение.
when: Быстрый облёт или вращение выглядит дёрганым.
steps:
1. Cycles: Render, Motion Blur, Shutter 0.5 (угол 180°).
2. Для EEVEE: Motion Blur включи, Steps 1–2.
3. Для AE-слоёв включи значок Motion Blur и Enable Motion Blur в композиции.
4. Shutter Angle композиции 180, Phase −90.
5. Не накладывай блюр AE поверх уже размытого рендера.
errors:
- Двойной блюр: картинка мылится.
- Shutter 1.0 без причины: смазанный кадр.
check:
- Быстрый кадр без стробоскопа.
- Движение остаётся читаемым.

### глубина-резкости-z-проход-ae
name: Глубина резкости по проходу Z
keys: depth of field, z pass, глубина, camera lens blur, blur map, размытие по глубине
desc: Резкость подбираем в AE по карте глубины.
when: Нужно менять фокус после рендера.
steps:
1. View Layer, Passes, Data: Z (или Mist).
2. В EXR Z хранит расстояние в метрах, не 0–1.
3. В AE: Effect, Blur & Sharpen, Camera Lens Blur, Blur Map: слой Z.
4. Перед этим слой Z пропусти через Levels или Remap, чтобы ближнее 0, дальнее 1.
5. Blur Focal Distance ставь пипеткой, Blur Radius 10–30.
errors:
- Z без нормализации: белый кадр, фокус не меняется.
- Размытие захватывает края предмета с ореолом.
check:
- Передний край резкий, фон плавно размыт.
- Ореола вокруг предмета нет.

### свечение-и-блики-в-ae-на-3d
name: Свечение и блики в AE
keys: glow, свечение, блики, lens flare, bloom, optical flares, неон
desc: Свечение накладываем на линейный композит, чтобы оно было физичным.
when: Нужно добавить неон, экран телефона, огонёк.
steps:
1. Работай в 32 bpc с Linear Blend.
2. Effect, Stylize, Glow: Threshold 60%, Radius 40, Intensity 0.8.
3. Glow Based On: Color Channels, Colors: Original Colors.
4. Блик: Effect, Generate, Lens Flare (встроенный), Add над слоем.
5. Мощные блики: Optical Flares от Video Copilot (платно).
errors:
- Glow в 8 bpc: ступени на градиенте.
- Блик поверх всего: убирает контраст.
check:
- Свечение мягко затухает без полос.
- Блик подчёркивает свет, не перекрывает логотип.

### синхронизация-кадров-и-fps-blender-ae
name: Синхронизация кадров и fps
keys: fps, 24 25 30, синхрон, сдвиг на кадр, 23.976, частота кадров, frame rate mismatch
desc: Одинаковый fps и номера кадров в обеих программах.
when: Рендер не попадает по времени или сдвинут на кадр.
steps:
1. Blender: Output, Frame Rate (24, 25, 30), в Custom для 23.976 base 1.001.
2. AE: Composition Settings, Frame Rate то же значение.
3. Старт: у Blender кадр 1, у AE первый кадр имеет время 0: проверь сдвиг.
4. Файл последовательность: Interpret Footage, Frame Rate: Assume to 24.
5. Звук подгони по хлопку на 1 кадр.
errors:
- Blender 24, AE 25: скорость чужая.
- Сдвиг на 1 кадр у тайминга камеры.
check:
- Длина секвенции равна длине композиции.
- Метка на кадре совпадает в обоих.

### shadow-catcher-тени-на-видео
name: Shadow catcher: тень на реальном полу
keys: shadow catcher, тень на видео, интеграция 3d, пол невидимый, тень в живом кадре, отделить тень от объекта
desc: Пол принимает тень от 3D-объекта и остаётся прозрачным.
when: Объект нужно вставить в живое видео.
steps:
1. Cycles: Film, Transparent.
2. Создай плоскость на полу, Object Properties, Visibility, Shadow Catcher.
3. Освещение: HDRI с места съёмки (серый шар или 360-снимок).
4. View Layer, Passes, Shadow Catcher: включи.
5. В AE: тень слоем Multiply поверх плейта, плотность 60–80%.
errors:
- Свет не совпадает: тень в другую сторону.
- Плоскость теряет границу: сделай её больше.
check:
- Тень совпадает с направлением в плейте.
- Объект не парит над полом.

### частицы-geometry-nodes-против-ae
name: Частицы: Geometry Nodes или AE
keys: частицы, geometry nodes, simulation zone, ae particles, искры, пыль, particle world
desc: Решаем, какие частицы делать в 3D, а какие в AE.
when: Нужны искры, пыль, конфетти.
steps:
1. Мелкая декоративная пыль на фоне: AE (CC Particle World, встроено, быстро).
2. Частицы с настоящим светом, тенью и столкновением с объектом: Geometry Nodes.
3. Blender 4.x: Simulation Zone, Distribute Points, Instance on Points.
4. Кеш симуляции: Bake, чтобы повторный рендер был стабилен.
5. Лишние 50 000+ частиц рендерь отдельным слоем.
errors:
- Симуляция без бейка: при рендере другая.
- Частицы 3D, а нужен блюр глубины: нет Z.
check:
- Рендер второй раз выдаёт идентичные частицы.
- Время кадра с частицами не выросло вдвое.

### кривые-и-ease-между-программами
name: Кривые и ease между Blender и AE
keys: easing, ease между программами, кривые анимации, f9, bezier, сглаживание ключей, smoother
desc: Анимацию держи в одной программе, иначе кривая ломается.
when: Камеру анимируешь в Blender, а текст в AE.
steps:
1. Камеру и предметы анимируй в Blender, текст и параметры — в AE.
2. При экспорте .jsx ключи приходят на каждый кадр без кривой.
3. Лишние ключи убери: Window, Smoother, Apply, Tolerance 3–5.
4. Новые ключи в AE: F9 (Easy Ease), Graph Editor для скорости.
5. Время AE и Blender согласуй по хлопку, не по ключам.
errors:
- Ключи на каждом кадре: правка рукой невозможна.
- Смешана анимация одной величины в обеих программах.
check:
- Одна величина анимируется в одной программе.
- Кривая скорости без ступеней.

### рендер-пакетом-на-одном-mac
name: Рендер пакетом на одном Mac
keys: рендер ночью, batch render, командная строка, blender -b, sample, время кадра, render farm
desc: Ночной рендер последовательности без интерфейса.
when: Нужно отрендерить 300+ кадров на одном Mac.
steps:
1. Edit, Preferences, System: Cycles Render Devices, Metal.
2. Render, Sampling: Samples 128–256, включи Denoise (OpenImageDenoise).
3. Output: Overwrite выкл., Placeholders вкл., можно продолжить после обрыва.
4. Терминал: /Applications/Blender.app/Contents/MacOS/Blender -b файл.blend -a.
5. Время кадра умножь на число кадров: 60 с × 300 = 5 часов.
errors:
- Макбук уснул: поставь caffeinate.
- Тесты на 1920, рендер 4K: время вырастет вчетверо.
check:
- Кадры на диске идут подряд.
- Прогноз времени совпадает с запасом.

### ошибки-цвета-при-переносе
name: Ошибки цвета при переносе в AE
keys: цвет не совпадает, washed out, блёклый рендер, гамма, пережог, srgb linear, интерпретация
desc: Разбор частых причин, из-за которых рендер в AE другой.
when: Картинка в AE бледная, тёмная или пережжённая.
steps:
1. Бледный PNG: AgX запечён в PNG, не накладывай ещё одно преобразование.
2. Тёмный EXR: в AE нужен 32 bpc и просмотр sRGB.
3. Пережог бликов: проверь Linearize Working Space.
4. Interpret Footage, Color Management: Input Profile = Linear sRGB для EXR.
5. Сравни кадр с эталоном: серая карта, градиент.
errors:
- Смешаны PNG из AgX и EXR: два разных вида.
- Выключен просмотр цвета в AE.
check:
- Серый и белый одинаковы в обеих программах.
- Градиент без ступенек.

### заставка-с-логотипом-за-день-план
name: Заставка с логотипом: план на день
keys: заставка, интро, логотип 5 секунд, анимация логотипа, процесс, план работы
desc: Порядок, чтобы собрать заставку 5 секунд за один день.
when: Заказ на интро для канала или бренда.
steps:
1. Утром: SVG логотип, 3D-текст, материал металл, HDRI, камера.
2. Анимация камеры 120 кадров, ease, цикл не нужен.
3. Тест рендер 640×360, 32 сэмпла, проверка света.
4. Финал EXR 1920×1080, 128 сэмплов, denoise.
5. AE: цвет, свечение, звук, экспорт H.264.
errors:
- Финальный рендер без теста: перерасход ночи.
- Звук добавлен последним: нет попадания в ритм.
check:
- Ролик 5 с, звук попадает на удар.
- Логотип читается в маленьком окне.
