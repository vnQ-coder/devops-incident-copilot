"""Add monitoring tables: connectors, anomaly events, baselines, embeddings, notifications, audit log.

Revision ID: 002
Revises: 001
Create Date: 2026-03-19
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID, JSONB

revision: str = "002"
down_revision: Union[str, None] = "001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Enable pgvector extension
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    # --- Add new columns to analyses ---
    op.add_column("analyses", sa.Column("source_type", sa.String(20), nullable=False, server_default="upload"))
    op.add_column("analyses", sa.Column("similar_incidents", JSONB(), nullable=True))

    # --- Connector Configs ---
    op.create_table(
        "connector_configs",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("org_id", UUID(as_uuid=True), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("connector_type", sa.String(50), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("config", JSONB(), nullable=False, server_default="{}"),
        sa.Column("poll_interval_seconds", sa.Integer(), nullable=False, server_default="60"),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true")),
        sa.Column("enabled_metrics", JSONB(), nullable=True),
        sa.Column("log_queries", JSONB(), nullable=True),
        sa.Column("thresholds", JSONB(), nullable=True),
        sa.Column("last_poll_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_connector_configs_org", "connector_configs", ["org_id"])
    op.create_index("ix_connector_configs_active", "connector_configs", ["is_active"])

    # --- Anomaly Events ---
    op.create_table(
        "anomaly_events",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("org_id", UUID(as_uuid=True), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("connector_id", UUID(as_uuid=True), sa.ForeignKey("connector_configs.id"), nullable=False),
        sa.Column("detector_type", sa.String(50), nullable=False),
        sa.Column("metric_name", sa.String(255), nullable=False),
        sa.Column("service_name", sa.String(255), nullable=False, server_default=""),
        sa.Column("current_value", sa.Float(), nullable=False),
        sa.Column("baseline_value", sa.Float(), nullable=False),
        sa.Column("severity_score", sa.Float(), nullable=False, server_default="0.5"),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("raw_data", JSONB(), nullable=False, server_default="{}"),
        sa.Column("status", sa.String(20), nullable=False, server_default="new"),
        sa.Column("analysis_id", UUID(as_uuid=True), sa.ForeignKey("analyses.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_anomaly_events_org_created", "anomaly_events", ["org_id", "created_at"])
    op.create_index("ix_anomaly_events_status", "anomaly_events", ["status"])
    op.create_index("ix_anomaly_events_connector", "anomaly_events", ["connector_id"])

    # Now add FK from analyses to anomaly_events (circular ref)
    op.add_column("analyses", sa.Column(
        "anomaly_event_id", UUID(as_uuid=True),
        sa.ForeignKey("anomaly_events.id", name="fk_analyses_anomaly_event_id"),
        nullable=True,
    ))

    # --- Metric Baselines ---
    op.create_table(
        "metric_baselines",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("connector_id", UUID(as_uuid=True), sa.ForeignKey("connector_configs.id"), nullable=False),
        sa.Column("metric_name", sa.String(255), nullable=False),
        sa.Column("service_name", sa.String(255), nullable=False, server_default=""),
        sa.Column("baseline_mean", sa.Float(), nullable=False, server_default="0"),
        sa.Column("baseline_stddev", sa.Float(), nullable=False, server_default="0"),
        sa.Column("sample_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index(
        "ix_baselines_connector_metric", "metric_baselines",
        ["connector_id", "metric_name", "service_name"], unique=True,
    )

    # --- Incident Embeddings (pgvector) ---
    op.create_table(
        "incident_embeddings",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("analysis_id", UUID(as_uuid=True), sa.ForeignKey("analyses.id"), nullable=False, unique=True),
        sa.Column("summary_text", sa.Text(), nullable=False, server_default=""),
        sa.Column("resolution_text", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    # Add vector column via raw SQL (pgvector type not in SQLAlchemy core)
    op.execute("ALTER TABLE incident_embeddings ADD COLUMN embedding vector(1536)")
    op.execute("CREATE INDEX ix_incident_embeddings_vec ON incident_embeddings USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100)")

    # --- Notification Channels ---
    op.create_table(
        "notification_channels",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("org_id", UUID(as_uuid=True), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("channel_type", sa.String(50), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("config", JSONB(), nullable=False, server_default="{}"),
        sa.Column("severity_filter", JSONB(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_notification_channels_org", "notification_channels", ["org_id"])

    # --- Notification Logs ---
    op.create_table(
        "notification_logs",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("channel_id", UUID(as_uuid=True), sa.ForeignKey("notification_channels.id"), nullable=False),
        sa.Column("org_id", UUID(as_uuid=True), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("incident_id", sa.String(255), nullable=False),
        sa.Column("severity", sa.String(20), nullable=False),
        sa.Column("success", sa.Boolean(), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    # --- Alert Deduplication Tracking ---
    op.create_table(
        "alert_dedup_state",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("org_id", UUID(as_uuid=True), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("dedup_key", sa.String(500), nullable=False),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("event_count", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("last_alerted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cooldown_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="active"),
    )
    op.create_index("ix_alert_dedup_org_key", "alert_dedup_state", ["org_id", "dedup_key"], unique=True)

    # --- Audit Log ---
    op.create_table(
        "audit_logs",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("org_id", UUID(as_uuid=True), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("user_id", UUID(as_uuid=True), nullable=True),
        sa.Column("action", sa.String(100), nullable=False),
        sa.Column("resource_type", sa.String(100), nullable=False),
        sa.Column("resource_id", sa.String(255), nullable=True),
        sa.Column("details", JSONB(), nullable=True),
        sa.Column("ip_address", sa.String(45), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_audit_logs_org_created", "audit_logs", ["org_id", "created_at"])
    op.create_index("ix_audit_logs_action", "audit_logs", ["action"])

    # --- Service Map (Infrastructure Graph) ---
    op.create_table(
        "service_map",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("org_id", UUID(as_uuid=True), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("service_name", sa.String(255), nullable=False),
        sa.Column("depends_on", JSONB(), nullable=False, server_default="[]"),
        sa.Column("team", sa.String(255), nullable=True),
        sa.Column("slack_channel", sa.String(255), nullable=True),
        sa.Column("metadata", JSONB(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_service_map_org_name", "service_map", ["org_id", "service_name"], unique=True)

    # --- Incident Correlation Groups ---
    op.create_table(
        "correlation_groups",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("org_id", UUID(as_uuid=True), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("title", sa.String(500), nullable=False),
        sa.Column("root_event_id", UUID(as_uuid=True), nullable=True),
        sa.Column("event_ids", JSONB(), nullable=False, server_default="[]"),
        sa.Column("services_affected", JSONB(), nullable=False, server_default="[]"),
        sa.Column("status", sa.String(20), nullable=False, server_default="active"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_correlation_groups_org", "correlation_groups", ["org_id", "created_at"])


def downgrade() -> None:
    op.drop_table("correlation_groups")
    op.drop_table("service_map")
    op.drop_table("audit_logs")
    op.drop_table("alert_dedup_state")
    op.drop_table("notification_logs")
    op.drop_table("notification_channels")
    op.execute("DROP INDEX IF EXISTS ix_incident_embeddings_vec")
    op.drop_table("incident_embeddings")
    op.drop_table("metric_baselines")
    op.drop_column("analyses", "anomaly_event_id")
    op.drop_table("anomaly_events")
    op.drop_table("connector_configs")
    op.drop_column("analyses", "similar_incidents")
    op.drop_column("analyses", "source_type")
    op.execute("DROP EXTENSION IF EXISTS vector")
