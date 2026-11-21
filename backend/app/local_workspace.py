"""Run the loopback research workspace with no provider permits."""

import argparse
from pathlib import Path
import sys

import uvicorn
from pydantic import ValidationError

from app.core.config import Settings
from app.core.migrations import MigrationSafetyError, migration_settings
from app.main import create_app


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--model-port", type=int, default=8091)
    parser.add_argument("--without-model", action="store_true")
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
    settings = Settings(
        _env_file=None, environment="development", local_research="1", local_interpretation="1",
        local_text_analysis="1", local_interpretation_port=args.model_port, local_analysis_model_dir=args.minilm,
        local_interpretation_model_disabled=args.without_model,
        workspace_persistence=args.persistent_history, database_host="127.0.0.1", database_port=55432,
        database_name=database.database_name if database else None,
        database_user=database.database_user if database else None,
        database_password=database.database_password if database else None, google_trends_api_key=None,
        google_trends_approved_request=None, google_trends_summary_contract=None,
        civil_approved_request=None, lemmy_approved_request=None,
        wikimedia_approved_request=None, bluesky_approved_request=None, local_polis_directory=None,
    )
    uvicorn.run(create_app(settings), host="127.0.0.1", port=args.port, proxy_headers=False, access_log=False)


if __name__ == "__main__":
    main()
