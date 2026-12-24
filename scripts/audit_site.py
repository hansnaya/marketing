"""Run the same checks as the public dashboard, then check rendered links."""
import csv
import html
import ipaddress
import json
import os
import socket
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit, urljoin, urldefrag, unquote
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError
from playwright.sync_api import sync_playwright

host = 'https://hansnaya.github.io'
local = 'http://127.0.0.1:8828'
links = set()

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None

def check(url):
    try:
        target = url
        for _ in range(5):
            u = urlsplit(target)
            if u.scheme not in ('http','https') or u.username or u.password or u.port not in (None,80,443):
                return '검토 필요'
            if u.netloc == 'hansnaya.github.io':
                path = Path('_site',unquote(u.path).lstrip('/')).resolve()
                if not path.is_relative_to(Path('_site').resolve()):
                    return '경로 확인'
                if path.is_dir():
                    path = path / 'index.html'
                return 'OK' if path.is_file() else '내부 파일 없음'
            if any(not ipaddress.ip_address(a[4][0]).is_global for a in socket.getaddrinfo(u.hostname,443)):
                return '비공개 주소 제외'
            opener = build_opener(NoRedirect())
            try:
                with opener.open(Request(target, method='HEAD'),timeout=6):
                    return 'OK'
            except HTTPError as err:
                if err.code in (301,302,303,307,308) and err.headers.get('Location'):
                    target = urljoin(target,err.headers['Location'])
                    continue
                if err.code in (404,410,405,501):
                    with opener.open(Request(target,method='GET'),timeout=6):
                        return 'OK'
                return 'HTTP '+str(err.code)+' 재확인'
        return '리디렉션 확인'
    except HTTPError as err:
        return 'HTTP '+str(err.code)
    except Exception as err:
        return '재확인 '+type(err).__name__

with sync_playwright() as p:
    browser = p.chromium.launch(channel='chrome')
    page = browser.new_page(viewport={'width':390,'height':844})
    page.route('**/*', lambda r:r.continue_() if r.request.url.startswith(local+'/') else r.abort())
    page.goto(local+'/marketing/seo-check/')
    page.wait_for_function("document.querySelector('#report')?.textContent.length > 0",timeout=180000)
    data = json.loads(page.locator('#report').text_content())
    assert len(data['rows']) >= 3
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
    page.locator('summary').first.click()
    page.locator('.panel input').first.fill('텔레그램')
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
    with page.expect_download() as dl:
        page.locator('#save').click()
    dl.value.save_as('seo.csv')
    for row in data['rows']:
        page.goto(local+row['path'], wait_until='domcontentloaded')
        for href in page.eval_on_selector_all('a[href],img[src]', 'els=>els.map(a=>a.href||a.src)'):
            if not href or not href.startswith(('http://','https://')):
                continue
            url=urldefrag(href).url
            if url.startswith(local+'/'):
                url=host+url[len(local):]
            links.add((row['path'],url))
    browser.close()

with ThreadPoolExecutor(6) as pool:
    unique=sorted({url for _,url in links})
    statuses=dict(zip(unique,pool.map(check,unique)))
def safe(s):
    return "'"+s if s.lstrip().startswith(('=','@','-','+')) else s
with open('links.csv','w',encoding='utf-8-sig',newline='') as f:
    writer=csv.writer(f)
    writer.writerow(['출처','URL','검사 결과'])
    for path,url in sorted(links):
        writer.writerow([safe(path),safe(url),statuses[url]])
with open(os.environ['GITHUB_STEP_SUMMARY'],'a') as f:
    print('## SEO · '+data['summary'],file=f)
    for line in data['notes']:
        print('- '+html.escape(line),file=f)
    print('### 페이지 진단',file=f)
    for row in data['rows'][:100]:
        print('- '+str(row['score'])+'점 '+html.escape(row['path']+' '+' / '.join(row['issues'])),file=f)
    print('### 링크 검사 · '+str(len(unique))+'개 · 확인 필요 '+str(sum(s!='OK' for s in statuses.values()))+'개',file=f)
    print('외부 서버가 자동 요청을 제한할 수 있습니다. 출처별 결과는 links.csv에서 확인하세요.',file=f)
    for url,status in [(u,s) for u,s in statuses.items() if s!='OK'][:40]:
        print('- '+html.escape(status+' '+url),file=f)
if any(row['score']==0 for row in data['rows']):
    raise SystemExit('Check page loading')

print(data['summary'])
print('links:',len(unique),'check:',sum(s!='OK' for s in statuses.values()))
print('issues:',[(r['path'],r['issues']) for r in data['rows'] if r['issues']])
