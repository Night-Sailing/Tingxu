'''
音乐播放器桌面版启动器（双引擎版）
- 本地 HTTP 服务提供页面、歌单代理、搜索、播放流代理
- 引擎一：第三方 meting 接口（快，网易云 / JOOX 稳定）
- 引擎二：musicdl 2.14.2（慢，多源兜底，含 QQ / 酷我 / 咪咕 / 千千）
- 播放统一走 /api/stream，完整下载后从缓存响应 Range
'''
import ctypes
from concurrent.futures import ThreadPoolExecutor
from ctypes import wintypes
import functools
import hashlib
import http.server
import io
import json
import os
import re
import shutil
import socketserver
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request

import webview

BASE = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))
DATA_ROOT = os.path.join(os.environ.get('LOCALAPPDATA', os.path.expanduser('~')), 'MusicPlayerDesktop')
UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/120.0 Safari/537.36')
METING = 'https://api.qijieya.cn/meting/'
NETEASE_LIST = 'https://music.163.com/api/personalized/playlist?limit=50'
NETEASE_API = 'https://music.163.com/api/'
PLAYLIST_CATEGORIES = ('华语', '欧美', '日语', '韩语', '流行', '摇滚', '轻音乐')
PLAYLIST_HOSTS = {
    'music.163.com': 'netease', 'y.music.163.com': 'netease', '163cn.tv': 'netease',
    'y.qq.com': 'qq', 'c6.y.qq.com': 'qq', 'i.y.qq.com': 'qq',
    'kuwo.cn': 'kuwo', 'www.kuwo.cn': 'kuwo', 'm.kuwo.cn': 'kuwo',
}
_CACHE = {}
_CACHE_TTL = 300
_CACHE_LOCK = threading.Lock()

# 打包成窗口程序后 stdout / stderr 可能是 None，任何 print 都会炸
if sys.stdout is None:
    sys.stdout = io.StringIO()
if sys.stderr is None:
    sys.stderr = io.StringIO()

MIME_BY_EXT = {
    'mp3': 'audio/mpeg', 'flac': 'audio/flac', 'm4a': 'audio/mp4', 'aac': 'audio/aac',
    'ogg': 'audio/ogg', 'oga': 'audio/ogg', 'opus': 'audio/ogg', 'wav': 'audio/wav',
    'ape': 'audio/x-ape', 'wv': 'audio/x-wavpack', 'mp4': 'video/mp4',
}
REFERER_BY_SOURCE = {
    'netease': 'https://music.163.com/',
    'qq': 'https://y.qq.com/', 'tencent': 'https://y.qq.com/',
    'kuwo': 'https://www.kuwo.cn/', 'kugou': 'https://www.kugou.com/',
    'migu': 'https://music.migu.cn/', 'qianqian': 'https://music.taihe.com/',
}
MDL_CLASS = {
    'netease': 'NeteaseMusicClient', 'qq': 'QQMusicClient', 'kuwo': 'KuwoMusicClient',
    'migu': 'MiguMusicClient', 'qianqian': 'QianqianMusicClient',
}


def norm(text):
    """去除空白与标点，用于判断是否为同一首歌。"""
    return re.sub(r'[\s\-_·•,.。、（）()\[\]【】\'"“”‘’!！?？]', '', str(text or '')).lower()


def fetch_json(url, headers=None, timeout=15):
    req = urllib.request.Request(url, headers=headers or {'User-Agent': UA})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.load(resp)


def cached(key, fn, ttl=None):
    now = time.time()
    with _CACHE_LOCK:
        hit = _CACHE.get(key)
        if hit and now - hit[0] < (ttl or _CACHE_TTL):
            return hit[1]
    value = fn()
    with _CACHE_LOCK:
        _CACHE[key] = (time.time(), value)
    return value


def song_id_from_url(url):
    try:
        return (urllib.parse.parse_qs(urllib.parse.urlparse(url).query).get('id') or [''])[0]
    except Exception:
        return ''


def build_stream(url, source, ext):
    return '/api/stream?u=' + urllib.parse.quote(url, safe='') + '&src=' + source + '&ext=' + ext


def meting_track(it, source):
    """把 meting 返回的一条结果转成统一曲目结构。"""
    audio = it.get('url') or ''
    return {
        'id': song_id_from_url(audio),
        'title': it.get('name') or '',
        'artist': it.get('artist') or '',
        'album': '',
        'duration': 0,
        'ext': 'mp3',
        'bitrate': 0,
        'source': source,
        'rawUrl': audio,
        'streamUrl': build_stream(audio, source, 'mp3'),
        'pic': it.get('pic') or '',
        'lrc': it.get('lrc') or '',
    }


# ---------------------------------------------------------------- meting 引擎

def meting_search(keyword, source, limit=20, page=1):
    """单源搜索。空结果不进缓存——接口限流时返回空数组，缓存住会锁死三分钟。"""
    url = (METING + '?server=' + urllib.parse.quote(source) + '&type=search&id='
           + urllib.parse.quote(keyword) + '&limit=%d&page=%d' % (limit, page))
    key = 'search-%s-%s-%d-%d' % (source, keyword, limit, page)
    with _CACHE_LOCK:
        hit = _CACHE.get(key)
        if hit and time.time() - hit[0] < 180:
            return hit[1]
    try:
        data = fetch_json(url, timeout=20)
    except Exception as exc:
        print('meting search failed:', source, str(exc)[:100])
        return []
    if not isinstance(data, list):
        return []
    rows = [meting_track(it, source) for it in data if it.get('url')]
    if rows:
        with _CACHE_LOCK:
            _CACHE[key] = (time.time(), rows)
    return rows


def meting_search_retry(keyword, source, limit=20, page=1, tries=2):
    """meting 会限流返回空数组，空则退避重试。"""
    for attempt in range(tries):
        rows = meting_search(keyword, source, limit, page)
        if rows:
            return rows
        if attempt + 1 < tries:
            time.sleep(2.5)
    return []


# --------------------------------------------------------------- musicdl 引擎

_MDL_LOCK = threading.Lock()
_MDL_CLIENTS = {}
_MDL_READY = False
_MDL_ERROR = ''
_MDL_WORK_DIR = os.path.join(DATA_ROOT, 'musicdl_outputs')


def _patch_musicdl():
    """禁用 musicdl 里那个被安全软件判为风险的解析器，其余解析器照常工作。

    该解析器只是网易云 21 个音质解析器中的第 8 个。实测禁用后，
    五个源仍全部返回有效直链，浏览器全部可解码。
    """
    try:
        from musicdl.modules.sources.netease import NeteaseMusicClient

        def _disabled(self, *args, **kwargs):
            raise RuntimeError('parser disabled')

        NeteaseMusicClient._parsewithbileizhenapi = _disabled
    except Exception as exc:
        print('patch musicdl failed:', str(exc)[:120])


def _quiet_console():
    """musicdl 用 rich 往标准输出刷进度条。标准输出已重定向到内存缓冲，
    这里只需把 rich 的全局 console 也指向缓冲，避免窗口程序里出现乱码。
    不能替换 Progress 类——库内部会下标访问它的属性。"""
    try:
        import rich.console
        rich.console.Console.file = property(lambda self: sys.stdout)
    except Exception as exc:
        print('quiet console failed:', str(exc)[:100])


