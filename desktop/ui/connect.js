import { endpoint, identify } from './protocol.mjs';

import { componentNotice, downloadNotice } from './models.mjs';

const $ = selector => document.querySelector(selector);
const key = 'memorylens.connection.v1';
let mode, saved, frame, origin, timer, retry, expected;
const modeKey = 'memorylens.mode.v1';
const invoke = window.__TAURI__?.core.invoke;
let available = false, personal = false, generation = 0;
try { saved = JSON.parse(localStorage.getItem(key)); } catch {}
function reset() {
  generation++;
  $('#viewer').disabled = $('#editor').disabled = false;
  $('#shared').disabled = false;
  clearTimeout(timer);
  clearTimeout(retry);
  frame?.remove();
  frame = null;
  $('main').hidden = false;
  $('aside').hidden = true;
  $('#trust').close();
  $('#sources').close();
  $('#models').close();
  $('#network').close();
  $('button[type=submit]').disabled = false;
  $('#forget').hidden = !saved && !expected;
}
function fail(message, reconnect = false) {
  reset();
  $('#message').textContent = message;
  if (reconnect) retry = setTimeout(personal ? openPersonal : connect, 6000);
}
function choose() {
  reset();
  mode = null;
  expected = personal ? null : saved?.library;
  $('#choice').hidden = false;
  $('#connection').hidden = true;
  $('#location').textContent = personal ? 'This computer' : $('#address').value;
  $('#message').textContent = '';
}
function shared() {
  reset();
  $('#personal').hidden = !available;
  $('#choice').hidden = true;
  $('#connection').hidden = false;
  $('#back').hidden = !personal && !saved;
  $('#message').textContent = 'Enter the address shown on your library host.';
}
async function openPersonal() {
  reset();
  const request = generation;
  personal = true;
  $('#viewer').disabled = $('#editor').disabled = $('#shared').disabled = true;
  $('#message').textContent = 'Opening your library…';
  try {
    const [port, library] = await invoke('start_personal');
    if (request !== generation) return;
    await invoke('folders', {action: 'mode', key: mode});
    if (request !== generation) return;
    expected = library;
    connect('http://127.0.0.1:' + port);
  } catch (error) {
    if (request === generation) fail(error === 'missing-vc-runtime'
      ? 'Install the Microsoft Visual C++ v14 runtime from https://learn.microsoft.com/cpp/windows/latest-supported-vc-redist and retry.'
      : 'Could not open your library. Check storage and installation.');
  }
}
function connect(address) {
  reset();
  origin = endpoint(address || $('#address').value);
  if (!origin) return fail('Enter a private IPv4 address and port shown by the host.');
  if (!personal) $('#address').value = origin;
  $('#viewer').disabled = $('#editor').disabled = $('#shared').disabled = true;
  $('#message').textContent = 'Checking your library…';
  frame = document.createElement('iframe');
  frame.title = 'MemoryLens library';
  frame.sandbox = 'allow-scripts allow-same-origin allow-forms allow-modals allow-downloads';
  frame.allow = 'fullscreen; autoplay';
  frame.hidden = true;
  frame.src = origin + '/desktop/connect';
  $('#library').append(frame);
  timer = setTimeout(() => fail('Library unavailable. Check the server and desktop port. Retrying…', true), 7000);
}
window.addEventListener('message', event => {
  if (!frame || event.source !== frame.contentWindow || event.origin !== origin ||
      event.data?.type !== 'memorylens-library') return;
  const error = identify(event.data, expected);
  if (error) return fail(error);
  clearTimeout(timer);
  expected = event.data.library;
  if (event.data.probe) {
    if (!event.data.modes) return fail('Update the library host to support Viewer and Editor.');
    if (mode === 'editor' && !event.data.editing) return fail('Editing is disabled on this host. Choose Viewer.');
    frame.src = origin + '/' + mode;
    timer = setTimeout(() => fail('Could not open the library.'), 15000);
    return;
  } else if (frame.hidden) {
    if (!personal) saved = $('#remember').checked ? {origin, library: expected} : null;
    try {
      if (personal) localStorage.setItem(modeKey, 'personal');
      else {
        localStorage.removeItem(modeKey);
        if (saved) localStorage.setItem(key, JSON.stringify(saved));
        else localStorage.removeItem(key);
      }
    } catch {}
    $('main').hidden = true;
    $('aside').hidden = frame.hidden = false;
    $('#share').hidden = $('#analysis').hidden = $('#manage').hidden = !personal || mode !== 'editor';
    $('aside span').textContent = (mode === 'editor' ? 'Editor' : 'Viewer') + ' · ' + (personal ? 'This computer' : origin);
  }
  timer = setTimeout(() => fail('Connection lost. Retrying…', true), 18000);
});
// Some native webviews silently decline JavaScript confirmation prompts.
const trust = $('#trust');
$('#decline').onclick = () => trust.close();
$('#approve').onclick = () => trust.close('approve');
function ask(title, destination, warning, action) {
  if (trust.open) return Promise.resolve(false);
  $('#trustTitle').textContent = title;
  $('#destination').textContent = destination;
  $('#warning').textContent = warning;
  $('#approve').textContent = action;
  trust.returnValue = '';
  return new Promise(resolve => {
    trust.addEventListener('close', () => resolve(trust.returnValue === 'approve'), {once: true});
    trust.showModal();
  });
}
$('form').onsubmit = async e => {
  e.preventDefault();
  const address = endpoint($('#address').value);
  if (!address) return fail('Check the library address.');
  if (!address.startsWith('http://127.0.0.1:') &&
      !await ask('Connect to this library?', address,
        'Only connect to a trusted host. HTTP traffic is unencrypted.', 'Connect')) return;
  $('#address').value = address;
  if (saved?.origin !== address) saved = null;
  personal = false;
  choose();
};
$('#change').onclick = async () => {
  if (personal && mode === 'editor') {
    try { await invoke('folders', {action:'mode', key:'viewer'}); }
    catch { return alert('Could not confirm that sharing stopped. Quit the app to stop the host.'); }
  }
  choose();
};
$('#back').onclick = () => {
  if (saved) $('#address').value = saved.origin;
  choose();
};
$('#personal').onclick = () => { personal = true; choose(); };
$('#shared').onclick = shared;
for (const value of ['viewer', 'editor']) {
  $('#' + value).onclick = () => {
    mode = value;
    if (personal) openPersonal();
    else connect();
  };
}
$('#forget').onclick = () => {
  try { localStorage.removeItem(key); } catch {}
  saved = expected = null;
  fail('Connection forgotten on this computer.');
};
async function initialize() {
  let locationType;
  try { available = await invoke('personal_available'); } catch {}
  try { locationType = localStorage.getItem(modeKey); } catch {}
  if (saved?.library && typeof saved.origin === 'string' && endpoint(saved.origin)) {
    $('#address').value = saved.origin;
  } else saved = null;
  personal = available && (locationType === 'personal' || !saved);
  if (personal || saved) choose();
  else shared();
}
initialize();

