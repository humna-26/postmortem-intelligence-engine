#!/usr/bin/env python3
"""
PostMortem Incident Intelligence Platform — Data Simulator
Populates PostgreSQL (13 tables) + MongoDB (3 collections) with realistic demo data.

Usage:
    python simulator/seed_data.py --clean     # Wipe all data + fresh seed
    python simulator/seed_data.py --live      # Create one live P1 incident (demo)
    python simulator/seed_data.py --clean --live  # Fresh seed then create live incident
"""

import argparse
import os
import random
import sys
from datetime import datetime, timedelta, date
from pathlib import Path

import bcrypt
import psycopg2
import psycopg2.extras
from pymongo import MongoClient
from dotenv import load_dotenv

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

ROOT = Path(__file__).parent.parent
load_dotenv(ROOT / ".env")

RANDOM_SEED = 42
random.seed(RANDOM_SEED)

NOW = datetime.now()
SIX_MONTHS_AGO = NOW - timedelta(days=180)

# ---------------------------------------------------------------------------
# Database connections
# ---------------------------------------------------------------------------

def get_pg_conn():
    return psycopg2.connect(
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=int(os.getenv("POSTGRES_PORT", 5432)),
        dbname=os.getenv("POSTGRES_DB", "postmortem"),
        user=os.getenv("POSTGRES_USER", "postgres"),
        password=os.getenv("POSTGRES_PASSWORD", ""),
    )


def get_mongo_db():
    client = MongoClient(os.getenv("MONGODB_URI", "mongodb://localhost:27017"))
    return client[os.getenv("MONGODB_DB", "postmortem_docs")]


# ---------------------------------------------------------------------------
# Static data definitions
# ---------------------------------------------------------------------------

# Departments: index maps to dept position used in TEAM_DEFINITIONS
DEPARTMENT_DEFINITIONS = [
    {"name": "Engineering",    "description": "Product and application development teams"},
    {"name": "Infrastructure", "description": "Platform reliability, data, and infrastructure"},
    {"name": "Security",       "description": "Application security, compliance, and threat protection"},
]

# team_index → department_index
# 0=Platform, 1=Backend, 2=Frontend → Engineering (0)
# 3=Infrastructure, 4=Data           → Infrastructure (1)
# 5=Security                         → Security (2)
TEAM_DEPT_MAP = {0: 0, 1: 0, 2: 0, 3: 1, 4: 1, 5: 2}

TEAM_DEFINITIONS = [
    {"name": "Platform",       "slack": "#platform-oncall"},
    {"name": "Backend",        "slack": "#backend-oncall"},
    {"name": "Frontend",       "slack": "#frontend-oncall"},
    {"name": "Infrastructure", "slack": "#infra-oncall"},
    {"name": "Data",           "slack": "#data-oncall"},
    {"name": "Security",       "slack": "#security-oncall"},
]

# (full_name, email_prefix, role, team_index)
# team_index = None means no team (admin or manager)
USER_DEFINITIONS = [
    # Admin (no team, no department)
    ("Alex Admin",      "alex.admin",      "admin",           None),
    # Engineering manager (no team)
    ("Eva Nguyen",      "eva.nguyen",      "manager",         None),
    # Infrastructure manager (no team)
    ("Olivia Park",     "olivia.park",     "manager",         None),
    # Security manager (no team)
    ("Amy Singh",       "amy.singh",       "manager",         None),
    # Platform (0)
    ("Alice Chen",      "alice.chen",      "lead",            0),
    ("Bob Martinez",    "bob.martinez",    "senior_engineer", 0),
    ("Cara Williams",   "cara.williams",   "engineer",        0),
    ("Dan Patel",       "dan.patel",       "engineer",        0),
    # Backend (1)
    ("Frank Kim",       "frank.kim",       "lead",            1),
    ("Grace Liu",       "grace.liu",       "senior_engineer", 1),
    ("Hiro Tanaka",     "hiro.tanaka",     "senior_engineer", 1),
    ("Iris Okonkwo",    "iris.okonkwo",    "engineer",        1),
    ("Jake Sullivan",   "jake.sullivan",   "engineer",        1),
    # Frontend (2)
    ("Karen Zhao",      "karen.zhao",      "lead",            2),
    ("Leo Santos",      "leo.santos",      "senior_engineer", 2),
    ("Mia Robinson",    "mia.robinson",    "engineer",        2),
    ("Nate Brooks",     "nate.brooks",     "engineer",        2),
    # Infrastructure (3)
    ("Paul Mehta",      "paul.mehta",      "lead",            3),
    ("Quinn Davis",     "quinn.davis",     "senior_engineer", 3),
    ("Rosa Fernandez",  "rosa.fernandez",  "senior_engineer", 3),
    ("Sam Wilson",      "sam.wilson",      "engineer",        3),
    ("Tara Ahmed",      "tara.ahmed",      "engineer",        3),
    # Data (4)
    ("Uma Kapoor",      "uma.kapoor",      "lead",            4),
    ("Vic Andersen",    "vic.andersen",    "senior_engineer", 4),
    ("Wendy Zhou",      "wendy.zhou",      "senior_engineer", 4),
    ("Xander Hall",     "xander.hall",     "engineer",        4),
    ("Yuki Nakamura",   "yuki.nakamura",   "engineer",        4),
    ("Zach Torres",     "zach.torres",     "engineer",        4),
    # Security (5)
    ("Ben Osei",        "ben.osei",        "lead",            5),
    ("Chloe Reed",      "chloe.reed",      "senior_engineer", 5),
    ("David Park",      "david.park",      "engineer",        5),
    ("Priya Sharma",    "priya.sharma",    "engineer",        5),
]

# Manager → department name mapping (used to set departments.manager_id after seeding)
# Matches order of managers in USER_DEFINITIONS (Eva=Eng, Olivia=Infra, Amy=Sec)
MANAGER_DEPT_MAP = {
    "eva.nguyen@postmortem.internal":    "Engineering",
    "olivia.park@postmortem.internal":   "Infrastructure",
    "amy.singh@postmortem.internal":     "Security",
}