def mdl_client(sources):
    """按源集合缓存 musicdl 客户端，初始化成本较高。"""
    global _MDL_READY, _MDL_ERROR
    with _MDL_LOCK:
        key = ','.join(sorted(sources))
        if key in _MDL_CLIENTS:
            return _MDL_CLIENTS[key]
        try:
            if not _MDL_READY:
                _patch_musicdl()
                _quiet_console()
                _MDL_READY = True
            from musicdl.musicdl import MusicClient
            names = [MDL_CLASS[s] for s in sources if s in MDL_CLASS]
            if not names:
                return None
            client = MusicClient(
                music_sources=names,
                init_music_clients_cfg={
                    name: {'search_size_per_source': 6, 'work_dir': _MDL_WORK_DIR}
                    for name in names
                },
            )
            _MDL_CLIENTS[key] = client
            return client
        except Exception as exc:
            _MDL_ERROR = str(exc)[:200]
            print('musicdl init failed:', _MDL_ERROR)
            return None


def mdl_tracks(keyword, sources, size=6):
    """musicdl 搜索，返回统一曲目结构。异常全部吞掉，不拖垮服务。"""
    client = mdl_client(sources)
    if client is None:
        return []
    try:
        result = client.search(keyword)
    except Exception as exc:
        print('musicdl search failed:', str(exc)[:150])
        return []
    rows = []
    for src_name, songs in (result or {}).items():
        src = next((k for k, v in MDL_CLASS.items() if v == src_name), src_name)
        for s in (songs or [])[:size]:
            url = getattr(s, 'download_url', '') or ''
            if not url:
                continue
            ext = (getattr(s, 'ext', '') or 'mp3').lower()
            duration = getattr(s, 'duration_s', 0) or 0
            rows.append({
                'id': str(getattr(s, 'identifier', '') or ''),
                'title': getattr(s, 'song_name', '') or '',
                'artist': getattr(s, 'singers', '') or '',
                'album': getattr(s, 'album', '') or '',
                'duration': round(float(duration)),
                'ext': ext,
                'bitrate': getattr(s, 'bitrate', 0) or 0,
                'source': src,
                'rawUrl': url,
                'streamUrl': build_stream(url, src, ext),
                'pic': getattr(s, 'cover_url', '') or '',
                'lrc': getattr(s, 'lyric', '') or '',
            })
    return rows


# ------------------------------------------------------------------ 歌单相关

def playlist_link(value):
    def parse(url):
        parsed = urllib.parse.urlsplit(url)
        if (parsed.scheme not in ('https', 'http') or parsed.hostname not in PLAYLIST_HOSTS
                or parsed.username is not None or parsed.port not in (None, 443, 80)):
            raise ValueError('请输入网易云、QQ 音乐或酷我的歌单链接')
        return parsed

    def identity(url):
        parsed = parse(url)
        route = parsed.path + '?' + parsed.query + '&' + parsed.fragment
        match = re.search(r'(?:/playlist/|/playlist_detail/|/play_detail/|/plays_detail/|[?&](?:disstid|playlistid)=)(\d+)(?=\D|$)', route, re.I)
        if not match and re.search(r'/playlist(?:[.?/]|$)', route, re.I):
            match = re.search(r'[?&](?:id|pid)=(\d+)(?=\D|$)', route, re.I)
        if match:
            return {'source': PLAYLIST_HOSTS[parsed.hostname], 'id': match[1]}
        return None

    result = identity(value)
    if result:
        return result
    parsed = parse(value)
    if parsed.hostname in ('163cn.tv', 'c6.y.qq.com', 'y.music.163.com', 'i.y.qq.com'):
        class PlaylistRedirect(urllib.request.HTTPRedirectHandler):
            max_redirections = 4

            def redirect_request(self, req, fp, code, msg, headers, newurl):
                parse(newurl)
                return super().redirect_request(req, fp, code, msg, headers, newurl)

        req = urllib.request.Request(parsed._replace(scheme='https').geturl(), headers={'User-Agent': UA})
        with urllib.request.build_opener(PlaylistRedirect()).open(req, timeout=8) as response:
            result = identity(response.url)
            if result:
                return result
    raise ValueError('链接里没有可读取的歌单 ID，请使用歌单分享链接或输入数字 ID')


def netease_metadata(path, **params):
    query = urllib.parse.urlencode(params)
    data = fetch_json(NETEASE_API + path + ('?' + query if query else ''), timeout=8)
    if data.get('code') != 200:
        raise ValueError('网易云元数据暂不可用')
    return data


def netease_playlist_card(item):
    return {
        'id': str(item['id']), 'name': item.get('name', ''),
        'cover': item.get('coverImgUrl') or item.get('picUrl', ''),
        'count': item.get('trackCount'), 'source': 'netease',
        'desc': item.get('description') or '',
    }


def playlist_page(offset=0, limit=12, category='', query='', refresh=False):
    offset, limit = max(0, int(offset)), max(1, min(int(limit), 50))
    if category and category not in PLAYLIST_CATEGORIES:
        raise ValueError('不支持的歌单分类')

    def load():
        if query:
            result = netease_metadata('search/get/web', s=query, type=1000, limit=limit, offset=offset).get('result') or {}
            return result.get('playlists') or [], result.get('playlistCount') or 0
        if category:
            result = netease_metadata('playlist/list', order='hot', cat=category, limit=limit, offset=offset)
            return result.get('playlists') or [], result.get('total') or 0
        return netease_metadata('personalized/playlist', limit=50).get('result') or []

    key = ('playlist-page', category, query, offset if category or query else None, limit if category or query else None)
    if refresh:
        with _CACHE_LOCK:
            _CACHE.pop(key, None)
    data = cached(key, load)
    if category or query:
        rows, total = data
    else:
        rows, total = data[offset:offset + limit], len(data)
    next_offset = offset + len(rows)
    return {'items': [netease_playlist_card(item) for item in rows if item.get('id')],
            'total': total, 'nextOffset': next_offset, 'hasMore': bool(rows) and next_offset < total}


def qq_diss_request(pid, offset, limit):
    return {
        'module': 'music.srfDissInfo.DissInfo', 'method': 'CgiGetDiss',
        'param': {'disstid': int(pid), 'dirid': 0, 'song_begin': offset, 'song_num': limit, 'tag': 1},
    }


def qq_playlist_rpc(requests):
    body = {'comm': {'ct': 24, 'cv': 4747474}, **requests}
    query = urllib.parse.urlencode({'format': 'json', 'data': json.dumps(body, separators=(',', ':'))})
    result = fetch_json('https://u.y.qq.com/cgi-bin/musicu.fcg?' + query,
                        {'User-Agent': UA, 'Referer': REFERER_BY_SOURCE['qq']}, timeout=8)
    if result.get('code') != 0:
        raise ValueError('QQ 音乐歌单详情暂不可用')
    return result


def qq_cover_url(url):
    if url.startswith('http://'):
        return 'https://' + url[len('http://'):]
    return url


