"""Run from repository root with Python Playwright and Chromium. No network passthrough."""
from pathlib import Path
from urllib.parse import urlsplit, unquote
from playwright.sync_api import sync_playwright
from collections import Counter
import json, mimetypes, shutil

ROOT = Path.cwd()
BASE = 'https://ideasintopractice.github.io'
COURSE = '/learn/courses/ai-project-planning/'
BOOK = '/books/ai-powered-project-manager/'
TAG = 'https://www.googletagmanager.com/gtag/js?id=G-BV9N14GL2W'
PAGES = sorted('/' + str(f.relative_to(ROOT))[:-10] for f in ROOT.rglob('index.html'))
errors, requests = [], []
mock = """
window.mockLoads = (window.mockLoads || 0) + 1;
if (!window['ga-disable-G-BV9N14GL2W']) {
  document.cookie = '_ga=mock; path=/; Secure';
  document.cookie = '_ga_BV9N14GL2W=mock; path=/; Secure';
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
    commands = p.evaluate('Array.from(window.dataLayer || [], a=>Array.from(a))')
    assert 'PRIVATE' not in json.dumps(commands,default=str)
    for command in commands:
        if command[0]=='event':
            for key,value in command[2].items():
                assert value in {
                    'course_id':['ai-project-planning'], 'book_id':['ai-powered-project-manager'],
                    'module_id':['introduction']+[f'module-{i}' for i in range(1,7)],
                    'lesson_id':list('1234')
                }[key]
    assert sum(c[0]=='config' for c in commands)==1, commands
    assert p.evaluate('mockLoads')==1
    assert commands[0][2]['analytics_storage']=='denied'
    assert commands[1][2]['analytics_storage']=='granted'
    for cmd in commands:
        if cmd[0]=='consent':
            assert all(cmd[2][k]=='denied' for k in ('ad_storage','ad_user_data','ad_personalization'))
        if cmd[0]=='config':
            assert cmd[1]=='G-BV9N14GL2W' and '?' not in cmd[2]['page_location']
            assert not cmd[2]['allow_google_signals'] and not cmd[2]['allow_ad_personalization_signals']
        if cmd[0]=='event':
            assert set(cmd[2]) <= {'book_id','course_id','module_id','lesson_id'}
    return [c[1] for c in commands if c[0]=='event']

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


with sync_playwright() as pw:
    b = pw.chromium.launch(executable_path=shutil.which('chromium'),
                           args=['--no-sandbox', '--host-resolver-rules=MAP * ~NOTFOUND'])
    ctx = b.new_context(service_workers='block')
    ctx.route('**/*', route)
    # Retain only names to check the final intro step during navigation.
    ctx.add_init_script("""
      const layer = window.dataLayer = [];
      layer.push = function(command) {
        if (command[0] === 'event') {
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
            if path=='/' and width in (390,1440):
                p.screenshot(path=str(Path(__file__).with_name(f'consent-{width}.png')))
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
    print('campaigns, origin-only referrers, unsafe addresses, consent and deduplication passed', flush=True)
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
