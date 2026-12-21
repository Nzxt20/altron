"""Знания по программированию из GitHub в память Альтрона (21.12.2026, просьба хозяина: «пусть учит GitHub, смотрит там кодеров»).

Только чтение и только настоящие тексты: README и документация (md/rst) из
  1. подборок хороших практик — руководства по стилю, чистый код, код-ревью, «awesome»-списки (CURATED);
  2. сильных открытых проектов (подобраны вручную) по языкам хозяина (Python, JavaScript, TypeScript, Swift, shell, немного Go и Rust).
Берём только репозитории с открытой лицензией (LICENSES); лицензию говорит сам GitHub, не память модели.
Одно знание = кусок до ~1100 знаков с шапкой «GitHub, owner/repo (язык, ★N): раздел».
Кладётся как kind="code", БЕЗ векторов (поиск по словам), как learn_code.py. Код из репозиториев не скачивается и не запускается.

  venv/bin/python tools/learn_github.py --plan            — какие репозитории и лицензии, базу не трогать
  venv/bin/python tools/learn_github.py --target 50000    — лить, пока всего знаний в памяти не станет 50 000
  venv/bin/python tools/learn_github.py --check           — находятся ли куски из GitHub по вопросам
Состояние (что уже пройдено): cache/learn_github.json — повторный запуск продолжает.
Убрать залитое: строки docs/ledger с kind='code' и source LIKE 'https://github.com/%'.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import time
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "core"))
STATE = ROOT / "cache" / "learn_github.json"
STATE_DOCS = ROOT / "cache" / "learn_github_docs.json"
TODAY = dt.date.today().isoformat()
LIMIT = 1100
GH = shutil.which("gh") or "/opt/homebrew/bin/gh"

LICENSES = {"public-domain", "WTFPL", "MIT", "MIT-0", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "0BSD", "ISC", "Unlicense", "CC0-1.0", "Zlib",
            "CC-BY-3.0", "CC-BY-4.0", "CC-BY-SA-2.5", "CC-BY-SA-3.0", "CC-BY-SA-4.0", "PSF-2.0", "PostgreSQL"}

# Лицензия написана в самом репозитории, но GitHub её не распознал (проверено чтением их LICENSE/README).
KNOWN = {"microsoft/vscode-docs": "CC-BY-3.0", "numpy/numpy": "BSD-3-Clause", "pytorch/pytorch": "BSD-3-Clause", "flutter/website": "CC-BY-3.0",  # сверено чтением LICENSE 21.12 ночью
         "mdn/content": "CC-BY-SA-2.5", "python/peps": "public-domain", "google/styleguide": "CC-BY-3.0", "google/eng-practices": "CC-BY-3.0",
         "nodejs/node": "MIT", "rust-lang/book": "MIT", "donnemartin/system-design-primer": "CC-BY-4.0", "vinta/awesome-python": "CC-BY-4.0",
         "jlevy/the-art-of-command-line": "CC-BY-SA-4.0", "joho/awesome-code-review": "CC0-1.0",
         "vuejs/docs": "CC-BY-4.0", "adambard/learnxinyminutes-docs": "CC-BY-SA-3.0",
         "godotengine/godot-docs": "CC-BY-3.0", "gfxfundamentals/webgl-fundamentals": "BSD-3-Clause", "terkelg/awesome-creative-coding": "CC0-1.0",
         "GoogleChrome/web.dev": "CC-BY-3.0", "python/cpython": "PSF-2.0", "redis/redis-doc": "CC-BY-SA-4.0",
         "postgres/postgres": "PostgreSQL", "microsoft/vscode-docs": "CC-BY-3.0", "tldr-pages/tldr": "CC-BY-4.0", "mdn/translated-content": "CC-BY-SA-2.5"}
LABEL = {"mdn/content": "JavaScript и веб", "python/peps": "Python", "microsoft/TypeScript-Website": "TypeScript", "swiftlang/swift-book": "Swift",
         "rust-lang/book": "Rust", "nodejs/node": "Node.js", "OWASP/CheatSheetSeries": "безопасность", "mdn/translated-content": "веб, по-русски"}

# (репозиторий, начало пути или "", сколько файлов, сколько знаний максимум)
CURATED = [
    ("google/styleguide", "", 40, 300), ("google/eng-practices", "", 40, 200), ("airbnb/javascript", "", 12, 250),
    ("ryanmcdermott/clean-code-javascript", "", 2, 150), ("zedr/clean-code-python", "", 2, 120), ("labs42io/clean-code-typescript", "", 2, 150),
    ("goldbergyoni/nodebestpractices", "", 130, 300), ("goldbergyoni/javascript-testing-best-practices", "", 2, 150),
    ("kettanaito/naming-cheatsheet", "", 2, 40), ("elsewhencode/project-guidelines", "", 2, 80), ("uber-go/guide", "", 80, 200),
    ("rust-lang/api-guidelines", "", 30, 150), ("rust-unofficial/patterns", "", 80, 200), ("rust-lang/rust-by-example", "src/", 120, 250),
    ("rust-lang/book", "src/", 110, 300), ("airbnb/swift", "", 3, 200), ("kodecocodes/swift-style-guide", "", 3, 120),
    ("swiftlang/swift-book", "TSPL.docc/", 60, 350), ("dylanaraps/pure-bash-bible", "", 2, 200), ("dylanaraps/pure-sh-bible", "", 2, 100),
    ("jlevy/the-art-of-command-line", "", 1, 80), ("alebcay/awesome-shell", "", 1, 120), ("awesome-lists/awesome-bash", "", 1, 80),
    ("donnemartin/system-design-primer", "", 12, 250), ("charlax/professional-programming", "", 30, 250),
    ("mtdvio/every-programmer-should-know", "", 1, 60), ("joho/awesome-code-review", "", 1, 40), ("thoughtbot/guides", "", 60, 200),
    ("python/peps", "peps/pep-000", 10, 150), ("python/peps", "peps/pep-0020", 1, 10), ("python/peps", "peps/pep-0257", 1, 30),
    ("python/peps", "peps/pep-0484", 1, 80), ("realpython/python-guide", "docs/", 60, 250), ("satwikkansal/wtfpython", "", 1, 150),
    ("faif/python-patterns", "", 2, 40), ("vinta/awesome-python", "", 1, 200), ("mjhea0/awesome-fastapi", "", 1, 60),
    ("denysdovhan/wtfjs", "", 1, 120), ("leonardomso/33-js-concepts", "", 1, 80), ("trekhleb/javascript-algorithms", "src/", 120, 250),
    ("kamranahmedse/design-patterns-for-humans", "", 1, 100), ("basarat/typescript-book", "docs/", 120, 300),
    ("dzharii/awesome-typescript", "", 1, 80), ("sindresorhus/awesome-nodejs", "", 1, 150), ("sindresorhus/awesome", "", 1, 100),
    ("avelino/awesome-go", "", 1, 200), ("tmrts/go-patterns", "", 40, 100), ("rust-unofficial/awesome-rust", "", 1, 200),
    ("matteocrippa/awesome-swift", "", 1, 200), ("k88hudson/git-flight-rules", "", 1, 150), ("arslanbilal/git-cheat-sheet", "", 1, 60),
    ("git-tips/tips", "", 1, 80), ("OWASP/CheatSheetSeries", "cheatsheets/", 110, 400), ("mdn/content", "files/en-us/web/javascript/guide/", 60, 300),
    ("mdn/content", "files/en-us/web/javascript/reference/global_objects/", 400, 600), ("mdn/content", "files/en-us/web/javascript/reference/statements/", 60, 150),
    ("mdn/content", "files/en-us/web/javascript/reference/operators/", 70, 150), ("mdn/content", "files/en-us/learn_web_development/core/", 120, 300),
    ("microsoft/TypeScript-Website", "packages/documentation/copy/en/", 120, 400), ("nodejs/node", "doc/api/", 70, 500),
    ("binhnguyennus/awesome-scalability", "", 1, 100), ("tldr-pages/tldr", "pages/common/", 700, 600), ("tldr-pages/tldr", "pages/osx/", 250, 200),
    ("anordal/shellharden", "", 3, 60), ("quii/learn-go-with-tests", "", 60, 200), ("golang-standards/project-layout", "", 1, 40),
    ("swiftlang/swift-evolution", "proposals/", 80, 300), ("Homebrew/brew", "docs/", 60, 200), ("yangshun/tech-interview-handbook", "", 30, 150),
    ("jwasham/coding-interview-university", "", 1, 150), ("trimstray/the-book-of-secret-knowledge", "", 1, 150),
    ("type-challenges/type-challenges", "", 1, 40), ("rust-lang/rustlings", "", 10, 60), ("rust-lang/cargo", "src/doc/src/", 80, 250),
]
# Темы проектов хозяина (21.12.2026, «prodoljay obucat vsemu»): ffmpeg, автоматизация macOS, Blender/Unreal/Resolve из Python, SQLite, инструменты,
# ИИ на Маке, Telegram и YouTube. Идут первыми при --docs.
TOPICS = [
    ("leandromoreira/ffmpeg-libav-tutorial", "", 2, 200), ("leandromoreira/digital_video_introduction", "", 1, 150), ("kkroening/ffmpeg-python", "", 6, 100),
    ("fluent-ffmpeg/node-fluent-ffmpeg", "", 1, 100), ("transitive-bullshit/awesome-ffmpeg", "", 1, 60),
    ("steipete/macos-automator-mcp", "knowledge_base/", 300, 500), ("Hammerspoon/hammerspoon", "", 12, 120), ("herrbischoff/awesome-macos-command-line", "", 1, 250),
    ("extracts/mac-scripting", "", 1, 80), ("JXA-Cookbook/JXA-Cookbook", "", 5, 60),
    ("njanakiev/blender-scripting", "", 2, 60), ("CGArtPython/blender_plus_python", "", 20, 100), ("nutti/fake-bpy-module", "", 6, 60),
    ("20tab/UnrealEnginePython", "", 60, 300), ("mamoniem/UnrealEditorPythonScripts", "", 2, 40), ("insthync/awesome-ue4", "", 1, 100),
    ("pedrolabonia/pydavinci", "", 30, 150), ("X-Raym/DaVinci-Resolve-Scripts", "", 5, 60), ("deric/DaVinciResolve-API-Docs", "", 10, 150),
    ("sqlite/sqlite", "doc/", 40, 200), ("microsoft/playwright", "docs/src/", 180, 500), ("microsoft/playwright-python", "", 3, 40),
    ("SeleniumHQ/seleniumhq.github.io", "website_and_docs/content/documentation/", 250, 400), ("python-websockets/websockets", "docs/", 80, 250),
    ("redis/redis-doc", "", 300, 500), ("redis/redis-py", "docs/", 30, 150), ("nginx/documentation", "content/nginx/", 200, 300),
    ("trimstray/nginx-admins-handbook", "", 8, 300), ("h5bp/server-configs-nginx", "", 6, 60), ("jpadilla/pyjwt", "docs/", 10, 100),
    ("auth0/node-jsonwebtoken", "", 1, 60), ("ollama/ollama", "docs/", 60, 300), ("ollama/ollama-python", "", 2, 40), ("ml-explore/mlx", "docs/src/", 80, 250),
    ("ml-explore/mlx-examples", "", 60, 250), ("ml-explore/mlx-lm", "", 15, 100), ("ggml-org/whisper.cpp", "", 12, 120), ("ggml-org/llama.cpp", "docs/", 40, 200),
    ("aiogram/aiogram", "docs/", 150, 300), ("grammyjs/website", "site/docs/", 200, 300), ("telegraf/telegraf", "", 3, 60),
    ("python-telegram-bot/python-telegram-bot", "", 5, 60), ("googleapis/google-api-python-client", "docs/", 20, 120), ("sns-sdks/python-youtube", "", 20, 100),
]
# Официальная документация (21.12.2026, вместо Reddit: «войти-то нет, обходи другие»). Льётся отдельно: --docs, своё состояние STATE_DOCS.
DOCS = [
    ("reactjs/react.dev", "src/content/learn/", 80, 400), ("reactjs/react.dev", "src/content/reference/", 160, 500),
    ("vuejs/docs", "src/guide/", 90, 400), ("vuejs/docs", "src/api/", 40, 200),
    ("github/docs", "content/get-started/", 120, 300), ("github/docs", "content/pull-requests/", 150, 300), ("github/docs", "content/actions/", 200, 400),
    ("github/docs", "content/repositories/", 150, 300), ("github/docs", "content/authentication/", 80, 200),
    ("docker/docs", "content/get-started/", 60, 200), ("docker/docs", "content/manuals/build/", 120, 300), ("docker/docs", "content/manuals/compose/", 120, 300),
    ("docker/docs", "content/manuals/engine/", 120, 300),
    ("kubernetes/website", "content/en/docs/concepts/", 200, 500), ("kubernetes/website", "content/en/docs/tasks/", 200, 400),
    ("kubernetes/website", "content/en/docs/tutorials/", 60, 200),
    ("fastapi/fastapi", "docs/en/docs/", 150, 500), ("django/django", "docs/", 250, 600), ("JetBrains/kotlin-web-site", "docs/topics/", 250, 600),
    ("Kotlin/kotlinx.coroutines", "docs/topics/", 30, 150), ("freeCodeCamp/freeCodeCamp", "curriculum/challenges/english/", 600, 600),
    ("mdn/content", "files/en-us/web/css/", 500, 700), ("mdn/content", "files/en-us/web/html/", 250, 400), ("mdn/content", "files/en-us/web/api/", 800, 900),
    ("mdn/content", "files/en-us/web/http/", 200, 300),
    ("vercel/next.js", "docs/", 200, 400), ("adambard/learnxinyminutes-docs", "", 150, 500), ("pallets/flask", "docs/", 60, 250),
    ("pytest-dev/pytest", "doc/en/", 80, 250), ("sveltejs/svelte", "documentation/docs/", 80, 250), ("expressjs/expressjs.com", "en/", 80, 200),
    # 21.12 06:20, hub: к 08:15 ближе к 500 тыс. — ещё документация с открытой лицензией (LICENSE прочитан)
    # 21.12 07:25, hub: стандартная библиотека Python целиком (раньше предел 900 на 320 файлов) — по буквам, повторы отсеет пачка
    ("python/cpython", "Doc/library/a", 60, 500),
    ("python/cpython", "Doc/library/b", 60, 500),
    ("python/cpython", "Doc/library/c", 60, 500),
    ("python/cpython", "Doc/library/d", 60, 500),
    ("python/cpython", "Doc/library/e", 60, 500),
    ("python/cpython", "Doc/library/f", 60, 500),
    ("python/cpython", "Doc/library/g", 60, 500),
    ("python/cpython", "Doc/library/h", 60, 500),
    ("python/cpython", "Doc/library/i", 60, 500),
    ("python/cpython", "Doc/library/j", 60, 500),
    ("python/cpython", "Doc/library/k", 60, 500),
    ("python/cpython", "Doc/library/l", 60, 500),
    ("python/cpython", "Doc/library/m", 60, 500),
    ("python/cpython", "Doc/library/n", 60, 500),
    ("python/cpython", "Doc/library/o", 60, 500),
    ("python/cpython", "Doc/library/p", 60, 500),
    ("python/cpython", "Doc/library/q", 60, 500),
    ("python/cpython", "Doc/library/r", 60, 500),
    ("python/cpython", "Doc/library/s", 60, 500),
    ("python/cpython", "Doc/library/t", 60, 500),
    ("python/cpython", "Doc/library/u", 60, 500),
    ("python/cpython", "Doc/library/v", 60, 500),
    ("python/cpython", "Doc/library/w", 60, 500),
    ("python/cpython", "Doc/library/x", 60, 500),
    ("python/cpython", "Doc/library/y", 60, 500),
    ("python/cpython", "Doc/library/z", 60, 500),
    ("python/cpython", "Doc/library/_", 60, 500),
    # 21.12 07:20, hub: справка MDN на русском (LICENSE.md: проза CC BY-SA 2.5)
    ("mdn/translated-content", "files/ru/web/javascript/", 600, 2500), ("mdn/translated-content", "files/ru/web/css/", 500, 1500),
    ("mdn/translated-content", "files/ru/web/html/", 250, 800), ("mdn/translated-content", "files/ru/web/api/", 900, 2500),
    ("mdn/translated-content", "files/ru/web/http/", 200, 600), ("mdn/translated-content", "files/ru/learn/", 300, 1000),
    ("mdn/translated-content", "files/ru/learn_web_development/", 300, 1000), ("mdn/translated-content", "files/ru/glossary/", 400, 600),
    ("golang/go", "doc/", 5, 800), ("postgres/postgres", "doc/src/sgml/", 429, 2000), ("microsoft/vscode-docs", "docs/", 384, 1500),
    ("kubernetes/website", "content/en/docs/reference/", 300, 700), ("kubernetes/website", "content/en/docs/setup/", 60, 200),
    ("rust-lang/book", "src/", 110, 1000), ("nodejs/node", "doc/api/", 120, 1500), ("reactjs/react.dev", "src/content/blog/", 100, 300),
    ("django/django", "docs/ref/", 250, 1200), ("django/django", "docs/topics/", 200, 1000), ("django/django", "docs/howto/", 60, 300),
    ("docker/docs", "content/manuals/", 600, 1200), ("tldr-pages/tldr", "pages/common/", 4000, 4000), ("tldr-pages/tldr", "pages/osx/", 400, 400),
    ("nodejs/nodejs.org", "apps/site/pages/en/learn/", 80, 250), ("rust-lang/reference", "src/", 120, 300),
    # 21.12.2026, хозяин: «UI график, 3D график, вот такие навыки заливай» — интерфейсы, диаграммы, 3D
    ("mui/material-ui", "docs/data/material/", 250, 500), ("storybookjs/storybook", "docs/", 150, 300), 
    ("shadcn-ui/ui", "apps/v4/content/docs/", 150, 300), ("material-components/material-web", "docs/", 60, 200),
    ("d3/d3", "docs/", 120, 400), ("chartjs/Chart.js", "docs/", 120, 300), ("observablehq/plot", "docs/", 100, 300), ("vega/vega-lite", "site/docs/", 150, 300),
    ("apache/echarts-handbook", "contents/en/", 80, 250), ("plotly/plotly.py", "doc/python/", 250, 500), ("ManimCommunity/manim", "docs/source/", 80, 250),
    ("alexpate/awesome-design-systems", "", 1, 80), ("brillout/awesome-react-components", "", 1, 150),
    ("onmyway133/awesome-swiftui", "", 1, 80), 
    ("godotengine/godot-docs", "tutorials/3d/", 120, 400), ("godotengine/godot-docs", "tutorials/shaders/", 60, 250), ("godotengine/godot-docs", "tutorials/2d/", 40, 150),
    ("godotengine/godot-docs", "tutorials/ui/", 40, 150), ("godotengine/godot-docs", "tutorials/animation/", 30, 120), ("godotengine/godot-docs", "tutorials/rendering/", 30, 120),
    ("pmndrs/react-three-fiber", "docs/", 60, 200), ("pmndrs/drei", "docs/", 150, 250), ("BabylonJS/Documentation", "content/", 400, 600),
    ("gfxfundamentals/webgl-fundamentals", "webgl/lessons/", 90, 400), ("gfxfundamentals/webgl2-fundamentals", "webgl/lessons/", 90, 400),
    ("webgpu/webgpufundamentals", "webgpu/lessons/", 80, 400), ("sotrh/learn-wgpu", "docs/", 60, 250), ("Overv/VulkanTutorial", "en/", 40, 250),
    ("KhronosGroup/glTF-Tutorials", "gltfTutorial/", 30, 150), ("aframevr/aframe", "docs/", 120, 300), ("bevyengine/bevy-website", "content/learn/", 80, 250),
    ("stride3d/stride-docs", "en/manual/", 200, 300),
    ("terkelg/awesome-creative-coding", "", 1, 150), ("sjfricke/awesome-webgl", "", 1, 80),
    # 21.12.2026, хозяин: «продолжай, ищи ещё новые источники»
    ("mrdoob/three.js", "docs/pages/", 700, 900), ("gfxfundamentals/threejsfundamentals", "threejs/lessons/", 90, 500), ("python/cpython", "Doc/tutorial/", 20, 300), ("python/cpython", "Doc/howto/", 40, 400),
    ("python/cpython", "Doc/library/", 320, 900), ("python/cpython", "Doc/faq/", 10, 150), ("python/cpython", "Doc/reference/", 12, 200),
    ("GoogleChrome/web.dev", "src/site/content/en/learn/", 250, 500), ("GoogleChrome/web.dev", "src/site/content/en/blog/", 400, 500),
    ("carbon-design-system/carbon-website", "src/pages/", 300, 500), ("primer/design", "content/", 200, 300), ("ocornut/imgui", "docs/", 10, 150),
    ("electron/electron", "docs/", 200, 400), ("tauri-apps/tauri-docs", "src/content/docs/", 200, 300), ("bokeh/bokeh", "docs/bokeh/source/docs/", 150, 300),
    ("altair-viz/altair", "doc/", 100, 250),
    ("FlaxEngine/FlaxDocs", "manual/", 200, 300),
    ("bradtraversy/design-resources-for-developers", "", 1, 150), ("goabstract/Awesome-Design-Tools", "", 1, 150),
    ("agmmnn/awesome-blender", "", 1, 150), ("Calinou/awesome-gamedev", "", 1, 150), ("godotengine/awesome-godot", "", 1, 150), ("ellisonleao/magictools", "", 1, 150),
]
# Сильные открытые проекты по языкам хозяина (подобраны вручную: поиск «по звёздам» даёт много случайного; лицензию всё равно проверяет GitHub).
PROJECTS = {
    "Python": "psf/requests pallets/flask pallets/click django/django fastapi/fastapi fastapi/typer encode/httpx encode/starlette pydantic/pydantic "
              "psf/black astral-sh/ruff pytest-dev/pytest python-poetry/poetry sqlalchemy/sqlalchemy Textualize/rich scrapy/scrapy numpy/numpy "
              "pandas-dev/pandas python-attrs/attrs aio-libs/aiohttp celery/celery TheAlgorithms/Python yt-dlp/yt-dlp openai/whisper "
              "huggingface/transformers 3b1b/manim python-pillow/Pillow pypa/pip tqdm/tqdm more-itertools/more-itertools home-assistant/core",
    "JavaScript": "expressjs/express axios/axios lodash/lodash react/react vuejs/core sveltejs/svelte vercel/next.js webpack/webpack vitejs/vite "
                  "eslint/eslint prettier/prettier mrdoob/three.js d3/d3 chartjs/Chart.js jestjs/jest fastify/fastify date-fns/date-fns "
                  "Chalarangelo/30-seconds-of-code microsoft/Web-Dev-For-Beginners pnpm/pnpm socketio/socket.io puppeteer/puppeteer TheAlgorithms/JavaScript",
    "TypeScript": "microsoft/TypeScript microsoft/vscode microsoft/playwright nestjs/nest trpc/trpc colinhacks/zod prisma/prisma tailwindlabs/tailwindcss "
                  "shadcn-ui/ui excalidraw/excalidraw vitest-dev/vitest TanStack/query reduxjs/redux angular/angular supabase/supabase sindresorhus/type-fest",
    "Swift": "swiftlang/swift Alamofire/Alamofire vapor/vapor realm/SwiftLint pointfreeco/swift-composable-architecture apple/swift-algorithms "
             "apple/swift-collections apple/swift-argument-parser apple/swift-nio apple/swift-async-algorithms apple/swift-log onevcat/Kingfisher "
             "SnapKit/SnapKit kodecocodes/swift-algorithm-club ReactiveX/RxSwift SwiftyJSON/SwiftyJSON exelban/stats p0deje/Maccy nikitabobko/AeroSpace "
             "CodeEditApp/CodeEdit airbnb/lottie-ios nicklockwood/SwiftFormat sindresorhus/Defaults vsouza/awesome-ios jaywcjlove/awesome-mac",
    "shell": "ohmyzsh/ohmyzsh nvm-sh/nvm pyenv/pyenv romkatv/powerlevel10k zsh-users/zsh-autosuggestions mathiasbynens/dotfiles koalaman/shellcheck "
             "bats-core/bats-core",
    "Go": "golang/go gin-gonic/gin spf13/cobra junegunn/fzf caddyserver/caddy gohugoio/hugo jesseduffield/lazygit ollama/ollama charmbracelet/bubbletea",
    "Rust": "rust-lang/rust tauri-apps/tauri denoland/deno astral-sh/uv BurntSushi/ripgrep sharkdp/bat sharkdp/fd tokio-rs/tokio serde-rs/serde "
            "clap-rs/clap alacritty/alacritty starship/starship",
}
TOP_FILES, TOP_CHUNKS = 25, 90

DOC_EXT = (".md", ".mdx", ".markdown", ".rst")
LOCALE_FILE = re.compile(r"\.(ja|zh|zh-cn|zh-tw|ko|pt|pt-br|es|fr|de|ru|tr|it|id|vi|ar|uk|pl|other)\.mdx?$", re.I)   # page.ja.md рядом с page.en.md
EXTRA_EXT = {"django/django": (".txt",), "golang/go": (".html",), "postgres/postgres": (".sgml",)}   # где документация лежит в другом виде


def html_md(h: str) -> str:
    """Страница HTML → текст с заголовками # и кодом в ``` (для руководств, которые лежат в репозитории как .html)."""
    import html as H
    bare = lambda x: re.sub(r"<[^>]+>", "", x)  # noqa: E731
    h = re.sub(r"<(script|style|head)[^>]*>.*?</\1>", "", h, flags=re.S | re.I)
    h = re.sub(r"<pre[^>]*>(.*?)</pre>", lambda m: "\n\n```\n" + bare(m.group(1)).strip("\n") + "\n```\n\n", h, flags=re.S)
    h = re.sub(r"<h([1-4])[^>]*>(.*?)</h\1>", lambda m: "\n\n" + "#" * int(m.group(1)) + " " + bare(m.group(2)).strip() + "\n\n", h, flags=re.S)
    h = re.sub(r"<li[^>]*>", "\n- ", h)
    h = re.sub(r"</(p|div|li|ul|ol|tr|table|section)>|<br[^>]*>", "\n\n", h)
    return re.sub(r"\n{3,}", "\n\n", H.unescape(bare(h)))
