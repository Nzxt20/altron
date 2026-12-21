# область: Premiere Pro

### premiere-экспорт-srt-субтитров
name: Premiere Pro: экспорт субтитров в SRT
keys: экспорт субтитров SRT Premiere, Export Captions, файл субтитров для YouTube, sidecar SRT, субтитры отдельным файлом
desc: Файл .srt с субтитрами для загрузки на YouTube.
when: Субтитры уже есть в Captions, нужен отдельный файл.
steps:
1. Открой панель Captions (Window > Captions and Graphics или Text).
2. Проверь текст и тайминг каждой строки.
3. File > Export > Captions.
4. Format: SubRip Subtitle (.srt), Frame rate как у секвенции.
5. Сохрани рядом с видео.
6. На YouTube: Studio > Subtitles > Upload file > With timing.
errors:
- Кракозябры: сохрани как UTF-8 в текстовом редакторе.
- Тайминг уехал: проверь, что секвенция начинается с 0.
check:
- SRT открывается в блокноте, нумерация и время идут по порядку.

### premiere-импорт-srt-перевод
name: Premiere Pro: импорт готового SRT в таймлайн
keys: импорт SRT Premiere, субтитры из Whisper, перевод субтитров на узбекский, загрузить свой SRT, Import Captions
desc: Готовые субтитры (например, из Whisper) на таймлайне Premiere.
when: Автораспознавание не знает язык или нужен свой перевод.
steps:
1. Подготовь .srt (Whisper, переводчик или ручной).
2. File > Import, выбери .srt.
3. Файл появится в Project как Captions.
4. Перетащи на дорожку над видео (Captions).
5. Формат: Subtitle или Open Captions (выжженные).
6. Правь текст в панели Captions.
errors:
- Не импортируется: проверь расширение и кодировку UTF-8.
- Не совпал тайминг: сдвинь клип субтитров вместе.
check:
- Каждая реплика на экране совпадает с голосом.

### premiere-стиль-субтитров-burn-in
name: Premiere Pro: стиль выжженных субтитров
keys: стиль субтитров Premiere, шрифт субтитров, Open Captions, burn-in субтитры, красивые субтитры в Shorts
desc: Субтитры с нужным шрифтом и фоном, вшитые в картинку.
when: Нужны крупные субтитры для Shorts или Reels.
steps:
1. Импортируй или создай субтитры (Captions).
2. Открой Essential Graphics > Edit для дорожки Captions.
3. Выбери шрифт, размер 60–80 для 1080×1920, жирный.
4. Включи Stroke 4–6 px и Shadow.
5. Для плашки включи Background, Opacity 60%.
6. Для вшивания при экспорте включи Captions: Burn Captions Into Video (на вкладке Captions в Export).
errors:
- Текст выходит за края: уменьши размер и подними выше от нижней границы.
- Субтитры не видны в экспорте: включи Burn Captions.
check:
- Текст читается на светлом и тёмном фоне.

### premiere-q-w-ripple-trim
name: Premiere Pro: быстрая чистка пауз клавишами Q и W
keys: Ripple Trim Premiere, Q W монтаж, вырезать паузы Premiere, убрать тишину между репликами, быстрый монтаж интервью
desc: Быстро убранные паузы и дубли без лезвия.
when: Нужно ускорить грубую нарезку на таймлайне.
steps:
1. Поставь playhead на конец паузы или начало нужной фразы.
2. Q — Ripple Trim Previous Edit to Playhead (обрежет слева и сдвинет).
3. W — Ripple Trim Next Edit to Playhead (обрежет справа).
4. Для аккуратной склейки перед этим выбери дорожки, а остальные заблокируй (замок).
5. Для паузы внутри клипа: Cmd+K, затем Q и W.
6. Прокрути и проверь на слух.
errors:
- Сдвинулись другие дорожки: заблокируй их замком.
- Q не работает: выбери целевую дорожку.
check:
- Пауз нет, звук не обрывается.

