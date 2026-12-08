"""What re-planning saved today (spec 137).

Each approved plan was compared, on its card, with waiting for the part and changing nothing
else. The log keeps that comparison, and this adds the plans of the day up: promises kept, late
minutes avoided and what the parts cost. The figures are what the plans expected when they were
approved, not a record of what happened afterwards. Nothing here changes the day.
"""
import json

from . import roles


def run(conn):
    marks = ",".join("?" * len(roles.DECISIONS))
    plans, each = 0, []
    for r in conn.execute(f"SELECT * FROM audit_log WHERE kind IN ({marks}) ORDER BY id", roles.DECISIONS):
        plans += 1
        d = json.loads(r["detail"])
        wait = d.get("if_nobody_replans")
        if not wait or d.get("late_minutes") is None:
            continue  # approved before the log kept the comparison: a plan, but not in the sums (rule 3)
        cost = d.get("cost") or 0
        # A plan that keeps the source already ordered from spends nothing more (rule 2).
        extra = 0 if r["kind"] == "part_late_replanned" else cost - wait["cost"] if wait.get("cost") is not None else 0
        if r["kind"] == "source_switched":  # the order with the earlier source was cancelled, so its cost is not spent (spec 153 rule 11)
            for e in each:
                if (e["ro_id"], e["part"]) == (d["ro_id"], d["part"]):
                    e["cost"] = e["extra_cost"] = 0
        each.append({"log_id": r["id"], "at_min": r["at_min"], "ro_id": d["ro_id"], "part": d["part"], "source": d["source"],
                     "cost": cost, "extra_cost": extra,
                     "promises_kept": wait["missed_promises"] - d["missed_promises"],
                     "late_minutes_avoided": wait["late_minutes"] - d["late_minutes"],
                     "waited_for": wait["source"], "waited_until_min": wait["arrives_min"]})
    total = lambda key: sum(e[key] for e in each)
    return {"plans": plans, "measured": len(each), "promises_kept": total("promises_kept"), "late_minutes_avoided": total("late_minutes_avoided"),
            "parts_spend": round(total("cost"), 2), "extra_spend": round(total("extra_cost"), 2), "each": each}