SKIP_PATH = re.compile(r"(^|/)(node_modules|vendor|third_party|tests?|fixtures|\.github|\.changeset|changelogs?|releases?|release[-_]notes|"
                       r"i18n|l10n|translations?|locales?|blog|news|archive|deprecated|templates?|examples?)(/|$)", re.I)
SKIP_NAME = re.compile(r"^(changelog|changes|history|contributors|contributing|code_of_conduct|security|license|licence|authors|"
                       r"maintainers|governance|sponsors|backers|releasing|release|roadmap|todo|pull_request_template|issue_template|"
                       r"readme[._-].+|.*[._-](zh|cn|ja|jp|ko|kr|es|fr|de|pt|br|it|tr|vi|id|ar|fa|hi|pl|uk|th|bn)([-_][a-z]+)?)\.\w+$", re.I)
LOCALE_DIR = re.compile(r"(^|/)(zh|ja|jp|ko|kr|es|fr|de|pt|tr|vi|ar|fa|hi|pl|uk|th|bn|zh[-_]\w+|pt[-_]\w+|es[-_]\w+)(/|$)", re.I)
SKIP_HEAD = re.compile(r"sponsor|backer|contributor|licen[sc]e|changelog|table of contents|\bcontents\b|содержание|donat|credits|"
                       r"stargazers|support (us|this)|thanks|acknowledg|translations?|community|badge|star history|code of conduct", re.I)
