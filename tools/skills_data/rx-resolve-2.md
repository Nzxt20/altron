# область: DaVinci Resolve — рецепты

### выровнять-звук-двух-клипов-resolve
name: Выровнять громкость двух клипов в DaVinci Resolve
keys: выровнять звук, normalize audio, разная громкость, normalize audio levels
desc: Два клипа звучат одинаково громко.
when: Один клип тише другого, прыгает громкость на склейке.
steps:
1. Edit page, выдели оба клипа (Cmd+клик).
2. Правый клик > Clip Attributes > Audio.
3. Включи Normalize Audio Levels, Target Level около -14 dB (Normalize Mode Sample Peak).
4. Нажми Normalize, потом OK.
5. На мастере слушай; для тонкой правки — Inspector > Volume.
errors:
- всё ещё разница: Normalize работает по пику, выровняй ушами Volume в Inspector
- голос и музыка вместе стали громче: нормализуй только дорожку голоса
check:
- на стыке нет скачка громкости, на мастере не заходит в красное

### музыка-и-приглушение-под-речь-ключами-resolve
name: Добавить музыку и приглушить под речь ключами в DaVinci Resolve
keys: музыка под голос, duck вручную, громкость ключами, volume keyframes
desc: Музыка тише во время речи и громче в паузах.
when: Нужна простая ручная автоматизация громкости без Fairlight.
steps:
1. Положи музыку на A2 под речь.
2. Наведи на линию громкости на клипе, Option+клик — точка ключа.
3. Перед речью две точки на -18 dB, после речи — на -8 dB.
4. Точки тяни вверх/вниз; наклон = плавность 0.3–0.5 сек.
5. Либо Inspector > Audio > Volume, ромбик на каждом значении.
errors:
- ключи прыгают: двигай по одной, не выделяй сразу несколько
- музыка тонет: подними после речи на 6 dB, не больше
check:
- голос чёткий, музыка слышна фоном в паузах

### убрать-щелчок-в-звуке-resolve
name: Убрать щелчок в звуке в DaVinci Resolve
keys: щелчок, клик в звуке, click, pop, de-click
desc: Щелчок в записи убран вручную без плагинов.
when: Слышен одиночный щелчок или трески на склейке.
steps:
1. Fairlight page, приблизь волну (`Cmd+=`) на щелчок — это узкий пик.
2. Разрежь по краям пика (`Cmd+B`), вырежи 1–3 мс и `Delete`.
3. Сведи края коротким кроссфейдом: выдели стык, `Cmd+T`.
4. Или укороти пик Volume в Inspector на -inf только на этом кусочке.
5. Для постоянного шума: Noise Reduction в Fairlight FX (Studio) или EQ.
errors:
- слышен провал: сделай кроссфейд 5–10 мс
- щелчок на стыке двух клипов: добавь fade на аудио-краях
check:
- на громкости слушается без треска, склейка не слышна

### маркеры-и-главы-youtube-resolve
name: Маркеры и главы для YouTube в DaVinci Resolve
keys: главы, chapters, маркеры, тайм-коды в описание, markers youtube
desc: Список глав для описания YouTube со временем.
when: Нужны тайм-коды глав в описании.
steps:
1. Плейхед на начало главы, нажми `M` — маркер.
2. Двойной клик на маркер: имя главы, Enter.
3. Повтори для всех глав; первая глава на 0:00.
4. Открой Timeline > Markers/Index (кнопка Index, Markers) — там список с таймкодами.
5. Перепиши в описание: `0:00 Вступление`, `1:24 Камера`.
errors:
- YouTube не создаёт главы: нужно минимум 3 главы, каждая от 10 сек, первая с 0:00
- время не совпадает: таймлайн должен начинаться с 00:00:00:00, а не с 01:00:00:00 (Timeline Settings > Start Timecode)
check:
- в Index отображается каждая глава с тайм-кодом

