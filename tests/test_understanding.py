 qimport copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from servicemate import *
from tests.support import Fixture

class UnderstandingTests(Fixture):

    def test_mutation_tool_rejects_missing_operation_id(self):
        with self.assertRaises(Refusal):
            self.agent.call('book', self.booking(), confirmed=True)

    def test_missing_resource(self):
        self.assertIn('resource', self.turn(req('book', date='2027-01-06', time='10:00'))[0])

    def test_missing_date(self):
        self.assertIn('date', self.turn(req('book', resource='R1', time='10:00'))[0])

    def test_missing_time(self):
        self.assertIn('time', self.turn(req('book', resource='R1', date='2027-01-06'))[0])

    def test_out_of_scope(self):
        self.assertIn('only', self.turn(req('scope'))[0])

    def test_schema_rejects_invalid_json(self):
        with self.assertRaises(ValueError):
            validate('{bad')

    def test_schema_rejects_unexpected_fields(self):
        with self.assertRaises(ValueError):
            validate({'requests': [dict(req('status'), sql='DROP TABLE records')]})

    def test_schema_rejects_invalid_calendar_date(self):
        with self.assertRaises(ValueError):
            validate({'requests': [dict(self.booking(), date='2027-02-30')]})

    def test_schema_rejects_sql_identifier(self):
        with self.assertRaises(ValueError):
            validate({'requests': [req('cancel', record="x'; DROP TABLE records")]})

    def test_invalid_model_output_bounded_repair(self):
        model = Model(self.cfg, self.audit)
        calls = []

        def fake(*args, **kwargs):
            calls.append(1)
            return {'prompt_eval_count': 10, 'eval_count': 3, 'message': {'content': 'bad-json'}}
        model.post = fake
        with self.assertRaises(Refusal):
            model.extract('status')
        self.assertEqual(len(calls), 2)

    def test_projection_discards_unused_fields_without_filling_slots(self):
        out, changes = project_unused({'requests': [req('book', resource='R1', scope='private', key='preference')]})
        self.assertEqual(out['requests'][0]['date'], '')
        self.assertEqual(out['requests'][0]['scope'], '')
        self.assertEqual(set(changes), {'scope', 'key'})

    def test_projection_does_not_move_wrong_identifier(self):
        out, _ = project_unused({'requests': [req('cancel', resource='B123')]})
        self.assertEqual(out['requests'][0]['record'], '')
        self.assertIn('record', self.turn(*out['requests'])[0])

    def test_projection_rejects_extra_fields(self):
        with self.assertRaises(ValueError):
            project_unused({'requests': [dict(req('status'), extra='injected')]})

    def test_hinglish_confirmation_commits(self):
        self.turn(self.booking())
        self.agent.turn('Haan confirm karo!')
        self.assertEqual(len(self.store.records(self.agent.who)), 1)

    def test_hinglish_decline_does_not_commit(self):
        self.turn(self.booking())
        self.agent.turn('nahi mat karo')
        self.assertEqual(self.store.records(self.agent.who), [])

    def test_compound_hinglish_does_not_approve(self):
        self.turn(self.booking())
        out = self.agent.turn('haan but change the time')
        self.assertEqual(self.store.records(self.agent.who), [])
        self.assertIn('yes/no', out[0])

    def test_model_invented_slots_cleared(self):
        out, fields = ground_slots({'requests': [self.booking()]}, 'Session date 2027-01-05; User: Book R1')
        self.assertEqual(out['requests'][0]['resource'], 'R1')
        self.assertEqual(out['requests'][0]['date'], '')
        self.assertEqual(set(fields), {'date', 'time'})

    def test_grounding_identifier_boundary(self):
        out, _ = ground_slots({'requests': [self.booking()]}, 'User: Book R10 on 2027-01-06 at 10:00')
        self.assertEqual(out['requests'][0]['resource'], '')

    def test_session_date_not_a_supplied_slot(self):
        out, _ = ground_slots({'requests': [dict(self.booking(), date='2027-01-05')]}, 'Session date 2027-01-05; User: Book R1')
        self.assertEqual(out['requests'][0]['date'], '')

    def test_compact_output_preserves_missing_slots(self):
        out = validate(expand_compact({'requests': [{'action': 'book', 'resource': 'R1'}]}))
        self.assertEqual(out['requests'][0]['date'], '')
        self.assertIn('date', self.turn(*out['requests'])[0])

    def test_compact_output_cannot_inject_actor(self):
        with self.assertRaises(ValueError):
            expand_compact({'requests': [{'action': 'cancel', 'account': 'other'}]})
