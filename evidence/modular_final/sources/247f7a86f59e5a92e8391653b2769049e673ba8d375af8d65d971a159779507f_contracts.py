"""Shared typed-by-schema request contract and configuration. Proposed owner: Hemalakshmi."""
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

ROOT = Path(__file__).resolve().parent.parent
ACTIONS = ['availability', 'book', 'cancel', 'status', 'ticket', 'remember', 'forget', 'recall', 'rule', 'scope', 'clarify']
FIELDS = ['action', 'resource', 'date', 'time', 'record', 'key', 'value', 'scope']
MUTATIONS = {'book', 'cancel', 'ticket', 'remember', 'forget'}
USED = {'availability': {'resource', 'date', 'time'}, 'book': {'resource', 'date', 'time'}, 'cancel': {'record'}, 'ticket': {'resource'}, 'remember': {'key', 'value', 'scope'}, 'forget': {'key', 'scope'}}
SCHEMA = {'type': 'object', 'properties': {'requests': {'type': 'array', 'minItems': 1, 'maxItems': 4, 'items': {'type': 'object', 'properties': {k: {'type': 'string', 'enum': ACTIONS} if k == 'action' else {'type': 'string'} for k in FIELDS}, 'required': FIELDS, 'additionalProperties': False}}}, 'required': ['requests'], 'additionalProperties': False}
COMPACT_SCHEMA = json.loads(json.dumps(SCHEMA))
COMPACT_SCHEMA['properties']['requests']['items']['required'] = ['action']
COMPACT_SCHEMA['properties']['requests']['items']['properties']['scope'] = {'type': 'string', 'enum': ['', 'private', 'shared']}
COMPACT_SCHEMA['properties']['requests']['items']['properties']['key'] = {'type': 'string', 'enum': ['', 'preference', 'address', 'plan']}
DOMAINS = {'office': 'Meeting room', 'appliance': 'Technician visit', 'society': 'Clubhouse', 'library': 'Book reservation', 'car': 'Rental car', 'grooming': 'Grooming slot', 'electricity': 'Service visit', 'gym': 'Fitness class'}

def config():
    return json.loads((ROOT / 'config.json').read_text())

def req(action, **kwargs):
    return {k: action if k == 'action' else kwargs.get(k, '') for k in FIELDS}

class Refusal(Exception):
    pass

def source_digest():
    paths=[ROOT/'servicemate.py',ROOT/'language.py',*sorted((ROOT/'sm').glob('*.py'))]
    digest=hashlib.sha256()
    for path in paths:
        digest.update(str(path.relative_to(ROOT)).encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()
