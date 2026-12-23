from app.remediators.actions import (
    AbortMultipartUploadsRemediator,
    AddS3LifecycleRemediator,
    DeleteLoadBalancerRemediator,
    DeleteSnapshotRemediator,
    DeleteVolumeRemediator,
    ReleaseEipRemediator,
    StopInstanceRemediator,
)
from app.remediators.base import BaseRemediator, GuardrailViolationError, RemediationContext

_REMEDIATORS: dict[str, BaseRemediator] = {
    "delete_volume": DeleteVolumeRemediator(),
    "stop_instance": StopInstanceRemediator(),
    "release_eip": ReleaseEipRemediator(),
    "delete_snapshot": DeleteSnapshotRemediator(),
    "delete_load_balancer": DeleteLoadBalancerRemediator(),
    "add_s3_lifecycle": AddS3LifecycleRemediator(),
    "abort_multipart_uploads": AbortMultipartUploadsRemediator(),
}


def get_remediator(action_type: str) -> BaseRemediator:
    remediator = _REMEDIATORS.get(action_type)
    if not remediator:
        raise ValueError(f"No remediator registered for action '{action_type}'")
    return remediator


__all__ = [
    "BaseRemediator",
    "GuardrailViolationError",
    "RemediationContext",
    "get_remediator",
]
