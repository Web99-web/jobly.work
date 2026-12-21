"""One occupation per listing. Source labels are evidence, not occupations."""
import html
import re
import unicodedata

VERSION = 1
# Stable codes have no market or source embedded in them.
LABELS = {
    'software': ('Programiranje', 'Programiranje', 'Software development'),
    'ai': ('Podaci i umjetna inteligencija', 'Podatki in umetna inteligenca', 'Data and AI'),
    'infra': ('IT infrastruktura i DevOps', 'IT infrastruktura in DevOps', 'IT infrastructure and DevOps'),
    'security': ('Sigurnost i zaštita', 'Varnost in zaščita', 'Security'),
    'it_support': ('IT podrška', 'IT podpora', 'IT support'),
    'tech_lead': ('Vođenje IT timova', 'Vodenje IT ekip', 'Engineering leadership'),
    'marketing': ('Marketing i CRM', 'Trženje in CRM', 'Marketing and CRM'),
    'creative': ('Dizajn i kreativni marketing', 'Oblikovanje in kreativno trženje', 'Design and creative marketing'),
    'sales': ('Prodaja i poslovni razvoj', 'Prodaja in poslovni razvoj', 'Sales and business development'),
    'support': ('Korisnička podrška', 'Podpora strankam', 'Customer support and success'),
    'product': ('Upravljanje proizvodima', 'Produktno vodenje', 'Product management'),
    'operations': ('Projekti i operacije', 'Projekti in operacije', 'Projects and operations'),
    'admin': ('Administracija', 'Administracija', 'Administration'),
    'finance': ('Financije i računovodstvo', 'Finance in računovodstvo', 'Finance and accounting'),
    'real_estate': ('Nekretnine', 'Nepremičnine', 'Real estate'),
    'legal': ('Pravo i usklađenost', 'Pravo in skladnost', 'Legal and compliance'),
    'people': ('Ljudski resursi', 'Človeški viri', 'Human resources'),
    'education': ('Obrazovanje', 'Izobraževanje', 'Education'),
    'writing': ('Pisanje i prevođenje', 'Pisanje in prevajanje', 'Writing and translation'),
    'qa': ('Testiranje i kvaliteta', 'Testiranje in kakovost', 'Testing and quality'),
    'health': ('Zdravstvo i klinička istraživanja', 'Zdravstvo in klinične raziskave', 'Health and clinical research'),
    'sustainability': ('Okoliš i održivost', 'Okolje in trajnostni razvoj', 'Environment and sustainability'),
    'review': ('Za provjeru', 'Za pregled', 'Needs review'),
}

def label(code, locale='hr'):
    lang = locale.lower().replace('_','-').split('-')[0]
    return LABELS[code][{'hr':0, 'sl':1, 'en':2}.get(lang,2)]

def normalized(text):
    text = html.unescape(re.sub(r'<[^>]*>', ' ', text or '')).casefold()
    text = unicodedata.normalize('NFKD', text)
    return ' '.join(re.sub('[^a-z0-9]+',' ',''.join(c for c in text if not unicodedata.combining(c))).split())

