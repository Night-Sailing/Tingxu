"""Expose the MusicSquare library and playback engine to Subsonic clients."""

import argparse
import base64
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import hmac
from http.server import ThreadingHTTPServer
import ipaddress
import json
from pathlib import Path
import threading
import time
from urllib.error import URLError
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import Request, urlopen
from xml.etree.ElementTree import Element, SubElement, tostring

import launcher as music


TAILSCALE_IPV4 = ipaddress.ip_network('100.64.0.0/10')
VERSION = '1.16.1'
SOURCES = ('netease', 'joox')
FALLBACK_SOURCES = ('netease', 'qq', 'kuwo', 'migu', 'qianqian')
LIBRARY_KEYS = ('music-player-userlists-v1', 'music-player-favorite-playlists-v1')
PLAYLIST_EDITS_KEY = 'music-player-playlist-edits-v1'


def pack_id(value):
    return base64.urlsafe_b64encode(
        json.dumps(value, ensure_ascii=False, separators=(',', ':')).encode()
    ).decode().rstrip('=')


def unpack_id(value):
    return json.loads(base64.urlsafe_b64decode(value + '=' * (-len(value) % 4)))


def stamp(timestamp):
    return datetime.fromtimestamp(timestamp, timezone.utc).isoformat(timespec='seconds')


def upstream_url(value):
    url = urlsplit(value)
    return value if url.scheme in ('http', 'https') and url.hostname else ''


def normalize_track(row, source=''):
    audio = row.get('rawUrl') or row.get('audioUrl') or row.get('streamUrl') or ''
    if audio.startswith('/api/stream?'):
        audio = parse_qs(urlsplit(audio).query).get('u', [''])[0]
    return {
        'title': row.get('title') or row.get('name') or '',
        'artist': row.get('artist') or '',
        'album': row.get('album') or '',
        'source': row.get('source') or source,
        'id': str(row.get('songid') or row.get('songMid') or row.get('id') or ''),
        'ext': (row.get('ext') or 'mp3').lower(),
        'duration': int(row.get('duration') or 0),
        'audio': upstream_url(audio),
        'cover': row.get('pic') or row.get('cover') or '',
        'lyrics': row.get('lrc') or row.get('lrcUrl') or '',
    }


def playlist_track_key(track):
    identity = [track['source'] or 'netease']
    identity.extend([track['id']] if track['id'] else [track['title'], track['artist'], track['album']])
    return json.dumps(identity, ensure_ascii=False, separators=(',', ':'))


def search_sources(query, limit, executor):
    jobs = [executor.submit(music.meting_search, query, source, limit) for source in SOURCES]
    rows = [row for job in jobs for row in job.result()]
    if not rows:
        rows = music.mdl_tracks(query, list(FALLBACK_SOURCES), size=min(limit, 8))
    # Prefer title/artist matches while preserving the upstream order for ties.
    keyword = music.norm(query)
    tracks = [normalize_track(row) for row in rows]
    return sorted(tracks, key=lambda track: (
        keyword not in music.norm(track['title'] + ' ' + track['artist']),
        keyword not in music.norm(track['title']),
    ))


def matching_tracks(track, rows):
    title, artist = music.norm(track['title']), music.norm(track['artist'])
    exact_id, same_source, other_sources = [], [], []
    for row in rows:
        if not row['audio']:
            continue
        if track['id'] and (row['source'], row['id']) == (track['source'], track['id']):
            exact_id.append(row)
        elif music.norm(row['title']) == title and (not artist or music.norm(row['artist']) == artist):
            (same_source if row['source'] == track['source'] else other_sources).append(row)
    return exact_id + same_source + other_sources


