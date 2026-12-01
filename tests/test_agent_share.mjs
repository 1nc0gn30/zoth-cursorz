import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const imported = await import('../agent_share.js');
const AS = imported.default || globalThis.AgentShare;

test('parses agent hashes and rejects hostile input', () => {
  assert.equal(AS.parseAgentHash('#agent=1nc0gn30'), '1nc0gn30');
  assert.equal(AS.parseAgentHash('#agent=zoth.v2:x'), 'zoth.v2:x');
  assert.equal(AS.parseAgentHash('#agent='), null);
  assert.equal(AS.parseAgentHash('#agent=a b'), null);
  assert.equal(AS.parseAgentHash('#agent=<img>'), null);
  assert.equal(AS.parseAgentHash('#foo=bar'), null);
  assert.equal(AS.parseAgentHash(''), null);
  assert.equal(AS.parseAgentHash(null), null);
});

test('builds shareable hashes', () => {
  assert.equal(AS.buildAgentHash('1nc0gn30'), '#agent=1nc0gn30');
  assert.equal(AS.buildAgentHash(''), '');
  assert.equal(AS.buildAgentHash('has space'), '');
  assert.equal(AS.buildAgentHash(null), '');
});

test('panel wires agent deep links with textContent-safe handlers', () => {
  for (const f of ['agent_share.js', 'control_panel.html']) {
    assert.ok(fs.existsSync(path.join(ROOT, f)), `missing ${f}`);
  }
  const html = fs.readFileSync(path.join(ROOT, 'control_panel.html'), 'utf8');
  for (const needle of ['agent_share.js', 'btnCopyAgentLink', 'Copy Agent Link', 'deep-flash', 'data-agent', 'applyAgentDeepLink', 'syncAgentHash', 'daemon-pill', 'setDaemonPill']) {
    assert.ok(html.includes(needle), `control_panel.html missing: ${needle}`);
  }
  const start = html.indexOf('function syncAgentHash');
  const end = html.indexOf('function renderCursors');
  assert.ok(start >= 0 && end > start, 'deep-link block locatable');
  const span = html.slice(start, end);
  assert.ok(!/\.innerHTML\s*=/.test(span), 'deep-link path must not use innerHTML');
});
