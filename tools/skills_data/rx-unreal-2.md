# область: Unreal Engine

### камера-следит-за-объектом-look-at
name: Unreal: камера следит за телефоном (Look at Tracking)
keys: look at tracking, камера следит за объектом, tracking subject, автонаведение камеры, cine camera следить
desc: Камера сама поворачивается за движущимся объектом.
when: Объект двигается, а камера должна держать его в кадре.
steps:
1. Выдели Cine Camera Actor, в Details найди Look at Tracking Settings.
2. Включи Enable Look at Tracking.
3. В Actor to Track выбери телефон (пипеткой или списком).
4. Поставь Look at Tracking Interp Speed ~5 для плавности (0 = жёстко).
5. Если телефон рамкой смотрит мимо центра, сдвинь Relative Offset (например Z +5).
6. Включи Draw Debug Look at Tracking Position для отладки.
errors:
- камера дёргается: уменьши Interp Speed
- смотрит в пол: у объекта pivot внизу, добавь Relative Offset по Z
check:
- при движении телефона он остаётся в центре кадра

### рэк-фокус-между-объектами
name: Unreal: перевод фокуса (rack focus) в Sequencer
keys: rack focus, перевод фокуса, манул фокус, focus distance, фокус между объектами
desc: Фокус плавно переходит с одного объекта на другой.
when: Нужен кинематографичный перевод резкости.
steps:
1. В Cine Camera: Focus Method = Manual, Aperture ~f/2.0.
2. Добавь камеру в Sequencer, нажми + у Current Focus Distance.
3. Поставь курсор в начало, наведи фокус на первый объект (меряй расстояние в см до него).
4. Сдвинь курсор на 1–2 сек вперёд, поставь расстояние до второго объекта, ключ.
5. Правый клик по ключам > Interpolation > Cubic Auto для мягкости.
errors:
- всё резкое: диафрагма слишком большая (f/8+), сделай f/1.8–2.8
- фокус промахивается: включи Debug Focus Plane и подвинь
check:
- на предпросмотре первый объект размыт, второй резкий

### замедление-времени-time-dilation
name: Unreal: слоу-мо в Sequencer (Time Dilation)
keys: слоу мо, замедление, time dilation, slow motion unreal, замедленная съёмка
desc: Фрагмент сцены идёт в замедлении, камера нормальная.
when: Нужен слоу-мо момент (падение, взрыв, полёт).
steps:
1. Открой Level Sequence, + Track > Time Dilation Track (если нет, включи в Add Track список).
2. Поставь ключ в начале замедления со значением 1.0.
3. Через ~10 кадров ключ 0.2 (в 5 раз медленнее).
4. Перед концом слоу-мо ключ 0.2, потом ключ 1.0.
5. Правый клик по ключам > Interpolation > Cubic для плавного входа.
6. Для Niagara и физики проверь, что Time Dilation на них действует (Warmup).
errors:
- звук не замедлился: звук в Sequencer не подчиняется, замедли в монтаже
- ролик стал короче: рендери с Frame Rate Sequence и проверь Playback Range
check:
- в предпросмотре действие идёт медленнее, возврат плавный

### кривые-ease-in-out-sequencer
name: Unreal: плавный старт и остановка камеры (Curve Editor)
keys: ease in out, curve editor, кривые анимации, плавная камера, график анимации sequencer
desc: Движение камеры стартует и тормозит мягко, без рывков.
when: Камера движется линейно и выглядит как робот.
steps:
1. В Sequencer выдели два ключа Location камеры.
2. Правый клик > Interpolation > Cubic (Auto) или Cubic (User).
3. Открой Curve Editor (иконка кривых в панели Sequencer).
4. Выдели ключ и тяни ручки Безье: в начале касательная пологая, в конце тоже.
5. Нажми `F` (Frame All) для обзора и подправь.
6. Проиграй `Space`, смотри плавность.
errors:
- камера делает «петлю» между ключами: тип Auto, смени на Linear или User
- вращение крутится в обратную сторону: ключи по Rotation, правь значения вручную
check:
- график скорости выглядит как S-образная волна

