# RA1 Map List Updater

A Python utility for maintaining the RA1 map-list Excel workbook. It scans Red Alert `.mpr` map files, reads their `[Basic]` metadata, calculates each file's SHA-1 hash, and updates the workbook.

## What it does

- Reads `Name=` from the map's `[Basic]` section and writes it to column F (`UIName`).
- Reads `GameMode=` (falling back to `GameModes=`) and selects the corresponding worksheet: `Popular`, `Standard`, `CounterStrike`, or `Aftermath`.
- Calculates the binary SHA-1 of each complete `.mpr` file and writes it to column E.
- Updates existing entries by **worksheet + filename**, so a filename appearing in different categories is handled independently.
- Adds maps that are not already listed in the matching worksheet.
- Leaves existing thumbnails and other populated cells alone.
- Defaults to a dry run. Saving requires the `--apply` option.
- Creates a `.bak` copy of the original workbook before saving.

## Requirements

- Python 3.6 or newer
- `openpyxl`

For older Windows systems, this version is compatible with Python 3.6:

```bat
py -3.8 -m pip install openpyxl==3.0.10
```

## Usage

First, run a dry run:

```bat
py -3.8 maplist_updater.py --workbook "C:\path\to\map-list.xlsx" --maps "C:\path\to\maps" --output "C:\path\to\map-list-updated.xlsx"
```

Review the `UPDATE`, `ADD`, `SKIP`, and `ERROR` lines and the totals. The workbook is not changed during a dry run.

When the output looks correct, repeat the command with `--apply`:

```bat
py -3.8 maplist_updater.py --workbook "C:\path\to\map-list.xlsx" --maps "C:\path\to\maps" --output "C:\path\to\map-list-updated.xlsx" --apply
```

The original workbook remains untouched. A backup named `map-list.xlsx.bak` is created beside it before the updated workbook is saved.

## Notes

- The workbook must contain the worksheets `Popular`, `Standard`, `CounterStrike`, `Aftermath`, and `TEMPLATE`.
- New entries are assigned using their map `GameMode`; the script does not infer whether a map belongs in the curated `Popular` list.
- Maps with an unsupported or missing game mode are reported as `SKIP`.
- The script processes `.mpr` files recursively, including files in subfolders.
- Keep a separate copy of important workbooks before running tools that modify them. Review the saved workbook in Excel to confirm its formatting and embedded objects.
