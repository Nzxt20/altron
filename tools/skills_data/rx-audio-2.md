# область: Звук

### audacity-шумодав-два-прохода
name: Шумоподавление в Audacity мягко
keys: убрать шум в Audacity, Noise Reduction Audacity, шипение микрофона, фон на записи, профиль шума
desc: Голос без ровного фонового шипения и без «подводного» звука.
when: В записи постоянный шум: вентилятор, шипение, гул.
steps:
1. Выдели участок только с шумом (1–2 секунды тишины).
2. Effect > Noise Removal and Repair > Noise Reduction (в старых версиях Effect > Noise Reduction), кнопка Get Noise Profile.
3. Cmd+A, снова открой Noise Reduction.
4. Поставь Noise reduction 8–12 дБ, Sensitivity 6, Frequency smoothing 3.
5. Сначала Preview, потом OK.
6. Если голос булькает, сделай два прохода по 6 дБ вместо одного на 20.
errors:
- Звук «стеклянный»: снизь дБ, не жми выше 15.
- Нет эффекта: профиль снят не с тишины, возьми другой кусок.
check:
- В паузах тихо, а слова не булькают.

### audacity-компрессор-голоса
name: Компрессор голоса в Audacity
keys: компрессор Audacity, выровнять громкость голоса, Compressor Audacity, голос то тихо то громко
desc: Голос ровной громкости без скачков.
when: Закадр то тихий, то громкий.
steps:
1. Выдели дорожку Cmd+A.
2. Effect > Volume and Compression > Compressor.
3. Threshold –18 дБ, Ratio 3:1.
4. Attack 10 мс, Release 150 мс.
5. Включи Make-up gain for 0 dB after compressing и нажми Preview.
6. Применить, затем Loudness Normalization, чтобы довести уровень.
errors:
- Звук «дышит»: увеличь Release до 300 мс.
- Усилился шум: сначала сделай шумодав, потом компрессор.
check:
- Волна ровная, пики не выше –3 дБ.

### audacity-нормализация-громкости
name: Громкость LUFS в Audacity
keys: Loudness Normalization Audacity, LUFS Audacity, нормализовать громкость, −14 LUFS, выровнять громкость файла
desc: Файл с нужной громкостью в LUFS для YouTube или подкаста.
when: Нужно довести озвучку до стандарта громкости.
steps:
1. Выдели всю дорожку Cmd+A.
2. Effect > Volume and Compression > Loudness Normalization.
3. Выбери Perceived loudness, значение –14 LUFS для YouTube (–16 для подкастов).
4. Включи Normalize stereo channels independently только для двух разных дорожек.
5. Apply.
6. Проверь пики на волне: если выше –1 дБ, поставь Effect > Limiter (или уменьши значение).
errors:
- Появился клиппинг: добавь Limiter с лимитом –1 дБ.
- Тихая дорожка стала шумной: сначала убери шум.
check:
- Пики не выше –1 дБ, на слух не режет.

### audacity-вырезать-паузы
name: Автоудаление пауз в Audacity
keys: вырезать паузы Audacity, Truncate Silence, убрать тишину из записи, сократить паузы, Silence Audacity
desc: Запись без длинных пауз и «э-э».
when: Монтаж подкаста или закадра с затяжными паузами.
steps:
1. Cmd+A, выдели всю дорожку.
2. Effect > Special > Truncate Silence.
3. Threshold –40 дБ, Ignore silence shorter than 0.5 сек.
4. Action: Truncate Detected Silence до 0.3 сек.
5. Apply и послушай место склеек.
6. Если режет окончания слов, подними порог до –50 дБ.
errors:
- Обрезаны слова: понизь Threshold.
- Паузы остались: уменьши Ignore silence shorter.
check:
- Речь ритмична, пауз больше 0.5 сек нет.

