import unittest
from unittest.mock import patch

import launcher


class ArtistTests(unittest.TestCase):
    def test_catalog_filters_by_artist_id_and_reports_an_unavailable_album(self):
        owned = {'id': 101, 'name': 'First', 'duration': 123000,
                 'artists': [{'id': 1, 'name': 'Example Artist'}, {'id': 3, 'name': 'Guest'}]}
        namesake = {'id': 102, 'name': 'Namesake', 'artists': [{'id': 2, 'name': 'Example Artist'}]}
        data = {
            'artist/albums/1': {'hotAlbums': [{'id': 11}, {'id': 12}], 'more': True},
            'artist/1': {'hotSongs': [owned]},
            'album/11': {'songs': [owned, namesake]},
            'album/12': {'songs': []},
        }
        with patch.object(launcher, 'cached', side_effect=lambda key, read: read()):
            with patch.object(launcher, 'netease_metadata', side_effect=lambda path, **params: data[path]):
                page = launcher.artist_catalog('1')
        self.assertEqual([row['songid'] for row in page['items']], ['101'])
        self.assertEqual(page['items'][0]['artist'], 'Example Artist / Guest')
        self.assertEqual(page['nextOffset'], 2)
        self.assertFalse(page['endReached'])
        self.assertEqual(page['failedAlbums'], ['12'])

    def test_keeps_searching_after_one_page_without_new_tracks(self):
        first = {'title': 'First', 'artist': 'Example Artist'}
        last = {'title': 'Last', 'artist': 'Example Artist'}
        cover = {'title': 'Cover', 'artist': 'Other Artist'}
        pages = [[first], [first, cover], [last], [], []]
        with patch.object(launcher, 'meting_search_retry', side_effect=pages) as search:
            with patch.object(launcher.time, 'sleep'):
                self.assertEqual(launcher.artist_tracks('Example Artist'), [first, last])
        self.assertEqual([call.kwargs['page'] for call in search.call_args_list], [1, 2, 3, 4, 5])
