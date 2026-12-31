# Solution

Reads the 5 German notes, asks Gemini for structured data, checks every answer against the note, and evaluates the result.

## Decision Log

1. **Built first:** the schema and the checks against the note. Valid JSON can still contain a made-up dose.
2. **Biggest tradeoff:** strict checks. A rejected answer gets one retry, then goes to manual review. I'd rather have a doctor look at a good answer than let a wrong dose through.
3. **Known gap:** the rules compare text, they don't understand it. On a new note, a missed symptom or a drug wrongly marked as active can still get through.
4. **AI tools:** I handled the solutioning, logic, and core code, then used Claude Code to translate parts of it faster and polish/fix rough edges. Its first prompt let Gemini merge two drugs into one entry, which we only caught in the live run.
5. **With another day:** more notes, labelled by a clinician, to see how often the status is wrong. Real patient data would also need a GDPR review and a paid API tier.

Time spent: 78 minutes, including planning.

## Run it

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python evaluate.py

---

# AI Engineer — Practical Exercise (ClinicOS / NoscAi)

- **Timebox:** 60–90 minutes (please stop at 90 minutes — we value judgment over polish)
- **AI Policy:** You may use any AI coding tools you normally use (Claude Code, Cursor, Copilot, etc.). In our follow-up call, we will walk through your code line by line and make a small live change together.
- **Data Notice:** All notes in `data/clinical_notes.json` are 100% synthetic.

## Task

Build a small Python script or service that takes the 5 synthetic German clinical notes in [`data/clinical_notes.json`](./data/clinical_notes.json) and extracts a strict JSON structure per note:

- `symptoms`: `string[]`
- `medications`: `Array<{ name: string, dose: string | null, status: "active" | "stopped" | "prescribed" | "uncertain" }>`
- `allergies_or_warnings`: `string[]`
- `follow_up_actions`: `string[]`
- `uncertainty_flags`: `string[]` (anything missing, ambiguous, or requiring doctor verification)

## Requirements

1. Enforce a strict schema (e.g., Pydantic) with validation and retry/fallback handling.
2. Never hallucinate doses, dates, or diagnoses — uncertain or incomplete information (such as `note_03`, `note_04`, `note_05`) must surface in `uncertainty_flags` with `null` / `"uncertain"` values.
3. Add a lightweight evaluation script (at least 5 automated checks covering schema validity, no fabricated values, and medication status accuracy) and log latency + estimated token cost per note.
4. Keep everything runnable locally (README with a 2-command setup; you may use any LLM API or a clean mock/local model interface with real prompt + evaluation logic).

## Deliverables (within 72 hours)

1. Link to a Git repository (public or private invite, no proprietary code).
2. A **5-to-6-line Decision Log** in `README.md`: what you built first, the biggest tradeoff you made, where AI tools helped or fell short, and what you would improve with another day.
3. A **3-to-5-minute Loom video** (screen + voice): demo your run + eval output and walk us through your design choices.
