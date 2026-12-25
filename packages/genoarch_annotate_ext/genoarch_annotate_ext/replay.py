"""Replay doubles for the demo and the tests. Nothing here talks to a network: every answer comes from SYNTHETIC data handed in.

`GraphqlReplayTransport` answers gnomAD-shaped GraphQL requests (the introspection query and one-variant queries) from a schema and a table of variants,
and can be told to
fail first (a list of HTTP statuses), so the rate and error paths are testable. `StaticWorker` is a validation worker (a destination of the egress door)
that answers from a
table. Both are plain test doubles and are marked as such: a real worker or transport is the caller's to supply.
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from genoarch_connectors.wire import Request, Response

ORIGIN = "replay:SYNTHETIC"
_JSON = (("content-type", "application/json"),)


class GraphqlReplayTransport:
    """`send(Request) -> Response`. `failures` is a list of `(status, retry_after_seconds_or_None)` served first, one per call."""

    def __init__(self, schema: Mapping[str, Any], variants: Mapping[str, Any], failures: Sequence[Tuple[int, Optional[int]]] = ()) -> None:
        self._schema, self._variants = dict(schema), dict(variants)
        self._failures = list(failures)
        self.requests: List[str] = []  # "introspection" or the variant id, in order

    def send(self, request: Request) -> Response:
        query = json.loads((request.body or b"{}").decode("utf-8")).get("query", "")
        if self._failures:
            status, retry_after = self._failures.pop(0)
            headers = _JSON + ((("retry-after", str(retry_after)),) if retry_after is not None else ())
            return Response(status, headers, b"{}", ORIGIN)
        if "__schema" in query:
            self.requests.append("introspection")
            return Response(200, _JSON, json.dumps({"data": {"__schema": self._schema}}).encode("utf-8"), ORIGIN)
        match = re.search(r'variantId: "([^"]+)"', query)
        variant_id = match.group(1) if match else ""
        self.requests.append(variant_id)
        return Response(200, _JSON, json.dumps({"data": {"variant": self._variants.get(variant_id)}}, sort_keys=True).encode("utf-8"), ORIGIN)


class StaticWorker:
    """A destination that answers from a table: `answers` maps the string asked about to a variant key. No key in the table: an empty answer."""

    def __init__(self, name: str, version: str, answers: Mapping[str, str]) -> None:
        self.name, self.version = name, version
        self._answers = dict(answers)
        self.asked = 0

    def validate(self, variants: Sequence[str]) -> Dict[str, Any]:
        self.asked += 1
        key = self._answers.get(variants[0]) if len(variants) == 1 else None
        return {"key": key} if key else {}


class StaticRegistry:
    """A registry destination that answers a CAid per allele key from a table (reads only)."""

    name = "static-registry"
    version = "0.0-synthetic"

    def __init__(self, answers: Mapping[str, str]) -> None:
        self._answers = dict(answers)
        self.asked: List[str] = []

    def validate(self, variants: Sequence[str]) -> Dict[str, Any]:
        self.asked.append(variants[0])
        caid = self._answers.get(variants[0])
        return {"caid": caid} if caid else {}
