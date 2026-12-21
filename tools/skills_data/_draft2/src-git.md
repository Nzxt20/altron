# область: конспект Pro Git (CC BY-NC-SA 3.0)

### ветка-и-слияние-git
name: Ветка, hotfix и слияние
keys: создать ветку, git checkout -b, git merge, fast-forward, merge commit, удалить ветку, hotfix
desc: Базовый цикл ветки: создать, закоммитить, влить, удалить.
when: Начинаешь задачу или чинишь срочный баг.
steps:
1. git checkout -b iss53 создаёт ветку и переключает на неё (= git branch + git checkout).
2. Hotfix: git checkout master, git checkout -b hotfix, правка, коммит.
3. git checkout master и git merge hotfix: Fast-forward: указатель двигается без нового коммита.
4. git branch -d hotfix. Вливание разошедшейся ветки (git merge iss53) делает merge-коммит с двумя родителями.
errors:
- Переключаться с несохранёнными правками, что конфликтуют: сделай коммит или stash.
- Работать прямо в master.
check:
- git log показывает коммиты на ветке.
- git branch -d не ругается: ветка влита.
src: https://git-scm.com/book/en/v2/Git-Branching-Basic-Branching-and-Merging (CC BY-NC-SA 3.0)

### rebase-перенос-коммитов-git
name: git rebase и золотое правило
keys: rebase, git rebase, линейная история, rebase --onto, pull --rebase, перебазировать ветку
desc: Переиграть коммиты ветки поверх другой, история получается линейной.
when: Хочешь аккуратную историю перед пушем.
steps:
1. git checkout experiment, затем git rebase master: Git применяет твои коммиты заново поверх master.
2. Закончи: git checkout master, git merge experiment (fast-forward).
3. Часть ветки: git rebase --onto master server client берёт коммиты client, которых нет в server, и кладёт на master.
4. Золотое правило: не делай rebase коммитов, которые уже в общем доступе. У них меняются SHA-1.
errors:
- Rebase опубликованных коммитов: у коллег дубли.
- Rebase чужой ветки.
check:
- git log показывает коммиты в линию.
- Тесты проходят на каждом коммите.
src: https://git-scm.com/book/en/v2/Git-Branching-Rebasing (CC BY-NC-SA 3.0)