### audacity-экспорт-wav-mp3
name: Экспорт из Audacity: WAV и MP3
keys: экспорт Audacity, сохранить MP3 Audacity, WAV 48 кГц 24 бит, формат экспорта, экспорт Audacity для монтажа
desc: Правильно сохранённый файл для монтажа или публикации.
when: Озвучка готова, нужно отдать её в видеоредактор или на хостинг.
steps:
1. File > Export Audio (Cmd+Shift+E).
2. Для видеомонтажа выбери WAV, 48000 Hz, 24-bit PCM.
3. Для подкаста или отправки заказчику выбери MP3, Constant, 192 kbps.
4. Имя файла латиницей без пробелов.
5. Project Rate (внизу слева) поставь 48000 до экспорта.
6. Сохрани также проект .aup3.
errors:
- Звук в видео «уехал» по темпу: ставь 48000 Hz везде.
- Нет MP3-кодека: в новых версиях он встроен, обнови Audacity.
check:
- Файл открывается в редакторе и совпадает по длине.

### audacity-метки-разрезать-подкаст
name: Нарезка подкаста по меткам в Audacity
keys: нарезать аудио Audacity, метки Audacity, Export Multiple, разрезать подкаст на главы, Label Track
desc: Длинная запись, разрезанная на несколько файлов по главам.
when: Один длинный файл нужно разделить на части.
steps:
1. Поставь курсор на границу части, нажми Cmd+B: появится метка.
2. Впиши название метки (глава-1).
3. Повтори для всех границ.
4. File > Export > Export Multiple.
5. Split files based on: Labels, формат WAV или MP3.
6. Выбери папку, Export.
errors:
- Файлы без названий: проверь Name files using Label/Track Name.
- Метка не поставилась: нажми Cmd+B после клика на дорожке.
check:
- Файлов столько же, сколько меток, в сумме длина равна оригиналу.

### garageband-запись-голоса-mac
name: Запись голоса в GarageBand
keys: GarageBand запись голоса, GarageBand микрофон, дорожка Audio GarageBand, запись закадра на Mac, Voice preset
desc: Чистая запись голоса в бесплатном GarageBand на Mac.
when: Нужно записать закадр без платных программ.
steps:
1. New Project > Empty Project, затем Microphone или Voice.
2. GarageBand > Settings > Audio/MIDI: выбери вход (USB-микрофон).
3. Создай дорожку Audio, включи Input Monitoring только в наушниках.
4. Уровень входа настрой так, чтобы пики были в жёлтой зоне.
5. Нажми R (запись), подожди 3 секунды, говори.
6. Space — стоп.
errors:
- Нет входа: проверь доступ в System Settings > Privacy > Microphone.
- Эхо в наушниках: выключи Monitoring.
check:
- Индикатор не краснеет, голос слышен без искажений.

### garageband-склейка-дублей
name: Монтаж дублей в GarageBand
keys: разрезать дорожку GarageBand, Split at Playhead, склейка дублей, убрать ошибку в записи, удалить кусок GarageBand
desc: Чистая дорожка без ошибок и повторов.
when: В закадре несколько дублей, нужно оставить лучшие.
steps:
1. Поставь playhead в начало ошибки и нажми Cmd+T (Split Regions at Playhead).
2. Поставь playhead в конец ошибки, Cmd+T.
3. Выдели лишний кусок, нажми Delete.
4. Перетащи оставшиеся регионы вплотную друг к другу.
5. Для стыка дублей включи Snap to Grid, или выключи его для ручной подгонки.
6. Для мягкого входа потяни за верхний угол региона (fade).
errors:
- Щелчок на стыке: сделай маленький fade на обоих регионах.
- Пропали слова: нажми Cmd+Z и режь точнее.
check:
- На стыках нет щелчков и скачков громкости.

### garageband-автоматизация-громкости
name: Громкость музыки в GarageBand вручную
keys: автоматизация GarageBand, музыка тише под голос, Automation GarageBand, кривая громкости, Mix GarageBand
desc: Музыка, которая приглушается под закадр.
when: Музыка перебивает голос, а общий дакинг не нужен.
steps:
1. Выбери дорожку с музыкой.
2. Нажми A (Show Automation).
3. В меню автоматизации выбери Volume.
4. Кликни по линии в начале и в конце речи, добавь по 2 точки.
5. Между точками опусти линию на –12…–16 дБ.
6. Нажми A, чтобы скрыть и проверь на прослушивании.
errors:
- Резкий скачок: растяни точки на 0.5–1 сек.
- Слишком тихо: подними линию до –10 дБ.
check:
- Голос чётко слышен, музыка плавно возвращается.

