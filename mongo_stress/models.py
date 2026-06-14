from __future__ import annotations
from dataclasses import dataclass, field
from datetime import datetime

@dataclass
class StressResult:
    workload: str
    uri: str
    clients: int
    duration_secs: int
    ops: int = 0
    errors: int = 0
    ops_per_sec: float = 0.0
    latency_avg_ms: float = 0.0
    latency_p95_ms: float = 0.0
    latency_p99_ms: float = 0.0
    timestamp: str = field(default_factory=lambda: datetime.utcnow().isoformat())

    def to_dict(self) -> dict:
        return {k: v for k, v in self.__dict__.items()}