### premiere-монтаж-под-ритм-маркеры
name: Premiere Pro: монтаж под ритм музыки по маркерам
keys: маркеры музыки Premiere, монтаж по битам, M маркер, склейки по ритму, Snap Premiere
desc: Склейки точно на ударах музыки.
when: Видео-подборка или заставка должна идти в ритм.
steps:
1. Положи музыку на таймлайн.
2. Нажми Space, на каждый удар жми M — появятся маркеры.
3. Включи Snap (S), чтобы клипы прилипали к маркерам.
4. Перетащи клипы краями к маркерам.
5. Для точной подгонки используй Shift+Q/W или Trim.
6. Лишние маркеры удали: Option+Cmd+M.
errors:
- Маркеры в неправильных местах: передвинь их мышью.
- Клипы не прилипают: включи Snap (S).
check:
- Смена кадра совпадает с ударом на слух.

### premiere-relink-media
name: Premiere Pro: подключить потерянные файлы
keys: Media Offline Premiere, Link Media, потерялись файлы, красный экран Media Offline, relink Premiere
desc: Клипы снова подключены после переноса папки.
when: Premiere показывает Media Offline после перемещения файлов.
steps:
1. В проекте выдели красные клипы.
2. Правый клик > Link Media.
3. Нажми Locate, выбери найденный файл в новой папке.
4. Оставь включённым Relink others automatically.
5. Нажми OK.
6. Сохрани проект Cmd+S.
errors:
- Не находит: проверь, что внешний диск подключён.
- Переименовали файл: найди вручную и укажи.
check:
- Красных клипов нет, видео проигрывается.

### premiere-lumetri-баланс-белого
name: Premiere Pro: баланс белого пипеткой в Lumetri
keys: баланс белого Premiere, WB Selector, жёлтое видео, синий оттенок, Lumetri белая точка
desc: Нейтральные цвета без жёлтого или синего оттенка.
when: Кадр снят с неверным балансом белого.
steps:
1. Выдели клип, открой Window > Lumetri Color.
2. Вкладка Basic Correction > White Balance.
3. Нажми пипетку WB Selector и кликни по серому или белому предмету.
4. Подправь Temperature и Tint вручную.
5. Открой Window > Lumetri Scopes, смотри RGB Parade.
6. Выровняй каналы R, G, B.
errors:
- Кожа стала зелёной: подвинь Tint к розовому.
- Нет серого предмета: подгони Temperature по Parade.
check:
- Белые и серые предметы выглядят нейтральными.

### premiere-hsl-secondary-кожа
name: Premiere Pro: HSL Secondary для кожи и неба
keys: HSL Secondary Premiere, Lumetri вторичная коррекция, цвет кожи, выделить цвет, маска по цвету
desc: Изменён один цвет в кадре (кожа, небо) без остального.
when: Нужно поправить один оттенок, а не весь кадр.
steps:
1. Lumetri Color > HSL Secondary.
2. Пипеткой Set Color выбери нужный цвет, отметь Color/Gray (Cmd+Shift+H), чтобы видеть маску.
3. Расширь H, S, L ползунками, Denoise и Blur 10–20 смягчат край.
4. Ниже в Correction поправь Temp, Sat или Exposure.
5. Выключи маску, проверь результат.
6. Для кожи убери лишний красный.
errors:
- Маска хватает фон: сузь диапазон H и S.
- Видны края: увеличь Blur.
check:
- Выбранный цвет изменился, остальные не пострадали.

### premiere-lumetri-look-intensity
name: Premiere Pro: Creative Look и Intensity в Lumetri
keys: Creative Look Premiere, пресет цвета Lumetri, Intensity Lumetri, LUT на клип, быстрый стиль цвета
desc: Лёгкий стильный look на клип с контролем силы.
when: Нужен кинематографичный вид без глубокой цветокоррекции.
steps:
1. Сначала сделай Basic Correction (экспозиция, баланс).
2. Lumetri Color > Creative > Look: выбери пресет из списка.
3. Выбери Browse, чтобы подключить свой .cube.
4. Intensity поставь 30–60%.
5. Подправь Faded Film, Sharpen и Vibrance в Creative.
6. Скопируй на остальные клипы (через Adjustment Layer).
errors:
- Всё слишком сильно: уменьши Intensity.
- LUT на Log без коррекции выглядит плохо: поставь LUT Input.
check:
- Цвета выглядят естественно, кожа не оранжевая.

