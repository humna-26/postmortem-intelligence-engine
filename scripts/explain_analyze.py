"""
explain_analyze.py
------------------
Runs EXPLAIN ANALYZE on key PostMortem queries and saves formatted output to
docs/explain_analyze_output.txt

CS-236 Advanced Database Management Systems | NUST SEECS | Spring 2026
"""

import os
import re
import psycopg2
import psycopg2.extras
from datetime import datetime

# ---------------------------------------------------------------------------
# Connection config
# ---------------------------------------------------------------------------
DB_CONFIG = {
    "host":     "localhost",
    "dbname":   "postmortem",
    "user":     "postgres",
    "password": "Nayapay123",
}

OUTPUT_FILE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "docs", "explain_analyze_output.txt"
)

SEP  = "=" * 80
SEP2 = "-" * 80


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def connect():
    return psycopg2.connect(**DB_CONFIG)


def run_explain(cur, sql: str) -> list[str]:
    """Execute EXPLAIN ANALYZE and return lines."""
    cur.execute(sql)
    return [row[0] for row in cur.fetchall()]


def parse_plan_meta(lines: list[str]) -> dict:
    """Pull scan type, cost, actual time, and index from the plan text."""
    meta = {
        "scan_type": "Unknown",
        "total_cost": "Unknown",
        "exec_time":  "Unknown",
        "index_used": "none",
    }
    for line in lines:
        # Execution time
        m = re.search(r"Execution Time:\s*([\d.]+)\s*ms", line)
        if m:
            meta["exec_time"] = m.group(1) + " ms"
        # Planning time
        # Total cost from the first arrow node
        m = re.search(r"\.\.\s+\(cost=[\d.]+\.\.([\d.]+)", line)
        if m and meta["total_cost"] == "Unknown":
            # look for the outermost node (fewest leading spaces)
            pass
        # Cost on first plan node (2 spaces indent = top node)
        m = re.search(r"^\s{0,4}->?\s*(\w[\w ]+?)\s+on\s+\S+.*cost=[\d.]+\.\.([\d.]+)", line)
        if m and meta["total_cost"] == "Unknown":
            meta["scan_type"] = m.group(1).strip()
            meta["total_cost"] = m.group(2)
        # Top-level cost (no arrow)
        m = re.search(r"^\s+\w.*\(cost=[\d.]+\.\.([\d.]+).*rows=", line)
        if m and meta["total_cost"] == "Unknown":
            meta["total_cost"] = m.group(1)
        # Index name
        m = re.search(r"Index (?:Scan|Only Scan|Cond).*using\s+(\w+)", line, re.IGNORECASE)
        if m:
            meta["index_used"] = m.group(1)
        m2 = re.search(r"using\s+(idx_\w+|pk_\w+|\w+_pkey)", line, re.IGNORECASE)
        if m2:
            meta["index_used"] = m2.group(1)
        # Scan type from any line mentioning Seq/Index/Bitmap
        for stype in ("Seq Scan", "Index Scan", "Index Only Scan",
                      "Bitmap Index Scan", "Bitmap Heap Scan", "Hash Join",
                      "Nested Loop", "Merge Join", "Hash"):
            if stype in line and meta["scan_type"] == "Unknown":
                meta["scan_type"] = stype
    return meta


def format_plan_block(lines: list[str]) -> str:
    return "\n".join(lines)


def section_header(n: int, title: str) -> str:
    return f"\n{SEP}\nQUERY {n}: {title}\n{SEP}\n"


def write_query_block(f, n: int, title: str, sql: str, plan_lines: list[str], extra_notes: str = ""):
    meta = parse_plan_meta(plan_lines)
    f.write(section_header(n, title))
    f.write("SQL:\n")
    f.write(sql.strip() + "\n\n")
    f.write("EXECUTION PLAN:\n")
    f.write(format_plan_block(plan_lines) + "\n\n")
    f.write("ANALYSIS:\n")
    f.write(f"  - Scan type:      {meta['scan_type']}\n")
    f.write(f"  - Total cost:     {meta['total_cost']}\n")
    f.write(f"  - Execution time: {meta['exec_time']}\n")
    f.write(f"  - Index used:     {meta['index_used']}\n")
    if extra_notes:
        f.write(f"  - Notes:          {extra_notes}\n")
    f.write(SEP + "\n")


