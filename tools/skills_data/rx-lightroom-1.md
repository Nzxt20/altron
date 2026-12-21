# область: Lightroom — рецепты

### пресет-для-серии-обзоров
name: Lightroom: свой пресет для серии обзоров телефонов
keys: пресет, единый стиль обзоров, preset, стиль серии, предметка телефона
desc: Один пресет, который даёт одинаковый вид всем кадрам серии.
when: Снимаешь серию обзоров и хочешь единый вид.
steps:
1. Выбери типичный кадр, обработай в Develop: Exposure, Contrast, White Balance.
2. Не включай в пресет Exposure и WB, если свет разный; оставь Tone, HSL, Color Grading, Grain.
3. Presets > + > Create Preset, имя вида «Обзор-A».
4. Снимай галки с Crop, Spot Removal, Masks.
5. Выбери группу и примени пресет; Exposure подправь вручную.
6. Для Lightroom Classic: Settings > Sync.
errors:
- Все кадры жёлтые: WB убери из пресета.
- Пресет не появился: проверь папку User Presets.
check:
- Три кадра рядом выглядят как одна серия.

### выровнять-горизонт-и-перспективу-upright
name: Lightroom: выровнять горизонт и перспективу (Upright)
keys: выровнять горизонт, upright, перспектива, вертикали, geometry
desc: Прямой горизонт и ровные вертикали здания.
when: Кадр завален или здание «падает».
steps:
1. Develop > Geometry (вкладка Transform) > включи Upright: Auto.
2. Если мало: Level (горизонт) или Vertical (вертикали).
3. Для точности: Guided, проведи 2–4 линии по рёбрам.
4. Включи Constrain Crop, чтобы обрезало лишнее.
5. Профили объектива: Lens Corrections > Enable Profile Corrections.
6. Ручной поворот: Crop (R), Angle.
errors:
- Здание узкое: Manual, Aspect -10…+10.
- Пустые края: Constrain Crop или Transform > Scale.
check:
- Линейкой по краям кадра вертикали параллельны.

### вытянуть-тени-пересвеченное-небо
name: Lightroom: вытянуть небо и поднять тени
keys: пересвеченное небо, вытянуть небо, тени и света, highlights, dynamic range
desc: Небо с деталями и светлые тени земли.
when: Небо белое, земля тёмная.
steps:
1. Highlights −70…−100, Whites −30, Blacks −10.
2. Shadows +40…+70 для земли.
3. Graduated Filter (Shift+G): протяни сверху вниз, Exposure −0.7, Dehaze +10.
4. Для неба лучше Masking > Select Sky, Highlights −40.
5. Кривая: добавь S-образный контраст слегка.
6. Контроль в гистограмме: Alt+клик по Whites/Blacks.
errors:
- Грязные границы: выбери Sky и Refine, не градиент.
- Небо плоское: добавь Texture +10.
check:
- Гистограмма не упирается в левый и правый край.

### маска-неба-и-объекта-ai
name: Lightroom: AI-маска неба и объекта
keys: маска неба, select subject, select sky, ai маски, masking
desc: Отдельная правка неба и главного объекта.
when: Нужно править небо и объект по отдельности.
steps:
1. Masking (Shift+W) > Select Sky.
2. Правь: Exposure, Highlights, Saturation.
3. Add > Select Subject для объекта.
4. Для точности: Subtract > Brush (A), убери лишнее; Add > Intersect по необходимости.
5. Invert Mask даёт фон.
6. Имя маски — двойной клик.
errors:
- Маска зацепила лишнее: Subtract и Feather 20.
- Объект не найден: проведи Brush > Auto Mask.
check:
- Включи Show Overlay (O): маска на нужной зоне.

