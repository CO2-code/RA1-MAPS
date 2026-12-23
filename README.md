# RA1-MAPS

Resources and utilities for maintaining Red Alert 1 maps.

## Map list updater

The `tools/maplist_updater.py` script updates an existing map-list Excel workbook with SHA-1 hashes, UIName values, and missing PNG thumbnails from `.mpr` files.

Edit the four configuration constants at the top of the script to set the workbook path, maps folder, output path, and dry-run mode. Run it with:

```bat
py -3.8 tools\maplist_updater.py
```

It defaults to dry-run mode. Review the proposed changes, then set `DRY_RUN = False` to save the updated workbook.

See [the updater documentation](tools/README.md) for requirements and details.
