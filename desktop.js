
    function trackIdentity(track){
      if(!track)return null;
      const id=track.songid||track.songMid||track.id||track.uid;
      return track.source+':'+(id||[track.title,track.artist,track.album].join('|'));
    }

    const queueFailures = new Set();
    function getActiveList(){
      return state.playContext.tracks||[];
    }

    function serializePlaybackTrack(track){
      if(!track)return null;
      return {...serializeTrack(track),title:track.title,cover:track.cover||track.pic,
        audioUrl:track.audioUrl,lrcUrl:track.lrcUrl,playlistOrigin:track.playlistOrigin};
    }

    function serializeQueue(tracks,index,next){
      return {tracks:tracks.map(serializePlaybackTrack),index,nextIndex:tracks.indexOf(next)};
    }

    function savePlaybackSession(queueChanged=false){
      const track=state.currentTrack;
      const audio=dom.audio;
      const hasDuration=Number.isFinite(audio.duration);
      const lastTrack=serializePlaybackTrack(track);
      if(lastTrack&&hasDuration)lastTrack.duration=audio.duration;
      const values={lastTrack,lastTime:track?Math.floor(hasDuration?audio.currentTime:track.resumeTime||0):0};
      if(queueChanged){
        const {tracks,index,next}=state.playContext;
        values.queue=serializeQueue(tracks,index,next);
      }else{
        const previous=loadPrefs();
        if(previous.lastTime===values.lastTime&&JSON.stringify(previous.lastTrack)===JSON.stringify(lastTrack))return;
      }
      savePrefs(values);
    }

    function playFromList(type,index,playlistId){
      let tracks;
      if(type==='results')tracks=getInterleavedSearchList();
      else if(type==='favorites')tracks=state.favorites;
      else tracks=state.playlists.find(playlist=>playlist.id===playlistId)?.tracks;
      if(tracks?.[index])void playTrack(tracks[index],{type,index,playlistId,tracks});
    }

    function playQueueIndex(index){
      const tracks=getActiveList();
      if(!tracks[index])return;
      const next=tracks[index]===state.playContext.next?null:state.playContext.next;
      void playTrack(tracks[index],{...state.playContext,tracks,index,next,queue:true});
    }

    function playNext(direction,ended=false){
      const tracks=getActiveList();
      if(!tracks.length)return;
      const current=state.playContext.index??-1;
      if(ended&&state.playMode==='single'){
        dom.audio.currentTime=0;
        void dom.audio.play().catch(()=>playbackRun&&recoverPlayback(playbackRun));
        return;
      }
      const priority=direction==='next'?tracks.indexOf(state.playContext.next):-1;
      if(priority>=0){
        playQueueIndex(priority);
        return;
      }
      let index=(current+(direction==='prev'?-1:1)+tracks.length)%tracks.length;
      if(state.playMode==='shuffle'&&tracks.length>1){
        const choices=tracks.map((_,i)=>i).filter(i=>i!==current);
        index=choices[Math.floor(Math.random()*choices.length)];
      }
      playQueueIndex(index);
    }

    function action(label,handler,className='desk-button'){
      const button=document.createElement('button');
      button.type='button';
      button.className=className;
      button.textContent=label;
      button.addEventListener('click',event=>{
        event.stopPropagation();
        handler(event);
      });
      return button;
    }

    function addToQueue(track,next,playlist){
      const entry={...track,playlistOrigin:playlist?playlistOrigin(playlist,track):undefined};
      if(!state.currentTrack){
        void playTrack(entry,{type:'queue',index:0,tracks:[entry]});
        return;
      }
      if(!state.playContext.queue)state.playContext={type:'queue',queue:true,tracks:[state.currentTrack],index:0};
      const list=getActiveList();
      const index=next?state.playContext.index+1:list.length;
      list.splice(index,0,entry);
      if(next)state.playContext.next=entry;
      savePlaybackSession(true);
      renderQueue();
      showToast(next?'已设为下一首':'已加入队列');
    }

    function trackActions(container,track,playlist){
      const details=document.createElement('details');
      details.className='track-menu';
      details.addEventListener('click',event=>event.stopPropagation());
      const summary=document.createElement('summary');
      summary.textContent='···';
      summary.setAttribute('aria-label',(track.title||'歌曲')+'的操作');
      details.append(summary);
      const menu=document.createElement('div');
      menu.className='track-menu-items';
      const item=(label,handler)=>action(label,()=>{
        details.open=false;
        handler();
      },'desk-menu-button');
      menu.append(
        item('下一首播放',()=>addToQueue(track,true,playlist)),
        item('加入队列',()=>addToQueue(track,false,playlist)),
        item(isFavorite(track)?'取消收藏歌曲':'收藏歌曲',()=>toggleTrackFavorite(track)),
        item('下载歌曲',()=>downloadBatch([track]))
      );
      menu.append(item('加入歌单',()=>pickPlaylistFor(track)));
      if(playlist){
        menu.append(item('从此歌单移除',()=>removeFromPlaylist(playlist,track)));
        const origin=playlistOrigin(playlist,track);
        const queued=getActiveList().find(entry=>entry.playlistOrigin?.playlist===origin.playlist&&entry.playlistOrigin.track===origin.track);
        if(queued)menu.append(item('同时从歌单和队列移除',()=>removeQueueEntry(queued)));
      }
      details.append(menu);
      container.append(details);
    }

    function toggleTrackFavorite(track){
      if(!track)return;
      const index=state.favorites.findIndex(row=>trackIdentity(row)===trackIdentity(track));
      const previous=state.favorites.slice();
      if(index<0)state.favorites.push({...track,playlistOrigin:undefined});
      else state.favorites.splice(index,1);
      if(!saveLibraryToStorage()){
        state.favorites=previous;
        return;
      }
      updateMainFavButton();
      if(musicTab==='tracks')renderFavoriteTracks();
      showToast(index<0?'已收藏歌曲':'已取消收藏歌曲');
    }

    function setupQueueReordering(){
      const host=$('queue-items');
      let draggedRow=null;
      let dropRow=null;

      function clearDropMarker(){
        dropRow?.classList.remove('drop-before','drop-after');
        dropRow=null;
      }

      function finishDrag(){
        draggedRow?.classList.remove('is-dragging');
        draggedRow=null;
        clearDropMarker();
      }

      function dropAfter(row,event){
        const bounds=row.getBoundingClientRect();
        return event.clientY>=bounds.top+bounds.height/2;
      }

      host.addEventListener('dragstart',event=>{
        if(!event.target.matches('.desk-queue-title[draggable="true"]'))return;
        finishDrag();
        draggedRow=event.target.closest('.desk-queue-row');
        event.dataTransfer.effectAllowed='move';
        event.dataTransfer.setData('text/plain',event.target.textContent);
        const bounds=draggedRow.getBoundingClientRect();
        event.dataTransfer.setDragImage(draggedRow,event.clientX-bounds.left,event.clientY-bounds.top);
        draggedRow.classList.add('is-dragging');
        event.target.addEventListener('dragend',finishDrag,{once:true});
      });
      host.addEventListener('dragover',event=>{
        if(!draggedRow?.isConnected)return;
        const row=event.target.closest('.desk-queue-row');
        clearDropMarker();
        if(!row||row===draggedRow)return;
        event.preventDefault();
        event.dataTransfer.dropEffect='move';
        dropRow=row;
        dropRow.classList.add(dropAfter(row,event)?'drop-after':'drop-before');
      });
      host.addEventListener('dragleave',event=>{
        if(!host.contains(event.relatedTarget))clearDropMarker();
      });
      host.addEventListener('drop',event=>{
        if(!draggedRow?.isConnected)return;
        event.preventDefault();
        const row=event.target.closest('.desk-queue-row');
        const from=Number(draggedRow.dataset.index);
        finishDrag();
        if(!row)return;
        const target=Number(row.dataset.index);
        const insertAt=target+(dropAfter(row,event)?1:0);
        const to=insertAt-(from<insertAt?1:0);
        if(from===to)return;
        const tracks=getActiveList();
        const [track]=tracks.splice(from,1);
        tracks.splice(to,0,track);
        const current=state.playContext.index;
        if(current===from)state.playContext.index=to;
        else if(from<current&&current<=to)state.playContext.index=current-1;
        else if(to<=current&&current<from)state.playContext.index=current+1;
        savePlaybackSession(true);
        renderQueue();
      });
    }

    function renderQueue(){
      const host=$('queue-items');
      if(!host)return;
      const tracks=getActiveList();
      const current=state.playContext.index;
      const scrollTop=host.scrollTop;
      $('queue-count').textContent=tracks.length+' 首';
      $('queue-locate').disabled=!tracks[current];
      host.replaceChildren();
      if(!tracks.length){
        host.textContent='队列为空。从搜索结果或歌单播放一首歌。';
        return;
      }
      const rows=document.createDocumentFragment();
      tracks.forEach((track,index)=>{
        const row=document.createElement('div');
        row.className='desk-queue-row'+(index===current?' is-current':'');
        row.dataset.index=index;
        const failed=queueFailures.has(trackIdentity(track));
        const title=action('',()=>playQueueIndex(index),'desk-queue-title');
        title.title=[track.title,track.artist].filter(Boolean).join(' · ');
        title.draggable=tracks.length>1;
        if(index===current)title.setAttribute('aria-current','true');
        const name=document.createElement('strong');
        name.textContent=track.title||'未知歌曲';
        const artist=document.createElement('span');
        artist.textContent=track.artist||'未知歌手';
        title.append(name,artist);
        row.append(makeArtwork(track.pic||track.cover,'queue-artwork'));
        row.append(title);
        const seconds=index===current?(dom.audio.duration||state.currentTrack?.duration||track.duration):track.duration;
        const time=seconds>0?fmtDur(seconds):'';
        if(time){
          const duration=document.createElement('span');
          duration.className='queue-duration';
          duration.textContent=time;
          row.append(duration);
        }
        if(failed)row.append(action('重试',()=>playQueueIndex(index)));
        const remove=action('',()=>removeQueueEntry(track),'desk-queue-remove');
        remove.innerHTML=ICONS.trash;
        remove.title=track.playlistOrigin?'从队列和来源歌单移除':'从队列移除';
        remove.setAttribute('aria-label',remove.title+' '+(track.title||'未知歌曲'));
        row.append(remove);
        rows.append(row);
      });
      host.append(rows);
      host.scrollTop=scrollTop;
    }

    function locateQueueTrack(){
      const host=$('queue-items');
      const current=host.querySelector('.is-current');
      if(current)host.scrollTop+=current.getBoundingClientRect().top-host.getBoundingClientRect().top
        -(host.clientHeight-current.offsetHeight)/2;
    }

    function removeQueueEntry(track){
      const context=state.playContext;
      const tracks=getActiveList();
      if(!tracks.includes(track))return;
      const current=tracks[context.index];
      const origin=track.playlistOrigin;
      const change=origin?planPlaylistRemoval(origin,track):null;
      const removed=[];
      const remaining=tracks.filter((entry,index)=>{
        const from=entry.playlistOrigin;
        if(entry!==track&&(!change||from?.playlist!==origin.playlist||from.track!==origin.track))return true;
        removed.push({entry,index});
        return false;
      });
      const next=remaining.includes(context.next)?context.next:null;
      const stillPlaying=remaining.indexOf(current);
      const beforeCurrent=removed.filter(item=>item.index<context.index).length;
      const index=stillPlaying>=0?stillPlaying:remaining.length?Math.max(0,context.index-beforeCurrent)%remaining.length:-1;
      const prefs={...loadPrefs(),queue:serializeQueue(remaining,index,next)};
      if(stillPlaying<0){prefs.lastTrack=serializePlaybackTrack(remaining[index]);prefs.lastTime=0;}
      if(!commitPlaylists({...change?.updates,[PREF_KEY]:prefs}))return;
      tracks.splice(0,tracks.length,...remaining);
      context.index=index;
      context.next=next;
      if(stillPlaying<0){
        if(tracks.length)playQueueIndex(index);
        else clearQueuePlayback(tracks);
      }
      if(change)refreshPlaylistViews();
      renderQueue();
      showToast(change?'已从队列和「'+change.name+'」移除':'已从队列移除',()=>undoQueueRemoval(tracks,removed,change));
    }

    function undoQueueRemoval(tracks,removed,change){
      const updates=change?.undo()||{};
      const context=state.playContext;
      let restored,index;
      if(getActiveList()===tracks){
        const playing=tracks[context.index];
        restored=[...tracks];
        for(const item of removed){if(!restored.includes(item.entry))restored.splice(item.index,0,item.entry);}
        index=playing?restored.indexOf(playing):0;
        updates[PREF_KEY]={...loadPrefs(),queue:serializeQueue(restored,index,context.next)};
        if(!playing){updates[PREF_KEY].lastTrack=serializePlaybackTrack(restored[index]);updates[PREF_KEY].lastTime=0;}
      }
      if(!commitPlaylists(updates))return;
      if(restored){
        if(!state.currentTrack)restoreNowPlaying(updates[PREF_KEY]);
        else{
          tracks.splice(0,tracks.length,...restored);
          context.index=index;
        }
      }
      if(change)refreshPlaylistViews();
      renderQueue();
      showToast('已恢复曲目');
    }

    function clearQueuePlayback(tracks=[]){
      playbackRun?.controller.abort();
      playbackRun=null;
      resetAudio();
      state.currentTrack=null;
      state.playContext={type:'queue',index:-1,tracks,queue:true};
      savePlaybackSession(true);
      state.lyricLines=[];
      renderLyrics();
      updateMainFavButton();
      updateNowPlayingTrack(null);
      $('player-status').textContent='';
      $('resume-position').textContent='';
      $('track-source-pill').style.display='none';
      $('track-quality-pill').style.display='none';
      updatePlaybackProgress();
    }

    function markQueueFailure(track){
      queueFailures.add(trackIdentity(track));
      renderQueue();
    }

    function updateSearchSummary(message){
      const count=getInterleavedSearchList().length;
      const base=count?'共 '+count+' 首':'';
      dom.searchCount.textContent=String(count);
      dom.searchStatus.textContent=[base,message].filter(Boolean).join(' · ')||'没有找到歌曲，可以换个关键词或补搜';
    }

    const DL_DIR_KEY='music-player-dl-dir';
    const downloadTasks=[];
    let defaultDownloadDir='';
    function dlDir(){
      return durableStorage.getItem(DL_DIR_KEY)||defaultDownloadDir;
    }

    async function desktopCall(method,...args){
      const bridge=window.pywebview?.api;
      if(!bridge?.[method])throw new Error('请在桌面播放器中使用此操作');
      return bridge[method](...args);
    }

    function setupDownloadSettings(){
      const box=$('settings-box');
      const group=document.createElement('div');
      group.className='download-settings';
      const label=document.createElement('label');
      label.htmlFor='dl-dir-input';
      label.textContent='下载目录';
      const input=document.createElement('input');
      input.id='dl-dir-input';
      input.className='nc-input';
      input.value=dlDir();
      input.placeholder='使用系统下载目录';
      input.spellcheck=false;
      const save=path=>{
        durableStorage.setItem(DL_DIR_KEY,path.trim());
        input.value=dlDir();
      };
      fetch('/api/dl_default_dir').then(response=>response.json()).then(data=>{
        if(!data.ok)return;
        defaultDownloadDir=data.dir;
        if(!input.value)input.value=dlDir();
      }).catch(()=>{});
      input.addEventListener('change',()=>{
        try{save(input.value);}catch(error){input.value=dlDir();}
      });
      group.append(label,input,action('选择文件夹',async ()=>{
        try{
          const path=await desktopCall('choose_download_folder',dlDir());
          if(path)save(path);
        }catch(error){showToast(String(error.message||error));}
      }));
      box.append(group);

    }

    async function downloadBatch(tracks,dir=dlDir()){
      if(!tracks?.length)return;
      const task={tracks:tracks.slice(),dir,total:tracks.length,done:0,message:'正在准备下载地址…',finished:false,failed:[]};
      downloadTasks.unshift(task);
      if(activePanel!=='downloads')showPanel('downloads');
      renderDownloads();
      try{
        const payload=new Array(tracks.length);
        let index=0;
        const worker=async ()=>{
          while(index<tracks.length){
            const i=index++;
            const track={...tracks[i]};
            let url=rawUrlOf(track);
            if(!url){
              try{
                await ensureTrackDetails(track,false);
                url=rawUrlOf(track);
              }catch(error){console.warn('Download address unavailable',track.source,error);}
            }
            payload[i]={url,src:track.source,ext:track.ext,name:[track.artist,track.title].filter(Boolean).join(' - ')};
          }
        };
        await Promise.all(Array.from({length:Math.min(tracks.length,4)},worker));
        const response=await fetch('/api/dl_batch',{
          method:'POST',headers:{'Content-Type':'application/json'},
          body:JSON.stringify({dir,tracks:payload})
        });
        const result=await response.json();
        if(!result.ok)throw new Error(result.error||'无法启动下载');
        task.id=result.task;
        task.dir=result.dir||dir;
        task.message='正在下载…';
        await pollDownload(task);
      }catch(error){
        task.error=String(error.message||error);
        task.finished=true;
      }
      renderDownloads();
    }

    async function pollDownload(task){
      for(let attempts=0;!task.finished;){
        await new Promise(resolve=>setTimeout(resolve,900));
        try{
          const response=await fetch('/api/dl_status?task='+encodeURIComponent(task.id));
          const result=await response.json();
          if(!response.ok||!result.ok)throw new Error('无法获取进度');
          Object.assign(task,result.status);
          if(task.error)task.finished=true;
          attempts=0;
        }catch(error){
          if(++attempts>=4)throw new Error('读取进度失败，请检查保存目录');
        }
        renderDownloads();
      }
    }

    function renderDownloads(){
      const host=$('download-items');
      if(!host)return;
      host.replaceChildren();
      if(!downloadTasks.length){host.textContent='暂无下载任务';return;}
      for(const task of downloadTasks){
        const card=document.createElement('section');
        card.className='desk-download-card';
        const title=document.createElement('strong');
        title.textContent=task.total===1?task.tracks[0].title:'下载 '+task.total+' 首歌曲';
        const progress=document.createElement('p');
        progress.textContent=task.error||(
          task.finished?'成功 '+task.done+' 首 · 失败 '+task.failed.length+' 首':
          (task.id?'已保存 '+task.done+'/'+task.total+' · '+(task.current||task.message):task.message)
        );
        const location=document.createElement('p');
        location.textContent=task.dir;
        card.append(title,progress,location);
        if(task.failed.length){
          const failures=document.createElement('details');
          const summary=document.createElement('summary');
          summary.textContent='失败曲目（'+task.failed.length+'）';
          failures.append(summary);
          const list=document.createElement('ul');
          task.failed.forEach(failure=>{
            const row=document.createElement('li');
            row.textContent=failure.name+' · '+failure.error;
            list.append(row);
          });
          failures.append(list);
          card.append(failures);
        }
        card.append(action('打开目录',async ()=>{
          try{
            if(!await desktopCall('open_download_folder',task.dir))showToast('下载目录暂不可用');
          }catch(error){showToast(String(error.message||error));}
        }));
        if(task.finished&&(task.error||task.failed.length)){
          card.append(action('重试失败项',()=>{
            const retry=task.failed.length?task.failed.map(failure=>task.tracks[failure.index]).filter(Boolean):task.tracks;
            void downloadBatch(retry,task.error?dlDir():task.dir);
          }));
        }
        host.append(card);
      }
    }

    const collectionKeys=[LIBRARY_STORAGE_KEY,FAV_KEY,USERLIST_KEY,PLAYLIST_EDITS_KEY];
    function exportLibrary(){
      const values=Object.fromEntries(collectionKeys.map(key=>[key,JSON.parse(durableStorage.getItem(key)||
        (key===LIBRARY_STORAGE_KEY?'{"favorites":[],"playlists":[]}':key===PLAYLIST_EDITS_KEY?'{}':'[]'))]));
      const link=document.createElement('a');
      link.href=URL.createObjectURL(new Blob([JSON.stringify({format:'MusicSquare library',version:1,values},null,2)],
        {type:'application/json'}));
      link.download='music-library-'+new Date().toISOString().slice(0,10)+'.json';
      document.body.append(link);
      link.click();
      link.remove();
      setTimeout(()=>URL.revokeObjectURL(link.href),1000);
    }

    async function restoreLibrary(file){
      if(!file)return;
      const feedback=$('backup-feedback');
      try{
        const backup=JSON.parse(await file.text());
        const [tracksKey,favoritesKey,userKey,editsKey]=collectionKeys;
        const validTracks=tracks=>Array.isArray(tracks)&&tracks.every(track=>track&&typeof (track.title??track.name)==='string');
        const validPlaylists=(lists,remote=false)=>Array.isArray(lists)&&lists.every(list=>list
          &&['string','number'].includes(typeof list.id)&&typeof list.name==='string'
          &&(validTracks(list.tracks)||(remote&&list.tracks==null)));
        const values=backup.format==='MusicSquare library'&&backup.version===1?backup.values:null;
        const collections=values?values[tracksKey]:backup;
        const importedEdits=values?.[editsKey]||{};
        const validEdits=importedEdits&&typeof importedEdits==='object'&&!Array.isArray(importedEdits)
          &&Object.entries(importedEdits).every(([key,rows])=>key.includes(':')&&Array.isArray(rows)&&
            rows.every(row=>row&&typeof row.key==='string'&&typeof row.title==='string'));
        if(!collections||!validTracks(collections.favorites)||!validPlaylists(collections.playlists)
          ||!validEdits||(values&&(!validPlaylists(values[favoritesKey],true)||!validPlaylists(values[userKey])))){
          throw new Error('文件格式不受支持');
        }
        const merge=(current,incoming,identity)=>{
          const merged=new Map(current.map(entry=>[identity(entry),entry]));
          incoming.forEach(entry=>{if(!merged.has(identity(entry)))merged.set(identity(entry),entry);});
          return [...merged.values()];
        };
        const mergeLists=(current,incoming)=>merge(current,incoming,list=>(list.source||'local')+':'+list.id)
          .map(list=>{
            const imported=incoming.find(entry=>String(entry.id)===String(list.id)&&(entry.source||'local')===(list.source||'local'));
            return imported?{...list,tracks:merge(list.tracks||[],imported.tracks||[],trackIdentity)}:list;
          });
        const existing=getLibrarySnapshot();
        const combinedEdits={...playlistEdits};
        for(const [key,rows] of Object.entries(importedEdits))combinedEdits[key]=merge(playlistEdits[key]||[],rows,row=>row.key);
        const restored={
          [tracksKey]:JSON.stringify({...existing,
            favorites:merge(existing.favorites,collections.favorites,trackIdentity),
            playlists:mergeLists(existing.playlists,collections.playlists)}),
          [favoritesKey]:JSON.stringify(mergeLists(favPlaylists,values?.[favoritesKey]||[])),
          [userKey]:JSON.stringify(mergeLists(userLists,values?.[userKey]||[])),
          [editsKey]:JSON.stringify(combinedEdits)
        };
        durableStorage.setItems(restored);
        loadLibraryFromStorage();
        loadFavPlaylists();
        loadUserLists();
        loadPlaylistEdits();
        refreshPlaylistViews();
        feedback.textContent='备份已合并到「我的音乐」。';
      }catch(error){
        feedback.textContent='恢复失败 · '+String(error.message||error);
      }
    }

    function updateSeekPreview(fraction){
      const progress=$('seek-preview');
      const audio=dom.audio;
      const duration=Number.isFinite(audio.duration)?audio.duration:Number(state.currentTrack?.duration)||0;
      const time=fraction==null?dom.currentTime.textContent:formatTime(fraction*duration);
      progress.textContent=time+' / '+dom.totalTime.textContent;
      progress.style.setProperty('--preview-position',((fraction??Number(dom.seekPosition.value)/1000)*100)+'%');
    }

    function togglePlayerMute(){
      dom.audio.muted=!dom.audio.muted;
      state.muted=dom.audio.muted;
    }

    function updatePlayerMute(){
      const muted=dom.audio.muted;
      const button=$('volume-mute');
      const label=muted?'取消静音':'静音';
      button.setAttribute('aria-pressed',String(muted));
      button.setAttribute('aria-label',label);
      button.title=label;
      const icon=muted?ICONS.mute:ICONS.volume;
      button.innerHTML=icon;
      $('volume-summary').innerHTML=icon;
    }

    function updatePlaybackProgress(){
      const audio=dom.audio;
      const canSeek=Number.isFinite(audio.duration)&&audio.duration>0;
      const time=canSeek?audio.currentTime:Number(state.currentTrack?.resumeTime)||0;
      const duration=canSeek?audio.duration:Number(state.currentTrack?.duration)||0;
      const ratio=duration>0?Math.min(1,time/duration):0;
      const slider=dom.seekPosition;
      slider.disabled=!canSeek;
      slider.value=Math.round(ratio*Number(slider.max));
      slider.style.setProperty('--elapsed',(ratio*100)+'%');
      dom.currentTime.textContent=formatTime(time);
      dom.totalTime.textContent=duration?formatTime(duration):'--:--';
      slider.setAttribute('aria-valuetext',dom.currentTime.textContent+' / '+dom.totalTime.textContent);
      if(!$('seek-preview').classList.contains('pointer-preview'))updateSeekPreview(null);
    }

    function updateNowPlayingTrack(track){
      const title=track?.title||'暂未选择歌曲';
      const artist=track?.artist||'';
      dom.trackTitle.textContent=title;
      dom.trackArtist.textContent=artist;
      $('now-playing-title').textContent=title;
      $('now-playing-artist').textContent=artist;
      const quality=$('player-quality');
      quality.textContent=track?.qualityLabel||'';
      quality.hidden=!quality.textContent;
      if(!quality.hidden)quality.title='当前音质 · '+quality.textContent;
      const cover=track?.cover||track?.pic||'';
      const thumb=$('player-thumb');
      if((thumb.getAttribute('src')||'')!==cover){
        if(cover){
          thumb.src=cover;
          thumb.hidden=false;
        }else{
          thumb.removeAttribute('src');
          thumb.hidden=true;
        }
      }
      if(!$('now-playing').hidden)loadNowPlayingCover(cover);
    }

    function largeCoverUrl(cover){
      try{
        const url=new URL(cover,document.baseURI);
        if(url.protocol!=='https:'&&url.protocol!=='http:')return cover;
        if(url.hostname==='api.qijieya.cn'&&url.pathname.replace(/\/$/,'')==='/meting'
            && url.searchParams.get('server')==='netease'&&url.searchParams.get('type')==='pic'){
          url.searchParams.set('size','800');
          return url.href;
        }
        if(/^p\d+\.music\.126\.net$/i.test(url.hostname)&&/^\d+y\d+$/.test(url.searchParams.get('param')||'')){
          url.searchParams.set('param','800y800');
          return url.href;
        }
      }catch(error){
        return cover;
      }
      return cover;
    }

    function loadNowPlayingCover(cover){
      const image=dom.coverImg;
      if(image.dataset.original===cover)return;
      image.dataset.original=cover;
      image.style.display='none';
      dom.coverPlaceholder.style.display='flex';
      if(cover)image.src=largeCoverUrl(cover);
      else image.removeAttribute('src');
    }

    function scrollToActiveLyric(smooth=true){
      const box=dom.lyricsContainer;
      const active=dom.lyricsInner.querySelector('.lyrics-line.active');
      if(!active||!box.clientHeight)return;
      const top=active.getBoundingClientRect().top-box.getBoundingClientRect().top+box.scrollTop;
      box.scrollTo({top:top-(box.clientHeight-active.offsetHeight)*0.42,
        behavior:smooth&&!matchMedia('(prefers-reduced-motion: reduce)').matches?'smooth':'instant'});
    }

    let nowPlayingTrigger=null;
    function setNowPlaying(open,trigger){
      const page=$('now-playing');
      if(open===!page.hidden)return;
      page.hidden=!open;
      document.body.classList.toggle('now-playing-open',open);
      for(const surface of document.querySelectorAll('.nc-side,.nc-main'))surface.inert=open;
      for(const id of ['now-playing-toggle','lyrics-view-btn']){
        const button=$(id);
        button.setAttribute('aria-expanded',String(open));
      }
      const toggle=$('now-playing-toggle');
      toggle.setAttribute('aria-label',open?'收起播放页':'打开正在播放');
      toggle.title=open?'收起播放页':'展开播放页';
      if(open){
        nowPlayingTrigger=trigger;
        loadNowPlayingCover(state.currentTrack?.cover||state.currentTrack?.pic||'');
        $('now-playing-back').focus({preventScroll:true});
        scrollToActiveLyric(false);
      }else{
        (nowPlayingTrigger||$('now-playing-toggle')).focus({preventScroll:true});
        nowPlayingTrigger=null;
      }
    }

    let activePanel='';
    function showPanel(name){
      const host=$('desk-panel');
      activePanel=activePanel===name?'':name;
      host.hidden=!activePanel;
      for(const panel of host.querySelectorAll('[data-panel]'))panel.hidden=panel.dataset.panel!==activePanel;
      for(const button of document.querySelectorAll('[data-panel-button]')){
        button.setAttribute('aria-expanded',String(button.dataset.panelButton===activePanel));
      }
      document.body.classList.toggle('desk-panel-open',Boolean(activePanel));
    }

    function openQueue(){
      renderQueue();
      showPanel('queue');
      if(activePanel==='queue')locateQueueTrack();
    }

    function setupWindowControls(){
      const bridge=window.pywebview?.api;
      if(!bridge?.toggle_window_maximized)return;
      const maximize=$('window-maximize');
      const update=maximized=>{
        document.body.classList.toggle('window-maximized',maximized);
        maximize.title=maximized?'还原':'最大化';
        maximize.setAttribute('aria-label',maximize.title);
      };
      const toggle=async ()=>update(await bridge.toggle_window_maximized());
      $('window-minimize').addEventListener('click',()=>bridge.minimize_window());
      maximize.addEventListener('click',toggle);
      $('window-close').addEventListener('click',()=>{
        savePlaybackSession();
        bridge.close_window();
      });
      let resizeTimer;
      window.addEventListener('resize',()=>{
        clearTimeout(resizeTimer);
        resizeTimer=setTimeout(async ()=>update(await bridge.is_window_maximized()),100);
      });
      document.body.classList.add('window-controls-ready');
      document.querySelector('.window-controls').hidden=false;
    }

    function setupDesktop(){
      if(window.pywebview?.api?.toggle_window_maximized)setupWindowControls();
      else window.addEventListener('pywebviewready',setupWindowControls,{once:true});
      setupQueueReordering();
      const playerExtra=document.querySelector('.nc-player-extra');
      const queue=action('',openQueue,'nc-icon-btn');
      queue.title='播放队列';
      queue.setAttribute('aria-label','播放队列');
      queue.id='queue-btn';
      queue.dataset.panelButton='queue';
      const openPlaying=event=>setNowPlaying($('now-playing').hidden,event.currentTarget);
      const lyrics=action('词',openPlaying,'desk-panel-button');
      lyrics.title='歌词';
      lyrics.setAttribute('aria-label','歌词');
      lyrics.id='lyrics-view-btn';
      lyrics.setAttribute('aria-controls','now-playing');
      $('now-playing-toggle').addEventListener('click',openPlaying);
      $('now-playing-back').addEventListener('click',()=>setNowPlaying(false));
      dom.coverImg.addEventListener('load',()=>{
        dom.coverImg.style.display='block';
        dom.coverPlaceholder.style.display='none';
      });
      dom.coverImg.addEventListener('error',()=>{
        const original=dom.coverImg.dataset.original;
        if(original&&dom.coverImg.getAttribute('src')!==original){
          dom.coverImg.src=original;
          return;
        }
        dom.coverImg.style.display='none';
        dom.coverPlaceholder.style.display='flex';
      });
      $('player-thumb').addEventListener('error',event=>{event.currentTarget.hidden=true;});
      const downloads=action('下载管理',()=>{renderDownloads();showPanel('downloads');},'player-menu-action');
      downloads.dataset.panelButton='downloads';
      playerExtra.insertBefore(lyrics,$('volume-menu'));
      document.querySelector('.nc-ctrl-btns').append(queue);
      $('player-more-items').append(downloads);
      $('player-more-items').addEventListener('click',()=>{$('player-more').open=false;$('player-more').querySelector('summary').focus();},true);
      $('volume-mute').addEventListener('click',togglePlayerMute);
      dom.audio.addEventListener('volumechange',updatePlayerMute);
      const preview=$('seek-preview');
      dom.seekPosition.addEventListener('pointermove',event=>{
        const bounds=dom.seekPosition.getBoundingClientRect();
        const value=Math.min(1,Math.max(0,(event.clientX-bounds.left)/bounds.width));
        preview.classList.add('pointer-preview');
        updateSeekPreview(value);
      });
      dom.seekPosition.addEventListener('pointerleave',()=>{
        preview.classList.remove('pointer-preview');
        updateSeekPreview(null);
      });
      for(const button of [lyrics,queue,downloads])button.setAttribute('aria-expanded','false');
      const closePanel=()=>{
        const queueWasOpen=activePanel==='queue';
        showPanel(activePanel);
        if(queueWasOpen)queue.focus();
      };
      $('queue-close').addEventListener('click',closePanel);
      $('queue-locate').addEventListener('click',locateQueueTrack);
      document.addEventListener('click',event=>{
        if(activePanel==='queue'&&!event.target.closest?.('#desk-panel, #queue-btn, dialog[open]'))showPanel('queue');
      },true);
      document.addEventListener('keydown',event=>{
        if(event.key!=='Escape'||document.querySelector('dialog[open]'))return;
        const popup=document.querySelector('#playmode-menu[open],.player-popover[open]');
        if(popup){
          popup.open=false;
          popup.querySelector('summary').focus();
          return;
        }
        if(activePanel)closePanel();
        else if(!$('now-playing').hidden)setNowPlaying(false);
      });
      document.addEventListener('click',event=>{
        for(const popup of document.querySelectorAll('#playmode-menu[open],.player-popover[open]')){
          if(!popup.contains(event.target))popup.open=false;
        }
        for(const details of document.querySelectorAll('.track-menu[open]')){
          if(!details.contains(event.target))details.open=false;
        }
      });
      $('fav-btn').setAttribute('aria-label','收藏当前歌曲');
      $('download-btn').setAttribute('aria-label','下载当前歌曲');
      $('prev-btn').setAttribute('aria-label','上一首');
      $('next-btn').setAttribute('aria-label','下一首');
      $('search-input').setAttribute('aria-label','搜索歌曲或歌手');
      $('library-export').addEventListener('click',()=>{
        try{exportLibrary();}catch(error){showToast('无法导出备份');}
      });
      $('library-import').addEventListener('click',()=>$('library-file').click());
      $('library-file').addEventListener('change',event=>{
        void restoreLibrary(event.target.files[0]);
        event.target.value='';
      });
      renderQueue();
      renderDownloads();
    }

