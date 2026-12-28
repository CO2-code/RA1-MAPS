# RA1 Map List Updater

A Python utility for maintaining the RA1 map-list Excel workbook. It scans Red Alert `.mpr` map files, reads their `[Basic]` metadata, calculates each file's SHA-1 hash, and updates the workbook.

## What it does

- Reads `Name=` from the map's `[Basic]` section and writes it to column F (`UIName`).
- Reads `GameMode=` (falling back to `GameModes=`) and selects the corresponding worksheet: `Popular`, `Standard`, `CounterStrike`, `Aftermath`, or `BestOf` (including map files marked `GameMode=Best Of`).
- Calculates the binary SHA-1 of each complete `.mpr` file and writes it to column E.
- Updates existing entries by **worksheet + filename**, so a filename appearing in different categories is handled independently.
- Adds maps that are not already listed in the matching worksheet.
- Looks for a matching PNG beside each map file (for example, `Popular\\X.mpr` and `Popular\\X.png`) and embeds it in column A when that row has no thumbnail.
- Fits columns E and F to their contents when saving.
- Keeps the updated all-modes workbook as the master output and also exports one standalone workbook per game mode, containing that mode's worksheet and its thumbnails.
- Leaves existing thumbnails and other populated cells alone.
- Defaults to a dry run. Set `DRY_RUN = False` only when ready to save.
- Creates a `.bak` copy of the original workbook before saving.

## Requirements

- Python 3.6 or newer
- `openpyxl`

For older Windows systems, this version is compatible with Python 3.6:

```bat
py -3.8 -m pip install openpyxl==3.0.10
```

## Paths

Edit these constants at the top of `maplist_updater.py` if your files are in different locations:

```python
WORKBOOK_PATH = r"C:\Maps\RA-MapList-NC_V1.xlsx"
MAPS_FOLDER = r"C:\Maps"
OUTPUT_PATH = r"C:\Maps\RA-MapList-NC_V1_updated.xlsx"
DRY_RUN = True
```

## Usage

Run the script:

```bat
py -3.8 maplist_updater.py
```

With `DRY_RUN = True`, it reports proposed updates, additions, and available thumbnails to embed. The workbook is not changed.

After reviewing the output, change `DRY_RUN = False` and run it again. The updated all-modes workbook is saved to `OUTPUT_PATH`; the original workbook remains untouched, and a `.bak` copy is created beside it before saving. The script also creates one smaller file beside the master output for each mode, named like `RA-MapList-NC_V1_updated_Popular.xlsx`, `RA-MapList-NC_V1_updated_Aftermath.xlsx`, and `RA-MapList-NC_V1_updated_BestOf.xlsx`.

## Notes

- The workbook must contain the worksheets `Popular`, `Standard`, `CounterStrike`, `Aftermath`, `BestOf`, and `TEMPLATE`.
- New entries are assigned using their map `GameMode`; the script does not infer whether a map belongs in the curated `Popular` list.
- Maps with an unsupported or missing game mode are reported as `SKIP`.
- The script processes `.mpr` files recursively, including files in subfolders.
- PNG thumbnails must have the same base filename as the map and be in the same folder.
- Review the saved workbook in Excel to confirm its formatting and embedded objects.


## MPMaps.ini Updater

The Python MPMaps updater is adapted to RA1. It scans the configured map folders, adds new map sections, removes stale listed maps, fills missing metadata, refreshes dimensions, validates the configuration, and rebuilds [MultiMaps] alphabetically by map description.

### Paths

Edit the constants at the top of mpmaps_updater.py:

```python
MAPS_FOLDER = r"C:\Maps"
PACKAGE_ROOT = MAPS_FOLDER
DRY_RUN = True
CREATE_BACKUP = True
```

Expected layout:

```text
C:\Maps\
    MPMaps.ini
    Popular\
    Standards\
    Counterstrike\
    Aftermath\
    Fight Night\
```

The folder names are used directly when building map keys: Standards and Fight Night are not renamed to Standard or BestOf. Missing folders are skipped and their existing entries are left untouched. Create an empty folder when you intentionally want all maps removed from that category.

PACKAGE_ROOT is the directory used to check paths such as CustomIniPath=INI\Map Code\Standard.ini. Set it to the RA1 package directory if that directory is different from C:\Maps. Missing CustomIniPath files are reported as warnings and are not modified.

### What it updates

- Adds new map sections from the map's [Basic] and [Map] data, plus up to eight starting waypoints.
- For existing sections, refreshes X, Y, Width, and Height, and fills only missing metadata. Existing non-empty curated values are preserved.
- Removes a stale map section only when its folder exists, the map is listed in [MultiMaps], and its .mpr file is no longer present.
- Rebuilds [MultiMaps] with sequential numeric keys, sorted by Description, while retaining entries outside the managed folders.
- Checks [GameModes], playable-mode sections, CustomIniPath files, forced-spawn references, map metadata, player limits, dimensions, waypoints, duplicate descriptions, broken map references, and orphaned sections.
- Automatically appends playable modes found in map files to [GameModes] when a matching mode configuration section already exists. It does not invent the required UIName, CustomIniPath, or ForcedSpawnIniOptions configuration; missing mode sections are reported for manual setup.
- Preserves existing [GameModes] entries, game-mode definitions, forced-spawn settings, and unrelated/custom sections. Existing modes are never removed just because no maps currently use them.

Popular is treated as a map category, not a playable entry in [GameModes]. Best Of is synchronized as a playable mode when maps use it and a matching [Best Of] configuration section exists. The updater does not create that mode section automatically because its CustomIniPath and forced-spawn settings must be configured deliberately.

### Usage

Run with Python 3.6 or newer:

```bat
py -3.8 mpmaps_updater.py
```


Run the unit tests from the `tools` directory:

```bat
py -3.8 -m unittest -v test_mpmaps_updater.py
```

Review the proposed changes and validation warnings while DRY_RUN = True. Set it to False to write the updated MPMaps.ini. A .bak backup is created first when CREATE_BACKUP = True. Validation errors stop the write; warnings are reported but do not automatically block safe map-list changes.

The updater does not delete unlisted map sections. Those are reported as orphans for manual review, so an unreferenced custom section is not removed automatically.
