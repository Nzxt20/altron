# область: SEO и блог — рецепты

### подключить-сайт-search-console-dns
name: Подключить сайт к Google Search Console через DNS
keys: search console, подключить сайт, dns txt, google вебмастер, verify domain
desc: Домен подтверждён в Search Console, видны запросы и индексация всего сайта.
when: Новый сайт или нет доступа к статистике Google.
steps:
1. Открой search.google.com/search-console.
2. Add property → Domain → домен без https и www → Continue.
3. Скопируй строку TXT (google-site-verification=...).
4. В панели регистратора домена: DNS → Add record → тип TXT, Host/Name `@`, Value — скопированная строка.
5. Сохрани, подожди 5–60 минут (иногда до суток), вернись и нажми Verify.
errors:
- Verification failed: DNS не обновился, подожди; проверь `dig TXT example.com +short`.
- Нет доступа к DNS: выбери тип URL prefix и подтверди HTML-тегом в head.
check:
- Статус Ownership verified, через 1–2 дня появились данные в Performance.

### подключить-сайт-bing-webmaster
name: Подключить сайт к Bing Webmaster Tools
keys: bing webmaster, бинг вебмастер, bing индексация, import from google search console
desc: Сайт добавлен в Bing, карта сайта отправлена.
when: Хочешь трафик из Bing и данные для ИИ-поиска на его основе.
steps:
1. Открой bing.com/webmasters, войди аккаунтом Microsoft.
2. Самый быстрый путь: Import from Google Search Console → разреши доступ → выбери сайт.
3. Или вручную: Add a site → введи URL → способ XML-файл, meta-тег или CNAME в DNS.
4. Для файла: скачай BingSiteAuth.xml и загрузи в корень сайта; нажми Verify.
5. Раздел Sitemaps → Submit sitemap → https://example.com/sitemap.xml.
6. Через несколько дней проверь Search Performance.
errors:
- Файл не находится: проверь, что открывается example.com/BingSiteAuth.xml.
- Нет данных: Bing показывает их с задержкой в несколько дней.
check:
- Сайт в списке со статусом Verified, sitemap со статусом Success.

### подтвердить-сайт-яндекс-вебмастер
name: Подтвердить сайт в Яндекс Вебмастере
keys: яндекс вебмастер, подтвердить права, мета-тег яндекс, добавить сайт в яндекс
desc: Права на сайт подтверждены, Яндекс видит sitemap.
when: Нужна индексация и статистика в Яндексе.
steps:
1. Открой webmaster.yandex.ru, войди в аккаунт Яндекса.
2. Добавить сайт → введи адрес с https:// → Добавить.
3. Выбери способ: Метатег — скопируй тег `<meta name="yandex-verification" ...>` в head главной страницы.
4. Либо DNS: добавь TXT-запись с кодом из Вебмастера.
5. Нажми Проверить.
6. Индексирование → Файлы Sitemap → добавь адрес карты сайта.
errors:
- Тег не найден: очисти кэш плагина/CDN и проверь «Просмотр кода» страницы.
- Главная зеркало: добавляй именно ту версию (https, с www или без), которая основная.
check:
- Статус «Права подтверждены», sitemap принят без ошибок.

### отправить-sitemap-в-google
name: Отправить sitemap в Google
keys: sitemap, карта сайта, отправить sitemap, sitemap.xml search console, не удалось получить
desc: Google получил карту сайта и начал обход страниц.
when: Новый сайт, новые разделы или после смены структуры.
steps:
1. Открой example.com/sitemap.xml (WordPress: sitemap_index.xml или wp-sitemap.xml) — файл должен открываться.
2. В Search Console: Sitemaps.
3. В поле Add a new sitemap впиши sitemap.xml (или sitemap_index.xml) → Submit.
4. В robots.txt добавь строку `Sitemap: https://example.com/sitemap.xml`.
5. Через день посмотри статус и число Discovered pages.
errors:
- Couldn't fetch: URL открывается с редиректом или закрыт robots; дай прямой https-адрес.
- Sitemap — HTML-страница: плагин SEO не включил карту, включи в настройках.
- Лишние noindex-страницы в карте: убери.
check:
- Статус Success, число страниц близко к реальному.

