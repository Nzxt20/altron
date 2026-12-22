# Changelog

## 3.1.4 — 2026-12-23

**Security update.**

- Security: agent commands are now checked against an allow‑list instead of a deny‑list. Without asking, agents may only run known safe commands without risky flags: reading (`ls`, `cat`, `head`, `grep`, `find` without `-exec`/`-delete`…), `mkdir -p`, `touch`, `cp`/`mv`/`sed -i`/writes inside the task folder, safe `open`, `git status/diff/log/add/commit`, Python/Node scripts and tests from the task folder, the narrow `cat > file <<'EOF'` pattern, and package installs by plain name only when no outside text was read. Everything else asks “yes”; deletion still needs Touch ID; forbidden stays forbidden. Commands the owner types in their own terminal are unchanged. Checked by 18k+ new generated variants.
- Security (review of 3.1.3): an unusual here‑document (`<<`) no longer skips the strict checks — deletion still needs Touch ID, forbidden commands stay forbidden, secrets and autostart are still checked; it only loses the quick in‑folder pass and asks “yes”.
- Security (review of 3.1.3, round 2): control characters and `$'…'` / `$"…"` quoting always ask at least “yes”; `~` is accepted only as `~/` (also for `cd`) — `~-`, `~+`, `~user` count as outside the folder; the quick in‑folder pass refuses `$ \ { } * ? [` and checks real paths, so secrets cannot be reached by encoding; a deletion inside a longer command shows the whole command with Touch ID and still applies the other rules; Enter skips “yes” only while Spotlight is really in front.

## 3.1.3 — 2026-12-22

**Security update.**

