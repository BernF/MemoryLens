import { endpoint, identify } from './protocol.mjs';

const $ = selector => document.querySelector(selector);
const key = 'memorylens.connection.v1';
let saved, frame, origin, timer, retry, expected;
try { saved = JSON.parse(localStorage.getItem(key)); } catch {}
function reset() {
  clearTimeout(timer);
  clearTimeout(retry);
  frame?.remove();
  frame = null;
  $('main').hidden = false;
  $('aside').hidden = true;
  $('button[type=submit]').disabled = false;
  $('#forget').hidden = !saved && !expected;
}
function fail(message, reconnect = false) {
  reset();
  $('#message').textContent = message;
  if (reconnect) retry = setTimeout(connect, 6000);
}
function connect() {
  reset();
  origin = endpoint($('#address').value);
  if (!origin) return fail('Enter a private address such as http://127.0.0.1:8092.');
  $('#address').value = origin;
  $('button[type=submit]').disabled = true;
  $('#message').textContent = 'Checking your library…';
  frame = document.createElement('iframe');
  frame.title = 'MemoryLens library';
  frame.sandbox = 'allow-scripts allow-same-origin allow-forms allow-modals';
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
    frame.contentWindow.postMessage('memorylens-open', origin);
  } else if (frame.hidden) {
    saved = $('#remember').checked ? {origin, library: expected} : null;
    try {
      if (saved) localStorage.setItem(key, JSON.stringify(saved));
      else localStorage.removeItem(key);
    } catch {}
    $('main').hidden = true;
    $('aside').hidden = frame.hidden = false;
    $('aside span').textContent = 'Connected · ' + origin;
  }
  timer = setTimeout(() => fail('Connection lost. Retrying…', true), 18000);
});
$('form').onsubmit = e => { e.preventDefault(); connect(); };
$('#address').oninput = () => {
  reset();
  $('#message').textContent = 'Connect when ready.';
};
$('#change').onclick = () => fail('Enter a new address for this library or forget it to switch.');
$('#forget').onclick = () => {
  try { localStorage.removeItem(key); } catch {}
  saved = expected = null;
  fail('Connection forgotten on this computer.');
};
if (saved?.library && typeof saved.origin === 'string' && endpoint(saved.origin)) {
  expected = saved.library;
  $('#address').value = saved.origin;
  connect();
}
