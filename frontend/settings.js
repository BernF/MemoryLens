// Loaded before app.js. The router calls this only on installations with local settings enabled.
async function openSettings() {
  const view = $('#settings');
  const root = document.createElement('div');
  view.replaceChildren(root);
  root.className = 'settings-stack text-theme-sm text-gray-800 dark:text-gray-200';
  root.textContent = 'Loading settings…';
  let state;
  try {
    state = await api('/api/settings', { cache: 'no-store' });
  } catch (err) {
    root.textContent = err.message;
    return;
  }
  if (!root.isConnected) return;
  const muted = 'text-theme-xs text-gray-500 dark:text-gray-400';
  const card = 'rounded-2xl border border-gray-200 bg-white p-5 dark:border-gray-800 dark:bg-white/[0.03]';
  const control = 'rounded-lg border border-gray-300 bg-white px-2 py-1 dark:border-gray-600 dark:bg-gray-900';
  const row = (title, note, field) => `<label class="flex flex-wrap items-center justify-between gap-3 py-3">
    <span style="flex:1 1 190px"><span class="block font-medium">${title}</span>
    <span class="mt-1 block ${muted}">${note}</span></span>${field}</label>`;
  const toggle = (key, title, note) => row(title, note,
    `<input name="${key}" type="checkbox" role="switch" aria-label="${title}" class="switch">`);
  const intervals = new Map([[300, '5 minutes'], [900, '15 minutes'], [3600, 'Hourly'],
    [21600, '6 hours'], [43200, '12 hours'], [86400, '24 hours'], [604800, 'Weekly']]);
  for (const seconds of [state.values.media_interval, state.defaults.media_interval]) {
    if (!intervals.has(seconds)) intervals.set(seconds, seconds + ' seconds');
  }
  root.innerHTML = `
    <div><h2 class="text-lg font-semibold">Settings</h2>
    <p class="${muted}">Changes apply to all workspaces on this installation.</p></div>
    <form class="settings-stack">
      <div class="settings-grid">
        <section class="${card}">
          <h3 class="mb-2 text-base font-semibold">Library</h3>
          ${toggle('archive_only', 'Archive-only mode', 'Open on Search and hide tape capture tools. Saving reloads the page.')}
          ${toggle('media_auto', 'Automatic library scans', 'Check for new photos and videos. Manual rescans remain available.')}
          ${row('Scan interval', 'Measured from the last completed scan.',
            `<select name="media_interval" class="${control}">${[...intervals].map(([k,v]) => `<option value="${k}">${v}</option>`).join('')}</select>`)}
          ${toggle('media_remove_missing', 'Remove missing items', 'Remove catalog entries and generated copies for missing files. Leave off for network shares.')}
        </section>
        <section class="${card}">
          <h3 class="mb-2 text-base font-semibold">Face recognition</h3>
          ${toggle('faces_enabled', 'Face recognition', 'Allow new face scans. Existing faces stay searchable.')}
          ${toggle('faces_protect_named', 'Protect named people', 'Require approval before scans change the faces assigned to a named person.')}
          ${toggle('faces_performance', 'High-performance mode', 'Run face scans at normal CPU priority instead of idle priority.')}
          ${row('Daily scan time', `Leave blank for manual scans only. Time zone · ${esc(state.timezone)}.`,
            `<div class="flex items-center gap-2"><input type="time" name="faces_scan_at" aria-label="Daily scan time" class="${control}">
            <button type="button" data-clear class="${BTN}">Clear</button></div>`)}
        </section>
      </div>
      <div class="flex flex-wrap items-center gap-3">
        <button type="submit" class="${BTN_PRIMARY}">Save changes</button>
        <button type="button" data-reset class="${BTN}">Restore defaults</button>
        <span role="status" class="${muted}"></span>
      </div>
    </form>
    <div class="settings-grid">
      <section class="${card}">
        <h3 class="mb-2 font-semibold">Library paths</h3>
        <p class="${muted}">Container paths. Host folders and exclusions are managed in Docker.</p>
        <div class="my-3 flex flex-wrap gap-2">${state.libraries.map(path =>
          `<code class="rounded-lg bg-gray-100 px-3 py-1 dark:bg-white/[0.06]">${esc(path)}</code>`).join('') || 'No library configured'}</div>
        <p class="${muted}">Last library scan · ${state.last_scan ? esc(new Date(state.last_scan).toLocaleString()) : 'None yet'}</p>
      </section>
      <section class="${card}">
        <h3 class="mb-2 font-semibold">Analysis</h3>
        <div data-analysis class="space-y-2">Loading…</div>
        <a href="#szukaj" class="mt-3 inline-flex text-brand-500 hover:underline">Open Search →</a>
      </section>
    </div>`;
  const form = root.querySelector('form'), inputs = form.elements;
  const feedback = form.querySelector('[role=status]'), save = form.querySelector('[type=submit]');
  const read = () => Object.fromEntries(Object.keys(state.values).map(key => {
    const el = inputs[key];
    return [key, el.type === 'checkbox' ? el.checked : key === 'media_interval' ? Number(el.value) : el.value];
  }));
  function refresh() {
    inputs.media_interval.disabled = !inputs.media_auto.checked;
    inputs.faces_scan_at.disabled = inputs.faces_performance.disabled = !inputs.faces_enabled.checked;
    form.querySelector('[data-clear]').disabled = !inputs.faces_enabled.checked;
    const values = read();
    save.disabled = Object.keys(values).every(k => values[k] === state.values[k]);
    feedback.textContent = save.disabled ? '' : 'Unsaved changes';
  }
  function fill(values) {
    for (const [key, value] of Object.entries(values)) {
      if (inputs[key].type === 'checkbox') inputs[key].checked = value;
      else inputs[key].value = value;
    }
    refresh();
  }
  fill(state.values);
  form.oninput = refresh;
  form.querySelector('[data-clear]').onclick = () => { inputs.faces_scan_at.value = ''; refresh(); };
  form.querySelector('[data-reset]').onclick = () => fill(state.defaults);
  form.onsubmit = async e => {
    e.preventDefault();
    if (save.disabled) return;
    const values = read();
    if (values.media_remove_missing && !state.values.media_remove_missing &&
        !confirm('A partial network share can make files appear missing. Allow scans to remove their catalog entries, face assignments and generated copies?')) return;
    if (!values.faces_protect_named && state.values.faces_protect_named &&
        !confirm('Allow future face scans to change assignments for named people?')) return;
    const enabled = [...inputs].filter(el => !el.disabled);
    enabled.forEach(el => el.disabled = true);
    feedback.textContent = 'Saving…';
    try {
      state = await api('/api/settings', { method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-MemoryLens-Settings': '1' },
        body: JSON.stringify({revision: state.revision, values}) });
      if (state.values.archive_only !== archiveOnly) { location.reload(); return; }
      enabled.forEach(el => el.disabled = false);
      fill(state.values);
      feedback.textContent = 'Settings saved';
    } catch (err) {
      enabled.forEach(el => el.disabled = false);
      feedback.textContent = err.message;
    }
  };
  const panel = root.querySelector('[data-analysis]');
  async function updateProgress() {
    if (!panel.isConnected || currentRoute().section !== 'settings') return;
    try {
      const {progress, speech, paused, error} = await api('/api/vision/status');
      const count = p => p && p.total ? `${Number(p.done).toLocaleString()} of ${Number(p.total).toLocaleString()}` : 'No progress reported';
      panel.innerHTML = `<p>Visual · ${error ? 'Unavailable' : paused ? 'Paused' : count(progress)}</p>
        <p>Speech · ${speech ? count(speech) : 'No index'}</p>`;
    } catch { panel.textContent = 'Progress unavailable'; }
    if (panel.isConnected && currentRoute().section === 'settings') setTimeout(updateProgress, 15000);
  }
  updateProgress();
}
