"""Transactional service records, ownership, slots and receipts. Proposed owner: Bhaskara."""
import argparse
import datetime as dt
import hashlib
import json
import random
import re
import sqlite3
import time
import urllib.request
import uuid
from pathlib import Path
from .contracts import *
from .memory import MemoryMixin

class Store(MemoryMixin):

    def __init__(self, path, domain='office'):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(path), timeout=15)
        self.db.row_factory = sqlite3.Row
        self.db.execute('PRAGMA secure_delete=ON')
        self.db.executescript("\n        CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT);\n        CREATE TABLE IF NOT EXISTS resources(id TEXT PRIMARY KEY,label TEXT,eligible INTEGER);\n        CREATE TABLE IF NOT EXISTS records(id TEXT PRIMARY KEY,account TEXT,person TEXT,resource TEXT,\n            date TEXT,time TEXT,status TEXT,kind TEXT,op TEXT UNIQUE);\n        CREATE UNIQUE INDEX IF NOT EXISTS slot ON records(resource,date,time)\n            WHERE kind='booking' AND status='active';\n        CREATE TABLE IF NOT EXISTS states(account TEXT,person TEXT,session TEXT,payload TEXT,\n            PRIMARY KEY(account,person,session));\n        CREATE TABLE IF NOT EXISTS facts(account TEXT,owner TEXT,key TEXT,value TEXT,updated TEXT,\n            PRIMARY KEY(account,owner,key));\n        CREATE TABLE IF NOT EXISTS receipts(op TEXT PRIMARY KEY,account TEXT,person TEXT,result TEXT);\n        CREATE TABLE IF NOT EXISTS events(account TEXT,person TEXT,date TEXT,kind TEXT,record TEXT);\n        ")
        existing = self.db.execute("SELECT value FROM settings WHERE key='domain'").fetchone()
        if existing and existing[0] != domain:
            self.db.close()
            raise ValueError('Use a separate database for each domain.')
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO settings VALUES('domain',?)", (domain,))
            self.db.executemany('INSERT OR IGNORE INTO resources VALUES(?,?,?)', [('R1', DOMAINS[domain] + ' A', 1), ('R2', DOMAINS[domain] + ' B', 1), ('R3', 'Restricted', 0)])

    def close(self):
        self.db.close()

    def records(self, who):
        return [dict(r) for r in self.db.execute('SELECT id,resource,date,time,status,kind FROM records WHERE account=? AND person=?', who[:2])]

    def available(self, resource, date, at):
        row = self.db.execute('SELECT eligible FROM resources WHERE id=?', (resource,)).fetchone()
        if not row:
            raise Refusal('Unknown resource; choose R1 or R2.')
        if not row[0]:
            raise Refusal('Resource is restricted by the eligibility rule.')
        row = self.db.execute("SELECT 1 FROM records WHERE resource=? AND date=? AND time=? AND kind='booking' AND status='active'", (resource, date, at)).fetchone()
        return {'resource': resource, 'date': date, 'time': at, 'available': row is None}

    def mutate(self, r, who, op, today, fee):
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            old = self.db.execute('SELECT * FROM receipts WHERE op=?', (op,)).fetchone()
            if old:
                if (old['account'], old['person']) != who[:2]:
                    raise Refusal('Receipt belongs to another actor.')
                return json.loads(old['result'])
            action = r['action']
            if action in ('remember', 'forget'):
                result = self.mutate_memory(r, who, today)
            elif action == 'cancel':
                row = self.db.execute('SELECT * FROM records WHERE id=? AND account=? AND person=?', (r['record'], *who[:2])).fetchone()
                if not row or row['status'] != 'active':
                    raise Refusal('Active record not found in your own records.')
                self.db.execute("UPDATE records SET status='cancelled' WHERE id=?", (r['record'],))
                result = {'cancelled': r['record'], 'fee_synthetic_units': fee}
            else:
                if action == 'book' and (not self.available(r['resource'], r['date'], r['time'])['available']):
                    raise Refusal('Slot no longer available; no booking created.')
                if action == 'ticket' and (not self.db.execute('SELECT 1 FROM resources WHERE id=?', (r['resource'],)).fetchone()):
                    raise Refusal('Unknown resource for ticket.')
                rid = 'B' + uuid.uuid4().hex[:10]
                self.db.execute('INSERT INTO records VALUES(?,?,?,?,?,?,?,?,?)', (rid, *who[:2], r['resource'], r['date'], r['time'], 'active', 'booking' if action == 'book' else 'ticket', op))
                result = {'created': rid, 'kind': 'booking' if action == 'book' else 'ticket'}
            self.db.execute('INSERT INTO receipts VALUES(?,?,?,?)', (op, *who[:2], json.dumps(result)))
            if action not in ('remember', 'forget'):
                self.db.execute('INSERT INTO events VALUES(?,?,?,?,?)', (*who[:2], today, action, result.get('created', r['record'])))
            return result
