import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import launcher


FAVORITES = 'music-player-favorite-playlists-v1'
USERLISTS = 'music-player-userlists-v1'


class LibraryTests(unittest.TestCase):
    def test_saved_playlists_survive_fresh_reads(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'library.json'
            with patch.object(launcher, 'library_path', return_value=str(path)):
                favorites = [{'id': 'example', 'name': 'Favorites', 'tracks': []}]
                userlists = [{'id': 'custom', 'name': 'Personal', 'tracks': []}]
                launcher.save_library_value(FAVORITES, json.dumps(favorites))
                launcher.save_library_value(USERLISTS, json.dumps(userlists))
                values = launcher.read_library()
                self.assertEqual(json.loads(values[FAVORITES]), favorites)
                self.assertEqual(json.loads(values[USERLISTS]), userlists)
                launcher.save_library_value(FAVORITES, '[]')
                self.assertEqual(json.loads(launcher.read_library()[FAVORITES]), [])
                self.assertEqual(json.loads(launcher.read_library()[USERLISTS]), userlists)

    def test_invalid_update_preserves_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'library.json'
            with patch.object(launcher, 'library_path', return_value=str(path)):
                launcher.save_library_value(FAVORITES, '[]')
                original = path.read_bytes()
                with self.assertRaises(ValueError):
                    launcher.save_library_value(FAVORITES, '{}')
                self.assertEqual(path.read_bytes(), original)

    def test_corrupt_file_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'library.json'
            path.write_text('broken json', encoding='utf-8')
            with patch.object(launcher, 'library_path', return_value=str(path)):
                with self.assertRaises(ValueError):
                    launcher.save_library_value(FAVORITES, '[]')
                self.assertEqual(path.read_text(encoding='utf-8'), 'broken json')