def qq_playlist_page(offset=0, limit=12, refresh=False):
    offset, limit = max(0, int(offset)), max(1, min(int(limit), 50))
    key = ('qq-playlist-page', offset, limit)
    if refresh:
        with _CACHE_LOCK:
            _CACHE.pop(key, None)

    def load():
        query = urllib.parse.urlencode({
            'picmid': 1, 'format': 'json', 'inCharset': 'utf8', 'outCharset': 'utf-8',
            'platform': 'yqq', 'categoryId': 10000000, 'sortId': 5,
            'sin': offset, 'ein': offset + limit - 1,
        })
        data = fetch_json('https://c.y.qq.com/splcloud/fcgi-bin/fcg_get_diss_by_tag.fcg?' + query,
                          {'User-Agent': UA, 'Referer': REFERER_BY_SOURCE['qq']}, timeout=8)
        if data.get('code') != 0 or not isinstance(data.get('data'), dict):
            raise ValueError('QQ 音乐歌单目录暂不可用')
        page = data['data']
        rows = page.get('list') or []
        items = [{
            'id': str(row['dissid']), 'name': row.get('dissname') or '',
            'cover': qq_cover_url(row.get('imgurl') or ''), 'source': 'qq',
            'desc': row.get('introduction') or '', 'count': None,
        } for row in rows if str(row.get('dissid') or '').isdecimal() and row.get('dissname')]
        for start in range(0, len(items), 12):
            batch = items[start:start + 12]
            requests = {f'diss{index}': qq_diss_request(item['id'], 0, 1) for index, item in enumerate(batch)}
            try:
                result = qq_playlist_rpc(requests)
            except (ValueError, OSError):
                continue
            for index, item in enumerate(batch):
                reply = result.get(f'diss{index}') or {}
                details = reply.get('data') or {}
                total = details.get('total_song_num')
                if reply.get('code') == 0 and details.get('code') == 0 and isinstance(total, int):
                    item['count'] = total
        next_offset = offset + len(rows)
        total = int(page.get('sum') or 0)
        return {'items': items, 'total': total, 'nextOffset': next_offset,
                'hasMore': bool(rows) and next_offset < total}

    return cached(key, load)


def netease_track_metadata(track):
    album = track.get('album') or track.get('al') or {}
    artists = track.get('artists') or track.get('ar') or []
    return {
        'name': track.get('name', ''), 'songid': str(track['id']),
        'artist': ' / '.join(artist.get('name', '') for artist in artists),
        'album': album.get('name', ''), 'pic': album.get('picUrl', ''),
        'duration': int((track.get('duration') or track.get('dt') or 0) / 1000),
        'source': 'netease',
    }


def netease_ordered_playlist_tracks(playlist):
    preview = {str(track['id']): netease_track_metadata(track)
               for track in playlist.get('tracks') or [] if track.get('id')}
    order = [str(entry['id']) for entry in playlist.get('trackIds') or [] if entry.get('id')]
    if not order:
        return list(preview.values())
    missing = list(dict.fromkeys(track_id for track_id in order if track_id not in preview))

    def read_batch(batch):
        params = json.dumps([{'id': track_id} for track_id in batch], separators=(',', ':'))
        try:
            rows = netease_metadata('v3/song/detail', c=params).get('songs') or []
        except (OSError, ValueError):
            return {}
        requested = set(batch)
        return {str(track['id']): netease_track_metadata(track)
                for track in rows if str(track.get('id')) in requested and track.get('name')}

    if missing:
        batches = [missing[start:start + 80] for start in range(0, len(missing), 80)]
        with ThreadPoolExecutor(max_workers=4) as executor:
            for batch in executor.map(read_batch, batches):
                preview.update(batch)
    return [preview[track_id] for track_id in order if track_id in preview]


def netease_detail(pid):
    """Read the public playlist order and fetch metadata for IDs outside the preview."""
    def build():
        try:
            data = netease_metadata('v6/playlist/detail', id=pid, n=1000, s=0)
            playlist = data.get('playlist') or {}
            if not playlist.get('id'):
                raise ValueError('网易云没有返回歌单')
            tracks = netease_ordered_playlist_tracks(playlist)
            reported = playlist.get('trackCount')
            return {
                'id': pid, 'name': playlist.get('name', ''), 'cover': playlist.get('coverImgUrl', ''),
                'description': playlist.get('description', ''), 'count': len(tracks),
                'reportedCount': reported, 'complete': reported is not None and len(tracks) == reported,
                'tracks': tracks, 'source': 'netease',
            }
        except (OSError, ValueError) as exc:
            print('netease ordered playlist detail failed:', str(exc)[:120])

        official_detail = None
        try:
            data = netease_metadata('playlist/detail', id=pid)
            playlist = data.get('playlist') or data.get('result') or {}
            official = playlist.get('tracks') or []
            if official:
                tracks = [netease_track_metadata(track) for track in official if track.get('id')]
                official_detail = {
                    'id': pid,
                    'name': playlist.get('name', ''),
                    'cover': playlist.get('coverImgUrl', ''),
                    'description': playlist.get('description', ''),
                    'count': len(tracks),
                    'complete': False,
                    'tracks': tracks,
                    'source': 'netease',
                }
        except Exception as exc:
            print('netease official detail failed:', str(exc)[:120])

        fallback_detail = None
        try:
            fallback_detail = platform_playlist('netease', pid)
            fallback_detail['complete'] = False
            try:
                items = cached('netease-raw-list', lambda: fetch_json(NETEASE_LIST).get('result') or [])
                for p in items:
                    if str(p.get('id')) == str(pid):
                        fallback_detail['name'] = p.get('name') or fallback_detail['name']
                        fallback_detail['cover'] = p.get('picUrl') or fallback_detail['cover']
                        break
            except Exception:
                pass
            if official_detail:
                if fallback_detail['name'].startswith('歌单 ') and official_detail['name']:
                    fallback_detail['name'] = official_detail['name']
                fallback_detail['cover'] = fallback_detail['cover'] or official_detail['cover']
                fallback_detail['description'] = official_detail['description']
        except Exception as exc:
            print('netease fallback detail failed:', str(exc)[:120])

        if official_detail and (not fallback_detail or
                                len(official_detail['tracks']) >= len(fallback_detail['tracks'])):
            return official_detail
        if fallback_detail:
            return fallback_detail
        if official_detail:
            return official_detail
        raise ValueError('playlist not found')

    return cached('detail-netease-' + str(pid), build)


def platform_playlist(server, pid):
    """Read the requested platform only. Kuwo IDs are never sent to Kugou."""
    if not pid.isdecimal():
        raise ValueError('歌单 ID 必须为数字')
    if server == 'qq':
        return cached(('qq-playlist', pid), lambda: qq_playlist_metadata(pid))
    if server == 'kuwo':
        return cached(('kuwo-playlist', pid), lambda: kuwo_playlist_metadata(pid))
    if server not in ('netease', 'kugou', 'tencent'):
        raise ValueError('不支持的歌单平台')
    mapped = server
    url = METING + '?server=' + urllib.parse.quote(mapped) + '&type=playlist&id=' + urllib.parse.quote(pid)
    raw = fetch_json(url, headers={'User-Agent': UA})
    if isinstance(raw, dict):
        raise ValueError(raw.get('error') or 'unknown playlist')
    if not isinstance(raw, list) or not raw:
        raise ValueError('empty playlist')
    tracks = []
    for it in raw:
        audio = it.get('url', '')
        tracks.append({
            'name': it.get('name', ''),
            'artist': it.get('artist', ''),
            'songid': song_id_from_url(audio),
            'album': '',
            'duration': 0,
            'rawUrl': audio,
            'pic': it.get('pic', ''),
            'lrcUrl': it.get('lrc', ''),
        })
    return {
        'id': pid,
        'name': '歌单 ' + pid,
        'cover': tracks[0].get('pic', '') if tracks else '',
        'description': '来自第三方接口的歌单，共 %d 首。' % len(tracks),
        'count': len(tracks),
        'tracks': tracks,
    }


def qq_track_metadata(track):
    album = track.get('album') or {}
    album_mid = album.get('mid') or track.get('albummid') or ''
    return {
        'songid': track.get('mid') or track.get('songmid') or '', 'source': 'qq',
        'name': track.get('name') or track.get('songname') or '',
        'artist': ' / '.join(artist.get('name', '') for artist in track.get('singer') or []),
        'album': album.get('name') or track.get('albumname') or '', 'duration': track.get('interval') or 0,
        'pic': 'https://y.gtimg.cn/music/photo_new/T002R150x150M000' + album_mid + '.jpg' if album_mid else '',
    }


