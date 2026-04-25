"""
transaction_demo.py
-------------------
Demonstrates SERIALIZABLE isolation level with two realistic concurrent scenarios:

  Scenario 1 — Two engineers simultaneously acknowledging the same incident.
  Scenario 2 — Two engineers simultaneously marking the same action item as done.

Uses actual concurrent connections via Python threading + synchronisation Events
so the interleaving is real, not simulated.

CS-236 Advanced Database Management Systems | NUST SEECS | Spring 2026
"""

import os
import threading
import psycopg2
import psycopg2.extensions
import psycopg2.errors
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
    "docs", "transaction_demo_output.txt"
)

SEP = "=" * 80


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def ts() -> str:
    """Current timestamp string for logging."""
    return datetime.now().strftime("%H:%M:%S.%f")[:-3]


def connect_serializable() -> psycopg2.extensions.connection:
    conn = psycopg2.connect(**DB_CONFIG)
    conn.autocommit = False
    conn.set_isolation_level(psycopg2.extensions.ISOLATION_LEVEL_SERIALIZABLE)
    return conn


def plain_connect() -> psycopg2.extensions.connection:
    conn = psycopg2.connect(**DB_CONFIG)
    conn.autocommit = True
    return conn


# ---------------------------------------------------------------------------
# Scenario 1 — Concurrent incident acknowledgement
# ---------------------------------------------------------------------------

def run_scenario_1(output_lines: list, incident_id: int, incident_title: str):
    """
    Engineer A and Engineer B both try to acknowledge the same incident.
    A commits first; B's commit should raise SerializationFailure.
    """
    log = output_lines.append  # shorthand

    log(f"\n{'-' * 60}")
    log(f"SCENARIO 1: Concurrent Incident Acknowledgement")
    log(f"Target incident: #{incident_id} — {incident_title} (Status: open)")
    log(f"{'-' * 60}\n")

    # Events to control interleaving
    e_a_read   = threading.Event()   # A has read, B may now read
    e_b_read   = threading.Event()   # B has read, A may now update
    e_a_commit = threading.Event()   # A has committed, B may now try
    result_a   = {}
    result_b   = {}

    def engineer_a():
        conn = None
        try:
            conn = connect_serializable()
            cur  = conn.cursor()

            log(f"[{ts()}] [Engineer A] BEGIN TRANSACTION ISOLATION LEVEL SERIALIZABLE")
            cur.execute("BEGIN")

            cur.execute(
                "SELECT incident_id, title, status FROM incidents WHERE incident_id = %s FOR UPDATE",
                (incident_id,)
            )
            row = cur.fetchone()
            log(f"[{ts()}] [Engineer A] READ: Incident #{row[0]} — '{row[1]}' | status = '{row[2]}'")
            result_a["read_status"] = row[2]

            e_a_read.set()   # signal B to read
            e_b_read.wait()  # wait for B to also read

            # Now update
            cur.execute(
                "UPDATE incidents SET status = 'acknowledged', acknowledged_at = NOW() "
                "WHERE incident_id = %s",
                (incident_id,)
            )
            log(f"[{ts()}] [Engineer A] UPDATE: Setting status = 'acknowledged', acknowledged_at = NOW()")

            conn.commit()
            log(f"[{ts()}] [Engineer A] COMMIT: SUCCESS")
            result_a["committed"] = True
            e_a_commit.set()

        except Exception as ex:
            log(f"[{ts()}] [Engineer A] ERROR: {ex}")
            result_a["committed"] = False
            result_a["error"] = str(ex)
            if conn:
                conn.rollback()
            e_a_commit.set()
        finally:
            if conn:
                conn.close()

    def engineer_b():
        conn = None
        try:
            e_a_read.wait()  # wait for A to read first

            conn = connect_serializable()
            cur  = conn.cursor()

            log(f"[{ts()}] [Engineer B] BEGIN TRANSACTION ISOLATION LEVEL SERIALIZABLE")
            cur.execute("BEGIN")

            cur.execute(
                "SELECT incident_id, title, status FROM incidents WHERE incident_id = %s",
                (incident_id,)
            )
            row = cur.fetchone()
            log(f"[{ts()}] [Engineer B] READ: Incident #{row[0]} — '{row[1]}' | status = '{row[2]}' "
                f"(snapshot read — may be stale after A commits)")
            result_b["read_status"] = row[2]

            e_b_read.set()    # signal A it may update
            e_a_commit.wait() # wait for A to commit first

            # Now try the same update
            log(f"[{ts()}] [Engineer B] UPDATE: Attempting to set status = 'acknowledged'")
            cur.execute(
                "UPDATE incidents SET status = 'acknowledged', acknowledged_at = NOW() "
                "WHERE incident_id = %s",
                (incident_id,)
            )

            conn.commit()
            log(f"[{ts()}] [Engineer B] COMMIT: SUCCESS (unexpected — should have failed!)")
            result_b["committed"] = True

        except psycopg2.errors.SerializationFailure as sf:
            log(f"[{ts()}] [Engineer B] COMMIT: FAILED — serialization error")
            log(f"[{ts()}] [Engineer B] Error: {sf.pgcode} — {str(sf).strip()}")
            result_b["committed"] = False
            result_b["serialization_failure"] = True
            if conn:
                conn.rollback()
            log(f"[{ts()}] [Engineer B] ROLLBACK performed — transaction aborted")
        except Exception as ex:
            log(f"[{ts()}] [Engineer B] UNEXPECTED ERROR: {ex}")
            result_b["committed"] = False
            result_b["error"] = str(ex)
            if conn:
                conn.rollback()
        finally:
            if conn:
                conn.close()

    # Run both threads
    ta = threading.Thread(target=engineer_a, name="EngineerA")
    tb = threading.Thread(target=engineer_b, name="EngineerB")
    ta.start()
    tb.start()
    ta.join()
    tb.join()

    # Final state check
    check_conn = plain_connect()
    check_cur  = check_conn.cursor()
    check_cur.execute(
        "SELECT status, acknowledged_at FROM incidents WHERE incident_id = %s",
        (incident_id,)
    )
    final = check_cur.fetchone()
    check_cur.close()
    check_conn.close()

    log(f"\n{'—' * 40}")
    log(f"RESULT")
    log(f"{'—' * 40}")
    log(f"  Incident #{incident_id} final status : {final[0]}")
    log(f"  acknowledged_at                     : {final[1]}")
    if result_a.get("committed") and not result_b.get("committed"):
        log(f"  Engineer A committed successfully — status is now '{final[0]}'.")
        log(f"  Engineer B's transaction was ROLLED BACK — serialization error caught.")
        log(f"\n  Outcome: CORRECT. SERIALIZABLE isolation prevented double-acknowledgement.")
    elif result_a.get("committed") and result_b.get("committed"):
        log(f"  Both transactions committed (planner did not detect conflict — possible if")
        log(f"  sequential execution occurred). Final state is consistent.")
    else:
        log(f"  Unexpected outcome. Check log above for details.")

    log(f"\n  Why this matters: Without SERIALIZABLE isolation, both engineers could")
    log(f"  simultaneously acknowledge the same incident, corrupting the SLA timeline.")


