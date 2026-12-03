from enum import Enum


class ServiceType(str, Enum):
    APPLICATION = "application"
    API = "api"
    DATABASE = "database"
    WORKER = "worker"
    CACHE = "cache"
    GATEWAY = "gateway"
    OTHER = "other"


class HealthStatus(str, Enum):
    UNKNOWN = "unknown"
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNHEALTHY = "unhealthy"
    UNREACHABLE = "unreachable"


class Criticality(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class DependencyType(str, Enum):
    HARD = "hard"
    SOFT = "soft"
    DATA = "data"
    ASYNC = "async"


class IncidentSeverity(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class IncidentSource(str, Enum):
    MANUAL = "manual"
    MONITORING = "monitoring"
    WEBHOOK = "webhook"
    DEMO_ENVIRONMENT = "demo_environment"


class IncidentStatus(str, Enum):
    DETECTED = "detected"
    INVESTIGATING = "investigating"
    DIAGNOSED = "diagnosed"
    PLANNING_RECOVERY = "planning_recovery"
    AWAITING_APPROVAL = "awaiting_approval"
    EXECUTING = "executing"
    VERIFYING = "verifying"
    RESOLVED = "resolved"
    ESCALATED = "escalated"
    REOPENED = "reopened"


class EvidenceType(str, Enum):
    LOG = "log"
    METRIC = "metric"
    HEALTH_CHECK = "health_check"
    ERROR = "error"
    OPERATOR_OBSERVATION = "operator_observation"
    SYSTEM_EVENT = "system_event"


class InvestigationStatus(str, Enum):
    PENDING = "pending"
    COLLECTING_EVIDENCE = "collecting_evidence"
    ANALYZING = "analyzing"
    VALIDATING = "validating"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"
    FAILED = "failed"


class RiskLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"
    UNKNOWN = "unknown"


class RecoveryPlanStatus(str, Enum):
    DRAFT = "draft"
    EVALUATED = "evaluated"
    BLOCKED = "blocked"
    READY_FOR_SAFETY_EVALUATION = "ready_for_safety_evaluation"
    PROPOSED = "proposed"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXECUTED = "executed"
    CANCELLED = "cancelled"
    SUPERSEDED = "superseded"


class PolicyType(str, Enum):
    OBSERVE = "observe"
    ASSISTED = "assisted"
    AUTONOMOUS = "autonomous"


class ApprovalStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"
    CANCELLED = "cancelled"
    SUPERSEDED = "superseded"


class SafetyDecisionType(str, Enum):
    BLOCKED = "blocked"
    OBSERVE_ONLY = "observe_only"
    APPROVAL_REQUIRED = "approval_required"
    AUTHORIZED_FOR_FUTURE_EXECUTION = "authorized_for_future_execution"
    ESCALATION_REQUIRED = "escalation_required"


class ExecutionStatus(str, Enum):
    PENDING = "pending"
    QUEUED = "queued"
    AUTHORIZATION_PENDING = "authorization_pending"
    AUTHORIZED = "authorized"
    RUNNING = "running"
    PAUSED = "paused"
    SUCCEEDED = "succeeded"
    ACTION_COMPLETED = "action_completed"
    AWAITING_VERIFICATION = "awaiting_verification"
    FAILED = "failed"
    OUTCOME_UNCERTAIN = "outcome_uncertain"
    ROLLBACK_PENDING = "rollback_pending"
    ROLLBACK_RUNNING = "rollback_running"
    ROLLED_BACK = "rolled_back"
    ROLLBACK_FAILED = "rollback_failed"
    CANCELLED = "cancelled"
    BLOCKED = "blocked"


class ExecutionStepStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    SKIPPED = "skipped"
    BLOCKED = "blocked"
    OUTCOME_UNCERTAIN = "outcome_uncertain"


class CheckType(str, Enum):
    HTTP = "http"
    TCP = "tcp"
    DATABASE = "database"
    PROCESS = "process"
    DEPENDENCY = "dependency"


class VerificationStatus(str, Enum):
    PENDING = "pending"
    VERIFIED = "verified"
    PARTIALLY_RECOVERED = "partially_recovered"
    FAILED = "failed"
    UNSTABLE = "unstable"
    INCONCLUSIVE = "inconclusive"
    ESCALATED = "escalated"


class ActorType(str, Enum):
    OPERATOR = "operator"
    SYSTEM = "system"
    AGENT = "agent"
    WEBHOOK = "webhook"


class AuditOutcome(str, Enum):
    SUCCESS = "success"
    FAILURE = "failure"
    DENIED = "denied"


class UserRole(str, Enum):
    PROJECT_ADMIN = "PROJECT_ADMIN"
    CLIENT_ADMIN = "CLIENT_ADMIN"


class EnvironmentType(str, Enum):
    DEVELOPMENT = "development"
    TESTING = "testing"
    DEMONSTRATION = "demonstration"
    PRODUCTION = "production"


class EnvironmentConnectionStatus(str, Enum):
    NOT_CONNECTED = "not_connected"
    CONNECTED = "connected"
    UNREACHABLE = "unreachable"
    UNCONFIGURED = "unconfigured"
