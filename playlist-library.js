    const FAV_KEY='music-player-favorite-playlists-v1';
    const USERLIST_KEY='music-player-userlists-v1';
    const PLAYLIST_EDITS_KEY='music-player-playlist-edits-v1';
    const playlistPlatforms={netease:'网易云',qq:'QQ 音乐',kuwo:'酷我'};
    let favPlaylists=[], userLists=[], playlistEdits={};
    let currentPlaylist=null, detailFrom='home', detailRequest=0;

    function loadFavPlaylists(){
      favPlaylists=JSON.parse(durableStorage.getItem(FAV_KEY)||'[]');
    }
    function loadUserLists(){
      userLists=JSON.parse(durableStorage.getItem(USERLIST_KEY)||'[]');
    }
    function loadPlaylistEdits(){
      playlistEdits=JSON.parse(durableStorage.getItem(PLAYLIST_EDITS_KEY)||'{}');
    }
    function commitPlaylists(updates){
      try{
        durableStorage.setItems(Object.fromEntries(Object.entries(updates).map(([key,value])=>[key,JSON.stringify(value)])));
      }catch(error){return false;}
      if(FAV_KEY in updates)favPlaylists=updates[FAV_KEY];
      if(USERLIST_KEY in updates)userLists=updates[USERLIST_KEY];
      if(PLAYLIST_EDITS_KEY in updates)playlistEdits=updates[PLAYLIST_EDITS_KEY];
      return true;
    }
    function playlistKey(playlist){
      return (playlist.source||'local')+':'+playlist.id;
    }
    function playlistTrackKey(track,source){
      const id=track.songid||track.songMid||track.id;
      return JSON.stringify([track.source||source||'netease',...(id?[String(id)]:[
        track.title||track.name||'',track.artist||'',track.album||''
      ])]);
    }
    function playlistOrigin(playlist,track){
      return {playlist:playlistKey(playlist),name:playlist.name,track:playlistTrackKey(track,playlist.source)};
    }
    function restoreLegacyPlaylistOrigins(tracks){
      if(tracks.length<2||tracks.some(track=>track.playlistOrigin))return false;
      // Older playlist playback generated a playlist-specific UID. Only migrate
      // a queue when every row still matches one unambiguous saved playlist.
      const matches=favPlaylists.filter(playlist=>{
        const keys=new Set((playlist.tracks||[]).map(track=>playlistTrackKey(track,playlist.source)));
        const prefixes=isArtistPlaylist(playlist)?[playlist.id+'-']:['local-'+playlist.id+'-','netease-'+playlist.id+'-'];
        return tracks.every(track=>prefixes.some(prefix=>track.uid?.startsWith(prefix))&&
          keys.has(playlistTrackKey(track,playlist.source)));
      });
      if(matches.length!==1)return false;
      for(const track of tracks)track.playlistOrigin=playlistOrigin(matches[0],track);
      return true;
    }
    function isArtistPlaylist(playlist){
      return Boolean(playlist.artist)||String(playlist.id).startsWith('artist-');
    }
    function visiblePlaylistTracks(playlist){
      const removed=new Set((playlistEdits[playlistKey(playlist)]||[]).map(entry=>entry.key));
      return (playlist.tracks||[]).filter(track=>!removed.has(playlistTrackKey(track,playlist.source)));
    }
    function isFavPlaylist(playlist){
      return favPlaylists.some(entry=>playlistKey(entry)===playlistKey(playlist));
    }
    function toggleFavPlaylist(playlist){
      const matches=entry=>playlistKey(entry)===playlistKey(playlist);
      if(!commitPlaylists({[FAV_KEY]:isFavPlaylist(playlist)?favPlaylists.filter(entry=>!matches(entry)):
        [...favPlaylists,{...playlist}]}))return;
      refreshPlaylistViews();
    }
    function countForPlaylist(playlist,detail=false){
      const loaded=playlist.tracks?.length||0;
      const removed=(playlistEdits[playlistKey(playlist)]||[]).length;
      const visible=visiblePlaylistTracks(playlist).length;
      if(playlist.reportedCount>loaded&&(playlist.loaded||loaded)){
        const total=Math.max(visible,playlist.reportedCount-removed);
        return detail?'已加载 '+visible+' / '+total+' 首':total+' 首';
      }
      if(detail&&playlist.complete===false)return '已加载 '+visible+' 首';
      if(playlist.loaded||loaded||!playlist.source||playlist.source==='local'||isArtistPlaylist(playlist)){
        return visible+' 首';
      }
      return Number.isFinite(playlist.count)?Math.max(0,playlist.count-removed)+' 首':'曲目数待获取';
    }
    function makeArtwork(url,className){
      const cover=document.createElement('span');
      cover.className=className;
      cover.setAttribute('aria-hidden','true');
      const placeholder=document.createElement('span');
      placeholder.className='artwork-placeholder';
      placeholder.textContent='♪';
      cover.append(placeholder);
      if(url){
        const image=document.createElement('img');
        image.alt='';
        image.loading='lazy';
        image.addEventListener('error',()=>image.remove(),{once:true});
        image.src=url;
        cover.append(image);
      }
      return cover;
    }
    function renderPlaylistCards(grid,items,from,append=false){
      const cards=document.createDocumentFragment();
      for(const input of items){
        const saved=from==='user'?null:favPlaylists.find(entry=>playlistKey(entry)===playlistKey(input));
        const betterCount=saved&&input!==saved&&input.count>(saved.reportedCount??saved.tracks?.length??saved.count??0);
        const playlist=betterCount?{...saved,reportedCount:input.count}:saved||input;
        const card=document.createElement('article');
        card.className='pl-card';
        const target=action('',()=>openPlaylistCard(playlist,from),'playlist-card-open');
        target.setAttribute('aria-label',playlist.name);
        const artwork=visiblePlaylistTracks(playlist).find(track=>track.pic||track.cover);
        const cover=makeArtwork(playlist.cover||artwork?.pic||artwork?.cover,'pl-cover');
        const count=document.createElement('span');
        count.className='pl-mask';
        count.textContent=countForPlaylist(playlist);
        cover.append(count);
        const title=document.createElement('span');
        title.className='pl-name';
        title.textContent=playlist.name;
        const source=document.createElement('span');
        source.className='pl-author';
        source.textContent=isArtistPlaylist(playlist)?'歌手歌单':from==='user'?'自建歌单':playlistPlatforms[playlist.source]||playlist.source;
        target.append(cover,title,source);
        card.append(target);
        if(from==='user'){
          const menu=document.createElement('details');
          menu.className='track-menu playlist-card-menu';
          const summary=document.createElement('summary');
          summary.textContent='···';
          summary.setAttribute('aria-label',playlist.name+'的操作');
          const items=document.createElement('div');
          items.className='track-menu-items';
          items.append(action('重命名',()=>{menu.open=false;renameUserList(playlist);},'desk-menu-button'),
            action('删除歌单',()=>{menu.open=false;deleteUserList(playlist);},'desk-menu-button'));
          menu.append(summary,items);
          card.append(menu);
        }else{
          const selected=isFavPlaylist(playlist);
          const favorite=action('',()=>toggleFavPlaylist(playlist),'pl-fav');
          favorite.innerHTML=ICONS[selected?'heartOn':'heart'];
          favorite.querySelector('svg').setAttribute('aria-hidden','true');
          favorite.title=selected?'取消收藏':'收藏歌单';
          favorite.setAttribute('aria-pressed',String(selected));
          favorite.setAttribute('aria-label',(selected?'取消收藏 ':'收藏 ')+playlist.name);
          card.append(favorite);
        }
        cards.append(card);
      }
      if(append)grid.append(cards);
      else grid.replaceChildren(cards);
    }
    function renderFavGrid(){
      renderPlaylistCards($('fav-grid'),favPlaylists,'favorites');
      if(!favPlaylists.length)$('fav-grid').textContent='还没有收藏歌单。可从发现页收藏，或导入歌单。';
    }
    function renderUserListGrid(){
      renderPlaylistCards($('userlist-grid'),userLists,'user');
      if(!userLists.length)$('userlist-grid').textContent='还没有自建歌单。';
    }
    function refreshPlaylistViews(){
      renderFavGrid();
      renderUserListGrid();
      renderHomeCards();
      renderPlaylistSearchCards();
      if(!currentPlaylist)return;
      const updated=[...userLists,...favPlaylists].find(entry=>playlistKey(entry)===playlistKey(currentPlaylist));
      showPlaylistDetail(updated&&(detailFrom==='user'||updated.loaded||updated.tracks?.length)?updated:currentPlaylist,true);
    }
    function showPlaylistDialog(title,description='',confirmLabel='',onConfirm=null,initialName=null,danger=false){
      document.querySelector('dialog.playlist-dialog')?.close();
      const dialog=document.createElement('dialog');
      dialog.className='playlist-dialog';
      dialog.setAttribute('aria-labelledby','playlist-dialog-title');
      const heading=document.createElement('h2');
      heading.id='playlist-dialog-title';
      heading.textContent=title;
      const body=document.createElement('div');
      body.className='playlist-dialog-body';
      const summary=document.createElement('p');
      summary.textContent=description;
      if(description)body.append(summary);
      const form=document.createElement('form');
      const input=document.createElement('input');
      if(initialName!==null){
        input.className='nc-input';
        input.placeholder='输入歌单名称';
        input.setAttribute('aria-label','歌单名称');
        input.required=true;
        input.maxLength=80;
        input.value=initialName;
        input.addEventListener('input',()=>input.setCustomValidity(''));
        body.append(input);
      }
      const footer=document.createElement('div');
      footer.className='playlist-dialog-actions';
      footer.append(action(onConfirm?'取消':'关闭',()=>dialog.close()));
      if(onConfirm){
        const confirm=document.createElement('button');
        confirm.type='submit';
        confirm.className='desk-button '+(danger?'desk-danger':'desk-primary');
        confirm.textContent=confirmLabel;
        footer.append(confirm);
        form.addEventListener('submit',event=>{
          event.preventDefault();
          const value=input.value.trim();
          if(initialName!==null&&!value){input.setCustomValidity('请输入歌单名称');input.reportValidity();return;}
          if(onConfirm(value)!==false)dialog.close();
        });
      }
      form.append(heading,body,footer);
      dialog.append(form);
      dialog.addEventListener('close',()=>dialog.remove(),{once:true});
      document.body.append(dialog);
      dialog.showModal();
      if(initialName!==null){input.focus();input.select();}
      return {dialog,body,footer,summary};
    }
    function playlistEntry(track){
      const copy=serializePlaybackTrack(track);
      delete copy.playlistOrigin;
      return copy;
    }
    function newUserList(tracks=[],onCreated=null){
      const entries=tracks.map(playlistEntry);
      showPlaylistDialog('新建歌单',entries.length?'加入已选的 '+entries.length+' 首歌曲。':'','创建',name=>{
        const playlist={id:'ul-'+crypto.randomUUID(),name,tracks:entries,created:Date.now()};
        if(!commitPlaylists({[USERLIST_KEY]:[...userLists,playlist]}))return false;
        renderUserListGrid();
        onCreated?.(playlist);
        openPlaylistCard(playlist,'user');
      },'');
    }
    function renameUserList(playlist){
      showPlaylistDialog('重命名歌单','','保存',name=>{
        const updated=userLists.map(entry=>entry.id===playlist.id?{...entry,name}:entry);
        if(!commitPlaylists({[USERLIST_KEY]:updated}))return false;
        refreshPlaylistViews();
      },playlist.name);
    }
    function deleteUserList(playlist){
      const count=visiblePlaylistTracks(playlist).length;
      showPlaylistDialog('删除歌单','删除「'+playlist.name+'」及其中的 '+count+' 首曲目条目？','删除歌单',()=>{
        const edits={...playlistEdits};
        delete edits[playlistKey(playlist)];
        if(!commitPlaylists({[USERLIST_KEY]:userLists.filter(entry=>entry.id!==playlist.id),[PLAYLIST_EDITS_KEY]:edits}))return false;
        if(currentPlaylist?.id===playlist.id)openMusic('user');
        else renderUserListGrid();
        showToast('已删除「'+playlist.name+'」');
      },null,true);
    }
    function pickPlaylistFor(selection,onAdded=null,allowNew=true){
      const tracks=Array.isArray(selection)?selection:[selection];
      if(!tracks.length)return;
      const {dialog,body}=showPlaylistDialog('加入已有歌单','选择要加入的歌单。');
      const list=document.createElement('div');
      list.className='playlist-choice-list';
      for(const entry of userLists){
        list.append(action(entry.name+' · '+countForPlaylist(entry),()=>{
          const playlist=userLists.find(item=>item.id===entry.id);
          if(!playlist)return;
          const existing=new Set((playlist.tracks||[]).map(track=>playlistTrackKey(track)));
          const added=[];
          for(const track of tracks){
            const key=playlistTrackKey(track);
            if(existing.has(key))continue;
            existing.add(key);
            added.push(playlistEntry(track));
          }
          const addedKeys=new Set(added.map(track=>playlistTrackKey(track)));
          const key=playlistKey(playlist);
          const edits={...playlistEdits,[key]:(playlistEdits[key]||[]).filter(removed=>!addedKeys.has(removed.key))};
          const update={...playlist,tracks:[...(playlist.tracks||[]),...added]};
          if(!commitPlaylists({[USERLIST_KEY]:userLists.map(item=>item===playlist?update:item),[PLAYLIST_EDITS_KEY]:edits}))return;
          refreshPlaylistViews();
          dialog.close();
          onAdded?.();
          showToast('「'+playlist.name+'」已加入 '+added.length+' 首，跳过 '+(tracks.length-added.length)+' 首重复曲目');
        }));
      }
      if(!userLists.length)list.textContent='还没有自建歌单。';
      if(allowNew)list.append(action('＋ 新建歌单',()=>{dialog.close();newUserList(tracks,onAdded);},'desk-button desk-primary'));
      body.append(list);
    }

    function planPlaylistRemoval(origin,track){
      const {playlist:key,track:trackKey}=origin;
      const local=userLists.find(entry=>playlistKey(entry)===key);
      const removed=[];
      const updates={};
      if(local){
        const tracks=(local.tracks||[]).filter((entry,index)=>{
          if(playlistTrackKey(entry,local.source)!==trackKey)return true;
          removed.push({entry,index});
          return false;
        });
        if(!removed.length)return null;
        updates[USERLIST_KEY]=userLists.map(entry=>entry===local?{...entry,tracks}:entry);
      }else if(key.startsWith('local:'))return null;
      const record={key:trackKey,title:track.title||track.name||'未知歌曲',
        artist:track.artist||'',duration:track.duration||0,album:track.album||'',
        entries:local?removed:undefined};
      const records=playlistEdits[key]||[];
      if(!records.some(entry=>entry.key===trackKey)){
        updates[PLAYLIST_EDITS_KEY]={...playlistEdits,[key]:[...records,record]};
      }
      return {updates,name:local?.name||favPlaylists.find(entry=>playlistKey(entry)===key)?.name||origin.name,
        undo(){
          const undoUpdates={};
          if(updates[PLAYLIST_EDITS_KEY]){
            undoUpdates[PLAYLIST_EDITS_KEY]={...playlistEdits,[key]:(playlistEdits[key]||[]).filter(entry=>entry.key!==trackKey)};
          }
          const current=userLists.find(entry=>playlistKey(entry)===key);
          if(current&&removed.length&&!(current.tracks||[]).some(entry=>playlistTrackKey(entry,current.source)===trackKey)){
            const tracks=[...(current.tracks||[])];
            for(const {entry,index} of removed)tracks.splice(index,0,entry);
            undoUpdates[USERLIST_KEY]=userLists.map(entry=>entry===current?{...entry,tracks}:entry);
          }
          return undoUpdates;
        }};
    }
    function removeFromPlaylist(playlist,track){
      const change=planPlaylistRemoval(playlistOrigin(playlist,track),track);
      if(!change||!commitPlaylists(change.updates))return;
      refreshPlaylistViews();
      showToast('已从「'+change.name+'」移除',()=>{
        if(commitPlaylists(change.undo())){refreshPlaylistViews();showToast('已恢复曲目');}
      });
    }
    function restorePlaylistTracks(playlist){
      const key=playlistKey(playlist);
      const records=playlistEdits[key]||[];
      const {dialog,body}=showPlaylistDialog('已移除的曲目','');
      const list=document.createElement('div');
      list.className='playlist-choice-list';
      for(const record of records){
        list.append(action('恢复 '+[record.title,record.artist].filter(Boolean).join(' · '),()=>{
          const edits={...playlistEdits,[key]:(playlistEdits[key]||[]).filter(entry=>entry.key!==record.key)};
          const updates={[PLAYLIST_EDITS_KEY]:edits};
          if(record.entries?.length){
            const current=userLists.find(entry=>playlistKey(entry)===key);
            if(current){
              const tracks=[...(current.tracks||[])];
              if(!tracks.some(entry=>playlistTrackKey(entry,current.source)===record.key)){
                for(const {entry,index} of record.entries)tracks.splice(index,0,entry);
              }
              updates[USERLIST_KEY]=userLists.map(entry=>entry===current?{...entry,tracks}:entry);
            }
          }
          if(!commitPlaylists(updates))return;
          dialog.close();
          refreshPlaylistViews();
          showToast('已恢复「'+record.title+'」');
        }));
      }
      body.append(list);
    }

    function normalizePlaylistTracks(playlist){
      return visiblePlaylistTracks(playlist).map((track,index)=>{
        const source=track.source||playlist.source||'netease';
        const songid=track.songid||track.songMid||track.id||'';
        const audioUrl=track.audioUrl||track.rawUrl||track.streamUrl||'';
        return {...track,source,songid,audioUrl,title:track.title||track.name||'',
          uid:track.uid||'playlist-'+playlistKey(playlist)+'-'+(songid||index),
          cover:track.cover||track.pic||'',displayIndex:index,
          detailsLoaded:Boolean(audioUrl),songMid:track.songMid||(source==='qq'?songid:undefined),
          lrcUrl:track.lrcUrl||(/^https?:/.test(track.lrc||'')?track.lrc:''),
          lrc:/^https?:/.test(track.lrc||'')?'':track.lrc};
      });
    }
    function showPlaylistDetail(playlist,keepScroll=false){
      const tracks=normalizePlaylistTracks(playlist);
      currentPlaylist=playlist;
      const nav={user:'music-user',favorites:'music-playlists',home:'discover',search:'list'}[detailFrom];
      switchView('detail',nav);
      const backLabel='返回'+({user:'自建歌单',favorites:'收藏歌单',home:'发现',search:'搜索结果'}[detailFrom]||'发现');
      $('pl-back').title=backLabel;
      $('pl-back').setAttribute('aria-label',backLabel);
      const head=$('pl-detail-head');
      const info=document.createElement('div');
      info.className='pl-detail-info';
      const titleRow=document.createElement('div');
      titleRow.className='pl-title-row';
      const title=document.createElement('h2');
      title.textContent=playlist.name;
      const count=document.createElement('span');
      count.className='detail-count';
      count.textContent=countForPlaylist(playlist,true);
      titleRow.append(title,count);
      const description=document.createElement('p');
      description.textContent=playlist.desc||'';
      const actions=document.createElement('div');
      actions.className='pl-detail-actions';
      const playAt=index=>void playTrack(tracks[index],{type:'detail',index,tracks,playlist});
      if(tracks.length){
        actions.append(action('播放歌单',()=>playAt(0),'desk-button desk-primary'),
          action('下载整单',()=>downloadBatch(tracks)));
      }
      if(playlist.source&&playlist.source!=='local'&&!isArtistPlaylist(playlist)){
        actions.append(action(isFavPlaylist(playlist)?'♥ 已收藏':'♡ 收藏歌单',()=>toggleFavPlaylist(playlist)));
        actions.append(action(playlist.loadError?'重试':'刷新曲目',()=>openPlaylistCard(playlist,detailFrom,true)));
      }
      if(isArtistPlaylist(playlist))actions.append(action('补充曲目',()=>openArtistFromPlaylist(playlist)));
      if((playlistEdits[playlistKey(playlist)]||[]).length)actions.append(action('已移除曲目',()=>restorePlaylistTracks(playlist)));
      if(!playlist.source||playlist.source==='local')actions.append(action('删除歌单',()=>deleteUserList(playlist)));
      info.append(titleRow,description,actions);
      if(playlist.loadError&&tracks.length){
        const status=document.createElement('p');
        status.setAttribute('role','status');
        status.textContent=playlist.loadError;
        info.append(status);
      }
      head.replaceChildren(makeArtwork(playlist.cover||tracks.find(track=>track.pic||track.cover)?.cover,'pl-detail-cover'),info);
      renderTrackList($('detail-track-list'),tracks,playAt,{playlist});
      if(!tracks.length)$('detail-track-list').textContent=playlist.loadError||'这张歌单没有曲目。';
      if(!keepScroll)$('view-detail').scrollTop=0;
    }
    function detailPlaylist(data,base){
      const tracks=data.tracks||[];
      return {...base,...data,source:base.source,loaded:true,loadError:'',name:data.name||base.name,
        cover:data.cover||base.cover,desc:data.description||base.desc||'',
        reportedCount:data.reportedCount??base.reportedCount??(base.count>tracks.length?base.count:undefined),
        count:tracks.length,tracks};
    }
    async function openPlaylistCard(playlist,from,refresh=false){
      const token=++detailRequest;
      detailFrom=from;
      const saved=playlist.tracks?.length||0;
      const oldPreview=playlist.source==='netease'&&saved===10&&playlist.complete!==true;
      const incomplete=oldPreview||playlist.reportedCount>saved;
      if(!refresh&&(from==='user'||isArtistPlaylist(playlist)||(!incomplete&&(playlist.loaded||saved)))){
        showPlaylistDetail(playlist);
        return;
      }
      showPlaylistDetail({...playlist,loadError:'正在读取曲目…'});
      try{
        const data=await playlistRequest('/api/detail',{server:playlist.source,id:playlist.id,refresh:refresh?1:0});
        if(token!==detailRequest||!currentPlaylist)return;
        const updated=detailPlaylist(data.detail,playlist);
        if(updated.complete===false&&updated.tracks.length<saved){
          showPlaylistDetail({...playlist,loadError:'这次只读取到部分曲目，已保留先前保存的曲目。'},true);
          return;
        }
        if(isFavPlaylist(playlist))commitPlaylists({[FAV_KEY]:favPlaylists.map(entry=>
          playlistKey(entry)===playlistKey(playlist)?updated:entry)});
        showPlaylistDetail(updated,true);
        renderFavGrid();
      }catch(error){
        if(token===detailRequest&&currentPlaylist)showPlaylistDetail({...playlist,loadError:error.message},true);
      }
    }