### запросить-переиндексацию-страницы
name: Запросить переиндексацию страницы в Google
keys: переиндексация, request indexing, проверка url, быстро проиндексировать, обновить в гугле
desc: Google пересканирует нужный URL вне очереди.
when: Страницу только что опубликовали или сильно обновили.
steps:
1. В Search Console вставь полный URL в верхнюю строку поиска (URL Inspection).
2. Дождись результата: URL is on Google или not on Google.
3. Нажми Test Live URL — убедись, что страница доступна и не закрыта noindex.
4. Нажми Request Indexing.
5. Подожди от пары часов до нескольких дней, не жми повторно.
errors:
- Лимит запросов: около десятка в день, выбирай важные страницы.
- Indexing not allowed: в коде есть noindex или robots закрывает страницу — сначала убери.
- Нет эффекта: добавь внутренние ссылки на страницу.
check:
- В URL Inspection статус URL is on Google и свежая дата Last crawl.

### найти-страницы-выпавшие-из-индекса
name: Найти страницы, выпавшие из индекса Google
keys: выпали из индекса, страница не в гугле, pages report, не проиндексировано, исчезла из выдачи
desc: Список страниц, потерявших индексацию, и причина по каждой.
when: Упал трафик или статья не находится в Google.
steps:
1. Search Console → Indexing → Pages, посмотри график Not indexed.
2. Открой причину (Crawled – currently not indexed, Excluded by noindex, Not found 404).
3. Нажми Export и выгрузи список URL в Google Sheets.
4. Сверь с sitemap: нужные страницы из карты, которых нет в Indexed.
5. Проверь пару страниц через URL Inspection и поправь причину.
6. После исправления нажми Validate Fix.
errors:
- Crawled, not indexed: усиль текст, добавь внутренние ссылки.
- Soft 404: страница почти пустая, дополни или удали (404/410).
check:
- Важные страницы в категории Indexed, Validate Fix принят.

### исправить-ошибку-404-редиректом
name: Исправить ошибку 404 редиректом 301
keys: ошибка 404, битая ссылка, 301 редирект, not found, страница не найдена
desc: Старый адрес ведёт на нужную страницу вместо 404.
when: В Search Console или на сайте есть 404 на полезный адрес с ссылками или трафиком.
steps:
1. Найди 404: Search Console → Pages → Not found (404), выгрузи список.
2. Для каждого адреса реши: есть похожая новая страница — редирект; нет — оставь 404 или 410.
3. WordPress: плагин Redirection → Add new → Source URL старый путь, Target URL новый, тип 301.
4. Для Apache в .htaccess: `Redirect 301 /old-post/ https://example.com/new-post/`.
5. Открой старый адрес в браузере и проверь переход.
errors:
- Редирект на главную для всех подряд: Google считает это soft 404, веди на близкую по теме страницу.
- Цепочка A→B→C: делай прямо A→C.
check:
- `curl -I https://example.com/old-post/` показывает 301 и нужный Location.

### редирект-301-netlify-vercel-apache
name: Настроить редирект 301 на Netlify, Vercel и Apache
keys: 301 redirect, netlify redirects, vercel redirects, htaccess redirect, перенаправление
desc: Постоянный редирект старого адреса на новый на своём хостинге.
when: Меняешь URL или переносишь страницу.
steps:
1. Netlify: файл `_redirects` в папке публикации, строка `/old /new 301`.
2. Либо netlify.toml: блок [[redirects]], поля from = "/old", to = "/new", status = 301.
3. Vercel: vercel.json, `"redirects": [{ "source": "/old", "destination": "/new", "permanent": true }]`.
4. Apache: .htaccess, `Redirect 301 /old /new`.
5. Задеплой и проверь `curl -I https://example.com/old`.
errors:
- Не срабатывает на Netlify: файл `_redirects` не попал в папку публикации.
- 500 после правки .htaccess: опечатка, верни прошлую версию.
- Бесконечный цикл: цель редиректа ведёт обратно.
check:
- Ответ 301 и верный Location, браузер открывает новую страницу.

### редирект-www-и-без-www
name: Склеить www и без www в один адрес
keys: www и без www, дубль главной, главное зеркало, редирект с www, canonical домен
desc: Сайт открывается по одному адресу, второй вариант уходит на него 301.
when: Сайт доступен и с www, и без — это дубли.
steps:
1. Выбери основной вариант (например example.com без www).
2. В DNS убедись, что оба имени ведут на сайт (A-запись и CNAME для www).
3. Настрой 301: на хостинге Domain settings → Redirect www to non-www; Netlify и Vercel делают это сами после выбора primary domain.
4. Apache: правило RewriteCond %{HTTP_HOST} ^www\. и RewriteRule с [R=301,L].
5. Добавь в Search Console оба варианта или Domain property.
errors:
- Ошибка SSL на www: выпусти сертификат и для www.
- Цикл редиректов: два правила спорят, оставь одно.
check:
- `curl -I https://www.example.com` отдаёт 301 на основной адрес.