### портрет-смягчить-кожу-кистью
name: Lightroom: портрет, смягчить кожу кистью
keys: ретушь кожи, смягчить кожу, skin smoothing, кисть, портрет
desc: Мягкая кожа без пластика.
when: Нужна аккуратная ретушь лица.
steps:
1. Masking > Select People > Face Skin.
2. Texture −20, Clarity −15; Sharpness −10.
3. Opacity маски не выше 60%.
4. Глаза: Eyes, Exposure +0.2, Sharpness +15.
5. Зубы: отдельная кисть, Saturation −20, Exposure +0.2.
6. Пятна: Remove (Q), Heal.
errors:
- Эффект пластика: подними Texture обратно на −10.
- Нет Select People: обнови Lightroom (платный); бесплатно Darktable или Photopea.
check:
- Поры видны вблизи, не гладкий воск.

### убрать-пыль-с-матрицы-visualize-spots
name: Lightroom: убрать пыль с матрицы (Visualize Spots)
keys: пыль на матрице, пятна на небе, visualize spots, spot removal
desc: Чистое небо без тёмных пятен.
when: На светлом фоне видны круглые тёмные пятна.
steps:
1. Нажми Q (Remove).
2. Включи Visualize Spots внизу.
3. Двигай ползунок, пока пятна не проявятся.
4. Кликни по каждому пятну, Size чуть больше пятна, Heal.
5. Для одинаковых кадров: Sync > Spot Removal.
6. Выключи Visualize.
errors:
- Мазки: ставь Heal, не Clone.
- Пятна на других кадрах: скопируй только Spot Removal.
check:
- Увеличь до 100%: пыли нет.

### пакетная-синхронизация-настроек
name: Lightroom: синхронизировать настройки на пачку
keys: синхронизация, sync settings, batch, применить ко всем, copy paste settings
desc: Настройки одного кадра применены ко многим.
when: Серия снята при одинаковом свете.
steps:
1. Обработай один кадр.
2. Выдели все кадры в Grid (G): Cmd+клик или Shift.
3. Settings > Sync Settings (Shift+Cmd+S).
4. Сними галки Crop, Spot, WB, если не надо.
5. Auto Sync: Cmd+клик по кнопке Sync, правки идут на всё сразу.
6. Для одного: Cmd+Shift+C / V.
errors:
- Кадры перекошены: сними галку Crop.
- Разная экспозиция: после Sync Match Total Exposures.
check:
- Листай Survey (N): тон серии одинаков.

### экспорт-для-instagram-и-сайта
name: Lightroom: экспорт для Instagram и сайта
keys: экспорт instagram, экспорт для сайта, export, размер jpeg
desc: Лёгкие JPEG нужного размера.
when: Выкладываешь фото в соцсеть или на сайт.
steps:
1. File > Export (Shift+Cmd+E).
2. Format JPEG, Quality 80 (сайт) или 90 (Instagram).
3. Color Space sRGB.
4. Resize to Fit: Long Edge 1350 (Instagram) или 1920 (сайт), 72 ppi.
5. Output Sharpening: Screen, Standard.
6. Сохрани как пресет экспорта.
errors:
- Цвета потускнели: не sRGB.
- Файл тяжёлый: Limit File Size to 400 K.
check:
- Файл открывается в браузере, цвета как в Lightroom.

### водяной-знак-при-экспорте
name: Lightroom: водяной знак при экспорте
keys: водяной знак, watermark, логотип на фото, copyright
desc: Логотип автоматически на всех экспортах.
when: Выкладываешь фото, нужна защита.
steps:
1. Export > Watermarking: Edit Watermarks.
2. Style: Graphic, выбери PNG логотипа.
3. Opacity 40–50%, Size Proportional.
4. Anchor — правый нижний угол, Inset 3%.
5. Сохрани пресет; в Export поставь Watermark.
6. Текст: Style Text с © именем.
errors:
- Логотип с белой плашкой: PNG с альфой.
- Мешает: Opacity 30%.
check:
- Метка видна, но не мешает кадру.

