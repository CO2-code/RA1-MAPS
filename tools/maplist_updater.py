import argparse
import hashlib
import os
import re
import shutil
import sys

import openpyxl


MAP_SHEETS = {
    "popular": "Popular",
    "standard": "Standard",
    "counterstrike": "CounterStrike",
    "counter strike": "CounterStrike",
    "aftermath": "Aftermath",
}

CATEGORY_LABELS = {
    "Popular": "Popular",
    "Standard": "Standard",
    "CounterStrike": "counter strike",
    "Aftermath": "After\nmath",
}


def normalize_name(value):
    value = os.path.splitext(str(value))[0].lower().strip()
    return re.sub(r"\s+", "_", value)


def sha1_of_file(path):
    digest = hashlib.sha1()
    with open(path, "rb") as file_handle:
        for chunk in iter(lambda: file_handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_map_info(path):
    content = None

    for encoding in ("utf-8-sig", "utf-16", "cp1252", "latin-1"):
        try:
            with open(path, "r", encoding=encoding) as file_handle:
                content = file_handle.read()
            break
        except UnicodeError:
            continue

    if content is None:
        return "", ""

    section = ""
    basic = {}

    for line in content.splitlines():
        line = line.strip()

        if not line or line.startswith((";", "#")):
            continue

        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1].strip().lower()
            continue

        if section == "basic" and "=" in line:
            key, value = line.split("=", 1)
            basic[key.strip().lower()] = value.strip()

    ui_name = basic.get("name", "")
    game_mode = basic.get("gamemode", "")

    if not game_mode:
        game_mode = basic.get("gamemodes", "")

    return ui_name, game_mode


def copy_row_style(sheet, template, target_row):
    source_row = 1

    for column in range(1, 7):
        source = template.cell(source_row, column)
        target = sheet.cell(target_row, column)

        if source.has_style:
            target._style = source._style

        if source.number_format:
            target.number_format = source.number_format

    height = template.row_dimensions[source_row].height

    if height is not None:
        sheet.row_dimensions[target_row].height = height


def last_data_row(sheet):
    last_row = 0

    for row in range(1, sheet.max_row + 1):
        if sheet.cell(row, 2).value not in (None, ""):
            last_row = row

    return last_row


def update_workbook(workbook_path, maps_folder, output_path, dry_run):
    if not os.path.isfile(workbook_path):
        raise FileNotFoundError("Workbook not found: " + workbook_path)

    if not os.path.isdir(maps_folder):
        raise FileNotFoundError("Maps folder not found: " + maps_folder)

    if os.path.abspath(workbook_path) == os.path.abspath(output_path):
        raise ValueError("Output path must be different from the original workbook.")

    workbook = openpyxl.load_workbook(workbook_path)

    required_sheets = set(MAP_SHEETS.values()) | {"TEMPLATE"}
    missing_sheets = required_sheets.difference(workbook.sheetnames)

    if missing_sheets:
        raise ValueError("Missing workbook sheets: " + ", ".join(sorted(missing_sheets)))

    template = workbook["TEMPLATE"]
    existing = {}

    for sheet_name in sorted(set(MAP_SHEETS.values())):
        sheet = workbook[sheet_name]
        for row in range(1, sheet.max_row + 1):
            filename = sheet.cell(row, 2).value
            if filename:
                existing[(sheet_name, normalize_name(filename))] = row

    map_files = []

    for root, directories, filenames in os.walk(maps_folder):
        directories.sort()
        for filename in filenames:
            if filename.lower().endswith(".mpr"):
                map_files.append(os.path.join(root, filename))

    map_files.sort(key=lambda path: path.lower())

    updated = 0
    added = 0
    skipped = 0
    errors = 0

    for path in map_files:
        filename = os.path.basename(path)
        map_key = normalize_name(filename)

        try:
            ui_name, game_mode = read_map_info(path)
            file_hash = sha1_of_file(path)
        except Exception as error:
            print("ERROR:", filename, "-", error)
            errors += 1
            continue

        sheet_name = MAP_SHEETS.get(game_mode.strip().lower())

        if not sheet_name:
            print("SKIP: unsupported GameMode:", filename, repr(game_mode))
            skipped += 1
            continue

        key = (sheet_name, map_key)

        if key in existing:
            row = existing[key]
            if not dry_run:
                sheet = workbook[sheet_name]
                sheet.cell(row, 5).value = file_hash
                sheet.cell(row, 6).value = ui_name or None

            print("UPDATE:", filename, "->", sheet_name)
            updated += 1
            continue

        sheet = workbook[sheet_name]
        new_row = last_data_row(sheet) + 1

        if not dry_run:
            copy_row_style(sheet, template, new_row)
            sheet.cell(new_row, 2).value = os.path.splitext(filename)[0]
            sheet.cell(new_row, 3).value = CATEGORY_LABELS[sheet_name]
            sheet.cell(new_row, 5).value = file_hash
            sheet.cell(new_row, 6).value = ui_name or None

        existing[key] = new_row
        print("ADD:", filename, "->", sheet_name)
        added += 1

    print()
    print("Updated:", updated)
    print("Added:", added)
    print("Skipped:", skipped)
    print("Errors:", errors)

    if dry_run:
        print("\nDRY RUN: workbook was not changed.")
        return

    backup_path = workbook_path + ".bak"

    if not os.path.exists(backup_path):
        shutil.copy2(workbook_path, backup_path)

    workbook.save(output_path)
    print("\nSaved:", output_path)
    print("Original backup:", backup_path)


def main():
    parser = argparse.ArgumentParser(
        description="Update RA1 map list SHA-1 hashes and UIName values."
    )
    parser.add_argument("--workbook", required=True, help="Path to the map list .xlsx file.")
    parser.add_argument("--maps", required=True, help="Folder containing .mpr files.")
    parser.add_argument("--output", required=True, help="Path for the updated .xlsx file.")
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Save changes. Without this option, only a dry run is performed.",
    )
    args = parser.parse_args()

    try:
        update_workbook(
            os.path.abspath(args.workbook),
            os.path.abspath(args.maps),
            os.path.abspath(args.output),
            not args.apply,
        )
    except Exception as error:
        print("FAILED:", error)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
