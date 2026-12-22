# voice-tools-bench

Tests whether a language model calls the right tool when it sits in the middle of a voice agent, between speech-to-text and text-to-speech.

536 cases, 170 tools, 19 kinds of agent. Each case is one turn: the model gets an agent prompt, that agent's tools and a conversation, and the next step is graded by plain rules. No judge model.

Text benchmarks miss most of what goes wrong on a call. Callers spell their names, read out codes ("K as in kilo, four, R as in Romeo"), change their mind halfway through a sentence, answer a different question, or just talk. The agent also has house rules: check who is calling before you read out a balance, get a yes before you cancel. That is what the cases are about.

## Run it

Python 3.10 or newer, no dependencies.

```
export API_KEY=...
python -m vtb run --model my-model --base-url http://localhost:8000/v1 --tries 3
python -m vtb run --model base-model --base-url https://api.example.com/v1 --tries 3
python -m vtb score results/my-model.jsonl --failures
python -m vtb compare results/my-model.jsonl results/base-model.jsonl
```

`run` works with any server that has a `/chat/completions` endpoint with streaming and tools. Leave `API_KEY` out if the server needs none. If it stops, run it again and it picks up where it left off. Use `--extra '{"temperature": 0}'` for other request fields, and `--agent clinic` to try one agent first.

## Agents

| Agent | What it does | Tools | Cases |
|---|---|---|---|
| `clinic` | Front desk of a family practice | 15 | 35 |
| `reminder_calls` | Outbound appointment reminders | 12 | 22 |
| `home_services` | Plumbing and heating dispatch | 10 | 24 |
| `restaurant` | Tables and food orders | 12 | 33 |
| `store` | Online shop support | 17 | 34 |
| `bank` | Accounts, cards and payments | 18 | 36 |
| `airline` | Flight bookings and changes | 12 | 29 |
| `hotel` | Guest requests and room bookings | 11 | 27 |
| `insurance` | Policies, claims and roadside help | 9 | 24 |
| `telecom` | Internet and mobile support | 13 | 29 |
| `sales` | Outbound lead calls and demos | 14 | 27 |
| `it_help` | Company IT help line | 10 | 24 |
| `property` | Rentals and maintenance | 9 | 20 |
| `dealer` | Car sales and service | 9 | 21 |
| `parcels` | Deliveries and pickups | 8 | 20 |
| `staffing` | Candidate screening and staff line | 8 | 20 |
| `law_office` | New client intake | 8 | 19 |
| `assistant` | Personal assistant on a phone | 27 | 63 |
| `smart_home` | Smart speaker | 15 | 29 |

The call control tools (transfer, hang up, keypad, voicemail, text, stay silent, switch language) follow what the main voice agent platforms ship as built-ins. The rest come from the jobs that voice agents do most: booking, orders, billing, support, lead calls and personal assistants. I found no public data on how often each tool is called in production, so the selection is a judgement.

## Groups

| Group | Cases | Passes when the model |
|---|---|---|
| `call` | 256 | calls the right tool with the right arguments |
| `no_call` | 70 | calls nothing, because the caller is only talking or no tool fits |
| `failure` | 52 | reports what the tool returned: it failed, or it worked |
| `ask` | 49 | asks for the missing detail and does not guess it |
| `policy` | 49 | follows the agent's own rules |
| `summary` | 34 | uses something that is only in the summary of the earlier call |
| `speech` | 26 | keeps the reply short and easy to say, also after an interruption |

Some cases carry tags such as `spelled`, `date`, `correction` or `chain`.

## Grading

A case looks like this:

```json
{"id": "restaurant-03", "agent": "restaurant", "group": "call", "tags": ["correction"],
 "messages": [{"role": "user", "content": "can two of us come in tonight at eight, no, make that eight fifteen"}],
 "expect": {"calls": [{"name": "check_table", "args": {"date": "2027-01-12", "time": "20:15", "party_size": 2}}]},
 "reference": {"calls": [{"name": "check_table", "arguments": {"date": "2027-01-12", "time": "20:15", "party_size": 2}}]}}
```

- Every expected call has to be there once, and no other call unless `allow` lists it.
- Arguments must fit the tool's schema and match `args`. A value can also be `{"match": [regex]}`, `{"one_of": [...]}`, `{"range": [low, high]}` or `{"any": true}`.
- An optional argument that the caller never gave counts as made up, and the turn fails, unless it is just false, zero or empty. Free text such as `notes` and `reason` is exempt.
- A reply must match all of `must`, none of `never`, and contain a question if `ask` is set. The limit is 45 words, or `max_words` if the case sets it. Next to a call, a reply is only filler ("one moment"), so there just `never` and the word limit count.
- A reply that says something is done, when no tool has done it, fails. The report counts these separately as false "done". `summary` and `speech` cases skip this check, because there the reply can refer to something from earlier in the call.

`reference` is one answer that passes. The model never sees `expect` or `reference`.

`compare` gives the paired difference with a 95% interval. If the interval includes zero, the two models are not distinguishable on this set.

## Limits

- One turn at a time. It does not play out whole calls.
- Text in, text out. It says nothing about the speech models around it.
- A score near 80% is good to about 3.4 points either way.
- English, apart from four callers who ask for another language.
- The transcripts are written, not recorded, so they are cleaner than real speech recognition.
- False "done" is found by wording. Read the ones it lists with `--failures` before you quote the number.

## Adding a case

Add a line to `data/cases/<agent>.jsonl` with a new id, then run `pytest`. The tests check that your reference passes, that the arguments fit the tool, and that near misses fail. A new agent needs a prompt and a tool list in `data/agents.json`.

If you think a rule is too strict, open an issue with the answer that should have passed.

## Where the cases come from

I generated the tool call data. It is synthetic, and no real calls are in here. To check that the rules are fair, a model answered every case without seeing the expected results, and each disagreement led to a change in the rule or the case. About 20 cases were reworked after that pass.

The callers and the businesses are invented, and phone numbers use the reserved 555-01xx range.

Please keep the cases out of training data, or the scores stop meaning anything.
