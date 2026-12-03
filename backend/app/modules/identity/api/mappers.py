from app.modules.identity.schemas import IdentifierOut, MeOut, PendingConsentOut
from app.modules.identity.service import Profile


def me_out(profile: Profile) -> MeOut:
    u = profile.user
    return MeOut(
        id=u.id,
        display_name=u.display_name,
        lang=u.lang,
        country_code=u.country_code,
        status=u.status,
        identifiers=[
            IdentifierOut(kind=i.kind, masked=i.masked, verified=i.verified, primary=i.primary)
            for i in profile.identifiers
        ],
        roles=sorted(profile.roles),
        pending_consents=[
            PendingConsentOut(purpose=c.purpose, version=c.current_version)
            for c in profile.pending_consents
        ],
    )
