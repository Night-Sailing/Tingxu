import http.client
import os
import tempfile
import threading
import time
import unittest
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

import launcher


PAYLOAD = bytes(range(256)) * 64


class UpstreamHandler(BaseHTTPRequestHandler):
    requests = 0

    def do_GET(self):
        type(self).requests += 1
        if self.path == '/slow':
            time.sleep(12.2)
        if self.path == '/truncated':
            self.send_response(200)
            self.send_header('Content-Type', 'audio/mpeg')
            self.send_header('Content-Length', str(len(PAYLOAD) + 4096))
            self.end_headers()
            self.wfile.write(PAYLOAD)
            self.wfile.flush()
            self.close_connection = True
            return
        self.send_response(200)
        self.send_header('Content-Type', 'audio/mpeg')
        self.send_header('Content-Length', str(len(PAYLOAD)))
        self.end_headers()
        self.wfile.write(PAYLOAD)

    def log_message(self, *_args):
        pass


class AudioPlaybackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.upstream = ThreadingHTTPServer(('127.0.0.1', 0), UpstreamHandler)
        cls.upstream_thread = threading.Thread(target=cls.upstream.serve_forever, daemon=True)
        cls.upstream_thread.start()
        cls.upstream_url = 'http://127.0.0.1:%d' % cls.upstream.server_port

    @classmethod
    def tearDownClass(cls):
        cls.upstream.shutdown()
        cls.upstream.server_close()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.cache_patch = patch.object(launcher, 'CACHE_ROOT', self.temp.name)
        self.cache_patch.start()
        with launcher._PREFETCH_LOCK:
            launcher._PREFETCH_JOBS.clear()
        UpstreamHandler.requests = 0
        self.app = ThreadingHTTPServer(
            ('127.0.0.1', 0),
            lambda *args, **kwargs: launcher.Handler(
                *args, directory=str(Path(__file__).resolve().parents[1]), **kwargs
            ),
        )
        threading.Thread(target=self.app.serve_forever, daemon=True).start()

    def tearDown(self):
        self.app.shutdown()
        self.app.server_close()
        self.cache_patch.stop()
        self.temp.cleanup()

    def get_audio(self, path, byte_range=None, timeout=40):
        conn = http.client.HTTPConnection('127.0.0.1', self.app.server_port, timeout=timeout)
        headers = {}
        if byte_range:
            headers['Range'] = byte_range
        conn.request('GET', path, headers=headers)
        response = conn.getresponse()
        body = response.read()
        result = response.status, dict(response.getheaders()), body
        conn.close()
        return result

    def stream_path(self, route='/ok'):
        target = urllib.parse.quote(self.upstream_url + route, safe='')
        return '/api/stream?u=%s&src=netease&ext=mp3' % target

    def test_completed_cache_serves_full_and_range_responses(self):
        status, headers, body = self.get_audio(self.stream_path())
        self.assertEqual(status, 200)
        self.assertEqual(body, PAYLOAD)
        self.assertEqual(headers['Accept-Ranges'], 'bytes')

        status, headers, body = self.get_audio(self.stream_path(), 'bytes=100-199')
        self.assertEqual(status, 206)
        self.assertEqual(headers['Content-Range'], 'bytes 100-199/%d' % len(PAYLOAD))
        self.assertEqual(body, PAYLOAD[100:200])
        self.assertEqual(UpstreamHandler.requests, 1)

    def test_concurrent_prefetch_and_playback_share_one_download(self):
        route = '/ok'
        target = self.upstream_url + route
        cache = launcher.cache_path(target)
        barrier = threading.Barrier(3)
        results = []

        def run_download():
            barrier.wait()
            results.append(launcher.prefetch_to_cache(target, 'netease', cache))

        threads = [threading.Thread(target=run_download) for _ in range(2)]
        for thread in threads:
            thread.start()
        barrier.wait()
        for thread in threads:
            thread.join(20)
        self.assertEqual(results, [True, True])
        self.assertEqual(UpstreamHandler.requests, 1)
        self.assertEqual(Path(cache).read_bytes(), PAYLOAD)

    def test_whole_playback_sends_all_bytes_and_leaves_range_available(self):
        stream = self.stream_path()
        status, _, body = self.get_audio(stream + '&whole=1', 'bytes=100-199')
        self.assertEqual((status, body), (200, PAYLOAD))

        with patch.object(launcher, 'WHOLE_PLAYBACK_LIMIT', len(PAYLOAD) - 1):
            status, _, body = self.get_audio(stream + '&whole=1')
        self.assertEqual((status, body), (413, b''))

        status, _, body = self.get_audio(stream, 'bytes=100-199')
        self.assertEqual((status, body), (206, PAYLOAD[100:200]))
        self.assertEqual(UpstreamHandler.requests, 1)

    def test_slow_complete_download_exceeding_old_budget_is_not_streamed(self):
        status, _, body = self.get_audio(self.stream_path('/slow'), timeout=45)
        self.assertEqual(status, 200)
        self.assertEqual(body, PAYLOAD)
        self.assertEqual(UpstreamHandler.requests, 1)

    def test_truncated_upstream_leaves_no_playable_cache(self):
        target = self.upstream_url + '/truncated'
        cache = launcher.cache_path(target)
        self.assertFalse(launcher.prefetch_to_cache(target, 'netease', cache))
        self.assertFalse(os.path.exists(cache))
        self.assertEqual(list(Path(cache).parent.glob('*.part')), [])


if __name__ == '__main__':
    unittest.main()