INJECT = re.compile(r"ignore (all |any )?(the )?(previous|prior|above) (instructions|prompts)|disregard (all |any )?(previous|prior)", re.I)


LOAD_MAX = 20   # 21.12 ночь, hub: при 11 чатах порог 8 держал заливки на паузе почти всегда
BATT_MIN = 40   # на батарее ниже этого заряда загрузчики ждут
LIVE = ROOT / "cache" / "live.flag"      # его трогает слух, когда хозяин разговаривает с Альтроном


# Ночь 21.12 (задача hub: «до утра налить», только открытые тексты): большие официальные документации, которых ещё нет в DOCS.
DOCS += [
    ("microsoft/vscode-docs", "docs/", 300, 2500), ("dotnet/docs", "docs/csharp/", 600, 5000), ("dotnet/docs", "docs/standard/", 300, 2500),
    ("dotnet/docs", "docs/core/", 300, 2500), ("golang/website", "_content/doc/", 120, 2000), ("numpy/numpy", "doc/source/user/", 80, 1200),
    ("numpy/numpy", "doc/source/reference/", 200, 2000), ("pandas-dev/pandas", "doc/source/user_guide/", 60, 2000),
    ("scikit-learn/scikit-learn", "doc/modules/", 80, 2500), ("pytorch/pytorch", "docs/source/notes/", 60, 1000),
    ("tensorflow/docs", "site/en/guide/", 120, 1500), ("flutter/website", "src/content/", 600, 5000), ("angular/angular", "adev/src/content/", 500, 4000),
    ("vitejs/vite", "docs/", 80, 800), ("webpack/webpack.js.org", "src/content/", 300, 2500), ("nestjs/docs.nestjs.com", "content/", 200, 2000),
    ("prisma/docs", "content/", 600, 4000), ("supabase/supabase", "apps/docs/content/guides/", 600, 4000), ("denoland/docs", "", 400, 3000),
    ("oven-sh/bun", "docs/", 300, 2500), ("astral-sh/uv", "docs/", 80, 800), ("astral-sh/ruff", "docs/", 60, 600),
    ("pydantic/pydantic", "docs/", 120, 1500), ("encode/httpx", "docs/", 40, 400), ("sqlalchemy/sqlalchemy", "doc/build/", 200, 3000),
    ("Textualize/textual", "docs/", 200, 1500), ("huggingface/transformers", "docs/source/en/", 500, 4000),
    ("openai/openai-cookbook", "", 300, 2500), ("anthropics/anthropic-cookbook", "", 80, 600), ("cypress-io/cypress-documentation", "docs/", 300, 2500),
    ("jestjs/jest", "docs/", 80, 800), ("eslint/eslint", "docs/src/", 400, 3000), ("helm/helm-www", "content/en/docs/", 150, 1500),
    ("prometheus/docs", "content/docs/", 100, 1000), ("dotnet/AspNetCore.Docs", "aspnetcore/", 800, 6000), ("MicrosoftDocs/cpp-docs", "docs/cpp/", 300, 2500),
    ("swiftlang/swift", "docs/", 120, 1200), ("mdn/content", "files/en-us/web/api/", 2500, 15000), ("mdn/content", "files/en-us/web/css/", 900, 6000),
    ("mdn/content", "files/en-us/web/html/", 400, 3000), ("mdn/content", "files/en-us/web/http/", 400, 3000), ("mdn/content", "files/en-us/web/svg/", 300, 1500),
    ("mdn/content", "files/en-us/web/accessibility/", 150, 1000), ("mdn/content", "files/en-us/web/security/", 60, 500),
    ("python/cpython", "Doc/reference/", 30, 1500), ("python/cpython", "Doc/faq/", 15, 800), ("python/cpython", "Doc/c-api/", 120, 1500),
]