### удалённые-ветки-git
name: Удалённые ветки и upstream
keys: git fetch, git push origin, upstream, tracking branch, удалить удалённую ветку, git pull
desc: Как работают origin/*, отслеживаемые ветки и пуш.
when: Работаешь с удалённым репозиторием.
steps:
1. git fetch origin обновляет origin/* и не трогает рабочие файлы. 
2. Отправить: git push origin serverfix (сама ветка не уходит).
3. Локальная ветка из удалённой: git checkout --track origin/serverfix (или git checkout serverfix).
4. Сменить upstream: git branch -u origin/serverfix. Статус: git branch -vv (ahead/behind по последнему fetch).
5. git pull = fetch плюс merge upstream. Удалить: git push origin --delete serverfix.
errors:
- Верить branch -vv без fetch.
- push без fetch.
check:
- git branch -vv: [origin/serverfix] без ahead и behind.
- git ls-remote нет удалённой ветки.
src: https://git-scm.com/book/en/v2/Git-Branching-Remote-Branches (CC BY-NC-SA 3.0)

### stash-отложить-правки-git
name: git stash
keys: git stash, отложить изменения, stash pop, stash apply, stash -u, спрятать правки, переключить ветку без коммита
desc: Убрать незаконченные правки, чтобы переключиться, и вернуть потом.
when: Нужно срочно сменить ветку, а коммитить рано.
steps:
1. git stash (или git stash push): прячет изменённые и добавленные в индекс файлы.
2. git stash -u берёт и неотслеживаемые, -a ещё и игнорируемые; --keep-index оставляет индекс.
3. git stash list; вернуть: git stash apply (остаётся в списке) или git stash pop (apply и drop).
4. git stash --patch выбирает куски. git stash branch <имя> делает ветку и применяет туда stash.
errors:
- Забыть -u: новые файлы остаются.
- Забыть про stash.
check:
- git status чист после stash.
- git stash list показывает запись.
src: https://git-scm.com/book/en/v2/Git-Tools-Stashing-and-Cleaning (CC BY-NC-SA 3.0)

### git-clean-удалить-лишние-файлы
name: git clean
keys: git clean, удалить неотслеживаемые файлы, очистить рабочую папку, clean -fd, -n dry run, build мусор
desc: Удаляет неотслеживаемые файлы; отменить нельзя.
when: В папке мусор от сборки или тестов.
steps:
1. Сначала смотри: git clean -d -n (dry run).
2. Удалить файлы и пустые папки: git clean -f -d (-f обязателен, если clean.requireForce не false).
3. Игнорируемые тоже (.o и т.п.): git clean -n -d -x, потом без -n.
4. По выбору: git clean -x -i.
5. Безопаснее: git stash --all, потом чистить. Вложенные репозитории только с двойным -f.
errors:
- Запускать без -n.
- Забыть, что .gitignore по умолчанию не трогается, а с -x трогается.
check:
- git status чистый.
- git clean -n -d ничего не показывает.
src: https://git-scm.com/book/en/v2/Git-Tools-Stashing-and-Cleaning (CC BY-NC-SA 3.0)

### reset-soft-mixed-hard-git
name: git reset: soft, mixed, hard
keys: git reset, reset --hard, reset --soft, отменить коммит, unstage, склеить коммиты, откатить
desc: Три дерева (HEAD, индекс, рабочая папка) и как reset двигает их.
when: Нужно отменить коммит или убрать файл из индекса.
steps:
1. --soft HEAD~ двигает только ветку: коммит отменён, правки в индексе.
2. По умолчанию (--mixed) HEAD~ ещё сбрасывает индекс: правки остаются в файлах.
3. --hard HEAD~ меняет и рабочую папку: несохранённое теряется.
4. С путём: git reset file.txt убирает файл из индекса (обратное git add); git reset -p по кускам.
errors:
- --hard с несохранёнными правками: не вернуть.
- Путать с checkout: checkout <commit> <file> перезаписывает файл, reset только индекс.
check:
- git status показывает ожидаемое.
- Потеряв коммит: git reflog.
src: https://git-scm.com/book/en/v2/Git-Tools-Reset-Demystified (CC BY-NC-SA 3.0)

### переписать-историю-git
name: Переписать историю: amend и rebase -i
keys: git commit --amend, rebase -i, squash, fixup, reword, drop, склеить коммиты, исправить последний коммит
desc: Править, склеивать и переставлять свои коммиты.
when: Перед пушем наводишь порядок в коммитах.
steps:
1. Последний коммит: git commit --amend (--no-edit оставит текст).
2. git rebase -i HEAD~3: старый сверху. Команды: pick, reword, edit, squash, fixup, drop, exec.
3. Склеить: оставь pick у первого, поставь squash у остальных; fixup выбрасывает сообщение.
4. Отмена: git rebase --abort; потерянное найдёт git reflog. Убрать файл из всех коммитов лучше git-filter-repo, не filter-branch.
errors:
- Править уже опубликованные коммиты.
- amend после push.
check:
- git log --oneline показывает нужный порядок.
- git log показывает новую историю; старая в git reflog.
src: https://git-scm.com/book/en/v2/Git-Tools-Rewriting-History (CC BY-NC-SA 3.0)

### выбор-ревизий-и-диапазонов-git
name: Выбор ревизий: ~, ^, .., ...
keys: HEAD~2, HEAD^, git log a..b, три точки, reflog @{n}, git rev-parse, что попадёт в пуш
desc: Как записать коммит или диапазон коммитов.
when: Нужно сослаться на коммиты в log, diff, reset.
steps:
1. SHA-1 можно укоротить (от 4 символов): git show 1c002d. git rev-parse topic1 даёт SHA ветки.
2. HEAD^ или HEAD~ родитель; HEAD~3 три шага назад; d921970^2 второй родитель merge-коммита.
3. git log master..experiment: есть в experiment, нет в master. Что уйдёт в пуш: git log origin/master..HEAD.
4. master...experiment: в одной из веток, но не в обеих; --left-right показывает стороны. Исключить: ^refA или --not.
errors:
- Ждать, что reflog общий: он локальный и протухает.
- Путать ^ и ~.
check:
- git log a..b даёт ожидаемый список.
- git rev-parse HEAD~2 совпадает с git log.
src: https://git-scm.com/book/en/v2/Git-Tools-Revision-Selection (CC BY-NC-SA 3.0)

### bisect-и-blame-git
name: git bisect и blame
keys: git bisect, найти коммит с багом, git blame, бинарный поиск бага, bisect run, кто сломал
desc: Двоичным поиском найти коммит, где появился баг, и увидеть автора строк.
when: Баг был в старой версии и непонятно, когда сломалось.
steps:
1. git bisect start, git bisect bad (текущий сломан), git bisect good v1.0.
2. Проверяй каждый предложенный коммит: git bisect good или git bisect bad.
3. Автоматом: git bisect start HEAD v1.0, git bisect run test-error.sh (0 хороший, не ноль плохой).
4. В конце git bisect reset возвращает HEAD.
5. Автор строк: git blame -L 69,82 Makefile; -C находит код, перенесённый из другого файла.
errors:
- Не вернуть HEAD через reset.
- Тест нестабилен: bisect уйдёт не туда.
check:
- Результат: первый плохой коммит.
- Скрипт отдаёт 0 на хорошем коммите.
src: https://git-scm.com/book/en/v2/Git-Tools-Debugging-with-Git (CC BY-NC-SA 3.0)

### восстановить-потерянный-коммит-git
name: Восстановить потерянные коммиты
keys: git reflog, потерял коммит, восстановить ветку, git fsck, dangling commit, git gc, после reset --hard
desc: Коммиты не пропадают сразу: их находят через reflog и fsck.
when: После reset --hard, неудачного rebase или удалённой ветки.
steps:
1. git reflog (или git log -g) показывает прошлые положения HEAD с SHA-1.
2. Вернуть: git branch recover-branch ab1afef.
3. Если reflog пропал: git fsck --full, найди строки dangling commit <sha>, затем git branch recover-branch <sha>.
4. git gc --auto сам запускает чистку при примерно 7000 loose-объектов или более 50 packfile.
errors:
- Ждать после gc: недостижимые объекты удаляются.
- Ждать после gc.
check:
- git log recover-branch показывает пропавший коммит.
- git count-objects -v показывает размер.
src: https://git-scm.com/book/en/v2/Git-Internals-Maintenance-and-Data-Recovery (CC BY-NC-SA 3.0)

### хуки-git
name: Git hooks
keys: git hooks, pre-commit, commit-msg, pre-push, post-receive, хук коммита, no-verify
desc: Скрипты, которые Git запускает до и после действий.
when: Хочешь проверять код перед коммитом или пушем.
steps:
1. Папка .git/hooks, примеры *.sample. Включить: убери .sample и chmod +x.
2. Клиентские: pre-commit, prepare-commit-msg, commit-msg, post-commit, pre-rebase, post-checkout, post-merge, pre-push.
3. Ненулевой выход pre-хука отменяет действие; post-хуки остановить не могут.
4. Обойти pre-commit и commit-msg: git commit --no-verify.
5. На сервере: pre-receive (отклоняет весь пуш), update (по ветке), post-receive (уведомления, CI).
errors:
- Хук без прав на выполнение: молча не работает.
- Хук без chmod +x.
check:
- Плохой коммит отклоняется.
- Файл без расширения, исполняемый.
src: https://git-scm.com/book/en/v2/Customizing-Git-Git-Hooks (CC BY-NC-SA 3.0)

### подмодули-git
name: Подмодули (submodules)
keys: git submodule, подмодуль, clone --recurse-submodules, .gitmodules, submodule update --remote, detached head
desc: Репозиторий внутри репозитория с привязкой к коммиту.
when: Подключаешь библиотеку из другого репозитория.
steps:
1. git submodule add https://github.com/chaconinc/DbConnector, затем commit; появится .gitmodules.
2. Клон сразу: git clone --recurse-submodules URL; после обычного: git submodule update --init --recursive.
3. Работа внутри: сначала git checkout stable (иначе detached HEAD).
4. Пушь подмодуль раньше: git push --recurse-submodules=on-demand (или check).
errors:
- Не запушить подмодуль: коллеги не получат коммит.
- detached HEAD.
check:
- git diff --submodule показывает список коммитов.
- git status не показывает подмодуль изменённым.
src: https://git-scm.com/book/en/v2/Git-Tools-Submodules (CC BY-NC-SA 3.0)

### gitignore-что-не-коммитить-git
name: .gitignore
keys: gitignore, игнорировать файлы, git rm --cached, паттерны, не коммитить, node_modules в gitignore
desc: Список шаблонов файлов, которые Git не отслеживает.
when: Мусор от сборки, логи, секреты.
steps:
1. Строки: *.[oa] и *~; # комментарий; ! отменяет правило.
2. /TODO только в корне; build/ папка в любом месте; doc/*.txt без вложенных; doc/**/*.pdf любая глубина.
3. Пример исключения: *.a и !lib.a.
4. Уже отслеживаемый файл: git rm --cached README (файл остаётся на диске), потом коммит.
5. Правило не работает на файлах, которые Git уже ведёт.
errors:
- Добавить в .gitignore файл, уже попавший в коммит: он останется.
- Положить секреты в игнор после коммита: они в истории.
check:
- git status больше не показывает файл.
- git ls-files не содержит его.
src: https://git-scm.com/book/en/v2/Git-Basics-Recording-Changes-to-the-Repository (CC BY-NC-SA 3.0)

