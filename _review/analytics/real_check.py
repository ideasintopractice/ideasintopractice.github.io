#!/usr/bin/env python3
"""Isolated Chromium GA4 QA. Run from the repo root with Python Playwright,
Chromium, OpenSSL and libseccomp.

Pass --measurement-id for the owner-authorized QA stream and --origin for
its reserved HTTPS .example hostname. The preflight is offline. After it
passes, the suite sends fictional events to the selected QA stream.
"""
import argparse
import base64
from collections import Counter
from contextlib import contextmanager
import ctypes as C
from datetime import datetime, timezone
import errno
import gzip
from http.client import HTTPSConnection
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qsl, unquote, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

PROD = 'G-BV9N14GL2W'
PROD_HOST = 'ideasintopractice.github.io'
DAYS = 15552000
KEY = 'iip-analytics-consent-v1'
CANARY = 'IIP_PRIVATE_QA'
COURSE = '/learn/courses/ai-project-planning/'
BOOK = '/books/ai-powered-project-manager/'
HOSTS = {'www.google-analytics.com', 'region1.google-analytics.com',
         'analytics.google.com', 'region1.analytics.google.com'}
PRIVATE_FIELDS = {'uid', 'user_id', 'up', 'em', 'ph', 'email', 'gclid', 'dclid', 'gbraid', 'wbraid'}


def socket_lock():
    """Inherited kernel filter. Chromium can use Unix IPC, but cannot connect
    to other processes or create any Internet or packet socket."""
    library = C.CDLL('libseccomp.so.2')
    library.seccomp_init.argtypes = [C.c_uint32]
    library.seccomp_init.restype = C.c_void_p
    library.seccomp_syscall_resolve_name.argtypes = [C.c_char_p]
    library.seccomp_rule_add.argtypes = [C.c_void_p, C.c_uint32, C.c_int, C.c_uint]
    library.seccomp_load.argtypes = [C.c_void_p]

    class Compare(C.Structure):
        _fields_ = [('argument', C.c_uint), ('operator', C.c_int),
                    ('operand', C.c_uint64), ('mask', C.c_uint64)]

    library.seccomp_rule_add_array.argtypes = [
        C.c_void_p, C.c_uint32, C.c_int, C.c_uint, C.POINTER(Compare)]
    ctx = library.seccomp_init(0x7fff0000)
    denied = 0x50000 | errno.EPERM
    assert ctx
    for call in ('socket', 'socketpair'):
        number = library.seccomp_syscall_resolve_name(call.encode())
        rule = Compare(0, 1, socket.AF_UNIX, 0)
        assert number >= 0 and library.seccomp_rule_add_array(ctx, denied, number, 1, C.byref(rule)) == 0
    for call in ('connect', 'io_uring_setup', 'io_uring_enter', 'io_uring_register'):
        number = library.seccomp_syscall_resolve_name(call.encode())
        assert number >= 0 and library.seccomp_rule_add(ctx, denied, number, 0) == 0
    assert library.seccomp_load(ctx) == 0


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *_):
        return None


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


@contextmanager
def local_site(temp, site, hostname):
    key, cert = temp/'qa.key', temp/'qa.pem'
    subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes',
                    '-days', '1', '-subj', '/CN='+hostname, '-addext',
                    'subjectAltName=DNS:'+hostname, '-keyout', str(key), '-out', str(cert)],
                   check=True, capture_output=True)
    with ThreadingHTTPServer(('127.0.0.1', 0), lambda *a: QuietHandler(*a, directory=site)) as server:
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.load_cert_chain(cert, key)
        server.socket = tls.wrap_socket(server.socket, server_side=True)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield server.server_port, ssl.create_default_context(cafile=str(cert))
        finally:
            server.shutdown()
            thread.join()


def expand(value):
    for _ in range(8):
        clean = unquote(value, errors='strict')
        clean = re.sub(r'\\u([0-9a-fA-F]{4})', lambda m: chr(int(m[1], 16)), clean)
        if clean == value:
            return clean
        value = clean
    raise ValueError('Excessive encoding')


def fields_only(fields):
    """Drop client IDs, cookie values and other high-cardinality fields."""
    public = {'en', 'dl', 'dr', 'cs', 'cm', 'cn', 'cc', 'ck', 'gcs', 'gcd', 'npa',
              'ep.course_id', 'ep.module_id', 'ep.lesson_id', 'ep.book_id',
              'ep.file_extension'}
    return {key: value for key, value in fields.items() if key in public}


