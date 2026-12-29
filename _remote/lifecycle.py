"""Persisted WWR identities. Network health never changes a job to EXPIRED."""
import copy
import datetime as dt
import hashlib
import re
import unicodedata

SOURCE = 'We Work Remotely'
RIGHTS = 'WWR-RSS-minimal-2026-12-29'
RETENTION_DAYS = 30  # Jobly-only neutral notice, no expired source content.


def ident(url):
    return hashlib.sha256(url.encode()).hexdigest()[:20]


def stamp(value):
    return dt.datetime.fromisoformat(value)


def slug(value):
    value = unicodedata.normalize('NFKD', value).encode('ascii', 'ignore').decode().lower()
    return re.sub('[^a-z0-9]+', '-', value).strip('-')[:52].rstrip('-') or 'posao'


def sync(state, previous, now, health=None, eligible=None):
    """One registry across languages; only actually published locales get URLs."""
    result = copy.deepcopy(previous or {'version': 1, 'jobs': {}})
    records = result['jobs']
    source = state[SOURCE]
    health = health or {'status': 'recent', 'errors': 0}
    checked = stamp(source['checked'])
    current = source['jobs']
    eligible = set(current) if eligible is None else set(eligible)
    rejected = dict(source.get('rejected', []))
    for url, row in current.items():
        if not re.fullmatch(r'https://weworkremotely\.com/remote-jobs/[a-zA-Z0-9_-]+', url):
            raise ValueError('invalid lifecycle source URL')
        base = ident(url)
        matches = [r for r in records.values() if r['source_url'] == url]
        old = max(matches, key=lambda r: r['created_at']) if matches else None
        if old is None and url not in eligible:
            continue
        published = row.get('lastPublished', '')
        # A newly advertised instance must not silently overwrite an old shared URL.
        locked_source = any(r.get('reason') in ('rights', 'takedown') for r in matches)
        new_instance = not locked_source and old and published and old.get('published') and published != old['published']
        key = ident(url + '|' + published) if new_instance else old['id'] if old else base
        if new_instance:
            transition(old, 'EXPIRED', 'new_instance', now)
        record = records.get(key)
        if record is None:
            record = records[key] = dict(id=key, source_url=url, published=published,
                created_at=now.isoformat(), status='ACTIVE', reason='verified_feed',
                status_at=now.isoformat(), rights=RIGHTS, history=[],
                locales={'hr-HR': '/hr/poslovi/remote/' + slug(row['employer']+'-'+row['title'])+'-'+key[:10]+'/'})
        locked = record.get('reason') in ('rights', 'takedown')
        expired = bool(row.get('end') and row['end'] <= now.timestamp())
        verified = health.get('status') in ('success', 'recent') and not health.get('errors')
        if not locked and not expired and (record['status'] == 'ACTIVE' or verified):
            transition(record, 'ACTIVE', 'verified_feed', now)
        record.update(end=row.get('end'), last_verified_at=source['checked'],
                      source_health=health.get('status', 'unavailable'))
    for record in records.values():
        if record['status'] == 'REMOVED':
            record.update(publishable=False, source_health=health.get('status', 'unavailable'))
            continue
        if record.get('reason') in ('rights', 'takedown'):
            transition(record, 'REMOVED', record['reason'], now)
        elif record.get('end') and record['end'] <= now.timestamp():
            transition(record, 'EXPIRED', 'deadline', now)
        elif record['source_url'] not in current:
            reason = rejected.get(ident(record['source_url']))
            if reason == 'closed':
                transition(record, 'EXPIRED', 'source_closed', now)
            elif reason and reason != 'duplicate_url':
                transition(record, 'REMOVED', 'source_review', now)
            # Missing from a bounded feed, partial response or timeout is not expiry.
        if record['status'] == 'EXPIRED' and now - stamp(record['status_at']) >= dt.timedelta(days=RETENTION_DAYS):
            transition(record, 'REMOVED', 'notice_retention', now)
        record['publishable'] = (record['status'] == 'ACTIVE' and
            now - checked < dt.timedelta(hours=48) and record['source_url'] in current and record['source_url'] in eligible)
        record['source_health'] = health.get('status', 'unavailable')
    result['updated_at'] = now.isoformat()
    return result


def transition(record, status, reason, now):
    if record['status'] == status:
        return
    record.setdefault('history', []).append(dict(before=record['status'], after=status,
        reason=reason, at=now.isoformat()))
    record.update(status=status, reason=reason, status_at=now.isoformat())


def active_routes(registry):
    return {r['source_url']: r['locales']['hr-HR'] for r in registry['jobs'].values()
            if r['status'] == 'ACTIVE' and r['publishable']}
