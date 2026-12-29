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
                s=re.sub(r'<button id="share-link".*?</button>|<p id="share-status".*?</p>|<input id="share-fallback"[^>]*>','',s,flags=re.S)
                s=re.sub(r'const dates=\[[^]]+\]|class="job-total">\d+|data-offers="[^"]+">Provjereno [^<]+','',s)
                s=re.sub(r'<option>.*?</option>','',s)
                return re.sub(r'<article class="vacancy".*?</main>','',s,flags=re.S)
            check(fixed(previous)==fixed(text),'non-listing change')
    check(len(set(re.findall(r'https://www.facebook.com/groups/[^"]+',hr)))==23,'groups')
    for tag in re.findall(r'<a [^>]+href="https://www.facebook.com/groups/[^>]+>',hr):
        check('target="_blank"' in tag and 'noopener' in tag,'group target')
    check('href="/hr/poslovi/remote/"' in hr and 'href="/hr/poslovi/"' in remote,'links')
    check('jobly.work/hr/poslovi/remote/' in get('sitemap.xml',sha),'sitemap')
    check('ne jamče mogućnost rada iz Hrvatske' in remote and 'JobPosting' not in remote,'warning')
    catalog=json.loads(Path(__file__).with_name('sources.json').read_text('utf8'))
    allowed={c['host']:c['name'] for c in catalog if c['active']}
    registry=json.loads(Path('_data/remote-pages.json').read_text('utf8')) if Path('_data/remote-pages.json').exists() else {'jobs':{}}
    by_route={r['locales']['hr-HR']:r['source_url'] for r in registry['jobs'].values()}
    by_url={r['source_url']:r['locales']['hr-HR'] for r in registry['jobs'].values() if r['status']=='ACTIVE' and r.get('publishable')}
    urls=[]
    keys=set()
    counts={}
    for segment in remote.split('<article class="vacancy"')[1:]:
        card=segment.split('</article>')[0]
        links=re.findall('href="([^"]+)"',card)
        check(len(links)==2 and links[0]==links[1],'apply URL')
        internal=links[0].startswith('/')
        check(card.count('target="_blank" rel="noopener"')==(0 if internal else 2),'protected new tabs')
        url=by_route.get(links[0],links[0])
        match=re.fullmatch(r'https://([a-z0-9.-]+)/remote-jobs/[-a-zA-Z0-9_/]+',url)
        check(match and match[1] in allowed,'host')
        source=allowed[match[1]]
        check('Izvor: '+source in card,'attribution')
        check(not re.search(r'<(?!div|strong|h3|a |small|/)',card),'untrusted markup')
        pair=tuple(html.unescape(re.search('data-'+k+'="([^"]+)"',card)[1]).casefold() for k in ('employer','title'))
        check(pair not in keys and url not in urls,'duplicate')
        keys.add(pair)
        urls.append(url)
        counts[source]=counts.get(source,0)+1
    check(0<=len(urls)<=40 and len(urls)==len(re.findall('<article class="vacancy"',remote)),'empty')
    first=set(urls)
    for filename in re.findall(r'"(batch-[a-f0-9]{20}\.json)"',remote):
        content=get('hr/poslovi/remote/'+filename,sha)
        check(hashlib.sha256(content.rstrip().encode()).hexdigest()[:20]==filename[6:-5],'batch checksum')
        batch=json.loads(content)
        check(0<len(batch)<=40,'batch size')
        for title,company,category,region,kind,note,source,url,end,places in batch:
            check(isinstance(places,list) and all(re.fullmatch('[a-zA-Z]+',k) for k in places),'invalid location')
            check(source in allowed.values(),'attribution')
            domain=next(host for host,name in allowed.items() if name==source)
            check(url.startswith('https://'+domain+'/remote-jobs/') and url not in urls,'batch URL')
            pair=(company.casefold(),title.casefold())
            check(pair not in keys and region and title,'batch duplicate or incomplete')
            keys.add(pair)
            urls.append(url)
            counts[source]=counts.get(source,0)+1
    state=json.loads(Path('_data/remote.json').read_text('utf8'))
    from taxonomy import label
    expected={u:v for data in state.values() for u,v in data['jobs'].items()}
    for u in urls:
        row=expected[u]
        check('sourceCategory' in row and row['category']==label(row['categoryId']),'category metadata')
        check(row['categoryReview']==(row['categoryId']=='review'),'review flag')
    options=re.search(r'<select name="category">(.+?)</select>',remote)[1]
    categories=[html.unescape(v) for v in re.findall('<option>([^<]+)</option>',options)]
    check(len(categories)==len(set(categories)) and set(categories)=={expected[u]['category'] for u in urls},'category filter')
    for segment in remote.split('<article class="vacancy"')[1:]:
        target=re.search('href="([^"]+)"',segment)[1]
        u=by_route.get(target,target)
        check(html.unescape(re.search('data-category="([^"]+)"',segment)[1])==expected[u]['category'],'card category')
    for filename in re.findall(r'"(batch-[a-f0-9]{20}\.json)"',remote):
        for entry in json.loads((Path(b).parent/filename).read_text('utf8')):
            check(entry[2]==expected[entry[7]]['category'],'batch category')
    for src,data in state.items():
        check(all('Izvor: '+src in remote.split('href="'+by_url.get(u,u)+'"',1)[1].split('</article>')[0]
                  for u in first if u in data['jobs']),'source')
    check('SVE DRŽAVE' in remote and 'aktualnih oglasa' in remote,'filters')
    expected_urls={u for d in state.values() for u in d['jobs'] if hashlib.sha256(u.encode()).hexdigest()[:20] not in {x[0] for x in d.get('duplicates',[])}}
    if changes:
        expected_urls={u for u in expected_urls if (not expected[u].get('end') or expected[u]['end']>dt.datetime.now().timestamp()) and (not u.startswith('https://weworkremotely.com') or u in by_url)}
        check(set(urls)==expected_urls,'dropped listings')
    check(set(urls)<=set().union(*(s['jobs'] for s in state.values())),'unknown vacancy')
    for text in [hr,remote]:
        check(f'class="job-total">{len(urls)}</span>' in text,'badge')
        dates=json.loads(re.search(r'const dates=(\[[^]]*\])',text)[1])
        check(len(dates)==len(urls),'dates')
        if changes:
            check(all(d is None or d>dt.datetime.now().timestamp()*1000 for d in dates),'expired')
    from check_details import verify as details_verify
    details_verify(sha)
    print('PASS',sha,counts,'total',len(urls),'sha256',hashlib.sha256(remote.encode()).hexdigest())


if __name__=='__main__':
    verify(sys.argv[1],sys.argv[1]=='local')
