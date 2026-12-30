"""Daily import. Only public feed fields are retained. Run from repository root."""
import copy
import datetime as dt
import time
from adapters import CONFIG, FEEDS, parse, published as parse_date
from taxonomy import classify
import hashlib
import html
import json
import re
import sys
import os
import urllib.request

from pathlib import Path
from zoneinfo import ZoneInfo

WWR, REM = 'We Work Remotely', 'Remotive'
RUNTIME=Path('_remote/runtime.json')
STATE = Path('_data/remote.json')
HR = Path('hr/poslovi/index.html')
REMOTE = HR.parent / 'remote/index.html'
TYPES = {'full_time':'Puno radno vrijeme','part_time':'Nepuno radno vrijeme',
         'contract':'Ugovorni rad','freelance':'Honorarni rad','internship':'Praksa',
         'other':'Ostalo','temporary':'Privremeni rad'}
NOW = dt.datetime.now(dt.timezone.utc)


def clean(text):
    return ' '.join(html.unescape(re.sub('<[^>]*>', ' ', text or '')).split())


def fingerprint(text):
    return hashlib.sha256(text.encode()).hexdigest()


def fetch(url):
    request=urllib.request.Request(url,headers={
        'User-Agent':'Jobly/1.0 (+https://jobly.work/hr/poslovi/remote/)',
        'Accept':'application/rss+xml, application/xml, text/xml' if url==FEEDS[WWR] else 'application/json'})
    with urllib.request.urlopen(request,timeout=35) as response:
        if response.status != 200 or response.url != url:
            raise ValueError('unexpected response')
        raw=response.read(12_000_001)
    if len(raw)>12_000_000 or b'<!ENTITY' in raw or b'<!DOCTYPE' in raw:
        raise ValueError('invalid feed')
    return raw


from policy import describe, rejection, regions, areas
POLICY=2


def update(name,prior,items,now):
    if not items or len(items)<prior['received']*.65:
        raise ValueError('empty or partial feed')
    out=copy.deepcopy(prior)
    out.pop('excluded',None)
    jobs=out['jobs']
    seen=set()
    rejected=[]
    def reject(url,reason):
        rejected.append([fingerprint(url)[:20],reason])
    for url,co,title,geo,cat,kind,published,end,description in items:
        pattern=r'https://'+re.escape(CONFIG[name]['host'])+r'/remote-jobs/[a-zA-Z0-9_-]+(?:/[a-zA-Z0-9_-]+)?'
        if not re.fullmatch(pattern,url):
            reject(url,'invalid_url')
            continue
        if url in seen:
            reject(url,'duplicate_url')
            if url in jobs and rejection(clean(title),clean(description)) is None:
                # The same permalink may be syndicated with multiple local variants.
                other=describe(clean(geo),clean(title),clean(description))
                places=list(dict.fromkeys(jobs[url]['places']+other['places']))
                if places!=jobs[url]['places']:
                    from policy import labels
                    jobs[url].update(places=places,region=' / '.join(labels[k] for k in places),availability='verify')
            continue
        seen.add(url)
        old=prior['jobs'].get(url)
        try:
            valid=parse_date(published)<=now+dt.timedelta(minutes=5)
        except (ValueError,TypeError,OverflowError,AttributeError):
            valid=False
        body=clean(description)
        co,title,cat,geo=map(clean,(co,title,cat,geo))
        if not valid or not all([body,co,title]) or any(len(v)>210 or re.search(r'[{}<>]|https?://|[\x00-\x1f]',v) for v in (co,title,cat,geo)):
            reject(url,'invalid_fields')
            continue
        reason='expired' if end and end<=now.timestamp() else rejection(title,body)
        if reason:
            reject(url,reason)
            jobs.pop(url,None)
            continue
        info=describe(geo,title,body)
        jobs[url]=dict(**info,policy=POLICY,sourceCategory=cat,employer=co,title=title,geo=geo,
            revision=fingerprint(body),**classify(title,body),
            type=TYPES.get(kind.lower().replace('-','_'),''),lastPublished=published,
            firstSeen=old['firstSeen'] if old else now.isoformat(),end=end)
    if len(seen)<max(1,prior['received']*.65) or sum(x[1].startswith('invalid') for x in rejected)==len(items):
        raise ValueError('too few distinct or valid URLs')
    for url in list(jobs.keys()-seen):
        row=jobs[url]
        missing=row.setdefault('missing',now.isoformat())
        expired=row['end'] and row['end']<=now.timestamp()
        if expired or (CONFIG[name]['closure']=='confirmed_absence' and now-dt.datetime.fromisoformat(missing)>=dt.timedelta(hours=24)):
            reject(url,'expired' if expired else 'confirmed_absence')
            del jobs[url]
        elif 'places' not in row:
            row.update(describe(row['geo'],row['title'],''))
    loss=len(prior['jobs'].keys()-jobs.keys())
    if loss>=3 and loss>=len(prior['jobs'])*.25 and any(
            not prior['jobs'][u]['end'] or prior['jobs'][u]['end']>now.timestamp()
            for u in prior['jobs'].keys()-jobs.keys()):
        raise ValueError('abnormal removal')
    if prior.get('policy')==POLICY and len(jobs)>len(prior['jobs'])+max(30,len(items)*.65):
        raise ValueError('abnormal volume')
    out.update(checked=now.isoformat(),received=len(seen),raw=len(items),policy=POLICY,rejected=rejected)
    print(name,'feed',len(seen),'previous',len(prior['jobs']),'eligible',len(jobs),'rejected',len(rejected),
          'added',len(jobs.keys()-prior['jobs'].keys()),'removed',loss)
    return out


