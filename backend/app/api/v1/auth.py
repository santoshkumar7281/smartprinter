import logging
import re
import secrets
from datetime import timedelta
from typing import List

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    generate_verification_code,
    hash_password,
    validate_password_strength,
    verify_password,
)
from app.db.base import utcnow
from app.db.session import get_db
from app.models.shop import Shop, ShopEmployee, ShopSetting, SubscriptionPlan
from app.models.user import User
from app.schemas.auth import (
    AuthTokenResponse,
    EmailVerifyRequest,
    LoginRequest,
    RefreshTokenRequest,
    ResendVerificationRequest,
    ShopMembershipSummary,
    ShopRegisterRequest,
    UserResponse,
)
from app.services.audit import record_audit_log

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["Authentication"])


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    slug = re.sub(r"-{2,}", "-", slug)
    return slug[:60] or "shop"


def _unique_shop_slug(db: Session, name: str, city: str) -> str:
    base = _slugify(f"{name}-{city}")
    candidate = base
    for _ in range(10):
        exists = db.query(Shop.id).filter(Shop.slug == candidate).first()
        if exists is None:
            return candidate
        candidate = f"{base[:50]}-{secrets.token_hex(3)}"
    return f"shop-{secrets.token_hex(6)}"


def build_user_response(db: Session, user: User) -> UserResponse:
    memberships = (
        db.query(ShopEmployee, Shop)
        .join(Shop, Shop.id == ShopEmployee.shop_id)
        .filter(ShopEmployee.user_id == user.id, ShopEmployee.is_active.is_(True))
        .all()
    )
    shops: List[ShopMembershipSummary] = [
        ShopMembershipSummary(
            shop_id=shop.id,
            shop_name=shop.name,
            shop_slug=shop.slug,
            role=emp.role,
            status=shop.status,
            onboarding_step=shop.onboarding_step,
            onboarding_completed=shop.onboarding_completed,
        )
        for emp, shop in memberships
    ]
    return UserResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        phone=user.phone,
        is_email_verified=user.is_email_verified,
        is_platform_admin=user.is_platform_admin,
        created_at=user.created_at,
        shops=shops,
    )


@router.post("/register-shop", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
def register_shop(
    payload: ShopRegisterRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    if payload.password != payload.confirm_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password and confirmation password do not match.",
        )

    strength_error = validate_password_strength(payload.password)
    if strength_error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=strength_error)

    normalized_email = payload.business_email.strip().lower()
    if db.query(User.id).filter(User.email == normalized_email).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email address already exists.",
        )

    verification_code = generate_verification_code()
    user = User(
        email=normalized_email,
        full_name=payload.owner_name.strip(),
        phone=payload.mobile_number.strip(),
        password_hash=hash_password(payload.password),
        is_active=True,
        is_email_verified=False,
        email_verification_code=verification_code,
        email_verification_expires_at=utcnow() + timedelta(hours=24),
        is_platform_admin=False,
    )
    db.add(user)
    db.flush()

    starter_plan = db.query(SubscriptionPlan).filter(SubscriptionPlan.code == "starter").first()
    slug = _unique_shop_slug(db, payload.shop_name, payload.city)

    shop = Shop(
        slug=slug,
        name=payload.shop_name.strip(),
        owner_id=user.id,
        owner_name=payload.owner_name.strip(),
        business_email=normalized_email,
        mobile_number=payload.mobile_number.strip(),
        address=payload.address.strip(),
        city=payload.city.strip(),
        state=payload.state.strip(),
        pincode=payload.pincode.strip(),
        is_active=True,
        is_accepting_requests=True,
        status="active",
        onboarding_step=2,
        onboarding_completed=False,
        subscription_plan_id=starter_plan.id if starter_plan else None,
        subscription_status="trial",
    )
    db.add(shop)
    db.flush()

    db.add(ShopEmployee(shop_id=shop.id, user_id=user.id, role="owner", is_active=True))
    db.add(ShopSetting(shop_id=shop.id))

    record_audit_log(
        db,
        shop_id=shop.id,
        actor_user_id=user.id,
        action="shop.registered",
        resource_type="shop",
        resource_id=shop.id,
        metadata={"shop_slug": shop.slug, "city": shop.city},
        request=request,
    )
    db.commit()
    db.refresh(user)

    settings = get_settings()
    if not settings.smtp_host:
        logger.info(
            "Email verification code for %s (SMTP not configured): %s",
            user.email,
            verification_code,
        )

    access = create_access_token(user.id, token_version=user.token_version)
    refresh = create_refresh_token(user.id, token_version=user.token_version)

    return AuthTokenResponse(
        access_token=access,
        refresh_token=refresh,
        expires_in=settings.access_token_expire_minutes * 60,
        user=build_user_response(db, user),
        verification_code_dev=verification_code
        if ((settings.debug or settings.expose_dev_verification_code) and not settings.smtp_host)
        else None,
    )


