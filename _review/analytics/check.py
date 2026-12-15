"""Run from repository root with Python Playwright and Chromium. No network passthrough."""
from pathlib import Path
from urllib.parse import urlsplit, unquote
from playwright.sync_api import sync_playwright
from collections import Counter
import json, mimetypes, shutil
from datetime import datetime, timezone

ROOT = Path.cwd()
BASE = 'https://ideasintopractice.github.io'
COURSE = '/learn/courses/ai-project-planning/'
BOOK = '/books/ai-powered-project-manager/'
TAG = 'https://www.googletagmanager.com/gtag/js?id=G-BV9N14GL2W'
PAGES = sorted('/' + str(f.relative_to(ROOT))[:-10] for f in ROOT.rglob('index.html'))
errors, requests = [], []
DURATION = 15552000000
KEY = 'iip-analytics-consent-v1'
NOW = 1800000000000
DISABLED = "window['ga-disable-G-BV9N14GL2W'] === true"
mock = """
window.mockLoads = (window.mockLoads || 0) + 1;
window.mockPageViews = 0;
const mockPush = dataLayer.push;
dataLayer.push = function(command) {
  if (((command[0] === 'config' && command[2].send_page_view !== false) ||
      (command[0] === 'event' && command[1] === 'page_view')) &&
      !window['ga-disable-G-BV9N14GL2W']) {
    window.mockPageViews++;
    document.cookie = '_ga=mock; path=/; Secure';
    document.cookie = '_ga_BV9N14GL2W=mock; path=/; Secure';
  }
  return mockPush.call(this, command);
}
"""

def route(r):
    url = r.request.url
    if url == TAG:
        requests.append(url)
        return r.fulfill(content_type='application/javascript', body=mock)
    if not url.startswith((BASE+'/', 'http://localhost/', 'https://preview.example/')):
        errors.append(url)
        return r.abort()
    path = unquote(urlsplit(url).path)
    file = (ROOT / path.lstrip('/')).resolve()
    if file.is_dir():
        file /= 'index.html'
    if not file.is_relative_to(ROOT) or not file.is_file():
        errors.append(path)
        return r.abort()
    r.fulfill(path=file, content_type=mimetypes.guess_type(str(file))[0] or 'application/octet-stream')

def visit(path, referrer=None):
    p.goto(BASE+path, referer=referrer)
    assert p.locator('#iip-preferences').count()==1, path
    assert p.locator('#iip-preferences').is_visible(),path
    assert p.locator('footer a[href="/privacy/"]').count()==1
    assert p.evaluate('document.documentElement.scrollWidth <= innerWidth'), (path, p.viewport_size)

