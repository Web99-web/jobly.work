"""Daily import. Only public feed fields are retained. Run from repository root."""
import copy
import datetime as dt
import time
from adapters import CONFIG, FEEDS, parse, published as parse_date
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
CATEGORIES = {'Customer Service':'Korisnička podrška','Customer Support':'Korisnička podrška',
              'Sales':'Prodaja','Management and Finance':'Financije','Writing':'Pisanje',
              'Information Technology':'IT podrška','Software Development':'Programiranje',
              'Sales and Marketing':'Prodaja i marketing','Design':'Dizajn','All Other Remote':'Ostalo'}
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


def geography(geo,title,body):
    """Unknown restrictions stay out of automatic publication."""
    text=title+' '+body
    if re.search(r'\b(hybrid|on[- ]?site|in[- ]office|office.based|no longer accepting|closed position|application deadline|US.only|UK.only|U\.?S\.? citizen|clearance|relocation|work permit|right to work|work authori[sz]ation|not eligible|excluding|except for|restricted to|residen(?:cy|ts?)|country restrictions)\b',text,re.I):
        return None
    if re.search(r'\b(?:USA?|UK|Canada|Australia|France|Germany|India|Turkey|LATAM|APAC|Americas|United States|United Kingdom|North America|London|New York|Singapore|Brazil|DACH|Japan|Poland|Spain|Netherlands|Italy|Portugal|Philippines)\b',title):
        return None
    if re.search(r'\b(must (?:be|live|work|reside)|based in|located in|available (?:only )?in|only (?:hiring|open|applicants)|applicants (?:from|in)|time ?zones?|hours? overlap|UTC|GMT|PST|EST|CET|eligible countries|live in|reside in|country list|[a-z]+ only\b|US-based|US remote|remote within|remote from|remote in|remote[- ,]+(?:US|UK|Canada|India))',text,re.I):
        return None
    regions=[v.lower().removesuffix(' only').strip() for v in geo.split(',')]
    if 'croatia' in regions:
        return 'Hrvatska'
    labels={'worldwide':'Worldwide','anywhere in the world':'Worldwide','global':'Worldwide',
            'europe':'Europa','eu':'EU','european union':'EU','emea':'EMEA'}
    if not regions or any(v not in labels for v in regions):
        return None
    if not re.search(r'\b(fully remote|100% remote|remote.first|work from anywhere|worldwide|anywhere in the world|across europe|remote across|globally distributed)\b',text,re.I):
        return None
    return ' / '.join(dict.fromkeys(labels[v] for v in regions))


