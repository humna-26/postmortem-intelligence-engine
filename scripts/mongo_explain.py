"""
mongo_explain.py
----------------
Runs explain() on key MongoDB queries (before/after indexes) and saves
formatted output to docs/mongo_explain_output.txt.

Collections used:
  investigation_notes — text field: content
  metric_snapshots    — fields: incident_id, captured_at
  log_snippets        — text array field: log_lines

CS-236 Advanced Database Management Systems | NUST SEECS | Spring 2026
"""

import os
import json
from datetime import datetime, timezone, timedelta
from pymongo import MongoClient, ASCENDING, DESCENDING, TEXT

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
MONGO_URI  = "mongodb://localhost:27017"
MONGO_DB   = "postmortem_docs"

OUTPUT_FILE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "docs", "mongo_explain_output.txt"
)

SEP  = "=" * 80
SEP2 = "-" * 60


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def extract_stats(explain_result: dict) -> dict:
    """Pull key metrics from an executionStats explain result."""
    es = explain_result.get("executionStats", {})
    stage = _find_stage(explain_result.get("queryPlanner", {}).get("winningPlan", {}))
    index_name = _find_index_name(explain_result.get("queryPlanner", {}).get("winningPlan", {}))
    return {
        "stage":          stage,
        "docs_examined":  es.get("totalDocsExamined", "N/A"),
        "keys_examined":  es.get("totalKeysExamined", "N/A"),
        "docs_returned":  es.get("nReturned", "N/A"),
        "exec_ms":        es.get("executionTimeMillis", "N/A"),
        "index_name":     index_name,
    }


def _find_stage(plan: dict, depth: int = 0) -> str:
    """Recursively find the deepest (leaf) stage name."""
    if depth > 10:
        return plan.get("stage", "UNKNOWN")
    if "inputStage" in plan:
        return _find_stage(plan["inputStage"], depth + 1)
    if "inputStages" in plan:
        return _find_stage(plan["inputStages"][0], depth + 1)
    return plan.get("stage", "UNKNOWN")


def _find_index_name(plan: dict, depth: int = 0) -> str:
    """Recursively find the index name used in the plan."""
    if depth > 10:
        return "none"
    if "indexName" in plan:
        return plan["indexName"]
    if "inputStage" in plan:
        result = _find_index_name(plan["inputStage"], depth + 1)
        if result != "none":
            return result
    if "inputStages" in plan:
        for stage in plan["inputStages"]:
            result = _find_index_name(stage, depth + 1)
            if result != "none":
                return result
    return "none"


def drop_non_id_indexes(collection):
    """Drop all indexes except _id."""
    for idx in collection.index_information():
        if idx != "_id_":
            collection.drop_index(idx)


def format_stats_block(label: str, stats: dict) -> str:
    lines = [
        f"--- {label} ---",
        f"  Stage:              {stats['stage']}",
        f"  Documents examined: {stats['docs_examined']}",
        f"  Keys examined:      {stats['keys_examined']}",
        f"  Documents returned: {stats['docs_returned']}",
        f"  Execution time:     {stats['exec_ms']} ms",
        f"  Index used:         {stats['index_name']}",
    ]
    return "\n".join(lines)


def improvement_line(before: dict, after: dict) -> str:
    d_before = before["docs_examined"]
    d_after  = after["docs_examined"]
    t_before = before["exec_ms"]
    t_after  = after["exec_ms"]

    parts = []
    if isinstance(d_before, int) and isinstance(d_after, int) and d_before > 0:
        pct = (d_before - d_after) / d_before * 100
        parts.append(f"Docs examined: {d_before} → {d_after} ({pct:.0f}% reduction)")
    if isinstance(t_before, (int, float)) and isinstance(t_after, (int, float)):
        parts.append(f"Execution time: {t_before} ms → {t_after} ms")
    return " | ".join(parts) if parts else "N/A"


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def explain_find(db, collection_name: str, filter_doc: dict,
                 sort_doc: list | None = None,
                 verbosity: str = "executionStats") -> dict:
    """
    Use db.command("explain") to get executionStats — compatible with pymongo 4.x.
    sort_doc is a list of (field, direction) tuples, e.g. [("captured_at", -1)].
    """
    find_cmd: dict = {"find": collection_name, "filter": filter_doc}
    if sort_doc:
        find_cmd["sort"] = {k: v for k, v in sort_doc}
    return db.command("explain", find_cmd, verbosity=verbosity)


