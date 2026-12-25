import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import launcher


class QQPlaylistTests(unittest.TestCase):
    def test_catalog_uses_requested_offset_and_keeps_cards_with_missing_details(self):
        payload = {'code': 0, 'data': {'sum': 28, 'list': [
            {'dissid': '45', 'dissname': 'First', 'imgurl': 'http://qpic.y.qq.com/first'},
            {'dissid': '46', 'dissname': 'Second'},
        ]}}
        details = {'diss0': {'code': 0, 'data': {'code': 0, 'total_song_num': 22}},
                   'diss1': {'code': 10004}}
        with patch.object(launcher, 'cached', side_effect=lambda key, load: load()):
            with patch.object(launcher, 'fetch_json', return_value=payload) as fetch:
                with patch.object(launcher, 'qq_playlist_rpc', return_value=details):
                    result = launcher.qq_playlist_page(12, 2)
        query = parse_qs(urlsplit(fetch.call_args.args[0]).query)
        self.assertEqual((query['sin'], query['ein']), (['12'], ['13']))
        self.assertEqual(result['nextOffset'], 14)
        self.assertTrue(result['hasMore'])
        self.assertEqual([row['count'] for row in result['items']], [22, None])
        self.assertEqual(result['items'][0]['cover'], 'https://qpic.y.qq.com/first')

    def test_detail_uses_requested_page_size_when_qq_filters_a_track(self):
        playlist = {'id': 45, 'title': 'Example'}
        first = {'code': 0, 'dirinfo': playlist, 'total_song_num': 500, 'hasmore': 1,
                 'songlist': [{'mid': f'm{i}', 'name': f'Track {i}'} for i in range(499)]}
        last = {'code': 0, 'dirinfo': playlist, 'total_song_num': 500, 'hasmore': 0,
                'songlist': [{'mid': 'last', 'name': 'Last track'}]}
        replies = [{'diss': {'code': 0, 'data': page}} for page in (first, last)]
        with patch.object(launcher, 'qq_playlist_rpc', side_effect=replies) as rpc:
            detail = launcher.qq_playlist_metadata('45')
        offsets = [call.args[0]['diss']['param']['song_begin'] for call in rpc.call_args_list]
        self.assertEqual(offsets, [0, 500])
        self.assertEqual(detail['tracks'][-1]['songid'], 'last')
        self.assertEqual(detail['reportedCount'], 500)

    def test_detail_preserves_legacy_metadata_fallback(self):
        with patch.object(launcher, 'qq_playlist_rpc', side_effect=OSError):
            with patch.object(launcher, 'qq_legacy_playlist_metadata', return_value={'id': '45'}) as legacy:
                self.assertEqual(launcher.qq_playlist_metadata('45'), {'id': '45'})
        legacy.assert_called_once_with('45')
