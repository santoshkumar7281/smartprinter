import React, { useCallback, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  Activity,
  Building2,
  LifeBuoy,
  LogOut,
  Package,
  Printer,
  RefreshCw,
  ShieldAlert,
} from "lucide-react";
import { apiRequest } from "../../api/client";
import { StatusBadge } from "../../components/StatusBadge";
import { useAuth } from "../../context/AuthContext";
import type {
  AdminShopSummary,
  PlatformHealth,
  SubscriptionPlanItem,
  SupportTicketItem,
} from "../../types/api";

type AdminTab = "shops" | "plans" | "support";

export const AdminDashboardPage: React.FC = () => {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  const [tab, setTab] = useState<AdminTab>("shops");
  const [health, setHealth] = useState<PlatformHealth | null>(null);
  const [shops, setShops] = useState<AdminShopSummary[]>([]);
  const [plans, setPlans] = useState<SubscriptionPlanItem[]>([]);
  const [tickets, setTickets] = useState<SupportTicketItem[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [planCode, setPlanCode] = useState("");
  const [planName, setPlanName] = useState("");
  const [planPrice, setPlanPrice] = useState("999.00");
  const [planPrinters, setPlanPrinters] = useState(4);

  const loadAll = useCallback(async () => {
    try {
      const [h, s, p, t] = await Promise.all([
        apiRequest<PlatformHealth>("/admin/health"),
        apiRequest<AdminShopSummary[]>("/admin/shops"),
        apiRequest<SubscriptionPlanItem[]>("/admin/plans"),
        apiRequest<SupportTicketItem[]>("/admin/support"),
      ]);
      setHealth(h);
      setShops(s);
      setPlans(p);
      setTickets(t);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load admin console.");
    }
  }, []);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const toggleShopStatus = async (shop: AdminShopSummary) => {
    const nextStatus = shop.status === "suspended" ? "active" : "suspended";
    try {
      await apiRequest(`/admin/shops/${shop.id}`, {
        method: "PATCH",
        body: JSON.stringify({ status: nextStatus, is_active: nextStatus === "active" }),
      });
      setNotice(`Shop "${shop.name}" set to ${nextStatus}.`);
      loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update shop.");
    }
  };

  const updateTicketStatus = async (ticket: SupportTicketItem, status: string) => {
    try {
      await apiRequest(`/admin/support/${ticket.id}`, {
        method: "PATCH",
        body: JSON.stringify({ status }),
      });
      setNotice(`Support ticket marked ${status}.`);
      loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update support ticket.");
    }
  };

  return (
    <div className="min-h-screen bg-slate-50 dark:bg-navy-950">
      <header className="border-b border-slate-200 bg-navy-900 text-white dark:border-slate-800">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-4 sm:px-6 lg:px-8">
          <div className="flex items-center gap-3">
            <Link to="/" className="flex h-9 w-9 items-center justify-center rounded-xl bg-brand-600 text-white">
              <Printer className="h-5 w-5" />
            </Link>
            <div>
              <h1 className="text-sm font-extrabold">SmartPrinter Platform Administration</h1>
              <p className="text-xs text-slate-400">{user?.email}</p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={loadAll}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-navy-800 px-3 py-1.5 text-xs font-semibold hover:bg-navy-700"
            >
              <RefreshCw className="h-3.5 w-3.5" /> Refresh
            </button>
            <button
              type="button"
              onClick={async () => {
                await logout();
                navigate("/login");
              }}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-navy-800 px-3 py-1.5 text-xs font-semibold hover:bg-navy-700"
            >
              <LogOut className="h-3.5 w-3.5" /> Sign Out
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl space-y-6 px-4 py-6 sm:px-6 lg:px-8">
        <div className="flex items-center gap-2.5 rounded-xl border border-brand-200 bg-brand-50 px-4 py-3 text-xs text-slate-700 dark:border-brand-800/50 dark:bg-navy-900 dark:text-slate-300">
          <ShieldAlert className="h-4 w-4 shrink-0 text-brand-600" />
          <strong>Tenant Privacy Enforcement:</strong> Platform administrators monitor health,
          subscriptions, and support tickets only. Customer documents are strictly inaccessible from
          the administration console.
        </div>

        {notice && (
          <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
            {notice}
          </div>
        )}
        {error && (
          <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
            {error}
          </div>
        )}

        {/* Platform Health KPIs */}
        {health && (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
            <div className="card p-4">
              <p className="text-xs font-semibold uppercase text-slate-500">System Health</p>
              <p className="mt-1 flex items-center gap-2 text-lg font-extrabold text-emerald-600">
                <Activity className="h-5 w-5" /> {health.status.toUpperCase()}
              </p>
              <p className="text-[11px] text-slate-500">
                DB: {health.database_ok ? "OK" : "ERR"} • Storage: {health.storage_ok ? "OK" : "ERR"}
              </p>
            </div>
            <div className="card p-4">
              <p className="text-xs font-semibold uppercase text-slate-500">Registered Shops</p>
              <p className="mt-1 text-2xl font-extrabold">{health.total_shops}</p>
              <p className="text-[11px] text-slate-500">
                {health.active_shops} active • {health.suspended_shops} suspended
              </p>
            </div>
            <div className="card p-4">
              <p className="text-xs font-semibold uppercase text-slate-500">Print Requests</p>
              <p className="mt-1 text-2xl font-extrabold">{health.total_requests}</p>
              <p className="text-[11px] text-slate-500">{health.requests_last_24h} in last 24h</p>
            </div>
            <div className="card p-4">
              <p className="text-xs font-semibold uppercase text-slate-500">Active WebSockets</p>
              <p className="mt-1 text-2xl font-extrabold">
                {health.active_ws_shop_connections + health.active_ws_customer_connections}
              </p>
              <p className="text-[11px] text-slate-500">
                {health.active_ws_shop_connections} shops • {health.active_ws_customer_connections} trackers
              </p>
            </div>
            <div className="card p-4">
              <p className="text-xs font-semibold uppercase text-slate-500">Open Support</p>
              <p className="mt-1 text-2xl font-extrabold">{health.open_support_requests}</p>
              <p className="text-[11px] text-slate-500">{health.total_users} platform users</p>
            </div>
          </div>
        )}

        {/* Admin Tabs */}
        <div className="flex gap-2">
          {(
            [
              { id: "shops", label: `Shops (${shops.length})`, icon: Building2 },
              { id: "plans", label: `Plans (${plans.length})`, icon: Package },
              { id: "support", label: `Support (${tickets.length})`, icon: LifeBuoy },
            ] as const
          ).map((t) => {
            const Icon = t.icon;
            return (
              <button
                key={t.id}
                type="button"
                onClick={() => setTab(t.id)}
                className={`inline-flex items-center gap-2 rounded-xl px-4 py-2 text-sm font-semibold ${
                  tab === t.id
                    ? "bg-navy-900 text-white dark:bg-brand-600"
                    : "border border-slate-200 bg-white text-slate-700 dark:border-slate-800 dark:bg-navy-900 dark:text-slate-300"
                }`}
              >
                <Icon className="h-4 w-4" /> {t.label}
              </button>
            );
          })}
        </div>

        {/* Shops Table */}
        {tab === "shops" && (
          <div className="card overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50 text-xs uppercase text-slate-500 dark:border-slate-800 dark:bg-navy-800">
                  <th className="px-4 py-3">Shop</th>
                  <th className="px-4 py-3">Location</th>
                  <th className="px-4 py-3">Plan / Sub</th>
                  <th className="px-4 py-3">Usage</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
                {shops.map((s) => (
                  <tr key={s.id}>
                    <td className="px-4 py-3">
                      <p className="font-bold text-navy-900 dark:text-white">{s.name}</p>
                      <p className="text-xs text-slate-500">
                        {s.owner_name} • {s.business_email}
                      </p>
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-600 dark:text-slate-300">
                      {s.city}, {s.state}
                    </td>
                    <td className="px-4 py-3 text-xs">
                      <span className="font-semibold">{s.subscription_plan_name || "Default"}</span>{" "}
                      ({s.subscription_status})
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-600 dark:text-slate-300">
                      {s.total_requests} requests • {s.total_printers} printers
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge status={s.status} />
                    </td>
                    <td className="px-4 py-3 text-right">
                      <button
                        type="button"
                        onClick={() => toggleShopStatus(s)}
                        className={s.status === "suspended" ? "btn-primary px-3 py-1.5 text-xs" : "btn-danger px-3 py-1.5 text-xs"}
                      >
                        {s.status === "suspended" ? "Activate" : "Suspend"}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {/* Plans Tab */}
        {tab === "plans" && (
          <div className="grid gap-6 lg:grid-cols-3">
            <div className="space-y-3 lg:col-span-2">
              {plans.map((p) => (
                <div key={p.id} className="card flex items-center justify-between p-5">
                  <div>
                    <h3 className="font-bold text-navy-900 dark:text-white">
                      {p.name} <span className="font-mono text-xs text-slate-500">({p.code})</span>
                    </h3>
                    <p className="text-xs text-slate-500">{p.description}</p>
                    <p className="mt-1 text-xs text-slate-600 dark:text-slate-300">
                      Up to {p.max_printers} printers • {p.max_employees} staff •{" "}
                      {p.max_monthly_requests.toLocaleString("en-IN")} req/mo
                    </p>
                  </div>
                  <span className="text-lg font-extrabold text-brand-600">
                    ₹{p.monthly_price_inr}/mo
                  </span>
                </div>
              ))}
            </div>
            <form
              onSubmit={async (e) => {
                e.preventDefault();
                try {
                  await apiRequest("/admin/plans", {
                    method: "POST",
                    body: JSON.stringify({
                      code: planCode,
                      name: planName,
                      description: "Custom commercial printing plan",
                      monthly_price_inr: planPrice,
                      max_printers: planPrinters,
                      max_employees: 10,
                      max_monthly_requests: 20000,
                      features_json: ["QR Counter Portal", "Windows Desktop App", "Analytics Export"],
                    }),
                  });
                  setPlanCode("");
                  setPlanName("");
                  setNotice("Subscription plan created.");
                  loadAll();
                } catch (err) {
                  setError(err instanceof Error ? err.message : "Could not create plan.");
                }
              }}
              className="card space-y-3 p-5"
            >
              <h3 className="font-bold text-navy-900 dark:text-white">Add Subscription Plan</h3>
              <input
                type="text"
                required
                placeholder="Code (e.g. pro)"
                value={planCode}
                onChange={(e) => setPlanCode(e.target.value)}
                className="input-field py-2"
              />
              <input
                type="text"
                required
                placeholder="Plan Name"
                value={planName}
                onChange={(e) => setPlanName(e.target.value)}
                className="input-field py-2"
              />
              <input
                type="number"
                step="1"
                value={planPrice}
                onChange={(e) => setPlanPrice(e.target.value)}
                placeholder="Monthly Price (INR)"
                className="input-field py-2"
              />
              <input
                type="number"
                min={1}
                value={planPrinters}
                onChange={(e) => setPlanPrinters(Number(e.target.value))}
                placeholder="Max Printers"
                className="input-field py-2"
              />
              <button type="submit" className="btn-primary w-full text-xs">
                Create Plan
              </button>
            </form>
          </div>
        )}

        {/* Support Requests */}
        {tab === "support" && (
          <div className="space-y-3">
            {tickets.length === 0 ? (
              <div className="card p-8 text-center text-sm text-slate-500">
                No support requests submitted yet.
              </div>
            ) : (
              tickets.map((t) => (
                <div key={t.id} className="card flex flex-col justify-between gap-4 p-5 sm:flex-row sm:items-center">
                  <div>
                    <div className="flex items-center gap-2">
                      <h3 className="font-bold text-navy-900 dark:text-white">{t.subject}</h3>
                      <StatusBadge status={t.status} />
                    </div>
                    <p className="mt-1 text-xs text-slate-500">
                      From {t.name} ({t.email}) • {new Date(t.created_at).toLocaleString()}
                    </p>
                    <p className="mt-2 text-sm text-slate-700 dark:text-slate-300">{t.message}</p>
                  </div>
                  <div className="flex shrink-0 gap-2">
                    <button
                      type="button"
                      onClick={() => updateTicketStatus(t, "in_progress")}
                      className="btn-secondary px-3 py-1.5 text-xs"
                    >
                      In Progress
                    </button>
                    <button
                      type="button"
                      onClick={() => updateTicketStatus(t, "resolved")}
                      className="btn-primary px-3 py-1.5 text-xs"
                    >
                      Resolve
                    </button>
                  </div>
                </div>
              ))
            )}
          </div>
        )}
      </main>
    </div>
  );
};
