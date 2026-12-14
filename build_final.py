'''最终版：在原网易云风格页面基础上，修复导航高亮与列表重复 id，
加入歌单墙、一键换歌单、多平台精选歌单。输出 index-final.html。
'''
import base64
import re
from pathlib import Path

BASE = Path(__file__).resolve().parent
src = (BASE / 'index-netease.html').read_text(encoding='utf-8')
html = src.split('\n<script>')[0]
js = re.search(r'<script>(.*?)</script>', src, re.S).group(1)

EXTRA_CSS = r'''
  .nc-view{display:none;flex:1;min-height:0;padding:18px 20px;overflow-y:auto;}
  .nc-view.active{display:block;}
  .nc-toolbar.hidden,.nc-tabs.hidden{display:none;}
  .nc-home-head{display:flex;align-items:center;gap:14px;margin-bottom:16px;flex-wrap:wrap;}
  .nc-home-head h2{font-size:20px;color:#222;}
  .nc-home-head span{color:#999;font-size:12px;}
  .pl-switch{display:flex;gap:8px;margin-left:auto;align-items:center;}
  .pl-switch button{border:1px solid #e3e3e6;background:#fff;color:#666;border-radius:18px;padding:6px 14px;cursor:pointer;font-size:12px;}
  .pl-switch button.active{background:#ec4141;border-color:#ec4141;color:#fff;}
  .pl-switch button:hover{border-color:#ec4141;}
  .pl-switch .refresh{border-radius:50%;width:32px;height:32px;padding:0;font-size:15px;}
  .pl-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(158px,1fr));gap:20px;}
  .pl-card{cursor:pointer;}
  .pl-cover{width:100%;aspect-ratio:1;border-radius:8px;overflow:hidden;background:#eee;position:relative;}
  .pl-cover img{width:100%;height:100%;object-fit:cover;display:block;position:relative;z-index:1;}
  .pl-fallback{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;text-align:center;padding:10px;background:linear-gradient(135deg,#f7a9a9,#ec4141);color:#fff;font-size:13px;font-weight:600;line-height:1.5;white-space:pre-line;}
  .pl-mask{position:absolute;right:8px;top:8px;background:rgba(0,0,0,.45);color:#fff;border-radius:10px;padding:2px 7px;font-size:11px;}
  .pl-mask-left{right:auto;left:8px;top:auto;bottom:8px;}
  .pl-badge{position:absolute;left:8px;top:8px;background:#ec4141;color:#fff;border-radius:10px;padding:2px 7px;font-size:11px;}
  .pl-play{position:absolute;right:10px;bottom:10px;width:34px;height:34px;border-radius:50%;background:#ec4141;color:#fff;display:flex;align-items:center;justify-content:center;opacity:0;transition:.2s;}
  .pl-card:hover .pl-play{opacity:1;}
  .pl-name{margin-top:9px;font-size:13px;line-height:1.5;color:#333;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;}
  .pl-author{margin-top:3px;color:#aaa;font-size:11px;}
  .pl-empty,.pl-loading{grid-column:1/-1;padding:40px;text-align:center;color:#aaa;line-height:1.9;}
  .pl-detail-head{display:flex;gap:18px;margin-bottom:16px;}
  .pl-detail-cover{width:150px;height:150px;border-radius:8px;object-fit:cover;background:#eee;flex:none;}
  .pl-detail-ph{display:flex;align-items:center;justify-content:center;background:linear-gradient(135deg,#f7a9a9,#ec4141);color:#fff;font-size:22px;font-weight:600;letter-spacing:2px;}
  .pl-back{display:inline-block;margin-bottom:12px;color:#ec4141;cursor:pointer;font-size:13px;}
  .pl-fav{position:absolute;left:8px;bottom:8px;min-width:26px;height:26px;padding:0 6px;border-radius:13px;background:rgba(0,0,0,.45);color:#fff;display:flex;align-items:center;justify-content:center;font-size:14px;cursor:pointer;z-index:2;}
  .pl-fav:hover{background:#ec4141;}
  .nc-nav-item[data-nav="my"],#new-playlist-btn,#export-playlist-btn,.playlist-tab[data-tab="favorites"],.playlist-tab[data-tab="playlists"]{display:none!important;}
  .nc-side-btn.active{background:#ffecec;color:#ec4141;font-weight:600;}
  .nc-box{background:#fafafb;border:1px solid #f0f0f2;border-radius:10px;padding:18px;max-width:760px;}
  .nc-box .nc-search-row:last-child{margin-bottom:0;}
  .nc-section-title{font-size:15px;font-weight:600;color:#333;margin:22px 0 10px;}
  .settings-shortcuts{max-width:760px;}
  .import-tips{margin-top:14px;color:#999;font-size:12px;line-height:1.9;max-width:760px;}
  .dl-label{flex:none;color:#666;font-size:13px;margin-right:4px;}

  /* 播放条常驻播放模式 */
  .nc-player-extra .playmode-row{margin:0 10px 0 0;gap:4px;align-items:center;}
  .nc-player-extra .playmode-btn{width:26px;height:26px;font-size:13px;line-height:1;}

  /* 歌单曲目行 */
  .trk-row{display:flex;align-items:center;gap:10px;padding:7px 8px;border-radius:6px;cursor:pointer;}
  .trk-row:hover{background:#f7f7f9;}
  .trk-row.playing{background:#ffecec;}
  .trk-row.playing .trk-title{color:#ec4141;}
  .trk-idx{flex:none;width:20px;text-align:right;color:#c0c0c6;font-size:12px;}
  .trk-cover{flex:none;width:40px;height:40px;border-radius:4px;object-fit:cover;background:#f0f0f2;}
  .trk-main{flex:1;min-width:0;}
  .trk-title{font-size:13px;color:#333;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}
  .trk-artist{font-size:12px;color:#999;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;margin-top:2px;}
  .trk-tag{flex:none;font-size:11px;color:#ec4141;border:1px solid #f5c2c2;border-radius:3px;padding:0 4px;line-height:16px;}
  .trk-dur{flex:none;width:42px;text-align:right;color:#aaa;font-size:12px;}
  .trk-foot{text-align:center;color:#aaa;font-size:12px;padding:14px 0;}

  /* 工具条按钮 */
  .pl-tools{display:flex;gap:8px;margin-left:auto;align-items:center;flex-wrap:wrap;}
  .pl-tools button{border:1px solid #e3e3e6;background:#fff;color:#666;border-radius:16px;padding:5px 12px;cursor:pointer;font-size:12px;}
  .pl-tools button:hover{border-color:#ec4141;color:#ec4141;}
  .pl-tools button:disabled{opacity:.5;cursor:default;}

  /* 自建歌单卡片上的操作按钮 */
  .pl-mini-btn{position:absolute;top:6px;width:22px;height:22px;padding:0;border:none;border-radius:50%;
    background:rgba(0,0,0,.45);color:#fff;font-size:11px;cursor:pointer;z-index:3;line-height:22px;text-align:center;}
  .pl-mini-ren{right:32px;}
  .pl-mini-del{right:6px;font-size:12px;}
  .pl-mini-btn:hover{background:#ec4141;}
  .pl-mini-del[data-arm="1"]{background:#ec4141;width:auto;border-radius:10px;padding:0 6px;}

  /* 曲目行的加歌 / 移出按钮 */
  .trk-act{flex:none;width:24px;height:24px;border-radius:50%;color:#bbb;font-size:14px;line-height:24px;
    text-align:center;cursor:pointer;opacity:0;transition:.15s;}
  .trk-row:hover .trk-act{opacity:1;}
  .trk-act:hover{background:#ffecec;color:#ec4141;}
  .trk-del:hover{background:#f0f0f2;color:#888;}

  /* 搜索结果行的加歌按钮 */
  .mini-add-btn{margin-left:6px;width:20px;height:20px;padding:0;border:none;border-radius:50%;
    background:#f0f0f2;color:#999;font-size:12px;line-height:20px;cursor:pointer;}
  .mini-add-btn:hover{background:#ec4141;color:#fff;}

  /* 选择歌单浮层 */
  .pick-mask{position:fixed;inset:0;background:rgba(0,0,0,.35);z-index:9999;display:flex;
    align-items:center;justify-content:center;}
  .pick-panel{background:#fff;border-radius:12px;width:340px;max-height:64vh;overflow-y:auto;
    padding:8px 0;box-shadow:0 12px 40px rgba(0,0,0,.18);}
  .pick-title{padding:10px 18px 12px;font-size:13px;color:#666;border-bottom:1px solid #f2f2f4;}
  .pick-row{padding:10px 18px;font-size:13.5px;color:#333;cursor:pointer;white-space:nowrap;
    overflow:hidden;text-overflow:ellipsis;}
  .pick-row:hover{background:#fafafb;color:#ec4141;}
  .pick-new{color:#ec4141;font-weight:600;border-top:1px solid #f2f2f4;}
  .pick-cancel{color:#999;border-top:1px solid #f2f2f4;text-align:center;}

  /* 播放队列抽屉 */
  .queue-panel{position:fixed;right:16px;bottom:88px;width:330px;max-height:56vh;background:#fff;
    border-radius:12px;border:1px solid #eee;box-shadow:0 10px 36px rgba(0,0,0,.14);z-index:9000;
    display:flex;flex-direction:column;overflow:hidden;}
  .queue-head{display:flex;align-items:center;gap:8px;padding:12px 16px;border-bottom:1px solid #f2f2f4;font-size:13px;color:#333;}
  .queue-head span{color:#aaa;font-size:12px;}
  .queue-close{margin-left:auto;border:none;background:transparent;font-size:18px;color:#bbb;cursor:pointer;line-height:1;}
  .queue-close:hover{color:#ec4141;}
  .queue-body{overflow-y:auto;padding:6px 0;}
  .queue-row{display:flex;align-items:center;gap:8px;padding:7px 16px;font-size:13px;cursor:pointer;}
  .queue-row:hover{background:#fafafb;}
  .queue-row.playing .queue-title{color:#ec4141;font-weight:600;}
  .queue-idx{flex:none;width:20px;color:#c0c0c6;font-size:12px;text-align:right;}
  .queue-title{flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;color:#333;}
  .queue-del{flex:none;border:none;background:transparent;color:#ccc;cursor:pointer;font-size:12px;opacity:0;}
  .queue-row:hover .queue-del{opacity:1;}
  .queue-del:hover{color:#ec4141;}

  /* 播放条：三栏对齐，图标统一线性、尺寸统一 28px */
  footer.nc-player{display:flex;align-items:center;gap:20px;padding:9px 20px;}
  .nc-player-song{flex:0 0 190px;min-width:0;overflow:hidden;}
  .nc-player-ctrl{flex:1 1 auto;min-width:0;display:flex;flex-direction:column;align-items:center;gap:4px;}
  .nc-player-extra{flex:none;min-width:max-content;display:flex;align-items:center;gap:6px;}

  .nc-player-ctrl .nc-ctrl-btns{display:flex;align-items:center;gap:12px;}
  .nc-player-ctrl .nc-icon-btn,.nc-player-extra .nc-icon-btn{
    width:28px;height:28px;flex:0 0 28px;display:flex;align-items:center;justify-content:center;
    border-radius:6px;padding:0;background:transparent;color:#6f6f76;}
  .nc-player-ctrl .nc-icon-btn:hover,.nc-player-extra .nc-icon-btn:hover{background:#f2f2f4;color:#333;}
  .nc-icon-btn svg{width:16px;height:16px;display:block;}
  .nc-player-ctrl .nc-play-btn{width:36px;height:36px;border-radius:50%;display:flex;
    align-items:center;justify-content:center;padding:0;}
  .nc-play-btn svg{width:15px;height:15px;display:block;}

  /* 播放模式：组内 2px，整组右侧用细线跟其他按钮分开 */
  .nc-player-extra .playmode-row{display:flex;align-items:center;gap:2px;margin:0;padding-right:8px;
    border-right:1px solid #efeff1;}
  .nc-player-extra .playmode-btn{width:28px;height:28px;flex:0 0 28px;display:flex;align-items:center;
    justify-content:center;border-radius:6px;background:transparent;color:#8a8a90;padding:0;}
  .nc-player-extra .playmode-btn svg{width:16px;height:16px;display:block;}
  .nc-player-extra .playmode-btn:hover{background:#f2f2f4;color:#333;}
  .nc-player-extra .playmode-btn.active{background:#ffecec;color:#ec4141;}

  footer.nc-player .nc-progress{width:100%;max-width:none;}

  #nc-toolbar > .nc-status{display:none;}
  .tab-status{margin-left:auto;}display:flex;align-items:center;gap:10px;font-size:12px;color:#999;}
  .tab-status #search-status{color:#999;}
  .tab-status #search-count{color:#ec4141;font-weight:600;}
  /* 搜索页嵌在 .nc-view 里，必须显式撑成 flex 列，否则列表高度/宽度会塌 */
  #view-search.active{display:flex;flex-direction:column;padding:0;}
  #view-search > .nc-content{flex:1 1 auto;min-height:0;min-width:0;}
  #search-mini-list{width:100%;}
  .nc-list-pane{flex:1 1 auto;min-width:0;}

  /* 详情页头部：标题行 + 动作行 */
  .pl-detail-info{flex:1;min-width:0;}
  .pl-title-row{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:8px;}
  .pl-title-row h2{font-size:20px;margin:0;line-height:1.3;color:#222;}
  .pl-detail-info p{color:#888;font-size:12px;line-height:1.7;max-height:44px;overflow:hidden;margin:0 0 2px;}
  .pl-detail-actions{display:flex;flex-wrap:wrap;align-items:center;gap:8px;margin-top:10px;}

  /* 统一尺寸的胶囊按钮：同一行必须等高同圆角同字号 */
  .detail-act{display:inline-flex;align-items:center;justify-content:center;
    height:28px;padding:0 13px;border-radius:14px;font-size:12px;line-height:1;
    border:1px solid #e3e3e6;background:#fff;color:#666;cursor:pointer;
    white-space:nowrap;font-family:inherit;}
  .detail-act:hover{border-color:#ec4141;color:#ec4141;}
  .detail-count{cursor:default;color:#ec4141;background:#ffecec;border-color:#ffe0e0;}
  .detail-count:hover{color:#ec4141;border-color:#ffe0e0;}
  .detail-dl-btn{margin-left:auto;}
  .detail-play{background:#ec4141;border-color:#ec4141;color:#fff;font-weight:600;}
  .detail-play:hover{background:#d93a3a;border-color:#d93a3a;color:#fff;}
  .detail-fav-btn.on{background:#ec4141;border-color:#ec4141;color:#fff;}
'''

