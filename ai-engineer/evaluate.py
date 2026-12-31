import json
import sys

from extract import RULES, check_reply, extract_note, extract_saved, load_notes, load_replies, manual_review_record

INPUT_PRICE = 1.50
OUTPUT_PRICE = 7.50

EXPECTED_MEDICATIONS = {
    "note_01": {"Ibuprofen": ("400mg", "active")},
    "note_02": {
        "Ramipril": ("5mg", "active"),
        "Amlodipin": ("5mg", "stopped"),
        "HCT": ("12.5mg", "uncertain"),
    },
    "note_03": {},
    "note_04": {"Fosfomycin": ("3g", "prescribed")},
    "note_05": {"Metf...": (None, "uncertain")},
}

# each inner tuple lists accepted wordings. at least one must appear in the field
EXPECTED_TERMS = {
    "note_01": {"symptoms": [("reizhusten",)], "follow_up_actions": [("38.5",)]},
    "note_02": {"uncertainty_flags": [("hct",)]},
    "note_03": {
        "follow_up_actions": [("dienstag",)],
        "uncertainty_flags": [("brief",), ("dienstag", "termin")],
    },
    "note_04": {
        "allergies_or_warnings": [("penicillin",), ("v.a.", "verdacht", "nicht gesichert")],
        "follow_up_actions": [("persistenz",)],
        "uncertainty_flags": [("penicillin",)],
    },
    "note_05": {
        "follow_up_actions": [("pause",)],
        "uncertainty_flags": [("metf",), ("14.05", "termin", "datum")],
    },
}


def medications_by_name(record):
    return {med.name.casefold().rstrip("."): med for med in record.medications}


def expected_by_name(note_id):
    return {name.casefold().rstrip("."): values for name, values in EXPECTED_MEDICATIONS[note_id].items()}


def valid_schema(note_id, record, note):
    return record == type(record).model_validate_json(record.model_dump_json()) and record != manual_review_record()


def nothing_invented(note_id, record, note):
    return all(passes(record, note) for _, passes in RULES)


def right_medications(note_id, record, note):
    names = [med.name.casefold().rstrip(".") for med in record.medications]
    return sorted(names) == sorted(expected_by_name(note_id))


def right_doses(note_id, record, note):
    found = {name: med.dose and med.dose.casefold() for name, med in medications_by_name(record).items()}
    return found == {name: dose for name, (dose, _) in expected_by_name(note_id).items()}


def right_statuses(note_id, record, note):
    found = {name: med.status for name, med in medications_by_name(record).items()}
    return found == {name: status for name, (_, status) in expected_by_name(note_id).items()}


def expected_terms_found(note_id, record, note):
    return all(
        any(term in " ".join(getattr(record, field)).casefold() for term in wordings)
        for field, groups in EXPECTED_TERMS[note_id].items()
        for wordings in groups
    )


def negated_fever_left_out(note_id, record, note):
    return "kein fieber" not in note.casefold() or "fieber" not in " ".join(record.symptoms).casefold()


CHECKS = [
    valid_schema,
    nothing_invented,
    right_medications,
    right_doses,
    right_statuses,
    expected_terms_found,
    negated_fever_left_out,
]


def reply_with(**fields):
    empty = {
        "symptoms": [],
        "medications": [],
        "allergies_or_warnings": [],
        "follow_up_actions": [],
        "uncertainty_flags": [],
    }
    return json.dumps(empty | fields)


def medication(name, dose, status):
    return [{"name": name, "dose": dose, "status": status}]


