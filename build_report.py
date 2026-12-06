"""Build an honest ten-page draft plus genuine console appendices, stdlib only."""
import html
import json
import statistics
import textwrap
from collections import defaultdict
from pathlib import Path
from servicemate import ROOT, config

def read_rows(path):
    return [json.loads(s) for s in path.read_text().splitlines()] if path.exists() else []

def select_run(path):
    rows=read_rows(path)
    starts=[r for r in rows if r['event']=='experiment']
    if not starts: return [],None
    chosen=starts[-1]['run']
    return [r for r in rows if r['run']==chosen],chosen

def metrics(rows):
    cases=[r for r in rows if r['event']=='case_result']
    groups=defaultdict(list)
    for r in cases: groups[(r['model'],r['prompt'],r['temperature'])].append(r)
    lines=[]
    for key,items in sorted(groups.items()):
        exact=sum(r['exact'] for r in items)/len(items)
        raw=sum(r.get('raw_exact',False) for r in items)/len(items)
        actions=sum(r['actions_correct'] for r in items)/len(items)
        calls=[r for r in rows if r['event']=='llm_call' and (r['model'],r['prompt'],r['temperature'])==key and r['status']=='response']
        tokens=sum(r['input_tokens']+r['output_tokens'] for r in calls)/len(items)
        latency=statistics.median(r['latency_ms'] for r in items)
        lines.append('%s | %s | T=%s | n=%d | exact %.1f%% | actions %.1f%% | tokens/case %.1f | p50 %.0fms'%
                     (*key,len(items),100*exact,100*actions,tokens,latency))
        if any('raw_exact' in r for r in items): lines.append('  Raw exact %.1f%%; recovered exact %.1f%%; projection and explicit-slot grounding.'%(raw*100,exact*100))
    return lines

def paired(rows):
    groups=defaultdict(dict)
    for r in rows:
        if r['event']=='case_result' and r['pair']:
            groups[(r['model'],r['prompt'],r['temperature'],r['pair'])][r['language']]=r
    outputs=defaultdict(list)
    calls=[r for r in rows if r['event']=='llm_call' and r['status']=='response']
    for (model,prompt,temp,pair),langs in groups.items():
        if set(langs)!={'en','hi-en'}: continue
        vals={}
        for language,case in langs.items():
            vals[language]={'exact':case['exact'],'tokens':sum(r['input_tokens']+r['output_tokens'] for r in calls
                if r['model']==model and r['prompt']==prompt and r['temperature']==temp and r['case']==case['case'])}
        outputs[(model,prompt,temp)].append(vals)
    lines=[]
    for key,items in sorted(outputs.items()):
        en=sum(r['en']['exact'] for r in items)/len(items)
        hi=sum(r['hi-en']['exact'] for r in items)/len(items)
        ent=sum(r['en']['tokens'] for r in items)/len(items)
        hit=sum(r['hi-en']['tokens'] for r in items)/len(items)
        lines.append('%s T=%s; %d pairs: EN %.1f%% / %.1f tokens; Hinglish %.1f%% / %.1f tokens.'%
                     (key[0],key[2],len(items),en*100,ent,hi*100,hit))
    return lines

