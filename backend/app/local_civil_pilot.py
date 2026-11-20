"""One approved acquisition, then an isolated loopback B4B workspace."""

import argparse
import csv
from getpass import getpass
import json
import re
import sys

import uvicorn

from app.core.civil_comments import download_archive
from app.core.civil_text_pilot import prepare_civil_text_pilot
from app.core.config import Settings
from app.core.research import ResearchError
from app.main import create_app


def loopback_only(event, args):
    if event not in {"socket.getaddrinfo", "socket.connect", "socket.sendto"}:
        return
    address = args[0] if event == "socket.getaddrinfo" else args[1]
    host = address[0] if isinstance(address, tuple) else address
    if host not in {"localhost", "127.0.0.1", "::1", None}:
        raise RuntimeError("non_loopback_denied")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--authorized-retrieval", action="store_true")
    args = parser.parse_args()
    if not args.authorized_retrieval or not 1024 <= args.port <= 65535:
        parser.error("Explicit retrieval approval and a valid loopback port are required.")
    code = getpass("Local one-use corpus code: ") if sys.stdin.isatty() else sys.stdin.readline(50).strip()
    if not re.fullmatch(r"[a-f0-9]{48}", code):
        parser.error("Invalid local corpus code.")
    try:
        archive = download_archive()
    except ResearchError as error:
        print(json.dumps({"status": "stopped", "code": error.code, "http_status": error.upstream_status}), flush=True)
        return 1
    sys.addaudithook(loopback_only)
    try:
        pilot = prepare_civil_text_pilot(archive)
    except (OSError, ValueError, EOFError, csv.Error):
        print(json.dumps({"status": "stopped", "code": "civil_pilot_invalid_sample"}), flush=True)
        return 2
    finally:
        del archive
    settings = Settings(
        _env_file=None, environment="development", local_research="1", local_interpretation="1",
        local_interpretation_model_disabled=True, local_text_analysis="0", local_analysis_model_dir=None,
        database_name=None, database_user=None, database_password=None, google_trends_api_key=None,
        google_trends_approved_request=None, google_trends_summary_contract=None,
        civil_approved_request=None, lemmy_approved_request=None,
        wikimedia_approved_request=None, bluesky_approved_request=None, local_polis_directory=None,
    )
    application = create_app(settings, workspace_civil_pilot=(pilot, code))
    del pilot, code
    print(json.dumps({"status": "civil_pilot_prepared"}), flush=True)
    uvicorn.run(application, host="127.0.0.1", port=args.port, proxy_headers=False, access_log=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