html = html.replace('</style>', EXTRA_CSS + '\n</style>', 1)

# 工具栏和标签栏加 id
assert '<div class="nc-toolbar">' in html
html = html.replace('<div class="nc-toolbar">', '''<div id="nc-toolbar" class="nc-toolbar">
      <div class="window-drag-space pywebview-drag-region" aria-hidden="true"></div>''', 1)
assert '<div class="nc-tabs">' in html
html = html.replace('<div class="nc-tabs">', '<div id="nc-tabs" class="nc-tabs hidden">', 1)

# 替换主内容：拆成三个视图，详情与搜索各自拥有独立的列表容器
OLD = '    <div class="nc-content">'
assert OLD in html
NEW = '''    <div id="view-home" class="nc-view active">
      <div class="nc-home-head">
        <h2>推荐歌单</h2><span>打开歌单</span>
        <div class="pl-switch">
          <button data-plat="netease" class="active">网易云</button>
          <button data-plat="qq">QQ 音乐</button>
          <button data-plat="kuwo">酷我</button>
          <button class="refresh" id="pl-refresh" title="换一批">↻ 换一批</button>
        </div>
      </div>
      <div id="playlist-grid" class="pl-grid"><div class="pl-loading">正在加载推荐歌单⋯⋯</div></div>
    </div>

    <div id="view-favorites" class="nc-view">
      <div class="nc-home-head">
        <h2>我的收藏</h2><span></span>
        <div class="pl-switch"><button id="fav-import-btn">＋ 导入歌单</button></div>
      </div>
      <div id="fav-grid" class="pl-grid"></div>
    </div>

    <div id="view-userlists" class="nc-view">
      <div class="nc-home-head">
        <h2>我的歌单</h2><span></span>
        <div class="pl-tools"><button id="new-userlist-btn">＋ 新建歌单</button></div>
      </div>
      <div id="userlist-grid" class="pl-grid"></div>
    </div>

    <div id="view-import" class="nc-view">
      <div class="nc-home-head">
        <h2>导入歌单</h2><span></span>
      </div>
      <div id="import-box" class="nc-box"></div>
      <div class="import-tips">支持网易云 / QQ 音乐 / 酷我歌单链接或纯数字 ID。确认后加入收藏歌单。</div>
    </div>

    <div id="view-settings" class="nc-view">
      <div class="nc-home-head">
        <h2>设置</h2><span>搜索音源与快捷键</span>
      </div>
      <div id="settings-box" class="nc-box"></div>
      <div class="nc-section-title">快捷键说明</div>
      <div id="settings-shortcuts" class="settings-shortcuts"></div>
    </div>

    <div id="view-detail" class="nc-view">
      <div id="pl-back" class="pl-back">‹ 返回推荐歌单</div>
      <div id="pl-detail-head" class="pl-detail-head"></div>
      <div id="detail-track-list" class="search-mini-list"></div>
    </div>

    <div id="view-search" class="nc-view">
      <div class="nc-content" style="padding:0;">
'''
html = html.replace(OLD, NEW, 1)

# 左侧「快捷键说明」改成「设置」
assert '<button id="shortcut-toggle-btn" class="nc-side-btn">⌨ 快捷键说明</button>' in html
html = html.replace('<button id="shortcut-toggle-btn" class="nc-side-btn">⌨ 快捷键说明</button>',
                    '<button id="shortcut-toggle-btn" class="nc-side-btn">⚙ 设置</button>', 1)

OLD_CLOSE = '''      </div>
    </div>
  </main>
</div>'''
assert OLD_CLOSE in html
html = html.replace(OLD_CLOSE, '''      </div>
      </div>
    </div>
  </main>
</div>''', 1)

