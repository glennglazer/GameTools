"""GameTools — entry point.

Locates data files for all franchises (TES + DA), starts the FastAPI server
on a free port, and opens the default browser to the chat interface.
"""
import logging
import os
import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path


# ── Startup error log ─────────────────────────────────────────────────────────
# Written to:
#   Windows : %APPDATA%\GameTools\startup.log
#   macOS   : ~/Library/Logs/GameTools/startup.log
#   Linux   : ~/.local/share/GameTools/startup.log

def _log_dir() -> Path:
    if sys.platform == 'win32':
        base = Path(os.environ.get('APPDATA', Path.home()))
    elif sys.platform == 'darwin':
        base = Path.home() / 'Library' / 'Logs'
    else:
        base = Path.home() / '.local' / 'share'
    return base / 'GameTools'


def _write_startup_log(content: str) -> None:
    """Append a timestamped entry to the startup log.  Never raises."""
    try:
        import datetime
        log_path = _log_dir() / 'startup.log'
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with open(log_path, 'a', encoding='utf-8') as f:
            f.write(f"\n{'='*60}\n{datetime.datetime.now().isoformat()}\n{content}\n")
    except Exception:
        pass


class _TruncateAnthropicFilter(logging.Filter):
    """Mask the huge system-prompt payload in anthropic._base_client DEBUG lines."""

    def filter(self, record: logging.LogRecord) -> bool:  # noqa: A003
        if record.name != 'anthropic._base_client':
            return True
        msg = record.getMessage()
        idx = msg.find("'system'")
        if idx != -1:
            record.msg  = msg[:idx] + "'system': <truncated>}"
            record.args = ()
        return True


def _install_log_file_handler() -> None:
    """Attach a FileHandler to the root logger.  Never raises."""
    try:
        import datetime
        log_path = _log_dir() / 'startup.log'
        log_path.parent.mkdir(parents=True, exist_ok=True)
        fh = logging.FileHandler(log_path, mode='a', encoding='utf-8')
        fh.setLevel(logging.DEBUG)
        fh.setFormatter(logging.Formatter(
            '%(asctime)s %(levelname)-8s %(name)s: %(message)s'
        ))
        fh.addFilter(_TruncateAnthropicFilter())
        root = logging.getLogger()
        root.addHandler(fh)
        root.setLevel(logging.DEBUG)
    except Exception:
        pass


def _step(msg: str) -> None:
    import datetime
    line = f"[{datetime.datetime.now().strftime('%H:%M:%S.%f')[:-3]}] {msg}"
    print(line, flush=True)
    _write_startup_log(msg)


# ── Executable-directory detection ────────────────────────────────────────────

def _exe_dir() -> Path:
    compiled = getattr(sys.modules.get('__main__', None), '__compiled__', False)
    if compiled:
        return Path(sys.argv[0]).resolve().parent
    return Path(__file__).resolve().parent


def _find_ui_dir() -> Path:
    return _exe_dir() / "ui"


def _repo_root() -> Path:
    """In source mode: two parents up from executables/src/ → repo root."""
    return _exe_dir().parent.parent


def _find_tes_rag_dir() -> Path:
    here = _exe_dir()
    compiled = here / "rag" / "tes"
    if compiled.is_dir():
        return compiled
    source = _repo_root() / "TES" / "mcp"
    if source.is_dir():
        return source
    return compiled


def _find_da_rag_dir() -> Path:
    here = _exe_dir()
    compiled = here / "rag" / "da"
    if compiled.is_dir():
        return compiled
    source = _repo_root() / "DA" / "mcp"
    if source.is_dir():
        return source
    return compiled


def _find_tes_db() -> Path:
    here = _exe_dir()
    compiled = here / "data" / "tes" / "gametools.sqlite3"
    if compiled.exists():
        return compiled
    source = _repo_root() / "TES" / "database" / "gametools.sqlite3"
    if source.exists():
        return source
    return compiled