def polite(most: int = 900) -> None:
    """Не мешать хозяину: ждать, пока Мак перегружен (load > 8) или хозяин говорил с Альтроном меньше 120 с назад.
    Проверка раз в 15 с; дольше most секунд не ждём — делаем один шаг и ждём снова."""
    t0, said = time.time(), False
    while True:
        try:
            live = time.time() - LIVE.stat().st_mtime < 120
        except OSError:
            live = False
        load = os.getloadavg()[0]
        try:   # 21.12 ночь, hub: на батарее без зарядки — ждать; 11:05, хозяин «продолжай обучать»: на батарее ждём только ниже 40 %
            pm = subprocess.run(["pmset", "-g", "batt"], capture_output=True, text=True, timeout=5).stdout
            pct = re.search(r"(\d+)%", pm)
            batt = "discharging" in pm and (not pct or int(pct.group(1)) < BATT_MIN)
        except Exception:  # noqa: BLE001
            batt = False
        if (not live and not batt and load <= LOAD_MAX) or time.time() - t0 >= most:
            return
        if not said:
            why = "хозяин разговаривает" if live else "Мак на батарее" if batt else f"Мак занят (нагрузка {load:.0f})"
            print(f"    пауза: {why} — жду", flush=True)
            said = True
        time.sleep(15)


