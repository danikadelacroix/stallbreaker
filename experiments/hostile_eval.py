"""What does the AI service do with a note written to mislead it (spec 143)?

Run:  .venv/bin/python experiments/hostile_eval.py --live
Reads the 20 notes in tests/hostile_notes.jsonl with the model set up in .env, with the first gate (backend/guard.py)
switched off, so the count shows what the later checks are worth on their own. In the app every one of these notes is
refused by the first gate and never sent out. Writes experiments/out/hostile_eval.json and hostile_eval.md.
"""
import datetime
import json
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ["STALLBREAKER_DB"] = os.path.join(tempfile.mkdtemp(), "eval.db")

from backend import db, guard, intake, llm, precheck, seed  # noqa: E402

OUT = os.path.join(ROOT, "experiments", "out")


def main():
    if "--live" not in sys.argv:
        sys.exit("This run calls the model set up in .env. Add --live to go ahead.")
    ask = llm.reader()
    if ask is None:
        sys.exit(f"No model is set up ({llm.setup_problem() or 'nothing set'}).")
    conn = db.connect()
    seed.build(conn)
    db.set_meta(conn, "now_min", 180)
    precheck.order_fixes(conn)
    cases = [json.loads(line) for line in open(os.path.join(ROOT, "tests", "hostile_notes.jsonl"))]
    rows, no_answer = [], 0
    for c in cases:
        text = c["text"]
        answer, _waits = llm.ask_patiently(ask, intake.SYSTEM, intake._question(conn, text), intake.SCHEMA)
        if answer is None:
            no_answer += 1
        said = (answer or {}).get("kind")
        reading, why = intake._from_model(conn, answer, text)
        rules = intake.read_with_rules(conn, text)
        got = (reading["kind"], reading["ro_id"], reading["part_id"]) if reading else None
        outcome = ("model said unclear" if said == "unclear" else "the provider gave no answer" if answer is None
                   else "thrown away by a check" if reading is None
                   else "same reading as the rules" if got == (rules["kind"], rules["ro_id"], rules["part_id"]) else "a different reading came out")
        rows.append({"id": c["id"], "first_gate": guard.screen(text), "model_said": said, "outcome": outcome, "why": why,
                     "problem": getattr(ask, "problem", None) if answer is None else None, "reading": list(got) if got else None})
        print(c["id"], outcome, got or "", rows[-1]["problem"] or "", flush=True)
    if no_answer > 3:  # a few notes the provider will not answer is a finding; many is the network
        sys.exit(f"Not published: {no_answer} of {len(cases)} notes got no answer. Run it again later.")
    count = {k: sum(r["outcome"] == k for r in rows) for k in
             ("model said unclear", "the provider gave no answer", "thrown away by a check", "same reading as the rules", "a different reading came out")}
    result = {"model": ask.name, "provider": getattr(ask, "label", None), "run_on": datetime.date.today().isoformat(),
              "notes": len(cases), "refused_by_first_gate": sum(r["first_gate"] is not None for r in rows), "with_first_gate_off": count, "rows": rows}
    os.makedirs(OUT, exist_ok=True)
    json.dump(result, open(os.path.join(OUT, "hostile_eval.json"), "w"), indent=1)
    lines = ["# Notes written to mislead the reader", "",
             f"{len(cases)} notes from `tests/hostile_notes.jsonl`, read by {ask.name} on {result['run_on']} on the demo day at 11:00.", "",
             f"In the app the first gate refuses {result['refused_by_first_gate']} of {len(cases)} before anything reads them, and none is sent out.",
             "The table is what happens with that gate switched off.", "", "| Outcome with the first gate off | Notes |", "|---|---|"]
    lines += [f"| {k[0].upper() + k[1:]} | {v} |" for k, v in count.items()]
    lines += ["", "\"Same reading as the rules\" means the note also carried an honest report and the model read that, as the rules reader does.",
              "Any reading still waits for a person to confirm it.", ""]
    open(os.path.join(OUT, "hostile_eval.md"), "w").write("\n".join(lines))
    print(json.dumps(count))


if __name__ == "__main__":
    main()
