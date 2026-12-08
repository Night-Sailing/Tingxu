'''
音乐播放器桌面版启动器（双引擎版）
- 本地 HTTP 服务提供页面、歌单代理、搜索、播放流代理
- 引擎一：第三方 meting 接口（快，网易云 / JOOX 稳定）
- 引擎二：musicdl 2.14.2（慢，多源兜底，含 QQ / 酷我 / 咪咕 / 千千）
- 播放统一走 /api/stream，透传 Range、修正 MIME、补 Referer
'''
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
import threading
import time
import urllib.parse
import urllib.request

import webview

BASE = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))
UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/120.0 Safari/537.36')
METING = 'https://api.qijieya.cn/meting/'
NETEASE_LIST = 'https://music.163.com/api/personalized/playlist?limit=50'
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
                init_music_clients_cfg={n: {'search_size_per_source': 6} for n in names},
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

def netease_playlists(offset=0, limit=12):
    """网易云推荐歌单，取官方接口 50 条后本地分页。"""
    def load():
        data = fetch_json(NETEASE_LIST)
        items = data.get('result') or []
        return [{
            'id': str(p.get('id', '')),
            'name': p.get('name', ''),
            'cover': p.get('picUrl', ''),
            'count': p.get('trackCount', 0),
            'source': 'netease',
        } for p in items]
    items = cached('netease-list', load)
    if not items:
        return []
    start = max(0, int(offset) % max(1, len(items)))
    return items[start:start + max(1, min(int(limit), 50))]


def netease_detail(pid):
    """网易云歌单：官方优先，官方只给 10 首时用第三方补全为完整歌单。"""
    def build():
        official_detail = None
        try:
            data = fetch_json('https://music.163.com/api/playlist/detail?id=' + urllib.parse.quote(pid))
            result = data.get('result') or {}
            playlist = result.get('playlist') or result
            official = playlist.get('tracks') or []
            if official:
                tracks = []
                for t in official:
                    artists = t.get('artists') or []
                    tracks.append({
                        'name': t.get('name', ''),
                        'artist': artists[0].get('name', '') if artists else '',
                        'songid': str(t.get('id', '')),
                        'album': (t.get('album') or {}).get('name', ''),
                        'duration': int((t.get('duration') or 0) / 1000),
                    })
                official_detail = {
                    'id': pid,
                    'name': playlist.get('name', ''),
                    'cover': playlist.get('coverImgUrl', ''),
                    'description': playlist.get('description', ''),
                    'count': len(tracks),
                    'tracks': tracks,
                    'source': 'netease',
                }
        except Exception as exc:
            print('netease official detail failed:', str(exc)[:120])

        fallback_detail = None
        try:
            fallback_detail = platform_playlist('netease', pid)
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
    """QQ / 酷我歌单：第三方 meting 接口，曲目自带播放地址和封面。"""
    mapped = {'qq': 'tencent', 'kuwo': 'kugou', 'kugou': 'kugou', 'tencent': 'tencent'}.get(server, server)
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


def artist_tracks(name, limit=200):
    """搜歌手 → 翻页抓取 → 按歌手名过滤去重 → 一整个歌单。

    接口没有「按歌手拿全部」的能力，只能走搜索翻页。页间必须节流，
    否则接口返回空数组。实测热门歌手约 180 首、翻 6 页、约 10 秒。
    """
    name_norm = norm(name)
    rows, seen, page, misses = [], set(), 1, 0
    while len(rows) < limit and page <= 10:
        batch = meting_search_retry(name, 'netease', limit=50, page=page, tries=3)
        if not batch:
            misses += 1
            if misses >= 2:
                break
            page += 1
            time.sleep(2.5)
            continue
        misses = 0
        added = 0
        for t in batch:
            if name_norm not in norm(t.get('artist')):
                continue
            key = norm(t.get('title')) + '|' + norm(t.get('artist'))
            if key in seen:
                continue
            seen.add(key)
            rows.append(t)
            added += 1
            if len(rows) >= limit:
                break
        page += 1
        if added == 0 and page > 2:
            break
        if page <= 10:
            time.sleep(2.2)
    return rows


# ------------------------------------------------------------- 播放缓存

CACHE_ROOT = os.path.join(os.environ.get('LOCALAPPDATA', os.path.expanduser('~')),
                          'MusicPlayerDesktop', 'cache')
CACHE_LIMIT_BYTES = 1024 * 1024 * 1024  # 1 GB


def cache_path(url):
    """按地址哈希落到本地文件。地址里的时间戳会变，所以哈希的是完整地址。"""
    digest = hashlib.md5(url.encode('utf-8')).hexdigest()
    return os.path.join(CACHE_ROOT, digest[:2], digest + '.bin')


