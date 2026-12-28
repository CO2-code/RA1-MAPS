import gc
import hashlib
from copy import copy, deepcopy
from io import BytesIO
import os
import re
import shutil
import sys

import openpyxl
from openpyxl.drawing.image import Image as XLImage


WORKBOOK_PATH = r"C:\Maps\RA-MapList-NC_V1.xlsx"
MAPS_FOLDER = r"C:\Maps"
OUTPUT_PATH = r"C:\Maps\RA-MapList-NC_V1_updated.xlsx"
DRY_RUN = True


MAP_SHEETS = {
    "popular": "Popular",
    "standard": "Standard",
    "counterstrike": "CounterStrike",
    "counter strike": "CounterStrike",
    "aftermath": "Aftermath",
    "best of": "BestOf",
    "bestof": "BestOf",
}

CATEGORY_LABELS = {
    "Popular": "Popular",
    "Standard": "Standard",
    "CounterStrike": "counter strike",
    "Aftermath": "After\nmath",
    "BestOf": "Best Of",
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


def has_thumbnail(sheet, row):
    for image in sheet._images:
        anchor = image.anchor
        if not isinstance(anchor, str):
            if anchor._from.col == 0 and anchor._from.row == row - 1:
                return True
    return False


def add_thumbnail(sheet, image_path, row):
    if not os.path.isfile(image_path) or has_thumbnail(sheet, row):
        return False

    image = XLImage(image_path)
    column_width = sheet.column_dimensions["A"].width or 13
    row_height = sheet.row_dimensions[row].height or 60
    max_width = max(1, column_width * 7 + 5)
    max_height = max(1, row_height * 4 / 3)
    scale = min(max_width / image.width, max_height / image.height, 1)

    image.width = max(1, int(image.width * scale))
    image.height = max(1, int(image.height * scale))
    sheet.add_image(image, "A" + str(row))
    return True


def fit_hash_and_name_columns(workbook):
    for sheet_name in sorted(set(MAP_SHEETS.values())):
        sheet = workbook[sheet_name]
        for column in (5, 6):
            longest = 0
            for row in range(1, sheet.max_row + 1):
                value = sheet.cell(row, column).value
                if value is not None:
                    longest = max(longest, len(str(value)))
            sheet.column_dimensions[openpyxl.utils.get_column_letter(column)].width = min(255, max(12, longest + 2))


def copy_style(source, target):
    if source.has_style:
        target.font = copy(source.font)
        target.fill = copy(source.fill)
        target.border = copy(source.border)
        target.alignment = copy(source.alignment)
        target.number_format = source.number_format
        target.protection = copy(source.protection)


def copy_worksheet(source_sheet, target_sheet):
    target_sheet.title = source_sheet.title

    for row in source_sheet.iter_rows():
        for source_cell in row:
            target_cell = target_sheet.cell(
                row=source_cell.row,
                column=source_cell.column,
                value=source_cell.value,
            )
            copy_style(source_cell, target_cell)

            if source_cell.hyperlink:
                target_cell.hyperlink = copy(source_cell.hyperlink)

            if source_cell.comment:
                target_cell.comment = copy(source_cell.comment)

    for index, source_dimension in source_sheet.row_dimensions.items():
        target_dimension = target_sheet.row_dimensions[index]
        target_dimension.height = source_dimension.height
        target_dimension.hidden = source_dimension.hidden
        target_dimension.outlineLevel = source_dimension.outlineLevel
        target_dimension.collapsed = source_dimension.collapsed
        target_dimension.thickTop = source_dimension.thickTop
        target_dimension.thickBot = source_dimension.thickBot
        copy_style(source_dimension, target_dimension)

    for key, source_dimension in source_sheet.column_dimensions.items():
        target_dimension = target_sheet.column_dimensions[key]
        target_dimension.width = source_dimension.width
        target_dimension.hidden = source_dimension.hidden
        target_dimension.bestFit = source_dimension.bestFit
        target_dimension.outlineLevel = source_dimension.outlineLevel
        target_dimension.collapsed = source_dimension.collapsed
        target_dimension.min = source_dimension.min
        target_dimension.max = source_dimension.max
        copy_style(source_dimension, target_dimension)

    for merged_range in source_sheet.merged_cells.ranges:
        target_sheet.merge_cells(str(merged_range))

    target_sheet.sheet_format = copy(source_sheet.sheet_format)
    target_sheet.sheet_properties = copy(source_sheet.sheet_properties)
    target_sheet.page_margins = copy(source_sheet.page_margins)
    target_sheet.page_setup = copy(source_sheet.page_setup)
    target_sheet.print_options = copy(source_sheet.print_options)
    target_sheet.freeze_panes = source_sheet.freeze_panes
    target_sheet.auto_filter.ref = source_sheet.auto_filter.ref
    target_sheet.sheet_state = source_sheet.sheet_state
    target_sheet.sheet_view.showGridLines = source_sheet.sheet_view.showGridLines
    target_sheet.sheet_view.zoomScale = source_sheet.sheet_view.zoomScale
    target_sheet.sheet_view.zoomScaleNormal = source_sheet.sheet_view.zoomScaleNormal
    target_sheet.sheet_view.rightToLeft = source_sheet.sheet_view.rightToLeft

    if source_sheet.print_area:
        target_sheet.print_area = source_sheet.print_area

    if source_sheet.print_title_rows:
        target_sheet.print_title_rows = source_sheet.print_title_rows

    if source_sheet.print_title_cols:
        target_sheet.print_title_cols = source_sheet.print_title_cols

    target_sheet.conditional_formatting = copy(source_sheet.conditional_formatting)
    target_sheet.data_validations = copy(source_sheet.data_validations)

    for source_image in source_sheet._images:
        image_data = source_image._data()
        target_image = XLImage(BytesIO(image_data))
        target_image.width = source_image.width
        target_image.height = source_image.height
        target_image.anchor = deepcopy(source_image.anchor)
        target_sheet.add_image(target_image)


def export_split_workbooks(output_path):
    workbook = openpyxl.load_workbook(output_path)
    output_directory = os.path.dirname(output_path) or os.curdir
    output_stem = os.path.splitext(os.path.basename(output_path))[0]

    for sheet_name in sorted(set(MAP_SHEETS.values())):
        split_workbook = openpyxl.Workbook()
        split_sheet = split_workbook.active
        copy_worksheet(workbook[sheet_name], split_sheet)
        split_workbook.properties = copy(workbook.properties)

        split_path = os.path.join(
            output_directory,
            output_stem + "_" + sheet_name + ".xlsx",
        )
        split_workbook.save(split_path)
        print("Exported:", split_path)

    workbook.close()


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
    images_added = 0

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
            sheet = workbook[sheet_name]
            if not dry_run:
                sheet.cell(row, 5).value = file_hash
                sheet.cell(row, 6).value = ui_name or None

            image_path = os.path.splitext(path)[0] + ".png"
            if os.path.isfile(image_path) and not has_thumbnail(sheet, row):
                if dry_run:
                    print("IMAGE:", filename, "->", os.path.basename(image_path))
                    images_added += 1
                elif add_thumbnail(sheet, image_path, row):
                    print("IMAGE:", filename, "->", os.path.basename(image_path))
                    images_added += 1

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

        image_path = os.path.splitext(path)[0] + ".png"
        if os.path.isfile(image_path):
            if dry_run:
                print("IMAGE:", filename, "->", os.path.basename(image_path))
                images_added += 1
            elif add_thumbnail(sheet, image_path, new_row):
                print("IMAGE:", filename, "->", os.path.basename(image_path))
                images_added += 1

        existing[key] = new_row
        print("ADD:", filename, "->", sheet_name)
        added += 1

    print()
    print("Updated:", updated)
    print("Added:", added)
    print("Skipped:", skipped)
    print("Errors:", errors)
    print("Images to embed:" if dry_run else "Images embedded:", images_added)

    if dry_run:
        print("\nDRY RUN: workbook was not changed.")
        return

    fit_hash_and_name_columns(workbook)

    backup_path = workbook_path + ".bak"

    if not os.path.exists(backup_path):
        shutil.copy2(workbook_path, backup_path)

    workbook.save(output_path)
    print("\nSaved master workbook:", output_path)
    print("Original backup:", backup_path)
    template = None
    sheet = None
    workbook.close()
    del workbook
    gc.collect()
    export_split_workbooks(output_path)



def main():
    try:
        update_workbook(
            os.path.abspath(WORKBOOK_PATH),
            os.path.abspath(MAPS_FOLDER),
            os.path.abspath(OUTPUT_PATH),
            DRY_RUN,
        )
    except Exception as error:
        print("FAILED:", error)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