class MobileServer(ThreadingHTTPServer):
    def __init__(self, address, config_path):
        config = json.loads(config_path.read_text(encoding='utf-8-sig'))
        self.owner = config['user']
        self.users = set(config.get('users') or [self.owner]) | {self.owner}
        self.password = config['password']
        if not self.password:
            raise ValueError('The mobile gateway requires a password.')
        self.legacy_library = config_path.with_name('library.json')
        self.tracks = OrderedDict()
        self.tracks_lock = threading.Lock()
        self.search_pool = ThreadPoolExecutor(max_workers=4)
        super().__init__(address, MobileHandler)

    def remember(self, track):
        # Store only a track identity in the URL. The server resolves the audio address.
        song_id = 'ms-' + pack_id([track[key] for key in
                                  ('source', 'id', 'title', 'artist', 'album', 'ext')])
        with self.tracks_lock:
            if track['audio'] or song_id not in self.tracks:
                self.tracks[song_id] = track
            self.tracks.move_to_end(song_id)
            if len(self.tracks) > 4096:
                self.tracks.popitem(last=False)
        return song_id

    def lookup(self, song_id):
        with self.tracks_lock:
            track = self.tracks.get(song_id)
        if track:
            return track
        if len(song_id) > 3500:
            return None
        try:
            if song_id.startswith('ms-'):
                parts = unpack_id(song_id[3:])
                if not isinstance(parts, list) or len(parts) != 6:
                    return None
                if not all(isinstance(part, str) and len(part) <= 500 for part in parts):
                    return None
                source, track_id, title, artist, album, ext = parts
                return normalize_track(dict(source=source, id=track_id, title=title,
                                            artist=artist, album=album, ext=ext))
            legacy = unpack_id(song_id)
            if isinstance(legacy, dict) and legacy.get('t') == 's':
                return normalize_track(dict(title=str(legacy.get('n', ''))[:500],
                                            artist=str(legacy.get('a', ''))[:500],
                                            album=str(legacy.get('b', ''))[:500]))
        except (ValueError, TypeError):
            return None
        return None

    def playlists(self):
        library = music.read_library()
        edits = json.loads(library.get(PLAYLIST_EDITS_KEY, '{}'))
        playlists = {}
        try:
            changed = stamp(Path(music.library_path()).stat().st_mtime)
        except FileNotFoundError:
            changed = stamp(0)
        for key in LIBRARY_KEYS:
            for item in json.loads(library.get(key, '[]')):
                source = item.get('source') or 'netease'
                uid = 'ms-pl-' + pack_id([key, source, str(item['id'])])
                edit_key = (item.get('source') or 'local') + ':' + str(item['id'])
                removed = {record['key'] for record in edits.get(edit_key, [])}
                saved = item.get('tracks') or []
                rows = [track for row in saved if playlist_track_key(track := normalize_track(row, source)) not in removed]
                remote = None
                if not saved and not item.get('loaded') and item.get('count') and key == LIBRARY_KEYS[1]:
                    remote = (source, str(item['id']), removed)
                playlists[uid] = (item['name'], changed, rows, remote, max(0, (item.get('count') or 0) - len(removed)))
        if self.legacy_library.is_file():
            old = json.loads(self.legacy_library.read_text(encoding='utf-8-sig'))
            for uid, item in old.get('playlists', {}).items():
                rows = [track for song_id in item.get('songs', [])
                        if (track := self.lookup(song_id)) is not None and track['title']]
                playlists[uid] = (item['name'], item.get('changed', stamp(0)), rows, None, 0)
        return playlists

    def candidates(self, track, search_only=False):
        if not search_only and track['audio']:
            yield track
        if not search_only and track['source'] == 'netease' and track['id'].isdecimal():
            yield {
                **track,
                'audio': music.METING + '?' + urlencode({
                    'server': 'netease', 'type': 'url', 'id': track['id'],
                }),
            }
        title, artist = track['title'], track['artist']
        query = (title + ' ' + artist).strip()
        if not title:
            return
        rows = search_sources(query, 12, self.search_pool)
        yield from matching_tracks(track, rows)
        yield from matching_tracks(track, [
            normalize_track(row)
            for row in music.mdl_tracks(query, list(FALLBACK_SOURCES), size=4)
        ])


def xml_nodes(parent, values):
    for name, value in values.items():
        if isinstance(value, list):
            for item in value:
                node = SubElement(parent, name)
                if isinstance(item, dict):
                    xml_nodes(node, item)
                else:
                    node.text = str(item)
        elif isinstance(value, dict):
            xml_nodes(SubElement(parent, name), value)
        elif name == 'text':
            parent.text = str(value)
        else:
            parent.set(name, str(value).lower() if isinstance(value, bool) else str(value))


