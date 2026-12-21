"""Global remote eligibility. Geography describes an offer, never suppresses it."""
import json
import re
from pathlib import Path

countries=json.loads(Path(__file__).with_name('countries.json').read_text('utf8'))
names={v[0].lower():k for k,v in countries.items()}
names.update({'us':'US','usa':'US','u.s.':'US','uk':'GB','uae':'AE','south korea':'KR'})
areas={'Worldwide':'Svijet','Europe':'Europa','EU':'EU','EMEA':'EMEA','LATAM':'Latinska Amerika',
       'APAC':'Azija i Pacifik','Asia':'Azija','Africa':'Afrika','Americas':'Amerike',
       'Oceania':'Oceanija','NAmerica':'Sjeverna Amerika','WestAsia':'Zapadna Azija','NEAsia':'Sjeveroistočna Azija'}
labels={**areas,**{k:v[1] for k,v in countries.items()}}
aliases={'anywhere in the world':'Worldwide','global':'Worldwide','european union':'EU',
         'latin america':'LATAM','latin america (latam)':'LATAM','north america':'NAmerica',
         'western asia (middle east)':'WestAsia','northeast asia':'NEAsia',
         **{k.lower():k for k in areas},**names}
regions={
 'EU':'AT BE BG HR CY CZ DK EE FI FR DE GR HU IE IT LV LT LU MT NL PL PT RO SK SI ES SE',
 'Europe':'AL AD BY BA GB IS LI MD MC ME MK NO RS SM CH UA VA XK',
 'NAmerica':'US CA MX','LATAM':'AR BO BR CL CO CR CU DO EC GT HN HT MX NI PA PE PR PY SV UY VE',
 'NEAsia':'CN TW JP KP KR MN HK MO','WestAsia':'AE AM AZ BH CY GE IL IQ JO KW LB OM PS QA SA SY TR YE',
 'Asia':'AF BD BN BT ID IN KG KH KZ LA LK MM MV MY NP PH PK SG TH TJ TL TM UZ VN',
 'Africa':'AO BF BI BJ BW CD CF CG CI CM CV DJ DZ EG EH ER ET GA GH GM GN GQ GW KE KM LR LS LY MA MG ML MR MU MW MZ NA NE NG RW SC SD SL SN SO SS ST SZ TD TG TN TZ UG ZA ZM ZW',
 'Oceania':'AU FJ FM KI MH NR NZ PG PW SB TO TV VU NC PF WS GU',
 'Americas':'AG BB BS BZ CA DM GD GY JM KN LC SR TT US VC'}
regions={k:v.split() for k,v in regions.items()}
regions['Europe']+=regions['EU']
regions['Asia']+=regions['NEAsia']+regions['WestAsia']
regions['APAC']=regions['Asia']+regions['Oceania']
regions['EMEA']=regions['Europe']+regions['Africa']+regions['WestAsia']
regions['Americas']+=regions['LATAM']
regions['Worldwide']=list(countries)
regions={k:sorted(set(v)&countries.keys()) for k,v in regions.items()}

def rejection(title,body):
    rules=[
      ('presence',r'\b(?:travel (?:to our .{0,30}office )?may be required|willingness to travel (?:to customer sites|for client meetings)|right to work and travel within|required (?:to )?travel|must travel|mandatory (?:in.person|on.site)|on.site presence required)\b'),
      ('closed',r'\b(?:no longer accepting applications|this (?:job|position|vacancy) (?:has been filled|is closed)|applications (?:have )?closed)\b'),
      ('payment',r'accessing some writing tasks may require payment|(?:applicants|candidates|you) must pay (?:a |an )?(?:fee|deposit|registration)'),
      ('pool',r'eligible for roles as they arise|not (?:a|an) (?:current|active|open) (?:role|position)|talent pool only'),
      ('hybrid',r'#LI-HYBRID\b|\bhybrid (?:in office|work (?:model|schedule)|role|position|environment)\b|(?:work model|location|workplace type)\s*:?\s*hybrid\b'),
      ('presence',r'quarterly for in.person working sessions|in.person onboarding experience|travel to the U.S. required|in person, via phone, or electronically as required|\b(?:must|required to) (?:work (?:from|at) (?:our|the) office|attend .{0,26}in person|be (?:on.site|in the office))\b|\d+ days? (?:a|per) week (?:in (?:our|the) office|on.site)|(?:on.site|in.office) (?:work )?required')]
    for code,pattern in rules:
        if re.search(pattern,title+' '+body,re.I):
            return code
    if re.search(r'\b(?:Hybrid|On.site|In.office)\s*(?:only|role|\)|$)',title,re.I):
        return 'presence'
    return None

