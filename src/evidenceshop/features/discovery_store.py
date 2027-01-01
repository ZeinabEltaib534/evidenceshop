"""Storage-agnostic repositories for Smart Product Discovery.

Keeps Discovery business logic completely decoupled from both the seed data and
Supabase so you can develop/test in memory today and swap to Supabase later with
zero changes to discovery logic or graph nodes.

Rule 1 isolation:
- ``SellerCatalogRepository`` touches ONLY ``seller.*`` tables.
- ``BuyerOrderRepository`` touches ONLY ``buyer.*`` tables.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Protocol
from uuid import UUID

from evidenceshop.contracts import ArtifactHashes


class SellerCatalogRepository(Protocol):
    def list_catalog(self, category: str | None = None) -> dict[str, dict[str, Any]]: ...
    def get_product(self, product_id: str) -> dict[str, Any] | None: ...
    def upsert_product(self, product: dict[str, Any]) -> None: ...
    def save_order(self, order: dict[str, Any]) -> dict[str, Any]: ...
    def get_order(self, order_id: UUID) -> dict[str, Any] | None: ...


class BuyerOrderRepository(Protocol):
    def save_order(self, order: dict[str, Any]) -> dict[str, Any]: ...
    def get_order(self, order_id: UUID) -> dict[str, Any] | None: ...


def _normalize_hashes(raw: Any) -> ArtifactHashes:
    if isinstance(raw, ArtifactHashes):
        return raw.model_copy(deep=True)
    if isinstance(raw, dict):
        return ArtifactHashes.model_validate(raw)
    return ArtifactHashes()


def _clone_catalog_item(item: dict[str, Any]) -> dict[str, Any]:
    cloned = {
        "product_id": item["product_id"],
        "category": item["category"],
        "title": item["title"],
        "price_cents": int(item["price_cents"]),
        "structured_spec": deepcopy(item.get("structured_spec", {})),
        "current_hashes": _normalize_hashes(item.get("current_hashes", {})),
    }
    if "seller_id" in item:
        cloned["seller_id"] = item["seller_id"]
    return cloned


def _clone_order(order: dict[str, Any]) -> dict[str, Any]:
    cloned = deepcopy(order)
    cloned["artifact_hashes"] = _normalize_hashes(order.get("artifact_hashes", {}))
    return cloned


class InMemorySellerCatalogRepository:
    """In-memory stand-in for ``seller.catalog`` and ``seller.orders``."""

    def __init__(
        self,
        catalog: dict[str, dict[str, Any]] | None = None,
        orders: dict[UUID, dict[str, Any]] | None = None,
    ) -> None:
        self._catalog: dict[str, dict[str, Any]] = {
            pid: _clone_catalog_item(item) for pid, item in (catalog or {}).items()
        }
        self._orders: dict[UUID, dict[str, Any]] = {
            oid: _clone_order(order) for oid, order in (orders or {}).items()
        }

    def list_catalog(self, category: str | None = None) -> dict[str, dict[str, Any]]:
        if category is None:
            return {pid: _clone_catalog_item(item) for pid, item in self._catalog.items()}
        target = category.strip().lower()
        return {
            pid: _clone_catalog_item(item)
            for pid, item in self._catalog.items()
            if str(item.get("category", "")).strip().lower() == target
        }

    def get_product(self, product_id: str) -> dict[str, Any] | None:
        item = self._catalog.get(product_id)
        return _clone_catalog_item(item) if item is not None else None

    def upsert_product(self, product: dict[str, Any]) -> None:
        self._catalog[product["product_id"]] = _clone_catalog_item(product)

    def save_order(self, order: dict[str, Any]) -> dict[str, Any]:
        oid = order["order_id"]
        if not isinstance(oid, UUID):
            oid = UUID(str(oid))
        normalized = _clone_order({**order, "order_id": oid})
        # Never overwrite pinned hashes if order already exists (Rule 1).
        if oid in self._orders:
            return _clone_order(self._orders[oid])
        self._orders[oid] = normalized
        return _clone_order(normalized)

    def get_order(self, order_id: UUID) -> dict[str, Any] | None:
        order = self._orders.get(order_id)
        return _clone_order(order) if order is not None else None


class InMemoryBuyerOrderRepository:
    """In-memory stand-in for ``buyer.orders``."""

    def __init__(self, orders: dict[UUID, dict[str, Any]] | None = None) -> None:
        self._orders: dict[UUID, dict[str, Any]] = {
            oid: _clone_order(order) for oid, order in (orders or {}).items()
        }

    def save_order(self, order: dict[str, Any]) -> dict[str, Any]:
        oid = order["order_id"]
        if not isinstance(oid, UUID):
            oid = UUID(str(oid))
        normalized = _clone_order({**order, "order_id": oid})
        if oid in self._orders:
            return _clone_order(self._orders[oid])
        self._orders[oid] = normalized
        return _clone_order(normalized)

    def get_order(self, order_id: UUID) -> dict[str, Any] | None:
        order = self._orders.get(order_id)
        return _clone_order(order) if order is not None else None


class SupabaseSellerCatalogRepository:
    """Supabase adapter for ``seller.catalog`` and ``seller.orders``.

    Requires optional dependency: ``pip install -e ".[supabase]"``.
    """

    def __init__(self, supabase_client: Any, schema: str = "seller") -> None:
        self._client = supabase_client
        self._schema = schema

    def _catalog_table(self):
        return self._client.schema(self._schema).table("catalog")

    def _orders_table(self):
        return self._client.schema(self._schema).table("orders")

    def list_catalog(self, category: str | None = None) -> dict[str, dict[str, Any]]:
        query = self._catalog_table().select("*")
        if category is not None:
            query = query.eq("category", category)
        resp = query.execute()
        return {
            row["product_id"]: _clone_catalog_item(row) for row in (resp.data or [])
        }

    def get_product(self, product_id: str) -> dict[str, Any] | None:
        resp = self._catalog_table().select("*").eq("product_id", product_id).execute()
        rows = resp.data or []
        return _clone_catalog_item(rows[0]) if rows else None

    def upsert_product(self, product: dict[str, Any]) -> None:
        normalized = _clone_catalog_item(product)
        row = {
            "product_id": normalized["product_id"],
            "category": normalized["category"],
            "title": normalized["title"],
            "structured_spec": normalized["structured_spec"],
            "price_cents": normalized["price_cents"],
            "current_hashes": normalized["current_hashes"].model_dump(mode="json"),
        }
        self._catalog_table().upsert(row, on_conflict="product_id").execute()

    def save_order(self, order: dict[str, Any]) -> dict[str, Any]:
        normalized = _clone_order(order)
        existing = self.get_order(UUID(str(normalized["order_id"])))
        if existing is not None:
            return existing
        row = {
            "order_id": str(normalized["order_id"]),
            "product_id": normalized["product_id"],
            "serial_number": normalized["serial_number"],
            "artifact_hashes": normalized["artifact_hashes"].model_dump(mode="json"),
        }
        self._orders_table().insert(row).execute()
        return normalized

    def get_order(self, order_id: UUID) -> dict[str, Any] | None:
        resp = self._orders_table().select("*").eq("order_id", str(order_id)).execute()
        rows = resp.data or []
        if not rows:
            return None
        row = rows[0]
        row["order_id"] = UUID(str(row["order_id"]))
        return _clone_order(row)


class SupabaseBuyerOrderRepository:
    """Supabase adapter for ``buyer.orders``.

    Requires optional dependency: ``pip install -e ".[supabase]"``.
    """

    def __init__(self, supabase_client: Any, schema: str = "buyer") -> None:
        self._client = supabase_client
        self._schema = schema

    def _orders_table(self):
        return self._client.schema(self._schema).table("orders")

    def save_order(self, order: dict[str, Any]) -> dict[str, Any]:
        normalized = _clone_order(order)
        existing = self.get_order(UUID(str(normalized["order_id"])))
        if existing is not None:
            return existing
        row = {
            "order_id": str(normalized["order_id"]),
            "session_id": str(normalized["session_id"]),
            "product_id": normalized["product_id"],
            "seller_id": normalized.get("seller_id", "default-seller"),
            "serial_number": normalized.get("serial_number"),
            "artifact_hashes": normalized["artifact_hashes"].model_dump(mode="json"),
        }
        self._orders_table().insert(row).execute()
        return normalized

    def get_order(self, order_id: UUID) -> dict[str, Any] | None:
        resp = self._orders_table().select("*").eq("order_id", str(order_id)).execute()
        rows = resp.data or []
        if not rows:
            return None
        row = rows[0]
        row["order_id"] = UUID(str(row["order_id"]))
        row["session_id"] = UUID(str(row["session_id"]))
        return _clone_order(row)
