"""Token-based deployment scenario, not a claim about provider prices.

Supply your own dated, cited price assumptions. Local Ollama has no API token
invoice; hardware, power and hosting costs need separate measurements.
"""
import argparse
import json
from pathlib import Path

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--log',required=True)
    p.add_argument('--run',required=True)
    p.add_argument('--daily-turns',type=int,required=True)
    p.add_argument('--input-per-million',type=float,required=True)
    p.add_argument('--output-per-million',type=float,required=True)
    p.add_argument('--currency',required=True)
    p.add_argument('--pricing-source',required=True)
    p.add_argument('--route-fraction',type=float,default=0.2)
    args=p.parse_args()
    if not 0<=args.route_fraction<=1: raise SystemExit('route-fraction must be 0..1')
    rows=[json.loads(s) for s in Path(args.log).read_text().splitlines()]
    calls=[r for r in rows if r.get('run')==args.run and r['event']=='llm_call' and r.get('status')=='response']
    if not calls: raise SystemExit('No measured LLM calls for requested run')
    # Require one model/prompt/temperature; do not blend incomparable experiments.
    keys={(r['model'],r['prompt'],r['temperature']) for r in calls}
    if len(keys)!=1: raise SystemExit('Select a run with one model/prompt/temperature before costing.')
    cases={r.get('case') for r in calls}
    inp=sum(r['input_tokens'] for r in calls)/max(1,len(cases))
    out=sum(r['output_tokens'] for r in calls)/max(1,len(cases))
    monthly=args.daily_turns*30*(inp*args.input_per_million+out*args.output_per_million)/1e6
    print(json.dumps({'kind':'API-priced scenario based on measured tokens; NOT an Ollama invoice',
        'measured_input_tokens_per_case_including_retries':inp,'measured_output_tokens_per_case_including_retries':out,
        'daily_turns_assumption':args.daily_turns,'days_assumption':30,'currency':args.currency,
        'pricing_source_supplied_by_user':args.pricing_source,'monthly_before':monthly,
        'route_fraction_assumption_NOT_measured':args.route_fraction,
        'monthly_after_assumed_deterministic_routing':monthly*(1-args.route_fraction),
        'limitations':'Requires measured production routing mix for a final estimate; local hardware/power/hosting excluded.'},indent=2))