def qq_playlist_metadata(pid):
    limit = 500
    offset = 0
    tracks = []
    info = {}
    total = None
    previous = None
    while True:
        try:
            reply = qq_playlist_rpc({'diss': qq_diss_request(pid, offset, limit)}).get('diss') or {}
            data = reply.get('data') or {}
            if reply.get('code') != 0 or data.get('code') != 0 or not data.get('dirinfo', {}).get('id'):
                raise ValueError('QQ 音乐无法读取这张歌单')
        except (ValueError, OSError):
            if not info:
                return qq_legacy_playlist_metadata(pid)
            break
        info = data['dirinfo']
        total = data.get('total_song_num', info.get('songnum', total))
        rows = data.get('songlist') or []
        signature = tuple(track.get('mid') for track in rows)
        if not rows or signature == previous:
            break
        previous = signature
        tracks.extend(qq_track_metadata(track) for track in rows if track.get('mid'))
        if not data.get('hasmore'):
            break
        offset += limit
    return {'id': pid, 'name': info.get('title') or '歌单 ' + pid, 'source': 'qq',
            'cover': qq_cover_url(info.get('picurl') or ''), 'description': info.get('desc') or '',
            'count': len(tracks), 'reportedCount': total, 'tracks': tracks}


def qq_legacy_playlist_metadata(pid):
    query = urllib.parse.urlencode({'type': 1, 'json': 1, 'utf8': 1, 'disstid': pid, 'format': 'json'})
    url = 'https://c.y.qq.com/qzone/fcg-bin/fcg_ucc_getcdinfo_byids_cp.fcg?' + query
    data = fetch_json(url, {'User-Agent': UA, 'Referer': REFERER_BY_SOURCE['qq']}, timeout=8)
    lists = data.get('cdlist') or []
    if data.get('code') != 0 or not lists:
        raise ValueError('QQ 音乐无法读取这张歌单')
    playlist = lists[0]
    tracks = [qq_track_metadata(track) for track in playlist.get('songlist') or [] if track.get('songmid')]
    return {'id': pid, 'name': playlist.get('dissname') or '歌单 ' + pid, 'source': 'qq',
            'cover': qq_cover_url(playlist.get('logo') or ''), 'description': playlist.get('desc') or '',
            'count': len(tracks), 'reportedCount': playlist.get('songnum'), 'tracks': tracks}


def kuwo_playlist_metadata(pid):
    tracks, total, playlist = [], None, {}
    for page in range(1, 11):
        query = urllib.parse.urlencode({'pid': pid, 'pn': page, 'rn': 100})
        url = 'https://www.kuwo.cn/api/www/playlist/playListInfo?' + query
        try:
            data = fetch_json(url, {'User-Agent': UA, 'Referer': REFERER_BY_SOURCE['kuwo']}, timeout=7)
        except OSError:
            if tracks:
                break
            raise
        if data.get('code') != 200 or not isinstance(data.get('data'), dict):
            if tracks:
                break
            raise ValueError('酷我暂未开放这张歌单的曲目元数据')
        playlist = data['data']
        total = int(playlist.get('total') or 0)
        rows = playlist.get('musicList') or []
        tracks.extend({'songid': str(row['rid']), 'name': row.get('name', ''), 'source': 'kuwo',
                       'artist': row.get('artist', ''), 'album': row.get('album', ''),
                       'duration': row.get('duration') or 0, 'pic': row.get('pic') or row.get('albumpic', '')}
                      for row in rows if row.get('rid'))
        if not rows or len(tracks) >= total:
            break
    return {'id': pid, 'name': playlist.get('name') or '歌单 ' + pid, 'source': 'kuwo',
            'cover': playlist.get('img') or '', 'description': playlist.get('info') or '',
            'count': len(tracks), 'reportedCount': total, 'tracks': tracks}


def artist_tracks(name, limit=200):
    """搜歌手 → 翻页抓取 → 按歌手名过滤去重 → 一整个歌单。

    接口没有「按歌手拿全部」的能力，只能走搜索翻页。页间必须节流，
    否则接口返回空数组。实测热门歌手约 180 首、翻 6 页、约 10 秒。
    """
    name_norm = norm(name)
    rows, seen, misses = [], set(), 0
    for page in range(1, 11):
        batch = meting_search_retry(name, 'netease', limit=50, page=page, tries=3)
        before = len(rows)
        for t in batch:
            if name_norm not in norm(t.get('artist')):
                continue
            key = norm(t.get('title')) + '|' + norm(t.get('artist'))
            if key in seen:
                continue
            seen.add(key)
            rows.append(t)
            if len(rows) >= limit:
                return rows
        misses = misses + 1 if len(rows) == before else 0
        if misses >= 2:
            break
        if page < 10:
            time.sleep(2.2)
    return rows


def artist_candidates(name):
    result = netease_metadata('search/get/web', s=name, type=100, limit=8).get('result') or {}
    return [{
        'id': str(artist['id']), 'name': artist['name'], 'source': 'netease',
        'aliases': artist.get('alias') or [], 'cover': artist.get('picUrl') or artist.get('img1v1Url') or '',
        'albumCount': artist.get('albumSize'), 'reportedCount': artist.get('musicSize'),
    } for artist in result.get('artists') or [] if artist.get('id') and artist.get('name')]


def artist_catalog(artist_id, offset=0, retry_ids=()):
    if not artist_id.isdecimal() or any(not key.isdecimal() for key in retry_ids):
        raise ValueError('无效的歌手或专辑 ID')
    offset = max(0, int(offset))
    if retry_ids:
        albums = [{'id': key} for key in dict.fromkeys(retry_ids[:8])]
        page = {}
    else:
        page = cached(('artist-albums', artist_id, offset), lambda: netease_metadata(
            'artist/albums/' + artist_id, limit=8, offset=offset))
        albums = page.get('hotAlbums') or []

    def album_songs(album):
        key = str(album['id'])

        def load():
            result = netease_metadata('album/' + key)
            rows = result.get('songs') or (result.get('album') or {}).get('songs') or []
            if not rows:
                raise ValueError('专辑没有返回曲目')
            return rows

        try:
            return cached(('album-songs', key), load), None
        except (OSError, ValueError):
            return [], key

    failed = []
    tracks = {}

    def add_rows(rows):
        for row in rows:
            credits = row.get('artists') or row.get('ar') or []
            if row.get('id') and any(str(artist.get('id')) == artist_id for artist in credits):
                tracks.setdefault(str(row['id']), netease_track_metadata(row))

    if offset == 0 and not retry_ids:
        try:
            hot = cached(('artist-hot', artist_id), lambda: netease_metadata('artist/' + artist_id))
            add_rows(hot.get('hotSongs') or [])
        except (OSError, ValueError):
            pass
    with ThreadPoolExecutor(max_workers=4) as executor:
        for rows, missed in executor.map(album_songs, albums):
            add_rows(rows)
            if missed:
                failed.append(missed)
    return {'items': list(tracks.values()), 'failedAlbums': failed,
            'nextOffset': offset + (0 if retry_ids else len(albums)),
            'endReached': not page.get('more') and not retry_ids}