class Broker:
    def __init__(self, qa, origin, port, tls):
        self.qa, self.origin, self.port, self.tls = qa, origin, port, tls
        self.hostname = urlsplit(origin).hostname
        self.tag = 'https://www.googletagmanager.com/gtag/js?id='+qa
        self.page_paths = {
            '/', '/books/', BOOK, '/books/ai-powered-pm/', '/privacy/',
            '/learn/', '/learn/courses/', '/learn/my-learning/', COURSE,
            COURSE+'introduction/', *(COURSE+f'module-{n}/' for n in range(1,7))
        }
        self.log, self.events, self.rejected_pages = [], [], []
        self.forward = False
        self.opener = build_opener(NoRedirect())

    def classify(self, url, method, headers, body):
        parts = urlsplit(url)
        if parts.scheme != 'https' or parts.netloc != parts.hostname or parts.fragment:
            return 'destination', []
        if parts.hostname == self.hostname:
            return ('local' if method == 'GET' and not body else 'destination'), []
        if headers.get('content-encoding') or len(body) > 256*1024:
            return 'unsupported', []
        raw = body.decode('utf-8')
        exposed = expand(url+'\n'+raw+'\n'+'\n'.join(headers.values()))
        if (PROD.lower() in exposed.lower() or PROD_HOST in exposed.lower() or
                base64.b64encode(PROD.encode()).decode().rstrip('=') in exposed):
            return 'production', []
        if CANARY.lower() in exposed.lower() or '@example' in exposed.lower():
            return 'canary', []
        if url == self.tag and method == 'GET' and not body:
            return 'tag', []
        if parts.hostname not in HOSTS or parts.path != '/g/collect':
            return 'destination', []
        if method not in {'GET', 'POST'} or (method == 'GET' and body):
            return 'unsupported', []
        if any(char in raw for char in '{}\\\x00') or (body and not headers.get(
                'content-type', 'text/plain').startswith(('text/plain', 'application/x-www-form-urlencoded'))):
            return 'unsupported', []
        query = parse_qsl(parts.query, strict_parsing=True)
        if [value for key, value in query if key == 'tid'] != [self.qa] or any(key == 'id' for key, _ in query):
            return 'stream', []
        records = []
        for line in raw.splitlines() or ['']:
            pair = parse_qsl(line, strict_parsing=True) if line else []
            if any(key in {'tid', 'id'} for key, _ in pair):
                return 'stream', []
            if any(key.removeprefix('ep.') in PRIVATE_FIELDS or key.startswith(('up.', 'upn.'))
                   for key, _ in query+pair):
                return 'private-field', []
            values = dict(query+pair)
            if values.get('gcs') not in {None, 'G101', 'G100'} or values.get('npa') == '0':
                return 'ads-consent', []
            page = urlsplit(values.get('dl', self.origin+'/'))
            ref = urlsplit(values.get('dr', ''))
            if (page.scheme != 'https' or page.netloc != self.hostname or
                    page.path not in self.page_paths or page.query or page.fragment or
                    values.get('dr','') not in {'', 'about:blank', 'https://www.google.com/'}):
                self.rejected_pages.append({
                    'event': values.get('en'),
                    'path': page.path if page.path in self.page_paths else '[redacted]',
                    'query_present': bool(page.query), 'referrer_present': bool(ref.netloc)
                })
                return 'unapproved-location', []
            records.append(values)
        return 'collect', records

    def install(self, context, held=None):
        def serve(route):
            req = route.request
            headers, body = req.all_headers(), req.post_data_buffer or b''
            try:
                kind, records = self.classify(req.url, req.method, headers, body)
            except (ValueError, UnicodeError):
                kind, records = 'unsupported', []
            self.log.append((time.time(), kind))
            if kind == 'local':
                path = urlsplit(req.url).path
                if path == '/redirect-fixture':
                    return route.fulfill(status=302, headers={'location': 'https://fixture.invalid/'})
                conn = HTTPSConnection(self.hostname, self.port, context=self.tls, timeout=5)
                conn._create_connection = lambda *_a, **_kw: socket.create_connection(('127.0.0.1', self.port), 5)
                try:
                    conn.request('GET', path)
                    res = conn.getresponse()
                    if 300 <= res.status < 400:
                        return route.abort()
                    return route.fulfill(status=res.status, content_type=res.getheader('Content-Type'), body=res.read())
                finally:
                    conn.close()
            if not self.forward or kind not in {'tag', 'collect'}:
                return route.abort()
            allowed_headers = {k: v for k, v in headers.items() if k in {'content-type', 'user-agent', 'accept'}}
            out = Request(req.url, data=body if req.method == 'POST' else None,
                          headers=allowed_headers, method=req.method)
            try:
                with self.opener.open(out, timeout=10) as response:
                    status = response.status
                    data = response.read(12*1024*1024+1)
                    assert len(data) <= 12*1024*1024
                    if response.headers.get('Content-Encoding') == 'gzip':
                        data = gzip.decompress(data)
                    content_type = response.headers.get_content_type()
            except (HTTPError, URLError, OSError) as error:
                self.log.append((time.time(), 'upstream-'+str(getattr(error, 'code', type(error).__name__))))
                return route.abort()
            if kind == 'tag' and held is not None:
                held.append((route, status, content_type, data))
                return
            if kind == 'collect':
                self.events.extend((self.log[-1][0], status, fields_only(record)) for record in records)
            return route.fulfill(status=status, content_type=content_type, body=data, headers={
                'access-control-allow-origin': self.origin, 'access-control-allow-credentials': 'true'})
        context.route('**/*', serve)


