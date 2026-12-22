# Operator guide

## Private workstation

Keep the data directory private and on a local disk supporting hard links. Use a dedicated Windows account and encrypted disk if assets are sensitive. Use the same FOLIO_HOME for the CLI and studio. The default listener is http://127.0.0.1:18765. FOLIO_PORT accepts a private port from 1024 to 65535. This release has no multi-user isolation. Do not put it behind a proxy or make it publicly reachable.

The installed wheel contains the studio. For a fresh virtual environment, install the wheel and its dependencies, then run foliograph init and foliograph studio. The Blender add-on is separate. See the project README for running from source.

## Evidence handling

1. Capture the original file, review the full draft and sign in the terminal. Keep each root digest separately in a trusted register.
2. Record edited files with explicit parent versions. Check the manifest references and capture method. Imported or hand-entered statements can be wrong even when signatures validate.
3. Before sharing, inspect each named asset, snapshot and ancestor. Omission operates on shared blob digests. It does not remove signed names, annotations, component summaries or metadata. A supplied archive digest detects review-to-commit changes. The separately pinned root prevents selecting another statement.
4. Confirm public key fingerprints out of band. A valid signature with an unknown key has no local endorsement. Global revocation applies to all claims under that key. Preserve the reason externally.
5. If signing material is suspected compromised, stop using the key, revoke its fingerprint and retain the original evidence. Create a fresh private workspace and signer. Re-enroll only independently confirmed keys. There is no automatic cross-signing or trusted timestamp service.

## Scoped trust and rotation

The studio manages global decisions. For a single activity use `foliograph key scope FINGERPRINT trust Studio EDIT "Reviewed locally"`. Decisions accept trust, revoke or forget. Scope uses the exact signed project label and IMPORT, EDIT, MERGE, EXPORT or a quoted wildcard. A matching revoke takes precedence. A project label can be reused by another author, so always check the fingerprint.

Run `foliograph key audit` and keep the resulting checkpoint outside the vault. Provide that value later with `foliograph key audit --checkpoint VALUE`. The audit compares the log prefix to your checkpoint and checks the effective policy against the decision history. Without an external record a rewritten history may escape detection.

For planned replacement stop other writers and run `foliograph key rotate`. Store the previous encrypted backup separately and verify access to the new key before resuming. Evaluate the new fingerprint separately. Historical signatures remain linked to the original key.

For Blender branches use `foliograph blender SCENE RECEIPT GLB --parent VERSION` and repeat --parent for a merge. An unchanged receipt retries the same event. Preserve the checkpoint directory and its matching saved scene until both declarations verify. A retry with changed inputs or a different signing key can be rejected.

## Health and incidents

Use foliograph doctor and the Lab & jobs panel. For stalled jobs, check worker availability, queue depth, storage and database integrity. Cancel unwanted work. After restarting the studio, allow the lease to expire. An expired worker cannot publish a result over another attempt. After three expired attempts create a new request following diagnosis. A successful verification job can report invalid evidence. Examine the result.

For mismatches stop writes and retain a separate copy of the affected workspace. Check known external root digests using an independent machine. Use impact to identify downstream claims to recheck. Missing evidence is distinct from changed bytes. Rebuild may repair a mapping, never corrupted bytes. Restore only to a fresh directory. Do not run cleanup during recovery.

## Repeatable release checks

Build the frontend before uv sync and wheel creation. Run the tests with a clean FOLIO_HOME. The isolated browser script always creates its own temporary workspace on port 18766. The studio smoke script expects a running, seeded test library on 18765. It queues a research run and writes screenshots under data. The Blender smoke script uses a factory scene and writes a unique subdirectory there. Pass its printed checkpoint folder to offline_smoke.py.

For a packaging test create a new Python 3.12 virtual environment outside the source tree. Install runtime dependencies from uv export --locked --no-dev --no-emit-project with hash checks. Install the built wheel with --no-deps. Run that interpreter with -I scripts/release_smoke.py to exclude the checkout from imports. Record the wheel SHA-256 independently. A package digest alone does not identify the publisher.
