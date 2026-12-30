export function endpoint(value) {
  const match = /^http:\/\/(?:localhost|127\.0\.0\.1):([1-9]\d{3,4})\/?$/i.exec(value.trim());
  if (!match || Number(match[1]) < 1024 || Number(match[1]) > 65535) return null;
  return 'http://127.0.0.1:' + match[1];
}

export function identify(data, expected) {
  if (data?.protocol !== 1 || !/^[a-f0-9]{32}$/.test(data.library))
    return 'This server needs a compatible MemoryLens desktop endpoint.';
  if (expected && data.library !== expected)
    return 'A different library answered. Forget the saved library before switching.';
  return '';
}
