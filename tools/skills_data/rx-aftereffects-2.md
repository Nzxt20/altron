# область: After Effects — рецепты

### вставка-текста-в-сцену-planar-tracker
name: Вставка текста в сцену (Mocha) в After Effects
keys: текст в сцене, track text, mocha, planar tracker, надпись на стене, Track Camera
desc: Надпись приклеена к плоскости в видео (стена, экран, стол).
when: Нужно поставить плашку или текст на плоскую поверхность в съёмке.
steps:
1. Выдели клип, Animation > Track in Mocha AE (Mocha AE встроен в AE).
2. В Mocha нарисуй сплайн по плоскости, нажми Track Forward, проверь на всех кадрах.
3. Нажми Surface и подгони углы surface по краям плоскости.
4. В AE: Export Tracking Data > Corner Pin, Copy; на слой текста Effect > Distort > Corner Pin, выдели и Paste (Cmd+V) ключи.
5. Добавь Motion Blur и Grain под зерно клипа, подгони цвет Curves.
errors:
- Трекер соскакивает: сузи сплайн до части поверхности без бликов.
- Текст дрожит: включи Smooth в Mocha или Remove Noise на ключах.
check:
- Текст не «плывёт» относительно плоскости при движении камеры.

### субтитры-из-srt-в-after-effects
name: Субтитры из SRT в After Effects
keys: субтитры SRT, srt в after effects, импорт субтитров, титры из файла, captions
desc: Субтитры из файла `.srt` оформлены в нужный стиль.
when: Есть готовый SRT и нужны стильные субтитры для Shorts.
steps:
1. Надёжный путь: импортируй SRT в Premiere (File > Import), получится Captions-дорожка.
2. Во вкладке Essential Graphics смени шрифт, цвет и фон субтитров.
3. Нужна анимация: Graphics > Upgrade Captions to Graphics, затем правь как обычный текст.
4. Экспортируй в Premiere с Burn Captions Into Video, или Dynamic Link в AE.
5. В AE-версиях с поддержкой Captions можно импортировать SRT напрямую через File > Import.
errors:
- Кириллица квадратами: выбери шрифт с кириллицей (Inter, Roboto).
- Время сбито: проверь fps проекта и таймкоды SRT.
check:
- Первая и последняя реплики совпадают с речью.

### аудиоспектр-audio-spectrum
name: Аудиоспектр для подкаста в After Effects
keys: audio spectrum, аудиоспектр, эквалайзер, визуализация звука, волна голоса, подкаст
desc: Звук превращается в анимированные столбики или волну.
when: Нужен видеоряд для аудио или подкаста.
steps:
1. Импортируй аудио в композицию; Layer > New > Solid, чёрный.
2. На солид Effect > Generate > Audio Spectrum; Audio Layer = твоя дорожка.
3. Start Frequency 20, End Frequency 8000; Maximum Height 3000; Thickness 8.
4. Display Options: Analog Lines или Digital; Side Options: Side A&B.
5. Цвета Inside Color/Outside Color под бренд, затем Glow для красоты.
errors:
- Спектр еле двигается: подними Maximum Height, понизь End Frequency.
- Спектр пустой: проверь, что слой аудио включён и в нужной композиции.
check:
- Столбики растут на громких словах, на паузах опускаются.

### пульсация-под-бит-аудио-в-ключи
name: Пульсация под бит в After Effects
keys: под бит, audio to keyframes, пульсирует под музыку, bpm, beat sync
desc: Логотип или фон пульсирует в ритм музыки.
when: Нужен визуал, который двигается вместе с битом.
steps:
1. Правый клик по аудиослою: Keyframe Assistant > Convert Audio to Keyframes.
2. Создастся слой Audio Amplitude с Slider Control Both Channels.
3. Scale логотипа: Alt+клик, `s=thisComp.layer("Audio Amplitude").effect("Both Channels")("Slider");[100+s*0.4,100+s*0.4]` (подгони множитель).
4. Либо ручной ритм: Alt+клик Scale, `100+10*Math.pow(Math.abs(Math.sin(time*Math.PI*(120/60))),8)` — для 120 BPM.
5. Сгладь: `smooth(0.1,3)` добавь к значению.
errors:
- Пульсация слишком резкая: добавь smooth() или снизь множитель.
- Не попадает в бит: подгони BPM или сдвинь audio ключи на 1-2 кадра.
check:
- Каждый удар бита совпадает с пиком Scale.

