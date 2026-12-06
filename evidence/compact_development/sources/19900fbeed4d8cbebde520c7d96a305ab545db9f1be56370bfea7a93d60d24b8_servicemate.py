"""ServiceMate: synthetic-only, hybrid LLM + bounded reactive controller.

The LLM extracts requests. The controller plans checked tool calls and adapts to
observations. No hidden chain-of-thought is requested. Logs never store prompts,
raw replies, preference values, account IDs or person IDs.
"""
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
from language import confirmation, detect

ROOT = Path(__file__).resolve().parent
ACTIONS = ['availability', 'book', 'cancel', 'status', 'ticket', 'remember', 'forget', 'recall', 'rule', 'scope', 'clarify']
FIELDS = ['action', 'resource', 'date', 'time', 'record', 'key', 'value', 'scope']
MUTATIONS = {'book', 'cancel', 'ticket', 'remember', 'forget'}
USED = {'availability': {'resource','date','time'}, 'book': {'resource','date','time'},
        'cancel': {'record'}, 'ticket': {'resource'}, 'remember': {'key','value','scope'},
        'forget': {'key','scope'}}
SCHEMA = {'type': 'object', 'properties': {'requests': {'type': 'array', 'minItems': 1, 'maxItems': 4,
    'items': {'type': 'object', 'properties': {k: ({'type': 'string', 'enum': ACTIONS} if k == 'action' else {'type': 'string'}) for k in FIELDS},
              'required': FIELDS, 'additionalProperties': False}}}, 'required': ['requests'], 'additionalProperties': False}
COMPACT_SCHEMA=json.loads(json.dumps(SCHEMA))
COMPACT_SCHEMA['properties']['requests']['items']['required']=['action']
COMPACT_SCHEMA['properties']['requests']['items']['properties']['scope']={'type':'string','enum':['','private','shared']}
COMPACT_SCHEMA['properties']['requests']['items']['properties']['key']={'type':'string','enum':['','preference','address','plan']}
DOMAINS = {'office': 'Meeting room', 'appliance': 'Technician visit', 'society': 'Clubhouse',
           'library': 'Book reservation', 'car': 'Rental car', 'grooming': 'Grooming slot',
           'electricity': 'Service visit', 'gym': 'Fitness class'}

def config():
    return json.loads((ROOT / 'config.json').read_text())

def req(action, **kwargs):
    return {k: action if k == 'action' else kwargs.get(k, '') for k in FIELDS}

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
        if any(not isinstance(v, str) or len(v) > 160 for v in r.values()):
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
            if r[k] and not all(c.isalnum() or c in '-_' for c in r[k]):
                raise ValueError('Invalid identifier')
    return data

def project_unused(data):
    """Safe recovery: discard irrelevant fields; never invent a missing value.

    Structural violations are rejected. Only fields that a selected action
    cannot consume are blanked. Raw and recovered quality are scored separately.
    """
    result=json.loads(data) if isinstance(data,str) else json.loads(json.dumps(data))
    if not isinstance(result,dict) or set(result)!={'requests'} or not isinstance(result['requests'],list):
        raise ValueError('Invalid structure')
    changed=[]
    for r in result['requests']:
        if not isinstance(r,dict) or set(r)!=set(FIELDS) or any(not isinstance(v,str) for v in r.values()):
            raise ValueError('Invalid field structure')
        if r['action'] not in ACTIONS:
            raise ValueError('Invalid action')
        for field in FIELDS[1:]:
            if field not in USED.get(r['action'],set()) and r[field]:
                changed.append(field); r[field]=''
    return result,sorted(set(changed))

def expand_compact(data):
    if not isinstance(data,dict) or set(data)!={'requests'} or not isinstance(data['requests'],list):
        raise ValueError('Invalid compact structure')
    expanded=[]
    for r in data['requests']:
        if not isinstance(r,dict) or 'action' not in r or not set(r)<=set(FIELDS):
            raise ValueError('Invalid compact fields')
        expanded.append({k:r.get(k,'') for k in FIELDS})
    return {'requests':expanded}