const dialog = $('#sources');
const report = $('#report');
let selection, poll, batch;
function outputs(data) {
  batch = data.batch;
  $('#filmPath').textContent = data.film_message || 'Films · ' + (data.films || 'Local application storage');
  $('#copyPath').textContent = 'Playback copies · ' + (data.copies || 'Local application storage');
  $('#offer').hidden = !batch;
  $('#conversion').textContent = data.busy ? 'Creating playback copies…' : data.message;
  if (batch) {
    const mb = Math.ceil(batch.estimate / 1000000);
    $('#estimate').textContent = `${batch.count} videos need conversion. Allow about ${mb.toLocaleString()} MB for this batch. Actual size varies. Originals stay unchanged.`;
    $('#convert').textContent = data.approved ? 'Resume approved batch' : 'Create playback copies';
    $('#skip').textContent = data.approved ? 'Skip remaining videos' : 'Skip batch';
  }
  if (data.busy) poll = setTimeout(() => manage('status'), 1000);
}
function lockFolders(busy) {
  for (const id of ['pick', 'exclude', 'preview', 'import', 'films', 'copies', 'convert', 'skip']) $('#' + id).disabled = busy;
}
async function manage(action) {
  clearTimeout(poll);
  poll = null;
  lockFolders(true);
  $('#import').hidden = true;
  try {
    const exclude = $('#exclude').value.split('\n').map(line => line.trim()).filter(Boolean);
    const key = ['convert', 'skip'].includes(action) ? batch?.id : selection?.key;
    const reply = await invoke('folders', {action, key, exclude});
    if (!dialog.open || !reply) return;
    if (reply.error) throw new Error(reply.error);
    if (action === 'select') {
      selection = reply;
      $('#selected').textContent = reply.folder;
      $('#exclude').value = reply.exclude.join('\n');
      $('#selection').hidden = false;
      report.textContent = 'Connected. Preview before importing. Existing catalog items are kept.';
      return;
    }
    if (reply.outputs) outputs(reply.outputs);
    if (action === 'status') {
      $('#roots').replaceChildren(...reply.folders.map(path => {
        const item = document.createElement('li');
        item.textContent = path;
        return item;
      }));
    }
    const job = reply.job || reply;
    if (['previewing', 'importing'].includes(job.stage)) {
      report.textContent = job.stage === 'previewing' ? 'Counting files…' : 'Importing and creating thumbnails…';
      poll = setTimeout(() => manage('status'), 800);
    } else if (job.stage === 'preview' && selection) {
      const c = job.counts;
      report.textContent = `${c.photo} photos · ${c.video} videos · ${c.new} new · ${c.changed} changed · ${c.skipped} skipped`;
      $('#import').hidden = !c.new && !c.unchanged;
      if (c.changed) {
        report.textContent += ' — Review changed originals before importing.';
        $('#import').hidden = true;
      }
    } else if (job.stage === 'done') {
      report.textContent = `Added ${job.added} items. Reopen Photos & videos to see them.`;
      $('#selection').hidden = true;
      selection = null;
    } else report.textContent = job.error || 'Choose a folder to add or rescan.';
  } catch (error) {
    report.textContent = error.message || String(error);
  } finally {
    lockFolders(Boolean(poll));
  }
}
$('#manage').onclick = () => { dialog.showModal(); manage('status'); };
$('#done').onclick = () => dialog.close();
dialog.onclose = () => {
  clearTimeout(poll);
  poll = selection = null;
  $('#selection').hidden = true;
  report.textContent = '';
};
$('#exclude').oninput = () => { $('#import').hidden = true; report.textContent = 'Preview changes before importing.'; };
for (const [button, action] of [['pick','select'], ['preview','preview'], ['import','import']]) {
  $('#' + button).onclick = () => manage(action);
}
for (const action of ['films', 'copies', 'convert', 'skip']) {
  $('#' + action).onclick = () => manage(action);
}

