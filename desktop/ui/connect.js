import { endpoint, identify } from './protocol.mjs';

const $ = selector => document.querySelector(selector);
const key = 'memorylens.connection.v1';
let saved, frame, origin, timer, retry, expected;
const modeKey = 'memorylens.mode.v1';
const invoke = window.__TAURI__?.core.invoke;
let available = false, personal = false, generation = 0;
try { saved = JSON.parse(localStorage.getItem(key)); } catch {}
function reset() {
  generation++;
  $('#personal').disabled = false;
  $('#shared').disabled = false;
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
  if (reconnect) retry = setTimeout(personal ? openPersonal : connect, 6000);
}
function choose() {
  reset();
  personal = false;
  expected = saved?.library;
  $('#choice').hidden = !available;
  $('#connection').hidden = available;
  $('#message').textContent = '';
}
function shared() {
  reset();
  personal = false;
  expected = saved?.library;
  $('#choice').hidden = true;
  $('#connection').hidden = false;
  $('#back').hidden = !available;
  $('#message').textContent = 'Use the private desktop port on this computer.';
}
async function openPersonal() {
  reset();
  const request = generation;
  personal = true;
  $('#personal').disabled = $('#shared').disabled = true;
  $('#message').textContent = 'Opening your personal library…';
  try {
    const [port, library] = await invoke('start_personal');
    if (request !== generation) return;
    expected = library;
    connect('http://127.0.0.1:' + port);
  } catch {
    if (request === generation) fail('Could not open your personal library. Check storage and installation.');
  }
}
function connect(address) {
  reset();
  origin = endpoint(address || $('#address').value);
  if (!origin) return fail('Enter a private address such as http://127.0.0.1:8092.');
  if (!personal) $('#address').value = origin;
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
    $('aside span').textContent = personal ? 'Personal library · This computer' : 'Connected · ' + origin;
  }
  timer = setTimeout(() => fail('Connection lost. Retrying…', true), 18000);
});
$('form').onsubmit = e => { e.preventDefault(); connect(); };
$('#address').oninput = () => {
  reset();
  $('#message').textContent = 'Connect when ready.';
};
$('#change').onclick = choose;
$('#back').onclick = choose;
$('#personal').onclick = openPersonal;
$('#shared').onclick = shared;
$('#forget').onclick = () => {
  try { localStorage.removeItem(key); } catch {}
  saved = expected = null;
  fail('Connection forgotten on this computer.');
};
async function initialize() {
  let mode;
  try { available = await invoke('personal_available'); } catch {}
  try { mode = localStorage.getItem(modeKey); } catch {}
  if (saved?.library && typeof saved.origin === 'string' && endpoint(saved.origin)) {
    $('#address').value = saved.origin;
  } else saved = null;
  if (available && (mode === 'personal' || !saved)) {
    choose();
    if (mode === 'personal') await openPersonal();
  } else {
    shared();
    if (saved) connect();
  }
}
initialize();