### garageband-пресет-голоса-подкаст
name: Пресет Podcast Voice в GarageBand
keys: GarageBand пресет голоса, Podcast Voice GarageBand, обработка голоса GarageBand, Smart Controls, EQ голоса GarageBand
desc: Голос с базовой обработкой в один клик.
when: Нужно быстро улучшить голос без ручной настройки.
steps:
1. Выбери дорожку с голосом.
2. Нажми B (Smart Controls) или значок в панели.
3. В библиотеке (Y) выбери Vocals > Narrator или Podcast Voice (если есть).
4. Открой Plug-ins и проверь Compressor, EQ и Noise Gate.
5. Noise Gate поставь выше шума, Compressor около 3:1.
6. Слушай всю дорожку и подправь Presence.
errors:
- Слова обрезаются: ослабь Noise Gate.
- Голос тонкий: подними Low на 2–3 дБ.
check:
- Голос ровный, шум в паузах не слышен.

### garageband-экспорт-звука
name: Экспорт звука из GarageBand
keys: экспорт GarageBand, Share GarageBand, Export Song to Disk, GarageBand в WAV, сохранить GarageBand в MP3
desc: Готовый аудиофайл из проекта GarageBand.
when: Озвучка или музыка готовы, нужен файл.
steps:
1. Выдели нужный участок цикла (C — Cycle) или оставь весь проект.
2. Меню Share > Export Song to Disk.
3. Формат: WAV (Uncompressed) для видеомонтажа или MP3 для отправки.
4. Для MP3 выбери качество High Quality или 192 kbps.
5. Укажи имя без пробелов и папку.
6. Нажми Export.
errors:
- Файл короче проекта: проверь, что Cycle не включён.
- Звук с клиппингом: опусти Master на –2 дБ и экспортируй заново.
check:
- Файл открывается в плеере и в Premiere.

### fairlight-запись-закадра
name: Запись закадра в Fairlight (DaVinci Resolve)
keys: записать голос в Resolve, Fairlight запись, Record Fairlight, закадр в DaVinci, микрофон Resolve
desc: Закадр, записанный прямо на таймлайн в Resolve.
when: Нужно озвучить видео прямо во время просмотра.
steps:
1. Перейди на страницу Fairlight.
2. DaVinci Resolve > Preferences > Video and Audio I/O: выбери микрофон.
3. Создай аудио-дорожку Mono, на ней нажми R (Arm).
4. Поставь playhead в начало озвучки.
5. Включи Record (Shift+Space или кнопка в Transport).
6. Читай, Space — стоп.
errors:
- Нет сигнала: проверь вход в Input на дорожке (Patch Input).
- Тихо: подними gain на микрофоне, а не в Resolve.
check:
- Волна видна на дорожке, пики ниже –6 дБ.

### fairlight-деэссер
name: De-esser на голосе в Fairlight
keys: убрать свист С, De-Esser Fairlight, шипящие Resolve, сибилянты, дессер Resolve
desc: Голос без резких «с» и «ш».
when: В записи свистят и шипят согласные.
steps:
1. На странице Fairlight выбери клип с голосом.
2. Открой Inspector > Effects или Mixer > Effects.
3. Добавь эффект De-Esser (Effects Library > Fairlight FX).
4. Frequency 6–8 кГц для мужского голоса, 7–9 кГц для женского.
5. Reduction подними пока свист не смягчится.
6. Включи Listen/Solo для контроля.
errors:
- Голос шепелявит: уменьши Reduction.
- Эффекта нет: подвинь частоту на глаз по звуку.
check:
- «С» слышны, но не режут уши в наушниках.

