import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import launcher
import mobile_gateway


FAVORITES = 'music-player-favorite-playlists-v1'
USERLISTS = 'music-player-userlists-v1'


class LibraryTests(unittest.TestCase):
    def test_mobile_respects_playlist_specific_removal_and_keeps_other_playlist(self):
        track = {'source': 'netease', 'songid': '12', 'name': 'Example'}
        playlists = [{'id': '1', 'source': 'netease', 'name': 'Edited', 'tracks': [track], 'count': 1},
                     {'id': '2', 'source': 'netease', 'name': 'Original', 'tracks': [track], 'count': 1}]
        key = mobile_gateway.playlist_track_key(mobile_gateway.normalize_track(track))
        values = {FAVORITES: json.dumps(playlists),
                  mobile_gateway.PLAYLIST_EDITS_KEY: json.dumps({'netease:1': [{'key': key, 'title': 'Example'}]})}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'library.json'
            with patch.object(launcher, 'library_path', return_value=str(path)):
                launcher.save_library_values(values)
                gateway = type('Gateway', (), {'legacy_library': path.with_name('old.json')})()
                records = mobile_gateway.MobileServer.playlists(gateway).values()
        by_name = {name: (rows, remote) for name, _, rows, remote, _ in records}
        self.assertEqual(by_name['Edited'], ([], None))
        self.assertEqual([row['id'] for row in by_name['Original'][0]], ['12'])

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