# ---------------------------------------------------------------------------
# Scenario 2 — Concurrent action item completion
# ---------------------------------------------------------------------------

def run_scenario_2(output_lines: list, action_id: int, action_desc: str):
    """
    Person X and Person Y both try to mark the same action item as 'completed'.
    X commits first; Y's commit should raise SerializationFailure.
    """
    log = output_lines.append

    log(f"\n{'-' * 60}")
    log(f"SCENARIO 2: Concurrent Action Item Completion")
    log(f"Target action item: #{action_id} — {action_desc[:60]} (Status: open)")
    log(f"{'-' * 60}\n")

    e_x_read   = threading.Event()
    e_y_read   = threading.Event()
    e_x_commit = threading.Event()
    result_x   = {}
    result_y   = {}

    def person_x():
        conn = None
        try:
            conn = connect_serializable()
            cur  = conn.cursor()

            log(f"[{ts()}] [Person X] BEGIN TRANSACTION ISOLATION LEVEL SERIALIZABLE")
            cur.execute("BEGIN")

            cur.execute(
                "SELECT action_id, description, status FROM action_items "
                "WHERE action_id = %s FOR UPDATE",
                (action_id,)
            )
            row = cur.fetchone()
            log(f"[{ts()}] [Person X] READ: Action #{row[0]} | status = '{row[2]}'")
            result_x["read_status"] = row[2]

            e_x_read.set()
            e_y_read.wait()

            cur.execute(
                "UPDATE action_items SET status = 'completed', completed_at = NOW() "
                "WHERE action_id = %s",
                (action_id,)
            )
            log(f"[{ts()}] [Person X] UPDATE: Setting status = 'completed', completed_at = NOW()")

            conn.commit()
            log(f"[{ts()}] [Person X] COMMIT: SUCCESS")
            result_x["committed"] = True
            e_x_commit.set()

        except Exception as ex:
            log(f"[{ts()}] [Person X] ERROR: {ex}")
            result_x["committed"] = False
            if conn:
                conn.rollback()
            e_x_commit.set()
        finally:
            if conn:
                conn.close()

    def person_y():
        conn = None
        try:
            e_x_read.wait()

            conn = connect_serializable()
            cur  = conn.cursor()

            log(f"[{ts()}] [Person Y] BEGIN TRANSACTION ISOLATION LEVEL SERIALIZABLE")
            cur.execute("BEGIN")

            cur.execute(
                "SELECT action_id, description, status FROM action_items "
                "WHERE action_id = %s",
                (action_id,)
            )
            row = cur.fetchone()
            log(f"[{ts()}] [Person Y] READ: Action #{row[0]} | status = '{row[2]}' "
                f"(snapshot — may be stale after X commits)")
            result_y["read_status"] = row[2]

            e_y_read.set()
            e_x_commit.wait()

            log(f"[{ts()}] [Person Y] UPDATE: Attempting to set status = 'completed'")
            cur.execute(
                "UPDATE action_items SET status = 'completed', completed_at = NOW() "
                "WHERE action_id = %s",
                (action_id,)
            )

            conn.commit()
            log(f"[{ts()}] [Person Y] COMMIT: SUCCESS (unexpected!)")
            result_y["committed"] = True

        except psycopg2.errors.SerializationFailure as sf:
            log(f"[{ts()}] [Person Y] COMMIT: FAILED — serialization error")
            log(f"[{ts()}] [Person Y] Error: {sf.pgcode} — {str(sf).strip()}")
            result_y["committed"] = False
            result_y["serialization_failure"] = True
            if conn:
                conn.rollback()
            log(f"[{ts()}] [Person Y] ROLLBACK performed — transaction aborted")
        except Exception as ex:
            log(f"[{ts()}] [Person Y] UNEXPECTED ERROR: {ex}")
            result_y["committed"] = False
            if conn:
                conn.rollback()
        finally:
            if conn:
                conn.close()

    tx = threading.Thread(target=person_x, name="PersonX")
    ty = threading.Thread(target=person_y, name="PersonY")
    tx.start()
    ty.start()
    tx.join()
    ty.join()

    # Final state
    check_conn = plain_connect()
    check_cur  = check_conn.cursor()
    check_cur.execute(
        "SELECT status, completed_at FROM action_items WHERE action_id = %s",
        (action_id,)
    )
    final = check_cur.fetchone()
    check_cur.close()
    check_conn.close()

    log(f"\n{'—' * 40}")
    log(f"RESULT")
    log(f"{'—' * 40}")
    log(f"  Action #{action_id} final status : {final[0]}")
    log(f"  completed_at                    : {final[1]}")
    if result_x.get("committed") and not result_y.get("committed"):
        log(f"  Person X completed the action item.")
        log(f"  Person Y's transaction was ROLLED BACK — serialization error caught.")
        log(f"\n  Outcome: CORRECT. Duplicate completion prevented by SERIALIZABLE isolation.")
    else:
        log(f"  Outcome may be unexpected — review log above.")

    log(f"\n  Why this matters: Action item completion updates audit trails and triggers")
    log(f"  post-mortem progress tracking. Duplicate 'completions' would break reporting.")


