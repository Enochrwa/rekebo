from fastapi import APIRouter

from app.modules.identity.api import auth, me, mfa

router = APIRouter()
router.include_router(auth.router)
router.include_router(me.router)
router.include_router(mfa.router)
router.include_router(me.public_router)

__all__ = ["router"]
