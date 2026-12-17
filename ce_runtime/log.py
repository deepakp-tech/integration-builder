"""Structured connector logs: one JSON line per request. Never headers, tokens or record values."""

import json
import logging

log = logging.getLogger("ce_runtime")


def log_request(
    *,
    run_id: str,
    step: str,
    endpoint: str,
    status: int | None,
    records: int,
    retries: int,
    duration_ms: int,
) -> None:
    log.info(
        json.dumps(
            {
                "run_id": run_id,
                "step": step,
                "endpoint": endpoint,
                "status": status,
                "records": records,
                "retries": retries,
                "duration_ms": duration_ms,
            }
        )
    )
