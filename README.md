# RA1-MAPS

Resources and utilities for maintaining Red Alert 1 maps.

## Map list updater

The `tools/maplist_updater.py` script updates an existing map-list Excel workbook with SHA-1 hashes and UIName values extracted from `.mpr` files.

See [the updater documentation](tools/README.md) for requirements, setup, and usage.

The updater runs in dry-run mode by default. Use `--apply` only after reviewing the proposed changes.
