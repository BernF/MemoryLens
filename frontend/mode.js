// The selection lives only in this document. Tabs and devices stay independent.
window.archiveOnly = window.desktopClient = true;
window.libraryMode = location.pathname === '/editor' ? 'editor' : 'viewer';
window.desktopDates = window.libraryMode === 'editor';
if (window === parent) history.replaceState(null, '', '/' + location.hash);
window.libraryGrant = fetch('/desktop/mode', {
  method: 'POST', headers: {'Content-Type': 'application/json'},
  body: JSON.stringify({mode: window.libraryMode})
}).then(async response => {
  if (!response.ok) throw Error('This mode is unavailable.');
  return (await response.json()).key;
}).catch(() => {
  if (window === parent) location.replace('/');
  return null;
});

if (window === parent) {
  document.addEventListener('DOMContentLoaded', () => {
    const change = document.querySelector('#libraryModeSwitch');
    change.textContent = window.libraryMode === 'editor' ? 'Editor ▾' : 'Viewer ▾';
    change.hidden = false;
    change.onclick = event => {
      event.preventDefault();
      location.reload();
    };
  });
}
