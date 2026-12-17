"""Parse, hash and index an OpenAPI 3.x / Swagger 2 document."""

import hashlib
import json
from dataclasses import dataclass
from typing import Any

import yaml

METHODS = ("get", "put", "post", "delete", "options", "head", "patch", "trace")


class SpecError(ValueError):
    """The bytes are not a usable OpenAPI document."""


def spec_hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def parse(data: bytes) -> dict[str, Any]:
    try:
        text = data.decode("utf-8-sig")
        try:
            doc = json.loads(text)
        except ValueError:
            doc = yaml.safe_load(text)
    except (UnicodeDecodeError, yaml.YAMLError, RecursionError) as e:
        raise SpecError(f"not JSON or YAML: {type(e).__name__}") from None
    if not isinstance(doc, dict) or not ({"openapi", "swagger"} & doc.keys()):
        raise SpecError("not an OpenAPI document")
    if not isinstance(doc.get("paths"), dict) or not doc["paths"]:
        raise SpecError("OpenAPI document has no paths")
    return doc


@dataclass(frozen=True)
class Operation:
    method: str
    path: str
    definition: dict[str, Any]


class SpecIndex:
    def __init__(self, doc: dict[str, Any]) -> None:
        self.doc = doc
        self.operations: dict[tuple[str, str], Operation] = {}
        for path, item in doc["paths"].items():
            item = self.deref(item)
            shared = item.get("parameters", [])
            for method in METHODS:
                if method not in item:
                    continue
                op = dict(item[method])
                own = [self.deref(p) for p in op.get("parameters", [])]
                names = {(p.get("name"), p.get("in")) for p in own}
                inherited = [self.deref(p) for p in shared]
                op["parameters"] = own + [
                    p for p in inherited if (p.get("name"), p.get("in")) not in names
                ]
                self.operations[(method.upper(), path)] = Operation(method.upper(), path, op)

    def deref(self, node: Any) -> Any:
        """Follow a local ``$ref`` chain; unknown or cyclic refs give ``{}``."""
        seen: set[str] = set()
        while isinstance(node, dict) and "$ref" in node:
            ref = node["$ref"]
            if ref in seen or not ref.startswith("#/"):
                return {}
            seen.add(ref)
            node = self.doc
            for part in ref[2:].split("/"):
                part = part.replace("~1", "/").replace("~0", "~")
                node = node.get(part, {}) if isinstance(node, dict) else {}
        return node

    def response_schema(self, op: Operation) -> dict[str, Any] | None:
        responses = op.definition.get("responses", {})
        ok = self.deref(responses.get("200", responses.get(200, {})))
        if "schema" in ok:  # Swagger 2
            return ok["schema"]
        return ok.get("content", {}).get("application/json", {}).get("schema")

    def security_schemes(self) -> dict[str, Any]:
        return (
            self.doc.get("components", {}).get("securitySchemes")
            or self.doc.get("securityDefinitions")
            or {}
        )