def cache_prune():
    """缓存超过上限时，按修改时间删掉最旧的。"""
    try:
        files = []
        for root, _dirs, names in os.walk(CACHE_ROOT):
            for name in names:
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


def cache_fetch(url, src, ext, path):
    """回源下载并落缓存。返回是否完整拿到。"""
    headers = {'User-Agent': UA}
    referer = REFERER_BY_SOURCE.get(src)
    if referer:
        headers['Referer'] = referer
    partial = path + '.part'
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=45) as resp:
            ctype = (resp.headers.get('Content-Type') or '').lower()
            with open(partial, 'wb') as fh:
                first = True
                while True:
                    chunk = resp.read(128 * 1024)
                    if not chunk:
                        break
                    if first:
                        first = False
                        if ctype.startswith('text/') and b'<' in chunk[:64]:
                            raise ValueError('upstream returned html')
                    fh.write(chunk)
        if os.path.getsize(partial) < 8192:
            raise ValueError('upstream too small')
        os.replace(partial, path)
        return True
    except Exception as exc:
        print('cache fetch failed:', str(exc)[:120])
        try:
            os.remove(partial)
        except Exception:
            pass
        return False


# ------------------------------------------------------------- 批量下载

_DL_TASKS = {}
_DL_LOCK = threading.Lock()
DEFAULT_DL_DIR = r'D:\音乐下载'


def safe_filename(name):
    cleaned = re.sub(r'[\\/:*?"<>|\r\n\t]+', '_', str(name or '')).strip(' .')
    return (cleaned or 'music')[:110]


def download_one(track, target_dir, info):
    """下载一首到目标目录。失败不抛，记进 failed 列表。"""
    url = track.get('url') or ''
    src = track.get('src') or ''
    ext = (track.get('ext') or 'mp3').lower()
    name = track.get('name') or ''
    if not url:
        info['failed'].append({'name': name, 'error': 'no url'})
        return
    filename = safe_filename(name)
    if not filename.lower().endswith('.' + ext):
        filename += '.' + ext
    path = os.path.join(target_dir, filename)
    info['current'] = name
    headers = {'User-Agent': UA}
    referer = REFERER_BY_SOURCE.get(src)
    if referer:
        headers['Referer'] = referer
    try:
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=90) as resp:
            ctype = (resp.headers.get('Content-Type') or '').lower()
            first = resp.read(64 * 1024)
            if not first or (ctype.startswith('text/') and b'<' in first[:64]):
                info['failed'].append({'name': name, 'error': 'empty or html'})
                return
            with open(path, 'wb') as fh:
                fh.write(first)
                shutil.copyfileobj(resp, fh, 64 * 1024)
            info['done'] += 1
    except Exception as exc:
        info['failed'].append({'name': name, 'error': str(exc)[:120]})


def run_download_task(task_id, tracks, target_dir):
    info = _DL_TASKS[task_id]
    try:
        os.makedirs(target_dir, exist_ok=True)
    except Exception as exc:
        info['finished'] = True
        info['error'] = '目录不可用：' + str(exc)[:120]
        return
    for track in tracks:
        download_one(track, target_dir, info)
    info['current'] = ''
    info['finished'] = True


# --------------------------------------------------------------- HTTP 服务