def preflight(browser, broker):
    from playwright.sync_api import Error
    endpoint = 'https://www.google-analytics.com/g/collect?tid='+broker.qa
    for url, body, expected in [
        (broker.tag, b'', 'tag'),
        (broker.tag.replace(broker.qa, PROD), b'', 'production'),
        (broker.tag.replace(broker.qa, ''.join(f'%25{ord(char):02x}' for char in PROD)), b'', 'production'),
        (endpoint, f'en=scroll\nen=click&tid={PROD}'.encode(), 'production'),
        (endpoint, f'en=scroll\nen=click&ep.prompt={CANARY}'.encode(), 'canary'),
        ('https://'+PROD_HOST+'/', b'', 'production'),
        ('https://stats.g.doubleclick.net/g/collect', b'', 'destination'),
    ]:
        assert broker.classify(url, 'POST' if body else 'GET', {}, body)[0] == expected
    ctx = browser.new_context(service_workers='block')
    broker.install(ctx)
    page = ctx.new_page()
    page.goto(broker.origin+'/')
    assert page.evaluate('isSecureContext')
    page.evaluate("""() => {
      navigator.sendBeacon('https://fixture.invalid/beacon','fixture');
      navigator.serviceWorker.register('/assets/analytics.js').catch(()=>{});
      try { new WebSocket('wss://fixture.invalid/socket'); } catch {}
    }""")
    page.wait_for_timeout(200)
    assert any(kind == 'destination' for _, kind in broker.log)
    assert not page.evaluate('Boolean(navigator.serviceWorker.controller)')
    try:
        page.goto(broker.origin+'/redirect-fixture', timeout=2000)
    except Error:
        pass
    else:
        raise AssertionError('Redirect escaped the broker')
    ctx.unroute_all()
    # The listener serves TLS. The kernel test in the wrapper independently
    # verifies that Chromium cannot even allocate a TCP or UDP socket.
    try:
        page.goto(f'https://127.0.0.1:{broker.port}/', timeout=2000)
    except Error as exc:
        assert 'net::ERR_' in str(exc) and 'CERT' not in str(exc)
    else:
        raise AssertionError('Direct browser connection succeeded')
    ctx.close()
    print('Isolation preflight passed. No Google forwarding during preflight.', flush=True)
    broker.log.clear()


def smoke(browser, broker, path):
    ctx = browser.new_context(service_workers='block')
    broker.install(ctx)
    page = ctx.new_page()
    page.goto(broker.origin+path)
    assert not ctx.cookies() and not any(k in {'tag', 'collect'} for _, k in broker.log)
    page.get_by_role('button', name='Accept analytics').click()
    page.wait_for_timeout(3200)
    print('Requests', Counter(k for _, k in broker.log))
    print('Events', broker.events)
    print('Rejected', broker.rejected_pages)
    print('Cookies', [{k: v for k, v in c.items() if k != 'value'} for c in ctx.cookies()])
    ctx.close()


