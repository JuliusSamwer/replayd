"""High-level MemoryOp capture helpers.

Each function records one MemoryOp on the current session. Raises if no
session is active.
"""

from __future__ import annotations

from typing import Any

from .ops import AgentOp, Determinism, MemoryOpKind, MemoryOpPayload, QueryKind
from .session import Session, current_session

__all__ = ["delete", "forget", "link", "read", "reflect", "retrieve", "update", "write"]


def _require_session() -> Session:
    sess = current_session()
    if sess is None:
        raise RuntimeError(
            "no active replayd session. wrap your code in `with replayd.trace.session(...):`"
        )
    return sess


def write(*, store: str, keys: list[str], value: Any, **kwargs: Any) -> AgentOp:
    """Record a WRITE: a new value at the given keys."""
    sess = _require_session()
    value_cid = sess.cas.put(value)
    payload = MemoryOpPayload(
        kind=MemoryOpKind.WRITE,
        store=store,
        keys=list(keys),
        value_cid=value_cid,
    )
    return sess.record_memory_op(payload, inputs={"keys": keys, "value": value}, **kwargs)


def update(
    *,
    store: str,
    keys: list[str],
    value: Any,
    prior_value: Any | None = None,
    **kwargs: Any,
) -> AgentOp:
    """Record an UPDATE: replace existing value at the keys."""
    sess = _require_session()
    value_cid = sess.cas.put(value)
    prior_cid = sess.cas.put(prior_value) if prior_value is not None else None
    payload = MemoryOpPayload(
        kind=MemoryOpKind.UPDATE,
        store=store,
        keys=list(keys),
        value_cid=value_cid,
        prior_value_cid=prior_cid,
    )
    return sess.record_memory_op(
        payload,
        inputs={"keys": keys, "value": value, "prior_value": prior_value},
        **kwargs,
    )


def delete(
    *,
    store: str,
    keys: list[str],
    prior_value: Any | None = None,
    **kwargs: Any,
) -> AgentOp:
    """Record a DELETE."""
    sess = _require_session()
    prior_cid = sess.cas.put(prior_value) if prior_value is not None else None
    payload = MemoryOpPayload(
        kind=MemoryOpKind.DELETE,
        store=store,
        keys=list(keys),
        prior_value_cid=prior_cid,
    )
    return sess.record_memory_op(payload, inputs={"keys": keys}, **kwargs)


def read(*, store: str, keys: list[str], value: Any, **kwargs: Any) -> AgentOp:
    """Record a READ. `value` is the value that was read (captured as outputs)."""
    sess = _require_session()
    payload = MemoryOpPayload(
        kind=MemoryOpKind.READ,
        store=store,
        keys=list(keys),
    )
    return sess.record_memory_op(payload, inputs={"keys": keys}, outputs=value, **kwargs)


def retrieve(
    *,
    store: str,
    query: Any,
    hits: list[tuple[str, Any, float]],
    top_k_requested: int,
    query_kind: QueryKind = QueryKind.TEXT,
    **kwargs: Any,
) -> AgentOp:
    """Record a RETRIEVE.

    `hits` is a list of `(key, value, score)` tuples in returned order.
    """
    sess = _require_session()
    query_cid = sess.cas.put(query)
    hit_cids = [sess.cas.put(value) for (_, value, _) in hits]
    keys = [key for (key, _, _) in hits]
    scores = [float(score) for (_, _, score) in hits]
    payload = MemoryOpPayload(
        kind=MemoryOpKind.RETRIEVE,
        store=store,
        keys=keys,
        query_cid=query_cid,
        query_kind=query_kind,
        hit_cids=hit_cids,
        scores=scores,
        top_k_requested=top_k_requested,
    )
    return sess.record_memory_op(
        payload,
        inputs={"store": store, "query": query, "top_k": top_k_requested},
        outputs={"hits": hits},
        **kwargs,
    )


def reflect(
    *,
    store: str,
    keys: list[str],
    value: Any,
    policy_id: str,
    causal_deps: list[bytes],
    determinism: Determinism = Determinism.ADVISORY,
    **kwargs: Any,
) -> AgentOp:
    """Record a REFLECT — memory derived from existing memory.

    The `causal_deps` list MUST include every input MemoryOp whose value
    the reflection consumed. The replay engine uses these edges to know
    when to invalidate the reflection's output under a counterfactual.
    """
    sess = _require_session()
    value_cid = sess.cas.put(value)
    payload = MemoryOpPayload(
        kind=MemoryOpKind.REFLECT,
        store=store,
        keys=list(keys),
        value_cid=value_cid,
        policy_id=policy_id,
    )
    return sess.record_memory_op(
        payload,
        inputs={"keys": keys},
        outputs=value,
        determinism=determinism,
        causal_deps=causal_deps,
        **kwargs,
    )


def forget(*, store: str, keys: list[str], policy_id: str, **kwargs: Any) -> AgentOp:
    """Record a FORGET — policy-driven eviction."""
    sess = _require_session()
    payload = MemoryOpPayload(
        kind=MemoryOpKind.FORGET,
        store=store,
        keys=list(keys),
        policy_id=policy_id,
    )
    return sess.record_memory_op(payload, inputs={"keys": keys}, **kwargs)


def link(
    *,
    store: str,
    from_keys: list[str],
    to_keys: list[str],
    link_type: str,
    metadata: Any | None = None,
    **kwargs: Any,
) -> AgentOp:
    """Record a LINK — typed relationship between memory items."""
    sess = _require_session()
    metadata_cid = sess.cas.put(metadata) if metadata is not None else None
    payload = MemoryOpPayload(
        kind=MemoryOpKind.LINK,
        store=store,
        keys=[],
        from_keys=list(from_keys),
        to_keys=list(to_keys),
        link_type=link_type,
        link_metadata_cid=metadata_cid,
    )
    return sess.record_memory_op(
        payload,
        inputs={"from_keys": from_keys, "to_keys": to_keys, "link_type": link_type},
        **kwargs,
    )