EXTRA_JS = r'''
    // ============ 最终版：导航、歌单墙、多平台 ============
    let curPlatform='netease';
    let homeOffset=0;
    let curPlaylistTracks=[];
    let curPlaylistObj=null;
    let detailFrom='home';
    const FAV_KEY='music-player-favorite-playlists-v1';
    const USERLIST_KEY='music-player-userlists-v1';
    let favPlaylists=[];
    let userLists=[];
    let curUserListId=null;
    const HOME_PLAYLISTS={
      qq:[
        {id:'8740590963', name:'QQ 音乐 · 精选歌单', desc:'来自 QQ 音乐的精选曲目'},
        {id:'7403172634', name:'QQ 音乐 · 华语流行', desc:'来自 QQ 音乐的华语流行'}
      ],
      kuwo:[
        {id:'3778678', name:'酷我 · 热歌精选', desc:'来自酷我音乐的热门曲目'},
        {id:'3778669', name:'酷我 · 流行推荐', desc:'来自酷我音乐的流行推荐'}
      ]
    };
    function setupLayout(){
      // 顶部只留搜索栏：歌单输入行移进「导入歌单」页，音源与数量移进「设置」页
      const toolbar=$('nc-toolbar');
      const rows=toolbar?toolbar.querySelectorAll(':scope > .nc-search-row, :scope > .nc-filter-row, :scope > .nc-status'):[];
      const ib=$('import-box'), sb=$('settings-box');
      if(ib&&rows[1])ib.appendChild(rows[1]);
      if(sb&&rows[2])sb.appendChild(rows[2]);
      // 快捷键说明从弹窗搬到设置页
      const grid=document.querySelector('#shortcut-modal .shortcut-grid');
      const dest=$('settings-shortcuts');
      if(grid&&dest)dest.appendChild(grid);
      const modal=$('shortcut-modal'); if(modal)modal.style.display='none';
      const loadBtn=$('playlist-load-btn'); if(loadBtn)loadBtn.textContent='预览歌单';
      const url=$('playlist-url-input'); if(url)url.placeholder='粘贴歌单链接或 ID，回车导入收藏';
    }
    function mountSearchStatus(){
      // 搜索状态原来被搬进了设置页，这里挪回搜索页标签行右侧，
      // 这样「共 N 首」只在搜索结果页出现，其他页面不占地方
      const tabs=$('view-search'); const st=$('search-status');
      if(!tabs||!st||st.closest('.nc-tabs'))return;
      let box=tabs.querySelector('.tab-status');
      if(!box){
        box=document.createElement('div');
        box.className='desk-search-status';
        box.appendChild(st);
        tabs.querySelector('.desk-search-heading').after(box);
      }
    }
    function switchView(name, nav){
      // 离开歌单详情就解除「当前歌单」的绑定，
      // 否则底部 ❤ 会永远收藏上一张歌单，单曲收藏再也点不到
      if(name!=='detail')curPlaylistObj=null;
      const tb=$('nc-toolbar'); if(tb)tb.classList.remove('hidden');
      const tbs=$('nc-tabs'); if(tbs)tbs.classList.toggle('hidden',name!=='search');
      ['home','favorites','userlists','import','settings','search','detail'].forEach(v=>{
        const el=$('view-'+v); if(el)el.classList.toggle('active',v===name);
      });
      document.querySelectorAll('.nc-nav-item').forEach(el=>{
        el.classList.toggle('active', el.dataset.nav===nav);
      });
      const ib=$('import-playlist-btn'); if(ib)ib.classList.toggle('active',name==='import');
      const sb=$('shortcut-toggle-btn'); if(sb)sb.classList.toggle('active',name==='settings');
      updateMusicTabs();
      if(name==='detail')$('pl-back').textContent=detailFrom==='home'?'‹ 返回发现':'‹ 返回我的音乐';
    }
    function fmtDur(sec){
      const n=parseInt(sec||0,10);
      if(!n)return '';
      const m=Math.floor(n/60), s=n%60;
      return m+':'+(s<10?'0':'')+s;
    }
    function qualityOf(track){
      const ext=(track.ext||'').toLowerCase();
      if(ext==='flac'||ext==='ape'||ext==='wav'||ext==='alac')return {tag:'无损',label:'无损'};
      if(ext==='m4a'||ext==='aac')return {tag:'AAC',label:'AAC'};
      if(/flac/i.test(track.audioUrl||''))return {tag:'无损',label:'无损'};
      return {tag:'MP3',label:'MP3'};
    }
    function makeTrackRow(track, index, onPlay){
      const row=document.createElement('div');
      row.className='trk-row';
      const idx=document.createElement('div');
      idx.className='trk-idx'; idx.textContent=(index+1);
      const cover=document.createElement('img');
      cover.className='trk-cover'; cover.alt=''; cover.loading='lazy';
      if(track.pic||track.cover)cover.src=track.pic||track.cover; else cover.style.visibility='hidden';
      cover.onerror=()=>{cover.style.visibility='hidden';};
      const main=document.createElement('div');
      main.className='trk-main';
      const title=document.createElement('div');
      title.className='trk-title'; title.textContent=track.title||track.name||'未知曲目';
      const artist=document.createElement('div');
      artist.className='trk-artist';
      artist.textContent=[track.artist||'', track.album||''].filter(Boolean).join(' · ');
      main.appendChild(title); main.appendChild(artist);
      const q=qualityOf(track);
      if(trackIdentity(track)===trackIdentity(state.currentTrack))row.classList.add('playing');
      const src=document.createElement('span');
      src.className='trk-source';
      src.textContent=t(sourceLabelKey(track.source));
      const tag=document.createElement('div');
      tag.className='trk-tag'; tag.textContent=track.qualityLabel||track.quality||(track.ext?q.tag:'—');
      const dur=document.createElement('div');
      dur.className='trk-dur'; dur.textContent=fmtDur(track.duration)||'—';
      row.appendChild(idx); row.appendChild(cover); row.appendChild(main);
      row.appendChild(src);
      row.appendChild(tag); row.appendChild(dur);
      trackActions(row,track);
      if(document.querySelector('#view-detail.active')&&detailFrom==='userlist'){
        const delBtn=document.createElement('div');
        delBtn.className='trk-act trk-del'; delBtn.textContent='✕'; delBtn.title='从歌单移出';
        delBtn.addEventListener('click',e=>{e.stopPropagation();removeFromUserList(index);});
        row.appendChild(delBtn);
      }
      row.tabIndex=0;
      row.addEventListener('click',()=>onPlay(index));
      row.addEventListener('keydown',event=>{
        if(event.target===row&&event.key==='Enter')onPlay(index);
      });
      return row;
    }
    // 961 首一次性铺满 DOM 会卡，这里分批追加
    function renderTrackList(container, tracks, onPlay){
      container.innerHTML='';
      if(!tracks.length){
        container.innerHTML='<div class="trk-foot">这个歌单还没有可播放的曲目。</div>';
        return;
      }
      let shown=0;
      const CHUNK=80;
      const foot=document.createElement('div');
      foot.className='trk-foot';
      const step=()=>{
        if(foot.parentNode!==container)return;
        const end=Math.min(shown+CHUNK, tracks.length);
        const frag=document.createDocumentFragment();
        for(let i=shown;i<end;i++)frag.appendChild(makeTrackRow(tracks[i], i, onPlay));
        // foot 始终留在末尾，每一片都插在它前面，否则第一片会排到最后
        container.insertBefore(frag, foot);
        shown=end;
        foot.textContent=shown<tracks.length?('已显示 '+shown+' / '+tracks.length+' 首，继续加载⋯⋯'):'';
        if(shown<tracks.length)requestAnimationFrame(()=>setTimeout(step,16));
      };
      container.appendChild(foot);
      step();
    }
    const playbackModes={
      list:{label:'列表循环',icon:'repeat'},
      single:{label:'单曲循环',icon:'repeatOne'},
      shuffle:{label:'随机播放',icon:'shuffle'}
    };
    function setPlaymodeActive(mode){
      for(const button of document.querySelectorAll('.playmode-btn')){
        const selected=button.dataset.mode===mode;
        button.classList.toggle('active',selected);
        button.setAttribute('aria-pressed',String(selected));
      }
      const summary=$('playmode-summary');
      const current=playbackModes[mode]||playbackModes.list;
      summary.innerHTML=ICONS[current.icon];
      summary.title='播放模式 · '+current.label;
      summary.setAttribute('aria-label',summary.title);
    }
    function movePlaymodeToPlayer(){
      const row=document.querySelector('.playmode-row');
      const details=document.createElement('details');
      details.id='playmode-menu';
      const summary=document.createElement('summary');
      summary.id='playmode-summary';
      details.append(summary,row);
      document.querySelector('.nc-ctrl-btns').prepend(details);
      setPlaymodeActive(state.playMode);
      row.addEventListener('click',event=>{
        if(!event.target.closest('.playmode-btn'))return;
        details.open=false;
        summary.focus();
      });
    }
    function cleanupHomePlatforms(){
      // QQ 与酷我的首页歌单是硬编码的假数据（酷我那个还是酷狗接口用网易云 ID 解出来的），
      // 歌单墙只留真实可用的网易云，搜索页仍可用多源补搜
      document.querySelectorAll('.pl-switch button[data-plat]').forEach(b=>{
        if(b.dataset.plat!=='netease')b.remove();
      });
    }
    function applySourceDefaults(){
      // 网易云 / JOOX / QQ 默认打开（QQ 带上 Referer 后实测可播）；
      // 酷我的 meting 搜索端点无响应，勾上会拖慢搜索，改由「多源补搜」走 musicdl
      const defaults={netease:true, joox:true, qq:true, kuwo:false};
      Object.keys(defaults).forEach(k=>{ state.enabledSources[k]=defaults[k]; });
      document.querySelectorAll('.source-chip input[data-source]').forEach(el=>{
        const k=el.dataset.source;
        if(Object.prototype.hasOwnProperty.call(defaults, k))el.checked=!!defaults[k];
      });
    }
    function enabledSourceList(){
      return Object.keys(state.enabledSources).filter(k=>state.enabledSources[k]);
    }
    async function loadHomePlaylists(){
      const grid=$('playlist-grid');
      if(!grid)return;
      grid.innerHTML='<div class="pl-loading">正在加载歌单⋯⋯</div>';
      try{
        if(curPlatform==='netease'){
          const res=await fetch('/api/playlists?offset='+homeOffset+'&limit=12');
          const data=await res.json();
          if(!data.ok||!data.items||!data.items.length)throw new Error(data.error||'empty');
          renderPlaylistCards(grid, data.items, 'netease');
        }else{
          const list=HOME_PLAYLISTS[curPlatform]||[];
          const items=[];
          for(const p of list){
            try{
              const res=await fetch('/api/platformplaylist?server='+curPlatform+'&id='+encodeURIComponent(p.id));
              const data=await res.json();
              if(data.ok&&data.detail&&data.detail.tracks&&data.detail.tracks.length){
                items.push({
                  id:p.id, name:p.name, desc:p.desc, count:data.detail.tracks.length,
                  cover:data.detail.cover||'', source:curPlatform,
                  tracks:data.detail.tracks
                });
              }
            }catch(e){console.warn('platform playlist failed',p.id,e);}
          }
          if(!items.length)throw new Error('no playlists');
          renderPlaylistCards(grid, items, curPlatform);
        }
      }catch(e){
        console.error('loadHomePlaylists failed',e);
        grid.innerHTML='<div class="pl-empty">歌单加载失败，请稍后重试。</div>';
      }
    }
    function renderPlaylistCards(grid, items, source, favMode){
      grid.innerHTML='';
      items.forEach(p=>{
        const src=p.source||source;
        const card=document.createElement('div');
        card.className='pl-card';
        const cover=document.createElement('div');
        cover.className='pl-cover';
        const fallback=document.createElement('div');
        fallback.className='pl-fallback';
        fallback.textContent=(src==='netease'?'网易云音乐':src==='qq'?'QQ 音乐':'酷我音乐')+'\n'+(p.name||'');
        cover.appendChild(fallback);
        const img=document.createElement('img');
        img.src=p.cover||''; img.alt=''; img.loading='lazy';
        img.onerror=()=>{img.style.display='none';};
        const mask=document.createElement('div');
        mask.className='pl-mask'; mask.textContent=(p.count||0)+' 首';
        const badge=document.createElement('div');
        badge.className='pl-badge'; badge.textContent=src==='netease'?'网易云':src==='qq'?'QQ':'酷我';
        const fav=document.createElement('div');
        fav.className='pl-fav'; fav.textContent=isFavPlaylist(p)?'♥ 已收藏':'♡ 收藏';
        fav.title=favMode?'取消收藏':'收藏歌单';
        fav.addEventListener('click',e=>{
          e.stopPropagation();
          toggleFavPlaylist(p);
          if(favMode)renderFavGrid();
          else fav.textContent=isFavPlaylist(p)?'♥ 已收藏':'♡ 收藏';
        });
        const play=document.createElement('div');
        play.className='pl-play'; play.textContent='▶';
        cover.appendChild(img); cover.appendChild(mask); cover.appendChild(badge); cover.appendChild(fav); cover.appendChild(play);
        const name=document.createElement('div');
        name.className='pl-name'; name.textContent=p.name||'';
        const author=document.createElement('div');
        author.className='pl-author';
        author.textContent=src==='netease'?'网易云音乐':src==='qq'?'QQ 音乐':'酷我音乐';
        card.appendChild(cover); card.appendChild(name); card.appendChild(author);
        card.addEventListener('click',()=>{
          detailFrom=favMode?'favorites':'home';
          if(p.tracks?.length||p.tracksPruned){openLocalPlaylist(p);return;}
          // 老版本收藏的歌手歌单没带曲目，ID 又是伪造的，重新抓一次再播
          if(String(p.id).indexOf('artist-')===0){
            rebuildArtistPlaylist(p, String(p.name||'').replace(' · 全部歌曲',''));
            return;
          }
          openPlaylist(p.id, src);
        });
        grid.appendChild(card);
      });
    }
    async function rebuildArtistPlaylist(p, name){
      if(!name){showToast('歌单信息缺失，请删掉后重新建');return;}
      showToast('正在重新抓取「'+name+'」的全部歌曲⋯⋯');
      try{
        const tracks=await collectArtistTracks(name,p.tracks);
        if(!tracks.length){showToast('抓取失败，请稍后重试');return;}
        updateArtistPlaylist(p,tracks);
        saveFavPlaylists();
        openLocalPlaylist(p);
      }catch(e){
        console.error('rebuild artist playlist failed',e);
        showToast('抓取失败，请稍后重试');
      }
    }
    function loadFavPlaylists(){
      try{const raw=localStorage.getItem(FAV_KEY);favPlaylists=raw?JSON.parse(raw)||[]:[];}
      catch(e){favPlaylists=[];}
    }
    function saveFavPlaylists(){
      localStorage.setItem(FAV_KEY,JSON.stringify(favPlaylists));
    }
    function isFavPlaylist(p){
      return favPlaylists.some(x=>String(x.id)===String(p.id)&&x.source===(p.source||'netease'));
    }
    function toggleFavPlaylist(p){
      const previous=favPlaylists.slice();
      const idx=favPlaylists.findIndex(x=>String(x.id)===String(p.id)&&x.source===(p.source||'netease'));
      if(idx>=0)favPlaylists.splice(idx,1);
      else favPlaylists.push({
        id:p.id,name:p.name||'',desc:p.desc||'',cover:p.cover||'',count:p.count||0,
        source:p.source||'netease',tracks:p.tracks||[]
      });
      try{saveFavPlaylists();}catch(error){favPlaylists=previous;}
    }
    function renderFavGrid(){
      const grid=$('fav-grid'); if(!grid)return;
      if(!favPlaylists.length){
        grid.innerHTML='<div class="pl-empty">还没有收藏歌单。<br>在首页歌单封面左下角点 ♡ 收藏，或粘贴歌单链接导入。</div>';
        return;
      }
      renderPlaylistCards(grid,favPlaylists,'fav',true);
    }
    // 把后端统一曲目结构转成页面原本认识的 track 结构
    function apiToLegacy(t,prefix,index){
      const q=qualityOf(t);
      return {
        uid:prefix+'-'+index,
        source:t.source||'netease',
        songid:t.id||'',
        title:t.title||'',
        artist:t.artist||'',
        album:t.album||'',
        audioUrl:t.streamUrl||t.rawUrl||'',
        lrcUrl:/^https?:\/\//i.test(t.lrc||'')?t.lrc:'',
        lrc:/^https?:\/\//i.test(t.lrc||'')?'':(t.lrc||''),
        pic:t.pic||'',
        duration:t.duration||0,
        ext:t.ext||'mp3',
        displayIndex:index,
        keyword:'',
        detailsLoaded:true,
        quality:q.tag,
        qualityLabel:q.label
      };
    }
    // ================= 我的歌单（自建） =================
    function loadUserLists(){
      try{
        const raw=localStorage.getItem(USERLIST_KEY);
        userLists=raw?JSON.parse(raw)||[]:[];
        if(!Array.isArray(userLists))userLists=[];
      }catch(e){userLists=[];}
    }
    function saveUserLists(){
      try{localStorage.setItem(USERLIST_KEY,JSON.stringify(userLists));}catch(e){showToast('保存失败：本地空间不足');}
    }
    function renderUserListGrid(){
      const grid=$('userlist-grid'); if(!grid)return;
      if(!userLists.length){
        grid.innerHTML='<div class="pl-empty">还没有自建歌单。<br>点右上角「＋ 新建歌单」，或在任意曲目行点 ＋ 加进歌单。</div>';
        return;
      }
      grid.innerHTML='';
      userLists.forEach(pl=>{
        const tracks=pl.tracks||[];
        const card=document.createElement('div');
        card.className='pl-card';
        const cover=document.createElement('div');
        cover.className='pl-cover';
        const fb=document.createElement('div');
        fb.className='pl-fallback';
        fb.textContent=(pl.name||'未命名歌单')+'\n'+tracks.length+' 首';
        cover.appendChild(fb);
        const first=tracks.find(t=>t&&t.pic);
        if(first){
          const img=document.createElement('img');
          img.src=first.pic; img.alt=''; img.loading='lazy';
          img.onerror=()=>{img.style.display='none';};
          cover.appendChild(img);
        }
        const mask=document.createElement('div');
        mask.className='pl-mask pl-mask-left'; mask.textContent=tracks.length+' 首';
        const ren=document.createElement('button');
        ren.className='pl-mini-btn pl-mini-ren'; ren.textContent='✎'; ren.title='改名';
        ren.addEventListener('click',e=>{e.stopPropagation();renameUserList(pl);});
        const del=document.createElement('button');
        del.className='pl-mini-btn pl-mini-del'; del.textContent='✕'; del.title='删除歌单';
        del.addEventListener('click',e=>{
          e.stopPropagation();
          if(del.dataset.arm==='1'){deleteUserList(pl);return;}
          del.dataset.arm='1'; del.textContent='删除?';
          setTimeout(()=>{del.dataset.arm='';del.textContent='✕';},2600);
        });
        cover.appendChild(mask); cover.appendChild(ren); cover.appendChild(del);
        const name=document.createElement('div');
        name.className='pl-name'; name.textContent=pl.name||'未命名歌单';
        const sub=document.createElement('div');
        sub.className='pl-author'; sub.textContent=tracks.length+' 首 · 自建';
        card.appendChild(cover); card.appendChild(name); card.appendChild(sub);
        card.addEventListener('click',()=>openUserList(pl));
        grid.appendChild(card);
      });
    }
    function openUserList(pl){
      const tracks=pl.tracks||[];
      if(!tracks.length){showToast('这个歌单还是空的，先加几首歌');return;}
      detailFrom='userlist';
      curUserListId=pl.id;
      showPlaylistDetail(pl.name, tracks.length+' 首 · 自建歌单', (tracks[0]&&tracks[0].pic)||'', tracks,
        {id:pl.id,name:pl.name,desc:'自建歌单',cover:'',count:tracks.length,source:'local',_local:true});
    }
    function hookPlaylistModal(handler){
      // 复用页面原有的「新建歌单」弹窗，但在捕获阶段截住原来的确认动作
      const btn=$('playlist-confirm-btn');
      const input=$('playlist-name-input');
      const modal=$('playlist-modal');
      if(!btn||!input||!modal)return false;
      const run=(e)=>{
        if(e)e.stopImmediatePropagation();
        const name=(input.value||'').trim();
        btn.removeEventListener('click',run,true);
        modal.classList.remove('show');
        handler(name);
      };
      btn.addEventListener('click',run,true);
      modal.classList.add('show');
      input.value='';
      setTimeout(()=>{try{input.focus();input.select();}catch(e){}},60);
      return true;
    }
    function newUserList(onDone){
      const ok=hookPlaylistModal((name)=>{
        if(!name){showToast('没有命名，已取消');return;}
        const pl={id:'ul-'+Date.now()+'-'+Math.random().toString(16).slice(2), name:name, tracks:[], created:Date.now()};
        userLists.push(pl); saveUserLists(); renderUserListGrid();
        showToast('已新建歌单：'+name);
        if(onDone)onDone(pl);
      });
      if(!ok)showToast('弹窗不可用');
    }
    function renameUserList(pl){
      const ok=hookPlaylistModal((name)=>{
        if(!name){return;}
        pl.name=name; saveUserLists(); renderUserListGrid();
        if(curUserListId===pl.id){
          const h=document.querySelector('#pl-detail-head h2');
          if(h)h.textContent=name;
        }
        showToast('已改名：'+name);
      });
      if(ok){const input=$('playlist-name-input'); if(input)input.value=pl.name||'';}
    }
    function deleteUserList(pl){
      userLists=userLists.filter(x=>x.id!==pl.id);
      saveUserLists(); renderUserListGrid();
      if(curUserListId===pl.id){curUserListId=null;switchView('userlists','');}
      showToast('已删除歌单：'+pl.name);
    }
    function pickPlaylistFor(track){
      if(!track)return;
      const mask=document.createElement('div');
      mask.className='pick-mask';
      const panel=document.createElement('div');
      panel.className='pick-panel';
      const title=document.createElement('div');
      title.className='pick-title';
      title.textContent='把「'+(track.title||'这首歌')+'」加到：';
      panel.appendChild(title);
      userLists.forEach(pl=>{
        const row=document.createElement('div');
        row.className='pick-row';
        row.textContent=(pl.name||'未命名')+'（'+((pl.tracks||[]).length)+' 首）';
        row.addEventListener('click',()=>{mask.remove();addTrackToUserList(pl,track);});
        panel.appendChild(row);
      });
      const add=document.createElement('div');
      add.className='pick-row pick-new';
      add.textContent='＋ 新建歌单并加入';
      add.addEventListener('click',()=>{mask.remove();newUserList(pl=>addTrackToUserList(pl,track));});
      panel.appendChild(add);
      const cancel=document.createElement('div');
      cancel.className='pick-row pick-cancel';
      cancel.textContent='取消';
      cancel.addEventListener('click',()=>mask.remove());
      panel.appendChild(cancel);
      mask.appendChild(panel);
      mask.addEventListener('click',e=>{if(e.target===mask)mask.remove();});
      document.body.appendChild(mask);
    }
    function addTrackToUserList(pl,track){
      pl.tracks=pl.tracks||[];
      const key=(track.title||'')+'|'+(track.artist||'')+'|'+((track.ext)||'');
      if(pl.tracks.some(t=>((t.title||'')+'|'+(t.artist||'')+'|'+((t.ext)||''))===key)){
        showToast('这首已经在「'+pl.name+'」里了');return;
      }
      // 存完整字段（含本地代理地址 / 封面 / 时长），下次打开不用重新解析
      const copy={};
      ['uid','source','songid','title','artist','album','audioUrl','lrcUrl','pic',
       'duration','ext','quality','qualityLabel','displayIndex','keyword','qqSearchKey',
       'qqId','songMid','kuwoIndex','jooxIndex'].forEach(k=>{copy[k]=track[k];});
      copy.uid=copy.uid||('ul-'+Date.now()+'-'+pl.tracks.length);
      copy.displayIndex=pl.tracks.length;
      pl.tracks.push(copy);
      saveUserLists(); renderUserListGrid();
      showToast('已加入「'+pl.name+'」，共 '+pl.tracks.length+' 首');
    }
    function removeFromUserList(index){
      const pl=userLists.find(x=>x.id===curUserListId);
      if(!pl)return;
      pl.tracks=pl.tracks||[];
      if(index<0||index>=pl.tracks.length)return;
      const gone=pl.tracks.splice(index,1)[0];
      saveUserLists(); renderUserListGrid();
      if(!pl.tracks.length){
        showToast('歌单已空');
        switchView('userlists','');
        renderUserListGrid();
        return;
      }
      openUserList(pl);
      showToast('已移出：'+((gone&&gone.title)||''));
    }
    // ================= 下载 =================
    // ================= 状态记忆 =================
    const PREF_KEY='music-player-prefs-v1';
    function loadPrefs(){
      try{return JSON.parse(localStorage.getItem(PREF_KEY)||'{}')||{};}catch(e){return {};}
    }
    function savePrefs(values){
      try{
        const prefs=Object.assign(loadPrefs(),values);
        durableStorage.setItemAsync(PREF_KEY,JSON.stringify(prefs));
      }catch(e){console.error('Preference save failed',e);}
    }
    function savePref(key,val){
      savePrefs({[key]:val});
    }
    function applyPrefs(){
      const p=loadPrefs();
      if(typeof p.volume==='number'){
        const v=$('volume-slider'); if(v)v.value=p.volume;
        const a=$('audio'); if(a)a.volume=p.volume;
      }
      if(p.sources&&typeof p.sources==='object'){
        const sources=Object.keys(state.enabledSources);
        for(const source of sources){
          if(typeof p.sources[source]==='boolean')state.enabledSources[source]=p.sources[source];
        }
        for(const toggle of document.querySelectorAll('.source-chip input')){
          toggle.checked=state.enabledSources[toggle.dataset.source];
        }
      }
      if([10,20,30,50].includes(p.sourceLimit)){
        state.perSourceLimit=p.sourceLimit;
        $('limit-select').value=p.sourceLimit;
      }
      if(Object.hasOwn(playbackModes,p.playMode)){
        state.playMode=p.playMode;
        setPlaymodeUI();
      }
      restoreNowPlaying(p);
    }
    function hookPrefsSave(){
      for(const toggle of document.querySelectorAll('.source-chip input')){
        toggle.addEventListener('change',()=>savePref('sources',{...state.enabledSources}));
      }
      $('limit-select').addEventListener('change',()=>savePref('sourceLimit',state.perSourceLimit));
      const v=$('volume-slider');
      if(v)v.addEventListener('input',()=>savePref('volume',parseFloat(v.value)));
      document.querySelectorAll('.playmode-btn').forEach(b=>{
        b.addEventListener('click',()=>savePref('playMode',b.dataset.mode));
      });
      const a=$('audio');
      if(a){
        let last=0;
        const tick=()=>{
          const now=Date.now();
          if(now-last>4000){
            last=now;
            const t=state.currentTrack;
            if(t&&t.title&&a.currentTime>1){
              savePrefs({
                lastTrack:{...serializeTrack(t),audioUrl:t.audioUrl,lrcUrl:t.lrcUrl,
                  cover:t.cover||t.pic,ext:t.ext,duration:Number.isFinite(a.duration)?a.duration:t.duration},
                lastTime:Math.floor(a.currentTime)
              });
            }
          }
        };
        a.addEventListener('timeupdate',tick);
        a.addEventListener('pause',tick);
      }
    }
    function restoreNowPlaying(p){
      const t=p&&p.lastTrack;
      if(!t||!t.title)return;
      const a=$('audio');
      if(!a)return;
      state.currentTrack={...t,uid:t.uid||'resume',source:t.source||'netease',
        displayIndex:0,detailsLoaded:Boolean(t.audioUrl),resumeTime:p.lastTime||0};
      state.playContext={type:'resume',index:0,tracks:[state.currentTrack],queue:true};
      updateNowPlayingTrack(state.currentTrack);
      renderLyrics();
      $('resume-position').textContent='上次听到 '+formatTime(p.lastTime||0);
      $('play-btn').title='继续播放 (Space)';
      $('play-btn').setAttribute('aria-label','继续播放');
      updatePlaybackProgress();
    }
    // ================= 线性图标 =================
    const SVG_ATTR='viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" '+
      'stroke-linecap="round" stroke-linejoin="round"';
    const ICONS={
      prev:'<svg '+SVG_ATTR+'><polygon points="19 20 9 12 19 4"/><line x1="5" y1="19.5" x2="5" y2="4.5"/></svg>',
      next:'<svg '+SVG_ATTR+'><polygon points="5 4 15 12 5 20"/><line x1="19" y1="4.5" x2="19" y2="19.5"/></svg>',
      play:'<svg '+SVG_ATTR+'><polygon points="6.5 4 20 12 6.5 20" fill="currentColor" stroke="none"/></svg>',
      pause:'<svg '+SVG_ATTR+'><rect x="7" y="4.5" width="3.2" height="15" rx="1" fill="currentColor" stroke="none"/><rect x="13.8" y="4.5" width="3.2" height="15" rx="1" fill="currentColor" stroke="none"/></svg>',
      repeat:'<svg '+SVG_ATTR+'><polyline points="17 2 21 6 17 10"/><path d="M3 12V10a4 4 0 0 1 4-4h14"/><polyline points="7 22 3 18 7 14"/><path d="M21 12v2a4 4 0 0 1-4 4H3"/></svg>',
      repeatOne:'<svg '+SVG_ATTR+'><polyline points="17 2 21 6 17 10"/><path d="M3 12V10a4 4 0 0 1 4-4h14"/><polyline points="7 22 3 18 7 14"/><path d="M21 12v2a4 4 0 0 1-4 4H3"/><text x="12" y="15.5" font-size="6.5" text-anchor="middle" fill="currentColor" stroke="none" font-family="Arial">1</text></svg>',
      shuffle:'<svg '+SVG_ATTR+'><polyline points="15 3 21 3 21 9"/><line x1="4" y1="20" x2="21" y2="3"/><polyline points="21 15 21 21 15 21"/><line x1="15" y1="15" x2="21" y2="21"/><line x1="3.5" y1="3.5" x2="8.5" y2="8.5"/></svg>',
      queue:'<svg '+SVG_ATTR+'><line x1="9" y1="6" x2="21" y2="6"/><line x1="9" y1="12" x2="21" y2="12"/><line x1="9" y1="18" x2="21" y2="18"/><circle cx="4.2" cy="6" r="1.1" fill="currentColor"/><circle cx="4.2" cy="12" r="1.1" fill="currentColor"/><circle cx="4.2" cy="18" r="1.1" fill="currentColor"/></svg>',
      heart:'<svg '+SVG_ATTR+'><path d="M20.8 4.6a5.5 5.5 0 0 0-7.8 0L12 5.7l-1-1.1a5.5 5.5 0 0 0-7.8 7.8l1.1 1L12 21l7.7-7.6 1.1-1a5.5 5.5 0 0 0 0-7.8z"/></svg>',
      heartOn:'<svg '+SVG_ATTR+'><path d="M20.8 4.6a5.5 5.5 0 0 0-7.8 0L12 5.7l-1-1.1a5.5 5.5 0 0 0-7.8 7.8l1.1 1L12 21l7.7-7.6 1.1-1a5.5 5.5 0 0 0 0-7.8z" fill="currentColor"/></svg>',
      download:'<svg '+SVG_ATTR+'><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>',
      mute:'<svg '+SVG_ATTR+'><polygon points="11 5 6 9 2 9 2 15 6 15 11 19" fill="currentColor" stroke="none"/><path d="m15 9 6 6m0-6-6 6"/></svg>',
      volume:'<svg '+SVG_ATTR+'><polygon points="11 5 6 9 2 9 2 15 6 15 11 19" fill="currentColor" stroke="none"/><path d="M15.4 8.6a5 5 0 0 1 0 6.8"/><path d="M18.6 5.4a9 9 0 0 1 0 13.2"/></svg>'
    };
    function installIcons(){
      const simple={'prev-btn':'prev','play-btn':'play','next-btn':'next',
        'fav-btn':'heart','queue-btn':'queue','volume-summary':'volume'};
      Object.keys(simple).forEach(id=>{
        const el=$(id); if(el)el.innerHTML=ICONS[simple[id]];
      });
      document.querySelectorAll('.playmode-btn').forEach(b=>{
        const mode=playbackModes[b.dataset.mode];
        b.innerHTML=ICONS[mode.icon];
        b.append(document.createTextNode(mode.label));
      });
      updatePlayerMute();
      // 原逻辑用 textContent 切换 ▶/⏸ 和 ❤/♡，这里盯住内容变化即时换成 SVG
      const watch=(el,decide)=>{
        if(!el)return;
        const obs=new MutationObserver(()=>{
          if(el.dataset.swapping==='1')return;
          el.dataset.swapping='1';
          const icon=decide();
          el.innerHTML=icon;
          setTimeout(()=>{el.dataset.swapping='0';},0);
        });
        obs.observe(el,{childList:true,subtree:true,characterData:true});
      };
      watch($('play-btn'),()=>{
        const a=$('audio');
        return (a&&!a.paused)?ICONS.pause:ICONS.play;
      });

      // 兜底：某些切换路径不经过 textContent，按秒对一次状态
      setInterval(()=>{
        const pb=$('play-btn'), a=$('audio');
        if(!pb||!a)return;
        const want=a.paused?'play':'pause';
        if(pb.dataset.icon!==want){pb.dataset.icon=want;pb.innerHTML=ICONS[want];}
      },800);
    }
    // ================= 搜索结果去重 =================
    // 同一首歌会被网易云 / JOOX / QQ / 酷我 各返回一次，只留最可能播得出来的那一版
    const SRC_RANK={netease:5,migu:4,joox:3,qq:2,kuwo:1};
    function cleanSearchText(s){
      return String(s||'').toLowerCase()
        .replace(/[\u200b-\u200f\u2060\ufeff]/g,'')
        .replace(/\s+/g,'')
        .replace(/[·•,，、\-_~～]/g,'');
    }
    function dedupeKey(t){
      const credits=String(t.artist||'').split(/\s*(?:[/／、,，;；|&＆])\s*/)
        .map(cleanSearchText).filter(Boolean).sort();
      return cleanSearchText(t.title)+'|'+credits.join('/');
    }
    function dedupeSearchList(list){
      const bucket=new Map();
      (list||[]).forEach(t=>{
        if(!t)return;
        const key=dedupeKey(t);
        const cur=bucket.get(key);
        if(!cur){bucket.set(key,t);return;}
        // 已经在列表里的版本若来自更易失效的源，换成靠得住的源
        const rank=SRC_RANK[t.source]||0;
        const curRank=SRC_RANK[cur.source]||0;
        if(rank>curRank||(rank===curRank&&t.audioUrl&&!cur.audioUrl))bucket.set(key,t);
      });
      return Array.from(bucket.values());
    }
    let interleaveWrapped=false;
    function wrapInterleave(){
      if(interleaveWrapped)return;
      interleaveWrapped=true;
      const orig=getInterleavedSearchList;
      getInterleavedSearchList=function(){return dedupeSearchList(orig());};
    }
    let playbackRun=null;
    function playbackUrl(track){
      const url=track.audioUrl||'';
      if(!/^https?:\/\//i.test(url))return url;
      const match=url.match(/\.(flac|m4a|aac|ogg|oga|opus|wav|mp3)(?=[?#]|$)/i);
      const ext=match?match[1].toLowerCase():(track.ext||'mp3');
      return '/api/stream?'+new URLSearchParams({u:url,src:track.source||'netease',ext});
    }
    let audioLoadController=null, audioBlobUrl='';
    function clearPlaybackSource(){
      if(audioLoadController)audioLoadController.abort();
      audioLoadController=null;
      if(audioBlobUrl)URL.revokeObjectURL(audioBlobUrl);
      audioBlobUrl='';
    }
    function setPlaybackSource(track,attemptSignal){
      clearPlaybackSource();
      const audio=$('audio');
      const url=playbackUrl(track);
      const controller=new AbortController();
      audioLoadController=controller;
      const signal=attemptSignal?AbortSignal.any([controller.signal,attemptSignal]):controller.signal;
      return (async()=>{
        let source=url;
        if(url.startsWith('/api/stream?')){
          const res=await fetch(url+'&whole=1',{signal});
          if(!res.ok&&res.status!==413){
            if(res.body)await res.body.cancel();
            throw new Error('Audio request failed: '+res.status);
          }
          if(res.ok){
            const blob=await res.blob();
            signal.throwIfAborted();
            if(!blob.size)throw new Error('Empty audio response');
            source=audioBlobUrl=URL.createObjectURL(blob);
          }
        }
        signal.throwIfAborted();
        audio.src=source;
        return true;
      })();
    }
    function resetAudio(){
      dom.audio.pause();
      dom.audio.removeAttribute('src');
      dom.audio.load();
      clearPlaybackSource();
    }
    function beginPlayback(track,context,failed){
      playbackRun?.controller.abort();
      resetAudio();
      const list=context.queue ? context.tracks : (context.tracks||[track]).slice();
      context={...context,tracks:list,queue:true};
      const run={track:{...track},original:track,context,list,
                 failed:failed||new Set(),controller:new AbortController()};
      playbackRun=run;
      return run;
    }
    async function withinPlaybackTime(run,timeout,operation){
      const signal=AbortSignal.any([run.controller.signal,AbortSignal.timeout(timeout)]);
      signal.throwIfAborted();
      let onAbort;
      try{
        const abort=new Promise((resolve,reject)=>{
          onAbort=()=>reject(signal.reason);
          signal.addEventListener('abort',onAbort,{once:true});
        });
        return await Promise.race([operation(signal),abort]);
      }finally{
        signal.removeEventListener('abort',onAbort);
      }
    }
    async function tryPlayback(run,candidate,prepare=false){
      if(playbackRun!==run)return false;
      run.starting=true;
      run.playing=false;
      const track={...candidate};
      try{
        await withinPlaybackTime(run,45000,async signal=>{
          if(prepare)await ensureTrackDetails(track);
          signal.throwIfAborted();
          if(!track.audioUrl)throw new Error('No audio URL');
          await setPlaybackSource(track,signal);
          signal.throwIfAborted();
          await dom.audio.play();
          const resumeTime=run.original.resumeTime;
          if(resumeTime&&Number.isFinite(dom.audio.duration)){
            dom.audio.currentTime=Math.min(resumeTime,Math.max(0,dom.audio.duration-2));
          }
        });
        if(playbackRun!==run)return false;
        Object.assign(run.track,track,{uid:run.original.uid,resumeTime:0});
        run.refresh();
        run.playing=true;
        return true;
      }catch(error){
        if(playbackRun===run){
          console.warn('Playback attempt failed',track.source,error);
          resetAudio();
        }
        return false;
      }finally{
        run.starting=false;
      }
    }
    async function findReplacement(run,source){
      const {title,artist}=run.original;
      try{
        return await withinPlaybackTime(run,20000,async signal=>{
          if(source==='joox'){
            const target={searchResults:[],trackMap:new Map(),signal};
            await searchJoox((title+' '+(artist||'')).trim(),15,target);
            return target.searchResults.find(row=>dedupeKey(row)===dedupeKey(run.original));
          }
          const params=new URLSearchParams({title,artist:artist||'',source});
          const response=await fetch('/api/fallback?'+params,{signal});
          const data=await response.json();
          if(data.ok&&data.track)return apiToLegacy(data.track,'fallback',0);
        });
      }catch(error){
        if(!run.controller.signal.aborted)console.warn('Replacement lookup failed',source,error);
      }
    }
    async function recoverPlayback(run){
      if(playbackRun!==run||run.recovering||run.exhausted)return;
      run.recovering=true;
      run.playing=false;
      try{
        const title=run.original.title||'曲目';
        showToast('正在重试：'+title);
        const current={...run.track,detailsLoaded:false};
        if(await tryPlayback(run,current,true))return;
        if(playbackRun!==run)return;
        const sources=['netease','qq','kuwo','migu','qianqian','joox']
          .filter(source=>source!==current.source);
        const replacements=sources.map(source=>findReplacement(run,source));
        for(const replacement of replacements){
          const candidate=await replacement;
          if(playbackRun!==run)return;
          if(candidate&&await tryPlayback(run,candidate,candidate.source==='joox')){
            showToast('已切换到'+t(sourceLabelKey(candidate.source))+'：'+title);
            return;
          }
        }
        if(playbackRun!==run)return;
        run.exhausted=true;
        const originalIndex=run.list.indexOf(run.original);
        const start=originalIndex>=0?originalIndex:(run.context.index??-1);
        const ordered=run.list.slice(start+1).concat(run.list.slice(0,start+1));
        run.failed.add(dedupeKey(run.original));
        const next=ordered.find(track=>!run.failed.has(dedupeKey(track)));
        markQueueFailure(run.original);
        showToast('播放失败：'+title+(next?'，已跳到下一首':'，可在队列中重试'));
        if(next){
          void playTrack(next,{...run.context,index:run.list.indexOf(next)},run.failed);
          return;
        }
        dom.playerStatus.textContent='播放失败';
      }finally{
        run.recovering=false;
      }
    }
    // 播到三分之一就把下一首悄悄下好，切歌时不会再等
    let prefetchMark='';
    function hookPrefetch(){
      const a=$('audio');
      if(!a||a.dataset.prefetchReady)return;
      a.dataset.prefetchReady='1';
      a.addEventListener('timeupdate',()=>{
        if(!a.duration||a.currentTime<a.duration*0.35)return;
        const t=state.currentTrack;
        if(!t||prefetchMark===t.uid)return;
        prefetchMark=t.uid||'';
        const list=getActiveList()||[];
        const idx=(state.playContext&&state.playContext.index)||0;
        const next=list[idx+1];
        if(!next)return;
        const u=rawUrlOf(next);
        if(u&&/^https?:\/\//i.test(u)){
          fetch('/api/prefetch?u='+encodeURIComponent(u)+'&src='+encodeURIComponent(next.source||'netease'))
            .catch(()=>{});
        }
      });
    }
    function rawUrlOf(track){
      // audioUrl 可能已经被包成 /api/stream，下载时要还原成原始地址
      const u=track.audioUrl||'';
      const i=u.indexOf('/api/stream?');
      if(i<0)return u;
      try{
        const qs=u.slice(i+12);
        const m=/[?&]u=([^&]*)/.exec(u.slice(i));
        return m?decodeURIComponent(m[1]):u;
      }catch(e){return u;}
    }
    async function fetchArtistCatalog(name){
      try{
        const res=await fetch('/api/artist?name='+encodeURIComponent(name)+'&limit=200',
          {signal:AbortSignal.timeout(45000)});
        const data=await res.json();
        if(data.ok&&Array.isArray(data.items)){
          return data.items.map((t,i)=>apiToLegacy(t,'catalog',i));
        }
      }catch(e){
        console.warn('Artist catalog unavailable',e);
      }
      return [];
    }
    async function collectArtistTracks(name, savedTracks){
      const currentResults=state.searchResults;
      const pendingDeepSearch=activeDeepSearch?.results===currentResults&&activeDeepSearch.name===name?
        activeDeepSearch.promise:undefined;
      const target={trackMap:new Map(),searchResults:[],signal:AbortSignal.timeout(12000)};
      const limit=50;
      const [catalog]=await Promise.all([
        searchNetease(name,1,30,target).then(()=>fetchArtistCatalog(name)),
        searchQQ(name,limit,target),searchKuwo(name,limit,target),searchJoox(name,limit,target),
        pendingDeepSearch
      ]);
      const normalizedName=cleanSearchText(name);
      const matches=[...currentResults,...target.searchResults].filter(t=>t.title&&t.keyword===name&&
        (cleanSearchText(t.artist)===normalizedName||
          String(t.artist||'').split(/\s*(?:[/／、,，;；|&＆])\s*/)
            .some(artist=>cleanSearchText(artist)===normalizedName)));
      return dedupeSearchList([...(savedTracks||[]),...matches,...catalog]).map((t,i)=>{
        // The former artist and search lists can reuse each other's identifiers.
        const id=(t.songid||'')+'-'+i;
        return {...t, uid:'artist-'+name+'-'+t.source+'-'+id, displayIndex:i,
                cover:t.cover||t.pic||''};
      });
    }
    function updateArtistPlaylist(pl, tracks){
      pl.tracks=tracks;
      pl.count=tracks.length;
      pl.desc='按歌手名生成，共 '+tracks.length+' 首。';
      pl.cover=tracks[0].cover||'';
      pl._local=true;
    }
    async function buildArtistPlaylist(){
      const input=$('search-input');
      const name=input?input.value.trim():'';
      if(!name){showToast('先在搜索框输入歌手名');if(input)input.focus();return;}
      const button=$('artist-build-btn');
      if(button.disabled)return;
      button.disabled=true;
      const status=$('search-status');
      const barText='正在从多个音源查找「'+name+'」的歌曲⋯⋯';
      if(status)status.textContent=barText;
      showToast(barText);
      try{
        const id='artist-'+name;
        const existing=favPlaylists.find(p=>p.id===id&&p.source==='netease');
        const tracks=await collectArtistTracks(name,existing&&existing.tracks);
        if(!tracks.length){
          showToast('没抓到「'+name+'」的歌曲，换个写法试一次');
          if(status)status.textContent='未找到该歌手的歌曲';
          return;
        }
        const pl=existing||{id,name:name+' · 全部歌曲',source:'netease'};
        updateArtistPlaylist(pl,tracks);
        if(!existing)favPlaylists.push(pl);
        saveFavPlaylists();
        detailFrom='favorites';
        openLocalPlaylist(pl);
        if(status)status.textContent='已生成歌单：'+pl.name+'（'+tracks.length+' 首）';
        showToast((existing?'已更新收藏歌单：':'已生成并收藏：')+pl.name);
      }catch(e){
        console.error('buildArtistPlaylist failed',e);
        showToast('抓取失败，请稍后重试');
      }finally{
        button.disabled=false;
      }
    }
    let activeDeepSearch=null;
    function deepSearch(silent){
      const input=$('search-input');
      const kw=silent?state.searchKeyword:input?.value.trim();
      if(!kw){if(!silent)showToast('先输入关键词');return;}
      if(!silent)switchView('search','list');
      if(state.searchKeyword!==kw){
        if(silent)return;
        searchRequest?.abort();
        searchRequest=null;
        state.searchInProgress=false;
        state.searchKeyword=kw;
        state.searchResults=[];
        state.trackMap=new Map();
        state.noMoreResults=false;
        renderMiniSearchList();
        if(dom.searchCount)dom.searchCount.textContent='0';
      }
      const results=state.searchResults;
      if(activeDeepSearch&&activeDeepSearch.results===results)return activeDeepSearch.promise;
      const search={name:kw,results};
      search.promise=addDeepSearchResults(kw,results,silent).finally(()=>{
        if(activeDeepSearch===search)activeDeepSearch=null;
      });
      activeDeepSearch=search;
      return search.promise;
    }
    async function addDeepSearchResults(kw,results,silent){
      const status=$('search-status');
      if(!silent){
        updateSearchSummary('正在多源补搜');
        showToast('多源补搜中，约需 20 秒');
      }else if(status){
        updateSearchSummary('正在补充其他音源');
      }
      try{
        const res=await fetch('/api/deepsearch?kw='+encodeURIComponent(kw)+'&sources=qq,kuwo,migu,qianqian&size=8',
          {signal:searchRequest?AbortSignal.any([searchRequest.signal,AbortSignal.timeout(26000)]):AbortSignal.timeout(26000)});
        const data=await res.json();
        if(results!==state.searchResults)return;
        if(!data.ok||!data.items||!data.items.length){
          updateSearchSummary(data.ok?'补搜没有新结果':'补搜音源暂不可用');
          return;
        }
        const start=state.searchResults.length;
        data.items.forEach((t,i)=>{
          const tr=apiToLegacy(t,'deep-'+kw+'-'+start,i+start);
          tr.keyword=kw;
          state.searchResults.push(tr);
          state.trackMap.set(tr.uid,tr);
        });
        renderMiniSearchList();
        const total=getInterleavedSearchList().length;
        if(dom.searchCount)dom.searchCount.textContent=String(total);
        updateSearchSummary('补搜完成');
        if(!silent)showToast('已补充 '+data.items.length+' 首（来自 QQ / 酷我 / 咪咕 / 千千）');

      }catch(e){
        console.error('deepSearch failed',e);
        if(results===state.searchResults)updateSearchSummary('补搜失败，请重试');
      }
    }
    // 搜索结果偏少时自动补一轮其他音源，不用手动点
    function maybeAutoDeepSearch(){
      if(getInterleavedSearchList().length<35)void deepSearch(true);
    }
    function detectSource(raw){
      const v=String(raw||'');
      if(/kuwo/i.test(v))return 'kuwo';
      if(/qq\.com|y\.qq|tencent/i.test(v))return 'qq';
      return 'netease';
    }
    function focusImport(){
      const el=$('playlist-url-input'); if(el){el.focus();el.select();}

    }
    function buildTracks(items, source, prefix){
      return (items||[]).map((it,i)=>{
        const audioUrl=it.audioUrl||('https://api.qijieya.cn/meting/?server='+source+'&type=url&id='+encodeURIComponent(it.songid||''));
        const pic=it.pic||('https://api.qijieya.cn/meting/?server='+source+'&type=pic&id='+encodeURIComponent(it.songid||''));
        return {
          uid:prefix+'-'+i, source:source, songid:it.songid,
          title:it.title||it.name||'', artist:it.artist||'', album:it.album||'',
          audioUrl:audioUrl,
          lrcUrl:'https://api.qijieya.cn/meting/?server='+source+'&type=lrc&id='+encodeURIComponent(it.songid||''),
          pic:pic, playFailures:it.playFailures||0, displayIndex:i, keyword:'', detailsLoaded:true, qualityLabel:''
        };
      });
    }
    function showPlaylistDetail(name, desc, cover, tracks, pl, keepScroll=false){
      switchView('detail',detailFrom==='favorites'?'fav':'discover');
      const backLabel=$('pl-back');
      if(backLabel)backLabel.textContent=detailFrom==='favorites'?'‹ 返回我的收藏':
        detailFrom==='userlist'?'‹ 返回我的歌单':'‹ 返回推荐歌单';
      const head=$('pl-detail-head');
      // 标题行：标题 + 共 N 首（紧跟标题）+ 下载整单（贴最右）
      // 下面一行：播放歌单 + 收藏歌单
      const infoHtml='<div class="pl-detail-info">'+
        '<div class="pl-title-row"><h2></h2><span class="detail-count"></span></div>'+
        '<p></p>'+
        '<div class="pl-detail-actions"></div>'+
        '</div>';
      if(cover){
        head.innerHTML='<img class="pl-detail-cover" alt="" />'+infoHtml;
        const ci=head.querySelector('img');
        ci.src=cover;
        ci.onerror=()=>{ci.style.display='none';};
      }else{
        // 没有封面时用渐变块代替，避免破图和空白
        head.innerHTML='<div class="pl-detail-cover pl-detail-ph"></div>'+infoHtml;
        const ph=head.querySelector('.pl-detail-ph');
        if(ph)ph.textContent=(name||'').slice(0,4);
      }
      head.querySelector('h2').textContent=name||'';
      head.querySelector('p').textContent=desc||'';
      const titleRow=head.querySelector('.pl-title-row');
      const actions=head.querySelector('.pl-detail-actions');
      const countEl=head.querySelector('.detail-count');
      if(countEl)countEl.textContent='共 '+((tracks||[]).length)+' 首';
      if((tracks||[]).length&&titleRow){
        const dl=document.createElement('button');
        dl.className='detail-act detail-dl-btn';
        dl.type='button';
        dl.textContent='⬇ 下载整单（'+tracks.length+'）';
        dl.title='批量下载到设置页指定的目录';
        dl.addEventListener('click',()=>downloadBatch(tracks));
        titleRow.appendChild(dl);
      }
      if((tracks||[]).length&&actions){
        const playBtn=document.createElement('button');
        playBtn.className='detail-act detail-play';
        playBtn.type='button';
        playBtn.textContent='▶ 播放歌单';
        playBtn.title='从第一首开始播放整张歌单';
        playBtn.addEventListener('click',()=>{
          playTrack(tracks[0],{type:'detail',index:0,playlistId:null,tracks,playlist:pl});
          showToast('开始播放：'+(name||'')+'，共 '+tracks.length+' 首');
        });
        actions.appendChild(playBtn);
      }
      if(pl&&!pl._local&&actions){
        const favBtn=document.createElement('button');
        favBtn.className='detail-act detail-fav-btn';
        favBtn.type='button';
        const sync=()=>{
          favBtn.textContent=(isFavPlaylist(pl)?'♥ 已收藏歌单':'♡ 收藏歌单');
          favBtn.classList.toggle('on',isFavPlaylist(pl));
        };
        sync();
        favBtn.addEventListener('click',()=>{toggleFavPlaylist(pl);sync();});
        actions.appendChild(favBtn);
      }
      // 收藏时要把曲目一起存下来，否则下次点开只剩一个假 ID 会加载失败
      if(pl&&(!pl.tracks||!pl.tracks.length)&&tracks&&tracks.length)pl.tracks=tracks;
      curPlaylistObj=pl||null;
      const list=$('detail-track-list');
      curPlaylistTracks=tracks;
      renderTrackList(list,tracks,(i)=>{
        playTrack(tracks[i],{type:'detail',index:i,playlistId:null,tracks,playlist:pl});
      });
      // 进歌单只查看，不自动播放；播放交给头部「▶ 播放歌单」按钮
      const detailView=$('view-detail');
      if(detailView&&!keepScroll){
        detailView.style.overflowAnchor='none';
        setTimeout(()=>{detailView.scrollTop=0;},120);
        setTimeout(()=>{detailView.scrollTop=0;},600);
      }
    }
    function openLocalPlaylist(p){
      const tracks=String(p.id).startsWith('artist-')?
        p.tracks.map(t=>({...t,cover:t.cover||t.pic||''})):
        buildTracks(p.tracks,p.source||'netease','local-'+p.id);
      showPlaylistDetail(p.name,p.desc,p.cover,tracks,p);
    }
    async function openPlaylist(pid, source){
      showPlaylistDetail('正在加载⋯⋯','','',[]);
      try{
        const res=await fetch('/api/detail?server='+(source||'netease')+'&id='+encodeURIComponent(pid));
        const data=await res.json();
        if(!data.ok||!data.detail)throw new Error(data.error||'empty');
        const d=data.detail;
        const tracks=buildTracks(d.tracks,source||'netease','netease-'+pid);
        const pl={id:pid,name:d.name||('歌单 '+pid),desc:d.description||'',cover:d.cover||'',
                  count:tracks.length,source:source||'netease'};
        showPlaylistDetail(pl.name,pl.desc,pl.cover,tracks,pl);
      }catch(e){
        console.error('openPlaylist failed',e);
        showPlaylistDetail('歌单加载失败','请稍后重试。','',[]);
      }
    }
    function setupHomeNav(){
      setupLayout();
      movePlaymodeToPlayer();
      cleanupHomePlatforms();
      applySourceDefaults();
      mountSearchStatus();
      loadUserLists();
      setupDownloadSettings();
      loadFavPlaylists();
      switchView('home','discover');
      document.querySelectorAll('.nc-nav-item').forEach(el=>{
        el.addEventListener('click',()=>{
          const nav=el.dataset.nav;
          if(nav==='discover'){switchView('home','discover');loadHomePlaylists();return;}
          if(nav==='fav'){openMusic(musicTab);return;}
          switchView('search',nav);
          const tabEl=document.querySelector('.playlist-tab[data-tab="results"]');
          if(tabEl)tabEl.click();
        });
      });
      document.querySelectorAll('.pl-switch button[data-plat]').forEach(btn=>{
        btn.addEventListener('click',()=>{
          curPlatform=btn.dataset.plat;
          document.querySelectorAll('.pl-switch button[data-plat]').forEach(b=>b.classList.toggle('active',b===btn));
          loadHomePlaylists();
        });
      });
      const refresh=$('pl-refresh');
      if(refresh)refresh.addEventListener('click',()=>{
        homeOffset=(homeOffset+12)%48;
        loadHomePlaylists();
      });
      const back=$('pl-back');
      if(back)back.addEventListener('click',()=>{
        if(detailFrom==='favorites')openMusic('playlists');
        else if(detailFrom==='userlist')openMusic('user');
        else{switchView('home','discover');loadHomePlaylists();}
      });
      const newUl=$('new-userlist-btn');
      if(newUl)newUl.addEventListener('click',()=>newUserList());
      applyPrefs();
      hookPrefsSave();
      wrapInterleave();
      hookPrefetch();
      installIcons();
      // 导入歌单独立成页；左侧按钮和收藏页按钮都跳进去
      const openImport=()=>{switchView('import','');focusImport();};
      const favImport=$('fav-import-btn');
      if(favImport)favImport.addEventListener('click',openImport);
      const sideImport=$('import-playlist-btn');
      if(sideImport)sideImport.addEventListener('click',e=>{e.stopImmediatePropagation();openImport();},true);
      // 歌单收藏由卡片和详情页负责。
      // 快捷键说明改成设置页
      const settingsBtn=$('shortcut-toggle-btn');
      if(settingsBtn)settingsBtn.addEventListener('click',e=>{
        e.stopImmediatePropagation();
        switchView('settings','');
      },true);
      // 顶部按钮改成「导入歌单」：解析后直接加入收藏
      const loadBtn=$('playlist-load-btn');
      if(loadBtn){
        loadBtn.textContent='预览歌单';
        loadBtn.addEventListener('click',e=>{e.stopImmediatePropagation();importPlaylist();},true);
      }
      const urlInput=$('playlist-url-input');
      if(urlInput){
        urlInput.placeholder='粘贴网易云 / QQ / 酷我歌单链接或 ID，回车导入收藏';
        urlInput.addEventListener('keydown',e=>{
          if(e.key==='Enter'){e.stopImmediatePropagation();importPlaylist();}
        },true);
      }
      const hot=$('hot-chart-btn');
      if(hot)hot.addEventListener('click',e=>{e.stopImmediatePropagation();void quickImport('3778678','netease','热歌榜',false,true);},true);
      // 顶部搜索框是全局入口：在首页/详情页触发搜索时自动切到搜索视图
      const sb=$('search-btn');
      if(sb)sb.addEventListener('click',()=>switchView('search','list'),true);
      // 搜索行补两个入口：歌手建歌单、多源补搜
      const searchRow=$('search-actions');
      searchRow.append($('load-more-btn'));
      $('view-search').addEventListener('scroll',event=>{
        const view=event.currentTarget;
        if(view.scrollHeight-view.scrollTop<=view.clientHeight+12)requestMoreResults();
      });
      if(searchRow){
        const artistBtn=document.createElement('button');
        artistBtn.className='nc-btn';
        artistBtn.id='artist-build-btn';
        artistBtn.textContent='歌手建歌单';
        artistBtn.title='把搜索框里的歌手名抓成一张歌单并收藏';
        artistBtn.addEventListener('click',e=>{e.stopImmediatePropagation();buildArtistPlaylist();},true);
        const deepBtn=document.createElement('button');
        deepBtn.className='nc-btn';
        deepBtn.id='deep-search-btn';
        deepBtn.textContent='多源补搜';
        deepBtn.title='从 QQ / 酷我 / 咪咕 / 千千 补充搜索结果（约 20 秒）';
        deepBtn.addEventListener('click',e=>{e.stopImmediatePropagation();deepSearch();},true);
        searchRow.appendChild(artistBtn);
        searchRow.appendChild(deepBtn);
      }
      const si=$('search-input');
      if(si)si.addEventListener('keydown',e=>{
        if(e.key==='Enter'&&!e.isComposing)switchView('search','list');
      },true);
      $('audio').addEventListener('error',()=>{
        const run=playbackRun;
        if(run?.playing&&$('audio').error)recoverPlayback(run);
      });
      loadHomePlaylists();
    }
'''

