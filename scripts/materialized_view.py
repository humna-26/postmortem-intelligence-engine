"""
materialized_view.py
--------------------
1. Creates mv_analytics_summary materialized view in PostgreSQL.
2. Runs EXPLAIN ANALYZE on both the materialized view query and the
   equivalent raw JOIN query, then saves a comparison to
   docs/materialized_view_output.txt.

CS-236 Advanced Database Management Systems | NUST SEECS | Spring 2026
"""

import os
import re
import psycopg2
import psycopg2.extensions
from datetime import datetime

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
DB_CONFIG = {
    "host":     "localhost",
    "dbname":   "postmortem",
    "user":     "postgres",
    "password": "Nayapay123",
}

OUTPUT_FILE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "docs", "materialized_view_output.txt"
)

SEP  = "=" * 80
SEP2 = "-" * 60

# ---------------------------------------------------------------------------
# SQL
# ---------------------------------------------------------------------------

SQL_CREATE_MV = """
DROP MATERIALIZED VIEW IF EXISTS mv_analytics_summary;

CREATE MATERIALIZED VIEW mv_analytics_summary AS
SELECT
    t.team_id,
    t.team_name,
    d.department_name,
    COUNT(DISTINCT i.incident_id)                                                    AS total_incidents,
    COUNT(DISTINCT CASE WHEN i.severity = 'P1' THEN i.incident_id END)              AS p1_count,
    COUNT(DISTINCT CASE WHEN i.severity = 'P2' THEN i.incident_id END)              AS p2_count,
    COUNT(DISTINCT CASE WHEN i.status NOT IN ('closed','resolved') THEN i.incident_id END)
                                                                                     AS open_incidents,
    ROUND(AVG(EXTRACT(EPOCH FROM (i.resolved_at - i.detected_at))/60))              AS avg_mttr_minutes,
    COUNT(DISTINCT p.postmortem_id)                                                  AS postmortem_count,
    COUNT(DISTINCT CASE WHEN ai.status = 'completed' THEN ai.action_id END)         AS completed_actions,
    COUNT(DISTINCT ai.action_id)                                                     AS total_actions
FROM teams t
LEFT JOIN departments d  ON t.department_id   = d.department_id
LEFT JOIN services    s  ON s.team_id          = t.team_id
LEFT JOIN incidents   i  ON i.service_id       = s.service_id
LEFT JOIN postmortems p  ON p.incident_id      = i.incident_id
LEFT JOIN action_items ai ON ai.postmortem_id  = p.postmortem_id
GROUP BY t.team_id, t.team_name, d.department_name;
"""

SQL_CREATE_MV_INDEX = "CREATE UNIQUE INDEX IF NOT EXISTS mv_analytics_summary_team_id_idx ON mv_analytics_summary(team_id);"

SQL_EXPLAIN_MV = """EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT)
SELECT * FROM mv_analytics_summary
ORDER BY total_incidents DESC;"""

SQL_RAW_QUERY = """SELECT
    t.team_id,
    t.team_name,
    d.department_name,
    COUNT(DISTINCT i.incident_id)                                                    AS total_incidents,
    COUNT(DISTINCT CASE WHEN i.severity = 'P1' THEN i.incident_id END)              AS p1_count,
    COUNT(DISTINCT CASE WHEN i.severity = 'P2' THEN i.incident_id END)              AS p2_count,
    COUNT(DISTINCT CASE WHEN i.status NOT IN ('closed','resolved') THEN i.incident_id END)
                                                                                     AS open_incidents,
    ROUND(AVG(EXTRACT(EPOCH FROM (i.resolved_at - i.detected_at))/60))              AS avg_mttr_minutes,
    COUNT(DISTINCT p.postmortem_id)                                                  AS postmortem_count,
    COUNT(DISTINCT CASE WHEN ai.status = 'completed' THEN ai.action_id END)         AS completed_actions,
    COUNT(DISTINCT ai.action_id)                                                     AS total_actions
FROM teams t
LEFT JOIN departments d   ON t.department_id   = d.department_id
LEFT JOIN services    s   ON s.team_id          = t.team_id
LEFT JOIN incidents   i   ON i.service_id       = s.service_id
LEFT JOIN postmortems p   ON p.incident_id      = i.incident_id
LEFT JOIN action_items ai ON ai.postmortem_id   = p.postmortem_id
GROUP BY t.team_id, t.team_name, d.department_name
ORDER BY total_incidents DESC;"""

