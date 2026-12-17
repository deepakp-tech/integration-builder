"""Read counters for a running test: pages and records per entity, taken from each response as it
arrives. Counts only; no record values are kept."""

from collections.abc import Callable
from typing import Any
from urllib.parse import unquote

from ce_runtime.client import Client
from ce_runtime.jsonpath import find
from harness.assertions import step_for


class _Seen:
    def __init__(self, path: str, query: str) -> None:
        self.path, self.query = path, query


def watch_reads(
    client: Client, profile: dict[str, Any], publish: Callable[[list[dict[str, Any]]], None]
) -> None:
    """Wrap ``client.get`` so ``publish`` receives the counters after every response. An entity
    with no successful page has ``records`` None: unknown, never 0."""
    reads: dict[str, dict[str, Any]] = {}
    send = client.get

    def get(url: str, params: dict[str, Any] | None = None):
        response = send(url, params=params)
        sent = response.request.url
        step = step_for(profile, _Seen(unquote(sent.path), sent.query.decode()))
        if step is None or step["bind_as"]:
            return response
        label = step["id"].replace("_", " ").capitalize()
        entry = reads.setdefault(
            step["id"], {"entity": step["id"], "label": label, "pages": 0, "records": None}
        )
        if response.status_code == 200:
            try:
                found = len(find(response.json(), step["extract"]))
            except ValueError:  # not JSON: the run itself reports it
                return response
            entry["pages"] += 1
            entry["records"] = (entry["records"] or 0) + found
        publish(list(reads.values()))
        return response

    client.get = get  # type: ignore[method-assign]
