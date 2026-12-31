"""Simple polling message exchange (InMemory for tests, Supabase for MVP)."""

from __future__ import annotations

from typing import Any, Protocol
from uuid import UUID

from evidenceshop.contracts import AgentRole, MessageEnvelope


class MessageExchange(Protocol):
    def publish(self, envelope: MessageEnvelope) -> MessageEnvelope: ...
    def poll(self, recipient: AgentRole, limit: int = 10) -> list[MessageEnvelope]: ...
    def mark_done(self, message_id: UUID) -> None: ...


class InMemoryExchange:
    """Deterministic in-memory stand-in for exchange.messages during unit tests."""

    def __init__(self) -> None:
        self._messages: dict[UUID, MessageEnvelope] = {}
        self._idempotency_keys: set[str] = set()

    def publish(self, envelope: MessageEnvelope) -> MessageEnvelope:
        if envelope.idempotency_key in self._idempotency_keys:
            for existing in self._messages.values():
                if existing.idempotency_key == envelope.idempotency_key:
                    return existing
        self._idempotency_keys.add(envelope.idempotency_key)
        self._messages[envelope.id] = envelope
        return envelope

    def poll(self, recipient: AgentRole, limit: int = 10) -> list[MessageEnvelope]:
        pending = [
            msg
            for msg in self._messages.values()
            if msg.recipient == recipient and msg.status == "pending"
        ]
        pending.sort(key=lambda m: m.created_at)
        selected = pending[:limit]
        for msg in selected:
            msg.status = "claimed"
        return selected

    def mark_done(self, message_id: UUID) -> None:
        if message_id in self._messages:
            self._messages[message_id].status = "done"

    def all_messages(self) -> list[MessageEnvelope]:
        return list(self._messages.values())


class SupabaseExchange:
    """Simple polling wrapper around Supabase exchange.messages table.

    Requires optional dependency: ``pip install -e ".[supabase]"``.
    """

    def __init__(self, supabase_client: Any, schema: str = "exchange") -> None:
        self._client = supabase_client
        self._schema = schema

    def _table(self):
        return self._client.schema(self._schema).table("messages")

    def publish(self, envelope: MessageEnvelope) -> MessageEnvelope:
        row = envelope.model_dump(mode="json")
        self._table().upsert(row, on_conflict="idempotency_key").execute()
        return envelope

    def poll(self, recipient: AgentRole, limit: int = 10) -> list[MessageEnvelope]:
        resp = (
            self._table()
            .select("*")
            .eq("recipient", recipient)
            .eq("status", "pending")
            .order("created_at", desc=False)
            .limit(limit)
            .execute()
        )
        envelopes: list[MessageEnvelope] = []
        for row in resp.data or []:
            env = MessageEnvelope.model_validate(row)
            self._table().update({"status": "claimed"}).eq("id", str(env.id)).execute()
            env.status = "claimed"
            envelopes.append(env)
        return envelopes

    def mark_done(self, message_id: UUID) -> None:
        self._table().update({"status": "done"}).eq("id", str(message_id)).execute()
