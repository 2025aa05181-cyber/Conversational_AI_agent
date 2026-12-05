import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from servicemate import *

class Fixture(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.cfg = dict(config(), challenge=0, failure_rate=0.0, context_tokens=8192)
        self.audit = Audit(self.root / 'events.jsonl')
        self.store = Store(self.root / 'db.sqlite3')
        self.agent = Agent(self.store, self.audit, self.cfg, sleeper=lambda _: None)

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def turn(self, *requests, agent=None):
        return (agent or self.agent).turn(structured={'requests': list(requests)})

    def booking(self, resource='R1', **kwargs):
        return req('book', resource=resource, date='2027-01-06', time='10:00', **kwargs)

    def save_fact(self, key='preference', value='quiet', scope='private', agent=None):
        actor = agent or self.agent
        self.turn(req('remember', key=key, value=value, scope=scope), agent=actor)
        actor.turn('yes')
