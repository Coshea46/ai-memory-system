"""Synthetic test for local, network-isolated model inference."""

import argparse
import resource
import sys
import time
from collections import defaultdict
from contextlib import contextmanager
from pathlib import Path

from . import Processor
from .records import Span


def _offline(event, args):
    if event.startswith("socket."):
        raise PermissionError("Network disabled for Mail smoke test")


class TimedProcessor(Processor):
    """Measure the real pipeline only in the synthetic smoke commands."""

    def __init__(self, qwen, presidio):
        self.seconds = defaultdict(float)
        self.detector = presidio
        super().__init__(qwen, self._detect)

    @contextmanager
    def measure(self, stage):
        start = time.monotonic()
        try:
            yield
        finally:
            self.seconds[stage] += time.monotonic() - start

    def process(self, raw):
        self.parse_start = time.monotonic()
        return super().process(raw)

    def ingest(self, document):
        self.seconds["parse"] += time.monotonic() - self.parse_start
        return super().ingest(document)

    def _detect(self, text):
        with self.measure("presidio"):
            return self.detector(text)

    def _ask(self, task, sources):
        stage = {
            "select": "selection",
            "summary": "summary",
            "sensitivity": "source_sensitivity",
        }[task]
        if task == "sensitivity" and sources[0].kind == "summary_statement":
            stage = "summary_sensitivity"
        with self.measure(stage):
            return super()._ask(task, sources)

    def report(self):
        print(
            " ".join(f"{stage}_s={value:.3f}" for stage, value in self.seconds.items())
        )


def check_presidio(presidio):
    text = (
        "Hi Alice,\n\nDavid Chen will lead the workshop. "
        "Please send your questions to Sarah Mitchell.\n\nThanks,\nRobert Jones"
    )
    nlp = presidio.engine.nlp_engine.nlp["en"]
    if "transformer" not in nlp.pipe_names or nlp(text)._.trf_data is None:
        raise SystemExit("spaCy transformer inactive")
    # Check PERSON before mapping. Organisations also map to Mail's name category.
    matches = presidio.engine.analyze(text=text, language="en")
    people = {(m.start, m.end) for m in matches if m.entity_type == "PERSON"}
    expected = {
        (text.index(name), text.index(name) + len(name))
        for name in ("Alice", "David Chen", "Sarah Mitchell", "Robert Jones")
    }
    if people != expected:
        raise SystemExit("Incorrect Presidio PERSON spans")
    hits = presidio("Contact synthetic@example.org for more information.")
    if Span(8, 29, "email", "presidio") not in hits:
        raise SystemExit("Presidio email check failed")
    print("Presidio OK, transformer active, exact PERSON and email spans", flush=True)


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("directory", type=Path)
    models = args.parse_args().directory
    sys.addaudithook(_offline)
    started = time.monotonic()
    worker = TimedProcessor.load(models)
    check_presidio(worker.detector)
    ready = time.monotonic()
    result = worker.process(
        b"Subject: Programming\r\nContent-Type: text/plain; charset=utf-8\r\n\r\n"
        b"The workshop starts at noon. Please bring a raincoat."
    )
    observed = {s.kind for s in result.segments}
    if not {"body_excerpt", "summary_statement"} <= observed:
        raise SystemExit("Qwen self-test failed to ground passage or summary")
    print("Local Qwen3.5 OK, thinking only for source and summary sensitivity")
    worker.report()
    print(
        f"load_and_check_s={ready - started:.2f} process_s={time.monotonic() - ready:.2f} "
        f"max_rss_KiB={resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}"
    )


if __name__ == "__main__":
    main()