# 原页面自带的侧栏监听会和新的三视图监听打架，去掉它
OLD_NAV = "      // 侧边导航联动\n      const navEls=document.querySelectorAll('.nc-nav-item');"
NAV_END = "      const input=$('playlist-url-input');"
i, j = js.find(OLD_NAV), js.find(NAV_END)
assert 0 <= i < j, 'old nav handler not found'
js = js[:i] + '      // 侧栏联动统一由 setupHomeNav 处理\n' + js[j:]

# 旧页面的 .playlist-main 在网易云重构时已被移除，取不到会导致 setupEvents 抛异常，
# 后续收藏/下载/播放按钮全部绑定失败。这里回退到实际可滚动的列表容器。
OLD_MAIN = "dom.playlistMain=document.querySelector('.playlist-main');"
assert OLD_MAIN in js
js = js.replace(OLD_MAIN,
                "dom.playlistMain=document.querySelector('.playlist-main')||$('search-mini-list')||document.body;", 1)

# 详情页播放列表：让上一首/下一首走歌单曲目，而不是旧的搜索结果
# Route downloads through the desktop task panel.
OLD_DL = """    function handleDownloadCurrent(){
      const tr=state.currentTrack;
      if(!tr){showToast(t('toastDownloadNotReady'));return;}
      window.open(tr.audioUrl,'_blank');
    }"""