### hdr-слияние-в-lightroom
name: Lightroom: HDR-слияние серии
keys: hdr, слияние, merge hdr, брекетинг, hdr merge
desc: Один HDR-файл DNG из 3–5 кадров.
when: Сцена с большим контрастом.
steps:
1. Выдели серию в Grid.
2. Photo > Photo Merge > HDR (Ctrl+H).
3. Включи Auto Align и Auto Settings.
4. Deghost при движении: Low/Medium.
5. Merge; появится DNG.
6. Дальше правь Highlights и Shadows.
errors:
- Призраки: выбери Deghost.
- Фото разные по WB: снимай на ручной баланс.
check:
- Детали и в небе, и в тенях, нет ореолов.

### панорама-из-серии-кадров
name: Lightroom: панорама из серии
keys: панорама, pano, photo merge panorama, склейка
desc: Широкая панорама DNG.
when: Снято несколько перекрывающихся кадров.
steps:
1. Выдели кадры (перекрытие 30%).
2. Photo > Photo Merge > Panorama.
3. Projection: Spherical, Cylindrical или Perspective.
4. Boundary Warp для заполнения краёв.
5. Включи Auto Crop.
6. Merge, правь DNG.
errors:
- Не склеивается: слишком мало перекрытия.
- Кривой горизонт: Cylindrical.
check:
- Нет швов на горизонте.

### виртуальная-копия-сравнить-варианты
name: Lightroom: виртуальная копия для сравнения стилей
keys: виртуальная копия, virtual copy, сравнение, compare, версии обработки
desc: Несколько вариантов обработки без дубликата файла.
when: Хочешь сравнить цвет и ч/б.
steps:
1. Выбери фото, правый клик > Create Virtual Copy.
2. Правь копию по-другому.
3. Выдели обе, нажми C (Compare).
4. N — Survey (несколько кадров), X — убрать кадр.
5. Выбери лучшую, пометь P.
6. Лишнюю убери: Delete (Remove).
errors:
- Копия не отличается: правка должна быть в Develop.
- Нет в экспорте: не отмечена.
check:
- Видно два варианта рядом.

### чб-с-каналами
name: Lightroom: чёрно-белое с каналами
keys: чёрно-белое, b&w, ч/б, black and white mix, каналы
desc: Выразительное ч/б с контролем тонов.
when: Нужен драматичный ч/б.
steps:
1. Нажми V или Black & White в Basic.
2. Панель B&W Mix: красный светлее, синий темнее для неба.
3. Контраст кривой S.
4. Blacks −15, Whites +15.
5. Grain 25, Size 25.
6. Масками подсвети главное.
errors:
- Серо: добавь Contrast.
- Шум: Denoise до ч/б.
check:
- Есть чистый чёрный и белый на гистограмме.

### тёплый-закат
name: Lightroom: тёплый закат
keys: закат, тёплый цвет, golden hour, sunset, оранжевое небо
desc: Насыщенный золотой закат.
when: Закат выглядит бледным.
steps:
1. WB Temp +10…+20.
2. Highlights −60, Shadows +30.
3. HSL: Orange Sat +15, Luminance +10.
4. Color Grading: света оранжевые, тени синие.
5. Маска неба: Vibrance +20.
6. Dehaze +10.
errors:
- Пережжённая кожа: правь маской.
- Грязные тени: Blacks +5.
check:
- Тёплый цвет в небе, тени нейтральные.

### ночной-город-без-шума
name: Lightroom: ночной город без шума
keys: ночной город, шумоподавление, denoise, ночное фото, шум
desc: Чистый ночной кадр.
when: Съёмка на высоком ISO.
steps:
1. Detail > Denoise (AI), Amount 50–70.
2. Включи после WB.
3. Shadows +30, Blacks −10.
4. Highlights −50 для огней.
5. Dehaze +10.
6. Color Noise 25.
errors:
- Мыло: уменьши Denoise.
- Файл тяжёлый: нормально.
check:
- Небо гладкое, огни острые.

### выборочное-копирование-настроек
name: Lightroom: копировать только нужные настройки
keys: copy settings, paste settings, выборочно, копирование правок
desc: Перенос только тона или цвета.
when: Нужно перенести часть правок.
steps:
1. Cmd+Shift+C.
2. Сними все галки.
3. Отметь Treatment, Color, Tone.
4. Copy.
5. Выдели нужные, Cmd+Shift+V.
6. Проверь результат.
errors:
- Перенёсся Crop: убери галку.
- Разный свет: правь Exposure.
check:
- Только выбранные группы изменились.

