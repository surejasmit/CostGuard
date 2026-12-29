from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

import boto3
from botocore.config import Config

from app.models.finding import Finding
from app.models.remediation_job import RemediationJob
from app.policy.engine import has_ignore_tag
from app.services.iac_detection import detect_iac_from_tags, format_iac_block_reason

_REMEDIATION_BOTO_CONFIG = Config(
    retries={"max_attempts": 5, "mode": "adaptive"},
    connect_timeout=5,
    read_timeout=20,
)


class GuardrailViolationError(RuntimeError):
    """Raised when a live AWS state check violates a mandatory remediation guardrail."""


@dataclass
class RemediationContext:
    aws_account_id: str
    session: boto3.Session
    now: datetime
    endpoint_url: str | None = None

    def client(self, service_name: str, region_name: str) -> Any:
        kwargs: dict[str, Any] = {
            "region_name": region_name,
            "config": _REMEDIATION_BOTO_CONFIG,
        }
        if self.endpoint_url:
            kwargs["endpoint_url"] = self.endpoint_url
        return self.session.client(service_name, **kwargs)


@dataclass(frozen=True)
class RemediationResult:
    backup_ref: dict[str, Any] = field(default_factory=dict)
    details: dict[str, Any] = field(default_factory=dict)


class BaseRemediator(ABC):
    action_type: str
    supports_rollback: bool = False

    def assert_not_ignored(self, tags: dict[str, str]) -> None:
        ignored, matched = has_ignore_tag(tags)
        if ignored:
            raise GuardrailViolationError(f"Live AWS resource has exclusion tag ({matched})")
        iac_info = detect_iac_from_tags(tags)
        if iac_info and iac_info.get("managed"):
            raise GuardrailViolationError(format_iac_block_reason(iac_info))

    @abstractmethod
    def dry_run_plan(self, finding: Finding) -> dict[str, Any]:
        """Return an exact description of what execute() would do without mutating AWS."""

    @abstractmethod
    def execute(self, ctx: RemediationContext, finding: Finding) -> RemediationResult:
        """Create backup/snapshot where applicable and apply the remediation idempotently."""

    def rollback(
        self, ctx: RemediationContext, job: RemediationJob, finding: Finding
    ) -> dict[str, Any]:
        raise NotImplementedError(f"Rollback is not supported for '{self.action_type}'")