def pdf(path,pages):
    objects=[]
    def add(value): objects.append(value); return len(objects)
    add(b'<< /Type /Catalog /Pages 2 0 R >>')
    add(b'')
    font=add(b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>')
    pageids=[]
    for index,(title,lines) in enumerate(pages,1):
        content=['BT /F1 9 Tf 42 806 Td (ServiceMate | Group 109 | V02 | DRAFT - pending team verification) Tj ET',
                 'BT /F1 14 Tf 42 780 Td ('+escape(title)+') Tj ET']
        y=754
        if title.startswith('Appendix B.'):
            # Native PDF vector drawing, no screenshot or font-cache dependency.
            def box(x,y,w,h,labels):
                content.append('0.16 0.35 0.58 RG 1.2 w %d %d %d %d re S'%(x,y,w,h))
                for n,label in enumerate(labels):
                    content.append('BT /F1 9 Tf %d %d Td (%s) Tj ET'%(x+8,y+h-18-14*n,escape(label)))
            box(40,650,140,65,['sm.cli.main()','English / Hinglish','synthetic user input'])
            box(220,650,165,65,['sm.agent.Agent.turn()','language.confirmation()','saved pending action'])
            box(425,650,135,65,['sm.nlu.Model.extract()','local Ollama','JSON -> checks'])
            box(220,490,165,80,['Agent.run_queue()','Agent.call()','validated allowlist','confirmed mutation'])
            box(425,475,135,110,['sm.storage.Store','+ sm.memory mixin','resources, receipts','states, facts, events','account/person scope'])
            box(40,490,140,80,['Audit.log() -> JSONL','counts, timing, tokens','no raw personal facts','separate evidence files'])
            for x1,y1,x2,y2 in [(180,682,220,682),(385,682,425,682),(303,650,303,570),(385,530,425,530),(220,530,180,530)]:
                content.append('%d %d m %d %d l S'%(x1,y1,x2,y2))
                dx=5 if x2>x1 else -5 if x2<x1 else 0
                if dx: content.append('%d %d m %d %d l %d %d l S'%(x2-dx,y2-3,x2,y2,x2-dx,y2+3))
                else: content.append('%d %d m %d %d l %d %d l S'%(x2-3,y2+5,x2,y2,x2+3,y2+5))
            content+=['BT /F1 10 Tf 42 425 Td (Figure 1. Implementation in sm/; servicemate.py is the CLI/public facade.) Tj ET',
                      'BT /F1 10 Tf 42 405 Td (Model understanding; deterministic reactive planning; database-backed consent and memory.) Tj ET']
        for line in lines:
            content.append('BT /F1 10 Tf 42 %d Td (%s) Tj ET'%(y,escape(line))); y-=13
        content.append('BT /F1 9 Tf 42 27 Td (Page %d of %d | Main report: pages 1-10; appendices follow.) Tj ET'%(index,len(pages)))
        stream='\n'.join(content).encode('latin-1','replace')
        cid=add(b'<< /Length '+str(len(stream)).encode()+b' >>\nstream\n'+stream+b'\nendstream')
        pid=add(('<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 %d 0 R >> >> /Contents %d 0 R >>'%(font,cid)).encode())
        pageids.append(pid)
    objects[1]=('<< /Type /Pages /Kids ['+' '.join('%d 0 R'%i for i in pageids)+'] /Count %d >>'%len(pageids)).encode()
    data=bytearray(b'%PDF-1.4\n%\xe2\xe3\xcf\xd3\n'); offsets=[0]
    for i,obj in enumerate(objects,1):
        offsets.append(len(data)); data+=('%d 0 obj\n'%i).encode()+obj+b'\nendobj\n'
    xref=len(data); data+=('xref\n0 %d\n0000000000 65535 f \n'%(len(objects)+1)).encode()
    for offset in offsets[1:]: data+=('%010d 00000 n \n'%offset).encode()
    data+=('trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n'%(len(objects)+1,xref)).encode()
    path.write_bytes(data)

def escape(value):
    return value.encode('latin-1','replace').decode('latin-1').replace('\\','\\\\').replace('(','\\(').replace(')','\\)')

def wrap(paragraphs):
    output=[]
    for para in paragraphs:
        output.extend(textwrap.wrap(para,width=102,break_long_words=True) or ['']); output.append('')
    if len(output)>54: raise ValueError('Main-page content exceeds page budget; edit instead of truncating.')
    return output

def main():
    team=json.loads((ROOT/'team.json').read_text()); cfg=config()
    checks=json.loads((ROOT/'evidence/checks_summary.json').read_text())
    current,run=select_run(ROOT/'evidence/compact_development/calls.jsonl')
    if list((ROOT/'evidence/modular_final').glob('summary-*.json')):
        current,run=select_run(ROOT/'evidence/modular_final/calls.jsonl')
    validation,validation_run=select_run(ROOT/'evidence/compact_validation/calls.jsonl')
    initial,initial_run=select_run(ROOT/'evidence/llm_v02/calls.jsonl')
    chart=metrics(current) or ['Model comparison pending: no current completed cases recorded.']
    pairlines=paired(current) or ['Paired language results pending.']
    def optional(path):
        file=ROOT/path
        return json.loads(file.read_text()) if file.exists() else None
    routing=optional('evidence/routing_summary.json')
    memory=optional('evidence/memory_summary.json')
    monthly=optional('evidence/monthly_estimate.json')
    quality=optional('evidence/reply_quality_summary.json')
    def hard_line(category):
        subset=[r for r in current if r['event']=='case_result' and r['model']=='llama3.2:latest' and r['category']==category]
        return '%s %d/%d exact'%(category,sum(r['exact'] for r in subset),len(subset))
    members=[r['name']+' | '+r['bits_id'] for r in team['members']]
    pages=[]
    def page(title,paras): pages.append((title,wrap(paras)))
    page('1. ServiceMate: office facilities desk',[
        'AIMLCZG521 Conversational AI, Assignment 1 | Group 109 | V02. PRELIMINARY LOCAL REPORT. Not yet a final LMS submission.',
        'Team leader: BHASKARA VENKATESH (2025aa05181). Team members:']+members+[
        'Allocation: Section 5.3 directly maps group 109 -> V02 -> Office facilities desk -> challenge 2 (mixed-language customers). All four IDs are listed above. The requested ID-based calculation formula is absent from the supplied document; faculty clarification remains pending. No formula has been invented.',
        'Repository: '+str(team['repository_url'] or 'PENDING - GitHub profile supplied, specific repository not supplied.'),
        'Microsoft Stream video: '+str(team['stream_video_url'] or 'PENDING - team recording and faculty access required.'),
        'Users are synthetic employees requesting rooms and facilities support. Three main capabilities: check room slots, create/cancel owned bookings, and raise maintenance tickets. The assistant must never mutate without consent, expose another actor\'s data, invent missing slots or claim an unsuccessful tool action succeeded.',
        'Local behavioral checks: %d tests, %d failures, %d errors; run %s. These are code-level tests, not natural-language accuracy.'%(checks['tests_run'],checks['failures'],checks['errors'],checks['run'])])
    page('2. Architecture and orchestration',[
        'Figure 1 in Appendix B (and architecture.svg) labels actual components. Equivalent flow:',
        'CLI main() -> Agent.turn() -> Model.extract() -> project_unused() -> validate()',
        'Agent.run_queue() -> Agent.call() -> Store.available()/mutate() -> SQLite',
        'SQLite: resources | records | receipts | events | states | facts. Audit.log() emits metadata-only JSONL. language.confirmation() routes exact English/Hinglish approvals without an LLM.',
        'The LLM handles request understanding. A bounded reactive controller plans and executes allowlisted tool calls, observes results and adapts by checking an alternative resource when a slot is busy. This is a hybrid agent with deterministic planning, not unrestricted model-generated tool selection.',
        'Pattern choices: service-hours/rule lookup fits a deterministic workflow; multiple independent reads fit routing; booking fits a dependent workflow with a reactive alternative branch. An unconstrained agent was rejected because irreversible actions need predictable checks. A heavy agent framework was unnecessary for this small SQLite prototype.',
        'Lifecycle: understand produces checked JSON; plan chooses availability; act performs the read; observe changes the plan if busy; respond asks for confirmation or reports availability. Confirmed changes execute in a transaction. Deterministic stages use zero extra model tokens; extraction counts come from llm_call entries. See demo_console.txt for real tool output and comparison logs for genuine model counts.',
        'A fuller LLM-based replanner and more diverse dependent tasks remain possible extensions; the prototype does not claim to implement them.'])
    page('3. Prompting, schema and recovery',[
        'Retained prompts: zero_shot, few_shot, few_shot_v2 and compact_v3. The final revision uses compact JSON, complete JSON examples and explicit intent distinctions instead of eight mostly empty fields. Llama development exact accuracy rose from 67.5% (v2) to 97.5% (v3) on the same 40 cases; this is a development gain, not a held-out estimate.',
        'Compact output requires action and only relevant supplied slots. Code expands omitted fields to empty strings for the internal action/resource/date/time/record/key/value/scope schema. Missing values are never inferred. Type/calendar checks precede ownership, eligibility, hours and booking-date validation.',
        'Recovery: projection discards fields the action cannot consume. Grounding clears dates, IDs and values absent from the latest user message, so a guessed session date becomes a missing slot. Neither step invents values or transfers resource IDs to cancellation records. Invalid output receives one bounded repair call; continued failure produces a safe refusal.',
        'Raw compact output is expanded with empty omitted slots for scoring; raw and recovered scores stay distinct. Llama final hard subsets: '+hard_line('missing')+'; '+hard_line('multiple')+'. Extra asks fail exact match. The 24-case paraphrase set was frozen before compact extraction was tested, without per-case tuning on outcomes.',
        'Controlled prompting comparison (same full schema and recovery, evidence/final_local): Llama zero-shot 32.5% vs few_shot_v2 67.5%; Qwen 17.5% vs 27.5%. Compact_v3 then changes BOTH schema and examples; its further gain cannot be attributed to prompting alone.',
        'Development prompt-run UUID: '+str(initial_run)+'. Initial results are preserved, including failures. This was development on the fixed dataset, not a held-out test.',
        'Generation settings compared: temperature 0 and 0.5, seed 521, batch size 1, 400 generated-token limit, 8192-token context. Small sample sizes and single repeats do not justify strong statistical claims. Final Prayogshala repetitions remain required.'])
    page('4. Tools, safety and reactive baseline',[
        'Read tools: availability(resource,date,time), status(current actor), recall(current actor), rule(session date). Mutations: book(resource,date,time), cancel(record), ticket(resource), remember(key,value,scope), forget(key,scope). Application identity is supplied out of band, never by LLM output.',
        'Every mutation requires an exact yes/no confirmation for one displayed pending action. The pending operation ID is persisted. Database mutation, event and receipt share one transaction. A retried operation returns its committed receipt, covering a crash after commit but before response. A unique active resource/date/time index prevents double-booking.',
        'Baseline experiment: single_step requests consent without the initial availability read; react reads availability and checks R2 when R1 is busy. Both recheck eligibility/availability in the mutation transaction. Each free/busy scenario runs three times per pattern. See controller_experiments.jsonl baseline_result rows and controller_summary.json.',
        'Observed baseline results: all 12 runs reached the expected DB state (six per pattern). On busy slots react offered an observed R2 alternative in 3/3 trials; single_step did so in 0/3. The baseline has less read overhead on free slots. Neither claims failed booking success. Local timings are not production service-level estimates.',
        'Tested failures include transient transport faults, circuit-open after three consecutive faults, restricted resources, missing details, ownership refusal and a resource becoming busy between check and commit. Restart evidence includes actual new interpreter processes and the commit-before-response crash window.'])
    page('5. State, long-term memory and privacy',[
        'Conversation state is persisted outside the model by account/person/session: pending action, durable operation ID, remaining request queue and categorical history. No raw transcript is persisted. Categorical history is deliberately lossy: missing details currently require a complete repeated request.',
        'Consented semantic facts use account/owner/key as a unique key. Upsert replaces a changed value rather than appending contradictory facts. Lexical relevance then recency ranks retrieval; recency-only is compared in controller_experiments.jsonl retrieval_result rows. Sparse exact-match retrieval is transparent but weak for paraphrases.',
        'Episodic history stores verified service events and record references, not model claims. Privacy rules require consent before saving preferences, truthful recall, account/person isolation and exclusion of raw personal details from operational logs. Shared address/plan storage is explicit; private preference sharing is refused.',
        'Forget deletes the live fact and any pending/queued copies in relevant sessions. SQLite secure_delete is enabled. No raw fact values are copied into categorical history, audit logs or idempotency receipts. Tests inspect the complete database dump after a forget and a fresh reopen.',
        'Appendix A demonstrates three synthetic session dates, separate processes, quiet -> morning replacement, verified past booking recall and forgetting. These dates are simulated application dates. The demonstration file is labelled synthetic evidence and is never reingested as live memory.',
        'CLI actor arguments are a testing convenience, not authentication. A deployed service needs real authentication and role checks; this local prototype is not suitable for real personal data.'])
    page('6. Context, reproducibility and optimisation',[
        'The context limit is 8192 tokens; 400 are reserved for the reply and 256 for framing. The preflight UTF-8 byte bound is conservative for byte-based tokenizers, not a token measurement. Provider prompt_eval_count and eval_count are logged and checked separately. Oversized current input is rejected instead of silently truncated.',
        'Window keeps four categorical turns; ranked prioritises consented facts then up to eight turns. Context entries log retention/cuts. First-session model measurements: '+('; '.join('%s query %s: %s input / %s output tokens'%(r['strategy'],r['case'],r['input_tokens'],r['output_tokens']) for r in memory['rows']) if memory else 'pending')+'. These measure primary-intent extraction, not generated memory recall. See memory_calls.jsonl.',
        'The local experiment compares relevance retrieval against recency-only. Future evaluation should compare extractive session summaries and a bounded raw-window baseline, measuring downstream task success and actual provider tokens. Current categorical context loses slot detail and this is a known limitation.',
        'Optimisation: exact confirmations bypass the model. The 12-case comparison measured '+('model accuracy %.1f%% versus code %.1f%%; p50 %.2fms versus %.5fms; routed tokens zero.'%(100*routing['model_accuracy'],100*routing['routed_accuracy'],routing['baseline_p50_ms'],routing['routed_p50_ms']) if routing else 'pending results.')+' See routing_calls.jsonl. The deliberately naive model-classifier baseline demonstrates unnecessary inference overhead.',
        'Monthly scenario: '+('1000 turns/day x 30 days, 30%% confirmations. Measured tokens: before %.0f input / %.0f output, after %.0f / %.0f. Assume active/idle power 40W/10W, 8h/day, INR 8/kWh, compute INR 500/month: total INR %.2f before / %.2f after. These power/prices/workload assumptions are illustrative, not measured bills.'%(monthly['monthly_input_tokens_before'],monthly['monthly_output_tokens_before'],monthly['monthly_input_tokens_after'],monthly['monthly_output_tokens_after'],monthly['monthly_scenario_total_inr_before'],monthly['monthly_scenario_total_inr_after']) if monthly else 'pending; see monthly_estimate.py.'),
        'Reproducibility: fixed data hash, source/prompt hashes and current source snapshots, model metadata/quantization, batch size, seed, temperatures, token budgets, Python/SQLite versions and wall-time procedure are logged. All final runs need repetition on BITS Prayogshala with genuine verification screenshots.'])
    page('7. Model comparison: measured local development run',[
        'Development comparison run: '+str(run)+'. Metrics derive from case_result and llm_call rows, 40 cases per model. These measure extraction, not whole-conversation success.',
        'Strict exact accuracy includes every field and ask; tokens include retries; latency is end-to-end p50. Model metadata records size/quantization.']+chart+[
        'Separate validation run '+str(validation_run)+': 24 previously untested paraphrases, including 8 Hinglish.']+metrics(validation)+[
        'Local Ollama has no per-token API invoice, but that does not mean deployment is free. Hardware, electricity and hosting were not measured. Use cost.py only with explicit dated pricing assumptions for an API-priced scenario, or measure local power/time for an energy estimate.',
        'Choose Llama 3.2 + compact_v3 + temperature 0. Three development repeats yielded 97.5% at T=0 and 100% at T=0.5; retain T=0 conservatively, since only it was checked on separate paraphrases. More examples cost input tokens. Cache/loading and overlapping auxiliary runs confound latency. The small validation set is newly authored, not independently collected. Repeat on Prayogshala.'])
    page('8. V02 mixed-language challenge and extra improvement',[
        'Assigned challenge: at least 30% mixed-language test cases, compared with English versions on token cost and accuracy. The fixed extraction dataset has 40 cases: 12 Hinglish (30%), their 12 paired English equivalents and 16 additional hard/coverage cases.',
        'Code-level handling is in language.py: exact case-insensitive phrase routing recognises haan confirm karo / haan kar do and nahi mat karo / mat karo. The compound edge case haan but change the time does not approve a pending action. These routes avoid an LLM and preserve action-specific confirmation.',
        'Paired results use only the 12 matched pairs, not the unrelated English-only cases. Token totals include all retries per paired case.']+pairlines+[
        'An additional improvement expires pending confirmation when the session date changes. This prevents approval of a stale quote or availability assumption. The boundary test expects no mutation and a request to resubmit; that code-level check passes. This goes beyond the brief\'s basic confirmation requirement.',
        'Remaining challenge evaluation: repeat final runs on Prayogshala, inspect failure cases and add unseen Hinglish paraphrases. These development cases do not establish general multilingual robustness.'])
    page('9. Response quality, failures and lessons',[
        'Automated reply-quality review: '+('%d structured branch cases, binary anchors 1=criterion absent and 5=met; mean scores: '%quality['sample_size']+', '.join('%s %.1f'%(k,v) for k,v in quality['averages'].items()) if quality else 'pending')+'. Criteria: expected-grounding phrase, required information, <=600-character conciseness and no unconfirmed mutation. These narrow template checks are not human judgements or end-to-end language accuracy. See reply_quality.jsonl; additional human review is recommended.',
        'Observed model failures: unused scope fields spoiled raw full-slot exact match; some cancellation requests placed the booking ID in the wrong field; malformed/invalid outputs sometimes persisted after repair. The initial smoke and development logs retain these failures. Revised prompts define field use; safe projection clears irrelevant fields, while wrong or missing necessary IDs still trigger clarification.',
        'Controller failure analysis: a slot can become busy after the initial read. The commit transaction rechecks availability and refuses; tests prove there is no booking for the losing actor. An interrupted response after commit is recovered by the operation receipt, avoiding duplicate mutation.',
        'Lessons: passing structured tests does not imply language understanding; evaluate both separately. Strong safety may reduce completion when extraction is weak. More prompt examples can raise token use, and retry cost must be included. Byte estimates must never be labelled measured tokens.',
        'Next: held-out domain utterances, more dependent tasks, better slot carry-over, calibrated memory retrieval, production authentication, duration/capacity rules and repeated latency trials. Human response-quality scoring, final cost optimisation measurement and deployment verification remain open.'])
    page('10. Contribution matrix, disclosure and references',[
        'Actual ownership, commit links, peer reviews and video timestamps are pending. The following rows identify team members only; AI-generated code must not be presented as completed individual student work.']+[
        r['bits_id']+' | '+r['name']+' | owned code/test/review: PENDING | commits: PENDING | video time: PENDING' for r in team['members']]+[
        'AI disclosure: OpenAI Codex generated substantial implementation, tests, benchmark harness, documentation and draft report content, and ran local checks. Team members must inspect, understand, reproduce and meaningfully contribute before claiming ownership. No student contribution, faculty access, Prayogshala result or video participation has been invented.',
        'References: supplied AIMLCZG521_Group_Assignment_1_RM.docx (requirements); https://docs.ollama.com/api/chat (inference/counts); https://docs.ollama.com/capabilities/structured-outputs (JSON schema); https://docs.python.org/3/library/sqlite3.html (storage); https://ollama.com/library/qwen2.5:0.5b (small-model card).',
        'Final readiness: add working GitHub and Stream links on page 1, uploader, authentic contribution evidence and Prayogshala screenshots; resolve the missing calculation formula and any deadline extension; complete remaining evaluation; review the report; tag assignment-1; copy that tagged repository with report.pdf into the correctly named ZIP.'])
    console=(ROOT/'evidence/demo_console.txt').read_text() if (ROOT/'evidence/demo_console.txt').exists() else 'Demo evidence pending.'
    appendix=[]
    for line in console.splitlines(): appendix.extend(textwrap.wrap(line,width=102) or [''])
    for start in range(0,len(appendix),52):
        pages.append(('Appendix A. Actual synthetic console evidence',appendix[start:start+52]))
    natural=ROOT/'evidence/natural_console.txt'
    if natural.exists():
        lines=[]
        for line in natural.read_text().splitlines(): lines.extend(textwrap.wrap(line,width=102) or [''])
        for start in range(0,len(lines),52):
            pages.append(('Appendix A2. Actual natural-language model-to-tool run',lines[start:start+52]))
    pages.append(('Appendix B. Architecture diagram',[]))
    reports=ROOT/'reports'; reports.mkdir(exist_ok=True)
    pdf(reports/'report_DRAFT.pdf',pages)
    (reports/'report_DRAFT.txt').write_text('\n\n'.join(title+'\n'+'\n'.join(lines) for title,lines in pages)+'\n')
    sections=[]
    for i,(title,lines) in enumerate(pages):
        diagram='<img src="../architecture.svg" style="width:100%" alt="Figure 1 architecture">' if i==1 else ''
        sections.append('<section><h2>'+html.escape(title)+'</h2>'+diagram+'<pre>'+html.escape('\n'.join(lines))+'</pre></section>')
    (reports/'report_DRAFT.html').write_text('<!doctype html><meta charset="utf-8"><title>ServiceMate V02 draft</title><style>body{font:14px system-ui;max-width:1000px;margin:2em auto;color:#172b4d}pre{white-space:pre-wrap;font:inherit}section{page-break-after:always;padding:1em}h2{color:#174777}@media print{body{margin:0}}</style>'+'\n'.join(sections))
    print(json.dumps({'pdf':str(reports/'report_DRAFT.pdf'),'main_pages':10,'appendix_pages':len(pages)-10,'status':'DRAFT; open evidence explicitly marked'},indent=2))

if __name__=='__main__': main()
