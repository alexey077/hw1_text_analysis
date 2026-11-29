"""Wait for the HTTP service to become ready; useful after docker run."""

import argparse
import json
import time
from urllib.error import URLError
from urllib.request import urlopen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8978/health")
    parser.add_argument("--timeout", type=float, default=30)
    args = parser.parse_args()
    deadline = time.monotonic() + args.timeout
    while time.monotonic() < deadline:
        try:
            with urlopen(args.url, timeout=1) as response:
                if response.status == 200 and json.load(response).get("status") == "healthy":
                    print("Service is ready")
                    return
        except (URLError, OSError, ValueError):
            pass
        time.sleep(0.1)
    raise SystemExit(f"Service was not ready within {args.timeout:g} seconds")


if __name__ == "__main__":
    main()
