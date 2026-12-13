import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Check, Info } from "lucide-react";
import { apiRequest } from "../../api/client";
import { MarketingLayout } from "../../components/MarketingLayout";
import type { SubscriptionPlanItem } from "../../types/api";

const FALLBACK_PLANS: SubscriptionPlanItem[] = [
  {
    id: "starter",
    code: "starter",
    name: "Starter Shop",
    description: "Ideal for single-counter xerox and photocopy shops.",
    monthly_price_inr: "499.00",
    max_printers: 2,
    max_employees: 2,
    max_monthly_requests: 2500,
    features_json: [
      "Unique Shop QR Code & Printable Poster",
      "Windows Desktop App (10/11)",
      "Up to 2 Windows Printers",
      "Real-time WebSocket Queue",
      "Automatic Document Retention Purge",
    ],
    is_active: true,
  },
  {
    id: "growth",
    code: "growth",
    name: "Growth Centre",
    description: "Built for high-footfall printing shops and cyber cafes.",
    monthly_price_inr: "1299.00",
    max_printers: 6,
    max_employees: 8,
    max_monthly_requests: 15000,
    features_json: [
      "Everything in Starter",
      "Up to 6 USB & Network Printers",
      "Role-Based Staff Accounts (Owner/Manager/Operator)",
      "Custom Volume Pricing Rules",
      "CSV & PDF Billing Exports",
    ],
    is_active: true,
  },
  {
    id: "institution",
    code: "institution",
    name: "Campus & Enterprise",
    description: "Designed for colleges, universities, and multi-desk office print centres.",
    monthly_price_inr: "2999.00",
    max_printers: 25,
    max_employees: 30,
    max_monthly_requests: 100000,
    features_json: [
      "Everything in Growth",
      "Up to 25 Printers & Multi-Counter Queue Locking",
      "Dedicated Audit Logs & Custom Retention Policies",
      "ClamAV Malware Scanning Integration",
      "Priority Support & SLA",
    ],
    is_active: true,
  },
];

export const PricingPage: React.FC = () => {
  const [plans, setPlans] = useState<SubscriptionPlanItem[]>(FALLBACK_PLANS);

  useEffect(() => {
    apiRequest<SubscriptionPlanItem[]>("/public/plans", { auth: false })
      .then((data) => {
        if (data && data.length > 0) setPlans(data);
      })
      .catch(() => {
        // Keep default plan table if backend is offline
      });
  }, []);

  return (
    <MarketingLayout>
      <section className="border-b border-slate-200 bg-slate-50/70 py-16 dark:border-slate-800 dark:bg-navy-900/60">
        <div className="mx-auto max-w-4xl px-4 text-center sm:px-6 lg:px-8">
          <h1 className="text-4xl font-extrabold tracking-tight text-navy-900 dark:text-white">
            Simple, Transparent Pricing for Printing Shops
          </h1>
          <p className="mt-4 text-lg text-slate-600 dark:text-slate-300">
            Start with a free trial. No per-page commission and no paid third-party API keys
            required for core printing.
          </p>
        </div>
      </section>

      <section className="py-16">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
          <div className="grid gap-8 lg:grid-cols-3">
            {plans.map((plan) => {
              const highlighted = plan.code === "growth";
              return (
                <div
                  key={plan.id}
                  className={`card flex flex-col justify-between p-8 ${
                    highlighted
                      ? "border-2 border-brand-600 ring-4 ring-brand-500/10"
                      : ""
                  }`}
                >
                  <div>
                    <div className="flex items-center justify-between">
                      <h2 className="text-xl font-bold text-navy-900 dark:text-white">
                        {plan.name}
                      </h2>
                      {highlighted && (
                        <span className="rounded-full bg-brand-600 px-3 py-0.5 text-xs font-semibold text-white">
                          Most Popular
                        </span>
                      )}
                    </div>
                    <p className="mt-2 text-sm text-slate-600 dark:text-slate-300">
                      {plan.description}
                    </p>
                    <div className="mt-6 flex items-baseline gap-1">
                      <span className="text-4xl font-extrabold text-navy-900 dark:text-white">
                        ₹{Number(plan.monthly_price_inr).toLocaleString("en-IN")}
                      </span>
                      <span className="text-sm text-slate-500">/month</span>
                    </div>
                    <p className="mt-2 text-xs text-slate-500">
                      Up to {plan.max_printers} printers • {plan.max_employees} staff accounts •{" "}
                      {plan.max_monthly_requests.toLocaleString("en-IN")} requests/mo
                    </p>

                    <ul className="mt-6 space-y-3 border-t border-slate-100 pt-6 text-sm text-slate-700 dark:border-slate-800 dark:text-slate-300">
                      {plan.features_json.map((feat) => (
                        <li key={feat} className="flex items-start gap-2.5">
                          <Check className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
                          <span>{feat}</span>
                        </li>
                      ))}
                    </ul>
                  </div>

                  <div className="mt-8">
                    <Link
                      to="/register"
                      className={highlighted ? "btn-primary w-full" : "btn-secondary w-full"}
                    >
                      Start Free Trial
                    </Link>
                  </div>
                </div>
              );
            })}
          </div>

          <div className="mt-12 flex items-start gap-3 rounded-2xl border border-brand-200 bg-brand-50/70 p-5 text-sm text-slate-700 dark:border-brand-800/50 dark:bg-navy-900 dark:text-slate-300">
            <Info className="mt-0.5 h-5 w-5 shrink-0 text-brand-600" />
            <p>
              <strong>Zero Hidden Gateway Fees:</strong> SmartPrinter records cash, UPI, and card
              collections directly at your counter and never takes a cut from your customer prints.
              Online payment gateways remain strictly optional.
            </p>
          </div>
        </div>
      </section>
    </MarketingLayout>
  );
};
