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
for (const ip of ['10.0.2.3', '192.168.1.7', '172.16.1.1', '172.31.255.4'])
  assert.equal(endpoint('http://' + ip + ':8093/'), 'http://' + ip + ':8093');
for (const ip of ['10.1', '10.1.2.256', '10.00.0.1', '172.32.1.1', '172.15.1.1',
  '192.169.0.1', '169.254.3.1', '0.0.0.0', '127.0.0.2', '8.8.8.8', '10.1.2.3@example.org'])
  assert.equal(endpoint('http://' + ip + ':8093'), null);

import { downloadNotice } from '../ui/models.mjs';
for (const [kind, host, terms] of [
  ['faces', 'github.com', /MIT.*Apache/],
  ['visual', 'huggingface.co/immich-app', /no license/],
  ['speech', 'huggingface.co/dropbox-dash', /MIT/]
]) {
  const [source, warning] = downloadNotice(kind, 39000001);
  assert.ok(source.startsWith(host));
  assert.ok(source.endsWith('40 MB'));
  assert.match(warning, terms);
  assert.match(warning, /IP address/);
}
assert.throws(() => downloadNotice('unknown', 100));

import { componentNotice } from '../ui/models.mjs';
const numpy = {name: 'NumPy 2.6.0', size: 10935748};
const speech = {name: 'CTranslate2 4.9.5', size: 2515052};
assert.match(componentNotice([numpy, speech])[0], /NumPy.*CTranslate2.*13[.,]5 MB/);
assert.doesNotMatch(componentNotice([speech])[0], /NumPy/);
assert.match(componentNotice([speech])[1], /files.pythonhosted.org/);
assert.doesNotMatch(componentNotice([numpy])[1], /cuDNN/);
