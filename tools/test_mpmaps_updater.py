import os
import shutil
import tempfile
import unittest

import mpmaps_updater as updater


class MpMapsUpdaterTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.old_maps_folder = updater.MAPS_FOLDER
        updater.MAPS_FOLDER = self.temp_dir
        os.makedirs(os.path.join(self.temp_dir, "Popular"))
        os.makedirs(os.path.join(self.temp_dir, "Standards"))

    def tearDown(self):
        updater.MAPS_FOLDER = self.old_maps_folder
        shutil.rmtree(self.temp_dir)

    def create_parser(self):
        path = os.path.join(self.temp_dir, "MPMaps.ini")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(
                "[GameModes]\n0=Standard\n\n"
                "[Standard]\nUIName=Standard\nCustomIniPath=missing.ini\n"
                "ForcedSpawnIniOptions=StandardForcedSpawnIniOptions\n\n"
                "[StandardForcedSpawnIniOptions]\nGameMode=1\n\n"
                "[MultiMaps]\n0=Maps\\Popular\\old\n"
                "1=Maps\\Archive\\custom\n\n"
                "[Maps\\Popular\\old]\n"
                "Description=Manual Name\nGameModes=Popular\n"
                "MinPlayers=1\nMaxPlayers=2\nEnforceMaxPlayers=True\n"
                "X=1\nY=1\nWidth=32\nHeight=32\nWaypoint0=1234\n\n"
                "[Maps\\Archive\\custom]\nDescription=Custom Map\n\n"
                "[CustomSettings]\nKeepThis=Yes\n"
            )
        return updater.read_ini(path)

    def test_parse_keeps_standard_mode_and_popular_tag(self):
        path = os.path.join(self.temp_dir, "Popular", "test.mpr")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(
                "[Basic]\nName=New Map\nGameMode=Standard\nMaxPlayer=4\n"
                "[Map]\nX=1\nY=1\nWidth=64\nHeight=64\n"
                "[Header]\nNumberStartingPoints=2\n"
                "[Waypoints]\n0=1111\n1=2222\n"
            )
        values = updater.parse_map(path)
        self.assertEqual(values["GameModes"], "Standard")
        self.assertEqual(values["Description"], "New Map")
        self.assertEqual(values["MaxPlayers"], "4")
        self.assertEqual(values["Waypoint1"], "2222")

    def test_parse_rejects_invalid_map_dimensions(self):
        path = os.path.join(self.temp_dir, "Popular", "bad.mpr")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(
                "[Basic]\nName=Bad Map\nGameMode=Standard\nMaxPlayer=2\n"
                "[Map]\nX=0\nY=0\nWidth=0\nHeight=32\n"
            )
        with self.assertRaises(ValueError):
            updater.parse_map(path)

    def test_sync_adds_available_modes_with_existing_definitions(self):
        parser = self.create_parser()
        parser.add_section("Best Of")
        parser.set("Best Of", "UIName", "Best Of")
        maps = {
            "Maps\\Fight Night\\test": {"GameModes": "Best Of"},
            "Maps\\Popular\\test": {"GameModes": "Popular"}
        }
        added, warnings = updater.sync_game_modes(parser, maps)
        self.assertEqual(added, ["Best Of"])
        self.assertEqual(warnings, [])
        self.assertEqual(list(updater.section_dict(parser, "GameModes").values()), ["Standard", "Best Of"])

        added_again, warnings_again = updater.sync_game_modes(parser, maps)
        self.assertEqual(added_again, [])
        self.assertEqual(warnings_again, [])

    def test_sync_does_not_add_mode_without_configuration_section(self):
        parser = self.create_parser()
        added, warnings = updater.sync_game_modes(
            parser,
            {"Maps\\Fight Night\\test": {"GameModes": "Best Of"}}
        )
        self.assertEqual(added, [])
        self.assertEqual(len(warnings), 1)
        self.assertEqual(list(updater.section_dict(parser, "GameModes").values()), ["Standard"])

    def test_best_of_is_accepted_as_a_map_category(self):
        parser = self.create_parser()
        parser.add_section("Maps\\Fight Night\\best_of")
        for key, value in {
            "Description": "Best Of Map",
            "GameModes": "Best Of",
            "MinPlayers": "1",
            "MaxPlayers": "4",
            "X": "1",
            "Y": "1",
            "Width": "64",
            "Height": "64",
            "Waypoint0": "1234"
        }.items():
            parser.set("Maps\\Fight Night\\best_of", key, value)
        issues = updater.validate_mp_maps(parser, self.temp_dir)
        self.assertFalse(any("unregistered GameModes value: Best Of" in message for level, message in issues))

    def test_reconcile_preserves_custom_sections_and_removes_stale_listed_maps(self):
        parser = self.create_parser()
        changes = updater.reconcile_maps(parser, {}, ["Popular", "Standards"], set())
        self.assertEqual(changes["removed"], ["Maps\\Popular\\old"])
        self.assertIsNotNone(updater.find_section_name(parser, "Maps\\Archive\\custom"))
        self.assertEqual(updater.section_dict(parser, "CustomSettings")["KeepThis"], "Yes")

    def test_reconcile_preserves_entries_from_missing_folders(self):
        parser = self.create_parser()
        parser.set("MultiMaps", "2", "Maps\\Standards\\keep")
        parser.add_section("Maps\\Standards\\keep")
        parser.set("Maps\\Standards\\keep", "Description", "Keep Map")
        updater.reconcile_maps(parser, {}, ["Popular"], set())
        self.assertIsNotNone(updater.find_section_name(parser, "Maps\\Standards\\keep"))
        self.assertIn("Maps\\Standards\\keep", list(updater.section_dict(parser, "MultiMaps").values()))

    def test_validator_reports_broken_references_orphans_and_duplicates(self):
        parser = self.create_parser()
        parser.set("MultiMaps", "2", "Maps\\Popular\\missing")
        parser.add_section("Maps\\Popular\\orphan")
        for key, value in {
            "Description": "Manual Name",
            "GameModes": "Popular",
            "MinPlayers": "1",
            "MaxPlayers": "2",
            "X": "1",
            "Y": "1",
            "Width": "32",
            "Height": "32",
            "Waypoint0": "1234"
        }.items():
            parser.set("Maps\\Popular\\orphan", key, value)
        issues = updater.validate_mp_maps(parser, self.temp_dir)
        messages = [message for level, message in issues]
        self.assertTrue(any("references a missing map section" in message for message in messages))
        self.assertTrue(any("not listed in [MultiMaps]" in message for message in messages))
        self.assertTrue(any("Duplicate map Description" in message for message in messages))


if __name__ == "__main__":
    unittest.main()
