"""Run the loopback research workspace with server-side local API keys."""

import argparse
import os
from pathlib import Path
import sys

import uvicorn
from pydantic import SecretStr, ValidationError

from app.core.config import Settings
from app.core.migrations import MigrationSafetyError, migration_settings
from app.main import create_app

_API_ENV_KEYS = (
    "HISSIYAT_GOOGLE_TRENDS_API_KEY",
    "HISSIYAT_GEMINI_API_KEY",
    "HISSIYAT_GEMINI_MODEL",
)


def _parse_dotenv_value(raw: str) -> str:
    val = raw.strip()
    if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
        return val[1:-1].strip()
    if " #" in val:
        val = val.split(" #", 1)[0].strip()
    return val


def _read_dotenv_keys(path: Path, keys: tuple[str, ...]) -> dict[str, str]:
    """Read ONLY the specified keys from a local .env file without invoking unrelated validators."""
    found: dict[str, str] = {}
    if not path.is_file():
        return found
    wanted = set(keys)
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError:
        return found
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        if stripped.startswith("export "):
            stripped = stripped[7:].strip()
        key, _, value = stripped.partition("=")
        name = key.strip()
        if name in wanted:
            parsed = _parse_dotenv_value(value)
            if parsed:
                found[name] = parsed
    return found


def load_local_api_config(env_file: Path | None = None) -> tuple[SecretStr | None, SecretStr | None, str]:
    """Load local-only API keys & model name from process env first, falling back to ignored backend/.env.

    Reading os.environ directly + targeted .env fallback ensures PowerShell $env:HISSIYAT_*
    variables are always inherited cleanly and cannot be wiped by unrelated Settings errors.
    """
    target_env = env_file if env_file is not None else (Path(__file__).resolve().parents[1] / ".env")
    dotenv_values = _read_dotenv_keys(target_env, _API_ENV_KEYS)

    def pick(name: str) -> str:
        from_env = (os.environ.get(name) or "").strip()
        if from_env:
            return from_env
        return (dotenv_values.get(name) or "").strip()

    trends_raw = pick("HISSIYAT_GOOGLE_TRENDS_API_KEY")
    gemini_raw = pick("HISSIYAT_GEMINI_API_KEY")
    gemini_model = pick("HISSIYAT_GEMINI_MODEL") or "gemini-2.5-flash"
    return (
        SecretStr(trends_raw) if trends_raw else None,
        SecretStr(gemini_raw) if gemini_raw else None,
        gemini_model,
    )


def load_local_trends_key() -> SecretStr | None:
    """Load HISSIYAT_GOOGLE_TRENDS_API_KEY from server env or ignored backend/.env."""
    return load_local_api_config()[0]


def _disable_windows_quickedit() -> None:
    """Prevent Windows Console QuickEdit mouse selection from freezing stdout/event-loop threads."""
    if os.name != "nt" or not getattr(sys.stdin, "isatty", lambda: False)():
        return
    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetStdHandle(-10)  # STD_INPUT_HANDLE
        mode = ctypes.c_uint32()
        if handle and kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            # Clear ENABLE_QUICK_EDIT_MODE (0x0040) and set ENABLE_EXTENDED_FLAGS (0x0080)
            new_mode = (mode.value & ~0x0040) | 0x0080
            kernel32.SetConsoleMode(handle, new_mode)
    except Exception:
        pass


def main() -> None:
    _disable_windows_quickedit()
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--model-port", type=int, default=8091)
    parser.add_argument("--without-model", action="store_true")
    parser.add_argument("--nlp-engine", choices=("auto", "hybrid_gpu", "lexical"), default=None)
    parser.add_argument("--persistent-history", action="store_true")
    parser.add_argument("--minilm", type=Path)
    parser.add_argument("--workspace-root", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535:
        parser.error("Invalid workspace backend port.")
    if args.workspace_root is not None and args.workspace_root.resolve() != Path(__file__).resolve().parents[2]:
        parser.error("The launcher checkout does not match the workspace module.")
    try:
        database = migration_settings("development") if args.persistent_history else None
    except (MigrationSafetyError, ValidationError, OSError):
        # Keep ordinary local research available without accepting another
        # database target or exposing configuration values.
        database = None
        print("Saved history is unavailable because the local database configuration could not be verified.", file=sys.stderr)
    trends_key, gemini_key, gemini_model = load_local_api_config()
    env_nlp = (os.environ.get("HISSIYAT_NLP_ENGINE") or "").strip().lower()
    if args.nlp_engine:
        resolved_nlp_engine = args.nlp_engine
    elif env_nlp in ("auto", "hybrid_gpu", "lexical"):
        resolved_nlp_engine = env_nlp
    else:
        resolved_nlp_engine = "lexical" if args.without_model else "hybrid_gpu"
    settings = Settings(
        _env_file=None, environment="development", local_research="1", local_interpretation="1",
        local_text_analysis="1", local_interpretation_port=args.model_port, local_analysis_model_dir=args.minilm,
        local_interpretation_model_disabled=args.without_model,
        nlp_engine=resolved_nlp_engine,
        workspace_persistence=args.persistent_history, database_host="127.0.0.1", database_port=55432,
        database_name=database.database_name if database else None,
        database_user=database.database_user if database else None,
        database_password=database.database_password if database else None,
        google_trends_api_key=trends_key,
        gemini_api_key=gemini_key,
        gemini_model=gemini_model,
        google_trends_approved_request=None, google_trends_summary_contract=None,
        civil_approved_request=None, lemmy_approved_request=None,
        wikimedia_approved_request=None, bluesky_approved_request=None, local_polis_directory=None,
    )
    uvicorn.run(
        create_app(settings),
        host="127.0.0.1",
        port=args.port,
        proxy_headers=False,
        access_log=False,
        log_level="warning",
        timeout_keep_alive=5,
        timeout_graceful_shutdown=3,
    )


if __name__ == "__main__":
    main()