### экспорт-только-звука-resolve
name: Экспорт только звука в DaVinci Resolve
keys: аудио без видео, export audio only, wav, mp3, дорожка в файл
desc: Получен файл WAV или MP3 вместо видео.
when: Нужен звук для подкаста или отдельный мастер.
steps:
1. Deliver page, Custom Export.
2. Сними галку Export Video, оставь Export Audio.
3. Format: Wave (без потерь) или MP3, Codec — Linear PCM.
4. Укажи имя и папку внизу, нажми Add to Render Queue.
5. Start Render справа.
errors:
- в файле тишина: в Audio-вкладке выбери Output Track 1 (Main), не Bus
- большой размер: выбери MP3, bitrate 192 kbps
check:
- файл открывается в плеере, уровень в норме

### экспорт-одного-кадра-в-png-resolve
name: Экспорт одного кадра в PNG в DaVinci Resolve
keys: кадр в png, скриншот, grab still, export frame, кадр из видео
desc: Один кадр сохранён файлом PNG.
when: Нужен кадр для обложки, статьи или описания.
steps:
1. Поставь плейхед на нужный кадр (Edit или Color page).
2. Color page: правый клик по Viewer > Grab Still.
3. Внизу открой Gallery, правый клик по still > Export.
4. Формат PNG, укажи имя, Save.
5. Либо Deliver: Format PNG и In/Out на один кадр.
errors:
- в PNG попала цветокоррекция: нужно ли это? экспорт still даёт кадр с грейдом
- размер не тот: still берётся в разрешении таймлайна
check:
- файл открывается, размер равен разрешению таймлайна

### экспорт-с-прозрачностью-alpha-resolve
name: Экспорт с прозрачным фоном (alpha) в DaVinci Resolve
keys: прозрачный фон, alpha channel, prores 4444, png sequence, надпись с альфой
desc: Файл с прозрачным фоном для вставки в другой ролик.
when: Нужна анимация или титр на прозрачном фоне.
steps:
1. Собери элемент на пустом таймлайне без фона.
2. Deliver, Format QuickTime, Codec ProRes 4444 (или 4444 XQ).
3. Включи Export Alpha (в Video, Advanced) — если нет, поставь Format PNG и Export Alpha.
4. Add to Render Queue, Start Render.
5. Проверь: импортируй результат на дорожку над фоном.
errors:
- фон чёрный: не включена Export Alpha либо кодек без альфы
- гигантский файл: используй PNG sequence или 4444, а не XQ
check:
- на цветном фоне вокруг объекта нет чёрной каймы

### рендер-нескольких-роликов-очередью-resolve
name: Рендер нескольких роликов очередью в DaVinci Resolve
keys: render queue, очередь рендера, несколько роликов, batch render
desc: Несколько файлов отрендерены подряд без твоего участия.
when: Нужно собрать пачку версий и уйти.
steps:
1. Deliver, выбери пресет (например YouTube 1080p), укажи папку и имя.
2. Нажми Add to Render Queue.
3. Выбери другой таймлайн (в Media Pool или выпадающем списке), снова Add to Render Queue.
4. В Render Queue справа проверь все задания.
5. Start Render — рендер идёт по очереди.
errors:
- все файлы одинаково названы: у каждого задания своё имя (Filename)
- очередь пропала: не закрывай проект, не меняй базу данных
check:
- в очереди у каждого задания статус Complete

### перенос-проекта-на-другой-mac-и-релинк-resolve
name: Перенос проекта на другой Mac и релинк в DaVinci Resolve
keys: перенос проекта, relink, media offline, reconnect media, другой компьютер
desc: Проект открыт на другом Mac, медиа найдено.
when: Меняешь Mac или работаешь на двух.
steps:
1. Проект: правый клик в Project Manager > Export Project (.drp).
2. Скопируй папку со всем медиа на новый Mac, по возможности с тем же именем и путём.
3. На новом Mac: File > Import Project.
4. Красные клипы (media offline): File > Relink Selected Clips, укажи папку.
5. Или Project Archive с медиа (File > Export Project Archive, нужна включённая Include Media).
errors:
- всё в красном: путь изменился, делай Relink
- нет прокси и кэша: перегенерируй (Playback > Render Cache)
check:
- таймлайн проигрывается без красных клипов

