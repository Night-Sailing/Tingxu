import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import launcher


class AudioResponse(io.BytesIO):
    def __init__(self, body, *, length=None, interrupt=False):
        super().__init__(body)
        self.headers = {"Content-Type": "audio/mpeg", "Content-Length": str(length or len(body))}
        self.interrupt = interrupt

    def read(self, size=-1):
        if self.interrupt and self.tell():
            raise OSError("simulated audio interruption")
        return super().read(size)


class DownloadTests(unittest.TestCase):
    track = {"url": "https://example.invalid/audio", "name": "Track", "ext": "mp3"}

    def test_interrupted_download_preserves_existing_file(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory, "Track.mp3")
            target.write_bytes(b"previous audio")
            info = {"done": 0, "failed": []}
            response = AudioResponse(b"partial audio", interrupt=True)
            with patch.object(launcher.urllib.request, "urlopen", return_value=response):
                launcher.download_one(self.track, directory, info)
            self.assertEqual(target.read_bytes(), b"previous audio")
            self.assertEqual(list(Path(directory).iterdir()), [target])
            self.assertEqual(info["done"], 0)
            self.assertEqual(len(info["failed"]), 1)

    def test_short_response_is_not_published(self):
        with tempfile.TemporaryDirectory() as directory:
            info = {"done": 0, "failed": []}
            with patch.object(launcher.urllib.request, "urlopen", return_value=AudioResponse(b"short", length=20)):
                launcher.download_one(self.track, directory, info)
            self.assertEqual(list(Path(directory).iterdir()), [])
            self.assertEqual(len(info["failed"]), 1)

    def test_completed_duplicate_gets_a_new_name(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory, "Track.mp3")
            target.write_bytes(b"previous audio")
            info = {"done": 0, "failed": []}
            with patch.object(launcher.urllib.request, "urlopen", return_value=AudioResponse(b"new audio")):
                launcher.download_one(self.track, directory, info)
            self.assertEqual(target.read_bytes(), b"previous audio")
            self.assertEqual(Path(directory, "Track (2).mp3").read_bytes(), b"new audio")
            self.assertEqual(info["done"], 1)

