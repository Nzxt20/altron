"""Запись 20 фраз голосом хозяина — образцы для настройки распознавания (20.12).

Запуск (самому, в Терминале — не из Claude, иначе нет доступа к микрофону):
    venv/bin/python tools/record_phrases.py            # все фразы по порядку
    venv/bin/python tools/record_phrases.py 7          # начать с фразы №7 (перезаписать неудачную)
На каждой фразе: Enter — начать, сказать фразу как обычно Альтрону, Enter — закончить.
Пишет cache/owner_voice/NN.wav (16 кГц, моно) и phrases.json (файл → текст). Слух Альтрона не трогает.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "cache" / "owner_voice"
SR = 16000
PHRASES = [
    "Альтрон",
    "Альтрон, как дела?",
    "Альтрон, который час?",
    "Альтрон, дай идеи для ютуб канала",
    "Альтрон, расскажи обо мне",
    "Альтрон, перейди на узбекский",
    "Альтрон, что такое операционная система андроид",
    "Альтрон, сколько подписчиков на моём канале",
    "Альтрон, открой хром и зайди в ютуб",
    "Альтрон, сделай чуть потише",
    "Альтрон, какая погода завтра в Ташкенте",
    "Альтрон, выложи видео на канал",
    "Альтрон, спи, отключись",
    "Альтрон, дай мне отчёт о ютуб канале",
    "Альтрон, сколько будет семь умножить на восемь",
    "Альтрон, напомни через двадцать минут проверить видео",
    "Альтрон, стоит ли покупать складной айфон",
    "Altron, salom, yaxshimisan?",
    "Altron, bugun ob-havo qanday?",
    "Альтрон, пока что отдыхай",
]


def main() -> None:
    import numpy as np
    import sounddevice as sd
    import soundfile as sf
    OUT.mkdir(parents=True, exist_ok=True)
    start = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 1
    print(f"Запись {len(PHRASES)} фраз в {OUT}. Говори как обычно, с того же места, где сидишь. Ctrl+C — выйти.\n")
    for i, text in enumerate(PHRASES, 1):
        if i < start:
            continue
        input(f"[{i}/{len(PHRASES)}]  {text}\n        Enter — начать запись… ")
        chunks: list = []
        with sd.InputStream(samplerate=SR, channels=1, dtype="float32", callback=lambda d, *_: chunks.append(d.copy())):
            input("        ● идёт запись — скажи фразу и нажми Enter ")
        audio = np.concatenate(chunks)[:, 0] if chunks else np.zeros(0, np.float32)
        level = float(np.sqrt(np.mean(audio ** 2))) if len(audio) else 0.0
        sf.write(OUT / f"{i:02d}.wav", audio, SR)
        note = "  ← очень тихо, проверь микрофон" if level < 0.003 else ""
        print(f"        сохранено: {len(audio) / SR:.1f} с, громкость {level:.3f}{note}\n")
    (OUT / "phrases.json").write_text(
        json.dumps({f"{i:02d}.wav": t for i, t in enumerate(PHRASES, 1)}, ensure_ascii=False, indent=1), encoding="utf-8")
    print("Готово. Напиши в чат «записал» — дальше настрою распознавание по этим записям.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nОстановлено. Записанные файлы сохранены; продолжить: номер фразы в конце команды.")