def collect():
    p.wait_for_function('window.mockPageViews === 1')
    commands = p.evaluate('Array.from(window.dataLayer || [], a=>Array.from(a))')
    assert 'PRIVATE' not in json.dumps(commands,default=str)
    config_index = next(i for i, command in enumerate(commands) if command[0] == 'config')
    settings = commands[config_index][2]
    view_indices = [i for i, command in enumerate(commands) if command[:2] == ['event', 'page_view']]
    assert len(view_indices) == 1 and view_indices[0] > config_index
    view = commands[view_indices[0]][2]
    assert view['page_location'] == settings['page_location']
    assert '?' not in view['page_location'] and '#' not in view['page_location']
    assert set(view) <= {'page_location','page_referrer','ignore_referrer',
                         'campaign_source','campaign_medium','campaign_name',
                         'campaign_content','campaign_term'}
    assert settings['send_page_view'] is False
    assert commands[1][0]=='set' and commands[config_index-2]==['set',settings]
    for command in commands:
        if command[0]=='event' and command[1]!='page_view':
            for key,value in command[2].items():
                assert value in {
                    'course_id':['ai-project-planning'], 'book_id':['ai-powered-project-manager'],
                    'module_id':['introduction']+[f'module-{i}' for i in range(1,7)],
                    'lesson_id':list('1234'),
                    'page_location':[BASE+COURSE+'introduction/']
                }[key]
    assert sum(c[0]=='config' for c in commands)==1, commands
    assert p.evaluate('mockLoads')==1
    assert commands[0][2]['analytics_storage']=='denied'
    first_grant = next(i for i, c in enumerate(commands)
                       if c[:2] == ['consent', 'update'] and c[2]['analytics_storage']=='granted')
    assert config_index < first_grant < view_indices[0]
    for cmd in commands:
        if cmd[0]=='consent':
            assert all(cmd[2][k]=='denied' for k in ('ad_storage','ad_user_data','ad_personalization'))
        if cmd[0]=='config':
            assert cmd[1]=='G-BV9N14GL2W' and '?' not in cmd[2]['page_location']
            assert not cmd[2]['allow_google_signals'] and not cmd[2]['allow_ad_personalization_signals']
            preference = p.evaluate("JSON.parse(localStorage.getItem('iip-analytics-consent-v1'))")
            remaining = p.evaluate('(expiry)=>Math.floor((expiry-Date.now())/1000)', preference['expiresAt'])
            # A persisted choice can have only a fraction of a second left.
            assert abs(cmd[2]['cookie_expires'] - max(1,remaining)) <= 5
            assert cmd[2]['cookie_update'] is False
            assert cmd[2]['cookie_domain'] == 'none' and cmd[2]['cookie_flags'] == 'SameSite=Lax;Secure'
        if cmd[0]=='event' and cmd[1]!='page_view':
            assert set(cmd[2]) <= {'book_id','course_id','module_id','lesson_id','page_location'}
            if 'page_location' in cmd[2]:
                assert cmd[1]=='lesson_complete' and cmd[2]['module_id']=='introduction' and cmd[2]['lesson_id']=='4'
    return [c[1] for c in commands if c[0]=='event' and c[1]!='page_view']

def keyboard(selector):
    p.locator(selector).focus()
    assert p.evaluate('document.activeElement.matches(":focus-visible") && getComputedStyle(document.activeElement).outlineStyle!="none"')
    p.keyboard.press('Enter')


def config():
    return p.evaluate("Array.from(dataLayer).find(command => command[0] === 'config')[2]")


def suppressed(path, referrer=None):
    before = len(requests)
    visit(path, referrer)
    assert len(requests) == before and p.evaluate('typeof mockLoads') == 'undefined', (path, referrer)
    assert p.evaluate("window['ga-disable-G-BV9N14GL2W'] === true")
    assert p.evaluate('dataLayer.length') == 0