const models = $('#models');
const modelLabels = {faces: 'Faces · YuNet and SFace', visual: 'Visual search · SigLIP 2', speech: 'Speech · Large v3 Turbo'};
let modelTimer;
async function analysis(action = 'models', key = null) {
  clearTimeout(modelTimer);
  const notice = $('#modelMessage');
  const progress = $('#modelProgress');
  for (const b of $('#packs').querySelectorAll('button')) b.disabled = true;
  try {
    const state = await invoke('folders', {action, key});
    if (!models.open) return;
    if (state.error) throw new Error(state.error);
    const rows = [];
    const pause = $('#pauseAnalysis');
    pause.hidden = state.task !== 'analyze';
    pause.disabled = state.message.startsWith('Pausing');
    pause.onclick = () => analysis('pause');
    for (const [kind, pack] of Object.entries(state.options)) {
      const row = document.createElement('div');
      const name = document.createElement('strong');
      const details = document.createElement('small');
      name.textContent = modelLabels[kind];
      const needsSetup = Boolean(pack.components?.length);
      details.textContent = needsSetup
        ? pack.components.map(item => item.name).join(' + ') + ' required'
        : (pack.installed ? 'Installed · ' : '') + Math.ceil(pack.size / 1000000).toLocaleString() + ' MB';
      row.append(name, details);
      const button = document.createElement('button');
      button.disabled = Boolean(state.task);
      button.textContent = pack.installed ? (state.paused && state.kind === kind ? 'Resume' : 'Run analysis') : 'Download';
      const install = async () => {
        const [source, warning] = downloadNotice(kind, pack.size);
        if (await ask(modelLabels[kind], source, warning,
          pack.installed ? 'Verify and repair' : 'Download')) {
          await analysis('install', kind);
        }
      };
      if (needsSetup) {
        button.textContent = 'Set up';
        button.onclick = async () => {
          const [source, warning] = componentNotice(pack.components);
          if (await ask(modelLabels[kind], source, warning, 'Download components') && models.open) {
            await analysis('components', kind);
          }
        };
      } else {
        button.onclick = pack.installed ? () => analysis('analyze', kind) : install;
      }
      row.append(button);
      if (!needsSetup && pack.installed && state.kind === kind && state.message.includes('interrupted')) {
        const repair = document.createElement('button');
        repair.textContent = 'Verify and repair';
        repair.onclick = install;
        row.append(repair);
      }
      rows.push(row);
    }
    $('#packs').replaceChildren(...rows);
    progress.hidden = !state.task;
    notice.textContent = state.message;
    if (state.task) {
      const setup = state.task === 'components';
      const downloading = setup || state.task === 'install';
      const label = modelLabels[state.kind];
      if (downloading) {
        progress.max = setup ? state.componentSize : state.options[state.kind].size;
        progress.value = state.received;
        notice.textContent = `Downloading ${setup ? 'components for ' : ''}${label} · ${Math.floor(100 * progress.position)}%`;
      } else {
        progress.removeAttribute('value');
        notice.textContent = `Analyzing · ${label}`;
      }
      modelTimer = setTimeout(() => analysis(), 1000);
    }
  } catch (error) {
    notice.textContent = error.message || String(error);
  }
}
$('#analysis').onclick = () => { models.showModal(); analysis(); };
$('#dismiss').onclick = () => models.close();
models.onclose = () => clearTimeout(modelTimer);

