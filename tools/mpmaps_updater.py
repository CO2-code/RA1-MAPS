import configparser
import os
import re
import shutil
import sys
from collections import OrderedDict

MAPS_FOLDER = r"C:\Maps"
PACKAGE_ROOT = MAPS_FOLDER
MPMAPS_PATH = os.path.join(MAPS_FOLDER, "MPMaps.ini")
MAX_WAYPOINTS = 8
SPECIAL_MAP_MODES = ("popular", "best of")
DIMENSION_FIELDS = ("X", "Y", "Width", "Height")
DRY_RUN = True
CREATE_BACKUP = True
MAP_KEY_PREFIX = "Maps"

MAP_FOLDERS = [
    "Popular",
    "Standards",
    "Counterstrike",
    "Aftermath",
    "Fight Night"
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


def find_section_name(parser, section):
    wanted = section.casefold()
    for existing in parser.sections():
        if existing.casefold() == wanted:
            return existing
    return None


def section_dict(parser, section):
    actual = find_section_name(parser, section)
    if actual is None:
        return OrderedDict()
    return OrderedDict(parser.items(actual, raw=True))


def map_key(path):
    relative = os.path.relpath(path, MAPS_FOLDER)
    relative = os.path.splitext(relative)[0]
    parts = relative.replace("/", "\\").split("\\")
    return MAP_KEY_PREFIX + "\\" + "\\".join(parts)


def normalize_modes(value):
    modes = []
    for part in value.split(","):
        part = " ".join(part.strip().split())
        if part:
            modes.append(" ".join(word[:1].upper() + word[1:].lower() for word in part.split()))
    return modes


def parse_map(path):
    parser = read_ini(path)
    basic = section_dict(parser, "Basic")
    map_data = section_dict(parser, "Map")
    header = section_dict(parser, "Header")
    waypoints = section_dict(parser, "Waypoints")

    name = basic.get("Name", "").strip()
    raw_modes = basic.get("GameMode", basic.get("GameModes", "")).strip()
    if not name:
        raise ValueError("Missing [Basic] Name")
    if not raw_modes:
        raise ValueError("Missing [Basic] GameMode or GameModes")

    modes = normalize_modes(raw_modes)
    if not modes:
        raise ValueError("Empty [Basic] GameMode or GameModes")

    raw_max_players = basic.get("MaxPlayer", basic.get("MaxPlayers", "")).strip()
    try:
        max_players = int(raw_max_players)
    except (TypeError, ValueError):
        raise ValueError("Missing or invalid [Basic] MaxPlayer")
    if max_players < 1 or max_players > 8:
        raise ValueError("[Basic] MaxPlayer must be between 1 and 8")

    section = OrderedDict()
    for input_section in (map_data, basic):
        for key, value in input_section.items():
            if key in SECTION_FIELDS or re.match(r"^(Waypoint|TeamStartMapping)\d+$", key):
                section[key] = value

    section["Description"] = name
    section.pop("Name", None)
    section["GameModes"] = ",".join(modes)
    section["MinPlayers"] = "1"
    section["MaxPlayers"] = str(max_players)
    section["EnforceMaxPlayers"] = "True"

    for field in DIMENSION_FIELDS:
        if field not in section:
            continue
        try:
            minimum = 0 if field in ("X", "Y") else 1
            if int(section[field]) < minimum:
                raise ValueError()
        except (TypeError, ValueError):
            raise ValueError("Invalid [Map] " + field + " value: " + str(section[field]))

    raw_count = header.get("NumberStartingPoints", str(MAX_WAYPOINTS))
    try:
        waypoint_count = int(raw_count)
    except (TypeError, ValueError):
        waypoint_count = MAX_WAYPOINTS
    waypoint_count = max(0, min(waypoint_count, MAX_WAYPOINTS))

    for index in range(waypoint_count):
        value = waypoints.get(str(index))
        if value is not None:
            section["Waypoint" + str(index)] = value

    return OrderedDict(
        (key, section[key])
        for key in sorted(section, key=lambda item: item.casefold())
    )


def is_managed_map_key(key, folders=None):
    if folders is None:
        folders = MAP_FOLDERS
    parts = key.replace("/", "\\").split("\\")
    if len(parts) < 3 or parts[0].casefold() != MAP_KEY_PREFIX.casefold():
        return False
    return parts[1].casefold() in set(folder.casefold() for folder in folders)


def discover_maps(issues):
    maps = OrderedDict()
    available_folders = []
    present_map_keys = set()
    seen_keys = set()

    for folder in MAP_FOLDERS:
        directory = os.path.join(MAPS_FOLDER, folder)
        if not os.path.isdir(directory):
            issues.append(("WARNING", "Map folder not found; its existing entries will be left alone: " + directory))
            continue

        available_folders.append(folder)
        for root, dirs, files in os.walk(directory):
            dirs.sort(key=lambda item: item.casefold())
            for filename in sorted(files, key=lambda item: item.casefold()):
                if not filename.lower().endswith(".mpr"):
                    continue
                path = os.path.join(root, filename)
                key = map_key(path)
                folded_key = key.casefold()
                if folded_key in seen_keys:
                    issues.append(("ERROR", "Duplicate map key discovered: " + key))
                    continue
                seen_keys.add(folded_key)
                present_map_keys.add(folded_key)
                try:
                    maps[key] = parse_map(path)
                except Exception as error:
                    issues.append(("WARNING", "Map skipped: " + path + " (" + str(error) + ")"))

    if not available_folders:
        issues.append(("ERROR", "None of the configured map folders were found; no changes can be made."))
    return maps, available_folders, present_map_keys


def sync_game_modes(parser, maps):
    modes_section = find_section_name(parser, "GameModes")
    if modes_section is None:
        parser.add_section("GameModes")
        modes_section = "GameModes"

    existing_names = set()
    numeric_indices = []
    for option, value in parser.items(modes_section, raw=True):
        existing_names.add(value.strip().casefold())
        if option.isdigit():
            numeric_indices.append(int(option))

    next_index = max(numeric_indices) + 1 if numeric_indices else 0
    discovered_modes = []
    seen = set()
    for values in maps.values():
        for mode in normalize_modes(values.get("GameModes", "")):
            folded = mode.casefold()
            if folded == "popular" or folded in seen:
                continue
            seen.add(folded)
            discovered_modes.append(mode)

    added = []
    warnings = []
    for mode in discovered_modes:
        mode_section = find_section_name(parser, mode)
        if mode_section is None:
            warnings.append(
                "Map files use GameMode '" + mode +
                "', but the matching [" + mode + "] configuration section is missing. "
                "Create that section before it can be added to [GameModes]."
            )
            continue

        canonical_name = mode_section
        if canonical_name.casefold() in existing_names:
            continue

        while parser.has_option(modes_section, str(next_index)):
            next_index += 1
        parser.set(modes_section, str(next_index), canonical_name)
        next_index += 1
        existing_names.add(canonical_name.casefold())
        added.append(canonical_name)

    return added, warnings


def validate_configuration(parser, package_root):
    issues = []
    game_modes = []
    modes_section = find_section_name(parser, "GameModes")

    if modes_section is None:
        issues.append(("ERROR", "Missing [GameModes] section."))
    else:
        for index, mode_name in parser.items(modes_section, raw=True):
            mode_name = mode_name.strip()
            if not mode_name:
                issues.append(("WARNING", "[GameModes] entry " + index + " has an empty value."))
                continue
            if mode_name.casefold() == "popular":
                issues.append(("WARNING", "Popular is a map category, not a playable [GameModes] entry."))
            if mode_name.casefold() in [item.casefold() for item in game_modes]:
                issues.append(("WARNING", "Duplicate game mode in [GameModes]: " + mode_name))
            game_modes.append(mode_name)

            mode_section = find_section_name(parser, mode_name)
            if mode_section is None:
                issues.append(("ERROR", "[GameModes] references missing section [" + mode_name + "]."))
                continue

            values = section_dict(parser, mode_section)
            if not values.get("UIName", "").strip():
                issues.append(("WARNING", "[" + mode_section + "] is missing UIName."))

            custom_ini = values.get("CustomIniPath", "").strip()
            if not custom_ini:
                issues.append(("WARNING", "[" + mode_section + "] is missing CustomIniPath."))
            else:
                custom_path = custom_ini.replace("\\", os.sep).replace("/", os.sep)
                if not os.path.isabs(custom_path):
                    custom_path = os.path.join(package_root, custom_path)
                if not os.path.isfile(custom_path):
                    issues.append(("WARNING", "[" + mode_section + "] CustomIniPath file was not found: " + custom_ini))

            forced_name = values.get("ForcedSpawnIniOptions", "").strip()
            if forced_name:
                forced_section = find_section_name(parser, forced_name)
                if forced_section is None:
                    issues.append(("ERROR", "[" + mode_section + "] references missing forced-spawn section [" + forced_name + "]."))
                else:
                    forced_values = section_dict(parser, forced_section)
                    if not forced_values.get("GameMode", "").strip().isdigit():
                        issues.append(("WARNING", "[" + forced_section + "] has a missing or non-numeric GameMode value."))

    referenced_forced = set()
    for mode_name in game_modes:
        forced_name = section_dict(parser, mode_name).get("ForcedSpawnIniOptions", "").strip()
        if forced_name:
            referenced_forced.add(forced_name.casefold())
    for section in parser.sections():
        if section.casefold().endswith("forcedspawninioptions") and section.casefold() not in referenced_forced:
            issues.append(("WARNING", "Unreferenced forced-spawn section [" + section + "]."))

    return game_modes, issues


def validate_mp_maps(parser, package_root):
    issues = []
    game_modes, config_issues = validate_configuration(parser, package_root)
    issues.extend(config_issues)
    valid_modes = set(mode.casefold() for mode in game_modes)
    valid_modes.update(SPECIAL_MAP_MODES)

    multi_section = find_section_name(parser, "MultiMaps")
    if multi_section is None:
        issues.append(("ERROR", "Missing [MultiMaps] section."))
        multi_values = []
    else:
        multi_values = [value.strip() for key, value in parser.items(multi_section, raw=True)]

    referenced = set()
    for value in multi_values:
        folded = value.casefold()
        if folded in referenced:
            issues.append(("WARNING", "Duplicate [MultiMaps] reference: " + value))
        referenced.add(folded)
        if find_section_name(parser, value) is None:
            issues.append(("WARNING", "[MultiMaps] references a missing map section: " + value))

    descriptions = {}
    map_sections = [
        section for section in parser.sections()
        if section.casefold().startswith((MAP_KEY_PREFIX + "\\").casefold())
    ]
    for section in map_sections:
        values = section_dict(parser, section)
        description = values.get("Description", "").strip()
        if not description:
            issues.append(("WARNING", "[" + section + "] is missing Description."))
        else:
            descriptions.setdefault(description.casefold(), []).append(section)

        raw_modes = values.get("GameModes", "").strip()
        if not raw_modes:
            issues.append(("WARNING", "[" + section + "] is missing GameModes."))
        else:
            for mode in raw_modes.split(","):
                mode = mode.strip()
                if mode and mode.casefold() not in valid_modes:
                    issues.append(("WARNING", "[" + section + "] uses an unregistered GameModes value: " + mode))

        for field in DIMENSION_FIELDS:
            value = values.get(field, "").strip()
            if not value:
                issues.append(("WARNING", "[" + section + "] is missing " + field + "."))
            else:
                try:
                    minimum = 0 if field in ("X", "Y") else 1
                    if int(value) < minimum:
                        raise ValueError()
                except ValueError:
                    issues.append(("WARNING", "[" + section + "] has an invalid " + field + " value: " + value))

        try:
            minimum = int(values.get("MinPlayers", ""))
            maximum = int(values.get("MaxPlayers", ""))
            if minimum < 1 or maximum < minimum or maximum > 8:
                raise ValueError()
        except (TypeError, ValueError):
            issues.append(("WARNING", "[" + section + "] has invalid MinPlayers/MaxPlayers values."))

        enforce = values.get("EnforceMaxPlayers", "").strip().casefold()
        if enforce and enforce not in ("true", "false", "yes", "no", "1", "0"):
            issues.append(("WARNING", "[" + section + "] has an invalid EnforceMaxPlayers value: " + enforce))
        if not any(re.match(r"^Waypoint\d+$", key) for key in values):
            issues.append(("WARNING", "[" + section + "] has no Waypoint entries."))
        if section.casefold() not in referenced:
            issues.append(("WARNING", "Map section is not listed in [MultiMaps]: " + section))

    for description, sections in descriptions.items():
        if len(sections) > 1:
            issues.append(("WARNING", "Duplicate map Description '" + description + "': " + "; ".join(sections)))

    return issues


def merge_existing_map_section(parser, section, new_values):
    current = section_dict(parser, section)
    updated_fields = []

    for field in DIMENSION_FIELDS:
        if field in new_values and current.get(field) != str(new_values[field]):
            parser.set(section, field, str(new_values[field]))
            updated_fields.append(field)

    for field, value in new_values.items():
        if field in DIMENSION_FIELDS:
            continue
        if not current.get(field, "").strip():
            parser.set(section, field, str(value))
            updated_fields.append(field)

    return updated_fields


def reconcile_maps(parser, maps, available_folders, present_map_keys=None):
    changes = {"added": [], "removed": [], "updated": [], "multi_maps_before": 0, "multi_maps_after": 0}
    multi_section = find_section_name(parser, "MultiMaps")
    if multi_section is None:
        parser.add_section("MultiMaps")
        multi_section = "MultiMaps"
        original_values = []
    else:
        original_values = [value.strip() for key, value in parser.items(multi_section, raw=True)]

    changes["multi_maps_before"] = len(original_values)
    map_lookup = {key.casefold(): key for key in maps}
    if present_map_keys is None:
        present_map_keys = set(map_lookup)
    actual_sections = {}

    for key, new_values in maps.items():
        actual = find_section_name(parser, key)
        if actual is None:
            parser.add_section(key)
            for field, value in new_values.items():
                parser.set(key, field, str(value))
            actual = key
            changes["added"].append(key)
        else:
            updated_fields = merge_existing_map_section(parser, actual, new_values)
            if updated_fields:
                changes["updated"].append((actual, updated_fields))
        actual_sections[key.casefold()] = actual

    for value in original_values:
        if is_managed_map_key(value, available_folders) and value.casefold() not in present_map_keys:
            actual = find_section_name(parser, value)
            if actual is not None:
                parser.remove_section(actual)
            changes["removed"].append(value)

    candidates = []
    seen = set()
    for value in original_values:
        folded = value.casefold()
        if is_managed_map_key(value, available_folders):
            if folded not in present_map_keys:
                continue
            canonical = map_lookup.get(folded, value)
            actual = actual_sections.get(folded, find_section_name(parser, canonical))
            candidate = actual if actual is not None else value
        else:
            actual = find_section_name(parser, value)
            candidate = actual if actual is not None else value
        if candidate.casefold() not in seen:
            candidates.append(candidate)
            seen.add(candidate.casefold())

    for key in maps:
        actual = actual_sections.get(key.casefold(), key)
        if actual.casefold() not in seen:
            candidates.append(actual)
            seen.add(actual.casefold())

    candidates.sort(key=lambda key: (
        section_dict(parser, key).get("Description", "").strip().casefold(),
        key.casefold()
    ))
    for option, value in list(parser.items(multi_section, raw=True)):
        parser.remove_option(multi_section, option)
    for index, key in enumerate(candidates):
        parser.set(multi_section, str(index), key)

    changes["multi_maps_after"] = len(candidates)
    return changes


def print_issues(issues):
    errors = sum(1 for level, message in issues if level == "ERROR")
    warnings = sum(1 for level, message in issues if level == "WARNING")
    print("\nValidation: {0} error(s), {1} warning(s).".format(errors, warnings))
    for level, message in issues:
        print(level + ": " + message)


def update_mp_maps():
    if not os.path.isfile(MPMAPS_PATH):
        raise IOError("MPMaps.ini not found: " + MPMAPS_PATH)

    parser = read_ini(MPMAPS_PATH)
    discovery_issues = []
    maps, available_folders, present_map_keys = discover_maps(discovery_issues)
    if not available_folders:
        print_issues(discovery_issues)
        raise RuntimeError("No configured map folders are available. MPMaps.ini was not changed.")

    changes = reconcile_maps(parser, maps, available_folders, present_map_keys)
    added_modes, mode_warnings = sync_game_modes(parser, maps)
    issues = discovery_issues + [("WARNING", warning) for warning in mode_warnings] + validate_mp_maps(parser, PACKAGE_ROOT)

    print("\nMaps discovered: " + str(len(maps)))
    print("Map folders scanned: " + ", ".join(available_folders))
    print("Map sections added: " + str(len(changes["added"])))
    print("Game modes added to [GameModes]: " + (", ".join(added_modes) if added_modes else "0"))
    print("Stale map sections removed: " + str(len(changes["removed"])))
    print("Existing map sections updated: " + str(len(changes["updated"])))
    print("[MultiMaps] entries: {0} -> {1}".format(changes["multi_maps_before"], changes["multi_maps_after"]))

    for label in ("added", "removed"):
        if changes[label]:
            print("\n" + label.upper())
            for key in changes[label]:
                print(("+ " if label == "added" else "- ") + key)
    if changes["updated"]:
        print("\nUPDATED EXISTING MAP SECTIONS")
        for key, fields in changes["updated"]:
            print("* " + key + " (" + ", ".join(fields) + ")")

    print_issues(issues)
    if any(level == "ERROR" for level, message in issues):
        raise RuntimeError("Validation errors were found. MPMaps.ini was not changed.")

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