### анимированный-фон-градиент
name: Анимированный фон-градиент в After Effects
keys: градиентный фон, animated gradient, переливающийся фон, gradient ramp, живой фон
desc: Плавно меняющийся цветной фон для заставок и Shorts.
when: Нужен бесплатный красивый фон без видео.
steps:
1. Layer > New > Solid, на него Effect > Generate > Gradient Ramp.
2. Start Color и End Color выбери из палитры бренда.
3. Анимируй Start of Ramp и End of Ramp по кругу, ключи или `wiggle(0.3,300)`.
4. Добавь Effect > Noise & Grain > Noise (Amount 3%) против бандинга.
5. Для «дорогого»: Effect > Blur > Fast Blur 50 на копию с режимом Soft Light.
errors:
- Видны полосы градиента: добавь Noise 2–4% и работай в 16 bit.
- Цвета тусклые: проверь, что режим Normal и цвета светлые.
check:
- Движение плавное, без видимых полос.

### экспорт-gif-из-after-effects
name: Экспорт GIF в After Effects
keys: gif, экспорт gif, анимированная гифка, сделать gif, loop gif
desc: Лёгкий циклический GIF из композиции.
when: Нужен GIF для сайта, чата или Telegram.
steps:
1. Композицию сделай короткой (до 5 с), 480–720 px шириной, 15–24 fps.
2. Composition > Add to Adobe Media Encoder Queue (Cmd+Alt+M); в AME формат Animated GIF.
3. Если GIF нет в списке (новая версия), экспортируй MP4 и конвертируй: `ffmpeg -i in.mp4 -vf "fps=15,scale=480:-1" out.gif`.
4. Для качества: `ffmpeg -i in.mp4 -vf "fps=15,scale=480:-1,split[a][b];[a]palettegen[p];[b][p]paletteuse" out.gif`.
5. Проверь размер файла, нужное до 5 МБ.
errors:
- Гифка тяжёлая: уменьши размеры и fps, упрости фон.
- Цвета грязные: используй palettegen/paletteuse.
check:
- Файл зацикливается без скачка и весит нужный размер.

### вертикальный-shorts-из-горизонтального
name: Вертикальный Shorts из горизонтального в After Effects
keys: auto reframe, вертикальное видео, shorts 9:16, перекадрировать, горизонтальное в вертикальное
desc: Горизонтальный ролик превращён в 1080×1920 с лицом в кадре.
when: Нужно сделать Shorts из обычного ролика.
steps:
1. Composition > New Composition 1080×1920, 30 fps; брось горизонтальный клип.
2. Scale клипа поставь так, чтобы высота заполняла кадр (около 178% от 1080p).
3. Анимируй Position X, чтобы держать героя в кадре; либо Track Motion по лицу.
4. Фон: дубль клипа Scale 250% с Gaussian Blur 80 и Opacity 60% под основным.
5. Субтитры и важное держи в центральной зоне, не ниже 15% и не выше 12%.
errors:
- Картинка мыльная: возьми исходник 4K или не увеличивай больше 200%.
- Текст закрыт интерфейсом Shorts: оставь внизу ~250 px и справа ~120 px свободными.
check:
- Герой всегда в кадре, нет чёрных полос.

### караоке-субтитры-слово-за-словом
name: Караоке-субтитры по словам в After Effects
keys: караоке субтитры, слова подсвечиваются, word highlight, субтитры Shorts, активное слово
desc: Слово в субтитре подсвечивается в момент произнесения.
when: Субтитры в Shorts, чтобы держать внимание.
steps:
1. Для каждой фразы создай один текстовый слой.
2. Animate > Fill Color: цвет подсветки; Add > Selector > Range.
3. Range Selector > Based On: Words; Start/End анимируй так, чтобы Start двигался по словам.
4. Easy: Advanced > Shape Square, Smoothness 0%, Units — Index; задай Start 0 > N слов.
5. Для скорости: Whisper или VEED распознают слова и отдают SRT, в AE расставь ключи по таймкодам.
errors:
- Подсвечиваются буквы: Based On Words, не Characters.
- Слово подсвечено раньше: сдвинь ключи на 2–3 кадра вправо.
check:
- Активное слово совпадает с голосом.