### редирект-http-на-https
name: Настроить редирект с HTTP на HTTPS
keys: https редирект, перейти на https, ssl сертификат, http на https, небезопасный сайт
desc: Все адреса http автоматически открываются как https.
when: Сайт открывается по http или браузер пишет «Не защищено».
steps:
1. Включи бесплатный SSL (Let's Encrypt) в панели хостинга или Cloudflare.
2. Включи опцию Force HTTPS на хостинге (Netlify, Vercel, Cloudflare — Always Use HTTPS).
3. Apache: RewriteCond %{HTTPS} off, затем RewriteRule ^(.*)$ https://%{HTTP_HOST}%{REQUEST_URI} [R=301,L].
4. WordPress: Settings → General, оба адреса поменяй на https.
5. Обнови sitemap и внутренние ссылки на https.
errors:
- Mixed content: картинки по http, замени адреса на https.
- Цикл редиректов за Cloudflare: режим SSL поставь Full.
check:
- `curl -I http://example.com` отдаёт 301 на https, замок в браузере.

### robots-txt-для-блога-пример
name: Написать robots.txt для блога
keys: robots.txt, файл robots, закрыть от индексации, disallow, пример robots
desc: Готовый файл robots.txt в корне блога без лишних запретов.
when: Новый блог или нужно закрыть служебные страницы от сканирования.
steps:
1. Создай текстовый файл robots.txt, он должен открываться по example.com/robots.txt.
2. Пример для WordPress: `User-agent: *`, затем `Disallow: /wp-admin/`, затем `Allow: /wp-admin/admin-ajax.php`.
3. Закрой внутренний поиск: `Disallow: /?s=`.
4. Последней строкой: `Sitemap: https://example.com/sitemap.xml`.
5. Проверь отчёт robots.txt в Search Console (Settings → robots.txt).
errors:
- Disallow: / закрывает весь сайт — сразу убери.
- CSS и JS закрыты: Google плохо рисует страницу, не закрывай.
- Disallow не убирает страницу из индекса, для этого нужен noindex.
check:
- Файл открывается, в Search Console статус Fetched без ошибок.

### canonical-для-страницы-с-параметрами
name: Canonical для страницы с параметрами в URL
keys: canonical, rel canonical, параметры url, utm дубли, дубли страниц
desc: Все варианты адреса с параметрами указывают на одну основную страницу.
when: Страница открывается по адресам вроде ?utm_source=... или ?sort=...
steps:
1. Реши, какой чистый адрес основной (без параметров).
2. В head каждой версии добавь `<link rel="canonical" href="https://example.com/page/">`.
3. WordPress: плагин (Rank Math или Yoast) ставит canonical сам; для особых случаев поле Canonical URL в настройках записи.
4. Адрес должен быть абсолютным, с https, без параметров.
5. Проверь через URL Inspection: User-declared canonical и Google-selected canonical.
errors:
- Canonical указывает на другой тип страницы: Google его проигнорирует.
- Canonical и noindex вместе: не комбинируй.
- Относительный путь: пиши полный адрес.
check:
- В «Просмотр кода» страницы с `?utm=` виден canonical на чистый адрес.

### шаблон-alt-для-картинок-обзора
name: Шаблон alt для картинок в обзоре
keys: alt текст, атрибут alt, описание картинок, alt для картинок обзора, доступность
desc: Короткие точные alt для каждого фото в обзоре телефона.
when: Публикуешь обзор с фото и скриншотами.
steps:
1. Шаблон: что на фото + модель + деталь, 5–12 слов. Пример: «Задняя панель Samsung Galaxy S25 в цвете Navy».
2. Для замеров: «График автономности Galaxy S25 в тесте видео».
3. Не пиши «фото» и «картинка» в начале, не набивай ключи.
4. Чисто декоративным картинкам оставь пустой alt (alt="").
5. WordPress: в библиотеке медиа заполни поле Alternative Text.
errors:
- Один alt для всех фото: каждому свой.
- Имя файла IMG_4821.jpg: переименуй, например galaxy-s25-back.jpg.
check:
- Каждая картинка имеет уникальный alt, он описывает то, что видно.

### шаблон-title-и-description-обзора
name: Title и description для статьи-обзора
keys: title обзора, мета описание, заголовок обзора телефона, сниппет, meta description
desc: Готовые заголовок и описание для обзора по шаблону.
when: Публикуешь обзор нового телефона или техники.
steps:
1. Title до ~60 знаков: «Модель: обзор после X недель — плюсы и минусы».
2. Пример: «Redmi Note 15: обзор и честные минусы после месяца».
3. Description 120–155 знаков: что проверено, главный вывод, для кого. Пример: «Тесты камеры, экрана и автономности Redmi Note 15. Для кого он подойдёт и что раздражает».
4. Модель в начале title, год и цена — только если актуальны.
5. Впиши в SEO-плагин в полях SEO title и Meta description.
errors:
- Обрезка в выдаче: сократи, главное в начало.
- Одинаковые title у разных статей: у каждой уникальный.
check:
- Предпросмотр сниппета в плагине без многоточия.

### разметка-faq-json-ld-пример
name: Разметка FAQ в JSON-LD (пример)
keys: faqpage, json-ld faq, разметка вопросов, schema faq, структурированные данные faq
desc: Готовый блок JSON-LD с вопросами и ответами для страницы.
when: На странице есть видимый блок «Вопросы и ответы».
steps:
1. Вопросы и ответы должны быть видны читателю на странице.
2. Пример в `<script type="application/ld+json">`: {"@context":"https://schema.org","@type":"FAQPage","mainEntity":[{"@type":"Question","name":"Сколько держит батарея?","acceptedAnswer":{"@type":"Answer","text":"Около двух дней."}}]}
3. Каждый следующий вопрос — ещё один объект Question в mainEntity.
4. Вставь в head или тело страницы (WordPress: блок Custom HTML).
5. Проверь в Rich Results Test.
errors:
- Текст в разметке не совпадает с текстом на странице: приведи к одному.
check:
- Rich Results Test без ошибок. Расширенный сниппет FAQ обычным сайтам не показывают.

### разметка-обзора-товара-пример
name: Разметка обзора товара (Review) в JSON-LD
keys: review schema, разметка отзыва, product review, json-ld review, звёзды в выдаче
desc: Корректная разметка обзора товара для страницы.
when: Публикуешь свой обзор конкретной модели.
steps:
1. Оценка должна быть видна на странице, обзор — твой, оригинальный.
2. Пример: {"@context":"https://schema.org","@type":"Review","itemReviewed":{"@type":"Product","name":"Galaxy S25"},"author":{"@type":"Person","name":"Имя"},"reviewRating":{"@type":"Rating","ratingValue":"4.5","bestRating":"5"},"reviewBody":"Короткий вывод"}
3. Вставь в `<script type="application/ld+json">`.
4. Не придумывай рейтинг и не копируй отзывы покупателей.
5. Проверь в Rich Results Test.
errors:
- Оценка не видна на странице: покажи её в тексте.
- Self-serving отзыв на свой товар Google игнорирует: размечай независимые обзоры.
check:
- Тест не показывает ошибок, значения совпадают с текстом.

### разметка-видео-videoobject
name: Разметка видео VideoObject для статьи
keys: videoobject, разметка видео, youtube в статье, schema video, видео в поиске
desc: Google понимает, что на странице есть видео, и может показать его в поиске.
when: Встроил YouTube-ролик в статью.
steps:
1. Видео должно быть основным или важным на странице и видимым.
2. Пример: {"@context":"https://schema.org","@type":"VideoObject","name":"Обзор Galaxy S25","description":"Тесты камеры","thumbnailUrl":"https://example.com/thumb.jpg","uploadDate":"2026-12-01","embedUrl":"https://www.youtube.com/embed/ID"}
3. Вставь в `<script type="application/ld+json">`.
4. uploadDate в формате ГГГГ-ММ-ДД, превью доступно по thumbnailUrl.
5. Search Console → Video pages покажет, видит ли Google видео.
errors:
- Не хватает thumbnailUrl: добавь обязательное поле.
- Видео скрыто или под вкладкой: Google его не найдёт.
check:
- Rich Results Test определяет Video без ошибок.

### проверить-rich-results-test
name: Проверить разметку в Rich Results Test
keys: rich results test, проверка разметки, structured data testing, schema validator, тест микроразметки
desc: Понятно, какие типы разметки видит Google и где ошибки.
when: Добавил JSON-LD и хочешь убедиться, что он работает.
steps:
1. Открой search.google.com/test/rich-results.
2. Введи URL страницы и нажми Test URL (или вставь код на вкладке Code).
3. Дождись результата, открой найденные элементы.
4. Красные Errors — обязательно исправь, жёлтые Warnings — по возможности.
5. Исправь код и запусти тест заново.
6. Для общей валидации типов используй validator.schema.org.
errors:
- Страница закрыта от Googlebot: открой в robots.txt.
- Разметка динамическая: используй Test URL, не вставку кода.
check:
- Статус Page is eligible, красных ошибок нет.

### ускорить-wordpress-блог-бесплатно
name: Ускорить WordPress-блог бесплатными средствами
keys: ускорить wordpress, кэш, медленный сайт, lazy load, оптимизация wordpress, litespeed
desc: Блог грузится заметно быстрее без платных плагинов.
when: PageSpeed Insights показывает долгую загрузку или красные метрики.
steps:
1. Замерь: pagespeed.web.dev, запиши LCP и баллы для мобильных.
2. Поставь один кэш-плагин: LiteSpeed Cache (если хостинг LiteSpeed), иначе WP Super Cache или W3 Total Cache.
3. Картинки сожми в Squoosh или плагином (Converter for Media, WebP), включи lazy load.
4. Удали неиспользуемые плагины и тяжёлые темы, оставь те, что нужны.
5. Включи сжатие (Gzip/Brotli) и актуальную версию PHP на хостинге.
6. Замерь снова.
errors:
- Два кэш-плагина сразу ломают сайт: оставь один.
- Вёрстка поехала после минификации JS: отключи минификацию JS.
check:
- LCP до 2,5 секунды на мобильных, балл выше замера до правок.

### выбрать-бесплатный-seo-плагин-wordpress
name: Выбрать и настроить бесплатный SEO-плагин WordPress
keys: yoast, rank math, seo плагин, all in one seo, настройка seo wordpress
desc: Установлен один SEO-плагин с базовой настройкой.
when: Запускаешь WordPress-блог и нужны title, sitemap, разметка.
steps:
1. Выбери один: Rank Math (много функций бесплатно) или Yoast SEO (проще и стабильнее).
2. Plugins → Add New → найди, Install → Activate.
3. Пройди мастер: тип сайта «Блог», имя сайта, логотип.
4. Включи sitemap и проверь адрес example.com/sitemap_index.xml.
5. Задай шаблон title: «%title% | %sitename%».
6. Подключи Search Console и отправь sitemap.
errors:
- Два SEO-плагина: деактивируй лишний, иначе дубли тегов.
- Сайт закрыт от индексации: Settings → Reading → снять галочку Discourage search engines.
check:
- В «Просмотр кода» страницы один title, один canonical, нет лишних meta robots.

### файл-llms-txt-пример
name: Создать файл llms.txt (пример)
keys: llms.txt, файл для ии, llms txt пример, ии краулеры, navigation для ии
desc: Простой файл в корне сайта с описанием и главными страницами.
when: Хочешь дать ИИ-системам краткую карту сайта, понимая, что эффект не гарантирован.
steps:
1. Создай текстовый файл llms.txt, он должен открываться по example.com/llms.txt.
2. Первая строка — заголовок: `# My Shop`.
3. Ниже короткое описание после `>`: `> Обзоры телефонов на узбекском языке.`
4. Раздел `## Главное`, под ним список: `- [Обзор Galaxy S25](https://example.com/s25): тесты и вывод`.
5. Загрузи в корень сайта и проверь адрес в браузере.
errors:
- Файл не открывается: проверь, что лежит в корне, не в папке темы.
- Рассчитываешь на рост трафика: гарантий нет, главное — хороший контент.
check:
- example.com/llms.txt открывается как обычный текст.

### проверить-цитирует-ли-chatgpt-сайт
name: Проверить вручную, цитируют ли ИИ твой сайт
keys: цитирует ли chatgpt, perplexity, ии цитаты, упоминание сайта, проверка ии выдачи
desc: Таблица, в каких ИИ-ответах твой сайт упомянут или нет.
when: Раз в месяц нужно понять видимость в ИИ.
steps:
1. Выпиши 10 вопросов, которые задаёт твоя аудитория (например «лучший телефон до 300 долларов»).
2. Задай их в ChatGPT с включённым поиском, в Perplexity и в Gemini.
3. Открой источники в ответе (Sources, ссылки) и отметь, есть ли твой домен.
4. Запиши в таблицу: вопрос, ИИ, упомянут ли сайт, какие конкуренты.
5. Для страниц, которых нет в ответах, усиль прямые ответы и таблицы, повтори проверку через месяц.
errors:
- Ответы меняются от раза к разу: делай по 2–3 запуска.
- Включённый поиск обязателен, иначе источников не будет.
check:
- Есть таблица с датой замера для сравнения в следующем месяце.
