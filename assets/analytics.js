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
  // Campaign links use a controlled vocabulary. Keep new values generic and
  // review them before adding them here. Each source has approved mediums.
  const campaignSources = new Map([
    ['linkedin', ['social', 'paid_social']],
    ['pinterest', ['social', 'paid_social']]
  ]);
  const campaignFields = new Map([
    ['utm_campaign', {field: 'campaign_name', values: ['ideas-into-practice', 'books', 'academy', 'ai-project-planning']}],
    ['utm_content', {field: 'campaign_content', values: ['post', 'profile', 'pin']}],
    ['utm_term', {field: 'campaign_term', values: ['ai-project-management', 'project-planning', 'project-estimation']}]
  ]);
  const referrerOrigins = new Set([
    'https://linkedin.com/', 'https://www.linkedin.com/', 'https://lnkd.in/',
    'https://pinterest.com/', 'https://www.pinterest.com/', 'https://pin.it/',
    'https://google.com/', 'https://www.google.com/', 'https://www.google.co.uk/',
    'https://www.google.ca/', 'https://www.google.com.au/', 'https://www.google.co.in/',
    'https://bing.com/', 'https://www.bing.com/', 'https://duckduckgo.com/'
  ]);
  const allowedFragment = /^#(?:main|books|about|resources|top|labs|start|faq|iip-preferences)$/;
  const originalSearch = location.search;
  const attribution = production ? approvedAttribution() : null;
  const denied = {ad_storage: 'denied', ad_user_data: 'denied', ad_personalization: 'denied'};
  let active = false;
  let initialized = false;
  let blocked = false;
  let choice = readChoice();

  function readChoice() {
    try {
      const value = localStorage.getItem(key);
      return ['accepted', 'rejected'].includes(value) ? value : null;
    } catch { return null; }
  }

  function tag() { window.dataLayer.push(arguments); }

  function approvedAttribution() {
    // The tag can read the address and document referrer independently of the
    // config overrides. Do not load it if either contains unapproved data.
    if (!(section || pages.includes(path))) return null;
    const referrer = document.referrer;
    const referred = referrerOrigins.has(referrer);
    if (referrer && !referred && referrer !== origin + '/') return null;
    const result = {page_referrer: referred ? referrer : 'about:blank', ignore_referrer: !referred};
    const query = new Map();
    for (const pair of originalSearch ? originalSearch.slice(1).split('&') : []) {
      if (!/^[a-z_]+=[a-z0-9_-]+$/.test(pair)) return null;
      const [name, value] = pair.split('=');
      if (query.has(name)) return null;
      query.set(name, value);
    }
    for (const [name, value] of query) {
      if (name === 'step' && section === 'introduction' && /^[0-3]$/.test(value)) continue;
      if (name === 'page' && modules.includes(section) && /^(?:[1-4]|assignment|resources|builder)$/.test(value)) continue;
      if (name === 'utm_source' || name === 'utm_medium') continue;
      const field = campaignFields.get(name);
      if (!field?.values.includes(value)) return null;
      result[field.field] = value;
    }
    if (result.campaign_name || result.campaign_content || result.campaign_term ||
        query.has('utm_source') || query.has('utm_medium')) {
      const source = query.get('utm_source');
      const medium = query.get('utm_medium');
      if (!campaignSources.get(source)?.includes(medium) || !result.campaign_name) return null;
      result.campaign_source = source;
      result.campaign_medium = medium;
    }
    return result;
  }

  function safeAddress() {
    return attribution && location.pathname.replace(/\/index\.html$/, '/') === path &&
      location.search === originalSearch && (!location.hash || allowedFragment.test(location.hash));
  }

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
    blocked ||= !safeAddress();
    if (choice !== 'accepted') {
      window['ga-disable-' + id] = true;
      if (active) {
        active = false;
        tag('consent', 'update', {...denied, analytics_storage: 'denied'});
      }
      clearCookies();
      return;
    }
    if (blocked) {
      window['ga-disable-' + id] = true;
      return;
    }
    if (active) return;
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
      ...attribution, page_location: origin + path,
      cookie_domain: 'none', cookie_flags: 'SameSite=Lax;Secure',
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
    if (!active || blocked || !safeAddress()) return;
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
    if (!active || blocked || !safeAddress() || !section || !detail) return;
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

  // This site uses static pages and ordinary anchor links. If a fragment
  // changes, recheck it before any tag listener can act on the new address.
  window.addEventListener('hashchange', apply);
  window.addEventListener('popstate', apply);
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