def artist_search_page(name, source, page, artist_id=''):
    if source not in ('netease', 'qq', 'kuwo', 'joox') or page < 1 or (source != 'netease' and page > 10):
        raise ValueError('不支持该音源或页码')
    exact_name = norm(name)
    if source == 'netease':
        offset = (page - 1) * 50
        result = netease_metadata('search/get/web', s=name, type=1, limit=50, offset=offset).get('result') or {}
        songs = result.get('songs') or []
        total = result.get('songCount')
        rows = []
        for song in songs:
            credits = song.get('artists') or song.get('ar') or []
            matches = any(str(credit.get('id')) == artist_id if artist_id else norm(credit.get('name')) == exact_name
                          for credit in credits)
            if matches and song.get('id'):
                row = netease_track_metadata(song)
                rows.append(dict(row, id=row['songid'], title=row['name']))
        return {'items': rows, 'received': len(songs),
                'endReached': offset + len(songs) >= total if isinstance(total, int) else 0 < len(songs) < 50,
                'pageSignature': ','.join(sorted(str(song['id']) for song in songs if song.get('id')))}
    # This search endpoint cannot distinguish an empty last page from throttling.
    mapped = 'tencent' if source == 'qq' else source
    rows = meting_search_retry(name, mapped, limit=50, page=page, tries=1)
    return {'items': [dict(row, source=source) for row in rows if exact_name in {
        norm(part) for part in re.split(r'\s*(?:[/／、,，;；|&＆])\s*', row['artist'])
    }], 'received': len(rows), 'endReached': False}


# ------------------------------------------------------------- 播放缓存

CACHE_ROOT = os.path.join(DATA_ROOT, 'cache')
CACHE_LIMIT_BYTES = 1024 * 1024 * 1024  # 1 GB
WHOLE_PLAYBACK_LIMIT = 32 * 1024 * 1024
_PREFETCH_LOCK = threading.Lock()
_PREFETCH_JOBS = {}


def cache_path(url):
    """按地址哈希落到本地文件。地址里的时间戳会变，所以哈希的是完整地址。"""
    digest = hashlib.md5(('complete-v1:' + url).encode('utf-8')).hexdigest()
    return os.path.join(CACHE_ROOT, digest[:2], digest + '.bin')


def cache_ready(path):
    try:
        return os.path.getsize(path) > 0
    except FileNotFoundError:
        return False


def cache_prune():
    """缓存超过上限时，按修改时间删掉最旧的。"""
    try:
        files = []
        for root, _dirs, names in os.walk(CACHE_ROOT):
            for name in names:
                if not name.endswith('.bin'):
                    continue
                p = os.path.join(root, name)
                try:
                    st = os.stat(p)
                    files.append((st.st_mtime, st.st_size, p))
                except Exception:
                    pass
        total = sum(f[1] for f in files)
        if total <= CACHE_LIMIT_BYTES:
            return
        files.sort()
        for _mtime, size, p in files:
            try:
                os.remove(p)
                total -= size
            except Exception:
                pass
            if total <= CACHE_LIMIT_BYTES * 0.8:
                break
    except Exception:
        pass


# ------------------------------------------------------------- 批量下载

_DL_TASKS = {}
_DL_LOCK = threading.Lock()
LEGACY_DL_DIR = r'D:\音乐下载'
DEFAULT_DL_DIR = LEGACY_DL_DIR if os.path.isdir(LEGACY_DL_DIR) else os.path.join(os.path.expanduser('~'), 'Downloads', '听序')


def safe_filename(name):
    cleaned = re.sub(r'[\\/:*?"<>|\r\n\t]+', '_', str(name or '')).strip(' .')
    return (cleaned or 'music')[:110]


def download_one(track, target_dir, info):
    url = track.get('url') or ''
    src = track.get('src') or ''
    ext = str(track.get('ext') or 'mp3').lower()
    if not re.fullmatch(r'[a-z0-9]{1,8}', ext):
        ext = 'mp3'
    name = track.get('name') or ''
    info['current'] = name
    if not url:
        info['failed'].append({'name': name, 'error': '没有可用的下载地址', 'index': info.get('index', 0)})
        return
    stem = safe_filename(name)
    if stem.lower().endswith('.' + ext):
        stem = stem[:-(len(ext) + 1)] or 'music'
    reserved = r'CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³]'
    if re.fullmatch(reserved, stem.split('.')[0], re.I):
        stem = '_' + stem
    headers = {'User-Agent': UA}
    referer = REFERER_BY_SOURCE.get(src)
    if referer:
        headers['Referer'] = referer
    temporary = None
    try:
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=90) as resp:
            ctype = (resp.headers.get('Content-Type') or '').lower()
            first = resp.read(64 * 1024)
            if not first or ctype.startswith(('text/', 'application/json')) or first.lstrip().lower().startswith((b'<!doctype html', b'<html')):
                raise ValueError('音源未返回可下载的音频')
            with tempfile.NamedTemporaryFile(dir=target_dir, suffix='.part', delete=False) as fh:
                temporary = fh.name
                fh.write(first)
                shutil.copyfileobj(resp, fh, 64 * 1024)
                expected = resp.headers.get('Content-Length')
                if expected and fh.tell() != int(expected):
                    raise OSError('音频传输不完整')
        with _DL_LOCK:
            index = 1
            while True:
                suffix = f' ({index})' if index > 1 else ''
                path = os.path.join(target_dir, f'{stem}{suffix}.{ext}')
                if not os.path.lexists(path):
                    try:
                        os.rename(temporary, path)
                        temporary = None
                        break
                    except FileExistsError:
                        pass
                index += 1
            info['done'] += 1
    except Exception as exc:
        info['failed'].append({'name': name, 'error': str(exc)[:160], 'index': info.get('index', 0)})
    finally:
        if temporary:
            try:
                os.unlink(temporary)
            except OSError:
                pass


def run_download_task(task_id, tracks, target_dir):
    info = _DL_TASKS[task_id]
    try:
        os.makedirs(target_dir, exist_ok=True)
    except Exception as exc:
        info['error'] = '目录不可用：' + str(exc)[:120]
        info['finished'] = True
        return
    for index, track in enumerate(tracks):
        info['index'] = index
        download_one(track, target_dir, info)
    info['current'] = ''
    info['finished'] = True


# --------------------------------------------------------------- HTTP 服务

LIBRARY_KEYS = frozenset({
    'music-player-playlist-edits-v1',
    'music-player-library-v1', 'music-player-favorite-playlists-v1',
    'music-player-userlists-v1', 'music-player-prefs-v1',
    'music-player-lang', 'music-player-dl-dir',
})
LIBRARY_LOCK = threading.Lock()


def library_path():
    return os.path.join(DATA_ROOT, 'library.json')


def read_library():
    try:
        with open(library_path(), encoding='utf-8') as file:
            values = json.load(file)
    except FileNotFoundError:
        return {}
    if not isinstance(values, dict) or any(
        key not in LIBRARY_KEYS or not isinstance(value, str)
        for key, value in values.items()
    ):
        raise ValueError('Invalid library file')
    return values


def validate_library_value(key, value):
    if key not in LIBRARY_KEYS or not isinstance(value, str):
        raise ValueError('Invalid library entry')
    if key.endswith('-v1'):
        obj = json.loads(value)
        expected = list if key in {
            'music-player-favorite-playlists-v1', 'music-player-userlists-v1'
        } else dict
        if not isinstance(obj, expected):
            raise ValueError('Invalid library value')
def save_library_values(updates):
    if not isinstance(updates, dict) or not updates:
        raise ValueError('Invalid library entries')
    for key, value in updates.items():
        validate_library_value(key, value)
    with LIBRARY_LOCK:
        values = read_library()
        values.update(updates)
        path = library_path()
        directory = os.path.dirname(path)
        os.makedirs(directory, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8',
                                         dir=directory, delete=False) as file:
            temporary = file.name
            try:
                json.dump(values, file, ensure_ascii=False)
                file.flush()
                os.fsync(file.fileno())
            except Exception:
                file.close()
                os.unlink(temporary)
                raise
        try:
            os.replace(temporary, path)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)