### теги-релизов-git
name: Теги версий
keys: git tag, аннотированный тег, push tags, удалить тег, релиз v1.0, lightweight tag, checkout тега
desc: Метки на коммитах для релизов.
when: Выпускаешь версию.
steps:
1. git tag -a v1.4 -m "my version 1.4" (аннотированный: автор, дата, сообщение); git tag v1.4-lw лёгкий.
2. Список: git tag, git tag -l "v1.8.5*"; просмотр: git show v1.4.
3. Позже: git tag -a v1.2 9fceb02.
4. git push не шлёт теги: git push origin v1.5, git push origin --tags, --follow-tags только аннотированные.
5. Удалить: git tag -d v1.4-lw и git push origin --delete v1.4-lw.
6. git checkout v2.0.0 даёт detached HEAD; правки: git checkout -b version2 v2.0.0.
errors:
- Ждать тег на сервере без push.
- Коммитить в detached HEAD.
check:
- git show v1.4 показывает тег и коммит.
- Тег виден на сервере после push.
src: https://git-scm.com/book/en/v2/Git-Basics-Tagging (CC BY-NC-SA 3.0)

### cherry-pick-и-patch-git
name: cherry-pick, format-patch, am
keys: git cherry-pick, перенести один коммит, git format-patch, git am, git apply, git describe
desc: Взять один коммит в другую ветку или передать патчем.
when: Нужен только один коммит из ветки.
steps:
1. git cherry-pick e43a6 применяет изменение коммита к текущей ветке; у копии новый SHA-1.
2. Патч с автором и сообщением: git format-patch; принять: git am 0001-limit-log-function.patch (git am -3 для трёхстороннего слияния).
3. git apply проверяет простой diff (git apply --check), но коммит не создаёт.
4. git describe master даёт v1.6.2-rc1-20-g8c5b85c (тег, число коммитов, SHA).
errors:
- Cherry-pick одного коммита, зависящего от соседних.
- Ждать тот же SHA: он меняется.
check:
- git log показывает копию в целевой ветке.
- git apply --check молчит.
src: https://git-scm.com/book/en/v2/Distributed-Git-Maintaining-a-Project (CC BY-NC-SA 3.0)

