(() => {
  if (window === parent) return;
  const probe = location.pathname === '/desktop/connect';
  if (probe) window.addEventListener('message', event => {
    if (event.source === parent && event.data === 'memorylens-open' &&
        ['tauri://localhost', 'http://tauri.localhost', 'https://tauri.localhost'].includes(event.origin))
      location.replace('/');
  });
  async function announce() {
    try {
      const response = await fetch('/desktop/status', {cache: 'no-store'});
      if (response.ok) parent.postMessage({...await response.json(), probe}, '*');
    } catch { /* The shell handles missed heartbeats. */ }
  }
  announce();
  setInterval(announce, 5000);
})();