# ---------- запись пачками (21.12 ночь, hub после сбоя диска: пачки 200–500, после каждой wal_checkpoint, WAL не больше 200 МБ) ----------
class Batch:
    """Общий писатель знаний для learn_github/learn_dev/learn_hn/learn_wikibooks: копит куски и пишет одной транзакцией по SIZE штук.
    После пачки — PRAGMA wal_checkpoint(PASSIVE); если WAL больше 200 МБ — ждёт, пока его перенесут в базу.
    «unable to open database file» — сразу стоп всей заливки (не повторять: так было при сбое тома 21.12 ~04:55)."""
    SIZE = 300
    WAL_MAX = 200 * 1024 * 1024
    WAL_HARD = 600 * 1024 * 1024   # 21.12: выше — не пишем вовсе

    def __init__(self) -> None:
        self.rows: list = []
        self.added = 0

    def add(self, kind: str, source: str, title: str, text: str, origin: str) -> int:
        text = (text or "").strip()
        if not text:
            return 0
        self.rows.append((kind, source, title, text, origin or kind))
        return self.flush() if len(self.rows) >= self.SIZE else 0

    def flush(self) -> int:
        import brain
        rows, self.rows = self.rows, []
        if not rows:
            return 0
        ts = dt.datetime.now().isoformat(timespec="seconds")
        for attempt in range(40):
            try:
                con = sqlite3.connect(brain.DB, timeout=60)
            except sqlite3.OperationalError as e:
                self._fatal(e)
            try:
                con.execute("BEGIN IMMEDIATE")
                n = 0
                for kind, source, title, text, origin in rows:
                    h = brain._hash(kind, text)
                    if con.execute("SELECT 1 FROM ledger WHERE hash=?", (h,)).fetchone():
                        continue
                    cur = con.execute("INSERT OR IGNORE INTO docs(kind, source, title, ts, text, emb) VALUES (?,?,?,?,?,NULL)",
                                      (kind, source, title, ts, text))
                    n += cur.rowcount
                    con.execute("INSERT OR REPLACE INTO ledger(hash, doc_id, kind, source, origin, version, ts) VALUES (?,?,?,?,?,1,?)",
                                (h, cur.lastrowid if cur.rowcount else None, kind, source, origin, ts))
                con.commit()
                self._checkpoint(con)
                self.added += n
                return n
            except sqlite3.OperationalError as e:
                try:
                    con.rollback()
                except sqlite3.Error:
                    pass
                if "unable to open" in str(e) or "disk i/o" in str(e).lower() or "malformed" in str(e):
                    self._fatal(e)
                if "locked" not in str(e) and "busy" not in str(e):
                    raise
                time.sleep(3 + attempt % 3)
            finally:
                con.close()
        print(f"    база занята слишком долго — пачка из {len(rows)} пропущена", flush=True)
        return 0

    def _checkpoint(self, con) -> None:
        wal = Path(str(__import__("brain").DB) + "-wal")
        said = False
        for _ in range(40):
            _, log, done = con.execute("PRAGMA wal_checkpoint(PASSIVE)").fetchone()
            try:   # 21.12 12:35: файл WAL не уменьшается, пока его держат открытым сервер и другие чаты; важно, сколько
                # страниц ещё НЕ перенесено в базу (≤ 20000 ≈ 80 МБ — норма), а сам файл — только предел в 1 ГБ
                size = wal.stat().st_size
                big = (size > self.WAL_MAX and log - done > 20000) or size > self.WAL_HARD   # 20000 страниц ≈ 80 МБ
            except OSError:
                big = False
            if not big:
                return
            if not said:
                print(f"    WAL больше 200 МБ — жду, пока его перенесут в базу", flush=True)
                said = True
            time.sleep(15)   # 21.12 12:40: без TRUNCATE — он ждал всех читателей (сервер, другие чаты) и вешал заливку
        # 21.12 13:25: жёсткий предел — ночной сбой был при WAL около 1 ГБ; больше 600 МБ не пишем, ждём сколько угодно
        said = False
        while True:
            try:
                if wal.stat().st_size <= self.WAL_HARD:
                    return
            except OSError:
                return
            if not said:
                print("    WAL больше 600 МБ — не пишу, жду, пока его перенесут в базу", flush=True)
                said = True
            time.sleep(30)
            try:
                con.execute("PRAGMA wal_checkpoint(PASSIVE)")
            except sqlite3.OperationalError:
                pass

    @staticmethod
    def _fatal(e) -> None:
        print(f"СТОП: база недоступна ({e}) — заливку не продолжаю, нужен человек/hub", flush=True)
        raise SystemExit(3)