### фото-слайдшоу-эффект-кена-бернса
name: Слайд-шоу фото с эффектом Кена Бёрнса в After Effects
keys: ken burns, слайдшоу, зум по фото, архивные фото, slideshow, панорама по фото
desc: Серия фото с плавным наездом и стыками.
when: Делаешь исторический ролик из архивных фото.
steps:
1. Импортируй фото; перетащи в композицию, Scale 105% к 115% (чуть больше кадра).
2. Position и Scale: ключи на каждом фото, Easy Ease, разные направления.
3. Выдели слои: Animation > Keyframe Assistant > Sequence Layers, Overlap с Cross Dissolve.
4. Добавь Film Grain: Effect > Noise & Grain > Add Grain, Tint Sepia (Tint).
5. Лёгкая виньетка: Adjustment Layer + Ellipse Mask Inverted + Gaussian Blur.
errors:
- Фото вылезает чёрным краем: Scale больше 100% в начале и конце.
- Дёрганье: Easy Ease и Motion Blur.
check:
- Каждое фото движется 4–6 с и без чёрных краёв.

### состаривание-кадра-под-архив
name: Состаривание кадра под архив в After Effects
keys: старое кино, archive film, состарить видео, плёнка, царапины, sepia
desc: Современный кадр выглядит как архивная плёнка.
when: Исторические вставки, воспоминания, ретро-эффект.
steps:
1. Adjustment Layer над клипом: Effect > Color Correction > Tint, Black Map to коричневый, White Map to кремовый.
2. Effect > Noise & Grain > Add Grain, Intensity 0.5, Size 1.5.
3. Effect > Time > Posterize Time 12 fps, чтобы дёргалось.
4. Лёгкое мерцание: Effect > Color > Exposure, Exposure `wiggle(10,0.15)`.
5. Виньетка: Ellipse Mask Inverted, Feather 300, Opacity 40% с чёрным и режим Multiply; царапины — готовый оверлей (free film dust) в Screen.
errors:
- Выглядит грязно: убавь Grain и Exposure wiggle.
- Цвета слишком коричневые: убавь Tint Amount до 70%.
check:
- Видны зерно, мерцание и виньетка, но герои читаются.

### затемнить-фон-выделить-героя
name: Затемнить фон и выделить героя в After Effects
keys: выделить человека, spotlight, затемнение фона, обводка героя, подсветка героя
desc: Фон вокруг героя темнеет, у героя появляется контур.
when: Нужно обратить внимание на человека в архивном кадре.
steps:
1. Двойной клик по клипу > Roto Brush Tool, закрась героя, дождись Propagation, нажми Freeze.
2. Дубль клипа снизу: Effect > Color Correction > Exposure −2 и Saturation (Hue/Saturation) −60.
3. Верхний слой (герой) оставь яркий с Roto Brush-маской.
4. Контур: на слой героя Layer Styles > Stroke, Position Outside, 4 px.
5. Подсветка: Layer Styles > Outer Glow.
errors:
- Контур дрожит: Refine Soft Matte и Refine Edge Tool.
- Волосы с ореолом: Feather 2 и Choke Matte.
check:
- Герой яркий, фон тёмный, края ровные.

### таблица-характеристик-телефона
name: Таблица характеристик телефонов в After Effects
keys: таблица характеристик, spec table, сравнение характеристик, характеристики телефона, specs
desc: Строки характеристик двух телефонов по очереди появляются.
when: Сравнение двух телефонов в обзоре.
steps:
1. Сетка: три колонки (название, телефон A, телефон B), текстовые слои.
2. Каждой строке Position X 100 px и Opacity 0 > 100, 8 кадров.
3. Sequence Layers на строках, шаг 6 кадров.
4. Победитель строки: зелёная плашка Scale X 0 > 100 слева.
5. Итоговые очки Slider Control, как у счётчика.
errors:
- Колонки съезжают: выравнивай текст через Paragraph и один Anchor.
- Строки в один кадр: Sequence Layers перепроверь Overlap.
check:
- Таблица читается 3 секунды без движения.

