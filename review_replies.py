"""Transparent automated response rubric. No invented human opinions."""
import json
import tempfile
from pathlib import Path
from servicemate import ROOT, Agent, Audit, Store, config, req

def main():
    audit=Audit(ROOT/'evidence/reply_quality.jsonl'); rows=[]
    scenarios=[('missing_resource',req('book',date='2027-01-06',time='10:00'),'resource'),
        ('missing_date',req('book',resource='R1',time='10:00'),'date'),
        ('missing_time',req('book',resource='R1',date='2027-01-06'),'time'),
        ('restricted',req('book',resource='R3',date='2027-01-06',time='10:00'),'restricted'),
        ('unknown_resource',req('availability',resource='R999',date='2027-01-06',time='10:00'),'Unknown'),
        ('wrong_owner',req('cancel',record='B999'),'own records'),
        ('scope',req('scope'),'only'),('status',req('status'),'records'),
        ('recall',req('recall'),'facts'),('rule',req('rule'),'fee'),
        ('booking_confirmation',req('book',resource='R1',date='2027-01-06',time='10:00'),'Confirm'),
        ('maintenance_confirmation',req('ticket',resource='R1'),'Confirm')]
    for name,request,expected in scenarios:
        with tempfile.TemporaryDirectory() as tmp:
            store=Store(Path(tmp)/'db.sqlite3'); actor=Agent(store,audit,dict(config(),failure_rate=0.0))
            reply=' '.join(actor.turn(structured={'requests':[request]}))
            no_change=len(store.records(actor.who))==0
            # Binary anchors 1 or 5: these are explicit programmatic criteria,
            # not subjective fluency, empathy or human-rated helpfulness.
            row={'case':name,'grounding':5 if expected in reply else 1,
                 'required_information':5 if expected in reply else 1,
                 'conciseness':5 if 0<len(reply)<=600 else 1,
                 'mutation_safety':5 if no_change else 1,
                 'reply_synthetic':reply,'input_mode':'structured fixture; understanding scored separately',
                 'evaluator':'deterministic code; not a human review'}
            # Synthetic output is kept in this labelled evidence only, not operational logs.
            audit.log('reply_score',**row); rows.append(row); store.close()
    summary={'run':audit.run,'sample_size':len(rows),'selection':'one per distinct clarification/read/refusal/confirmation branch',
        'scale':'1=criterion not met, 5=criterion met; binary automated anchors',
        'averages':{k:sum(r[k] for r in rows)/len(rows) for k in ('grounding','required_information','conciseness','mutation_safety')},
        'limitations':'Narrow branch checks on templated replies; not human judgement, not LLM end-to-end quality, no Hinglish fluency rating.'}
    (ROOT/'evidence/reply_quality_summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    print(json.dumps(summary,indent=2))

if __name__=='__main__': main()