class MobileHandler(music.Handler):
    protocol_version = 'HTTP/1.0'
    server_version = 'MusicSquare/1.0'

    def send_bytes(self, body, content_type, status=200):
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(body)

    def response(self, fields=None, error=None):
        payload = {'status': 'failed' if error else 'ok', 'version': VERSION}
        payload.update({'error': {'code': error[0], 'message': error[1]}} if error else fields or {})
        if self.params.get('f', '').lower() == 'json':
            self.send_bytes(json.dumps({'subsonic-response': payload}, ensure_ascii=False).encode(),
                            'application/json')
            return
        root = Element('subsonic-response', xmlns='http://subsonic.org/restapi')
        xml_nodes(root, payload)
        self.send_bytes(tostring(root, encoding='utf-8', xml_declaration=True), 'application/xml')

    def authenticated(self):
        query = self.params
        if query.get('u') not in self.server.users:
            return False
        password = self.server.password.encode()
        if 'p' in query:
            supplied = query['p'].encode()
            if supplied.startswith(b'enc:'):
                try:
                    supplied = bytes.fromhex(query['p'][4:])
                except ValueError:
                    return False
            return hmac.compare_digest(supplied, password)
        if query.get('s') and query.get('t'):
            digest = hashlib.md5(password + query['s'].encode()).hexdigest()
            return hmac.compare_digest(query['t'].encode(), digest.encode())
        return False

    def do_GET(self):
        url = urlsplit(self.path)
        values = parse_qs(url.query, keep_blank_values=True)
        if self.command == 'POST':
            try:
                length = int(self.headers.get('Content-Length') or 0)
                if not 0 <= length <= 16384:
                    raise ValueError
                body = parse_qs(self.rfile.read(length).decode(), keep_blank_values=True)
                for key, items in body.items():
                    values.setdefault(key, items)
            except ValueError:
                self.send_bytes(b'Invalid form', 'text/plain', 400)
                return
        self.params = {key: items[0] for key, items in values.items()}
        if url.path == '/':
            self.send_bytes(b'MusicSquare Subsonic', 'text/plain')
            return
        if not url.path.startswith('/rest/'):
            self.send_bytes(b'Not found', 'text/plain', 404)
            return
        if not self.authenticated():
            self.response(error=(40, 'Wrong username or password'))
            return
        method = url.path.removeprefix('/rest/').removesuffix('.view')
        try:
            self.dispatch(method)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            self.close_connection = True
        except Exception:
            self.response(error=(0, 'MusicSquare could not complete the request'))

    do_POST = do_HEAD = do_GET

    def song(self, track, parent=''):
        song_id = self.server.remember(track)
        ext = track['ext'] if track['ext'] in music.MIME_BY_EXT else 'mp3'
        return {
            'id': song_id, 'parent': parent, 'isDir': False, 'type': 'music',
            'title': track['title'], 'artist': track['artist'], 'album': track['album'],
            'duration': track['duration'], 'suffix': ext, 'coverArt': song_id,
            'contentType': music.MIME_BY_EXT[ext],
        }

    def playlists_response(self, method):
        library = self.server.playlists()
        song_id = self.params.get('id')
        detail = method != 'getPlaylists'
        if detail and song_id not in library:
            self.response(error=(70, 'Playlist not found'))
            return
        selection = [song_id] if detail else library
        playlists = []
        for uid in selection:
            name, changed, rows, remote, remote_count = library[uid]
            if detail and remote:
                source, pid, removed = remote
                fetch = music.netease_detail if source == 'netease' else (
                    lambda key: music.platform_playlist(source, key)
                )
                rows = [track for row in fetch(pid)['tracks']
                        if playlist_track_key(track := normalize_track(row, source)) not in removed]
            item = {
                'id': uid, 'name': name, 'owner': self.server.owner, 'public': False,
                'songCount': remote_count if remote and not detail else len(rows),
                'duration': sum(row['duration'] for row in rows),
                'created': changed, 'changed': changed,
            }
            if detail:
                item['entry'] = [self.song(row, uid) for row in rows]
            playlists.append(item)
        self.response({'playlist': playlists[0]} if detail else {'playlists': {'playlist': playlists}})

    def search_response(self, method):
        query = self.params.get('query', '').strip()[:300]
        count = min(50, max(0, int(self.params.get('songCount') or 20)))
        offset = min(100, max(0, int(self.params.get('songOffset') or 0)))
        if query and count:
            rows = search_sources(query, min(50, count + offset), self.server.search_pool)
        elif count:
            rows = (track for _, _, tracks, _, _ in self.server.playlists().values()
                    for track in tracks)
        else:
            rows = ()
        songs = {}
        for track in rows:
            if track['title']:
                song = self.song(track)
                songs[song['id']] = song
        results = list(songs.values())[offset:offset + count]
        key = {'search': 'searchResult', 'search2': 'searchResult2', 'search3': 'searchResult3'}[method]
        self.response({key: {'artist': [], 'album': [], 'match' if method == 'search' else 'song': results}})

    def media_response(self, method):
        song_id = self.params.get('id', '')
        track = self.server.lookup(song_id)
        if method == 'getLyrics':
            track = normalize_track(dict(title=self.params.get('title', '')[:300],
                                         artist=self.params.get('artist', '')[:300]))
        if not track:
            self.response(error=(70, 'Song not found'))
            return
        if method == 'getSong':
            self.response({'song': {**self.song(track), 'id': song_id}})
            return
        if method in ('stream', 'download'):
            self.stream(track, method)
            return
        self.metadata(track, method)

    def stream(self, track, method):
        tried = set()
        for candidate in self.server.candidates(track):
            audio = candidate['audio']
            if audio in tried:
                continue
            tried.add(audio)
            path = music.cache_path(audio)
            if music.prefetch_to_cache(audio, candidate['source'], path):
                name = None
                if method == 'download':
                    name = music.safe_filename(track['title']) + '.' + candidate['ext']
                self._serve_cache(path, candidate['ext'], name)
                return
        self.send_bytes(b'MusicSquare audio unavailable', 'text/plain', 502)

    def metadata(self, track, method):
        key = 'cover' if method == 'getCoverArt' else 'lyrics'
        info = track[key]
        if not info:
            info = next((row[key] for row in self.server.candidates(track, search_only=True)
                         if row[key]), '')
        if info and upstream_url(info):
            try:
                with urlopen(Request(info, headers={'User-Agent': music.UA}), timeout=8) as reply:
                    limit = 4 * 1024 * 1024 if key == 'cover' else 128 * 1024
                    body = reply.read(limit + 1)
                    if key == 'cover':
                        mime = reply.headers.get_content_type()
                        if len(body) <= limit and mime in (
                            'image/jpeg', 'image/png', 'image/webp', 'image/gif', 'image/avif',
                        ):
                            self.send_bytes(body, mime)
                            return
                    else:
                        info = body.decode('utf-8-sig', 'replace') if len(body) <= limit else ''
            except (OSError, URLError):
                info = ''
        if key == 'cover':
            self.send_bytes(b'', 'text/plain', 404)
        elif method == 'getLyrics':
            self.response({'lyrics': {'artist': track['artist'], 'title': track['title'], 'text': info}})
        else:
            # The extension permits unsynchronized text when no parsed timings are available.
            line = [{'value': text} for text in info.splitlines() if text.strip()]
            lyrics = {'displayArtist': track['artist'], 'displayTitle': track['title'],
                      'lang': 'und', 'synced': False, 'line': line}
            self.response({'lyricsList': {'structuredLyrics': [lyrics] if line else []}})

    def dispatch(self, method):
        empty = {
            'ping': {},
            'getLicense': {'license': {'valid': True}},
            'getOpenSubsonicExtensions': {'openSubsonicExtensions': [
                {'name': 'formPost', 'versions': [1]},
            ]},
            'getMusicFolders': {'musicFolders': {'musicFolder': [{'id': '1', 'name': 'MusicSquare'}]}},
            'getArtists': {'artists': {'index': []}},
            'getIndexes': {'indexes': {'index': []}},
            'getAlbumList': {'albumList': {'album': []}},
            'getAlbumList2': {'albumList2': {'album': []}},
            'getGenres': {'genres': {'genre': []}},
            'getStarred': {'starred': {}},
            'getStarred2': {'starred2': {}},
            'getScanStatus': {'scanStatus': {'scanning': False}},
            'getNowPlaying': {'nowPlaying': {'entry': []}},
            'getBookmarks': {'bookmarks': {'bookmark': []}},
            'getUser': {'user': {'username': self.params.get('u'), 'streamRole': True}},
            'scrobble': {},
        }
        if method in empty:
            self.response(empty[method])
        elif method in ('getPlaylists', 'getPlaylist'):
            self.playlists_response(method)
        elif method in ('search', 'search2', 'search3'):
            self.search_response(method)
        elif method in ('getSong', 'stream', 'download', 'getCoverArt', 'getLyrics', 'getLyricsBySongId'):
            self.media_response(method)
        else:
            self.response(error=(0, 'MusicSquare does not support this operation'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', required=True, type=Path, help='Existing gateway config.json')
    parser.add_argument('--host', required=True, type=ipaddress.IPv4Address)
    parser.add_argument('--port', type=int, default=4533)
    args = parser.parse_args()
    if not (args.host.is_loopback or args.host in TAILSCALE_IPV4):
        parser.error('--host must be a Tailscale IPv4 address or loopback address')
    for attempt in range(30):
        try:
            server = MobileServer((str(args.host), args.port), args.config)
            break
        except OSError as exc:
            if getattr(exc, 'winerror', None) != 10049 or attempt == 29:
                raise
            time.sleep(3)
    with server:
        server.serve_forever()


if __name__ == '__main__':
    main()
