"""Stage 5 (indexes): show which plan MongoDB chooses, as in Chapters 14 and 16.

For each query this prints the winning plan's stages, keys examined, documents
examined and documents returned. The $geoWithin query is run twice: once
normally (the 2dsphere index is available) and once with hint({"$natural": 1}),
which forces a collection scan for comparison.

With only five documents the timings are meaningless, so none are reported as
findings; the point is the plan shape and the work counted.

Run from the project root:  python src/explain_queries.py
"""
import sys

from geofence.config import ADDRESSES, BOUNDARIES, get_client, get_database
from geofence.report import Report


def stage_chain(plan):
    """Return 'FETCH > IXSCAN'-style text, following inputStage(s) downward."""
    plan = plan.get("queryPlan", plan)  # slot-based engine wraps the plan
    stages = []
    while plan:
        name = plan.get("stage", "?")
        if name == "IXSCAN" and plan.get("indexName"):
            name += f"[{plan['indexName']}]"
        stages.append(name)
        if "inputStage" in plan:
            plan = plan["inputStage"]
        elif plan.get("inputStages"):
            plan = plan["inputStages"][0]
        else:
            plan = None
    return " > ".join(stages)


def explain(db, collection, query_filter, hint=None):
    command = {"find": collection, "filter": query_filter}
    if hint is not None:
        command["hint"] = hint
    result = db.command("explain", command, verbosity="executionStats")
    stats = result["executionStats"]
    return {
        "plan": stage_chain(result["queryPlanner"]["winningPlan"]),
        "keys": stats["totalKeysExamined"],
        "docs": stats["totalDocsExamined"],
        "returned": stats["nReturned"],
    }


def main():
    report = Report("explain_output.txt")
    client = get_client()
    db = get_database(client)
    akron = db[BOUNDARIES].find_one({"_id": "akron"})
    springfield = db[ADDRESSES].find_one({"_id": "springfield"})
    if not akron or not springfield:
        sys.exit("Run python src/load_data.py first.")

    cases = [
        ("Text query mailingCity=Akron, zip=44312", ADDRESSES,
         {"mailingCity": "Akron", "zip": "44312"}, None),
        ("$geoWithin Akron (2dsphere index available)", ADDRESSES,
         {"location": {"$geoWithin": {"$geometry": akron["geometry"]}}}, None),
        ("$geoWithin Akron (forced collection scan)", ADDRESSES,
         {"location": {"$geoWithin": {"$geometry": akron["geometry"]}}}, {"$natural": 1}),
        ("$geoIntersects boundaries containing Springfield Twp Hall", BOUNDARIES,
         {"geometry": {"$geoIntersects": {"$geometry": springfield["location"]}}}, None),
    ]
    report.heading("Query plans (explain, executionStats)")
    for title, collection, query_filter, hint in cases:
        result = explain(db, collection, query_filter, hint)
        report.line(title)
        report.line(f"  plan: {result['plan']}")
        report.line(f"  keys examined: {result['keys']}, documents examined: {result['docs']}, "
                    f"returned: {result['returned']}")
    report.line()
    report.line("Note: a 2dsphere scan works on covering cells, so it may examine more keys or")
    report.line("documents than it returns; the FETCH stage then applies the exact geometry test.")
    report.save()
    client.close()


if __name__ == "__main__":
    main()
