# Foliograph 0.2.0rc3

**Private workstation release candidate. Production approval is pending.** The project is [proprietary](../LICENSE). The Windows artifact is `dist/foliograph-0.2.0rc3-py3-none-any.whl` with SHA-256 `6f963bd1c0e439d7adb6c4e980f76b2964254f174b5d27b8ac78089cb937fffa`. The [runtime inventory](dependency-inventory.json) and [API contract](openapi.json) were generated from the installed package.

## Verified changes

* [Hosted run](https://github.com/KRAZATEC/FOLIOGRAPH/actions/runs/51089828683) passed on Windows, macOS and Ubuntu. The suite includes 60 Python tests, TypeScript build, wheel installation and backup restore. Edge on Windows and WebKit on macOS ran the isolated browser flow. The automated axe checks cover the seeded raster workspace and the import dialog. They cannot establish full WCAG conformance.
* Native dialogs handle keyboard focus and Escape. The canvas accepts keyboard orbit, zoom and reset. Offscreen thumbnails wait for visibility. The graph displays a window of up to 60 connected loaded versions and identifies unresolved or offscreen parent references. Search covers loaded pages. Candidate results disclose truncation.
* The [expanded evaluation](extended-study.json) uses three seeds, 25 synthetic sources in five shape families, and five transformations. Across 375 queries the correct source ranked first 362 times (96.5 percent) and within three for all 375. A fixed cutoff from the earlier study missed 113 matches and admitted an unrelated candidate on 31 queries. Distances remain exploratory. Multiple trials reuse the same shapes. The study cannot establish accuracy on independently collected production assets.
* The same script generated 40 histories of 25 signed versions each. All 1,000 versions loaded exactly once over 21 pages. Windows page reads took 324 to 769 ms including signature checks. A full declared impact scan took 6.93 seconds. It now runs on explicit request. Graph scans remain bounded at 4,096 versions. This workload measures sequential local reads, excluding browser rendering and concurrent users.
* The terminal C2PA preflight checks key correspondence, validity dates and offline trust on PNG and JPEG samples. Tests use temporary certificates. HTTP validation redacts submitted values, and mesh comparison uses process-separated decoding. See the [security findings](../SECURITY.md) for the open dependency advisory.

## Outstanding evidence

The [acceptance procedure](ACCEPTANCE.md) covers physical macOS and manual accessibility testing, verification of an authorized production signer and independent security assessment. None of those external results was supplied. Retain the private single-user deployment boundary. More extensive workloads, external mesh collections and full Blender dependency capture remain limitations.

---

## Historical RC2 ledger

The following results and limitations refer to the earlier build.

### Foliograph 0.2.0rc2 · Local release ledger

This candidate targets a private workstation with a single trusted operator. Public distribution and production sign-off remain open. The [operator guide](OPERATIONS.md) covers recovery, key rotation and scoped trust.

The tested artifact is `dist/foliograph-0.2.0rc2-py3-none-any.whl`. Its SHA-256 is `76380e7a82f1abcfdfe604e4d0d5c83124962ac8919ea17f2305347849debe77`. Runtime dependencies include platform-specific compiled packages. See the [inventory](dependency-inventory.json), [collected notices](THIRD_PARTY_NOTICES.txt) and [OpenAPI contract](openapi.json). A local hash identifies these bytes and provides no publisher authentication.

## RC2 verification

The clean Windows installation used 34 hash-checked runtime dependencies plus the wheel. Dependency checks, packaged UI, exchange, restore and recovery on worker attempt two passed. The C2PA distribution omitted its license file, so the notices include the [upstream MIT text for v0.39.2](https://github.com/contentauth/c2pa-python/blob/v0.39.2/LICENSE-MIT).

Run `uv run python scripts/evaluate.py` to reproduce the [three-seed raster evaluation](rc2-raster.json). For each seed the hash and signed-byte checks detected both changed files and correctly accepted the two unchanged byte sequences. The name and time heuristic flagged the rename and missed both edits. Pixel localization identified the one pixel-edit case per seed with zero false alarms across the three unchanged raster cases. Missing files were excluded and counted separately. These small synthetic trials give no estimate of performance on a general library.

| Area | Observed result |
| --- | --- |
| Windows, Python 3.12.12 | Ruff passed. 55 tests passed. One Starlette TestClient deprecation warning. TypeScript and Vite passed with a separate lazy viewer. The local upgrade retained six versions. |
| Ubuntu 26.04 under WSL, Python 3.14 | Installed the wheel and dependencies in a Linux venv. Dependency check, packaged UI, signed exchange and restore passed. All 55 tests passed with the same warning. Abrupt worker exit recovered on attempt two. This covers Linux user space on the Windows host. |
| Edge and Playwright | Real local studio checked mesh candidate selection, aligned overlay, wireframe, graph, benchmark, exchange and mobile layout. Temporary studio checked unsigned PNG credentials, capture, signing, anchored import, changed content and missing ancestry. |
| Blender 5.3.1 | Factory torus, stable IDs, geometry and material branches, merge, saved scene and GLB exports. Repeated ingest retained eight signed claims. Separate working directory verified the ZIP with an explicit fingerprint and root. |
| Local benchmark | Intel Core i5-1235U, Windows. The 100-claim run with a 50 MiB asset took 1,607 ms to verify. Peak working set for the main Python process across the script was 100.22 MiB. This excludes child processes, Blender and the browser. |
| Embedded credentials | Real [C2PA SDK](https://github.com/contentauth/c2pa-python) 0.39.2 with generated test certificates. PNG and JPEG round trips, private root, wrong root and modified bytes covered. No production certificate or public trust assertion. |
| Mesh retrieval | [Study](mesh-study.json) with six calibration and eight held-out procedural families. The correct candidate ranked first in 32 of 32 queries. In 9 of 32 queries an unrelated candidate also fell under the threshold. The threshold is experimental. |

## Scope and remaining release decisions

* New native signing supports a reviewed group of up to 32 outputs. Policy decisions can be scoped by project label and activity. Store the audit checkpoint independently. Legacy project labels have no globally authenticated identity. PROV interoperability and external signer interoperability still need independent validation.
* GLB surface comparison uses the first mesh-local triangle primitive. Search examines at most 256 recent alternatives. An overlay requires matching indexing and acceptable fitted error. Broader independent datasets, external resources, evaluated Blender geometry and automatic asynchronous handoff remain open.
* Archive and HTTP tests cover malformed and bounded synthetic inputs. Browser upload, preview and credential inspection use limited child processes. Comparison can decode meshes in the main process. Process separation is not a privilege boundary. No independent security audit, Windows resource containment guarantee or untrusted multi-user deployment is claimed.
* The route types derive from OpenAPI and CI checks for drift. Full response typing, large-graph interaction, accessibility review, retention controls and sustained concurrency testing remain open. Run tests with `uv run pytest tests -q` so local packaging environments under data are excluded.
* The [hosted CI matrix](https://github.com/KRAZATEC/FOLIOGRAPH/actions/workflows/checks.yml) runs tests and builds wheels on macOS, Ubuntu and Windows. The browser workflow runs on Windows only. Hosted tests do not cover manual desktop use or Blender on macOS. A release owner still needs to choose the project license and approve redistribution after reviewing native dependencies and notices.

---

## Historical record for 0.2.0rc1

The following results and gaps describe the previous candidate only.

**Decision** — Suitable for further single-user evaluation with trusted assets on the tested Windows machine. Production sign-off is withheld. The candidate is local and unpublished. No project license has been assigned.

Wheel location is dist/foliograph-0.2.0rc1-py3-none-any.whl. Its locally measured SHA-256 is `b10631fa6ce436a3227ef6803d412888c17aabe80d24d21dcb4f59b09d926420`. Keep an independent copy of that digest. See [operations](OPERATIONS.md), [design decisions](ADR-002.md), [raw research results](research-smoke.json) and [original baseline](IMPLEMENTATION_STATUS.md).

## Checks performed on Windows

The following checks completed successfully. Where a command is shown, its final successful execution returned exit code 0. The local environment used CPython 3.12.12, Node 22.20.0, Edge via Playwright and Blender 5.3.1. This is a clean Python environment test on one computer, not a clean-machine deployment matrix.

| Check | Result |
| --- | --- |
| npm.cmd run build --prefix frontend | TypeScript and Vite passed. Main JavaScript 248.29 kB and lazy viewer 496.08 kB before gzip |
| uv sync --locked --python 3.12 | Upgraded the working installation from 0.1.0. All six existing library versions retained |
| uv run ruff check | Passed on project code. Generated environments and distribution output excluded |
| uv run pytest -q --tb=short | 30 passed in 14.26 s. One upstream Starlette TestClient warning about httpx |
| uv run python scripts/studio_smoke.py | Seeded live UI rendered. Wireframe, comparison, research queue, JSON report, ZIP export and review, desktop and phone viewport assertions passed |
| uv run python scripts/browser_isolated.py | Temporary workspace on 18766. Browser uploaded a derived raster with a signed parent. Test-only key signed via SDK. Reload showed unknown signer. Export, review, pinned idempotent commit, changed asset and removed ancestor all passed |
| uv run python scripts/crash_smoke.py | Test owner exited abruptly after committing its lease. Immediate takeover was refused. After the actual 30-second lease expired a second attempt recovered and verified the claim |
| blender --background --factory-startup --disable-autoexec --python-exit-code 1 --python scripts/blender_smoke.py | Factory torus, saved base, separate geometry and material exports, duplicate ID rejection, ID repair and unsaved scene rejection passed |
| uv run python scripts/offline_smoke.py data/65848560-2b36-4f7f-b7df-c1a588be5513/foliograph-66bc1f21122d447bb71f6bb15699a09b | Verified the signed Blender pair in a fresh working directory with explicit root and signer. Additional chain with 100 claims and a 50 MiB file verified in 794.65 ms on the final run. Use the generated folder on other machines |
| uv build --wheel | Built bundled studio and Python CLI. Installed with uv pip in data/wheel-test using hash-checked locked runtime dependencies |
| data/wheel-test/Scripts/python.exe -I scripts/release_smoke.py | Imported wheel outside checkout search path, checked packaged assets, exported the signed demo, reviewed and committed four versions, backed up and restored into a fresh vault |
| uv run foliograph cleanup | Dry run found zero eligible objects in the live workspace. No user data removed |
| uv run foliograph research | Three seeded synthetic trials recorded in research-smoke.json |

The first backup test failed because the copy read claims from its empty destination. Inventory now reads the source by digest using the captured index. The isolated browser check first read the original version while the upload dialog was still open. It now waits for the exact saved-draft state and checks the parent ID. HTTP routes now close their SQLite handles after requests. The live test scopes report checks to the evidence dialog and does not require unsafe browser evaluation.

## Interpretation of the benchmark

The generator created eight synthetic raster families per seed with one resize query each. The first-ranked original matched for all 24 queries. Each trial traversed 16 declared fixture steps. Batch verification of eight two-claim histories took 55.034, 76.805 and 92.758 ms in the recorded CLI run. Timings vary with disk activity and competing work. A top match indicates a distance ranking only. No acceptance threshold was trained or validated.

The benchmark compares a fixed-time filename heuristic, raw digest equality, signed byte status and separate component-field comparison. It records metadata edits, changed pixels, renamed and missing inputs. It does not estimate general creative-workflow coverage, authorship, independently calibrated false-positive rates or deployment performance. Reported storage includes the temporary index and probes.

## Blueprint gates still open

| Phase | Implemented in the candidate | Remaining production work |
| --- | --- | --- |
| 0–1 | Forward migration, streaming vault, version IDs, backup/restore, two-step orphan cleanup | Full project identity migration, database upgrade paths beyond bootstrap, concurrent crash and filesystem matrix, explicit version retirement |
| 2–3 | Detached signing, one-use trust approvals, decision history, verified ancestry, index repair and impact queries | Project-scoped roles, rotation and recovery ceremony, broad interoperability vectors, multi-output authoring, independently anchored audit and PROV validation |
| 4 | Bounded triangle inventory with material bindings, node and image digests, missing resources, URI restrictions and raster comparisons | Broader glTF features, external ingredient selection, calibrated mesh retrieval and alignment. Preview remains first primitive |
| 5 | Explicit selected capture, opt-in object IDs and duplicate handling, real headless GLB branch tests | Async handoff, durable event retries, evaluated mesh and dependency coverage, fully scripted Blender merge |
| 6 | Full, proof and selective packages, reviewed commit, conflict rejection and independent verification | Real optional C2PA integration and configured certificates unavailable. Additional hostile archive tests and parser isolation required |
| 7 | SQLite leased queue, cancellation, idempotent requests, locked CLI signing, local backup, guarded trust mutations | Queuing all expensive operations, comprehensive API surface, generated client contract, finer access controls, job retention and load tests |
| 8 | Lazy 3D, impact display, component inspector, selective exchange, lab and jobs, browser tests | Large-graph navigation, missing-node visualization, aligned overlays, complete settings and accessibility audit |
| 9 | Locked dependencies, local wheel, smoke data and CI configuration | Hosted CI execution, broader workloads and held-out families, CPU/RAM profiling, independent security review, third-party notices and owner licensing decision |

Do not deploy the listener to a network, treat user declarations as observed execution, grant trust based on a bundle alone, or describe native statements as C2PA credentials.
