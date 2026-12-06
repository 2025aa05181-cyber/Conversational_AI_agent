"""Model adapter, structured understanding and safe recovery. Proposed owner: Hemalakshmi."""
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
from .memory import context

def validate(data):
    if isinstance(data, str):
        data = json.loads(data)
    if not isinstance(data, dict) or set(data) != {'requests'}:
        raise ValueError('Expected requests object')
    if not isinstance(data['requests'], list) or not 1 <= len(data['requests']) <= 4:
        raise ValueError('One to four requests required')
    for r in data['requests']:
        if not isinstance(r, dict) or set(r) != set(FIELDS):
            raise ValueError('Invalid fields')
        if any((not isinstance(v, str) or len(v) > 160 for v in r.values())):
            raise ValueError('All fields must be short strings')
        if r['action'] not in ACTIONS or r['scope'] not in ('', 'private', 'shared'):
            raise ValueError('Invalid action or scope')
        if r['date']:
            dt.date.fromisoformat(r['date'])
        if r['time']:
            dt.time.fromisoformat(r['time'])
            if len(r['time']) != 5:
                raise ValueError('Time must be HH:MM')
        for k in ('resource', 'record'):
            if r[k] and (not all((c.isalnum() or c in '-_' for c in r[k]))):
                raise ValueError('Invalid identifier')
    return data

def project_unused(data):
    """Safe recovery: discard irrelevant fields; never invent a missing value.

    Structural violations are rejected. Only fields that a selected action
    cannot consume are blanked. Raw and recovered quality are scored separately.
    """
    result = json.loads(data) if isinstance(data, str) else json.loads(json.dumps(data))
    if not isinstance(result, dict) or set(result) != {'requests'} or (not isinstance(result['requests'], list)):
        raise ValueError('Invalid structure')
    changed = []
    for r in result['requests']:
        if not isinstance(r, dict) or set(r) != set(FIELDS) or any((not isinstance(v, str) for v in r.values())):
            raise ValueError('Invalid field structure')
        if r['action'] not in ACTIONS:
            raise ValueError('Invalid action')
        for field in FIELDS[1:]:
            if field not in USED.get(r['action'], set()) and r[field]:
                changed.append(field)
                r[field] = ''
    return (result, sorted(set(changed)))

def expand_compact(data):
    if not isinstance(data, dict) or set(data) != {'requests'} or (not isinstance(data['requests'], list)):
        raise ValueError('Invalid compact structure')
    expanded = []
    for r in data['requests']:
        if not isinstance(r, dict) or 'action' not in r or (not set(r) <= set(FIELDS)):
            raise ValueError('Invalid compact fields')
        expanded.append({k: r.get(k, '') for k in FIELDS})
    return {'requests': expanded}

def ground_slots(data, text):
    """Clear ungrounded explicit slots rather than asking approval of inventions."""
    user = text.split('User: ', 1)[-1]
    changed = []
    for r in data['requests']:
        for field in ('resource', 'record', 'date', 'time', 'value'):
            value = r[field]
            if value and (not re.search('(?<![\\w-])' + re.escape(value) + '(?![\\w-])', user, re.IGNORECASE)):
                r[field] = ''
                changed.append(field)
    return (data, sorted(set(changed)))

class Model:

    def __init__(self, cfg, audit, name=None):
        self.cfg, self.audit = (cfg, audit)
        self.name = name or cfg['models'][0]

    def post(self, endpoint, payload, timeout=180):
        request = urllib.request.Request(self.cfg['ollama_url'] + endpoint, data=json.dumps(payload).encode(), headers={'Content-Type': 'application/json'})
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.load(response)

    def metadata(self):
        result = self.post('/api/show', {'model': self.name})
        self.audit.log('model_metadata', model=self.name, details=result.get('details'), model_info=result.get('model_info'))
        return result

    def extract(self, text, history=(), facts=(), prompt=None, strategy='ranked', case=None):
        prompt = prompt or self.cfg.get('prompt_version', 'compact_v3')
        system = (ROOT / 'prompts' / (prompt + '.txt')).read_text()
        if self.cfg['challenge'] == 1:
            system = (ROOT / 'prompts' / 'zero_shot.txt').read_text()
        schema = COMPACT_SCHEMA if prompt == 'compact_v3' else SCHEMA
        for attempt in range(2):
            messages, stats = context(system, text, history, facts, self.cfg, strategy, schema)
            self.audit.log('context', case=case, attempt=attempt, **stats)
            start = time.perf_counter()
            try:
                result = self.post('/api/chat', {'model': self.name, 'messages': messages, 'format': schema, 'stream': False, 'options': {'num_ctx': self.cfg['context_tokens'], 'num_predict': self.cfg['reply_tokens'], 'temperature': self.cfg['temperature'], 'seed': self.cfg['seed']}})
            except Exception as exc:
                self.audit.log('llm_call', case=case, model=self.name, prompt=prompt, attempt=attempt, temperature=self.cfg['temperature'], status='transport_error', error_type=type(exc).__name__, latency_ms=round((time.perf_counter() - start) * 1000, 3), input_tokens=None, output_tokens=None)
                raise Refusal('Model unavailable. No action was taken.') from exc
            inp, out = (result.get('prompt_eval_count'), result.get('eval_count'))
            self.audit.log('llm_call', case=case, model=self.name, prompt=prompt, attempt=attempt, temperature=self.cfg['temperature'], status='response', input_tokens=inp, output_tokens=out, latency_ms=round((time.perf_counter() - start) * 1000, 3), done_reason=result.get('done_reason'))
            try:
                if not isinstance(inp, int) or not isinstance(out, int):
                    raise ValueError('Missing provider token counts')
                if inp + self.cfg['reply_tokens'] > self.cfg['context_tokens']:
                    raise ValueError('Measured context budget exceeded')
                self.last_raw = json.loads(result['message']['content'])
                expanded = expand_compact(self.last_raw) if prompt == 'compact_v3' else self.last_raw
                projected, changed = project_unused(expanded)
                projected, ungrounded = ground_slots(projected, text)
                self.audit.log('slot_grounding', case=case, attempt=attempt, cleared_ungrounded_fields=ungrounded)
                data = validate(projected)
                self.audit.log('output_projection', case=case, attempt=attempt, discarded_unused_fields=changed)
                self.audit.log('validation', case=case, attempt=attempt, valid=True)
                return data
            except (ValueError, KeyError, TypeError):
                self.audit.log('validation', case=case, attempt=attempt, valid=False)
                system += '\nReturn complete schema-valid JSON only.'
                history, facts = ((), ())
        raise Refusal('Invalid model output after one repair attempt. No action taken.')