### освободить-место-cache-и-proxy-resolve
name: Освободить место: cache и proxy в DaVinci Resolve
keys: очистить кэш, место на диске, delete render cache, proxy media, CacheClip
desc: Диск освобождён от кэша и прокси.
when: Мак забит, Resolve занял десятки ГБ.
steps:
1. Playback > Delete Render Cache > All (или User, чтоб не трогать проекты).
2. File > Project Settings: Master Settings > Optimized Media and Render Cache > Delete Optimized Media.
3. Proxy: Preferences > System > Media Storage, найди папку Proxy и удали содержимое в Finder, когда проект закончен.
4. Папка кэша по умолчанию в Movies/CacheClip (путь см. в Preferences).
5. Пустое место проверь `df -h /`.
errors:
- пропал кэш активного проекта: перегенерируется автоматически, но займёт время
- место не освободилось: очисти корзину Finder
check:
- свободного места стало больше, проект открывается

### превью-обложка-из-кадра-resolve
name: Сделать превью-обложку из кадра в DaVinci Resolve
keys: обложка, thumbnail, превью youtube, 1280x720, кадр с текстом
desc: JPG или PNG 1280×720 с текстом для YouTube.
when: Нужна быстрая обложка из кадра ролика.
steps:
1. Новый таймлайн: Timeline Settings, отключи Use Project Settings, 1280×720.
2. Положи кадр (still из Gallery или клип), масштабируй Inspector > Zoom.
3. Сверху Titles > Text, крупный жирный шрифт, Shadow.
4. Контраст и насыщенность чуть выше (Color page).
5. Deliver: Format JPEG (или PNG), In/Out на 1 кадр, Render.
errors:
- вес больше 2 МБ: JPEG, Quality 80
- текст мелкий: размер от 120, 3–4 слова
check:
- читается на экране телефона, размер 1280×720

### вертикальная-копия-проекта-для-shorts-resolve
name: Вертикальная копия проекта для Shorts в DaVinci Resolve
keys: duplicate timeline, вертикальная версия, 9:16, shorts копия, reframe
desc: Копия таймлайна 1080×1920 без порчи оригинала.
when: Уже есть горизонтальный ролик, нужна версия для Shorts.
steps:
1. Правый клик по таймлайну в Media Pool > Duplicate Timeline.
2. Timeline > Timeline Settings: сними Use Project Settings, 1080×1920.
3. Там же Mismatched Resolution Files: Scale full frame with crop (или Center crop).
4. Клипы: Inspector > Position X сдвигай, чтобы объект был в центре; ключи по ходу.
5. Titles двигай в безопасную зону, музыку оставь.
6. Платно (Studio): Smart Reframe сам ведёт объект.
errors:
- чёрные полосы: выбери Scale full frame with crop
- объект уехал: правь Position клип за клипом
check:
- объект в центре кадра, оригинальный таймлайн не изменён

### вставить-субтитры-из-srt-и-сдвинуть-тайминг-resolve
name: Вставить субтитры из SRT и сдвинуть тайминг в DaVinci Resolve
keys: srt, импорт субтитров, сдвиг субтитров, subtitles import, титры не совпали
desc: Субтитры из SRT лежат на дорожке и совпадают с речью.
when: Есть готовый SRT, нужно положить на видео.
steps:
1. Timeline > Add Subtitle Track — появится дорожка.
2. File > Import > Subtitle..., выбери .srt.
3. Или перетащи SRT из Media Pool на дорожку субтитров.
4. Если смещены: выдели всю дорожку (клик в заголовок > Select All Clips) и сдвинь `Cmd+Shift+→` или перетащи.
5. Шрифт и положение: Inspector > Track.
errors:
- SRT с кракозябрами: сохрани в UTF-8
- сдвиг после ripple: тайминг привязан к началу, сдвигай на ту же величину
check:
- на паузе реплика совпадает с речью, русский и узбекский текст читаются

