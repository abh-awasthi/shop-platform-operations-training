#!/usr/bin/env python3
"""Forward newline-delimited JSON logs from stdin to Splunk HEC."""

import json
import os
import ssl
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


def main() -> int:
    token = os.environ.get("SPLUNK_HEC_TOKEN")
    if not token:
        print("SPLUNK_HEC_TOKEN is required", file=sys.stderr)
        return 2

    hec_url = os.environ.get(
        "SPLUNK_HEC_URL",
        "https://127.0.0.1:8088/services/collector/event",
    )
    index = os.environ.get("SPLUNK_INDEX", "main")
    sourcetype = os.environ.get("SPLUNK_SOURCETYPE", "shop:orders")
    ssl_context = None
    if os.environ.get("SPLUNK_HEC_INSECURE_TLS") == "1":
        if urlsplit(hec_url).hostname not in {"127.0.0.1", "localhost", "::1"}:
            print(
                "SPLUNK_HEC_INSECURE_TLS=1 is only allowed for a localhost URL",
                file=sys.stderr,
            )
            return 2
        ssl_context = ssl._create_unverified_context()

    sent = 0

    for line_number, line in enumerate(sys.stdin, start=1):
        raw_event = line.strip()
        if not raw_event:
            continue

        try:
            event = json.loads(raw_event)
        except json.JSONDecodeError as exc:
            print(f"Invalid JSON on input line {line_number}: {exc}", file=sys.stderr)
            return 1

        payload = json.dumps(
            {
                "event": event,
                "index": index,
                "sourcetype": sourcetype,
            },
            separators=(",", ":"),
        ).encode("utf-8")
        request = Request(
            hec_url,
            data=payload,
            headers={
                "Authorization": f"Splunk {token}",
                "Content-Type": "application/json",
            },
            method="POST",
        )

        try:
            with urlopen(request, timeout=10, context=ssl_context) as response:
                result = json.loads(response.read())
        except HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            print(f"Splunk HEC returned HTTP {exc.code}: {detail}", file=sys.stderr)
            return 1
        except URLError as exc:
            print(f"Could not reach Splunk HEC at {hec_url}: {exc.reason}", file=sys.stderr)
            return 1

        if result.get("code") != 0:
            print(f"Splunk HEC rejected input: {result}", file=sys.stderr)
            return 1
        sent += 1

    print(f"Forwarded {sent} event(s) to Splunk HEC.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