### рендер-prores-на-mac
name: Unreal: рендер в ProRes через Movie Render Queue на Mac
keys: prores unreal, apple prores, mrq mov, рендер mov, видео вместо png
desc: Готовый .mov ProRes 422/4444 прямо из Unreal.
when: Не хочешь собирать PNG-секвенцию в видео руками.
steps:
1. Edit > Plugins, включи Apple ProRes Media, перезапусти редактор.
2. Открой Movie Render Queue (Window > Cinematics).
3. В Settings нажми + > Apple ProRes Encoder (убери PNG/JPG Output).
4. Codec: Apple ProRes 422 HQ (или 4444 для альфы).
5. Output Resolution 3840x2160, Frame Rate 24.
6. Нажми Render (Local).
errors:
- пункта ProRes нет: плагин не включён или перезапуск не сделан
- файл огромный: возьми 422 вместо 4444
check:
- в папке Saved/MovieRenders лежит .mov, открывается в QuickTime

### моушн-блюр-и-shutter-в-mrq
name: Unreal: мягкий моушн-блюр кино-качества в Movie Render Queue
keys: motion blur mrq, temporal samples, shutter angle, размытие движения, subsamples
desc: Быстрые движения размыты как в кино, без шума и рваности.
when: Движение в рендере выглядит дёрганым или слишком резким.
steps:
1. В Movie Render Queue открой Settings > Anti-aliasing.
2. Spatial Sample Count = 1, Temporal Sample Count = 8 (для финала 16).
3. Camera Shutter Angle = 180 (стандарт кино).
4. Включи Override Anti Aliasing Method = None (если Temporal AA даёт мыло).
5. В Post Process Volume Motion Blur Amount = 0.5.
6. Сделай тест 30 кадров.
errors:
- призраки/шлейфы: подними Temporal Samples
- рендер очень долгий: Temporal 4 для тестов
check:
- у быстрого движения плавный шлейф без ступенек

### анаморфный-кадр-2-39-1
name: Unreal: кинематографичный кадр 2.39:1 с чёрными полосами
keys: 2.39, letterbox, чёрные полосы, constrain aspect ratio, кинокадр, анаморф
desc: Кадр с кинопропорциями и мягким боке.
when: Хочешь «кино-вид» вместо ТВ-пропорций.
steps:
1. Cine Camera > Camera Settings: включи Constrain Aspect Ratio.
2. В Filmback выбери пресет 2.39:1 (или Sensor Width 36, Height 15).
3. Для 4K поставь разрешение 3840x1608 в Movie Render Queue.
4. Aperture f/2.0–2.8, Focal Length 35–50 мм.
5. Post Process Volume: Vignette ~0.3, Film Grain ~0.1.
errors:
- по бокам полосы вместо верха и низа: в Output нужно то же соотношение, что в Filmback
- картинка сжата: сними Squeeze, если не делаешь анаморф
check:
- кадр с пропорциями 2.39:1, полосы сверху и снизу

### экспорт-камеры-sequencer-в-blender
name: Unreal: вывезти камеру из Sequencer в Blender (FBX)
keys: экспорт камеры, fbx camera, камера в blender, camera export unreal, перенос анимации камеры
desc: Камера и её анимация открываются в Blender.
when: Нужно повторить камеру в Blender или композите.
steps:
1. В Sequencer выдели трек камеры.
2. File > Export (или правый клик по Level Sequence) > Export to FBX.
3. Выбери Export Level Sequence Cameras, Export Local Time включи.
4. Сохрани `.fbx`.
5. В Blender: File > Import > FBX, Y Forward, Z Up, Scale 0.01.
6. Совмести кадры: в Blender выставь Frame Rate 24, начало на 0.
errors:
- камера повёрнута на 90°: Axis Forward/Up в импорте
- анимация смещена: Local Time выключен, экспортируй заново
check:
- в Blender камера повторяет путь, как в Unreal

