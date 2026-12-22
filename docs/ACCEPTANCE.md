# Workstation acceptance

Record the exact commit, package digest, OS build, CPU architecture, Blender version and browser for each run. Keep operational records outside the repository. A hosted run exercises the software in CI. The physical Mac check requires a person with access to the target workstation.

## Physical macOS

1. In a clean checkout install Node 22, uv and the locked packages. Run the [setup](../README.md#run-locally) with a fresh private FOLIO_HOME.
2. Run `uv run pytest tests`, `uv run playwright install webkit` and `FOLIO_TEST_WEBKIT=1 uv run python scripts/browser_isolated.py`. Test Safari separately with hardware acceleration and VoiceOver.
3. Tab from the skip link into the asset library. Check search, paging, the 3D canvas with arrows, plus, minus and Home, and the keyboard order of graph nodes. Open each dialog, verify its accessible name, dismiss with Escape and check focus return. Test zoom at 200 percent and reduced motion.
4. In a factory Blender scene run the [branch and merge smoke test](../scripts/blender_smoke.py). Use its printed checkpoint path with `uv run python scripts/offline_smoke.py PATH`. Verify the exported evidence from a separate workspace and compare the independently saved root and fingerprint.
5. Test backup and restore on the target filesystem. Record failures and repeat after remediation. Do not include user assets in the report.

## Production credential

Obtain a signing certificate through the organization's authorized provider. Keep the encrypted ES256 private key and chain outside the repository and vault. Confirm the root independently. Use the terminal on the signing workstation.

```sh
uv run foliograph c2pa preflight chain.pem encrypted-key.pem roots.pem
```

After confirmation the command signs two temporary images in memory, validates against the supplied roots and prints certificate fingerprint, expiration and PNG/JPEG results. Confirm the fingerprint and validity window. No private bytes go to the browser. This checks the configured chain only. Public trust and current revocation status require separate validation by the intended recipient. Run an approved end-to-end exchange with a new output and a separate verifier before relying on the credential.

## Release evidence

Retain the physical Mac results, the [independent review](../SECURITY.md), the approved signer fingerprint, the artifact digest and the intended deployment scope together. The [proprietary license](../LICENSE) covers the project. Check third-party notices before any redistribution.