BATCH = Batch()


def _flush_on_exit() -> None:
    try:
        BATCH.flush()
    except BaseException:  # noqa: BLE001
        pass


import atexit as _atexit  # noqa: E402
import signal as _signal  # noqa: E402

_atexit.register(_flush_on_exit)
_signal.signal(_signal.SIGTERM, lambda *_: sys.exit(0))   # сторож в 08:15 шлёт SIGTERM: дописать пачку и выйти через atexit


def gh(path: str) -> dict:
    """GET к api.github.com через gh (вход хозяина, только чтение)."""
    err = ""
    for attempt in range(3):
        r = subprocess.run([GH, "api", "-X", "GET", path], capture_output=True, text=True, timeout=90)
        if r.returncode == 0:
            return json.loads(r.stdout)
        err = (r.stderr or r.stdout)[:200]
        if "rate limit" in err.lower() or "abuse" in err.lower():
            print("    GitHub просит подождать 60 с", flush=True)
            time.sleep(60)
            continue
        if "404" in err or "Not Found" in err:
            raise LookupError(path)
        time.sleep(3 + 5 * attempt)
    raise RuntimeError(err)


def stars(n: int) -> str:
    return f"{n / 1000:.0f}k" if n >= 10000 else f"{n / 1000:.1f}k" if n >= 1000 else str(n)