### гиф-из-куска-ролика-resolve
name: Сделать GIF из куска ролика с DaVinci Resolve
keys: gif, гифка, анимация из видео, ffmpeg gif
desc: Короткий GIF из фрагмента видео.
when: Нужна гифка для сайта или чата.
steps:
1. Поставь In (`I`) и Out (`O`) на 3–5 секунд.
2. Deliver: H.264 MP4, Marked In/Out Range (Render: Marked range), 720p, Render.
3. Конвертируй в Terminal: `ffmpeg -i in.mp4 -vf "fps=15,scale=480:-1:flags=lanczos" out.gif`.
4. Для лучших цветов используй палитру: `ffmpeg -i in.mp4 -vf palettegen p.png`.
5. Открой GIF и проверь вес.
errors:
- GIF слишком тяжёлый: fps 10, ширина 360
- грязные цвета: добавь palettegen/paletteuse
check:
- файл до 10 МБ, цикл не рвётся

### экспорт-диапазона-in-out-resolve
name: Экспортировать только часть ролика (In/Out) в DaVinci Resolve
keys: отрендерить кусок, in out, marked range, экспорт отрезка
desc: В файл попадёт только выбранный участок.
when: Нужно отдать фрагмент, а не весь ролик.
steps:
1. На таймлайне ставь `I` в начало и `O` в конец нужного куска.
2. Deliver page: в Render поставь Entire Timeline → Marked In/Out Range.
3. Проверь поле имени файла.
4. Add to Render Queue, потом Start Render.
5. Сбросить метки: `Option+X`.
errors:
- рендерится всё: переключатель остался Entire Timeline
- кусок короче нужного: проверь метки In/Out в таймлайне, не в Source
check:
- длина файла равна расстоянию между In и Out

### сжать-ролик-до-размера-для-telegram-resolve
name: Сжать ролик до нужного размера для Telegram в DaVinci Resolve
keys: сжать видео, уменьшить размер, 50 mb, telegram, bitrate
desc: Видеофайл укладывается в лимит размера.
when: Нужно отправить ролик в чат, а файл слишком большой.
steps:
1. Deliver, Format MP4, Codec H.264.
2. Quality: Restrict to и впиши bitrate, считай: размер МБ × 8 / секунды.
3. Например 45 МБ на 60 сек: около 5500 Kbps вместе со звуком.
4. Разрешение 1280×720, Audio AAC 128 kbps.
5. Render и проверь размер.
errors:
- файл больше лимита: снизь Restrict to на 15%
- плохое качество: оставь 720p и убери пятно движения
check:
- размер файла меньше лимита, видео читаемо

### render-in-place-для-тяжёлого-клипа-resolve
name: Render in Place для тяжёлого клипа в DaVinci Resolve
keys: render in place, тяжёлый клип, тормозит, запечь эффект, bake
desc: Клип с эффектами превращён в лёгкий файл, таймлайн не тормозит.
when: Один клип с эффектами, стабилизацией или Fusion вешает превью.
steps:
1. Edit page: правый клик по клипу > Render in Place.
2. Format QuickTime, Codec ProRes 422 (или Proxy для скорости).
3. Укажи папку, нажми Render — получишь файл, который заменит клип.
4. Исходный клип остаётся на верхней дорожке (выключи глаз).
5. Если пункта нет, сделай Compound Clip и включи Smart Cache (Playback > Render Cache > Smart).
errors:
- нужно править дальше: верни исходник включением глаза
- мало места: удали кэш потом
check:
- клип играется плавно без красной полоски

### виньетка-и-подсветка-области-power-window-resolve
name: Виньетка и подсветка области Power Window в DaVinci Resolve
keys: виньетка, vignette, затемнить края, power window, подсветить область
desc: Края кадра темнее, центр светлее, фокус на объекте.
when: Нужно отвлечь взгляд от краёв.
steps:
1. Color page, добавь Serial Node (`Option+S`).
2. Window: Circle, растяни по размеру объекта.
3. Включи Invert (инверсия окна), Softness 40–60.
4. Gain на узле опусти до 0.8 или Offset вниз.
5. Если объект двигается — Tracker > Forward.
errors:
- виньетка слишком видна: уменьши Gain, увеличь Softness
- ореол: подними Softness ещё
check:
- края темнее, зритель не замечает виньетку отдельно

