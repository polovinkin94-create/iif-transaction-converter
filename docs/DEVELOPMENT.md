# Developer install, release and recovery

**Candidate version:** 1.1.0. Core: Python 3.10+; standard library only. CI source-test matrix: Python 3.10–3.12. Local clean packaging validation uses the installed Python version recorded in the build evidence. Cross-platform/remote CI is a configured gate, not proof of an executed hosted build.

## Clean delivery build

From an owner-authorized source checkout or archive, create a virtual environment, activate it, install the build tools, build and check distributions:

```bash
python -m venv .venv-build
source .venv-build/bin/activate
python -m pip install build twine
python -m build --outdir ../private-release
python -m twine check ../private-release/*
python -m unittest discover -s tests -v
```

Windows PowerShell activation: `.venv-build\Scripts\Activate.ps1`. Build tools require package downloads; the installed core does not. For an offline environment with setuptools and wheel already present, an alternative is calling the PEP 517 backend build functions for sdist/wheel. Do not upload any artifact to a registry or GitHub until ownership and redistribution rights are reviewed. Archive checksums and build environment versions alongside the private artifact; build output is not itself a cryptographic proof of source identity. A verified fresh source copy, no generated financial files, and a successful package install are release prerequisites.

## Install and smoke test the actual wheel

Create a clean venv in a different working directory, then install the specific wheel filename from the owner-approved release folder. No network or runtime dependencies are required.

```bash
python -m venv .venv-runtime
source .venv-runtime/bin/activate
python -m pip install --no-index --no-deps /path/to/approved-release.whl
iif-converter-demo --out demo
iif-converter demo/clean.iif --out review-clean --adapter quickbooks-online --config demo/quickbooks-online-demo.json
```

Use `python -m pip show iif-transaction-converter` to inspect installed version. The tool is usable locally without any employer configuration, real credentials or provider access.

## Safe work and backups

- Keep the source tree, private working data, config, credentials, and generated outputs separate. Use a private OS-account-controlled directory outside the source tree; do not place live financial files in Git, build artifacts, issue reports, cloud sharing, logs, or example folders.
- Save complete source plus pyproject, lock or record build-tool versions, docs, tests, and package artifact in an owner-controlled versioned backup. Record SHA-256 checksums; restore into a **new** empty directory, check the archive contents and checksum, recreate the venv and run the same source tests and installed CLI smoke checks. Keep previous known-good versions; never overwrite the only copy.
- Back up local input files and output review evidence separately, with permissions and encryption appropriate for financial data. Retain source lineage and input hashes privately; a content hash is evidence of byte identity, not source truth or authorization.
- Review schema/version changes before restoring production-like data; no automatic migration or external posting is implied. Do not manually alter audit or review records to force a result.

This converter has no database. Preserve each source IIF file, destination config, generator seed for synthetic examples, all generated output, original input checksum and review/manifest together in a private folder. Review lineage is the original source document/split identifier and destination file/row, not an external posting confirmation. [Input schema](INPUT.md) and [Adapter guide](ADAPTERS.md) define the supported input and destination contract. Restore inputs/config to a fresh directory and rerun to a new output directory; compare counts, exceptions and checksums to the recorded baseline before considering any authorized test-company import.
