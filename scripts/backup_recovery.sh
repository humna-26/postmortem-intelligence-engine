#!/bin/bash
# PostMortem — Backup & Recovery Procedures
# ==========================================
# This script documents the backup and recovery commands
# for both PostgreSQL and MongoDB databases.
#
# NOT intended to be run directly. This is reference documentation
# for the DBA / on-call engineer performing backup or recovery tasks.
#
# Database: postmortem (PostgreSQL), postmortem_docs (MongoDB)
# ==========================================

# =====================
# POSTGRESQL BACKUP
# =====================

# Full database dump (custom format, compressed)
pg_dump -U postgres -d postmortem -Fc -f backups/postmortem_pg_$(date +%Y%m%d_%H%M%S).dump

# Schema-only backup
pg_dump -U postgres -d postmortem --schema-only -f backups/postmortem_schema_$(date +%Y%m%d).sql

# Data-only backup
pg_dump -U postgres -d postmortem --data-only -f backups/postmortem_data_$(date +%Y%m%d).sql

# Specific table backup (e.g., incidents)
pg_dump -U postgres -d postmortem -t incidents -f backups/incidents_$(date +%Y%m%d).sql

# =====================
# POSTGRESQL RECOVERY
# =====================

# Restore from custom format dump
pg_restore -U postgres -d postmortem -c backups/postmortem_pg_YYYYMMDD_HHMMSS.dump

# Restore from SQL dump
psql -U postgres -d postmortem -f backups/postmortem_schema_YYYYMMDD.sql
psql -U postgres -d postmortem -f backups/postmortem_data_YYYYMMDD.sql

# Point-in-time recovery (requires WAL archiving to be enabled)
# 1. Stop PostgreSQL
# 2. Copy base backup to data directory
# 3. Create recovery.conf with recovery_target_time
# 4. Start PostgreSQL — it replays WAL up to specified time

# =====================
# MONGODB BACKUP
# =====================

# Full database dump
mongodump --db postmortem_docs --out backups/mongo_$(date +%Y%m%d_%H%M%S)

# Specific collection backup
mongodump --db postmortem_docs --collection investigation_notes --out backups/
mongodump --db postmortem_docs --collection metric_snapshots --out backups/
mongodump --db postmortem_docs --collection log_snippets --out backups/

# =====================
# MONGODB RECOVERY
# =====================

# Restore full database (drop existing first)
mongorestore --db postmortem_docs --drop backups/mongo_YYYYMMDD_HHMMSS/postmortem_docs/

# Restore specific collection
mongorestore --db postmortem_docs --collection investigation_notes --drop backups/postmortem_docs/investigation_notes.bson
mongorestore --db postmortem_docs --collection metric_snapshots --drop backups/postmortem_docs/metric_snapshots.bson
mongorestore --db postmortem_docs --collection log_snippets --drop backups/postmortem_docs/log_snippets.bson

# =====================
# BACKUP STRATEGY
# =====================
# Recommended schedule:
# - Full PostgreSQL dump: Daily at 2:00 AM
# - MongoDB dump: Daily at 2:15 AM
# - Schema-only backup: After every schema migration
# - Retention: Keep 7 daily, 4 weekly, 3 monthly backups
# - Store backups on separate storage from the database server
# - Test restore procedure monthly
