<div align="center">

# FOLIOGRAPH

**Trace a 3D asset from its first shape to its final material.**

[![Checks](https://github.com/KRAZATEC/FOLIOGRAPH/actions/workflows/checks.yml/badge.svg)](https://github.com/KRAZATEC/FOLIOGRAPH/actions/workflows/checks.yml)
[![Release candidate](https://img.shields.io/badge/0.2.0rc3-local%20studio-64dfc4?style=flat-square&labelColor=171b22)](docs/RELEASE.md)
[![Python](https://img.shields.io/badge/Python-3.12%E2%80%933.14-bba3ff?style=flat-square&labelColor=171b22)](pyproject.toml)

[**Rotate the model ↗**](docs/gallery/iris-knot.stl)　·　[**Explore the evidence**](#the-iris-knot)　·　[**Run locally**](#run-locally)　·　[**Read the guide**](docs/GUIDE.md)

[![Foliograph Studio showing the lavender Iris knot, its two parent branches and the evidence inspector](docs/gallery/studio.png)](docs/gallery/iris-knot.stl)

*Select the image to open the geometry in GitHub’s 3D viewer. Drag to orbit. The STL contains the shape only.*

</div>

Foliograph keeps a local history of creative work. Capture a file, sign a declaration about its inputs, and share a ZIP that a collaborator can verify offline. The studio shows file integrity, signer trust and declared ancestry separately.

## The Iris knot

Two artists start with the same smooth torus. One cuts grooves into the surface. The other changes the glaze. Which details survive the merge?

```mermaid
flowchart LR
  A["Torus base"] --> B["Fluted surface"]
  A --> C["Iris glaze"]
  B --> D["Iris knot"]
  C --> D
  classDef base fill:#20262e,color:#f5f7fa,stroke:#97a2b0
  classDef edit fill:#12332f,color:#cffbf1,stroke:#5be4c4
  classDef final fill:#342653,color:#f2eaff,stroke:#bba3ff,stroke-width:2px
  class A base
  class B,C edit
  class D final
```

<details>
<summary><strong>01　Compare the surfaces</strong> · What changed between Fluted surface and Iris knot?</summary>

[![Aligned teal wireframe against the fluted parent, showing a material change](docs/gallery/mesh-comparison.png)](docs/gallery/mesh-comparison.png)

The grooves line up. The measured surface distance is zero for this primitive, while the material fields differ. In the studio select **Iris knot → Find similar meshes → Fluted surface → Overlay aligned mesh**.

[Inspect the alignment code](foliograph/similarity.py) · [See the original demo inputs](foliograph/demo.py)

</details>

<details>
<summary><strong>02　Read the signature</strong> · Why does a valid signature have an unknown signer?</summary>

Each demo run creates a temporary key. The signature verifies against its public key. Your workspace has never endorsed that key, so the signer remains unknown. For real exchanges, confirm the fingerprint through a separate channel before granting trust.

[Explore verification](foliograph/evidence.py) · [Manage trust and rotation](docs/OPERATIONS.md)

</details>

<details>
<summary><strong>03　Follow a missing parent</strong> · Does missing evidence mean someone edited the file?</summary>

An unavailable parent leaves a gap in the declared history. A digest mismatch means the available bytes differ from the signed reference. The studio reports these outcomes independently. The isolated browser test demonstrates both with disposable copies.

[Walk through the browser test](scripts/browser_isolated.py) · [Review the bundle format](foliograph/bundle.py)

</details>

## Run locally

Use Git, [uv](https://docs.astral.sh/uv/) and Node.js 22.20 with npm. Choose your shell. Run the demo once per new library. Each run adds six synthetic assets.

<details open>
<summary><strong>Windows · PowerShell</strong></summary>

```powershell
git clone https://github.com/KRAZATEC/FOLIOGRAPH.git
cd FOLIOGRAPH
npm.cmd ci --prefix frontend
npm.cmd run build --prefix frontend
uv sync --locked --python 3.12
uv run foliograph init
uv run foliograph demo
uv run foliograph studio
```

</details>

<details>
<summary><strong>Linux · Bash</strong></summary>

```bash
git clone https://github.com/KRAZATEC/FOLIOGRAPH.git
cd FOLIOGRAPH
npm ci --prefix frontend
npm run build --prefix frontend
uv sync --locked --python 3.12
uv run foliograph init
uv run foliograph demo
uv run foliograph studio
```

</details>

[**Open the local studio →**](http://127.0.0.1:18765)　 Next time, run `uv run foliograph studio` from the project directory.

> [!IMPORTANT]
> Use a private single-user workstation and trusted inputs. Keep the listener on loopback. Store encrypted key backups separately. The release candidate has [known limits](docs/RELEASE.md).

## Try a workflow

| Goal | Start here | What you can inspect |
| --- | --- | --- |
| Capture a Blender scene | [Install the add-on](docs/GUIDE.md#blender) | Scene digest, selected objects, export and parent versions |
| Sign an edit | [Create your first declaration](docs/GUIDE.md#record-your-work) | Actor key, inputs, outputs and declared scope |
| Verify a collaborator’s ZIP | [Offline exchange](docs/GUIDE.md#offline-evidence) | Pinned root, signatures, missing files and changed bytes |
| Check an embedded credential | [C2PA for PNG and JPEG](docs/GUIDE.md#related-outputs-and-credentials) | Offline credential status and private trust anchors |
| Recover a library | [Operator guide](docs/OPERATIONS.md) | Backups, key rotation, audit history and recovery |

## Check the results

[Release ledger](docs/RELEASE.md) · [Security review scope](SECURITY.md) · [Workstation acceptance](docs/ACCEPTANCE.md)

<details>
<summary><strong>Extended RC3 study</strong> · 375 queries and 1,000 signed versions</summary>

The correct source ranked first 362 times and appeared in the top three for all 375 queries. The old distance cutoff missed 113 sources. Treat distances as a way to rank comparisons only.

The studio loads 48 versions at a time. Choose **Load older versions** to extend the searchable set. **Check declared impact** scans the signed graph on demand. With focus on the 3D canvas, use the arrows to orbit, plus and minus to zoom and Home to reset.

[Explore the results](docs/extended-study.json) · [Reproduce the workload](scripts/extended_study.py)

</details>

<details>
<summary><strong>Mesh search</strong> · 32 held-out queries across eight procedural families</summary>

The relevant source ranked first in all 32 queries. Nine queries also returned an unrelated mesh under the experimental cutoff. Similarity helps you choose what to inspect. Only a signed declaration connects versions in the evidence graph.

```sh
uv run foliograph mesh-study
```

[Query-level results](docs/mesh-study.json) · [Experiment design](foliograph/mesh_study.py)

</details>

<details>
<summary><strong>Integrity and recovery</strong> · Reproduce the checks</summary>

```sh
uv run ruff check
uv run python scripts/contracts.py --check
uv run pytest tests -q
uv run python scripts/crash_smoke.py
uv run foliograph research
```

RC3 runs 60 tests plus installed wheel and restore checks on Windows, Ubuntu and macOS. Edge and WebKit exercise keyboard navigation, accessibility and evidence exchange. The earlier RC2 Windows 100-claim run included a 50 MiB artifact and took 1.61 seconds to verify. Hardware, scope and limitations are in the [release ledger](docs/RELEASE.md).

[Raster trials](docs/rc2-raster.json) · [Workflow runs](https://github.com/KRAZATEC/FOLIOGRAPH/actions) · [API schema](docs/openapi.json)

</details>

---

[Back to top ↑](#foliograph)　·　[Design decisions](docs/ADR-001.md)　·　[Dependency notices](docs/THIRD_PARTY_NOTICES.txt)　·　[Report an issue](https://github.com/KRAZATEC/FOLIOGRAPH/issues/new)

[Proprietary · All rights reserved](LICENSE). Third-party notices apply to their respective dependencies.