# (service_name, description, team_index, criticality)
SERVICE_DEFINITIONS = [
    # Platform (0) — 10 services
    ("api-gateway",          "Primary HTTP API gateway for all client traffic",           0, "critical"),
    ("api-gateway-v2",       "Next-gen API gateway with gRPC and HTTP/2 support",         0, "critical"),
    ("load-balancer",        "L7 load balancer distributing traffic across pod replicas",  0, "critical"),
    ("rate-limiter",         "Token-bucket rate limiter protecting downstream services",   0, "high"),
    ("service-mesh",         "Envoy-based service mesh for inter-service communication",  0, "high"),
    ("api-docs",             "Swagger/OpenAPI documentation portal",                      0, "low"),
    ("sdk-portal",           "Developer SDK and client library distribution portal",      0, "low"),
    ("webhook-dispatcher",   "Outbound webhook event delivery with retry logic",          0, "medium"),
    ("graphql-gateway",      "GraphQL federation gateway aggregating service schemas",    0, "high"),
    ("rest-adapter",         "REST-to-gRPC protocol translation adapter",                 0, "medium"),
    # Backend (1) — 10 services
    ("auth-service",         "Authentication, JWT issuance and validation",               1, "critical"),
    ("user-service",         "User account CRUD and profile management",                  1, "critical"),
    ("session-manager",      "Distributed session storage and invalidation",              1, "high"),
    ("notification-service", "Multi-channel notification orchestrator",                   1, "high"),
    ("email-service",        "Transactional email delivery via SMTP/SES",                 1, "medium"),
    ("sms-service",          "SMS delivery via Twilio integration",                       1, "medium"),
    ("push-notification",    "Mobile push notifications via FCM and APNs",                1, "medium"),
    ("profile-service",      "Extended user profile and avatar management",               1, "high"),
    ("preferences-service",  "User settings and feature flag preferences store",          1, "low"),
    ("audit-service",        "Compliance audit log aggregation and search",               1, "medium"),
    # Frontend (2) — 5 services
    ("web-frontend",         "React SPA served via CDN edge nodes",                       2, "high"),
    ("mobile-bff",           "Backend-for-frontend tailored for iOS/Android clients",     2, "high"),
    ("admin-dashboard",      "Internal operations and admin console",                     2, "medium"),
    ("static-assets",        "Static file hosting for images, fonts and icons",           2, "low"),
    ("cdn-manager",          "CDN cache invalidation and configuration service",          2, "medium"),
    # Infrastructure (3) — 10 services
    ("user-db",              "Primary PostgreSQL cluster for user and account data",      3, "critical"),
    ("orders-db",            "PostgreSQL cluster for orders, payments and billing",       3, "critical"),
    ("analytics-db",         "ClickHouse OLAP cluster for analytics workloads",           3, "medium"),
    ("redis-cache",          "Redis cluster for caching, rate-limiting and pub/sub",      3, "critical"),
    ("message-queue",        "RabbitMQ cluster for async event processing",               3, "critical"),
    ("search-index",         "Elasticsearch cluster for full-text and faceted search",    3, "high"),
    ("file-storage",         "S3-compatible object storage for user uploads",             3, "high"),
    ("metrics-collector",    "Prometheus metrics scraping and remote-write aggregation",  3, "medium"),
    ("log-aggregator",       "Fluentd/Loki log collection and shipping pipeline",         3, "medium"),
    ("secrets-vault",        "HashiCorp Vault for secrets, certs and dynamic credentials",3, "critical"),
    # Data (4) — 8 services
    ("payment-processor",    "PCI-DSS compliant payment processing engine",              4, "critical"),
    ("billing-service",      "Subscription billing and invoicing orchestrator",           4, "high"),
    ("invoice-generator",    "PDF invoice generation and delivery to customers",          4, "medium"),
    ("subscription-manager", "Plan management, trial logic and renewal automation",       4, "high"),
    ("ledger-service",       "Immutable double-entry financial ledger",                   4, "critical"),
    ("fraud-detector",       "Real-time fraud detection ML inference service",            4, "high"),
    ("analytics-pipeline",   "Spark/Flink ETL pipeline for data warehouse ingestion",    4, "medium"),
    ("reporting-service",    "Scheduled report generation and distribution service",      4, "low"),
    # Security (5) — 7 services
    ("identity-provider",    "SAML 2.0 / OIDC identity provider for SSO",               5, "critical"),
    ("oauth-server",         "OAuth 2.0 authorization server with PKCE support",         5, "critical"),
    ("api-key-manager",      "API key lifecycle management and rotation",                 5, "high"),
    ("waf-service",          "Web application firewall rule engine and threat blocking",  5, "high"),
    ("ddos-protection",      "DDoS mitigation, traffic scrubbing and rate-capping",       5, "high"),
    ("certificate-manager",  "TLS certificate provisioning and renewal via ACME",        5, "critical"),
    ("compliance-auditor",   "Automated compliance policy checker and reporter",          5, "medium"),
]

# (upstream_name, downstream_name, dependency_type)
# upstream failure impacts downstream (downstream depends on upstream)
DEPENDENCY_EDGES = [
    # Databases → services that read/write them
    ("user-db",            "auth-service",         "data"),
    ("user-db",            "user-service",         "data"),
    ("user-db",            "profile-service",      "data"),
    ("user-db",            "audit-service",        "data"),
    ("orders-db",          "payment-processor",    "data"),
    ("orders-db",          "billing-service",      "data"),
    ("orders-db",          "ledger-service",       "data"),
    ("orders-db",          "invoice-generator",    "data"),
    ("analytics-db",       "analytics-pipeline",   "data"),
    ("analytics-db",       "reporting-service",    "data"),
    # Redis → services that rely on caching / pub-sub
    ("redis-cache",        "auth-service",         "runtime"),
    ("redis-cache",        "session-manager",      "runtime"),
    ("redis-cache",        "rate-limiter",         "runtime"),
    ("redis-cache",        "api-gateway",          "runtime"),
    ("redis-cache",        "fraud-detector",       "runtime"),
    # Message queue → async consumers
    ("message-queue",      "notification-service", "messaging"),
    ("message-queue",      "email-service",        "messaging"),
    ("message-queue",      "sms-service",          "messaging"),
    ("message-queue",      "push-notification",    "messaging"),
    ("message-queue",      "analytics-pipeline",   "messaging"),
    ("message-queue",      "audit-service",        "messaging"),
    # Search, storage, monitoring
    ("search-index",       "api-gateway",          "runtime"),
    ("file-storage",       "profile-service",      "data"),
    ("file-storage",       "cdn-manager",          "data"),
    ("metrics-collector",  "reporting-service",    "data"),
    ("log-aggregator",     "analytics-pipeline",   "data"),
    # Vault → secret consumers
    ("secrets-vault",      "auth-service",         "config"),
    ("secrets-vault",      "api-key-manager",      "config"),
    ("secrets-vault",      "certificate-manager",  "config"),
    ("secrets-vault",      "payment-processor",    "config"),
    # Identity / OAuth → auth chain
    ("identity-provider",  "auth-service",         "auth"),
    ("identity-provider",  "oauth-server",         "auth"),
    ("oauth-server",       "api-gateway",          "auth"),
    ("oauth-server",       "api-gateway-v2",       "auth"),
    ("api-key-manager",    "api-gateway",          "auth"),
    ("api-key-manager",    "api-gateway-v2",       "auth"),
    # Certificate manager → TLS-terminating services
    ("certificate-manager","api-gateway",          "config"),
    ("certificate-manager","load-balancer",        "config"),
    # WAF / DDoS → traffic entry points
    ("waf-service",        "api-gateway",          "runtime"),
    ("waf-service",        "api-gateway-v2",       "runtime"),
    ("ddos-protection",    "load-balancer",        "runtime"),
    ("ddos-protection",    "api-gateway",          "runtime"),
    # Core services → API gateways and frontends
    ("auth-service",       "api-gateway",          "auth"),
    ("auth-service",       "user-service",         "auth"),
    ("auth-service",       "mobile-bff",           "auth"),
    ("auth-service",       "admin-dashboard",      "auth"),
    ("user-service",       "web-frontend",         "runtime"),
    ("user-service",       "mobile-bff",           "runtime"),
    ("session-manager",    "web-frontend",         "runtime"),
    ("session-manager",    "mobile-bff",           "runtime"),
    # Payment chain
    ("fraud-detector",     "payment-processor",    "runtime"),
    ("payment-processor",  "billing-service",      "runtime"),
    ("payment-processor",  "invoice-generator",    "runtime"),
    ("billing-service",    "subscription-manager", "runtime"),
    ("billing-service",    "ledger-service",       "data"),
    # Middleware → gateways
    ("rate-limiter",       "api-gateway",          "runtime"),
    ("rate-limiter",       "api-gateway-v2",       "runtime"),
    ("load-balancer",      "api-gateway",          "runtime"),
    ("load-balancer",      "api-gateway-v2",       "runtime"),
    ("service-mesh",       "api-gateway",          "runtime"),
    ("service-mesh",       "user-service",         "runtime"),
    ("service-mesh",       "auth-service",         "runtime"),
    # Gateways → downstream consumer apps
    ("api-gateway",        "web-frontend",         "runtime"),
    ("api-gateway",        "sdk-portal",           "runtime"),
    ("api-gateway",        "api-docs",             "runtime"),
    ("api-gateway-v2",     "mobile-bff",           "runtime"),
    ("api-gateway-v2",     "graphql-gateway",      "runtime"),
    ("graphql-gateway",    "web-frontend",         "runtime"),
    ("rest-adapter",       "mobile-bff",           "runtime"),
    ("webhook-dispatcher", "notification-service", "runtime"),
    ("compliance-auditor", "audit-service",        "data"),
]

