from __future__ import annotations

from typing import Any

_TERRAFORM_TAG_VALUES = {"terraform", "opentofu", "tofu", "terragrunt", "tf"}
_PULUMI_TAG_VALUES = {"pulumi"}
_CLOUDFORMATION_TAG_VALUES = {"cloudformation", "cfn", "aws-cloudformation", "cdk", "aws-cdk"}
_IAC_MANAGEMENT_KEYS = {
    "managedby",
    "managed_by",
    "managed-by",
    "createdby",
    "created_by",
    "created-by",
    "provisionedby",
    "provisioned_by",
    "provisioned-by",
    "iac",
    "iac_tool",
    "iac-tool",
    "iac_provider",
    "infrastructure_as_code",
}
_TRUTHY_VALUES = {"true", "yes", "1", "enabled"}


def detect_iac_from_tags(tags: dict[str, str] | None) -> dict[str, Any] | None:
    """Detect Terraform, CloudFormation, or Pulumi management from AWS resource tags."""
    if not tags:
        return None

    lowered: dict[str, tuple[str, str]] = {
        str(k).strip().lower(): (str(k).strip(), str(v).strip())
        for k, v in tags.items()
        if str(k).strip()
    }

    # AWS CloudFormation reserved stack tags
    cfn_stack = lowered.get("aws:cloudformation:stack-name")
    cfn_id = lowered.get("aws:cloudformation:stack-id")
    cfn_logical = lowered.get("aws:cloudformation:logical-id")
    if cfn_stack or cfn_id or cfn_logical:
        stack_name = (cfn_stack[1] if cfn_stack else None) or (cfn_id[1] if cfn_id else None)
        return {
            "managed": True,
            "provider": "cloudformation",
            "source": "tag",
            "matched_tag": (
                f"{cfn_stack[0]}={cfn_stack[1]}"
                if cfn_stack
                else f"{(cfn_logical or cfn_id)[0]}={(cfn_logical or cfn_id)[1]}"
            ),
            **({"stack_name": stack_name} if stack_name else {}),
        }

    # Explicit Terraform namespace tags (e.g. terraform:workspace, tf:module, terraform=true)
    for key_l, (orig_k, orig_v) in lowered.items():
        if key_l.startswith(("terraform:", "tf:")) and orig_v:
            return {
                "managed": True,
                "provider": "terraform",
                "source": "tag",
                "matched_tag": f"{orig_k}={orig_v}",
            }
        if key_l in {"terraform", "opentofu"} and orig_v.lower() in _TRUTHY_VALUES:
            return {
                "managed": True,
                "provider": "terraform",
                "source": "tag",
                "matched_tag": f"{orig_k}={orig_v}",
            }

    # Generic ManagedBy / IaC / CreatedBy tags
    for key_l, (orig_k, orig_v) in lowered.items():
        if key_l not in _IAC_MANAGEMENT_KEYS or not orig_v:
            continue
        val_l = orig_v.lower()
        if val_l in _TERRAFORM_TAG_VALUES or "terraform" in val_l or "opentofu" in val_l:
            return {
                "managed": True,
                "provider": "terraform",
                "source": "tag",
                "matched_tag": f"{orig_k}={orig_v}",
            }
        if val_l in _CLOUDFORMATION_TAG_VALUES or "cloudformation" in val_l:
            return {
                "managed": True,
                "provider": "cloudformation",
                "source": "tag",
                "matched_tag": f"{orig_k}={orig_v}",
            }
        if val_l in _PULUMI_TAG_VALUES or "pulumi" in val_l:
            return {
                "managed": True,
                "provider": "pulumi",
                "source": "tag",
                "matched_tag": f"{orig_k}={orig_v}",
            }

    return None


def detect_iac_from_cloudtrail_user_agent(user_agent: str | None) -> dict[str, Any] | None:
    """Detect IaC provisioning tool from a CloudTrail creation event's userAgent string."""
    if not user_agent or not isinstance(user_agent, str):
        return None
    ua = user_agent.strip()
    ua_l = ua.lower()

    if any(tok in ua_l for tok in ("terraform", "hashicorp", "opentofu", "terragrunt")):
        return {
            "managed": True,
            "provider": "terraform",
            "source": "cloudtrail_user_agent",
            "user_agent": ua[:200],
        }
    if "cloudformation" in ua_l:
        return {
            "managed": True,
            "provider": "cloudformation",
            "source": "cloudtrail_user_agent",
            "user_agent": ua[:200],
        }
    if "pulumi" in ua_l:
        return {
            "managed": True,
            "provider": "pulumi",
            "source": "cloudtrail_user_agent",
            "user_agent": ua[:200],
        }
    return None


def resolve_finding_iac(
    tags: dict[str, str] | None,
    evidence: dict[str, Any] | None,
) -> dict[str, Any] | None:
    """Resolve authoritative IaC metadata from finding tags first, then stored CloudTrail evidence."""
    tag_iac = detect_iac_from_tags(tags)
    ev_iac = evidence.get("iac") if isinstance(evidence, dict) else None
    has_ev_iac = isinstance(ev_iac, dict) and bool(ev_iac.get("managed"))

    if tag_iac is not None:
        if has_ev_iac and ev_iac.get("owner") and "owner" not in tag_iac:
            return {**tag_iac, "owner": ev_iac["owner"]}
        return tag_iac
    if has_ev_iac:
        return dict(ev_iac)
    return None


def merge_iac_into_evidence(
    evidence: dict[str, Any] | None,
    *,
    tags: dict[str, str] | None = None,
    existing_iac: dict[str, Any] | None = None,
    owner: str | None = None,
    owner_type: str | None = None,
) -> dict[str, Any]:
    """Return a new evidence dict enriched with IaC metadata without dropping CloudTrail state."""
    out = dict(evidence or {})
    tag_iac = detect_iac_from_tags(tags)
    fallback_iac = (
        dict(existing_iac)
        if isinstance(existing_iac, dict) and existing_iac.get("managed")
        else None
    )
    resolved = tag_iac or fallback_iac
    if resolved is not None:
        merged = dict(resolved)
        if owner and owner != "Unattributed":
            merged["owner"] = owner
        elif fallback_iac and fallback_iac.get("owner") and "owner" not in merged:
            merged["owner"] = fallback_iac["owner"]
        if owner_type:
            merged["owner_type"] = owner_type
        out["iac"] = merged
    return out


def format_iac_block_reason(iac_info: dict[str, Any]) -> str:
    """Human-readable drift guardrail explanation for IaC-managed resources."""
    provider = str(iac_info.get("provider") or "IaC")
    label = {
        "terraform": "Terraform",
        "cloudformation": "AWS CloudFormation",
        "pulumi": "Pulumi",
    }.get(provider.lower(), provider)
    owner = iac_info.get("owner")
    owner_hint = f" (created by {owner})" if owner else ""

    if provider.lower() == "terraform":
        return (
            f"Managed by {label}{owner_hint}. Direct AWS deletion is blocked so Terraform does not "
            "recreate this resource or cause state drift. Remove it from your .tf file and run "
            "'terraform apply' (or if already deleted in AWS, remove the .tf block and run "
            "'terraform apply' to update terraform.tfstate)."
        )
    return (
        f"Managed by {label}{owner_hint}. Direct AWS deletion is blocked to avoid infrastructure "
        "state drift. Remove or update the resource in your IaC template and redeploy."
    )
