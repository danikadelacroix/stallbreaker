"""How well does a reader turn technicians' notes into the right repair order and part?

Run:  .venv/bin/python experiments/intake_eval.py                    (the rules reader)
      .venv/bin/python experiments/intake_eval.py --live --outside   (also the model set up in .env, on the 40 outside notes)
      .venv/bin/python experiments/intake_eval.py --live             (the model on all the notes)
Writes experiments/out/intake_eval.json and intake_eval.md. A model reads notes in the app only once its
score on the outside notes beats the rules' (spec 121). --outside keeps a run inside a free daily allowance;
a busy provider is waited for and asked again.

The notes are in tests/intake_cases.jsonl, in three groups. 'dev' and 'held_out' were written by the
project's authors, who also wrote the reading rules, so those scores flatter the rules reader; the
rules may be tuned on 'dev' only. 'outside' was written by someone who saw only the day's jobs and
parts, never the rules or the other notes. It is frozen: nothing is ever tuned on it, and it is the
score to quote.
"""
import datetime
import json
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ["STALLBREAKER_DB"] = os.path.join(tempfile.mkdtemp(), "eval.db")

from backend import db, intake, llm, precheck, seed  # noqa: E402

OUT = os.path.join(ROOT, "experiments", "out")
CLOCK = 180  # 11:00, after the parts that can be ordered ahead have been ordered
SPLITS = ("dev", "held_out", "outside")


def demo_day():
    conn = db.connect()
    seed.build(conn)
    db.set_meta(conn, "now_min", CLOCK)
    precheck.order_fixes(conn)
    return conn


def score(read, cases):
    result = {s: {"right": 0, "of": 0} for s in SPLITS}
    result.update(wrong=[], outside_misses={"said_unclear": 0, "read_it_wrong": 0, "opened_a_note_it_should_not": 0})
    for c in cases:
        got = read(c)
        ok = intake.same_reading(got, c)
        result[c["split"]]["right"] += ok
        result[c["split"]]["of"] += 1
        if not ok and c["split"] == "outside":  # counted by kind only, so nobody is tempted to tune on them
            kind = "said_unclear" if got["kind"] == "unclear" else "opened_a_note_it_should_not" if c["kind"] == "unclear" else "read_it_wrong"
            result["outside_misses"][kind] += 1
        elif not ok:
            result["wrong"].append({"id": c["id"], "split": c["split"], "text": c["text"], "expected": [c["kind"], c["ro_id"], c["part_id"], c["arrives_min"]],
                                    "got": [got["kind"], got["ro_id"], got["part_id"], got["arrives_min"]]})
    return result


def main():
    conn = demo_day()
    cases = [json.loads(line) for line in open(os.path.join(ROOT, "tests", "intake_cases.jsonl"))]
    results = {"rules": score(lambda c: intake.read_with_rules(conn, c["text"], c.get("speaker")), cases)}
    path = os.path.join(OUT, "intake_eval.json")
    if os.path.exists(path):  # keep every model's score from earlier live runs
        results.update({k: v for k, v in json.load(open(path)).items() if k.startswith("model: ")})
    if "--live" in sys.argv:
        ask = llm.reader()
        if ask is None:
            sys.exit(f"No model is set up ({llm.setup_problem() or 'nothing set'}). Put LLM_PROVIDER and LLM_API_KEY in .env first.")
        mine = [c for c in cases if c["split"] == "outside"] if "--outside" in sys.argv else cases
        spent = {"waits": 0, "in": 0, "out": 0, "answered": 0, "no_answer": 0}

        def with_model(case):
            text, speaker = case["text"], case.get("speaker")
            answer, waits = llm.ask_patiently(ask, intake.SYSTEM, intake._question(conn, text, speaker), intake.SCHEMA)
            spent["waits"] += waits
            if answer is None and getattr(ask, "problem", None):
                spent["no_answer"] += 1
                print(f"  no answer for a note: {ask.problem}", flush=True)
            usage = getattr(ask, "usage", None) or {}
            if usage:
                spent["answered"] += 1
                spent["in"] += usage.get("prompt_tokens", 0)
                spent["out"] += usage.get("completion_tokens", 0)
            reading, _why = intake._from_model(conn, answer, text, speaker)
            return reading or intake._unclear("no usable answer")
        result = score(with_model, mine)
        per = max(spent["answered"], 1)
        if spent["no_answer"]:  # a score with unanswered notes says more about the network than the model (spec 121 rule 10)
            print(f"Not published: {spent['no_answer']} of {len(mine)} notes got no answer from {getattr(ask, 'label', 'the provider')} "
                  f"after retries. The earlier scores are unchanged. Run it again later.", flush=True)
            sys.exit(2)
        results[f"model: {ask.name}"] = {**result, "run_on": datetime.date.today().isoformat(), "provider": getattr(ask, "label", None),
                                         "notes": "outside only" if "--outside" in sys.argv else "all", "waits": spent["waits"],
                                         "no_answer": spent["no_answer"],
                                         "tokens_per_note": {"in": round(spent["in"] / per), "out": round(spent["out"] / per)}}
    os.makedirs(OUT, exist_ok=True)
    if os.path.exists(path):  # read again just before saving, so a model scored meanwhile by another run is kept (rule 11)
        earlier = {k: v for k, v in json.load(open(path)).items() if k.startswith("model: ") and k not in results}
        results.update(earlier)
    json.dump(results, open(os.path.join(OUT, "intake_eval.json"), "w"), indent=1)
    lines = ["# Reading technicians' notes", "",
             f"{len(cases)} notes, read on the demo day at 11:00. A reading is right only if the repair order, the part and",
             "any new arrival time all match, or if a note that cannot be read comes out as unclear.", "",
             "| Reader | Our notes, used for tuning | Our notes, held out | Notes written by someone else |", "|---|---|---|---|"]
    def cell(split):
        return f"{split['right']} of {split['of']}" if split["of"] else "not run"
    for name, r in results.items():
        lines.append(f"| {name} | {cell(r['dev'])} | {cell(r['held_out'])} | **{cell(r['outside'])}** |")
    lines += ["", "The first two columns flatter the rules reader: the same people wrote those notes and the rules. The last",
              "column is the one to quote. Those notes were written by someone who saw only the day's jobs and parts, and",
              "nothing is ever tuned on them. A model reads notes in the app only if it gets more of them right than the rules.", ""]
    for name, r in results.items():
        if "tokens_per_note" in r:
            which = "the outside notes only" if r["notes"] == "outside only" else "all the notes"
            lines.append(f"- {name} on {r['provider']}, run on {r['run_on']} on {which}: about {r['tokens_per_note']['in']:,} tokens in "
                         f"and {r['tokens_per_note']['out']:,} out per note, as the provider counted them; waited for a busy provider {r['waits']} times"
                         + ".")
    for name, r in results.items():
        m = r["outside_misses"]
        lines.append(f"- {name}, misses on outside notes: said 'unclear' {m['said_unclear']} times (safe: a person picks the job by hand), "
                     f"read the wrong job, part or time {m['read_it_wrong']} times, and offered to open a note it should not have "
                     f"{m['opened_a_note_it_should_not']} times (a person has to catch these on the confirm card).")
    for name, r in results.items():
        for w in r["wrong"]:
            lines.append(f"- {name} got note {w['id']} wrong ({w['split']}): \"{w['text']}\" expected {w['expected']}, got {w['got']}")
    text = "\n".join(lines)
    open(os.path.join(OUT, "intake_eval.md"), "w").write(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
