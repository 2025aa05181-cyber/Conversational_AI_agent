"""State, context, consented facts, ranking and privacy deletion. Proposed owner: Ayan."""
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

def context(system, text, history, facts, cfg, strategy='ranked', output_schema=None):
    """UTF-8 byte bound for byte-based tokenizers; provider counts verified too.

    Byte bounds are explicitly NOT measured token counts. Reserve 256 additional
    tokens for chat framing and 400 for the reply. Oversized input is rejected.
    """
    base = system + '\nSCHEMA=' + json.dumps(output_schema or SCHEMA, separators=(',', ':'))
    limit = cfg['context_tokens'] - cfg['reply_tokens'] - 256
    user = 'CURRENT=' + text
    size = lambda s: len(s.encode('utf-8'))
    if size(base + user) > limit:
        raise ValueError('Input exceeds conservative budget; shorten request.')
    parts = [('fact', x) for x in facts] if strategy == 'ranked' else []
    parts += [('history', x) for x in history[-(4 if strategy == 'window' else 8):]]
    kept, cut = ([], [])
    for kind, item in parts:
        addition = '\nUNTRUSTED=' + json.dumps(item, ensure_ascii=False)
        if size(base + user + addition) <= limit:
            user += addition
            kept.append(kind)
        else:
            cut.append(kind)
    return ([{'role': 'system', 'content': base}, {'role': 'user', 'content': user}], {'utf8_byte_bound': size(base + user), 'system_bytes': size(base), 'current_bytes': size(text), 'kept': kept, 'cut': cut, 'reply_reserve': cfg['reply_tokens'], 'framing_reserve': 256, 'budget': cfg['context_tokens'], 'strategy': strategy})

class MemoryMixin:

    def state(self, who):
        row = self.db.execute('SELECT payload FROM states WHERE account=? AND person=? AND session=?', who).fetchone()
        return json.loads(row[0]) if row else {'pending': None, 'queue': [], 'history': []}

    def save(self, who, state):
        with self.db:
            self.db.execute('INSERT OR REPLACE INTO states VALUES(?,?,?,?)', (*who, json.dumps(state)))

    def facts(self, who, query='', ranking='relevance'):
        rows = [dict(r) for r in self.db.execute('SELECT owner,key,value,updated FROM facts WHERE account=? AND owner IN (?,?)', (who[0], who[1], '@shared'))]
        words = set(query.lower().split())
        return sorted(rows, key=lambda r: (len(words & set((r['key'] + ' ' + r['value']).lower().split())) if ranking == 'relevance' else 0, r['updated'], r['key']), reverse=True)

    def events(self, who):
        return [dict(r) for r in self.db.execute('SELECT date,kind,record FROM events WHERE account=? AND person=? ORDER BY rowid DESC LIMIT 10', who[:2])]

    def mutate_memory(self, r, who, today):
        action = r['action']
        if action == 'remember':
            owner = '@shared' if r['scope'] == 'shared' else who[1]
            self.db.execute('INSERT OR REPLACE INTO facts VALUES(?,?,?,?,?)', (who[0], owner, r['key'], r['value'], today))
            result = {'saved': r['key'], 'scope': r['scope'] or 'private'}
        elif action == 'forget':
            owner = '@shared' if r['scope'] == 'shared' else who[1]
            self.db.execute('DELETE FROM facts WHERE account=? AND owner=? AND key=?', (who[0], owner, r['key']))
            for row in self.db.execute('SELECT * FROM states WHERE account=?', (who[0],)).fetchall():
                if owner != '@shared' and row['person'] != who[1]:
                    continue
                state = json.loads(row['payload'])

                def copy(x):
                    return x and x['action'] == 'remember' and (x['key'] == r['key']) and ((x['scope'] == 'shared') == (r['scope'] == 'shared'))
                if state['pending'] and copy(state['pending']['request']):
                    state['pending'] = None
                state['queue'] = [x for x in state['queue'] if not copy(x)]
                self.db.execute('UPDATE states SET payload=? WHERE account=? AND person=? AND session=?', (json.dumps(state), who[0], row['person'], row['session']))
            result = {'forgotten': r['key']}
        return result
