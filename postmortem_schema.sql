-- ============================================================================
-- POSTMORTEM: Incident Post-Mortem Intelligence Engine
-- PostgreSQL Schema (Relational Layer)
-- CS-236 Advanced Database Management Systems | NUST SEECS | Spring 2026
-- ============================================================================

-- Drop tables in reverse dependency order (for re-runability)
DROP TABLE IF EXISTS incident_audit_log CASCADE;
DROP TABLE IF EXISTS escalation_policies CASCADE;
DROP TABLE IF EXISTS incident_tags CASCADE;
DROP TABLE IF EXISTS tags CASCADE;
DROP TABLE IF EXISTS action_items CASCADE;
DROP TABLE IF EXISTS postmortems CASCADE;
DROP TABLE IF EXISTS incident_timeline CASCADE;
DROP TABLE IF EXISTS incidents CASCADE;
DROP TABLE IF EXISTS service_dependencies CASCADE;
DROP TABLE IF EXISTS services CASCADE;
DROP TABLE IF EXISTS role_change_log CASCADE;
DROP TABLE IF EXISTS users CASCADE;
DROP TABLE IF EXISTS teams CASCADE;
DROP TABLE IF EXISTS departments CASCADE;
DROP TABLE IF EXISTS sla_config CASCADE;