def ground_slots(data, text):
    """Clear ungrounded explicit slots rather than asking approval of inventions."""
    user=text.split('User: ',1)[-1]
    changed=[]
    for r in data['requests']:
        for field in ('resource','record','date','time','value'):
            value=r[field]
            if value and not re.search(r'(?<![\w-])'+re.escape(value)+r'(?![\w-])',user,re.IGNORECASE):
                r[field]=''; changed.append(field)
    return data,sorted(set(changed))

class Refusal(Exception):
    pass

class Audit:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.run = uuid.uuid4().hex

    def log(self, event, **data):
        with self.path.open('a') as f:
            f.write(json.dumps({'utc': dt.datetime.now(dt.timezone.utc).isoformat(),
                'run': self.run, 'event': event, **data}, sort_keys=True) + '\n')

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
    parts = ([('fact', x) for x in facts] if strategy == 'ranked' else [])
    parts += [('history', x) for x in history[-(4 if strategy == 'window' else 8):]]
    kept, cut = [], []
    for kind, item in parts:
        addition = '\nUNTRUSTED=' + json.dumps(item, ensure_ascii=False)
        if size(base + user + addition) <= limit:
            user += addition
            kept.append(kind)
        else:
            cut.append(kind)
    return [{'role': 'system', 'content': base}, {'role': 'user', 'content': user}], {
        'utf8_byte_bound': size(base+user), 'system_bytes': size(base), 'current_bytes': size(text),
        'kept': kept, 'cut': cut, 'reply_reserve': cfg['reply_tokens'], 'framing_reserve': 256,
        'budget': cfg['context_tokens'], 'strategy': strategy}

class Model:
    def __init__(self, cfg, audit, name=None):
        self.cfg, self.audit = cfg, audit
        self.name = name or cfg['models'][0]

    def post(self, endpoint, payload, timeout=180):
        request = urllib.request.Request(self.cfg['ollama_url'] + endpoint,
            data=json.dumps(payload).encode(), headers={'Content-Type': 'application/json'})
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.load(response)

    def metadata(self):
        result = self.post('/api/show', {'model': self.name})
        self.audit.log('model_metadata', model=self.name, details=result.get('details'),
                       model_info=result.get('model_info'))
        return result

    def extract(self, text, history=(), facts=(), prompt=None, strategy='ranked', case=None):
        prompt=prompt or self.cfg.get('prompt_version','compact_v3')
        system = (ROOT / 'prompts' / (prompt+'.txt')).read_text()
        # Small-window mode uses the same instructions without examples.
        if self.cfg['challenge'] == 1:
            system = (ROOT / 'prompts' / 'zero_shot.txt').read_text()
        schema=COMPACT_SCHEMA if prompt=='compact_v3' else SCHEMA
        for attempt in range(2):
            messages, stats = context(system, text, history, facts, self.cfg, strategy, schema)
            self.audit.log('context', case=case, attempt=attempt, **stats)
            start = time.perf_counter()
            try:
                result = self.post('/api/chat', {'model': self.name, 'messages': messages,
                    'format': schema, 'stream': False, 'options': {'num_ctx': self.cfg['context_tokens'],
                    'num_predict': self.cfg['reply_tokens'], 'temperature': self.cfg['temperature'], 'seed': self.cfg['seed']}})
            except Exception as exc:
                self.audit.log('llm_call', case=case, model=self.name, prompt=prompt, attempt=attempt,
                    temperature=self.cfg['temperature'], status='transport_error', error_type=type(exc).__name__,
                    latency_ms=round((time.perf_counter()-start)*1000, 3), input_tokens=None, output_tokens=None)
                raise Refusal('Model unavailable. No action was taken.') from exc
            inp, out = result.get('prompt_eval_count'), result.get('eval_count')
            self.audit.log('llm_call', case=case, model=self.name, prompt=prompt, attempt=attempt,
                temperature=self.cfg['temperature'], status='response', input_tokens=inp, output_tokens=out,
                latency_ms=round((time.perf_counter()-start)*1000, 3), done_reason=result.get('done_reason'))
            try:
                if not isinstance(inp, int) or not isinstance(out, int):
                    raise ValueError('Missing provider token counts')
                if inp + self.cfg['reply_tokens'] > self.cfg['context_tokens']:
                    raise ValueError('Measured context budget exceeded')
                self.last_raw = json.loads(result['message']['content'])
                expanded = expand_compact(self.last_raw) if prompt=='compact_v3' else self.last_raw
                projected, changed = project_unused(expanded)
                projected, ungrounded = ground_slots(projected,text)
                self.audit.log('slot_grounding',case=case,attempt=attempt,cleared_ungrounded_fields=ungrounded)
                data = validate(projected)
                self.audit.log('output_projection',case=case,attempt=attempt,discarded_unused_fields=changed)
                self.audit.log('validation', case=case, attempt=attempt, valid=True)
                return data
            except (ValueError, KeyError, TypeError):
                self.audit.log('validation', case=case, attempt=attempt, valid=False)
                system += '\nReturn complete schema-valid JSON only.'
                history, facts = (), ()
        raise Refusal('Invalid model output after one repair attempt. No action taken.')

