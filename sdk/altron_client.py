"""Python-клиент к Альтрону: http://127.0.0.1:7777/api/chat (только стандартная библиотека).

    from altron_client import Altron
    a = Altron()                       # или Altron("http://127.0.0.1:7777")
    print(a.chat("какая сейчас громкость"))
    print(a.card()["skills"][0])       # описание навыков из config/agent_card.json

Рискованное Альтрон переспрашивает: ответ приходит вопросом «…да или нет?» — отвечайте a.chat("да") / a.chat("нет").
"""
from __future__ import annotations

import json
import urllib.request
from pathlib import Path

CARD = Path(__file__).resolve().parent.parent / "config" / "agent_card.json"


def _local_key() -> dict:
    """21.12 r3 #259: ключ локального доступа (сервер без него отвечает программам 401)."""
    import os
    try:
        with open(os.path.expanduser("~/Library/Application Support/Altron/local.token")) as f:
            return {"X-Altron-Local": f.read().strip()}
    except OSError:
        return {}


class Altron:
    def __init__(self, base: str = "http://127.0.0.1:7777", timeout: float = 120):
        self.base, self.timeout = base.rstrip("/"), timeout

    def chat(self, text: str) -> str:
        req = urllib.request.Request(self.base + "/api/chat", data=json.dumps({"text": text}).encode(),
                                     headers={"Content-Type": "application/json", **_local_key()})
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            data = json.loads(r.read().decode("utf-8", "replace"))
        return str(data.get("reply", ""))

    def confirm(self, yes: bool = True) -> str:
        return self.chat("да" if yes else "нет")

    @staticmethod
    def card() -> dict:
        return json.loads(CARD.read_text(encoding="utf-8"))


if __name__ == "__main__":
    import sys
    print(Altron().chat(" ".join(sys.argv[1:]) or "привет"))
