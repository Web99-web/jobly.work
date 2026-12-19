"""Daily import. Only public feed fields are retained. Run from repository root."""
import copy
import datetime as dt
import email.utils
import hashlib
import html
import json
import re
import sys
import os
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from zoneinfo import ZoneInfo

WWR, REM = 'We Work Remotely', 'Remotive'
FEEDS = {WWR:'https://weworkremotely.com/remote-jobs.rss', REM:'https://remotive.com/api/remote-jobs'}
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


def parse(name,raw):
    if name==WWR:
        items=ET.fromstring(raw).findall('./channel/item')
        for el in items:
            x={c.tag:c.text or '' for c in el}
            company,_,title=x['title'].partition(': ')
            yield (x['link'].split('?')[0],company,title,x.get('region',''),x['category'],
                   x.get('type',''),x['pubDate'],int(email.utils.parsedate_to_datetime(x['expires_at']).timestamp()),x['description'])
    else:
        response=json.loads(raw)
        rows=response['jobs']
        if int(response.get('job-count',len(rows)))!=len(rows):
            raise ValueError('incomplete')
        for x in rows:
            yield (x['url'],x['company_name'],x['title'],x['candidate_required_location'],
                   x['category'],x.get('job_type') or '',x['publication_date'],None,x['description'])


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
        pattern=(r'https://weworkremotely\.com/remote-jobs/[a-zA-Z0-9_-]+' if name==WWR
                 else r'https://remotive\.com/remote-jobs/[a-zA-Z0-9_-]+/[a-zA-Z0-9_-]+')
        if not re.fullmatch(pattern,url) or not description or not published:
            raise ValueError('invalid record')
        if url in seen:
            continue
        seen.add(url)
        old=prior['jobs'].get(url)
        if end and end<=now.timestamp():
            jobs.pop(url,None)
            continue
        if fingerprint(url)[:20] in prior['excluded']:
            continue
        body=clean(description)
        co,title,cat=map(clean,(co,title,cat))
        if not all([body,co,title,cat,geo]) or any(len(v)>210 or re.search(r'[{}<>]|https?://',v) for v in (co,title,cat,geo)):
            raise ValueError('unsafe text')
        rev=fingerprint(body)
        if old and (old['revision'],old['geo'],old['title'],old['employer'])==(rev,geo,title,co):
            oldrow=jobs[url]
            oldrow.pop('missing',None)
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
        jobs[url]=dict(employer=co,title=title,geo=geo,region=region,revision=rev,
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
                name==REM and now-dt.datetime.fromisoformat(missing)>=dt.timedelta(hours=24)):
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
    if not rows:
        raise ValueError('empty listing')
    checked=min(dt.datetime.fromisoformat(v['checked']) for v in state.values()).astimezone(ZoneInfo('Europe/Zagreb'))
    dates=json.dumps([r['end']*1000 if r['end'] else None for r in rows],separators=(',',':'))
    pages={}
    for path in (HR,REMOTE):
        text=path.read_text('utf8')
        text=replace(r'(?<=class="job-total">)\d+',str(len(rows)),text)
        text=replace(r'(?<=const dates=)\[[\d,null]*\]',dates,text)
        if path==REMOTE:
            text=replace(r'<article class="vacancy".*?(?=</section><script>)','\n'.join(map(card,rows)),text)
            text=replace(r'(?<=Provjereno )\d+\. \d+\. \d+\.',f'{checked.day}. {checked.month}. {checked.year}.',text)
            for field in ('employer','region','category','type'):
                values=sorted({x[field] for x in rows if x[field]})
                text=replace(f'(<select name="{field}"><option value="">[^<]+</option>).*?</select>',
                             re.search(f'<select name="{field}"><option value="">[^<]+</option>',text)[0]+
                             ''.join('<option>'+esc(val)+'</option>' for val in values)+'</select>',text)
        pages[path]=text
    return pages


def main():
    state=json.loads(STATE.read_text('utf8'))
    before=visible(state,NOW)
    failed=[]
    for name,url in FEEDS.items():
        if (os.getenv('GITHUB_EVENT_NAME')=='schedule' and name==REM and
                NOW-dt.datetime.fromisoformat(state[name]['checked']) < dt.timedelta(hours=2)):
            print(name,'recent successful refresh, reusing snapshot')
            continue
        try:
            state[name]=update(name,state[name],list(parse(name,fetch(url))),NOW)
        except Exception as exc:
            failed.append(name)
            print('::warning::',name,'kept previous snapshot',type(exc).__name__,getattr(exc,'code',''),
                  exc.args[0] if type(exc) is ValueError and exc.args[0] in
                  ('empty or partial feed','invalid record','unsafe text','abnormal volume','abnormal removal','incomplete','too few distinct URLs') else '')
    if len(failed)==2:
        sys.exit('Both feeds unavailable, no publication')
    pages=render(state,NOW)
    for path,text in pages.items():
        path.write_text(text,encoding='utf8',newline='\n')
    STATE.write_text(json.dumps(state,ensure_ascii=False,indent=2)+'\n',encoding='utf8',newline='\n')
    line=f'Previous {len(before)}, current {len(visible(state,NOW))}, fallback {failed}, standard public runner, no AI'
    print(line)
    if failed:
        Path('_remote/degraded').touch()


if __name__=='__main__':
    main()