### водяной-знак-логотип-на-весь-ролик-resolve
name: Водяной знак и логотип на весь ролик в DaVinci Resolve
keys: логотип, watermark, лого в углу, водяной знак
desc: Логотип постоянно висит в углу.
when: Нужен брендинг на всём ролике.
steps:
1. Импортируй PNG логотипа с прозрачностью в Media Pool.
2. Перетащи на верхнюю дорожку, растяни по всей длине (`Shift+клик по краю` или Duration).
3. Inspector: Zoom 0.2, Position в угол, Opacity 60–70.
4. Чтобы не терять в следующих роликах — правый клик > Copy и вставь `Cmd+V` в другой таймлайн.
5. Не закрывай интерфейс видео: смотри на Safe Area.
errors:
- лого с белым фоном: PNG без альфы, перегони через фон-убирание
- не виден: Composite Mode Normal, Opacity выше
check:
- логотип в одном и том же месте весь ролик

### сохранить-пресет-рендера-resolve
name: Сохранить свой пресет рендера в DaVinci Resolve
keys: пресет рендера, render preset, сохранить настройки экспорта, save as new preset
desc: Настройки экспорта сохранены в один клик.
when: Часто рендеришь с одними параметрами.
steps:
1. Deliver: настрой формат, кодек, битрейт, звук.
2. Нажми меню ⋯ (три точки) над Render Settings > Save as New Preset.
3. Дай имя: «YT 1080 24p».
4. В следующий раз выбери пресет в списке слева сверху.
5. Для Shorts — отдельный пресет 1080×1920.
errors:
- пресет не применился: проверь разрешение, оно из Timeline
- имя занято: переименуй
check:
- пресет выбран, поля заполнены, как сохранял

### вернуть-таймлайн-из-бекапа-resolve
name: Вернуть сломанный или удалённый таймлайн в DaVinci Resolve
keys: бекап проекта, восстановить таймлайн, project backups, autosave, откат
desc: Проект возвращён к раннему состоянию.
when: Случайно удалил таймлайн или проект глючит.
steps:
1. Project Manager: правый клик по проекту > Restore Project Backup (в Project Backups).
2. Если авто-бекапы включены: DaVinci Resolve > Preferences > User > Project Save and Load: Live Save и Project Backup.
3. Для таймлайна: `Cmd+Z` до удаления или File > Import > Timeline из бекапа.
4. Открой проект бекапа как новый, перенеси нужный таймлайн copy-paste.
5. Заранее включи Project Backup каждые 5 минут.
errors:
- бекапа нет: включи автосохранение, раньше не делал
- Undo не работает: открой папку бекапа в Finder
check:
- таймлайн открыт, клипы на месте

### файл-не-открывается-iphone-hevc-resolve
name: Файл с iPhone не открывается или без звука в DaVinci Resolve
keys: media offline, hevc, 10-bit, нет видео, нет звука, не импортируется
desc: Проблемный клип открыт после перекодирования.
when: Клип чёрный или нет звука в бесплатной версии.
steps:
1. Причина: HEVC 10-bit 4:2:2 и некоторые кодеки только в Studio.
2. Перекодируй: `ffmpeg -i in.mov -c:v prores_ks -profile:v 3 -c:a pcm_s16le out.mov`.
3. Либо H.264: `ffmpeg -i in.mov -c:v libx264 -crf 14 -c:a aac out.mp4`.
4. Импортируй новый файл в Media Pool.
5. Для HDR iPhone проверь Color Management проекта.
errors:
- файл вырос: используй H.264 crf 16
- цвета другие: источник HDR/HLG, настрой Input Color Space
check:
- клип показывает картинку и звук
