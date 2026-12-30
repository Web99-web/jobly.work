"""Independent acceptance: unchanged offers must not rewrite tracked output."""
import copy
import contextlib
import datetime as dt
import hashlib
import json
import io
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

import refresh
from details import REGISTRY
from lifecycle import SOURCE


class PublicationTests(unittest.TestCase):
    def setUp(self):
        self.root = Path.cwd()
        self.temp = tempfile.TemporaryDirectory()
        self.work = Path(self.temp.name)
        for name in ['_data', 'hr/poslovi', 'assets/remote']:
            shutil.copytree(self.root/name, self.work/name)
        (self.work/'_remote').mkdir()
        for name in ['more.js', 'share.js', 'share-config.json', 'detail.css']:
            shutil.copyfile(self.root/'_remote'/name, self.work/'_remote'/name)
        shutil.copyfile(self.root/'sitemap.xml', self.work/'sitemap.xml')
        os.chdir(self.work)
        state = json.loads(Path('_data/remote.json').read_text('utf8'))
        self.now = max(dt.datetime.fromisoformat(x['checked']) for x in state.values())+dt.timedelta(minutes=1)

    def tearDown(self):
        os.chdir(self.root)
        self.temp.cleanup()

    def snapshot(self):
        return {p.as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                for directory in ['_data', 'hr', 'assets']
                for p in Path(directory).rglob('*') if p.is_file()} | {
                    'sitemap.xml': hashlib.sha256(Path('sitemap.xml').read_bytes()).hexdigest()}

    def run_refresh(self, now=None, **mocks):
        with patch.object(refresh, 'NOW', now or self.now), patch.multiple(refresh, **mocks), contextlib.redirect_stdout(io.StringIO()):
            refresh.main()
        return json.loads(Path('_remote/runtime.json').read_text('utf8'))

    def test_recent_verification_changes_no_tracked_bytes(self):
        before = self.snapshot()
        runtime = self.run_refresh(fetch=unittest.mock.Mock(side_effect=AssertionError('unexpected fetch')))
        self.assertEqual(self.snapshot(), before)
        self.assertFalse(runtime['history'][-1]['changed'])
        self.assertTrue(all(x['status']=='recent' for x in runtime['sources'].values()))

    def test_fresh_identical_offer_payload_needs_no_build(self):
        before = self.snapshot()
        now = self.now+dt.timedelta(hours=8)
        # Independent fixture: a successful response with identical public fields.
        def accepted(name, prior, items, checked):
            data = copy.deepcopy(prior)
            data['checked'] = checked.isoformat()
            return data
        runtime = self.run_refresh(now, fetch=unittest.mock.Mock(return_value=b'fixture'),
                                   parse=unittest.mock.Mock(return_value=[]), update=accepted)
        self.assertEqual(self.snapshot(), before)
        self.assertFalse(runtime['history'][-1]['changed'])
        self.assertTrue(all(x['checked']==now.isoformat() for x in runtime['sources'].values()))

    def test_real_title_update_changes_detail_and_og(self):
        state = json.loads(Path('_data/remote.json').read_text('utf8'))
        registry = json.loads(REGISTRY.read_text('utf8'))
        record = next(r for r in registry['jobs'].values() if r['status']=='ACTIVE' and r['publishable'])
        state[SOURCE]['jobs'][record['source_url']]['title'] = 'Verified title change'
        Path('_data/remote.json').write_text(json.dumps(state),encoding='utf8')
        route = Path(record['locales']['hr-HR'].lstrip('/'))/'index.html'
        before = route.read_text('utf8')
        runtime = self.run_refresh(fetch=unittest.mock.Mock(side_effect=AssertionError('unexpected fetch')))
        self.assertTrue(runtime['history'][-1]['changed'])
        after = route.read_text('utf8')
        self.assertIn('<h1>Verified title change</h1>',after)
        import re
        self.assertNotEqual(re.search('og:image" content="([^"]+)',before)[1],
                            re.search('og:image" content="([^"]+)',after)[1])
        self.assertIn(record['locales']['hr-HR'], after)

    def test_deadline_during_outage_still_publishes_neutral_page(self):
        state = json.loads(Path('_data/remote.json').read_text('utf8'))
        registry = json.loads(REGISTRY.read_text('utf8'))
        record = next(r for r in registry['jobs'].values() if r['status']=='ACTIVE' and r['publishable'])
        state[SOURCE]['jobs'][record['source_url']]['end'] = self.now.timestamp()-1
        Path('_data/remote.json').write_text(json.dumps(state),encoding='utf8')
        runtime = self.run_refresh(self.now+dt.timedelta(hours=8),
                    fetch=unittest.mock.Mock(side_effect=TimeoutError('fixture outage')))
        self.assertTrue(runtime['history'][-1]['changed'])
        after = json.loads(REGISTRY.read_text('utf8'))['jobs'][record['id']]
        self.assertEqual(after['status'],'EXPIRED')
        page = (Path(record['locales']['hr-HR'].lstrip('/'))/'index.html').read_text('utf8')
        self.assertIn('noindex,follow',page)
        self.assertNotIn('class="apply"',page)
        self.assertNotIn(record['source_url'],page)
        self.assertNotIn('https://jobly.work'+record['locales']['hr-HR'],Path('sitemap.xml').read_text('utf8'))

    def test_registry_durable_changes_and_removals_are_not_ignored(self):
        original = json.loads(REGISTRY.read_text('utf8'))
        key = next(iter(original['jobs']))
        for field,value in [('end',1),('status','EXPIRED'),('publishable',False),
                            ('rights','withdrawn'),('locales',{'hr-HR':'/hr/poslovi/remote/new/'})]:
            change = copy.deepcopy(original)
            change['jobs'][key][field] = value
            if change==original:
                continue
            self.assertTrue(refresh.publication_changed({REGISTRY:json.dumps(change)},set()),field)
        self.assertTrue(refresh.publication_changed({}, {Path('sitemap.xml')}))


if __name__=='__main__':
    unittest.main()
