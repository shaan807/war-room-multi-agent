import json
import os
import threading
from datetime import datetime, timezone
from typing import Any, Dict, Optional


class TraceLogger:
    """
    JSONL trace writer with sequential numbering, execution group labels,
    and a human-readable console format for at-a-glance pipeline review.

    Console format:
      seq | group    | component                        | event            key=value ...
    """

    def __init__(self, run_id: str, trace_dir: str) -> None:
        self.run_id = run_id
        self.trace_path = os.path.join(trace_dir, f"trace_{run_id}.jsonl")
        self._seq = 0
        self._lock = threading.Lock()  # safe for parallel agent threads

    def _next_seq(self) -> int:
        with self._lock:
            self._seq += 1
            return self._seq

    def log(
        self,
        component: str,
        event: str,
        payload: Dict[str, Any],
        group: Optional[str] = None,
    ) -> None:
        seq = self._next_seq()
        entry: Dict[str, Any] = {
            "seq": seq,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "run_id": self.run_id,
            "group": group or "PIPELINE",
            "component": component,
            "event": event,
            "payload": payload,
        }

        # Console: compact key=value suffix, skip empty/None values
        kv = "  ".join(
            f"{k}={v}"
            for k, v in payload.items()
            if v not in (None, [], {}, "")
        )
        suffix = f"  {kv}" if kv else ""
        print(
            f"  {seq:03d} | {entry['group']:<8} | {component:<32} | {event:<18}{suffix}"
        )

        with open(self.trace_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=True) + "\n")
