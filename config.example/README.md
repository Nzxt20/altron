# Настройка Альтрона

1. Скопируйте эту папку: `cp -R config.example config` (или укажите свою папку и сделайте symlink `config`).
2. Заполните `config/config.yaml`: имя хозяина, город, голос.
3. Ключи положите файлами рядом (по одному ключу в файле, без переносов):
   `config/groq.key`, `config/gemini.key`, `config/openai.key`, `config/openrouter.key`,
   `config/elevenlabs.key`, `config/freellmapi.key`. Все они в `.gitignore`.
4. Папка `memory/` создаётся сама при первом запуске — там память, диалоги и факты о хозяине. Она тоже не попадает в git.

Личные данные (магазин, каналы, телефоны) — только в `config/social.yaml` и `config/tg_rules.yaml`, которые не публикуются.
