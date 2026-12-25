    const homePages=new Map();
    const qqFeatured=['8740590963','7403172634'];
    let homePlatform='netease',homeRequest=0,searchType='songs',catalogRequest=0,searchCatalog=null;
    let importRequest=0,musicTab='tracks',selectingFavorites=false;
    const favoriteSelection=new Set();

    async function playlistRequest(path,params={},signal=AbortSignal.timeout(30000)){
      const response=await fetch(path+'?'+new URLSearchParams(params),{signal});
      const data=await response.json();
      if(!response.ok||!data.ok)throw new Error(data.error||'无法读取数据，请重试');
      return data;
    }
    function homePageKey(){
      return homePlatform==='qq'?'qq':'netease:'+($('playlist-category')?.value||'');
    }
    function renderHomeCards(){
      const page=homePages.get(homePageKey());
      if(!page)return;
      renderPlaylistCards($('playlist-grid'),page.items,'home');
      if(!page.items.length)$('playlist-grid').textContent=page.error||'暂无歌单。';
      const status=$('playlist-page-status');
      status.textContent=page.error||'已显示 '+page.items.length+' 张'+(page.hasMore?'':' · 已到底');
      $('playlist-more').hidden=!page.hasMore;
    }
    function mergePlaylistCards(previous,incoming){
      return [...new Map([...previous,...incoming].map(item=>[playlistKey(item),item])).values()];
    }
    async function loadHomePlaylists({append=false,refresh=false}={}){
      const key=homePageKey();
      const platform=homePlatform;
      const existing=homePages.get(key);
      const token=++homeRequest;
      if(existing&&!append&&!refresh){renderHomeCards();$('playlist-more').disabled=false;return;}
      $('playlist-page-status').textContent='正在读取歌单…';
      $('playlist-more').disabled=true;
      if(!existing){$('playlist-grid').textContent='正在读取歌单…';$('playlist-more').hidden=true;}
      try{
        let page;
        if(platform==='qq'){
          const replies=await Promise.allSettled(qqFeatured.map(async id=>{
            const data=await playlistRequest('/api/detail',{server:'qq',id,refresh:refresh?1:0});
            return detailPlaylist(data.detail,{id,source:'qq'});
          }));
          const items=replies.filter(reply=>reply.status==='fulfilled').map(reply=>reply.value);
          if(!items.length)throw new Error('QQ 音乐精选暂不可用，可以刷新重试。');
          page={items,hasMore:false,error:items.length<qqFeatured.length?'部分 QQ 音乐精选暂不可用，可以刷新重试。':''};
        }else{
          const offset=append?existing.nextOffset:0;
          page=await playlistRequest('/api/playlists',{category:$('playlist-category').value,offset,limit:12,refresh:refresh?1:0});
          if(append)page.items=mergePlaylistCards(existing.items,page.items);
        }
        if(token!==homeRequest)return;
        homePages.set(key,page);
      }catch(error){
        if(token!==homeRequest)return;
        homePages.set(key,{...existing,items:existing?.items||[],error:error.message});
      }
      $('playlist-more').disabled=false;
      renderHomeCards();
    }
    function searchKeyword(){return $('search-input').value.trim();}
    function showSearchType(type){
      searchType=type;
      const songs=type==='songs';
      for(const button of $('search-types').querySelectorAll('button')){
        button.setAttribute('aria-pressed',String(button.dataset.searchType===type));
      }
      $('search-actions').hidden=!songs;
      $('view-search').querySelector('.nc-content').hidden=!songs;
      $('view-search').querySelector('.desk-search-status').hidden=!songs;
      $('search-catalog').hidden=songs;
    }
    function renderPlaylistSearchCards(){
      if(searchType!=='playlists'||searchCatalog?.type!=='playlists')return;
      const cards=$('search-catalog-cards');
      cards.className='pl-grid';
      renderPlaylistCards(cards,searchCatalog.items,'search');
    }
    async function loadSearchCatalog(append=false){
      const query=searchKeyword();
      const type=searchType;
      const token=++catalogRequest;
      const status=$('search-catalog-status');
      const more=$('search-catalog-more');
      const cards=$('search-catalog-cards');
      more.disabled=true;
      if(!append){cards.replaceChildren();more.hidden=true;searchCatalog=null;}
      if(!query){status.textContent='输入关键词开始搜索。';return;}
      status.textContent='正在搜索…';
      try{
        if(type==='artists'){
          const data=await playlistRequest('/api/artist/candidates',{name:query});
          if(token!==catalogRequest||type!==searchType)return;
          renderArtistCandidates(cards,data.items,query,artist=>openArtistPreview(artist));
          status.textContent=data.items.length?'选择歌手，预览曲目后建立歌单。':'暂无匹配歌手，可用关键词试查。';
        }else{
          const previous=append?searchCatalog:null;
          const data=await playlistRequest('/api/playlists',{query,offset:previous?.nextOffset||0,limit:12});
          if(token!==catalogRequest||type!==searchType)return;
          searchCatalog={...data,type,items:mergePlaylistCards(previous?.items||[],data.items)};
          renderPlaylistSearchCards();
          status.textContent=data.total?'网易云 · 已显示 '+searchCatalog.items.length+' / '+data.total+' 张':'没有找到歌单。';
          more.hidden=!data.hasMore;
        }
      }catch(error){
        if(token!==catalogRequest||type!==searchType)return;
        status.textContent='搜索失败 · '+error.message;
      }finally{
        if(token===catalogRequest)more.disabled=false;
      }
    }

    function resetImport(){
      ++importRequest;
      $('import-feedback').replaceChildren();
      const numeric=/^\d+$/.test($('playlist-url-input').value.trim());
      $('import-platform-label').hidden=!numeric;
      if(!numeric)$('import-platform').value='';
    }
    async function readImportLink(raw){
      if(/^\d+$/.test(raw)){
        const source=$('import-platform').value;
        if(!source){$('import-platform').focus();throw new Error('请选择这个 ID 所属的平台。');}
        return {source,id:raw};
      }
      const link=raw.match(/https?:\/\/[^\s<>]+/i)?.[0];
      if(!link)throw new Error('请输入网易云、QQ 音乐或酷我的歌单链接。');
      return playlistRequest('/api/playlist-link',{url:link});
    }
    async function importPlaylist(){
      const token=++importRequest;
      const status=$('import-feedback');
      status.textContent='正在读取歌单…';
      try{
        const {id,source}=await readImportLink($('playlist-url-input').value.trim());
        const data=await playlistRequest('/api/detail',{server:source,id});
        if(token!==importRequest)return;
        const playlist=detailPlaylist(data.detail,{id,source});
        const preview=document.createElement('div');
        preview.className='import-preview';
        const text=document.createElement('div');
        const title=document.createElement('strong');
        title.textContent=playlist.name;
        const detail=document.createElement('p');
        detail.textContent=playlistPlatforms[source]+' · '+countForPlaylist(playlist)+
          (playlist.reportedCount>playlist.tracks.length?'（来源标注 '+playlist.reportedCount+' 首）':'');
        text.append(title,detail);
        preview.append(makeArtwork(playlist.cover,'import-artwork'),text,
          action(isFavPlaylist(playlist)?'查看收藏':'确认收藏',()=>{
            if(!isFavPlaylist(playlist)&&!commitPlaylists({[FAV_KEY]:[...favPlaylists,playlist]}))return;
            $('playlist-url-input').value='';
            resetImport();
            openMusic('playlists');
            openPlaylistCard(favPlaylists.find(entry=>playlistKey(entry)===playlistKey(playlist)),'favorites');
          },'desk-button desk-primary'));
        status.replaceChildren(preview);
      }catch(error){if(token===importRequest)status.textContent=error.message;}
    }

    function updateMusicTabs(){
      $('music-title').textContent=musicTab==='tracks'?'收藏歌曲':'收藏歌单';
      $('fav-grid').hidden=musicTab==='tracks';
      $('fav-track-list').hidden=musicTab!=='tracks';
      $('fav-import-btn').hidden=musicTab!=='playlists';
      $('favorite-select').hidden=musicTab!=='tracks'||!state.favorites.length;
      $('favorite-select').textContent=selectingFavorites?'退出多选':'多选';
      $('favorite-selection').hidden=musicTab!=='tracks'||!selectingFavorites;
    }
    function openMusic(tab){
      if(musicTab!==tab){selectingFavorites=false;favoriteSelection.clear();}
      musicTab=tab;
      switchView(tab==='user'?'userlists':'favorites','music-'+tab);
      if(tab==='user')renderUserListGrid();
      else if(tab==='tracks')renderFavoriteTracks();
      else renderFavGrid();
    }
    function favoriteSelectionChanged(){
      const count=favoriteSelection.size;
      $('favorite-selected').textContent='已选 '+count+' 首';
      $('favorite-add').disabled=!count;
      $('favorite-create').disabled=!count;
      $('favorite-clear').disabled=!count;
      $('favorite-select-all').disabled=count===state.favorites.length;
      for(const input of $('fav-track-list').querySelectorAll('input[data-track-key]')){
        input.checked=favoriteSelection.has(input.dataset.trackKey);
        input.closest('.trk-row').classList.toggle('is-selected',input.checked);
      }
    }
    function toggleFavoriteSelection(track){
      const key=trackIdentity(track);
      if(favoriteSelection.has(key))favoriteSelection.delete(key);
      else favoriteSelection.add(key);
      favoriteSelectionChanged();
    }
    function setupFavoriteCheckbox(row,indexCell,track){
      const input=document.createElement('input');
      input.type='checkbox';
      input.dataset.trackKey=trackIdentity(track);
      input.checked=favoriteSelection.has(input.dataset.trackKey);
      input.setAttribute('aria-label','选择 '+track.title);
      input.addEventListener('click',event=>event.stopPropagation());
      input.addEventListener('change',()=>toggleFavoriteSelection(track));
      row.classList.toggle('is-selected',input.checked);
      indexCell.replaceChildren(input);
    }
    function renderFavoriteTracks(){
      const valid=new Set(state.favorites.map(trackIdentity));
      for(const key of favoriteSelection){if(!valid.has(key))favoriteSelection.delete(key);}
      if(!state.favorites.length)selectingFavorites=false;
      renderTrackList($('fav-track-list'),state.favorites,index=>{
        if(selectingFavorites)toggleFavoriteSelection(state.favorites[index]);
        else playFromList('favorites',index);
      },{select:selectingFavorites});
      if(!state.favorites.length)$('fav-track-list').textContent='还没有收藏歌曲。点播放栏爱心，或在曲目菜单里收藏。';
      updateMusicTabs();
      favoriteSelectionChanged();
    }
    function selectedFavorites(){return state.favorites.filter(track=>favoriteSelection.has(trackIdentity(track)));}
    function finishFavoriteSelection(){
      selectingFavorites=false;
      favoriteSelection.clear();
      renderFavoriteTracks();
    }

    function renderArtistCandidates(container,artists,query,choose){
      container.replaceChildren();
      container.className='artist-candidates';
      for(const artist of artists){
        const row=action('',()=>choose(artist),'artist-candidate');
        row.setAttribute('aria-label','选择歌手 '+artist.name+'（网易云 '+artist.id+'）');
        const text=document.createElement('span');
        const name=document.createElement('strong');
        name.textContent=artist.name;
        const detail=document.createElement('small');
        detail.textContent=['网易云',artist.albumCount!=null?artist.albumCount+' 张专辑':'',...(artist.aliases||[])].filter(Boolean).join(' · ');
        text.append(name,detail);
        row.append(makeArtwork(artist.cover,'artist-artwork'),text);
        container.append(row);
      }
      container.append(action('按关键词「'+query+'」查找曲目',()=>choose({id:'',name:query,source:''})));
    }
    function sameArtistRecording(first,second){
      if(dedupeKey(first)!==dedupeKey(second))return false;
      if(first.duration>0&&second.duration>0)return Math.abs(first.duration-second.duration)<=3;
      const album=cleanSearchText(first.album);
      return Boolean(album&&album===cleanSearchText(second.album));
    }
    function mergeArtistTracks(existing,incoming,removed){
      const tracks=[...existing];
      const keys=new Set(tracks.map(track=>playlistTrackKey(track)));
      const excluded=new Set(removed.map(track=>track.key));
      const recordings=new Map();
      for(const track of tracks){
        const key=dedupeKey(track);
        if(!recordings.has(key))recordings.set(key,[]);
        recordings.get(key).push(track);
      }
      for(const track of incoming){
        const id=playlistTrackKey(track);
        const key=dedupeKey(track);
        if(!track.title||keys.has(id)||excluded.has(id)||removed.some(row=>sameArtistRecording(row,track)))continue;
        const versions=recordings.get(key)||[];
        if(versions.some(row=>row.source!==track.source&&sameArtistRecording(row,track)))continue;
        tracks.push(track);
        keys.add(id);
        versions.push(track);
        recordings.set(key,versions);
      }
      return tracks;
    }
    async function openArtistFromPlaylist(playlist){
      const name=playlist.artist?.name||playlist.name.replace(/\s*·\s*(全部歌曲|歌手歌单)\s*$/,'');
      if(playlist.artist?.id){openArtistPreview(playlist.artist,playlist);return;}
      const {dialog,body,summary}=showPlaylistDialog('选择歌手','正在查找「'+name+'」…');
      const candidates=document.createElement('div');
      body.append(candidates);
      try{
        const data=await playlistRequest('/api/artist/candidates',{name});
        if(!dialog.open)return;
        summary.textContent='选择对应的歌手，再补充这张歌单。';
        renderArtistCandidates(candidates,data.items,name,artist=>{dialog.close();openArtistPreview(artist,playlist);});
      }catch(error){
        if(!dialog.open)return;
        summary.textContent=error.message;
        renderArtistCandidates(candidates,[],name,artist=>{dialog.close();openArtistPreview(artist,playlist);});
      }
    }
    function openArtistPreview(artist,original=null){
      const target=original||userLists.find(playlist=>playlist.artist&&playlist.artist.id===artist.id&&
        (artist.id||cleanSearchText(playlist.artist.name)===cleanSearchText(artist.name)));
      const previous=target?.artist?.id===artist.id?target.artist:null;
      const progress={...artist,offset:previous?.offset||0,endReached:Boolean(previous?.endReached),
        failedAlbums:[...(previous?.failedAlbums||[])],searchPages:{...previous?.searchPages},
        searchEnds:{...previous?.searchEnds},searchSignatures:{...previous?.searchSignatures}};
      const key=target?playlistKey(target):'';
      const removed=playlistEdits[key]||[];
      let known=target?normalizePlaylistTracks(target):[];
      let working=false,paused=false;
      const controller=new AbortController();
      const {dialog,body,footer,summary}=showPlaylistDialog(artist.name+' · 歌手歌单','');
      dialog.classList.add('artist-preview-dialog');
      dialog.addEventListener('close',()=>controller.abort(),{once:true});
      const details=document.createElement('p');
      details.className='artist-preview-status';
      details.setAttribute('role','status');
      const preview=document.createElement('ol');
      preview.className='artist-preview-tracks';
      const tools=document.createElement('div');
      tools.className='playlist-filters';
      const message=document.createElement('p');
      message.className='artist-preview-message';
      message.setAttribute('role','status');
      const scan=action('继续扫描专辑',()=>{void scanCatalog(true);});
      const pause=action('暂停扫描',()=>{paused=true;message.textContent='当前批次完成后暂停。';});
      const retry=action('重试缺失专辑',()=>{void scanCatalog(false,true);});
      const source=document.createElement('select');
      source.setAttribute('aria-label','补充搜索平台');
      for(const [value,label] of Object.entries({netease:'网易云',qq:'QQ 音乐',joox:'JOOX',kuwo:'酷我'}))source.add(new Option(label,value));
      const supplement=action('按歌手名补查',()=>{void searchMore();});
      source.addEventListener('change',()=>renderPreview(''));
      tools.append(scan,pause,retry,source,supplement);
      const save=action(target?'保存补充结果':'保存为自建歌单',saveArtist,'desk-button desk-primary');
      body.append(details,tools,message,preview);
      footer.append(save);

      function renderPreview(status=''){
        const sourceText=Object.entries(Object.groupBy(known,track=>track.source)).map(([platform,rows])=>
          (playlistPlatforms[platform]||platform)+' '+rows.length+' 首').join('、');
        const catalog=artist.id?(progress.endReached?'专辑目录已到末页':'已查看 '+progress.offset+' 张专辑'):'';
        details.textContent=['已收录 '+known.length+' 首',sourceText,catalog,
          progress.failedAlbums.length?'有 '+progress.failedAlbums.length+' 张专辑未返回曲目':''].filter(Boolean).join(' · ');
        message.textContent=status;
        scan.hidden=!artist.id||progress.endReached;
        scan.disabled=working;
        retry.hidden=!progress.failedAlbums.length;
        retry.disabled=working;
        pause.hidden=!working||!artist.id;
        supplement.disabled=working||Boolean(progress.searchEnds[source.value]);
        supplement.textContent=progress.searchEnds[source.value]?'该源已查完':'按歌手名补查';
        source.disabled=working;
        save.disabled=!known.length&&!target;
        const rows=document.createDocumentFragment();
        for(const track of known){
          const row=document.createElement('li');
          const title=document.createElement('strong');
          title.textContent=track.title;
          const credit=document.createElement('span');
          credit.textContent=[track.artist,track.album,playlistPlatforms[track.source]||track.source].filter(Boolean).join(' · ');
          row.append(title,credit);
          rows.append(row);
        }
        const scroll=preview.scrollTop;
        preview.replaceChildren(rows);
        preview.scrollTop=scroll;
      }

      async function scanCatalog(all=false,onlyRetry=false){
        if(working)return;
        working=true;
        paused=false;
        const retryIds=onlyRetry?progress.failedAlbums.slice(0,8):[];
        renderPreview('正在读取网易云专辑…');
        try{
          do{
            const offset=progress.offset;
            const data=await playlistRequest('/api/artist/catalog',{id:artist.id,offset,retry:retryIds.join(',')},
              AbortSignal.any([controller.signal,AbortSignal.timeout(35000)]));
            if(!dialog.open)return;
            const normalized=normalizePlaylistTracks({id:'artist-'+artist.id,source:'netease',tracks:data.items});
            known=mergeArtistTracks(known,normalized,removed);
            progress.failedAlbums=[...new Set([...progress.failedAlbums.filter(id=>!retryIds.includes(id)),...data.failedAlbums])];
            if(!onlyRetry){
              progress.offset=data.nextOffset;
              progress.endReached=data.endReached;
              if(progress.offset===offset&&!data.endReached){renderPreview('目录没有返回新页，可以重试。');return;}
            }
            renderPreview(all&&!progress.endReached&&!paused?'正在读取下一批专辑…':'');
          }while(all&&!progress.endReached&&!paused);
        }catch(error){if(dialog.open)renderPreview('专辑读取失败 · '+error.message);}
        finally{
          working=false;
          if(dialog.open){const status=paused?'已暂停，可继续扫描或保存。':message.textContent;renderPreview(status);}
        }
      }

      async function searchMore(){
        if(working)return;
        const platform=source.value;
        const page=progress.searchPages[platform]||1;
        if(page>10){renderPreview('已达到该源本次搜索的页数上限。');return;}
        working=true;
        renderPreview('正在从 '+(playlistPlatforms[platform]||platform)+' 补查第 '+page+' 页…');
        try{
          const data=await playlistRequest('/api/artist/search-page',{name:artist.name,id:artist.id||'',source:platform,page},
            AbortSignal.any([controller.signal,AbortSignal.timeout(28000)]));
          if(!dialog.open)return;
          const rows=data.items.map((track,index)=>apiToLegacy(track,'artist-'+platform+'-'+page,index));
          const total=known.length;
          known=mergeArtistTracks(known,rows,removed);
          if(data.received)progress.searchPages[platform]=page+1;
          const signature=rows.map(track=>playlistTrackKey(track)).sort().join('\n');
          const repeated=Boolean(signature&&progress.searchSignatures[platform]===signature);
          progress.searchSignatures[platform]=signature;
          if(data.endReached||repeated||page>=10&&data.received)progress.searchEnds[platform]=true;
          renderPreview(repeated?'该源重复返回上一页，可切换平台继续补查。':data.endReached
            ?'该源已到末页，本页新增 '+(known.length-total)+' 首。':data.received
              ?'本页新增 '+(known.length-total)+' 首。':'该源本页没有返回结果，可重试或切换平台。');
        }catch(error){if(dialog.open)renderPreview('补查失败 · '+error.message);}
        finally{working=false;if(dialog.open)renderPreview(message.textContent);}
      }

      function saveArtist(){
        const current=target&&[...userLists,...favPlaylists].find(playlist=>playlistKey(playlist)===key);
        if(target&&!current){showToast('这张歌单已被移除');return;}
        const from=current&&isFavPlaylist(current)?'favorites':'user';
        const existing=current?.tracks||[];
        const tracks=mergeArtistTracks(normalizePlaylistTracks({...current,tracks:existing}),known,playlistEdits[key]||[]).map(playlistEntry);
        // Retain hidden entries in collected playlists so the user can restore them later.
        if(from==='favorites')tracks.push(...existing.filter(track=>!visiblePlaylistTracks(current).includes(track)));
        const playlist={...current,id:current?.id||'artist-'+crypto.randomUUID(),
          name:current?.name?.replace(/\s*·\s*全部歌曲$/,' · 歌手歌单')||artist.name+' · 歌手歌单',
          artist:{...progress},tracks,cover:artist.cover||current?.cover||known.find(track=>track.pic)?.pic||'',
          count:tracks.length,loaded:true,desc:'歌手资料：'+(artist.id?'网易云':'关键词搜索'),created:current?.created||Date.now()};
        const updates=from==='favorites'?{[FAV_KEY]:favPlaylists.map(entry=>entry===current?playlist:entry)}:
          {[USERLIST_KEY]:current?userLists.map(entry=>entry===current?playlist:entry):[...userLists,playlist]};
        if(!commitPlaylists(updates))return;
        dialog.close();
        renderFavGrid();
        renderUserListGrid();
        openPlaylistCard(playlist,from);
        showToast('已保存「'+playlist.name+'」');
      }

      renderPreview();
      if(artist.id&&!progress.offset&&!progress.endReached)void scanCatalog();
      if(!artist.id&&!known.length)void searchMore();
    }

    function setupPlaylistViews(){
      for(const button of document.querySelectorAll('[data-plat]'))button.addEventListener('click',()=>{
        homePlatform=button.dataset.plat;
        for(const platform of document.querySelectorAll('[data-plat]'))platform.setAttribute('aria-pressed',String(platform===button));
        $('playlist-category-label').hidden=homePlatform!=='netease';
        void loadHomePlaylists();
      });
      $('playlist-category').addEventListener('change',()=>{void loadHomePlaylists();});
      $('pl-refresh').addEventListener('click',()=>{void loadHomePlaylists({refresh:true});});
      $('playlist-more').addEventListener('click',()=>{void loadHomePlaylists({append:true});});
      $('pl-back').addEventListener('click',()=>{
        if(detailFrom==='user')openMusic('user');
        else if(detailFrom==='favorites')openMusic('playlists');
        else if(detailFrom==='search')switchView('search','list');
        else switchView('home','discover');
      });
      const openImport=()=>{switchView('import','');$('playlist-url-input').focus();};
      $('fav-import-btn').addEventListener('click',openImport);
      $('import-playlist-btn').addEventListener('click',event=>{event.stopImmediatePropagation();openImport();},true);
      $('playlist-load-btn').addEventListener('click',event=>{event.stopImmediatePropagation();void importPlaylist();},true);
      $('hot-chart-btn').hidden=true;
      $('playlist-url-input').addEventListener('input',resetImport);
      $('import-platform').addEventListener('change',()=>{++importRequest;$('import-feedback').replaceChildren();});
      $('playlist-url-input').addEventListener('keydown',event=>{
        if(event.key==='Enter'&&!event.isComposing){event.stopImmediatePropagation();void importPlaylist();}
      },true);
      $('new-userlist-btn').addEventListener('click',()=>newUserList());
      $('favorite-select').addEventListener('click',()=>{
        selectingFavorites=!selectingFavorites;
        favoriteSelection.clear();
        renderFavoriteTracks();
      });
      $('favorite-select-all').addEventListener('click',()=>{
        state.favorites.map(trackIdentity).forEach(key=>favoriteSelection.add(key));
        favoriteSelectionChanged();
      });
      $('favorite-clear').addEventListener('click',()=>{favoriteSelection.clear();favoriteSelectionChanged();});
      $('favorite-create').addEventListener('click',()=>newUserList(selectedFavorites(),finishFavoriteSelection));
      $('favorite-add').addEventListener('click',()=>pickPlaylistFor(selectedFavorites(),finishFavoriteSelection,false));
      for(const button of $('search-types').querySelectorAll('button'))button.addEventListener('click',()=>{
        showSearchType(button.dataset.searchType);
        if(searchType!=='songs')void loadSearchCatalog();
        else if(searchKeyword()&&searchKeyword()!==state.searchKeyword){
          state.searchKeyword=searchKeyword();
          void searchAllSources(true);
        }
      });
      const submitSearch=event=>{
        switchView('search','list');
        if(searchType!=='songs'){event.stopImmediatePropagation();void loadSearchCatalog();}
      };
      $('search-btn').addEventListener('click',submitSearch,true);
      $('search-input').addEventListener('keydown',event=>{
        if(event.key==='Enter'&&!event.isComposing)submitSearch(event);
      },true);
      $('search-catalog-more').addEventListener('click',()=>{void loadSearchCatalog(true);});
      showSearchType('songs');
    }
