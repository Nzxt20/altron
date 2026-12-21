/* V3: язык интерфейса RU / UZ / EN — по языку системы или localStorage 'altron_lang'.
   Переводит только «хром» окна (кнопки, подсказки, поля); ответы Альтрона не трогает.
   Русский — исходный, на нём ничего не делаем. */
(() => {
  const pick = (localStorage.getItem('altron_lang') || navigator.language || 'ru').slice(0, 2).toLowerCase();
  const L = pick === 'uz' || pick === 'en' ? pick : 'ru';
  document.documentElement.lang = L;
  window.ALTRON_LANG = L;
  if (L === 'ru') return;
  // ru: [uz, en]
  const D = {
    'Альтрон': ['Altron', 'Altron'], 'ALTRON': ['ALTRON', 'ALTRON'],
    'Чат': ['Chat', 'Chat'], 'Напомнить': ['Eslatma', 'Remind'],
    'Спросите Альтрона': ['Altrondan so‘rang', 'Ask Altron'], 'Спросите Альтрона…': ['Altrondan so‘rang…', 'Ask Altron…'],
    'Напишите Альтрону…': ['Altronga yozing…', 'Message Altron…'],
    'Слушаю…': ['Tinglayapman…', 'Listening…'], 'Думаю…': ['O‘ylayapman…', 'Thinking…'], 'Говорю…': ['Gapiryapman…', 'Speaking…'],
    'Думаю': ['O‘ylayapman', 'Thinking'], 'Секунду…': ['Bir soniya…', 'One moment…'],
    'Напишите или нажмите красный микрофон': ['Yozing yoki qizil mikrofonni bosing', 'Type or press the red mic'],
    'Говорите — после паузы отвечу сам': ['Gapiring — pauzadan keyin javob beraman', 'Speak — I’ll answer after a pause'],
    'Нажмите красную кнопку, чтобы перебить': ['To‘xtatish uchun qizil tugmani bosing', 'Press the red button to interrupt'],
    'закрыть': ['yopish', 'close'], 'открыть': ['ochish', 'open'],
    'Состояние Mac': ['Mac holati', 'Mac status'], 'Включить музыку': ['Musiqani yoqish', 'Play music'],
    'Как Mac?': ['Mac qalay?', 'How’s the Mac?'], 'Очистка': ['Tozalash', 'Clean up'], '▶︎ Музыка': ['▶︎ Musiqa', '▶︎ Music'],
    '⏸ Пауза': ['⏸ Pauza', '⏸ Pause'], 'Напоминания': ['Eslatmalar', 'Reminders'],
    'Открыть большое окно Альтрона': ['Altronning katta oynasini ochish', 'Open the full Altron window'],
    'Открыть Altron Chat': ['Altron Chatni ochish', 'Open Altron Chat'], 'Полное окно': ['To‘liq oyna', 'Full window'],
    'Прикрепить файл или фото': ['Fayl yoki rasm biriktirish', 'Attach a file or photo'],
    'Говорить голосом': ['Ovoz bilan gapirish', 'Speak by voice'], 'Выключить голос': ['Ovozni o‘chirish', 'Turn voice off'],
    'Создать напоминание': ['Eslatma yaratish', 'Create a reminder'], 'Скрыть подсказку': ['Maslahatni yashirish', 'Hide hint'],
    'Слух Альтрона': ['Altron eshitishi', 'Altron listening'], 'Модель': ['Model', 'Model'], 'Авто': ['Avto', 'Auto'],
    'Отправить': ['Yuborish', 'Send'], 'Отправить (Enter)': ['Yuborish (Enter)', 'Send (Enter)'],
    'Остановить': ['To‘xtatish', 'Stop'], 'Остановить (Esc)': ['To‘xtatish (Esc)', 'Stop (Esc)'], 'Стоп': ['Stop', 'Stop'],
    'Повторить': ['Qayta urinish', 'Retry'], 'Долго думаю…': ['Uzoq o‘ylayapman…', 'Taking a while…'],
    'Остановлено.': ['To‘xtatildi.', 'Stopped.'], 'Связь прервалась.': ['Aloqa uzildi.', 'Connection lost.'],
    'Пустой ответ.': ['Bo‘sh javob.', 'Empty answer.'],
    'Новый чат': ['Yangi chat', 'New chat'], 'Код': ['Kod', 'Code'], 'Язык интерфейса': ['Interfeys tili', 'Interface language'], 'Как в системе': ['Tizimdagidek', 'Same as system'], 'Кнопки и подсказки. Ответы Альтрона — на языке вопроса.': ['Tugmalar va maslahatlar. Altron savol tilida javob beradi.', 'Buttons and hints. Altron answers in the language you ask in.'], 'Подсветка клавиатуры в такт голосу': ['Ovoz bilan klaviatura yorug‘i', 'Keyboard light with voice'], 'Клавиатура MacBook мигает, когда Альтрон говорит.': ['Altron gapirganda MacBook klaviaturasi yonadi.', 'The MacBook keyboard pulses when Altron speaks.'], 'Слух вкл': ['Eshitish yoqiq', 'Listening on'], 'Слух выкл': ['Eshitish o‘chiq', 'Listening off'], 'Умный': ['Aqlli', 'Smart'], 'Недавние': ['Yaqindagilar', 'Recent'], 'Все чаты по папкам': ['Barcha chatlar papkalar bo‘yicha', 'All chats by folder'],
    'Авто (самое быстрое)': ['Avto (eng tez)', 'Auto (fastest)'], 'Общее': ['Umumiy', 'General'], 'Доброе утро': ['Xayrli tong', 'Good morning'], 'Добрый день': ['Xayrli kun', 'Good afternoon'], 'Добрый вечер': ['Xayrli kech', 'Good evening'], 'Доброй ночи': ['Xayrli tun', 'Good night'], 'Чем займёмся?': ['Nima qilamiz?', 'What shall we do?'],
    'Проекты': ['Loyihalar', 'Projects'], 'Поиск': ['Qidiruv', 'Search'], 'Настройки': ['Sozlamalar', 'Settings'],
    'Память': ['Xotira', 'Memory'], 'Знания': ['Bilimlar', 'Knowledge'], 'Учёба': ['O‘qish', 'Learning'],
    'Журнал': ['Jurnal', 'Log'], 'Отчёты': ['Hisobotlar', 'Reports'], 'Дашборд': ['Boshqaruv paneli', 'Dashboard'],
    'Терминал': ['Terminal', 'Terminal'], 'Запуски': ['Ishga tushirishlar', 'Runs'], 'Шаги агента': ['Agent qadamlari', 'Agent steps'],
    'Панель': ['Panel', 'Panel'], 'Слух': ['Eshitish', 'Listening'], 'Сцена': ['Sahna', 'Scene'], 'Офлайн': ['Oflayn', 'Offline'],
    'Умный режим': ['Aqlli rejim', 'Smart mode'], 'Отвечать голосом': ['Ovoz bilan javob berish', 'Answer by voice'],
    'Копировать': ['Nusxa olish', 'Copy'], 'Озвучить': ['O‘qib berish', 'Read aloud'], 'Закрыть': ['Yopish', 'Close'],
    'Закрыть (Esc)': ['Yopish (Esc)', 'Close (Esc)'], 'Отмена': ['Bekor qilish', 'Cancel'], 'Открыть': ['Ochish', 'Open'],
    'Добавить': ['Qo‘shish', 'Add'], 'Удалить чат': ['Chatni o‘chirish', 'Delete chat'], 'Забыть': ['Unutish', 'Forget'],
    'Запомнить': ['Eslab qolish', 'Remember'], 'Заново': ['Qaytadan', 'Again'], 'Изучить': ['O‘rganish', 'Study'],
    'Выполнить': ['Bajarish', 'Run'], 'Понятно': ['Tushunarli', 'Got it'], 'Экзамен': ['Imtihon', 'Exam'],
    'Перескажи': ['Qisqacha ayt', 'Summarize'], 'Ничего не найдено': ['Hech narsa topilmadi', 'Nothing found'],
    'Пока пусто.': ['Hozircha bo‘sh.', 'Nothing yet.'], 'Сегодня пока пусто.': ['Bugun hozircha bo‘sh.', 'Nothing today yet.'],
    'Как там MacBook?': ['MacBook qalay?', 'How’s the MacBook?'], 'Что ты обо мне знаешь?': ['Men haqimda nimani bilasan?', 'What do you know about me?'],
    'Посмотри на экран': ['Ekranga qara', 'Look at the screen'], 'Придумай идею для Reels': ['Reels uchun g‘oya o‘ylab top', 'Come up with a Reels idea'],
    'Папка проекта': ['Loyiha papkasi', 'Project folder'], 'Выбрать в Finder…': ['Finderda tanlash…', 'Choose in Finder…'],
    'Чаты не загрузились.': ['Chatlar yuklanmadi.', 'Chats didn’t load.'], 'Чатов пока нет — нажмите ＋': ['Hozircha chat yo‘q — ＋ ni bosing', 'No chats yet — press ＋'],
    'Скрыть терминал': ['Terminalni yashirish', 'Hide terminal'], 'Перезапустить оболочку': ['Qobiqni qayta ishga tushirish', 'Restart shell'],
    'Показать или скрыть панель': ['Panelni ko‘rsatish yoki yashirish', 'Show or hide panel'],
    '· Альтрон учится на каждом разговоре и может ошибаться.': ['· Altron har suhbatdan o‘rganadi va xato qilishi mumkin.', '· Altron learns from every conversation and can make mistakes.'],
  };
  const tr = s => { const k = s.trim(); const v = D[k]; return v ? s.replace(k, v[L === 'uz' ? 0 : 1]) : s; };
  const ATTR = ['title', 'aria-label', 'placeholder'];
  const fix = root => {
    const skip = '.a, .u, .msg, pre, code', keep = '.retry, .st';   // ответы не трогаем, кнопки в них — да
    if (root.nodeType === 3){ const pe = root.parentElement; if (pe && pe.closest(skip) && !pe.closest(keep)) return; const n = tr(root.nodeValue); if (n !== root.nodeValue) root.nodeValue = n; return; }
    if (root.nodeType !== 1 || root.closest && root.closest(skip) && !root.closest(keep)) return;
    for (const a of ATTR){ const v = root.getAttribute && root.getAttribute(a); if (v){ const n = tr(v); if (n !== v) root.setAttribute(a, n); } }
    const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT);
    for (let n = w.nextNode(); n; n = w.nextNode()){
      const el = n.nodeType === 3 ? n.parentElement : n; if (el && el.closest(skip) && !el.closest(keep)) continue;
      if (n.nodeType === 3){ const t = tr(n.nodeValue); if (t !== n.nodeValue) n.nodeValue = t; }
      else for (const a of ATTR){ const v = n.getAttribute(a); if (v){ const t = tr(v); if (t !== v) n.setAttribute(a, t); } }
    }
  };
  const css = document.createElement('style');
  css.textContent = L === 'uz'
    ? `#stop:not([hidden])::after{content:'Stop'!important} #log:empty::before{content:'Biror narsa so‘rang — yoki pastdagi maslahatni bosing.'!important}`
    : `#stop:not([hidden])::after{content:'Stop'!important} #log:empty::before{content:'Ask anything — or tap a suggestion below.'!important}`;
  const start = () => {
    if (location.pathname.startsWith('/mini')) document.head.appendChild(css);   // эти правила — только для мини-чата
    if (document.title) document.title = document.title.replace('Альтрон', 'Altron').replace('мини', 'mini');
    fix(document.body);
    new MutationObserver(ms => { for (const m of ms){
      if (m.type === 'characterData') fix(m.target);
      else if (m.type === 'attributes') fix(m.target);
      else m.addedNodes.forEach(fix);
    } }).observe(document.body, {subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ATTR});
  };
  if (document.body) start(); else document.addEventListener('DOMContentLoaded', start);
})();