### metahuman-в-проект-fab
name: Unreal: добавить MetaHuman в проект на Mac
keys: metahuman, мета хьюман, quixel bridge metahuman, персонаж metahuman, fab metahuman
desc: Готовый реалистичный персонаж лежит в Content Browser.
when: Нужен человек в кадре без моделирования.
steps:
1. Зайди на metahuman.unrealengine.com, создай и сохрани персонажа (бесплатно, вход Epic).
2. В Unreal открой Window > Quixel Bridge (или Fab в Content Drawer).
3. Раздел MetaHumans > выбери своего > Download (качество Medium, чтобы Mac потянул).
4. Add / Add to Project.
5. Перетащи BP_имя из Content/MetaHumans в сцену.
6. Включи плагины, о которых попросит окно.
errors:
- тормозит: качество Low/Medium, Groom Quality (волосы) снизь
- пустое окно Bridge: войди в Epic Launcher
check:
- персонаж стоит в сцене с волосами и лицом

### lumen-шум-в-тёмных-углах
name: Unreal: убрать шум Lumen в тёмных интерьерах
keys: lumen шум, пятна в тени, мерцание lumen, final gather quality, шум освещения
desc: Тени и углы чистые, без зернистых пятен.
when: В интерьере или ночью свет рябит.
steps:
1. Создай Post Process Volume с Infinite Extent (Unbound).
2. В Global Illumination: Method = Lumen, Final Gather Quality = 2–4.
3. Lumen Scene Detail = 1.5–2, Lumen Scene Lighting Quality = 2.
4. В Movie Render Queue подними Spatial Sample Count до 4 или Temporal 8.
5. Добавь слабый Sky Light, чтобы не было полной темноты.
6. Окно с Rect Light мягче, чем точечный свет.
errors:
- светится сквозь стены: толщина стены меньше 10 см, утолщи
- всё равно шум: рендери через Path Tracer
check:
- на тестовом кадре тени без мерцающих пятен

### ландшафт-из-карты-высот
name: Unreal: ландшафт из карты высот (heightmap)
keys: heightmap, карта высот, ландшафт из png, import landscape, рельеф горы
desc: Реальный рельеф местности как Landscape.
when: Нужны горы или долина как в реальности.
steps:
1. Скачай heightmap (16-bit PNG/RAW, 1009x1009 или 2017x2017) с terrain.party или из Gaea.
2. Включи Landscape Mode (`Shift+2`) > Manage > New > Import from File.
3. Выбери файл, Heightmap Resolution подтянется сам.
4. Scale: Z = 100 примерно, X/Y = 100. Подгони по виду.
5. Нажми Import.
6. Назначи Landscape Material (Auto-material) в параметре Material.
errors:
- ландшафт «ступеньками»: heightmap 8-bit, нужен 16-bit
- слишком высокий: уменьши Scale Z
check:
- горы видны, масштаб правдоподобный рядом с манекеном

### трава-landscape-grass-output
name: Unreal: автоматическая трава на ландшафте
keys: landscape grass output, трава на ландшафте, grass type, автотрава, растительность слой
desc: Трава сама растёт на нужном слое ландшафта.
when: Нужно поле травы без ручной расстановки.
steps:
1. Создай Landscape Grass Type (правый клик в Content > Foliage > Landscape Grass Type).
2. Добавь Grass Variety, выбери меш травы (Fab/Megascans), Density ~200.
3. В Material ландшафта добавь ноду Landscape Layer Sample / Landscape Grass Output.
4. Подключи слой Grass к входу Grass Type, выбери созданный тип.
5. Закрась слой на ландшафте в Paint Mode.
6. Включи Cull Distance 3000–5000 для скорости.
errors:
- травы нет: слой не закрашен или Grass Output не подключён
- тормозит: поднять Cull Distance ниже, Density меньше
check:
- на закрашенных участках растёт трава

### деревья-кистью-foliage-mode
name: Unreal: расставить деревья кистью (Foliage Mode)
keys: foliage mode, расстановка деревьев, кисть деревьев, лес unreal, painting foliage
desc: Лес или камни быстро расставлены кистью.
when: Нужен лес на ландшафте без ручного размещения.
steps:
1. Нажми `Shift+3` (Foliage Mode).
2. Перетащи Static Mesh дерева в зону Drop Foliage Here.
3. Настрой Density ~50, Scale X 0.8–1.3, Random Yaw.
4. Brush Size ~1500, зажми левую кнопку и води по ландшафту.
5. Для стирания: `Shift` + кисть.
6. Включи Cull Distance в параметрах меша.
errors:
- деревья висят в воздухе: Align to Normal включи и проверь Landscape под ними
- падает FPS: используй Nanite-меши
check:
- лес выглядит нерегулярно, деревья на земле