class Store:
    def __init__(self, path, domain='office'):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(path), timeout=15)
        self.db.row_factory = sqlite3.Row
        self.db.execute('PRAGMA secure_delete=ON')
        self.db.executescript('''
        CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT);
        CREATE TABLE IF NOT EXISTS resources(id TEXT PRIMARY KEY,label TEXT,eligible INTEGER);
        CREATE TABLE IF NOT EXISTS records(id TEXT PRIMARY KEY,account TEXT,person TEXT,resource TEXT,
            date TEXT,time TEXT,status TEXT,kind TEXT,op TEXT UNIQUE);
        CREATE UNIQUE INDEX IF NOT EXISTS slot ON records(resource,date,time)
            WHERE kind='booking' AND status='active';
        CREATE TABLE IF NOT EXISTS states(account TEXT,person TEXT,session TEXT,payload TEXT,
            PRIMARY KEY(account,person,session));
        CREATE TABLE IF NOT EXISTS facts(account TEXT,owner TEXT,key TEXT,value TEXT,updated TEXT,
            PRIMARY KEY(account,owner,key));
        CREATE TABLE IF NOT EXISTS receipts(op TEXT PRIMARY KEY,account TEXT,person TEXT,result TEXT);
        CREATE TABLE IF NOT EXISTS events(account TEXT,person TEXT,date TEXT,kind TEXT,record TEXT);
        ''')
        existing = self.db.execute("SELECT value FROM settings WHERE key='domain'").fetchone()
        if existing and existing[0] != domain:
            self.db.close()
            raise ValueError('Use a separate database for each domain.')
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO settings VALUES('domain',?)", (domain,))
            self.db.executemany('INSERT OR IGNORE INTO resources VALUES(?,?,?)',
                [('R1', DOMAINS[domain]+' A', 1), ('R2', DOMAINS[domain]+' B', 1), ('R3', 'Restricted', 0)])

    def close(self):
        self.db.close()

    def state(self, who):
        row = self.db.execute('SELECT payload FROM states WHERE account=? AND person=? AND session=?', who).fetchone()
        return json.loads(row[0]) if row else {'pending': None, 'queue': [], 'history': []}

    def save(self, who, state):
        with self.db:
            self.db.execute('INSERT OR REPLACE INTO states VALUES(?,?,?,?)', (*who, json.dumps(state)))

    def facts(self, who, query='', ranking='relevance'):
        rows = [dict(r) for r in self.db.execute('SELECT owner,key,value,updated FROM facts WHERE account=? AND owner IN (?,?)',
                (who[0], who[1], '@shared'))]
        words = set(query.lower().split())
        return sorted(rows, key=lambda r: ((len(words & set((r['key']+' '+r['value']).lower().split())) if ranking == 'relevance' else 0),
                      r['updated'], r['key']), reverse=True)

    def records(self, who):
        return [dict(r) for r in self.db.execute('SELECT id,resource,date,time,status,kind FROM records WHERE account=? AND person=?', who[:2])]

    def events(self, who):
        return [dict(r) for r in self.db.execute('SELECT date,kind,record FROM events WHERE account=? AND person=? ORDER BY rowid DESC LIMIT 10', who[:2])]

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
            if action == 'remember':
                owner = '@shared' if r['scope'] == 'shared' else who[1]
                self.db.execute('INSERT OR REPLACE INTO facts VALUES(?,?,?,?,?)', (who[0], owner, r['key'], r['value'], today))
                result = {'saved': r['key'], 'scope': r['scope'] or 'private'}
            elif action == 'forget':
                owner = '@shared' if r['scope'] == 'shared' else who[1]
                self.db.execute('DELETE FROM facts WHERE account=? AND owner=? AND key=?', (who[0], owner, r['key']))
                # Raw facts are never copied into logs or history. Scrub pending
                # remember requests in every relevant session as well.
                for row in self.db.execute('SELECT * FROM states WHERE account=?', (who[0],)).fetchall():
                    if owner != '@shared' and row['person'] != who[1]:
                        continue
                    state = json.loads(row['payload'])
                    def copy(x):
                        return x and x['action'] == 'remember' and x['key'] == r['key'] and ((x['scope'] == 'shared') == (r['scope'] == 'shared'))
                    if state['pending'] and copy(state['pending']['request']):
                        state['pending'] = None
                    state['queue'] = [x for x in state['queue'] if not copy(x)]
                    self.db.execute('UPDATE states SET payload=? WHERE account=? AND person=? AND session=?',
                        (json.dumps(state), who[0], row['person'], row['session']))
                result = {'forgotten': r['key']}
            elif action == 'cancel':
                row = self.db.execute('SELECT * FROM records WHERE id=? AND account=? AND person=?', (r['record'], *who[:2])).fetchone()
                if not row or row['status'] != 'active':
                    raise Refusal('Active record not found in your own records.')
                self.db.execute("UPDATE records SET status='cancelled' WHERE id=?", (r['record'],))
                result = {'cancelled': r['record'], 'fee_synthetic_units': fee}
            else:
                if action == 'book' and not self.available(r['resource'], r['date'], r['time'])['available']:
                    raise Refusal('Slot no longer available; no booking created.')
                if action == 'ticket' and not self.db.execute('SELECT 1 FROM resources WHERE id=?', (r['resource'],)).fetchone():
                    raise Refusal('Unknown resource for ticket.')
                rid = 'B'+uuid.uuid4().hex[:10]
                self.db.execute('INSERT INTO records VALUES(?,?,?,?,?,?,?,?,?)', (rid, *who[:2], r['resource'], r['date'], r['time'], 'active', 'booking' if action == 'book' else 'ticket', op))
                result = {'created': rid, 'kind': 'booking' if action == 'book' else 'ticket'}
            self.db.execute('INSERT INTO receipts VALUES(?,?,?,?)', (op, *who[:2], json.dumps(result)))
            if action not in ('remember', 'forget'):
                self.db.execute('INSERT INTO events VALUES(?,?,?,?,?)', (*who[:2], today, action, result.get('created', r['record'])))
            return result

