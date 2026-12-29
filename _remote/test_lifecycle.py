import copy
import datetime as dt
import unittest
from lifecycle import sync, SOURCE, ident, transition
from details import page

NOW=dt.datetime(2026,12,29,18,tzinfo=dt.timezone.utc)
URL='https://weworkremotely.com/remote-jobs/company-role-1'


class LifecycleTests(unittest.TestCase):
    def state(self):
        return {SOURCE:{'checked':NOW.isoformat(),'jobs':{URL:{'title':'Engineer','employer':'Company',
            'region':'Europa','type':'Ugovorni rad','end':(NOW+dt.timedelta(days=2)).timestamp(),
            'lastPublished':'2026-12-28'}}}}

    def seed(self):
        return sync(self.state(),None,NOW)

    def test_title_and_locale_stability(self):
        prior=self.seed();state=self.state();state[SOURCE]['jobs'][URL]['title']='New engineer title'
        new=sync(state,prior,NOW+dt.timedelta(hours=1))
        self.assertEqual(next(iter(prior['jobs'].values()))['locales'],next(iter(new['jobs'].values()))['locales'])
        self.assertEqual(len(new['jobs']),1)

    def test_outage_and_partial_are_not_expiry(self):
        for health in ['unavailable','invalid','blocked','partial']:
            new=sync(self.state(),self.seed(),NOW+dt.timedelta(hours=5),{'status':health,'errors':1})
            self.assertEqual(new['jobs'][ident(URL)]['status'],'ACTIVE')
            self.assertTrue(new['jobs'][ident(URL)]['publishable'])

    def test_deadline_during_outage(self):
        new=sync(self.state(),self.seed(),NOW+dt.timedelta(days=3),{'status':'unavailable','errors':3})
        row=new['jobs'][ident(URL)]
        self.assertEqual(row['status'],'EXPIRED');self.assertFalse(row['publishable'])
        doc,_,_=page(row,None)
        self.assertIn('noindex,follow',doc);self.assertNotIn('class="apply"',doc)
        self.assertNotIn('Company',doc)

    def test_retention_and_removed_do_not_reexpire(self):
        expired=sync(self.state(),self.seed(),NOW+dt.timedelta(days=3))
        removed=sync(self.state(),expired,NOW+dt.timedelta(days=34))
        self.assertEqual(removed['jobs'][ident(URL)]['status'],'REMOVED')
        again=sync(self.state(),removed,NOW+dt.timedelta(days=35))
        self.assertEqual(again['jobs'][ident(URL)]['status'],'REMOVED')

    def test_bounded_missing_not_expired(self):
        state=self.state();state[SOURCE]['jobs']={}
        new=sync(state,self.seed(),NOW+dt.timedelta(hours=2))
        self.assertEqual(new['jobs'][ident(URL)]['status'],'ACTIVE')
        self.assertFalse(new['jobs'][ident(URL)]['publishable'])

    def test_reactivation_needs_positive_health(self):
        expired=sync(self.state(),self.seed(),NOW+dt.timedelta(days=3))
        state=self.state();state[SOURCE]['jobs'][URL]['end']=(NOW+dt.timedelta(days=10)).timestamp()
        failed=sync(state,expired,NOW+dt.timedelta(days=4),{'status':'invalid','errors':1})
        self.assertEqual(failed['jobs'][ident(URL)]['status'],'EXPIRED')
        state[SOURCE]['checked']=(NOW+dt.timedelta(days=4)).isoformat()
        good=sync(state,expired,NOW+dt.timedelta(days=4),{'status':'success','errors':0})
        self.assertEqual(good['jobs'][ident(URL)]['status'],'ACTIVE')
        self.assertEqual(good['jobs'][ident(URL)]['locales'],expired['jobs'][ident(URL)]['locales'])

    def test_rights_lock_even_if_republished(self):
        prior=self.seed();transition(prior['jobs'][ident(URL)],'REMOVED','takedown',NOW)
        state=self.state();state[SOURCE]['jobs'][URL]['lastPublished']='2026-12-29'
        new=sync(state,prior,NOW+dt.timedelta(hours=1))
        self.assertEqual(len(new['jobs']),1);self.assertEqual(new['jobs'][ident(URL)]['status'],'REMOVED')

    def test_recycled_permalink_gets_new_instance(self):
        state=self.state();state[SOURCE]['jobs'][URL]['lastPublished']='2026-12-29'
        new=sync(state,self.seed(),NOW+dt.timedelta(hours=1))
        self.assertEqual(len(new['jobs']),2)
        self.assertEqual(new['jobs'][ident(URL)]['status'],'EXPIRED')
        self.assertEqual(sum(r['publishable'] for r in new['jobs'].values()),1)

    def test_stale_is_visibility_not_lifecycle(self):
        state=self.state();state[SOURCE]['jobs'][URL]['end']=(NOW+dt.timedelta(days=20)).timestamp()
        new=sync(state,None,NOW+dt.timedelta(days=3),{'status':'unavailable','errors':5})
        self.assertEqual(new['jobs'][ident(URL)]['status'],'ACTIVE');self.assertFalse(new['jobs'][ident(URL)]['publishable'])

    def test_not_eligible_not_generated(self):
        new=sync(self.state(),None,NOW,eligible=set())
        self.assertEqual(new['jobs'],{})

if __name__=='__main__':unittest.main()
