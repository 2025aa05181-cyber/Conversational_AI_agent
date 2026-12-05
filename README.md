# ServiceMate — Group 109, V02

Conversational AI (AIMLCZG521), Assignment 1. Office facilities desk with mixed English/Hinglish requests.

This is a working local project and evidence package. The report remains a draft until the team completes Prayogshala verification, contribution evidence, repository access/tag and the Microsoft Stream video. No student contributions or faculty access are claimed on anyone's behalf.

## Run

Use Python 3.9 or newer. Runtime and tests use only the standard library. Run these commands **inside this ServiceMate folder**, separate from any other repository.

```sh
python3 run_checks.py
python3 demo.py
python3 experiments.py
python3 build_report.py
```

`demo.py` executes real database actions with structured input, using fresh interpreter processes on three dates. It does not call an LLM. `evidence/demo_console.txt` contains its synthetic console evidence.

For natural-language chat, install/start Ollama separately, and make the two named models available:

```sh
ollama pull llama3.2:latest
ollama pull qwen2.5:0.5b
python3 servicemate.py --date 2027-01-05
```

Try `Book R1 on 2027-01-06 at 10:00`, then `haan confirm karo`. Try `Meri bookings dikhao`, `Remember my preference is quiet`, and `What do you remember about me?`. The extractor may make errors; missing/invalid fields trigger clarification and failed tools never produce a success message. The recorded benchmark describes these limitations.

Use `/quit` to leave. Relaunch with the same account/person/session/database to resume a pending change on the same date. For later sessions change `--session S2 --date 2027-01-06`. The default runtime database is persistent; use a different `--db` path for a clean experiment. The supplied future dates are synthetic session dates, not dates on which this work was actually performed.

## Reproduce model experiments

```sh
python3 evaluate.py --models llama3.2:latest qwen2.5:0.5b --prompts zero_shot compact_v3 --temperatures 0 0.5 --repeats 3 --output evidence/final
```

This makes 960 case evaluations plus any bounded repair calls. Use `--limit 2 --repeats 1` for a smoke check. There are 40 fixed extraction cases, including 12 Hinglish cases (30%) with paired English versions. `data/dataset.sha256` identifies the dataset. These are development benchmarks, not an independent held-out assessment. Keep final data fixed and add a held-out set before making generalisation claims.

The harness records every actual model call, retries, provider-reported input/output tokens, elapsed wall time, generation settings, model metadata and per-case metrics. It preserves source/prompt snapshots for current runs. Append-only logs are never silently overwritten; reports select a run UUID so repeated runs are not accidentally pooled. Cold model loading can affect first-call latency. Increase repeats for latency conclusions.

Older development results remain as failure evidence. Their source fingerprints are logged; full source snapshots were added after the earliest runs. Current results: `evidence/compact_development` (40 cases/model), `evidence/compact_validation` (24 new paraphrases/model), and `evidence/compact_repeats` (Llama, three repetitions at two temperatures). Llama achieved 97.5% development and 91.7% separate validation full-request accuracy at temperature 0; these are extraction metrics after safe validation/recovery, not whole-conversation success. See `TEST_PLAN.txt`.

```sh
python3 evaluate.py --models llama3.2:latest qwen2.5:0.5b --prompts compact_v3 --temperatures 0 --dataset data/validation_cases.json --output evidence/validation_repeat
python3 demo_natural.py
python3 bench_memory.py
python3 bench_routing.py
python3 review_replies.py
python3 monthly_estimate.py
```

`demo_natural.py` is a genuine English/Hinglish model-to-tool conversation, with fresh processes, consent, changed memory and forgetting. Its synthetic transcript is in `evidence/natural_console.txt`. Monthly costing is an illustrative local-power scenario with explicitly assumed workload/power/prices and measured token/latency inputs, not a measured electricity bill.

## Design

- `servicemate.py`: small CLI/public facade. Implementation is split for component ownership: `sm/nlu.py` and `sm/contracts.py` (understanding), `sm/agent.py`, `sm/storage.py`, `sm/cli.py` (actions), `sm/memory.py` (state/privacy), `sm/audit.py` (evaluation logging).
- `language.py`: exact English/Hinglish confirmation routing. Compound messages never count as consent.
- `prompts/`: retained prompt versions, including `compact_v3.txt`. The final model schema requires only action and supplied slots; code expands omitted fields without guessing values.
- `tests/test_understanding.py`, `tests/test_actions.py`, `tests/test_memory.py`, `tests/test_integration.py`: component suites; `test_system.py` retains one-command compatibility. Model-repair unit tests explicitly mock transport; their temporary logs are not LLM experiment evidence.
- `experiments.py`: reactive controller versus one-step baseline; context retention and retrieval comparisons.
- `architecture.svg`: diagram labelled with actual classes/functions.
- `build_report.py`: creates the draft PDF/HTML from logs and team configuration.
- `validate_submission.py`: lists outstanding evidence; refuses to call an incomplete package ready.

