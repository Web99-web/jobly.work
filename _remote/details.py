"""Minimal WWR pages; no original descriptions, employer logos or JobPosting."""
import hashlib
import html
import io
import json
import re
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from lifecycle import SOURCE

REGISTRY = Path('_data/remote-pages.json')
HOST = 'https://jobly.work'
ASSETS = Path('assets/remote')


def esc(value):
    # Jekyll must never interpret source text as Liquid.
    return html.escape(str(value), quote=True).replace('{', '&#123;').replace('}', '&#125;')


def font(size):
    for path in ('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', 'C:/Windows/Fonts/arialbd.ttf'):
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    raise ValueError('OG font unavailable')


def wrap(draw, text, size, width=1060):
    face = font(size)
    lines, line = [], ''
    for word in text.split():
        candidate = (line + ' ' + word).strip()
        if draw.textlength(candidate, font=face) <= width:
            line = candidate
            continue
        if line:
            lines.append(line)
            line = ''
        for char in word:
            if draw.textlength(line + char, font=face) > width and line:
                lines.append(line)
                line = ''
            line += char
    if line.strip():
        lines.append(line.rstrip())
    return lines, face


def image_for(row):
    signature = hashlib.sha256(json.dumps([row['title'], row['employer']], ensure_ascii=False).encode()).hexdigest()[:24]
    path = ASSETS / (signature + '.png')
    if path.exists():
        with Image.open(path) as old:
            if old.size != (1200, 630):
                raise ValueError('invalid cached OG')
        return path, None
    image = Image.new('RGB', (1200, 630))
    draw = ImageDraw.Draw(image)
    for x in range(1200):
        draw.line((x, 0, x, 630), fill=(0, int(175-35*x/1200), int(160+65*x/1200)))
    draw.text((64, 45), 'JOBLY.WORK', font=font(44), fill='white')
    company, face = wrap(draw, row['employer'], 30)
    if len(company) > 2:
        company, face = wrap(draw, row['employer'], 22)
    for i, line in enumerate(company[:3]):
        draw.text((64, 120+i*34), line, font=face, fill='white')
    for size in (54, 48, 42, 36, 30, 26, 22):
        lines, face = wrap(draw, row['title'], size)
        if len(lines)*(size+10) <= 270:
            break
    if len(lines)*(size+10) > 270:
        raise ValueError('OG title too long')
    for i, line in enumerate(lines):
        draw.text((64, 235+i*(size+10)), line, font=face, fill='white')
    draw.text((64, 562), 'Izvor: We Work Remotely', font=font(26), fill='white')
    output = io.BytesIO()
    image.save(output, format='PNG', optimize=True)
    return path, output.getvalue()


