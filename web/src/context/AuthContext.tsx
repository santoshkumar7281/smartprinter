import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { apiRequest, clearTokens, getAccessToken, setTokens } from "../api/client";
import type { AuthTokenResponse, ShopMembershipSummary, UserProfile } from "../types/api";

interface AuthContextValue {
  user: UserProfile | null;
  loading: boolean;
  activeShop: ShopMembershipSummary | null;
  setActiveShopId: (shopId: string) => void;
  login: (email: string, password: string) => Promise<UserProfile>;
  registerShop: (payload: Record<string, string>) => Promise<AuthTokenResponse>;
  logout: () => Promise<void>;
  refreshUser: () => Promise<UserProfile | null>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [loading, setLoading] = useState(true);
  const [selectedShopId, setSelectedShopId] = useState<string | null>(() =>
    localStorage.getItem("sp_active_shop_id")
  );

  const refreshUser = useCallback(async (): Promise<UserProfile | null> => {
    if (!getAccessToken()) {
      setUser(null);
      setLoading(false);
      return null;
    }
    try {
      const me = await apiRequest<UserProfile>("/auth/me");
      setUser(me);
      if (me.shops.length > 0) {
        const current = me.shops.find((s) => s.shop_id === selectedShopId) || me.shops[0];
        setSelectedShopId(current.shop_id);
        localStorage.setItem("sp_active_shop_id", current.shop_id);
      }
      return me;
    } catch {
      clearTokens();
      setUser(null);
      return null;
    } finally {
      setLoading(false);
    }
  }, [selectedShopId]);

  useEffect(() => {
    refreshUser();
  }, [refreshUser]);

  const login = async (email: string, password: string): Promise<UserProfile> => {
    const res = await apiRequest<AuthTokenResponse>("/auth/login", {
      method: "POST",
      auth: false,
      body: JSON.stringify({ email, password }),
    });
    setTokens(res.access_token, res.refresh_token);
    setUser(res.user);
    if (res.user.shops.length > 0) {
      setSelectedShopId(res.user.shops[0].shop_id);
      localStorage.setItem("sp_active_shop_id", res.user.shops[0].shop_id);
    }
    return res.user;
  };

  const registerShop = async (payload: Record<string, string>): Promise<AuthTokenResponse> => {
    const res = await apiRequest<AuthTokenResponse>("/auth/register-shop", {
      method: "POST",
      auth: false,
      body: JSON.stringify(payload),
    });
    setTokens(res.access_token, res.refresh_token);
    setUser(res.user);
    if (res.user.shops.length > 0) {
      setSelectedShopId(res.user.shops[0].shop_id);
      localStorage.setItem("sp_active_shop_id", res.user.shops[0].shop_id);
    }
    return res;
  };

  const logout = async () => {
    try {
      await apiRequest("/auth/logout", { method: "POST" });
    } catch {
      // ignore if token already expired
    }
    clearTokens();
    localStorage.removeItem("sp_active_shop_id");
    setUser(null);
    setSelectedShopId(null);
  };

  const setActiveShopId = (shopId: string) => {
    setSelectedShopId(shopId);
    localStorage.setItem("sp_active_shop_id", shopId);
  };

  const activeShop =
    user?.shops.find((s) => s.shop_id === selectedShopId) || user?.shops[0] || null;

  return (
    <AuthContext.Provider
      value={{
        user,
        loading,
        activeShop,
        setActiveShopId,
        login,
        registerShop,
        logout,
        refreshUser,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}
