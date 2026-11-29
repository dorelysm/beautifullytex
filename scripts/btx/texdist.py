"""Select the TeX distribution and probe it for \\DocumentMetadata support.

Order: BTX_TEXBIN (directory with lualatex/latexmk; relative paths are resolved
against the current directory), then the newest TeX Live found in the usual
places (this outranks PATH), then whatever is on PATH. The chosen directory is
only prepended to PATH in subprocess environments, never globally.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import signal
import subprocess
import tempfile
from pathlib import Path

EXE = ".exe" if os.name == "nt" else ""
PROBE_METADATA = {
    "accessible": r"\DocumentMetadata{lang=en-US,pdfversion=2.0,pdfstandard={ua-2,a-4f},tagging=on}",
    "archival": r"\DocumentMetadata{lang=en-US,pdfversion=1.7,pdfstandard=a-2b}",
}
PROBE_TIMEOUT = 180


def _has_tools(d: Path) -> bool:
    return all((d / (t + EXE)).is_file() for t in ("lualatex", "latexmk"))


def default_roots():
    return [Path.home() / "texlive", Path("/usr/local/texlive"), Path("/opt/texlive"), Path("C:/texlive")]


def _candidates(roots=None):
    """TeX Live bin dirs, newest year first."""
    out = []
    for root in (default_roots() if roots is None else roots):
        try:
            if not root.is_dir():
                continue
            for year in root.iterdir():
                if not (year.is_dir() and re.fullmatch(r"\d{4}", year.name)):
                    continue
                for b in (year / "bin").glob("*"):
                    if b.is_dir() and _has_tools(b):
                        out.append((int(year.name), b))
        except OSError:
            continue
    return [b for _, b in sorted(out, key=lambda t: (t[0], str(t[1])), reverse=True)]


def find_texbin():
    """Return (directory or None, source) where source is env | auto | path.

    Raises ValueError for an invalid BTX_TEXBIN."""
    env = os.environ.get("BTX_TEXBIN", "").strip()
    if env:
        d = Path(env).expanduser().resolve()
        if not _has_tools(d):
            raise ValueError(f"BTX_TEXBIN='{env}' (resolved to {d}) does not contain lualatex and latexmk")
        return d, "env"
    cands = _candidates()
    if cands:
        return cands[0], "auto"
    return None, "path"


def tool_env(texbin):
    env = dict(os.environ)
    if texbin:
        env["PATH"] = str(texbin) + os.pathsep + env.get("PATH", "")
    return env


def which(name: str, texbin=None):
    """Find an executable, looking in the chosen TeX bin first."""
    if texbin and (Path(texbin) / (name + EXE)).is_file():
        return str(Path(texbin) / (name + EXE))
    return shutil.which(name)


def describe(texbin) -> str:
    lua = which("lualatex", texbin)
    if not lua:
        return "no TeX distribution found"
    low = lua.lower().replace("\\", "/")
    if "texlive" in low:
        year = next((p for p in low.split("/") if re.fullmatch(r"\d{4}", p)), "")
        return f"TeX Live {year} ({Path(lua).parent})".replace("  ", " ")
    if "miktex" in low:
        return f"MiKTeX ({Path(lua).parent})"
    return f"TeX ({Path(lua).parent})"


def kill_tree(proc):
    """Kill a process and its children. Returns an error message if that failed, else None."""
    try:
        if os.name == "nt":
            r = subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)],
                               capture_output=True, text=True, timeout=30)
            if r.returncode not in (0, 128):  # 128: process already gone
                return f"taskkill failed for PID {proc.pid} (exit {r.returncode}): {(r.stderr or r.stdout).strip()[:120]}"
        else:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
    except Exception as e:  # noqa: BLE001
        try:
            proc.kill()
        except Exception:  # noqa: BLE001
            pass
        return f"could not kill process tree of PID {proc.pid}: {e}"
    return None


def popen_group_kwargs():
    return ({"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt"
            else {"start_new_session": True})


def _mtime(path) -> str:
    try:
        return f"{os.path.getmtime(path):.0f}"
    except (OSError, TypeError):
        return "0"


def _kpse(texbin, *args) -> str | None:
    exe = which("kpsewhich", texbin)
    if not exe:
        return None
    try:
        r = subprocess.run([exe, *args], capture_output=True, text=True, timeout=30, env=tool_env(texbin))
        return r.stdout.strip().splitlines()[0] if r.returncode == 0 and r.stdout.strip() else None
    except (subprocess.TimeoutExpired, OSError):
        return None


def probe_key(texbin, lua: str, mode: str) -> str:
    fmt = (_kpse(texbin, "-engine=luahbtex", "-format=fmt", "lualatex.fmt")
           or _kpse(texbin, "-progname=lualatex", "-format=fmt", "lualatex"))
    ltx = _kpse(texbin, "latex.ltx")
    return "|".join([lua, _mtime(lua), _mtime(fmt), _mtime(ltx), mode])


def _load_cache(cache_file: Path) -> dict:
    try:
        data = json.loads(Path(cache_file).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def probe_documentmetadata(texbin, mode: str, cache_file: Path):
    """True if \\DocumentMetadata for this compliance mode compiles.

    Results are cached by lualatex path, mtimes of lualatex, the lualatex format and
    latex.ltx. Only a definite compile result is cached; timeouts and OS errors are not."""
    lua = which("lualatex", texbin)
    if not lua or mode not in PROBE_METADATA:
        return False
    key = probe_key(texbin, lua, mode)
    cache = _load_cache(cache_file)
    if key in cache:
        return bool(cache[key])
    ok = False
    definite = True
    with tempfile.TemporaryDirectory(prefix="btx-probe-") as d:
        (Path(d) / "p.tex").write_text(
            PROBE_METADATA[mode] + "\n\\documentclass{article}\n\\begin{document}probe\\end{document}\n",
            encoding="utf-8")
        try:
            proc = subprocess.Popen([lua, "-interaction=nonstopmode", "-halt-on-error", "-no-shell-escape", "p.tex"],
                                    cwd=d, env=tool_env(texbin), stdin=subprocess.DEVNULL,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                    **popen_group_kwargs())
            try:
                proc.communicate(timeout=PROBE_TIMEOUT)
                ok = proc.returncode == 0 and (Path(d) / "p.pdf").is_file()
            except subprocess.TimeoutExpired:
                kill_tree(proc)
                try:
                    proc.communicate(timeout=15)
                except Exception:  # noqa: BLE001
                    pass
                definite = False
        except OSError:
            definite = False
    if definite:
        cache[key] = ok
        try:
            Path(cache_file).parent.mkdir(parents=True, exist_ok=True)
            Path(cache_file).write_text(json.dumps(cache), encoding="utf-8")
        except OSError:
            pass
    return ok
