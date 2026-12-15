// First-party consent controller. Only the production origin may load Google's tag.
(() => {
  'use strict';
  if (window.iipConsentReady) return;
  window.iipConsentReady = true;

  const id = 'G-BV9N14GL2W';
  const key = 'iip-analytics-consent-v1';
  const introHandoffKey = 'iip-analytics-intro-handoff-v1';
  const consentDuration = 180 * 24 * 60 * 60 * 1000;
  const consentVersion = 1;
  const decisions = ['accepted', 'rejected'];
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
  const originalReferrer = document.referrer;
  const attribution = production ? approvedAttribution() : null;
  const denied = {ad_storage: 'denied', ad_user_data: 'denied', ad_personalization: 'denied'};
  const tagSettings = {
    ...attribution,
    page_location: origin + path,
    cookie_domain: 'none', cookie_flags: 'SameSite=Lax;Secure',
    cookie_update: false,
    send_page_view: false,
    allow_google_signals: false, allow_ad_personalization_signals: false,
    allow_enhanced_conversions: false, ads_data_redaction: true
  };
  let active = false;
  let initialized = false;
  let blocked = false;
  let tagRequested = false;
  let tagLoaded = false;
  let storageWriteFailed = false;
  let expiryTimer;
  let choice;
  let syncBanner = () => {};
  const pendingEvents = [];

  function readChoice() {
    if (storageWriteFailed) return null;
    try {
      const record = JSON.parse(localStorage.getItem(key));
      const now = Date.now();
      if (record?.version === consentVersion && decisions.includes(record.decision) &&
          Number.isSafeInteger(record.decidedAt) && Number.isSafeInteger(record.expiresAt) &&
          record.decidedAt > 0 && record.decidedAt <= now &&
          record.expiresAt - record.decidedAt === consentDuration && record.expiresAt > now) {
        return record;
      }
    } catch { /* Unavailable storage and invalid records require a new choice. */ }
    return null;
  }

  function tag() { window.dataLayer.push(arguments); }

  function approvedAttribution() {
    // The tag can read the address and document referrer independently of the
    // config overrides. Do not load it if either contains unapproved data.
    if (!(section || pages.includes(path))) return null;
    const referrer = originalReferrer;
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
      location.search === originalSearch && document.referrer === originalReferrer &&
      (!location.hash || allowedFragment.test(location.hash));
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
    const labels = location.hostname.split('.');
    const domains = ['', '; Domain=' + location.hostname];
    // Older versions of the tag could create first-party cookies on a parent
    // domain. The browser rejects scopes outside this host's cookie ancestry,
    // including public suffixes.
    for (let index = 1; index < labels.length - 1; index++) {
      domains.push('; Domain=' + labels.slice(index).join('.'));
    }
    const analyticsCookies = new Set(['_ga', '_ga_' + id.slice(2)]);
    for (const pair of cookies.split(';')) {
      const name = pair.split('=')[0].trim();
      if (!analyticsCookies.has(name)) continue;
      for (const prefix of paths) {
        for (const domain of domains) {
          document.cookie = name + '=; Max-Age=0; Path=' + prefix + domain + '; Secure';
        }
      }
    }
  }

  function deactivate() {
    window['ga-disable-' + id] = true;
    if (active && initialized) {
      tag('consent', 'update', {...denied, analytics_storage: 'denied'});
    }
    active = false;
    pendingEvents.length = 0;
    try { sessionStorage.removeItem(introHandoffKey); } catch { /* Storage unavailable. */ }
    clearCookies();
  }

  function currentTagSettings() {
    // The stream cookie can be refreshed by Google even with cookie_update
    // disabled. Configure the remaining lifetime so a new visit does not
    // start another 180-day window.
    const secondsLeft = Math.floor(choice.expiresAt / 1000) - Math.ceil(Date.now() / 1000);
    return {...tagSettings, cookie_expires: Math.max(1, secondsLeft)};
  }

  function apply() {
    if (!production) return;
    blocked ||= !safeAddress();
    if (choice?.decision !== 'accepted' || blocked) {
      deactivate();
      return;
    }
    if (!tagRequested) {
      tagRequested = true;
      window['ga-disable-' + id] = true;
      window.dataLayer = window.dataLayer || [];
      tag('consent', 'default', {...denied, analytics_storage: 'denied'});
      // Install global defaults before the downloaded tag can process any
      // commands. Enhanced measurement must share the same page context.
      tag('set', currentTagSettings());
      const script = document.createElement('script');
      script.async = true;
      script.referrerPolicy = 'no-referrer';
      script.src = 'https://www.googletagmanager.com/gtag/js?id=' + id;
      // A request already in flight can finish after withdrawal. Hold the
      // grant, config and events until load and recheck persisted consent.
      script.onload = () => {
        tagLoaded = true;
        sync();
      };
      document.head.append(script);
    }
    if (!tagLoaded || active) return;
    window['ga-disable-' + id] = false;
    active = true;
    const settings = currentTagSettings();
    tag('set', settings);
    if (initialized) {
      tag('consent', 'update', {...denied, analytics_storage: 'granted'});
      return;
    }
    initialized = true;
    tag('js', new Date());
    tag('config', id, settings);
    tag('consent', 'update', {...denied, analytics_storage: 'granted'});
    tag('event', 'page_view', {...attribution, page_location: tagSettings.page_location});
    if (path === '/books/' + book + '/') tag('event', 'view_book', {book_id: book});
    if (path === overview) tag('event', 'view_course', {course_id: course});
    sendIntroHandoff();
    for (const [name, params] of pendingEvents.splice(0)) tag('event', name, params);
  }

  function sendIntroHandoff() {
    let handoff;
    try {
      const saved = sessionStorage.getItem(introHandoffKey);
      sessionStorage.removeItem(introHandoffKey);
      handoff = JSON.parse(saved);
    } catch { return; }
    const age = Date.now() - handoff?.at;
    if (section !== 'module-1' || handoff?.decision !== choice.decidedAt ||
        !(age >= 0 && age < 30000)) return;
    tag('event', 'lesson_complete', {
      course_id: course, module_id: 'introduction', lesson_id: '4',
      page_location: origin + overview + 'introduction/'
    });
  }

  function sync() {
    const previous = choice;
    choice = readChoice();
    if (previous && previous.expiresAt !== choice?.expiresAt) pendingEvents.length = 0;
    apply();
    clearTimeout(expiryTimer);
    if (production && choice) {
      // Browsers cap a single timer at roughly 25 days.
      expiryTimer = setTimeout(sync, Math.min(2147483647, Math.max(0, choice.expiresAt - Date.now())));
    }
    if (previous?.decision !== choice?.decision || previous?.expiresAt !== choice?.expiresAt) syncBanner();
  }

  function canRecord() {
    if (!tagRequested) return false;
    if (!safeAddress() || !choice || choice.expiresAt <= Date.now()) sync();
    return !blocked && choice?.decision === 'accepted';
  }

  function recordEvent(name, params) {
    if (active) tag('event', name, params);
    else if (!tagLoaded) pendingEvents.push([name, params]);
  }

  document.addEventListener('click', event => {
    if (!canRecord()) return;
    const link = event.target.closest('a');
    if (!link) return;
    if (link.href === 'https://www.amazon.com/dp/B0HRDMJ88V') {
      recordEvent('amazon_click', {book_id: book});
    }
    // Blob URLs have no extension for Enhanced measurement to match.
    if (modules.includes(section) && link.protocol === 'blob:' && link.download) {
      recordEvent('file_download', {course_id: course, module_id: section});
    }
  }, true);

  window.addEventListener('iip-milestone', ({detail}) => {
    if (!section || !detail || !canRecord()) return;
    const params = {course_id: course};
    switch (detail.type) {
      case 'course_start':
      case 'course_complete':
        recordEvent(detail.type, params);
        break;
      case 'module_complete':
        if (modules.includes(section)) recordEvent('module_complete', {...params, module_id: section});
        break;
      case 'lesson_complete':
        if (['1','2','3','4'].includes(detail.lesson)) {
          if (section === 'introduction' && detail.lesson === '4') {
            // The intro immediately opens Module 1 when this step completes.
            // Hand off once to that document to avoid queuing this event
            // just before the known navigation. Leave learner navigation
            // independent of the tag and bind the marker to current consent.
            try {
              sessionStorage.setItem(introHandoffKey, JSON.stringify({at: Date.now(), decision: choice.decidedAt}));
              return;
            } catch { /* If tab storage is unavailable, try on this page. */ }
          }
          recordEvent('lesson_complete', {...params, module_id: section, lesson_id: detail.lesson});
        }
    }
  });

  if (production) {
    // pushState and replaceState do not emit popstate. Recheck the address
    // synchronously after either method changes it.
    for (const method of ['pushState', 'replaceState']) {
      const original = history[method];
      history[method] = function (...args) {
        const result = original.apply(this, args);
        if (!safeAddress()) sync();
        return result;
      };
    }
    for (const event of ['hashchange', 'popstate', 'pageshow', 'focus']) {
      window.addEventListener(event, sync);
    }
    document.addEventListener('visibilitychange', sync);
    document.addEventListener('resume', sync);
    window.addEventListener('storage', event => {
      if (event.key === key || event.key === null) sync();
    });
  }
  sync();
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
      panel.querySelector('#iip-choice').textContent = choice ? 'Current choice: ' + choice.decision + '.' : '';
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
      const decision = event.target.value;
      if (!decisions.includes(decision)) return;
      const decidedAt = Date.now();
      let stored = false;
      try {
        localStorage.setItem(key, JSON.stringify({
          version: consentVersion, decision, decidedAt, expiresAt: decidedAt + consentDuration
        }));
        stored = true;
      } catch {
        // Do not leave an older opt-in behind if a preference write fails.
        try { localStorage.removeItem(key); } catch { /* Storage unavailable. */ }
      }
      const restoreFocus = editing;
      storageWriteFailed = !stored;
      sync();
      show(production && !choice);
      const saved = stored && choice?.decision === decision;
      status.textContent = saved ? 'Analytics ' + decision + '.' : 'Analytics is disabled. Preference could not be saved.';

      if (!saved && production) {
        panel.querySelector('#iip-choice').textContent = status.textContent;
        return;
      }
      if (restoreFocus) trigger.focus();
      else {
        const next = document.querySelector('header a, main a');
        next?.focus({preventScroll: true});
      }
      editing = false;
    });
    syncBanner = () => {
      editing = false;
      show(production && !choice);
      status.textContent = '';
    };
  });
})();
