"""Очистка Mac. Сканирование — только чтение. Удаление — только то, что хозяин выбрал,
и только в Корзину (из неё можно вернуть). Симулятор Xcode — только после явного «да».

Никогда не трогаем: /Volumes (диск Altron), ~/Documents, фото, iCloud (и Рабочий стол, если он в iCloud).
Файлы из iCloud, которых нет на диске, не читаем — иначе macOS начнёт их скачивать.

venv/bin/python core/cleanup.py          — показать, что можно удалить
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import altron as A  # noqa: E402

HOME = Path.home()
SCAN = A.ROOT / "cache" / "cleanup.json"
NEVER = [Path("/Volumes"), HOME / "Documents", HOME / "Pictures", HOME / "Library" / "Mobile Documents",
         HOME / "Library" / "CloudStorage", HOME / "Library" / "Photos", A.ROOT]
GB = 2 ** 30


def in_icloud(d: Path) -> bool:
    """Папка синхронизируется с iCloud Drive (Рабочий стол и Документы в iCloud)."""
    r = subprocess.run(["xattr", str(d)], capture_output=True, text=True)
    return "com.apple.file-provider-domain-id" in r.stdout or "fileprovider" in r.stdout


for _d in (HOME / "Desktop", HOME / "Downloads"):
    if _d.exists() and in_icloud(_d):
        NEVER.append(_d)
DATALESS = 0x40000000   # файл в iCloud, на диске его нет: читать нельзя (запустит загрузку)


def local(p: Path) -> bool:
    try:
        return not (p.lstat().st_flags & DATALESS)
    except OSError:
        return False


def protected(p: Path) -> bool:
    p = p.resolve() if p.exists() else p
    return any(p == n or n in p.parents for n in NEVER) or p.suffix == ".photoslibrary" \
        or any(x.suffix == ".photoslibrary" for x in p.parents)


def size_of(p: Path) -> int:
    if p.is_file() or p.is_symlink():
        return p.lstat().st_size if local(p) else 0
    total = 0
    for root, _, files in os.walk(p, onerror=lambda e: None):
        for f in files:
            try:
                st = os.lstat(os.path.join(root, f))
                if not st.st_flags & DATALESS:
                    total += st.st_size
            except OSError:
                pass
    return total


def human(n: int) -> str:
    return f"{n / GB:.1f} ГБ" if n >= GB / 10 else f"{n / 2**20:.0f} МБ"


def _hash(p: Path) -> str:
    h = hashlib.sha1()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def scan() -> dict:
    items: list[dict] = []

    def add(kind: str, path: Path | str, size: int, note: str = "", action: str = "trash") -> None:
        if action == "trash" and protected(Path(path)):
            return
        items.append({"id": len(items), "kind": kind, "path": str(path), "size": size,
                      "note": note, "action": action})

    caches = HOME / "Library" / "Caches"
    if caches.exists():
        subs = [(size_of(p), p) for p in caches.iterdir() if p.is_dir()]
        for sz, p in sorted(subs, reverse=True)[:15]:
            if sz > 50 * 2**20:
                add("Кэш программ", p, sz, "программа создаст заново")
    old = time.time() - 30 * 86400
    dl = HOME / "Downloads"
    if dl.exists() and not protected(dl):
        for p in dl.iterdir():
            try:
                junk = p.suffix.lower() in (".dmg", ".pkg", ".zip", ".iso", ".rar", ".7z", ".mp4", ".mov", ".app")
                if not p.name.startswith(".") and p.stat().st_mtime < old and (junk or size_of(p) > 5 * 2**20):
                    add("Загрузки старше 30 дней", p, size_of(p), time.strftime("%d.%m.%Y", time.localtime(p.stat().st_mtime)))
            except OSError:
                pass
    # дубликаты в Загрузках и на Рабочем столе: одинаковый размер → одинаковый хэш
    by_size: dict[int, list[Path]] = {}
    for d in (dl, HOME / "Desktop"):
        if d.exists() and not protected(d):
            for p in d.rglob("*"):
                try:
                    if p.is_file() and not p.is_symlink() and local(p) and p.stat().st_size > 1 << 20:
                        by_size.setdefault(p.stat().st_size, []).append(p)
                except OSError:
                    pass
    for sz, group in by_size.items():
        if len(group) < 2:
            continue
        seen: dict[str, Path] = {}
        for p in sorted(group, key=lambda x: x.stat().st_mtime):
            try:
                h = _hash(p)
            except OSError:
                continue
            if h in seen:
                add("Дубликат", p, sz, f"копия {seen[h].name}")
            else:
                seen[h] = p
    # большие файлы (> 500 МБ) в домашней папке — через Spotlight, быстро
    out = subprocess.run(["mdfind", "-onlyin", str(HOME), "kMDItemFSSize > 500000000"],
                         capture_output=True, text=True, timeout=60).stdout.splitlines()
    listed = {i["path"] for i in items}
    for line in out:
        p = Path(line)
        inside = any(x.endswith((".app", ".framework", ".bundle", ".photoslibrary")) or x in
                     ("site-packages", "node_modules", "venv", ".venv", "Library", ".git") for x in p.parts)
        if p.is_file() and local(p) and str(p) not in listed and not protected(p) and not inside:
            add("Большой файл", p, p.stat().st_size, "проверьте, нужен ли")
    dd = HOME / "Library" / "Developer" / "Xcode" / "DerivedData"
    if dd.exists() and size_of(dd) > 100 * 2**20:
        add("Xcode DerivedData", dd, size_of(dd), "временные файлы сборки Xcode")
    try:
        rt = json.loads(subprocess.run(["xcrun", "simctl", "runtime", "list", "-j"], capture_output=True,
                                       text=True, timeout=60).stdout or "{}")
        for r in rt.values():
            if r.get("deletable"):
                add("Симулятор iOS", r["identifier"], int(r.get("sizeBytes", 0)),
                    f"iOS {r.get('version')} (последний раз {str(r.get('lastUsedAt', ''))[:10]}) — только после «да»",
                    action="runtime")
    except (OSError, ValueError, subprocess.TimeoutExpired):
        pass
    trash = HOME / ".Trash"
    trash_size = size_of(trash) if trash.exists() else 0
    data = {"time": time.time(), "items": items, "trash": trash_size,
            "total": sum(i["size"] for i in items)}
    SCAN.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    A.log("cleanup_scan", items=len(items), total=data["total"])
    return data


def summary(data: dict) -> str:
    groups: dict[str, list] = {}
    for i in data["items"]:
        groups.setdefault(i["kind"], []).append(i)
    parts = [f"{k}: {human(sum(x['size'] for x in v))} ({len(v)})" for k, v in
             sorted(groups.items(), key=lambda kv: -sum(x["size"] for x in kv[1]))]
    trash = f" В Корзине ещё {human(data['trash'])}." if data["trash"] > 50 * 2**20 else ""
    return (f"Можно освободить до {human(data['total'])}: " + "; ".join(parts) + "." + trash +
            " Выберите, что удалить, в мини-окне Альтрона. Удаляю только в Корзину.") if parts else \
        "Мусора почти нет, Mac чистый." + trash


def to_trash(path: str) -> bool:
    """В Корзину (можно вернуть). Без разрешения на управление Finder."""
    from Foundation import NSURL, NSFileManager
    ok, _, err = NSFileManager.defaultManager().trashItemAtURL_resultingItemURL_error_(
        NSURL.fileURLWithPath_(path), None, None)
    return bool(ok)


def delete(ids: list[int], confirm_runtime: bool = False) -> dict:
    """Удалить выбранное из последнего сканирования. Только пути из скана, только в Корзину."""
    data = json.loads(SCAN.read_text(encoding="utf-8"))
    if time.time() - data["time"] > 3600:
        return {"ok": False, "error": "Список устарел — просканируйте заново."}
    done, freed, errors = [], 0, []
    for i in data["items"]:
        if i["id"] not in ids:
            continue
        if i["action"] == "runtime":
            if not confirm_runtime:
                errors.append(f"{i['note']}: нужно подтверждение «да»")
                continue
            r = subprocess.run(["xcrun", "simctl", "runtime", "delete", i["path"]], capture_output=True, text=True)
            ok = r.returncode == 0
        else:
            p = Path(i["path"])
            ok = p.exists() and not protected(p) and to_trash(str(p))
        if ok:
            done.append(i["id"])
            freed += i["size"]
        else:
            errors.append(Path(i["path"]).name)
    A.log("cleanup_delete", ids=done, freed=freed, errors=errors[:5])
    return {"ok": True, "deleted": done, "freed": freed, "freed_text": human(freed), "errors": errors}


if __name__ == "__main__":
    d = scan()
    for i in sorted(d["items"], key=lambda x: -x["size"]):
        print(f"{i['id']:3}  {human(i['size']):>9}  {i['kind']:24} {i['path']}  {i['note']}")
    print("\n" + summary(d))
