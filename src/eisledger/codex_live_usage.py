"""Durable metadata-only counters while private native transcripts are temporary."""
import json
import os
from pathlib import Path
import tempfile
import threading
import time

from .codex_usage import rollout_summary


class LiveUsageMonitor:
    def __init__(self, home, job, interval=5):
        self.home, self.job = Path(home), Path(job)
        self.interval = interval
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True, name='codex-usage-counters')
        self._last = None

    def snapshot(self):
        try:
            counters = rollout_summary(self.home.glob('sessions/**/*.jsonl'), tolerate_partial=True)
            if counters['usage_observed'] or self._last is None:
                self._last = counters
            value = {**self._last, 'usage_complete': False, 'observed_at': time.time(),
                'observation_boundary': 'Completed native counter records; an in-progress model response may be uncounted.',
                'completion_source': 'workflow_and_cli_events', 'counter_extraction_failed': False}
        except (OSError, ValueError, TypeError):
            value = {**(self._last or {'usage_observed': False}), 'usage_complete': False,
                     'observed_at': time.time(), 'counter_extraction_failed': True}
        # Atomic replacement of a private metadata file; never persist auth,
        # arguments, output, source content or a resumable native session.
        fd, name = tempfile.mkstemp(prefix='.usage-', dir=self.job)
        try:
            with os.fdopen(fd, 'w') as stream:
                json.dump(value, stream, separators=(',', ':'))
                stream.write('\n'); stream.flush(); os.fsync(stream.fileno())
            os.replace(name, self.job / 'codex-live-usage.json')
        finally:
            if os.path.exists(name):
                os.unlink(name)
        return value

    def _run(self):
        while not self._stop.wait(self.interval):
            try:
                self.snapshot()
            except OSError:
                # Telemetry cannot change accounting execution or retries.
                pass

    def start(self):
        self.snapshot()
        self._thread.start()
        return self

    def stop(self):
        self._stop.set()
        self._thread.join()
        try:
            self.snapshot()
        except OSError:
            pass