const network = $('#network');
let networkTimer;
async function sharing(action = 'networks') {
  clearTimeout(networkTimer);
  const start = $('#startSharing'), stop = $('#stopSharing'), list = $('#interface');
  const status = $('#networkStatus');
  start.disabled = stop.disabled = true;
  try {
    const state = await invoke('folders', {action, key: list.value});
    if (state.error) throw Error(state.error);
    $('#share').textContent = state.active ? 'Sharing on' : 'Share';
    stop.hidden = !state.active;
    $('#networkOptions').hidden = !!state.active;
    if (state.active) {
      status.textContent = (state.editing ? 'Editing enabled' : 'Viewer only') +
        ' on ' + state.network + '. Open this address on another device or enter it in Change library.\n' + state.address;
      if (network.open) networkTimer = setTimeout(() => sharing(), 4000);
    } else {
      if (action === 'stopSharing') return sharing();
      list.replaceChildren(new Option('Select a private network', ''),
        ...state.networks.map(name => new Option(name, name)));
      $('#editNetwork').checked = false;
      $('#editWarning').hidden = true;
      status.textContent = state.networks.length ? 'Sharing is off.' : 'No private IPv4 network available.';
    }
  } catch (error) {
    status.textContent = error.message || String(error);
  } finally {
    start.disabled = !list.value;
    stop.disabled = false;
  }
}
network.onclose = () => clearTimeout(networkTimer);
$('#share').onclick = () => { network.showModal(); sharing(); };
$('#closeNetwork').onclick = () => network.close();
$('#interface').onchange = e => { $('#startSharing').disabled = !e.target.value; };
$('#editNetwork').onchange = e => { $('#editWarning').hidden = !e.target.checked; };
$('#stopSharing').onclick = () => sharing('stopSharing');
$('#startSharing').onclick = async () => {
  const selected = $('#interface').value;
  const edit = $('#editNetwork').checked;
  if (edit && !await ask('Allow network editing?', selected,
      'Anyone on this network can edit the catalog without signing in. HTTP traffic is unencrypted.',
      'Allow editing')) return;
  if (network.open && selected && selected === $('#interface').value) {
    sharing(edit ? 'shareEditor' : 'shareViewer');
  }
};