def update(name,prior,items,now):
    if not items or len(items)<prior['received']*.65:
        raise ValueError('empty or partial feed')
    out=copy.deepcopy(prior)
    jobs=out['jobs']
    seen=set()
    held=0
    for url,co,title,geo,cat,kind,published,end,description in items:
        pattern=r'https://'+re.escape(CONFIG[name]['host'])+r'/remote-jobs/[a-zA-Z0-9_-]+(?:/[a-zA-Z0-9_-]+)?'
        if not re.fullmatch(pattern,url) or not description or not published:
            raise ValueError('invalid record')
        if url in seen:
            continue
        seen.add(url)
        old=prior['jobs'].get(url)
        if parse_date(published)>now+dt.timedelta(minutes=5):
            raise ValueError('future date')
        if end and end<=now.timestamp():
            jobs.pop(url,None)
            continue
        if fingerprint(url)[:20] in prior.get('excluded',[]):
            continue
        body=clean(description)
        co,title,cat=map(clean,(co,title,cat))
        if not all([body,co,title,cat,geo]) or any(len(v)>210 or re.search(r'[{}<>]|https?://',v) for v in (co,title,cat,geo)):
            raise ValueError('unsafe text')
        rev=fingerprint(body)
        if old and (old['revision'],old['geo'],old['title'],old['employer'])==(rev,geo,title,co):
            oldrow=jobs[url]
            oldrow.pop('missing',None)
            if oldrow.get('sourceCategory',cat)!=cat:
                oldrow['category']=CATEGORIES.get(cat,cat)
            oldrow['sourceCategory']=cat
            oldrow.update(end=end,lastPublished=published)
            if kind:
                oldrow['type']=TYPES.get(kind.lower().replace('-','_'),oldrow['type'])
            continue
        region=geography(geo,title,body)
        if not region:
            held+=1
            if old:
                jobs.pop(url)
            continue
        if not old and end and end-now.timestamp()<86400:
            continue
        jobs[url]=dict(sourceCategory=cat,employer=co,title=title,geo=geo,region=region,revision=rev,
                       category=CATEGORIES.get(cat,'Programiranje' if 'Programming' in cat else cat),
                       type=TYPES.get(kind.lower().replace('-','_'),''),
                       note='provjerite uvjete poslodavca',lastPublished=published,
                       firstSeen=old['firstSeen'] if old else now.isoformat(),end=end)
    if len(seen)<prior['received']*.65:
        raise ValueError('too few distinct URLs')
    for url in list(jobs.keys()-seen):
        row=jobs[url]
        missing=row.setdefault('missing',now.isoformat())
        # WWR is a rolling RSS window. Disappearance is not a closure signal.
        if (row['end'] and row['end']<=now.timestamp()) or (
                CONFIG[name]['closure']=='confirmed_absence' and now-dt.datetime.fromisoformat(missing)>=dt.timedelta(hours=24)):
            del jobs[url]
    loss=len(prior['jobs'].keys()-jobs.keys())
    if loss>=3 and loss>=len(prior['jobs'])*.25 and any(
            not prior['jobs'][u]['end'] or prior['jobs'][u]['end']>now.timestamp()
            for u in prior['jobs'].keys()-jobs.keys()):
        raise ValueError('abnormal removal')
    if len(jobs)>len(prior['jobs'])+30:
        raise ValueError('abnormal volume')
    out.update(checked=now.isoformat(),received=len(seen))
    print(name,'feed',len(seen),'previous',len(prior['jobs']),'eligible',len(jobs),'held',held,
          'added',len(jobs.keys()-prior['jobs'].keys()),'removed',loss)
    return out


def key(v):
    return re.sub(r'[^\w+#]','',re.sub(r'\b(?:remote|inc|llc|ltd|full.time|work from home)\b','',v.casefold()))


def visible(state,now):
    result=[]
    keys=set()
    for name in FEEDS:
        if name not in state: continue
        for url,row in state[name]['jobs'].items():
            pair=(key(row['employer']),key(row['title']))
            if pair in keys or (row['end'] and row['end']<=now.timestamp()):
                continue
            keys.add(pair)
            result.append(dict(row,source=name,url=url))
    return result


def esc(v):
    return html.escape(v).replace("&#x27;","'").replace('{','&#123;').replace('}','&#125;')


def card(row):
    x={k:esc(row[k]) for k in ('title','region','employer','category','type','note','source','url')}
    attrs=' '.join(f'data-{k}="{x[k]}"' for k in ('title','region','employer','category','type'))
    details=' · '.join(filter(None,['Remote',x['region'],x['type'],x['note'],'Izvor: '+x['source']]))
    return (f'<article class="vacancy" {attrs}><div><strong>{x["employer"]} · {x["category"]}</strong>'
            f'<h3><a lang="en" href="{x["url"]}" target="_blank" rel="noopener">{x["title"]}&nbsp;↗</a></h3><small>{details}</small></div>'
            f'<a class="apply" href="{x["url"]}" target="_blank" rel="noopener" aria-label="Oglas za {x["title"]} na {x["source"]}">Oglas i prijava ↗</a></article>')


def replace(pattern,content,text):
    result,count=re.subn(pattern,lambda m:content,text,flags=re.S)
    if count!=1:
        raise ValueError('unexpected page structure')
    return result


