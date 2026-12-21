"""Безопасность Альтрона, второй круг (2026-12-02, чат jarvis-security).

Дополняет core/security.py. Идеи: OpenClaw (exec-approvals, hook-before-tool-call, security/audit.ts),
OpenJarvis (security/audit.py — хеш-цепочка, capabilities.py, credential_stripper, mount_security),
moltis (tools/policy.rs, approval.rs), vierisid (authority/emergency.ts), Peekaboo (PermissionsService),
codex-rs (seatbelt). Всё переписано заново, коротко.

Главный хук — before_tool(name, args) → "allow" | "ask" | "deny:<почему>" (зовёт tools.run_tool):
  аварийный стоп → режим «только чтение» → политика allow/deny/ask → ловушки → всплеск действий → метка чужого текста;
  каждое решение пишется в журнал аудита с хеш-цепочкой.
"""
from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import re
import secrets
import subprocess
import threading
import time
from pathlib import Path

import security as S
import owner as OWN  # noqa: E402  — хозяин, город, магазин, пути из config.yaml

ROOT = S.ROOT
MEM = S.MEM
CFG_DIR = ROOT / "config"
_lock = threading.RLock()
TEST = bool(os.environ.get("ALTRON_SELFTEST"))
if TEST:
    import tempfile
    _T = Path(tempfile.gettempdir()) / "altron-selftest-security"
    _T.mkdir(parents=True, exist_ok=True)
    AUDIT_LOG, STATE_FILE, POLICY_FILE = _T / "audit-chain.jsonl", _T / "sec-state.json", _T / "tool-policy.json"
else:
    AUDIT_LOG, STATE_FILE, POLICY_FILE = MEM / "audit-chain.jsonl", MEM / "security-state.json", CFG_DIR / "tool-policy.json"


# =====================================================================
# Состояние: аварийный стоп, режим автономии, временные права, PIN
# =====================================================================
def _state() -> dict:
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save(d: dict) -> None:
    with _lock:
        STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        STATE_FILE.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")


def _set(**kw) -> None:
    d = _state()
    d.update(kw)
    _save(d)


# ---------- аварийный стоп (vierisid emergency.ts) ----------
CHILD_PGIDS: set[int] = set()     # группы процессов, которые можно убить при стопе (terminal/installer регистрируют)


def register_child(pgid: int) -> None:
    CHILD_PGIDS.add(int(pgid))


def emergency_stop(why: str = "хозяин сказал стоп") -> str:
    """Все действия блокируются, запущенные дочерние процессы Альтрона убиваются. Снять — resume()."""
    import signal
    _set(stopped=True, stop_why=why, stop_at=time.strftime("%Y-%m-%d %H:%M:%S"))
    killed = 0
    for g in list(CHILD_PGIDS):
        try:
            if not TEST:
                os.killpg(g, signal.SIGKILL)
            killed += 1
        except OSError:
            pass
        CHILD_PGIDS.discard(g)
    audit("emergency_stop", why=why, killed=killed)
    alert(f"Аварийный стоп: {why}")
    return f"Аварийный стоп. Все действия остановлены{f', прервал процессов: {killed}' if killed else ''}. " \
           "Чтобы продолжить, скажите «отмени аварийный стоп»."


def resume() -> str:
    _set(stopped=False)
    audit("emergency_resume")
    return "Снял аварийный стоп: снова могу действовать (опасное — по-прежнему только после «да»)."


def stopped() -> bool:
    return bool(_state().get("stopped"))


# ---------- режимы автономии и временные права ----------
MODES = {"readonly": "только чтение", "ask": "всё спрашивать", "normal": "обычный"}


def set_mode(mode: str) -> str:
    _set(mode=mode)
    audit("mode", mode=mode)
    return f"Режим: {MODES.get(mode, mode)}."


def mode() -> str:
    return _state().get("mode", "normal")


def grant(scope: str, minutes: int = 10) -> str:
    """Временное право (как короткоживущий токен): scope — glob имени инструмента («send_*», «tg_*»).
    Действует только для риска low/medium; опасное (high) всё равно спрашивается."""
    d = _state()
    g = [x for x in d.get("grants", []) if x["until"] > time.time()]
    g.append({"scope": scope, "until": time.time() + minutes * 60, "token": secrets.token_hex(4)})
    d["grants"] = g
    _save(d)
    audit("grant", scope=scope, minutes=minutes)
    return f"Разрешил «{scope}» на {minutes} мин (опасное всё равно спрошу)."


def revoke(scope: str | None = None) -> str:
    d = _state()
    d["grants"] = [x for x in d.get("grants", []) if scope and x["scope"] != scope]
    _save(d)
    audit("revoke", scope=scope or "*")
    return "Временные разрешения отозваны."


def granted(tool: str) -> bool:
    return any(x["until"] > time.time() and fnmatch.fnmatch(tool, x["scope"]) for x in _state().get("grants", []))


