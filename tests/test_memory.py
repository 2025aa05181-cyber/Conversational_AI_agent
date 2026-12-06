import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from servicemate import *
from tests.support import Fixture

class MemoryTests(Fixture):

    def test_consent_before_memory(self):
        self.turn(req('remember', key='preference', value='quiet'))
        self.assertEqual(self.store.facts(self.agent.who), [])

    def test_fact_update_replaces_old_value(self):
        self.save_fact(value='quiet')
        self.save_fact(value='morning')
        self.assertEqual([r['value'] for r in self.store.facts(self.agent.who)], ['morning'])

    def test_forget_after_restart(self):
        self.save_fact()
        self.turn(req('forget', key='preference'))
        self.agent.turn('yes')
        self.store.close()
        self.store = Store(self.root / 'db.sqlite3')
        self.assertEqual(self.store.facts(self.agent.who), [])
        dump = '\n'.join(self.store.db.iterdump())
        self.assertNotIn('quiet', dump)

    def test_forget_scrubs_pending_copy_other_session(self):
        self.save_fact()
        other = Agent(self.store, self.audit, self.cfg, who=('synthetic-A', 'person-1', 'S2'))
        self.turn(req('remember', key='preference', value='quiet'), agent=other)
        self.turn(req('forget', key='preference'))
        self.agent.turn('yes')
        self.assertIsNone(self.store.state(other.who)['pending'])
        self.assertNotIn('quiet', '\n'.join(self.store.db.iterdump()))

    def test_private_memory_isolated_from_family(self):
        self.save_fact()
        self.assertEqual(self.store.facts(('synthetic-A', 'person-2', 'S1')), [])

    def test_shared_address_visible_to_family_only(self):
        self.save_fact('address', 'synthetic-block-A', 'shared')
        self.assertEqual(len(self.store.facts(('synthetic-A', 'person-2', 'S1'))), 1)
        self.assertEqual(self.store.facts(('other', 'person-2', 'S1')), [])

    def test_private_preference_cannot_be_shared(self):
        self.assertIn('Only address', self.turn(req('remember', key='preference', value='quiet', scope='shared'))[0])

    def test_logs_do_not_contain_fact_values(self):
        self.save_fact(value='SYNTHETIC-SECRET-XYZ')
        self.assertNotIn('SYNTHETIC-SECRET-XYZ', self.audit.path.read_text())
        self.assertNotIn('synthetic-A', self.audit.path.read_text())

    def test_small_context_bounds_and_cuts(self):
        cfg = dict(self.cfg, context_tokens=3000, reply_tokens=400)
        system = (ROOT / 'prompts/zero_shot.txt').read_text()
        _, stats = context(system, 'status', [], [{'value': 'x' * 1500}] * 5, cfg)
        self.assertLessEqual(stats['utf8_byte_bound'] + 656, 3000)
        self.assertTrue(stats['cut'])

    def test_context_strategies_differ(self):
        _, ranked = context('system', 'status', [], [{'key': 'preference', 'value': 'quiet'}], self.cfg, 'ranked')
        _, window = context('system', 'status', [], [{'key': 'preference', 'value': 'quiet'}], self.cfg, 'window')
        self.assertIn('fact', ranked['kept'])
        self.assertNotIn('fact', window['kept'])
