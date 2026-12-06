"""Real model classifier versus exact code routing on the same confirmation set."""
import json
import statistics
import time
from servicemate import ROOT, Audit, Model, config
from language import confirmation

CASES=[('yes',True),('no',False),('confirm',True),('decline',False),
       ('haan',True),('nahi',False),('haan confirm karo',True),('nahi mat karo',False),
       ('haan but change the time',None),('yes but use R2',None),
       ('What is the fee?',None),('haan kar do',True)]

def main():
    audit=Audit(ROOT/'evidence/routing_calls.jsonl'); cfg=config(); model=Model(cfg,audit)
    rows=[]
    schema={'type':'object','properties':{'decision':{'type':'string','enum':['yes','no','other']}},'required':['decision'],'additionalProperties':False}
    for i,(text,expected) in enumerate(CASES,1):
        label='yes' if expected is True else 'no' if expected is False else None
        started=time.perf_counter(); result=None; error=None
        try:
            response=model.post('/api/chat',{'model':model.name,'stream':False,'format':schema,
                'messages':[{'role':'system','content':'Classify approval of the EXACT pending action. yes=explicit unconditional approval; no=explicit decline; other=question, modification or uncertain. Hinglish haan=yes, nahi=no. Output JSON decision only.'},
                            {'role':'user','content':text}],
                'options':{'temperature':0,'seed':cfg['seed'],'num_ctx':2048,'num_predict':40}})
            inp,out=response.get('prompt_eval_count'),response.get('eval_count')
            decision=json.loads(response['message']['content'])['decision']
            result=decision if decision!='other' else None
            status='response'
        except Exception as exc:
            error=type(exc).__name__; inp=out=None; status='error'
        elapsed=(time.perf_counter()-started)*1000
        audit.log('llm_call',case='C%02d'%i,model=model.name,stage='confirmation_classifier',status=status,
                  input_tokens=inp,output_tokens=out,latency_ms=round(elapsed,3),error_type=error)
        start=time.perf_counter(); routed=confirmation(text); routed_ms=(time.perf_counter()-start)*1000
        row={'case':'C%02d'%i,'model_correct':result==label,'routed_correct':routed==label,
             'baseline_ms':round(elapsed,3),'routed_ms':round(routed_ms,5),
             'baseline_input_tokens':inp,'baseline_output_tokens':out,'routed_tokens':0}
        audit.log('routing_result',**row); rows.append(row)
        print(row,flush=True)
    summary={'run':audit.run,'model':model.name,'cases':len(rows),'model_accuracy':sum(r['model_correct'] for r in rows)/len(rows),
        'routed_accuracy':sum(r['routed_correct'] for r in rows)/len(rows),
        'baseline_p50_ms':statistics.median(r['baseline_ms'] for r in rows),
        'routed_p50_ms':statistics.median(r['routed_ms'] for r in rows),
        'baseline_mean_input_tokens':statistics.mean(r['baseline_input_tokens'] for r in rows if r['baseline_input_tokens'] is not None),
        'baseline_mean_output_tokens':statistics.mean(r['baseline_output_tokens'] for r in rows if r['baseline_output_tokens'] is not None),
        'limitations':'Naive model-based confirmation-classifier baseline; no model call is needed for exact approvals. Small synthetic set; ambiguous requests remain unapproved.'}
    (ROOT/'evidence/routing_summary.json').write_text(json.dumps(summary,indent=2)+'\n')

if __name__=='__main__': main()
