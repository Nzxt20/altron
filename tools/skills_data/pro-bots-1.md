# область: Telegram-боты и автоматизация

### бот-в-botfather-токен-в-env
name: Бот в BotFather и токен в .env
keys: создать телеграм бота, botfather, токен бота, newbot, .env, утёк токен, revoke, где хранить токен
desc: Как завести бота и не потерять токен: он живёт только в .env.
when: Перед первым запуском любого бота.
steps:
1. В Telegram открой @BotFather, команда /newbot.
2. Имя любое, username латиницей и с «bot» на конце.
3. Токен вида 123456:AAH... положи в .env: BOT_TOKEN=...
4. Добавь .env в .gitignore до первого коммита.
5. В коде: os.getenv("BOT_TOKEN") или python-dotenv.
errors:
- Токен попал в код или скриншот: в BotFather /revoke выдаст новый, старый умрёт.
- Пробел или кавычки в .env дают Unauthorized.
check:
- curl https://api.telegram.org/bot<TOKEN>/getMe отвечает ok:true.
- git status не показывает .env.

### aiogram-3-первый-бот
name: Первый бот на aiogram 3
keys: бот на python, aiogram, aiogram 3, dispatcher, start_polling, бот не отвечает, ответ на старт
desc: Минимальный бот на aiogram 3, который отвечает на /start.
when: Нужен рабочий скелет бота за 5 минут.
steps:
1. python -m venv venv, затем pip install aiogram python-dotenv.
2. bot = Bot(token=BOT_TOKEN); dp = Dispatcher().
3. @dp.message(CommandStart()) async def start(m: Message): await m.answer("Привет").
4. async def main(): await dp.start_polling(bot); в конце asyncio.run(main()).
5. python main.py, напиши боту /start.
errors:
- Код из aiogram 2 (executor, message_handler) в версии 3 не работает.
- Нет await перед m.answer: ответа нет, в логе предупреждение.
- Два запущенных экземпляра: ошибка 409 Conflict.
check:
- Бот отвечает на /start.
- В консоли нет Traceback.

### команды-и-меню-бота
name: Команды и кнопка меню бота
keys: меню команд бота, setcommands, список команд, set_my_commands, команда help, как добавить команду
desc: Как задать список команд, который виден в кнопке «Меню».
when: Бот умеет больше одной команды.
steps:
1. Обработчик: @dp.message(Command("help")).
2. Список: await bot.set_my_commands([BotCommand(command="help", description="Что умею")]).
3. Вызови его один раз при старте бота.
4. Имя команды: латиница в нижнем регистре, цифры, _, до 32 знаков.
5. Админ-команды: scope=BotCommandScopeChat(chat_id=ADMIN_ID), остальным их не видно.
errors:
- Заглавная буква в имени команды: список не принимается.
- Команды правили в BotFather, а код их перезаписал: храни список в одном месте.
check:
- Кнопка «Меню» слева от поля ввода показывает команды.
- /help отвечает.

### inline-кнопки-и-callback
name: Inline-кнопки и нажатия
keys: кнопки под сообщением, inline клавиатура, callback_data, callback_query, нажатие кнопки, часики на кнопке
desc: Кнопки под сообщением и обработка нажатия.
when: Нужен выбор «да/нет», меню или пагинация в боте.
steps:
1. b = InlineKeyboardBuilder(); b.button(text="Да", callback_data="yes"); b.adjust(2).
2. await m.answer("Выбери", reply_markup=b.as_markup()).
3. @dp.callback_query(F.data == "yes") async def yes(c: CallbackQuery).
4. Всегда await c.answer(): иначе на кнопке крутятся часики.
5. Заменить текст: await c.message.edit_text("Готово").
errors:
- callback_data длиннее 64 байт: BUTTON_DATA_INVALID.
- edit_text с тем же текстом: «message is not modified».
check:
- Нажатие меняет сообщение без часиков.
- Кнопки старого сообщения тоже работают.

