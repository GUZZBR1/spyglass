# Licensing

Spyglass is not one licence. Each component below carries its own terms;
anything not listed as open is proprietary, all rights reserved. There is
deliberately no global licence file at the repository root: a root MIT or
Apache grant would also cover the engine and the API, which are not open.

| Component | Terms |
|---|---|
| CLI (`cli/`, published as `@spyglass-ai/cli`) | Apache License 2.0 — see `cli/LICENSE`. Use, modify and redistribute it under those terms, including the patent grant. |
| Public documentation (`public/docs/`, `public/skill.md`, `public/llms.txt`, `public/llms-full.txt`, `cli/SKILL.md`) | Creative Commons Attribution 4.0 (CC BY 4.0). Read, quote and feed it to agents; attribute Spyglass. |
| Benchmark results and methodology (`benchmarks/results/`, `benchmarks/latest.json`, the methodology page) | Public under CC BY 4.0, same as the documentation. Numbers may be cited with attribution and provenance. |
| Benchmark harness (`engine/bench_*.py`, `benchmarks/*.py`) | Proprietary for now: it imports engine internals and does not run standalone. |
| Engine (`engine/spyglass_engine/`, `engine/modal_service.py`, `engine/discover_app.py`, `engine/modal_app.py`) | Proprietary, all rights reserved. |
| API and infrastructure (`api/`, `src/`, `.github/workflows/`) | Proprietary, all rights reserved. |
| Spyglass-trained classifiers and weights, when they exist | Proprietary, respecting the licences of anything they derive from. |

Third-party models keep their own licences. In particular SAM 3 code and
weights are under the SAM License (see `engine/README.md`): royalty-free use
including hosting, with use restrictions, and not an OSI licence. Nothing in
this file grants rights over third-party components.

A public repository is not an open-source grant. Source visibility of the
proprietary components does not license their use, copying or redistribution.
