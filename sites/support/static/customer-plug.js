/* Authenticate before initializing: an unavailable member session never becomes anonymous. */
(() => {
  'use strict';
  const root = document.querySelector('#customer-plug');
  if (!root) return;
  const button = root.querySelector('button');
  const status = root.querySelector('[role="status"]');
  let ready = false;
  let initializing = null;
  let generation = 0;
  let initialized = false;

  async function sessionToken() {
    const response = await fetch(root.dataset.sessionUrl, {
      method: 'POST', credentials: 'same-origin', cache: 'no-store',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded', 'Accept': 'application/json' },
      body: new URLSearchParams({ csrf: root.dataset.csrf }),
    });
    if (!response.ok) throw new Error('Chat authentication unavailable');
    const data = await response.json();
    if (!data.access_token) throw new Error('Missing chat session');
    return data.access_token;
  }

  function sdk() {
    if (window.plugSDK) return Promise.resolve(window.plugSDK);
    return new Promise((resolve, reject) => {
      const script = document.createElement('script');
      script.src = 'https://plug-platform.devrev.ai/static/plug.js';
      script.onload = () => window.plugSDK ? resolve(window.plugSDK) : reject(new Error('Chat SDK unavailable'));
      script.onerror = () => { script.remove(); reject(new Error('Chat SDK unavailable')); };
      document.head.appendChild(script);
    });
  }

  async function initialize() {
    const current = ++generation;
    root.hidden = true;
    button.disabled = true;
    status.textContent = 'チャットを準備しています…';
    const token = await sessionToken();
    const plug = await sdk();
    if (initialized) await stop();
    if (current !== generation) return;
    await new Promise((resolve, reject) => {
      const timer = setTimeout(() => reject(new Error('Chat readiness timed out')), 20000);
      try {
        const result = plug.init({
          app_id: root.dataset.appId, session_token: token, fetchSessionToken: sessionToken,
          locale: 'ja-JP', theme: 'light', accent_color: '#174080',
          enable_session_recording: false, enable_default_launcher: true,
          widget_alignment: 'right',
          spacing: { bottom: '20px', side: '20px' },
        });
        initialized = true;
        plug.onEvent(event => {
          if (current !== generation) return;
          if (event.type === 'ON_PLUG_WIDGET_READY') {
            clearTimeout(timer);
            ready = true;
            root.dataset.ready = 'true';
            button.disabled = false;
            status.textContent = 'チャットでお問い合わせいただけます。';
            resolve();
          }
        });
        Promise.resolve(result).catch(error => { clearTimeout(timer); reject(error); });
      } catch (error) { clearTimeout(timer); reject(error); }
    });
  }

  function start() {
    if (initializing) return initializing;
    initializing = initialize().catch(() => {
      ready = false;
      root.dataset.ready = 'false';
      root.hidden = false;
      button.disabled = false;
      status.textContent = 'チャットを開始できませんでした。もう一度お試しください。';
    }).finally(() => { initializing = null; });
    return initializing;
  }

  button.addEventListener('click', async () => {
    if (!ready) await start();
    if (ready) window.plugSDK.toggleWidget(true);
  });
  async function stop() {
    if (!initialized) return;
    try { await window.plugSDK?.shutdown(); } catch {}
    initialized = false;
  }

  const logout = document.querySelector('form[action="/support/logout"]');
  logout?.addEventListener('submit', async event => {
    event.preventDefault();
    ++generation;
    try { await stop(); } finally { logout.submit(); }
  });
  window.addEventListener('pagehide', () => { ++generation; stop(); });
  window.addEventListener('pageshow', event => { if (event.persisted) { ready = false; start(); } });
  start();
})();
