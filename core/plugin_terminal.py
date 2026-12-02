"""Altron's private installer terminal for explicitly selected Python MCP repos.

Commands are argv arrays (never shell strings), run in each plugin's own venv,
with a sanitized environment and a macOS sandbox that blocks reads of Altron's
config/memory and writes outside the plugin directory.
"""
from __future__ import annotations

import os
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLUGIN_ROOT = ROOT / "plugins" / "installed"


def _profile(plugin_dir: Path) -> Path:
    plugin_dir = plugin_dir.resolve()
    python_root = Path(sys.executable).resolve().parent.parent
    profile = plugin_dir / ".terminal.sb"
    private_paths = {str((ROOT / "config").resolve()), str((ROOT / "memory").resolve())}
    private_rules = "\n".join(f'(deny file-read* (subpath "{p}"))' for p in private_paths)
    profile.write_text(
        '(version 1)\n(allow default)\n'
        f'(deny file-write* (require-not (require-any (subpath "{plugin_dir}") '
        '(subpath "/dev/null") (subpath "/dev/fd") (subpath "/tmp"))))\n'
        f'{private_rules}\n'
        f'(deny file-read* (require-all (subpath "{Path.home()}") '
        f'(require-not (require-any (subpath "{plugin_dir}") (subpath "{python_root}")))) )\n',
        encoding="utf-8")
    os.chmod(profile, 0o600)
    return profile


def _run(argv: list[str], cwd: Path, plugin_dir: Path, timeout: int) -> tuple[int, str]:
    if not argv or not all(isinstance(x, str) and "\x00" not in x for x in argv):
        raise ValueError("Invalid terminal arguments")
    cwd = cwd.resolve()
    cwd.relative_to(plugin_dir.resolve())
    env = {
        "HOME": str(plugin_dir / ".home"),
        "PATH": os.pathsep.join((str(plugin_dir / ".venv" / "bin"), "/usr/bin", "/bin")),
        "TMPDIR": str(plugin_dir / ".tmp"),
        "PIP_CACHE_DIR": str(plugin_dir / ".pip-cache"),
        "PIP_DISABLE_PIP_VERSION_CHECK": "1",
        "PIP_NO_INPUT": "1",
        "PYTHONNOUSERSITE": "1",
        "PYTHONIOENCODING": "utf-8",
        "LANG": "en_US.UTF-8",
    }
    for name in (".home", ".tmp", ".pip-cache"):
        (plugin_dir / name).mkdir(mode=0o700, parents=True, exist_ok=True)
    profile = _profile(plugin_dir)
    cmd = ["/usr/bin/sandbox-exec", "-f", str(profile), *argv]
    p = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True,
                       timeout=timeout, check=False)
    out = ((p.stdout or "") + ("\n" + p.stderr if p.stderr else "")).strip()
    return p.returncode, out[-6000:]


def install_python_mcp(repo: str, source: Path) -> dict:
    """Install a selected Python MCP with a declared or conventional entry point."""
    source = source.resolve()
    stage_root = (ROOT / "plugins" / "staging").resolve()
    source.relative_to(stage_root)
    project_file = source / "pyproject.toml"
    requirements = source / "requirements.txt"
    entry = None
    entry_file = None
    install_kind = ""
    if project_file.is_file():
        data = tomllib.loads(project_file.read_text(encoding="utf-8"))
        scripts = ((data.get("project") or {}).get("scripts") or
                   (data.get("tool", {}).get("poetry") or {}).get("scripts") or {})
        if isinstance(scripts, dict) and scripts:
            preferred = [name for name in scripts if "mcp" in name.lower()]
            entry = preferred[0] if preferred else (next(iter(scripts)) if len(scripts) == 1 else None)
            if entry:
                install_kind = "project"
        if not entry:
            candidates = [source / name for name in ("server.py", "main.py", "app.py") if (source / name).is_file()]
            if len(candidates) == 1:
                entry_file = candidates[0].name
                install_kind = "project-build" if project_file.is_file() else "requirements"
    elif requirements.is_file():
        candidates = [source / name for name in ("server.py", "main.py", "app.py") if (source / name).is_file()]
        if len(candidates) == 1:
            entry_file = candidates[0].name
            install_kind = "requirements"
    if install_kind == "":
        return {"ok": False, "error": "Не нашёл однозначный Python MCP entry point (pyproject script или единственный server.py/main.py/app.py). Исходники сохранены в staging."}
    if entry and not entry.replace("-", "_").replace("_", "").isalnum():
        return {"ok": False, "error": "Некорректное имя Python entry point. Репозиторий сохранён в staging."}
    slug = source.name
    dest = PLUGIN_ROOT / slug
    if dest.exists():
        return {"ok": False, "error": f"Папка {dest.relative_to(ROOT)} уже существует."}
    PLUGIN_ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    dest.mkdir(mode=0o700)
    # Copy reviewed source into the private plugin root; never modify staging.
    import shutil
    shutil.copytree(source, dest / "src", dirs_exist_ok=True, symlinks=False,
                    ignore=shutil.ignore_patterns(".git", ".venv", "node_modules", "__pycache__"))
    # The managed base Python is commonly installed as a symlink in Altron's
    # venv. macOS sandbox-exec refuses execvp on that symlink path, so copy the
    # interpreter into the per-plugin venv instead of creating another link.
    code, output = _run([str(Path(sys.executable).resolve()), "-m", "venv", "--copies",
                         str(dest / ".venv")], dest, dest, 120)
    if code:
        return {"ok": False, "error": f"Не создалась изолированная среда (код {code}): {output}"}
    py = str(dest / ".venv" / "bin" / "python")
    if install_kind in ("project", "project-build"):
        install_argv = [py, "-m", "pip", "install", "--disable-pip-version-check", "--no-input", "."]
    elif install_kind == "requirements":
        install_argv = [py, "-m", "pip", "install", "--disable-pip-version-check", "--no-input", "-r", "requirements.txt"]
    else:
        install_argv = []
    code, output = (0, "") if not install_argv else _run(install_argv, dest / "src", dest, 900)
    if code:
        return {"ok": False, "error": f"Зависимости не установились (код {code}). Исходники и среда оставлены в plugins/installed для проверки: {output}"}
    if entry_file:
        command_argv = [py, entry_file]
        command_name = entry_file
    else:
        command = dest / ".venv" / "bin" / entry
        if not command.is_file():
            return {"ok": False, "error": f"Пакет установился, но entry point {entry} не найден. Исходники оставлены для ручной проверки."}
        command_argv = [str(command)]
        command_name = entry
    import json
    config = {"repo": repo, "command": command_argv, "cwd": str(dest / "src"), "env": {}}
    (dest / "altron-mcp.json").write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")
    os.chmod(dest / "altron-mcp.json", 0o600)
    return {"ok": True, "path": dest.relative_to(ROOT).as_posix(), "command": command_name, "output": output}