def save_library_value(key, value):
    save_library_values({key: value})


class Handler(http.server.SimpleHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, fmt, *args):
        pass

    def _json(self, payload, status=200):
        body = json.dumps(payload, ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _params(self):
        parsed = urllib.parse.urlparse(self.path)
        params = urllib.parse.parse_qs(parsed.query)

        def param(key, default=''):
            return (params.get(key) or [default])[0]

        return parsed, param

    def _serve_cache(self, path, ext, download_name=None, whole=False):
        """从本地缓存文件直接应答，支持 Range。"""
        size = os.path.getsize(path)
        if whole and size > WHOLE_PLAYBACK_LIMIT:
            self.send_response(413)
            self.send_header('Content-Length', '0')
            self.end_headers()
            return
        start, end = 0, size - 1
        match = re.fullmatch(r'bytes=([0-9]{0,20})-([0-9]{0,20})',
                             self.headers.get('Range', '').strip()) if not whole else None
        if match and any(match.groups()):
            first, last = match.groups()
            if first:
                start = int(first)
                if last:
                    end = min(end, int(last))
            elif int(last) > 0:
                start = max(0, size - int(last))
            else:
                start = size
        else:
            match = None
        if start > end:
            self.send_response(416)
            self.send_header('Content-Range', 'bytes */%d' % size)
            self.send_header('Content-Length', '0')
            self.end_headers()
            return
        length = end - start + 1
        mime = MIME_BY_EXT.get((ext or '').lower(), 'audio/mpeg')
        self.send_response(206 if match else 200)
        self.send_header('Content-Type', mime)
        self.send_header('Accept-Ranges', 'bytes')
        self.send_header('Content-Length', str(length))
        if match:
            self.send_header('Content-Range', 'bytes %d-%d/%d' % (start, end, size))
        if download_name:
            self.send_header('Content-Disposition',
                             "attachment; filename*=UTF-8''" + urllib.parse.quote(download_name))
        self.end_headers()
        if self.command == 'HEAD':
            return
        try:
            with open(path, 'rb') as fh:
                fh.seek(start)
                remain = length
                while remain > 0:
                    chunk = fh.read(min(256 * 1024, remain))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remain -= len(chunk)
        except Exception:
            self.close_connection = True

    def _proxy_audio(self, target, src, ext, download_name=None, whole=False):
        """播放 / 下载统一代理：先看本地缓存，没有再回源并顺手落缓存。"""
        if not target:
            self.send_response(400)
            self.send_header('Content-Length', '0')
            self.end_headers()
            return

        path = cache_path(target)
        # 播放请求和后台预取共用同一个下载任务，避免重复回源或退回不稳定的流式播放。
        if prefetch_to_cache(target, src, path):
            self._serve_cache(path, ext, download_name, whole)
            return

        body = b'Audio download failed; playback was not started.'
        self.send_response(502)
        self.send_header('Content-Type', 'text/plain; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        return

    def do_GET(self):
        parsed, param = self._params()
        path = parsed.path

        if path == '/api/library':
            if self.headers.get('X-MusicSquare-Storage') != '1':
                self._json({'ok': False}, 403)
                return
            try:
                with LIBRARY_LOCK:
                    values = read_library()
                self._json({'ok': True, 'values': values})
            except (OSError, ValueError) as exc:
                self._json({'ok': False, 'error': str(exc)}, 500)
            return

        if path == '/api/playlists':
            try:
                offset, limit = param('offset', '0'), param('limit', '12')
                refresh = param('refresh') == '1'
                if param('server') == 'qq':
                    result = qq_playlist_page(offset, limit, refresh)
                else:
                    result = playlist_page(offset, limit, param('category'), param('query').strip()[:150], refresh)
                self._json({'ok': True, **result})
            except Exception as exc:
                self._json({'ok': False, 'error': str(exc)[:200], 'items': []})
            return
        if path == '/api/playlist-link':
            try:
                self._json({'ok': True, **playlist_link(param('url')[:2048])})
            except (OSError, ValueError) as exc:
                self._json({'ok': False, 'error': str(exc)[:200]})
            return

        if path in ('/api/artist/candidates', '/api/artist/catalog', '/api/artist/search-page'):
            try:
                name = param('name').strip()[:120]
                if path == '/api/artist/catalog':
                    result = artist_catalog(param('id'), param('offset', '0'), param('retry').split(',') if param('retry') else ())
                elif not name:
                    raise ValueError('请输入歌手名')
                elif path == '/api/artist/candidates':
                    result = {'items': artist_candidates(name)}
                else:
                    result = artist_search_page(name, param('source'), int(param('page', '1')), param('id'))
                self._json({'ok': True, **result})
            except Exception as exc:
                self._json({'ok': False, 'error': str(exc)[:200], 'items': []})
            return

        if path == '/api/stream':
            self._proxy_audio(param('u'), param('src'), param('ext'), whole=param('whole') == '1')
            return

        if path == '/api/download':
            name = param('name', 'music.mp3').replace('/', '_').replace('\\', '_')
            self._proxy_audio(param('url') or param('u'), param('src'), param('ext', 'mp3'),
                              download_name=name)
            return

        if path == '/api/search':
            kw = param('kw').strip()
            sources = [s for s in param('sources', 'netease,joox').split(',') if s]
            limit = max(1, min(int(param('limit', '20') or 20), 50))
            if not kw:
                self._json({'ok': False, 'error': 'empty keyword'})
                return
            items, errors = [], []
            for src in sources:
                try:
                    rows = meting_search_retry(kw, src, limit=limit)
                    if rows:
                        items.extend(rows)
                    else:
                        errors.append(src + ':empty')
                except Exception as exc:
                    errors.append(src + ':' + str(exc)[:60])
            if not items:
                # meting 全部空（多半是限流）→ 直接降级到 musicdl 多源
                items = mdl_tracks(kw, ['netease', 'qq', 'kuwo', 'migu'], size=3)
                if items:
                    errors.append('musicdl:ok')
            self._json({'ok': True, 'items': items, 'errors': errors})
            return

        if path == '/api/deepsearch':
            kw = param('kw').strip()
            sources = [s for s in param('sources', 'qq,kuwo,migu,qianqian').split(',') if s]
            size = max(1, min(int(param('size', '6') or 6), 20))
            if not kw:
                self._json({'ok': False, 'error': 'empty keyword'})
                return
            try:
                items = mdl_tracks(kw, sources, size=size)
                self._json({'ok': True, 'items': items, 'error': _MDL_ERROR})
            except Exception as exc:
                self._json({'ok': False, 'error': str(exc)[:200], 'items': []})
            return

        if path == '/api/fallback':
            title = param('title').strip()
            artist = param('artist').strip()
            source = param('source')
            if not title or source not in MDL_CLASS:
                self._json({'ok': False, 'error': 'invalid title or source'})
                return

            def credits(value):
                return {norm(part) for part in re.split(r'[/／、,，;；|&＆]', value) if norm(part)}

            keyword = (title + ' ' + artist).strip()
            artists = credits(artist)

            def matches(row):
                return (norm(row.get('title')) == norm(title)
                        and (not artists or artists & credits(row.get('artist') or '')))

            rows = meting_search_retry(keyword, source, limit=5, tries=1) if source == 'netease' else []
            track = next((row for row in rows if matches(row)), None)
            if not track:
                track = next((row for row in mdl_tracks(keyword, [source]) if matches(row)), None)
            self._json({'ok': bool(track), 'track': track})
            return

        if path == '/api/artist':
            name = param('name').strip()
            limit = max(10, min(int(param('limit', '200') or 200), 300))
            if not name:
                self._json({'ok': False, 'error': 'empty name'})
                return
            try:
                rows = artist_tracks(name, limit)
                self._json({'ok': True, 'items': rows, 'count': len(rows)})
            except Exception as exc:
                self._json({'ok': False, 'error': str(exc)[:200], 'items': []})
            return

        if path == '/api/dl_status':
            tid = param('task')
            with _DL_LOCK:
                info = dict(_DL_TASKS.get(tid) or {'error': 'task not found'})
            howmany = len(info.get('failed') or [])
            info['failedCount'] = howmany
            self._json({'ok': True, 'status': info})
            return

        if path == '/api/prefetch':
            target = param('u')
            src = param('src', 'netease')
            ok = bool(target) and prefetch_to_cache(target, src, cache_path(target))
            self._json({'ok': ok})
            return

        if path == '/api/dl_default_dir':
            self._json({'ok': True, 'dir': DEFAULT_DL_DIR})
            return

        if path in ('/api/detail', '/api/playlist', '/api/platformplaylist'):
            pid = param('id')
            server = param('server', 'netease')
            try:
                if not pid.isdecimal():
                    raise ValueError('歌单 ID 必须为数字')
                if param('refresh') == '1':
                    cache_key = 'detail-netease-' + pid if server == 'netease' else (server + '-playlist', pid)
                    with _CACHE_LOCK:
                        _CACHE.pop(cache_key, None)
                detail = netease_detail(pid) if server == 'netease' else platform_playlist(server, pid)
                self._json({'ok': True, 'detail': detail})
            except Exception as exc:
                self._json({'ok': False, 'error': str(exc)[:200]})
            return

        if path == '/api/health':
            self._json({'ok': True, 'musicdl': _MDL_ERROR or 'ready', 'sources': list(MDL_CLASS)})
            return

        return super().do_GET()


    def do_POST(self):
        parsed, param = self._params()
        if parsed.path == '/api/library':
            if (self.headers.get('X-MusicSquare-Storage') != '1'
                    or self.headers.get('Origin') != 'http://' + self.headers.get('Host', '')):
                self._json({'ok': False}, 403)
                return
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if not 0 < length <= 32 * 1024 * 1024:
                    self._json({'ok': False, 'error': 'Invalid library size'}, 413)
                    return
                payload = json.loads(self.rfile.read(length).decode('utf-8'))
                if 'values' in payload:
                    save_library_values(payload['values'])
                else:
                    save_library_value(payload['key'], payload['value'])
                self._json({'ok': True})
            except (OSError, ValueError, KeyError, TypeError) as exc:
                self._json({'ok': False, 'error': str(exc)}, 500)
            return
        if parsed.path != '/api/dl_batch':
            self.send_response(404)
            self.send_header('Content-Length', '0')
            self.end_headers()
            return
        if (self.headers.get('Origin') != 'http://' + self.headers.get('Host', '')
                or self.headers.get_content_type() != 'application/json'):
            self._json({'ok': False}, 403)
            return
        try:
            length = int(self.headers.get('Content-Length') or 0)
            if not 0 < length <= 32 * 1024 * 1024:
                self._json({'ok': False, 'error': '下载任务过大'}, 413)
                return
            payload = json.loads(self.rfile.read(length).decode('utf-8') or '{}')
            tracks = payload.get('tracks') or []
            target_dir = (payload.get('dir') or DEFAULT_DL_DIR).strip() or DEFAULT_DL_DIR
            if not isinstance(tracks, list) or not tracks or not all(isinstance(track, dict) for track in tracks):
                self._json({'ok': False, 'error': 'empty tracks'})
                return
            with _DL_LOCK:
                task_id = 'dl-%d-%d' % (int(time.time() * 1000), len(_DL_TASKS))
                _DL_TASKS[task_id] = {
                    'total': len(tracks), 'done': 0, 'current': '',
                    'failed': [], 'finished': False, 'dir': target_dir, 'error': '',
                }
            threading.Thread(target=run_download_task,
                             args=(task_id, tracks, target_dir), daemon=True).start()
            self._json({'ok': True, 'task': task_id, 'dir': target_dir, 'total': len(tracks)})
        except Exception as exc:
            self._json({'ok': False, 'error': str(exc)[:200]})


def prefetch_to_cache(url, src, path):
    """下载完整音频后再播放；并发播放与预取请求共享同一下载任务。"""
    with _PREFETCH_LOCK:
        if cache_ready(path):
            return True
        job = _PREFETCH_JOBS.get(path)
        owner = job is None
        if owner:
            job = {'done': threading.Event(), 'ok': False}
            _PREFETCH_JOBS[path] = job

    if not owner:
        job['done'].wait()
        return job['ok'] and cache_ready(path)

    headers = {'User-Agent': UA}
    referer = REFERER_BY_SOURCE.get(src)
    if referer:
        headers['Referer'] = referer
    partial = path + '.%d.part' % os.getpid()
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        req = urllib.request.Request(url, headers=headers)
        deadline = time.monotonic() + 120
        with urllib.request.urlopen(req, timeout=15) as resp:
            if resp.status != 200 or resp.headers.get('Content-Range'):
                raise ValueError('upstream did not return a full response')
            ctype = (resp.headers.get('Content-Type') or '').lower()
            if ctype.startswith(('text/html', 'application/json', 'application/xhtml+xml')):
                raise ValueError('upstream returned a non-audio document')
            content_length = resp.headers.get('Content-Length')
            received = 0
            with open(partial, 'wb') as fh:
                while True:
                    if time.monotonic() >= deadline:
                        raise TimeoutError('audio download deadline exceeded')
                    chunk = resp.read1(256 * 1024)
                    if not chunk:
                        break
                    if not received and chunk.lstrip().startswith(b'<'):
                        raise ValueError('upstream returned a markup document')
                    fh.write(chunk)
                    received += len(chunk)
                    if received > CACHE_LIMIT_BYTES:
                        raise ValueError('audio exceeds cache limit')
        if not received or (content_length is not None and received != int(content_length)):
            raise ValueError('incomplete audio response')
        os.replace(partial, path)
        cache_prune()
        job['ok'] = True
    except Exception as exc:
        print('prefetch failed:', str(exc)[:100])
        try:
            os.remove(partial)
        except Exception:
            pass
    finally:
        job['done'].set()
        with _PREFETCH_LOCK:
            _PREFETCH_JOBS.pop(path, None)
    return job['ok']


def center_startup_window(window):
    # Before showing, both WinForms bounds and the monitor work area use native pixels.
    from System.Drawing import Size
    from System.Windows.Forms import FormStartPosition, Screen

    form = window.native
    work_area = Screen.PrimaryScreen.WorkingArea
    minimum = form.MinimumSize
    width = min(form.Width, max(work_area.Width - 32, min(minimum.Width, work_area.Width)))
    height = min(form.Height, max(work_area.Height - 32, min(minimum.Height, work_area.Height)))
    form.MinimumSize = Size(min(minimum.Width, width), min(minimum.Height, height))
    form.StartPosition = FormStartPosition.Manual
    x = work_area.Left + (work_area.Width - width) // 2
    y = work_area.Top + (work_area.Height - height) // 2
    form.SetBounds(x, y, width, height)

    install_window_frame(window)
    webview_control = form.webview
    if webview_control.CoreWebView2:
        webview_control.CoreWebView2.Settings.IsNonClientRegionSupportEnabled = True
    else:
        webview_control.CoreWebView2InitializationCompleted += enable_native_drag


def enable_native_drag(sender, args):
    if args.IsSuccess:
        sender.CoreWebView2.Settings.IsNonClientRegionSupportEnabled = True


def install_window_frame(window):
    # Let Windows size the side and bottom borders while drawing content to the top edge.
    class WindowPos(ctypes.Structure):
        _fields_ = [
            ('hwnd', wintypes.HWND), ('hwnd_insert_after', wintypes.HWND),
            ('x', ctypes.c_int), ('y', ctypes.c_int),
            ('cx', ctypes.c_int), ('cy', ctypes.c_int), ('flags', wintypes.UINT),
        ]

    class MonitorInfo(ctypes.Structure):
        _fields_ = [
            ('size', wintypes.DWORD), ('monitor', wintypes.RECT),
            ('work_area', wintypes.RECT), ('flags', wintypes.DWORD),
        ]

    user32 = ctypes.windll.user32
    comctl32 = ctypes.windll.comctl32
    handle = window.native.Handle.ToInt64()
    result_type = ctypes.c_ssize_t
    subclass_type = ctypes.WINFUNCTYPE(
        result_type, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM,
        ctypes.c_size_t, ctypes.c_size_t,
    )
    comctl32.DefSubclassProc.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    comctl32.DefSubclassProc.restype = result_type
    comctl32.SetWindowSubclass.argtypes = [wintypes.HWND, subclass_type, ctypes.c_size_t, ctypes.c_size_t]
    comctl32.SetWindowSubclass.restype = wintypes.BOOL
    comctl32.RemoveWindowSubclass.argtypes = [wintypes.HWND, subclass_type, ctypes.c_size_t]
    comctl32.RemoveWindowSubclass.restype = wintypes.BOOL
    user32.IsIconic.argtypes = [wintypes.HWND]
    user32.IsZoomed.argtypes = [wintypes.HWND]
    user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user32.MonitorFromRect.argtypes = [ctypes.POINTER(wintypes.RECT), wintypes.DWORD]
    user32.MonitorFromRect.restype = wintypes.HMONITOR
    user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(MonitorInfo)]
    user32.GetMonitorInfoW.restype = wintypes.BOOL
    was_minimized_or_maximized = False
    restoring_size = None

    @subclass_type
    def window_frame(hwnd, message, wparam, lparam, subclass_id, _data):
        nonlocal was_minimized_or_maximized, restoring_size
        wm_windowposchanging, wm_windowposchanged = 0x0046, 0x0047
        wm_nccalcsize, wm_nchittest, wm_ncdestroy = 0x0083, 0x0084, 0x0082
        if message == wm_windowposchanged:
            minimized_or_maximized = user32.IsIconic(hwnd) or user32.IsZoomed(hwnd)
            restored = was_minimized_or_maximized and not minimized_or_maximized
            was_minimized_or_maximized = minimized_or_maximized
            if restored:
                # Windows has already restored the outer bounds. During this notification,
                # WinForms can resize again using the inset of its standard title bar.
                bounds = wintypes.RECT()
                if user32.GetWindowRect(hwnd, ctypes.byref(bounds)):
                    restoring_size = (bounds.right - bounds.left, bounds.bottom - bounds.top)
                    try:
                        return comctl32.DefSubclassProc(hwnd, message, wparam, lparam)
                    finally:
                        restoring_size = None
        if message == wm_windowposchanging and lparam:
            position = ctypes.cast(lparam, ctypes.POINTER(WindowPos)).contents
            if restoring_size is not None:
                position.cx, position.cy = restoring_size
            elif user32.IsZoomed(hwnd) and not position.flags & 0x0003:  # SWP_NOSIZE | SWP_NOMOVE
                bounds = wintypes.RECT(position.x, position.y,
                                       position.x + position.cx, position.y + position.cy)
                monitor = user32.MonitorFromRect(ctypes.byref(bounds), 2)  # MONITOR_DEFAULTTONEAREST
                info = MonitorInfo(size=ctypes.sizeof(MonitorInfo))
                if user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
                    work = info.work_area
                    position.x, position.y = work.left, work.top
                    position.cx, position.cy = work.right - work.left, work.bottom - work.top
        if message == wm_nccalcsize and lparam:
            if user32.IsZoomed(hwnd):
                # The outer bounds already match the work area. Use them for the client too.
                return 0
            # Both RECT and NCCALCSIZE_PARAMS begin with the new window RECT.
            rect = ctypes.cast(lparam, ctypes.POINTER(wintypes.RECT)).contents
            top = rect.top
            result = comctl32.DefSubclassProc(hwnd, message, wparam, lparam)
            rect.top = top
            return result
        if message == wm_ncdestroy:
            comctl32.RemoveWindowSubclass(hwnd, window_frame, subclass_id)
        result = comctl32.DefSubclassProc(hwnd, message, wparam, lparam)
        if message == wm_nchittest and result == 1 and not user32.IsZoomed(hwnd):
            bounds = wintypes.RECT()
            y = ctypes.c_short(lparam >> 16).value
            if user32.GetWindowRect(hwnd, ctypes.byref(bounds)) and y < bounds.top + 5:
                return 12  # HTTOP
        return result

    if comctl32.SetWindowSubclass(handle, window_frame, 1, 0):
        # Keep the callback alive for the native window's lifetime.
        window._window_frame_callback = window_frame

    user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.LONG]
    user32.SetWindowPos.argtypes = [
        wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        ctypes.c_int, wintypes.UINT,
    ]
    style_index, caption = -16, 0x00C00000
    style = user32.GetWindowLongW(handle, style_index)
    user32.SetWindowLongW(handle, style_index, style & ~caption)
    frame_changed, no_move_or_resize_or_z_order = 0x0020, 0x0007
    user32.SetWindowPos(handle, None, 0, 0, 0, 0, frame_changed | no_move_or_resize_or_z_order)