def consent_lifecycle(browser):
    """Independent cases with a frozen clock and isolated storage."""
    accept = '#iip-consent [value=accepted]'
    reject = '#iip-consent [value=rejected]'
    prefs = '#iip-preferences'
    passed = []

    def record(decision, now, **changes):
        return dict(version=1, decision=decision, decidedAt=now,
                    expiresAt=now+DURATION) | changes

    def setup(seed=None, hold=False, restricted=None):
        context = browser.new_context(service_workers='block')
        delayed = []

        def handle(r):
            if hold and r.request.url == TAG:
                requests.append(TAG)
                delayed.append(r)
            else:
                route(r)

        context.route('**/*', handle)
        page = context.new_page()
        now = datetime.fromtimestamp(NOW/1000, timezone.utc)
        page.clock.install(time=now)
        page.clock.pause_at(datetime.fromtimestamp(NOW/1000+10, timezone.utc))
        page.goto(BASE+'/')
        if seed is not None:
            page.evaluate('(v) => localStorage.setItem("iip-analytics-consent-v1", v)', seed)
        if restricted:
            page.add_init_script(restricted)
        if seed is not None or restricted:
            page.reload()
        return context, page, delayed

    def saved(page):
        return page.evaluate('(key) => JSON.parse(localStorage.getItem(key))', KEY)

    def deny(page, context):
        assert page.evaluate(DISABLED)
        assert not context.cookies()
        assert page.evaluate("!(window.dataLayer || []).some(c => c[0] === 'config')")

    def revoked(page):
        assert page.evaluate(DISABLED)
        assert page.evaluate("Array.from(dataLayer.at(-1)).slice(0,2).join() === 'consent,update'")
        assert page.evaluate("dataLayer.at(-1)[2].analytics_storage === 'denied'")

    for decision in ['accepted', 'rejected']:
        ctx, page, _ = setup()
        initial = len(requests)
        assert page.is_visible(accept) and page.is_visible(reject)
        deny(page, ctx)
        now = page.evaluate('Date.now()')
        page.click(accept if decision == 'accepted' else reject)
        expected = record(decision, now)
        assert saved(page) == expected
        page.goto(BASE+'/books/')
        page.reload()
        assert saved(page) == expected and not page.is_visible(accept)
        if decision == 'accepted':
            page.wait_for_function('window.mockPageViews === 1')
            assert len(ctx.cookies()) == 2
        else:
            assert len(requests) == initial
            deny(page, ctx)
        page.clock.set_system_time(datetime.fromtimestamp((expected['expiresAt']-1)/1000, timezone.utc))
        page.reload()
        assert not page.is_visible(accept) and saved(page) == expected
        if decision == 'accepted':
            page.wait_for_function('window.mockPageViews === 1')
        before_expiry = len(requests)
        page.clock.run_for(1)
        assert page.is_visible(accept)
        assert page.evaluate(DISABLED) and not ctx.cookies()
        if decision == 'accepted':
            revoked(page)
        page.reload()
        assert len(requests) == before_expiry
        deny(page, ctx)
        assert page.is_visible(accept) and saved(page) == expected
        page.click(accept if decision == 'accepted' else reject)
        assert saved(page) == record(decision, expected['expiresAt'])
        if decision == 'accepted':
            page.wait_for_function('window.mockPageViews === 1')
        passed.append(decision+' lifecycle and exact 180-day boundary')
        ctx.close()

    for label, value in {
        'legacy accept': 'accepted', 'legacy reject': 'rejected', 'invalid JSON': '{',
        'unsupported version': json.dumps(record('accepted', NOW, version=2)),
        'missing expiration': json.dumps(dict(version=1, decision='accepted', decidedAt=NOW)),
        'future decision': json.dumps(record('accepted', NOW+20000)),
        'invalid timestamp type': json.dumps(record('accepted', NOW, decidedAt=str(NOW))),
        'invalid duration': json.dumps(record('accepted', NOW, expiresAt=NOW+DURATION+1)),
        'invalid decision': json.dumps(record('unknown', NOW)),
    }.items():
        before = len(requests)
        ctx, page, _ = setup(value)
        deny(page, ctx)
        assert len(requests) == before and page.is_visible(accept)
        ctx.close()
        passed.append(label)

    expired = json.dumps(record('accepted', NOW-DURATION))
    ctx, page, _ = setup(expired)
    now = page.evaluate('Date.now()')
    page.click(reject)
    assert saved(page) == record('rejected', now)
    deny(page, ctx)
    ctx.close()
    passed.append('expired acceptance renewed as rejection')

    # Jump wall time without running scheduled callbacks, as in a suspended tab.
    ctx, page, _ = setup()
    page.click(accept)
    page.wait_for_function('window.mockPageViews === 1')
    page.clock.set_system_time(datetime.fromtimestamp(saved(page)['expiresAt']/1000, timezone.utc))
    assert not page.is_visible(accept)
    page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    assert page.is_visible(accept) and not ctx.cookies()
    revoked(page)
    passed.append('suspended tab expiry on visibility change')
    ctx.close()

    ctx, page, _ = setup()
    other = ctx.new_page()
    other.goto(BASE+'/')
    page.click(reject)
    other.wait_for_function("document.querySelector('#iip-consent').hidden")
    deny(other, ctx)
    page.click(prefs)
    page.click(accept)
    other.wait_for_function('window.mockPageViews === 1')
    assert saved(page) == saved(other)
    page.click(prefs)
    page.click(reject)
    other.wait_for_function(DISABLED)
    revoked(other)
    assert not ctx.cookies()
    passed.append('cross-tab rejection, acceptance and withdrawal')
    ctx.close()

    for method in ['getItem', 'setItem']:
        before = len(requests)
        script = f'Storage.prototype.{method} = () => {{ throw new DOMException("Blocked", "SecurityError"); }}'
        ctx, page, _ = setup(restricted=script)
        page.click(accept)
        deny(page, ctx)
        assert len(requests) == before and page.is_visible(accept)
        assert 'could not be saved' in page.locator('#iip-choice').inner_text()
        page.reload()
        assert page.is_visible(accept)
        passed.append('blocked storage '+method)
        ctx.close()

    for reason in ['withdrawal', 'expiry', 'unsafe history']:
        ctx, page, delayed = setup(hold=True)
        page.click(accept)
        page.wait_for_selector('script[src*="googletagmanager"]', state='attached')
        assert page.evaluate("Array.from(dataLayer, c => c[0]).join() === 'consent,set'")
        if reason == 'withdrawal':
            page.click(prefs)
            page.click(reject)
        elif reason == 'expiry':
            page.clock.set_system_time(datetime.fromtimestamp(saved(page)['expiresAt']/1000, timezone.utc))
        else:
            page.evaluate("history.pushState(null, '', '?unsafe=PRIVATE')")
        assert len(delayed) == 1
        delayed.pop().fulfill(content_type='application/javascript', body=mock)
        page.wait_for_function('window.mockLoads === 1')
        assert page.evaluate('mockPageViews') == 0
        deny(page, ctx)
        if reason == 'expiry':
            assert page.is_visible(accept)
        passed.append('pending tag '+reason)
        ctx.close()

    ctx, page, _ = setup()
    page.click(accept)
    page.wait_for_function('window.mockPageViews === 1')
    page.evaluate("history.pushState(null, '', '?private=PRIVATE')")
    revoked(page)
    assert not ctx.cookies()
    page.go_back()
    assert page.evaluate(DISABLED)
    page.click(prefs)
    page.click(accept)
    assert page.evaluate(DISABLED) and page.evaluate('mockPageViews') == 1
    page.goto(BASE+BOOK)
    page.wait_for_function('window.mockPageViews === 1')
    assert not page.evaluate(DISABLED)
    page.evaluate("history.replaceState(null, '', '?private=PRIVATE')")
    revoked(page)
    page.evaluate("""document.querySelector('.cover').onclick = event => event.preventDefault();
                     document.querySelector('.cover img').click();""")
    assert page.evaluate("!dataLayer.some(c => c[1] === 'amazon_click')")
    passed.append('history changes, blocked document and next eligible page')
    ctx.close()
    print(f'Consent lifecycle and tag cases: {len(passed)} passed, 0 failed', flush=True)


