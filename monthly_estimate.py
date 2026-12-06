"""Illustrative LOCAL cost scenario using measured tokens/latencies, not a bill."""
import json
import statistics
from servicemate import ROOT
from build_report import select_run

def main():
    rows,run=select_run(ROOT/'evidence/compact_development/calls.jsonl')
    selected=[r for r in rows if r['event']=='case_result' and r['model']=='llama3.2:latest' and r['prompt']=='compact_v3' and r['temperature']==0]
    calls=[r for r in rows if r['event']=='llm_call' and r['model']=='llama3.2:latest' and r['prompt']=='compact_v3' and r['temperature']==0 and r.get('status')=='response']
    route=json.loads((ROOT/'evidence/routing_summary.json').read_text())
    if len(selected)!=40: raise SystemExit('Wait for all 40 selected cases before estimating.')
    # Assumptions: modest shared office desk, 1000 turns/day, 30 days, 30%
    # confirmations; energy price/power values are NOT externally sourced facts.
    monthly=1000*30; extract_fraction=0.7; confirmation_fraction=0.3
    inp=sum(r['input_tokens'] for r in calls)/40; out=sum(r['output_tokens'] for r in calls)/40
    extraction_ms=statistics.mean(r['latency_ms'] for r in selected)
    before_ms=monthly*(extract_fraction*extraction_ms+confirmation_fraction*route['baseline_p50_ms'])
    after_ms=monthly*(extract_fraction*extraction_ms+confirmation_fraction*route['routed_p50_ms'])
    # Baseline classifier latency uses median while extraction uses mean; state
    # that approximation explicitly, rather than implying high precision.
    def energy(milliseconds):
        active_hours=milliseconds/3.6e6
        return ((active_hours*40/1000)+(max(0,8*30-active_hours)*10/1000))*8
    result={'kind':'ILLUSTRATIVE local deployment estimate; assumed power/prices, NOT a measured bill',
        'model':'llama3.2:latest','run':run,'daily_turns_assumed':1000,'days_assumed':30,
        'why_workload':'Small facilities desk serving an assumed 2000 employees, 0.5 assistant turns/employee/day.',
        'confirmation_fraction_assumed':0.3,'measured_input_tokens_per_extraction_case_including_retries':inp,
        'measured_output_tokens_per_extraction_case_including_retries':out,
        'monthly_input_tokens_before':monthly*(extract_fraction*inp+confirmation_fraction*route['baseline_mean_input_tokens']),
        'monthly_output_tokens_before':monthly*(extract_fraction*out+confirmation_fraction*route['baseline_mean_output_tokens']),
        'monthly_input_tokens_after':monthly*extract_fraction*inp,'monthly_output_tokens_after':monthly*extract_fraction*out,
        'currency':'INR','active_power_watts_ASSUMED':40,'idle_power_watts_ASSUMED':10,
        'service_hours_per_day_ASSUMED':8,'electricity_inr_per_kwh_ASSUMED':8,
        'fixed_monthly_compute_allocation_inr_ASSUMED':500,
        'monthly_energy_inr_before':round(energy(before_ms),2),'monthly_energy_inr_after':round(energy(after_ms),2),
        'monthly_scenario_total_inr_before':round(500+energy(before_ms),2),
        'monthly_scenario_total_inr_after':round(500+energy(after_ms),2),
        'limitations':'Local API token invoice is absent. Power, electricity tariff, allocation, service hours and workload mix are illustrative assumptions. Mean extraction latency and median classifier latency approximate serial utilisation; no queueing, peak concurrency, network or maintenance cost. Measure these on Prayogshala before a final deployment estimate.'}
    (ROOT/'evidence/monthly_estimate.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))

if __name__=='__main__': main()