def extract_exec_ms(lines: list[str]) -> float | None:
    for line in lines:
        m = re.search(r"Execution Time:\s*([\d.]+)\s*ms", line)
        if m:
            return float(m.group(1))
    return None


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    os.makedirs(os.path.dirname(OUTPUT_FILE), exist_ok=True)

    print(f"Connecting to PostgreSQL …")
    conn = connect()
    conn.set_session(readonly=False, autocommit=True)
    cur = conn.cursor()

    print(f"Writing output to: {OUTPUT_FILE}")

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:

        # -------------------------------------------------------------------
        # File header
        # -------------------------------------------------------------------
        f.write(SEP + "\n")
        f.write("PostMortem — EXPLAIN ANALYZE Query Analysis\n")
        f.write("CS-236 Advanced Database Management Systems | NUST SEECS | Spring 2026\n")
        f.write(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write(f"Database: {DB_CONFIG['dbname']} @ {DB_CONFIG['host']}\n")
        f.write(SEP + "\n\n")

        # -------------------------------------------------------------------
        # Query 1 — Active incidents (partial index)
        # -------------------------------------------------------------------
        print("Running Query 1: Active incidents view …")
        sql_q1 = """EXPLAIN ANALYZE
SELECT i.incident_id, i.title, i.severity, i.status, s.service_name, u.full_name
FROM incidents i
JOIN services s ON i.service_id = s.service_id
JOIN users u ON i.assigned_to = u.user_id
WHERE i.status NOT IN ('closed', 'resolved');"""
        try:
            lines1 = run_explain(cur, sql_q1)
            write_query_block(
                f, 1,
                "Active Incidents View (uses partial index idx_incidents_active)",
                sql_q1, lines1,
                "Partial index idx_incidents_active covers status NOT IN ('closed'). "
                "Planner may choose Index Scan / Bitmap Heap Scan over this index."
            )
        except Exception as e:
            f.write(section_header(1, "Active Incidents View"))
            f.write(f"ERROR: {e}\n{SEP}\n")
            print(f"  [ERROR] {e}")

        # -------------------------------------------------------------------
        # Query 2 — Before / After partial index comparison
        # -------------------------------------------------------------------
        print("Running Query 2: Before/After partial index comparison …")
        sql_base = """EXPLAIN ANALYZE
SELECT i.incident_id, i.title, i.severity, i.status, s.service_name, u.full_name
FROM incidents i
JOIN services s ON i.service_id = s.service_id
JOIN users u ON i.assigned_to = u.user_id
WHERE i.status NOT IN ('closed', 'resolved');"""

        f.write(section_header(2, "Active Incidents — WITHOUT vs WITH Partial Index Comparison"))
        f.write("SQL:\n")
        f.write(sql_base.strip() + "\n\n")

        # ---- WITHOUT index ----
        try:
            cur.execute("DROP INDEX IF EXISTS idx_incidents_status_partial;")
            print("  Dropped idx_incidents_status_partial (if existed) …")
            lines_no_idx = run_explain(cur, sql_base)
            t_no_idx = extract_exec_ms(lines_no_idx)

            f.write("--- WITHOUT idx_incidents_status_partial ---\n")
            f.write("(Index dropped; planner must rely on seq scan or other indexes)\n\n")
            f.write("EXECUTION PLAN:\n")
            f.write(format_plan_block(lines_no_idx) + "\n")
            f.write(f"\nExecution time: {t_no_idx} ms\n\n")
        except Exception as e:
            f.write(f"ERROR (without index): {e}\n\n")
            lines_no_idx = []
            t_no_idx = None
            print(f"  [ERROR without index] {e}")

        # ---- WITH index ----
        try:
            cur.execute(
                "CREATE INDEX IF NOT EXISTS idx_incidents_status_partial "
                "ON incidents(status) WHERE status NOT IN ('closed', 'resolved');"
            )
            print("  Created idx_incidents_status_partial …")
            lines_with_idx = run_explain(cur, sql_base)
            t_with_idx = extract_exec_ms(lines_with_idx)

            f.write("--- WITH idx_incidents_status_partial ---\n")
            f.write("(Partial index on status WHERE NOT IN ('closed','resolved'))\n\n")
            f.write("EXECUTION PLAN:\n")
            f.write(format_plan_block(lines_with_idx) + "\n")
            f.write(f"\nExecution time: {t_with_idx} ms\n\n")
        except Exception as e:
            f.write(f"ERROR (with index): {e}\n\n")
            lines_with_idx = []
            t_with_idx = None
            print(f"  [ERROR with index] {e}")

        # ---- Comparison ----
        if t_no_idx is not None and t_with_idx is not None:
            if t_no_idx > 0:
                improvement_pct = ((t_no_idx - t_with_idx) / t_no_idx) * 100
                direction = "faster" if improvement_pct > 0 else "slower (planner chose different path)"
                f.write(f"IMPROVEMENT: {t_no_idx} ms → {t_with_idx} ms "
                        f"({abs(improvement_pct):.1f}% {direction})\n")
            else:
                f.write(f"IMPROVEMENT: {t_no_idx} ms → {t_with_idx} ms\n")

        meta2_no  = parse_plan_meta(lines_no_idx)  if lines_no_idx  else {}
        meta2_yes = parse_plan_meta(lines_with_idx) if lines_with_idx else {}
        f.write("\nANALYSIS:\n")
        f.write(f"  - Without index scan type: {meta2_no.get('scan_type','N/A')}\n")
        f.write(f"  - With index scan type:    {meta2_yes.get('scan_type','N/A')}\n")
        f.write("  - Notes: Partial indexes reduce the index size to only active rows, "
                "lowering both index scan and maintenance overhead.\n")
        f.write(SEP + "\n")

        # -------------------------------------------------------------------
        # Query 3 — Composite index (severity + status)
        # -------------------------------------------------------------------
        print("Running Query 3: Composite index (severity + status) …")
        sql_q3 = """EXPLAIN ANALYZE
SELECT * FROM incidents
WHERE severity = 'P1' AND status = 'open'
ORDER BY detected_at DESC;"""
        try:
            lines3 = run_explain(cur, sql_q3)
            write_query_block(
                f, 3,
                "Incident Search — Composite Index (severity + status)",
                sql_q3, lines3,
                "idx_incidents_severity_date covers (severity, detected_at DESC). "
                "Combined with status filter, planner may use Bitmap Index Scan."
            )
        except Exception as e:
            f.write(section_header(3, "Composite Index Search"))
            f.write(f"ERROR: {e}\n{SEP}\n")
            print(f"  [ERROR] {e}")

        # -------------------------------------------------------------------
        # Query 4 — Recursive CTE blast radius
        # -------------------------------------------------------------------
        print("Running Query 4: Recursive CTE blast radius …")
        try:
            cur.execute(
                "SELECT upstream_id FROM service_dependencies "
                "GROUP BY upstream_id ORDER BY COUNT(*) DESC LIMIT 1;"
            )
            row = cur.fetchone()
            if row:
                picked_id = row[0]
                print(f"  Using upstream service_id = {picked_id}")
            else:
                # Fallback: pick first service
                cur.execute("SELECT service_id FROM services LIMIT 1;")
                row = cur.fetchone()
                picked_id = row[0] if row else 1
                print(f"  No dependencies found; using service_id = {picked_id} as fallback")

            sql_q4 = f"""EXPLAIN ANALYZE
WITH RECURSIVE affected AS (
    SELECT downstream_id FROM service_dependencies WHERE upstream_id = {picked_id}
    UNION ALL
    SELECT sd.downstream_id
    FROM service_dependencies sd
    JOIN affected a ON sd.upstream_id = a.downstream_id
)
SELECT DISTINCT s.service_name, s.criticality
FROM affected a
JOIN services s ON a.downstream_id = s.service_id;"""

            lines4 = run_explain(cur, sql_q4)
            write_query_block(
                f, 4,
                f"Recursive CTE — Blast Radius for service_id={picked_id}",
                sql_q4, lines4,
                "Recursive CTE traverses service_dependencies graph. "
                "idx_deps_upstream/idx_deps_downstream used for JOIN lookups. "
                "WorkTable Scan is normal for recursive CTEs."
            )
        except Exception as e:
            f.write(section_header(4, "Recursive CTE Blast Radius"))
            f.write(f"ERROR: {e}\n{SEP}\n")
            print(f"  [ERROR] {e}")

        # -------------------------------------------------------------------
        # Query 5 — Team dashboard aggregate
        # -------------------------------------------------------------------
        print("Running Query 5: Team dashboard aggregate …")
        sql_q5 = """EXPLAIN ANALYZE
SELECT t.team_id, t.team_name,
    COUNT(DISTINCT i.incident_id) AS total_incidents,
    COUNT(DISTINCT CASE WHEN i.status NOT IN ('closed','resolved') THEN i.incident_id END) AS open_incidents,
    ROUND(AVG(EXTRACT(EPOCH FROM (i.resolved_at - i.detected_at))/60)) AS avg_mttr_minutes
FROM teams t
LEFT JOIN services s ON s.team_id = t.team_id
LEFT JOIN incidents i ON i.service_id = s.service_id
GROUP BY t.team_id, t.team_name;"""
        try:
            lines5 = run_explain(cur, sql_q5)
            write_query_block(
                f, 5,
                "Team Dashboard View — GROUP BY with Multi-table JOIN",
                sql_q5, lines5,
                "Hash Aggregate expected for GROUP BY. Hash Join likely for "
                "teams→services→incidents chain. idx_services_team and "
                "idx_incidents_service_status assist the JOINs."
            )
        except Exception as e:
            f.write(section_header(5, "Team Dashboard Aggregate"))
            f.write(f"ERROR: {e}\n{SEP}\n")
            print(f"  [ERROR] {e}")

        # -------------------------------------------------------------------
        # Query 6 — Correlated subquery (overdue action items)
        # -------------------------------------------------------------------
        print("Running Query 6: Overdue action items correlated subquery …")
        sql_q6 = """EXPLAIN ANALYZE
SELECT i.incident_id, i.title, i.severity
FROM incidents i
WHERE EXISTS (
    SELECT 1 FROM postmortems p
    JOIN action_items ai ON ai.postmortem_id = p.postmortem_id
    WHERE p.incident_id = i.incident_id
    AND ai.status = 'open'
    AND ai.deadline < NOW()
);"""
        try:
            lines6 = run_explain(cur, sql_q6)
            write_query_block(
                f, 6,
                "Correlated Subquery — Incidents with Overdue Action Items",
                sql_q6, lines6,
                "EXISTS subquery; planner may rewrite as Hash Semi Join. "
                "idx_action_items_overdue (partial on deadline,status WHERE NOT completed/cancelled) "
                "should accelerate the inner scan."
            )
        except Exception as e:
            f.write(section_header(6, "Correlated Subquery — Overdue Action Items"))
            f.write(f"ERROR: {e}\n{SEP}\n")
            print(f"  [ERROR] {e}")

        # -------------------------------------------------------------------
        # Query 7 — SLA compliance check
        # -------------------------------------------------------------------
        print("Running Query 7: SLA compliance check …")
        sql_q7 = """EXPLAIN ANALYZE
SELECT i.incident_id, i.severity, i.status,
    EXTRACT(EPOCH FROM (i.acknowledged_at - i.detected_at))/60 AS ack_minutes,
    sc.max_acknowledge_min,
    CASE WHEN EXTRACT(EPOCH FROM (i.acknowledged_at - i.detected_at))/60 <= sc.max_acknowledge_min
         THEN 'MET' ELSE 'BREACHED' END AS sla_status
FROM incidents i
JOIN sla_config sc ON i.severity = sc.severity
WHERE i.acknowledged_at IS NOT NULL;"""
        try:
            lines7 = run_explain(cur, sql_q7)
            write_query_block(
                f, 7,
                "SLA Compliance Check — ACK Time vs SLA Threshold",
                sql_q7, lines7,
                "sla_config is tiny (4 rows = 4 severity levels) so Hash Join is expected. "
                "Filter on acknowledged_at IS NOT NULL eliminates unacked incidents. "
                "No dedicated index on acknowledged_at — Seq Scan likely but acceptable "
                "given small table or combined with existing partial indexes."
            )
        except Exception as e:
            f.write(section_header(7, "SLA Compliance Check"))
            f.write(f"ERROR: {e}\n{SEP}\n")
            print(f"  [ERROR] {e}")

        # -------------------------------------------------------------------
        # Footer
        # -------------------------------------------------------------------
        f.write("\n" + SEP + "\n")
        f.write("END OF EXPLAIN ANALYZE REPORT\n")
        f.write(SEP + "\n")

    cur.close()
    conn.close()
    print(f"\nDone. Output saved to:\n  {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