### rerere-запомнить-разрешение-конфликтов-git
name: git rerere
keys: rerere, повторяющиеся конфликты, запомнить разрешение, reuse recorded resolution, длинная ветка
desc: Git запоминает, как ты решил конфликт, и повторяет это сам.
when: Один и тот же конфликт приходит снова при rebase или повторном слиянии.
steps:
1. git config --global rerere.enabled true.
2. Решай конфликт как обычно и коммить: появится Recorded resolution for 'hello.rb'.
3. Посмотреть: git rerere status, git rerere diff.
4. При повторе будет Resolved 'hello.rb' using previous resolution: файл уже без маркеров; git add, git rebase --continue.
5. Переделать вручную: git checkout --conflict=merge hello.rb, затем git rerere.
errors:
- Не проверить, что применилось верно.
- Не проверить результат.
check:
- В выводе merge строка Resolved ... using previous resolution.
- В файле нет <<<<<<<.
src: https://git-scm.com/book/en/v2/Git-Tools-Rerere (CC BY-NC-SA 3.0)

### алиасы-git
name: Алиасы Git
keys: git alias, git config alias, короткие команды, git co, git st, unstage alias
desc: Короткие имена для частых команд.
when: Надоело набирать длинное.
steps:
1. git config --global alias.co checkout; так же br, ci для commit, st для status.
2. Своя команда: git config --global alias.unstage 'reset HEAD --'; git unstage fileA.
3. git config --global alias.last 'log -1 HEAD'; git last.
4. Внешняя команда начинается с !: git config --global alias.visual '!gitk'.
errors:
- Алиас с тем же именем, что у команды: путаница.
- Забыть кавычки у значения с пробелами.
check:
- git co работает как git checkout.
- git unstage fileA работает как reset HEAD -- fileA.
src: https://git-scm.com/book/en/v2/Git-Basics-Git-Aliases (CC BY-NC-SA 3.0)

