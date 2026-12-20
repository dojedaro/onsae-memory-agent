# Onsae · 온새

**An AI singer-songwriter who remembers a month of you, and talks differently as you get closer.** Onsae is fictional and is not connected to any real artist or company.

**[Watch the recorded month](https://dojedaro.github.io/onsae-memory-agent/)** (about 2 minutes, with sound)

![Onsae on day 30](docs/demo.png)

Chat characters usually forget you overnight, or remember by pasting every old message into the prompt. Onsae keeps short notes instead. Each note must quote the person's own words, can be corrected or deleted, and is shown on screen. Closeness, mood and speech level (존댓말 to 반말) follow fixed rules, and the song in the background grows from bare chords to a finished melody over the month.

## Does it work?

Eight invented people each chatted for six days over about six weeks (48 messages). A different model wrote them, with assigned topics, after the engine was frozen. Every setup then answered the same questions.

| | Onsae's notes | Full history pasted in | No memory |
|---|---|---|---|
| Recalls a fact, asked in different words | **24/24** | 24/24 | 0/24 |
| Uses the new value after a fact changed | **16/16** | 16/16 | 0/16 |
| Admits it was never told | **24/24** | 24/24 | 24/24 |
| Opens by asking about a recent event | **8/8** | 7/8 | 0/8 |
| Average prompt length, characters | **2,003** | 4,160 | 405 |

At this size the notes match full history; they do not beat it. The gain is half the text, plus facts you can see, fix and delete. With samples this small, 24/24 still allows a true rate as low as 86%.

### What failed first

| Problem | Before | After |
|---|---|---|
| Search matched words, so "what must I leave out of your lunch box?" missed "I can't stand cucumber" | 11/24 recalled | 24/24 on new people, after adding *cues* and showing 40 notes instead of 8 |
| The relationship stage changed nothing a blind reader could see | 70/128 named correctly (chance: 64) | 103/128 (73-86%), after each stage got concrete permissions |
| "Forget that" missed the note, or took others with it | 23/24 deleted, 4 with collateral | 24/24 deleted, 2 with collateral |

Cues are a few words stored with each note for the situations where it would matter. With all eight people's notes mixed into one notebook of 171, they put the right note in the top 40 for 28 of 30 questions, against 21 without them.

The stage test kept the speech level at 존댓말 in both arms, because 반말 would give the answer away. The pass rule was written before the first run.

## How one message is handled

1. **Remember.** One model call proposes notes to add, update or forget, and reports signals such as warmth.
2. **Check.** Code refuses a note without a verbatim quote, and refuses phone, ID and card numbers. Deleting a note deletes its earlier versions.
3. **Bond.** Rules turn the signals into closeness (capped per day) and mood. 반말 starts only when the person agrees.
4. **Recall.** Up to 40 notes, ranked by word overlap, cues, importance and recency. Past events come up when the chat opens.
5. **Reply, then check.** A rule reads the Korean sentence endings and allows one rewrite if the speech level is wrong.

## Run it

```bash
pip install -e ".[dev]"
pytest -q                             # no model needed
python -m http.server -d web          # the recorded month, at http://localhost:8000
python -m onsae.server                # talk to Onsae live, at http://127.0.0.1:8777/?live
```

Live chat and the evaluations call Claude through the [Claude Code](https://claude.com/claude-code) CLI. To use another model, write one class with a `complete(system, prompt)` method ([`onsae/llm.py`](onsae/llm.py)).

```bash
python evals/run.py --set b --name my-run
python evals/report.py evals/results/my-run.json --misses
python evals/relationship.py evals/results/my-run.json
python evals/forget.py evals/results/my-run.json
```

## Limits

- The people are synthetic and the grader is a model (Opus; Onsae runs on Sonnet). No Korean speaker has rated the dialogue, and the grades were not checked against human labels.
- The memory table was measured before the last prompt changes (stages and forgetting) and was not rerun after them.
- The before and after rows use different people or messages, so the size of each gain is approximate.
- A quote proves the person said those words, not that the note reads them correctly. An audit found 4 of 221 notes with a detail the person had not said.
- It passed 16 of 16 messages meant to break the character, including a crisis message. That is a smoke test, not a safety system. Sensitive disclosures are stored like any other note, which a real product should not do without consent.
- In the demo, the person's lines are scripted. Onsae's replies are unedited model output from one run. The voice is the browser's own.

Built with Claude Code. MIT license.