def describe(geo,title,body):
    text=title+' '+body
    def has(pattern):return re.search(pattern,text,re.I)
    parts=[v.strip().lower().removesuffix(' only') for v in re.split('[,;/]',geo)]
    codes=[aliases[v] for v in parts if v in aliases]
    hq=re.match(r'Headquarters: (.{1,95}?) URL:',body)
    company=names.get(hq[1].split(',')[-1].strip().lower()) if hq else None
    # More specific candidate requirements override the syndicated region.
    special=[
      ('CA US GB AU',r'Based in Canada, the United States, the United Kingdom, or Australia'),
      ('US GB',r'Based in the \**US or UK'),
      ('LATAM PH',r'Remote, Latin America & The Philippines'),
      ('Europe Americas IL',r'Remote \| Americas, Europe, or Israel'),
      ('Europe Americas',r'Candidates based in Europe or the Americas are preferred'),
      ('Europe US',r'European time zones or the US East Coast time zone'),
      ('Europe',r'European time zone|based in a European|Located in CET'),
      ('NAmerica',r'North America time zones only|must be in the Eastern or Central time zone'),
      ('CA US',r'Remote within Canada or United States|US-Remote; US-Chicago; US-Illinois; CA-Remote'),
      ('US',r'currently based in the United States|Fully Remote \(US\)|\bUS Remote\b|Remote - Washington D.C.|US ONLY!'),
      ('EMEA',r'Based in EMEA'),
      ('NEAsia',r'Northeast Asia \(Remote\)'),
      ('APAC',r'Remote Roles - APAC'),
      ('NL',r'Netherlands \(Remote\)'),
      ('Europe',r'Headquarters: Europe - Remote|75\+ eligible countries across Europe')]
    if 'Worldwide' in codes or not codes:
        head=body[:110]
        for rule,pattern in special:
            if has(pattern):
                codes=rule.split()
                break
        else:
            for country,code in [('Poland','PL'),('United Kingdom','GB'),('Canada','CA'),('United States','US'),('USA','US')]:
                if re.search(r'(?:Remote[, -]+|^)'+country+r'\b',head,re.I) or re.search(r'Remote - '+country+r'\b',title,re.I):
                    codes=[code]
                    break
    if has('75\\+ eligible countries across Europe'):
        codes=['Europe','LATAM','US','CA','JP','SG','KR','PH','ID','MY','VN','TH','SA','AE','IL','AU','NZ','PG','MA','ZA']
    if has(r'based in EMEA'):codes=['EMEA']
    if has(r'work permit from Canada'):codes=['CA']
    if re.search(r'\bUS[- ]REMOTE\b',title,re.I):codes=['US']
    if body.startswith('Headquarters: IND-Work from Home-Remote'):codes=['IN']
    if body.startswith('Headquarters: ARG-Remote'):codes=['AR']
    if body.startswith('Headquarters: Ireland-Cork') and geo=='Europe Only':codes=['IE']
    if title.endswith(' - France'):codes=['FR']
    if title.endswith('Remote - Turkey)'):codes=['TR']
    if has(r'Headquarters: Remote, Canada; Remote, United States'):codes=['CA','US']
    if has(r'Headquarters: Remote, Canada GitLab'):codes=['CA']
    if has(r'Headquarters: Remote, Poland'):codes=['PL']
    if has(r'Headquarters: Remote, United Kingdom'):codes=['GB']
    for country,code in names.items():
        if len(country)>2 and has(r'\b(?:must (?:live|reside|be based) in|residents of|candidates living in|only hiring in) (?:the )?'+re.escape(country)+r'\b'):
            codes=[code]
            break
    if len(codes)==1 and codes[0]=='Worldwide' and has(r'\b(?:restricted to|only accepting candidates from|country restrictions|excluding countries|work authori[sz]ation required|citizens only)\b'):
        codes=[]
    codes=list(dict.fromkeys(codes))
    time=list(dict.fromkeys(m.upper() for m in re.findall(r'\b(?:UTC|GMT|CET|CEST|PST|EST|EDT|PDT)\b(?:[+-]\d{1,2}(?:/\+\d{1,2})?)?',text,re.I)))
    hours=''
    if has(r'15:00 to 03:00 CET'):hours='8 h između 15 i 03 CET'
    elif has('six hours of daily overlap'):hours='6 h preklapanja'
    elif has(r'hours? overlap|overlap with'):hours='preklapanje sati'
    elif has('US (?:market|business) hours|Eastern or Pacific time zones'):hours='američko radno vrijeme'
    elif has(r'EST.*training|training.*\bEST\b') and 'EST' in time:hours='smjene prema EST'
    elif has(r'(?:time ?zones? only|must be in the Eastern or Central time zone)'):hours='obvezna vremenska zona'
    lang=[label for token,label in [('English','engleski'),('German','njemački'),('French','francuski'),('Spanish','španjolski')] if has(r'\b(?:fluent in |native |strong |excellent |good command of (?:written and spoken )?)'+token+r'\b|\b'+token+r'[- ](?:speaking|fluency|required|natively)\b')]
    permit=bool(has(r'\b(?:work permit|right to work|work authori[zs]ation|authori[zs]ed to work|not eligible for immigration sponsorship|U\.?S\.? citizen)\b'))
    extra='samo udio u dobiti, bez osnovne plaće' if has('performance-tiered share of net trading profits') else ''
    if has(r'\b(?:time zones only|must be in the Eastern or Central time zone)\b'):hours='obvezna sjevernoamerička vremenska zona'
    if has('US East Coast time zone'):hours='europska ili istočnoamerička zona'
    if has('team off-?sites|company offsites|company retreat'):extra='provjerite susrete uživo'
    note=' · '.join(filter(None,[hours,', '.join(time[:3]) if not hours or not any(z in hours for z in time) else '',', '.join(lang),'provjerite radnu dozvolu' if permit else '',extra,'provjerite uvjete poslodavca']))
    region=' / '.join(labels[k] for k in codes[:4]) or 'Dostupnost nepotvrđena'
    if len(codes)>4:region+=' i druge države'
    return dict(region=region,places=codes,employerCountry=company,zones=time,languages=lang,hours=hours,
                permitCheck=permit,availability='source' if codes and all(k in countries for k in codes) and geo.lower().endswith(' only') else 'verify',note=note)