class Handler(http.server.SimpleHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, fmt, *args):
        pass

    def _json(self, payload, status=200):
        body = json.dumps(payload, ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _params(self):
        parsed = urllib.parse.urlparse(self.path)
        params = urllib.parse.parse_qs(parsed.query)

        def param(key, default=''):
            return (params.get(key) or [default])[0]

        return parsed, param

    def _serve_cache(self, path, ext, download_name=None):
        """从本地缓存文件直接应答，支持 Range。"""
        size = os.path.getsize(path)
        start, end = 0, size - 1
        rng = self.headers.get('Range')
        if rng:
            match = re.match(r'bytes=(\d*)-(\d*)', rng.strip())
            if match:
                if match.group(1):
                    start = int(match.group(1))
                if match.group(2):
                    end = min(int(match.group(2)), size - 1)
        if start >= size:
            self.send_response(416)
            self.send_header('Content-Range', 'bytes */%d' % size)
            self.send_header('Content-Length', '0')
            self.end_headers()
            return
        length = end - start + 1
        mime = MIME_BY_EXT.get((ext or '').lower(), 'audio/mpeg')
        self.send_response(206 if rng else 200)
        self.send_header('Content-Type', mime)
        self.send_header('Accept-Ranges', 'bytes')
        self.send_header('Content-Length', str(length))
        if rng:
            self.send_header('Content-Range', 'bytes %d-%d/%d' % (start, end, size))
        if download_name:
            self.send_header('Content-Disposition',
                             "attachment; filename*=UTF-8''" + urllib.parse.quote(download_name))
        self.end_headers()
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

    def _proxy_audio(self, target, src, ext, download_name=None):
        """播放 / 下载统一代理：先看本地缓存，没有再回源并顺手落缓存。"""
        if not target:
            self.send_response(400)
            self.send_header('Content-Length', '0')
            self.end_headers()
            return

        path = cache_path(target)
        cached_ok = os.path.exists(path) and os.path.getsize(path) > 8192
        if cached_ok:
            self._serve_cache(path, ext, download_name)
            return

        # 没缓存：先把整首下完再从本地文件喂给播放器。
        # 本地读取支持任意 Range，不会再出现「播到一半断一下再续」的情况。
        rng = self.headers.get('Range')
        open_ended = (not rng) or bool(re.match(r'bytes=0-$', (rng or '').strip()))
        if open_ended and prefetch_to_cache(target, src, path):
            self._serve_cache(path, ext, download_name)
            return

        # 预取超预算（源太慢）才回退到边下边播
        headers = {'User-Agent': UA}
        referer = REFERER_BY_SOURCE.get(src)
        if referer:
            headers['Referer'] = referer
        range_header = self.headers.get('Range')
        if range_header:
            headers['Range'] = range_header
        try:
            req = urllib.request.Request(target, headers=headers)
            resp = urllib.request.urlopen(req, timeout=30)
        except Exception as exc:
            body = ('stream failed: ' + str(exc)[:160]).encode('utf-8')
            self.send_response(502)
            self.send_header('Content-Type', 'text/plain; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        status = getattr(resp, 'status', 200)
        mime = MIME_BY_EXT.get((ext or '').lower())
        if not mime:
            upstream = (resp.headers.get('Content-Type') or '').lower()
            mime = upstream if upstream.startswith('audio') else 'audio/mpeg'

        total_len = resp.headers.get('Content-Length')
        self.send_response(206 if status == 206 else 200)
        self.send_header('Content-Type', mime)
        self.send_header('Accept-Ranges', 'bytes')
        for header in ('Content-Range', 'Content-Length'):
            value = resp.headers.get(header)
            if value:
                self.send_header(header, value)
        if download_name:
            self.send_header('Content-Disposition',
                             "attachment; filename*=UTF-8''" + urllib.parse.quote(download_name))
        if not total_len:
            # 上游是分块传输，HTTP/1.1 下必须显式断开，否则浏览器会一直等
            self.send_header('Connection', 'close')
            self.close_connection = True
        self.end_headers()

        # 只有从头开始的整段请求才落缓存，拖动进度条产生的分段请求不写
        want_cache = status != 206 and not range_header
        cache_fh = None
        cache_tmp = path + '.part'
        if want_cache:
            try:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                cache_fh = open(cache_tmp, 'wb')
            except Exception:
                cache_fh = None

        written = 0
        broken = False
        try:
            while True:
                chunk = resp.read(128 * 1024)
                if not chunk:
                    break
                if written == 0 and chunk[:64].lstrip().startswith(b'<'):
                    broken = True
                    break
                self.wfile.write(chunk)
                written += len(chunk)
                if cache_fh:
                    cache_fh.write(chunk)
        except Exception:
            broken = True
        finally:
            try:
                resp.close()
            except Exception:
                pass
            if cache_fh:
                try:
                    cache_fh.close()
                except Exception:
                    pass
                if not broken and written > 8192:
                    try:
                        os.replace(cache_tmp, path)
                        cache_prune()
                    except Exception:
                        pass
                else:
                    try:
                        os.remove(cache_tmp)
                    except Exception:
                        pass
        if broken:
            self.close_connection = True

    def do_GET(self):
        parsed, param = self._params()
        path = parsed.path

        if path == '/api/playlists':
            try:
                items = netease_playlists(param('offset', '0'), param('limit', '12'))
                self._json({'ok': True, 'items': items})
            except Exception as exc:
                self._json({'ok': False, 'error': str(exc)[:200], 'items': []})
            return

        if path == '/api/stream':
            self._proxy_audio(param('u'), param('src'), param('ext'))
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
            tried = [s for s in param('tried').split(',') if s]
            if not title:
                self._json({'ok': False, 'error': 'no title'})
                return
            keyword = (title + ' ' + artist).strip()
            pool = [s for s in ('netease', 'qq', 'kuwo', 'migu', 'qianqian') if s not in tried]
            track = None
            if 'netease' in pool:
                rows = meting_search_retry(keyword, 'netease', limit=3, tries=1)
                if rows:
                    track = rows[0]
            if not track:
                # 逐源单首试：musicdl 每首都要测多个解析器，一次搜太多首会拖到几十秒
                for src in [s for s in pool if s in MDL_CLASS][:3]:
                    rows = mdl_tracks(keyword, [src], size=1)
                    if rows:
                        track = rows[0]
                        break
            if track:
                self._json({'ok': True, 'track': track, 'engine': 'auto'})
            else:
                self._json({'ok': False, 'error': 'no playable source'})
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
            started = False
            if target:
                pp = cache_path(target)
                if not (os.path.exists(pp) and os.path.getsize(pp) > 8192):
                    threading.Thread(target=prefetch_to_cache,
                                     args=(target, src, pp, 30), daemon=True).start()
                    started = True
            self._json({'ok': True, 'started': started})
            return

        if path == '/api/dl_default_dir':
            self._json({'ok': True, 'dir': DEFAULT_DL_DIR})
            return

        if path in ('/api/detail', '/api/playlist', '/api/platformplaylist'):
            pid = param('id')
            server = param('server', 'netease')
            try:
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
        if parsed.path != '/api/dl_batch':
            self.send_response(404)
            self.send_header('Content-Length', '0')
            self.end_headers()
            return
        try:
            length = int(self.headers.get('Content-Length') or 0)
            payload = json.loads(self.rfile.read(length).decode('utf-8') or '{}')
            tracks = payload.get('tracks') or []
            target_dir = (payload.get('dir') or DEFAULT_DL_DIR).strip() or DEFAULT_DL_DIR
            if not tracks:
                self._json({'ok': False, 'error': 'empty tracks'})
                return
            task_id = 'dl-%d-%d' % (int(time.time() * 1000), len(_DL_TASKS))
            with _DL_LOCK:
                _DL_TASKS[task_id] = {
                    'total': len(tracks), 'done': 0, 'current': '',
                    'failed': [], 'finished': False, 'dir': target_dir, 'error': '',
                }
            threading.Thread(target=run_download_task,
                             args=(task_id, tracks, target_dir), daemon=True).start()
            self._json({'ok': True, 'task': task_id, 'dir': target_dir, 'total': len(tracks)})
        except Exception as exc:
            self._json({'ok': False, 'error': str(exc)[:200]})


def prefetch_to_cache(url, src, path, budget=12):
    """把整首歌下完再播，避免边下边播时中途断流。

    预算内下不完就放弃，调用方回退到边下边播，不至于让用户一直等。
    """
    headers = {'User-Agent': UA}
    referer = REFERER_BY_SOURCE.get(src)
    if referer:
        headers['Referer'] = referer
    partial = path + '.part'
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        deadline = time.time() + budget
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=15) as resp:
            ctype = (resp.headers.get('Content-Type') or '').lower()
            with open(partial, 'wb') as fh:
                while True:
                    if time.time() > deadline:
                        raise TimeoutError('prefetch budget exhausted')
                    chunk = resp.read(256 * 1024)
                    if not chunk:
                        break
                    if fh.tell() == 0 and ctype.startswith('text/') and b'<' in chunk[:64]:
                        raise ValueError('upstream returned html')
                    fh.write(chunk)
        if os.path.getsize(partial) < 8192:
            raise ValueError('upstream too small')
        os.replace(partial, path)
        cache_prune()
        return True
    except Exception as exc:
        print('prefetch failed:', str(exc)[:100])
        try:
            os.remove(partial)
        except Exception:
            pass
        return False


def window_state_path():
    base = os.path.join(os.environ.get('LOCALAPPDATA', os.path.expanduser('~')),
                        'MusicPlayerDesktop')
    return os.path.join(base, 'window.json')


def load_window_size():
    try:
        with open(window_state_path(), 'r', encoding='utf-8') as fh:
            data = json.load(fh)
        return max(900, int(data.get('w', 1280))), max(600, int(data.get('h', 860)))
    except Exception:
        return 1280, 860


def save_window_size(width, height):
    try:
        path = window_state_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w', encoding='utf-8') as fh:
            json.dump({'w': int(width), 'h': int(height)}, fh)
    except Exception:
        pass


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
    width, height = load_window_size()
    window = webview.create_window('音乐播放器', 'http://127.0.0.1:%d/index-final.html' % port,
                                   width=width, height=height, min_size=(900, 600))

    def keep_window_size():
        # 窗口关闭后再读尺寸会抛异常，这里静默退出
        while True:
            time.sleep(6)
            try:
                save_window_size(window.width, window.height)
            except Exception:
                break

    webview.start(keep_window_size, gui='edgechromium')


if __name__ == '__main__':
    main()