-- ============================================================================
-- 1. DEPARTMENTS
-- Top-level organizational units above teams
-- ============================================================================
CREATE TABLE departments (
    department_id   SERIAL PRIMARY KEY,
    department_name VARCHAR(100) UNIQUE NOT NULL,
    description     TEXT,
    manager_id      INTEGER,  -- FK added after users table; references users(user_id)
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_departments_manager ON departments(manager_id);

-- ============================================================================
-- 2. TEAMS
-- Engineering teams that own services; belong to a department
-- ============================================================================
CREATE TABLE teams (
    team_id         SERIAL PRIMARY KEY,
    team_name       VARCHAR(100) NOT NULL UNIQUE,
    slack_channel   VARCHAR(100),
    department_id   INTEGER REFERENCES departments(department_id),
    created_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_teams_department ON teams(department_id);

-- ============================================================================
-- 3. USERS
-- Engineers, managers, on-call responders
-- Role hierarchy: admin > manager > lead > senior_engineer > engineer
-- admin:           CTO/VP-level, no team, no department, god-mode
-- manager:         Department head, team_id=NULL, belongs via departments.manager_id
-- lead:            Team lead, has team_id, exactly one per team
-- senior_engineer: Senior IC, has team_id
-- engineer:        Junior IC, has team_id
-- ============================================================================
CREATE TABLE users (
    user_id     SERIAL PRIMARY KEY,
    email       VARCHAR(255) NOT NULL UNIQUE,
    full_name   VARCHAR(150) NOT NULL,
    role        VARCHAR(50) NOT NULL CHECK (role IN ('engineer', 'senior_engineer', 'lead', 'manager', 'admin')),
    team_id     INT REFERENCES teams(team_id) ON DELETE SET NULL,
    is_active   BOOLEAN NOT NULL DEFAULT TRUE,
    created_at  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_users_team ON users(team_id);
CREATE INDEX idx_users_role ON users(role);

-- Add FK from departments.manager_id → users (deferred because users refs teams refs departments)
ALTER TABLE departments ADD CONSTRAINT fk_department_manager
    FOREIGN KEY (manager_id) REFERENCES users(user_id) ON DELETE SET NULL;

-- ============================================================================
-- 4. ROLE CHANGE LOG
-- Immutable audit trail of every role promotion / demotion
-- ============================================================================
CREATE TABLE role_change_log (
    log_id       SERIAL PRIMARY KEY,
    user_id      INTEGER REFERENCES users(user_id) NOT NULL,
    old_role     VARCHAR(20) NOT NULL,
    new_role     VARCHAR(20) NOT NULL,
    old_team_id  INTEGER REFERENCES teams(team_id),
    new_team_id  INTEGER REFERENCES teams(team_id),
    changed_by   INTEGER REFERENCES users(user_id) NOT NULL,
    reason       TEXT,
    created_at   TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_role_change_log_user ON role_change_log(user_id, created_at DESC);
CREATE INDEX idx_role_change_log_changed_by ON role_change_log(changed_by);

-- ============================================================================
-- 5. SERVICES
-- Microservices and infrastructure components
-- ============================================================================
CREATE TABLE services (
    service_id      SERIAL PRIMARY KEY,
    service_name    VARCHAR(150) NOT NULL UNIQUE,
    description     TEXT,
    team_id         INT NOT NULL REFERENCES teams(team_id) ON DELETE RESTRICT,
    criticality     VARCHAR(20) NOT NULL CHECK (criticality IN ('critical', 'high', 'medium', 'low')),
    status          VARCHAR(20) NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'degraded', 'down', 'maintenance', 'decommissioned')),
    created_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_services_team ON services(team_id);
CREATE INDEX idx_services_criticality ON services(criticality);

-- ============================================================================
-- 6. SERVICE DEPENDENCIES
-- Directed graph: upstream failure affects downstream
-- Target for recursive CTE (impact blast radius)
-- ============================================================================
CREATE TABLE service_dependencies (
    dependency_id   SERIAL PRIMARY KEY,
    upstream_id     INT NOT NULL REFERENCES services(service_id) ON DELETE CASCADE,
    downstream_id   INT NOT NULL REFERENCES services(service_id) ON DELETE CASCADE,
    dependency_type VARCHAR(50) NOT NULL DEFAULT 'runtime' CHECK (dependency_type IN ('runtime', 'data', 'auth', 'config', 'messaging')),
    created_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,

    -- Prevent self-referencing dependencies
    CONSTRAINT chk_no_self_dependency CHECK (upstream_id != downstream_id),
    -- Prevent duplicate dependency edges
    CONSTRAINT uq_dependency_pair UNIQUE (upstream_id, downstream_id)
);

CREATE INDEX idx_deps_upstream ON service_dependencies(upstream_id);
CREATE INDEX idx_deps_downstream ON service_dependencies(downstream_id);

-- ============================================================================
-- 7. SLA CONFIGURATION
-- SLA targets per severity level (referenced by escalation logic)
-- ============================================================================
CREATE TABLE sla_config (
    severity                VARCHAR(2) PRIMARY KEY CHECK (severity IN ('P1', 'P2', 'P3', 'P4')),
    max_acknowledge_min     INT NOT NULL,
    max_resolve_min         INT NOT NULL,

    CONSTRAINT chk_sla_positive CHECK (max_acknowledge_min > 0 AND max_resolve_min > 0),
    CONSTRAINT chk_resolve_gt_ack CHECK (max_resolve_min > max_acknowledge_min)
);

-- Seed default SLA targets
INSERT INTO sla_config (severity, max_acknowledge_min, max_resolve_min) VALUES
    ('P1', 15,   60),
    ('P2', 30,  240),
    ('P3', 120, 1440),
    ('P4', 480, 4320);

-- ============================================================================
-- 8. INCIDENTS
-- Core entity. State machine: open > acknowledged > investigating > resolved > closed
-- ============================================================================
CREATE TABLE incidents (
    incident_id     SERIAL PRIMARY KEY,
    title           VARCHAR(300) NOT NULL,
    description     TEXT,
    severity        VARCHAR(2) NOT NULL CHECK (severity IN ('P1', 'P2', 'P3', 'P4')),
    status          VARCHAR(20) NOT NULL DEFAULT 'open'
                        CHECK (status IN ('open', 'acknowledged', 'investigating', 'resolved', 'closed')),
    service_id      INT NOT NULL REFERENCES services(service_id) ON DELETE RESTRICT,
    reported_by     INT NOT NULL REFERENCES users(user_id) ON DELETE RESTRICT,
    assigned_to     INT REFERENCES users(user_id) ON DELETE SET NULL,
    detected_at     TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    acknowledged_at TIMESTAMP,
    resolved_at     TIMESTAMP,
    closed_at       TIMESTAMP,
    created_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,

    -- Ensure timeline consistency
    CONSTRAINT chk_ack_after_detect CHECK (acknowledged_at IS NULL OR acknowledged_at >= detected_at),
    CONSTRAINT chk_resolve_after_detect CHECK (resolved_at IS NULL OR resolved_at >= detected_at),
    CONSTRAINT chk_closed_after_resolve CHECK (closed_at IS NULL OR (resolved_at IS NOT NULL AND closed_at >= resolved_at))
);

-- Composite index for the most common query pattern: active incidents per service
CREATE INDEX idx_incidents_service_status ON incidents(service_id, status, created_at DESC);
-- Partial index: only active (non-closed) incidents for dashboard speed
CREATE INDEX idx_incidents_active ON incidents(status, severity, detected_at DESC)
    WHERE status NOT IN ('closed');
-- For filtering by severity and date range
CREATE INDEX idx_incidents_severity_date ON incidents(severity, detected_at DESC);
-- For assigned user lookups
CREATE INDEX idx_incidents_assigned ON incidents(assigned_to) WHERE assigned_to IS NOT NULL;

-- ============================================================================
-- 9. INCIDENT TIMELINE
-- Every action taken during an incident
-- Populated by triggers + manual entries
-- ============================================================================
CREATE TABLE incident_timeline (
    event_id        SERIAL PRIMARY KEY,
    incident_id     INT NOT NULL REFERENCES incidents(incident_id) ON DELETE CASCADE,
    user_id         INT REFERENCES users(user_id) ON DELETE SET NULL,
    event_type      VARCHAR(50) NOT NULL
                        CHECK (event_type IN (
                            'created', 'acknowledged', 'assigned', 'escalated',
                            'status_change', 'severity_change', 'comment',
                            'investigation_update', 'resolved', 'closed',
                            'action_item_created', 'postmortem_published'
                        )),
    description     TEXT NOT NULL,
    created_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_timeline_incident ON incident_timeline(incident_id, created_at DESC);

-- ============================================================================
-- 10. POSTMORTEMS
-- The post-mortem document attached to each resolved incident
-- ============================================================================
CREATE TABLE postmortems (
    postmortem_id       SERIAL PRIMARY KEY,
    incident_id         INT NOT NULL UNIQUE REFERENCES incidents(incident_id) ON DELETE CASCADE,
    summary             TEXT NOT NULL,
    root_cause          TEXT NOT NULL,
    impact_description  TEXT,
    lessons_learned     TEXT,
    author_id           INT NOT NULL REFERENCES users(user_id) ON DELETE RESTRICT,
    status              VARCHAR(20) NOT NULL DEFAULT 'draft'
                            CHECK (status IN ('draft', 'in_review', 'published')),
    created_at          TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    published_at        TIMESTAMP
);

CREATE INDEX idx_postmortems_author ON postmortems(author_id);
CREATE INDEX idx_postmortems_status ON postmortems(status);

-- ============================================================================
-- 11. ACTION ITEMS
-- Follow-up tasks from post-mortems. Tracked for completion.
-- ============================================================================
CREATE TABLE action_items (
    action_id       SERIAL PRIMARY KEY,
    postmortem_id   INT NOT NULL REFERENCES postmortems(postmortem_id) ON DELETE CASCADE,
    description     TEXT NOT NULL,
    assignee_id     INT NOT NULL REFERENCES users(user_id) ON DELETE RESTRICT,
    priority        VARCHAR(10) NOT NULL DEFAULT 'medium'
                        CHECK (priority IN ('critical', 'high', 'medium', 'low')),
    status          VARCHAR(20) NOT NULL DEFAULT 'open'
                        CHECK (status IN ('open', 'in_progress', 'completed', 'cancelled')),
    deadline        DATE NOT NULL,
    completed_at    TIMESTAMP,
    created_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_action_items_postmortem ON action_items(postmortem_id);
CREATE INDEX idx_action_items_assignee ON action_items(assignee_id, status);
-- For overdue detection
CREATE INDEX idx_action_items_overdue ON action_items(deadline, status)
    WHERE status NOT IN ('completed', 'cancelled');

-- ============================================================================
-- 12. TAGS
-- Categorization labels for incidents
-- ============================================================================
CREATE TABLE tags (
    tag_id      SERIAL PRIMARY KEY,
    tag_name    VARCHAR(100) NOT NULL UNIQUE
);

-- Seed common incident tags
INSERT INTO tags (tag_name) VALUES
    ('deployment'), ('network'), ('database'), ('config-change'),
    ('timeout'), ('memory-leak'), ('disk-full'), ('certificate'),
    ('dns'), ('load-balancer'), ('third-party'), ('scaling'),
    ('security'), ('data-corruption'), ('cascading-failure');

-- ============================================================================
-- 13. INCIDENT TAGS (Junction Table)
-- Many-to-many: incidents <-> tags. Used for similarity matching.
-- ============================================================================
CREATE TABLE incident_tags (
    incident_id INT NOT NULL REFERENCES incidents(incident_id) ON DELETE CASCADE,
    tag_id      INT NOT NULL REFERENCES tags(tag_id) ON DELETE CASCADE,
    PRIMARY KEY (incident_id, tag_id)
);

CREATE INDEX idx_incident_tags_tag ON incident_tags(tag_id);

-- ============================================================================
-- 14. ESCALATION POLICIES
-- If not acknowledged in X minutes, escalate to next level
-- ============================================================================
CREATE TABLE escalation_policies (
    policy_id               SERIAL PRIMARY KEY,
    service_id              INT NOT NULL REFERENCES services(service_id) ON DELETE CASCADE,
    escalation_level        INT NOT NULL CHECK (escalation_level BETWEEN 1 AND 5),
    notify_user_id          INT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    notify_after_minutes    INT NOT NULL CHECK (notify_after_minutes > 0),

    -- Each service has one user per escalation level
    CONSTRAINT uq_service_level UNIQUE (service_id, escalation_level)
);

CREATE INDEX idx_escalation_service ON escalation_policies(service_id, escalation_level);

-- ============================================================================
-- 15. INCIDENT AUDIT LOG
-- Trigger-populated. Every field change on the incidents table.
-- Immutable history for compliance and analysis.
-- ============================================================================
CREATE TABLE incident_audit_log (
    log_id          SERIAL PRIMARY KEY,
    incident_id     INT NOT NULL REFERENCES incidents(incident_id) ON DELETE CASCADE,
    field_changed   VARCHAR(50) NOT NULL,
    old_value       TEXT,
    new_value       TEXT,
    changed_by      INT REFERENCES users(user_id) ON DELETE SET NULL,
    changed_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_audit_incident ON incident_audit_log(incident_id, changed_at DESC);

-- ============================================================================
-- VIEWS
-- ============================================================================

-- v_active_incidents: Dashboard view of all non-closed incidents with context
CREATE OR REPLACE VIEW v_active_incidents AS
SELECT
    i.incident_id,
    i.title,
    i.severity,
    i.status,
    i.detected_at,
    i.acknowledged_at,
    i.resolved_at,
    s.service_name,
    s.criticality AS service_criticality,
    t.team_name,
    assigned_user.full_name AS assigned_to_name,
    reporter.full_name AS reported_by_name,
    -- Time since detection in minutes
    EXTRACT(EPOCH FROM (CURRENT_TIMESTAMP - i.detected_at)) / 60 AS minutes_since_detection,
    -- SLA status
    sla.max_acknowledge_min,
    sla.max_resolve_min
FROM incidents i
JOIN services s ON i.service_id = s.service_id
JOIN teams t ON s.team_id = t.team_id
LEFT JOIN users assigned_user ON i.assigned_to = assigned_user.user_id
JOIN users reporter ON i.reported_by = reporter.user_id
LEFT JOIN sla_config sla ON i.severity = sla.severity
WHERE i.status NOT IN ('closed')
ORDER BY
    CASE i.severity WHEN 'P1' THEN 1 WHEN 'P2' THEN 2 WHEN 'P3' THEN 3 WHEN 'P4' THEN 4 END,
    i.detected_at ASC;

-- v_sla_compliance: Shows breach status for each incident
CREATE OR REPLACE VIEW v_sla_compliance AS
SELECT
    i.incident_id,
    i.title,
    i.severity,
    i.status,
    i.detected_at,
    i.acknowledged_at,
    i.resolved_at,
    s.service_name,
    sla.max_acknowledge_min,
    sla.max_resolve_min,
    -- Acknowledgement SLA
    CASE
        WHEN i.acknowledged_at IS NOT NULL
            THEN EXTRACT(EPOCH FROM (i.acknowledged_at - i.detected_at)) / 60 <= sla.max_acknowledge_min
        WHEN i.status = 'open'
            THEN EXTRACT(EPOCH FROM (CURRENT_TIMESTAMP - i.detected_at)) / 60 <= sla.max_acknowledge_min
        ELSE NULL
    END AS ack_sla_met,
    -- Resolution SLA
    CASE
        WHEN i.resolved_at IS NOT NULL
            THEN EXTRACT(EPOCH FROM (i.resolved_at - i.detected_at)) / 60 <= sla.max_resolve_min
        WHEN i.status NOT IN ('resolved', 'closed')
            THEN EXTRACT(EPOCH FROM (CURRENT_TIMESTAMP - i.detected_at)) / 60 <= sla.max_resolve_min
        ELSE NULL
    END AS resolve_sla_met
FROM incidents i
JOIN services s ON i.service_id = s.service_id
LEFT JOIN sla_config sla ON i.severity = sla.severity;

-- v_team_dashboard: Per-team incident summary
CREATE OR REPLACE VIEW v_team_dashboard AS
SELECT
    t.team_id,
    t.team_name,
    COUNT(i.incident_id) AS total_incidents,
    COUNT(CASE WHEN i.status NOT IN ('resolved', 'closed') THEN 1 END) AS active_incidents,
    COUNT(CASE WHEN i.severity = 'P1' THEN 1 END) AS p1_count,
    COUNT(CASE WHEN i.severity = 'P2' THEN 1 END) AS p2_count,
    ROUND(AVG(
        CASE WHEN i.resolved_at IS NOT NULL
            THEN EXTRACT(EPOCH FROM (i.resolved_at - i.detected_at)) / 60
        END
    )::NUMERIC, 2) AS avg_mttr_minutes
FROM teams t
LEFT JOIN services s ON t.team_id = s.team_id
LEFT JOIN incidents i ON s.service_id = i.service_id
GROUP BY t.team_id, t.team_name;

-- ============================================================================
-- FUNCTIONS
-- ============================================================================

-- fn_compute_mttr: Returns mean time to resolve in minutes for a given incident
CREATE OR REPLACE FUNCTION fn_compute_mttr(p_incident_id INT)
RETURNS NUMERIC AS $$
DECLARE
    v_mttr NUMERIC;
BEGIN
    SELECT EXTRACT(EPOCH FROM (resolved_at - detected_at)) / 60
    INTO v_mttr
    FROM incidents
    WHERE incident_id = p_incident_id
      AND resolved_at IS NOT NULL;

    IF v_mttr IS NULL THEN
        RETURN -1; -- Not yet resolved
    END IF;

    RETURN ROUND(v_mttr, 2);
END;
$$ LANGUAGE plpgsql;

-- fn_sla_status: Returns 'WITHIN' or 'BREACHED' for a given incident
CREATE OR REPLACE FUNCTION fn_sla_status(p_incident_id INT)
RETURNS VARCHAR AS $$
DECLARE
    v_severity      VARCHAR(2);
    v_detected_at   TIMESTAMP;
    v_resolved_at   TIMESTAMP;
    v_max_resolve   INT;
    v_elapsed       NUMERIC;
BEGIN
    SELECT severity, detected_at, resolved_at
    INTO v_severity, v_detected_at, v_resolved_at
    FROM incidents
    WHERE incident_id = p_incident_id;

    SELECT max_resolve_min INTO v_max_resolve
    FROM sla_config
    WHERE severity = v_severity;

    IF v_resolved_at IS NOT NULL THEN
        v_elapsed := EXTRACT(EPOCH FROM (v_resolved_at - v_detected_at)) / 60;
    ELSE
        v_elapsed := EXTRACT(EPOCH FROM (CURRENT_TIMESTAMP - v_detected_at)) / 60;
    END IF;

    IF v_elapsed <= v_max_resolve THEN
        RETURN 'WITHIN';
    ELSE
        RETURN 'BREACHED';
    END IF;
END;
$$ LANGUAGE plpgsql;

-- ============================================================================
-- TRIGGERS
-- ============================================================================

-- Trigger 1: Audit log — capture every field change on incidents
CREATE OR REPLACE FUNCTION trg_fn_incident_audit()
RETURNS TRIGGER AS $$
BEGIN
    IF OLD.title IS DISTINCT FROM NEW.title THEN
        INSERT INTO incident_audit_log (incident_id, field_changed, old_value, new_value, changed_by)
        VALUES (NEW.incident_id, 'title', OLD.title, NEW.title, NEW.assigned_to);
    END IF;

    IF OLD.severity IS DISTINCT FROM NEW.severity THEN
        INSERT INTO incident_audit_log (incident_id, field_changed, old_value, new_value, changed_by)
        VALUES (NEW.incident_id, 'severity', OLD.severity, NEW.severity, NEW.assigned_to);
    END IF;

    IF OLD.status IS DISTINCT FROM NEW.status THEN
        INSERT INTO incident_audit_log (incident_id, field_changed, old_value, new_value, changed_by)
        VALUES (NEW.incident_id, 'status', OLD.status, NEW.status, NEW.assigned_to);
    END IF;

    IF OLD.assigned_to IS DISTINCT FROM NEW.assigned_to THEN
        INSERT INTO incident_audit_log (incident_id, field_changed, old_value, new_value, changed_by)
        VALUES (NEW.incident_id, 'assigned_to', OLD.assigned_to::TEXT, NEW.assigned_to::TEXT, NEW.assigned_to);
    END IF;

    IF OLD.severity IS DISTINCT FROM NEW.severity THEN
        -- Also log severity change to timeline
        INSERT INTO incident_timeline (incident_id, user_id, event_type, description)
        VALUES (NEW.incident_id, NEW.assigned_to, 'severity_change',
                'Severity changed from ' || OLD.severity || ' to ' || NEW.severity);
    END IF;

    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_incident_audit
    BEFORE UPDATE ON incidents
    FOR EACH ROW
    EXECUTE FUNCTION trg_fn_incident_audit();

-- Trigger 2: Auto-create timeline entry on new incident
CREATE OR REPLACE FUNCTION trg_fn_incident_created()
RETURNS TRIGGER AS $$
BEGIN
    INSERT INTO incident_timeline (incident_id, user_id, event_type, description)
    VALUES (NEW.incident_id, NEW.reported_by, 'created',
            'Incident created: ' || NEW.title || ' [' || NEW.severity || ']');
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_incident_created
    AFTER INSERT ON incidents
    FOR EACH ROW
    EXECUTE FUNCTION trg_fn_incident_created();

-- Trigger 3: Auto-log status changes to timeline
CREATE OR REPLACE FUNCTION trg_fn_incident_status_change()
RETURNS TRIGGER AS $$
BEGIN
    IF OLD.status IS DISTINCT FROM NEW.status THEN
        INSERT INTO incident_timeline (incident_id, user_id, event_type, description)
        VALUES (NEW.incident_id, NEW.assigned_to, 'status_change',
                'Status changed from ' || OLD.status || ' to ' || NEW.status);

        -- Auto-set acknowledged_at when status moves to acknowledged
        IF NEW.status = 'acknowledged' AND NEW.acknowledged_at IS NULL THEN
            NEW.acknowledged_at := CURRENT_TIMESTAMP;
        END IF;

        -- Auto-set resolved_at when status moves to resolved
        IF NEW.status = 'resolved' AND NEW.resolved_at IS NULL THEN
            NEW.resolved_at := CURRENT_TIMESTAMP;
        END IF;

        -- Auto-set closed_at when status moves to closed
        IF NEW.status = 'closed' AND NEW.closed_at IS NULL THEN
            NEW.closed_at := CURRENT_TIMESTAMP;
        END IF;
    END IF;

    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_incident_status_change
    BEFORE UPDATE ON incidents
    FOR EACH ROW
    EXECUTE FUNCTION trg_fn_incident_status_change();

-- ============================================================================
-- STORED PROCEDURES
-- ============================================================================

-- sp_check_escalations: Checks for SLA breaches and escalates
CREATE OR REPLACE PROCEDURE sp_check_escalations()
LANGUAGE plpgsql
AS $$
DECLARE
    v_cursor CURSOR FOR
        SELECT
            i.incident_id,
            i.severity,
            i.service_id,
            i.detected_at,
            sla.max_acknowledge_min
        FROM incidents i
        JOIN sla_config sla ON i.severity = sla.severity
        WHERE i.status = 'open'
          AND i.acknowledged_at IS NULL
          AND EXTRACT(EPOCH FROM (CURRENT_TIMESTAMP - i.detected_at)) / 60 > sla.max_acknowledge_min;

    v_rec               RECORD;
    v_next_user_id      INT;
    v_next_level        INT;
    v_current_level     INT;
BEGIN
    OPEN v_cursor;
    LOOP
        FETCH v_cursor INTO v_rec;
        EXIT WHEN NOT FOUND;

        -- Find the current max escalation level already applied
        SELECT COALESCE(MAX(
            CASE WHEN event_type = 'escalated'
                 THEN CAST(SUBSTRING(description FROM 'level (\d+)') AS INT)
            END
        ), 0)
        INTO v_current_level
        FROM incident_timeline
        WHERE incident_id = v_rec.incident_id;

        v_next_level := v_current_level + 1;

        -- Find the next escalation contact
        SELECT notify_user_id
        INTO v_next_user_id
        FROM escalation_policies
        WHERE service_id = v_rec.service_id
          AND escalation_level = v_next_level;

        IF v_next_user_id IS NOT NULL THEN
            -- Reassign the incident
            UPDATE incidents
            SET assigned_to = v_next_user_id
            WHERE incident_id = v_rec.incident_id;

            -- Log the escalation
            INSERT INTO incident_timeline (incident_id, user_id, event_type, description)
            VALUES (v_rec.incident_id, v_next_user_id, 'escalated',
                    'Auto-escalated to level ' || v_next_level || ' due to SLA breach (' ||
                    v_rec.max_acknowledge_min || ' min acknowledge window exceeded)');
        END IF;
    END LOOP;
    CLOSE v_cursor;
END;
$$;

-- sp_find_similar: Finds similar past incidents based on tag overlap + same service
CREATE OR REPLACE PROCEDURE sp_find_similar(
    p_incident_id INT,
    INOUT p_results REFCURSOR DEFAULT 'similar_results'
)
LANGUAGE plpgsql
AS $$
BEGIN
    OPEN p_results FOR
        WITH target_tags AS (
            SELECT tag_id FROM incident_tags WHERE incident_id = p_incident_id
        ),
        target_service AS (
            SELECT service_id, severity FROM incidents WHERE incident_id = p_incident_id
        ),
        -- Get all downstream services via recursive CTE (dependency chain)
        related_services AS (
            WITH RECURSIVE dep_chain AS (
                SELECT downstream_id AS related_id
                FROM service_dependencies
                WHERE upstream_id = (SELECT service_id FROM target_service)
                UNION ALL
                SELECT sd.downstream_id
                FROM service_dependencies sd
                JOIN dep_chain dc ON sd.upstream_id = dc.related_id
            )
            SELECT related_id FROM dep_chain
            UNION
            SELECT service_id FROM target_service
        ),
        scored AS (
            SELECT
                i.incident_id,
                i.title,
                i.severity,
                i.status,
                i.detected_at,
                s.service_name,
                -- Tag overlap score (0-10 scale)
                COALESCE(
                    (SELECT COUNT(*) FROM incident_tags it2
                     WHERE it2.incident_id = i.incident_id
                       AND it2.tag_id IN (SELECT tag_id FROM target_tags)
                    ) * 3, 0
                )
                -- Same/related service bonus
                + CASE WHEN i.service_id IN (SELECT related_id FROM related_services) THEN 5 ELSE 0 END
                -- Same severity bonus
                + CASE WHEN i.severity = (SELECT severity FROM target_service) THEN 2 ELSE 0 END
                AS similarity_score
            FROM incidents i
            JOIN services s ON i.service_id = s.service_id
            WHERE i.incident_id != p_incident_id
              AND i.status IN ('resolved', 'closed')
        )
        SELECT * FROM scored
        WHERE similarity_score > 0
        ORDER BY similarity_score DESC, detected_at DESC
        LIMIT 10;
END;
$$;

-- ============================================================================
-- FUNCTION: Impact Blast Radius (Recursive CTE)
-- Given a failed service, find ALL downstream affected services
-- ============================================================================
CREATE OR REPLACE FUNCTION fn_impact_blast_radius(p_failed_service_id INT)
RETURNS TABLE (
    service_id INT,
    service_name VARCHAR,
    criticality VARCHAR,
    team_name VARCHAR
) AS $$
BEGIN
    RETURN QUERY
    WITH RECURSIVE affected AS (
        SELECT sd.downstream_id
        FROM service_dependencies sd
        WHERE sd.upstream_id = p_failed_service_id

        UNION ALL

        SELECT sd.downstream_id
        FROM service_dependencies sd
        JOIN affected a ON sd.upstream_id = a.downstream_id
    )
    SELECT sub.service_id, sub.service_name, sub.criticality, sub.team_name
    FROM (
        SELECT DISTINCT
            s.service_id,
            s.service_name,
            s.criticality,
            t.team_name
        FROM affected a
        JOIN services s ON a.downstream_id = s.service_id
        JOIN teams t ON s.team_id = t.team_id
    ) sub
    ORDER BY
        CASE sub.criticality
            WHEN 'critical' THEN 1
            WHEN 'high' THEN 2
            WHEN 'medium' THEN 3
            WHEN 'low' THEN 4
        END;
END;
$$ LANGUAGE plpgsql;

-- ============================================================================
-- FUNCTION: Flexible Incident Search (Dynamic SQL)
-- Builds WHERE clause dynamically based on which parameters are provided
-- Demonstrates EXECUTE + quote_literal for safe dynamic query construction
-- ============================================================================
CREATE OR REPLACE FUNCTION fn_search_incidents(
    p_severity VARCHAR DEFAULT NULL,
    p_status VARCHAR DEFAULT NULL,
    p_service_id INT DEFAULT NULL,
    p_from_date TIMESTAMP DEFAULT NULL,
    p_to_date TIMESTAMP DEFAULT NULL
)
RETURNS TABLE (
    incident_id INT,
    title VARCHAR,
    severity VARCHAR,
    status VARCHAR,
    service_name VARCHAR,
    detected_at TIMESTAMP
) AS $$
DECLARE
    v_sql TEXT;
BEGIN
    v_sql := 'SELECT i.incident_id, i.title, i.severity, i.status, s.service_name, i.detected_at
              FROM incidents i JOIN services s ON i.service_id = s.service_id WHERE 1=1';

    IF p_severity IS NOT NULL THEN
        v_sql := v_sql || ' AND i.severity = ' || quote_literal(p_severity);
    END IF;
    IF p_status IS NOT NULL THEN
        v_sql := v_sql || ' AND i.status = ' || quote_literal(p_status);
    END IF;
    IF p_service_id IS NOT NULL THEN
        v_sql := v_sql || ' AND i.service_id = ' || p_service_id;
    END IF;
    IF p_from_date IS NOT NULL THEN
        v_sql := v_sql || ' AND i.detected_at >= ' || quote_literal(p_from_date);
    END IF;
    IF p_to_date IS NOT NULL THEN
        v_sql := v_sql || ' AND i.detected_at <= ' || quote_literal(p_to_date);
    END IF;

    v_sql := v_sql || ' ORDER BY i.detected_at DESC';

    RETURN QUERY EXECUTE v_sql;
END;
$$ LANGUAGE plpgsql;

-- ============================================================================
-- MATERIALIZED VIEW: Analytics Summary
-- Pre-computed per-team incident/postmortem/action-item aggregation.
-- Refresh with: REFRESH MATERIALIZED VIEW CONCURRENTLY mv_analytics_summary;
-- ============================================================================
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
LEFT JOIN departments  d  ON t.department_id  = d.department_id
LEFT JOIN services     s  ON s.team_id         = t.team_id
LEFT JOIN incidents    i  ON i.service_id      = s.service_id
LEFT JOIN postmortems  p  ON p.incident_id     = i.incident_id
LEFT JOIN action_items ai ON ai.postmortem_id  = p.postmortem_id
GROUP BY t.team_id, t.team_name, d.department_name;

-- Unique index required for REFRESH CONCURRENTLY
CREATE UNIQUE INDEX mv_analytics_summary_team_id_idx ON mv_analytics_summary(team_id);

-- ============================================================================
-- MIGRATION: Add password_hash column for JWT authentication
-- Safe to run multiple times (IF NOT EXISTS).
-- ============================================================================
ALTER TABLE users ADD COLUMN IF NOT EXISTS password_hash VARCHAR(255);