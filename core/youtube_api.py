"""YouTube Data + Analytics API для канала хозяина (OAuth, всё локально).

Хозяин сам, один раз:
  1) console.cloud.google.com → новый проект → включить «YouTube Data API v3» и «YouTube Analytics API»;
  2) «OAuth consent screen» → External → добавить свою почту в Test users;
  3) Credentials → Create credentials → OAuth client ID → Desktop app → Download JSON
     → сохранить как config/youtube_client.json;
  4) venv/bin/python core/youtube_api.py login  — откроется браузер, войти в Google и разрешить.
Токен: memory/youtube/token.json (chmod 600, никуда не уходит).
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CLIENT = ROOT / "config" / "youtube_client.json"
TOKEN = ROOT / "memory" / "youtube" / "token.json"
SCOPES = ["https://www.googleapis.com/auth/youtube.readonly",
          "https://www.googleapis.com/auth/yt-analytics.readonly",
          "https://www.googleapis.com/auth/youtube.upload",
          "https://www.googleapis.com/auth/youtube.force-ssl"]  # комментарии: чтение и ответы
NOT_READY = ("YouTube API не подключён: точный прирост и публикация видео пока недоступны. "
             "Шаги — в отчёте reports/social-setup.md.")


def ready() -> bool:
    return TOKEN.exists()


def creds():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    c = Credentials.from_authorized_user_file(str(TOKEN), SCOPES)
    if not c.valid and c.refresh_token:
        c.refresh(Request())
        TOKEN.write_text(c.to_json(), encoding="utf-8")
    return c


def service(name: str = "youtube", version: str = "v3"):
    from googleapiclient.discovery import build
    return build(name, version, credentials=creds(), cache_discovery=False)


def login() -> None:
    from google_auth_oauthlib.flow import InstalledAppFlow
    if not CLIENT.exists():
        sys.exit("Сначала положите config/youtube_client.json (Google Cloud → OAuth client ID → Desktop app).")
    c = InstalledAppFlow.from_client_secrets_file(str(CLIENT), SCOPES).run_local_server(port=0, prompt="consent")
    TOKEN.parent.mkdir(parents=True, exist_ok=True)
    TOKEN.write_text(c.to_json(), encoding="utf-8")
    TOKEN.chmod(0o600)
    me = service().channels().list(part="snippet", mine=True).execute().get("items") or [{}]
    print("Готово: YouTube подключён —", me[0].get("snippet", {}).get("title", "канал"))


if __name__ == "__main__":
    if sys.argv[1:] == ["login"]:
        login()
    else:
        print(__doc__)