assert OLD_DL in js
NEW_DL = """    function handleDownloadCurrent(){
      const tr=state.currentTrack;
      if(!tr){showToast(t('toastDownloadNotReady'));return;}
      downloadBatch([tr]);
    }"""
js = js.replace(OLD_DL, NEW_DL, 1)

# Route startup failures and playback errors through the same recovery flow.
track_start = '      state.currentTrack=track;\n      state.playContext=context||state.playContext;'
assert track_start in js
js = js.replace('async function playTrack(track,context){', 'async function playTrack(track,context,failed){', 1)
js = js.replace(track_start, """      const run=beginPlayback(track,context||state.playContext,failed);
      track=run.track;
      state.currentTrack=track;
      state.playContext=run.context;
      $('resume-position').textContent='';
      updatePlaybackProgress();
      $('play-btn').setAttribute('aria-label','播放或暂停');
      $('play-btn').title='播放／暂停 (Space)';
      renderQueue();""", 1)
start = js.index("      try{\n        await ensureTrackDetails(track);", js.index('async function playTrack('))
end = js.index('      renderMiniSearchList();', start)
js = js[:start] + """      run.refresh=()=>{
        applyUI();
        queueFailures.delete(trackIdentity(run.original));
        renderQueue();
        state.lyricLines=track.lrc?parseLRC(track.lrc):[];
        renderLyrics();
      };
      if(!await tryPlayback(run,track,true))await recoverPlayback(run);
      if(playbackRun!==run)return;

""" + js[end:]
old_toggle = """      if(!dom.audio.src)return;
      if(state.isPlaying)dom.audio.pause();
      else dom.audio.play().catch(e=>console.error(e));"""