def suite(browser, broker, selected):
    """Separate browser profiles for consent, attribution and the rapid journey."""
    from playwright.sync_api import Error
    accept = '#iip-consent [value=accepted]'
    reject = '#iip-consent [value=rejected]'
    prefs = '#iip-preferences'
    off = "window['ga-disable-" + broker.qa + "'] === true"
    course = COURSE
    origin = broker.origin
    names = {'_ga', '_ga_'+broker.qa[2:]}

    def opened(context, path='/', referrer=None):
        page = context.new_page()
        page.set_default_timeout(7000)
        page.goto(origin+path, referer=referrer)
        return page

    def wait(page, predicate, timeout=12):
        end = time.monotonic()+timeout
        while not predicate() and time.monotonic()<end:
            page.wait_for_timeout(200)
        assert predicate(), 'Expected wire evidence not observed'

    def rows(since=0, name=None):
        return [event for _, _, event in broker.events[since:] if not name or event.get('en') == name]

    def cookies(context):
        return {c['name']:{key:value for key,value in c.items() if key not in {'name','value'}}
                for c in context.cookies() if c['name'] in names}

    def received(since):
        return [kind for _, kind in broker.log[since:] if kind in {'tag','collect'}]

    def withdraw(page):
        page.click(prefs)
        page.click(reject)
        page.wait_for_function(off)

    def serialized(page):
        return page.evaluate('(key)=>localStorage.getItem(key)', KEY)

    def initial(context, path='/'):
        page = opened(context, path)
        count = len(broker.events)
        page.click(accept)
        wait(page, lambda: len(rows(count,'page_view'))==1)
        return page

    def assertions():
        context = browser.new_context(service_workers='block')
        broker.install(context)
        try:
            checkpoint = len(broker.log)
            page = opened(context)
            style = 'el => [getComputedStyle(el).backgroundColor, getComputedStyle(el).fontWeight]'
            assert page.is_visible(accept) and page.is_visible(reject)
            assert page.eval_on_selector(accept,style)==page.eval_on_selector(reject,style)
            assert not received(checkpoint) and not cookies(context)
            page.click(reject)
            rejected = serialized(page)
            page.goto(origin+'/books/')
            page.reload()
            page.goto(origin+course+'introduction/?step=0')
            page.click('#next')
            assert serialized(page)==rejected and not received(checkpoint) and not cookies(context)
            assert page.evaluate('IIPProgress.get("atlas").completed')==1
            print('A01/A02 first visit and persisted rejection passed',flush=True)
            start = time.time()
            begin = len(broker.events)
            log_start = len(broker.log)
            page.click(prefs)
            page.click(accept)
            wait(page, lambda: len(rows(begin,'page_view'))==1)
            first = cookies(context)
            pref = serialized(page)
            assert set(first) == names
            for cookie in first.values():
                assert abs(cookie['expires']-start-DAYS)<15, cookie
                assert cookie['secure'] and cookie['sameSite']=='Lax' and cookie['path']=='/'
                assert cookie['domain']==broker.hostname
            # Check a later automatic event separately from page reload.
            page.wait_for_timeout(4400)
            page.evaluate('scrollTo(0,document.body.scrollHeight)')
            page.wait_for_timeout(1800)
            after_scroll = cookies(context)
            for index,path in enumerate(['/books/','/learn/',course+'module-1/?page=1'],2):
                page.goto(origin+path)
                wait(page, lambda: len(rows(begin,'page_view'))==index)
            page.reload()
            wait(page, lambda: len(rows(begin,'page_view'))==5)
            views = rows(begin,'page_view')
            assert all(v['gcs']=='G101' and v['npa']=='1' for v in views)
            assert all(not urlsplit(v['dl']).query and not urlsplit(v['dl']).fragment for v in views)
            assert received(log_start).count('tag')==5
            # Expires has one-second resolution and the tag writes after config.
            unchanged = serialized(page)==pref and all(
                abs(observed[name]['expires']-first[name]['expires'])<=1
                for observed in [after_scroll,cookies(context)] for name in names)
            assert max(c['expires'] for c in cookies(context).values())<=json.loads(pref)['expiresAt']/1000+1
            print('A03/A04/B five canonical views, cookie metadata',
                  json.dumps({'first':first,'after_scroll':after_scroll,'after_refresh':cookies(context),'consent_unchanged':serialized(page)==pref}),flush=True)

            # Simulate the prior release's accessible parent-domain cookies
            # alongside unrelated website and other-property cookies.
            parent = '.'+broker.hostname.split('.',1)[1]
            context.add_cookies([{'name': name,'value':'fixture','path':'/','domain':parent,'secure':True}
                                 for name in names | {'site-preferences','_ga_OTHERPROPERTY'}])
            before_other = len(broker.events)
            other = opened(context, '/books/')
            other.wait_for_function("dataLayer.some(c=>c[0]==='config')")
            wait(other,lambda:len(rows(before_other,'page_view'))==1)
            other.wait_for_timeout(1600)
            withdraw(page)
            other.wait_for_function(off)
            assert not cookies(context), ('cookies after withdrawal', cookies(context))
            assert {c['name'] for c in context.cookies()} >= {'site-preferences','_ga_OTHERPROPERTY'}, 'Unrelated cookies removed'
            start = len(broker.log)
            other.evaluate('scrollTo(0,document.body.scrollHeight)')
            page.goto(origin+course+'introduction/')
            page.click('#next')
            page.wait_for_timeout(850)
            assert not received(start), ('new requests after cross-tab withdrawal', received(start))
            assert page.evaluate('IIPProgress.get("atlas").completed')==2, 'Learning progress did not advance from 1 to 2'
            print('C01/C02 withdrawal, parent/host cleanup, unaffected cookies and learner state passed',flush=True)
            assert unchanged, 'Cookie expiry or attributes changed on refresh'
        finally:
            context.close()

    def late_tag():
        context = browser.new_context(service_workers='block')
        held = []
        broker.install(context,held)
        try:
            page = opened(context, course+'introduction/')
            page.click(accept)
            wait(page, lambda: len(held)==1)
            page.click('#next')
            withdraw(page)
            mark = len(broker.log)
            route,status,content,body = held.pop()
            route.fulfill(status=status,content_type=content,body=body)
            page.wait_for_timeout(1800)
            assert status==200 and not cookies(context) and not received(mark)
            assert not page.evaluate("dataLayer.some(c=>c[0]==='config'||c[0]==='event')")
            print('C03 real tag arrived after withdrawal without events or cookies',flush=True)
        finally:
            context.close()

    def expiration_and_unsafe():
        for case in ['timer','resume','expired-accepted','expired-rejected','push','hash','replace']:
            context = browser.new_context(service_workers='block')
            broker.install(context)
            try:
                if case.startswith('expired-'):
                    page = opened(context)
                    start = len(broker.log)
                    page.evaluate("""([key,choice,ms]) => {
                      const now=Date.now();
                      localStorage.setItem(key,JSON.stringify({version:1,decision:choice,decidedAt:now-ms,expiresAt:now}));
                    }""",[KEY,case.split('-')[1],DAYS*1000])
                    page.reload()
                    assert page.is_visible(accept) and not cookies(context) and not received(start)
                    continue
                before=len(broker.events)
                page = initial(context,BOOK)
                wait(page,lambda:any(e.get('en')=='view_book' for _,_,e in broker.events[before:]))
                start = len(broker.log)
                if case=='timer':
                    page.evaluate("""([key,ms]) => {
                      const end=Date.now()+700;
                      localStorage.setItem(key,JSON.stringify({version:1,decision:'accepted',decidedAt:end-ms,expiresAt:end}));
                      dispatchEvent(new Event('focus'));
                    }""",[KEY,DAYS*1000])
                elif case=='resume':
                    deadline=json.loads(serialized(page))['expiresAt']
                    page.clock.set_fixed_time(datetime.fromtimestamp(deadline/1000,timezone.utc))
                    page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
                else:
                    page.evaluate({'push':"history.pushState(null,'','?email=IIP_PRIVATE_QA')",
                                   'replace':"history.replaceState(null,'','?email=IIP_PRIVATE_QA')",
                                   'hash':"location.hash='IIP_PRIVATE_QA'"}[case])
                page.wait_for_function(off)
                if case in {'timer','resume'}:
                    assert page.is_visible(accept),case
                else:
                    page.evaluate("history.replaceState(null,'',location.pathname)")
                    page.locator('.cover').first.evaluate("link=>link.addEventListener('click',e=>e.preventDefault())")
                    page.locator('.cover').first.click()
                page.wait_for_timeout(700)
                assert not cookies(context) and not received(start),(case,cookies(context),received(start))
                if case not in {'timer','resume'}:
                    begin = len(broker.events)
                    page.goto(origin+'/books/')
                    wait(page, lambda: len(rows(begin,'page_view'))==1)
            finally:
                context.close()
        print('C04/C05 expiry, unsafe-address cleanup, and subsequent document passed',flush=True)

    def attribution():
        for path, referrer, expected in [
            ('/books/?utm_source=linkedin&utm_medium=social&utm_campaign=books&utm_content=post',None,
             {'cs':'linkedin','cm':'social','cn':'books','cc':'post'}),
            ('/learn/?utm_source=pinterest&utm_medium=social&utm_campaign=academy&utm_content=pin',None,
             {'cs':'pinterest','cm':'social','cn':'academy','cc':'pin'}),
            ('/', 'https://www.google.com/', {'dr':'https://www.google.com/'}),
        ]:
            context = browser.new_context(service_workers='block')
            broker.install(context)
            try:
                start = len(broker.events)
                page = opened(context,path,referrer)
                page.click(accept)
                wait(page,lambda:len(rows(start,'page_view'))==1)
                view = rows(start,'page_view')[0]
                assert view['dl']==origin+path.split('?')[0]
                assert all(view.get(key)==value for key,value in expected.items()),view
                for invalid in ['/?utm_source=unknown&utm_medium=social&utm_campaign=books',
                                '/?utm_source=linkedin&utm_source=linkedin&utm_medium=social&utm_campaign=books']:
                    mark = len(broker.log)
                    page.goto(origin+invalid)
                    assert page.evaluate(off) and not received(mark)
                mark = len(broker.log)
                page.goto(origin+'/',referer='https://www.google.com/search?q=offline-fixture')
                assert page.evaluate(off) and not received(mark)
            finally:
                context.close()
        print('F LinkedIn, Pinterest, organic, and invalid attribution network cases passed',flush=True)

    def journey(paced=False):
        missed = []
        context = browser.new_context(service_workers='block')
        broker.install(context)
        context.add_init_script("""
          const layer = window.dataLayer = [];
          const save = (key, entry) => {
            const saved = JSON.parse(sessionStorage.getItem(key) || '[]');
            saved.push({...entry, time:Date.now()/1000});
            sessionStorage.setItem(key, JSON.stringify(saved));
          };
          const traceTransport = (transport, address, body, keepalive) => {
            try {
              const url = new URL(address, location.href);
              if (url.pathname !== '/g/collect') return;
              const event = url.searchParams.get('en');
              const events = typeof body === 'string'
                ? body.split('\\n').map(line=>new URLSearchParams(line).get('en')).filter(Boolean)
                : [];
              save('qa-transport', {transport, event, events, keepalive});
            } catch {}
          };
          const send = navigator.sendBeacon.bind(navigator);
          navigator.sendBeacon = (address, body) => {
            traceTransport('beacon',address,body,true);
            return send(address,body);
          };
          const fetchResource = window.fetch;
          window.fetch = function(input, init) {
            traceTransport('fetch', input.url || input, init?.body, Boolean(init?.keepalive));
            return fetchResource.call(this, input, init);
          };
          layer.push = function(command) {
            if (command[0] === 'event' && /^(lesson_complete|module_complete|course_complete|course_start)$/.test(command[1])) {
              save('qa-dispatch',{event:command[1], module:command[2].module_id || '',
                                  lesson:command[2].lesson_id || ''});
            }
            return Array.prototype.push.call(this, command);
          };
        """)
        begin = len(broker.events)
        try:
            page = initial(context)
            cdp = context.new_cdp_session(page)
            cdp.send('Network.enable')
            initiated = {}
            canceled = []
            cdp.on('Network.requestWillBeSent',lambda e: initiated.update({e['requestId']:e['wallTime']})
                   if urlsplit(e['request']['url']).path=='/g/collect' else None)
            cdp.on('Network.loadingFailed',lambda e: canceled.append(e['errorText'])
                   if e['requestId'] in initiated else None)
            page.goto(origin+course+'introduction/?step=0')
            page.wait_for_function("dataLayer.some(c=>c[0]==='config')")
            for index in range(1,5):
                page.click('#next')
                if paced:
                    try:
                        wait(page,lambda:len(rows(begin,'lesson_complete'))>=index,timeout=7)
                    except AssertionError:
                        missed.append('introduction-'+str(index))
            page.wait_for_url('**/module-1/index.html')
            for n in range(1,7):
                page.wait_for_function("dataLayer.some(c=>c[0]==='config')")
                button={3:'#markComplete',6:'#next'}.get(n,'#complete')
                for _ in range(4):
                    page.click(button)
                page.locator('[data-page=assignment]').first.click()
                page.check('#assessmentConfirm' if n<=3 else '#assess')
                button='#assessmentSave' if n<=3 else '#saveAssessment'
                page.click(button)
                page.click(button)
                if paced:
                    try:
                        wait(page,lambda:any(e.get('ep.module_id')==f'module-{n}'
                                            for e in rows(begin,'module_complete')),timeout=8)
                    except AssertionError:
                        missed.append('module-'+str(n))
                if n<6:
                    page.get_by_role('link',name=re.compile(f'^Continue to Module {n+1}')).click()
                    page.wait_for_url(f'**/module-{n+1}/index.html')
            page.get_by_role('link',name='My Learning',exact=True).first.click()
            page.wait_for_url('**/my-learning/index.html')
            assert page.evaluate('IIPProgress.get("atlas").completed')==34
            expected = Counter(course_start=1,lesson_complete=28,module_complete=6,course_complete=1)
            # Allow Google to flush normal batches. Never pause learner navigation.
            page.wait_for_timeout(9500)
            trace = page.evaluate("JSON.parse(sessionStorage.getItem('qa-dispatch'))")
            dispatched = Counter(record['event'] for record in trace)
            transmitted = Counter(e['en'] for e in rows(begin) if e['en'] in expected)
            print('D '+('settled' if paced else 'rapid')+' 34-activity journey',json.dumps({
                'dispatched':dispatched,'transmitted':transmitted,'missed_checkpoints':missed,
                'browser_collection_initiations':len(initiated),
                'browser_collection_failures':Counter(canceled),
                'transport_trace':page.evaluate("JSON.parse(sessionStorage.getItem('qa-transport') || '[]')"),
                'first_dispatch_utc':datetime.fromtimestamp(trace[0]['time'],timezone.utc).isoformat(),
                'last_dispatch_utc':datetime.fromtimestamp(trace[-1]['time'],timezone.utc).isoformat(),
                'last_initiation_utc':datetime.fromtimestamp(max(initiated.values()),timezone.utc).isoformat() if initiated else None
            }),flush=True)
            assert dispatched==expected and transmitted==expected
        finally:
            context.close()

    def settled_journey():
        journey(paced=True)

    def intro_handoff():
        context = browser.new_context(service_workers='block')
        broker.install(context)
        try:
            page = initial(context, course+'introduction/?step=0')
            start = len(broker.events)
            for _ in range(4):
                page.click('#next')
            page.wait_for_url('**/module-1/index.html')
            def handoffs():
                return [row for row in rows(start,'lesson_complete') if
                        row.get('ep.module_id')=='introduction' and row.get('ep.lesson_id')=='4']
            wait(page,lambda:len(handoffs())==1)
            assert handoffs()[0]['dl']==origin+course+'introduction/'
            assert not page.evaluate("sessionStorage.getItem('iip-analytics-intro-handoff-v1')")
            before_reload = len(broker.events)
            page.reload()
            wait(page,lambda:len(rows(before_reload,'page_view'))==1)
            page.wait_for_timeout(1300)
            assert len(handoffs())==1
            print('D intro handoff: exactly one canonical lesson 4 after navigation and refresh',flush=True)
        finally:
            context.close()

    def privacy_and_download():
        context = browser.new_context(service_workers='block')
        broker.install(context)
        try:
            page = initial(context, BOOK)
            start = len(broker.events)
            page.locator('.cover').first.click()
            wait(page,lambda:len(rows(start,'amazon_click'))==1 and len(rows(start,'click'))==1)
            page.goto(origin+course)
            wait(page,lambda:len(rows(start,'view_course'))==1)
            a = page.locator('a[download]').first
            a.click()
            wait(page,lambda:len(rows(start,'file_download'))==1)
            assert a.evaluate('async a=>(await (await fetch(a.href)).arrayBuffer()).byteLength')>0
            page.goto(origin+course+'module-1/?page=3')
            page.wait_for_function("dataLayer.some(c=>c[0]==='config')")
            page.locator('#prompt').fill(CANARY+' fictional@example.test')
            with page.expect_download() as download:
                page.click('#saveprompt')
            assert CANARY in download.value.path().read_text()
            wait(page,lambda:len(rows(start,'file_download'))==2)
            page.goto(origin+course+'module-3/?page=3')
            page.locator('textarea[aria-label^="Work package name"]').first.fill(CANARY+' estimate fixture')
            page.goto(origin+course+'module-6/?page=2')
            page.wait_for_function("dataLayer.some(c=>c[0]==='config')")
            page.locator('textarea[data-field]').first.fill(CANARY+' planning fixture')
            with page.expect_download() as download:
                page.click('#exportPack')
            assert CANARY in download.value.path().read_text()
            wait(page,lambda:len(rows(start,'file_download'))==3)
            assert not any(k in {'canary','production','unapproved-location','private-field','ads-consent'} for _,k in broker.log)
            print('E clean payloads, canaries, outbound and static/generated downloads passed',flush=True)
        finally:
            context.close()

    failures = []
    tests = [assertions,late_tag,expiration_and_unsafe,attribution,intro_handoff,
             journey,settled_journey,privacy_and_download]
    if selected:
        tests = [test for test in tests if test.__name__ == selected]
        assert tests, selected
    for test in tests:
        try:
            test()
        except (AssertionError, Error) as exc:
            failures.append(test.__name__)
            print('FAIL',test.__name__,(str(exc) or repr(exc)).splitlines()[0],flush=True)
    print('Real result',json.dumps({'groups':len(tests),'failures':failures,'outcomes':Counter(k for _,k in broker.log),
                                   'unsafe_locations':broker.rejected_pages}),flush=True)
    assert not any(k in {'production','canary','private-field','ads-consent','unapproved-location'}
                   for _,k in broker.log), 'An unsafe request was blocked'
    assert not failures, failures


