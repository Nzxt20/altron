"""Русский вопрос про код → английские слова для поиска по памяти (21.12.2026, просьба хозяина: «чтобы по-русски тоже находил»).

В памяти ~100 тысяч знаний по программированию, почти все на английском (документация Python, man, библиотеки).
Поиск идёт по словам, поэтому «как удалить файлы старше недели через find» не находил «delete files older».
expand(q) возвращает английские термины, которые brain._fts_query добавляет в запрос через OR.

Чтобы обычные вопросы («удали файл со стола», «какая память у телефона») не тянули документацию, расширение
включается только при явном признаке кода: однозначный термин («рекурсия», «хеш», «регулярное») или
техническое слово латиницей (python, git, find…) рядом с общим словом («файл», «удалить»).
Вызывает: core/brain.py (_fts_query).
"""
from __future__ import annotations

import re

# основа=английские слова; «!» в начале — слово однозначно про программирование
_RAW = """
!функци=function def|!метод=method|!подстрок=substring|!кортеж=tuple|!рекурси=recursion recursive|!переменн=variable|
!отлад=debug debugger pdb|!компил=compile compiler|!интерпрет=interpreter|!хеш=hash hashing|!хэш=hash hashing|!коллиз=collision|
!сортиров=sort sorted sorting|!регулярн=regex regular expression|!многопоточ=threading thread concurrent|!асинхрон=async asyncio await|
!корутин=coroutine|!итератор=iterator iter|!декоратор=decorator|!наследов=inheritance inherit subclass|!указател=pointer|
!утечк=leak|!стек=stack|!бинарн=binary|!двоичн=binary|!байт=byte bytes|!кодировк=encoding encode decode utf|!юникод=unicode|
!сериализ=serialize json pickle dump|!десериал=deserialize load parse|!парс=parse parser|!импорт=import|!скрипт=script|
!таймаут=timeout|!сокет=socket|!шифр=encrypt cipher crypto|!авториз=auth authorization|!транзакц=transaction|!округл=round floor ceil|
!перемеш=shuffle|!тензор=tensor|!градиент=gradient|!логир=logging log|!коммит=commit|!перебазир=rebase|!репозитор=repository repo clone|
!лямбд=lambda|!замыкан=closure|!булев=bool boolean|!кэш=cache|!кеш=cache|!буфер=buffer|!куки=cookie|!перенаправ=redirect|
!прокси=proxy|!массив=array list|!цикл=loop for while|!генератор=generator yield|!матриц=matrix array|!целочисл=int integer|
!дробн=float decimal|!исходник=source code|!юнит-тест=unittest test|!мьютекс=mutex lock|!семафор=semaphore|!демон=daemon|
!сигнатур=signature|!аргумент=argument args argv|!синтаксис=syntax|!трассировк=traceback stack trace|!брейкпоинт=breakpoint|
!слайс=slice|!срез=slice|!конкатен=concat concatenate join|!сжати=compress gzip zlib|!распак=extract unpack untar unzip|
!архив=archive tar zip gzip|!симлинк=symlink link|!права доступа=permission chmod|!эндпоинт=endpoint route|!вебсокет=websocket|
класс=class|словар=dict dictionary|строк=string str line|список=list|списк=list|множеств=set|исключени=exception|ошибк=error exception|
таблиц=table|поиск=search find|найти=find search|найд=find search|удал=delete remove unlink rm|файл=file|папк=directory folder dir|
каталог=directory|старше=older mtime|новее=newer mtime|разби=split|разделит=split separator delimiter|соедин=join concat connect|
объедин=merge join concat|замен=replace sub substitute|шаблон=pattern template|запрос=request query|ответ=response|сервер=server|
клиент=client|поток=thread stream|интерфейс=interface|памят=memory|очеред=queue|куч=heap|дерев=tree|граф=graph|узел=node|узл=node|
разбор=parse|параметр=parameter param|возвра=return|модул=module|пакет=package|библиотек=library|зависимост=dependency requirements|
установ=install|окружени=environment venv env|терминал=terminal shell|команд=command|процесс=process subprocess|сигнал=signal|
врем=time|дат=date datetime|задержк=sleep delay|порт=port|сет=network|парол=password|токен=token|баз=database db sqlite|
индекс=index|запис=write record|чтени=read|прочит=read|чита=read|откры=open|закры=close|копир=copy cp|перемест=move mv|
переимен=rename mv|ссылк=link symlink reference|пут=path|расширени=extension suffix|размер=size len length|длин=length len|
количеств=count len|сколько=count|сумм=sum|средн=mean average|случайн=random|уникальн=unique distinct|дубл=duplicate unique|
фильтр=filter|вектор=vector|нейросет=neural network|обучени=training train fit|тест=test unittest assert|журнал=log|ветк=branch|
слия=merge|конфликт=conflict|откат=revert reset rollback|вывод=print output stdout|вывест=print output|печат=print|ввод=input stdin|
формат=format|числ=number int float|услови=if condition|преобраз=convert cast|провер=check validate|пуст=empty none null|
обработ=handle handler|событ=event|кнопк=button|окн=window|изображ=image|картинк=image|цвет=color|звук=audio sound|загруз=load download upload|
скача=download|отправ=send post|получ=get receive fetch|заголов=header|рекурсивн=recursive|ключ=key|значени=value|элемент=element item|
перебор=iterate loop|повтор=repeat retry|останов=stop kill terminate|запус=run start exec|выполн=run execute|созда=create make mkdir|
измен=change modify update|добав=add append insert|сравн=compare diff equal|наход=find|содерж=contain content|начал=start begin|конец=end|!ревью=review reviewer|!инъекц=injection|!балансир=balancer balancing load|!владени=ownership|!заимствов=borrow borrowing|
!обертк=wrap wrapper wrapping|!дженерик=generic generics|!фикстур=fixture|!виртуальн=virtual venv virtualenv|!построчн=line readline readlines|
!рефактор=refactor refactoring|!линтер=linter lint|!миграц=migration migrate|!контейнер=container docker|!деплой=deploy deployment|
!опционал=optional unwrap|!протокол=protocol|!расширен=extension|!перечислен=enum enumeration|!кодстайл=style guide|!промис=promise|
отлича=difference differ different|отличи=difference differ|разниц=difference|существ=exists exist|внешн=external subprocess|
называ=naming name names|именов=naming name|чист=clean|технич=technical|долг=debt|защит=prevent prevention protect security|
хран=store storage storing|безопасн=secure security safely|пользовател=user|нагрузк=load|копи=copy clone|глубок=deep|объект=object|
ограничени=constraint constraints extends|разверн=unwrap unwrapping|отмен=undo cancel revert|последн=last latest recent|локальн=local locally|
удаленно=remote remotely|сообщени=message|ошиб=error errors exception|стил=style|правил=rule rules guideline convention|
производительн=performance fast speed|медленн=slow performance|оптимиз=optimize optimization performance|утил=utility util|
наследник=subclass|свойств=property attribute|поле=field|состояни=state|компонент=component|маршрут=route routing|
шаблонизатор=template|валидац=validate validation|авторизац=auth authorization|аутентифик=authentication login|сесси=session|!браузер=browser|!верстк=layout css|!адаптивн=responsive media|!манифест=manifest AndroidManifest|!исполняем=executable chmod|
!алгоритм=algorithm|!замока=mock patch monkeypatch|!мокать=mock patch|!хук=hook|!рендер=render rendering|!селектор=selector|
!эндпойнт=endpoint route|!бэкенд=backend server|!фронтенд=frontend|!запушить=push|!стянуть=pull fetch|!закоммит=commit|
выровн=align center alignment|центр=center centered|блок=block div|медиа=media|форм=form|перезагруз=reload refresh|страниц=page|
хранилищ=storage localStorage store|сохран=save store persist|данны=data|собра=build|собер=build|образ=image|сложност=complexity|
быстр=quick fast quicksort|ширин=breadth width bfs|глубин=depth dfs|обход=traversal traverse|разрешени=permission permissions|
истори=history log|посмотр=show view log|спрят=stash hide|временн=temporary temp stash|права=permission chmod|принцип=principle principles|
отступ=indent indentation padding margin|шрифт=font|анимац=animation transition|прокрут=scroll|всплыва=popup modal tooltip|
уведомлен=notification notify|сборк=build bundle|развернуть=deploy unwrap|обнов=update upgrade refresh|верси=version|!скриншот=screenshot|!клавиш=key keystroke keyboard|!рендер=render rendering|!транскриб=transcribe transcription|
!обрезк=trim crop cut|!кодек=codec|!битрейт=bitrate|!субтитр=subtitle subtitles srt|!таймлайн=timeline|!шейдер=shader|
диалог=dialog|значок=icon status|иконк=icon|меню=menu|дожда=wait|дожид=wait|срок=expire ttl expiration|языков=language|
распозна=transcribe recognize recognition|реч=speech|бот=bot|актер=actor|сцен=scene level|куб=cube|материал=material|
склеи=concat concatenate merge|обрез=trim cut crop|извлеч=extract|подпис=signature sign verify|проект=project|видео=video|
аудио=audio|кадр=frame|разрешен=resolution permission|дорожк=track stream|монтаж=edit editing timeline|нажа=press click keystroke|
приложени=application app|локально=local locally|модел=model|
"""
GLOSS: list[tuple[str, tuple[str, ...], bool]] = []
for _item in _RAW.replace("\n", "").split("|"):
    if "=" in _item:
        _k, _v = _item.split("=", 1)
        GLOSS.append((_k.lstrip("!").strip(), tuple(_v.split()), _k.strip().startswith("!")))