### вебхук-или-long-polling
name: Вебхук или long polling
keys: webhook или polling, вебхук для бота, setWebhook, getUpdates, https для бота, webhook не приходит
desc: Как выбрать способ получения апдейтов и не запутаться при переключении.
when: Бот уходит с ноутбука на сервер.
steps:
1. Polling: ничего не открывай, просто start_polling. Хорошо для разработки и малой нагрузки.
2. Вебхук: нужен https-адрес на порту 443, 80, 88 или 8443.
3. Поставь: bot.set_webhook(url, secret_token="длинная-случайная-строка").
4. Сервер проверяет заголовок X-Telegram-Bot-Api-Secret-Token.
5. Назад на polling: await bot.delete_webhook() до start_polling.
errors:
- Включён вебхук, а запущен polling: апдейты не приходят.
- Самоподписанный сертификат без загрузки в setWebhook.
check:
- getWebhookInfo: pending_update_count около 0.
- Поле last_error_message пустое.

### деплой-бота-systemd-docker
name: Бот на сервере: systemd или Docker
keys: запустить бота на сервере, бот падает после закрытия ssh, systemd unit, docker compose бот, автозапуск бота
desc: Как заставить бота работать круглосуточно и подниматься после сбоя.
when: Бот должен жить без твоего ноутбука.
steps:
1. Код в /opt/bot, venv и pip install -r requirements.txt.
2. /etc/systemd/system/bot.service: EnvironmentFile=/opt/bot/.env, ExecStart=/opt/bot/venv/bin/python main.py, Restart=always; в [Install] WantedBy=multi-user.target.
3. sudo systemctl daemon-reload && sudo systemctl enable --now bot.
4. Docker: в compose restart: unless-stopped, env_file: .env.
5. Логи: journalctl -u bot -f.
errors:
- nohup или screen: бот умирает при перезагрузке.
- Относительный путь к .env в unit-файле.
check:
- systemctl status bot: active (running).
- После sudo reboot бот отвечает сам.

### автопост-в-канал-по-расписанию
name: Автопост в канал по расписанию
keys: бот постит в канал, отложенный пост, расписание публикаций, apscheduler, chat not found, автопостинг
desc: Бот публикует посты в канал в нужное время из очереди.
when: Посты нужно выпускать без ручной отправки.
steps:
1. Добавь бота в канал админом с правом «Публикация сообщений».
2. chat_id: "@username" публичного канала или -100... для приватного.
3. Очередь постов храни в файле или таблице: время, текст, статус.
4. AsyncIOScheduler (apscheduler) раз в минуту берёт посты со временем в прошлом и статусом new, после отправки ставит sent.
5. Разово: долгое нажатие на «Отправить», пункт «Отправить позже».
errors:
- chat not found: бот не админ или неверный id.
- Незакрытый тег при parse_mode=HTML: BadRequest.
check:
- Тестовый пост уходит на ближайшую минуту.
- После перезапуска бота повторов нет.

### бот-приёмник-заявок-с-формой
name: Приём заявок в боте по шагам
keys: форма заявки в боте, fsm aiogram, собрать имя и телефон, заявки админу, состояния диалога
desc: Диалог из вопросов, который собирает заявку и отправляет её тебе.
when: Нужна анкета или заказ через бота.
steps:
1. class Form(StatesGroup): name = State(); phone = State().
2. На /start: await state.set_state(Form.name), спроси имя.
3. Следующий обработчик ловит Form.name, сохраняет state.update_data(name=m.text), переключает на Form.phone.
4. Телефон проверь регуляркой, при ошибке спроси ещё раз.
5. Собери данные: await bot.send_message(ADMIN_ID, text), потом state.clear().
errors:
- MemoryStorage теряет шаги при перезапуске: для долгих форм Redis.
- Нет кнопки отмены: человек застревает в форме.
check:
- Тестовая заявка пришла админу целиком.
- /cancel сбрасывает состояние.

### оплата-в-боте-порядок-работ
name: Оплата в боте: общий порядок
keys: принимать оплату в телеграм боте, send_invoice, pre_checkout, telegram stars, платёж в боте, провайдер оплаты
desc: Последовательность шагов приёма платежа без лишнего кода.
when: Бот продаёт товар или услугу.
steps:
1. BotFather: /mybots, бот, Payments, провайдер (список зависит от страны), тестовый токен.
2. bot.send_invoice(chat_id, title, description, payload, provider_token, currency, prices=[LabeledPrice]). Сумма в сотых долях.
3. На pre_checkout_query ответь ok=True за 10 секунд.
4. На F.successful_payment выдай товар, запиши payload.
5. Цифровое: Telegram Stars, currency="XTR", provider_token пустой.
errors:
- Не ответил за 10 секунд: платёж сорван.
- Сумма в рублях вместо копеек.
check:
- Тестовая карта провайдера проходит.
- Запись о платеже есть в базе.