assert old_toggle in js
js = js.replace(old_toggle, """      if(!state.currentTrack)return;
      if(!dom.audio.paused){dom.audio.pause();return;}
      if(playbackRun?.recovering||playbackRun?.starting)return;
      if(!playbackRun||!dom.audio.src||dom.audio.error||playbackRun.exhausted){
        playTrack(state.currentTrack,state.playContext);
      }else{
        const run=playbackRun;
        dom.audio.play().catch(()=>recoverPlayback(run));
      }""", 1)

# 每源默认取 30 首（原默认 10 首，四个源去重后只剩十几首，搜歌手明显不够用）
html = html.replace(
    '<select id="limit-select"><option value="5">5</option><option value="10" selected>10</option>'
    '<option value="20">20</option><option value="30">30</option></select>',
    '<select id="limit-select"><option value="10">10</option><option value="20">20</option>'
    '<option value="30" selected>30</option><option value="50">50</option></select>', 1)
js = js.replace('perSourceLimit:10,', 'perSourceLimit:30,', 1)
js = js.replace('perSourceCurrentLimit:{netease:10, qq:10, kuwo:10, joox:10},',
                'perSourceCurrentLimit:{netease:30, qq:30, kuwo:30, joox:30},', 1)
assert 'perSourceLimit:30' in js, 'perSourceLimit 替换失败'