### ассет-из-fab-в-проект
name: Unreal: добавить ассет из Fab / Quixel в проект
keys: fab, quixel megascans, скачать ассет, add to project, бесплатные ассеты epic
desc: Бесплатный 3D-ассет в проекте и готов к сцене.
when: Нужны деревья, камни, дома, поверхности.
steps:
1. Открой Fab (Window > Fab) или fab.com в браузере, войди в Epic.
2. Ищи с фильтром Free и Unreal Engine.
3. Нажми Add to My Library (для бесплатного).
4. В Unreal: Fab-панель > Add to Project (Medium качество для Mac).
5. Найди в Content/Megascans или Content/Fab.
6. Перетащи в сцену, проверь Nanite включён.
errors:
- Add to Project серое: проект не выбран в Epic Launcher / Fab
- ассет розовый: включи плагины Nanite / Substrate по подсказке
check:
- ассет в Content Browser и виден в сцене

### migrate-ассеты-между-проектами
name: Unreal: перенести ассеты в другой проект (Migrate)
keys: migrate, перенос ассетов, копия между проектами, экспорт ассета, миграция ue
desc: Нужные ассеты вместе с зависимостями скопированы в другой проект.
when: Хочешь взять сцену или материал из старого проекта.
steps:
1. Открой старый проект.
2. В Content Browser правый клик по ассету > Asset Actions > Migrate.
3. Проверь список зависимостей, нажми OK.
4. Выбери папку `Content` целевого проекта.
5. Открой новый проект, ассет появится в той же структуре папок.
6. В новом проекте Fix Up Redirectors (правый клик по папке), если что-то сломалось.
errors:
- Migrate не видит проект: выбирай именно папку Content
- версия не совпадает: открой старый проект той же версией UE
check:
- ассет открывается в новом проекте без розовых материалов

### пыль-в-луче-света-niagara
name: Unreal: пылинки в лучах света (Niagara)
keys: пылинки, dust motes, частицы пыли, niagara dust, пыль в воздухе, атмосфера
desc: Мелкие пылинки медленно плавают в воздухе.
when: Нужна кинематографичная атмосфера в интерьере.
steps:
1. Content Browser > Add > FX > Niagara System > Empty / Fountain.
2. Emitter: Spawn Rate ~30, Lifetime 6–10, Sprite Size 0.5–1.5.
3. Add Module > Curl Noise Force (или Vector Noise) с малой силой.
4. Gravity 0, начальная скорость около нуля.
5. Material: Translucent, Unlit с мягкой точкой.
6. Поставь систему в сцену, добавь Volumetric Fog и Spot Light.
errors:
- пылинок не видно: увеличь Sprite Size или яркость материала
- летят вниз: Gravity убери
check:
- пыль мерцает в луче света и не падает

### искры-niagara-сварка
name: Unreal: искры (Niagara Fountain)
keys: искры, sparks unreal, niagara sparks, сварка, огненные частицы, летящие искры
desc: Яркие искры разлетаются и гаснут.
when: Нужны искры кузнеца, металла, сварки.
steps:
1. Add > FX > Niagara System > Fountain.
2. Spawn Rate: Burst Instantaneous, Count ~30–80.
3. Lifetime 0.5–1.2, начальная скорость в диапазоне 300–800.
4. Включи Gravity Force, цвет от жёлтого к оранжевому (Scale Color).
5. Включи Ribbon или Sprite Facing Velocity для следов.
6. Material Emissive с множителем 20–50 (светится).
errors:
- тусклые: Emissive выше, включи Bloom в Post Process
- летят слишком вяло: подними скорость и Drag меньше
check:
- вспышка искр с красивым хвостом, гаснут за секунду