### n8n-в-docker-на-своём-сервере
name: n8n на своём сервере в Docker
keys: поставить n8n, n8n docker, n8n self-hosted, автоматизация на своём сервере, n8n пропали сценарии
desc: Запуск n8n так, чтобы сценарии и ключи переживали перезапуск.
when: Нужна бесплатная замена Zapier на своём железе.
steps:
1. docker volume create n8n_data.
2. docker run -d --name n8n -p 5678:5678 -v n8n_data:/home/node/.n8n docker.n8n.io/n8nio/n8n.
3. Открой http://localhost:5678, создай владельца.
4. Для сервера добавь -e GENERIC_TIMEZONE=Asia/Tashkent и -e WEBHOOK_URL=https://твой-домен/.
5. Для автозапуска --restart unless-stopped.
errors:
- Без тома -v все сценарии пропадают при пересоздании контейнера.
- Потерян N8N_ENCRYPTION_KEY: сохранённые доступы не расшифровать, сохрани ключ.
check:
- После docker restart n8n сценарии на месте.
- Вебхук-адрес в узле показывает твой домен.

### n8n-триггер-узлы-действие
name: n8n: сценарий от триггера до действия
keys: сценарий n8n, workflow, узлы n8n, trigger node, webhook test url, n8n выражения, не срабатывает по расписанию
desc: Как собрать сценарий: триггер, обработка, действие.
when: Нужна автоматизация без кода.
steps:
1. Новый workflow, триггер: Schedule (09:00 ежедневно), Webhook или Telegram Trigger.
2. Следующий узел, например HTTP Request, GET.
3. Данные передавай выражением {{ $json.title }}.
4. Условие: узел IF, ветки true и false.
5. Telegram, Send Message: ключ бота и Chat ID. Execute workflow, затем тумблер Active.
errors:
- Сценарий не включён: триггер молчит.
- Webhook в тесте работает по адресу /webhook-test/, в бою по /webhook/.
check:
- Вкладка Executions: запуск зелёный.
- Сообщение пришло в чат.

### make-сценарий-первый-запуск
name: Make: сценарий с нуля
keys: make.com, интегромат, сценарий make, модули, router, операции make, автоматизация без кода
desc: Как собрать сценарий в Make и не сжечь лимит операций.
when: Хочется облачную автоматизацию без своего сервера.
steps:
1. В Make: Create a new scenario, плюс, выбери триггер-модуль (Watch RSS, Webhooks, Google Sheets).
2. Следующий модуль, например Telegram Bot: Send a Message; в connection вставь токен бота.
3. Данные из первого модуля подставляй кружками из панели.
4. Фильтр: клик по линии между модулями, условие.
5. Проверь кнопкой Run once, затем включи Scheduling.
errors:
- Каждый запуск модуля это операция: бесплатный тариф ограничен, платно за больше.
- Частый опрос съедает лимит: ставь интервал побольше.
check:
- В History запуск зелёный.
- Расход операций в панели в норме.

### zapier-хватит-ли-бесплатного
name: Zapier: когда хватает бесплатного
keys: zapier бесплатно, zap, запиер, лимит задач, платный zapier, чем заменить zapier
desc: Как понять, укладывается ли задача в бесплатный тариф Zapier.
when: Выбираешь между Zapier, Make и n8n.
steps:
1. Прикинь задачи в месяц: бесплатный тариф даёт порядка сотни, точное число смотри на zapier.com/pricing.
2. На бесплатном простой Zap: один триггер и одно действие.
3. Нужны ветки, фильтры, несколько шагов: это платно, подписка.
4. Опрос триггера на бесплатном идёт с задержкой в минуты, не мгновенно.
5. Шагов много или запусков больше сотни: бери Make или n8n на своём сервере.
errors:
- Включил Zap на частую почту и за неделю выжег лимит задач.
- Ждёшь мгновенной реакции от опроса.
check:
- Счётчик задач в Zapier меньше лимита.
- Задача не требует ветвления.