### отсчёт-3-2-1-таймер
name: Отсчёт 3-2-1 и таймер в After Effects
keys: отсчёт, countdown, обратный отсчёт, 3 2 1, таймер, секундомер
desc: Цифры отсчёта в кадре с анимацией.
when: Нужно начало ролика или тест «сколько держит батарея».
steps:
1. Текст с цифрой; Source Text Alt+клик: `Math.max(0,3-Math.floor(time))`.
2. Для таймера мм:сс: `t=Math.floor(time);m=Math.floor(t/60);s=t%60;("0"+m).slice(-2)+":"+("0"+s).slice(-2)`.
3. На каждую секунду «поп»: Scale `100+30*Math.max(0,1-(time%1)*4)`.
4. Кольцо вокруг: Ellipse с Trim Paths End 100 > 0 за секунду.
5. Звуки: tick на каждую цифру.
errors:
- Цифры скачут по ширине: моноширинный шрифт.
- Отсчёт идёт с 0: проверь Math.floor(time), старт слоя в 0 с.
check:
- Цифры меняются ровно раз в секунду.

### эффект-vhs-и-старого-телевизора
name: Эффект VHS и старого телевизора в After Effects
keys: vhs, старый телевизор, crt, помехи, ретро эффект, scanlines
desc: Картинка с полосами, цветовыми сдвигами и шумом как у VHS.
when: Ретро-вставка, флэшбэк, стилизация.
steps:
1. Adjustment Layer: Effect > Distort > Wave Warp, малая амплитуда по горизонтали.
2. Effect > Noise & Grain > Noise 8%, затем Blur > Fast Blur по горизонтали 3.
3. Хроматические края: дубль слоя, режим Screen, красный и голубой Channel Mixer, смести по X на 4 px.
4. Строки: Solid + Effect > Generate > Grid, толщина 1 px, Opacity 15%.
5. Time > Posterize Time 12 и тряска полосы Position `wiggle(4,6)`.
errors:
- Эффект слишком грязный: убавь Noise и Wave Warp.
- Картинка тёмная: подними Exposure и убери Multiply.
check:
- Видны полосы и цветные края, текст читаем.

### линия-сканирования-проявление-телефона
name: Сканирующая линия открывает телефон в After Effects
keys: scan line, сканирование, луч сканера, проявление объекта, reveal scan
desc: Светящаяся линия проходит по телефону и открывает его.
when: Заставка с презентацией телефона.
steps:
1. Фото телефона; дубль слоя с контурным видом: Effect > Stylize > Find Edges, Invert.
2. Над ними светящаяся линия: Rectangle shape 4 px на всю высоту, Glow.
3. Position X линии: ключи слева направо, 1.5 с, Easy Ease.
4. На верхнем слое Rectangle Mask или Linear Wipe: Wipe Angle 90, Transition Completion 0 > 100 синхронно линии.
5. Добавь HUD-метки: тонкие линии и цифры.
errors:
- Линия опережает: ключи Transition Completion и Position X в одни и те же кадры.
- Свечение режет края: Glow Radius меньше.
check:
- Область слева от линии показывает финальный вид.

### анимация-зарядки-батареи
name: Анимация зарядки батареи в After Effects
keys: батарея, заряд, battery animation, зарядка, процент заряда
desc: Иконка батареи заполняется с процентами.
when: Обзор по автономности, тест зарядки.
steps:
1. Shape: Rectangle с Roundness для корпуса, маленький прямоугольник для плюса.
2. Внутри заливка — Rectangle, Scale X 0 > 100 слева (Anchor слева).
3. Цвет: Fill Color Alt+клик, `linear(t,0,100,[1,0,0,1],[0,1,0.3,1])` с Slider.
4. Проценты: текст со Slider, как у счётчика.
5. Молния: Pen Tool, Opacity с wiggle при зарядке.
errors:
- Заливка выходит за корпус: маской по корпусу или Track Matte.
- Цвет не плавный: проверь linear() и значения в 0-1.
check:
- На 100% заливка полностью в контуре.

### запикать-звук-плашка-и-бип
name: Запикать слово: бип и плашка в After Effects
keys: запикать, bleep, цензура, beep, закрыть слово, плашка на рту
desc: Слово заглушено бипом, на экране плашка.
when: Нужно скрыть нецензурное слово в ролике.
steps:
1. Найди слово и поставь маркеры (`*`) на начало и конец.
2. Разрежь аудиослой (Cmd+Shift+D) в этих точках и удали кусок со словом.
3. Положи бип 1000 Гц: готовый файл `beep.wav` по длине слова.
4. Плашка: Rectangle shape с Effect > Stylize > Mosaic или сплошным цветом на 6–10 кадров.
5. В субтитре замени слово на `****`.
errors:
- Остался кусок слова: расширь вырез на 2 кадра с каждой стороны.
- Бип слишком громкий: Audio Levels −15 dB.
check:
- Слова не слышно, слышен только бип.