def _find_da_db() -> Path:
    here = _exe_dir()
    compiled = here / "data" / "da" / "gametools.sqlite3"
    if compiled.exists():
        return compiled
    source = _repo_root() / "DA" / "database" / "gametools.sqlite3"
    if source.exists():
        return source
    return compiled


def _find_awk_db() -> Path:
    here = _exe_dir()
    compiled = here / "data" / "awakening" / "gametools.sqlite3"
    if compiled.exists():
        return compiled
    source = _repo_root() / "DA" / "Awakening" / "database" / "gametools.sqlite3"
    if source.exists():
        return source
    return compiled


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


def _open_browser_when_ready(url: str, timeout: float = 30.0) -> None:
    import urllib.request
    import urllib.error

    status_url = f"{url}/api/status"
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            urllib.request.urlopen(status_url, timeout=1)
            break
        except urllib.error.HTTPError:
            break
        except (urllib.error.URLError, OSError):
            time.sleep(0.25)

    webbrowser.open(url)


def main() -> None:
    import multiprocessing
    multiprocessing.freeze_support()

    _install_log_file_handler()
    _step("Step 1: freeze_support + logging configured")

    import uvicorn
    _step("Step 2: uvicorn imported")

    import server
    _step("Step 3: server module imported")

    # Locate all data files
    ui_dir     = _find_ui_dir()
    tes_rag    = _find_tes_rag_dir()
    da_rag     = _find_da_rag_dir()
    tes_db     = _find_tes_db()
    da_db      = _find_da_db()
    awk_db     = _find_awk_db()

    _step(
        f"Step 4: paths resolved\n"
        f"  exe_dir  : {_exe_dir()}\n"
        f"  ui_dir   : {ui_dir}  exists={ui_dir.is_dir()}\n"
        f"  tes_rag  : {tes_rag}  exists={tes_rag.is_dir()}\n"
        f"  da_rag   : {da_rag}  exists={da_rag.is_dir()}\n"
        f"  tes_db   : {tes_db}  exists={tes_db.exists()}\n"
        f"  da_db    : {da_db}  exists={da_db.exists()}\n"
        f"  awk_db   : {awk_db}  exists={awk_db.exists()}\n"
        f"  pid      : {os.getpid()}"
    )

    if not ui_dir.is_dir():
        msg = f"ERROR: UI directory not found at {ui_dir}"
        print(msg, flush=True)
        _write_startup_log(msg)
        sys.exit(1)

    _step("Step 5: calling server.configure()...")
    server.configure(
        ui_dir=ui_dir,
        tes_db=tes_db,
        da_db=da_db,
        awk_db=awk_db,
        rag_dirs=[tes_rag, da_rag],
    )
    _step("Step 6: server.configure() complete")

    port = _free_port()
    url  = f"http://127.0.0.1:{port}"
    _step(f"Step 7: free port acquired → {url}")

    for label, path in [("TES DB", tes_db), ("DA DB", da_db), ("Awakening DB", awk_db)]:
        if not path.exists():
            print(f"WARNING: {label} not found at {path}.", file=sys.stderr, flush=True)

    threading.Thread(
        target=_open_browser_when_ready,
        args=(url,),
        daemon=True,
    ).start()
    _step("Step 8: browser watcher thread started")

    _step("Step 9: starting uvicorn server...")
    config    = uvicorn.Config(
        server.app,
        host="127.0.0.1",
        port=port,
        log_level="warning",
        http="h11",
        ws="none",
    )
    uv_server = uvicorn.Server(config)
    server.set_server_instance(uv_server)
    uv_server.run()
    _step("Step 10: uvicorn stopped")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        import traceback
        tb = traceback.format_exc()
        _write_startup_log("FATAL ERROR:\n" + tb)
        print("FATAL ERROR:", tb, file=sys.stderr, flush=True)
        raise