GLOSS.sort(key=lambda g: -len(g[0]))
PREFIXES = ("пере", "рас", "раз", "про", "от", "по", "за", "вы", "на", "до", "с", "у")


def _lookup(w: str):
    """Запись словаря для слова (с учётом приставки) или None."""
    for cand in [w] + [w[len(p):] for p in PREFIXES if w.startswith(p) and len(w) - len(p) >= 5]:
        for g in GLOSS:
            if cand.startswith(g[0]):
                return g
    return None

TECH = set("""python py javascript js typescript ts swift bash zsh shell sh git github node npm pip uv json yaml xml html css sql sqlite api
http https url regex re numpy pandas torch ffmpeg docker linux macos unix cli find grep sed awk tar zip curl ssh cron make xcode swiftui
fastapi django flask react async await def class import lambda dict list tuple str int float bool none null true false for while if
else try except return yield print open read write file path os sys subprocess asyncio threading pytest unittest pathlib datetime
let var const function struct enum interface type undefined promise callback closure generic optional nil self this static
void char string array map set tuple queue stack heap thread mutex cache token jwt cors csrf xss sql orm rest graphql grpc
solid dry kiss mvc mvvm crud localstorage sessionstorage fetch ajax dom json xml yaml regex quicksort mergesort bfs dfs
applescript osascript jxa playwright selenium redis nginx jwt ollama mlx aiogram ffmpeg ffprobe bpy websockets whisper
c cpp rust go java kotlin malloc printf stdin stdout stderr utf unicode ascii tcp udp dns websocket oauth""".split())