### premiere-paste-attributes-цвет
name: Premiere Pro: скопировать цвет на другие клипы
keys: Paste Attributes Premiere, копировать цвет Premiere, Lumetri на все клипы, скопировать эффекты, Cmd+Option+V
desc: Одна коррекция цвета на десятках клипов за секунду.
when: Один грейд нужно перенести на все клипы из одной съёмки.
steps:
1. Настрой Lumetri на одном клипе.
2. Выдели его, Cmd+C.
3. Выдели остальные клипы.
4. Cmd+Option+V (Paste Attributes).
5. Отметь Lumetri Color и (при необходимости) Motion, Opacity.
6. OK.
errors:
- Применилось слишком много: снимай лишние галочки.
- Кадры разные: поправь экспозицию отдельно.
check:
- Все клипы выглядят однородно.

### premiere-плашка-под-текст-pin
name: Premiere Pro: плашка, растущая вместе с текстом
keys: Responsive Design Pin, плашка под текст Premiere, лоуэр-тёрд, фон растёт с текстом, Essential Graphics плашка
desc: Фон, который сам подстраивается под длину текста.
when: Делаешь титры с разной длиной текста.
steps:
1. Выбери Type Tool (T), напиши текст на видео.
2. Нарисуй прямоугольник Rectangle Tool (R).
3. Поставь прямоугольник под текст (порядок слоёв: текст выше).
4. В Essential Graphics выдели прямоугольник > Responsive Design – Position.
5. Pin to: текст, отметь стороны (4 стороны).
6. Измени текст: плашка сама подстроится.
errors:
- Плашка не растёт: проверь, что выбран нужный слой Pin to.
- Слои перепутаны: перетащи текст выше фона.
check:
- При изменении текста плашка растёт с ним.

### premiere-mogrt-установка
name: Premiere Pro: установить шаблон MOGRT
keys: установить mogrt, Motion Graphics Template, шаблон титров Premiere, Essential Graphics Browse, скачать шаблон титров
desc: Готовый шаблон титров подключён и редактируется в проекте.
when: Скачал файл .mogrt и хочешь им пользоваться.
steps:
1. Открой Essential Graphics > Browse.
2. Внизу нажми значок Install Motion Graphics Template.
3. Выбери .mogrt файл.
4. Шаблон появится в Local Templates.
5. Перетащи на таймлайн.
6. В Edit поменяй текст, цвета и длительность.
errors:
- Файл не открывается: нужна новая версия Premiere (шаблон из After Effects новее).
- Нет шрифта: установи шрифт или выбери другой.
check:
- Шаблон виден в Local Templates и меняется в Edit.

### premiere-анимация-текста-keyframes
name: Premiere Pro: появление текста с ключевыми кадрами
keys: анимация текста Premiere, keyframes текст, Opacity Position keyframe, плавное появление текста, ease in Premiere
desc: Текст плавно въезжает и исчезает.
when: Титры нужно аккуратно оживить.
steps:
1. Выдели титр, открой Effect Controls > Motion.
2. Поставь playhead в начало, включи стопвотч у Position и Opacity.
3. В начале Opacity 0, Position сдвинь на 40 px вниз.
4. Через 12 кадров Opacity 100, Position на месте.
5. Выдели ключи, правый клик > Temporal Interpolation > Ease In (и Ease Out).
6. Для выхода повтори в конце клипа.
errors:
- Анимация дёрганая: добавь Ease In/Out.
- Текст не двигается: проверь, что ключи на нужном клипе.
check:
- Движение плавное, без рывков.