STORAGE_JS = r"""
    // Keep user data on disk across WebView origins and executable upgrades.
    const durableStorage = {
      values: null,
      pending: Promise.resolve(),
      request(method, payload){
        const req = new XMLHttpRequest();
        req.open(method, '/api/library', false);
        req.setRequestHeader('X-MusicSquare-Storage', '1');
        if(payload) req.setRequestHeader('Content-Type', 'application/json');
        req.send(payload ? JSON.stringify(payload) : null);
        const result = JSON.parse(req.responseText);
        if(req.status !== 200 || !result.ok) throw new Error(result.error || 'Library request failed');
        return result;
      },
      load(){
        if(this.values !== null) return;
        this.values = this.request('GET').values;
      },
      getItem(key){
        this.load();
        if(Object.prototype.hasOwnProperty.call(this.values, key)) return this.values[key];
        let legacy = null;
        try{ legacy = window.localStorage.getItem(key); }catch(e){}
        if(legacy !== null) this.setItem(key, legacy);
        return legacy;
      },
      setItem(key, value){
        try{
          this.load();
          this.request('POST', {key, value});
          this.values[key] = value;
        }catch(e){
          console.error('Library save failed', e);
          showToast('本地数据保存失败，请检查磁盘空间并重试。');
          throw e;
        }
      },
      setItemAsync(key, value){
        this.load();
        this.values[key] = value;
        this.pending = this.pending.then(async () => {
          const response = await fetch('/api/library', {
            method:'POST',
            headers:{'X-MusicSquare-Storage':'1','Content-Type':'application/json'},
            body:JSON.stringify({key,value})
          });
          const result = await response.json();
          if(!response.ok || !result.ok) throw new Error(result.error || 'Library request failed');
        }).catch(e => {
          console.error('Preference save failed',e);
        });
      }
    };
"""
# Use disk-backed storage for every existing user-data key in the desktop build.
needle = "    document.addEventListener('DOMContentLoaded',init);"
assert needle in js
js = js.replace(needle, EXTRA_JS + '\n' + needle, 1)
js = js.replace('localStorage.getItem(', 'durableStorage.getItem(')
js = js.replace('localStorage.setItem(', 'durableStorage.setItem(')
js = js.replace(needle, STORAGE_JS + '\n' + needle, 1)
js = js.replace('      setupDOM();\n', '''      setupDOM();
      try{
        durableStorage.load();
      }catch(e){
        console.error('Library load failed', e);
        showToast('本地收藏数据读取失败，请检查数据文件后重新打开播放器。');
        return;
      }
''', 1)
assert '      setupCustomFeatures();\n' in js
js = js.replace('      setupCustomFeatures();\n', '      setupCustomFeatures();\n      setupHomeNav();\n', 1)

