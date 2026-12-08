import unittest
from unittest.mock import patch

import launcher


class ArtistTests(unittest.TestCase):
    def test_keeps_searching_after_one_page_without_new_tracks(self):
        first = {'title': 'First', 'artist': 'Example Artist'}
        last = {'title': 'Last', 'artist': 'Example Artist'}
        cover = {'title': 'Cover', 'artist': 'Other Artist'}
        pages = [[first], [first, cover], [last], [], []]
        with patch.object(launcher, 'meting_search_retry', side_effect=pages) as search:
            with patch.object(launcher.time, 'sleep'):
                self.assertEqual(launcher.artist_tracks('Example Artist'), [first, last])
        self.assertEqual([call.kwargs['page'] for call in search.call_args_list], [1, 2, 3, 4, 5])