The model understands requests; code controls execution. The reactive loop checks availability, observes results, checks an alternative when needed, and waits for exact consent before mutation. The simpler baseline asks for consent without the initial availability read. Both recheck within the atomic transaction, so even the baseline cannot double-book. No agent framework or hidden chain-of-thought is used. Planning and templated responses incur zero extra model tokens; model token counts belong to extraction calls, not invented internal steps.

Synthetic rules: resources R1/R2 are eligible; R3 is restricted; hours 09:00–17:59; new bookings cannot be in the past; no simultaneous active bookings for the same resource/date/time. Cancellation requires an active owned record. Tickets require a known resource. A room booking represents one synthetic slot, not an arbitrary duration interval. Production authentication, variable durations, capacity and time-zone scheduling are outside this prototype.

## State, memory and privacy

Use synthetic IDs only. CLI actor selection is a test harness, **not authentication**. Actor identity is injected by the application, never accepted from model output. Records and private facts are filtered by account/person; explicitly shared address/plan facts are account-scoped. Personal preferences cannot be shared. SQLite uses bound SQL parameters, atomic mutation/receipt transactions, a slot uniqueness index and secure deletion. Pending confirmation binds an operation ID to the displayed action and expires when the session date changes.

No raw transcripts are stored. Categorical short-term history is intentionally lossy; a missing-slot request currently asks the user to repeat a complete request. Consented facts are upserted and retrieved by lexical relevance/recency. Forget deletes facts and pending/queued copies across relevant sessions; old preference values are absent from the database dump after deletion. Source test fixtures and explicitly synthetic demonstration artifacts are evidence, not live customer memory.

Operational JSONL logs contain categories, counts, timing and outcomes, not raw prompts/replies or personal fact values. This trades off forensic detail for privacy. Case IDs and fixed synthetic data allow scoring without retaining raw model replies. `project_unused` only clears irrelevant fields; it never moves an ID into a missing field or invents a slot. Raw and recovered exact-match results are reported separately in current runs.

The context assembler uses a conservative UTF-8 byte bound plus a framing/reply reserve; this is **not** called a measured token count. Provider token counts are checked separately. Window strategy keeps four categorical turns; ranked strategy prioritises consented facts then eight turns. The final V02 budget is 8,192 tokens with 400 reserved for output; small-window code is an additional tested capability, not the assigned challenge.

## Finish the submission

See `REMAINING.txt`. Fill `team.json` with actual repository/video links and genuine contribution evidence. Four student IDs came from the user-provided email prefixes. Group 109 maps directly to V02 in Section 5.3. The attachment demands an ID-based variant calculation but provides no formula; obtain clarification rather than inventing one.

See `CONTRIBUTION_GUIDE.txt` and `contribution_plan.json` for proposed file ownership, per-person tests, cross-review, PR workflow and equal video time. Roles are proposals; no student contributions or commit authorship have been assigned as completed. Each person should develop and commit their own reviewed component from their own account.

Record a 12–20 minute Microsoft Stream demo with all four members, equal time and faculty access. Develop/test on BITS Prayogshala and add genuine screenshots. Create a new GitHub repository for this project, give faculty access, retain each person's authentic commits, and create `assignment-1` only after final checks. Nothing in this project creates or modifies a Git repository automatically.

Once the repository is complete:

```sh
python3 validate_submission.py
```

The final required ZIP name is `<UPLOADER_BITS_ID>_V02_MP1.zip`. The uploader is still unconfirmed. `ServiceMate_V02_WORKING_DRAFT.zip` is a transport/review archive, not the final LMS submission.

## Sources and AI assistance

- Supplied assignment: `AIMLCZG521_Group_Assignment_1_RM.docx` (primary requirements).
- [Ollama chat API](https://docs.ollama.com/api/chat): local inference and reported token usage.
- [Ollama structured outputs](https://docs.ollama.com/capabilities/structured-outputs): schema-constrained output, followed by independent application validation.
- [Python SQLite documentation](https://docs.python.org/3/library/sqlite3.html): transactional persistent storage.
- [Qwen 0.5B model card](https://ollama.com/library/qwen2.5:0.5b): small-model comparison candidate; installed quantization is recorded by the adapter.

Meaningful AI assistance: OpenAI Codex generated substantial implementation, test, evaluation and documentation drafts and executed local checks. Team members must review, understand, reproduce and improve this work before claiming contributions. No student ownership, code review, commit, Prayogshala run, video participation or faculty access has been fabricated.
