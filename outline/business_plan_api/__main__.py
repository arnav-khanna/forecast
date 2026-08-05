"""Command-line entry point for the local Business Plan API."""

import argparse
from pathlib import Path

from .app import create_server


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the local business-plan data acquisition API.")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8080, help="Bind port (default: 8080)")
    parser.add_argument("--data-dir", type=Path, default=Path("data"), help="Directory for local intake records")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535")
    server = create_server(args.host, args.port, args.data_dir)
    print("Business Plan API listening on http://{}:{} (records: {})".format(args.host, args.port, args.data_dir.resolve()))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
