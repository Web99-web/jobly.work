"""Independent checks for the public Jobly pages and staged files."""
import datetime as dt
import hashlib
import html
import json
import re
import subprocess
import sys
import urllib.request
from pathlib import Path


def check(ok,reason):
    if not ok:
        raise ValueError(reason)


def get(path,sha):
    if sha=='local':
        return Path(path).read_text('utf8')
    route=path.removesuffix('index.html')
    with urllib.request.urlopen('https://jobly.work/'+route+'?remote='+sha,timeout=25) as r:
        check(r.status==200 and r.url.startswith('https://jobly.work/'),'public HTTP')
        return r.read().decode().replace('\r\n','\n')


def verify(sha,changes=False):
    a,b='hr/poslovi/index.html','hr/poslovi/remote/index.html'
    hr,remote=get(a,sha),get(b,sha)
    for path,text in [(a,hr),(b,remote)]:
        expected=Path(path).read_text('utf8').split('<!doctype html>',1)[1].split('</body>')[0]
        check(expected in text,'public output differs: '+path)
        check('Poslovi u Hrvatskoj i međunarodne' in text and 'class="job-tabs"' in text,'navigation')
        if changes:
            previous=subprocess.check_output(['git','show','HEAD:'+path]).decode().replace('\r\n','\n')
            def fixed(s):
                s=re.sub(r'const dates=\[[^]]+\]|class="job-total">\d+|Provjereno [\d. ]+','',s)
                s=re.sub(r'<option>.*?</option>','',s)
                return re.sub(r'<article class="vacancy".*?</section>','',s,flags=re.S)
            check(fixed(previous)==fixed(text),'non-listing change')
    check(len(set(re.findall(r'https://www.facebook.com/groups/[^"]+',hr)))==23,'groups')
    for tag in re.findall(r'<a [^>]+href="https://www.facebook.com/groups/[^>]+>',hr):
        check('target="_blank"' in tag and 'noopener' in tag,'group target')
    check('href="/hr/poslovi/remote/"' in hr and 'href="/hr/poslovi/"' in remote,'links')
    check('jobly.work/hr/poslovi/remote/' in get('sitemap.xml',sha),'sitemap')
    check('ne jamče mogućnost rada iz Hrvatske' in remote and 'JobPosting' not in remote,'warning')
    urls=[]
    keys=set()
    counts={}
    for segment in remote.split('<article class="vacancy"')[1:]:
        card=segment.split('</article>')[0]
        links=re.findall('href="([^"]+)"',card)
        check(len(links)==2 and links[0]==links[1],'apply URL')
        check(card.count('target="_blank" rel="noopener"')==2,'protected new tabs')
        url=links[0]
        check(re.fullmatch(r'https://(weworkremotely\.com|remotive\.com)/remote-jobs/[-a-zA-Z0-9_/]+',url),'host')
        source='We Work Remotely' if url.startswith('https://weworkremotely.com/') else 'Remotive'
        check('Izvor: '+source in card,'attribution')
        check(not re.search(r'<(?!div|strong|h3|a |small|/)',card),'untrusted markup')
        pair=tuple(html.unescape(re.search('data-'+k+'="([^"]+)"',card)[1]).casefold() for k in ('employer','title'))
        check(pair not in keys and url not in urls,'duplicate')
        keys.add(pair)
        urls.append(url)
        counts[source]=counts.get(source,0)+1
    check(urls and len(urls)==len(re.findall('<article class="vacancy"',remote)),'empty')
    state=json.loads(Path('_data/remote.json').read_text('utf8'))
    for src,data in state.items():
        check(all('Izvor: '+src in remote.split('href="'+u+'"',1)[1].split('</article>')[0]
                  for u in urls if u in data['jobs']),'source')
    check(set(urls)<=set().union(*(s['jobs'] for s in state.values())),'unknown vacancy')
    for text in [hr,remote]:
        check(f'class="job-total">{len(urls)}</span>' in text,'badge')
        dates=json.loads(re.search(r'const dates=(\[[^]]+\])',text)[1])
        check(len(dates)==len(urls),'dates')
        if changes:
            check(all(d is None or d>dt.datetime.now().timestamp()*1000 for d in dates),'expired')
    print('PASS',sha,counts,'total',len(urls),'sha256',hashlib.sha256(remote.encode()).hexdigest())


if __name__=='__main__':
    verify(sys.argv[1],sys.argv[1]=='local')