INCIDENT_TITLE_TEMPLATES = [
    "{service}: connection pool exhaustion causing request failures",
    "{service} experiencing elevated latency — p99 exceeded 2 seconds",
    "{service} OOM killed — pod restart loop detected in production",
    "{service}: disk space at 95%, write operations failing",
    "Elevated 5xx error rate on {service} — over 10% of requests failing",
    "{service} TLS certificate expiry — 3 days remaining before hard failure",
    "Database deadlock storm in {service} degrading throughput by 80%",
    "{service} deployment rollback required — health checks failing post-deploy",
    "DNS resolution intermittently failing for {service} in us-east-1",
    "{service} rate limit breached — clients receiving 429 responses at scale",
    "Memory leak detected in {service} — heap growing unbounded since last deploy",
    "{service} upstream timeout causing cascading failure across dependent services",
    "Auth token validation failures spiking in {service} — 15% rejection rate",
    "{service} message queue backlog exceeding 50,000 unprocessed messages",
    "CPU throttling on all {service} pods — scheduler saturation confirmed",
    "{service} API degradation — partial availability degraded across regions",
    "Cascading failure propagated through {service} to three downstream services",
    "Config change in {service} broke authentication flow for all users",
    "{service}: replica lag exceeded 30 seconds causing stale reads",
    "{service} health checks failing — pod removed from load balancer rotation",
    "Slow query regression in {service} — full table scan on hot path",
    "{service} circuit breaker opened — all requests being rejected",
    "Network partition isolating {service} cluster nodes in secondary AZ",
    "{service}: connection refused on port 8080 — process crashed",
    "{service} pod count dropped to zero after HPA misconfiguration",
]

ROOT_CAUSE_TEMPLATES = [
    "A misconfigured connection pool setting (max_connections=10) was deployed with the v{ver} "
    "release, causing connection starvation under normal production traffic. The pool size "
    "configuration was not validated against production load profiles during the canary rollout.",

    "A memory leak introduced in the v{ver} refactor of the request handler failed to release "
    "HTTP client objects after connection close. Under sustained load the JVM heap grew by "
    "2GB over 4 hours until the OOM killer terminated the process.",

    "Debug log verbosity was silently enabled in a hotfix deployed 3 weeks prior and never "
    "disabled. The volume mounted at /var/log filled to 100%, blocking all write I/O on the "
    "affected node. No disk utilization alert was configured for that volume.",

    "A certificate renewal cron job silently failed due to a permissions change on the ACME "
    "account private key (chmod 600 → chmod 640 after a Puppet run). The failure produced no "
    "alert and the certificate expiry was only surfaced by TLS handshake errors in end-user clients.",

    "A database migration added a NOT NULL column without a DEFAULT value. The migration was "
    "validated against a 10k-row staging dataset but production had 45 million rows, causing "
    "all INSERT statements to fail immediately after the migration was applied.",

    "A dependency upgrade bumped the Redis client from v3 to v4, changing the connection "
    "pool initialization API. The pool was inadvertently created with max_connections=0, "
    "silently falling back to per-request connection creation and exhausting file descriptors.",

    "A deployment of v{ver} of the rate-limiter service contained an incorrect limits.yaml "
    "that set all per-client limits to 0, blocking 100% of API traffic for 8 minutes "
    "until the config was rolled back via GitOps.",

    "A DNS A record TTL was set to 5 seconds during a canary deployment but the rollback "
    "targeted the CNAME rather than the A record. Approximately 30% of clients continued "
    "routing to the decommissioned pod for over 10 minutes.",

    "An upstream vendor changed their Authorization header format without publishing a "
    "deprecation notice. The {service} SDK had no retry logic for 401 responses, causing "
    "a hard failure for every request after the change was activated on the vendor side.",

    "A race condition in the session invalidation code path in v{ver} allowed stale JWT tokens "
    "to pass validation for up to 5 minutes post-logout. The timing window was triggered by "
    "a load spike that surfaced the race in a concurrent invalidation path.",

    "Infrastructure auto-scaling failed to trigger because the CloudWatch metric evaluation "
    "period was set to 10 minutes instead of 1 minute, allowing CPU to saturate at 99% "
    "before new {service} pods were scheduled by the HPA.",

    "An ORM upgrade in v{ver} introduced a query that performed a full table scan on a 45M-row "
    "table due to a missing composite index on the new filter predicate added in the migration. "
    "The EXPLAIN ANALYZE was not reviewed as part of the PR approval.",

    "A Kubernetes node pool upgrade drained nodes faster than the pod disruption budget allowed, "
    "leaving {service} running on a single replica. A concurrent traffic spike exhausted "
    "the lone pod and caused a service outage lasting 22 minutes.",

    "Secrets rotation was applied to the primary database password in Vault but the {service} "
    "connection pool still held connections authenticated with the old password. New connection "
    "attempts failed with 'authentication failed' after the rotation completed.",

    "A feature flag for v{ver} was enabled at 100% immediately rather than via gradual rollout. "
    "The new code path contained a null pointer exception for users with empty profile fields, "
    "affecting approximately 12% of the active user base.",
]

LESSONS_LEARNED_TEMPLATES = [
    "Add connection pool configuration validation to the deployment pipeline. Require pre-deploy "
    "load tests that benchmark pool sizing against production traffic profiles before rollout.",

    "Add heap growth rate alerting to all JVM and Node.js services. Include a memory leak "
    "detection checklist item in the code review template for all request handler refactors.",

    "Enforce log rotation policy via Terraform/Ansible for all production volumes. Add disk "
    "utilization monitors at 70%, 85%, and 95% thresholds with distinct PagerDuty priorities.",

    "Automate certificate expiry monitoring via cert-manager with 90/30/7-day Slack alerts. "
    "Add certificate renewal verification to the weekly ops checklist and on-call runbook.",

    "Require all database migrations to run against a production-scale dataset clone in staging. "
    "Block deployments if migration dry-run fails on the staging dataset.",

    "Pin major versions of all critical dependencies. Require explicit engineering review and "
    "integration test suite approval before any major-version library bump ships to production.",

    "Add configuration schema validation and diff review to CI/CD for every rate-limiter config "
    "change. Require a 5-minute canary with auto-rollback on >1% error rate increase.",

    "Validate DNS TTL strategy before each canary deployment. Document rollback steps for DNS "
    "record changes with explicit propagation wait times in the deployment runbook.",

    "Subscribe to all vendor API changelogs and security bulletins via RSS/email. Implement "
    "graceful 401 retry with exponential backoff in all outbound HTTP clients.",

    "Increase test coverage for concurrent code paths in session and auth flows. Add "
    "load-based integration tests that exercise the invalidation pipeline under concurrency.",

    "Audit all CloudWatch and Prometheus alert evaluation periods. Add an infrastructure "
    "scaling lag SLO: if scaling takes >2 minutes from alert to pod-ready, page on-call.",

    "Require EXPLAIN ANALYZE output for all migrations touching tables with >1M rows. Add a "
    "slow-query alert at 200ms to catch plan regressions before they propagate to production.",

    "Enforce minimum replica counts of 3 for all critical services via OPA/Gatekeeper admission "
    "webhook. Add node drain rate limits to PodDisruptionBudget for all critical workloads.",

    "Automate secrets rotation testing in a staging Vault namespace before applying to production. "
    "Implement connection pool drain-and-reconnect logic triggered on auth failure.",

    "Implement mandatory gradual feature flag rollout (1% → 10% → 50% → 100%) with "
    "automatic pause on error rate increase >0.5%. Add null-safety lint rules to pre-commit hooks.",
]

