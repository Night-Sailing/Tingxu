import json
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import launcher


class NeteasePlaylistTests(unittest.TestCase):
    def test_reads_full_order_and_keeps_the_preview_metadata(self):
        ordered = [5, 1, 4, 2, 3]
        preview = [{'id': 5, 'name': 'Preview'}]
        playlist = {'id': 7, 'name': 'Example', 'trackCount': len(ordered),
                    'trackIds': [{'id': key} for key in ordered], 'tracks': preview}

        def metadata(path, **params):
            if path == 'v6/playlist/detail':
                return {'playlist': playlist}
            self.assertEqual(path, 'v3/song/detail')
            self.assertEqual([int(row['id']) for row in json.loads(params['c'])], ordered[1:])
            return {'songs': [{'id': key, 'name': str(key)} for key in (2, 3, 1, 4, 9)]}

        with patch.object(launcher, 'cached', side_effect=lambda key, load: load()):
            with patch.object(launcher, 'netease_metadata', side_effect=metadata):
                detail = launcher.netease_detail('7')
        self.assertEqual([int(track['songid']) for track in detail['tracks']], ordered)
        self.assertEqual(detail['tracks'][0]['name'], 'Preview')
        self.assertEqual(detail['count'], detail['reportedCount'])
        self.assertTrue(detail['complete'])

    def test_keeps_reported_total_when_some_metadata_is_unavailable(self):
        playlist = {'id': 8, 'trackCount': 3, 'trackIds': [{'id': key} for key in (1, 2, 3)],
                    'tracks': [{'id': 1, 'name': 'First'}]}
        replies = ({'playlist': playlist}, {'songs': [{'id': 3, 'name': 'Third'}]})
        with patch.object(launcher, 'cached', side_effect=lambda key, load: load()):
            with patch.object(launcher, 'netease_metadata', side_effect=replies):
                detail = launcher.netease_detail('8')
        self.assertEqual([track['songid'] for track in detail['tracks']], ['1', '3'])
        self.assertEqual((detail['count'], detail['reportedCount']), (2, 3))
        self.assertFalse(detail['complete'])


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
