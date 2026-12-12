// First-party consent controller. Only the production origin may load Google's tag.
(() => {
  'use strict';
  if (window.iipConsentReady) return;
  window.iipConsentReady = true;

  const id = 'G-BV9N14GL2W';
  const key = 'iip-analytics-consent-v1';
  const origin = 'https://ideasintopractice.github.io';
  const book = 'ai-powered-project-manager';
  const course = 'ai-project-planning';
  const overview = '/learn/courses/' + course + '/';
  const path = location.pathname.replace(/\/index\.html$/, '/');
  const modules = Array.from({length: 6}, (_, i) => 'module-' + (i + 1));
  const sections = ['introduction', ...modules];
  const section = sections.find(name => path === overview + name + '/');
  const pages = ['/', '/books/', '/books/' + book + '/', '/books/ai-powered-pm/',
    '/learn/', '/learn/courses/', '/learn/my-learning/', overview, '/privacy/'];
  const production = location.origin === origin;
  // Enhanced measurement can inspect the address independently. Skip untrusted
  // landing parameters rather than rewriting the visitor's URL or course state.
  const safeAddress = (section || pages.includes(path)) &&
    (!location.search || (section === 'introduction' && /^\?step=[0-3]$/.test(location.search)) ||
      (modules.includes(section) && /^\?page=(?:[1-4]|assignment|resources|builder)$/.test(location.search))) &&
    (!location.hash || /^#(?:main|books|about|resources|top|labs|start|faq)$/.test(location.hash));
  const denied = {ad_storage: 'denied', ad_user_data: 'denied', ad_personalization: 'denied'};
  let active = false;
  let initialized = false;
  let choice = readChoice();

  function readChoice() {
    try {
      const value = localStorage.getItem(key);
      return ['accepted', 'rejected'].includes(value) ? value : null;
    } catch { return null; }
  }

  function tag() { window.dataLayer.push(arguments); }

  function clearCookies() {
    let cookies;
    try { cookies = document.cookie; } catch { return; }
    const paths = new Set(['/']);
    let current = '';
    for (const part of location.pathname.split('/').filter(Boolean)) {
      current += '/' + part;
      paths.add(current);
      paths.add(current + '/');
    }
    for (const pair of cookies.split(';')) {
      const name = pair.split('=')[0].trim();
      if (!/^_(?:ga(?:_[\w-]+)?|gid|gat(?:_[\w-]+)?)$/.test(name)) continue;
      for (const prefix of paths) {
        for (const domain of ['', '; Domain=' + location.hostname]) {
          document.cookie = name + '=; Max-Age=0; Path=' + prefix + domain + '; Secure';
        }
      }
    }
  }

  function apply() {
    if (!production) return;
    if (choice !== 'accepted') {
      window['ga-disable-' + id] = true;
      if (active) {
        active = false;
        tag('consent', 'update', {...denied, analytics_storage: 'denied'});
      }
      clearCookies();
      return;
    }
    if (active || !safeAddress) return;
    window['ga-disable-' + id] = false;
    active = true;
    if (initialized) {
      tag('consent', 'update', {...denied, analytics_storage: 'granted'});
      return;
    }
    initialized = true;
    window.dataLayer = window.dataLayer || [];
    tag('consent', 'default', {...denied, analytics_storage: 'denied'});
    tag('consent', 'update', {...denied, analytics_storage: 'granted'});
    tag('js', new Date());
    tag('config', id, {
      page_location: origin + path, page_referrer: 'about:blank',
      ignore_referrer: true, cookie_domain: 'none', cookie_flags: 'SameSite=Lax;Secure',
      allow_google_signals: false, allow_ad_personalization_signals: false,
      allow_enhanced_conversions: false, ads_data_redaction: true
    });
    const script = document.createElement('script');
    script.async = true;
    script.referrerPolicy = 'no-referrer';
    script.src = 'https://www.googletagmanager.com/gtag/js?id=' + id;
    document.head.append(script);
    // Config sends the single automatic page view. Never replay past actions.
    if (path === '/books/' + book + '/') tag('event', 'view_book', {book_id: book});
    if (path === overview) tag('event', 'view_course', {course_id: course});
  }

  document.addEventListener('click', event => {
    if (!active) return;
    const link = event.target.closest('a');
    if (!link) return;
    if (link.href === 'https://www.amazon.com/dp/B0HRDMJ88V') {
      tag('event', 'amazon_click', {book_id: book});
    }
    // Blob URLs have no extension for Enhanced measurement to match.
    if (modules.includes(section) && link.protocol === 'blob:' && link.download) {
      tag('event', 'file_download', {course_id: course, module_id: section});
    }
  }, true);

  window.addEventListener('iip-milestone', ({detail}) => {
    if (!active || !section || !detail) return;
    const params = {course_id: course};
    switch (detail.type) {
      case 'course_start':
      case 'course_complete':
        tag('event', detail.type, params);
        break;
      case 'module_complete':
        if (modules.includes(section)) tag('event', 'module_complete', {...params, module_id: section});
        break;
      case 'lesson_complete':
        if (['1','2','3','4'].includes(detail.lesson)) {
          tag('event', 'lesson_complete', {...params, module_id: section, lesson_id: detail.lesson});
        }
    }
  });

  apply();
  document.addEventListener('DOMContentLoaded', () => {
    const panel = document.createElement('section');
    panel.id = 'iip-consent';
    panel.setAttribute('aria-labelledby', 'iip-consent-title');
    panel.innerHTML = `
      <div><h2 id="iip-consent-title" tabindex="-1">Analytics cookies</h2>
        <p>May we use Google Analytics to understand visits, downloads and course progress?
        Your exercises and saved learning progress work either way. <a href="/privacy/">Privacy Policy</a></p>
        <p id="iip-choice"></p>
      </div>
      <div class="iip-options">
        <button type="button" value="accepted">Accept analytics</button>
        <button type="button" value="rejected">Reject analytics</button>
      </div>`;
    const trigger = document.getElementById('iip-preferences');
    const status = document.getElementById('iip-status');
    function show(open) {
      panel.hidden = !open;
      trigger.setAttribute('aria-expanded', String(open));
      panel.querySelector('#iip-choice').textContent = choice ? 'Current choice: ' + choice + '.' : '';
    }
    show(production && !choice);
    document.body.prepend(panel);
    let editing = false;
    trigger.onclick = () => {
      editing = true;
      show(true);
      panel.querySelector('h2').focus();
    };
    panel.addEventListener('click', event => {
      if (!event.target.matches('button')) return;
      choice = event.target.value;
      let stored = false;
      try {
        localStorage.setItem(key, choice);
        stored = true;
      } catch {
        // Do not leave an older opt-in behind if a preference write fails.
        try { localStorage.removeItem(key); } catch { /* Storage unavailable. */ }
      }
      apply();
      show(false);
      status.textContent = 'Analytics ' + choice + '.' + (stored ? '' : ' Preference could not be saved.');
      if (editing) trigger.focus();
      else {
        const next = document.querySelector('header a, main a');
        next?.focus({preventScroll: true});
      }
      editing = false;
    });
    function sync() {
      choice = readChoice();
      editing = false;
      apply();
      show(production && !choice);
      status.textContent = '';
    }
    window.addEventListener('storage', event => {
      if (event.key === key || event.key === null) sync();
    });
    window.addEventListener('pageshow', event => { if (event.persisted) sync(); });
  });
})();