- Security (review of 3.1.2): a here‑document body that is not skipped is copied as is (its lines are never read as new here‑documents); two `<<` on one line or a missing delimiter hide nothing; a body is skipped only when everything before `<<` is plain (no `$`, backticks, quotes, `( { | < \`).
- Security (review of 3.1.2, round 2): here‑documents are skipped only for a narrow known‑safe pattern — anything else with `<<` (comments, quotes, line continuations) asks “yes” / Touch ID; a glued input redirection (`<file`) is checked like any path, and secret files are refused before any shortcut; the Spotlight exception is dropped as soon as Spotlight is not in front.

## 3.1.2 — 2026-12-22

- Own brain: Altron's local brain is published — [huggingface.co/nzxt20/altron-14b](https://huggingface.co/nzxt20/altron-14b) (14.77 B parameters, Q4_K_M ≈11.6 GB for Macs with 16 GB+; Q8 coming soon).
- Install with ChatGPT / Claude / Codex: [AGENTS.md](AGENTS.md) guides any AI assistant through the install and always asks before downloading the local brain.
- Music: YouTube fallback plays without a browser profile picker and without asking “yes”.
- Fix: commands starting with “постав…” (“put on …”) are understood correctly.
- Security (review of 3.1.1): here‑documents are parsed line by line like bash (an empty body no longer hides the next commands); here‑strings `<<<` are not taken for here‑documents; a redirection glued to a here‑document marker is checked; the Spotlight exception holds only while Spotlight is really in front and only for one final line break; control‑mode keys and typing act only on the window named in the question; a bare site name (“youtube”) opens without asking only for its known exact address.
- “Yes” counts only where the question was asked (chat window or voice).

## 3.1.1 — 2026-12-22

**Security update. Note: answer “yes” where the question was asked — a spoken “yes” does not confirm a question shown in the chat window, and the other way round.**

- Security: a “yes” counts only where the question was asked — a spoken “yes” no longer confirms a question shown in the chat window, and the other way round; password fields refuse any typed key except Tab and Escape; network output stays marked as untrusted on every confirmation path.
- Security (review of 3.1.0): shell commands with hidden substitutions in here‑documents are checked; control mode refuses if the button, window or field changed while you were answering “yes”, and a line break always needs its own “yes”; the pilot journal and lesson commands stay private in group chats.
- Security: a site opens without asking only if its address exactly matches the one you named (no look‑alike domains, no logins in the address).

## 3.1.0 — 2026-12-22

- Music: if the Music app does not start playing, Altron plays it on YouTube instead.
- “Quieter by thirty percent” now lowers by 30, not 10; app switching checks the window is really in front.
- No corner chat at all while Altron Mini holds the notch: the old top‑left pill no longer flashes on start or expands.
- Edge glow runs as one process (a lock), so the screen border no longer doubles.
- Settings: a “Learn from my requests” toggle.
- First run: the pill starts folded into the notch, so a clean install never shows the old corner chat.
- Public build: Altron Mini.app gets a plain ad‑hoc signature (no identifier‑only signing rule).
- Updater: one Altron Mini.app rebuild path (no duplicate build).
- Learns on every request, locally: accepted answers of its own brain and your corrections go to a private lesson journal (`memory/learn/`); cloud brains leave only a route mark. Night LoRA training switches in only if the score does not drop. Voice: “stop learning from my requests”, “forget the last lesson”.
- Updater hardening (independent review): a refused update never touches your edits; restart without a shell; one installer at a time across processes; no writing through links; a cancelled “install?” question stays cancelled; full rollback of nested files and packages, with an honest message if rollback fails.
- Clean installs: missing packages for .docx/.pptx/.xlsx and the fast voice mode added to requirements; “move the last download” no longer errors when there is no Downloads folder; the installer stops with a clear error if core packages fail and says “installed with warnings” for optional parts; Mini build fails loudly instead of reporting success, and works in folders with any characters.
- Security (review of 3.0.5): control mode runs the hard no‑secrets checks before the “yes?” question and again right before typing; the question shows the whole text, a line break needs its own “yes”; pilot journal rows remember whether a task came from external text.

## 3.0.5 — 2026-12-22

**The notch pill now reaches GitHub installs.**

- **Altron Mini.app is built and started by the installer.** Before, installs from GitHub never got the notch app — only the old small chat in the top‑left corner. The installer now builds `~/Applications/Altron Mini.app` (needs Command Line Tools; if they are missing it says so: `xcode-select --install`, then run `./install.sh` again).
- **Updates keep it current.** After an update Altron rebuilds Altron Mini.app and restarts it. If you update from 3.0.4 or older, the new version builds the app on its first start.
- **Virtual notch on Macs without one** (Mac mini, iMac, external display): the same pill sits at the top centre of the menu bar.
- **The old corner chat hides** while Altron Mini shows the notch.
- **Fixed:** the app's bundle id in the public build (`app.altron.mini`), and Altron Mini now finds the Altron folder it was built from.
- **Security:** the pilot journal reaches the brain only as data, is scrubbed of secrets, private to you (0600) and never shown in group chats; in control mode every typed text or key of a task from external text needs your “yes”.

> On 3.0.4 or older? Update as usual (“Altron, update yourself”) or run `cd ~/Altron && git pull && ./install.sh`.

## 3.0.5 — по‑русски

- **Чёлка и пилюля теперь и у установивших с GitHub:** установщик собирает и запускает `~/Applications/Altron Mini.app` (нужны Command Line Tools; нет — подскажет `xcode-select --install`).
- **Обновление держит её свежей:** после обновления Альтрон пересобирает Altron Mini.app; при переходе со старой версии новая соберёт приложение при первом запуске.
- **Виртуальная чёлка на Маках без чёлки** (Mac mini, iMac, внешний монитор) — та же пилюля сверху по центру.
- **Старый угловой чат прячется**, когда чёлку показывает Altron Mini.
- **Исправлено:** идентификатор приложения в публичной сборке (`app.altron.mini`); Altron Mini находит папку Альтрона, из которой собран.
- **Безопасность:** журнал пилота идёт в мозг только как данные, без секретов, доступен только вам (0600) и не показывается в группах; в режиме управления каждый ввод по задаче из чужого текста ждёт вашего «да».

## 3.0.4 — 2026-12-22

Security fixes for the “take control” mode.

- **No stale “yes”.** Leaving control mode (“stop”, “let go”, 60 s of silence) cancels any open yes/no question, and while Altron waits for your yes/no in control mode, the answer goes to that question — not to a new task.
- **Control mode checks for external text.** A task in control mode goes through the same injection check as normal commands; text that looks like someone else's instruction is refused, and the “external text” mark again decides whether your “yes” is needed.

## 3.0.4 — по‑русски

- **Без старого «да»:** выход из режима управления («стоп», «отпусти», 60 с тишины) снимает открытый вопрос «да/нет»; пока пилот ждёт ответа, «да/нет» уходит этому вопросу, а не новой задаче.
- **Проверка чужого текста:** задача в режиме управления проходит ту же проверку, что обычные команды — похожее на чужую инструкцию не выполняется, метка «чужой текст» снова решает, нужно ли ваше «да».

## 3.0.3 — 2026-12-22

- **“Take control” mode, finished.** A glowing frame around the screen, “Controlling Mac” in the notch, the cursor glides
  to the centre, and for 30 s Altron takes the task without its name. “Stop” or “let go” hands control back.
- **Pilot journal.** Altron logs what it did with the mouse and keyboard over the last ~30 minutes (`cache/pilot_journal.jsonl`,
  stays on your Mac) and answers honestly “what did you just do?” instead of “I only talked”.
- **Update questions are stricter:** the “Install?” question lives for one reply, a “yes” is tied to the version offered,
  and another open yes/no question always gets the answer first.

## 3.0.3 — по‑русски

- **Режим «возьми управление» доделан:** рамка по краям экрана, в чёлке «Управляю Mac», курсор плавно в центр, 30 с слушает
  задачу без «Альтрон», «стоп» / «отпусти» — отпускает.
- **Журнал пилота:** Альтрон помнит, что делал мышью и клавиатурой за последние ~30 минут (`cache/pilot_journal.jsonl`, только
  на Маке), и честно отвечает на «что ты сейчас делал?».
- **Вопрос об обновлении строже:** «Установить?» живёт одну реплику, «да» привязано к предложенной версии, другой открытый
  вопрос «да/нет» получает ответ первым.

## 3.0.2 — 2026-12-22

- **Safer updates.** The updater installs exactly the approved release tag (checks its `VERSION`, refuses a foreign `origin`),
  ignores pre‑releases, and falls back to the public releases page when the GitHub API limit is hit.
  Update commands are accepted only from you, not from text Altron reads (mail, web pages, other programs).

## 3.0.2 — по‑русски

- **Безопаснее обновления:** ставится ровно одобренный релиз (проверка `VERSION` в теге, чужой `origin` — отказ), пререлизы
  не предлагаются, при лимите GitHub API — запасной путь через страницу релизов. Команду «обнови себя» Альтрон берёт только
  от вас, а не из прочитанного текста (почта, сайты, другие программы).

## 3.0.1 — 2026-12-22

- **Instant answers to simple phrases.** Short questions and commands get the answer right away — no “one moment, let me check” first.
- **Update notices.** From 3.0.1 Altron checks GitHub for a new release at start and every 12 hours: a macOS notification,
  a badge in the mini chat and one spoken question “Install?”. It installs only after your “yes” (voice or the badge),
  runs a self‑test and rolls back if anything fails. Only one anonymous request to the GitHub API — no data about you,
  no telemetry. Off switch: Settings → “Check for updates” (or `update_check: false` in `config/config.yaml`).
  Also by voice: “Altron, any updates?”, “Altron, update yourself”.
- **Control mode keeps listening.** After “take control” Altron waits for the task without its name (30 s per task),
  the cursor glides to the window it opened, and it lets go out loud after 60 s of silence or on “stop”.
- **Softer screen frame** while Altron is in control: a copper‑to‑violet glow instead of a red border.

> Already on 3.0.0? Update once by hand: `cd ~/Altron && git pull && ./install.sh` (installed without git: download the release archive and copy it over, keeping `config/` and `memory/`).
> From 3.0.1 on, Altron tells you about updates itself.

## 3.0.1 — по‑русски

- **Простые фразы — сразу ответ**, без «сейчас уточню» перед ним.
- **Уведомления об обновлениях:** при запуске и раз в 12 ч Альтрон смотрит релизы на GitHub — уведомление macOS, значок в мини‑чате
  и один раз голосом «Установить?». Ставит только после «да» (голосом или кнопкой), проверяет себя и откатывается при ошибке.
  Наружу — один анонимный запрос к GitHub, без данных о вас и без счётчиков. Выключить: Настройки → «Проверять обновления».
- **Режим управления слушает дальше:** после «бери управление» задачу можно говорить без «Альтрон» (30 с), курсор едет к окну,
  через 60 с тишины или по «стоп» Альтрон отпускает управление вслух.
- **Мягкая рамка** при управлении: медно‑фиолетовое свечение вместо красной полосы.

> Стоите на 3.0.0 — обновитесь один раз вручную: `cd ~/Altron && git pull && ./install.sh`. Дальше Альтрон сообщает сам.

## 3.0.0 — 2026-12-21

**Altron 3.0** — the biggest update so far. The interface is now called V3.

### Mac control
- Altron drives your Mac and **System Settings** by voice: wallpaper, theme, volume, apps and windows.
- Benchmark of 30 real tasks: **28/30 done (93%)**, average **~4 s** per task (was 22/30, 73%, 14.7 s).
- Voice **yes / no** confirmation: Altron asks before risky steps and waits for your answer.
- **Touch ID** for deletion: any delete needs your fingerprint; the Mac password is never accepted by voice.

### Interface V3
- **Notch pill** at the top of the screen (Dynamic Island style): listening, thinking, speaking, done.
- **Neuron** — a living network that grows with Altron's knowledge, now without lags.
- **Mini chat** from the menu‑bar icon: glass, voice button, one font, minimal.

### Brain and knowledge
- **4153 skills** — step‑by‑step cards for design, code, video, 3D, montage, YouTube, SEO, sound and more.
- **Stack Exchange search** for programming and Mac questions.
- Live **central bank exchange rate** (CBU) for currency questions.
- Version is now in one file, `VERSION`; ask “what's your version?” and Altron answers “Altron 3.0”.

---

## 3.0.0 — по‑русски

- **Управление Маком и Системными настройками голосом.** 30 настоящих задач: **28 из 30 (93%)**, в среднем **~4 с** (было 22/30, 73%, 14,7 с).
- **Подтверждение «да / нет» голосом** перед рискованными шагами.
- **Touch ID для удаления** — без отпечатка ничего не удаляется.
- **Интерфейс V3:** чёлка‑пилюля сверху, нейрон, мини‑чат из значка в строке меню.
- **4153 навыка**, поиск по **Stack Exchange**, **курс ЦБ**, **нейрон без лагов**.
- На «какая у тебя версия» Альтрон отвечает «Альтрон 3.0».

## 1.0.3 — 2026-12-05
- Faster voice understanding, watchdog restarts listening by itself, chat answers in ~1 s.

## 1.0.1 — 2026-12-03
- First public version.