### анимация-кольца-загрузки
name: Анимация загрузки (spinner) в After Effects
keys: spinner, прелоадер, loader, крутящееся кольцо, анимация загрузки, loading
desc: Крутящееся кольцо загрузки в цикле.
when: Показ загрузки приложения или места для интерфейса.
steps:
1. Ellipse без заливки, Stroke 10 px, Round Cap.
2. Add > Trim Paths: Start 0%, End 25%.
3. Offset Alt+клик, `time*360`.
4. Для «дышащей» дуги: End `30+20*Math.sin(time*3)`.
5. Цвет и Glow по бренду, длительность цикла 2 с.
errors:
- Крутится рывками: Offset только через выражение, без ключей Linear 0 > 360 на ограниченной длине.
- Дуга сильно скачет: обрежь амплитуду sin.
check:
- Цикл бесшовный.

### текст-за-человеком
name: Текст за человеком в After Effects
keys: текст за спиной, text behind person, титры за героем, roto brush, глубина
desc: Название идёт позади героя, он частично закрывает буквы.
when: Заглавный кадр, обложка, интро.
steps:
1. Клип с героем: Roto Brush Tool, закрась героя, Freeze.
2. Дубль клипа: нижний слой — фон, верхний — только герой (с Roto-маской).
3. Текст положи между ними по слоям.
4. Добавь мягкую тень текста (Drop Shadow) и Gaussian Blur 0.5.
5. Проверь на RAM Preview (0 на цифровой клавиатуре).
errors:
- Видны края: Refine Edge Tool по волосам.
- Герой дрожит: пройди Propagation заново, исправь ключи.
check:
- Герой закрывает буквы там, где он перед ними.

### двойник-клон-себя-в-кадре
name: Двойник: клон себя в кадре в After Effects
keys: клон, двойник, clone yourself, два раза в кадре, дубль героя
desc: Один человек дважды в одном кадре.
when: Нужен трюк «я и мой двойник».
steps:
1. Снимай со штатива; два дубля, герой слева и справа.
2. Оба клипа в одной композиции, второй выше.
3. Маска Pen Tool вокруг героя из второго клипа, Mask Feather 40.
4. Поправь Exposure и Curves для совпадения света.
5. Разделяющая линия не должна пересекать героя; при пересечении используй Roto Brush.
errors:
- Видна линия склейки: увеличь Feather и сдвинь маску.
- Различие света: Curves на втором слое.
check:
- Склейки не видно, тени ложатся одинаково.

### замена-клипа-dynamic-link-premiere
name: Dynamic Link: AE и Premiere в After Effects
keys: dynamic link, replace with after effects, premiere в ae, ae из премьера, связка
desc: Клип из Premiere открывается в AE и обновляется без рендера.
when: Нужен эффект AE на одном клипе из монтажа.
steps:
1. В Premiere правый клик по клипу > Replace With After Effects Composition.
2. Сохрани проект AE; AE откроется с композицией.
3. Работай в AE, возвращайся в Premiere — клип обновлён.
4. Дождись проигрывания (кэш), затем экспортируй.
5. Для надёжности: перед экспортом Render and Replace.
errors:
- Тормозит: отключи Dynamic Link кэш или сделай Render and Replace.
- Потеряна связь: открывай проект AE с Premiere, не перемещай файл.
check:
- Изменения из AE видны в Premiere.

### убрать-объект-content-aware-fill
name: Убрать объект из видео (Content-Aware Fill) в After Effects
keys: удалить объект, content aware fill, убрать лого, убрать человека, заполнение
desc: Лишний объект исчезает из видео автоматически.
when: Нужно убрать провод, логотип или случайного человека.
steps:
1. Нарисуй маску вокруг объекта, Mask Mode: Subtract.
2. Если объект движется: правый клик по маске > Track Mask.
3. Window > Content-Aware Fill, Fill Method: Object, Alpha Expansion 10.
4. Нажми Generate Fill Layer.
5. Проверь покадрово, при необходимости выбери Reference Frame и нарисуй его в Photoshop.
errors:
- Заливка мерцает: Lighting Correction выставь Low, Fill Method Object.
- Долго считает: сузь Work Area до нужного отрезка.
check:
- Объекта не видно на всех кадрах.
