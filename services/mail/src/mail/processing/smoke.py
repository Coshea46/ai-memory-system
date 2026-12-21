"""Synthetic test for local, network-isolated model inference."""

import argparse
import resource
import sys
import time
from pathlib import Path

from . import Processor


def _offline(event, args):
    if event.startswith("socket."):
        raise PermissionError("Network disabled for Mail smoke test")


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("directory", type=Path)
    models = args.parse_args().directory
    sys.addaudithook(_offline)
    started = time.monotonic()
    worker = Processor.load(models)
    hits = worker.presidio("Contact synthetic@example.org for more information.")
    if not any(s.category == "email" and s.detector == "presidio" for s in hits):
        raise SystemExit("Presidio self-test failed")
    print("Presidio OK", flush=True)
    ready = time.monotonic()
    result = worker.process(
        b"Subject: Programming\r\nContent-Type: text/plain; charset=utf-8\r\n\r\n"
        b"The workshop starts at noon. Please bring a raincoat."
    )
    observed = {s.kind for s in result.segments}
    if not {"body_excerpt", "summary_statement"} <= observed:
        raise SystemExit("Qwen self-test failed to ground passage or summary")
    print("Local Qwen OK, exact evidence and separate summary scan")
    print(
        f"load_and_check_s={ready - started:.2f} process_s={time.monotonic() - ready:.2f} "
        f"max_rss_KiB={resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}"
    )


if __name__ == "__main__":
    main()
