export function endpoint(value) {
  const match = /^http:\/\/(localhost|[0-9.]+):([1-9]\d{3,4})\/?$/.exec(value.trim());
  if (!match || Number(match[2]) < 1024 || Number(match[2]) > 65535) return null;
  const host = match[1] === 'localhost' ? '127.0.0.1' : match[1];
  const parts = host.split('.');
  if (parts.length !== 4 || parts.some(s => String(Number(s)) !== s || Number(s) > 255)) return null;
  const [a,b] = parts.map(Number);
  if (host !== '127.0.0.1' && a !== 10 && !(a === 192 && b === 168) &&
      !(a === 172 && b >= 16 && b <= 31)) return null;
  return 'http://' + host + ':' + match[2];
}

export function identify(data, expected) {
  if (data?.protocol !== 1 || !/^[a-f0-9]{32}$/.test(data.library))
    return 'This server needs a compatible MemoryLens desktop endpoint.';
  if (expected && data.library !== expected)
    return 'A different library answered. Forget the saved library before switching.';
  return '';
}