with sync_playwright() as pw:
    b = pw.chromium.launch(executable_path=shutil.which('chromium'),
                           args=['--no-sandbox', '--host-resolver-rules=MAP * ~NOTFOUND'])
    consent_lifecycle(b)
    assert not errors, errors
    requests.clear()
    ctx = b.new_context(service_workers='block')
    ctx.route('**/*', route)
    # Retain only names to check the final intro step during navigation.
    ctx.add_init_script("""
      const layer = window.dataLayer = [];
      layer.push = function(command) {
        if (command[0] === 'event' && command[1] !== 'page_view') {
          sessionStorage.setItem('observed', (sessionStorage.getItem('observed') || '') + command[1] + ' ');
        }
        return Array.prototype.push.call(this,command);
      };
    """)
    ctx.on('page', lambda page: page.on('pageerror', lambda e: errors.append(str(e))))
    p=ctx.new_page()
    p.set_default_timeout(5000)
    p.on('console', lambda msg: errors.append(msg.text) if msg.type=='error' else None)
    accept='#iip-consent [value=accepted]'
    reject='#iip-consent [value=rejected]'
    prefs='#iip-preferences'
    for host in ['http://localhost', 'https://preview.example']:
        p.goto(host+'/')
        p.click(prefs)
        p.click(accept)
        p.reload()
        assert not requests
    for width in [320,390,768,1024,1440]:
        p.set_viewport_size({'width':width,'height':900})
        for path in PAGES:
            visit(path)
            assert p.locator(accept).is_visible() and p.locator(reject).is_visible()
            if path=='/':
                if width in (390,1440):
                    p.screenshot(path=str(Path(__file__).with_name(f'consent-{width}.png')))
                p.keyboard.press('Tab')
                assert p.evaluate("document.activeElement.closest('#iip-consent') !== null")
                button_style = """button => {
                    const css = getComputedStyle(button);
                    return [css.color, css.backgroundColor, css.fontWeight, css.padding, css.minWidth];
                }"""
                assert p.locator(accept).evaluate(button_style) == p.locator(reject).evaluate(button_style)
                for option in [accept, reject]:
                    p.locator(option).focus()
                    assert p.evaluate('document.activeElement.matches(":focus-visible") && getComputedStyle(document.activeElement).outlineStyle!="none"')
        print('layout',width,len(PAGES),flush=True)
    assert not ctx.cookies() and not requests
    p.locator('footer a[href="/privacy/"]').click()
    assert p.url==BASE+'/privacy/'
    p.keyboard.press('Tab')
    keyboard(reject)
    visit('/privacy/')
    assert not p.is_visible(accept)
    visit(COURSE+'module-1/')
    p.click('#complete')
    assert p.evaluate('IIPProgress.get("atlas").completed')==1
    p.reload()
    assert not ctx.cookies() and not requests
    keyboard(prefs)
    keyboard(accept)
    p.wait_for_function('window.mockLoads===1')
    assert collect()==[]
    p.reload()
    assert collect()==[]
    visit(BOOK)
    assert collect()==['view_book']
    p.evaluate("document.querySelector('.cover').addEventListener('click', e=>e.preventDefault()); document.querySelector('.cover img').click()")
    assert collect()==['view_book','amazon_click']
    p.evaluate("document.body.append(Object.assign(document.createElement('script'),{src:'/assets/analytics.js'}))")
    p.wait_for_load_state()
    assert collect().count('view_book')==1
    assert len(ctx.cookies())==2
    other=ctx.new_page()
    other.goto(BASE+'/')
    p.click(prefs)
    p.click(reject)
    other.wait_for_function("window['ga-disable-G-BV9N14GL2W']===true")
    assert not ctx.cookies()
    p.locator('.cover img').click()
    assert collect()==['view_book','amazon_click']
    other.close()
    count=len(requests)
    visit('/learn/my-learning/')
    assert len(requests)==count and not p.is_visible(accept)
    assert p.evaluate('IIPProgress.get("atlas").completed')==1
    p.click(prefs)
    p.click(accept)
    p.wait_for_function('window.mockLoads===1')
    p.click(prefs)
    p.click(reject)
    p.click(prefs)
    p.click(accept)
    assert collect()==[]
    count=len(requests)
    visit('/?q=PRIVATE#PRIVATE')
    assert len(requests)==count
    for path in PAGES:
        visit(path)
        assert collect()==(['view_course'] if path==COURSE else ['view_book'] if path==BOOK else [])
    print('consent, origin, views, prior progress and withdrawal passed',flush=True)

    linkedin = '?utm_source=linkedin&utm_medium=social&utm_campaign=books'
    pinterest = '?utm_source=pinterest&utm_medium=paid_social&utm_campaign=academy&utm_content=pin&utm_term=project-planning'
    for query, source, medium, name, extra in [
        (linkedin, 'linkedin', 'social', 'books', {}),
        (pinterest, 'pinterest', 'paid_social', 'academy',
         {'campaign_content': 'pin', 'campaign_term': 'project-planning'}),
    ]:
        visit(BOOK+query, 'https://www.'+source+'.com/')
        assert collect() == ['view_book']
        settings = config()
        assert settings['page_location'] == BASE+BOOK
        assert settings['page_referrer'] == 'https://www.'+source+'.com/'
        assert not settings['ignore_referrer']
        assert {k: v for k,v in settings.items() if k.startswith('campaign_')} == {
            'campaign_source': source, 'campaign_medium': medium, 'campaign_name': name, **extra
        }
    for referrer in ['https://www.google.com/', 'https://www.bing.com/', 'https://www.linkedin.com/']:
        visit('/', referrer)
        assert p.evaluate('document.referrer') == referrer
        assert collect() == []
        assert config()['page_referrer'] == referrer and not config()['ignore_referrer']
        assert not any(k.startswith('campaign_') for k in config())
    visit('/')
    assert collect() == [] and config()['page_referrer'] == 'about:blank' and config()['ignore_referrer']
    visit(COURSE+'module-1/index.html?page=3&'+linkedin[1:]+'#main')
    assert p.is_visible('#saveprompt') and collect() == []
    assert config()['page_location'] == BASE+COURSE+'module-1/'
    assert config()['campaign_source'] == 'linkedin'
    for suffix in [
        linkedin+'&utm_source=linkedin', linkedin+'&email=PRIVATE@example.test',
        linkedin+'&utm_content=PRIVATE', linkedin+'&utm_term=private', linkedin+'&utm_campaign=books',
        linkedin+'&gclid=private', linkedin+'&utm_content=%70ost', linkedin+'#PRIVATE',
        linkedin.replace('books', 'jane-doe'), linkedin.replace('social', 'email'),
        linkedin.replace('linkedin', 'private'), '?utm_campaign=books', '?utm_source=linkedin',
        linkedin+'&page=3', linkedin+'&', linkedin+'&UTM_content=post',
    ]:
        suppressed(BOOK+suffix)
    for referrer in [
        'https://www.linkedin.com/in/private/', 'https://www.google.com/?q=PRIVATE',
        'https://private.linkedin.com/', 'https://preview.example/', 'http://www.linkedin.com/',
    ]:
        suppressed(BOOK+linkedin, referrer)
    visit(BOOK+linkedin)
    assert collect() == ['view_book']
    p.evaluate("location.hash = 'PRIVATE'")
    p.wait_for_function("window['ga-disable-G-BV9N14GL2W'] === true")
    p.evaluate("location.hash = ''; document.querySelector('.cover').addEventListener('click', e=>e.preventDefault()); document.querySelector('.cover img').click()")
    assert collect() == ['view_book']
    visit(BOOK+linkedin)
    p.click(prefs)
    p.click(reject)
    assert not ctx.cookies()
    suppressed(BOOK+pinterest, 'https://www.pinterest.com/')
    p.click(prefs)
    p.click(accept)
    p.wait_for_function('window.mockLoads === 1')
    assert collect() == ['view_book']
    p.click(prefs)
    p.click(reject)
    p.click(prefs)
    p.click(accept)
    assert collect() == ['view_book']
    print('2 campaigns, 3 approved origins and 21 invalid URL/referrer cases passed', flush=True)
    # Clear only the isolated test profile's progress to exercise a new learner.
    p.evaluate("Object.keys(localStorage).filter(k=>k.startsWith('iip-atlas-')).forEach(k=>localStorage.removeItem(k))")
    p.evaluate("sessionStorage.removeItem('observed')")
    visit(COURSE+'introduction/')
    assert collect()==['course_start']
    p.reload()
    assert collect()==[]
    for step in range(3):
        p.click('#next')
    assert collect().count('lesson_complete')==3
    p.click('#next')
    p.wait_for_url('**/module-1/index.html')
    assert collect()==['lesson_complete']
    assert not p.evaluate("sessionStorage.getItem('iip-analytics-intro-handoff-v1')")
    p.reload()
    assert collect()==[]
    p.evaluate("""() => {
      const choice = JSON.parse(localStorage.getItem('iip-analytics-consent-v1'));
      sessionStorage.setItem('iip-analytics-intro-handoff-v1',
        JSON.stringify({at: Date.now()-30001, decision: choice.decidedAt}));
    }""")
    p.reload()
    assert collect()==[]
    assert not p.evaluate("sessionStorage.getItem('iip-analytics-intro-handoff-v1')")
    visit('/learn/my-learning/')
    p.click('#action')
    p.wait_for_url('**/module-1/index.html?page=1')
    for n in range(1,7):
        module=COURSE+f'module-{n}/'
        visit(module+'?page=1')
        button={3:'#markComplete',6:'#next'}.get(n,'#complete')
        for lesson in range(4):
            p.click(button)
            assert collect()==['lesson_complete']*(lesson+1)
        visit(module+'?page=assignment')
        p.check('#assessmentConfirm' if n<=3 else '#assess')
        save='#assessmentSave' if n<=3 else '#saveAssessment'
        p.click(save)
        expected=['module_complete']+(['course_complete'] if n==6 else [])
        assert collect()==expected,(n,collect())
        p.click(save)
        assert collect()==expected
        p.reload()
        p.click(save)
        assert collect()==[]
        visit(module+'?page=1')
        p.click(button)
        assert collect()==[]
    visit('/learn/my-learning/')
    assert p.evaluate('IIPProgress.get("atlas").completed')==34
    assert not errors, errors
    p.reload()
    assert p.evaluate('IIPProgress.get("atlas").allDone') and collect()==[]
    counts=Counter(p.evaluate("sessionStorage.observed").split())
    assert counts==dict(course_start=1,lesson_complete=28,module_complete=6,course_complete=1),counts
    print('34 activities, review and resume passed',counts,flush=True)

    # Exercise actual download controls with fictional defaults. Blob URLs are
    # extensionless. Static companion links are left to Enhanced measurement.
    total=0
    ids='saveprompt export exportEstimates downloadAudit downloadCSV downloadEvidence downloadPrompt promptDownload downloadTasks downloadChecklist exportScenarios downloadExample exportPack exportCSV promptExport briefExport resourcePack resourceCSV resourceChecklist finalPack'
    selectors=','.join(['button[data-download]']+['#'+i for i in ids.split()])
    for n in range(1,7):
        module=COURSE+f'module-{n}/'
        count=0
        for page in ['1','2','3','4','assignment','resources']+(['builder'] if n==2 else []):
            visit(module+'?page='+page)
            if p.locator('textarea:visible').count():
                field=p.locator('textarea:visible').first
                if field.is_editable() and n in [1,6]:
                    field.fill('PRIVATE learner exercise and prompt')
            for index,button in enumerate(p.locator(selectors).all()):
                with p.expect_download() as got:
                    button.click()
                assert got.value.path().stat().st_size>0,got.value.suggested_filename
                assert collect()==['file_download']*(index+1)
                count+=1
        total+=count
        print('module',n,'download controls',count)
    # Chromium can hand static downloads to the network service outside
    # Playwright routing. Fetch the download targets through the mocked page.
    for path, expected in [(COURSE,2),('/books/ai-powered-pm/',6)]:
        visit(path)
        links=p.locator('a[download]')
        assert links.count()==expected
        for link in links.all():
            url=link.evaluate('a=>a.href')
            assert url.startswith(BASE+path)
            data=link.evaluate('async a=>Array.from(new Uint8Array(await (await fetch(a.href)).arrayBuffer()))')
            assert bytes(data)==(ROOT/urlsplit(url).path.lstrip('/')).read_bytes()
        if path==COURSE:
            total+=expected
            assert collect()==['view_course']
        else:
            assert collect()==[]
    assert total==36,total
    assert not errors,errors
    print('downloads passed')