SQL_EXPLAIN_RAW = "EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT)\n" + SQL_RAW_QUERY


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def connect():
    conn = psycopg2.connect(**DB_CONFIG)
    conn.autocommit = True
    return conn


def run_explain(cur, sql: str) -> list[str]:
    cur.execute(sql)
    return [row[0] for row in cur.fetchall()]


def extract_exec_ms(lines: list[str]) -> float | None:
    for line in lines:
        m = re.search(r"Execution Time:\s*([\d.]+)\s*ms", line)
        if m:
            return float(m.group(1))
    return None


def extract_planning_ms(lines: list[str]) -> float | None:
    for line in lines:
        m = re.search(r"Planning Time:\s*([\d.]+)\s*ms", line)
        if m:
            return float(m.group(1))
    return None


def extract_top_node(lines: list[str]) -> str:
    for line in lines:
        m = re.match(r"^\s+(\w[\w ]+?)\s+\(cost=", line)
        if m:
            return m.group(1).strip()
    return "Unknown"


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    os.makedirs(os.path.dirname(OUTPUT_FILE), exist_ok=True)

    print("Connecting to PostgreSQL …")
    conn = connect()
    cur  = conn.cursor()

    lines = []

    # -----------------------------------------------------------------------
    # Header
    # -----------------------------------------------------------------------
    lines += [
        SEP,
        "PostMortem — Materialized View: mv_analytics_summary",
        "CS-236 Advanced Database Management Systems | NUST SEECS | Spring 2026",
        f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        SEP,
        "",
        "PURPOSE:",
        "  mv_analytics_summary pre-computes the full team analytics aggregation",
        "  (incidents, severity counts, MTTR, postmortems, action items) so that",
        "  dashboard queries return in microseconds instead of milliseconds.",
        "",
    ]

    # -----------------------------------------------------------------------
    # Step 1 — Create the materialized view
    # -----------------------------------------------------------------------
    print("Creating materialized view mv_analytics_summary …")
    lines += [SEP2, "STEP 1: CREATE MATERIALIZED VIEW", SEP2, ""]

    try:
        # Execute multi-statement SQL one at a time
        cur.execute("DROP MATERIALIZED VIEW IF EXISTS mv_analytics_summary CASCADE;")
        print("  Dropped existing mv (if any)")

        cur.execute("""
CREATE MATERIALIZED VIEW mv_analytics_summary AS
SELECT
    t.team_id,
    t.team_name,
    d.department_name,
    COUNT(DISTINCT i.incident_id)                                                    AS total_incidents,
    COUNT(DISTINCT CASE WHEN i.severity = 'P1' THEN i.incident_id END)              AS p1_count,
    COUNT(DISTINCT CASE WHEN i.severity = 'P2' THEN i.incident_id END)              AS p2_count,
    COUNT(DISTINCT CASE WHEN i.status NOT IN ('closed','resolved') THEN i.incident_id END)
                                                                                     AS open_incidents,
    ROUND(AVG(EXTRACT(EPOCH FROM (i.resolved_at - i.detected_at))/60))              AS avg_mttr_minutes,
    COUNT(DISTINCT p.postmortem_id)                                                  AS postmortem_count,
    COUNT(DISTINCT CASE WHEN ai.status = 'completed' THEN ai.action_id END)         AS completed_actions,
    COUNT(DISTINCT ai.action_id)                                                     AS total_actions
FROM teams t
LEFT JOIN departments d   ON t.department_id  = d.department_id
LEFT JOIN services    s   ON s.team_id         = t.team_id
LEFT JOIN incidents   i   ON i.service_id      = s.service_id
LEFT JOIN postmortems p   ON p.incident_id     = i.incident_id
LEFT JOIN action_items ai ON ai.postmortem_id  = p.postmortem_id
GROUP BY t.team_id, t.team_name, d.department_name;
        """)
        print("  Created mv_analytics_summary")

        cur.execute(SQL_CREATE_MV_INDEX)
        print("  Created unique index on team_id")

        # Show what's in the view
        cur.execute("SELECT * FROM mv_analytics_summary ORDER BY total_incidents DESC;")
        rows = cur.fetchall()
        col_names = [desc[0] for desc in cur.description]

        lines += [
            "DDL executed successfully.",
            "",
            "Materialized view contents:",
            "  " + " | ".join(f"{c:<20}" for c in col_names),
            "  " + "-" * (23 * len(col_names)),
        ]
        for row in rows:
            cells = []
            for v in row:
                if v is None:
                    cells.append(f"{'NULL':<20}")
                else:
                    cells.append(f"{str(v):<20}")
            lines.append("  " + " | ".join(cells))
        lines += ["", f"  Total rows: {len(rows)}", ""]

    except Exception as e:
        lines.append(f"ERROR creating materialized view: {e}")
        print(f"  [ERROR] {e}")

    # -----------------------------------------------------------------------
    # Step 2 — EXPLAIN ANALYZE comparison
    # -----------------------------------------------------------------------
    print("Running EXPLAIN ANALYZE on materialized view query …")
    lines += [SEP2, "STEP 2: PERFORMANCE COMPARISON", SEP2, ""]

    mv_lines   = []
    raw_lines  = []
    mv_exec_ms = None
    raw_exec_ms = None

    # ---- Materialized view ----
    try:
        mv_lines   = run_explain(cur, SQL_EXPLAIN_MV)
        mv_exec_ms = extract_exec_ms(mv_lines)
        mv_plan_ms = extract_planning_ms(mv_lines)
        mv_node    = extract_top_node(mv_lines)

        lines += [
            "--- QUERY 1: Materialized View ---",
            "SQL:",
            "  SELECT * FROM mv_analytics_summary ORDER BY total_incidents DESC;",
            "",
            "EXECUTION PLAN:",
        ] + ["  " + l for l in mv_lines] + [
            "",
            f"  Top node:      {mv_node}",
            f"  Planning time: {mv_plan_ms} ms",
            f"  Exec time:     {mv_exec_ms} ms",
            "",
        ]
    except Exception as e:
        lines.append(f"ERROR (MV explain): {e}")
        print(f"  [ERROR MV] {e}")

    # ---- Raw query ----
    print("Running EXPLAIN ANALYZE on raw JOIN query …")
    try:
        raw_lines   = run_explain(cur, SQL_EXPLAIN_RAW)
        raw_exec_ms = extract_exec_ms(raw_lines)
        raw_plan_ms = extract_planning_ms(raw_lines)
        raw_node    = extract_top_node(raw_lines)

        lines += [
            "--- QUERY 2: Raw JOIN + GROUP BY ---",
            "SQL (abbreviated — same aggregation as the MV definition):",
            "  SELECT t.team_id, t.team_name, d.department_name,",
            "         COUNT(DISTINCT i.incident_id) AS total_incidents, ...",
            "  FROM teams t LEFT JOIN departments d ... LEFT JOIN action_items ai ...",
            "  GROUP BY t.team_id, t.team_name, d.department_name",
            "  ORDER BY total_incidents DESC;",
            "",
            "EXECUTION PLAN:",
        ] + ["  " + l for l in raw_lines] + [
            "",
            f"  Top node:      {raw_node}",
            f"  Planning time: {raw_plan_ms} ms",
            f"  Exec time:     {raw_exec_ms} ms",
            "",
        ]
    except Exception as e:
        lines.append(f"ERROR (raw explain): {e}")
        print(f"  [ERROR raw] {e}")

    # ---- Side-by-side summary ----
    lines += [SEP2, "COMPARISON SUMMARY", SEP2, ""]
    lines += [
        f"  {'Metric':<30} {'Materialized View':>20} {'Raw Query':>20}",
        f"  {'-'*30} {'-'*20} {'-'*20}",
    ]

    def fmt(v):
        return f"{v} ms" if v is not None else "N/A"

    lines += [
        f"  {'Execution time':<30} {fmt(mv_exec_ms):>20} {fmt(raw_exec_ms):>20}",
        f"  {'Top plan node':<30} {(extract_top_node(mv_lines) if mv_lines else 'N/A'):>20} {(extract_top_node(raw_lines) if raw_lines else 'N/A'):>20}",
        f"  {'JOINs required':<30} {'None (pre-computed)':>20} {'5 LEFT JOINs':>20}",
        f"  {'Aggregation at query time':<30} {'No':>20} {'Yes':>20}",
        "",
    ]

    if mv_exec_ms is not None and raw_exec_ms is not None and mv_exec_ms > 0:
        speedup = raw_exec_ms / mv_exec_ms
        lines += [
            f"  Speedup factor: {speedup:.1f}x faster with the materialized view",
            f"  ({raw_exec_ms} ms → {mv_exec_ms} ms)",
            "",
        ]

    lines += [
        "WHY THE MV IS FASTER:",
        "  The materialized view stores the fully aggregated result set on disk.",
        "  A SELECT against it is a single sequential scan of 6 rows — no JOINs,",
        "  no GROUP BY, no DISTINCT counting across hundreds of incident rows.",
        "  The raw query must re-execute 5 LEFT JOINs and compute COUNT(DISTINCT …)",
        "  across all incidents/postmortems/action_items every single time.",
        "",
    ]

    # -----------------------------------------------------------------------
    # Step 3 — Refresh strategy
    # -----------------------------------------------------------------------
    lines += [
        SEP2,
        "STEP 3: REFRESH STRATEGY",
        SEP2,
        "",
        "Command:",
        "  REFRESH MATERIALIZED VIEW CONCURRENTLY mv_analytics_summary;",
        "",
        "When to refresh:",
        "  - After bulk incident imports (seed runs, ETL jobs)",
        "  - On a schedule: every 5 minutes via pg_cron or an external scheduler",
        "  - Triggered by application after a new incident is closed/resolved",
        "",
        "CONCURRENTLY explained:",
        "  Without CONCURRENTLY: MV is locked for reads during refresh.",
        "  With    CONCURRENTLY: Old data remains readable while new data is built",
        "                        in the background; requires a UNIQUE index (created).",
        "  Trade-off: CONCURRENTLY is slightly slower than a plain REFRESH, but",
        "             it keeps the dashboard available at all times.",
        "",
        "Staleness trade-off:",
        "  With a 5-minute refresh interval, analytics data may lag up to 5 minutes.",
        f"  Raw query execution time: {fmt(raw_exec_ms)} | MV query time: {fmt(mv_exec_ms)}",
        "  At production scale (millions of rows), the raw query could take seconds;",
        "  the MV query stays sub-millisecond regardless of data volume.",
        "",
        "pg_cron example (if extension is installed):",
        "  SELECT cron.schedule(",
        "    'refresh-mv-analytics',",
        "    '*/5 * * * *',",
        "    'REFRESH MATERIALIZED VIEW CONCURRENTLY mv_analytics_summary'",
        "  );",
        "",
    ]

    lines += [SEP, "END OF MATERIALIZED VIEW REPORT", SEP, ""]

    # -----------------------------------------------------------------------
    # Write file
    # -----------------------------------------------------------------------
    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    cur.close()
    conn.close()
    print(f"\nDone. Output saved to:\n  {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
