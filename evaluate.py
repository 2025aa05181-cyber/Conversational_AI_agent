"""Real Ollama evaluation. No canned/fake LLM responses or implicit auto-downloads."""
import argparse
import hashlib
import json
import platform
import statistics
import time
from pathlib import Path
from servicemate import Audit, Model, ROOT, config, expand_compact, source_digest

def canonical(data):
    # Empty scope and private scope mean the same for personal memory.
    result=expand_compact(json.loads(json.dumps(data)))
    for r in result['requests']:
        if r['action'] in ('remember','forget') and not r['scope']:
            r['scope']='private'
    return result

def summary(rows):
    groups={}
    for row in rows:
        key='|'.join(str(row[x]) for x in ('model','prompt','temperature','category','language'))
        groups.setdefault(key,[]).append(row)
    return {key:{'n':len(items),'exact_accuracy':sum(x['exact'] for x in items)/len(items),
        'action_accuracy':sum(x['actions_correct'] for x in items)/len(items),
        'slot_accuracy':sum(x['correct_slots'] for x in items)/max(1,sum(x['total_slots'] for x in items)),
        'p50_latency_ms':statistics.median(x['latency_ms'] for x in items)} for key,items in groups.items()}

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--models',nargs='+')
    p.add_argument('--prompts',nargs='+',default=['zero_shot','compact_v3'],choices=['zero_shot','few_shot','few_shot_v2','compact_v3'])
    p.add_argument('--temperatures',nargs='+',type=float,default=[0.0,0.5])
    p.add_argument('--repeats',type=int,default=1)
    p.add_argument('--limit',type=int,default=0,help='Smoke only; 0 means full dataset')
    p.add_argument('--output',default='evidence/llm')
    p.add_argument('--dataset',default='data/extraction_cases.json')
    args=p.parse_args()
    cfg=config(); models=args.models or cfg['models']
    dataset=ROOT/args.dataset; cases=json.loads(dataset.read_text())
    if args.limit: cases=cases[:args.limit]
    out=Path(args.output); out.mkdir(parents=True,exist_ok=True)
    audit=Audit(out/'calls.jsonl')
    snapshot=out/'sources'; snapshot.mkdir(exist_ok=True)
    for source in [ROOT/'servicemate.py',ROOT/'language.py',ROOT/'evaluate.py',*sorted((ROOT/'sm').glob('*.py')),*sorted((ROOT/'prompts').glob('*.txt'))]:
        digest=hashlib.sha256(source.read_bytes()).hexdigest()
        target=snapshot/(digest+'_'+source.name)
        if not target.exists(): target.write_bytes(source.read_bytes())
    fingerprint=hashlib.sha256(dataset.read_bytes()).hexdigest()
    audit.log('experiment',python=platform.python_version(),dataset_sha256=fingerprint,
        models=models,prompts=args.prompts,temperatures=args.temperatures,repeats=args.repeats,
        batch_size=1,case_count=len(cases),smoke_only=bool(args.limit),config=cfg,
        code_sha256=source_digest(),
        prompt_sha256={n:hashlib.sha256((ROOT/'prompts'/(n+'.txt')).read_bytes()).hexdigest() for n in args.prompts})
    rows=[]
    for name in models:
        model=Model(cfg,audit,name)
        try:
            model.metadata()
        except Exception as exc:
            audit.log('experiment_blocked',model=name,error_type=type(exc).__name__)
            print('Model unavailable:',name,'(start Ollama/install this model).',flush=True)
            continue
        for prompt in args.prompts:
            for temperature in args.temperatures:
                model.cfg=dict(cfg,temperature=temperature)
                for repeat in range(args.repeats):
                    for case in cases:
                        model.last_raw=None
                        start=time.perf_counter(); prediction=None; error=None
                        try:
                            prediction=model.extract('Session date 2027-01-05; domain office; User: '+case['text'],prompt=prompt,case=case['id'])
                        except Exception as exc:
                            error=type(exc).__name__
                        expected=canonical(case['expected'])
                        try:
                            raw_exact=canonical(model.last_raw)==expected
                        except (AttributeError,ValueError,KeyError,TypeError): raw_exact=False
                        predicted=canonical(prediction) if prediction else {'requests':[]}
                        ea=[r['action'] for r in expected['requests']]; pa=[r['action'] for r in predicted['requests']]
                        total=sum(len(r) for r in expected['requests'])
                        correct=sum(v==predicted['requests'][i].get(k) for i,r in enumerate(expected['requests'])
                            if i<len(predicted['requests']) for k,v in r.items())
                        mismatch_fields=sorted({k for i,r in enumerate(expected['requests'])
                            for k,v in r.items() if i>=len(predicted['requests']) or v!=predicted['requests'][i].get(k)})
                        row={'case':case['id'],'pair':case['pair'],'model':name,'prompt':prompt,'temperature':temperature,
                            'repeat':repeat,'category':case['category'],'language':case['language'],
                            'exact':predicted==expected,'raw_exact':raw_exact,'actions_correct':ea==pa,'correct_slots':correct,'total_slots':total,
                            'latency_ms':round((time.perf_counter()-start)*1000,3),'error':error,'mismatch_fields':mismatch_fields}
                        audit.log('case_result',**row); rows.append(row)
                        print(name,prompt,temperature,repeat,case['id'],'PASS' if row['exact'] else 'FAIL',flush=True)
    result={'run':audit.run,'dataset_sha256':fingerprint,'smoke_only':bool(args.limit),'cases_completed':len(rows),
            'models_completed':sorted(set(r['model'] for r in rows)),
            'two_model_requirement_met':len(set(r['model'] for r in rows))>=2 and not args.limit,
            'metrics':summary(rows)}
    (out/('summary-'+audit.run+'.json')).write_text(json.dumps(result,indent=2)+'\n')
    if not rows: raise SystemExit('No experiments completed; no results invented.')