def expand(q: str, limit: int = 12) -> list[str]:
    """Английские слова для поиска. Пусто, если вопрос не про код."""
    low = (q or "").lower().replace("ё", "е")
    if not re.search(r"[а-я]", low):
        return []
    words = re.findall(r"[а-яa-z][а-яa-z\-]+", low)
    tech = any(w in TECH for w in words if re.fullmatch(r"[a-z\-]+", w))
    out: list[str] = []
    strong = False
    for w in words:
        if not re.search(r"[а-я]", w):
            continue
        g = _lookup(w)
        if g:
            strong = strong or g[2]
            out += [t for t in g[1] if t not in out]
    if not out or not (strong or tech):
        return []
    return out[:limit]


def is_code(q: str) -> bool:
    """Вопрос про код? (тогда в поиске участвует документация kind="code")."""
    low = (q or "").lower()
    if not re.search(r"[а-яё]", low):
        return True                      # запрос латиницей: json.dumps, git rebase…
    if any(w in TECH for w in re.findall(r"[a-z][a-z\-]+", low)):
        return True
    if _phrases(low.replace("ё", "е")):
        return True
    return bool(expand(q)) or bool(re.search(r"программир|\bкод\w*|алгоритм|баг\b|скрипт|функци|терминал|техническ\w+ долг|рефакторинг|хран\w+ парол|парол\w+ пользовател|хеш\w* парол|уязвимост|инъекци|микросервис|паттерн|telegram\w* бот|бот\w* .{0,30}telegram|телеграм\w* бот|youtube (data )?api|апи ютуб|(blender|unreal|davinci|resolve)\w* .{0,40}(скрипт|python|api|питон)|(скрипт|python|api|питон)\w* .{0,40}(blender|unreal|davinci|resolve)|баз\w+ данн|обход\w* (граф|дерев)|сложност\w+ алгоритм|структур\w+ данн|веб-?сервер|браузер\w* (хранилищ|кеш|кэш)|хранилищ\w+ браузер", low))