class DesktopBridge:
    def minimize_window(self):
        webview.windows[0].minimize()

    def is_window_maximized(self):
        from System.Windows.Forms import FormWindowState
        return webview.windows[0].native.WindowState == FormWindowState.Maximized

    def toggle_window_maximized(self):
        window = webview.windows[0]
        if self.is_window_maximized():
            window.restore()
        else:
            window.maximize()
        return self.is_window_maximized()

    def close_window(self):
        webview.windows[0].destroy()

    def choose_download_folder(self, current):
        folder = current if isinstance(current, str) and os.path.isdir(current) else ''
        selected = webview.windows[0].create_file_dialog(webview.FileDialog.FOLDER, directory=folder)
        return selected[0] if selected else None

    def open_download_folder(self, folder):
        if not isinstance(folder, str) or not os.path.isdir(folder):
            return False
        os.startfile(os.path.abspath(folder))
        return True


def main():
    try:
        webview.settings['ALLOW_DOWNLOADS'] = True
    except Exception:
        pass
    handler = functools.partial(Handler, directory=BASE)
    server = socketserver.ThreadingTCPServer(('127.0.0.1', 0), handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    port = server.server_address[1]
    window = webview.create_window('听序', 'http://127.0.0.1:%d/index-final.html' % port,
                                   width=1280, height=820, min_size=(900, 600),
                                   js_api=DesktopBridge())
    window.events.before_show += center_startup_window
    webview.start(gui='edgechromium', icon=os.path.join(BASE, 'icon-custom.ico'))


if __name__ == '__main__':
    main()
