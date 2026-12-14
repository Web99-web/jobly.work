"""Monthly DZS releases. Run from repository root with Python 3.11+."""
import hashlib
import html
import json
import re
import sys
import urllib.request
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from zoneinfo import ZoneInfo

CALENDAR = 'https://podaci.dzs.hr/podaci/trziste-rada/place/'
DATA = Path('_data/dzs.json')
MONTHS = 'siječanj veljača ožujak travanj svibanj lipanj srpanj kolovoz rujan listopad studeni prosinac'.split()
GEN = 'siječnja veljače ožujka travnja svibnja lipnja srpnja kolovoza rujna listopada studenoga prosinca'.split()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def text(raw):
    return ' '.join(html.unescape(re.sub('<[^>]*>', '', raw)).split())


def fetch(url):
    with urllib.request.urlopen(url, timeout=40) as response:
        require(response.url.rstrip('/') == url.rstrip('/'), response.url)
        return response.read().decode('utf-8')


def calendar(raw):
    events = {}
    for block in raw.split('class="notice-name"')[1:]:
        match = re.search(r'\bRAD-(20\d\d)-1-1/(\d+)\s', block)
        if not match or int(match[1]) < 2025:
            continue
        year, month = map(int, match.groups())
        key = f'{year}-{month:02}'
        cells = [text(x) for x in re.findall(r'<td[^>]*>(.*?)</td>', block, re.S)]
        fields = dict(zip(cells[::2], cells[1::2]))
        require(key not in events and fields['Referentno razdoblje'] == label(key), key)
        link = re.search(r'''href=['"](/%s/hr/\d+)['"]''' % year, block)
        def stamp(name):
            return datetime.strptime(fields[name+' datum objavljivanja'], '%d. %m. %Y.').date().isoformat()
        events[key] = dict(month=key, code=match[0].strip(), planned=stamp('Planirani'),
                           published=stamp('Stvarni'), url='https://podaci.dzs.hr'+link[1] if link else None)
    require(events, 'Missing DZS calendar')
    return events


def label(key):
    return MONTHS[int(key[5:])-1]+' '+key[:4]+'.'


def longdate(value):
    d = date.fromisoformat(value)
    return f'{d.day}. {GEN[d.month-1]} {d.year}.'


def change(value, old):
    return float((Decimal(100*(value-old))/old).quantize(Decimal('.1'), rounding=ROUND_HALF_UP))


def parse(event, raw, today, rows):
    key = event['month']
    body = text(raw)
    expected = longdate(event['published'])
    require(re.search(r'Zagreb, 0?'+re.escape(expected)+' '+re.escape(event['code'])+r'\b', body), key+' date/code')
    period = re.escape(label(key).replace('veljača', 'veljaču'))
    result = dict(event, checked=today, sha256=hashlib.sha256(raw.encode()).hexdigest())
    table = [[text(c) for c in re.findall(r'<td\b[^>]*>(.*?)</td>', tr, re.S)]
             for tr in re.findall(r'<tr\b[^>]*>(.*?)</tr>', raw, re.S)]
    def number(x):
        return int(x.replace(' ', ''))
    for kind, prefix in [('median','Medijalna'), ('average','Prosječna mjesečna')]:
        for i, unit in enumerate(['neto', 'bruto']):
            start = prefix+' '+('isplaćena ' if i == 0 and kind == 'average' else '')+unit+' plaća'
            phrase = start+(' po zaposlenome u pravnim osobama Republike Hrvatske' if kind == 'average' else '')
            match = re.search(phrase+' za '+period+r' iznosila je (\d ?\d{3}) eur[ao]', body)
            require(match, key+' '+phrase)
            value = number(match[1])
            heading = 'Drugi kvartil (medijan)' if kind == 'median' else start+' po zaposlenome, euro'
            values = [number(row[1+i if kind == 'median' else 1]) for row in table if row and row[0] == heading]
            require(values == [value], f'{key} {heading}: {value} vs {values}')
            result[kind+('Gross' if i else 'Net')] = value
    require(result['averageNet'] > result['medianNet'] > 0 and
            result['averageGross'] > result['medianGross'] > result['medianNet'] and
            result['averageGross'] > result['averageNet'], key+' amounts')
    result['gap'] = result['averageNet']-result['medianNet']
    for n, field in [(1,'monthlyPct'),(12,'annualPct')]:
        result[field] = change(result['medianNet'], rows[-n]['medianNet']) if len(rows)>=n else None
    if rows:
        require(abs(result['monthlyPct']) < 15, key+' unusual trend')
    return result


def sequence(index):
    return f'{2025+index//12}-{index%12+1:02}'


def update(old, events, today, get):
    rows = old.copy()
    for i, row in enumerate(old):
        require(row['month'] == sequence(i), 'Damaged history')
        event = events.get(row['month'])
        if event:
            require(all(row[k] == v for k,v in event.items()), 'DZS revision: '+row['month'])
    for key, event in sorted(events.items()):
        if key < sequence(len(rows)) or event['published'] > today:
            continue
        require(key == sequence(len(rows)) and event['url'], 'Missing release '+sequence(len(rows)))
        rows.append(parse(event, get(event['url']), today, rows))
    upcoming = events.get(sequence(len(rows)))
    require(upcoming or (rows and (date.fromisoformat(today)-date.fromisoformat(rows[-1]['published'])).days < 35),
            'Missing calendar for next month')
    print('Latest:', rows[-1]['month'], 'Next:', upcoming)
    return rows