### вебхук-проверка-подписи
name: Вебхук и проверка подписи
keys: что такое webhook, вебхук подпись, hmac, проверка подлинности вебхука, secret token, чужие запросы на сервер
desc: Как принять вебхук и убедиться, что запрос прислал нужный сервис.
when: Сервис шлёт события на твой адрес.
steps:
1. Вебхук это POST от сервиса на твой URL при событии.
2. Возьми секрет из .env и сырое тело запроса, не разобранный JSON.
3. Считай hmac.new(secret, body, hashlib.sha256).hexdigest().
4. Сравни с заголовком через hmac.compare_digest (GitHub: X-Hub-Signature-256). У Telegram проще: X-Telegram-Bot-Api-Secret-Token.
5. Верно: 200 сразу, работа в фоне. Неверно: 401.
errors:
- Сравнение через == открывает перебор по времени.
- Тело уже переписано парсером: подпись не сойдётся.
check:
- Запрос с неверной подписью получает 401.
- Настоящее событие проходит.

### ngrok-и-cloudflared-для-теста
name: ngrok и cloudflared для теста
keys: открыть localhost в интернет, туннель для вебхука, ngrok, cloudflared, trycloudflare, тест вебхука с ноутбука
desc: Как временно дать боту или сервису публичный https-адрес для проверки.
when: Вебхук нужно проверить с ноутбука до деплоя.
steps:
1. Запусти свой сервер, например на порту 8080.
2. Cloudflared без аккаунта: brew install cloudflared, затем cloudflared tunnel --url http://localhost:8080.
3. Или ngrok: скачай с ngrok.com, ngrok config add-authtoken ТОКЕН, ngrok http 8080.
4. Возьми выданный https-адрес и поставь вебхук на него.
5. Закончил: bot.delete_webhook() и закрой туннель.
errors:
- Адрес меняется при перезапуске туннеля: setWebhook заново.
- Порт в туннеле не совпал с портом сервера.
check:
- getWebhookInfo без last_error_message.
- Запрос в браузере по адресу доходит до сервера.

### rss-в-telegram-канал
name: RSS в Telegram-канал
keys: новости в канал автоматически, rss бот, feedparser, rss в телеграм, дубликаты постов
desc: Как автоматически постить новые записи из RSS в канал.
when: Нужен автопост новостей или своих публикаций.
steps:
1. Вариант без кода: в n8n узел RSS Feed Read Trigger, затем Telegram, Send Message с {{ $json.title }} и {{ $json.link }}.
2. Вариант на Python: feedparser.parse(url).
3. Храни id уже отправленных записей в файле или SQLite.
4. Первый запуск: сначала пометь всё старое как отправленное.
5. Шли от старых к новым с паузой 1-3 секунды.
errors:
- Без запоминания id канал получает дубли после каждого запуска.
- Первый запуск вываливает десятки старых записей.
check:
- Новая запись приходит один раз.
- После перезапуска старое не повторяется.

### google-таблица-как-база-бота
name: Google Таблица как база для бота
keys: хранить данные бота в таблице, gspread, google sheets api, service account, записать заявку в таблицу
desc: Как бот читает и пишет в Google Таблицу без отдельной базы.
when: Данных мало и их должен видеть человек.
steps:
1. Google Cloud Console: проект, включи Google Sheets API.
2. Создай service account и скачай ключ JSON.
3. Открой доступ таблице на e-mail этого аккаунта, роль «Редактор».
4. pip install gspread, затем gc = gspread.service_account(filename="sa.json"); ws = gc.open("Заявки").sheet1.
5. Запись: ws.append_row([имя, телефон]); нескольких строк сразу: append_rows.
errors:
- Таблица не открыта для e-mail из JSON: ошибка 403.
- Много мелких запросов упираются в лимит в минуту: пиши пачкой, читай через кэш.
check:
- Новая строка видна в таблице.
- sa.json в .gitignore.

