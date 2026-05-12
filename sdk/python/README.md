# replayd — Python SDK

The reference Python SDK for the [Replayd](../../README.md) protocol.

> Status: pre-alpha. Not yet published to PyPI.

## Install (once published)

```sh
uv add replayd
# or
pip install replayd
```

## Usage (target API; not yet implemented)

```python
from replayd import trace, memory_op

with trace.session(agent_id="researcher-v3"):
    with memory_op.write(store="episodic", keys=["k1"]) as op:
        op.value = {"summary": "user asked about quarterly revenue"}

    results = memory_op.retrieve(store="episodic", query="revenue figures")
```

Adapters for Letta, Mem0, Zep, LangGraph, and LangMem auto-emit `MemoryOp` records — see [`../../adapters/`](../../adapters/).

## Development

```sh
uv sync --all-extras --dev
uv run pytest
uv run ruff check .
uv run mypy src
```