def money(x):
    return f'{x:,}'.replace(',', '.')+'\xa0€'


def trend(value, comparison):
    direction = 'viši' if value > 0 else 'niži'
    if not value:
        return 'nepromijenjen u odnosu na '+comparison
    return f'{abs(value):.1f}'.replace('.', ',')+' % '+direction+' nego '+comparison


def history(rows):
    current = rows[-1]
    result = ('<p>Medijalna neto plaća za '+label(current['month'])+' iznosila je '+money(current['medianNet'])+
              '. Medijan je bio '+trend(current['monthlyPct'], 'prethodni mjesec')+
              ' i '+trend(current['annualPct'], 'godinu prije')+'. Medijalna bruto plaća iznosila je '+
              money(current['medianGross'])+', a prosječna bruto plaća '+money(current['averageGross'])+'.</p>')
    bars, entries, descriptions = [], [], []
    scale = max(1500, max(r['medianNet'] for r in rows))
    for row in rows:
        month, value = label(row['month']), row['medianNet']
        descriptions.append(f'{month} {value} eura')
        bars.append(f'<div class="history-row"><span>{month}</span><div class="history-bar" style="width:{100*value/scale}%"></div><strong>{money(value)}</strong></div>')
        entries.append(f'<tr><td>{month}</td><td><a href="{row["url"]}" rel="noreferrer">DZS</a></td><td>{money(value)}</td></tr>')
    return (result+'<div class="history-chart" role="img" aria-label="Medijalna neto plaća: '+
            '; '.join(descriptions)+'. Sve trake počinju od nule.">'+''.join(bars)+'</div>'+
            '<table class="history"><caption class="helper">'+label(rows[0]['month'])+' – '+label(current['month'])+
            '</caption><thead><tr><th scope="col">Mjesec</th><th scope="col">Izvor</th><th scope="col">Medijalna neto</th></tr></thead><tbody>'+
            ''.join(entries)+'</tbody></table>')


def render(source, page, rows):
    r = rows[-1]
    month = label(r['month'])
    acc = month.replace('veljača', 'veljaču')
    median, average, gap = map(money, (r['medianNet'], r['averageNet'], r['gap']))
    def replace(pattern, value, count=1):
        nonlocal source
        source, n = re.subn(pattern, lambda _:value, source)
        require(n == count, f'{page} {pattern} matched {n}')
    replace(r'"dateModified":"[\d-]+"', '"dateModified":"'+r['checked']+'"')
    if page != 'medijalna-placa/':
        replace(r'"median":\d+,"month":"[^"]+"', f'"median":{r["medianNet"]},"month":"{month}"')
    if page == 'kalkulator-place/':
        return source
    replace(r'(?<=Prosječna neto plaća</span><strong>)[^<]+', average)
    replace(r'(?<=href=")https://podaci\.dzs\.hr/\d+/hr/\d+(?=" rel="noreferrer">(?:Državni|DZS</a> ·))', r['url'])
    replace(r'(?<=objavljeno )[^<·]+? \d{4}\.', longdate(r['published']))
    replace(r'(?<=[Pp]rovjereno )[^<·]+? \d{4}\.', longdate(r['checked']))
    if not page:
        replace(r'(?<=Plaće u Hrvatskoj · )[^<]+', month)
        replace(r'(?<=Medijalna neto plaća</span><strong>)[^<]+', median)
        replace(r'(?<=obuhvaćenih statistikom primila je )[^<]+?(?= ili manje)', median)
        replace(r'(?<=Prosjek je <strong>)[^<]+?(?= viši)', gap)
    else:
        replace(r'Medijalna neto plaća za [^"<]+?(?= Provjerite razliku)',
                f'Medijalna neto plaća za {acc} iznosi {median}, a prosječna {average}.'.replace('\xa0',' '), 3)
        replace(r'(?<=Hrvatska · )[^<]+', month)
        replace(r'(?<=class="median-number">)[^<]+', median+' neto')
        replace(r'(?<=Prosjek iznad medijana</span><strong>)[^<]+', gap)
        replace(r'RAD-\d+-1-1/\d+', r['code'])
        replace(r'(?<=Kretanje medijalne neto plaće</h2>).*?(?=<h2>Na koga)', history(rows))
        replace(r'Podaci se odnose na [^<]+?(?=</p>)',
                f'Podaci se odnose na {acc} DZS ih je objavio {longdate(r["published"])}')
    return source


def run():
    old = json.loads(DATA.read_bytes())
    require(len(old)>=21, 'Incomplete baseline')
    today = datetime.now(ZoneInfo('Europe/Zagreb')).date().isoformat()
    rows = update(old, calendar(fetch(CALENDAR)), today, fetch)
    output = {}
    for prefix in ('', 'hr/'):
        for page in ('', 'kalkulator-place/', 'medijalna-placa/'):
            path = Path(prefix+page+'index.html')
            raw = path.read_bytes().decode()
            require(render(raw, page, old) == raw, 'Unexpected baseline: '+str(path))
            output[path] = render(raw, page, rows)
    if rows != old:
        for path, data in output.items():
            path.write_bytes(data.encode())
        DATA.write_bytes((json.dumps(rows, indent=2)+'\n').encode())


if __name__ == '__main__':
    run()
