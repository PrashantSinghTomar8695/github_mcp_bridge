from __future__ import annotations

import argparse
import sys
import threading
import time
import webbrowser

import uvicorn

from github_bridge.core.config import BridgeSettings

_LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}


def main() -> None:
    settings = BridgeSettings()
    parser = argparse.ArgumentParser(
        prog="github-bridge-web",
        description="Launch the local-first GitHub Bridge Telemetry Console web application.",
    )
    parser.add_argument("--host", default=settings.web_host, help="Bind host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=settings.web_port, help="Bind port (default: 8765)")
    parser.add_argument("--reload", action="store_true", help="Enable auto-reload for development")
    parser.add_argument("--open", dest="open_browser", action="store_true", help="Open browser automatically")
    parser.add_argument(
        "--allow-remote",
        action="store_true",
        help="Explicitly allow binding to a non-loopback interface (not recommended).",
    )
    args = parser.parse_args()

    if args.host not in _LOOPBACK_HOSTS and not args.allow_remote:
        print(
            f"ERROR: Refusing to bind to non-loopback host '{args.host}' without --allow-remote.\n"
            "This console has local Git, filesystem, and Playwright access. Keep it bound to 127.0.0.1.",
            file=sys.stderr,
        )
        sys.exit(2)

    if args.host not in _LOOPBACK_HOSTS:
        print(
            f"WARNING: Binding GitHub Bridge Web Console to '{args.host}'. "
            "Ensure strict network isolation!",
            file=sys.stderr,
        )

    url = f"http://{args.host}:{args.port}"
    print(f"GitHub Bridge Telemetry Console -> {url}")

    if args.open_browser:
        def _open() -> None:
            time.sleep(1.0)
            webbrowser.open(url)
        threading.Thread(target=_open, daemon=True).start()

    uvicorn.run(
        "github_bridge.web.app:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
        log_level="info",
    )


if __name__ == "__main__":
    main()