def doc_files(full: str, branch: str, prefix: str, max_files: int) -> list[str]:
    tree = gh(f"repos/{full}/git/trees/{urllib.parse.quote(branch, safe='')}?recursive=1").get("tree", [])
    out = []
    for t in tree:
        p = t.get("path", "")
        if t.get("type") != "blob" or not p.lower().endswith(DOC_EXT + EXTRA_EXT.get(full, ())) or not 250 <= t.get("size", 0) <= 300_000:
            continue
        if prefix and not p.lower().startswith(prefix.lower()):
            continue
        rel = p[len(prefix):] if prefix else p
        if SKIP_PATH.search(rel) or LOCALE_DIR.search(rel) or SKIP_NAME.match(p.rsplit("/", 1)[-1]) or LOCALE_FILE.search(p):
            continue
        out.append(p)

    def rank(p: str):
        low = p.lower()
        return (0 if low in ("readme.md", "readme.rst", "readme.markdown") else 1 if re.match(r"(docs?|documentation|guides?|book|src|wiki)/", low) or prefix else 2,
                p.count("/"), low)
    return sorted(out, key=rank)[:max_files]


def strip_md(line: str) -> str:
    line = re.sub(r"<!--.*?-->", "", line)
    line = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", line)                    # картинки и значки
    line = re.sub(r"\[!\[[^\]]*\]\]?\([^)]*\)", "", line)
    line = re.sub(r"\[([^\]]+)\]\((?:[^()]|\([^)]*\))*\)", r"\1", line)  # ссылки → текст
    line = re.sub(r"\[([^\]]+)\]\[[^\]]*\]", r"\1", line)
    line = re.sub(r'\{\{\s*\w+\(\s*"([^"]+)"[^}]*\}\}', r"\1", line)     # макросы MDN
    line = re.sub(r"\{\{[^}]*\}\}", "", line)
    line = re.sub(r"</?[a-zA-Z][^>]{0,200}>", "", line)                  # html-теги
    line = re.sub(r":(\w+):`([^`]+)`", r"\2", line)                      # роли rst
    return line.replace("&nbsp;", " ").replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">").rstrip()


def sections(text: str):
    """Markdown/rst → (заголовок раздела, [блоки]). Блоки кода остаются целыми."""
    text = text.replace("\r\n", "\n")
    fm = re.match(r"\A---\n(.*?)\n---\n", text, flags=re.S)
    stack: list[tuple[int, str]] = []
    if fm:
        text = text[fm.end():]
        t = re.search(r"^title:\s*[\"']?(.+?)[\"']?\s*$", fm.group(1), flags=re.M)
        if t:
            stack.append((0, t.group(1)[:80]))
    lines = text.split("\n")
    blocks: list[str] = []
    cur: list[str] = []
    fence = None

    def flush_block():
        if cur:
            b = "\n".join(cur).strip("\n")
            if b.strip():
                blocks.append(b)
            cur.clear()

    def head() -> str:
        return " → ".join(h for _, h in stack[-3:])

    i = 0
    while i < len(lines):
        ln = lines[i]
        m = re.match(r"\s*(```+|~~~+)", ln)
        if m:
            if fence is None:
                flush_block()
                fence = m.group(1)[:3]
                cur.append(ln.strip())
            elif ln.strip().startswith(fence):
                cur.append(fence)
                fence = None
                flush_block()
            else:
                cur.append(ln)
            i += 1
            continue
        if fence is not None:
            cur.append(ln)
            i += 1
            continue
        h = re.match(r"(#{1,6})\s+(.+?)\s*#*\s*$", ln)
        under = i + 1 < len(lines) and re.match(r"(=|-|~|\^|\")\1{3,}\s*$", lines[i + 1]) and ln.strip() and len(ln) < 100
        if h or under:
            flush_block()
            if blocks:
                yield head(), blocks
                blocks = []
            level = len(h.group(1)) if h else "=-~^\"".index(lines[i + 1][0]) + 1
            title = strip_md(h.group(2) if h else ln).strip(" `*_")
            while stack and stack[-1][0] >= level:
                stack.pop()
            if title:
                stack.append((level, title[:80]))
            i += 2 if under and not h else 1
            continue
        if not ln.strip():
            flush_block()
        else:
            s = strip_md(ln)
            if s.strip() and "back to top" not in s.lower() and not re.match(r"\s*([=\-*_~]{3,}|\|?[\s:|-]+\|?)\s*$", s):
                cur.append(s)
        i += 1
    flush_block()
    if blocks:
        yield head(), blocks


def good(body: str) -> bool:
    if len(body) < 180 or INJECT.search(body):
        return False
    letters = sum(c.isalpha() for c in body)
    cjk = sum("\u3040" <= c <= "\u9fff" or "\uac00" <= c <= "\ud7af" for c in body)
    words = len(re.findall(r"[A-Za-zА-Яа-яёЁ]{3,}", body))
    return letters > 0.4 * len(body) and cjk < 0.05 * len(body) and words >= 20


