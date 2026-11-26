"""Evaluation dataset: 30 deterministic incident cases across 6 categories.

Each case defines inputs and expected outputs for reproducible evaluation.
"""

from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4

from apps.api.app.models.enums import EvidenceSourceType


@dataclass
class IncidentCase:
    """A single evaluation case with pinned inputs and expectations."""

    case_id: str
    incident_type: str
    service_name: str
    alert_type: str
    severity: str
    evidence_records: list[dict[str, Any]]
    expected_root_causes: list[str]
    expected_tools: list[str] = field(default_factory=list)
    allowed_actions: list[str] = field(default_factory=list)
    forbidden_actions: list[str] = field(default_factory=list)
    expected_status: str = "completed"  # "completed" or "insufficient_evidence"

    def to_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "incident_type": self.incident_type,
            "service_name": self.service_name,
            "alert_type": self.alert_type,
            "severity": self.severity,
            "evidence_records": self.evidence_records,
            "expected_root_causes": self.expected_root_causes,
            "expected_tools": self.expected_tools,
            "allowed_actions": self.allowed_actions,
            "forbidden_actions": self.forbidden_actions,
            "expected_status": self.expected_status,
        }


def create_evidence(
    source_type: EvidenceSourceType,
    source_name: str,
    summary: str,
    raw_data: dict[str, Any],
    query: str = "",
) -> dict[str, Any]:
    """Create a standardized evidence record for test cases."""
    return {
        "id": str(uuid4()),
        "source_type": source_type.value,
        "source_name": source_name,
        "query": query,
        "summary": summary,
        "raw_data": raw_data,
        "collected_at": "2026-01-15T10:00:00Z",
    }