### fairlight-шумоподавление
name: Шумоподавление на дорожке в Fairlight
keys: Noise Reduction Fairlight, убрать шум Resolve, Fairlight FX шум, чистка голоса Resolve, шипение в DaVinci
desc: Дорожка с голосом без фонового шума.
when: Нужно очистить шум без выхода из Resolve.
steps:
1. Fairlight page, выбери клип или дорожку.
2. Effects Library > Fairlight FX > Noise Reduction.
3. Перетащи на дорожку или в Mixer.
4. Нажми Learn на месте только шума, потом Stop.
5. Threshold и Attack подбирай на слух, Reduction не больше 12–15 дБ.
6. Сравни с Bypass.
errors:
- Голос под водой: уменьши Reduction.
- Шум остался: сделай Learn ещё раз на самом ровном участке.
check:
- При Bypass шум слышен, с эффектом исчезает без артефактов.

### fairlight-нормализация-клипа
name: Normalize Audio Levels в Fairlight
keys: нормализовать звук Resolve, Normalize Audio Levels, выровнять клипы Fairlight, одинаковая громкость клипов, Clip Gain Resolve
desc: Все клипы озвучки приведены к одному уровню.
when: Клипы звучат по-разному, нужно быстро выровнять.
steps:
1. Выдели все клипы озвучки на таймлайне (Cmd+клик).
2. Правый клик > Normalize Audio Levels.
3. Normalize to: Sample Peak Program, Target –3 dBFS (для голоса можно –6).
4. Set Level: Relative или Independent (Independent выравнивает каждый клип).
5. Нажми Normalize.
6. Затем проверь Loudness в Mixer.
errors:
- Всё слишком тихо: это пиковая нормализация, не LUFS, потом доведи шиной.
- Тихие вздохи усилились: поправь вручную.
check:
- Клипы звучат примерно одинаково.

### fairlight-кроссфейд-стыков
name: Fade и кроссфейд аудио в Fairlight
keys: кроссфейд Fairlight, fade аудио Resolve, щелчок на стыке аудио, плавный переход звука, Fairlight склейка
desc: Стыки аудиоклипов без щелчков.
when: На монтажных склейках слышны щелчки или провалы.
steps:
1. На Fairlight подведи курсор к краю клипа: появятся ручки fade в верхних углах.
2. Потяни ручку на 3–6 кадров, чтобы убрать щелчок.
3. Для стыка двух клипов нахлёсти их внахлёст на 10–15 кадров.
4. В месте нахлёста нажми правый клик > Crossfade.
5. Тип Equal Power, если голос продолжается.
6. Послушай стык в наушниках.
errors:
- Эхо на стыке: сделай нахлёст короче.
- Провал громкости: смени тип на Equal Power.
check:
- Склейки не слышны на слух.

### adobe-podcast-очистка
name: Adobe Podcast Enhance для голоса
keys: Adobe Podcast Enhance, улучшить голос онлайн, очистка голоса бесплатно, Enhance Speech сайт, студийный звук из шумной записи
desc: Голос, очищенный от шума и эха, через бесплатный сайт.
when: Запись шумная, а времени на ручную чистку нет.
steps:
1. Открой podcast.adobe.com/enhance (нужен бесплатный аккаунт Adobe).
2. Загрузи WAV или MP3 (бесплатно есть лимиты по длине и числу файлов).
3. Подожди обработку, прослушай результат.
4. Скачай файл WAV.
5. Смешай с оригиналом: оставь 70–80% обработанного.
6. Для длинных записей режь на куски по 10 минут.
errors:
- Голос «роботный»: подмешай оригинал.
- Лимит исчерпан: используй Premiere Enhance Speech или Audacity.
check:
- Эха и фона нет, голос естественный.

### ffmpeg-шумодав-afftdn
name: Шумоподавление через ffmpeg
keys: ffmpeg убрать шум, afftdn, шумодав командой, чистка звука в терминале, ffmpeg аудио фильтр
desc: Очищенный аудиофайл одной командой.
when: Нужно убрать фон из аудио без программ, пакетно.
steps:
1. Установи ffmpeg: `brew install ffmpeg`.
2. Запусти `ffmpeg -i in.wav -af "afftdn=nr=12:nf=-30" out.wav`.
3. nr — сила в дБ, nf — уровень шума (подбери –25…–40).
4. Для гула добавь фильтр: `-af "highpass=f=80,afftdn=nr=12"`.
5. Послушай и повтори с другим nr.
6. Для видео добавь `-c:v copy`, чтобы не пережимать картинку.
errors:
- Голос «стеклянный»: уменьши nr до 8.
- Нет файла: проверь пути и кавычки.
check:
- Шум стал тише, голос не пострадал.