### машина-chaos-vehicle-шаблон
name: Unreal: проект с управляемой машиной (Vehicle Template)
keys: vehicle template, chaos vehicle, управляемая машина, машина unreal, физика автомобиля
desc: Готовая машина с физикой, которую можно ехать с клавиатуры.
when: Нужна живая машина для сцены или записи.
steps:
1. Новый проект: Games > Vehicle > Create.
2. Нажми Play, жми WASD, проверь.
3. Открой Content/VehicleTemplate/Blueprints, найди Pawn машины.
4. В Mesh замени на свой Skeletal Mesh (Fab, Marketplace).
5. Настрой Wheels (радиус, подвеска) и Torque Curve.
6. Для кино: запиши Take Recorder и отдай в Sequencer.
errors:
- колёса в земле: радиус колёс или привязка костей
- машина переворачивается: опусти Center of Mass
check:
- машина едет и поворачивает по клавишам

### машина-по-spline-без-физики
name: Unreal: машина едет по кривой (Spline)
keys: spline, машина по пути, движение по сплайну, car along spline, траектория машины
desc: Машина проезжает по заданной кривой без физики.
when: Нужен предсказуемый проезд машины для кино.
steps:
1. Создай Blueprint Actor, добавь Spline Component и свою машину (Static Mesh).
2. Нарисуй путь в окне (Alt+drag на точке — добавить).
3. В Event Graph добавь Timeline с float 0–1 за 8 сек.
4. Умножь на длину сплайна (Get Spline Length).
5. Set Actor Location/Rotation из Get Location/Rotation at Distance Along Spline.
6. Запусти Timeline на Begin Play.
errors:
- машина едет боком: поверни меш на 90° внутри Blueprint
- рывки: включи Smooth у Timeline-кривой
check:
- машина едет вдоль кривой по повороту

### краска-кузова-clear-coat
name: Unreal: автомобильная краска с лаком (Clear Coat)
keys: car paint, clear coat, краска машины, металлик, лак кузов, материал машины
desc: Блестящий кузов с глянцевым лаком и бликами.
when: Нужна реалистичная краска автомобиля.
steps:
1. Создай Material, в Details > Shading Model = Clear Coat.
2. Base Color — выбранный цвет, Metallic ~0.8, Roughness ~0.3.
3. Clear Coat = 1, Clear Coat Roughness = 0.03.
4. Добавь Normal с мелкой флейк-текстурой (Flake) для металлика.
5. Сделай Material Instance и вынеси Base Color параметром.
6. Для бликов поставь HDRI и Reflection Capture.
errors:
- блеска нет: поменяй Roughness на меньше и проверь HDRI
- серый вместо цвета: Metallic слишком высокий
check:
- на кузове чёткий лаковый блик и цвет внутри

### ночная-машина-с-фарами
name: Unreal: фары и габариты ночью (Spot Light)
keys: фары, headlights, ночная дорога, spot light фары, свет фар
desc: Машина ночью светит фарами и отбрасывает свет на дорогу.
when: Ночной кадр с машиной.
steps:
1. Поставь два Spot Light перед фарами, привяжи (Attach) к кузову.
2. Intensity 10000–20000 cd, Outer Cone Angle 40, Inner 20.
3. Attenuation Radius ~3000, Source Radius 5.
4. Включи IES Profile (Fab) для формы луча.
5. Для видимого луча включи Volumetric Scattering и туман.
6. Добавь красные Point Light для задних габаритов с низкой Intensity.
errors:
- свет сквозь капот: Cast Shadow включи
- слишком ярко: снизь Intensity, поставь Exposure Compensation
check:
- на мокрой дороге виден свет фар

### сохранить-скриншот-высокого-разрешения
name: Unreal: быстрый кадр High Resolution Screenshot
keys: high resolution screenshot, скриншот unreal, превью 4k, скрин вьюпорта, кадр для обложки
desc: Одиночный кадр высокого качества из вьюпорта.
when: Нужна обложка, превью или тест без полного рендера.
steps:
1. В вьюпорте нажми на меню (три полоски) > High Resolution Screenshot.
2. Screenshot Size Multiplier: 2 (для 4K из HD).
3. Включи Include Buffer Visualization Targets, если нужны слои.
4. Нажми Capture.
5. Файл лежит в `Saved/Screenshots/Mac`.
6. Для камеры из Sequencer: выбери Pilot Camera (иконка камеры) и снимай оттуда.
errors:
- кадр размытый: не дождался загрузки текстур, подожди 5 сек
- чёрный экран: выключи Game View или включи Realtime
check:
- PNG нужного размера без интерфейса