def page(record, row=None):
    active = record['status'] == 'ACTIVE' and record['publishable'] and row is not None
    route = record['locales']['hr-HR']
    title = row['title'] if active else 'Oglas više nije dostupan' if record['status'] == 'EXPIRED' else 'Oglas trenutačno nije dostupan'
    company = row['employer'] if active else ''
    desc = (' · '.join(v for v in ['Remote', row.get('region'), row.get('type')] if v)+'. Izvor: We Work Remotely.') if active else 'Pogledajte aktualne remote poslove na Joblyju.'
    image, raw = image_for(row) if active else (Path('og-jobly.png'), None)
    css = Path('_remote/detail.css').read_text('utf8')
    body = f'<p class="muted">{esc(company)}</p><h1>{esc(title)}</h1>'
    if active:
        body += '<div class="tags"><span>Remote</span>'+''.join('<span>'+esc(v)+'</span>' for v in [row.get('region'), row.get('type')] if v)+'</div>'
        body += '<h2>Informacije o poslu</h2><dl>'+''.join('<dt>'+k+'</dt><dd>'+esc(v or 'Nije navedeno')+'</dd>' for k,v in [('Poslodavac',company),('Lokacija',row.get('region')),('Vrsta angažmana',row.get('type'))])
        body += f'<dt>Izvor oglasa</dt><dd><a href="{esc(record["source_url"])}" target="_blank" rel="noopener">We Work Remotely ↗</a></dd></dl><p class="muted">Prije prijave provjerite uvjete poslodavca i mogućnost rada iz Hrvatske.</p><a class="apply" href="{esc(record["source_url"])}" target="_blank" rel="noopener">Pogledaj izvorni oglas i prijavi se ↗</a>'
    else:
        body += '<p>Ovaj oglas nije u aktualnoj ponudi. Pronađite druge prilike na Joblyju.</p>'
    body += '<div class="actions"><a href="/hr/poslovi/remote/">Pogledaj ostale remote poslove</a>'
    if active:
        body += '<button class="secondary" id="copy">Kopiraj poveznicu oglasa</button>'
    body += '</div><p id="status" role="status" class="muted"></p>'
    document = f'''---
---
<!doctype html><html lang="hr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{esc(title)}{(' — '+esc(company)) if company else ''} | Jobly.work</title><meta name="robots" content="{'index,follow' if active else 'noindex,follow'}"><meta name="description" content="{esc(desc)}"><link rel="icon" href="/favicon.svg"><link rel="canonical" href="{HOST+route}"><meta property="og:type" content="website"><meta property="og:locale" content="hr_HR"><meta property="og:site_name" content="Jobly.work"><meta property="og:title" content="{esc(title)}{(' — '+esc(company)) if company else ''}"><meta property="og:description" content="{esc(desc)}"><meta property="og:url" content="{HOST+route}"><meta property="og:image" content="{HOST}/{image.as_posix()}"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="630"><style>{css}</style></head><body><main><article class="card"><header class="brand"><strong>JOBLY.WORK</strong><nav class="crumb"><a href="/hr/poslovi/remote/">Poslovi / Remote</a></nav></header><div class="content">{body}</div></article><footer>© Jobly.work</footer></main><script>const copy=document.getElementById('copy');if(copy)copy.onclick=async()=>{{const s=document.getElementById('status');try{{await navigator.clipboard.writeText(location.origin+location.pathname);s.textContent='Poveznica oglasa kopirana.'}}catch{{s.textContent='Kopirajte poveznicu iz adresne trake.'}}}};</script></body></html>'''
    remote=Path('hr/poslovi/remote/index.html').read_text('utf8')
    start=remote.rfind('<style>',0,remote.index('#jobly-privacy-link'))
    privacy=remote[start:remote.rfind('</body>')]
    if 'var localPreview' not in privacy or 'jobly-consent' not in privacy:raise ValueError('privacy template missing')
    document=document.replace('</body>',privacy+'</body>')
    return document, image, raw


def artifacts(state, registry):
    output, delete = {}, set()
    for record in registry['jobs'].values():
        for route in record['locales'].values():
            if not re.fullmatch(r'/(?:hr|si|en)/poslovi/remote/[a-z0-9-]+/', route):
                raise ValueError('unsafe route')
        path = Path(record['locales']['hr-HR'].lstrip('/')) / 'index.html'
        if record['status'] == 'REMOVED':
            delete.add(path)
            continue
        row = state[SOURCE]['jobs'].get(record['source_url'])
        content, image, raw = page(record, row)
        output[path] = content
        if raw is not None:
            output[image] = raw
    # Preserve unrelated sitemap entries. Never add query/filter variants.
    sitemap = Path('sitemap.xml').read_text('utf8')
    known = {HOST+route for r in registry['jobs'].values() for route in r['locales'].values()}
    sitemap = re.sub(r'<url>.*?</url>', lambda m: '' if any('<loc>'+u+'</loc>' in m[0] for u in known) else m[0], sitemap, flags=re.S)
    additions = ''.join('<url><loc>'+HOST+r['locales']['hr-HR']+'</loc></url>' for r in registry['jobs'].values() if r['status']=='ACTIVE' and r['publishable'])
    sitemap = sitemap.replace('</urlset>', additions+'</urlset>')
    output[Path('sitemap.xml')] = sitemap
    output[REGISTRY] = json.dumps(registry, ensure_ascii=False, indent=2)+'\n'
    # Remove unused generated OG images; never touch other asset namespaces.
    referenced = {Path(m) for content in output.values() if isinstance(content,str) for m in re.findall(r'https://jobly.work/(assets/remote/[a-f0-9]{24}\.png)',content)}
    delete.update(p for p in ASSETS.glob('*.png') if p not in referenced and re.fullmatch(r'[a-f0-9]{24}\.png',p.name))
    return output, delete