INVESTIGATION_NOTE_TEMPLATES = [
    "Checking metrics dashboard — p99 latency has spiked to {val}ms starting at {time}. "
    "Current error rate is {err}%. Pulling recent deployment history and config changes.",

    "Confirmed: issue is isolated to {service}. All other services in the cluster are healthy. "
    "Reviewing config diffs and deployments from the past 2 hours.",

    "Found a suspicious commit in the {time} deployment: {change}. "
    "Timeline correlates with incident start. Initiating rollback to verify.",

    "CPU is at {pct}% on all pods, memory is normal. Likely a hot loop or expensive query. "
    "Collecting async-profiler flame graphs from the affected pods now.",

    "Checked the dependency graph — {upstream} is showing elevated error rates which may be "
    "causing cascading failures in {service}. Looping in {upstream} on-call engineer.",

    "Issue started at exactly {time} — same timestamp as a config push to {service}. "
    "Reviewing the diff now. The updated pool size configuration looks suspect.",

    "Rollback of the {time} deployment is in progress via GitOps. ETA 5 minutes. "
    "Monitoring error rate and latency dashboards for improvement.",

    "Post-rollback status: error rate returning to baseline, p99 at {val}ms and falling. "
    "Will monitor for 30 minutes before declaring resolution.",

    "Root cause confirmed: {cause}. Writing hotfix now, targeting deployment after review.",

    "All metrics back to nominal. Closing investigation phase. "
    "Postmortem will be filed within 24 hours. Action items identified.",

    "Escalating to {team} on-call — root cause appears to be in their service area. "
    "Handing off with full Slack thread, Grafana links, and incident timeline.",

    "Completed runbook steps 1–3: cache flush and connection pool reset. No improvement. "
    "Proceeding to step 4: pod recycle with extended readiness probe timeout.",

    "Log analysis identified {count} distinct affected users. "
    "Customer Success notified. No data loss or corruption confirmed.",

    "Checked AWS and GCP status pages — no active regional incidents. "
    "The failure is internal. Proceeding with service-level root cause analysis.",

    "Database slow query log shows a full table scan on users ({count} rows) "
    "starting after the {time} migration. The new composite index was not created successfully.",
]

LOG_SNIPPET_TEMPLATES = [
    [
        "[ERROR] {ts} {service} - Connection pool exhausted: timeout after 30s waiting for connection",
        "[ERROR] {ts} {service} - Failed to acquire DB connection (pool_size=10, active=10, waiting=47)",
        "[WARN]  {ts} {service} - Request {req_id}: upstream timeout after 30001ms",
        "[ERROR] {ts} {service} - Unhandled ConnectionPoolTimeoutError in request handler",
        "[ERROR] {ts} {service} - Circuit breaker OPENED after 5 consecutive upstream failures",
    ],
    [
        "[WARN]  {ts} {service} - Memory usage at 89% (458Mi / 512Mi) — GC pressure increasing",
        "[WARN]  {ts} {service} - GC overhead limit exceeded — triggering heap dump",
        "[ERROR] {ts} {service} - java.lang.OutOfMemoryError: Java heap space",
        "[ERROR] {ts} {service} - OOMKilled: container exceeded memory limit of 512Mi",
        "[INFO]  {ts} {service} - Pod restarting (restart_count=4, backoff=160s)",
    ],
    [
        "[WARN]  {ts} {service} - Disk utilization at 95.2% on /var/data",
        "[ERROR] {ts} {service} - Write failed: OSError(28, 'No space left on device')",
        "[ERROR] {ts} {service} - Failed to write WAL segment: disk quota exceeded",
        "[CRIT]  {ts} {service} - Service entering read-only mode due to disk exhaustion",
        "[ERROR] {ts} {service} - Health check FAILED: unable to write to data directory",
    ],
    [
        "[WARN]  {ts} {service} - Certificate for {service}.internal expires in 0 days",
        "[ERROR] {ts} {service} - TLS handshake failed: x509: certificate has expired",
        "[ERROR] {ts} {service} - SSL_ERROR_RX_RECORD_TOO_LONG on upstream connection",
        "[ERROR] {ts} {service} - Health check FAILED: TLS certificate validation error",
        "[ERROR] {ts} {service} - All upstream targets returning TLS errors — service degraded",
    ],
    [
        "[ERROR] {ts} {service} - HTTP 500 Internal Server Error for request {req_id}",
        "[ERROR] {ts} {service} - NullPointerException in UserController.getProfile() line 247",
        "[ERROR] {ts} {service} - DB query failed: deadlock detected on relation 'users'",
        "[WARN]  {ts} {service} - Retry 3/3 exhausted for request {req_id} — propagating error",
        "[ERROR] {ts} {service} - Error rate exceeded threshold: 14.7% (SLO: 0.5%)",
    ],
]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def rand_ts_in_range(start: datetime, end: datetime) -> datetime:
    delta = end - start
    return start + timedelta(seconds=random.randint(0, int(delta.total_seconds())))


def rand_ts_after(base: datetime, min_minutes: int, max_minutes: int) -> datetime:
    return base + timedelta(minutes=random.randint(min_minutes, max_minutes))


# ---------------------------------------------------------------------------
# Clean
# ---------------------------------------------------------------------------

def clean_postgres(cur):
    print("    Truncating all seeded tables (RESTART IDENTITY CASCADE)...")
    cur.execute("""
        TRUNCATE
            incident_audit_log,
            escalation_policies,
            incident_tags,
            action_items,
            postmortems,
            incident_timeline,
            incidents,
            service_dependencies,
            services,
            role_change_log,
            users,
            teams,
            departments
        RESTART IDENTITY CASCADE
    """)


def clean_mongo(mongo_db):
    print("    Dropping MongoDB collections...")
    for coll in ("investigation_notes", "metric_snapshots", "log_snippets"):
        mongo_db[coll].drop()


# ---------------------------------------------------------------------------
# PostgreSQL seeders
# ---------------------------------------------------------------------------

def seed_departments(cur) -> dict:
    """Returns {department_name: department_id}."""
    dept_map = {}
    for d in DEPARTMENT_DEFINITIONS:
        cur.execute(
            "INSERT INTO departments (department_name, description) VALUES (%s, %s) RETURNING department_id",
            (d["name"], d["description"]),
        )
        dept_map[d["name"]] = cur.fetchone()[0]
    print(f"    Created {len(dept_map)} departments")
    return dept_map


def seed_teams(cur, dept_map: dict) -> list:
    team_ids = []
    for idx, t in enumerate(TEAM_DEFINITIONS):
        dept_idx = TEAM_DEPT_MAP[idx]
        dept_name = DEPARTMENT_DEFINITIONS[dept_idx]["name"]
        dept_id = dept_map[dept_name]
        cur.execute(
            "INSERT INTO teams (team_name, slack_channel, department_id) VALUES (%s, %s, %s) RETURNING team_id",
            (t["name"], t["slack"], dept_id),
        )
        team_ids.append(cur.fetchone()[0])
    print(f"    Created {len(team_ids)} teams")
    return team_ids