### ии-ответы-в-боте-через-api
name: ИИ-ответы в боте через API
keys: бот с нейросетью, chatgpt в телеграм боте, ключ api на сервере, ответ ии в боте, лимит на пользователя
desc: Как подключить модель к боту, чтобы ключ был в безопасности, а расход под контролем.
when: Бот должен отвечать умно.
steps:
1. Ключ API лежит в .env на сервере, в бот и репозиторий он не попадает.
2. В обработчике: await bot.send_chat_action(chat_id, "typing"), затем вызов API с таймаутом 30 секунд.
3. Задай max_tokens (например 500) и системный промпт.
4. История: последние 10 сообщений на человека.
5. Лимит: например 10 запросов в час на user_id. Ответ длиннее 4096 знаков режь на части.
errors:
- Ключ в коде или логах: сразу перевыпусти.
- Нет таймаута: бот зависает на одном человеке.
check:
- Ключа нет в git и логах.
- Расход в кабинете провайдера в рамках.

### лимиты-и-флуд-telegram
name: Лимиты Telegram и флуд
keys: too many requests, 429, retry_after, рассылка бота, лимит сообщений в секунду, бот заблокирован пользователем
desc: Как слать сообщения без блокировок и ошибки 429.
when: Рассылка или быстрые ответы бота.
steps:
1. Ориентиры: до 30 сообщений в секунду всего, около 1 в секунду в один чат, до 20 в минуту в группу.
2. В рассылке пауза 0.05 секунды между отправками.
3. На ошибку 429 жди: except TelegramRetryAfter as e: await asyncio.sleep(e.retry_after).
4. TelegramForbiddenError означает, что человек заблокировал бота: убери его из базы.
5. Текст до 4096 знаков, подпись к картинке до 1024.
errors:
- Повтор без ожидания: лимит растёт.
- Рассылка в одном потоке на тысячи людей без пауз.
check:
- В логах нет 429 после паузы.
- Рассылка доходит до конца списка.

### логи-и-ошибки-бота
name: Логи и ошибки бота
keys: логи бота, бот молчит, ошибка unauthorized, conflict 409, can't parse entities, logging python
desc: Как видеть, почему бот сломался, и узнавать об ошибках раньше пользователей.
when: Бот молчит или падает.
steps:
1. logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s").
2. Файл с ротацией: RotatingFileHandler(maxBytes=5_000_000, backupCount=3).
3. Общий обработчик @dp.errors(): пиши ошибку в лог и сообщи админу.
4. На сервере: journalctl -u bot --since "1 hour ago".
5. Частое: Unauthorized: токен; Conflict 409: два экземпляра; can't parse entities: кривой HTML.
errors:
- В логи попали токен или личные сообщения.
- Пустой except глотает ошибку.
check:
- Тестовая ошибка пришла админу.
- Файл логов не растёт бесконечно.

### админ-проверка-по-user-id
name: Админ-проверка по user_id
keys: защита бота, команды только для админа, user id, безопасность телеграм бота, чужие люди управляют ботом
desc: Как закрыть служебные команды бота от посторонних.
when: В боте есть рассылка, статистика или управление.
steps:
1. В .env: ADMIN_IDS=111,222; прочитай в список int.
2. Фильтр на админ-обработчик: F.from_user.id.in_(ADMIN_IDS).
3. Проверка по username не годится: его меняют, id нет.
4. Админ-команды показывай только админам: scope=BotCommandScopeChat.
5. Ввод пользователя не передавай в eval, exec и shell.
errors:
- Сверка со строкой вместо числа: админ не проходит.
- Токен в публичном репозитории: /revoke в BotFather.
check:
- Чужой аккаунт на /admin не получает ответа.
- Админ проходит.

### бэкап-и-перенос-бота
name: Бэкап и перенос бота
keys: резервная копия бота, перенести бота на другой сервер, sqlite backup, 409 conflict после переезда, миграция
desc: Что копировать и в каком порядке переносить бота без потери данных.
when: Меняешь сервер или защищаешься от поломки диска.
steps:
1. Копируй .env, базу, unit-файл или compose; код держи в git.
2. SQLite: sqlite3 bot.db ".backup 'bak.db'", по cron ночью (0 3 * * *).
3. Копию храни вне сервера: scp или rsync.
4. Перенос: развернуть на новом, остановить старый, скопировать свежую базу, запустить новый.
5. Вебхук: setWebhook на новый адрес.
errors:
- Старый и новый бот работают одновременно: 409 Conflict при polling.
- Бэкап ни разу не проверен на восстановление.
check:
- На чистой папке бэкап поднимается.
- Бот отвечает с нового сервера.
