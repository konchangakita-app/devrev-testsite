const test = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const source = fs.readFileSync('sites/support/static/customer-plug.js', 'utf8');

async function fixture(authOK = true) {
  const handlers = {};
  const calls = [];
  const status = { textContent: '' };
  const button = { disabled: true, addEventListener: (name, cb) => { handlers[name] = cb; } };
  const logout = { addEventListener: (_, cb) => { handlers.logout = cb; }, submit: () => calls.push('logout') };
  const root = { dataset: { appId: 'public-app', sessionUrl: '/support/customer/plug/session-token', csrf: 'form-csrf' },
    querySelector: selector => selector === 'button' ? button : status };
  let initialized = false;
  let callback;
  const plugSDK = {
    shutdown: async () => { if (!initialized) throw Error('not initialized'); calls.push('shutdown'); initialized = false; },
    init: options => {
      assert.equal(options.session_token, 'own-short-token');
      assert.equal(options.enable_session_recording, false);
      assert.equal(options.custom_launcher_selector, undefined);
      assert.equal(options.enable_default_launcher, true);
      assert.equal(typeof options.fetchSessionToken, 'function');
      initialized = true; calls.push('init');
      queueMicrotask(() => callback?.({ type: 'ON_PLUG_WIDGET_READY' }));
    },
    onEvent: cb => { if (!initialized) throw Error('not initialized'); callback = cb; },
    toggleWidget: (open, view) => { assert.equal(view, undefined); calls.push(open ? 'open' : 'close'); },
  };
  vm.runInNewContext(source, {
    window: { plugSDK, addEventListener: () => {} },
    document: { querySelector: s => s === '#customer-plug' ? root : logout },
    URLSearchParams, setTimeout, clearTimeout,
    fetch: async (_, options) => {
      assert.equal(options.method, 'POST');
      assert.equal(options.credentials, 'same-origin');
      assert.equal(options.body.get('csrf'), 'form-csrf');
      return { ok: authOK, json: async () => ({ access_token: 'own-short-token' }) };
    },
  });
  await new Promise(resolve => setImmediate(resolve));
  return { root, button, status, handlers, calls };
}

test('initializes authenticated SDK before registering callbacks; opens and shuts down on logout', async () => {
  const f = await fixture();
  assert.equal(f.root.dataset.ready, 'true');
  assert.equal(f.button.disabled, false);
  assert.equal(f.root.hidden, true);
  await f.handlers.click();
  assert.deepEqual(f.calls, ['init', 'open']);
  await f.handlers.logout({ preventDefault() {} });
  assert.deepEqual(f.calls, ['init', 'open', 'shutdown', 'logout']);
});

test('failed member authentication never initializes an anonymous widget', async () => {
  const f = await fixture(false);
  assert.equal(f.root.dataset.ready, 'false');
  assert.equal(f.root.hidden, false);
  assert.equal(f.button.disabled, false);
  assert.deepEqual(f.calls, []);
  assert.match(f.status.textContent, /もう一度/);
});
