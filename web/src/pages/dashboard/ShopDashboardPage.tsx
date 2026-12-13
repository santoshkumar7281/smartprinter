import React, { useCallback, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  Activity,
  BarChart3,
  CheckCircle2,
  Copy,
  Download,
  ExternalLink,
  FileDown,
  FileText,
  LogOut,
  Moon,
  Printer,
  QrCode,
  RefreshCw,
  RotateCcw,
  Settings,
  Shield,
  Sun,
  Trash2,
  Users,
  Wifi,
  WifiOff,
  XCircle,
} from "lucide-react";
import { apiDownloadBlob, apiRequest, buildWsUrl, getAccessToken } from "../../api/client";
import { StatusBadge } from "../../components/StatusBadge";
import { useAuth } from "../../context/AuthContext";
import { useTheme } from "../../context/ThemeContext";
import type {
  AuditLogItem,
  BillingAnalytics,
  DashboardStats,
  EmployeeItem,
  PricingRuleItem,
  PrintRequestItem,
  ShopDetail,
} from "../../types/api";

type TabKey = "queue" | "analytics" | "qr" | "team" | "settings";

export const ShopDashboardPage: React.FC = () => {
  const { user, activeShop, logout } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const navigate = useNavigate();

  const [tab, setTab] = useState<TabKey>("queue");
  const [shop, setShop] = useState<ShopDetail | null>(null);
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [requests, setRequests] = useState<PrintRequestItem[]>([]);
  const [analytics, setAnalytics] = useState<BillingAnalytics | null>(null);
  const [employees, setEmployees] = useState<EmployeeItem[]>([]);
  const [pricingRules, setPricingRules] = useState<PricingRuleItem[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuditLogItem[]>([]);
  const [qrBlobUrl, setQrBlobUrl] = useState<string | null>(null);

  const [statusFilter, setStatusFilter] = useState<string>("active");
  const [wsConnected, setWsConnected] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Reject modal state
  const [rejectTarget, setRejectTarget] = useState<PrintRequestItem | null>(null);
  const [rejectReason, setRejectReason] = useState("Document formatting issue — please re-upload");

  // Forms for Team / Settings / Printers / Pricing Rules
  const [empEmail, setEmpEmail] = useState("");
  const [empName, setEmpName] = useState("");
  const [empPwd, setEmpPwd] = useState("");
  const [empRole, setEmpRole] = useState<"operator" | "manager">("operator");

  const [newPrinterName, setNewPrinterName] = useState("");
  const [newPrinterSys, setNewPrinterSys] = useState("");
  const [newPrinterColor, setNewPrinterColor] = useState(true);
  const [newPrinterDuplex, setNewPrinterDuplex] = useState(false);

  const [ruleName, setRuleName] = useState("");
  const [ruleMinPages, setRuleMinPages] = useState(20);
  const [rulePrice, setRulePrice] = useState("1.50");
  const [ruleColor, setRuleColor] = useState<"bw" | "color">("bw");

  const [settingsBw, setSettingsBw] = useState("2.00");
  const [settingsColor, setSettingsColor] = useState("10.00");
  const [settingsRetention, setSettingsRetention] = useState(24);
  const [settingsDeleteAfterPrint, setSettingsDeleteAfterPrint] = useState(false);
  const [settingsInstructions, setSettingsInstructions] = useState("");

  const shopId = activeShop?.shop_id;
  const isOwnerOrManager = activeShop?.role === "owner" || activeShop?.role === "manager";
  const isOwner = activeShop?.role === "owner";

  const flash = (msg: string) => {
    setMessage(msg);
    setTimeout(() => setMessage(null), 4000);
  };

  const loadCoreData = useCallback(async () => {
    if (!shopId) return;
    try {
      const reqQuery =
        statusFilter === "active"
          ? `?active_only=true`
          : statusFilter === "all"
          ? ""
          : `?status=${statusFilter}`;
      const [shopData, statsData, reqData] = await Promise.all([
        apiRequest<ShopDetail>(`/shops/${shopId}`),
        apiRequest<DashboardStats>(`/shops/${shopId}/dashboard`),
        apiRequest<PrintRequestItem[]>(`/shops/${shopId}/requests${reqQuery}`),
      ]);
      setShop(shopData);
      setStats(statsData);
      setRequests(reqData);
      setSettingsBw(shopData.settings.bw_price_per_page);
      setSettingsColor(shopData.settings.color_price_per_page);
      setSettingsRetention(shopData.settings.retention_hours);
      setSettingsDeleteAfterPrint(shopData.settings.delete_after_print);
      setSettingsInstructions(shopData.settings.printing_instructions);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load shop data.");
    }
  }, [shopId, statusFilter]);

  const loadTabSpecific = useCallback(async () => {
    if (!shopId) return;
    try {
      if (tab === "analytics") {
        const a = await apiRequest<BillingAnalytics>(`/shops/${shopId}/analytics`);
        setAnalytics(a);
      } else if (tab === "qr") {
        const blob = await apiDownloadBlob(`/shops/${shopId}/qr/png`);
        setQrBlobUrl((prev) => {
          if (prev) URL.revokeObjectURL(prev);
          return URL.createObjectURL(blob);
        });
      } else if (tab === "team" && isOwnerOrManager) {
        const emps = await apiRequest<EmployeeItem[]>(`/shops/${shopId}/employees`);
        setEmployees(emps);
      } else if (tab === "settings" && isOwnerOrManager) {
        const [rules, logs] = await Promise.all([
          apiRequest<PricingRuleItem[]>(`/shops/${shopId}/pricing-rules`),
          apiRequest<AuditLogItem[]>(`/shops/${shopId}/audit-logs?limit=50`),
        ]);
        setPricingRules(rules);
        setAuditLogs(logs);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load section data.");
    }
  }, [shopId, tab, isOwnerOrManager]);

  useEffect(() => {
    loadCoreData();
  }, [loadCoreData]);

  useEffect(() => {
    loadTabSpecific();
  }, [loadTabSpecific]);

  // Live WebSocket feed for shop dashboard
  useEffect(() => {
    if (!shopId) return;
    const token = getAccessToken();
    if (!token) return;
    let ws: WebSocket | null = null;
    let closed = false;

    const connect = () => {
      try {
        ws = new WebSocket(buildWsUrl(`/ws/shop/${shopId}?token=${encodeURIComponent(token)}&client=web`));
        ws.onopen = () => setWsConnected(true);
        ws.onmessage = () => {
          loadCoreData();
        };
        ws.onclose = () => {
          setWsConnected(false);
          if (!closed) setTimeout(connect, 5000);
        };
        ws.onerror = () => setWsConnected(false);
      } catch {
        setWsConnected(false);
      }
    };

    connect();
    return () => {
      closed = true;
      ws?.close();
    };
  }, [shopId, loadCoreData]);

  const handleApprove = async (req: PrintRequestItem) => {
    if (!shopId) return;
    try {
      await apiRequest(`/shops/${shopId}/requests/${req.id}/approve`, {
        method: "POST",
        body: JSON.stringify({ expected_version: req.version }),
      });
      flash(`Approved ${req.queue_number}. Ready for desktop printing.`);
      loadCoreData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Approve failed.");
    }
  };

  const handleRejectConfirm = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!shopId || !rejectTarget) return;
    try {
      await apiRequest(`/shops/${shopId}/requests/${rejectTarget.id}/reject`, {
        method: "POST",
        body: JSON.stringify({ reason: rejectReason }),
      });
      flash(`Rejected ${rejectTarget.queue_number}.`);
      setRejectTarget(null);
      loadCoreData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Reject failed.");
    }
  };

  const handleSimpleAction = async (req: PrintRequestItem, action: "cancel" | "retry" | "purge-documents") => {
    if (!shopId) return;
    try {
      await apiRequest(`/shops/${shopId}/requests/${req.id}/${action}`, { method: "POST" });
      flash(`Action '${action}' applied to ${req.queue_number}.`);
      loadCoreData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Action failed.");
    }
  };

  const handleMarkPaid = async (req: PrintRequestItem) => {
    if (!shopId) return;
    try {
      await apiRequest(`/shops/${shopId}/requests/${req.id}/payments`, {
        method: "POST",
        body: JSON.stringify({
          amount: req.final_price || req.estimated_price,
          method: "cash",
          status: "paid",
        }),
      });
      flash(`Recorded payment for ${req.queue_number}.`);
      loadCoreData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Payment update failed.");
    }
  };

  const triggerDownload = async (endpoint: string, filename: string) => {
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

  const handleSaveSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!shopId) return;
    try {
      await apiRequest(`/shops/${shopId}/settings`, {
        method: "PATCH",
        body: JSON.stringify({
          bw_price_per_page: settingsBw,
          color_price_per_page: settingsColor,
          retention_hours: settingsRetention,
          delete_after_print: settingsDeleteAfterPrint,
          printing_instructions: settingsInstructions,
        }),
      });
      flash("Shop settings saved.");
      loadCoreData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save settings.");
    }
  };

  const handleToggleAccepting = async () => {
    if (!shopId || !shop) return;
    try {
      await apiRequest(`/shops/${shopId}`, {
        method: "PATCH",
        body: JSON.stringify({ is_accepting_requests: !shop.is_accepting_requests }),
      });
      flash(
        !shop.is_accepting_requests
          ? "Shop is now OPEN for QR uploads."
          : "Shop is now PAUSED for new QR uploads."
      );
      loadCoreData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update shop status.");
    }
  };

  if (!activeShop) {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center p-6 text-center">
        <p className="text-base font-semibold">No shop is linked to this account yet.</p>
        <Link to="/register" className="btn-primary mt-4">
          Register a Shop
        </Link>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-50 dark:bg-navy-950">
      {/* Top Bar */}
      <header className="sticky top-0 z-30 border-b border-slate-200 bg-white dark:border-slate-800 dark:bg-navy-900">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between gap-4 px-4 sm:px-6 lg:px-8">
          <div className="flex items-center gap-3 min-w-0">
            <Link to="/" className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-navy-900 text-white dark:bg-brand-600">
              <Printer className="h-5 w-5" />
            </Link>
            <div className="min-w-0">
              <h1 className="truncate text-sm font-extrabold text-navy-900 dark:text-white">
                {shop?.name || activeShop.shop_name}
              </h1>
              <p className="text-xs text-slate-500">
                {user?.full_name} • <span className="capitalize">{activeShop.role}</span>
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            <span
              className={`hidden items-center gap-1.5 rounded-full px-3 py-1 text-xs font-semibold sm:inline-flex ${
                stats?.desktop_online
                  ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-300"
                  : "bg-amber-100 text-amber-800 dark:bg-amber-900/40 dark:text-amber-300"
              }`}
            >
              {stats?.desktop_online ? <Wifi className="h-3.5 w-3.5" /> : <WifiOff className="h-3.5 w-3.5" />}
              {stats?.desktop_online ? "Desktop PC Online" : "Desktop PC Offline"}
            </span>
            <span
              className={`hidden items-center gap-1 rounded-full px-2.5 py-1 text-xs font-medium md:inline-flex ${
                wsConnected
                  ? "bg-brand-50 text-brand-700 dark:bg-brand-800/30 dark:text-brand-300"
                  : "bg-slate-100 text-slate-500 dark:bg-navy-800"
              }`}
            >
              <Activity className="h-3 w-3" /> {wsConnected ? "Live" : "Syncing"}
            </span>
            <button
              type="button"
              onClick={toggleTheme}
              aria-label="Toggle theme"
              className="flex h-9 w-9 items-center justify-center rounded-xl border border-slate-200 dark:border-slate-700"
            >
              {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>
            <button
              type="button"
              onClick={async () => {
                await logout();
                navigate("/login");
              }}
              className="btn-secondary px-3 py-2 text-xs"
            >
              <LogOut className="h-4 w-4" /> Sign Out
            </button>
          </div>
        </div>

        {/* Navigation Tabs */}
        <div className="mx-auto flex max-w-7xl gap-1 overflow-x-auto px-4 sm:px-6 lg:px-8">
          {(
            [
              { id: "queue", label: "Live Queue", icon: Printer },
              { id: "analytics", label: "Billing & Analytics", icon: BarChart3 },
              { id: "qr", label: "QR & Poster", icon: QrCode },
              { id: "team", label: "Printers & Staff", icon: Users },
              { id: "settings", label: "Settings & Audit", icon: Settings },
            ] as const
          ).map((item) => {
            const Icon = item.icon;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => setTab(item.id)}
                className={`inline-flex shrink-0 items-center gap-2 border-b-2 px-4 py-3 text-sm font-semibold transition ${
                  tab === item.id
                    ? "border-brand-600 text-brand-600 dark:text-brand-400"
                    : "border-transparent text-slate-600 hover:text-navy-900 dark:text-slate-400 dark:hover:text-white"
                }`}
              >
                <Icon className="h-4 w-4" /> {item.label}
              </button>
            );
          })}
        </div>
      </header>

      <main className="mx-auto max-w-7xl space-y-6 px-4 py-6 sm:px-6 lg:px-8">
        {message && (
          <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm font-medium text-emerald-800 dark:border-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-300">
            {message}
          </div>
        )}
        {error && (
          <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm font-medium text-rose-700 dark:border-rose-800 dark:bg-rose-950/40 dark:text-rose-300">
            {error}
          </div>
        )}

        {/* KPI Cards */}
        {stats && (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-6">
            {[
              { label: "Requests Today", value: stats.total_requests_today },
              { label: "Pending Queue", value: stats.pending_requests },
              { label: "Currently Printing", value: stats.currently_printing },
              { label: "Completed Today", value: stats.completed_requests_today },
              { label: "Failed Today", value: stats.failed_requests_today },
              { label: "Today's Revenue", value: `${stats.currency} ${stats.today_revenue}` },
            ].map((kpi) => (
              <div key={kpi.label} className="card p-4">
                <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                  {kpi.label}
                </p>
                <p className="mt-1.5 text-2xl font-extrabold text-navy-900 dark:text-white">
                  {kpi.value}
                </p>
              </div>
            ))}
          </div>
        )}

        {/* TAB 1: LIVE QUEUE */}
        {tab === "queue" && (
          <div className="card overflow-hidden">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 p-4 dark:border-slate-800">
              <div className="flex flex-wrap items-center gap-2">
                {[
                  { id: "active", label: "Active Queue" },
                  { id: "COMPLETED", label: "Completed" },
                  { id: "FAILED", label: "Failed" },
                  { id: "all", label: "All History" },
                ].map((f) => (
                  <button
                    key={f.id}
                    type="button"
                    onClick={() => setStatusFilter(f.id)}
                    className={`rounded-lg px-3 py-1.5 text-xs font-semibold ${
                      statusFilter === f.id
                        ? "bg-navy-900 text-white dark:bg-brand-600"
                        : "bg-slate-100 text-slate-700 hover:bg-slate-200 dark:bg-navy-800 dark:text-slate-300"
                    }`}
                  >
                    {f.label}
                  </button>
                ))}
              </div>
              <div className="flex items-center gap-2">
                {isOwnerOrManager && shop && (
                  <button
                    type="button"
                    onClick={handleToggleAccepting}
                    className={`rounded-lg px-3 py-1.5 text-xs font-semibold ${
                      shop.is_accepting_requests
                        ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-300"
                        : "bg-rose-100 text-rose-800 dark:bg-rose-900/40 dark:text-rose-300"
                    }`}
                  >
                    {shop.is_accepting_requests ? "Portal: OPEN" : "Portal: PAUSED"}
                  </button>
                )}
                <button type="button" onClick={loadCoreData} className="btn-secondary px-3 py-1.5 text-xs">
                  <RefreshCw className="h-3.5 w-3.5" /> Refresh
                </button>
              </div>
            </div>

            {requests.length === 0 ? (
              <div className="p-12 text-center">
                <Printer className="mx-auto h-10 w-10 text-slate-300 dark:text-slate-700" />
                <p className="mt-3 text-sm font-semibold text-navy-900 dark:text-white">
                  No printing requests in this view
                </p>
                <p className="mt-1 text-xs text-slate-500">
                  Share your shop QR link{" "}
                  <Link
                    to={`/s/${activeShop.shop_slug}`}
                    className="font-semibold text-brand-600 hover:underline"
                  >
                    /s/{activeShop.shop_slug}
                  </Link>{" "}
                  to receive live uploads.
                </p>
              </div>
            ) : (
              <div className="divide-y divide-slate-200 dark:divide-slate-800">
                {requests.map((req) => (
                  <div key={req.id} className="flex flex-col gap-4 p-4 lg:flex-row lg:items-center lg:justify-between">
                    <div className="space-y-1.5">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono text-base font-extrabold text-navy-900 dark:text-white">
                          {req.queue_number}
                        </span>
                        <StatusBadge status={req.status} />
                        <StatusBadge status={req.payment_status} />
                        <span className="text-sm font-bold text-brand-600 dark:text-brand-400">
                          {req.currency} {req.final_price || req.estimated_price}
                        </span>
                      </div>
                      <div className="flex flex-wrap gap-2 text-xs text-slate-600 dark:text-slate-300">
                        {req.documents.map((d) => (
                          <span
                            key={d.id}
                            className="inline-flex items-center gap-1 rounded-md bg-slate-100 px-2 py-1 dark:bg-navy-800"
                          >
                            <FileText className="h-3.5 w-3.5 text-brand-600" />
                            {d.original_filename} ({d.selected_page_count}p × {d.copies},{" "}
                            {d.color_mode.toUpperCase()}, {d.paper_size})
                            {!d.is_deleted && (
                              <button
                                type="button"
                                onClick={() =>
                                  triggerDownload(
                                    `/shops/${shopId}/requests/${req.id}/documents/${d.id}/download`,
                                    d.original_filename
                                  )
                                }
                                title="Secure authenticated download"
                                className="ml-1 text-brand-600 hover:underline"
                              >
                                <Download className="h-3 w-3" />
                              </button>
                            )}
                          </span>
                        ))}
                      </div>
                      {(req.customer_name || req.customer_note) && (
                        <p className="text-xs text-slate-500">
                          {req.customer_name && <strong>{req.customer_name}</strong>}
                          {req.customer_name && req.customer_note && " — "}
                          {req.customer_note}
                        </p>
                      )}
                    </div>

                    <div className="flex flex-wrap items-center gap-2">
                      {req.status === "WAITING_APPROVAL" && (
                        <>
                          <button
                            type="button"
                            onClick={() => handleApprove(req)}
                            className="btn-primary px-3.5 py-2 text-xs"
                          >
                            <CheckCircle2 className="h-3.5 w-3.5" /> Approve
                          </button>
                          <button
                            type="button"
                            onClick={() => setRejectTarget(req)}
                            className="btn-danger px-3 py-2 text-xs"
                          >
                            <XCircle className="h-3.5 w-3.5" /> Reject
                          </button>
                        </>
                      )}
                      {req.status === "FAILED" && (
                        <button
                          type="button"
                          onClick={() => handleSimpleAction(req, "retry")}
                          className="btn-primary px-3 py-2 text-xs"
                        >
                          <RotateCcw className="h-3.5 w-3.5" /> Retry
                        </button>
                      )}
                      {["WAITING_APPROVAL", "APPROVED", "PRINTING", "FAILED"].includes(req.status) && (
                        <button
                          type="button"
                          onClick={() => handleSimpleAction(req, "cancel")}
                          className="btn-secondary px-3 py-2 text-xs"
                        >
                          Cancel
                        </button>
                      )}
                      {req.payment_status !== "paid" && req.status === "COMPLETED" && (
                        <button
                          type="button"
                          onClick={() => handleMarkPaid(req)}
                          className="btn-secondary px-3 py-2 text-xs"
                        >
                          Mark Paid
                        </button>
                      )}
                      {!req.documents_purged && (
                        <button
                          type="button"
                          onClick={() => handleSimpleAction(req, "purge-documents")}
                          title="Securely delete customer files now"
                          className="btn-secondary px-2.5 py-2 text-xs text-rose-600"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {/* TAB 2: BILLING & ANALYTICS */}
        {tab === "analytics" && analytics && (
          <div className="space-y-6">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 className="text-xl font-bold text-navy-900 dark:text-white">
                Billing &amp; Page Volume Analytics
              </h2>
              {isOwnerOrManager && (
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() =>
                      triggerDownload(`/shops/${shopId}/reports/export.csv`, `${activeShop.shop_slug}-billing.csv`)
                    }
                    className="btn-secondary text-xs"
                  >
                    <FileDown className="h-4 w-4" /> Export CSV
                  </button>
                  <button
                    type="button"
                    onClick={() =>
                      triggerDownload(`/shops/${shopId}/reports/export.pdf`, `${activeShop.shop_slug}-billing.pdf`)
                    }
                    className="btn-primary text-xs"
                  >
                    <FileDown className="h-4 w-4" /> Export PDF Report
                  </button>
                </div>
              )}
            </div>

            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <div className="card p-5">
                <p className="text-xs font-semibold uppercase text-slate-500">Daily Earnings</p>
                <p className="mt-1 text-2xl font-extrabold">{analytics.currency} {analytics.daily_earnings}</p>
              </div>
              <div className="card p-5">
                <p className="text-xs font-semibold uppercase text-slate-500">Weekly Earnings (7d)</p>
                <p className="mt-1 text-2xl font-extrabold">{analytics.currency} {analytics.weekly_earnings}</p>
              </div>
              <div className="card p-5">
                <p className="text-xs font-semibold uppercase text-slate-500">Monthly Earnings (30d)</p>
                <p className="mt-1 text-2xl font-extrabold">{analytics.currency} {analytics.monthly_earnings}</p>
              </div>
              <div className="card p-5">
                <p className="text-xs font-semibold uppercase text-slate-500">Printed Pages</p>
                <p className="mt-1 text-2xl font-extrabold">{analytics.total_printing_pages}</p>
                <p className="mt-0.5 text-xs text-slate-500">
                  {analytics.bw_page_count} B&amp;W • {analytics.color_page_count} Colour
                </p>
              </div>
            </div>

            <div className="card p-6">
              <h3 className="text-sm font-bold text-navy-900 dark:text-white">
                14-Day Daily Activity Breakdown
              </h3>
              <div className="mt-4 overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-slate-200 text-slate-500 dark:border-slate-800">
                      <th className="py-2 pr-4">Date</th>
                      <th className="py-2 pr-4">Requests</th>
                      <th className="py-2 pr-4">Completed</th>
                      <th className="py-2 pr-4">Pages</th>
                      <th className="py-2">Revenue</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                    {analytics.daily_series.map((pt) => (
                      <tr key={pt.date}>
                        <td className="py-2 pr-4 font-mono">{pt.date}</td>
                        <td className="py-2 pr-4">{pt.requests}</td>
                        <td className="py-2 pr-4">{pt.completed}</td>
                        <td className="py-2 pr-4">{pt.pages}</td>
                        <td className="py-2 font-semibold">{analytics.currency} {pt.revenue}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        )}

        {/* TAB 3: QR CODE & POSTER */}
        {tab === "qr" && shop && (
          <div className="card grid gap-8 p-6 md:grid-cols-2">
            <div className="flex flex-col items-center justify-center rounded-2xl border border-slate-200 bg-slate-50 p-6 dark:border-slate-800 dark:bg-navy-800">
              {qrBlobUrl ? (
                <img
                  src={qrBlobUrl}
                  alt="Shop QR Code"
                  className="h-64 w-64 rounded-xl bg-white p-3 shadow-sm"
                />
              ) : (
                <p className="text-xs text-slate-500">Generating QR code...</p>
              )}
            </div>
            <div className="flex flex-col justify-center space-y-4">
              <h2 className="text-2xl font-bold text-navy-900 dark:text-white">
                Counter QR Code &amp; Printable Poster
              </h2>
              <p className="text-sm text-slate-600 dark:text-slate-300">
                Print the A4 poster and stick it at your shop counter. Customers scan it to upload
                documents straight into your Windows desktop queue.
              </p>
              <div className="flex gap-2">
                <input
                  type="text"
                  readOnly
                  value={shop.customer_upload_url}
                  className="input-field font-mono text-xs"
                />
                <button
                  type="button"
                  onClick={() => {
                    navigator.clipboard?.writeText(shop.customer_upload_url);
                    flash("Customer QR URL copied to clipboard.");
                  }}
                  className="btn-secondary shrink-0 px-3"
                >
                  <Copy className="h-4 w-4" />
                </button>
              </div>
              <div className="grid gap-2.5 sm:grid-cols-2">
                <button
                  type="button"
                  onClick={() => triggerDownload(`/shops/${shopId}/qr/png`, `${shop.slug}-qr.png`)}
                  className="btn-secondary"
                >
                  <Download className="h-4 w-4" /> Download PNG
                </button>
                <button
                  type="button"
                  onClick={() =>
                    triggerDownload(`/shops/${shopId}/qr/poster.pdf`, `${shop.slug}-poster.pdf`)
                  }
                  className="btn-primary"
                >
                  <Download className="h-4 w-4" /> Download A4 PDF
                </button>
              </div>
              <Link to={`/s/${shop.slug}`} target="_blank" className="btn-secondary">
                <ExternalLink className="h-4 w-4" /> Open Live Customer Upload Page
              </Link>
            </div>
          </div>
        )}

        {/* TAB 4: PRINTERS & STAFF */}
        {tab === "team" && shop && (
          <div className="grid gap-6 lg:grid-cols-2">
            {/* Printers */}
            <div className="card space-y-4 p-6">
              <h2 className="text-lg font-bold text-navy-900 dark:text-white">
                Registered Windows Printers ({shop.printers.length})
              </h2>
              <div className="space-y-3">
                {shop.printers.map((p) => (
                  <div
                    key={p.id}
                    className="flex items-center justify-between rounded-xl border border-slate-200 p-3.5 dark:border-slate-800"
                  >
                    <div>
                      <p className="text-sm font-bold text-navy-900 dark:text-white">
                        {p.name} {p.is_default && <span className="text-xs text-brand-600">(Default)</span>}
                      </p>
                      <p className="text-xs text-slate-500">
                        {p.system_name} • {p.supports_color ? "Colour" : "Mono"} •{" "}
                        {p.supports_duplex ? "Duplex" : "Simplex"} • {p.status_text}
                      </p>
                    </div>
                    {isOwnerOrManager && (
                      <button
                        type="button"
                        onClick={async () => {
                          await apiRequest(`/shops/${shopId}/printers/${p.id}`, { method: "DELETE" });
                          loadCoreData();
                        }}
                        className="text-rose-500 hover:text-rose-700"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    )}
                  </div>
                ))}
              </div>
              {isOwnerOrManager && (
                <form
                  onSubmit={async (e) => {
                    e.preventDefault();
                    await apiRequest(`/shops/${shopId}/printers`, {
                      method: "POST",
                      body: JSON.stringify({
                        name: newPrinterName,
                        system_name: newPrinterSys,
                        supports_color: newPrinterColor,
                        supports_duplex: newPrinterDuplex,
                        supported_paper_sizes: ["A4", "A3"],
                      }),
                    });
                    setNewPrinterName("");
                    setNewPrinterSys("");
                    flash("Printer added.");
                    loadCoreData();
                  }}
                  className="space-y-3 border-t border-slate-200 pt-4 dark:border-slate-800"
                >
                  <p className="text-xs font-bold uppercase text-slate-500">Add Printer Manually</p>
                  <input
                    type="text"
                    required
                    placeholder="Display Name (e.g. Canon Color Counter 2)"
                    value={newPrinterName}
                    onChange={(e) => setNewPrinterName(e.target.value)}
                    className="input-field py-2"
                  />
                  <input
                    type="text"
                    required
                    placeholder="Exact Windows Printer Name"
                    value={newPrinterSys}
                    onChange={(e) => setNewPrinterSys(e.target.value)}
                    className="input-field py-2"
                  />
                  <div className="flex gap-4 text-xs">
                    <label className="flex items-center gap-1.5">
                      <input
                        type="checkbox"
                        checked={newPrinterColor}
                        onChange={(e) => setNewPrinterColor(e.target.checked)}
                      />
                      Colour
                    </label>
                    <label className="flex items-center gap-1.5">
                      <input
                        type="checkbox"
                        checked={newPrinterDuplex}
                        onChange={(e) => setNewPrinterDuplex(e.target.checked)}
                      />
                      Duplex
                    </label>
                  </div>
                  <button type="submit" className="btn-primary text-xs">
                    Add Printer
                  </button>
                </form>
              )}
            </div>

            {/* Staff RBAC */}
            <div className="card space-y-4 p-6">
              <h2 className="text-lg font-bold text-navy-900 dark:text-white">
                Shop Staff &amp; Permissions
              </h2>
              {!isOwnerOrManager ? (
                <p className="text-sm text-slate-500">
                  Only shop Owners and Managers can view or manage employee accounts.
                </p>
              ) : (
                <>
                  <div className="space-y-2.5">
                    {employees.map((emp) => (
                      <div
                        key={emp.id}
                        className="flex items-center justify-between rounded-xl border border-slate-200 p-3 text-sm dark:border-slate-800"
                      >
                        <div>
                          <p className="font-semibold text-navy-900 dark:text-white">
                            {emp.full_name}{" "}
                            <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[11px] uppercase dark:bg-navy-800">
                              {emp.role}
                            </span>
                          </p>
                          <p className="text-xs text-slate-500">{emp.email}</p>
                        </div>
                        {isOwner && emp.role !== "owner" && (
                          <button
                            type="button"
                            onClick={async () => {
                              await apiRequest(`/shops/${shopId}/employees/${emp.id}`, {
                                method: "DELETE",
                              });
                              loadTabSpecific();
                            }}
                            className="text-rose-500 hover:text-rose-700"
                          >
                            <Trash2 className="h-4 w-4" />
                          </button>
                        )}
                      </div>
                    ))}
                  </div>

                  {isOwner && (
                    <form
                      onSubmit={async (e) => {
                        e.preventDefault();
                        try {
                          await apiRequest(`/shops/${shopId}/employees`, {
                            method: "POST",
                            body: JSON.stringify({
                              full_name: empName,
                              email: empEmail,
                              password: empPwd,
                              role: empRole,
                            }),
                          });
                          setEmpName("");
                          setEmpEmail("");
                          setEmpPwd("");
                          flash("Staff account created.");
                          loadTabSpecific();
                        } catch (err) {
                          setError(err instanceof Error ? err.message : "Could not add staff.");
                        }
                      }}
                      className="space-y-3 border-t border-slate-200 pt-4 dark:border-slate-800"
                    >
                      <p className="text-xs font-bold uppercase text-slate-500">Add Staff Member</p>
                      <input
                        type="text"
                        required
                        placeholder="Full Name"
                        value={empName}
                        onChange={(e) => setEmpName(e.target.value)}
                        className="input-field py-2"
                      />
                      <input
                        type="email"
                        required
                        placeholder="Email Address"
                        value={empEmail}
                        onChange={(e) => setEmpEmail(e.target.value)}
                        className="input-field py-2"
                      />
                      <div className="grid grid-cols-2 gap-2">
                        <input
                          type="password"
                          required
                          minLength={8}
                          placeholder="Password (8+ chars)"
                          value={empPwd}
                          onChange={(e) => setEmpPwd(e.target.value)}
                          className="input-field py-2"
                        />
                        <select
                          value={empRole}
                          onChange={(e) => setEmpRole(e.target.value as "operator" | "manager")}
                          className="input-field py-2"
                        >
                          <option value="operator">Operator</option>
                          <option value="manager">Manager</option>
                        </select>
                      </div>
                      <button type="submit" className="btn-primary text-xs">
                        Create Employee Account
                      </button>
                    </form>
                  )}
                </>
              )}
            </div>
          </div>
        )}

        {/* TAB 5: SETTINGS & AUDIT LOGS */}
        {tab === "settings" && (
          <div className="space-y-6">
            {!isOwnerOrManager ? (
              <div className="card p-6 text-sm text-slate-500">
                Only Shop Owners and Managers can change pricing, retention policies, or inspect
                audit logs.
              </div>
            ) : (
              <>
                <div className="grid gap-6 lg:grid-cols-2">
                  <form onSubmit={handleSaveSettings} className="card space-y-4 p-6">
                    <h2 className="text-lg font-bold text-navy-900 dark:text-white">
                      Pricing &amp; Privacy Retention Policy
                    </h2>
                    <div className="grid grid-cols-2 gap-3">
                      <div>
                        <label className="label-text">B&amp;W Rate / Page</label>
                        <input
                          type="number"
                          step="0.50"
                          value={settingsBw}
                          onChange={(e) => setSettingsBw(e.target.value)}
                          className="input-field"
                        />
                      </div>
                      <div>
                        <label className="label-text">Colour Rate / Page</label>
                        <input
                          type="number"
                          step="0.50"
                          value={settingsColor}
                          onChange={(e) => setSettingsColor(e.target.value)}
                          className="input-field"
                        />
                      </div>
                    </div>
                    <div>
                      <label className="label-text">Auto-Delete Retention Window (Hours)</label>
                      <input
                        type="number"
                        min={1}
                        max={720}
                        value={settingsRetention}
                        onChange={(e) => setSettingsRetention(Number(e.target.value))}
                        className="input-field"
                      />
                    </div>
                    <label className="flex items-center gap-2 text-sm">
                      <input
                        type="checkbox"
                        checked={settingsDeleteAfterPrint}
                        onChange={(e) => setSettingsDeleteAfterPrint(e.target.checked)}
                      />
                      Immediately wipe documents after print completion
                    </label>
                    <div>
                      <label className="label-text">Customer Portal Instructions</label>
                      <textarea
                        rows={3}
                        value={settingsInstructions}
                        onChange={(e) => setSettingsInstructions(e.target.value)}
                        className="input-field"
                      />
                    </div>
                    <button type="submit" className="btn-primary">
                      Save Settings
                    </button>
                  </form>

                  {/* Volume Pricing Rules */}
                  <div className="card space-y-4 p-6">
                    <h2 className="text-lg font-bold text-navy-900 dark:text-white">
                      Custom Pricing Rules ({pricingRules.length})
                    </h2>
                    <div className="space-y-2">
                      {pricingRules.map((r) => (
                        <div
                          key={r.id}
                          className="flex items-center justify-between rounded-xl border border-slate-200 px-3 py-2 text-xs dark:border-slate-800"
                        >
                          <span>
                            <strong>{r.name}</strong> — {r.paper_size} {r.color_mode.toUpperCase()}{" "}
                            ({r.min_pages}+ pg) → ₹{r.price_per_page}/pg
                          </span>
                          <button
                            type="button"
                            onClick={async () => {
                              await apiRequest(`/shops/${shopId}/pricing-rules/${r.id}`, {
                                method: "DELETE",
                              });
                              loadTabSpecific();
                            }}
                            className="text-rose-500"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      ))}
                    </div>
                    <form
                      onSubmit={async (e) => {
                        e.preventDefault();
                        await apiRequest(`/shops/${shopId}/pricing-rules`, {
                          method: "POST",
                          body: JSON.stringify({
                            name: ruleName,
                            paper_size: "A4",
                            color_mode: ruleColor,
                            sides: "single",
                            min_pages: ruleMinPages,
                            price_per_page: rulePrice,
                          }),
                        });
                        setRuleName("");
                        flash("Volume pricing rule created.");
                        loadTabSpecific();
                      }}
                      className="space-y-2.5 border-t border-slate-200 pt-4 dark:border-slate-800"
                    >
                      <input
                        type="text"
                        required
                        placeholder="Rule name (e.g. Bulk Thesis B&W)"
                        value={ruleName}
                        onChange={(e) => setRuleName(e.target.value)}
                        className="input-field py-2"
                      />
                      <div className="grid grid-cols-3 gap-2">
                        <select
                          value={ruleColor}
                          onChange={(e) => setRuleColor(e.target.value as "bw" | "color")}
                          className="input-field py-2"
                        >
                          <option value="bw">B&amp;W</option>
                          <option value="color">Colour</option>
                        </select>
                        <input
                          type="number"
                          min={1}
                          value={ruleMinPages}
                          onChange={(e) => setRuleMinPages(Number(e.target.value))}
                          placeholder="Min pages"
                          className="input-field py-2"
                        />
                        <input
                          type="number"
                          step="0.25"
                          value={rulePrice}
                          onChange={(e) => setRulePrice(e.target.value)}
                          placeholder="Price/pg"
                          className="input-field py-2"
                        />
                      </div>
                      <button type="submit" className="btn-secondary text-xs">
                        Add Pricing Rule
                      </button>
                    </form>
                  </div>
                </div>

                {/* Audit Logs */}
                <div className="card p-6">
                  <div className="flex items-center gap-2">
                    <Shield className="h-5 w-5 text-brand-600" />
                    <h2 className="text-lg font-bold text-navy-900 dark:text-white">
                      Security Audit Logs
                    </h2>
                  </div>
                  <div className="mt-4 overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead>
                        <tr className="border-b border-slate-200 text-slate-500 dark:border-slate-800">
                          <th className="py-2 pr-4">Timestamp</th>
                          <th className="py-2 pr-4">Action</th>
                          <th className="py-2 pr-4">Actor</th>
                          <th className="py-2">Resource</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                        {auditLogs.map((log) => (
                          <tr key={log.id}>
                            <td className="py-2 pr-4 font-mono">
                              {new Date(log.created_at).toLocaleString()}
                            </td>
                            <td className="py-2 pr-4 font-semibold">{log.action}</td>
                            <td className="py-2 pr-4">{log.actor_type}</td>
                            <td className="py-2">{log.resource_type}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              </>
            )}
          </div>
        )}
      </main>

      {/* Reject Reason Modal */}
      {rejectTarget && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-navy-950/60 p-4">
          <form onSubmit={handleRejectConfirm} className="card w-full max-w-md space-y-4 p-6">
            <h3 className="text-lg font-bold text-navy-900 dark:text-white">
              Reject Request {rejectTarget.queue_number}
            </h3>
            <div>
              <label className="label-text">Reason shown to customer *</label>
              <textarea
                required
                minLength={2}
                rows={3}
                value={rejectReason}
                onChange={(e) => setRejectReason(e.target.value)}
                className="input-field"
              />
            </div>
            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => setRejectTarget(null)} className="btn-secondary">
                Cancel
              </button>
              <button type="submit" className="btn-danger">
                Confirm Rejection
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
};
