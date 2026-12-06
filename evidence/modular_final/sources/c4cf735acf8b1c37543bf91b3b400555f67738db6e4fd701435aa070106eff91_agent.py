"""Own bounded reactive controller, confirmations and checked tools. Proposed owner: Bhaskara."""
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
from .nlu import validate
from language import confirmation, detect

class Agent:

    def __init__(self, store, audit, cfg, who=('synthetic-A', 'person-1', 'S1'), today='2027-01-05', model=None, pattern='react', failures=None, sleeper=time.sleep):
        if len(who) != 3 or not all(who) or who[1] == '@shared':
            raise ValueError('Invalid synthetic actor')
        dt.date.fromisoformat(today)
        self.store, self.audit, self.cfg, self.who, self.today = (store, audit, cfg, who, today)
        self.model, self.pattern, self.failures, self.sleeper = (model, pattern, iter(failures) if failures is not None else None, sleeper)
        self.random = random.Random(cfg['seed'])
        self.consecutive_failures = 0

    def check(self, r):
        needed = {'book': ['resource', 'date', 'time'], 'availability': ['resource', 'date', 'time'], 'cancel': ['record'], 'ticket': ['resource'], 'remember': ['key', 'value'], 'forget': ['key']}
        missing = [x for x in needed.get(r['action'], []) if not r[x]]
        if missing:
            raise Refusal('Please repeat the request with: ' + ', '.join(missing) + '.')
        if r['action'] == 'book' and r['date'] < self.today:
            raise Refusal('New bookings cannot be in the past.')
        if r['time'] and (not '09:00' <= r['time'] < '18:00'):
            raise Refusal('Service hours are 09:00 to before 18:00.')
        if r['action'] in ('remember', 'forget') and r['key'] not in ('preference', 'address', 'plan'):
            raise Refusal('Memory key must be preference, address or plan.')
        if r['scope'] == 'shared' and r['key'] not in ('address', 'plan'):
            raise Refusal('Only address and plan can be explicitly shared.')
        if r['action'] == 'remember' and len(r['value']) > 120:
            raise Refusal('Synthetic memory value is too long.')

    def call(self, action, r, op=None, confirmed=False):
        self.check(r)
        if action in MUTATIONS and (not confirmed or not op):
            raise Refusal('Explicit confirmation and durable operation ID required.')
        if self.consecutive_failures >= 3:
            self.audit.log('tool_call', tool=action, status='circuit_open', latency_ms=0)
            raise Refusal('Backend circuit is open after three failures; start a fresh process to retry.')
        for attempt in range(3):
            start = time.perf_counter()
            fail = next(self.failures, False) if self.failures is not None else self.random.random() < self.cfg['failure_rate']
            if fail:
                self.consecutive_failures += 1
                self.audit.log('tool_call', tool=action, status='transient_failure', attempt=attempt, latency_ms=round((time.perf_counter() - start) * 1000, 3))
                if self.consecutive_failures >= 3:
                    raise Refusal('Backend failed three consecutive times; no success is confirmed.')
                self.sleeper(0.05 * 2 ** attempt)
                continue
            try:
                if action == 'availability':
                    out = self.store.available(r['resource'], r['date'], r['time'])
                elif action == 'status':
                    out = {'records': self.store.records(self.who)}
                elif action == 'recall':
                    out = {'facts': self.store.facts(self.who), 'events': self.store.events(self.who)}
                elif action == 'rule':
                    out = {'session_date': self.today, 'fee_synthetic_units': self.fee(), 'effective_date': '2027-01-10'}
                else:
                    out = self.store.mutate(r, self.who, op, self.today, self.fee())
            except Refusal:
                self.consecutive_failures = 0
                self.audit.log('tool_call', tool=action, status='business_refusal', attempt=attempt, latency_ms=round((time.perf_counter() - start) * 1000, 3))
                raise
            self.consecutive_failures = 0
            self.audit.log('tool_call', tool=action, status='ok', attempt=attempt, latency_ms=round((time.perf_counter() - start) * 1000, 3))
            return out
        raise Refusal('Backend unavailable.')

    def fee(self):
        return 25 if self.cfg['challenge'] == 5 and self.today >= '2027-01-10' else 0

    def turn(self, text=None, structured=None):
        state = self.store.state(self.who)
        command = confirmation(text or '')
        if command is not None:
            self.audit.log('language_route', language=detect(text or ''), route='deterministic_confirmation', additional_llm_tokens=0)
            pending = state['pending']
            if not pending:
                return ['No change is awaiting confirmation.']
            if command == 'no':
                state['pending'] = None
                self.store.save(self.who, state)
                return ['Declined; no change made.'] + self.run_queue(state)
            if pending['date'] != self.today:
                state['pending'], state['queue'] = (None, [])
                self.store.save(self.who, state)
                return ['Confirmation expired on date change. Submit the request again.']
            try:
                out = self.call(pending['request']['action'], pending['request'], pending['op'], True)
            except Refusal as exc:
                return [str(exc) + ' Pending change retained; success has not been claimed.']
            if pending['request']['action'] == 'forget':
                state['queue'] = self.store.state(self.who)['queue']
            state['pending'] = None
            self.store.save(self.who, state)
            return ['Tool confirmed: ' + json.dumps(out)] + self.run_queue(state)
        if state['pending']:
            return ['A change is awaiting confirmation. Reply yes/no first.']
        try:
            if structured is None:
                if self.model is None:
                    raise Refusal('No LLM attached. Use --json for structured tests, or start Ollama.')
                structured = self.model.extract('Session date ' + self.today + '; domain ' + self.cfg['domain'] + '; User: ' + (text or ''), state['history'], self.store.facts(self.who, text or ''))
            requests = validate(structured)['requests']
        except (ValueError, Refusal) as exc:
            self.audit.log('request_rejected', error_type=type(exc).__name__)
            return ['Could not safely understand this request; no action taken.']
        state['queue'] = requests
        self.audit.log('lifecycle', stage='understand', actions=[r['action'] for r in requests])
        return self.run_queue(state)

    def run_queue(self, state):
        replies = []
        for step in range(12):
            if not state['queue']:
                break
            r = state['queue'].pop(0)
            action = r['action']
            self.audit.log('lifecycle', stage='plan', action=action, step=step, additional_llm_tokens=0)
            try:
                if action == 'scope':
                    replies.append('I can help only with this customer-service desk.')
                    continue
                if action == 'clarify':
                    replies.append('Please give the service request and its details.')
                    continue
                self.check(r)
                if action in MUTATIONS:
                    if action == 'book' and self.pattern == 'react':
                        obs = self.call('availability', r)
                        self.audit.log('lifecycle', stage='observe', available=obs['available'], additional_llm_tokens=0)
                        if not obs['available']:
                            alt = dict(r, resource='R2' if r['resource'] == 'R1' else 'R1')
                            other = self.call('availability', alt)
                            replies.append('Requested slot unavailable. ' + ('Alternative ' + alt['resource'] + ' is available; submit a new request to choose it.' if other['available'] else 'No alternative available.'))
                            continue
                    if action == 'cancel':
                        records = self.call('status', dict(r, action='status'))['records']
                        if not any((x['id'] == r['record'] and x['status'] == 'active' for x in records)):
                            raise Refusal('Active record not found in your own records.')
                    state['pending'] = {'request': r, 'op': uuid.uuid4().hex, 'date': self.today}
                    replies.append('Confirm with yes/no: ' + json.dumps({k: v for k, v in r.items() if v}) + ('; fee=' + str(self.fee()) + ' synthetic units' if action == 'cancel' else ''))
                    break
                out = self.call(action, r)
                self.audit.log('lifecycle', stage='observe', tool=action, additional_llm_tokens=0)
                replies.append(json.dumps(out))
            except Refusal as exc:
                replies.append(str(exc))
            state['history'] = (state['history'] + [{'action': action}])[-12:]
        self.store.save(self.who, state)
        self.audit.log('lifecycle', stage='respond', replies=len(replies), pending=bool(state['pending']), additional_llm_tokens=0)
        return replies
