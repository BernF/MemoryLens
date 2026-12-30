import assert from 'node:assert/strict';
import { endpoint, identify } from '../ui/protocol.mjs';
assert.equal(endpoint('http://localhost:8092/'), 'http://127.0.0.1:8092');
for (const url of ['https://example.org', 'http://127.0.0.1:8092/other',
  'http://localhost:80000', 'http://localhost:8092@example.org', 'http://localhost:8092?secret'])
  assert.equal(endpoint(url), null);
const message = {protocol: 1, library: 'a'.repeat(32)};
assert.equal(identify(message), '');
assert.ok(identify(message, 'b'.repeat(32)));
assert.ok(identify({...message, protocol: 2}));
