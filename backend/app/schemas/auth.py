from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, EmailStr, Field


class ShopRegisterRequest(BaseModel):
    # Step 1: Shop details
    shop_name: str = Field(..., min_length=2, max_length=180)
    owner_name: str = Field(..., min_length=2, max_length=150)
    business_email: EmailStr
    mobile_number: str = Field(..., min_length=7, max_length=20)
    address: str = Field(..., min_length=4, max_length=500)
    city: str = Field(..., min_length=2, max_length=100)
    state: str = Field(..., min_length=2, max_length=100)
    pincode: str = Field(..., min_length=4, max_length=20)

    # Step 2: Account creation
    password: str = Field(..., min_length=8, max_length=128)
    confirm_password: str = Field(..., min_length=8, max_length=128)


class EmailVerifyRequest(BaseModel):
    email: EmailStr
    code: str = Field(..., min_length=6, max_length=16)


class ResendVerificationRequest(BaseModel):
    email: EmailStr


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1, max_length=128)


class RefreshTokenRequest(BaseModel):
    refresh_token: str


class ShopMembershipSummary(BaseModel):
    shop_id: str
    shop_name: str
    shop_slug: str
    role: str
    status: str
    onboarding_step: int
    onboarding_completed: bool


class UserResponse(BaseModel):
    id: str
    email: str
    full_name: str
    phone: Optional[str] = None
    is_email_verified: bool
    is_platform_admin: bool
    created_at: datetime
    shops: List[ShopMembershipSummary] = Field(default_factory=list)


class AuthTokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserResponse
    verification_code_dev: Optional[str] = None  # Populated ONLY when DEBUG=true & SMTP not configured


class EmployeeCreateRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(..., min_length=2, max_length=150)
    phone: Optional[str] = Field(default=None, max_length=32)
    password: str = Field(..., min_length=8, max_length=128)
    role: str = Field(..., pattern="^(manager|operator)$")


class EmployeeUpdateRequest(BaseModel):
    role: Optional[str] = Field(default=None, pattern="^(manager|operator)$")
    is_active: Optional[bool] = None


class EmployeeResponse(BaseModel):
    id: str
    user_id: str
    shop_id: str
    email: str
    full_name: str
    phone: Optional[str] = None
    role: str
    is_active: bool
    created_at: datetime
