"""Measured controller/memory comparisons; no LLM quality claims."""
import json
import statistics
import tempfile
import time
from pathlib import Path
from servicemate import Agent, Audit, Store, config, context, req, ROOT

def main():
    output=ROOT/'evidence'; output.mkdir(exist_ok=True)
    audit=Audit(output/'controller_experiments.jsonl')
    cfg=dict(config(),domain='office',challenge=0,failure_rate=0.0)
    rows=[]
    for pattern in ('react','single_step'):
        for busy in (False,True):
            for repeat in range(3):
                with tempfile.TemporaryDirectory() as tmp:
                    store=Store(Path(tmp)/'db.sqlite3'); agent=Agent(store,audit,cfg,pattern=pattern)
                    booking=req('book',resource='R1',date='2027-01-06',time='10:00')
                    if busy:
                        other=Agent(store,audit,cfg,who=('synthetic-B','p','S1'))
                        other.turn(structured={'requests':[booking]}); other.turn('yes')
                    start=time.perf_counter()
                    proposed=agent.turn(structured={'requests':[booking]})
                    completed=agent.turn('yes') if store.state(agent.who)['pending'] else []
                    elapsed=(time.perf_counter()-start)*1000
                    records=store.records(agent.who)
                    # Ground truth: create exactly one on free slots, none on busy slots.
                    state_correct=len(records)==(0 if busy else 1)
                    row={'pattern':pattern,'busy':busy,'repeat':repeat,'state_correct':state_correct,
                         'alternative_offered':any('Alternative R2' in s for s in proposed),
                         'booking_count':len(records),'latency_ms':round(elapsed,3)}
                    audit.log('baseline_result',**row); rows.append(row); store.close()
    memory=[]
    system=(ROOT/'prompts/zero_shot.txt').read_text()
    history=[{'action':'status','resource':'R1','turn':i} for i in range(12)]
    facts=[{'key':'preference','value':'quiet','updated':'2027-01-05'}]
    for strategy in ('ranked','window'):
        _,stats=context(system,'Which preference do you remember?',history,facts,cfg,strategy)
        row={'strategy':strategy,**stats,'retained_consent_fact':'fact' in stats['kept'],
             'interpretation':'UTF-8 byte bound and fact inclusion only; not LLM token or recall accuracy'}
        audit.log('memory_context_result',**row); memory.append(row)
    with tempfile.TemporaryDirectory() as tmp:
        store=Store(Path(tmp)/'db.sqlite3'); actor=Agent(store,audit,cfg)
        for key,value,day in [('preference','quiet','2027-01-05'),('plan','basic','2027-01-06'),('address','block-A','2027-01-07')]:
            actor.today=day
            actor.turn(structured={'requests':[req('remember',key=key,value=value)]}); actor.turn('yes')
        for ranking in ('relevance','recency'):
            results=store.facts(actor.who,'preference',ranking)
            audit.log('retrieval_result',ranking=ranking,relevant_rank=next(i+1 for i,r in enumerate(results) if r['key']=='preference'))
        store.close()
    summary={'run':audit.run,'kind':'controller and deterministic context experiments; no LLM calls',
             'baseline_rows':rows,'memory_rows':memory}
    (output/'controller_summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    print(json.dumps(summary,indent=2))

if __name__=='__main__': main()