### premiere-attach-proxies
name: Premiere Pro: подключить прокси к готовому проекту
keys: Attach Proxies Premiere, Create Proxies, прокси готового проекта, Toggle Proxies, лёгкий монтаж 4K
desc: Тяжёлые клипы монтируются через лёгкие копии.
when: Проект уже создан, а 4K лагает.
steps:
1. В Project выдели клипы.
2. Правый клик > Proxy > Create Proxies.
3. Format: H.264 или ProRes Proxy, Preset: 1280×720 (Low Resolution).
4. OK: запустится Media Encoder.
5. В Program Monitor добавь кнопку Toggle Proxies (через + Button Editor).
6. Включи Toggle Proxies, смонтируй, выключи перед экспортом.
errors:
- Прокси не работают: нажми Toggle Proxies.
- Экспорт мутный: выключи прокси перед экспортом.
check:
- Монтаж идёт плавно, экспорт — в полном качестве.

### premiere-экспорт-shorts-9-16
name: Premiere Pro: экспорт вертикального ролика для Shorts
keys: экспорт Shorts Premiere, вертикальное видео 1080x1920, Premiere 9:16 экспорт, Reels экспорт, Export Settings вертикаль
desc: Файл 1080×1920, готовый для YouTube Shorts.
when: Нужно выгрузить вертикальный ролик.
steps:
1. Проверь Sequence Settings: 1080×1920, 30 или 60 fps.
2. Cmd+M — Export Settings.
3. Format H.264, Preset: Match Source – High bitrate.
4. VBR 1 pass, Target 12–16 Mbps.
5. Длительность до 3 минут для Shorts.
6. Нажми Export или отправь в Media Encoder.
errors:
- Чёрные полосы: секвенция не 9:16.
- Файл огромный: уменьши Target до 10 Mbps.
check:
- Ролик 1080×1920, на телефоне без полос.

### premiere-экспорт-участка-in-out
name: Premiere Pro: экспорт части таймлайна по In и Out
keys: экспорт части Premiere, Work Area, In Out экспорт, экспорт фрагмента, отрезок таймлайна
desc: Экспортирован только выбранный участок.
when: Нужно выгрузить кусок для превью или проверки.
steps:
1. Поставь playhead в начало и нажми I.
2. Поставь playhead в конец и нажми O.
3. Cmd+M, Export Settings.
4. Source Range: Sequence In/Out (внизу справа).
5. Выбери пресет и имя файла.
6. Export.
errors:
- Выгрузился весь ролик: Source Range = Entire Sequence, смени.
- Есть лишние кадры: сбрось точки (Option+X).
check:
- Длина файла совпадает с отмеченным участком.

### premiere-экспорт-только-аудио
name: Premiere Pro: экспорт только звука (WAV или MP3)
keys: экспорт звука Premiere, аудио без видео, Export Audio Only, WAV из Premiere, MP3 из ролика
desc: Аудиофайл WAV или MP3 из таймлайна.
when: Нужна дорожка для подкаста, перевода или чистки.
steps:
1. Cmd+M, Export Settings.
2. Format: Waveform Audio (WAV) или MP3.
3. Снять галочку Export Video, оставить Export Audio.
4. Для WAV: 48000 Hz, Stereo, 24 bit.
5. Для MP3: Bitrate 192–320 kbps.
6. Export.
errors:
- Файл с видео: проверь Export Video снят.
- Другая частота: поставь 48 кГц.
check:
- Файл открывается в аудиоплеере, длина верна.

### premiere-автосохранение-восстановление
name: Premiere Pro: восстановить проект из автосохранения
keys: автосохранение Premiere, Auto Save Premiere, Premiere вылетел, восстановить проект, Adobe Premiere Pro Auto-Save
desc: Проект возвращён после вылета.
when: Premiere упал или файл проекта повредился.
steps:
1. Открой Finder, папку проекта, внутри Adobe Premiere Pro Auto-Save.
2. Найди самый свежий файл по дате.
3. Скопируй его на рабочий стол (не открывай из папки).
4. Открой копию в Premiere.
5. Настрой: Premiere Pro > Settings > Auto Save, Save every 5 minutes, Maximum 20.
6. Сохрани как новую версию Cmd+Shift+S.
errors:
- Нет папки: включи Auto Save и жди интервала.
- Файл не открывается: возьми предыдущий.
check:
- Проект открылся, таймлайн на месте.