@router.post("/verify-email")
def verify_email(
    payload: EmailVerifyRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.email == payload.email.strip().lower()).first()
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found.")
    if user.is_email_verified:
        return {"verified": True, "message": "Email is already verified."}

    now = utcnow()
    expires = user.email_verification_expires_at
    if expires is not None and expires.tzinfo is None:
        from datetime import timezone
        expires = expires.replace(tzinfo=timezone.utc)

    if (
        not user.email_verification_code
        or user.email_verification_code != payload.code.strip()
        or (expires is not None and now > expires)
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired verification code.",
        )

    user.is_email_verified = True
    user.email_verification_code = None
    user.email_verification_expires_at = None

    # Advance shop onboarding to step 3 if currently at step 2
    owned_shop = db.query(Shop).filter(Shop.owner_id == user.id).first()
    if owned_shop and owned_shop.onboarding_step < 3:
        owned_shop.onboarding_step = 3

    record_audit_log(
        db,
        shop_id=owned_shop.id if owned_shop else None,
        actor_user_id=user.id,
        action="user.email_verified",
        resource_type="user",
        resource_id=user.id,
        request=request,
    )
    db.commit()
    return {"verified": True, "message": "Email address verified successfully."}


@router.post("/resend-verification")
def resend_verification(payload: ResendVerificationRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.strip().lower()).first()
    if user is None:
        return {"message": "If an account exists, a new verification code has been issued."}
    if user.is_email_verified:
        return {"message": "Email is already verified."}

    code = generate_verification_code()
    user.email_verification_code = code
    user.email_verification_expires_at = utcnow() + timedelta(hours=24)
    db.commit()

    settings = get_settings()
    logger.info("Resent verification code for %s: %s", user.email, code)
    resp = {"message": "Verification code sent."}
    if (settings.debug or settings.expose_dev_verification_code) and not settings.smtp_host:
        resp["verification_code_dev"] = code
    return resp


@router.post("/login", response_model=AuthTokenResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.strip().lower()).first()
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email address or password.",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account has been deactivated. Contact your shop owner or support.",
        )

    user.last_login_at = utcnow()
    record_audit_log(
        db,
        actor_user_id=user.id,
        actor_type="platform_admin" if user.is_platform_admin else "user",
        action="user.login",
        resource_type="user",
        resource_id=user.id,
        request=request,
    )
    db.commit()

    settings = get_settings()
    access = create_access_token(user.id, token_version=user.token_version)
    refresh = create_refresh_token(user.id, token_version=user.token_version)
    return AuthTokenResponse(
        access_token=access,
        refresh_token=refresh,
        expires_in=settings.access_token_expire_minutes * 60,
        user=build_user_response(db, user),
    )


@router.post("/refresh", response_model=AuthTokenResponse)
def refresh_token(payload: RefreshTokenRequest, db: Session = Depends(get_db)):
    try:
        decoded = decode_token(payload.refresh_token)
    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token.",
        )

    if decoded.get("type") != "refresh":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token type.")

    user = db.get(User, decoded.get("sub"))
    if user is None or not user.is_active or user.token_version != decoded.get("tv"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session is no longer valid. Please sign in again.",
        )

    settings = get_settings()
    access = create_access_token(user.id, token_version=user.token_version)
    refresh = create_refresh_token(user.id, token_version=user.token_version)
    return AuthTokenResponse(
        access_token=access,
        refresh_token=refresh,
        expires_in=settings.access_token_expire_minutes * 60,
        user=build_user_response(db, user),
    )


@router.post("/logout")
def logout(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    current_user.token_version += 1
    record_audit_log(
        db,
        actor_user_id=current_user.id,
        action="user.logout",
        resource_type="user",
        resource_id=current_user.id,
        request=request,
    )
    db.commit()
    return {"message": "Signed out successfully."}


@router.get("/me", response_model=UserResponse)
def get_me(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return build_user_response(db, current_user)
