from dataclasses import dataclass
from typing import Iterable, Optional

import jwt
from fastapi import Depends, HTTPException, Path, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.security import decode_token
from app.db.session import get_db
from app.models.shop import Shop, ShopEmployee
from app.models.user import User

bearer_scheme = HTTPBearer(auto_error=False)

ROLE_HIERARCHY = {
    "operator": 1,
    "manager": 2,
    "owner": 3,
}


@dataclass
class ShopContext:
    user: User
    shop: Shop
    membership: ShopEmployee

    @property
    def role(self) -> str:
        return self.membership.role


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        payload = decode_token(credentials.credentials)
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Access token expired.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if payload.get("type") != "access":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token type.",
        )

    user_id = payload.get("sub")
    token_version = payload.get("tv")
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is inactive or does not exist.",
        )
    if user.token_version != token_version:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session has been revoked. Please sign in again.",
        )
    return user


def require_platform_admin(current_user: User = Depends(get_current_user)) -> User:
    if not current_user.is_platform_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Platform administrator privileges required.",
        )
    return current_user


def get_shop_context(
    shop_id: str = Path(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ShopContext:
    """Enforces strict tenant isolation: user MUST be an active employee of this exact shop."""
    shop = db.get(Shop, shop_id)
    if shop is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shop not found.")
    if shop.status == "suspended" and not current_user.is_platform_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This shop account is currently suspended. Contact SmartPrinter support.",
        )
    membership = (
        db.query(ShopEmployee)
        .filter(
            ShopEmployee.shop_id == shop_id,
            ShopEmployee.user_id == current_user.id,
            ShopEmployee.is_active.is_(True),
        )
        .first()
    )
    if membership is None:
        # Strict tenant isolation: never leak other shops' existence or allow platform admin into shop documents
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this shop.",
        )
    return ShopContext(user=current_user, shop=shop, membership=membership)


def require_shop_roles(allowed_roles: Iterable[str]):
    allowed = set(allowed_roles)

    def _dependency(ctx: ShopContext = Depends(get_shop_context)) -> ShopContext:
        if ctx.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Insufficient permissions. Required role: {', '.join(sorted(allowed))}.",
            )
        return ctx

    return _dependency