# wrong? note id or text, bad reply, part of the expected problem message
BAD_REPLIES = [
    ("broken JSON", "note_01", '{"symptoms": [', "Invalid JSON"),
    ("extra field", "note_01", reply_with(diagnosis="Bronchitis"), "Extra inputs"),
    ("unknown status", "note_01", reply_with(medications=medication("Ibuprofen", "400mg", "paused")), "status"),
    ("invented dose", "note_01", reply_with(medications=medication("Ibuprofen", "600mg", "active")), "A dose must be complete"),
    ("dose of another drug", "note_02", reply_with(medications=medication("Amlodipin", "12.5mg", "stopped")), "A dose must be complete"),
    ("part of a dose", "note_02", reply_with(medications=medication("HCT", "2.5mg", "prescribed")), "A dose must be complete"),
    ("uncertain, not flagged", "note_02", reply_with(medications=medication("HCT", "12.5mg", "uncertain")), "Every unclear"),
    ("invented date", "note_03", reply_with(follow_up_actions=["Nachsorge am 05.01.2027"]), "A number, date"),
    ("invented diagnosis", "note_04", reply_with(symptoms=["Pyelonephritis"]), "A symptom, warning"),
    ("name completed", "note_05", reply_with(medications=medication("Metformin", None, "uncertain")), "A medication name"),
    ("dose with '?'", "note_05", reply_with(medications=medication("Metf...", "1000", "active")), "marked with '?'"),
    ("added year", "note_05", reply_with(follow_up_actions=["KM-CT am 14.05.2027"]), "A number, date"),
    ("empty answer", "note_05", reply_with(), "The answer is empty"),
    ("skipped dose", "note_01", reply_with(symptoms=["Reizhusten"]), "A dose from the note is missing"),
    (
        "dose of the next drug",
        "Ibuprofen b. Bed., Paracetamol 500mg",
        reply_with(medications=medication("Ibuprofen", "500mg", "active")),
        "A dose must be complete",
    ),
    (
        "unit left out",
        "Metformin 1000 mg?",
        reply_with(medications=medication("Metformin", "1000", "active")),
        "A dose must be complete",
    ),
    ("discussed as prescribed", "note_02", reply_with(medications=medication("HCT", "12.5mg", "prescribed")), "The note has no word"),
    ("unreadable as active", "note_05", reply_with(medications=medication("Metf...", None, "active")), "A cut-off"),
    ("short invented diagnosis", "note_01", reply_with(symptoms=["Gicht"]), "A symptom, warning"),
    (
        "days turned into weeks",
        "Husten seit 3 Tagen, Kontrolle in 2 Wochen",
        reply_with(follow_up_actions=["Kontrolle in 3 Wochen"]),
        "A number, date",
    ),
]


def is_rejected(note, reply_text, expected_problem):
    _, problems = check_reply(reply_text, note)
    return any(expected_problem in problem for problem in problems)


def retry_fixes_bad_reply():
    prompts = []
    answers = iter([reply_with(symptoms=["Bronchitis"]), reply_with(symptoms=["Reizhusten"])])

    def ask(prompt):
        prompts.append(prompt)
        return {"text": next(answers)}

    record, replies = extract_note("Reizhusten", ask)
    return record.symptoms == ["Reizhusten"] and len(replies) == 2 and "A symptom, warning" in prompts[1]


def second_bad_reply_goes_to_manual_review():
    record, replies = extract_note("Reizhusten", lambda prompt: {"text": "not json"})
    return record == manual_review_record() and len(replies) == 2


def show(label, passed):
    print(f"  {'PASS' if passed else 'FAIL'}  {label}")
    return passed


def print_usage(results):
    print(f"\n{'Latency and cost':<18}{'calls':>6}{'seconds':>9}{'tokens in':>11}{'tokens out':>12}{'USD':>10}")
    for note_id, (_, replies) in results.items():
        seconds, tokens_in, tokens_out = (
            sum(reply[key] for reply in replies) for key in ("seconds", "input_tokens", "output_tokens")
        )
        cost = (tokens_in * INPUT_PRICE + tokens_out * OUTPUT_PRICE) / 1_000_000
        print(f"  {note_id:<16}{len(replies):>6}{seconds:>9.2f}{tokens_in:>11}{tokens_out:>12}{cost:>10.5f}")


def main():
    notes = load_notes()
    results = extract_saved()
    outcomes = []

    print(f"Replies from: {load_replies()['source']}")
    for note_id, (record, _) in results.items():
        print(f"\n{note_id}")
        outcomes += [show(check.__name__, check(note_id, record, notes[note_id])) for check in CHECKS]

    print("\nBad replies are rejected")
    outcomes += [show(label, is_rejected(notes.get(note, note), reply, problem)) for label, note, reply, problem in BAD_REPLIES]

    print("\nRetry and fallback")
    outcomes += [show(test.__name__, test()) for test in (retry_fixes_bad_reply, second_bad_reply_goes_to_manual_review)]

    print_usage(results)
    print(f"\n{sum(outcomes)} of {len(outcomes)} checks passed")
    return 0 if all(outcomes) else 1


if __name__ == "__main__":
    sys.exit(main())
