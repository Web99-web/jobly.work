"""Independent acceptance checks on source files and deployed Jekyll output."""
import json
import re
import subprocess
import sys
import urllib.request
from pathlib import Path


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def git(*args):
    return subprocess.check_output(['git', *args]).decode().replace('\r\n', '\n')


def verify(ref=None, previous=None):
    def read(path):
        return git('show', ref+':'+path) if ref else Path(path).read_text('utf8')
    data = json.loads(read('_data/dzs.json'))
    if previous:
        before = json.loads(git('show',previous+':_data/dzs.json'))
        check(data[:len(before)] == before, 'Modified or deleted history')
    check([x['medianNet'] for x in data[:21]] ==
          [1200,1175,1200,1218,1236,1233,1249,1245,1260,1281,1278,1280,1304,1282,1317,1319,1324,1345,1346,1336,1346], 'DZS 2025-01 .. 2026-09')
    check([data[20][k] for k in ('averageNet','gap','monthlyPct','annualPct','medianGross','averageGross','published')] ==
          [1543,197,0.7,6.8,1859,2177,'2026-11-23'], 'September release')
    for i, d in enumerate(data):
        check(d['month']==f'{2025+i//12}-{1+i%12:02}', d['month'])
        check(d['averageNet']-d['medianNet']==d['gap'], 'gap')
        for n, field in [(1,'monthlyPct'),(12,'annualPct')]:
            if i>=n:
                check(abs((d['medianNet']/data[i-n]['medianNet']-1)*100-d[field])<=.050001, field)
    last = data[-1]
    for prefix in ('hr/', ''):
        for page in ('medijalna-placa/', '', 'kalkulator-place/'):
            path = prefix+page+'index.html'
            source = read(path)
            if ref:
                url = 'https://jobly.work/'+prefix+page+'?dzs='+ref
                with urllib.request.urlopen(url,timeout=30) as resp:
                    live = resp.read().decode().replace('\r\n','\n')
                analytics = read('_layouts/jobly.html').splitlines()[1]
                expected = source.removeprefix('---\n---\n').replace('</body>',analytics+'\n</body>')
                check(live.strip()==expected.strip(), url)
            if previous:
                prior = git('show',previous+':'+path)
                for pattern in [r'<nav.*?</nav>',r'<style>.*?</style>',r'<form.*?</form>',r'<h2>Što znači.*?Kretanje',r'Ovaj pregled.*?obrtnika\.',r'Riječ je o isplaćenim.*?</main>']:
                    check(re.findall(pattern,source,re.S)==re.findall(pattern,prior,re.S),pattern)
            if page != 'medijalna-placa/':
                cfg = json.loads(re.search(r'id="salary-data"[^>]*>(.*?)</script>',source)[1])
                check(cfg['median']==last['medianNet'], path)
                if previous:
                    orig = json.loads(re.search(r'id="salary-data"[^>]*>(.*?)</script>',prior)[1])
                    check(orig['rates']==cfg['rates'],'rates')
            else:
                amounts = re.findall(r'DZS</a></td><td>([\d.]+)\s€',source)
                bars = re.findall(r'class="history-bar" style="width:([\d.]+)%',source)
                check([int(x.replace('.','')) for x in amounts]==[d['medianNet'] for d in data], path)
                check(len(bars)==len(data),path)
                for d,bar in zip(data,bars):
                    check(d['url'] in source and abs(float(bar)/float(bars[0])-d['medianNet']/1200)<.00001,path)
                check(last['code'] in source and last['checked'] in source,path)
    print('PASS',ref or 'candidate',len(data),'months, 6 pages')


if __name__ == '__main__':
    verify(None if sys.argv[1]=='local' else sys.argv[1], *sys.argv[2:])
