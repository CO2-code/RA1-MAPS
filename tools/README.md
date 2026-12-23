# RA1 Map List Updater

A Python utility for maintaining the RA1 map-list Excel workbook. It scans Red Alert `.mpr` map files, reads their `[Basic]` metadata, calculates each file's SHA-1 hash, and updates the workbook.

## What it does

- Reads `Name=` from the map's `[Basic]` section and writes it to column F (`UIName`).
- Reads `GameMode=` (falling back to `GameModes=`) and selects the corresponding worksheet: `Popular`, `Standard`, `CounterStrike`, or `Aftermath`.
- Calculates the binary SHA-1 of each complete `.mpr` file and writes it to column E.
- Updates existing entries by **worksheet + filename**, so a filename appearing in different categories is handled independently.
- Adds maps that are not already listed in the matching worksheet.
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

With `DRY_RUN = True`, it only reports the proposed `UPDATE`, `ADD`, `SKIP`, and `ERROR` operations. The workbook is not changed.

After reviewing the output, change `DRY_RUN = False` and run it again. The updated workbook is saved to `OUTPUT_PATH`; the original workbook remains untouched, and a `.bak` copy is created beside it before saving.

## Notes

- The workbook must contain the worksheets `Popular`, `Standard`, `CounterStrike`, `Aftermath`, and `TEMPLATE`.
- New entries are assigned using their map `GameMode`; the script does not infer whether a map belongs in the curated `Popular` list.
- Maps with an unsupported or missing game mode are reported as `SKIP`.
- The script processes `.mpr` files recursively, including files in subfolders.
- Review the saved workbook in Excel to confirm its formatting and embedded objects.
