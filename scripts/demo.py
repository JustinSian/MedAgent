"""Run the workbench on loopback, optionally reading an explicit MED_* file."""

import argparse
import os
import sys
from pathlib import Path

import uvicorn
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def configure(path):
    for name in tuple(os.environ):
        if name.startswith("MED_"):
            del os.environ[name]
    if path:
        if not path.is_file():
            raise SystemExit("Cannot open configuration file.")
        values = dotenv_values(path, interpolate=False, encoding="utf-8-sig")
        os.environ.update(
            {k: v for k, v in values.items() if k.startswith("MED_") and v is not None}
        )
    os.environ.setdefault("MED_MODE", "demo")
    os.environ.setdefault("MED_DB", f"runtime/{os.environ['MED_MODE']}.sqlite3")
    os.environ["LANGSMITH_TRACING"] = "false"
    os.environ["LANGCHAIN_TRACING_V2"] = "false"


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--env-file", type=Path, help="Read settings only from this file")
    cli.add_argument("--port", type=int, default=8096)
    cli.add_argument(
        "--check", action="store_true", help="Validate settings without making model calls"
    )
    args = cli.parse_args()
    configure(args.env_file)
    os.chdir(ROOT)
    from app.desk import models, server

    server.check_settings()
    profiles, default = models.catalog()
    print(
        "Mode:", os.environ["MED_MODE"], "| Default:", default, "| Profiles:", ", ".join(profiles)
    )
    if not args.check:
        uvicorn.run(server.app, host="127.0.0.1", port=args.port, access_log=False)


if __name__ == "__main__":
    main()
