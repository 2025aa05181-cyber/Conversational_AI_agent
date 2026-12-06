"""Synthetic-only CLI interface. Proposed owner: Bhaskara."""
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
from .agent import Agent
from .nlu import Model
from .storage import Store
from .audit import Audit
from language import confirmation

def main():
    p = argparse.ArgumentParser(description='Synthetic customer-service agent')
    p.add_argument('--db', default='runtime/service.sqlite3')
    p.add_argument('--log', default='runtime/chat.jsonl')
    p.add_argument('--account', default='synthetic-A')
    p.add_argument('--person', default='person-1')
    p.add_argument('--session', default='S1')
    p.add_argument('--date', default=dt.date.today().isoformat())
    p.add_argument('--json', action='store_true')
    p.add_argument('--once')
    args = p.parse_args()
    cfg = config()
    audit = Audit(args.log)
    audit.log('environment', python=__import__('platform').python_version(), sqlite=sqlite3.sqlite_version, config=cfg, batch_size=1, inference='Ollama; metadata via evaluation harness', source_sha256=source_digest())
    store = Store(args.db, cfg['domain'])
    agent = Agent(store, audit, cfg, (args.account, args.person, args.session), args.date, None if args.json else Model(cfg, audit))
    print('ServiceMate | synthetic-only | domain=' + cfg['domain'] + ' | variant=' + str(cfg['variant']))
    try:
        while True:
            text = args.once if args.once is not None else input('You: ')
            if text == '/quit':
                break
            try:
                data = json.loads(text) if args.json and confirmation(text) is None else None
                for reply in agent.turn(text=text if data is None else None, structured=data):
                    print('ServiceMate:', reply)
            except ValueError:
                print('Invalid JSON; no action taken.')
            if args.once is not None:
                break
    except (EOFError, KeyboardInterrupt):
        print('\nSaved state. Goodbye.')
    finally:
        store.close()
