# Foliograph

Local creative asset provenance studio, version 0.2.0rc3. Use trusted files on a single-user computer. See [release checks](RELEASE.md) for measured results and open production gates.

## Launch

Use Python 3.12 with uv and Node 22.20. From the FOLIOGRAPH directory run these commands in PowerShell.

```powershell
npm.cmd ci --prefix frontend
npm.cmd run build --prefix frontend
uv sync --locked --python 3.12
uv run foliograph init
uv run foliograph doctor
uv run foliograph demo
uv run foliograph studio
```

Visit [the local studio](http://127.0.0.1:18765). The first three steps install and build the application. Repeat only the studio command for normal use. Demo is optional and adds six new generated GLBs on each run. The current checkout already has the demo. Set FOLIO_HOME to a private absolute folder before starting both the CLI and studio to isolate a new library. Default storage is data under the current directory. Never expose this server through a tunnel.

In the demo, open Iris knot and select its parent nodes to explore the merge. Compare the fluted surface with the base and glaze. The components profile identifies the inspected subset. Solid edges show signed declarations and dashed edges show drafts. Green checks apply to individual evidence checks only. Demo signs with a fresh, ephemeral key for each run and never enrolls that key.

## Record your work

1. Run `uv run foliograph key generate` once. Use a unique long passphrase and protect your local folder with your user account permissions. Back up the encrypted signer.pem separately. Losing the passphrase prevents further signing with the key.
2. Use Import asset or `uv run foliograph import "model.glb"`. Save the version ID. For a derived asset use `uv run foliograph transform "edit.glb" --parent VERSION`. Repeat --parent for merges. Parent versions must be signed and belong to the same project.
3. Run `uv run foliograph sign VERSION`. Review the declarations before approving. The terminal unlocks the encrypted key for this process. Refresh the library. Use `uv run foliograph graph` to find IDs, or add --prov for a PROV-inspired JSON projection.
4. Independently confirm a fingerprint before running `uv run foliograph key trust FINGERPRINT`. Use `key revoke FINGERPRINT` to revoke across the entire workspace, including historical signatures. Times are claimed by the signer. No trusted timestamps.
5. Use `uv run foliograph verify VERSION --expected ROOT` with a separately retained manifest digest. A local database lookup alone cannot detect every substitution.

### Offline evidence

```powershell
uv run foliograph export VERSION package.zip
uv run foliograph bundle verify package.zip --expected ROOT --trust FINGERPRINT
```

Use a new destination each time. Export includes the reachable declared ancestors, file bytes and component snapshots. Check sharing rights and sensitive contents first. Add --proof to omit raw assets. Share the expected root and trusted fingerprints through an independent channel. On an installed offline machine use the foliograph executable directly. Bundle verification uses only explicit --trust and --revoke values. Exit 0 means anchored, trusted and complete for the declared scope. Exit 1 covers incomplete evidence, unknown or revoked signers and unanchored roots. Exit 2 covers invalid packages and CLI usage errors. Review ZIPs in Evidence to inspect without committing to the vault. No network fetch, extraction or script execution is required.

### Blender

Install [the single-file add-on](../blender_addon/foliograph_capture.py) from disk. In a saved, trusted scene select meshes in Object Mode, then open the Foliograph sidebar and create a checkpoint with GLB enabled. A new folder beside the scene contains a receipt and selection.glb. Confirm that the entire scene and selected export are appropriate to store. Run the following with your actual paths.

```powershell
uv run foliograph blender scene.blend checkpoint-folder/checkpoint.json checkpoint-folder/selection.glb
```

The command verifies both file digests against the receipt before prompting for authorization. It binds the receipt to the scene snapshot and signs a derived export claim. The receipt came from outside the signer, so both statements are user-declared. A failure after signing the scene can leave a valid standalone source version. For object continuity, explicitly choose Assign or repair selected object IDs before saving. After duplication, select the new copy alone, repair its ID and save. The add-on excludes external file contents unless Blender places them in the selected GLB.

## Evidence model

A signature authenticates a statement relative to its signing key. It cannot establish ownership, truth, the absence of omitted edits or complete creative history. Trust decisions are local. Candidate distances are comparison aids and never add ancestry. Foliograph uses native detached envelopes. The separate offline C2PA check supports embedded PNG and JPEG credentials up to 32 MiB.

### Related outputs and credentials

Run `uv run foliograph sign FIRST --together SECOND` to review several drafts from the same activity. Repeat --together for up to 32 total outputs. The combined declaration uses the first activity ID and time. All drafts must agree on parents, project, tool, operation, capture method and parameters. Signing binds every output to the same root.

Run `uv run foliograph c2pa verify photo.png --anchors roots.pem` to check an embedded credential against private roots. The studio offers an offline check without a custom trust file. Remote manifests and online revocation checks are disabled. Trusted verification exits 0, invalid evidence exits 2 and other reported results exit 1.

Use `uv run foliograph c2pa embed VERSION chain.pem encrypted-key.pem roots.pem new.png` with a signed native source, your ES256 certificate chain and encrypted private key. Keep the key outside the library. Enter the password only in the terminal. Review the new native draft separately. Preserve the original and both verification results. See [SDK settings](https://github.com/contentauth/c2pa-python/blob/main/docs/context-settings.md).

For a GLB, choose **Find similar meshes** or run `uv run foliograph similar VERSION --k 5`. Compare a candidate and enable the overlay when alignment passes. The first local triangle primitive drives this comparison. Reproduce the [mesh evaluation](mesh-study.json) with `uv run foliograph mesh-study`.

Raster inspection covers the first frame decoded to RGBA after EXIF orientation without ICC conversion. It records dimensions, pixel digest and a grayscale difference hash. New GLB captures inventory triangle primitives, local positions, indices, material bindings, embedded image digests, node metadata and unsupported extensions. The preview renders the first primitive only. Existing v1 snapshots retain their original coverage. Preview lighting is illustrative. Textures, animations, skinning and scene transforms are excluded from rendering. External glTF resources are never fetched. Unsupported generic files including .blend are retained as bytes only unless a checkpoint receipt is supplied.

## Recovery and limits

Run `uv run foliograph backup ../my-backup` to copy the SQLite database and referenced evidence to a new private directory outside the vault. Retain the printed digest separately. The backup excludes signing keys and cancels active jobs in the copy. Back up encrypted signing material separately. Restore only your own trusted backup using `uv run foliograph restore ../my-backup ../restored BACKUP_DIGEST`. Verify independently known roots before pointing FOLIO_HOME at the restored folder. Restore never replaces an existing folder.

Use `uv run foliograph rebuild` to inspect index differences. Review all reported manifest digests before using --apply. A rebuild may discover orphaned signed claims. Stop writers before maintenance. Use `uv run foliograph cleanup` for a dry run. To remove only the listed unreferenced blobs or component snapshots older than 24 hours, use `uv run foliograph cleanup --approve PLAN_DIGEST` and confirm. The plan is checked again. Signed claims are retained.

## Studio operations

- **Evidence** lets you omit selected blobs by digest. All signed statements and snapshots remain visible. To commit a full bundle, enter the independent root, review the report and choose Import reviewed bundle. Repeated imports of the same evidence are safe. A conflicting version ID blocks the transaction. The CLI equivalent is `uv run foliograph bundle import package.zip ROOT`.
- **Trust & keys** requires a one-time approval generated by `uv run foliograph authorize DECISION FINGERPRINT`. Review the exact fingerprint and action in the terminal. The code expires in two minutes. Direct CLI trust and revoke commands remain available.
- **Lab & jobs** shows recent work and readiness. Queue a fresh verification, run a three-seed raster benchmark, cancel queued or running jobs, and download results. The command `uv run foliograph research` prints the same benchmark format.
- **Declared impact** lists downstream versions connected through signed inputs. Use `uv run foliograph impact VERSION` for the corresponding JSON including missing bindings.

See [the design notes](ADR-001.md) for evidence and threat boundaries.