# Prefer the specific function to broad terms such as "product" or "technology".
TITLE = [
    ('product',r'director product design|product manager'),
    ('sustainability',r'carbon accounting|decarbonization|environmental consultant'),
    ('writing',r'linguist|technical editor'),
    ('ai',r'data science|director of ai operations|dialogflow engineer'),
    ('operations',r'procurement specialist|post merger integration|release planning|merchandise planning|partner operations|strategic planning'),
    ('support',r'advanced support lead|customer engineering manager|technical account manager'),
    ('infra',r'solutions architect|managed services mainframe'),
    ('security',r'applied protocol cryptographer'),
    ('sales',r'partner director|strategic client manager|account management'),
    ('finance',r'interchange network fees'),
    ('software',r'developer configurator'),
    ('software',r'crm developer|marketing automation developer|software product engineer|product software engineer|software engineer|software development engineer|software developer|backend engineer|frontend engineer|back end engineer|front end engineer|full ?stack (?:engineer|developer)|sde ii|razvijalec programske opreme|programer(?:ka)?'),
    ('it_support',r'technical support|it support|help desk|service desk|applications? support|support engineer|tehnicka podrska|tehnicna podpora'),
    ('support',r'customer (?:service|success|support|happiness|onboarding|care|advocacy)|client (?:success|services)|patient care advocate|community specialist support|contact cent(?:er|re) specialist|korisnicka podrska|podpora strankam'),
    ('legal',r'counsel|litigation|regulatory (?:consultant|labelling|lead)|legal editor|compliance (?:program|officer|analyst|advisor)|trade compliance|pravnik|pravna sluzba'),
    ('security',r'(?:network |product |physical |global )?security (?:intelligence|architect|engineer|researcher|analyst|officer)|physical security|cybersecurity|threat intelligence|identity and access|informacijska sigurnost|informacijska varnost'),
    ('people',r'people (?:process|operations|development|organisation|ai operations)|talent (?:acquisition|development)|recruiter|human resources|kadrovski|ljudski resursi'),
    ('admin',r'data entry|office assistant|administrative assistant|unos podataka|vnos podatkov'),
    ('ai',r'(?:applied )?ai (?:engineer|trainer|prompt|data strategy)|artificial intelligence|machine learning engineer|data (?:architect|scientist|engineer|analyst|integration specialist)|media analytics|data insights|product analyst|podatkovni analitik|analiticar podataka'),
    ('education',r'teacher|mentor training|academic affairs|instructional designer|education training|nastavnik|ucitelj'),
    ('creative',r'(?:motion|graphic|product|ux|ui|visual|brand|web) designer|product design|creative (?:specialist|producer|director)|manager design|graficni oblikovalec|graficki dizajner'),
    ('writing',r'copywriter|copywriting|content writer|translator|technical writer|prevoditelj|prevajalec'),
    ('marketing',r'lifecycle crm|crm (?:lead|manager|specialist)|marketing|growth manager|head of communications|demand generation|paid media|creative strategist|seo (?:manager|specialist)|growth conversion|analyst relations|trzenje'),
    ('sales',r'sales|account executive|strategic accounts? manager|business development|partnerships|deal desk|payer growth|vip relationship manager|revenue operations|revenue ops|market expansion|prodajni|prodaja'),
    ('tech_lead',r'head of technology|engineering manager|vodja razvoja programske opreme'),
    ('product',r'product (?:owner|operations manager)|voditelj proizvoda|produktni vodja'),
    ('qa',r'qa (?:engineer|automation)|sdet|quality control|quality assurance'),
    ('infra',r'devops|site reliability|cloud (?:architect|engineer)|syst admin|systems engineer|network lead|partner architecture solutions|database engineer|administrator sustava|sistemski administrator'),
    ('operations',r'delivery manager|operations coordinator|(?:project|program) (?:manager|coordinator)|business management manager|service operations lead|delivery lead|voditelj projekta|vodja projekta'),
    ('real_estate',r'title processor|real estate agent|nepremicninski posrednik'),
    ('finance',r'accounting|accountant|mortgage|underwriter|underwriting|tax preparation|trader|payments operations|payment collection|financial analyst|corporate finance|commercial finance|controller|racunovodja|racunovoda|knjigovoda'),
    ('health',r'study start up|patient access|clinical research|medical biller'),
    ('software',r'(?:shopify|plugin|java|python|net|react|ios|android|object|web|php|frontend|backend) developer|software engineering|java architect|api gateway engineer'),
]
# Require job duties for ambiguous titles. Never infer from an employer's industry.
CONTEXT = [
    (r'account manager|produktspezialist|customer engineering',r'client success team|client onboarding|ensuring their satisfaction|resolve customer issues|support customers','support'),
    (r'vip lead|associate director|account manager|territory leader',r'lead our commercial activities|revenue by identifying|sales targets|own a quota|drive sales|grow revenue|close deals','sales'),
    (r'engineer|developer|technical lead',r'build backend services|develop software|write production code|implement apis|build and maintain software','software'),
    (r'specialist|manager|lead|coordinator',r'launch email campaigns|manage marketing campaigns|manage social media channels','marketing'),
    (r'specialist|manager|lead',r'create visual assets|design brand identities','creative'),
    (r'specialist|assistant|manager',r'process invoices and reconcile|prepare financial statements','finance'),
]
def matches(pattern, value):
    return re.search(r'\b(?:'+pattern+r')\b',value) is not None

def classify(title, description='', locale='hr'):
    job = normalized(title)
    code = next((code for code,pattern in TITLE if matches(pattern,job)),None)
    basis = 'title'
    if code is None:
        duties = normalized(description)
        candidates = {c for role,pattern,c in CONTEXT if matches(role,job) and matches(pattern,duties)}
        code = candidates.pop() if len(candidates)==1 else 'review'
        basis = 'review' if code=='review' else 'duties'
    return dict(categoryId=code, category=label(code,locale), categoryReview=code=='review',
                categoryBasis=basis, taxonomyVersion=VERSION)

# Projection for the five additional APIs. Does not enable ingestion or publication.
FIELDS = {
    'Himalayas': ('title','description',('categories','parentCategories')),
    'Euro Remote Talent': ('title','description_html',('category','category_slug')),
    'Jobicy': ('jobTitle','jobDescription',('jobIndustry',)),
    'Remote OK': ('position','description',('tags',)),
    'Remote First Jobs': ('title','description',('category',)),
}
def project(source, record, locale='hr'):
    title,description,fields=FIELDS[source]
    original={key:record.get(key) for key in fields}
    return dict(sourceCategory=original,**classify(record.get(title),record.get(description),locale))