# Embed the desktop shell and behavior in the existing standalone page.
html = html.replace('</style>', (BASE / 'desktop.css').read_text(encoding='utf-8') + '\n</style>', 1)
desktop_js = (BASE / 'desktop.js').read_text(encoding='utf-8')
start = js.index('    function getActiveList(){')
end = js.index('    function togglePlayPause(){', start)
js = js[:start] + desktop_js + '\n' + js[end:]
js = js.replace('      setupHomeNav();\n', '      setupDesktop();\n      setupHomeNav();\n', 1)

html = html.replace('<div id="view-home"', '''<div id="music-tabs" hidden aria-label="我的音乐">
      <button type="button" data-tab="tracks">收藏歌曲</button>
      <button type="button" data-tab="playlists">收藏歌单</button>
      <button type="button" data-tab="user">自建歌单</button>
    </div>
    <div id="view-home"''', 1)
html = html.replace('<div id="fav-grid" class="pl-grid"></div>', '<div id="fav-grid" class="pl-grid"></div><div id="fav-track-list" hidden></div>', 1)
html = html.replace('<div id="import-box" class="nc-box"></div>', '<div id="import-box" class="nc-box"></div><div id="import-feedback" role="status"></div>', 1)
html = html.replace('<div id="settings-box" class="nc-box"></div>', '''<div id="settings-box" class="nc-box"></div>
      <div class="nc-section-title">收藏与歌单备份</div>
      <div class="nc-box"><button id="library-export" class="desk-button">导出 JSON</button>
        <button id="library-import" class="desk-button">从 JSON 恢复</button>
        <input type="file" id="library-file" accept=".json,application/json" hidden />
        <p id="backup-feedback" role="status"></p>
      </div>''', 1)
html = html.replace('<div id="view-search" class="nc-view">', '''<div id="view-search" class="nc-view">
      <header class="desk-search-heading"><h2>搜索结果</h2><div id="search-actions"></div></header>''', 1)
pane = re.search(
    r'<div class="nc-detail-pane">\s*(?P<cover><div class="nc-cover-box">.*?</div>\s*</div>)'
    r'\s*(?P<tags><div class="track-tags">.*?</div>)'
    r'\s*(?P<lyrics><div class="lyrics-container">.*?</div></div></div>)\s*</div>', html, re.S)
assert pane
html = html[:pane.start()].rstrip() + html[pane.end():]
dock = '''<aside id="desk-panel" hidden aria-label="播放面板">
    <button type="button" id="queue-close" class="desk-button" aria-label="关闭播放面板">×</button>
    <section data-panel="queue" hidden><h2>播放队列 <small id="queue-count"></small></h2><div id="queue-items"></div></section>
    <section data-panel="downloads" hidden><h2>下载</h2><div id="download-items"></div></section>
  </aside>
'''
now_playing = '''<section id="now-playing" aria-label="正在播放" hidden>
    <header class="now-playing-header">
      <button id="now-playing-back" type="button" aria-label="收起播放页" title="收起播放页 (Esc)">
        <span class="cover-toggle-icon" aria-hidden="true"></span>
      </button>
      <div class="window-drag-space pywebview-drag-region" aria-hidden="true"></div>
    </header>
    <div class="now-playing-content">
      <div class="now-playing-album">
        <div class="now-playing-art">''' + pane['cover'] + '''</div>
        <div class="now-playing-track">
          <h1 id="now-playing-title">暂未选择歌曲</h1>
          <p id="now-playing-artist"></p>
          ''' + pane['tags'] + '''
        </div>
      </div>
      <section class="now-playing-lyrics" aria-labelledby="now-playing-lyrics-title">
        <h2 id="now-playing-lyrics-title">歌词</h2>
        ''' + pane['lyrics'] + '''
      </section>
    </div>
  </section>
'''
window_controls = '''<div class="window-controls" hidden aria-label="窗口控制">
    <button type="button" id="window-minimize" title="最小化" aria-label="最小化"></button>
    <button type="button" id="window-maximize" title="最大化" aria-label="最大化"></button>
    <button type="button" id="window-close" title="关闭" aria-label="关闭"></button>
  </div>
'''
html = html.replace('  </main>\n</div>', '  </main>\n'+dock+now_playing+window_controls+'</div>', 1)
html = html.replace('<div>搜索并播放一首歌吧</div>', '<div>暂无封面</div>', 1)

brand_image = 'data:image/png;base64,' + base64.b64encode((BASE / 'brand.png').read_bytes()).decode('ascii')
html = html.replace('</head>', f'<link rel="icon" href="{brand_image}">\n</head>', 1)
html = html.replace('<div class="nc-brand-mark" aria-hidden="true"></div>',
                    f'<img class="nc-brand-mark" src="{brand_image}" alt="">', 1)

target = BASE / 'index-final.html'
out = html + '\n<script>\n' + js + '\n</script>\n</body>\n</html>\n'
target.write_text(out, encoding='utf-8')
ids = set(re.findall(r'id="([^"]+)"', html))
need = set(re.findall(r"\$\('([^']+)'\)", js))
print('written:', target.name, len(out.encode('utf-8')), 'bytes')
print('missing ids:', sorted(need - ids))
print('search-mini-list count:', html.count('id="search-mini-list"'), '| detail list:', html.count('id="detail-track-list"'))