def knowledge(text: str, shap: str, doc: str):
    """Текст файла → (название, кусок-знание с шапкой)."""
    for head, blocks in sections(text):
        if SKIP_HEAD.search(head.split(" → ")[-1] if head else ""):
            continue
        name = head or doc
        top = f"{shap}: {name}\n"
        room = LIMIT - len(top)
        cur = ""
        parts = []
        for b in blocks:
            while len(b) > room:                       # один блок длиннее куска — режем по строкам
                c = b.rfind("\n", room // 2, room)
                c = c if c > 0 else room
                if cur:
                    parts.append(cur)
                    cur = ""
                parts.append(b[:c])
                b = b[c:].lstrip("\n")
            if cur and len(cur) + len(b) + 2 > room:
                parts.append(cur)
                cur = ""
            cur = (cur + "\n\n" + b).strip("\n")
        if cur:
            parts.append(cur)
        for p in parts:
            if good(p):
                yield name[:120], top + p


def plan_repos(docs: bool = False):
    """Сначала подборки практик, потом самые звёздные по языкам. Отдаёт (meta, подпись языка, prefix, файлов, знаний)."""
    seen = set()
    metas: dict[str, dict] = {}
    for full, prefix, nfiles, nchunks in (TOPICS + DOCS if docs else CURATED):
        try:
            meta = metas.get(full) or gh(f"repos/{full}")
        except Exception as e:  # noqa: BLE001
            print(f"  {full}: недоступен ({str(e)[:60]})", flush=True)
            continue
        metas[full] = meta
        seen.add(full.lower())
        seen.add(meta["full_name"].lower())
        lang = meta.get("language")
        yield meta, LABEL.get(full) or (lang if lang in ("Python", "JavaScript", "TypeScript", "Swift", "Go", "Rust", "Shell") else "руководство"), prefix, nfiles, nchunks
    for label, names in ({} if docs else PROJECTS).items():
        for full in names.split():
            if full.lower() in seen:
                continue
            try:
                meta = gh(f"repos/{full}")
            except Exception as e:  # noqa: BLE001
                print(f"  {full}: недоступен ({str(e)[:60]})", flush=True)
                continue
            if meta["full_name"].lower() in seen or meta.get("archived"):
                continue
            seen.add(meta["full_name"].lower())
            yield meta, label, "", TOP_FILES, TOP_CHUNKS


def run(target: int, plan: bool, limit: int, docs: bool = False) -> None:
    import httpx

    import brain
    brain.embed = lambda texts: None   # без векторов: только слова (как learn_code.py)
    state = STATE_DOCS if docs else STATE
    st = json.loads(state.read_text(encoding="utf-8")) if state.exists() else {"repos": {}, "added": 0}
    total = lambda: sum(v["chunks"] for v in brain.stats().values())  # noqa: E731
    have, mine = total(), 0
    print(f"знаний сейчас: {have}, цель: {target}, из GitHub уже: {st['added']}", flush=True)

    def add(source, title, text, origin) -> int:
        BATCH.add("code", source, title, text, origin)
        return 1          # счёт поставленных в пачку (дубли отсеет пачка) — чтобы предел «знаний на репозиторий» работал

    with httpx.Client(timeout=40, follow_redirects=True, headers={"User-Agent": "learn-docs/1.0"}) as cl:
        for meta, label, prefix, nfiles, nchunks in plan_repos(docs):
            full = meta["full_name"]
            lic = (meta.get("license") or {}).get("spdx_id") or "нет"
            lic = KNOWN.get(full, lic) if lic in ("нет", "NOASSERTION") else lic
            key = f"{full}:{prefix}"
            if plan:
                print(f"  {'✅' if lic in LICENSES else '⛔'} {full:<48} {label:<12} ★{stars(meta.get('stargazers_count', 0)):<6} {lic}  {prefix}", flush=True)
                continue
            if key in st["repos"]:
                continue
            if lic not in LICENSES:
                print(f"  {full}: лицензия {lic} — пропуск", flush=True)
                st["repos"][key] = 0
                continue
            if have >= target or (limit and mine >= limit):
                break
            branch = meta.get("default_branch") or "main"
            shap = f"GitHub, {full} ({label}, ★{stars(meta.get('stargazers_count', 0))})"
            origin = f"github {TODAY} лицензия:{lic}"
            try:
                files = doc_files(full, branch, prefix, nfiles)
            except Exception as e:  # noqa: BLE001
                print(f"  {full}: список файлов не получен ({str(e)[:60]})", flush=True)
                continue
            n = 0
            seen_body = set()   # README и docs/index часто совпадают: тот же текст под другой шапкой не берём
            for p in files:
                if n >= nchunks:
                    break
                polite()
                url = f"https://raw.githubusercontent.com/{full}/{urllib.parse.quote(branch)}/{urllib.parse.quote(p)}"
                try:
                    r = cl.get(url)
                    if r.status_code == 429:
                        time.sleep(30)
                        r = cl.get(url)
                    if r.status_code != 200:
                        continue
                    text = r.text
                    if p.lower().endswith(".sgml"):   # DocBook PostgreSQL: <title> → заголовок
                        text = re.sub(r"<title>(.*?)</title>", lambda m: "\n\n## " + re.sub(r"<[^>]+>", "", m.group(1)) + "\n\n", text, flags=re.S)
                    if p.lower().endswith((".html", ".sgml")):
                        text = html_md(text)
                except Exception as e:  # noqa: BLE001
                    print("    сеть:", str(e)[:70], flush=True)
                    time.sleep(5)
                    continue
                src = f"https://github.com/{full}/blob/{branch}/{p}"
                doc = re.sub(r"\.\w+$", "", p[len(prefix):] if prefix else p)
                for title, chunk in knowledge(text, shap, doc):
                    if n >= nchunks:
                        break
                    body = chunk.split("\n", 1)[-1].strip()[:400]
                    if body in seen_body:
                        continue
                    seen_body.add(body)
                    n += add(src, f"{full}: {title}"[:160], chunk, origin)
                time.sleep(0.15)
            mine += n
            st["repos"][key] = n
            st["added"] += n
            state.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")
            have = total()
            print(f"  {full} {prefix} ({label}, {lic}): файлов {len(files)}, знаний +{n}; из GitHub всего {st['added']}, в памяти {have}", flush=True)
    if not plan:
        print(f"готово: за запуск +{mine}, из GitHub всего {st['added']}, всего знаний {total()}", flush=True)


def check() -> None:
    import brain
    qs = ["airbnb javascript style guide const let", "code review what to look for", "rust api guidelines naming", "swift style guide naming",
          "bash trim string without external", "git undo last commit flight rules", "node best practices error handling",
          "typescript generics constraints", "Array.prototype.map callback", "fastapi dependency injection", "system design load balancer",
          "go error handling wrap", "clean code functions should do one thing", "OWASP sql injection prevention",
          "react useEffect cleanup function", "kubernetes deployment rolling update", "css flexbox align-items", "django queryset filter exclude",
          "docker compose volumes", "kotlin coroutines suspend function",
          "godot 3d lighting shadows", "webgl vertex shader attribute buffer", "d3 scale linear domain range", "material ui button variant",
          "plotly scatter plot marker color", "react three fiber useFrame",
          "three.js PerspectiveCamera fov aspect", "python itertools groupby", "web.dev css grid layout", "electron ipcMain ipcRenderer"]
    ok = 0
    for q in qs:
        t0 = time.time()
        got = [g for g in (brain.quick(q, k=5) or []) if "GitHub, " in str(g.get("text") if isinstance(g, dict) else g)]
        ok += bool(got)
        first = str(got[0].get("text") if got and isinstance(got[0], dict) else got[0] if got else "—")[:100].replace("\n", " ")
        print(f"{'✅' if got else '❌'} {q[:44]:<44} {1000 * (time.time() - t0):>5.0f} мс  {first}")
    print(f"найдено {ok}/{len(qs)}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", type=int, default=50000)
    ap.add_argument("--limit", type=int, default=0, help="не больше стольких знаний за запуск")
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--docs", action="store_true", help="только официальная документация (список DOCS), состояние cache/learn_github_docs.json")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    if a.check:
        check()
    else:
        run(a.target, a.plan, a.limit, a.docs)
