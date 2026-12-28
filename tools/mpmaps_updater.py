import configparser
import os
import re
import shutil
import sys
from collections import OrderedDict

MAPS_FOLDER = r"C:\Maps"
MPMAPS_PATH = os.path.join(MAPS_FOLDER, "MPMaps.ini")
DRY_RUN = True
CREATE_BACKUP = True
MAP_KEY_PREFIX = "Maps"

MAP_FOLDERS = [
    "Popular",
    "Standard",
    "Standards",
    "Counterstrike",
    "Aftermath",
    "BestOf"
]

SECTION_FIELDS = [
    "Name", "Description", "Author", "GameModes", "MinPlayers",
    "MaxPlayers", "EnforceMaxPlayers", "Briefing",
    "ForceRandomStartLocations", "Size", "LocalSize",
    "X", "Y", "Width", "Height"
]


def read_ini(path):
    parser = configparser.ConfigParser(
        dict_type=OrderedDict,
        interpolation=None,
        strict=False
    )
    parser.optionxform = str
    with open(path, "r", encoding="utf-8-sig") as handle:
        parser.read_file(handle)
    return parser


def write_ini(parser, path):
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        parser.write(handle, space_around_delimiters=False)


def section_dict(parser, section):
    if not parser.has_section(section):
        return OrderedDict()
    return OrderedDict(parser.items(section, raw=True))


def map_key(path):
    relative = os.path.relpath(path, MAPS_FOLDER)
    relative = os.path.splitext(relative)[0]
    parts = relative.replace("/", "\\").split("\\")
    if parts and parts[0].lower() == "standard":
        parts[0] = "Standards"
    return MAP_KEY_PREFIX + "\\" + "\\".join(parts)


def parse_map(path):
    parser = read_ini(path)
    basic = section_dict(parser, "Basic")
    map_data = section_dict(parser, "Map")
    header = section_dict(parser, "Header")
    waypoints = section_dict(parser, "Waypoints")

    name = basic.get("Name", "").strip()
    game_mode = basic.get("GameMode", basic.get("GameModes", "")).strip()
    if not name or not game_mode:
        raise ValueError("Missing [Basic] Name or GameMode")

    section = OrderedDict()
    for key in SECTION_FIELDS:
        if key in basic:
            section[key] = basic[key]
        elif key in map_data:
            section[key] = map_data[key]

    section["Description"] = name
    section.pop("Name", None)
    section["GameModes"] = ",".join(
        part.strip().title() for part in game_mode.split(",") if part.strip()
    ).replace("Standard", "Battle")
    section["MinPlayers"] = "1"
    section["MaxPlayers"] = basic.get("MaxPlayer", basic.get("MaxPlayers", ""))
    section["EnforceMaxPlayers"] = "True"

    for key in ("X", "Y", "Width", "Height"):
        if key in map_data:
            section[key] = map_data[key]

    max_waypoints = header.get("NumberStartingPoints", "8")
    try:
        max_waypoints = int(max_waypoints)
    except ValueError:
        max_waypoints = 8

    for index in range(max_waypoints):
        value = waypoints.get(str(index))
        if value is not None:
            section["Waypoint" + str(index)] = value

    section = OrderedDict(
        (key, section[key]) for key in sorted(section)
        if key in SECTION_FIELDS or re.match(r"^(Waypoint|TeamStartMapping)\d+$", key)
    )
    return section


def discover_maps():
    maps = OrderedDict()
    for folder in MAP_FOLDERS:
        directory = os.path.join(MAPS_FOLDER, folder)
        if not os.path.isdir(directory):
            print("WARNING: Folder not found: " + directory)
            continue
        for root, dirs, files in os.walk(directory):
            dirs.sort()
            for filename in sorted(files):
                if filename.lower().endswith(".mpr"):
                    path = os.path.join(root, filename)
                    key = map_key(path)
                    try:
                        maps[key] = parse_map(path)
                    except Exception as error:
                        print("SKIP: " + path + " (" + str(error) + ")")
    return maps


def update_mp_maps():
    if not os.path.isfile(MPMAPS_PATH):
        raise IOError("MPMaps.ini not found: " + MPMAPS_PATH)

    parser = read_ini(MPMAPS_PATH)
    maps = discover_maps()
    existing_keys = []
    if parser.has_section("MultiMaps"):
        existing_keys = [
            value for key, value in parser.items("MultiMaps", raw=True)
        ]

    map_keys = set(maps.keys())
    removed = [key for key in existing_keys if key not in map_keys]
    added = [key for key in maps if key not in existing_keys or not parser.has_section(key)]
    updated = []

    for key in removed:
        if parser.has_section(key):
            parser.remove_section(key)

    for key, values in maps.items():
        if key in added:
            parser.add_section(key)
            for field, value in values.items():
                parser.set(key, field, str(value))
        elif parser.has_section(key):
            current = section_dict(parser, key)
            dimensions = ("X", "Y", "Width", "Height")
            if all(field in values for field in dimensions):
                changed = False
                for field in dimensions:
                    if current.get(field) != str(values[field]):
                        parser.set(key, field, str(values[field]))
                        changed = True
                if changed:
                    updated.append(key)

    ordered_keys = sorted(
        maps.keys(),
        key=lambda item: (
            parser.get(item, "Description", fallback="").casefold(),
            item.casefold()
        )
    )

    if parser.has_section("MultiMaps"):
        parser.remove_section("MultiMaps")
    parser.add_section("MultiMaps")
    for index, key in enumerate(ordered_keys):
        parser.set("MultiMaps", str(index), key)

    print("")
    print("Maps found: " + str(len(maps)))
    print("Added: " + str(len(added)))
    print("Removed: " + str(len(removed)))
    print("Dimensions updated: " + str(len(updated)))

    if added:
        print("\nADDED")
        for key in added:
            print("+ " + key)
    if removed:
        print("\nREMOVED")
        for key in removed:
            print("- " + key)
    if updated:
        print("\nDIMENSIONS UPDATED")
        for key in updated:
            print("* " + key)

    if DRY_RUN:
        print("\nDRY RUN: MPMaps.ini was not changed.")
        return

    if CREATE_BACKUP:
        backup = MPMAPS_PATH + ".bak"
        shutil.copy2(MPMAPS_PATH, backup)
        print("\nBackup created: " + backup)

    output_path = MPMAPS_PATH + ".tmp"
    write_ini(parser, output_path)
    shutil.move(output_path, MPMAPS_PATH)
    print("\nUpdated: " + MPMAPS_PATH)


if __name__ == "__main__":
    try:
        update_mp_maps()
    except Exception as error:
        print("ERROR: " + str(error))
        sys.exit(1)
