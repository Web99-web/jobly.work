"""Convert the publishers' public formats to a common external listing."""
import datetime as dt
import email.utils
import json
import xml.etree.ElementTree as ET
from pathlib import Path


def wwr(raw):
    for el in ET.fromstring(raw).findall('./channel/item'):
        x={c.tag:c.text or '' for c in el}
        company,_,title=x['title'].partition(': ')
        yield (x['link'].split('?')[0],company,title,x.get('region',''),x['category'],
               x.get('type',''),x['pubDate'],int(email.utils.parsedate_to_datetime(x['expires_at']).timestamp()),x['description'])


def remotive(raw):
    response=json.loads(raw)
    rows=response['jobs']
    if int(response.get('job-count',len(rows)))!=len(rows):
        raise ValueError('incomplete')
    for x in rows:
        yield (x['url'],x['company_name'],x['title'],x['candidate_required_location'],
               x['category'],x.get('job_type') or '',x['publication_date'],None,x['description'])


ADAPTERS={'wwr':wwr,'remotive':remotive}
ALL=json.loads(Path(__file__).with_name('sources.json').read_text('utf8'))
CONFIG={s['name']:s for s in ALL if s['active']}
FEEDS={n:s['url'] for n,s in CONFIG.items()}
if len(set(s['id'] for s in ALL))!=len(ALL) or any(
        c['adapter'] not in ADAPTERS or not c['terms'] or not c['url'].startswith('https://')
        or not c['min_hours'] or c['owner']!='external' for c in CONFIG.values()):
    raise ValueError('invalid source configuration')


def parse(name,raw):
    yield from ADAPTERS[CONFIG[name]['adapter']](raw)


def published(value):
    if value[:4].isdigit():
        date=dt.datetime.fromisoformat(value)
        return date if date.tzinfo else date.replace(tzinfo=dt.timezone.utc)
    return email.utils.parsedate_to_datetime(value)
