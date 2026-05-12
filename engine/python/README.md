# replayd-engine — Python replay engine

Reference replay engine for the [Replayd](../../README.md) protocol. Implements three modes:

- **Verbatim** — re-execute against recorded inputs; assert byte-equality on `VERBATIM`-tier ops.
- **Counterfactual** — edit one `MemoryOp`, re-execute only downstream ops live, replay the rest from cache.
- **Ablation** — drop a `MemoryOp` entirely; observe the divergent trace.

> Status: pre-alpha. Verbatim mode lands in week 3, counterfactual + ablation in week 4. A Rust port (PyO3 + napi-rs) is planned for v0.5; the Python implementation is the v0 reference.

## Development

```sh
uv sync --all-extras --dev
uv run pytest
```