def render(state,now):
    rows=visible(state,now)
    if len(rows)>1000:
        raise ValueError('capacity review required')
    if not rows:
        raise ValueError('empty listing')
    checked=min(dt.datetime.fromisoformat(v['checked']) for v in state.values()).astimezone(ZoneInfo('Europe/Zagreb'))
    dates=json.dumps([r['end']*1000 if r['end'] else None for r in rows],separators=(',',':'))
    pages={}
    fields=('title','employer','category','region','type','note','source','url','end')
    parts=[]
    for start in range(40,len(rows),40):
        body=json.dumps([[x[k] for k in fields] for x in rows[start:start+40]],ensure_ascii=False,separators=(',',':'))
        filename='batch-'+fingerprint(body)[:20]+'.json'
        parts.append(filename)
        pages[REMOTE.parent/filename]=body+'\n'
    for path in (HR,REMOTE):
        text=path.read_text('utf8')
        text=replace(r'(?<=class="job-total">)\d+',str(len(rows)),text)
        text=replace(r'(?<=const dates=)\[[\d,null]*\]',dates,text)
        if path==REMOTE:
            text=replace(r'<article class="vacancy".*?(?=</section><script>)','\n'.join(map(card,rows[:40])),text)
            text=replace(r'(?<=Provjereno )\d+\. \d+\. \d+\.',f'{checked.day}. {checked.month}. {checked.year}.',text)
            for field in ('employer','region','category','type'):
                values=sorted({x[field] for x in rows if x[field]})
                text=replace(f'(<select name="{field}"><option value="">[^<]+</option>).*?</select>',
                             re.search(f'<select name="{field}"><option value="">[^<]+</option>',text)[0]+
                             ''.join('<option>'+esc(val)+'</option>' for val in values)+'</select>',text)
            standard=Path(__file__).with_name('standard.txt').read_text('utf8').strip()
            script=standard.replace(standard[standard.index('['):standard.index(']')+1],dates,1)
            if parts:
                # The initial list remains usable without scripts. Extra cards are built with textContent.
                extra=Path(__file__).with_name('more.js').read_text('utf8').replace('__PARTS__',json.dumps(parts)).replace('__HOSTS__',json.dumps([v['host'] for v in CONFIG.values()]))
                script=script.split('if(cards.length)')[0].replace('let count=0;', 'window.joblyTemplate=cards[0].cloneNode(true);let count=0;')+'}</script><script>'+extra+'</script>'
            text=replace(r'(?<=</section><script>).*?(?=</main>)',script,text)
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


def main():
    state=json.loads(STATE.read_text('utf8'))
    for name in FEEDS:
        state.setdefault(name,dict(checked='1970-01-01T00:00:00+00:00',received=0,jobs={},excluded=[]))
    saved=restore(state)
    old={url:row for name in FEEDS for url,row in state[name]['jobs'].items()}
    oldurls=set(re.findall(r'<a lang="en" href="([^"]+)"',REMOTE.read_text('utf8')))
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
    for url in oldurls-urls:
        prior=old.get(url,{})
        reason='expired' if (prior.get('end') or 1e15)<=NOW.timestamp() else 'review'
        if prior.get('missing') and url not in state[REM]['jobs'] and url.startswith('https://remotive.com'):
            reason='confirmed_absence'
        runtime['closed'].append([NOW.date().isoformat(),fingerprint(url)[:20],reason])
    changed=False
    if len(failed)<len(FEEDS):
        pages=render(state,NOW)
        def stable(s):
            return re.sub(r'Provjereno [0-9. ]+', 'Provjereno ', s)
        changed=any(not p.exists() or stable(text)!=stable(p.read_text('utf8')) for p,text in pages.items())
        if changed:
            for p,text in pages.items():
                p.write_text(text,encoding='utf8',newline='\n')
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
    if len(failed)==len(FEEDS):
        sys.exit('Both feeds unavailable, no publication')


if __name__=='__main__':
    main()