### premiere-вертикальная-секвенция
name: Premiere Pro: создать вертикальную секвенцию 9:16
keys: вертикальная секвенция Premiere, Sequence Settings 1080x1920, New Sequence 9:16, Shorts проект, вертикальный проект
desc: Секвенция 1080×1920 для вертикальных видео.
when: Начинаешь Shorts или Reels с нуля.
steps:
1. File > New > Sequence, вкладка Settings.
2. Editing Mode: Custom.
3. Frame Size: 1080 horizontal, 1920 vertical.
4. Timebase 30 fps (или как исходник).
5. Pixel Aspect Ratio: Square Pixels.
6. Назови секвенцию и OK.
errors:
- Клип встал с чёрными полосами: правый клик > Set to Frame Size.
- Обрезались края: Scale to Frame Size вместо Set.
check:
- В Program Monitor кадр вертикальный, клип заполняет экран.

### premiere-стоп-кадр-frame-hold
name: Premiere Pro: стоп-кадр (Frame Hold) на клипе
keys: стоп-кадр Premiere, Frame Hold, Add Frame Hold, заморозить кадр, Freeze Frame
desc: Заморожен кадр на нужной длительности.
when: Нужно остановить картинку на акценте.
steps:
1. Поставь playhead на нужный кадр клипа.
2. Правый клик на клипе > Add Frame Hold (стоп-кадр до конца клипа).
3. Для стоп-кадра на 2 секунды сначала Cmd+K на кадре, потом Add Frame Hold Segment.
4. Подвинь конец клипа, чтобы задать длину.
5. При необходимости добавь рамку, текст или зум.
6. Проверь, что звук не остановился.
errors:
- Кадр исчез: проверь, что playhead на клипе.
- Звук пропал: оставь аудио на отдельной дорожке.
check:
- Картинка замирает на нужном кадре.

### premiere-nest-эффект-на-группу
name: Premiere Pro: вложить клипы (Nest) и применить эффект
keys: Nest Premiere, вложенная последовательность, эффект на несколько клипов, Nest Sequence, группа клипов
desc: Несколько клипов с одним общим эффектом.
when: Эффект, скорость или зум нужно применить к нескольким клипам.
steps:
1. Выдели клипы на таймлайне.
2. Правый клик > Nest, дай название.
3. Применяй эффект или Motion на вложенную последовательность.
4. Двойной клик на неё откроет содержимое.
5. Правка внутри сразу меняет внешний результат.
6. Чтобы вернуть клипы на таймлайн: правый клик > Unnest (или скопируй их).
errors:
- Эффект применился только к одному: убедись, что клипы вложены.
- Нет Unnest: скопируй содержимое вручную.
check:
- Эффект виден на всех вложенных клипах.

### premiere-громкость-клипа-gain
name: Premiere Pro: громкость клипа через Audio Gain
keys: Audio Gain Premiere, поднять громкость клипа, G горячая клавиша, Normalize Max Peak, выровнять аудио в Premiere
desc: Клипы озвучки на одинаковом уровне.
when: Одни клипы тише других.
steps:
1. Выдели клипы на таймлайне.
2. Нажми G (Audio Gain).
3. Выбери Normalize Max Peak to: –3 dB (для голоса).
4. Или Adjust Gain by: +3 dB вручную.
5. Следи за Audio Track Mixer: пики до –6 dB.
6. Для общего уровня после этого отдельно настрой громкость.
errors:
- Пики красные: опусти gain на 3 dB.
- Шум усилился: сначала очисти звук.
check:
- Метр громкости не выходит в красную зону.
