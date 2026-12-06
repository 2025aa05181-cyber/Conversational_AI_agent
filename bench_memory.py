"""Measure provider tokens for two context strategies on one synthetic session."""
import json
import tempfile
from pathlib import Path
from servicemate import ROOT, Agent, Audit, Model, Store, config, req

def main():
    cfg=config(); audit=Audit(ROOT/'evidence/memory_calls.jsonl'); model=Model(cfg,audit)
    rows=[]
    with tempfile.TemporaryDirectory() as tmp:
        store=Store(Path(tmp)/'db.sqlite3'); actor=Agent(store,audit,cfg)
        for action in ('status','rule','recall','status','rule','recall'):
            actor.turn(structured={'requests':[req(action)]})
        actor.turn(structured={'requests':[req('remember',key='preference',value='quiet')]}); actor.turn('yes')
        state=store.state(actor.who); facts=store.facts(actor.who)
        for strategy in ('window','ranked'):
            for i,(text,expected) in enumerate([('Show my bookings.','status'),('What do you remember about me?','recall')],1):
                start_lines=len(audit.path.read_text().splitlines())
                try:
                    out=model.extract('Session date 2027-01-05; domain office; User: '+text,
                        state['history'],facts,strategy=strategy,case='MEM-%s-%s'%(strategy,i))
                    correct=out['requests'][0]['action']==expected
                except Exception: correct=False
                logged=[json.loads(s) for s in audit.path.read_text().splitlines()[start_lines:]]
                calls=[r for r in logged if r['event']=='llm_call' and r.get('status')=='response']
                row={'strategy':strategy,'case':i,'intent_correct':correct,
                     'input_tokens':sum(r['input_tokens'] for r in calls),'output_tokens':sum(r['output_tokens'] for r in calls),
                     'first_session_context':True,'stored_history_turns':len(state['history']),
                     'history_turns_offered':min(len(state['history']),4 if strategy=='window' else 8),
                     'consented_fact_offered':strategy=='ranked',
                     'limitation':'Measures extraction intent and provider tokens, not memory-grounded natural-language generation.'}
                audit.log('memory_result',**row); rows.append(row); print(row,flush=True)
        store.close()
    (ROOT/'evidence/memory_summary.json').write_text(json.dumps({'run':audit.run,'rows':rows},indent=2)+'\n')

if __name__=='__main__': main()