### поиск-по-коду-и-истории-git
name: Поиск: git grep и log -S
keys: git grep, git log -S, найти где изменили строку, история функции, log -L, pickaxe
desc: Поиск по коду и по истории изменений.
when: Нужно найти строку или понять, когда её добавили.
steps:
1. git grep -n gmtime_r (номера строк), --count (счёт по файлам), -p *.c (показать функцию).
2. Несколько шаблонов: git grep -n -e '#define' --and \( -e LINK -e BUF_MAX \) v1.8.0 (в теге).
3. Когда изменилось число вхождений: git log -S ZLIB_BUF_MAX --oneline; по регулярке: git log -G 'ZLIB_[A-Z]+'.
4. История функции: git log -L :git_deflate_bound:zlib.c; диапазон: git log -L 10,20:zlib.c.
errors:
- Искать в рабочей папке, а нужна старая версия: укажи тег.
- Путать -S (число вхождений) и -G (регулярка по diff).
check:
- Найден коммит, где строка появилась.
- log -L показывает патчи.
src: https://git-scm.com/book/en/v2/Git-Tools-Searching (CC BY-NC-SA 3.0)

### подпись-коммитов-git
name: Подпись коммитов и тегов GPG
keys: gpg подпись, git commit -S, signed tag, verify signatures, signingkey, commit.gpgsign
desc: Подтвердить авторство коммитов и тегов ключом GPG.
when: Нужно доказать авторство или проверять чужие коммиты.
steps:
1. gpg --list-keys находит ID; git config --global user.signingkey 0A46826A.
2. Тег: git tag -s v1.5 -m 'my signed 1.5 tag'; проверить: git tag -v v1.4.2.1.
3. Коммит: git commit -a -S -m 'Signed commit'. Всегда: git config --local commit.gpgsign true.
4. Смотреть: git log --show-signature -1; git log --pretty="format:%h %G? %s".
5. git merge --verify-signatures signed-branch отклонит неподписанное.
errors:
- Нет публичного ключа автора в связке: проверка не пройдёт.
- Нет ключа у проверяющего.
check:
- %G? показывает G у подписанных.
- git tag -v выводит Good signature.
src: https://git-scm.com/book/en/v2/Git-Tools-Signing-Your-Work (CC BY-NC-SA 3.0)

