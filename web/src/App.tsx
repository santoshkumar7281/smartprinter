import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { ThemeProvider } from "./context/ThemeContext";
import { AdminDashboardPage } from "./pages/admin/AdminDashboardPage";
import { LoginPage } from "./pages/auth/LoginPage";
import { RegisterOnboardingPage } from "./pages/auth/RegisterOnboardingPage";
import { ShopDashboardPage } from "./pages/dashboard/ShopDashboardPage";
import { AboutPage } from "./pages/marketing/AboutPage";
import { ContactPage } from "./pages/marketing/ContactPage";
import { FaqPage } from "./pages/marketing/FaqPage";
import { FeaturesPage } from "./pages/marketing/FeaturesPage";
import { HomePage } from "./pages/marketing/HomePage";
import { HowItWorksPage } from "./pages/marketing/HowItWorksPage";
import { PrivacyPolicyPage, TermsPage } from "./pages/marketing/LegalPages";
import { PricingPage } from "./pages/marketing/PricingPage";
import { SolutionsPage } from "./pages/marketing/SolutionsPage";
import { CustomerTrackingPage } from "./pages/portal/CustomerTrackingPage";
import { CustomerUploadPage } from "./pages/portal/CustomerUploadPage";

const RequireAuth: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center text-sm text-slate-500">
        Loading SmartPrinter...
      </div>
    );
  }
  if (!user) return <Navigate to="/login" replace />;
  return <>{children}</>;
};

const RequireAdmin: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { user, loading } = useAuth();
  if (loading) return null;
  if (!user) return <Navigate to="/login" replace />;
  if (!user.is_platform_admin) return <Navigate to="/dashboard" replace />;
  return <>{children}</>;
};

export const AppRoutes: React.FC = () => (
  <Routes>
    {/* Public Marketing Website (12 pages) */}
    <Route path="/" element={<HomePage />} />
    <Route path="/features" element={<FeaturesPage />} />
    <Route path="/how-it-works" element={<HowItWorksPage />} />
    <Route path="/solutions" element={<SolutionsPage />} />
    <Route path="/pricing" element={<PricingPage />} />
    <Route path="/about" element={<AboutPage />} />
    <Route path="/contact" element={<ContactPage />} />
    <Route path="/faq" element={<FaqPage />} />
    <Route path="/login" element={<LoginPage />} />
    <Route path="/register" element={<RegisterOnboardingPage />} />
    <Route path="/onboarding" element={<RegisterOnboardingPage />} />
    <Route path="/privacy" element={<PrivacyPolicyPage />} />
    <Route path="/terms" element={<TermsPage />} />

    {/* Customer QR Upload Portal & Real-Time Tracking */}
    <Route path="/s/:shopSlug" element={<CustomerUploadPage />} />
    <Route path="/track/:trackingToken" element={<CustomerTrackingPage />} />

    {/* Shop Owner & Staff Dashboard */}
    <Route
      path="/dashboard"
      element={
        <RequireAuth>
          <ShopDashboardPage />
        </RequireAuth>
      }
    />

    {/* Platform Administration Console */}
    <Route
      path="/admin"
      element={
        <RequireAdmin>
          <AdminDashboardPage />
        </RequireAdmin>
      }
    />

    <Route path="*" element={<Navigate to="/" replace />} />
  </Routes>
);

export const App: React.FC = () => {
  return (
    <ThemeProvider>
      <AuthProvider>
        <BrowserRouter>
          <AppRoutes />
        </BrowserRouter>
      </AuthProvider>
    </ThemeProvider>
  );
};

export default App;
