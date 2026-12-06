"""An in-memory stand-in for the Qdrant client (004 Batch 5 tests). It implements only what the code under test calls:
`collection_exists`, `create_collection`, `get_collection`, `create_payload_index`, `upsert`, `delete`, `scroll`, `count`,
`set_payload` and `query_points`, with the filter semantics the code relies on (`must` and `must_not` equality matches on
payload keys; a point lacking the key does not satisfy a `must` match and does satisfy a `must_not` match).

Nothing here talks to a network. `calls` records the order of the mutating operations; `fail_on` makes the named operation
raise (to test that a failure at one step leaves the earlier state as it was)."""

import uuid
from types import SimpleNamespace

from qdrant_client.models import FieldCondition, Filter, FilterSelector


class FakeQdrant:
    def __init__(self, *, collection: bool = True):
        self.exists = collection
        self.schema: dict = {}
        self.points: dict[str, dict] = {}
        self.calls: list[str] = []
        self.fail_on: set[str] = set()

    # -- collection ---------------------------------------------------------------------------------------------------------

    def collection_exists(self, name):
        return self.exists

    def create_collection(self, **kwargs):
        self.exists = True
        self.calls.append("create_collection")

    def get_collection(self, name):
        return SimpleNamespace(payload_schema=dict(self.schema))

    def create_payload_index(self, *, collection_name, field_name, field_schema):
        self.schema[field_name] = field_schema
        self.calls.append(f"index:{field_name}")

    # -- points -------------------------------------------------------------------------------------------------------------

    def _check(self, op):
        if op in self.fail_on:
            raise RuntimeError(f"{op} unavailable")

    def add(self, payload: dict, vector=None, point_id: str | None = None) -> str:
        """Test helper: put a point in directly (a pre-004 point has a random id and no `generation`)."""
        point_id = point_id or str(uuid.uuid4())
        self.points[point_id] = {"vector": vector or [0.0], "payload": dict(payload)}
        return point_id

    def upsert(self, *, collection_name, points, **kwargs):
        self._check("upsert")
        for point in points:
        # Real Qdrant (qdrant-client) does not keep None-valued payload keys: observed in production on 2026-12-07
        # (set_payload with degree_level=None and country=None left both keys absent). The fake mirrors that.
            self.points[str(point.id)] = {"vector": point.vector, "payload": {k: v for k, v in point.payload.items() if v is not None}}
        self.calls.append("upsert")

    @staticmethod
    def _matches(payload: dict, flt: Filter | None) -> bool:
        if flt is None:
            return True

        def hit(condition) -> bool:
            assert isinstance(condition, FieldCondition)
            return key_present(condition) and payload.get(condition.key) == condition.match.value

        def key_present(condition) -> bool:
            return condition.key in payload

        must = all(hit(c) for c in (flt.must or []))
        must_not = not any(hit(c) for c in (flt.must_not or []))
        return must and must_not

    def _select(self, selector) -> list[str]:
        if isinstance(selector, FilterSelector):
            selector = selector.filter
        if isinstance(selector, Filter) or selector is None:
            return [pid for pid, p in self.points.items() if self._matches(p["payload"], selector)]
        return [str(pid) for pid in selector if str(pid) in self.points]  # a list of ids

    def delete(self, *, collection_name, points_selector, **kwargs):
        self._check("delete")
        for pid in self._select(points_selector):
            del self.points[pid]
        self.calls.append("delete")

    def set_payload(self, *, collection_name, payload, points, **kwargs):
        self._check("set_payload")
        for pid in self._select(points):
        # Real Qdrant (qdrant-client) does not keep None-valued payload keys: observed in production on 2026-12-07
        # (set_payload with degree_level=None and country=None left both keys absent). The fake mirrors that.
            self.points[pid]["payload"].update({k: v for k, v in payload.items() if v is not None})
        self.calls.append("set_payload")

    def scroll(self, *, collection_name, scroll_filter=None, limit=100, offset=None, with_payload=True, with_vectors=False, **kwargs):
        ids = [pid for pid in self._select(scroll_filter)]
        start = int(offset or 0)
        page = ids[start : start + limit]
        records = [SimpleNamespace(id=pid, payload=dict(self.points[pid]["payload"])) for pid in page]
        return records, (start + limit if start + limit < len(ids) else None)

    def count(self, *, collection_name, count_filter=None, exact=True, **kwargs):
        return SimpleNamespace(count=len(self._select(count_filter)))

    def query_points(self, *, collection_name, query, query_filter=None, limit=5, **kwargs):
        hits = [SimpleNamespace(score=0.9, payload=dict(p["payload"])) for pid, p in self.points.items() if self._matches(p["payload"], query_filter)]
        return SimpleNamespace(points=hits[:limit])

    # -- views for assertions -----------------------------------------------------------------------------------------------

    def payloads(self, **where) -> list[dict]:
        return [dict(p["payload"]) for p in self.points.values() if all(p["payload"].get(k) == v for k, v in where.items())]


class FakeEmbedProvider:
    """The embedding side of the provider client: `client.models.embed_content`. Records the size of every call."""

    def __init__(self):
        self.models = self
        self.batches: list[int] = []
        self.fail = False

    def embed_content(self, *, model, contents, config=None):
        if self.fail:
            raise OSError("embedding provider unreachable")
        self.batches.append(len(contents))
        return SimpleNamespace(embeddings=[SimpleNamespace(values=[0.1] * 768) for _ in contents])