def seed_users(cur, team_ids: list) -> list:
    # Pre-compute the default password hash once (bcrypt is intentionally slow)
    default_pw_hash = bcrypt.hashpw(b"password123", bcrypt.gensalt()).decode()

    user_ids = []
    for full_name, email_prefix, role, team_idx in USER_DEFINITIONS:
        actual_team_id = team_ids[team_idx] if team_idx is not None else None
        cur.execute(
            """INSERT INTO users (email, full_name, role, team_id, password_hash)
               VALUES (%s, %s, %s, %s, %s) RETURNING user_id""",
            (f"{email_prefix}@postmortem.internal", full_name, role, actual_team_id, default_pw_hash),
        )
        user_ids.append(cur.fetchone()[0])
    print(f"    Created {len(user_ids)} users")
    return user_ids


def link_managers_to_departments(cur):
    """Set departments.manager_id for each department based on manager email mapping."""
    for email, dept_name in MANAGER_DEPT_MAP.items():
        cur.execute(
            """
            UPDATE departments d
            SET manager_id = (SELECT user_id FROM users WHERE email = %s)
            WHERE d.department_name = %s
            """,
            (email, dept_name),
        )
    print("    Linked managers to departments")


def seed_role_change_log(cur, user_ids: list):
    """Insert a few historical role change log entries for demo realism."""
    # Find user_ids for specific people to create realistic promotion history
    cur.execute(
        "SELECT user_id, role, full_name FROM users WHERE role IN ('lead', 'senior_engineer') ORDER BY user_id LIMIT 6"
    )
    targets = cur.fetchall()
    if not targets:
        return

    # Use the admin user as the changer
    cur.execute("SELECT user_id FROM users WHERE role = 'admin' LIMIT 1")
    admin_row = cur.fetchone()
    if not admin_row:
        return
    admin_id = admin_row[0]

    history = [
        ("engineer",        "senior_engineer", "Promoted for consistent delivery and mentoring"),
        ("senior_engineer", "lead",            "Appointed team lead after previous lead departed"),
        ("engineer",        "senior_engineer", "Promoted after completing system design certification"),
    ]

    for i, (uid, role, _) in enumerate(targets[:3]):
        old_role, new_role, reason = history[i % len(history)]
        # Find the team for this user
        cur.execute("SELECT team_id FROM users WHERE user_id = %s", (uid,))
        team_row = cur.fetchone()
        team_id  = team_row[0] if team_row else None
        when = NOW - timedelta(days=random.randint(30, 180))
        cur.execute(
            """
            INSERT INTO role_change_log
                (user_id, old_role, new_role, old_team_id, new_team_id, changed_by, reason, created_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (uid, old_role, new_role, team_id, team_id, admin_id, reason, when),
        )
    print("    Created sample role change log entries")


def seed_services(cur, team_ids: list) -> dict:
    """Returns {service_name: service_id}."""
    service_map = {}
    for svc_name, desc, team_idx, criticality in SERVICE_DEFINITIONS:
        cur.execute(
            """INSERT INTO services (service_name, description, team_id, criticality)
               VALUES (%s, %s, %s, %s) RETURNING service_id""",
            (svc_name, desc, team_ids[team_idx], criticality),
        )
        service_map[svc_name] = cur.fetchone()[0]
    print(f"    Created {len(service_map)} services")
    return service_map


def seed_dependencies(cur, service_map: dict) -> int:
    count = 0
    for upstream_name, downstream_name, dep_type in DEPENDENCY_EDGES:
        up_id = service_map.get(upstream_name)
        dn_id = service_map.get(downstream_name)
        if up_id is None or dn_id is None:
            continue
        cur.execute(
            """INSERT INTO service_dependencies (upstream_id, downstream_id, dependency_type)
               VALUES (%s, %s, %s)
               ON CONFLICT (upstream_id, downstream_id) DO NOTHING""",
            (up_id, dn_id, dep_type),
        )
        count += cur.rowcount
    print(f"    Created {count} service dependency edges")
    return count


def seed_escalation_policies(cur, service_map: dict, user_ids: list):
    # 3-level escalation for every critical and high criticality service
    escalation_services = [
        name for name, _, _, crit in SERVICE_DEFINITIONS if crit in ("critical", "high")
    ]
    notify_after = {1: 15, 2: 30, 3: 60}
    count = 0
    for svc_name in escalation_services:
        svc_id = service_map[svc_name]
        sampled = random.sample(user_ids, 3)
        for level in (1, 2, 3):
            cur.execute(
                """INSERT INTO escalation_policies
                   (service_id, escalation_level, notify_user_id, notify_after_minutes)
                   VALUES (%s, %s, %s, %s)
                   ON CONFLICT (service_id, escalation_level) DO NOTHING""",
                (svc_id, level, sampled[level - 1], notify_after[level]),
            )
            count += cur.rowcount
    print(f"    Created {count} escalation policy entries")


def seed_incidents(cur, service_map: dict, user_ids: list) -> list:
    """Returns list of (incident_id, status, service_name, service_id, detected_at)."""
    service_names = list(service_map.keys())
    service_ids   = [service_map[n] for n in service_names]

    # Severity pool: P1=10%, P2=20%, P3=40%, P4=30%
    severity_pool = ["P1"] * 10 + ["P2"] * 20 + ["P3"] * 40 + ["P4"] * 30
    # Status pool: closed=40%, resolved=35%, investigating=10%, acknowledged=8%, open=7%
    status_pool   = (["closed"] * 40 + ["resolved"] * 35 +
                     ["investigating"] * 10 + ["acknowledged"] * 8 + ["open"] * 7)

    # Acknowledgement delay ranges (min, max) in minutes per severity
    ack_delay   = {"P1": (5, 20),   "P2": (10, 45),  "P3": (30, 180),  "P4": (60, 480)}
    # Resolution delay ranges (after ack) in minutes per severity
    res_delay   = {"P1": (30, 240), "P2": (60, 480), "P3": (120, 1440),"P4": (240, 4320)}

    incidents = []

    for _ in range(220):
        severity = random.choice(severity_pool)
        status   = random.choice(status_pool)

        # P1/P2 bias: rarely stays open/acknowledged — usually investigated or beyond
        if severity in ("P1", "P2") and status in ("open", "acknowledged"):
            status = random.choice(["investigating", "resolved", "closed"])

        svc_idx  = random.randint(0, len(service_names) - 1)
        svc_name = service_names[svc_idx]
        svc_id   = service_ids[svc_idx]

        title = random.choice(INCIDENT_TITLE_TEMPLATES).format(service=svc_name)
        desc  = (
            f"Automated alert fired for {svc_name}. On-call engineer notified via PagerDuty. "
            f"Severity assessed as {severity}. Investigation in progress."
        )

        detected_at     = rand_ts_in_range(SIX_MONTHS_AGO, NOW - timedelta(hours=2))
        acknowledged_at = None
        resolved_at     = None
        closed_at       = None

        if status in ("acknowledged", "investigating", "resolved", "closed"):
            acknowledged_at = rand_ts_after(detected_at, *ack_delay[severity])
        if status in ("resolved", "closed"):
            resolved_at = rand_ts_after(acknowledged_at, *res_delay[severity])
        if status == "closed":
            closed_at = rand_ts_after(resolved_at, 60, 2880)

        reporter = random.choice(user_ids)
        assignee = random.choice(user_ids)

        cur.execute(
            """INSERT INTO incidents
               (title, description, severity, status, service_id,
                reported_by, assigned_to,
                detected_at, acknowledged_at, resolved_at, closed_at, created_at)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
               RETURNING incident_id""",
            (title, desc, severity, status, svc_id,
             reporter, assignee,
             detected_at, acknowledged_at, resolved_at, closed_at, detected_at),
        )
        incident_id = cur.fetchone()[0]
        incidents.append((incident_id, status, svc_name, svc_id, detected_at))

    print(f"    Created {len(incidents)} incidents")
    return incidents


def seed_incident_tags(cur, incidents: list):
    cur.execute("SELECT tag_id FROM tags ORDER BY tag_id")
    all_tag_ids = [row[0] for row in cur.fetchall()]

    count = 0
    for incident_id, *_ in incidents:
        n_tags = random.randint(2, 4)
        chosen = random.sample(all_tag_ids, min(n_tags, len(all_tag_ids)))
        for tag_id in chosen:
            cur.execute(
                "INSERT INTO incident_tags (incident_id, tag_id) VALUES (%s, %s) "
                "ON CONFLICT DO NOTHING",
                (incident_id, tag_id),
            )
            count += cur.rowcount
    print(f"    Assigned {count} tags to incidents")


def seed_postmortems(cur, incidents: list, user_ids: list) -> list:
    """Returns list of (postmortem_id, incident_id)."""
    eligible = [
        (iid, status, svc, svc_id, det)
        for iid, status, svc, svc_id, det in incidents
        if status in ("resolved", "closed")
    ]

    postmortems = []
    for incident_id, status, svc_name, svc_id, detected_at in eligible:
        ver = f"{random.randint(1,5)}.{random.randint(0,20)}.{random.randint(0,9)}"

        root_cause = random.choice(ROOT_CAUSE_TEMPLATES).format(
            ver=ver, service=svc_name
        )
        summary = (
            f"On {detected_at.strftime('%Y-%m-%d at %H:%M UTC')}, {svc_name} experienced "
            f"a service degradation that impacted production users. The incident was detected "
            f"via automated alerting and resolved by the on-call engineering team."
        )
        impact = (
            f"The incident affected {svc_name} for approximately "
            f"{random.randint(15, 480)} minutes. An estimated "
            f"{random.randint(500, 50000):,} requests were impacted. "
            + ("No data loss was confirmed." if random.random() > 0.08
               else "Partial data inconsistency was detected and remediated.")
        )
        lessons = random.choice(LESSONS_LEARNED_TEMPLATES)
        author  = random.choice(user_ids)

        pm_status = (
            "published" if status == "closed"
            else random.choice(["draft", "in_review", "published"])
        )
        pm_created_at = detected_at + timedelta(hours=random.randint(2, 48))
        published_at  = None
        if pm_status == "published":
            published_at = pm_created_at + timedelta(days=random.randint(0, 5))

        cur.execute(
            """INSERT INTO postmortems
               (incident_id, summary, root_cause, impact_description, lessons_learned,
                author_id, status, created_at, published_at)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
               RETURNING postmortem_id""",
            (incident_id, summary, root_cause, impact, lessons,
             author, pm_status, pm_created_at, published_at),
        )
        postmortem_id = cur.fetchone()[0]
        postmortems.append((postmortem_id, incident_id))

    print(f"    Created {len(postmortems)} postmortems")
    return postmortems


def seed_action_items(cur, postmortems: list, user_ids: list):
    ACTION_DESCRIPTIONS = [
        "Add connection pool size monitoring alert to PagerDuty with P2 severity",
        "Update deployment runbook with connection pool validation checklist",
        "Implement automated rollback trigger on error rate exceeding 5%",
        "Add heap memory growth alert at 80% of configured pod limit",
        "Schedule quarterly disk capacity review for all production volumes",
        "Enable log rotation for all services using file-based logging",
        "Automate certificate expiry monitoring with 90/30/7-day staggered alerts",
        "Migrate critical services to auto-renewing TLS certificates via cert-manager",
        "Add database migration dry-run to CI/CD pipeline before every deploy",
        "Provision staging environment that mirrors production row counts",
        "Pin critical dependency major versions and require explicit review for bumps",
        "Add API compatibility test suite for all external library major upgrades",
        "Implement canary deployment with auto-rollback for config file changes",
        "Subscribe to vendor API changelog and security bulletin notifications",
        "Add distributed tracing spans to session invalidation code path",
        "Audit all Prometheus alert evaluation periods for correctness",
        "Require EXPLAIN ANALYZE review for migrations on tables with over 1M rows",
        "Enforce minimum 3 replicas for critical services via OPA admission policy",
        "Implement secrets rotation smoke test in staging before production apply",
        "Add null-safety lint rule to pre-commit hooks for user-facing code",
        "Create incident response playbook for connection pool exhaustion scenarios",
        "Implement feature flag gradual rollout with auto-pause on error spike",
        "Add synthetic monitoring for all critical user-facing journeys",
        "Schedule quarterly escalation policy review with team leads",
        "Document blast radius dependency map for all critical services in Confluence",
    ]

    priorities = ["critical", "high", "medium", "low"]
    pri_weights = [1, 3, 5, 3]
    today = date.today()
    count = 0

    for postmortem_id, incident_id in postmortems:
        n_items = random.randint(2, 4)
        chosen_descs = random.sample(ACTION_DESCRIPTIONS, n_items)

        for desc in chosen_descs:
            priority    = random.choices(priorities, weights=pri_weights)[0]
            days_offset = random.randint(-30, 90)
            deadline    = today + timedelta(days=days_offset)

            if days_offset < 0:
                # Past deadline — overdue or already completed
                action_status = random.choices(
                    ["open", "completed", "cancelled"], weights=[5, 3, 1]
                )[0]
            else:
                action_status = random.choices(
                    ["open", "in_progress", "completed", "cancelled"], weights=[3, 3, 3, 1]
                )[0]

            completed_at = None
            if action_status == "completed":
                completed_at = datetime.combine(
                    deadline - timedelta(days=random.randint(0, max(0, days_offset))),
                    datetime.min.time(),
                )

            cur.execute(
                """INSERT INTO action_items
                   (postmortem_id, description, assignee_id, priority, status, deadline, completed_at)
                   VALUES (%s, %s, %s, %s, %s, %s, %s)""",
                (postmortem_id, desc, random.choice(user_ids),
                 priority, action_status, deadline, completed_at),
            )
            count += 1

    print(f"    Created {count} action items")


def seed_timeline_extras(cur, incidents: list, user_ids: list):
    """Add realistic comment and investigation_update entries to incident timelines."""
    svc_names = list({svc for _, _, svc, _, _ in incidents})

    COMMENTS = [
        "Notified on-call rotation. Waiting for acknowledgement from primary.",
        "Checked Grafana — metrics look anomalous across the board. Escalating to team lead.",
        "Customer support is receiving user reports. Correlates with this incident.",
        "Dependency {svc} also showing elevated error rates — possible cascade.",
        "Attempted cache flush — no improvement observed. Trying next runbook step.",
        "Rollback initiated via GitOps. Estimated completion in 5 minutes.",
        "Rollback complete. Monitoring dashboards for stabilization over next 15 minutes.",
        "Incident resolved. Stakeholders notified. Postmortem scheduled for tomorrow.",
        "All metrics nominal for 30 minutes. Extending monitoring before declaring all-clear.",
        "Flagging for postmortem. Will schedule retrospective with team this week.",
    ]

    UPDATES = [
        "CPU spiked to {pct}% at {time}. Root cause not yet identified. Flame graphs in progress.",
        "Suspicious deployment detected at {time}. Reviewing diff with author now.",
        "Error rate peaked at {pct}% before stabilizing. Estimated {count} affected requests.",
        "Correlated with upstream {svc} degradation. Coordinating handoff with their on-call.",
        "Config rollback reduced error rate from {pct}% to 0.2% in under 3 minutes.",
        "Database slow query identified as likely root cause. Index rebuild queued.",
        "Runbook steps 1–4 completed without resolution. Escalating to Level 2 on-call.",
        "External dependency outage confirmed via vendor status page. Waiting on vendor ETA.",
    ]

    count = 0
    for incident_id, status, svc_name, svc_id, detected_at in incidents:
        if random.random() > 0.65:
            continue
        n_entries = random.randint(1, 4)
        ts = detected_at + timedelta(minutes=random.randint(3, 20))

        for _ in range(n_entries):
            event_type = random.choice(["comment", "investigation_update"])
            user_id    = random.choice(user_ids)
            rand_svc   = random.choice(svc_names)

            if event_type == "comment":
                desc = random.choice(COMMENTS).format(svc=rand_svc)
            else:
                rand_time = (detected_at + timedelta(minutes=random.randint(5, 60))).strftime("%H:%M")
                desc = random.choice(UPDATES).format(
                    pct=round(random.uniform(5, 40), 1),
                    time=rand_time,
                    count=f"{random.randint(200, 15000):,}",
                    svc=rand_svc,
                )

            cur.execute(
                """INSERT INTO incident_timeline
                   (incident_id, user_id, event_type, description, created_at)
                   VALUES (%s, %s, %s, %s, %s)""",
                (incident_id, user_id, event_type, desc, ts),
            )
            count += 1
            ts += timedelta(minutes=random.randint(5, 30))

    print(f"    Added {count} manual timeline entries")


# ---------------------------------------------------------------------------
# MongoDB seeders
# ---------------------------------------------------------------------------

def seed_investigation_notes(mongo_db, incidents: list, user_ids: list):
    collection   = mongo_db["investigation_notes"]
    svc_names    = list({svc for _, _, svc, _, _ in incidents})
    note_types   = ["hypothesis", "finding", "update", "resolution"]
    docs         = []

    for incident_id, status, svc_name, svc_id, detected_at in incidents:
        n_notes = random.randint(2, 5)
        ts      = detected_at + timedelta(minutes=random.randint(2, 10))

        for j in range(n_notes):
            note_type = note_types[min(j, len(note_types) - 1)]
            template  = random.choice(INVESTIGATION_NOTE_TEMPLATES)

            content = template.format(
                val      = random.randint(200, 5000),
                time     = (detected_at + timedelta(minutes=random.randint(0, 60))).strftime("%H:%M UTC"),
                err      = round(random.uniform(1.5, 25.0), 1),
                service  = svc_name,
                upstream = random.choice(svc_names),
                change   = "reduced max_pool_size from 50 to 10 in pool.yaml",
                pct      = random.randint(60, 99),
                count    = f"{random.randint(500, 50000):,}",
                cause    = "misconfigured connection pool limit deployed without load testing",
                team     = "Infrastructure",
            )

            docs.append({
                "incident_id"    : incident_id,
                "author_user_id" : random.choice(user_ids),
                "service_name"   : svc_name,
                "note_type"      : note_type,
                "content"        : content,
                "timestamp"      : ts,
                "is_pinned"      : random.random() < 0.08,
            })
            ts += timedelta(minutes=random.randint(5, 45))

    collection.insert_many(docs)
    collection.create_index("incident_id")
    print(f"    Inserted {len(docs)} investigation notes into MongoDB")


def seed_metric_snapshots(mongo_db, incidents: list):
    collection = mongo_db["metric_snapshots"]
    docs       = []

    for incident_id, status, svc_name, svc_id, detected_at in incidents:
        under_stress = status in ("resolved", "closed", "investigating")
        cpu_base = random.uniform(72, 99) if under_stress else random.uniform(25, 65)

        docs.append({
            "incident_id" : incident_id,
            "service_name": svc_name,
            "captured_at" : detected_at,
            "metrics": {
                "cpu_percent"         : round(cpu_base + random.uniform(-3, 3), 2),
                "memory_percent"      : round(random.uniform(55, 98), 2),
                "disk_percent"        : round(random.uniform(35, 97), 2),
                "latency_p50_ms"      : round(random.uniform(8, 300), 1),
                "latency_p95_ms"      : round(random.uniform(150, 2000), 1),
                "latency_p99_ms"      : round(random.uniform(400, 8000), 1),
                "error_rate_percent"  : round(random.uniform(0.3, 28.0), 2),
                "request_rate_per_sec": round(random.uniform(20, 5000), 1),
                "active_connections"  : random.randint(8, 512),
                "gc_pause_ms"         : round(random.uniform(0, 2500), 1),
            },
            "host_info": {
                "pod_count" : random.randint(1, 20),
                "node_count": random.randint(1, 6),
                "region"    : random.choice(["us-east-1", "us-west-2", "eu-west-1", "ap-southeast-1"]),
                "cluster"   : random.choice(["prod-eks-01", "prod-eks-02", "prod-gke-01"]),
            },
        })

    collection.insert_many(docs)
    collection.create_index("incident_id")
    print(f"    Inserted {len(docs)} metric snapshots into MongoDB")


def seed_log_snippets(mongo_db, incidents: list):
    collection = mongo_db["log_snippets"]
    docs       = []

    for incident_id, status, svc_name, svc_id, detected_at in incidents:
        log_template = random.choice(LOG_SNIPPET_TEMPLATES)
        req_id       = f"req_{random.randint(100000, 999999)}"
        ts_str       = (
            detected_at.strftime("%Y-%m-%dT%H:%M:%S.")
            + f"{random.randint(0, 999):03d}Z"
        )

        log_lines = [
            line.format(ts=ts_str, service=svc_name, req_id=req_id)
            for line in log_template
        ]

        docs.append({
            "incident_id" : incident_id,
            "service_name": svc_name,
            "captured_at" : detected_at,
            "log_lines"   : log_lines,
            "log_level"   : "ERROR",
            "pod_name"    : f"{svc_name}-{random.randint(10,99)}-{random.randint(10000,99999):05d}",
            "namespace"   : "production",
            "line_count"  : len(log_lines),
        })

    collection.insert_many(docs)
    collection.create_index("incident_id")
    print(f"    Inserted {len(docs)} log snippets into MongoDB")


# ---------------------------------------------------------------------------
# Live incident
# ---------------------------------------------------------------------------

def create_live_incident(pg_conn, mongo_db, service_map: dict, user_ids: list):
    """Create a single P1 open incident right now for live demo purposes."""
    critical_svcs = [name for name, _, _, crit in SERVICE_DEFINITIONS if crit == "critical"]
    svc_name      = random.choice(critical_svcs)
    svc_id        = service_map[svc_name]
    now           = datetime.now()
    reporter      = user_ids[0]
    assignee      = user_ids[1]

    title = f"[LIVE] {svc_name}: production outage — 100% of requests failing"
    desc  = (
        f"P1 production incident detected at {now.strftime('%H:%M UTC')}. "
        f"{svc_name} is returning 5xx errors for all incoming requests. "
        f"PagerDuty high-urgency alert fired. Primary on-call engineer engaged."
    )

    with pg_conn.cursor() as cur:
        cur.execute(
            """INSERT INTO incidents
               (title, description, severity, status, service_id,
                reported_by, assigned_to, detected_at, created_at)
               VALUES (%s, %s, 'P1', 'open', %s, %s, %s, %s, %s)
               RETURNING incident_id""",
            (title, desc, svc_id, reporter, assignee, now, now),
        )
        incident_id = cur.fetchone()[0]

        # Assign 2–3 relevant tags
        cur.execute(
            "SELECT tag_id FROM tags WHERE tag_name IN "
            "('cascading-failure', 'timeout', 'database', 'deployment') LIMIT 3"
        )
        for (tag_id,) in cur.fetchall():
            cur.execute(
                "INSERT INTO incident_tags (incident_id, tag_id) VALUES (%s, %s) "
                "ON CONFLICT DO NOTHING",
                (incident_id, tag_id),
            )

    pg_conn.commit()

    # MongoDB: investigation note
    mongo_db["investigation_notes"].insert_one({
        "incident_id"   : incident_id,
        "author_user_id": reporter,
        "service_name"  : svc_name,
        "note_type"     : "hypothesis",
        "content"       : (
            f"LIVE INCIDENT OPENED. {svc_name} is returning 5xx for 100% of requests. "
            f"Error rate: 100%. p99 latency: timeout. "
            f"Checking recent deployments, config changes, and upstream dependencies now."
        ),
        "timestamp" : now,
        "is_pinned" : True,
    })

    # MongoDB: metric snapshot
    mongo_db["metric_snapshots"].insert_one({
        "incident_id" : incident_id,
        "service_name": svc_name,
        "captured_at" : now,
        "metrics": {
            "cpu_percent"         : 99.8,
            "memory_percent"      : 97.4,
            "disk_percent"        : 44.1,
            "latency_p50_ms"      : 30001.0,
            "latency_p95_ms"      : 30001.0,
            "latency_p99_ms"      : 30001.0,
            "error_rate_percent"  : 100.0,
            "request_rate_per_sec": 0.0,
            "active_connections"  : 512,
            "gc_pause_ms"         : 0.0,
        },
        "host_info": {
            "pod_count" : 1,
            "node_count": 3,
            "region"    : "us-east-1",
            "cluster"   : "prod-eks-01",
        },
    })

    # MongoDB: log snippet
    ts_str = now.strftime("%Y-%m-%dT%H:%M:%S.000Z")
    mongo_db["log_snippets"].insert_one({
        "incident_id" : incident_id,
        "service_name": svc_name,
        "captured_at" : now,
        "log_lines": [
            f"[CRIT]  {ts_str} {svc_name} - PRODUCTION OUTAGE: service unreachable on all pods",
            f"[ERROR] {ts_str} {svc_name} - Connection refused on all upstream targets (0/3 healthy)",
            f"[ERROR] {ts_str} {svc_name} - Health check FAILED: no instances passing readiness probe",
            f"[ERROR] {ts_str} {svc_name} - Circuit breaker OPEN — all requests rejected immediately",
            f"[CRIT]  {ts_str} {svc_name} - PagerDuty P1 high-urgency alert triggered",
        ],
        "log_level": "CRITICAL",
        "pod_name" : f"{svc_name}-live-00001",
        "namespace": "production",
        "line_count": 5,
    })

    print(f"\n  {'='*48}")
    print(f"  LIVE P1 INCIDENT CREATED")
    print(f"  incident_id  : {incident_id}")
    print(f"  service      : {svc_name}")
    print(f"  title        : {title}")
    print(f"  detected_at  : {now.isoformat()}")
    print(f"  {'='*48}")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="PostMortem data simulator — seed PostgreSQL + MongoDB with realistic demo data"
    )
    parser.add_argument(
        "--clean",
        action="store_true",
        help="Wipe all seeded data and re-seed from scratch",
    )
    parser.add_argument(
        "--live",
        action="store_true",
        help="Create one live P1 incident (for demo purposes; requires existing seeded data)",
    )
    args = parser.parse_args()

    if not args.clean and not args.live:
        parser.print_help()
        print("\nTip: run with --clean to seed demo data, or --live to create a live P1 incident.")
        sys.exit(0)

    print("Connecting to databases...")
    try:
        pg_conn  = get_pg_conn()
        mongo_db = get_mongo_db()
        print("  PostgreSQL: connected")
        print("  MongoDB:    connected")
    except Exception as exc:
        print(f"\nERROR: Could not connect to a database: {exc}")
        sys.exit(1)

    start = datetime.now()

    # ---- Full seed (--clean) -----------------------------------------------
    if args.clean:
        print(f"\n[1/11] Cleaning existing data...")
        with pg_conn.cursor() as cur:
            clean_postgres(cur)
        clean_mongo(mongo_db)
        pg_conn.commit()

        print(f"\n[2/11] Seeding departments...")
        with pg_conn.cursor() as cur:
            dept_map = seed_departments(cur)
        pg_conn.commit()

        print(f"\n[3/11] Seeding teams...")
        with pg_conn.cursor() as cur:
            team_ids = seed_teams(cur, dept_map)
        pg_conn.commit()

        print(f"\n[4/11] Seeding users...")
        with pg_conn.cursor() as cur:
            user_ids = seed_users(cur, team_ids)
        pg_conn.commit()

        print(f"\n[5/11] Linking managers to departments...")
        with pg_conn.cursor() as cur:
            link_managers_to_departments(cur)
        pg_conn.commit()

        print(f"\n[6/11] Seeding services...")
        with pg_conn.cursor() as cur:
            service_map = seed_services(cur, team_ids)
        pg_conn.commit()

        print(f"\n[7/11] Seeding service dependencies...")
        with pg_conn.cursor() as cur:
            seed_dependencies(cur, service_map)
        pg_conn.commit()

        print(f"\n[8/11] Seeding escalation policies...")
        with pg_conn.cursor() as cur:
            seed_escalation_policies(cur, service_map, user_ids)
        pg_conn.commit()

        print(f"\n[9/11] Seeding incidents, tags, and timeline entries...")
        with pg_conn.cursor() as cur:
            incidents = seed_incidents(cur, service_map, user_ids)
            seed_incident_tags(cur, incidents)
            seed_timeline_extras(cur, incidents, user_ids)
        pg_conn.commit()

        print(f"\n[10/11] Seeding postmortems, action items, and role change log...")
        with pg_conn.cursor() as cur:
            postmortems = seed_postmortems(cur, incidents, user_ids)
            seed_action_items(cur, postmortems, user_ids)
            seed_role_change_log(cur, user_ids)
        pg_conn.commit()

        print(f"\n[11/11] Seeding MongoDB collections...")
        seed_investigation_notes(mongo_db, incidents, user_ids)
        seed_metric_snapshots(mongo_db, incidents)
        seed_log_snippets(mongo_db, incidents)

        elapsed = (datetime.now() - start).total_seconds()
        n_eligible = len([i for i in incidents if i[1] in ("resolved", "closed")])
        n_action   = n_eligible * 3  # approximate average 3 per postmortem

        print(f"\n{'='*52}")
        print(f"Seed complete in {elapsed:.1f}s")
        print(f"  Departments    : {len(DEPARTMENT_DEFINITIONS)}")
        print(f"  Teams          : {len(TEAM_DEFINITIONS)}")
        print(f"  Users          : {len(USER_DEFINITIONS)}")
        print(f"  Services       : {len(SERVICE_DEFINITIONS)}")
        print(f"  Dep edges      : {len(DEPENDENCY_EDGES)}")
        print(f"  Incidents      : {len(incidents)}")
        print(f"  Postmortems    : ~{n_eligible}")
        print(f"  Action items   : ~{n_action}")
        print(f"  Mongo docs     : ~{len(incidents) * 3} (notes + snapshots + logs)")
        print(f"{'='*52}")
        print(f"  Default password for all seeded users: password123")
        print(f"{'='*52}")

    # ---- Live incident (--live) --------------------------------------------
    if args.live:
        print(f"\n{'Creating live P1 incident...' if not args.clean else 'Creating live P1 incident on top of seeded data...'}")

        if not args.clean:
            # Load existing service_map and user_ids from the database
            with pg_conn.cursor() as cur:
                cur.execute("SELECT service_name, service_id FROM services")
                rows = cur.fetchall()
                if not rows:
                    print("\nERROR: No services found in PostgreSQL. Run --clean first to seed data.")
                    pg_conn.close()
                    sys.exit(1)
                service_map = {row[0]: row[1] for row in rows}

                cur.execute("SELECT user_id FROM users ORDER BY user_id")
                user_ids = [row[0] for row in cur.fetchall()]

        create_live_incident(pg_conn, mongo_db, service_map, user_ids)

    pg_conn.close()
    if not args.clean:
        print("\nDone!")


if __name__ == "__main__":
    main()
