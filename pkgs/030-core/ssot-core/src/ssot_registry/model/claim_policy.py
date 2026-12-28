from __future__ import annotations

from ssot_contracts.values import record

from ssot_registry.util.errors import ValidationError


def claim_tier_policy(value: object) -> dict[str, object] | None:
    if value is None:
        return None
    try:
        policy = record(value)
    except TypeError as exc:
        raise ValidationError("guard_policies.claim_tier_gates must be a JSON object or null") from exc
    return policy


def t4_requires_t3(value: object) -> bool:
    """Only an explicit JSON false can waive T3 evidence for a T4 claim."""
    policy = claim_tier_policy(value)
    if policy is None:
        return True
    try:
        t4 = record(policy.get("t4", {}))
    except TypeError as exc:
        raise ValidationError("guard_policies.claim_tier_gates.t4 must be a JSON object") from exc
    required = t4.get("require_t3", True)
    if not isinstance(required, bool):
        raise ValidationError("guard_policies.claim_tier_gates.t4.require_t3 must be a boolean")
    return required
