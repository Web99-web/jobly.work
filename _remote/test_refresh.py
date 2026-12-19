import unittest
from refresh import NOW, dt, update, visible, REM, WWR, geography, parse, card

class Tests(unittest.TestCase):
    def item(self,n=1,source=REM):
        base='remotive.com/remote-jobs/it/' if source==REM else 'weworkremotely.com/remote-jobs/'
        return ['https://'+base+'role-'+str(n),'Company LLC','Role '+str(n),'Worldwide','Sales','full_time','2026-12-19',None,'Fully remote worldwide']

    def test_geo(self):
        for geo,title,body in [('USA','Engineer','Fully remote'),('Europe Only','Sales - France','Fully remote'),
                               ('EMEA Only','Engineer - Turkey','Remote first'),('Worldwide','Clerk','Fully remote. Must live in Canada.'),
                               ('Worldwide','US ONLY!','Fully remote'),('Worldwide','Hybrid role','Remote first')]:
            self.assertIsNone(geography(geo,title,body))
        self.assertEqual(geography('Croatia','Developer','Remote'),'Hrvatska')
        self.assertEqual(geography('Europe Only','Engineer','Fully remote'),'Europa')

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
