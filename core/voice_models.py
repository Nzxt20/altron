"""Голосовые модели для режима без ключа ElevenLabs: закреплённые версии + проверка sha256.
Установщик зовёт `venv/bin/python core/voice_models.py` (качает заранее); voice.py берёт отсюда же,
что и откуда грузить. Ничего не качается с «main» — только с зафиксированных коммитов."""
from __future__ import annotations

import hashlib
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PIPER_DIR = ROOT / "voice" / "piper"

# rhasspy/piper-voices @ коммит 9642c3d (код Piper — MIT, датасеты dmitri/denis — CC0)
PIPER_REV = "9642c3d66c983be64ac78d7c95eaa30aee17f638"
PIPER_SHA = {
    "dmitri": {"onnx": "9ed9941bac7373f2ec1be36627e0e71a349a59ca5522d4363fd50701db05193a",
               "onnx.json": "c3741c9c1558fc38e902fd80d39155c32a7d019d7d17e3a43eac66b7bd3fbe09"},
    "denis": {"onnx": "879bc365cb14d1380e3f5ed6044162ccf54c99f6161871569b7f830aec3ce841",
              "onnx.json": "5891b94580ae739a8cdc5d17591db6800333f85164d13599aca893883d99b9eb"},
}

# Qwen3-TTS 0.6B Base (Apache 2.0), MLX-сборки @ закреплённые коммиты
QWEN = {
    "mlx-community/Qwen3-TTS-12Hz-0.6B-Base-8bit": "50f45ef0047cde7e84c2ef04326acb8ada2436a7",
    "mlx-community/Qwen3-TTS-12Hz-0.6B-Base-4bit": "0d6bb6fe33f92d47a507e23b9148940e8366ab5b",
}
QWEN_FULL = "mlx-community/Qwen3-TTS-12Hz-0.6B-Base-8bit"
SMALL_RAM_GB = 8.5          # Мак с 8 ГБ: лёгкий Piper (замер 04.12 — см. free_engine)


def ram_gb() -> float:
    try:
        return int(subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True, text=True,
                                  timeout=2).stdout) / 2**30
    except Exception:  # noqa: BLE001
        return 16.0


def free_engine(cfg: dict) -> tuple[str, str]:
    """(движок, модель) бесплатного голоса. free_voice: qwen | piper; qwen_tts_model: auto | repo.
    auto: ≥16 ГБ — Qwen 0.6B 8 бит; Мак 8 ГБ — Piper. Замер 04.12 (M1 Pro): Qwen держит 2,06 ГБ, пик в потоке
    3,6 ГБ (вместе со слухом Whisper это своп на 8 ГБ), 4 бит экономит лишь ~0,3 ГБ и качается ещё 1,7 ГБ.
    Явный repo в qwen_tts_model — Qwen при любой памяти."""
    eng = cfg.get("free_voice", "piper")
    model = cfg.get("qwen_tts_model", "auto") or "auto"
    if eng != "qwen" or (model == "auto" and ram_gb() <= SMALL_RAM_GB):
        return "piper", cfg.get("piper_voice", "dmitri")
    return "qwen", QWEN_FULL if model == "auto" else model


def _sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def piper_ok(name: str) -> bool:
    """Модель на месте и хэш совпал (для своих голосов вне списка — просто есть файлы)."""
    m = PIPER_DIR / f"ru_RU-{name}-medium.onnx"
    if not m.exists() or not m.with_suffix(".onnx.json").exists():
        return False
    sha = PIPER_SHA.get(name)
    return not sha or (_sha(m) == sha["onnx"] and _sha(m.with_suffix(".onnx.json")) == sha["onnx.json"])


def fetch_piper(name: str) -> bool:
    """Скачать голос Piper с закреплённого коммита, проверить sha256, положить атомарно."""
    if name not in PIPER_SHA:
        return piper_ok(name)
    PIPER_DIR.mkdir(parents=True, exist_ok=True)
    base = f"https://huggingface.co/rhasspy/piper-voices/resolve/{PIPER_REV}/ru/ru_RU/{name}/medium/ru_RU-{name}-medium"
    for ext in ("onnx", "onnx.json"):
        dst = PIPER_DIR / f"ru_RU-{name}-medium.{ext}"
        if dst.exists() and _sha(dst) == PIPER_SHA[name][ext]:
            continue
        tmp = dst.with_name(dst.name + ".part")
        try:
            urllib.request.urlretrieve(f"{base}.{ext}", tmp)
            if _sha(tmp) != PIPER_SHA[name][ext]:
                tmp.unlink(missing_ok=True)
                return False
            tmp.replace(dst)
        except Exception:  # noqa: BLE001
            tmp.unlink(missing_ok=True)
            return False
    return True


def fetch_qwen(model: str) -> bool:
    """Скачать Qwen3-TTS в кэш Hugging Face с закреплённого коммита (целостность файлов проверяет сам hub)."""
    try:
        from huggingface_hub import snapshot_download
        snapshot_download(model, revision=QWEN.get(model))
        return True
    except Exception:  # noqa: BLE001
        return False


def main() -> int:
    import yaml
    cfg_p = ROOT / "config" / "config.yaml"
    if not cfg_p.exists():
        cfg_p = ROOT / "config.example" / "config.yaml"
    cfg = yaml.safe_load(cfg_p.read_text(encoding="utf-8")) or {}
    ok = fetch_piper(cfg.get("piper_voice", "dmitri"))
    print(f"  Piper {cfg.get('piper_voice', 'dmitri')}: {'ok' if ok else 'не скачался'}")
    eng, model = free_engine(cfg)
    if eng == "qwen":
        q = fetch_qwen(model)
        print(f"  Qwen3-TTS {model.split('/')[-1]} (память {ram_gb():.0f} ГБ): {'ok' if q else 'не скачался'}")
        ok = ok and q
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