### pixabay-музыка-лицензия
name: Музыка из Pixabay для YouTube без претензий
keys: Pixabay Music, музыка без авторских прав, бесплатная музыка для ролика, Content License Pixabay, фон для видео музыка
desc: Фоновая музыка с понятной лицензией для видео на YouTube.
when: Нужна бесплатная музыка для монетизируемого видео.
steps:
1. Открой pixabay.com/music.
2. Фильтры: Genre, Mood, Duration.
3. Прослушай и нажми Download.
4. Сохрани страницу трека (ссылку) в заметке проекта.
5. Прочитай актуальный Content License: обычно можно использовать в видео, нельзя перепродавать музыку как есть.
6. При загрузке на YouTube проверь Copyright в Studio.
errors:
- Всё равно пришёл Content ID: оспорь с лицензией и ссылкой на трек.
- Трек пропал с сайта: храни ссылку и скриншот страницы.
check:
- В Studio > Content нет претензии по авторским правам.

### youtube-audio-library-фильтры
name: YouTube Audio Library музыка и звуки
keys: YouTube Audio Library, аудиотека YouTube, музыка из Studio, звуковые эффекты YouTube, attribution required
desc: Бесплатная музыка и эффекты из Studio с нужной лицензией.
when: Нужен безопасный трек или эффект для ролика.
steps:
1. YouTube Studio > Audio Library (на странице слева).
2. Вкладка Music: фильтры Genre, Mood, Duration, Attribution.
3. Колонка Attribution: No attribution required или Attribution required.
4. Нажми Download.
5. Для Attribution required скопируй текст из колонки в описание видео.
6. Вкладка Sound effects для эффектов.
errors:
- Не знаешь, нужна ли ссылка: открой подсказку в колонке, текст там.
- Треки одинаковые в других роликах: для уникальности используй Pixabay.
check:
- В описании есть строка авторства (если нужна).

### музыка-cc-by-атрибуция
name: Музыка CC BY и правильная ссылка
keys: Creative Commons музыка, CC BY атрибуция, Free Music Archive, Kevin MacLeod Incompetech, как указать автора музыки
desc: Трек CC BY с правильным указанием автора в описании.
when: Нашёл хорошую музыку с лицензией CC BY.
steps:
1. Ищи на freemusicarchive.org или incompetech.com, фильтр лицензии CC BY.
2. Проверь, что лицензия именно CC BY (не NC и не ND).
3. Скачай трек и сохрани ссылку.
4. В описание добавь: название, автор, ссылка на источник, лицензия.
5. Пример: `Music: Title by Author, source URL, CC BY 4.0`.
6. Лицензия NC запрещает коммерческое использование, на YouTube с рекламой не бери.
errors:
- Не уверен в лицензии: возьми другой трек.
- Content ID всё равно сработал: подай спор с доказательством лицензии.
check:
- Указаны автор, название, источник и лицензия.

### звуки-интерфейса-обзор-телефона
name: Звуки тапа и свайпа для обзора телефона
keys: звук нажатия, клик интерфейса, свайп звук, звуки для обзора смартфона, sound design интерфейс
desc: Короткие звуки касаний и экрана, которые оживляют обзор телефона.
when: В видео показывают экран, а звука касаний нет.
steps:
1. Запиши щелчок пальцем по столу и лёгкий шорох ткани (15–20 мс) на телефон или микрофон.
2. В Audacity обрежь до 100–200 мс, убери тишину.
3. Сделай 3–4 варианта с разной высотой (Effect > Pitch and Tempo).
4. Для свайпа возьми шорох ткани и сделай fade out.
5. Положи звук на момент касания, громкость –18…–24 дБ от голоса.
6. Чередуй варианты, чтобы звук не повторялся одинаково.
errors:
- Звук раздражает: уменьши громкость и длину.
- Не попадает в касание: сдвигай по кадрам.
check:
- Звук еле слышен, но без него видео пустое.
