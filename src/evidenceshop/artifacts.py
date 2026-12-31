"""Shared read-only, content-addressed artifact store (SHA-256 keyed).

Both Buyer Agent and Seller Agent read immutable public artifacts (specs, manuals,
policies, product images, provenance-tagged reviews) by hash so Seller cannot
retroactively alter terms after purchase.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field

ArtifactType = Literal["spec", "manual", "policy", "product_image", "review_bundle", "visual_guide"]


def compute_sha256(data: bytes) -> str:
    """Return content hash formatted as ``sha256:<hex>``."""
    return f"sha256:{hashlib.sha256(data).hexdigest()}"


class ArtifactRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sha256_hash: str
    artifact_type: ArtifactType
    product_id: str
    version: str
    storage_path: str
    provenance: dict[str, Any] = Field(default_factory=dict)


class ArtifactStore(Protocol):
    def put_bytes(
        self,
        data: bytes,
        *,
        artifact_type: ArtifactType,
        product_id: str,
        version: str,
        ext: str = "bin",
        provenance: dict[str, Any] | None = None,
    ) -> ArtifactRecord: ...

    def get_bytes(self, sha256_hash: str) -> bytes: ...
    def get_json(self, sha256_hash: str) -> dict[str, Any]: ...
    def get_record(self, sha256_hash: str) -> ArtifactRecord: ...
    def exists(self, sha256_hash: str) -> bool: ...


class InMemoryArtifactStore:
    """Offline content-addressed artifact store for unit tests and local dev."""

    def __init__(self) -> None:
        self._blobs: dict[str, bytes] = {}
        self._records: dict[str, ArtifactRecord] = {}

    def put_bytes(
        self,
        data: bytes,
        *,
        artifact_type: ArtifactType,
        product_id: str,
        version: str,
        ext: str = "bin",
        provenance: dict[str, Any] | None = None,
    ) -> ArtifactRecord:
        digest = compute_sha256(data)
        if digest in self._records:
            return self._records[digest]
        record = ArtifactRecord(
            sha256_hash=digest,
            artifact_type=artifact_type,
            product_id=product_id,
            version=version,
            storage_path=f"artifacts/{digest}/file.{ext}",
            provenance=provenance or {},
        )
        self._blobs[digest] = data
        self._records[digest] = record
        return record

    def put_json(
        self,
        payload: dict[str, Any],
        *,
        artifact_type: ArtifactType,
        product_id: str,
        version: str,
        provenance: dict[str, Any] | None = None,
    ) -> ArtifactRecord:
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return self.put_bytes(
            canonical,
            artifact_type=artifact_type,
            product_id=product_id,
            version=version,
            ext="json",
            provenance=provenance,
        )

    def get_bytes(self, sha256_hash: str) -> bytes:
        if sha256_hash not in self._blobs:
            raise KeyError(f"Artifact not found: {sha256_hash}")
        return self._blobs[sha256_hash]

    def get_json(self, sha256_hash: str) -> dict[str, Any]:
        return json.loads(self.get_bytes(sha256_hash).decode("utf-8"))

    def get_record(self, sha256_hash: str) -> ArtifactRecord:
        if sha256_hash not in self._records:
            raise KeyError(f"Artifact metadata not found: {sha256_hash}")
        return self._records[sha256_hash]

    def exists(self, sha256_hash: str) -> bool:
        return sha256_hash in self._records


class SupabaseArtifactStore:
    """Supabase Storage + exchange.artifacts registry adapter.

    Requires optional dependency: ``pip install -e ".[supabase]"``.
    """

    def __init__(
        self,
        supabase_client: Any,
        bucket: str = "evidenceshop-artifacts",
        schema: str = "exchange",
    ) -> None:
        self._client = supabase_client
        self._bucket = bucket
        self._schema = schema

    def _table(self):
        return self._client.schema(self._schema).table("artifacts")

    def put_bytes(
        self,
        data: bytes,
        *,
        artifact_type: ArtifactType,
        product_id: str,
        version: str,
        ext: str = "bin",
        provenance: dict[str, Any] | None = None,
    ) -> ArtifactRecord:
        digest = compute_sha256(data)
        if self.exists(digest):
            return self.get_record(digest)
        storage_path = f"artifacts/{digest}/file.{ext}"
        self._client.storage.from_(self._bucket).upload(storage_path, data)
        record = ArtifactRecord(
            sha256_hash=digest,
            artifact_type=artifact_type,
            product_id=product_id,
            version=version,
            storage_path=storage_path,
            provenance=provenance or {},
        )
        self._table().insert(record.model_dump(mode="json")).execute()
        return record

    def get_bytes(self, sha256_hash: str) -> bytes:
        record = self.get_record(sha256_hash)
        return self._client.storage.from_(self._bucket).download(record.storage_path)

    def get_json(self, sha256_hash: str) -> dict[str, Any]:
        return json.loads(self.get_bytes(sha256_hash).decode("utf-8"))

    def get_record(self, sha256_hash: str) -> ArtifactRecord:
        resp = (
            self._table()
            .select("*")
            .eq("sha256_hash", sha256_hash)
            .single()
            .execute()
        )
        return ArtifactRecord.model_validate(resp.data)

    def exists(self, sha256_hash: str) -> bool:
        resp = (
            self._table()
            .select("sha256_hash")
            .eq("sha256_hash", sha256_hash)
            .execute()
        )
        return bool(resp.data)