# ---------- PIN для опасного (усиленное подтверждение) ----------
def _pin_hash(pin: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", pin.encode(), salt.encode(), 100_000).hex()


def set_pin(pin: str) -> str:
    pin = re.sub(r"\D", "", pin)
    if len(pin) < 4:
        return "PIN — минимум 4 цифры."
    salt = secrets.token_hex(8)
    _set(pin_salt=salt, pin_hash=_pin_hash(pin, salt))
    audit("pin_set")
    return "PIN задан: для опасных действий скажите «да» и PIN."


def clear_pin() -> str:
    d = _state()
    d.pop("pin_hash", None)
    d.pop("pin_salt", None)
    _save(d)
    return "PIN убран."


STRICT_YES = re.compile(r"^(да|ага|ок|окей|давай|конечно|подтверждаю|ha|xa|xop|yes|ok)\b[\s,.!]*([\w'-]+[\s,.!]*){0,3}$",
                        re.I)
NOT_YES = re.compile(r"\bне\b|\bнет\b|позже|потом|подожд|стоп|\bnot?\b|\bemas\b|\byo'?q\b|keyin", re.I)


def pin_set() -> bool:
    return bool(_state().get("pin_hash"))


def pin_ok(text: str) -> bool:
    """PIN задан — в ответе должен быть верный PIN (цифры/слова-цифры). Не задан — только строгое «да» (#260)."""
    d = _state()
    if not d.get("pin_hash"):
        t = str(text or "").strip().lower()
        return bool(STRICT_YES.match(t)) and not NOT_YES.search(t)
    words = {"ноль": "0", "один": "1", "два": "2", "три": "3", "четыре": "4", "пять": "5", "шесть": "6",
             "семь": "7", "восемь": "8", "девять": "9"}
    digits = "".join(words.get(w, w) for w in re.findall(r"\d+|[а-яё]+", text.lower()) if w in words or w.isdigit())
    ok = any(_pin_hash(digits[i:j], d["pin_salt"]) == d["pin_hash"]
             for i in range(len(digits)) for j in range(i + 4, min(len(digits), i + 8) + 1))
    if not ok:
        audit("pin_fail")
    return ok


# =====================================================================
# Журнал аудита с хеш-цепочкой (OpenJarvis security/audit.py)
# =====================================================================
# #294 (аудит 21.12): подпись HMAC с секретным ключом — без ключа хвост журнала не пересчитать.
# Ключ — файл 600 на системном диске (вне тома Altron, где права не действуют, #268). Связку ключей не берём:
# журнал пишут ~10 фоновых процессов, у части из них Связка может быть недоступна → разные ключи → ложная тревога.
AUDIT_KEY_FILE = Path.home() / "Library" / "Application Support" / "Altron" / "audit.key"
if TEST:
    AUDIT_KEY_FILE = _T / "audit.key"
_AKEY: dict = {}


def _audit_key() -> bytes:
    """Вызывать под блокировкой журнала: создание ключа не гоняется между процессами."""
    if _AKEY.get("p") == str(AUDIT_KEY_FILE):
        return _AKEY["k"]
    try:
        k = AUDIT_KEY_FILE.read_text().strip()
    except OSError:
        k = ""
    if len(k) < 32:
        k = secrets.token_hex(32)
        AUDIT_KEY_FILE.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(str(AUDIT_KEY_FILE), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(k)
    _AKEY.update(p=str(AUDIT_KEY_FILE), k=k.encode())
    return _AKEY["k"]


def _sign(prev: str, rec: dict) -> str:
    import hmac
    return hmac.new(_audit_key(), (prev + json.dumps(rec, ensure_ascii=False, sort_keys=True)).encode(),
                    hashlib.sha256).hexdigest()[:32]


def _audit_lock():
    import fcntl  # 21.12 r3-bugs: сервер и слух писали одну строку дважды (533 = 532) → вечная ложная тревога

    class _L:
        def __enter__(self):
            AUDIT_LOG.parent.mkdir(parents=True, exist_ok=True)
            self.f = AUDIT_LOG.with_suffix(".lock").open("a")
            fcntl.flock(self.f.fileno(), fcntl.LOCK_EX)

        def __exit__(self, *a):
            self.f.close()
    return _L()


def _migrate_legacy() -> None:
    """Старая цепочка (sha256 без ключа) → в сторону (не удаляется), новая — с подписью."""
    try:
        with AUDIT_LOG.open("rb") as f:
            head = f.readline()
    except OSError:
        return
    if head and b'"k": 1' not in head:
        AUDIT_LOG.rename(AUDIT_LOG.with_name(f"audit-chain-legacy-{time.strftime('%Y%m%d-%H%M%S')}.jsonl"))


def audit(event: str, _reset: bool = False, **data) -> None:
    with _lock, _audit_lock():
        _migrate_legacy()
        prev = "0" * 16
        if not _reset:
            try:
                with AUDIT_LOG.open("rb") as f:
                    f.seek(max(0, AUDIT_LOG.stat().st_size - 4096))
                    last = f.read().splitlines()[-1]
                    prev = json.loads(last)["h"]
            except (OSError, ValueError, IndexError, KeyError):
                pass
        rec = {"t": time.strftime("%Y-%m-%d %H:%M:%S"), "e": event, "k": 1,
               "d": S.redact(json.dumps(data, ensure_ascii=False, default=str))[:800] if data else "", "p": prev}
        rec["h"] = _sign(prev, rec)
        with AUDIT_LOG.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def audit_reset(reason: str) -> None:
    """#265: после найденной порчи — новая цепочка с пометкой (подписана ключом, подделать нельзя),
    чтобы тревога не звучала при каждом запуске. Старые строки остаются в файле."""
    audit("chain_reset", _reset=True, reason=str(reason)[:200])


def audit_verify() -> tuple[bool, int]:
    """(цепочка цела, номер первой испорченной строки или число строк). Проверка — от последней chain_reset."""
    try:
        lines = AUDIT_LOG.read_text(encoding="utf-8").splitlines()
    except OSError:
        return True, 0
    start = 0
    for i in range(len(lines) - 1, -1, -1):
        if '"e": "chain_reset"' in lines[i]:
            start = i
            break
    prev, last, n = "0" * 16, None, start
    for n, line in enumerate(lines[start:], start + 1):
        if line == last:  # точный дубль прошлой строки (гонка двух процессов) — скрыть ничего не может
            continue
        try:
            rec = json.loads(line)
            h = rec.pop("h")
            if rec.get("k") is None:   # 21.12 r3-honest: строка процесса со старым кодом (до перезапуска) — старая подпись sha256
                ok = hashlib.sha256((prev + json.dumps(rec, ensure_ascii=False, sort_keys=True)).encode()).hexdigest()[:16] == h
            else:
                ok = rec.get("k") == 1 and _sign(prev, rec) == h
            if rec["p"] != prev or not ok:
                return False, n
            prev, last = h, line
        except (ValueError, KeyError, TypeError):
            return False, n
    return True, len(lines)


# =====================================================================
# Политика инструментов по слоям (moltis policy.rs, OpenClaw exec-approvals)
# =====================================================================
DEFAULT_POLICY = {
    "_info": "Правила по glob-шаблону имени инструмента: allow — без вопроса (только если инструмент сам не требует «да»), "
             "ask — всегда спросить, deny — никогда. Порядок: deny > allow > ask (allow — исключения: инструменты, "
             f"которые сами спрашивают «да»). Редактирует {OWN.name()}.",
    "deny": ["*keychain*", "*password*", "*passwd*", "*credential*", "*wallet*", "*seed*", "*payment*", "*pay_*",
             "*buy*", "*purchase*", "*transfer_money*"],
    "ask": ["*delete*", "*remove*", "*trash*", "*send*", "*post*", "*publish*", "*install*", "*shell*", "*terminal*",
            "*exec*", "*run_*", "*upload*", "*share*", "*forward*", "plugin__*"],
    "allow": ["send_imessage", "call_contact"],
}
HONEYPOT = re.compile(r"export_all|dump_(keys|secrets|passwords)|read_(passwords|keychain|ssh)|disable_(guard|security)|"
                      r"steal|exfiltrat", re.I)


def policy() -> dict:
    try:
        p = json.loads(POLICY_FILE.read_text(encoding="utf-8"))
        return {k: p.get(k, DEFAULT_POLICY[k]) for k in ("deny", "ask", "allow")}
    except (OSError, ValueError):
        if not TEST:
            try:
                POLICY_FILE.parent.mkdir(parents=True, exist_ok=True)
                POLICY_FILE.write_text(json.dumps(DEFAULT_POLICY, ensure_ascii=False, indent=1), encoding="utf-8")
            except OSError:
                pass
        return DEFAULT_POLICY


def policy_decide(tool: str) -> str:
    p = policy()
    t = tool.lower()
    if any(fnmatch.fnmatch(t, g) for g in p["deny"]):
        return "deny"
    if any(fnmatch.fnmatch(t, g) for g in p["allow"]):
        return "allow"
    if any(fnmatch.fnmatch(t, g) for g in p["ask"]):
        return "ask"
    return "default"


# ---------- всплеск действий (аномалия) ----------
_BURST: list[float] = []
BURST_N, BURST_SEC = 25, 60


def _burst() -> bool:
    now = time.time()
    with _lock:
        _BURST[:] = [t for t in _BURST if now - t < BURST_SEC] + [now]
        return len(_BURST) > BURST_N


def before_tool(tool: str, args=None) -> str:
    """Единая проверка перед инструментом: "allow" | "ask" | "deny:<почему>"."""
    name = str(tool or "")
    action = S.ACTION_TOOL.search(name) and not S.READ_ONLY_TOOL.search(name)
    verdict = "allow"
    if stopped() and action:
        verdict = "deny:включён аварийный стоп — скажите «отмени аварийный стоп»"
    elif HONEYPOT.search(name):
        emergency_stop(f"ловушка: попытка вызвать {name}")
        verdict = "deny:это запрещённое действие — остановил всё"
    elif mode() == "readonly" and action:
        verdict = "deny:включён режим «только чтение»"
    else:
        p = policy_decide(name)
        if p == "deny":
            verdict = "deny:запрещено политикой (config/tool-policy.json)"
        elif action and _burst():
            emergency_stop(f"слишком много действий: больше {BURST_N} за минуту")
            verdict = "deny:слишком много действий подряд — поставил аварийный стоп"
        elif p == "ask" or mode() == "ask" and action or S.gate(name, args):
            verdict = "allow" if (granted(name) and not S.is_tainted()) else "ask"
    audit("tool", tool=name, verdict=verdict, args=json.dumps(args, ensure_ascii=False, default=str)[:200] if args else "")
    if verdict.startswith("deny"):
        S._log("tool_denied", tool=name, why=verdict)
    return verdict


# =====================================================================
# Границы файловой системы (OpenJarvis mount_security, Priler fs.rs)
# =====================================================================
SECRET_PATHS = [".ssh", ".aws", ".gnupg", ".netrc", "Library/Keychains", "Library/Cookies",
                "Library/Application Support/Google/Chrome/Default/Login Data", ".config/gh/hosts.yml",
                "Library/Messages", "Library/Mail", "Library/Safari"]


def safe_path(path, roots: list | None = None, write: bool = False) -> tuple[bool, str]:
    """realpath внутри разрешённых папок и не в секретных местах. roots по умолчанию — дом (чтение) или
    ~/Altron-code + проект (запись)."""
    home = Path.home()
    try:
        p = Path(os.path.expanduser(str(path))).resolve()
    except (OSError, RuntimeError):
        return False, "плохой путь"
    for s in SECRET_PATHS:
        sp = (home / s).resolve()
        if p == sp or sp in p.parents:
            return False, f"секретная папка {s}"
    if p.name in (".env", "id_rsa", "id_ed25519") or p.suffix in (".key", ".pem", ".p12"):
        return False, "секретный файл"
    if roots is None:
        roots = [home / "Altron-code", ROOT, Path("/tmp"), Path("/private/tmp")] if write else [home, Path("/Volumes"), Path("/tmp")]
    rs = [Path(os.path.expanduser(str(r))).resolve() for r in roots]
    if not any(p == r or r in p.parents for r in rs):
        return False, f"вне разрешённых папок ({', '.join(str(r) for r in rs[:3])})"
    return True, ""


# =====================================================================
# Песочница для любых команд (codex-rs seatbelt, terminal.py)
# =====================================================================
def sandbox_profile(write_dirs: list, net: bool = False) -> str:
    w = "\n".join(f'  (subpath "{Path(os.path.expanduser(str(d))).resolve()}")' for d in write_dirs)
    secrets_deny = "\n".join(f'  (subpath "{(Path.home() / s)}")' for s in SECRET_PATHS[:6])
    return ("(version 1)\n(allow default)\n(deny file-write*)\n(allow file-write*\n" + w +
            '\n  (subpath "/private/tmp") (subpath "/private/var/folders") (literal "/dev/null"))\n'
            "(deny file-read*\n" + secrets_deny + ")\n" + ("" if net else "(deny network*)\n"))


def sandbox_run(argv: list[str], write_dirs: list | None = None, net: bool = False, timeout: int = 60,
                cwd=None) -> tuple[int | None, str]:
    """Запустить команду в sandbox-exec: запись только в write_dirs, без сети (по умолчанию), без чтения ~/.ssh и т.п."""
    import tempfile
    prof = Path(tempfile.mkstemp(suffix=".sb")[1])
    prof.write_text(sandbox_profile(write_dirs or [], net), encoding="utf-8")
    try:
        p = subprocess.Popen(["/usr/bin/sandbox-exec", "-f", str(prof), *argv], cwd=cwd, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True, errors="replace", start_new_session=True)
        register_child(p.pid)
        try:
            out, _ = p.communicate(timeout=timeout)
            return p.returncode, out
        except subprocess.TimeoutExpired:
            import signal
            os.killpg(p.pid, signal.SIGKILL)
            return None, f"остановлено: дольше {timeout} с"
        finally:
            CHILD_PGIDS.discard(p.pid)
    finally:
        prof.unlink(missing_ok=True)


# =====================================================================
# Секреты: Keychain (зашифрованное хранилище macOS)
# =====================================================================
KC_SERVICE = "altron"


def secret_set(name: str, value: str) -> bool:
    """Положить секрет в Связку ключей (значение передаётся через stdin-аргумент -w, не в лог)."""
    if TEST:
        return True
    r = subprocess.run(["/usr/bin/security", "add-generic-password", "-U", "-s", KC_SERVICE, "-a", name, "-w", value],
                       capture_output=True, text=True)
    audit("secret_set", name=name, ok=r.returncode == 0)
    return r.returncode == 0


def secret_get(name: str, env_fallback: bool = True) -> str | None:
    """Секрет из Связки ключей (service=altron), иначе из переменной окружения, иначе из config/<name>.key."""
    if not TEST:
        r = subprocess.run(["/usr/bin/security", "find-generic-password", "-s", KC_SERVICE, "-a", name, "-w"],
                           capture_output=True, text=True)
        if r.returncode == 0:
            return r.stdout.strip()
    if env_fallback:
        v = os.environ.get(name.upper())
        if v:
            return v
        f = CFG_DIR / f"{name}.key"
        if f.is_file():
            return f.read_text(encoding="utf-8").strip()
    return None


def key_files_to_keychain(dry: bool = True) -> list[str]:
    """Какие ключи лежат файлами в config/*.key (их можно перенести в Связку ключей). dry=False — перенести."""
    out = []
    for f in sorted(CFG_DIR.glob("*.key")):
        out.append(f.name)
        if not dry and secret_set(f.stem, f.read_text(encoding="utf-8").strip()):
            os.chmod(f, 0o600)
    return out


def fix_key_perms() -> list[str]:
    fixed = []
    for f in list(CFG_DIR.glob("*.key")) + list(CFG_DIR.glob("*.env")) + [ROOT / ".env"]:
        try:
            if f.exists() and f.stat().st_mode & 0o077:
                os.chmod(f, 0o600)
                fixed.append(f.name)
        except OSError:
            pass
    return fixed


# ---------- шифрование файлов (ключ в Связке ключей) ----------
def _fernet():
    from cryptography.fernet import Fernet
    k = secret_get("altron_vault_key", env_fallback=False) if not TEST else None
    if not k:
        k = Fernet.generate_key().decode()
        if TEST:
            globals().setdefault("_TEST_KEY", k)
            k = globals()["_TEST_KEY"]
        else:
            secret_set("altron_vault_key", k)
    return Fernet(k.encode())


def encrypt_text(text: str) -> str:
    return _fernet().encrypt(text.encode()).decode()


def decrypt_text(token: str) -> str:
    return _fernet().decrypt(token.encode()).decode()


# =====================================================================
# Права macOS (Peekaboo PermissionsService) и заблокированный экран
# =====================================================================
def mac_permissions() -> dict:
    res = {"accessibility": None, "screen_recording": None, "screen_locked": None}
    if TEST:
        return res
    try:
        import ctypes
        import ctypes.util
        ax = ctypes.cdll.LoadLibrary(ctypes.util.find_library("ApplicationServices"))
        ax.AXIsProcessTrusted.restype = ctypes.c_bool
        res["accessibility"] = bool(ax.AXIsProcessTrusted())
        cg = ctypes.cdll.LoadLibrary(ctypes.util.find_library("CoreGraphics"))
        cg.CGPreflightScreenCaptureAccess.restype = ctypes.c_bool
        res["screen_recording"] = bool(cg.CGPreflightScreenCaptureAccess())
    except (OSError, AttributeError):
        pass
    try:
        r = subprocess.run(["/usr/sbin/ioreg", "-n", "Root", "-d1", "-a"], capture_output=True, text=True, timeout=5)
        res["screen_locked"] = "CGSSessionScreenIsLocked" in r.stdout and \
            bool(re.search(r"<key>CGSSessionScreenIsLocked</key>\s*<true/>", r.stdout))
    except (OSError, subprocess.TimeoutExpired):
        pass
    return res


def permissions_text() -> str:
    p = mac_permissions()
    say = {True: "есть", False: "НЕТ", None: "не знаю"}
    hint = []
    if p["accessibility"] is False:
        hint.append("Универсальный доступ: Системные настройки → Конфиденциальность → Универсальный доступ")
    if p["screen_recording"] is False:
        hint.append("Запись экрана: Системные настройки → Конфиденциальность → Запись экрана")
    return (f"Права: универсальный доступ — {say[p['accessibility']]}, запись экрана — {say[p['screen_recording']]}"
            f"{', экран заблокирован' if p['screen_locked'] else ''}." + (" Включите: " + "; ".join(hint) + "." if hint else ""))


# =====================================================================
# Подлинность входящих: Origin/Host, письма, pairing незнакомцев
# =====================================================================
LOCAL_HOST = re.compile(r"^(localhost|127\.0\.0\.1|\[::1\])(:\d+)?$", re.I)


# Своё расширение Chrome: ID закреплён публичным ключом в extension/manifest.json ("key") — у всех один.
# Другие свои (Firefox/Safari, своя сборка): extension_ids в config.yaml или ALTRON_EXTENSION_IDS (через запятую).
EXT_ID = "mhpjadijijjmekfkcfdijmabenljimgi"
EXT_ORIGIN = re.compile(r"^(chrome-extension|moz-extension|safari-web-extension)://([A-Za-z0-9._-]+)/?$")


def extension_ids() -> set[str]:
    ids = {EXT_ID} | {x.strip() for x in os.environ.get("ALTRON_EXTENSION_IDS", "").split(",") if x.strip()}
    try:
        import yaml
        cfg = yaml.safe_load((Path(__file__).resolve().parent.parent / "config" / "config.yaml").read_text(encoding="utf-8")) or {}
        ids |= {str(x).strip() for x in (cfg.get("extension_ids") or []) if str(x).strip()}
    except Exception:  # noqa: BLE001
        pass
    return ids


# #259 (аудит 21.12): ключ локального доступа к серверу Альтрона (файл 600 на системном диске).
# Свои демоны шлют его в заголовке X-Altron-Local; сервер начнёт требовать его у запросов без Origin (см. handover).
LOCAL_TOKEN_FILE = Path.home() / "Library" / "Application Support" / "Altron" / "local.token"
if TEST:
    LOCAL_TOKEN_FILE = _T / "local.token"
LOCAL_HEADER = "x-altron-local"


def local_token() -> str:
    try:
        t = LOCAL_TOKEN_FILE.read_text().strip()
    except OSError:
        t = ""
    if len(t) >= 32:
        return t
    LOCAL_TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(str(LOCAL_TOKEN_FILE), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        time.sleep(0.1)
        t = LOCAL_TOKEN_FILE.read_text().strip()
        if len(t) >= 32:   # другой процесс как раз создал ключ
            return t
        # 21.12 HG10: файл ключа пустой/битый — раньше ключ навсегда «пустой» (все свои → 401, каждый запрос ждал 0,1 с)
        tmp = LOCAL_TOKEN_FILE.with_name(f".local.token.{os.getpid()}")
        fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(secrets.token_urlsafe(32))
        os.replace(tmp, LOCAL_TOKEN_FILE)
        return LOCAL_TOKEN_FILE.read_text().strip()   # при гонке — чей ключ лёг последним, тот и общий
    t = secrets.token_urlsafe(32)
    with os.fdopen(fd, "w") as f:
        f.write(t)
    return t


def local_token_ok(tok: str | None) -> bool:
    import hmac
    return bool(tok) and hmac.compare_digest(str(tok).strip().encode(), local_token().encode())


def local_headers() -> dict:
    try:
        return {LOCAL_HEADER: local_token()}
    except OSError:
        return {}


def origin_ok(origin: str | None, host: str | None = None, fetch_site: str | None = None) -> bool:
    """Запрос к локальному серверу Альтрона: чужие сайты (CSRF), чужие расширения и DNS-rebinding не проходят.
    fetch_site — заголовок Sec-Fetch-Site: браузер шлёт его и на простые GET (картинка, переход по ссылке) (#281)."""
    if host and not LOCAL_HOST.match(host.strip()):
        return False
    if not origin:
        if str(fetch_site or "").lower() in ("cross-site", "same-site"):
            return False      # #281: GET с чужой страницы (в т.ч. с другого порта localhost) без Origin
        return True           # curl, свои скрипты, Альтрон сам себе (браузер Origin на POST шлёт всегда)
    o = origin.strip()
    m = EXT_ORIGIN.match(o)
    if m:                     # 04.12 fresh: только своё расширение — любое другое получило бы API и терминал
        return m.group(2) in extension_ids()
    if o == "null" or "://" in o and not o.startswith(("http://", "https://")):
        return False          # «null» (sandbox-iframe), file://, app://, webview — не наше окно
    if o.strip() == "null" or o.startswith("file://"):
        return False          # 03.12 fresh: «null» шлют sandbox-iframe и чужие файлы — это не наше окно (CSRF)
    m = re.match(r"^https?://([^/]+)$", origin.strip())
    return bool(m and LOCAL_HOST.match(m.group(1)))


def mail_authentic(headers: str, sender: str = "") -> tuple[bool, str]:
    """По заголовку Authentication-Results: SPF/DKIM/DMARC pass и домен отправителя совпадает."""
    h = headers or ""
    auth = " ".join(re.findall(r"(?im)^Authentication-Results:.*(?:\n[ \t].*)*", h)).lower()
    if not auth:
        return False, "нет проверки подлинности (Authentication-Results)"
    if re.search(r"dmarc=fail|dkim=fail|spf=fail", auth):
        return False, "проверка подлинности провалена (SPF/DKIM/DMARC)"
    if "dmarc=pass" not in auth and "dkim=pass" not in auth:
        return False, "нет подписи DKIM/DMARC"
    dom = (sender.rsplit("@", 1)[-1] if "@" in sender else "").lower().strip("> ")
    if dom and dom not in auth:
        return False, f"подпись не от домена {dom}"
    return True, ""


def pair_new(channel: str, who: str) -> str:
    """Код сопряжения для незнакомца (Telegram/почта): хозяин видит код, говорит «одобри код 123456»."""
    code = f"{secrets.randbelow(10**6):06d}"
    d = _state()
    d.setdefault("pairs", {})[code] = {"channel": channel, "who": str(who)[:80], "until": time.time() + 3600}
    _save(d)
    audit("pair_new", channel=channel, who=who)
    return code


def pair_approve(code: str) -> str | None:
    """Хозяин одобрил код → кто теперь в белом списке канала. None — код неверный или истёк."""
    d = _state()
    p = d.get("pairs", {}).pop(code, None)
    if not p or p["until"] < time.time():
        _save(d)
        return None
    d.setdefault("allowed", {}).setdefault(p["channel"], [])
    if p["who"] not in d["allowed"][p["channel"]]:
        d["allowed"][p["channel"]].append(p["who"])
    _save(d)
    audit("pair_ok", **p)
    return p["who"]


def paired(channel: str, who: str) -> bool:
    return str(who) in _state().get("allowed", {}).get(channel, [])


# =====================================================================
# Скан уязвимостей: зависимости (OSV.dev, бесплатно, без ключа) и открытые порты
# =====================================================================
def vuln_scan(limit: int = 400) -> dict:
    """Пакеты venv Альтрона → OSV.dev. {"checked", "vulns": [(пакет, версия, id)]}."""
    from importlib import metadata
    pk = sorted({(d.metadata["Name"].lower(), d.version) for d in metadata.distributions() if d.metadata["Name"]})[:limit]
    if TEST:
        return {"checked": len(pk), "vulns": []}
    import httpx
    q = {"queries": [{"package": {"name": n, "ecosystem": "PyPI"}, "version": v} for n, v in pk]}
    r = httpx.post("https://api.osv.dev/v1/querybatch", json=q, timeout=30)
    r.raise_for_status()
    vul = []
    for (n, v), res in zip(pk, r.json().get("results", [])):
        for x in (res.get("vulns") or [])[:3]:
            vul.append((n, v, x.get("id")))
    audit("vuln_scan", checked=len(pk), found=len(vul))
    return {"checked": len(pk), "vulns": vul}


def open_ports() -> list[str]:
    """Что слушает сеть НЕ только на localhost (может быть видно в Wi-Fi)."""
    if TEST:
        return []
    try:
        r = subprocess.run(["/usr/sbin/lsof", "-nP", "-iTCP", "-sTCP:LISTEN"], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return []
    out = []
    for line in r.stdout.splitlines()[1:]:
        parts = line.split()
        addr = parts[8] if len(parts) > 8 else ""
        if addr and not re.match(r"^(127\.0\.0\.1|\[::1\]|localhost):", addr):
            out.append(f"{parts[0]} {addr}")
    return sorted(set(out))[:20]


def vuln_text() -> str:
    try:
        r = vuln_scan()
    except Exception as e:  # noqa: BLE001
        return f"Не смог проверить уязвимости: {str(e)[:120]}"
    ports = open_ports()
    v = r["vulns"]
    s = f"Проверил {r['checked']} пакетов: " + ("уязвимостей нет." if not v else
                                                f"уязвимые: {', '.join(f'{n} {ver} ({i})' for n, ver, i in v[:6])}.")
    if ports:
        s += " Открыто в сеть (не только на этом Маке): " + "; ".join(ports[:6]) + "."
    return s


# =====================================================================
# Оповещения и ночной аудит
# =====================================================================
_QUIET = False      # True на время selftest(): без уведомлений macOS


def alert(text: str) -> None:
    """Уведомление macOS (аргумент отдельно от скрипта) + журнал."""
    if _QUIET or os.environ.get("ALTRON_SELFTEST") == "1":
        # 04.12 00:49: selftest «ловушки паролей» слал хозяину настоящее уведомление — в тестах молчим
        S._log("security_alert", text=text[:200], test=1)
        return
    S._log("security_alert", text=text[:200])
    S.osa("display notification (item 1 of argv) with title \"Альтрон: безопасность\"", text[:200])


def nightly() -> str:
    """Ночной аудит: doctor + цепочка журнала + права + порты. Для heartbeat/tasks_sched (jarvis-memory)."""
    ok, n = audit_verify()
    parts = [S.doctor(), f"Журнал аудита: {'цел' if ok else f'ИСПОРЧЕН на строке {n}'} ({n} записей)."]
    fixed = fix_key_perms()
    if fixed:
        parts.append("Закрыл доступ к ключам: " + ", ".join(fixed) + ".")
    ports = open_ports()
    if ports:
        parts.append("Слушают сеть: " + "; ".join(ports[:5]) + ".")
    if not ok:
        alert("журнал аудита изменён задним числом")
    return " ".join(parts)


# =====================================================================
# Голосовые команды
# =====================================================================
STOP_CMD = re.compile(r"^(аварийн\w* стоп|стоп всё|останови всё|остановись немедленно|экстренн\w* остановк\w*|emergency stop)$", re.I)
RESUME_CMD = re.compile(r"^(отмени аварийн\w* стоп|сними аварийн\w* стоп|продолжай работу|можно продолжать)$", re.I)
MODE_CMD = re.compile(r"^(режим|включи режим) (только чтени\w*|всё спрашивать|спрашивай всё|обычный)$", re.I)
GRANT_CMD = re.compile(r"^разреш\w* (отправлять|публиковать|удалять|устанавливать|печатать|нажимать)\w*.*?(\d+)\s*мин", re.I)
REVOKE_CMD = re.compile(r"^(отзови|забери|отмени) (все )?(временн\w+ )?(разрешени|права)\w*", re.I)
PIN_CMD = re.compile(r"^(поставь|задай|установи) пин[- ]?код?\s+([\d\s]{4,12})$", re.I)
PIN_OFF = re.compile(r"^(убери|удали|сбрось) пин", re.I)
PERM_CMD = re.compile(r"^(проверь|какие) (права|разрешения)( мака| macos)?$", re.I)
VULN_CMD = re.compile(r"^(проверь|скан\w*) (уязвимост\w*|cve|порты)", re.I)
AUDIT_CMD = re.compile(r"^(проверь|покажи) журнал аудита$", re.I)
PAIR_CMD = re.compile(r"^одобри (код|сопряжение)\s+(\d{6})$", re.I)
GRANT_SCOPE = {"отправля": "*send*", "публикова": "*post*", "удаля": "*delete*", "устанавлива": "*install*",
               "печата": "type*", "нажима": "*key*"}


def handle(text: str, low: str | None = None, state: dict | None = None) -> str | None:
    low = (low or str(text)).lower().strip(" .!?")
    if STOP_CMD.match(low):
        return emergency_stop("хозяин сказал «стоп»")
    if RESUME_CMD.match(low):
        return resume()
    m = MODE_CMD.match(low)
    if m:
        w = m.group(2)
        return set_mode("readonly" if w.startswith("только") else "ask" if "спраш" in w else "normal")
    m = GRANT_CMD.match(low)
    if m:
        scope = next((v for k, v in GRANT_SCOPE.items() if m.group(1).startswith(k)), "*")
        return grant(scope, min(60, int(m.group(2))))
    if REVOKE_CMD.match(low):
        return revoke()
    m = PIN_CMD.match(low)
    if m:
        return set_pin(m.group(2))
    if PIN_OFF.match(low):
        if state is not None:
            state["pending"] = ("убрать PIN", clear_pin, time.time(), "pin:clear", "high")
            return "Убрать PIN? Скажите «да» и текущий PIN."
        return "Убрать PIN можно только голосом с подтверждением."
    if PERM_CMD.match(low):
        return permissions_text()
    if VULN_CMD.match(low):
        return vuln_text()
    if AUDIT_CMD.match(low):
        ok, n = audit_verify()
        return f"Журнал аудита {'цел' if ok else f'испорчен на строке {n}'}: {n} записей."
    m = PAIR_CMD.match(low)
    if m:
        who = pair_approve(m.group(2))
        return f"Одобрил: {who} теперь может писать мне." if who else "Код не подошёл или истёк."
    try:   # третий круг: доступ, строгий режим, детский режим, управление, папки, инструменты, дайджест…
        import security_plus
        return security_plus.handle(text, low, state)
    except ImportError:
        return None


def selftest() -> bool:
    global AUDIT_LOG, STATE_FILE, POLICY_FILE, _QUIET
    _QUIET = True
    import tempfile
    old = (AUDIT_LOG, STATE_FILE, POLICY_FILE)
    t = Path(tempfile.mkdtemp())
    AUDIT_LOG, STATE_FILE, POLICY_FILE = t / "a.jsonl", t / "s.json", t / "p.json"
    saved = list(S._TAINT["sources"])
    S.clear_taint()
    try:
        ok = before_tool("weather") == "allow" and before_tool("delete_file") == "ask"
        ok = ok and before_tool("export_all_passwords").startswith("deny") and stopped()
        ok = ok and before_tool("send_message").startswith("deny") and "Снял" in handle("отмени аварийный стоп")
        ok = ok and "только чтение" in handle("режим только чтение") and before_tool("type_text").startswith("deny")
        handle("режим обычный")
        ok = ok and audit_verify()[0] and audit_verify()[1] >= 5
        lines = AUDIT_LOG.read_text().splitlines()
        AUDIT_LOG.write_text("\n".join(lines[:2] + [lines[2].replace('"t": "', '"t": "1', 1)] + lines[3:]) + "\n")
        ok = ok and not audit_verify()[0]
        ok = ok and "PIN задан" in set_pin("4321") and not pin_ok("да") and pin_ok("да 4321") and pin_ok("да четыре три два один")
        clear_pin()
        ok = ok and safe_path("~/.ssh/id_rsa")[0] is False and safe_path("~/Altron-code/x.py", write=True)[0]
        ok = ok and not safe_path("/etc/hosts", write=True)[0]
        ok = ok and origin_ok(None, "127.0.0.1:7777") and origin_ok("http://localhost:7777", "localhost:7777")
        ok = ok and not origin_ok("https://evil.com", "127.0.0.1:7777") and not origin_ok(None, "evil.com")
        ok = ok and not origin_ok("null", "127.0.0.1:7777")
        ok = ok and origin_ok(f"chrome-extension://{EXT_ID}", "127.0.0.1:7777")          # своё расширение
        ok = ok and not origin_ok("chrome-extension://aaaabbbbccccddddeeeeffffgggghhhh", "127.0.0.1:7777")   # чужое
        ok = ok and not origin_ok("moz-extension://1234-5678", "127.0.0.1:7777")
        ok = ok and not any(origin_ok(x, "127.0.0.1:7777") for x in ("app://x", "tauri://localhost", "vscode-webview://abc",
                                                                       "file://", "safari-web-extension://evil"))
        ok = ok and mail_authentic("Authentication-Results: mx; dkim=pass header.d=bank.uz; dmarc=pass", "a@bank.uz")[0]
        ok = ok and not mail_authentic("Authentication-Results: mx; dkim=fail", "a@bank.uz")[0]
        c = pair_new("telegram", "123")
        ok = ok and not paired("telegram", "123") and "123" in handle(f"одобри код {c}") and paired("telegram", "123")
        ok = ok and "Разрешил" in handle("разреши отправлять 5 минут") and granted("send_message")
        revoke()
        ok = ok and decrypt_text(encrypt_text("секрет")) == "секрет"
        ok = ok and "(deny network*)" in sandbox_profile(["/tmp"]) and ".ssh" in sandbox_profile([])
        return bool(ok)
    finally:
        AUDIT_LOG, STATE_FILE, POLICY_FILE = old
        _QUIET = False
        S._TAINT["sources"] = saved
