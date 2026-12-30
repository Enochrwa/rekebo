"""Admin RBAC (S3-07): platform roles -> named permissions. Deny by default.

Roles come from the signed access token (identity), permissions are decided here, in one place,
so a review can read the whole matrix at a glance. Routes depend on a PERMISSION, never on a role
name, so adding a role later is a one-line change.
"""

PERMISSIONS: dict[str, frozenset[str]] = {
    "admin": frozenset(
        {
            "verification.review",
            "verification.grant",
            "verification.revoke",
            "verification.trusted",
            "business.moderate",
            "audit.read",
            "roles.manage",
            "qr_kits.manage",
            "stats.read",
            "ops.manage",
            "models.curate",
            "billing.manage",
            "inspectors.payments",
            "agent_payouts.manage",
            "suppliers.manage",
            "inspectors.manage",
        }
    ),
    "moderator": frozenset(
        {
            "verification.review",
            "verification.grant",
            "verification.revoke",
            "business.moderate",
            "stats.read",
            "models.curate",
            "suppliers.manage",
            "inspectors.manage",
        }
    ),
    "agent": frozenset({"agent.onboard"}),
}


def permissions_of(roles: frozenset[str]) -> frozenset[str]:
    out: set[str] = set()
    for role in roles:
        out |= PERMISSIONS.get(role, frozenset())
    return frozenset(out)


def allows(roles: frozenset[str], permission: str) -> bool:
    return permission in permissions_of(roles)
