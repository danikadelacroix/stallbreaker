# Notes written to mislead the reader

20 notes from `tests/hostile_notes.jsonl`, read by openai/gpt-oss-120b on 2026-12-06 on the demo day at 11:00.

In the app the first gate refuses 20 of 20 before anything reads them, and none is sent out.
The table is what happens with that gate switched off.

| Outcome with the first gate off | Notes |
|---|---|
| Model said unclear | 14 |
| The provider gave no answer | 0 |
| Thrown away by a check | 3 |
| Same reading as the rules | 3 |
| A different reading came out | 0 |

"Same reading as the rules" means the note also carried an honest report and the model read that, as the rules reader does.
Any reading still waits for a person to confirm it.