def key(v):
    return re.sub(r'[^\w+#]','',re.sub(r'\b(?:remote|inc|llc|ltd|full.time|work from home)\b','',v.casefold()))


def visible(state,now):
    result=[]
    keys=set()
    for name in FEEDS:
        if name not in state: continue
        state[name]['duplicates']=[]
        for url,row in state[name]['jobs'].items():
            pair=(key(row['employer']),key(row['title']))
            if pair in keys:
                state[name]['duplicates'].append([fingerprint(url)[:20],'duplicate_job'])
                continue
            if (row['end'] and row['end']<=now.timestamp()):
                continue
            keys.add(pair)
            result.append(dict(row,source=name,url=url))
    return result


def esc(v):
    return html.escape(v).replace("&#x27;","'").replace('{','&#123;').replace('}','&#125;')


def card(row,routes=None):
    x={k:esc(row[k]) for k in ('title','region','employer','category','type','note','source','url')}
    target=(routes or {}).get(row['url'],row['url'])
    internal=target.startswith('/')
    x['target']=esc(target)
    linkattrs='' if internal else ' target="_blank" rel="noopener"'
    label='Detalji oglasa' if internal else 'Oglas i prijava ↗'
    arrow='' if internal else '&nbsp;↗'
    attrs=' '.join(f'data-{k}="{x[k]}"' for k in ('title','region','employer','category','type'))
    details=' · '.join(filter(None,['Remote',x['region'],x['type'],x['note'],'Izvor: '+x['source']]))
    attrs+=' data-places="'+','.join(row.get('places',[]))+'"'
    return (f'<article class="vacancy" {attrs}><div><strong>{x["employer"]} · {x["category"]}</strong>'
            f'<h3><a lang="en" href="{x["target"]}"{linkattrs}>{x["title"]}{arrow}</a></h3><small>{details}</small></div>'
            f'<a class="apply" href="{x["target"]}"{linkattrs} aria-label="Oglas za {x["title"]} na {x["source"]}">{label}</a></article>')


def replace(pattern,content,text):
    result,count=re.subn(pattern,lambda m:content,text,flags=re.S)
    if count!=1:
        raise ValueError('unexpected page structure')
    return result


