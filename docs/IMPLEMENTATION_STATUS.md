# Foliograph implementation status

The current release candidate is 0.2.0rc2. See [the updated release ledger](RELEASE.md) for current commands, results and remaining work. The initial MVP record below is retained for comparison.

Development MVP, Windows, 22 December 2026. Started with an empty folder outside Git. The ten-phase production plan remains open. The current build implements a cross-section of the roadmap without asserting completion of any production release gate.

## Test record

Python 3.12.12 via uv, Node 22.20.0, npm 11.21.3, Blender 5.3.1 and headless Edge. Commands below succeeded with exit 0 on their final run.

| Command | Observed result |
| --- | --- |
| uv sync --python 3.12 | Local virtual environment and uv.lock created |
| npm.cmd install --prefix frontend --no-fund --no-audit | 33 packages and package-lock.json |
| uv run foliograph demo | Six generated GLBs, four reachable claims in the merged example |
| uv run foliograph doctor | SQLite quick check ok, locked signer, C2PA unavailable, six versions |
| uv run foliograph benchmark | Six captures including generation 1506 ms, four-claim verification 34 ms, temporary storage 2650474 bytes |
| uv run ruff check | Passed after fixes |
| uv run pytest -q | 14 passed, 6.05 s, one Starlette httpx TestClient deprecation warning |
| npm.cmd run build --prefix frontend | TypeScript and Vite passed. Main JavaScript chunk 739 kB before gzip, Vite size warning |
| uv run python scripts/studio_smoke.py | Live studio on 18765, WebGL canvas, wireframe, graph selection, dual preview, ZIP download and review, desktop and phone layout passed |
| blender --background --factory-startup --disable-autoexec --python-exit-code 1 --python scripts/blender_smoke.py | Factory scene, torus, saved blend, selected GLB and checkpoint digests passed twice |
| uv run python scripts/offline_smoke.py data/2f76587d-b7c0-4086-b60d-1da8a666dbb7/foliograph-bcda26aaee59490994c6762783bb044e | Signed Blender source and export verified in a fresh working directory via CLI with explicit trust and root. Separate 100-claim chain including one 50 MiB file verified in 446 and 526 ms across two runs |

The offline test uses the same installed Python environment with no working-directory database or signer. Regenerate the folder argument from the BLENDER_CAPTURE_OK line for a new checkout. Timings are local smoke measurements, without memory profiling, controlled cache conditions or statistical inference. The browser test expects the seeded demo studio and installed Edge. Initial checks found a port collision on 8765, a blank viewport caused by React text replacement, mobile clipping and lint errors. These were fixed and rechecked.

## Coverage and next work

| Roadmap | Implemented files | Remaining before release |
| --- | --- | --- |
| 0–1 | pyproject.toml, uv.lock, foliograph/store.py, cli.py | Migrations, explicit project identities, reference-aware cleanup, crash and race matrix, restore validation |
| 2–3 | evidence.py, store.py, CLI graph and policy commands | Scoped roles, rotation, audit checkpoints, robust index rebuild, descendant impact reports and PROV interoperability |
| 4 | components.py | Full primitive, material and texture coverage, external ingredients, cross-format alignment, calibrated retrieval |
| 5 | blender_addon/foliograph_capture.py, checkpoint.py | Stable object IDs, asynchronous capture, durable retries, dependency selection, deeper integration testing |
| 6 | bundle.py, evidence.py | Selective disclosure, validated commit after quarantine, hardened archive resource tests, optional real C2PA implementation and credentials |
| 7 | api.py, cli.py, demo.py | Durable workers, cancellation and restart, request idempotency, pagination, schema-generated clients, complete route set and API security review |
| 8 | frontend/src, scripts/studio_smoke.py | Large-graph navigation, explicit missing nodes, affected paths, comparison overlays, research and settings views, accessibility audit, bundle splitting |
| 9 | scripts, tests and README | Multi-seed baselines, held-out retrieval, full tamper localization experiments, clean installations across platforms, CI, dependency licensing audit, installer and owner license decision |

The CLI and studio are intended for controlled local use. No public deployment, publication, automatic key enrollment, production credentials or background installation of Blender extensions was performed. See ADR-001.md for design decisions.
