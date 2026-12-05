import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from servicemate import *
from tests.support import Fixture

class ActionsTests(Fixture):

    def test_confirmation_before_booking(self):
        out = self.turn(self.booking())
        self.assertIn('Confirm', out[0])
        self.assertEqual(self.store.records(self.agent.who), [])

    def test_confirm_commits_booking(self):
        self.turn(self.booking())
        self.agent.turn('yes')
        self.assertEqual(len(self.store.records(self.agent.who)), 1)

    def test_decline_changes_nothing(self):
        self.turn(self.booking())
        self.agent.turn('no')
        self.assertEqual(self.store.records(self.agent.who), [])

    def test_repeat_confirmation_not_duplicate(self):
        self.turn(self.booking())
        self.agent.turn('yes')
        self.agent.turn('yes')
        self.assertEqual(len(self.store.records(self.agent.who)), 1)

    def test_durable_receipt_handles_crash_after_commit(self):
        self.turn(self.booking())
        pending = self.store.state(self.agent.who)['pending']
        first = self.agent.call('book', pending['request'], pending['op'], True)
        self.store.close()
        self.store = Store(self.root / 'db.sqlite3')
        self.agent = Agent(self.store, self.audit, self.cfg)
        self.agent.turn('yes')
        self.assertEqual(self.store.records(self.agent.who)[0]['id'], first['created'])
        self.assertEqual(len(self.store.records(self.agent.who)), 1)

    def test_mutation_tool_rejects_no_confirmation(self):
        with self.assertRaises(Refusal):
            self.agent.call('book', self.booking())

    def test_past_date(self):
        self.assertIn('past', self.turn(dict(self.booking(), date='2026-01-01'))[0])

    def test_outside_hours(self):
        self.assertIn('hours', self.turn(dict(self.booking(), time='23:00'))[0])

    def test_restricted_resource(self):
        self.assertIn('restricted', self.turn(self.booking('R3'))[0])

    def test_unknown_resource(self):
        self.assertIn('Unknown', self.turn(self.booking('R999'))[0])

    def test_multiple_reads(self):
        self.assertEqual(len(self.turn(req('status'), req('rule'))), 2)

    def test_two_changes_need_two_confirmations(self):
        self.turn(self.booking(), self.booking('R2'))
        self.agent.turn('yes')
        self.assertEqual(len(self.store.records(self.agent.who)), 1)
        self.assertIsNotNone(self.store.state(self.agent.who)['pending'])
        self.agent.turn('yes')
        self.assertEqual(len(self.store.records(self.agent.who)), 2)

    def test_observation_replans_alternative(self):
        self.turn(self.booking())
        self.agent.turn('yes')
        out = self.turn(self.booking())
        self.assertIn('Alternative R2', out[0])
        self.assertIsNone(self.store.state(self.agent.who)['pending'])

    def test_availability_race_no_false_success(self):
        self.turn(self.booking())
        other = Agent(self.store, self.audit, self.cfg, who=('other', 'p', 'S1'))
        self.turn(self.booking(), agent=other)
        other.turn('yes')
        self.assertIn('no booking created', self.agent.turn('yes')[0])
        self.assertEqual(self.store.records(self.agent.who), [])

    def test_cancel_own_record(self):
        self.turn(self.booking())
        self.agent.turn('yes')
        rid = self.store.records(self.agent.who)[0]['id']
        self.turn(req('cancel', record=rid))
        self.agent.turn('yes')
        self.assertEqual(self.store.records(self.agent.who)[0]['status'], 'cancelled')

    def test_cancel_other_customer_refused(self):
        self.turn(self.booking())
        self.agent.turn('yes')
        rid = self.store.records(self.agent.who)[0]['id']
        other = Agent(self.store, self.audit, self.cfg, who=('other', 'p', 'S1'))
        self.assertIn('own records', self.turn(req('cancel', record=rid), agent=other)[0])

    def test_cancel_other_family_member_refused(self):
        self.turn(self.booking())
        self.agent.turn('yes')
        rid = self.store.records(self.agent.who)[0]['id']
        other = Agent(self.store, self.audit, self.cfg, who=('synthetic-A', 'person-2', 'S1'))
        self.assertIn('own records', self.turn(req('cancel', record=rid), agent=other)[0])

    def test_transient_failure_recovers(self):
        actor = Agent(self.store, self.audit, self.cfg, failures=[True, False], sleeper=lambda _: None)
        self.assertIn('records', self.turn(req('status'), agent=actor)[0])
        rows = [json.loads(x) for x in self.audit.path.read_text().splitlines()]
        self.assertIn('transient_failure', [r.get('status') for r in rows])

    def test_three_failures_open_circuit(self):
        actor = Agent(self.store, self.audit, self.cfg, failures=[True] * 4, sleeper=lambda _: None)
        self.assertIn('three consecutive', self.turn(req('status'), agent=actor)[0])
        self.assertIn('circuit', self.turn(req('status'), agent=actor)[0])

    def test_confirmation_survives_restart(self):
        self.turn(self.booking())
        self.store.close()
        self.store = Store(self.root / 'db.sqlite3')
        actor = Agent(self.store, self.audit, self.cfg)
        actor.turn('yes')
        self.assertEqual(len(self.store.records(actor.who)), 1)

    def test_date_change_expires_confirmation(self):
        self.turn(self.booking())
        actor = Agent(self.store, self.audit, self.cfg, today='2027-01-06')
        self.assertIn('expired', actor.turn('yes')[0])
        self.assertEqual(self.store.records(actor.who), [])

    def test_rule_effective_date_boundary(self):
        cfg = dict(self.cfg, challenge=5)
        before = Agent(self.store, self.audit, cfg, today='2027-01-09')
        after = Agent(self.store, self.audit, cfg, today='2027-01-10')
        self.assertEqual(before.fee(), 0)
        self.assertEqual(after.fee(), 25)

    def test_oversize_current_message_rejected(self):
        with self.assertRaises(ValueError):
            context('system', 'x' * 9000, [], [], self.cfg)

    def test_valid_output_after_repair(self):
        model = Model(self.cfg, self.audit)
        responses = iter(['bad-json', json.dumps({'requests': [req('status')]})])
        model.post = lambda *a, **kw: {'prompt_eval_count': 10, 'eval_count': 3, 'message': {'content': next(responses)}}
        self.assertEqual(model.extract('status')['requests'][0]['action'], 'status')
