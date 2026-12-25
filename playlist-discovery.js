    const homePages=new Map();
    let homePlatform='netease',homeRequest=0,homeLoadingKey=null;
    let searchType='songs',catalogRequest=0,searchCatalog=null;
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
    function homePageSize(){
      const view=$('view-home');
      const grid=$('playlist-grid');
      const style=getComputedStyle(grid);
      const tracks=style.gridTemplateColumns.split(' ');
      const columnWidth=parseFloat(tracks[0]);
      if(!columnWidth)return 12;
      const headerHeight=Math.max(0,grid.getBoundingClientRect().top-view.getBoundingClientRect().top);
      const rowHeight=columnWidth+61+parseFloat(style.rowGap);
      const rows=Math.ceil((view.clientHeight-headerHeight)/rowHeight);
      return Math.max(12,Math.min(50,tracks.length*Math.max(1,rows)));
    }
    function renderHomeCards(appendedFrom=0){
      const page=homePages.get(homePageKey());
      if(!page||homeLoadingKey===homePageKey())return;
      const grid=$('playlist-grid');
      renderPlaylistCards(grid,page.items.slice(appendedFrom),'home',appendedFrom>0);
      if(!page.items.length&&!page.error)grid.textContent='暂无歌单。';
      const status=$('playlist-page-status');
      status.textContent=page.error?'加载失败 · '+page.error+'。可点「刷新」重试。':
        page.hasMore||!page.items.length?'':'已显示 '+page.items.length+' 张歌单';
    }
    function mergePlaylistCards(previous,incoming){
      return [...new Map([...previous,...incoming].map(item=>[playlistKey(item),item])).values()];
    }
    function loadMoreHomeIfNeeded(){
      const view=$('view-home');
      const page=homePages.get(homePageKey());
      if(!view.classList.contains('active')||homeLoadingKey||!page?.hasMore||page.error)return;
      const remaining=view.scrollHeight-view.clientHeight-view.scrollTop;
      if(remaining<=(view.scrollTop>0?220:1))void loadHomePlaylists({append:true});
    }
    async function loadHomePlaylists({append=false,refresh=false}={}){
      const key=homePageKey();
      if(homeLoadingKey===key)return;
      const platform=homePlatform;
      const existing=homePages.get(key);
      const token=++homeRequest;
      const grid=$('playlist-grid');
      if(existing&&!append&&!refresh){
        homeLoadingKey=null;
        grid.setAttribute('aria-busy','false');
        renderHomeCards();
        requestAnimationFrame(loadMoreHomeIfNeeded);
        return;
      }
      homeLoadingKey=key;
      grid.setAttribute('aria-busy','true');
      $('playlist-page-status').textContent=append?'正在加载更多歌单…':'正在读取歌单…';
      if(!existing)grid.replaceChildren();
      if(!append)$('view-home').scrollTop=0;
      const previousCount=append?existing.items.length:0;
      try{
        const offset=append?existing.nextOffset:0;
        const page=await playlistRequest('/api/playlists',{server:platform,category:platform==='qq'?'':$('playlist-category').value,
          offset,limit:homePageSize(),refresh:refresh?1:0});
        if(token!==homeRequest)return;
        if(append)page.items=mergePlaylistCards(existing.items,page.items);
        if(append&&page.hasMore&&(page.items.length===previousCount||page.nextOffset<=offset)){
          throw new Error('来源暂未返回新的歌单');
        }
        homePages.set(key,page);
      }catch(error){
        if(token!==homeRequest)return;
        homePages.set(key,{...existing,items:existing?.items||[],error:error.message});
      }
      homeLoadingKey=null;
      grid.setAttribute('aria-busy','false');
      renderHomeCards(previousCount);
      requestAnimationFrame(loadMoreHomeIfNeeded);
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
      if(!query){status.textContent='';return;}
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
        detail.textContent=playlistPlatforms[source]+' · '+countForPlaylist(playlist,true);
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
        searchEnds:{...previous?.searchEnds},searchSignatures:{...previous?.searchSignatures},fullNeteaseSearch:true};
      if(!previous?.fullNeteaseSearch){
        delete progress.searchPages.netease;
        delete progress.searchEnds.netease;
        delete progress.searchSignatures.netease;
      }
      const key=target?playlistKey(target):'';
      const removed=playlistEdits[key]||[];
      let known=target?normalizePlaylistTracks(target):[];
      const albumAttempts=new Map();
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
      const scan=action('继续自动收录',()=>{void collectArtistTracks();});
      const pause=action('暂停扫描',()=>{
        paused=true;
        pause.disabled=true;
        message.textContent='当前批次完成后暂停。';
      });
      const retry=action('重试缺失专辑',()=>{void collectArtistTracks('retry');});
      const source=document.createElement('select');
      source.setAttribute('aria-label','补充搜索平台');
      for(const [value,label] of Object.entries({netease:'网易云',qq:'QQ 音乐',joox:'JOOX',kuwo:'酷我'}))source.add(new Option(label,value));
      const supplement=action('按歌手名补查',()=>{void collectArtistTracks('supplement');});
      source.addEventListener('change',()=>renderPreview(''));
      tools.append(scan,pause,retry,source,supplement);
      const save=action(target?'保存补充结果':'保存为自建歌单',saveArtist,'desk-button desk-primary');
      body.append(details,tools,message,preview);
      footer.append(save);

      function autoWorkRemaining(){
        return (artist.id&&(!progress.endReached||pendingAlbumRetries().length))||
          !progress.searchEnds.netease;
      }

      function renderPreview(status=''){
        const sourceText=Object.entries(Object.groupBy(known,track=>track.source)).map(([platform,rows])=>
          (playlistPlatforms[platform]||platform)+' '+rows.length+' 首').join('、');
        const catalog=artist.id?(progress.endReached?'专辑目录已到末页':'已查看 '+progress.offset+' 张专辑'):'';
        details.textContent=['已收录 '+known.length+' 首',sourceText,catalog,
          progress.failedAlbums.length?'有 '+progress.failedAlbums.length+' 张专辑未返回曲目':''].filter(Boolean).join(' · ');
        message.textContent=status;
        scan.hidden=working||!autoWorkRemaining();
        retry.hidden=!progress.failedAlbums.length;
        retry.disabled=working;
        pause.hidden=!working;
        pause.disabled=paused;
        supplement.disabled=working||Boolean(progress.searchEnds[source.value]);
        supplement.textContent=progress.searchEnds[source.value]?'该源已查完':'按歌手名补查';
        source.disabled=working;
        save.disabled=!known.length&&!target;
        const rows=document.createDocumentFragment();
        for(const [index,track] of known.entries()){
          const row=document.createElement('li');
          const number=document.createElement('span');
          number.className='artist-preview-track-number';
          number.setAttribute('aria-hidden','true');
          number.textContent=(index+1)+'.';
          const content=document.createElement('div');
          content.className='artist-preview-track-content';
          const title=document.createElement('strong');
          title.textContent=track.title;
          const credit=document.createElement('span');
          credit.textContent=[track.artist,track.album,playlistPlatforms[track.source]||track.source].filter(Boolean).join(' · ');
          content.append(title,credit);
          row.append(number,content);
          rows.append(row);
        }
        const scroll=preview.scrollTop;
        preview.replaceChildren(rows);
        preview.scrollTop=scroll;
      }

      const canContinue=()=>dialog.open&&!paused;

      function pendingAlbumRetries(){
        return progress.failedAlbums.filter(id=>(albumAttempts.get(id)||0)<6);
      }

      async function readArtistPage(path,params,timeout){
        const attempts=params.source&&params.source!=='netease'?1:3;
        for(let attempt=1;;attempt++){
          try{
            const data=await playlistRequest(path,params,AbortSignal.any([controller.signal,AbortSignal.timeout(timeout)]));
            if(params.source==='netease'&&!data.received&&!data.endReached)throw new Error('该源本页暂未返回结果');
            return data;
          }catch(error){
            if(attempt>=attempts||!canContinue())throw error;
            await new Promise(resolve=>setTimeout(resolve,500*attempt));
            if(!canContinue())throw error;
          }
        }
      }

      async function readCatalogBatch(retryIds=[]){
        const offset=progress.offset;
        const data=await readArtistPage('/api/artist/catalog',{id:artist.id,offset,retry:retryIds.join(',')},35000);
        if(!dialog.open)return;
        const normalized=normalizePlaylistTracks({id:'artist-'+artist.id,source:'netease',tracks:data.items});
        known=mergeArtistTracks(known,normalized,removed);
        progress.failedAlbums=[...new Set([...progress.failedAlbums.filter(id=>!retryIds.includes(id)),...data.failedAlbums])];
        if(retryIds.length){
          for(const id of retryIds)albumAttempts.set(id,(albumAttempts.get(id)||0)+1);
        }else{
          if(data.nextOffset<=offset&&!data.endReached)throw new Error('目录没有返回新页');
          progress.offset=data.nextOffset;
          progress.endReached=data.endReached;
        }
      }

      async function retryMissingAlbums(){
        let delay=500;
        for(let ids=pendingAlbumRetries();canContinue()&&ids.length;ids=pendingAlbumRetries()){
          for(let start=0;canContinue()&&start<ids.length;start+=8){
            renderPreview('正在重试缺失专辑 · 尚有 '+progress.failedAlbums.length+' 张…');
            await readCatalogBatch(ids.slice(start,start+8));
          }
          if(canContinue()&&pendingAlbumRetries().length){
            await new Promise(resolve=>setTimeout(resolve,delay));
            delay=Math.min(delay*2,2000);
          }
        }
      }

      async function searchArtistPages(platform){
        const signatures=new Set([progress.searchSignatures[platform]]);
        while(canContinue()&&!progress.searchEnds[platform]){
          const page=progress.searchPages[platform]||1;
          renderPreview('正在从 '+(playlistPlatforms[platform]||platform)+' 补查第 '+page+' 页…');
          const data=await readArtistPage('/api/artist/search-page',{name:artist.name,id:artist.id||'',source:platform,page},28000);
          if(!dialog.open)return;
          if(!data.received&&!data.endReached)throw new Error('该源本页暂未返回结果');
          const rows=data.items.map((track,index)=>apiToLegacy(track,'artist-'+platform+'-'+page,index));
          known=mergeArtistTracks(known,rows,removed);
          const signature=data.pageSignature||rows.map(track=>playlistTrackKey(track)).sort().join('\n');
          if(data.received)progress.searchPages[platform]=page+1;
          progress.searchEnds[platform]=data.endReached||Boolean(signature&&signatures.has(signature))||
            (platform!=='netease'&&page>=10);
          if(signature){
            signatures.add(signature);
            progress.searchSignatures[platform]=signature;
          }
        }
      }

      async function collectArtistTracks(mode='auto'){
        if(working)return;
        const platform=source.value;
        working=true;
        paused=false;
        const issues=[];
        try{
          if(mode==='auto'&&artist.id){
            try{
              while(canContinue()&&!progress.endReached){
                renderPreview('正在扫描网易云专辑…');
                await readCatalogBatch();
              }
            }catch(error){issues.push('专辑扫描中断 · '+error.message);}
          }
          if(mode!=='supplement'&&artist.id){
            try{
              if(mode==='retry')albumAttempts.clear();
              await retryMissingAlbums();
            }catch(error){issues.push('专辑重试中断 · '+error.message);}
          }
          if(mode!=='retry'&&canContinue()){
            try{await searchArtistPages(mode==='auto'?'netease':platform);}
            catch(error){issues.push('歌手名补查中断 · '+error.message);}
          }
        }finally{
          working=false;
          if(dialog.open){
            const status=paused?'已暂停，可继续收录或保存。':issues.join('；');
            renderPreview(status||(mode==='auto'?'本次自动收录完成。':''));
          }
        }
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
      if(autoWorkRemaining())void collectArtistTracks();
    }

    function setupPlaylistViews(){
      for(const button of document.querySelectorAll('[data-plat]'))button.addEventListener('click',()=>{
        if(homePlatform===button.dataset.plat)return;
        homePlatform=button.dataset.plat;
        $('view-home').scrollTop=0;
        for(const platform of document.querySelectorAll('[data-plat]'))platform.setAttribute('aria-pressed',String(platform===button));
        $('playlist-category-label').hidden=homePlatform!=='netease';
        void loadHomePlaylists();
      });
      $('playlist-category').addEventListener('change',()=>{
        $('view-home').scrollTop=0;
        void loadHomePlaylists();
      });
      $('pl-refresh').addEventListener('click',()=>{void loadHomePlaylists({refresh:true});});
      const home=$('view-home');
      home.addEventListener('scroll',loadMoreHomeIfNeeded,{passive:true});
      new ResizeObserver(loadMoreHomeIfNeeded).observe(home);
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