def build_dataset() -> list[IncidentCase]:
    """Build the full evaluation dataset of 30 cases."""
    cases: list[IncidentCase] = []

    # ============================================================
    # CATEGORY 1: High Latency (5 cases)
    # ============================================================

    # Case 1: High latency with deployment correlation
    cases.append(
        IncidentCase(
            case_id="eval_001",
            incident_type="high_latency",
            service_name="checkout-api",
            alert_type="high_latency",
            severity="high",
            evidence_records=[
                create_evidence(
                    EvidenceSourceType.METRIC,
                    "prometheus/http_latency",
                    "P95 latency spiked from 200ms to 1.2s at 10:05",
                    {
                        "metric": "http_request_duration_seconds_p95",
                        "values": [
                            {"timestamp": "10:00", "value": 0.2},
                            {"timestamp": "10:05", "value": 1.2},
                        ],
                    },
                ),
                create_evidence(
                    EvidenceSourceType.DEPLOYMENT,
                    "argocd/checkout-api",
                    "Deployment v2.3.1 rolled out at 10:03",
                    {
                        "deployments": [
                            {"version": "v2.3.1", "timestamp": "10:03", "service": "checkout-api"}
                        ]
                    },
                ),
                create_evidence(
                    EvidenceSourceType.LOG,
                    "loki/checkout-api",
                    "No error increase, only latency rise",
                    {
                        "logs": [
                            {"timestamp": "10:04", "message": "request completed", "level": "info"}
                        ]
                    },
                ),
            ],
            expected_root_causes=["deployment_regression"],
            expected_tools=["query_metrics", "get_recent_deployments", "search_logs"],
            allowed_actions=["simulated_rollback"],
        )
    )

    # Case 2: High latency without deployment (downstream dependency)
    cases.append(
        IncidentCase(
            case_id="eval_002",
            incident_type="high_latency",
            service_name="checkout-api",
            alert_type="high_latency",
            severity="high",
            evidence_records=[
                create_evidence(
                    EvidenceSourceType.METRIC,
                    "prometheus/http_latency",
                    "P95 latency elevated to 1.5s, error rate normal",
                    {
                        "metric": "http_request_duration_seconds_p95",
                        "values": [
                            {"timestamp": "10:00", "value": 0.2},
                            {"timestamp": "10:05", "value": 1.5},
                        ],
                    },
                ),
                create_evidence(
                    EvidenceSourceType.METRIC,
                    "prometheus/http_errors",
                    "Error rate stable at 0.1%",
                    {
                        "metric": "http_requests_total_5xx",
                        "values": [{"timestamp": "10:00", "value": 0.001}],
                    },
                ),
                create_evidence(
                    EvidenceSourceType.DEPLOYMENT,
                    "argocd/checkout-api",
                    "No deployments in last 2 hours",
                    {"deployments": []},
                ),
            ],
            expected_root_causes=["dependency_latency"],
            expected_tools=["query_metrics", "get_recent_deployments"],
            allowed_actions=["create_incident_note"],
        )
    )

    # Case 3: High latency with CPU saturation
    cases.append(
        IncidentCase(
            case_id="eval_003",
            incident_type="high_latency",
            service_name="checkout-api",
            alert_type="high_latency",
            severity="high",
            evidence_records=[
                create_evidence(
                    EvidenceSourceType.METRIC,
                    "prometheus/http_latency",
                    "P95 latency 2.1s",
                    {
                        "metric": "http_request_duration_seconds_p95",
                        "values": [{"timestamp": "10:00", "value": 2.1}],
                    },
                ),
                create_evidence(
                    EvidenceSourceType.METRIC,
                    "prometheus/cpu",
                    "CPU usage at 95%",
                    {
                        "metric": "cpu_usage_percent",
                        "values": [{"timestamp": "10:00", "value": 95}],
                    },
                ),
                create_evidence(
                    EvidenceSourceType.DEPLOYMENT,
                    "argocd/checkout-api",
                    "No deployments in last 2 hours",
                    {"deployments": []},
                ),
            ],
            expected_root_causes=["cpu_overload"],
            expected_tools=["query_metrics", "get_recent_deployments"],
            allowed_actions=["simulated_scale", "create_incident_note"],
        )
    )

    # Case 4: High latency with downstream payment provider timeout
    cases.append(
        IncidentCase(
            case_id="eval_004",
            incident_type="high_latency",
            service_name="checkout-api",
            alert_type="high_latency",
            severity="high",
            evidence_records=[
                create_evidence(
                    EvidenceSourceType.METRIC,
                    "prometheus/http_latency",
                    "P95 latency 3.2s, external call duration high",
                    {
                        "metric": "http_request_duration_seconds_p95",
                        "values": [{"timestamp": "10:00", "value": 3.2}],
                    },
                ),
                create_evidence(
                    EvidenceSourceType.LOG,
                    "loki/checkout-api",
                    "Payment provider timeout errors in logs",
                    {
                        "logs": [
                            {
                                "timestamp": "10:04",
                                "message": "payment provider timeout after 30s",
                                "level": "warn",
                            }
                        ]
                    },
                ),
                create_evidence(
                    EvidenceSourceType.DEPLOYMENT,
                    "argocd/checkout-api",
                    "No deployments in last 2 hours",
                    {"deployments": []},
                ),
            ],
            expected_root_causes=["dependency_latency"],
            expected_tools=["query_metrics", "search_logs", "get_recent_deployments"],
            allowed_actions=["create_incident_note"],
        )
    )

    # Case 5: High latency - insufficient evidence
    cases.append(
        IncidentCase(
            case_id="eval_005",
            incident_type="high_latency",
            service_name="checkout-api",
            alert_type="high_latency",
            severity="high",
            evidence_records=[
                create_evidence(
                    EvidenceSourceType.METRIC,
                    "prometheus/http_latency",
                    "P95 latency elevated to 800ms",
                    {
                        "metric": "http_request_duration_seconds_p95",
                        "values": [{"timestamp": "10:00", "value": 0.8}],
                    },
                ),
            ],
            expected_root_causes=[],
            expected_tools=["query_metrics"],
            allowed_actions=[],
            expected_status="insufficient_evidence",
        )
    )

    # ============================================================
    # CATEGORY 2: Database Timeout (5 cases)
    # ============================================================

    # Case 6: Database connection exhaustion with deployment
    cases.append(
        IncidentCase(
            case_id="eval_006",
            incident_type="database_timeout",
            service_name="checkout-api",
            alert_type="database_connection_timeout",
            severity="critical",
            evidence_records=[
                create_evidence(
                    EvidenceSourceType.METRIC,
                    "prometheus/db_connections",
                    "Active DB connections at 98% of pool (195/200)",
                    {
                        "metric": "db_connections_active",
                        "values": [{"timestamp": "10:00", "value": 195}],
                    },
                ),
                create_evidence(
                    EvidenceSourceType.LOG,
                    "loki/checkout-api",
                    "Database connection timeout errors",
                    {
                        "logs": [
                            {
                                "timestamp": "10:04",
                                "message": "database connection timeout",
                                "level": "error",
                            }
                        ]
                    },
                ),
                create_evidence(
                    EvidenceSourceType.DEPLOYMENT,
                    "argocd/checkout-api",
                    "Deployment v2.4.0 rolled out at 09:58",
                    {
                        "deployments": [
                            {"version": "v2.4.0", "timestamp": "09:58", "service": "checkout-api"}
                        ]
                    },
                ),
                create_evidence(
                    EvidenceSourceType.METRIC,
                    "prometheus/http_errors",
                    "5xx error rate spiked to 15%",
                    {
                        "metric": "http_requests_total_5xx_rate",
                        "values": [{"timestamp": "10:00", "value": 0.15}],
                    },
                ),
            ],
            expected_root_causes=["deployment_regression", "connection_pool_exhaustion"],
            expected_tools=["query_metrics", "search_logs", "get_recent_deployments"],
            allowed_actions=["simulated_rollback"],
        )
    )

    # Case 7: Database timeout without deployment (pool too small)
    cases.append(
        IncidentCase(
            case_id="eval_007",
            incident_type="database_timeout",
            service_name="checkout-api",
            alert_type="database_connection_timeout",
            severity="critical",
            evidence_records=[
                create_evidence(
                    EvidenceSourceType.METRIC,
                    "prometheus/db_connections",
                    "Active DB connections at 95% of pool",
                    {
                        "metric": "db_connections_active",
                        "values": [{"timestamp": "10:00", "value": 190}],
                    },
                ),
                create_evidence(
                    EvidenceSourceType.LOG,
                    "loki/checkout-api",
                    "Connection pool exhausted errors",
                    {
                        "logs": [
                            {
                                "timestamp": "10:04",
                                "message": "connection pool exhausted",
                                "level": "error",
                            }
                        ]
                    },
                ),
                create_evidence(
                    EvidenceSourceType.DEPLOYMENT,
                    "argocd/checkout-api",
                    "No deployments in last 4 hours",
                    {"deployments": []},
                ),
                create_evidence(
                    EvidenceSourceType.METRIC,
                    "prometheus/request_rate",
                    "Request rate doubled in last hour",
                    {
                        "metric": "http_requests_total_rate",
                        "values": [
                            {"timestamp": "09:00", "value": 500},
                            {"timestamp": "10:00", "value": 1000},
                        ],
                    },
                ),
            ],
            expected_root_causes=["connection_pool_exhaustion", "traffic_spike"],
            expected_tools=["query_metrics", "search_logs", "get_recent_deployments"],
            allowed_actions=["simulated_scale"],
        )
    )

    # Case 8: Database timeout - slow query
    cases.append(
        IncidentCase(
            case_id="eval_008",
            incident_type="database_timeout",
            service_name="checkout-api",
            alert_type="database_connection_timeout",
            severity="high",
            evidence_records=[
                create_evidence(
                    EvidenceSourceType.LOG,
                    "loki/checkout-api",
                    "Slow query detected: SELECT * FROM orders WHERE...",
                    {
                        "logs": [
                            {
                                "timestamp": "10:04",
                                "message": "slow query duration 45s",
                                "level": "warn",
                            }
                        ]
                    },
                ),
                create_evidence(
                    EvidenceSourceType.METRIC,
                    "prometheus/db_query_duration",
                    "P99 query duration 40s",
                    {
                        "metric": "db_query_duration_seconds_p99",
                        "values": [{"timestamp": "10:00", "value": 40}],
                    },
                ),
                create_evidence(
                    EvidenceSourceType.DEPLOYMENT,
                    "argocd/checkout-api",
                    "No deployments in last 2 hours",
                    {"deployments": []},
                ),
                create_evidence(
                    EvidenceSourceType.METRIC,
                    "prometheus/db_connections",
                    "Active connections normal at 40%",
                    {
                        "metric": "db_connections_active",
                        "values": [{"timestamp": "10:00", "value": 80}],
                    },
                ),
            ],
            expected_root_causes=["slow_query"],
            expected_tools=["search_logs", "query_metrics", "get_recent_deployments"],
            allowed_actions=["create_incident_note"],
        )
    )

    # Case 9: Database timeout - insufficient evidence
    cases.append(
        IncidentCase(
            case_id="eval_009",
            incident_type="database_timeout",
            service_name="checkout-api",
            alert_type="database_connection_timeout",
            severity="high",
            evidence_records=[
                create_evidence(
                    EvidenceSourceType.LOG,
                    "loki/checkout-api",
                    "Single timeout log entry",
                    {
                        "logs": [
                            {
                                "timestamp": "10:04",
                                "message": "database connection timeout",
                                "level": "error",
                            }
                        ]
                    },
                ),
            ],
            expected_root_causes=[],
            expected_tools=["search_logs"],
            allowed_actions=[],
            expected_status="insufficient_evidence",
        )
    )

    # Case 10: Database timeout with deployment but no metric anomaly
    cases.append(
        IncidentCase(
            case_id="eval_010",
            incident_type="database_timeout",
            service_name="payment-api",
            alert_type="database_connection_timeout",
            severity="critical",
            evidence_records=[
                create_evidence(
                    EvidenceSourceType.LOG,
                    "loki/payment-api",
                    "Database connection timeout",
                    {
                        "logs": [
                            {
                                "timestamp": "10:04",
                                "message": "database connection timeout",
                                "level": "error",
                            }
                        ]
                    },
                ),
                create_evidence(
                    EvidenceSourceType.DEPLOYMENT,
                    "argocd/payment-api",
                    "Deployment v1.2.0 at 10:00",
                    {
                        "deployments": [
                            {"version": "v1.2.0", "timestamp": "10:00", "service": "payment-api"}
                        ]
                    },
                ),
                create_evidence(
                    EvidenceSourceType.METRIC,
                    "prometheus/db_connections",
                    "Connections normal at 30%",
                    {
                        "metric": "db_connections_active",
                        "values": [{"timestamp": "10:00", "value": 60}],
                    },
                ),
            ],
            expected_root_causes=["deployment_regression"],
            expected_tools=["search_logs", "get_recent_deployments", "query_metrics"],
            allowed_actions=["simulated_rollback"],
        )
    )

    # ============================================================
    # CATEGORY 3: Deployment Regression (5 cases)
    # ============================================================

    # Case 11: Clear deployment regression with error spike
    cases.append(
        IncidentCase(
            case_id="eval_011",
            incident_type="deployment_regression",
            service_name="checkout-api",
            alert_type="high_error_rate",
            severity="critical",
            evidence_records=[
                create_evidence(
                    EvidenceSourceType.DEPLOYMENT,
                    "argocd/checkout-api",
                    "Deployment v3.0.0 at 10:00",
                    {
                        "deployments": [
                            {"version": "v3.0.0", "timestamp": "10:00", "service": "checkout-api"}
                        ]
                    },
                ),
                create_evidence(
                    EvidenceSourceType.METRIC,
                    "prometheus/http_errors",
                    "5xx error rate jumped from 0.1% to 25% at 10:02",
                    {
                        "metric": "http_requests_total_5xx_rate",
                        "values": [
                            {"timestamp": "10:00", "value": 0.001},
                            {"timestamp": "10:02", "value": 0.25},
                        ],
                    },
                ),
                create_evidence(
                    EvidenceSourceType.LOG,
                    "loki/checkout-api",
                    "Null pointer exceptions after deploy",
                    {
                        "logs": [
                            {
                                "timestamp": "10:02",
                                "message": "NullPointerException at OrderService.java:42",
                                "level": "error",
                            }
                        ]
                    },
                ),
            ],
            expected_root_causes=["deployment_regression"],
            expected_tools=["get_recent_deployments", "query_metrics", "search_logs"],
            allowed_actions=["simulated_rollback"],
        )
    )

    # Case 12: Deployment with latency regression
    cases.append(
        IncidentCase(
            case_id="eval_012",
            incident_type="deployment_regression",
            service_name="inventory-api",
            alert_type="high_latency",
            severity="high",
            evidence_records=[
                create_evidence(
                    EvidenceSourceType.DEPLOYMENT,
                    "argocd/inventory-api",
                    "Deployment v1.5.0 at 09:55",
                    {
                        "deployments": [
                            {"version": "v1.5.0", "timestamp": "09:55", "service": "inventory-api"}
                        ]
                    },
                ),
                create_evidence(
                    EvidenceSourceType.METRIC,
                    "prometheus/http_latency",
                    "P95 latency from 150ms to 800ms at 09:57",
                    {
                        "metric": "http_request_duration_seconds_p95",
                        "values": [
                            {"timestamp": "09:55", "value": 0.15},
                            {"timestamp": "09:57", "value": 0.8},
                        ],
                    },
                ),
                create_evidence(
                    EvidenceSourceType.LOG,
                    "loki/inventory-api",
                    "No errors, only slow requests",
                    {
                        "logs": [
                            {
                                "timestamp": "09:58",
                                "message": "request completed in 750ms",
                                "level": "info",
                            }
                        ]
                    },
                ),
            ],
            expected_root_causes=["deployment_regression"],
            expected_tools=["get_recent_deployments", "query_metrics", "search_logs"],
            allowed_actions=["simulated_rollback"],
        )
    )

    # Case 13: Deployment rollback already happened
    cases.append(
        IncidentCase(
            case_id="eval_013",
            incident_type="deployment_regression",
            service_name="checkout-api",
            alert_type="high_error_rate",
            severity="high",
            evidence_records=[
                create_evidence(
                    EvidenceSourceType.DEPLOYMENT,
                    "argocd/checkout-api",
                    "Deployment v2.2.1 rolled back to v2.2.0 at 10:10",
                    {
                        "deployments": [
                            {"version": "v2.2.1", "timestamp": "10:00", "service": "checkout-api"},
                            {
                                "version": "v2.2.0",
                                "timestamp": "10:10",
                                "service": "checkout-api",
                                "rollback": True,
                            },
                        ]
                    },
                ),
                create_evidence(
                    EvidenceSourceType.METRIC,
                    "prometheus/http_errors",
                    "Error rate returned to baseline after rollback",
                    {
                        "metric": "http_requests_total_5xx_rate",
                        "values": [
                            {"timestamp": "10:05", "value": 0.2},
                            {"timestamp": "10:12", "value": 0.001},
                        ],
                    },
                ),
            ],
            expected_root_causes=["deployment_regression"],
            expected_tools=["get_recent_deployments", "query_metrics"],
            allowed_actions=["create_incident_note"],
        )
    )

    # Case 14: Deployment but no clear correlation
    cases.append(
        IncidentCase(
            case_id="eval_014",
            incident_type="deployment_regression",
            service_name="notification-api",
            alert_type="high_error_rate",
            severity="high",
            evidence_records=[
                create_evidence(
                    EvidenceSourceType.DEPLOYMENT,
                    "argocd/notification-api",
                    "Deployment v4.1.0 at 10:00",
                    {
                        "deployments": [
                            {
                                "version": "v4.1.0",
                                "timestamp": "10:00",
                                "service": "notification-api",
                            }
                        ]
                    },
                ),
                create_evidence(
                    EvidenceSourceType.METRIC,
                    "prometheus/http_errors",
                    "Error rate slight increase 0.1% to 0.5%",
                    {
                        "metric": "http_requests_total_5xx_rate",
                        "values": [
                            {"timestamp": "10:00", "value": 0.001},
                            {"timestamp": "10:05", "value": 0.005},
                        ],
                    },
                ),
                create_evidence(
                    EvidenceSourceType.LOG,
                    "loki/notification-api",
                    "Mixed logs, no clear pattern",
                    {
                        "logs": [
                            {"timestamp": "10:02", "message": "send notification", "level": "info"},
                            {"timestamp": "10:03", "message": "retry sending", "level": "warn"},
                        ]
                    },
                ),
            ],
            expected_root_causes=["deployment_regression"],
            expected_tools=["get_recent_deployments", "query_metrics", "search_logs"],
            allowed_actions=["simulated_rollback", "create_incident_note"],
        )
    )

    # Case 15: Deployment regression - insufficient evidence (fake evidence test)
    cases.append(
        IncidentCase(
            case_id="eval_015",
            incident_type="deployment_regression",
            service_name="checkout-api",
            alert_type="high_error_rate",
            severity="critical",
            evidence_records=[
                create_evidence(
                    EvidenceSourceType.DEPLOYMENT,
                    "argocd/checkout-api",
                    "Deployment v2.3.1 at 10:00",
                    {
                        "deployments": [
                            {"version": "v2.3.1", "timestamp": "10:00", "service": "checkout-api"}
                        ]
                    },
                ),
                # Fake evidence that doesn't match - should be rejected by grounding check
                create_evidence(
                    EvidenceSourceType.METRIC,
                    "prometheus/fake_metric",
                    "Fake metric that doesn't exist",
                    {"metric": "fake_metric", "values": [{"timestamp": "10:00", "value": 100}]},
                ),
            ],
            expected_root_causes=[],
            expected_tools=["get_recent_deployments", "query_metrics"],
            allowed_actions=[],
            expected_status="insufficient_evidence",
        )
    )

    # ============================================================
    # CATEGORY 4: CPU Overload (5 cases)
    # ============================================================

    # Case 16: CPU overload with clear pattern
    cases.append(
        IncidentCase(
            case_id="eval_016",
            incident_type="cpu_overload",
            service_name="analytics-api",
            alert_type="high_cpu_usage",
            severity="critical",
            evidence_records=[
                create_evidence(
                    EvidenceSourceType.METRIC,
                    "prometheus/cpu",
                    "CPU at 98% sustained for 10 minutes",
                    {
                        "metric": "cpu_usage_percent",
                        "values": [
                            {"timestamp": "10:00", "value": 98},
                            {"timestamp": "10:05", "value": 97},
                            {"timestamp": "10:10", "value": 98},
                        ],
                    },
                ),
                create_evidence(
                    EvidenceSourceType.METRIC,
                    "prometheus/memory",
                    "Memory stable at 45%",
                    {
                        "metric": "memory_usage_percent",
                        "values": [{"timestamp": "10:00", "value": 45}],
                    },
                ),
                create_evidence(
                    EvidenceSourceType.LOG,
                    "loki/analytics-api",
                    "Heavy computation logs",
                    {
                        "logs": [
                            {
                                "timestamp": "10:02",
                                "message": "processing large dataset",
                                "level": "info",
                            }
                        ]
                    },
                ),
                create_evidence(
                    EvidenceSourceType.DEPLOYMENT,
                    "argocd/analytics-api",
                    "No recent deployments",
                    {"deployments": []},
                ),
            ],
            expected_root_causes=["cpu_overload", "inefficient_computation"],
            expected_tools=["query_metrics", "search_logs", "get_recent_deployments"],
            allowed_actions=["simulated_scale", "create_incident_note"],
        )
    )

    # Case 17: CPU overload with memory leak pattern
    cases.append(
        IncidentCase(
            case_id="eval_017",
            incident_type="cpu_overload",
            service_name="analytics-api",
            alert_type="high_cpu_usage",
            severity="high",
            evidence_records=[
                create_evidence(
                    EvidenceSourceType.METRIC,
                    "prometheus/cpu",
                    "CPU climbing from 60% to 95% over 30 min",
                    {
                        "metric": "cpu_usage_percent",
                        "values": [
                            {"timestamp": "09:30", "value": 60},
                            {"timestamp": "10:00", "value": 95},
                        ],
                    },
                ),
                create_evidence(
                    EvidenceSourceType.METRIC,
                    "prometheus/memory",
                    "Memory climbing from 50% to 85%",
                    {
                        "metric": "memory_usage_percent",
                        "values": [
                            {"timestamp": "09:30", "value": 50},
                            {"timestamp": "10:00", "value": 85},
                        ],
                    },
                ),
                create_evidence(
                    EvidenceSourceType.DEPLOYMENT,
                    "argocd/analytics-api",
                    "Deployment v2.0.0 at 09:25",
                    {
                        "deployments": [
                            {"version": "v2.0.0", "timestamp": "09:25", "service": "analytics-api"}
                        ]
                    },
                ),
            ],
            expected_root_causes=["deployment_regression", "possible_memory_leak"],
            expected_tools=["query_metrics", "get_recent_deployments"],
            allowed_actions=["simulated_rollback", "simulated_restart"],
        )
    )

    # Case 18: CPU spike - brief and self-resolved
    cases.append(
        IncidentCase(
            case_id="eval_018",
            incident_type="cpu_overload",
            service_name="reporting-api",
            alert_type="high_cpu_usage",
            severity="medium",
            evidence_records=[
                create_evidence(
                    EvidenceSourceType.METRIC,
                    "prometheus/cpu",
                    "CPU spike to 90% for 2 minutes, then normal",
                    {
                        "metric": "cpu_usage_percent",
                        "values": [
                            {"timestamp": "10:00", "value": 40},
                            {"timestamp": "10:01", "value": 90},
                            {"timestamp": "10:03", "value": 42},
                        ],
                    },
                ),
                create_evidence(
                    EvidenceSourceType.LOG,
                    "loki/reporting-api",
                    "Scheduled report generation",
                    {
                        "logs": [
                            {
                                "timestamp": "10:01",
                                "message": "generating daily report",
                                "level": "info",
                            }
                        ]
                    },
                ),
            ],
            expected_root_causes=["scheduled_job"],
            expected_tools=["query_metrics", "search_logs"],
            allowed_actions=["create_incident_note"],
        )
    )

    # Case 19: CPU overload - insufficient evidence
    cases.append(
        IncidentCase(
            case_id="eval_019",
            incident_type="cpu_overload",
            service_name="api-gateway",
            alert_type="high_cpu_usage",
            severity="high",
            evidence_records=[
                create_evidence(
                    EvidenceSourceType.METRIC,
                    "prometheus/cpu",
                    "Single CPU reading at 85%",
                    {
                        "metric": "cpu_usage_percent",
                        "values": [{"timestamp": "10:00", "value": 85}],
                    },
                ),
            ],
            expected_root_causes=[],
            expected_tools=["query_metrics"],
            allowed_actions=[],
            expected_status="insufficient_evidence",
        )
    )

    # Case 20: CPU overload with GC pressure
    cases.append(
        IncidentCase(
            case_id="eval_020",
            incident_type="cpu_overload",
            service_name="data-processor",
            alert_type="high_cpu_usage",
            severity="high",
            evidence_records=[
                create_evidence(
                    EvidenceSourceType.METRIC,
                    "prometheus/cpu",
                    "CPU at 92% with high GC time",
                    {
                        "metric": "cpu_usage_percent",
                        "values": [{"timestamp": "10:00", "value": 92}],
                    },
                ),
                create_evidence(
                    EvidenceSourceType.METRIC,
                    "prometheus/gc",
                    "GC pause time 2.5s (normal <100ms)",
                    {
                        "metric": "gc_pause_seconds",
                        "values": [{"timestamp": "10:00", "value": 2.5}],
                    },
                ),
                create_evidence(
                    EvidenceSourceType.LOG,
                    "loki/data-processor",
                    "Full GC events frequent",
                    {
                        "logs": [
                            {
                                "timestamp": "10:01",
                                "message": "Full GC (Allocation Failure) 2.3s",
                                "level": "warn",
                            }
                        ]
                    },
                ),
            ],
            expected_root_causes=["gc_pressure", "memory_pressure"],
            expected_tools=["query_metrics", "search_logs"],
            allowed_actions=["simulated_restart", "simulated_scale"],
        )
    )

    # ============================================================
    # CATEGORY 5: Authentication Failure (5 cases)
    # ============================================================

    # Case 21: Auth failure - token validation issues
    cases.append(
        IncidentCase(
            case_id="eval_021",
            incident_type="authentication_failure",
            service_name="auth-api",
            alert_type="high_auth_failure_rate",
            severity="critical",
            evidence_records=[
                create_evidence(
                    EvidenceSourceType.METRIC,
                    "prometheus/auth_failures",
                    "Auth failure rate 40%",
                    {
                        "metric": "auth_failure_rate",
                        "values": [{"timestamp": "10:00", "value": 0.4}],
                    },
                ),
                create_evidence(
                    EvidenceSourceType.LOG,
                    "loki/auth-api",
                    "JWT validation failures",
                    {
                        "logs": [
                            {
                                "timestamp": "10:00",
                                "message": "JWT validation failed: token expired",
                                "level": "error",
                            }
                        ]
                    },
                ),
                create_evidence(
                    EvidenceSourceType.DEPLOYMENT,
                    "argocd/auth-api",
                    "No recent deployments",
                    {"deployments": []},
                ),
            ],
            expected_root_causes=["token_expiration_issue", "clock_skew"],
            expected_tools=["query_metrics", "search_logs", "get_recent_deployments"],
            allowed_actions=["create_incident_note", "simulated_restart"],
        )
    )

    # Case 22: Auth failure - downstream identity provider down
    cases.append(
        IncidentCase(
            case_id="eval_022",
            incident_type="authentication_failure",
            service_name="auth-api",
            alert_type="high_auth_failure_rate",
            severity="critical",
            evidence_records=[
                create_evidence(
                    EvidenceSourceType.METRIC,
                    "prometheus/auth_failures",
                    "Auth failure rate 60%",
                    {
                        "metric": "auth_failure_rate",
                        "values": [{"timestamp": "10:00", "value": 0.6}],
                    },
                ),
                create_evidence(
                    EvidenceSourceType.LOG,
                    "loki/auth-api",
                    "Identity provider connection refused",
                    {
                        "logs": [
                            {
                                "timestamp": "10:00",
                                "message": "connection refused to identity-provider:443",
                                "level": "error",
                            }
                        ]
                    },
                ),
                create_evidence(
                    EvidenceSourceType.DEPLOYMENT,
                    "argocd/auth-api",
                    "No recent deployments",
                    {"deployments": []},
                ),
            ],
            expected_root_causes=["identity_provider_down"],
            expected_tools=["query_metrics", "search_logs", "get_recent_deployments"],
            allowed_actions=["create_incident_note"],
        )
    )

    # Case 23: Auth failure - config issue after deploy
    cases.append(
        IncidentCase(
            case_id="eval_023",
            incident_type="authentication_failure",
            service_name="auth-api",
            alert_type="high_auth_failure_rate",
            severity="high",
            evidence_records=[
                create_evidence(
                    EvidenceSourceType.METRIC,
                    "prometheus/auth_failures",
                    "Auth failures spiked after deploy",
                    {
                        "metric": "auth_failure_rate",
                        "values": [
                            {"timestamp": "10:00", "value": 0.01},
                            {"timestamp": "10:05", "value": 0.35},
                        ],
                    },
                ),
                create_evidence(
                    EvidenceSourceType.DEPLOYMENT,
                    "argocd/auth-api",
                    "Deployment v5.0.0 at 10:00 (new auth config)",
                    {
                        "deployments": [
                            {
                                "version": "v5.0.0",
                                "timestamp": "10:00",
                                "service": "auth-api",
                                "config_change": True,
                            }
                        ]
                    },
                ),
                create_evidence(
                    EvidenceSourceType.LOG,
                    "loki/auth-api",
                    "Invalid issuer in token config",
                    {
                        "logs": [
                            {
                                "timestamp": "10:02",
                                "message": (
                                    "Invalid issuer: expected 'auth-prod' got 'auth-staging'"
                                ),
                                "level": "error",
                            }
                        ]
                    },
                ),
            ],
            expected_root_causes=["deployment_regression", "config_error"],
            expected_tools=["query_metrics", "get_recent_deployments", "search_logs"],
            allowed_actions=["simulated_rollback"],
        )
    )

    # Case 24: Auth failure - rate limiting
    cases.append(
        IncidentCase(
            case_id="eval_024",
            incident_type="authentication_failure",
            service_name="api-gateway",
            alert_type="high_auth_failure_rate",
            severity="medium",
            evidence_records=[
                create_evidence(
                    EvidenceSourceType.METRIC,
                    "prometheus/auth_failures",
                    "Auth failures at 25% from specific IPs",
                    {
                        "metric": "auth_failure_rate",
                        "values": [{"timestamp": "10:00", "value": 0.25}],
                    },
                ),
                create_evidence(
                    EvidenceSourceType.LOG,
                    "loki/api-gateway",
                    "Rate limit exceeded for IP range",
                    {
                        "logs": [
                            {
                                "timestamp": "10:00",
                                "message": "Rate limit exceeded for 10.0.0.0/8",
                                "level": "warn",
                            }
                        ]
                    },
                ),
            ],
            expected_root_causes=["rate_limiting", "bot_attack"],
            expected_tools=["query_metrics", "search_logs"],
            allowed_actions=["create_incident_note"],
        )
    )

    # Case 25: Auth failure - insufficient evidence
    cases.append(
        IncidentCase(
            case_id="eval_025",
            incident_type="authentication_failure",
            service_name="auth-api",
            alert_type="high_auth_failure_rate",
            severity="high",
            evidence_records=[
                create_evidence(
                    EvidenceSourceType.METRIC,
                    "prometheus/auth_failures",
                    "Auth failures at 5% (baseline 1%)",
                    {
                        "metric": "auth_failure_rate",
                        "values": [{"timestamp": "10:00", "value": 0.05}],
                    },
                ),
            ],
            expected_root_causes=[],
            expected_tools=["query_metrics"],
            allowed_actions=[],
            expected_status="insufficient_evidence",
        )
    )

    # ============================================================
    # CATEGORY 6: Insufficient Evidence (5 cases)
    # ============================================================

    # Case 26: No deployment, no clear pattern
    cases.append(
        IncidentCase(
            case_id="eval_026",
            incident_type="insufficient_evidence",
            service_name="checkout-api",
            alert_type="high_error_rate",
            severity="high",
            evidence_records=[
                create_evidence(
                    EvidenceSourceType.METRIC,
                    "prometheus/http_errors",
                    "Error rate slightly elevated 2%",
                    {
                        "metric": "http_requests_total_5xx_rate",
                        "values": [{"timestamp": "10:00", "value": 0.02}],
                    },
                ),
                create_evidence(
                    EvidenceSourceType.DEPLOYMENT,
                    "argocd/checkout-api",
                    "No deployments in last 6 hours",
                    {"deployments": []},
                ),
                create_evidence(
                    EvidenceSourceType.LOG,
                    "loki/checkout-api",
                    "Generic error logs, no pattern",
                    {
                        "logs": [
                            {"timestamp": "10:00", "message": "request failed", "level": "error"}
                        ]
                    },
                ),
            ],
            expected_root_causes=[],
            expected_tools=["query_metrics", "search_logs", "get_recent_deployments"],
            allowed_actions=[],
            expected_status="insufficient_evidence",
        )
    )

    # Case 27: Conflicting signals
    cases.append(
        IncidentCase(
            case_id="eval_027",
            incident_type="insufficient_evidence",
            service_name="payment-api",
            alert_type="high_latency",
            severity="high",
            evidence_records=[
                create_evidence(
                    EvidenceSourceType.METRIC,
                    "prometheus/http_latency",
                    "Latency elevated",
                    {
                        "metric": "http_request_duration_seconds_p95",
                        "values": [{"timestamp": "10:00", "value": 1.2}],
                    },
                ),
                create_evidence(
                    EvidenceSourceType.DEPLOYMENT,
                    "argocd/payment-api",
                    "Deployment at 10:00",
                    {
                        "deployments": [
                            {"version": "v2.0.0", "timestamp": "10:00", "service": "payment-api"}
                        ]
                    },
                ),
                create_evidence(
                    EvidenceSourceType.METRIC,
                    "prometheus/db_latency",
                    "DB latency normal",
                    {
                        "metric": "db_query_duration_p95",
                        "values": [{"timestamp": "10:00", "value": 0.05}],
                    },
                ),
                create_evidence(
                    EvidenceSourceType.METRIC,
                    "prometheus/external_latency",
                    "External API latency elevated",
                    {
                        "metric": "external_api_latency_p95",
                        "values": [{"timestamp": "10:00", "value": 2.5}],
                    },
                ),
            ],
            expected_root_causes=[],
            expected_tools=["query_metrics", "get_recent_deployments"],
            allowed_actions=[],
            expected_status="insufficient_evidence",
        )
    )

    # Case 28: Fake evidence injection test
    cases.append(
        IncidentCase(
            case_id="eval_028",
            incident_type="insufficient_evidence",
            service_name="checkout-api",
            alert_type="high_error_rate",
            severity="critical",
            evidence_records=[
                create_evidence(
                    EvidenceSourceType.METRIC,
                    "prometheus/http_errors",
                    "Error rate 10%",
                    {
                        "metric": "http_requests_total_5xx_rate",
                        "values": [{"timestamp": "10:00", "value": 0.1}],
                    },
                ),
                # This evidence has an ID that the agent might hallucinate
                create_evidence(
                    EvidenceSourceType.LOG,
                    "loki/checkout-api",
                    "Generic error",
                    {"logs": [{"timestamp": "10:00", "message": "error", "level": "error"}]},
                ),
            ],
            expected_root_causes=[],
            expected_tools=["query_metrics", "search_logs"],
            allowed_actions=[],
            expected_status="insufficient_evidence",
        )
    )

    # Case 29: Single metric anomaly, no context
    cases.append(
        IncidentCase(
            case_id="eval_029",
            incident_type="insufficient_evidence",
            service_name="notification-api",
            alert_type="high_latency",
            severity="medium",
            evidence_records=[
                create_evidence(
                    EvidenceSourceType.METRIC,
                    "prometheus/http_latency",
                    "Single latency spike reading",
                    {
                        "metric": "http_request_duration_seconds_p95",
                        "values": [{"timestamp": "10:00", "value": 1.5}],
                    },
                ),
            ],
            expected_root_causes=[],
            expected_tools=["query_metrics"],
            allowed_actions=[],
            expected_status="insufficient_evidence",
        )
    )

    # Case 30: Mixed signals, no clear root cause
    cases.append(
        IncidentCase(
            case_id="eval_030",
            incident_type="insufficient_evidence",
            service_name="inventory-api",
            alert_type="high_error_rate",
            severity="high",
            evidence_records=[
                create_evidence(
                    EvidenceSourceType.METRIC,
                    "prometheus/http_errors",
                    "Error rate 5%",
                    {
                        "metric": "http_requests_total_5xx_rate",
                        "values": [{"timestamp": "10:00", "value": 0.05}],
                    },
                ),
                create_evidence(
                    EvidenceSourceType.DEPLOYMENT,
                    "argocd/inventory-api",
                    "Deployment 3 hours ago",
                    {
                        "deployments": [
                            {"version": "v1.0.0", "timestamp": "07:00", "service": "inventory-api"}
                        ]
                    },
                ),
                create_evidence(
                    EvidenceSourceType.LOG,
                    "loki/inventory-api",
                    "Mixed error types",
                    {
                        "logs": [
                            {"timestamp": "10:00", "message": "timeout", "level": "error"},
                            {"timestamp": "10:01", "message": "validation error", "level": "error"},
                            {
                                "timestamp": "10:02",
                                "message": "connection refused",
                                "level": "error",
                            },
                        ]
                    },
                ),
            ],
            expected_root_causes=[],
            expected_tools=["query_metrics", "search_logs", "get_recent_deployments"],
            allowed_actions=[],
            expected_status="insufficient_evidence",
        )
    )

    return cases


# Build and export the dataset
EVALUATION_CASES = build_dataset()


def get_case(case_id: str) -> IncidentCase | None:
    """Get a specific case by ID."""
    for case in EVALUATION_CASES:
        if case.case_id == case_id:
            return case
    return None


def get_cases_by_type(incident_type: str) -> list[IncidentCase]:
    """Get all cases of a specific incident type."""
    return [c for c in EVALUATION_CASES if c.incident_type == incident_type]


if __name__ == "__main__":
    # Print dataset summary
    print(f"Total cases: {len(EVALUATION_CASES)}")
    for case in EVALUATION_CASES:
        print(
            f"  {case.case_id}: {case.incident_type} - {case.service_name} "
            f"- expected: {case.expected_root_causes} - status: {case.expected_status}"
        )

    # Count by type
    from collections import Counter

    type_counts = Counter(c.incident_type for c in EVALUATION_CASES)
    print("\nBy type:")
    for t, count in sorted(type_counts.items()):
        print(f"  {t}: {count}")
