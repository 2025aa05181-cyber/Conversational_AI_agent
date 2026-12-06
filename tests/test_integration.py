import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from servicemate import *
from tests.support import Fixture

class IntegrationTests(Fixture):

    def test_real_process_restart_three_dates(self):
        db = str(self.root / 'process.sqlite3')
        log = str(self.root / 'process.jsonl')

        def run(day, session, text):
            return subprocess.check_output([sys.executable, str(ROOT / 'servicemate.py'), '--json', '--db', db, '--log', log, '--date', day, '--session', session, '--once', text], text=True)
        run('2027-01-05', 'S1', json.dumps({'requests': [req('remember', key='preference', value='quiet')]}))
        run('2027-01-05', 'S1', 'yes')
        self.assertIn('quiet', run('2027-01-06', 'S2', json.dumps({'requests': [req('recall')]})))
        run('2027-01-06', 'S2', json.dumps({'requests': [req('remember', key='preference', value='morning')]}))
        run('2027-01-06', 'S2', 'yes')
        self.assertIn('morning', run('2027-01-07', 'S3', json.dumps({'requests': [req('recall')]})))
        run('2027-01-07', 'S3', json.dumps({'requests': [req('forget', key='preference')]}))
        run('2027-01-07', 'S3', 'yes')
        out = run('2027-01-08', 'S4', json.dumps({'requests': [req('recall')]}))
        self.assertNotIn('morning', out)
        self.assertNotIn('quiet', out)

    def test_database_rejects_domain_switch(self):
        with self.assertRaises(ValueError):
            Store(self.root / 'db.sqlite3', domain='library')
