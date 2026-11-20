"""Run the loopback research workspace with no provider permits or database."""

import argparse
from pathlib import Path

import uvicorn

from app.core.config import Settings
from app.main import create_app


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--model-port", type=int, default=8091)
    parser.add_argument("--without-model", action="store_true")
    parser.add_argument("--minilm", type=Path)
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535:
        parser.error("Invalid workspace backend port.")
    settings = Settings(
        _env_file=None, environment="development", local_research="1", local_interpretation="1",
        local_text_analysis="1", local_interpretation_port=args.model_port, local_analysis_model_dir=args.minilm,
        local_interpretation_model_disabled=args.without_model,
        database_name=None, database_user=None, database_password=None, google_trends_api_key=None,
        google_trends_approved_request=None, google_trends_summary_contract=None,
        civil_approved_request=None, lemmy_approved_request=None,
        wikimedia_approved_request=None, bluesky_approved_request=None, local_polis_directory=None,
    )
    uvicorn.run(create_app(settings), host="127.0.0.1", port=args.port, proxy_headers=False, access_log=False)


if __name__ == "__main__":
    main()