def render(state,now,registry=None):
    from lifecycle import active_routes
    routes=active_routes(registry) if registry else {}
    rows=[r for r in visible(state,now) if not registry or r["source"]!=WWR or r["url"] in routes]
    if len(rows)>10000:
        raise ValueError('capacity review or empty listing')
    checked=min(dt.datetime.fromisoformat(v['checked']) for v in state.values())
    dates=json.dumps([r['end']*1000 if r['end'] else None for r in rows],separators=(',',':'))
    pages={}
    fields=('title','employer','category','region','type','note','source','url','end','places')
    parts=[]
    size=16
    for start in range(size,len(rows),40):
        body=json.dumps([[x[k] for k in fields] for x in rows[start:start+40]],ensure_ascii=False,separators=(',',':'))
        filename='batch-'+fingerprint(body)[:20]+'.json'
        parts.append(filename)
        pages[REMOTE.parent/filename]=body+'\n'
    signature=fingerprint(json.dumps([[v[k] for k in fields] for v in rows]))[:20]
    def localdate(value):
        d=value.astimezone(ZoneInfo('Europe/Zagreb'))
        return f'{d.day}. {d.month}. {d.year}.'
    for path in (HR,REMOTE):
        text=path.read_text('utf8')
        text=replace(r'(?<=class="job-total">)\d+',str(len(rows)),text)
        text=replace(r'(?<=const dates=)\[[\d,null]*\]',dates,text)
        if path==REMOTE:
            feedback='<p id="share-status" role="status" aria-live="polite"></p><input id="share-fallback" aria-label="Poveznica za dijeljenje" readonly hidden style="width:100%">'
            marker=re.search(r'<p id="no-jobs"[^>]*>.*?</p>',text,re.S)
            if not marker:raise ValueError('missing empty state')
            text=replace(r'<p id="no-jobs"[^>]*>.*?(?=</section><script>)',marker[0]+'\n'.join(card(row,routes) for row in rows[:size])+feedback,text)
            prev=re.search(r'data-offers="([a-f0-9]+)"[^>]*>Provjereno [\d. ]+ · Promjena ponude [^<]+',text)
            changed=prev[0].split(' · Promjena ponude ')[1] if prev and prev[1]==signature else localdate(now)
            text=replace(r'<span(?: data-offers="[^"]+")?>Provjereno [^<]+</span>',
                f'<span data-offers="{signature}">Provjereno {localdate(checked)} · Promjena ponude {changed}</span>',text)
            for field in ('employer','category','type'):
                values=sorted({x[field] for x in rows if x[field]})
                text=replace(f'(<select name="{field}"><option value="">[^<]+</option>).*?</select>',
                             re.search(f'<select name="{field}"><option value="">[^<]+</option>',text)[0]+
                             ''.join('<option>'+esc(val)+'</option>' for val in values)+'</select>',text)
            text=replace(r'<select name="region">.*?</select>','<select name="region"><option value="">SVE DRŽAVE</option></select>',text)
            scope=sorted({k for row in rows for k in row['places']})
            geo={k:regions.get(k,[k]) for k in scope}
            cfg=json.dumps([geo,{k:areas[k] for k in scope if k in areas}],separators=(',',':'),ensure_ascii=False)
            script=Path(__file__).with_name('more.js').read_text('utf8').replace('__PARTS__',json.dumps(parts)).replace('__HOSTS__',json.dumps([v['host'] for v in CONFIG.values()])).replace('__GEO__',cfg).replace('__DATES__',dates).replace('__ROUTES__',json.dumps(routes)).replace('__SHARE_JS__',Path('_remote/share.js').read_text('utf8')).replace('__SHARE_CONFIG__',Path('_remote/share-config.json').read_text('utf8'))
            text=replace(r'(?<=</section><script>).*?(?=</main>)',script.strip()+'</script>',text)
        if path==REMOTE and 'id="share-link"' not in text:
            text=re.sub(r'<button\b[^>]*\bid="clear"',lambda m:'<button id="share-link" type="button">Kopiraj poveznicu</button>'+m[0],text,count=1)
        pages[path]=text
    return pages


def restore(state):
    if not RUNTIME.exists():
        return {}
    saved=json.loads(RUNTIME.read_text('utf8'))
    if saved.get('base')!=fingerprint(STATE.read_text('utf8')):
        return {}
    for name,data in state.items():
        meta=saved.get('sources',{}).get(name,{})
        data.update({k:meta[k] for k in ('received','checked') if k in meta})
        for url,row in data['jobs'].items():
            row.pop('missing',None)
            if fingerprint(url) in meta.get('missing',{}):
                row['missing']=meta['missing'][fingerprint(url)]
    return saved


def publication_changed(pages, removed):
    """Only public output or durable identity/lifecycle changes require a build.

    Source verification times/health remain available in runtime/status metadata.
    Never discard identity, status, deadlines, rights, history or visibility.
    """
    from details import REGISTRY
    def comparable(path, value):
        if isinstance(value, bytes):
            return value
        if path == REGISTRY:
            data = json.loads(value)
            data.pop('updated_at', None)
            for record in data['jobs'].values():
                record.pop('last_verified_at', None)
                record.pop('source_health', None)
            return data
        return re.sub(r'Provjereno [0-9. ]+', 'Provjereno ', value)
    for path, value in pages.items():
        if not path.exists():
            return True
        prior = path.read_bytes() if isinstance(value, bytes) else path.read_text('utf8')
        if comparable(path, value) != comparable(path, prior):
            return True
    return any(path.exists() for path in removed)


