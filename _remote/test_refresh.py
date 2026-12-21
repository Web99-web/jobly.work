import unittest
from taxonomy import classify, label, LABELS, FIELDS, project
from refresh import NOW, dt, update, visible, REM, WWR, parse, card, fingerprint
from policy import describe, rejection, regions

class Tests(unittest.TestCase):
    def test_occupation(self):
        examples=[
            ('Lifecycle CRM Lead EU','Build email campaigns','marketing'),
            ('Senior Creative Specialist','Design visual assets','creative'),
            ('Product Counsel','We develop software','legal'),
            ('Network Security Architect','Customer Support','security'),
            ('Product Designer - Personal Banking','Finance','creative'),
            ('Staff DevOps Engineer','Our product','infra'),
            ('Marketing Automation Developer','Advertising','software'),
            ('Account Manager','Ensure client onboarding','support'),
            ('Associate Director','Drive revenue by identifying new customers','sales'),
            ('Unspecified role','A software company in banking and sales','review'),
            ('Grafički dizajner','IT','creative'),
            ('Podpora strankam','IT','support')]
        for title,body,code in examples:
            row=classify(title,body)
            self.assertEqual(row['categoryId'],code)
            self.assertEqual(row['categoryReview'],code=='review')
        for locale in ['hr-HR','sl-SI','en-GB']:
            self.assertEqual(len({label(key,locale).casefold() for key in LABELS}),len(LABELS))
        for name,(field,desc,sources) in FIELDS.items():
            record={field:'Senior Creative Specialist',desc:'Build brand visuals',sources[0]:['Programming']}
            result=project(name,record)
            self.assertEqual(result['categoryId'],'creative')
            self.assertEqual(result['sourceCategory'][sources[0]],['Programming'])
        for source in [WWR, REM]:
            item=self.item(source=source)
            item[2]='Lifecycle CRM Lead EU'
            item[4]='Front-End Programming'
            data=update(source,dict(received=1,jobs={}),[item],NOW)
            self.assertEqual(data['jobs'][item[0]]['sourceCategory'],item[4])
            self.assertEqual(data['jobs'][item[0]]['categoryId'],'marketing')
            item[2]='Unknown'
            changed=update(source,data,[item],NOW)
            self.assertTrue(changed['jobs'][item[0]]['categoryReview'])

    def item(self,n=1,source=REM):
        base='remotive.com/remote-jobs/it/' if source==REM else 'weworkremotely.com/remote-jobs/'
        return ['https://'+base+'role-'+str(n),'Company LLC','Role '+str(n),'Worldwide','Sales','full_time','2026-12-19',None,'Fully remote worldwide']

    def test_geo(self):
        self.assertEqual(describe('USA Only','Sales','Remote')['places'],['US'])
        self.assertEqual(describe('Europe Only','Sales - France','Fully remote')['places'],['FR'])
        self.assertEqual(describe('Worldwide','Clerk','Must reside in Canada.')['places'],['CA'])
        self.assertEqual(describe('Croatia','Developer','Remote')['places'],['HR'])
        self.assertIn('HR',regions['Europe'])
        self.assertIn('SI',regions['EU'])
        self.assertNotIn('US',regions['Europe'])
        self.assertEqual(describe('Worldwide','Developer','Established in Estonia')['zones'],[])
        self.assertEqual(describe('Europe','QA','CET hours overlap UTC+1')['zones'],['CET','UTC+1'])
        self.assertFalse(rejection('Engineer','Hybrid cloud infrastructure must work with Linux.'))
        self.assertTrue(rejection('Hybrid role','Remote first'))
        self.assertTrue(rejection('Developer','This position is closed'))
        self.assertTrue(rejection('Developer','Must be on-site'))
        self.assertTrue(rejection('Writer','You must pay a fee'))
        self.assertTrue(rejection('Sales','Remote-first hybrid environment'))
        self.assertTrue(rejection('Travel','Willingness to travel to customer sites'))
        a=self.item()
        old=dict(received=1,jobs={},excluded=[fingerprint(a[0])[:20]])
        a[-1]='Hybrid role'
        held=update(REM,old,[a],NOW)
        self.assertEqual(held['rejected'][0][1],'hybrid')
        a[-1]='Work 9-17 CET. Established in Estonia.'
        self.assertIn(a[0],update(REM,held,[a],NOW)['jobs'])
        a[7]=NOW.timestamp()+60
        self.assertIn(a[0],update(REM,held,[a],NOW)['jobs'])

    def test_changes(self):
        def seed():return dict(received=1,jobs={},excluded=[])
        a,b=self.item(),self.item(source=WWR)
        rem=update(REM,seed(),[a,a],NOW)
        wwr=update(WWR,seed(),[b],NOW)
        self.assertEqual(len(visible({REM:rem,WWR:wwr},NOW)),1)
        a[2]='Role updated'
        updated=update(REM,rem,[a],NOW)
        self.assertEqual(updated['jobs'][a[0]]['title'],'Role updated')
        first=update(REM,rem,[self.item(2)],NOW)
        self.assertIn(a[0],first['jobs'])
        self.assertIn(a[0],update(REM,first,[self.item(2)],NOW+dt.timedelta(hours=23))['jobs'])
        self.assertNotIn(a[0],update(REM,first,[self.item(2)],NOW+dt.timedelta(hours=25))['jobs'])
        self.assertIn(b[0],update(WWR,wwr,[self.item(2,WWR)],NOW)['jobs'])
        b[7]=NOW.timestamp()-10
        self.assertFalse(update(WWR,wwr,[b],NOW)['jobs'])
        for bad in [[],[['javascript:bad']+a[1:]],[[a[0],'{{bad}}']+a[2:]]]:
            with self.assertRaises(ValueError):update(REM,rem,bad,NOW)
        self.assertEqual(rem['jobs'][a[0]]['title'],'Role 1')
        with self.assertRaises(ValueError):update(REM,dict(rem,received=100),[a],NOW)
        self.assertNotIn('<img',card(dict(rem['jobs'][a[0]],url=a[0],source=REM,title='<img>')))

if __name__=='__main__':
    unittest.main()