### форк-и-pull-request-github
name: Форк и pull request
keys: fork, pull request, форк github, git remote add upstream, синхронизировать форк, pr, отправить правки в чужой проект
desc: Как внести правку в чужой проект через форк.
when: Хочешь предложить изменение в чужой репозиторий.
steps:
1. Нажми Fork, затем git clone своего форка и git checkout -b slow-blink.
2. Коммит и git push origin slow-blink; GitHub покажет кнопку создания Pull Request.
3. Не делай rebase и force push в ветку открытого PR.
4. Конфликт с оригиналом: git remote add upstream URL, git fetch upstream, git merge upstream/master, push.
errors:
- Коммитить прямо в master форка.
- Ставить rebase поверх открытого PR.
check:
- PR показывает только твои коммиты.
- Нет конфликтов с основной веткой.
src: https://git-scm.com/book/en/v2/GitHub-Contributing-to-a-Project (CC BY-NC-SA 3.0)

### gitattributes-настройка-файлов-git
name: .gitattributes
keys: gitattributes, binary, diff бинарных файлов, export-ignore, merge=ours, textconv, git archive
desc: Правила Git для отдельных путей: бинарные файлы, фильтры, архив.
when: Нужно особое поведение diff, слияния или git archive.
steps:
1. Файл .gitattributes в проекте (в коммите) или .git/info/attributes (локально).
2. Бинарный: *.pbxproj binary.
3. Читаемый diff: *.docx diff=word и git config diff.word.textconv docx2txt.
4. Не класть в архив: test/ export-ignore. Подстановка: LAST_COMMIT export-subst.
5. Всегда своё при слиянии: database.xml merge=ours и git config --global merge.ours.driver true.
errors:
- Драйвер diff или merge не настроен у коллеги: он в .git/config.
- Драйвер только в .git/config.
check:
- git diff показывает текст.
- git archive HEAD не содержит test/.
src: https://git-scm.com/book/en/v2/Customizing-Git-Git-Attributes (CC BY-NC-SA 3.0)

### сложные-слияния-отмена-merge-git
name: Сложное слияние и отмена merge
keys: git merge --abort, отменить слияние, git revert -m 1, merge -Xours, conflict diff3, git log --merge
desc: Разбор конфликтов и откат слияния.
when: Слияние пошло не так.
steps:
1. Прервать: git merge --abort. Игнор пробелов: git merge -Xignore-all-space.
2. Контекст конфликта: git checkout --conflict=diff3 hello.rb (или merge.conflictstyle diff3).
3. Чьё что: git diff --ours, --theirs, --base; git log --oneline --left-right --merge.
4. Выбрать сторону: git checkout --ours файл. Автоматом: git merge -Xours topic.
5. Отмена: локально git reset --hard HEAD~; общая ветка: git revert -m 1 HEAD.
errors:
- reset --hard на общей ветке.
- reset --hard на общей ветке.
check:
- git status без unmerged paths.
- git log --left-right --merge показывает нужные коммиты.
src: https://git-scm.com/book/en/v2/Git-Tools-Advanced-Merging (CC BY-NC-SA 3.0)