def main():
    state=json.loads(STATE.read_text('utf8'))
    for name in FEEDS:
        state.setdefault(name,dict(checked='1970-01-01T00:00:00+00:00',received=0,jobs={},excluded=[]))
    saved=restore(state)
    old={url:row for name in FEEDS for url,row in state[name]['jobs'].items()}
    oldurls={u for d in state.values() for u in d['jobs']}
    for p in REMOTE.parent.glob('batch-*.json'):
        oldurls.update(x[7] for x in json.loads(p.read_text('utf8')))
    runtime={'sources':{},'history':saved.get('history',[])[-59:],'closed':saved.get('closed',[])[-500:]}
    failed=[]
    start=time.monotonic()
    for name,url in FEEDS.items():
        cfg=CONFIG[name]
        data=state[name]
        age=NOW-dt.datetime.fromisoformat(data['checked'])
        errors=saved.get('sources',{}).get(name,{}).get('errors',0)
        status='recent'
        duration=0
        if age>=dt.timedelta(hours=cfg['min_hours']):
            begin=time.monotonic()
            try:
                raw=fetch(url)
                duration=round(time.monotonic()-begin,3)
                data=state[name]=update(name,data,list(parse(name,raw)),NOW)
                status='success'
                errors=0
            except Exception as exc:
                duration=round(time.monotonic()-begin,3)
                failed.append(name)
                errors+=1
                code=getattr(exc,'code',0)
                status='blocked' if code in (403,429) else 'invalid' if isinstance(exc,ValueError) else 'unavailable'
                print('::warning::',name,status,type(exc).__name__,code,'consecutive failures',errors)
        missing={fingerprint(u):j['missing'] for u,j in data['jobs'].items() if 'missing' in j}
        runtime['sources'][name]=dict(id=cfg['id'],checked=data['checked'],received=data['received'],
            errors=errors,status=status,missing=missing,fetch_s=duration)
        print(name,status,'last good',data['checked'],'age hours',round((NOW-dt.datetime.fromisoformat(data['checked'])).total_seconds()/3600,2),
              'unconfirmed absences',len(missing),'fetch seconds',duration)
    new=visible(state,NOW)
    urls={x['url'] for x in new}
    for name,data in state.items():
        decisions=data.get('rejected',[])+data.get('duplicates',[])
        for url,row in data['jobs'].items():
            if row.get('categoryReview'):
                print('::warning::Review occupation',name,fingerprint(url)[:20])
        runtime['sources'][name]['rejected']=decisions
        for ident,reason in decisions:
            print(name,ident,reason)
        if runtime['sources'][name]['status']=='success' and data.get('raw',0) and len(decisions)>=data['raw']:
            print('::warning::All incoming records rejected',name)
    for url in oldurls-urls:
        prior=old.get(url,{})
        reason='expired' if (prior.get('end') or 1e15)<=NOW.timestamp() else 'review'
        if prior.get('missing') and url not in state[REM]['jobs'] and url.startswith('https://remotive.com'):
            reason='confirmed_absence'
        runtime['closed'].append([NOW.date().isoformat(),fingerprint(url)[:20],reason])
    changed=False
    # Even during a total outage, only time-based closure/staleness may change.
    # The source records are retained; no failure is interpreted as source closure.
    if True:
        from lifecycle import sync
        from details import REGISTRY, artifacts
        previous=json.loads(REGISTRY.read_text('utf8')) if REGISTRY.exists() else None
        registry=sync(state,previous,NOW,runtime['sources'][WWR],{r['url'] for r in visible(state,NOW) if r['source']==WWR})
        pages=render(state,NOW,registry)
        details,removed=artifacts(state,registry)
        pages.update(details)
        changed=publication_changed(pages,removed)
        if changed:
            for p,text in pages.items():
                p.parent.mkdir(parents=True,exist_ok=True)
                if isinstance(text,bytes):p.write_bytes(text)
                else:p.write_text(text,encoding='utf8',newline='\n')
            for path in removed:
                if path.exists():path.unlink()
            for p in REMOTE.parent.glob('batch-*.json'):
                if p not in pages and re.fullmatch(r'batch-[0-9a-f]{20}\.json',p.name):
                    p.unlink()
            STATE.write_text(json.dumps(state,ensure_ascii=False,indent=2)+'\n',encoding='utf8',newline='\n')
    runtime['base']=fingerprint(STATE.read_text('utf8'))
    report=dict(at=NOW.isoformat(),run=os.getenv('GITHUB_RUN_ID'),event=os.getenv('GITHUB_EVENT_NAME'),
        before=len(oldurls),active=len(urls),added=len(urls-oldurls),removed=len(oldurls-urls),
        changed=changed,errors=failed,elapsed_s=round(time.monotonic()-start,3),
        counts={name:sum(r['source']==name for r in new) for name in FEEDS})
    report['processing_s']=round(max(0,report['elapsed_s']-sum(v['fetch_s'] for v in runtime['sources'].values())),3)
    runtime['history'].append(report)
    RUNTIME.write_text(json.dumps(runtime,separators=(',',':')),encoding='utf8')
    print(json.dumps(report))
    if failed:
        Path('_remote/degraded').touch()
    else:
        Path('_remote/degraded').unlink(missing_ok=True)
    if len(failed)==len(FEEDS):
        print('Both feeds unavailable: retained source data; only verified deadlines and stale visibility processed')


if __name__=='__main__':
    main()
