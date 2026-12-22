# Security and release review

Foliograph runs on loopback for one trusted workstation user. Keep the vault on a private local volume. Do not expose the service through a tunnel, shared proxy or public network. Do not put credentials in this checkout.

## Reporting

Contact the repository owner privately with the affected version, operating system and a description of the impact. Use generated samples. Exclude real assets, certificates, encrypted keys, account identifiers and local paths from reports.

## RC3 internal checks

The HTTP service checks host, origin, fetch metadata, request size and mutation headers. Policy changes require separate authorization. Validation errors omit field values. Responses include no-store, same-origin resource and no-referrer policies. Uploads, previews, mesh comparison decoding and embedded credential inspection use disposable worker processes. These share the operating system account with the service. The CLI assumes local trusted inputs. Worker resource limits differ by OS.

Run the following from the project root after building the frontend. Keep the generated requirements file outside the working tree or under the ignored data directory.

```sh
uv run pytest tests/test_boundaries.py tests/test_release.py tests/test_credentials.py tests/test_scope.py
npm audit --prefix frontend
uv export --locked --no-dev --no-emit-project --output-file data/runtime.txt
uvx pip-audit -r data/runtime.txt --disable-pip --require-hashes
```

The initial RC3 npm audit returned zero findings. The Python runtime audit reported [CVE-2026-137940](https://bugzilla.redhat.com/show_bug.cgi?id=CVE-2026-137940) in Pillow 13.0.0 with no fix version listed. The advisory concerns ImageMath arithmetic. The application calls no ImageMath operations and opens only JPEG, PNG or WebP with an explicit decoder matching the extension. Regression tests reject TIFF and other mislabeled images. Keep the finding open for dependency updates and repeat the audit before release.

## Independent review scope

The reviewer should use the exact commit and wheel digest. Review local authorization, same-origin checks, upload and archive boundaries, parser resource controls, trust rotation and revocation, SQLite migrations, backup recovery, C2PA key handling and package dependencies. Record findings, disposition, retest results, reviewer identity and date in a private report. No independent assessment has been received.
