// Dedicated catalog editor. Keep playback mounted while refreshing face cards.
const mediaDetails = (function detailsPage() {
  const root = document.getElementById('details');
  let state, url, generation = 0, saving = false;
  const viewer = window.libraryMode === 'viewer';
  const button = (action, label, cls = BTN) => viewer && action !== 'back' ? '' :
    `<button type="button" class="${cls}" data-action="${action}">${L(label)}</button>`;

  function close() {
    generation++;
    root.querySelector('video')?.pause();
    root.replaceChildren();
    state = null;
    saving = false;
  }

  async function open(id) {
    const request = generation;
    url = `/api/media/${id}/details${wsQS()}`;
    root.innerHTML = button('back', 'd.back') + `<p>${L('loading')}</p>`;
    try {
      const data = await api(url);
      if (request !== generation) return;
      state = data;
      const m = state.media;
      const preview = m.kind === 'photo'
        ? `<img class="preview" src="/api/media/${m.id}/view" alt="${esc(m.name)}">`
        : m.playable ? `<video class="preview" controls playsinline preload="metadata" src="/api/media/${m.id}/video"></video>`
          : `<p>${L('media.notReady')}</p>`;
      root.innerHTML = `<div class="row">${button('back', 'd.back')}<h2>${esc(m.name)}</h2></div>
        <div class="layout"><aside class="panel stack">${preview}<div id="detailsMeta"></div></aside>
        <div id="detailsFaces" class="stack"></div></div>`;
      root.closest('.overflow-y-auto')?.scrollTo({top:0});
      const player = root.querySelector('video');
      if (player && history.state?.at) player.currentTime = history.state.at;
      renderMeta();
      renderFaces();
    } catch (err) {
      if (request === generation) root.innerHTML = button('back', 'd.back') + `<p>${esc(err.message)}</p>`;
    }
  }

  function renderMeta() {
    const m = state.media;
    const info = [m.date ? [m.date, m.time].filter(Boolean).join(' ') : L('tl.noDate'), !window.archiveOnly && m.camera,
      m.width && m.height && `${m.width} × ${m.height}`, m.duration && mmss(Math.round(m.duration))];
    $('#detailsMeta').innerHTML = `<div class="stack"><div>${esc(m.album)}</div>
      <div>${esc(info.filter(Boolean).join(' · '))}</div>
      <div class="row">${button('date', 'people.tlSetDate')}${m.parent_id ? button('whole', 'media.wholeDate') : ''}</div></div>`;
  }

  function card(t, ignored = false) {
    const video = state.media.kind === 'video' && state.media.playable;
    const times = video ? t.segments.map(([start,end]) =>
      `<button class="${LINK}" data-seek="${start}">▶ ${mmss(start)}${start === end ? '' : '–' + mmss(end)}</button>`).join('') : '';
    return `<article data-track="${t.id}" class="stack">
      <div class="row">${avatar(t.id, '')}${t.name ? `<strong>${esc(t.name)}</strong>` : ''}</div>
      ${times ? `<div class="row">${times}</div>` : ''}
      <div class="row">${ignored ? button('restore','d.restore') :
        button('choose','d.assign') +
        (t.name ? button('unassign','d.wrong') : button('ignore','d.ignore'))}</div></article>`;
  }

  function renderFaces() {
    const named = state.tracks.filter(t => t.name != null);
    named.sort((a,b) => a.name.localeCompare(b.name));
    const count = new Set(named.map(t => t.person_id)).size;
    const unknown = state.tracks.filter(t => t.name == null);
    const expanded = root.querySelector('details')?.open;
    const grid = (tracks, ignored = false) => `<div class="group">${tracks.map(t => card(t, ignored)).join('')}</div>`;
    $('#detailsFaces').innerHTML = `<section class="panel"><h2>${L('d.named')} (${count})</h2>
      ${named.length ? grid(named) : ''}</section>
      <section class="panel"><div class="row"><h2>${L('d.unknown')} (${unknown.length})</h2>
        ${unknown.length ? button('ignore-all','d.bulk') : ''}</div>
        <p class="mt-2 text-theme-xs text-gray-500 dark:text-gray-400">${viewer && state.tracks.length ? '' : L(state.tracks.length || state.ignored.length
          ? 'd.scope' : state.scanned ? 'd.none' : 'd.pending')}</p>
        ${unknown.length ? grid(unknown) : ''}</section>
      ${!viewer && state.ignored.length ? `<details class="panel" ${expanded ? 'open' : ''}>
        <summary>${L('d.ignored')} (${state.ignored.length})</summary>
        <div class="row mt-2">${button('restore-all','d.all')} ${L('d.hint')}</div>
        ${grid(state.ignored, true)}</details>` : ''}`;
  }

  root.addEventListener('click', async e => {
    const b = e.target.closest('button');
    if (!b || saving) return;
    const action = b.dataset.action;
    if (action === 'back') {
      if (history.state?.fromViewer) history.back();
      else go('#media' + (state?.media.album ? '/' + encodeURIComponent(state.media.album) : ''));
      return;
    }
    if (!state) return;
    if (b.dataset.seek != null) {
      const player = root.querySelector('video');
      player.currentTime = +b.dataset.seek;
      player.scrollIntoView({block:'nearest'});
      player.play().catch(() => {});
      return;
    }
    const article = b.closest('article');
    const tid = article && +article.dataset.track;
    const track = state.tracks.find(t => t.id === tid);
    if (action === 'choose') {
      b.outerHTML = `<select aria-label="${L('d.choose')}"><option value="">${L('d.choose')}</option>` +
        (track.name == null ? `<option value="new">${L('d.newPerson')}</option>` : '') +
        state.names.filter(p => p.id !== track.person_id).map(p =>
          `<option value="${p.id}">${esc(p.name)}</option>`).join('') + '</select>' + button('assign','d.assign',BTN_PRIMARY);
      article.querySelector('select').focus();
      return;
    }
    const request = generation;
    const edit = {action, track_id:tid, version:state.version};
    if (action === 'assign') {
      const select = article.querySelector('select');
      if (select.value === 'new') {
        const name = prompt(L('people.namePrompt'))?.trim();
        if (!name) return;
        edit.action = 'create-person';
        edit.name = name;
      } else {
        const person = state.names.find(p => p.id === +select.value);
        if (!person) return select.focus();
        edit.person_id = person.id;
        edit.name = person.name;
      }
    }
    if (track?.name && !confirm(`${track.name} → ${edit.name || L('people.unnamed')}\n${L('d.correct')}`)) return;
    if (action === 'ignore-all') {
      const k = state.tracks.filter(t => t.name != null).length;
      if (!confirm(L('d.confirm',{n:state.tracks.length-k,k}))) return;
    }
    try {
      saving = true;
      b.disabled = true;
      const dating = action === 'date' || action === 'whole';
      let result;
      if (dating) {
        const v = prompt(L('people.datePrompt'), state.media.date || '');
        if (v === null) return;
        const date = v.trim() === '?' ? 'unknown' : v.trim();
        if (date && date !== 'unknown' && !/^\d{4}-\d{2}-\d{2}$/.test(date)) return alert(L('people.dateBad'));
        result = await postJSON(`/api/media/${state.media.id}/date`, {date, whole: action === 'whole'});
      } else result = await postJSON(url,edit);
      people.list = null;
      people.person = null;
      tl.data = null;
      mediaState.sig = '';
      dupCache = null;
      srch.dirty = true;
      if (request !== generation) return;
      if (dating) {
        state.media = result;
        renderMeta();
      } else {
        state = result;
        renderFaces();
      }
    } catch (err) {
      if (request === generation) alert(err.message);
    } finally {
      if (request === generation) saving = false;
      b.disabled = false;
    }
  });
  return {open, close};
})();
