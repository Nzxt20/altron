"""Стенд: находит ли память знаний ответ ПО ТЕМЕ на русский вопрос о коде (21.12.2026, «не сиди без дела» — мерка для поиска).

Вопрос считается решённым, если среди первых трёх кусков kind="code" есть текст, подходящий под ожидаемое выражение.
Ничего не пишет, только читает память.

  venv/bin/python tools/code_know_bench.py          — счёт и список промахов
  venv/bin/python tools/code_know_bench.py -v       — ещё и что нашлось первым
"""
from __future__ import annotations

import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "core"))

CASES = [
    # Python
    ("чем отличается list от tuple в python", r"difference between lists? and tuples?|tuples? are immutable"),
    ("как отсортировать словарь по значению", r"sort a dictionary by value|sorted\(.*items\(\)"),
    ("прочитать файл построчно python", r"line by line|for line in|readlines?\("),
    ("как объединить два словаря в python", r"merge two dictionar|\{\*\*|\| ?operator|dict\.update|\.update\("),
    ("что делает yield в python", r"yield"),
    ("как проверить что файл существует python", r"os\.path\.(exists|isfile)|Path\(.*\)\.(exists|is_file)|file exists"),
    ("разбить строку по разделителю python", r"\.split\("),
    ("как сделать запрос http с таймаутом python", r"timeout"),
    ("запустить внешнюю команду из python", r"subprocess"),
    ("что такое декоратор в python", r"decorator"),
    ("виртуальное окружение python создать", r"venv|virtualenv"),
    ("как писать тесты pytest фикстуры", r"fixture"),
    ("регулярное выражение замена python", r"re\.sub"),
    # JavaScript / TypeScript
    ("что такое замыкание в javascript", r"closure"),
    ("разница между let var const", r"\blet\b.*\bconst\b|\bvar\b.*\blet\b"),
    ("как удалить элемент из массива javascript", r"splice|filter\("),
    ("что такое promise и async await", r"[Pp]romise|await"),
    ("как скопировать объект javascript глубокая копия", r"deep (clone|copy)|structuredClone|JSON\.parse\(JSON\.stringify"),
    ("typescript разница interface и type", r"interface.*type|type alias"),
    ("typescript дженерики ограничения", r"generic|extends"),
    # Swift
    ("как развернуть optional в swift", r"optional binding|if let|guard let|unwrap"),
    ("обработка ошибок в swift", r"do \{|try|throws|catch"),
    ("разница struct и class в swift", r"struct.*class|value type|reference type"),
    ("swift async await задачи", r"async|await|Task"),
    # shell / git
    ("как в bash проверить что папка существует", r"-d "),
    ("bash цикл по файлам в папке", r"for \w+ in"),
    ("как отменить последний коммит git", r"git reset|git revert|undo.*commit"),
    ("удалить ветку git локально и удалённо", r"branch -[dD]|push .*--delete"),
    ("git изменить сообщение последнего коммита", r"--amend"),
    ("найти файлы по имени в терминале", r"\bfind\b"),
    ("найти текст в файлах рекурсивно grep", r"grep -[a-zA-Z]*r|grep.*recursive"),
    ("распаковать архив tar gz", r"tar -?[a-z]*x"),
    # практики
    ("код ревью на что смотреть ревьюеру", r"[Cc]ode [Rr]eview|reviewer"),
    ("как называть переменные и функции правила", r"naming|names? should|camelCase|snake_case"),
    ("функция должна делать одно дело чистый код", r"one thing|single responsibility|do one"),
    ("что такое технический долг", r"technical debt"),
    ("sql инъекция как защититься", r"SQL [Ii]njection|parameterized|prepared statement"),
    ("как хранить пароли пользователей безопасно", r"hash|bcrypt|argon2|salt"),
    ("балансировщик нагрузки как устроен", r"load balanc"),
    ("rust владение и заимствование", r"ownership|borrow"),
    ("go обработка ошибок обёртка", r"errors?\.(Is|As|New)|fmt\.Errorf|%w|error wrapping"),
    # второй круг (21.12, ночь): веб, базы, инструменты, алгоритмы, приложения
    ("как выровнять блок по центру css", r"center|justify-content|align-items|margin: ?0? ?auto"),
    ("css flexbox расположить элементы в ряд", r"flex"),
    ("адаптивная вёрстка медиа запросы", r"@media|media quer|responsive"),
    ("как отправить форму без перезагрузки страницы javascript", r"preventDefault|fetch\(|XMLHttpRequest|ajax"),
    ("обработчик события клика javascript", r"addEventListener|onclick|click"),
    ("локальное хранилище браузера сохранить данные", r"localStorage|sessionStorage"),
    ("sql соединить две таблицы", r"\bJOIN\b|join"),
    ("sql сгруппировать и посчитать количество", r"GROUP BY|COUNT\("),
    ("индекс в базе данных зачем нужен", r"index"),
    ("docker собрать образ и запустить контейнер", r"docker (build|run)|Dockerfile"),
    ("переменные окружения прочитать в python", r"os\.environ|getenv"),
    ("аргументы командной строки разобрать python", r"argparse|sys\.argv|click"),
    ("бинарный поиск в отсортированном массиве", r"binary search|bisect"),
    ("быстрая сортировка сложность алгоритма", r"quicksort|quick sort|O\(n log n\)|n log n"),
    ("обход графа в ширину", r"breadth[- ]first|BFS"),
    ("рекурсия и переполнение стека", r"recursion|stack overflow|RecursionError|recursive"),
    ("многопоточность и гонка данных блокировка", r"race condition|lock|mutex|thread"),
    ("асинхронные запросы python asyncio gather", r"asyncio|gather"),
    ("кэширование результатов функции python", r"lru_cache|cache|memoiz"),
    ("логирование в python настроить уровень", r"logging|basicConfig|setLevel"),
    ("как измерить время выполнения кода python", r"timeit|perf_counter|time\.time"),
    ("node прочитать файл асинхронно", r"readFile|fs\.promises|fs/promises"),
    ("npm установить зависимости package json", r"npm (install|i|ci)|package\.json"),
    ("react состояние компонента хук", r"useState|hook|state"),
    ("swiftui список с навигацией", r"List|NavigationStack|NavigationLink|NavigationView"),
    ("swift протокол и расширение", r"protocol|extension"),
    ("android разрешения в манифесте", r"permission|AndroidManifest"),
    ("git слияние конфликт как разрешить", r"merge conflict|conflict|mergetool"),
    ("git посмотреть историю коммитов", r"git log"),
    ("git временно спрятать изменения", r"stash"),
    ("права доступа к файлу сделать исполняемым", r"chmod"),
    ("ssh ключ создать и добавить", r"ssh-keygen|ssh-add|authorized_keys"),
    ("curl отправить post запрос json", r"curl .*(-d|--data|-X ?POST)|Content-Type"),
    ("cron запускать скрипт каждый день", r"cron|crontab|launchd"),
    ("юнит тест замокать функцию python", r"mock|patch|monkeypatch"),
    ("рефакторинг длинной функции", r"refactor|extract|smaller functions|long (function|method)"),
    ("принципы solid", r"SOLID|single responsibility|open[/-]closed|Liskov"),
    ("rest api коды ответа ошибки", r"status code|4\d\d|HTTP"),
    ("jwt токен авторизация", r"JWT|JSON Web Token|token"),
    ("xss межсайтовый скриптинг защита", r"XSS|[Cc]ross[- ][Ss]ite [Ss]cripting|escape|sanitiz"),
    # третий круг (21.12, ночь): темы проектов хозяина
    ("ffmpeg обрезать видео по времени", r"-ss|-t |-to |trim"),
    ("ffmpeg склеить несколько видео в одно", r"concat"),
    ("ffmpeg извлечь звук из видео", r"-vn|-acodec|audio"),
    ("ffmpeg изменить размер видео", r"scale=|-s |resize"),
    ("applescript показать диалог с кнопками", r"display dialog|buttons"),
    ("applescript запустить приложение и нажать клавишу", r"tell application|keystroke|System Events"),
    ("выполнить applescript из терминала", r"osascript"),
    ("значок в строке меню macos swift", r"NSStatusItem|NSStatusBar|MenuBarExtra|menu bar"),
    ("blender python добавить куб и материал", r"bpy\.|primitive_cube_add|material"),
    ("blender python рендер в файл", r"bpy\.ops\.render|render\.filepath|render"),
    ("unreal python создать актёра в сцене", r"unreal\.|spawn_actor|EditorLevelLibrary|[Aa]ctor"),
    ("playwright дождаться элемента и кликнуть", r"wait_for|locator|click"),
    ("playwright сделать скриншот страницы", r"screenshot"),
    ("selenium найти элемент по css селектору", r"find_element|By\.CSS_SELECTOR|css selector"),
    ("websocket сервер на python", r"websockets|serve\(|WebSocket"),
    ("redis сохранить ключ со сроком жизни", r"EXPIRE|SETEX|TTL|ex="),
    ("nginx обратный прокси настройка", r"proxy_pass|reverse proxy"),
    ("jwt проверить подпись токена python", r"jwt\.decode|verify|signature"),
    ("ollama запустить модель локально", r"ollama (run|pull|serve)|api/generate|api/chat"),
    ("mlx запустить языковую модель на mac", r"mlx|mlx_lm|mlx-lm"),
    ("whisper распознать речь из файла", r"whisper|transcri"),
    ("telegram бот ответить на сообщение aiogram", r"aiogram|message\.answer|reply|Dispatcher"),
    ("youtube data api загрузить видео", r"videos\(\)\.insert|youtube\.videos|upload|MediaFileUpload"),
    ("davinci resolve скрипт python получить проект", r"GetProjectManager|GetCurrentProject|[Rr]esolve"),
]


def main(verbose: bool) -> int:
    import brain
    ok, miss, t0 = 0, [], time.time()
    for q, want in CASES:
        got = [str(g.get("text", "")) for g in (brain.quick(q, k=8) or []) if isinstance(g, dict) and g.get("kind") == "code"][:3]
        hit = any(re.search(want, t) for t in got)
        ok += hit
        first = (got[0][:90].replace("\n", " ") if got else "— ничего")
        if not hit:
            miss.append((q, first))
        if verbose:
            print(f"{'✅' if hit else '❌'} {q[:46]:<46} {first}")
    print(f"русские вопросы о коде: {ok}/{len(CASES)} = {100 * ok // len(CASES)}%, {1000 * (time.time() - t0) / len(CASES):.0f} мс на вопрос")
    for q, first in miss:
        print(f"  ❌ {q}  →  {first}")
    return 0 if ok >= len(CASES) * 0.9 else 1


if __name__ == "__main__":
    sys.exit(main("-v" in sys.argv))