def explain_text_search(db, collection_name: str, search_str: str,
                        verbosity: str = "executionStats") -> dict:
    """explain() for a $text search query."""
    find_cmd = {
        "find":   collection_name,
        "filter": {"$text": {"$search": search_str}},
    }
    return db.command("explain", find_cmd, verbosity=verbosity)


def explain_regex(db, collection_name: str, field: str, pattern: str,
                  verbosity: str = "executionStats") -> dict:
    """explain() for a $regex scan — used as COLLSCAN baseline."""
    find_cmd = {
        "find":   collection_name,
        "filter": {field: {"$regex": pattern, "$options": "i"}},
    }
    return db.command("explain", find_cmd, verbosity=verbosity)


def main():
    os.makedirs(os.path.dirname(OUTPUT_FILE), exist_ok=True)

    print("Connecting to MongoDB …")
    client = MongoClient(MONGO_URI)
    db     = client[MONGO_DB]

    notes   = db["investigation_notes"]
    metrics = db["metric_snapshots"]
    logs    = db["log_snippets"]

    # Pick representative incident_id (one with the most notes)
    top = list(notes.aggregate([
        {"$group": {"_id": "$incident_id", "count": {"$sum": 1}}},
        {"$sort":  {"count": -1}},
        {"$limit": 1}
    ]))
    target_incident_id = top[0]["_id"] if top else 1
    print(f"  Using incident_id = {target_incident_id} for single-incident queries")

    # Pick a date range that brackets most metric snapshots
    date_pivot = datetime(2026, 2, 25, tzinfo=timezone.utc)

    lines = []

    # -----------------------------------------------------------------------
    # File header
    # -----------------------------------------------------------------------
    lines += [
        SEP,
        "PostMortem — MongoDB explain() Query Analysis",
        "CS-236 Advanced Database Management Systems | NUST SEECS | Spring 2026",
        f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"Database: {MONGO_DB} @ {MONGO_URI}",
        SEP,
        "",
        "Collection stats:",
        f"  investigation_notes : {notes.count_documents({}):>6} documents",
        f"  metric_snapshots    : {metrics.count_documents({}):>6} documents",
        f"  log_snippets        : {logs.count_documents({}):>6} documents",
        "",
    ]

    # =======================================================================
    # QUERY 1 — investigation_notes by incident_id  (before / after index)
    # =======================================================================
    print("Running Query 1: investigation_notes — before/after index …")

    lines += [
        SEP,
        "MONGODB QUERY 1: Investigation Notes by incident_id (COLLSCAN → IXSCAN)",
        SEP,
        "",
        f"Filter: {{ incident_id: {target_incident_id} }}",
        "",
    ]

    try:
        # ---- WITHOUT index ----
        drop_non_id_indexes(notes)
        q1_before = explain_find(db, "investigation_notes", {"incident_id": target_incident_id})
        s1_before = extract_stats(q1_before)

        # ---- WITH index ----
        notes.create_index([("incident_id", ASCENDING)], name="idx_incident_id")
        q1_after  = explain_find(db, "investigation_notes", {"incident_id": target_incident_id})
        s1_after  = extract_stats(q1_after)

        lines += [
            format_stats_block("WITHOUT INDEX", s1_before),
            "",
            format_stats_block("WITH INDEX  (idx_incident_id on incident_id)", s1_after),
            "",
            f"IMPROVEMENT: {improvement_line(s1_before, s1_after)}",
            "",
            "ANALYSIS:",
            "  Without index: COLLSCAN — MongoDB reads every document to find matches.",
            "  With index:    IXSCAN  — B-tree index on incident_id goes directly to",
            "                           matching entries; docs_examined ≈ docs_returned.",
            "  This is the most impactful single-field index for incident-scoped queries.",
        ]
    except Exception as e:
        lines.append(f"ERROR: {e}")
        print(f"  [ERROR] {e}")

    lines.append(SEP)

    # =======================================================================
    # QUERY 2 — metric_snapshots — compound index (incident_id + captured_at)
    # =======================================================================
    print("Running Query 2: metric_snapshots — compound index …")

    lines += [
        "",
        SEP,
        "MONGODB QUERY 2: Metric Snapshots — Compound Index (incident_id, captured_at DESC)",
        SEP,
        "",
        f"Filter:  {{ incident_id: {target_incident_id}, captured_at: {{ $gte: {date_pivot.date()} }} }}",
        "Sort:    captured_at DESC",
        "",
    ]

    try:
        # ---- WITHOUT compound index ----
        drop_non_id_indexes(metrics)
        q2_filter = {
            "incident_id": target_incident_id,
            "captured_at": {"$gte": date_pivot}
        }
        q2_sort = [("captured_at", DESCENDING)]
        q2_before = explain_find(db, "metric_snapshots", q2_filter, sort_doc=q2_sort)
        s2_before = extract_stats(q2_before)

        # ---- WITH compound index ----
        metrics.create_index(
            [("incident_id", ASCENDING), ("captured_at", DESCENDING)],
            name="idx_incident_captured_at"
        )
        q2_after = explain_find(db, "metric_snapshots", q2_filter, sort_doc=q2_sort)
        s2_after = extract_stats(q2_after)

        lines += [
            format_stats_block("WITHOUT COMPOUND INDEX", s2_before),
            "",
            format_stats_block(
                "WITH COMPOUND INDEX  (incident_id ASC, captured_at DESC)",
                s2_after
            ),
            "",
            f"IMPROVEMENT: {improvement_line(s2_before, s2_after)}",
            "",
            "ANALYSIS:",
            "  Without index: COLLSCAN — full collection scan with in-memory sort.",
            "  With compound index: IXSCAN on (incident_id, captured_at DESC) satisfies",
            "    BOTH the equality filter on incident_id AND the sort on captured_at",
            "    in a single index traversal — no separate sort step needed.",
            "  Key insight: field order in compound index matters. incident_id first",
            "    (equality) then captured_at (range/sort) follows ESR rule.",
        ]
    except Exception as e:
        lines.append(f"ERROR: {e}")
        print(f"  [ERROR] {e}")

    lines.append(SEP)

    # =======================================================================
    # QUERY 3 — log_snippets — text search on log_lines array
    # =======================================================================
    print("Running Query 3: log_snippets — text index on log_lines …")

    lines += [
        "",
        SEP,
        "MONGODB QUERY 3: Log Snippets — Text Search on log_lines Array",
        SEP,
        "",
        'Filter:  { $text: { $search: "timeout error" } }',
        "Field:   log_lines (array of log strings)",
        "",
    ]

    try:
        # Can't easily do a COLLSCAN $text query because $text requires the index.
        # Instead, show a COLLSCAN equivalent using $regex, then the $text plan.

        # ---- COLLSCAN baseline using $regex (no text index) ----
        drop_non_id_indexes(logs)
        q3_regex = explain_regex(db, "log_snippets", "log_lines", "timeout|error")
        s3_regex = extract_stats(q3_regex)

        # ---- WITH text index ----
        logs.create_index([("log_lines", TEXT)], name="idx_log_lines_text")
        q3_text = explain_text_search(db, "log_snippets", "timeout error")
        s3_text = extract_stats(q3_text)

        lines += [
            format_stats_block(
                "WITHOUT TEXT INDEX  ($regex scan — equivalent baseline)",
                s3_regex
            ),
            "",
            format_stats_block(
                "WITH TEXT INDEX  (idx_log_lines_text on log_lines)",
                s3_text
            ),
            "",
            f"IMPROVEMENT: {improvement_line(s3_regex, s3_text)}",
            "",
            "ANALYSIS:",
            "  $regex scan: COLLSCAN — MongoDB reads every document and applies the",
            "    regex against every element of the log_lines array. Expensive at scale.",
            "  $text with text index: MongoDB's inverted index tokenises each log line,",
            "    stems words, and enables O(log n) keyword lookup across all log entries.",
            "  Text index on an array field: MongoDB indexes every element — each word",
            "    in every log line is a token in the inverted index.",
            "  Note: $text search is case-insensitive and does stemming by default.",
            "  Trade-off: text indexes are larger and writes are slower, but",
            "    full-text search on log data is impractical without them.",
        ]
    except Exception as e:
        lines.append(f"ERROR: {e}")
        print(f"  [ERROR] {e}")

    lines.append(SEP)

    # -----------------------------------------------------------------------
    # Index inventory at end
    # -----------------------------------------------------------------------
    lines += [
        "",
        SEP,
        "FINAL INDEX INVENTORY",
        SEP,
        "",
    ]
    for coll_name in ["investigation_notes", "metric_snapshots", "log_snippets"]:
        coll = db[coll_name]
        lines.append(f"  {coll_name}:")
        for name, info in coll.index_information().items():
            lines.append(f"    {name}: {info['key']}")
        lines.append("")

    lines += [SEP, "END OF MONGODB EXPLAIN REPORT", SEP, ""]

    # -----------------------------------------------------------------------
    # Write file
    # -----------------------------------------------------------------------
    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    client.close()
    print(f"\nDone. Output saved to:\n  {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