class Agent:
    def __init__(self, store, audit, cfg, who=('synthetic-A','person-1','S1'), today='2027-01-05',
                 model=None, pattern='react', failures=None, sleeper=time.sleep):
        if len(who) != 3 or not all(who) or who[1] == '@shared':
            raise ValueError('Invalid synthetic actor')
        dt.date.fromisoformat(today)
        self.store, self.audit, self.cfg, self.who, self.today = store, audit, cfg, who, today
        self.model, self.pattern, self.failures, self.sleeper = model, pattern, iter(failures) if failures is not None else None, sleeper
        self.random = random.Random(cfg['seed'])
        self.consecutive_failures = 0

    def check(self, r):
        needed = {'book': ['resource','date','time'], 'availability': ['resource','date','time'],
                  'cancel': ['record'], 'ticket': ['resource'], 'remember': ['key','value'], 'forget': ['key']}
        missing = [x for x in needed.get(r['action'], []) if not r[x]]
        if missing:
            raise Refusal('Please repeat the request with: '+', '.join(missing)+'.')
        if r['action'] == 'book' and r['date'] < self.today:
            raise Refusal('New bookings cannot be in the past.')
        if r['time'] and not '09:00' <= r['time'] < '18:00':
            raise Refusal('Service hours are 09:00 to before 18:00.')
        if r['action'] in ('remember', 'forget') and r['key'] not in ('preference','address','plan'):
            raise Refusal('Memory key must be preference, address or plan.')
        if r['scope'] == 'shared' and r['key'] not in ('address','plan'):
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
                self.audit.log('tool_call', tool=action, status='transient_failure', attempt=attempt, latency_ms=round((time.perf_counter()-start)*1000,3))
                if self.consecutive_failures >= 3:
                    raise Refusal('Backend failed three consecutive times; no success is confirmed.')
                self.sleeper(0.05 * 2**attempt)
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
                self.audit.log('tool_call', tool=action, status='business_refusal', attempt=attempt, latency_ms=round((time.perf_counter()-start)*1000,3))
                raise
            self.consecutive_failures = 0
            self.audit.log('tool_call', tool=action, status='ok', attempt=attempt, latency_ms=round((time.perf_counter()-start)*1000,3))
            return out
        raise Refusal('Backend unavailable.')

    def fee(self):
        return 25 if self.cfg['challenge'] == 5 and self.today >= '2027-01-10' else 0

    def turn(self, text=None, structured=None):
        state = self.store.state(self.who)
        command = confirmation(text or '')
        if command is not None:
            self.audit.log('language_route',language=detect(text or ''),route='deterministic_confirmation',additional_llm_tokens=0)
            pending = state['pending']
            if not pending:
                return ['No change is awaiting confirmation.']
            if command == 'no':
                state['pending'] = None
                self.store.save(self.who, state)
                return ['Declined; no change made.'] + self.run_queue(state)
            if pending['date'] != self.today:
                state['pending'], state['queue'] = None, []
                self.store.save(self.who, state)
                return ['Confirmation expired on date change. Submit the request again.']
            try:
                out = self.call(pending['request']['action'], pending['request'], pending['op'], True)
            except Refusal as exc:
                return [str(exc)+' Pending change retained; success has not been claimed.']
            if pending['request']['action'] == 'forget':
                state['queue'] = self.store.state(self.who)['queue']
            state['pending'] = None
            self.store.save(self.who, state)
            return ['Tool confirmed: '+json.dumps(out)] + self.run_queue(state)
        if state['pending']:
            return ['A change is awaiting confirmation. Reply yes/no first.']
        try:
            if structured is None:
                if self.model is None:
                    raise Refusal('No LLM attached. Use --json for structured tests, or start Ollama.')
                structured = self.model.extract('Session date '+self.today+'; domain '+self.cfg['domain']+'; User: '+(text or ''),
                    state['history'], self.store.facts(self.who, text or ''))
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
                            replies.append('Requested slot unavailable. '+('Alternative '+alt['resource']+' is available; submit a new request to choose it.' if other['available'] else 'No alternative available.'))
                            continue
                    if action == 'cancel':
                        records = self.call('status', dict(r, action='status'))['records']
                        if not any(x['id'] == r['record'] and x['status'] == 'active' for x in records):
                            raise Refusal('Active record not found in your own records.')
                    state['pending'] = {'request': r, 'op': uuid.uuid4().hex, 'date': self.today}
                    replies.append('Confirm with yes/no: '+json.dumps({k:v for k,v in r.items() if v})+
                        ('; fee='+str(self.fee())+' synthetic units' if action == 'cancel' else ''))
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
    audit.log('environment', python=__import__('platform').python_version(), sqlite=sqlite3.sqlite_version,
        config=cfg, batch_size=1, inference='Ollama; metadata via evaluation harness',
        source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    store = Store(args.db, cfg['domain'])
    agent = Agent(store, audit, cfg, (args.account,args.person,args.session), args.date,
                  None if args.json else Model(cfg,audit))
    print('ServiceMate | synthetic-only | domain='+cfg['domain']+' | variant='+str(cfg['variant']))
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

if __name__ == '__main__':
    main()
