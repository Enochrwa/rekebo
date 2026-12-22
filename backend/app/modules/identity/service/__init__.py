"""Identity public facade. Other modules (and `app.api.deps`) import from here only."""

from app.modules.identity.service import mfa
from app.modules.identity.service.consents import (
    ConsentRequest,
    ConsentStatus,
    current_purposes,
    pending_required,
    status_for,
)
from app.modules.identity.service.consents import apply as apply_consents
from app.modules.identity.service.context import IdentityContext
from app.modules.identity.service.otp import (
    LoginResult,
    parse_phone,
    request_otp,
    verify_otp,
    verify_phone,
)
from app.modules.identity.service.profile import (
    Profile,
    UserLabel,
    get_profile,
    labels_for,
    lang_of,
    phone_of,
    update_profile,
    user_id_by_phone,
)
from app.modules.identity.service.retention import purge_expired as purge_expired_identity
from app.modules.identity.service.roles import grant_role, revoke_role, role_holders, roles_of
from app.modules.identity.service.sessions import (
    Principal,
    TokenPair,
    authenticate_access_token,
    list_sessions,
    logout_by_refresh_token,
    logout_family,
    revoke_other_sessions,
    revoke_session,
)
from app.modules.identity.service.sessions import refresh as refresh_session

__all__ = [
    "ConsentRequest",
    "ConsentStatus",
    "IdentityContext",
    "LoginResult",
    "Principal",
    "Profile",
    "TokenPair",
    "UserLabel",
    "apply_consents",
    "authenticate_access_token",
    "current_purposes",
    "get_profile",
    "grant_role",
    "labels_for",
    "lang_of",
    "list_sessions",
    "logout_by_refresh_token",
    "logout_family",
    "mfa",
    "parse_phone",
    "pending_required",
    "phone_of",
    "purge_expired_identity",
    "refresh_session",
    "request_otp",
    "revoke_other_sessions",
    "revoke_role",
    "revoke_session",
    "role_holders",
    "roles_of",
    "status_for",
    "update_profile",
    "user_id_by_phone",
    "verify_otp",
    "verify_phone",
]
