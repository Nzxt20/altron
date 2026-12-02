"""Связь с помощником core/aec/aec (эхоподавление macOS, Voice Processing).

Через него идут и микрофон, и голос Альтрона: macOS вычитает из микрофона всё, что звучит
из динамиков, поэтому «стоп» хозяина слышно поверх собственного ответа.
Не запустился — слух и голос работают по-старому (sounddevice), config: aec: false — выключить.
"""
from __future__ import annotations

import struct
import subprocess
import threading
import time
from pathlib import Path

import numpy as np

BIN = Path(__file__).parent / "aec" / "aec"
SRC = Path(__file__).parent / "aec" / "aec.swift"
OUT_SR = 22050
FRAME = 480                                   # 30 мс @16 кГц


class Aec:
    def __init__(self) -> None:
        self.p: subprocess.Popen | None = None
        self.on_frame = None
        self.lock = threading.Lock()
        self.until = 0.0                      # когда закончит звучать уже отправленное
        self.restarts = 0
        self.info = ""

    @property
    def alive(self) -> bool:
        return self.p is not None and self.p.poll() is None

    def start(self, on_frame) -> bool:
        """Запустить помощник; on_frame(t, float32[480]) — кадры микрофона. False — не вышло."""
        self.on_frame = on_frame
        if not BIN.exists() and SRC.exists():
            subprocess.run(["swiftc", "-O", str(SRC), "-o", str(BIN)], capture_output=True, timeout=300)
        if not BIN.exists():
            return False
        try:
            self.p = subprocess.Popen([str(BIN)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                      stderr=subprocess.PIPE, bufsize=0)
        except OSError:
            return False
        got: list[str] = []
        t = threading.Thread(target=lambda: got.append(self.p.stderr.readline().decode().strip()), daemon=True)
        t.start()
        t.join(6)
        self.info = got[0] if got else "нет ответа"
        if not got or not got[0].startswith("ready"):
            self.stop()
            return False
        threading.Thread(target=self._read, daemon=True).start()
        threading.Thread(target=self._errs, daemon=True).start()
        return True

    def _errs(self) -> None:
        p = self.p
        for _ in iter(p.stderr.readline, b""):
            pass

    def _read(self) -> None:
        p = self.p
        need, buf = FRAME * 4, b""
        while True:
            d = p.stdout.read(65536)            # из трубы приходят куски любой длины
            if not d:
                break
            buf += d
            while len(buf) >= need:
                f, buf = buf[:need], buf[need:]
                if self.on_frame:
                    self.on_frame(time.time(), np.frombuffer(f, np.float32).copy())
        # помощник упал — перезапуск (не чаще 5 раз), иначе слух сам перейдёт на обычный микрофон
        if self.p is p and self.restarts < 5:
            self.restarts += 1
            time.sleep(1)
            self.start(self.on_frame)

    def _send(self, kind: bytes, body: bytes = b"") -> None:
        if not self.alive:
            return
        with self.lock:
            try:
                self.p.stdin.write(kind + struct.pack("<I", len(body)) + body)
            except (BrokenPipeError, OSError):
                pass

    def play(self, a: np.ndarray) -> float:
        """Поставить в очередь звук (float32 @22050). Возвращает, когда он начнёт звучать."""
        now = time.time()
        start = max(now + 0.02, self.until)
        self.until = start + len(a) / OUT_SR
        self._send(b"P", (np.clip(a, -1, 1) * 32767).astype("<i2").tobytes())
        return start

    def flush(self) -> None:
        self.until = 0.0
        self._send(b"F")

    def stop(self) -> None:
        if self.p is not None:
            try:
                self._send(b"Q")
                self.p.wait(2)
            except Exception:  # noqa: BLE001
                self.p.kill()
        self.p = None


AEC = Aec()
