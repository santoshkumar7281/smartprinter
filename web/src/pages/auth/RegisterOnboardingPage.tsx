import React, { useCallback, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  Copy,
  Download,
  ExternalLink,
  Printer,
  QrCode,
  RefreshCw,
  ShieldCheck,
} from "lucide-react";
import { apiDownloadBlob, apiRequest, LOCAL_DESKTOP_BRIDGE_URL } from "../../api/client";
import { MarketingLayout } from "../../components/MarketingLayout";
import { useAuth } from "../../context/AuthContext";
import type { PrinterItem, ShopDetail } from "../../types/api";

const STEP_LABELS = [
  "Shop Details",
  "Account & Verify",
  "Printer Setup",
  "Shop Preferences",
  "QR Poster",
  "Complete",
];

interface LocalDetectedPrinter {
  name: string;
  system_name: string;
  driver_name?: string;
  port_name?: string;
  is_default: boolean;
  is_online: boolean;
  status_text: string;
  supports_color: boolean;
  supports_duplex: boolean;
  supported_paper_sizes: string[];
  default_paper_size: string;
}

export const RegisterOnboardingPage: React.FC = () => {
  const { user, activeShop, registerShop, refreshUser } = useAuth();
  const navigate = useNavigate();

  const [step, setStep] = useState<number>(1);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // Step 1 & 2 state
  const [shopName, setShopName] = useState("");
  const [ownerName, setOwnerName] = useState("");
  const [businessEmail, setBusinessEmail] = useState("");
  const [mobileNumber, setMobileNumber] = useState("");
  const [address, setAddress] = useState("");
  const [city, setCity] = useState("");
  const [stateName, setStateName] = useState("");
  const [pincode, setPincode] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");

  // Email verification
  const [accountCreated, setAccountCreated] = useState(false);
  const [verificationCode, setVerificationCode] = useState("");
  const [devCodeHint, setDevCodeHint] = useState<string | null>(null);
  const [emailVerified, setEmailVerified] = useState(false);

  // Step 3: Printer config
  const [printers, setPrinters] = useState<LocalDetectedPrinter[]>([
    {
      name: "Default Shop Printer",
      system_name: "Microsoft Print to PDF",
      driver_name: "Windows Print Driver",
      port_name: "USB001",
      is_default: true,
      is_online: true,
      status_text: "Ready",
      supports_color: true,
      supports_duplex: false,
      supported_paper_sizes: ["A4", "A3"],
      default_paper_size: "A4",
    },
  ]);
  const [detectMsg, setDetectMsg] = useState<string | null>(null);

  // Step 4: Preferences
  const [bwPrice, setBwPrice] = useState("2.00");
  const [colorPrice, setColorPrice] = useState("10.00");
  const [paperSizes, setPaperSizes] = useState<string[]>(["A4", "A3"]);
  const [fileTypes, setFileTypes] = useState<string[]>(["pdf", "docx", "jpg", "jpeg", "png"]);
  const [maxUploadMb, setMaxUploadMb] = useState(25);
  const [retentionHours, setRetentionHours] = useState(24);
  const [deleteAfterPrint, setDeleteAfterPrint] = useState(false);
  const [openTime, setOpenTime] = useState("09:00");
  const [closeTime, setCloseTime] = useState("21:00");

  // Step 5: Shop detail & QR preview
  const [shopDetail, setShopDetail] = useState<ShopDetail | null>(null);
  const [qrPreviewUrl, setQrPreviewUrl] = useState<string | null>(null);
  const [copiedUrl, setCopiedUrl] = useState(false);

  // Resume onboarding if user is already logged in
  useEffect(() => {
    if (user && activeShop) {
      setAccountCreated(true);
      setBusinessEmail(user.email);
      setEmailVerified(user.is_email_verified);
      if (activeShop.onboarding_step >= 3 && step < 3) {
        setStep(Math.min(activeShop.onboarding_step, 6));
      } else if (!user.is_email_verified && step < 2) {
        setStep(2);
      }
    }
  }, [user, activeShop, step]);

  const loadShopAndQr = useCallback(async (shopId: string) => {
    try {
      const detail = await apiRequest<ShopDetail>(`/shops/${shopId}`);
      setShopDetail(detail);
      setBwPrice(detail.settings.bw_price_per_page);
      setColorPrice(detail.settings.color_price_per_page);
      setPaperSizes(detail.settings.supported_paper_sizes);
      setFileTypes(detail.settings.accepted_file_types);
      setMaxUploadMb(detail.settings.max_upload_size_mb);
      setRetentionHours(detail.settings.retention_hours);
      setDeleteAfterPrint(detail.settings.delete_after_print);
      if (detail.printers.length > 0) {
        setPrinters(
          detail.printers.map((p: PrinterItem) => ({
            name: p.name,
            system_name: p.system_name,
            driver_name: p.driver_name || "",
            port_name: p.port_name || "",
            is_default: p.is_default,
            is_online: p.is_online,
            status_text: p.status_text,
            supports_color: p.supports_color,
            supports_duplex: p.supports_duplex,
            supported_paper_sizes: p.supported_paper_sizes,
            default_paper_size: p.default_paper_size,
          }))
        );
      }
      const blob = await apiDownloadBlob(`/shops/${shopId}/qr/png`);
      setQrPreviewUrl((prev) => {
        if (prev) URL.revokeObjectURL(prev);
        return URL.createObjectURL(blob);
      });
    } catch {
      // handled in UI
    }
  }, []);

  useEffect(() => {
    if (activeShop && step >= 5) {
      loadShopAndQr(activeShop.shop_id);
    }
  }, [activeShop, step, loadShopAndQr]);

  const handleStep1Next = (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!shopName.trim() || !ownerName.trim() || !businessEmail.trim() || !address.trim()) {
      setError("Please complete all required shop fields.");
      return;
    }
    setStep(2);
  };

  const handleCreateAccount = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (password !== confirmPassword) {
      setError("Password and confirm password do not match.");
      return;
    }
    setBusy(true);
    try {
      const res = await registerShop({
        shop_name: shopName.trim(),
        owner_name: ownerName.trim(),
        business_email: businessEmail.trim(),
        mobile_number: mobileNumber.trim(),
        address: address.trim(),
        city: city.trim(),
        state: stateName.trim(),
        pincode: pincode.trim(),
        password,
        confirm_password: confirmPassword,
      });
      setAccountCreated(true);
      if (res.verification_code_dev) {
        setDevCodeHint(res.verification_code_dev);
        setVerificationCode(res.verification_code_dev);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Registration failed.");
    } finally {
      setBusy(false);
    }
  };

  const handleVerifyEmail = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await apiRequest("/auth/verify-email", {
        method: "POST",
        auth: false,
        body: JSON.stringify({ email: businessEmail.trim(), code: verificationCode.trim() }),
      });
      setEmailVerified(true);
      await refreshUser();
      setStep(3);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Verification failed.");
    } finally {
      setBusy(false);
    }
  };

  const detectLocalWindowsPrinters = async () => {
    setDetectMsg(null);
    setError(null);
    try {
      const resp = await fetch(`${LOCAL_DESKTOP_BRIDGE_URL}/printers`);
      if (!resp.ok) throw new Error("Bridge returned error");
      const data = await resp.json();
      if (Array.isArray(data.printers) && data.printers.length > 0) {
        setPrinters(data.printers);
        setDetectMsg(`Detected ${data.printers.length} installed Windows printer(s) from SmartPrinter Desktop.`);
      } else {
        setDetectMsg("SmartPrinter Desktop responded, but no Windows printers were found.");
      }
    } catch {
      setDetectMsg(
        "SmartPrinter Windows Desktop Agent is not currently running on this PC. Configure your printer manually below — it will auto-sync automatically once you open the Desktop App."
      );
    }
  };

  const handleSavePrinters = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeShop) return;
    setError(null);
    setBusy(true);
    try {
      await apiRequest(`/shops/${activeShop.shop_id}/printers/sync`, {
        method: "POST",
        body: JSON.stringify({ printers }),
      });
      await refreshUser();
      setStep(4);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save printer configuration.");
    } finally {
      setBusy(false);
    }
  };

  const handleSavePreferences = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeShop) return;
    setError(null);
    setBusy(true);
    try {
      const days = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"];
      const operating_hours: Record<string, { open: string; close: string; closed: boolean }> = {};
      for (const d of days) {
        operating_hours[d] = { open: openTime, close: closeTime, closed: false };
      }
      await apiRequest(`/shops/${activeShop.shop_id}/settings`, {
        method: "PATCH",
        body: JSON.stringify({
          bw_price_per_page: bwPrice,
          color_price_per_page: colorPrice,
          supported_paper_sizes: paperSizes,
          accepted_file_types: fileTypes,
          max_upload_size_mb: maxUploadMb,
          retention_hours: retentionHours,
          delete_after_print: deleteAfterPrint,
          operating_hours,
        }),
      });
      await loadShopAndQr(activeShop.shop_id);
      setStep(5);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save shop preferences.");
    } finally {
      setBusy(false);
    }
  };

  const handleDownloadFile = async (endpoint: string, filename: string) => {
    try {
      const blob = await apiDownloadBlob(endpoint);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Download failed.");
    }
  };

  const handlePrintPoster = async () => {
    if (!activeShop) return;
    try {
      const blob = await apiDownloadBlob(`/shops/${activeShop.shop_id}/qr/poster.pdf`);
      const url = URL.createObjectURL(blob);
      const win = window.open(url, "_blank");
      if (win) {
        win.addEventListener("load", () => win.print());
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to open printable poster.");
    }
  };

  const handleCompleteOnboarding = async () => {
    if (!activeShop) return;
    setBusy(true);
    setError(null);
    try {
      await apiRequest(`/shops/${activeShop.shop_id}/onboarding`, {
        method: "POST",
        body: JSON.stringify({ step: 6, completed: true }),
      });
      await refreshUser();
      setStep(6);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not finalize setup.");
    } finally {
      setBusy(false);
    }
  };

  const toggleSelection = (list: string[], value: string, setter: (v: string[]) => void) => {
    if (list.includes(value)) {
      if (list.length === 1) return;
      setter(list.filter((x) => x !== value));
    } else {
      setter([...list, value]);
    }
  };

  return (
    <MarketingLayout>
      <div className="mx-auto max-w-4xl px-4 py-12 sm:px-6 lg:px-8">
        <div className="mb-8 text-center">
          <h1 className="text-3xl font-extrabold tracking-tight text-navy-900 dark:text-white">
            Set Up Your SmartPrinter Shop
          </h1>
          <p className="mt-2 text-sm text-slate-600 dark:text-slate-300">
            Complete all 6 steps to configure your printers, pricing, and counter QR poster.
          </p>
        </div>

        {/* Stepper */}
        <ol className="mb-8 grid grid-cols-3 gap-2 sm:grid-cols-6">
          {STEP_LABELS.map((label, idx) => {
            const num = idx + 1;
            const active = num === step;
            const completed = num < step;
            return (
              <li
                key={label}
                className={`rounded-xl border px-3 py-2 text-center text-xs font-semibold ${
                  active
                    ? "border-brand-600 bg-brand-50 text-brand-700 dark:bg-brand-800/30 dark:text-brand-300"
                    : completed
                    ? "border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-800 dark:bg-emerald-950/30 dark:text-emerald-300"
                    : "border-slate-200 bg-white text-slate-500 dark:border-slate-800 dark:bg-navy-900 dark:text-slate-400"
                }`}
              >
                <span className="block text-[10px] uppercase opacity-75">Step {num}</span>
                <span className="truncate">{label}</span>
              </li>
            );
          })}
        </ol>

        <div className="card p-6 sm:p-8">
          {error && (
            <div className="mb-5 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700 dark:border-rose-800 dark:bg-rose-950/40 dark:text-rose-300">
              {error}
            </div>
          )}

          {/* STEP 1: SHOP DETAILS */}
          {step === 1 && (
            <form onSubmit={handleStep1Next} className="space-y-4">
              <h2 className="text-xl font-bold text-navy-900 dark:text-white">
                Step 1: Shop Details
              </h2>
              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label htmlFor="reg-shop-name" className="label-text">Shop Name *</label>
                  <input
                    id="reg-shop-name"
                    type="text"
                    required
                    value={shopName}
                    onChange={(e) => setShopName(e.target.value)}
                    placeholder="Apex Xerox & Digital Print"
                    className="input-field"
                  />
                </div>
                <div>
                  <label htmlFor="reg-owner-name" className="label-text">Owner Name *</label>
                  <input
                    id="reg-owner-name"
                    type="text"
                    required
                    value={ownerName}
                    onChange={(e) => setOwnerName(e.target.value)}
                    placeholder="Rajesh Sharma"
                    className="input-field"
                  />
                </div>
              </div>
              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label htmlFor="reg-email" className="label-text">Business Email *</label>
                  <input
                    id="reg-email"
                    type="email"
                    required
                    value={businessEmail}
                    onChange={(e) => setBusinessEmail(e.target.value)}
                    placeholder="owner@apexprint.in"
                    className="input-field"
                  />
                </div>
                <div>
                  <label htmlFor="reg-mobile" className="label-text">Mobile Number *</label>
                  <input
                    id="reg-mobile"
                    type="tel"
                    required
                    value={mobileNumber}
                    onChange={(e) => setMobileNumber(e.target.value)}
                    placeholder="+91 98765 43210"
                    className="input-field"
                  />
                </div>
              </div>
              <div>
                <label htmlFor="reg-address" className="label-text">Shop Address *</label>
                <input
                  id="reg-address"
                  type="text"
                  required
                  value={address}
                  onChange={(e) => setAddress(e.target.value)}
                  placeholder="Shop 12, FC Road, Near College Gate"
                  className="input-field"
                />
              </div>
              <div className="grid gap-4 sm:grid-cols-3">
                <div>
                  <label htmlFor="reg-city" className="label-text">City *</label>
                  <input
                    id="reg-city"
                    type="text"
                    required
                    value={city}
                    onChange={(e) => setCity(e.target.value)}
                    placeholder="Pune"
                    className="input-field"
                  />
                </div>
                <div>
                  <label htmlFor="reg-state" className="label-text">State *</label>
                  <input
                    id="reg-state"
                    type="text"
                    required
                    value={stateName}
                    onChange={(e) => setStateName(e.target.value)}
                    placeholder="Maharashtra"
                    className="input-field"
                  />
                </div>
                <div>
                  <label htmlFor="reg-pincode" className="label-text">Pincode *</label>
                  <input
                    id="reg-pincode"
                    type="text"
                    required
                    value={pincode}
                    onChange={(e) => setPincode(e.target.value)}
                    placeholder="411004"
                    className="input-field"
                  />
                </div>
              </div>

              <div className="flex items-center justify-between pt-4">
                <Link to="/login" className="text-sm font-medium text-brand-600 hover:underline">
                  Already registered? Log in
                </Link>
                <button type="submit" className="btn-primary">
                  Continue to Account Creation <ArrowRight className="h-4 w-4" />
                </button>
              </div>
            </form>
          )}

          {/* STEP 2: ACCOUNT CREATION & EMAIL VERIFICATION */}
          {step === 2 && (
            <div className="space-y-6">
              <h2 className="text-xl font-bold text-navy-900 dark:text-white">
                Step 2: Account Creation &amp; Email Verification
              </h2>

              {!accountCreated ? (
                <form onSubmit={handleCreateAccount} className="space-y-4">
                  <div className="rounded-xl bg-slate-50 p-4 text-sm text-slate-700 dark:bg-navy-800 dark:text-slate-300">
                    Creating owner account for <strong>{shopName}</strong> ({businessEmail})
                  </div>
                  <div className="grid gap-4 sm:grid-cols-2">
                    <div>
                      <label htmlFor="reg-password" className="label-text">Password *</label>
                      <input
                        id="reg-password"
                        type="password"
                        required
                        minLength={8}
                        value={password}
                        onChange={(e) => setPassword(e.target.value)}
                        placeholder="Min 8 chars, A-Z, a-z, 0-9"
                        className="input-field"
                      />
                    </div>
                    <div>
                      <label htmlFor="reg-confirm-password" className="label-text">
                        Confirm Password *
                      </label>
                      <input
                        id="reg-confirm-password"
                        type="password"
                        required
                        minLength={8}
                        value={confirmPassword}
                        onChange={(e) => setConfirmPassword(e.target.value)}
                        placeholder="Re-enter password"
                        className="input-field"
                      />
                    </div>
                  </div>
                  <div className="flex items-center justify-between pt-2">
                    <button type="button" onClick={() => setStep(1)} className="btn-secondary">
                      <ArrowLeft className="h-4 w-4" /> Back
                    </button>
                    <button type="submit" disabled={busy} className="btn-primary">
                      {busy ? "Creating Account..." : "Create Account & Send Verification Code"}
                    </button>
                  </div>
                </form>
              ) : (
                <form onSubmit={handleVerifyEmail} className="space-y-4">
                  <div className="rounded-xl border border-brand-200 bg-brand-50 p-4 text-sm text-slate-700 dark:border-brand-800/50 dark:bg-brand-800/20 dark:text-slate-200">
                    <div className="flex items-center gap-2 font-semibold text-brand-700 dark:text-brand-300">
                      <ShieldCheck className="h-4 w-4" />
                      Verify Your Email Address
                    </div>
                    <p className="mt-1">
                      Enter the 6-digit verification code sent to <strong>{businessEmail}</strong>.
                    </p>
                    {devCodeHint && (
                      <p className="mt-2 rounded-lg bg-white/80 px-3 py-1.5 font-mono text-xs text-navy-900 dark:bg-navy-900 dark:text-brand-300">
                        Local dev verification code (SMTP not configured): <strong>{devCodeHint}</strong>
                      </p>
                    )}
                  </div>

                  <div>
                    <label htmlFor="verify-code" className="label-text">6-Digit Code *</label>
                    <input
                      id="verify-code"
                      type="text"
                      required
                      maxLength={6}
                      value={verificationCode}
                      onChange={(e) => setVerificationCode(e.target.value)}
                      placeholder="123456"
                      className="input-field max-w-xs font-mono text-lg tracking-widest"
                    />
                  </div>

                  <div className="flex flex-wrap items-center gap-3">
                    <button type="submit" disabled={busy || emailVerified} className="btn-primary">
                      {busy ? "Verifying..." : "Verify & Continue to Printers"}
                    </button>
                    <button
                      type="button"
                      onClick={async () => {
                        const res = await apiRequest<{ verification_code_dev?: string }>(
                          "/auth/resend-verification",
                          {
                            method: "POST",
                            auth: false,
                            body: JSON.stringify({ email: businessEmail }),
                          }
                        );
                        if (res.verification_code_dev) {
                          setDevCodeHint(res.verification_code_dev);
                          setVerificationCode(res.verification_code_dev);
                        }
                      }}
                      className="btn-secondary"
                    >
                      Resend Code
                    </button>
                  </div>
                </form>
              )}
            </div>
          )}

          {/* STEP 3: PRINTER CONFIGURATION */}
          {step === 3 && (
            <form onSubmit={handleSavePrinters} className="space-y-5">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="text-xl font-bold text-navy-900 dark:text-white">
                    Step 3: Printer Configuration
                  </h2>
                  <p className="mt-1 text-xs text-slate-500">
                    Detect installed Windows printers via SmartPrinter Desktop or configure your
                    primary printer profile below.
                  </p>
                </div>
                <button
                  type="button"
                  onClick={detectLocalWindowsPrinters}
                  className="btn-secondary text-xs"
                >
                  <RefreshCw className="h-3.5 w-3.5" /> Detect Windows Printers
                </button>
              </div>

              {detectMsg && (
                <div className="rounded-xl border border-brand-200 bg-brand-50 px-4 py-3 text-xs text-slate-700 dark:border-brand-800/50 dark:bg-navy-800 dark:text-slate-200">
                  {detectMsg}
                </div>
              )}

              <div className="space-y-4">
                {printers.map((p, idx) => (
                  <div
                    key={`${p.system_name}-${idx}`}
                    className="rounded-xl border border-slate-200 p-4 dark:border-slate-700"
                  >
                    <div className="grid gap-3 sm:grid-cols-2">
                      <div>
                        <label className="label-text">Display Name</label>
                        <input
                          type="text"
                          required
                          value={p.name}
                          onChange={(e) => {
                            const copy = [...printers];
                            copy[idx] = { ...copy[idx], name: e.target.value };
                            setPrinters(copy);
                          }}
                          className="input-field"
                        />
                      </div>
                      <div>
                        <label className="label-text">Windows Printer Name</label>
                        <input
                          type="text"
                          required
                          value={p.system_name}
                          onChange={(e) => {
                            const copy = [...printers];
                            copy[idx] = { ...copy[idx], system_name: e.target.value };
                            setPrinters(copy);
                          }}
                          className="input-field"
                        />
                      </div>
                    </div>

                    <div className="mt-3 flex flex-wrap items-center gap-5 text-sm">
                      <label className="inline-flex items-center gap-2">
                        <input
                          type="radio"
                          name="default_printer"
                          checked={p.is_default}
                          onChange={() =>
                            setPrinters(printers.map((item, j) => ({ ...item, is_default: j === idx })))
                          }
                        />
                        Default Printer
                      </label>
                      <label className="inline-flex items-center gap-2">
                        <input
                          type="checkbox"
                          checked={p.supports_color}
                          onChange={(e) => {
                            const copy = [...printers];
                            copy[idx] = { ...copy[idx], supports_color: e.target.checked };
                            setPrinters(copy);
                          }}
                        />
                        Supports Colour
                      </label>
                      <label className="inline-flex items-center gap-2">
                        <input
                          type="checkbox"
                          checked={p.supports_duplex}
                          onChange={(e) => {
                            const copy = [...printers];
                            copy[idx] = { ...copy[idx], supports_duplex: e.target.checked };
                            setPrinters(copy);
                          }}
                        />
                        Supports Duplex (Double-Sided)
                      </label>
                      <select
                        value={p.default_paper_size}
                        onChange={(e) => {
                          const copy = [...printers];
                          copy[idx] = { ...copy[idx], default_paper_size: e.target.value };
                          setPrinters(copy);
                        }}
                        className="rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs dark:border-slate-700 dark:bg-navy-800"
                      >
                        <option value="A4">Default: A4</option>
                        <option value="A3">Default: A3</option>
                        <option value="Letter">Default: Letter</option>
                        <option value="Legal">Default: Legal</option>
                      </select>
                    </div>
                  </div>
                ))}
              </div>

              <div className="flex justify-end">
                <button type="submit" disabled={busy} className="btn-primary">
                  {busy ? "Saving..." : "Save Printers & Continue"} <ArrowRight className="h-4 w-4" />
                </button>
              </div>
            </form>
          )}

          {/* STEP 4: SHOP PREFERENCES */}
          {step === 4 && (
            <form onSubmit={handleSavePreferences} className="space-y-5">
              <h2 className="text-xl font-bold text-navy-900 dark:text-white">
                Step 4: Shop Pricing &amp; Preferences
              </h2>

              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label htmlFor="pref-bw" className="label-text">B&amp;W Price / Page (INR)</label>
                  <input
                    id="pref-bw"
                    type="number"
                    step="0.50"
                    min="0"
                    required
                    value={bwPrice}
                    onChange={(e) => setBwPrice(e.target.value)}
                    className="input-field"
                  />
                </div>
                <div>
                  <label htmlFor="pref-color" className="label-text">Colour Price / Page (INR)</label>
                  <input
                    id="pref-color"
                    type="number"
                    step="0.50"
                    min="0"
                    required
                    value={colorPrice}
                    onChange={(e) => setColorPrice(e.target.value)}
                    className="input-field"
                  />
                </div>
              </div>

              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <span className="label-text">Supported Paper Sizes</span>
                  <div className="flex flex-wrap gap-2">
                    {["A4", "A3", "Letter", "Legal"].map((sz) => (
                      <button
                        type="button"
                        key={sz}
                        onClick={() => toggleSelection(paperSizes, sz, setPaperSizes)}
                        className={`rounded-lg border px-3 py-1.5 text-xs font-semibold ${
                          paperSizes.includes(sz)
                            ? "border-brand-600 bg-brand-600 text-white"
                            : "border-slate-300 bg-white text-slate-700 dark:border-slate-700 dark:bg-navy-800 dark:text-slate-300"
                        }`}
                      >
                        {sz}
                      </button>
                    ))}
                  </div>
                </div>
                <div>
                  <span className="label-text">Accepted File Types</span>
                  <div className="flex flex-wrap gap-2">
                    {["pdf", "docx", "jpg", "jpeg", "png"].map((ext) => (
                      <button
                        type="button"
                        key={ext}
                        onClick={() => toggleSelection(fileTypes, ext, setFileTypes)}
                        className={`rounded-lg border px-3 py-1.5 text-xs font-semibold uppercase ${
                          fileTypes.includes(ext)
                            ? "border-brand-600 bg-brand-600 text-white"
                            : "border-slate-300 bg-white text-slate-700 dark:border-slate-700 dark:bg-navy-800 dark:text-slate-300"
                        }`}
                      >
                        {ext}
                      </button>
                    ))}
                  </div>
                </div>
              </div>

              <div className="grid gap-4 sm:grid-cols-4">
                <div>
                  <label className="label-text">Max Upload (MB)</label>
                  <input
                    type="number"
                    min={1}
                    max={100}
                    value={maxUploadMb}
                    onChange={(e) => setMaxUploadMb(Number(e.target.value))}
                    className="input-field"
                  />
                </div>
                <div>
                  <label className="label-text">Auto-Delete After (Hrs)</label>
                  <input
                    type="number"
                    min={1}
                    max={720}
                    value={retentionHours}
                    onChange={(e) => setRetentionHours(Number(e.target.value))}
                    className="input-field"
                  />
                </div>
                <div>
                  <label className="label-text">Opens At</label>
                  <input
                    type="time"
                    value={openTime}
                    onChange={(e) => setOpenTime(e.target.value)}
                    className="input-field"
                  />
                </div>
                <div>
                  <label className="label-text">Closes At</label>
                  <input
                    type="time"
                    value={closeTime}
                    onChange={(e) => setCloseTime(e.target.value)}
                    className="input-field"
                  />
                </div>
              </div>

              <label className="flex items-center gap-2.5 rounded-xl border border-slate-200 p-3.5 text-sm dark:border-slate-700">
                <input
                  type="checkbox"
                  checked={deleteAfterPrint}
                  onChange={(e) => setDeleteAfterPrint(e.target.checked)}
                />
                <span>
                  <strong>Delete customer documents immediately after successful print</strong>{" "}
                  (recommended for high-privacy counters)
                </span>
              </label>

              <div className="flex items-center justify-between pt-2">
                <button type="button" onClick={() => setStep(3)} className="btn-secondary">
                  <ArrowLeft className="h-4 w-4" /> Back
                </button>
                <button type="submit" disabled={busy} className="btn-primary">
                  {busy ? "Saving..." : "Generate Shop QR Code"} <QrCode className="h-4 w-4" />
                </button>
              </div>
            </form>
          )}

          {/* STEP 5: QR CODE & POSTER GENERATION */}
          {step === 5 && activeShop && (
            <div className="space-y-6">
              <h2 className="text-xl font-bold text-navy-900 dark:text-white">
                Step 5: Your Unique Shop QR Code &amp; Counter Poster
              </h2>
              <div className="grid gap-6 md:grid-cols-2">
                <div className="flex flex-col items-center justify-center rounded-2xl border border-slate-200 bg-slate-50 p-6 dark:border-slate-700 dark:bg-navy-800">
                  {qrPreviewUrl ? (
                    <img
                      src={qrPreviewUrl}
                      alt="Shop QR Code"
                      className="h-56 w-56 rounded-xl border border-slate-200 bg-white p-3 shadow-sm"
                    />
                  ) : (
                    <div className="flex h-56 w-56 items-center justify-center rounded-xl border border-dashed border-slate-300 text-xs text-slate-500">
                      Loading QR code...
                    </div>
                  )}
                  <p className="mt-3 text-center text-xs font-medium text-slate-600 dark:text-slate-300">
                    Scan with any phone camera to open your customer upload portal
                  </p>
                </div>

                <div className="flex flex-col justify-between space-y-4">
                  <div>
                    <span className="label-text">Unique Customer Upload URL</span>
                    <div className="flex gap-2">
                      <input
                        type="text"
                        readOnly
                        value={
                          shopDetail?.customer_upload_url ||
                          `${window.location.origin}/s/${activeShop.shop_slug}`
                        }
                        className="input-field font-mono text-xs"
                      />
                      <button
                        type="button"
                        onClick={() => {
                          const url =
                            shopDetail?.customer_upload_url ||
                            `${window.location.origin}/s/${activeShop.shop_slug}`;
                          navigator.clipboard?.writeText(url);
                          setCopiedUrl(true);
                          setTimeout(() => setCopiedUrl(false), 2000);
                        }}
                        className="btn-secondary shrink-0 px-3"
                      >
                        <Copy className="h-4 w-4" />
                        {copiedUrl ? "Copied" : "Copy"}
                      </button>
                    </div>
                  </div>

                  <div className="space-y-2.5">
                    <button
                      type="button"
                      onClick={() =>
                        handleDownloadFile(
                          `/shops/${activeShop.shop_id}/qr/png`,
                          `${activeShop.shop_slug}-qr.png`
                        )
                      }
                      className="btn-secondary w-full"
                    >
                      <Download className="h-4 w-4" /> Download QR Code (PNG)
                    </button>
                    <button
                      type="button"
                      onClick={() =>
                        handleDownloadFile(
                          `/shops/${activeShop.shop_id}/qr/poster.pdf`,
                          `${activeShop.shop_slug}-qr-poster.pdf`
                        )
                      }
                      className="btn-secondary w-full"
                    >
                      <Download className="h-4 w-4" /> Download Printable Counter Poster (PDF)
                    </button>
                    <button type="button" onClick={handlePrintPoster} className="btn-secondary w-full">
                      <Printer className="h-4 w-4" /> Print QR Poster Now
                    </button>
                    <Link
                      to={`/s/${activeShop.shop_slug}`}
                      target="_blank"
                      className="btn-secondary w-full"
                    >
                      <ExternalLink className="h-4 w-4" /> Open Customer Portal Preview
                    </Link>
                  </div>
                </div>
              </div>

              <div className="flex items-center justify-between border-t border-slate-200 pt-5 dark:border-slate-800">
                <button type="button" onClick={() => setStep(4)} className="btn-secondary">
                  <ArrowLeft className="h-4 w-4" /> Back
                </button>
                <button
                  type="button"
                  disabled={busy}
                  onClick={handleCompleteOnboarding}
                  className="btn-primary"
                >
                  {busy ? "Finalizing..." : "Complete Shop Setup"} <CheckCircle2 className="h-4 w-4" />
                </button>
              </div>
            </div>
          )}

          {/* STEP 6: COMPLETE */}
          {step === 6 && activeShop && (
            <div className="py-6 text-center">
              <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-emerald-100 text-emerald-700 dark:bg-emerald-900/40 dark:text-emerald-300">
                <CheckCircle2 className="h-8 w-8" />
              </div>
              <h2 className="mt-4 text-2xl font-extrabold text-navy-900 dark:text-white">
                Your Shop is Live on SmartPrinter!
              </h2>
              <p className="mx-auto mt-2 max-w-lg text-sm text-slate-600 dark:text-slate-300">
                Display your printed QR counter poster and sign into the SmartPrinter Windows
                Desktop App to start receiving instant printing notifications.
              </p>
              <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
                <button
                  type="button"
                  onClick={() => navigate("/dashboard")}
                  className="btn-primary px-6 py-3"
                >
                  Go to Shop Dashboard <ArrowRight className="h-4 w-4" />
                </button>
                <Link to={`/s/${activeShop.shop_slug}`} className="btn-secondary px-6 py-3">
                  Open Customer Upload Portal
                </Link>
              </div>
            </div>
          )}
        </div>
      </div>
    </MarketingLayout>
  );
};