# ---------------------------------------------------------------------------
# Reset helpers (restore test data after demo)
# ---------------------------------------------------------------------------

def reset_incident(incident_id: int):
    conn = plain_connect()
    cur  = conn.cursor()
    try:
        cur.execute(
            "UPDATE incidents SET status = 'open', acknowledged_at = NULL "
            "WHERE incident_id = %s",
            (incident_id,)
        )
        print(f"  Reset incident #{incident_id} back to 'open'")
    except Exception as e:
        print(f"  Warning: could not reset incident #{incident_id}: {e}")
    finally:
        cur.close()
        conn.close()


def reset_action_item(action_id: int):
    conn = plain_connect()
    cur  = conn.cursor()
    try:
        cur.execute(
            "UPDATE action_items SET status = 'open', completed_at = NULL "
            "WHERE action_id = %s",
            (action_id,)
        )
        print(f"  Reset action_item #{action_id} back to 'open'")
    except Exception as e:
        print(f"  Warning: could not reset action_item #{action_id}: {e}")
    finally:
        cur.close()
        conn.close()


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    os.makedirs(os.path.dirname(OUTPUT_FILE), exist_ok=True)

    print("Connecting to PostgreSQL …")
    setup_conn = plain_connect()
    setup_cur  = setup_conn.cursor()

    # ---- Find a target incident ----
    setup_cur.execute(
        "SELECT incident_id, title FROM incidents WHERE status = 'open' LIMIT 1"
    )
    inc_row = setup_cur.fetchone()
    if not inc_row:
        # No open incidents — try acknowledged
        setup_cur.execute(
            "SELECT incident_id, title FROM incidents WHERE status != 'closed' LIMIT 1"
        )
        inc_row = setup_cur.fetchone()
    if not inc_row:
        print("ERROR: No suitable incidents found in the database. Seed data first.")
        return
    incident_id, incident_title = inc_row
    print(f"  Target incident: #{incident_id} — {incident_title}")

    # Ensure it is 'open' for the demo
    setup_cur.execute(
        "UPDATE incidents SET status = 'open', acknowledged_at = NULL "
        "WHERE incident_id = %s",
        (incident_id,)
    )

    # ---- Find a target action item ----
    setup_cur.execute(
        "SELECT action_id, description FROM action_items WHERE status = 'open' LIMIT 1"
    )
    ai_row = setup_cur.fetchone()
    if not ai_row:
        setup_cur.execute(
            "SELECT action_id, description FROM action_items LIMIT 1"
        )
        ai_row = setup_cur.fetchone()
    if not ai_row:
        print("WARNING: No action items found — Scenario 2 will be skipped.")
    else:
        action_id, action_desc = ai_row
        print(f"  Target action item: #{action_id} — {action_desc[:50]}")
        # Reset to open
        setup_cur.execute(
            "UPDATE action_items SET status = 'open', completed_at = NULL "
            "WHERE action_id = %s",
            (action_id,)
        )

    setup_cur.close()
    setup_conn.close()

    # ---- Collect output ----
    output_lines = []
    output_lines.append(SEP)
    output_lines.append("TRANSACTION DEMO: SERIALIZABLE Isolation Level")
    output_lines.append("PostMortem — CS-236 Advanced Database Management Systems")
    output_lines.append("NUST SEECS | Spring 2026")
    output_lines.append(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    output_lines.append(SEP)
    output_lines.append("")
    output_lines.append(
        "Scenario overview: Two concurrent users attempt identical write operations\n"
        "on the same row. With SERIALIZABLE isolation, PostgreSQL's SSI (Serializable\n"
        "Snapshot Isolation) detects the conflict and aborts the second transaction\n"
        "with ERROR 40001: could not serialize access due to concurrent update.\n"
        "This prevents phantom writes, lost updates, and double-processing."
    )

    # ---- Scenario 1 ----
    print("\nRunning Scenario 1: Concurrent incident acknowledgement …")
    run_scenario_1(output_lines, incident_id, incident_title)
    reset_incident(incident_id)

    # ---- Scenario 2 ----
    if ai_row:
        print("\nRunning Scenario 2: Concurrent action item completion …")
        run_scenario_2(output_lines, action_id, action_desc)
        reset_action_item(action_id)

    # ---- Isolation level explanation ----
    output_lines.append(f"\n{SEP}")
    output_lines.append("ISOLATION LEVEL REFERENCE")
    output_lines.append(SEP)
    output_lines.append("""
┌─────────────────────────────────────────────────────────────────────────┐
│  PostgreSQL Isolation Levels and Anomaly Prevention                     │
├──────────────────────┬───────────┬────────────┬────────────────────────┤
│  Isolation Level     │ Dirty     │ Non-repeat │ Phantom /              │
│                      │ Read      │ Read       │ Serialization Anomaly  │
├──────────────────────┼───────────┼────────────┼────────────────────────┤
│  READ UNCOMMITTED    │ possible* │ possible   │ possible               │
│  READ COMMITTED      │ prevented │ possible   │ possible               │
│  REPEATABLE READ     │ prevented │ prevented  │ possible*              │
│  SERIALIZABLE (SSI)  │ prevented │ prevented  │ prevented              │
└──────────────────────┴───────────┴────────────┴────────────────────────┘
  * PostgreSQL treats READ UNCOMMITTED as READ COMMITTED.
  * PostgreSQL REPEATABLE READ prevents phantoms too (unlike SQL standard).

  SERIALIZABLE uses Serializable Snapshot Isolation (SSI) — a lock-free
  algorithm that tracks read/write dependencies between transactions and
  aborts a transaction when a serialization anomaly is detected.

  Error code: 40001 (serialization_failure)
  Client must: ROLLBACK and retry the transaction from scratch.
""")
    output_lines.append(SEP)
    output_lines.append("END OF TRANSACTION DEMO")
    output_lines.append(SEP)

    # ---- Write file ----
    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        f.write("\n".join(output_lines) + "\n")

    print(f"\nDone. Output saved to:\n  {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
