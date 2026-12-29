"""Independent checks of persisted status, HTML, sitemap and a bounded live sample."""
import datetime as dt
import html
import json
import re
import struct
import urllib.request
import urllib.error
import xml.etree.ElementTree as ET
from pathlib import Path


def verify(ref='local'):
    state=json.loads(Path('_data/remote.json').read_text('utf8'))['We Work Remotely']
    registry=json.loads(Path('_data/remote-pages.json').read_text('utf8'))['jobs']
    sitemap=ET.fromstring(Path('sitemap.xml').read_text('utf8'))
    locs=[e.text for e in sitemap.iter() if e.tag.endswith('loc')]
    assert len(locs)==len(set(locs)), 'duplicate sitemap URL'
    assert all('?' not in u for u in locs), 'query URLs in sitemap'
    routes=set();active=[];expired=[];removed=[]
    for r in registry.values():
        route=r['locales']['hr-HR'];assert route not in routes;routes.add(route)
        file=Path(route.lstrip('/'))/'index.html'
        live=r['status']=='ACTIVE' and r['publishable']
        assert ('https://jobly.work'+route in locs)==live, 'sitemap status mismatch'
        if r['status']=='REMOVED':
            assert not file.exists(), 'removed file still served'
            removed.append(r);continue
        content=file.read_text('utf8')
        assert 'JobPosting' not in content
        assert '<link rel="canonical" href="https://jobly.work'+route+'">' in content
        assert 'jobly-privacy-link' in content and "analytics_storage:'denied'" in content
        if live:
            job=state['jobs'][r['source_url']]
            assert not job.get('end') or job['end']>dt.datetime.now(dt.timezone.utc).timestamp(), 'expired published'
            assert '<h1>'+html.escape(job['title'],quote=True).replace('{','&#123;').replace('}','&#125;')+'</h1>' in content
            assert 'href="'+r['source_url']+'"' in content and 'We Work Remotely' in content
            assert 'class="apply"' in content and 'min-height:44px' in content
            image=re.search(r'<meta property="og:image" content="https://jobly.work/([^"]+)"',content)[1]
            png=Path(image).read_bytes();assert png[:8]==b'\x89PNG\r\n\x1a\n'
            assert struct.unpack('>II',png[16:24])==(1200,630)
            active.append(r)
        else:
            assert 'noindex,follow' in content and 'class="apply"' not in content
            assert r['source_url'] not in content, 'expired source content retained'
            expired.append(r)
    if ref!='local':
        samples=active[:1]+active[len(active)//2:len(active)//2+1]+active[-1:]+expired[:1]
        for r in samples:
            url='https://jobly.work'+r['locales']['hr-HR']+'?remote='+ref
            with urllib.request.urlopen(url,timeout=25) as resp:
                assert resp.status==200
                actual=resp.read().decode()
            expected=(Path(r['locales']['hr-HR'].lstrip('/'))/'index.html').read_text('utf8')
            for pattern in [r'<h1>.*?</h1>',r'<meta property="og:[^"]+"[^>]+>',r'<a class="apply"[^>]+>']:
                assert re.findall(pattern,expected)==re.findall(pattern,actual), 'live detail differs'
        for r in removed[:1]:
            try:urllib.request.urlopen('https://jobly.work'+r['locales']['hr-HR'],timeout=25)
            except urllib.error.HTTPError as error:assert error.code in (404,410)
            else:raise AssertionError('removed URL not 404/410')
    print('PASS details',ref,'active',len(active),'neutral',len(expired),'removed',len(removed))


if __name__=='__main__':
    import sys
    verify(sys.argv[1] if len(sys.argv)>1 else 'local')