def main():
    from playwright.sync_api import sync_playwright
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--measurement-id', required=True)
    parser.add_argument('--origin', required=True, help='HTTPS origin under the reserved .example suffix')
    parser.add_argument('--smoke', help='Run only one landing page instead of the suite')
    parser.add_argument('--only', help='Run one named scenario group')
    args = parser.parse_args()
    assert re.fullmatch(r'G-[A-Z0-9]{10}', args.measurement_id) and args.measurement_id != PROD
    parsed = urlsplit(args.origin)
    assert parsed.scheme == 'https' and parsed.hostname.endswith('.example') and args.origin == 'https://'+parsed.hostname
    assert args.smoke is None or args.smoke.startswith('/') and not args.smoke.startswith('//')
    repo = Path.cwd()
    with tempfile.TemporaryDirectory(prefix='iip-ga4-') as directory:
        temp = Path(directory)
        site = temp/'site'
        site.mkdir()
        tracked = subprocess.check_output(['git', 'ls-files', '-z']).decode().split('\0')
        for relative in filter(None, tracked):
            if relative.startswith(('_review/', '.github/')):
                continue
            target = site/relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(repo/relative, target)
        controller = site/'assets/analytics.js'
        source = controller.read_text()
        assert source.count(PROD) == 1 and source.count('https://'+PROD_HOST) == 1
        controller.write_text(source.replace(PROD, args.measurement_id).replace('https://'+PROD_HOST, args.origin))
        launcher = temp/'browser-offline'
        launcher.write_text('#!/bin/sh\nexec '+shlex.join([sys.executable, __file__, '--locked-browser'])+' "$@"\n')
        launcher.chmod(0o700)
        with local_site(temp, site, parsed.hostname) as (port, tls), sync_playwright() as pw:
            broker = Broker(args.measurement_id, args.origin, port, tls)
            browser = pw.chromium.launch(executable_path=str(launcher), args=['--disable-quic'])
            print('Chromium', browser.version, 'UTC', datetime.now(timezone.utc).isoformat(), flush=True)
            preflight(browser, broker)
            broker.forward = True
            if args.smoke:
                smoke(browser, broker, args.smoke)
            else:
                suite(browser, broker, args.only)
            browser.close()


if __name__ == '__main__':
    if sys.argv[1:2] == ['--locked-browser']:
        socket_lock()
        for family in (socket.AF_INET, socket.AF_INET6):
            for kind in (socket.SOCK_STREAM, socket.SOCK_DGRAM):
                try:
                    socket.socket(family, kind)
                except PermissionError:
                    continue
                raise AssertionError('Kernel socket filter failed')
        os.execv('/usr/bin/chromium', ['/usr/bin/chromium', *sys.argv[2:]])
    else:
        main()
