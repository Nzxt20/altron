"""Имитация «облако висит»: сервер принимает соединение и молчит. Сколько до честной фразы."""
import sys, os, time, socket, threading
os.environ.setdefault("ALTRON_SELFTEST", "1")
sys.path.insert(0, "<папка Альтрона>/core")
import altron as A, voice_brain as VB, claude_fast, httpx
A.log = lambda *a, **k: None
srv = socket.socket(); srv.bind(("127.0.0.1", 0)); srv.listen(50); port = srv.getsockname()[1]
keep = []
threading.Thread(target=lambda: [keep.append(srv.accept()) for _ in range(200)], daemon=True).start()
VB._endpoint = lambda p: (f"http://127.0.0.1:{port}/v1", "x")
def hang(msgs, model="", max_tokens=0, tmo=None):
    with httpx.Client() as c:
        with c.stream("POST", f"http://127.0.0.1:{port}/v1/messages", json={}, timeout=tmo or httpx.Timeout(30, connect=2.5, read=6)) as r:
            for l in r.iter_lines():
                yield l
claude_fast.stream = hang
A.llm = lambda *a, **k: (time.sleep(120), "поздно")[1]
A.STATE["smart"] = True
VB._busy_until.clear()
msgs = [{"role": "system", "content": "тест"}, {"role": "user", "content": "как дела"}]
t = time.time(); out = "".join(VB.stream(msgs))
print(f"ИТОГ: {time.time() - t:.1f} с → {out[:90]}")
