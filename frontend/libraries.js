// Local-only controls. All paths after the configured root are relative.
async function mountLibraries(panel) {
  const url = '/api/settings/libraries';
  const post = body => api(url, {method:'POST', body:JSON.stringify(body),
    headers:{'Content-Type':'application/json', 'X-MemoryLens-Settings':'1'}});
  const line = 'flex flex-wrap items-center gap-2 py-2';
  const muted = 'text-theme-xs text-gray-500 dark:text-gray-400';
  const input = 'rounded-lg border border-gray-300 bg-white px-2 py-1 dark:border-gray-600 dark:bg-gray-900';
  const button = (key, text, primary=false) =>
    `<button type="button" data-action="${key}" class="${primary ? BTN_PRIMARY : BTN}">${text}</button>`;
  let data;
  try { data = await api(url, {cache:'no-store'}); }
  catch (err) { panel.textContent = err.message; return; }
  panel.textContent = data.items.length ? '' : 'No libraries mounted. Configure library paths in Docker.';
  for (const item of data.items) {
    const card = document.createElement('div');
    panel.append(card);
    card.style.cssText = 'margin:1rem 0;border-top:1px solid #8795aa40;overflow-wrap:anywhere';
    const {root, locked} = item;
    let saved = item.rule, rule, path, listing, token, busy = false;
    const find = selector => card.querySelector(selector);
    const call = (action, extra={}) => post({action, root, revision:data.revision, ...extra});
    function summary(message='') {
      rule = null;
      card.innerHTML = `<div class="${line}">
        <div style="flex:1 1 190px"><strong>${esc(saved.name)}</strong> · ${saved.enabled ? 'Enabled' : 'Disabled'}
        <p class="${muted}">${esc(root)} · ${saved.kinds.length === 2 ? 'Photos & videos' : saved.kinds[0] === 'photo' ? 'Photos' : 'Videos'}
        · ${saved.include.length ? saved.include.length+' selected folders' : 'All folders'}
        · ${saved.exclude.length} exclusions · ${locked.length} locked</p></div>
        ${button('check','Check connection')}${saved.enabled ? button('scan','Scan now') : ''}${button('edit','Manage',true)}
        </div><div role="status">${esc(message)}</div>`;
    }
    function edit() {
      rule = structuredClone(saved);
      path = '';
      listing = null;
      card.innerHTML = `<div class="${line}"><strong>${esc(root)}</strong>
        <label>Library name <input class="${input}" style="max-width:100%" maxlength="100" name="label"></label>
        ${[['enabled','Enabled'],['photo','Photos'],['video','Videos']].map(([key,text]) =>
          `<label><input type="checkbox" name="${key}" ${(key==='enabled'?rule.enabled:rule.kinds.includes(key))?'checked':''}> ${text}</label>`).join('')}</div>
        <div data-paths></div>
        ${locked.length ? `<details class="${muted}"><summary style="cursor:pointer">Locked by mount configuration (${locked.length})</summary>
          ${locked.map(p=>`<div>${esc(p)}</div>`).join('')}</details>` : ''}
        <div class="${line}">${button('browse','Browse folders')}<span data-path></span></div>
        <div data-browser></div>
        <p class="${muted}">Preview reads file metadata with these settings. It can take a while on network drives. Saving does not start a scan.</p>
        <div class="${line}">${button('save','Save library',true)}${button('preview','Preview import')}${button('close','Cancel')}</div>
        <div role="status"></div><div data-result></div>`;
      find('[name=label]').value = rule.name;
      paths();
    }
    function paths() {
      find('[data-paths]').innerHTML = ['include','exclude'].map(key =>
        `<div class="${line}"><b>${key==='include'?'Import from':'Exclude'}</b>
        ${rule[key].map((p,i)=>button('remove-'+key+'-'+i,esc(p)+' ×')).join('') ||
        (key==='include'?'All folders':'None')}</div>`).join('') +
        `<p class="${muted}">Choosing the first folder limits imports to that folder and its subfolders. Exclusions take priority. Remove a path with ×.</p>`;
    }
    const join = name => path ? path+'/'+name : name;
    function showFolder() {
      find('[data-path]').textContent = root+'/'+path;
      find('[data-browser]').innerHTML = `<div class="${line}">${path?button('up','↑ Up'):''}
        <input class="${input}" type="search" placeholder="Filter this folder" aria-label="Filter this folder"></div>
        <div data-entries style="max-height:20rem;overflow:auto;margin-bottom:1rem"></div>`;
      find('[type=search]').oninput = entries;
      entries();
    }
    function entries() {
      const term = find('[type=search]').value.toLowerCase();
      const rows = listing.map((entry,i)=>({...entry,i})).filter(e=>e.name.toLowerCase().includes(term));
      const box = find('[data-entries]');
      box.innerHTML = rows.slice(0,100).map(({name,folder,i}) => {
        const rel = join(name);
        return `<div class="${line}" style="border-bottom:1px solid #8795aa30">
          <div style="flex:1 1 180px">${folder?`<button class="text-brand-500" data-action="open-${i}">${esc(name)} →</button>`:esc(name)}</div>
          ${folder && !rule.include.includes(rel) && !rule.exclude.includes(rel) ? button('include-'+i,'Include folder'):''}
          ${rule.exclude.includes(rel)?'Excluded':button('exclude-'+i,'Exclude')}</div>`;
      }).join('') || 'No visible media or folders';
      if (rows.length>100) box.insertAdjacentHTML('afterbegin',`<p>Showing 100 of ${rows.length}. Filter to narrow the list.</p>`);
    }
    async function preview(status) {
      const job = await call('preview',{rule});
      token = job.token;
      const result = find('[data-result]');
      result.innerHTML = button('stop','Stop preview');
      try {
        while (card.isConnected && currentRoute().section==='settings') {
          const response = await call('progress',{token});
          if (response.error) throw Error(response.error);
          if (response.running) {
            status.textContent = `Checking files… ${response.checked.toLocaleString()} examined`;
            await new Promise(resolve=>setTimeout(resolve,800));
            continue;
          }
          const r = response.result;
          status.textContent = r.errors ? `Incomplete preview · ${r.errors} read errors. Check the mount and permissions.` : 'Preview complete';
          result.innerHTML = `<p>${r.photo} photos · ${r.video} videos · ${r.new} new · ${r.changed} changed · ${r.unchanged} unchanged</p>
            <p class="${muted}">${(r.bytes/1048576).toFixed(1)} MB of new or changed originals · ${r.skipped} files skipped · ${r.retained} catalog items outside these rules kept</p>
            ${r.samples.length ? '<b>Examples of new or changed items</b>'+r.samples.map(p=>`<div>${esc(p)}</div>`).join(''):''}`;
          return;
        }
        await call('cancel',{token});
      } finally {
        token = null;
        result.querySelector('button')?.remove();
      }
    }
    card.oninput = e => {
      if (e.target.type !== 'search') {
        find('[data-result]').textContent = '';
        find('[role=status]').textContent = '';
      }
    };
    card.onclick = async e => {
      const action = e.target.closest('[data-action]')?.dataset.action;
      if (!action) return;
      const status = find('[role=status]');
      if (action==='stop') {
        try { await call('cancel',{token}); } catch(err) { status.textContent = err.message; }
        return;
      }
      if (busy) return;
      if (action==='edit') return edit();
      if (action==='close') return summary();
      if (action==='scan' && !confirm('Scan this library now with saved rules? New or changed files will enter the processing queue.')) return;
      const [op,arg,index] = action.split('-');
      status.textContent = '';
      if (['include','exclude','remove'].includes(op)) {
        if (op==='remove') rule[arg].splice(Number(index),1);
        else {
          const rel = join(listing[arg].name);
          if (op==='exclude' && rule.include.includes(rel)) {
            status.textContent = 'Remove this folder from Import from before excluding it.';
            return;
          }
          rule[op].push(rel);
        }
        find('[data-result]').textContent = '';
        paths();
        if (listing) entries();
        return;
      }
      busy = true;
      const controls = card.querySelectorAll('button,input');
      controls.forEach(el=>el.disabled=true);
      status.textContent = 'Working…';
      try {
        if (op==='check') status.textContent = (await call('check')).status;
        else if (op==='scan') {
          await call('scan');
          status.textContent = 'Scan queued. Follow processing in Jobs.';
        } else if (['open','up','browse'].includes(op)) {
          const next = op==='up'?path.split('/').slice(0,-1).join('/'):op==='open'?join(listing[arg].name):'';
          const {folders,files} = await call('browse',{path:next});
          path = next;
          listing = [...folders.map(name=>({name,folder:true})), ...files.map(name=>({name,folder:false}))];
          showFolder();
          status.textContent = '';
        } else {
          rule.name = find('[name=label]').value.trim();
          rule.enabled = find('[name=enabled]').checked;
          rule.kinds = ['photo','video'].filter(k=>find('[name='+k+']').checked);
          if (op==='preview') await preview(status);
          if (op==='save') {
            const updated = await call('save',{rule});
            data.revision = updated.revision;
            saved = rule;
            summary('Library saved');
          }
        }
      } catch(err) { status.textContent = err.message; }
      finally { busy=false; controls.forEach(el=>el.disabled=false); }
    };
    summary();
  }
}