# 21.12: устойчивые словосочетания → точный английский термин (одним словом их не перевести)
PHRASES = [
    (r"быстр\w+ сортировк", ("quicksort", "quick sort")), (r"сортировк\w+ слияни", ("mergesort", "merge sort")),
    (r"пузырьков\w+ сортировк", ("bubble sort",)), (r"двоичн\w+ поиск|бинарн\w+ поиск", ("binary search",)),
    (r"локальн\w+ хранилищ", ("localStorage", "local storage")), (r"без перезагрузк", ("preventDefault", "ajax", "without reloading")),
    (r"обход\w* (граф\w*|дерев\w*) в ширин|поиск\w* в ширин", ("bfs", "breadth first")), (r"обход\\w* (граф\\w*|дерев\\w*) в глубин", ("dfs", "depth first")),
    (r"связн\w+ спис", ("linked list",)), (r"хеш-?таблиц|хэш-?таблиц", ("hash table", "hashmap")),
    (r"сборк\w+ мусор", ("garbage collection", "garbage collector")), (r"утечк\w+ памят", ("memory leak",)),
    (r"состояни\w+ гонк|гонк\w+ данн", ("race condition", "data race")), (r"взаимн\w+ блокировк", ("deadlock",)),
    (r"переменн\w+ окружени", ("environment variable", "environ")), (r"командн\w+ строк", ("command line", "argv")),
    (r"внедрени\w+ зависимост", ("dependency injection",)), (r"единичн\w+ тест|модульн\w+ тест", ("unit test", "unittest")),
    (r"технич\w+ долг", ("technical debt",)), (r"код\w* ревью|ревью код", ("code review",)),
]


# словосочетания, которые уточняют запрос, но сами по себе не делают вопрос «про код» («срок жизни батареи»)
SOFT_PHRASES = [
    (r"срок\w* жизни|врем\w+ жизни", ("ttl", "expire", "expiration")),
    (r"строк\w+ меню", ("menu bar", "NSStatusItem", "MenuBarExtra")),
]


def _phrases(low: str) -> list[tuple[int, str]]:
    out = []
    for rx, terms in PHRASES:
        if re.search(rx, low):
            out.append((2, "(" + " OR ".join('"' + t + '"' for t in terms) + ")"))
    return out


def groups(q: str, stem=None) -> list[tuple[int, str]]:
    """Понятия вопроса про код: (вес, выражение FTS5 «русская основа ИЛИ английские термины»). Вес 2 — слово латиницей,
    1 — однозначный термин, 0 — общее слово. Пусто, если вопрос не про код."""
    if not is_code(q):
        return []
    low = (q or "").lower().replace("ё", "е")
    out: list[tuple[int, str]] = []
    seen = set()
    for w in re.findall(r"[а-яa-z][а-яa-z0-9_\-]+", low):
        if re.fullmatch(r"[a-z0-9_\-]+", w):
            if w not in seen and w not in ("the", "and", "how", "to", "in", "of", "is", "for", "with"):
                seen.add(w)
                out.append((2, f'"{w}"'))
            continue
        g = _lookup(w)
        if g and g[0] not in seen:
            seen.add(g[0])
            st = (stem(w) if stem else w)[:20]
            out.append((1 if g[2] else 0, "(" + " OR ".join([f'"{st}"*'] + [f'"{t}"' for t in g[1][:4]]) + ")"))
    soft = [(2, "(" + " OR ".join('"' + t + '"' for t in terms) + ")") for rx, terms in SOFT_PHRASES if re.search(rx, low)]
    out = _phrases(low) + soft + out
    if not out or (len(out) == 1 and out[0][0] == 0):
        return []
    return out[:6]


def queries(q: str, stem=None) -> list[str]:
    """Запросы от строгого к мягкому: все понятия через AND, затем без самого слабого понятия, и так до двух."""
    gs = groups(q, stem)
    out = []
    while gs:
        out.append(" AND ".join(g for _, g in gs))
        if len(gs) <= 2:
            break
        weakest = min(range(len(gs)), key=lambda i: (gs[i][0], -i))   # при равном весе убираем последнее
        gs = gs[:weakest] + gs[weakest + 1:]
    return out


def strict(q: str, stem=None) -> str:
    qs = queries(q, stem)
    return qs[0] if qs else ""