### предметка-телефона-чистый-фон
name: Lightroom: предметное фото телефона, чистый фон
keys: предметка, фон белый, select subject, телефон на фоне
desc: Телефон выделен, фон чище и светлее.
when: Нужна коммерческая картинка.
steps:
1. Masking > Select Subject.
2. Add > Brush, поправь края.
3. Invert, фон: Exposure +0.5, Saturation −20.
4. На телефоне: Clarity +10, Highlights −20.
5. Remove для пылинок.
6. Sync на серию.
errors:
- Края с ореолом: Feather 5.
- Отражения мешают: Brush Subtract.
check:
- Приблизь до 100%: нет пыли.

### зелень-и-природа-насыщенная
name: Lightroom: сочная зелень и природа
keys: зелень, природа, hsl, листва, зелёный цвет
desc: Живая зелень без «кислоты».
when: Зелень блёклая.
steps:
1. HSL: Green Hue −10 к жёлтому.
2. Green Saturation +15, Luminance −10.
3. Yellow Sat −10.
4. Vibrance +15.
5. Highlights −30.
6. Контроль на Target Adjustment Tool.
errors:
- Кислотная: убавь Sat.
- Грязная: добавь Luminance.
check:
- Зелень выглядит естественно.

### импорт-с-пресетом-и-ключевыми-словами
name: Lightroom: импорт с карты с пресетом и ключевыми словами
keys: импорт, import, пресет при импорте, keywords, карта памяти
desc: Импорт с готовым пресетом и метаданными.
when: Разбираешь новую съёмку.
steps:
1. File > Import Photos.
2. Copy as DNG или Copy.
3. Apply During Import: Develop Settings, Metadata.
4. Keywords: через запятую.
5. Выбери папку по дате.
6. Включи Make a Second Copy To.
errors:
- Дубли: Don't Import Suspected Duplicates.
- Нет места: выбери другой диск.
check:
- Кадры в нужной папке с пресетом.

### тон-кожи-и-цвет-лица
name: Lightroom: выровнять цвет лица
keys: цвет лица, тон кожи, skin tone, hsl кожа
desc: Здоровый ровный цвет кожи.
when: Кожа красная или жёлтая.
steps:
1. Masking > Select People > Face Skin.
2. Temp и Tint маски.
3. HSL: Orange Sat −10, Lum +10.
4. Red Hue к оранжевому.
5. Exposure +0.2.
6. Проверь пипеткой: R чуть больше G, G больше B.
errors:
- Серая кожа: подними Orange Sat.
- Красные пятна: Red Sat −15.
check:
- Все лица в кадре одного тона.

### плёночный-вид-зерно
name: Lightroom: плёночный вид с зерном
keys: плёнка, film look, зерно, grain, винтаж
desc: Мягкий плёночный стиль.
when: Нужен ретро-вид.
steps:
1. Tone Curve: подними чёрную точку.
2. Color Grading: тени сине-зелёные.
3. Grain Amount 30, Size 25, Roughness 50.
4. Saturation −10.
5. Vignette −10.
6. Сохрани как пресет.
errors:
- Грязно: уменьши Grain.
- Выцвело: убери чёрную точку.
check:
- Выглядит как плёнка.

### мягкая-проверка-для-печати-soft-proofing
name: Lightroom: Soft Proofing перед печатью
keys: soft proofing, проба цвета, печать, профиль принтера
desc: Видно, как цвет будет на бумаге.
when: Печатаешь фото.
steps:
1. Включи Soft Proofing в Develop.
2. Выбери Profile типографии.
3. Intent: Relative.
4. Gamut Warning.
5. Подправь насыщенность.
6. Create Proof Copy, правь копию.
errors:
- Нет профиля: попроси у типографии.
- Цвета тусклые: нормально.
check:
- Нет красных предупреждений.
