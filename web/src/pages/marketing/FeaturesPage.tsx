import React from "react";
import { Link } from "react-router-dom";
import {
  ArrowRight,
  BarChart3,
  Bell,
  Cpu,
  FileCheck2,
  Lock,
  Printer,
  QrCode,
  RefreshCw,
  Users,
} from "lucide-react";
import { MarketingLayout } from "../../components/MarketingLayout";

const FEATURE_GROUPS = [
  {
    icon: QrCode,
    category: "Customer Experience",
    title: "Zero-App Mobile QR Portal",
    points: [
      "Unique shop URL & high-resolution printable A4 counter QR poster (PNG & PDF).",
      "Multi-file uploads supporting PDF, DOCX, JPG, JPEG, and PNG.",
      "Per-document copies, B&W / Colour, Single / Duplex, Paper Size, Orientation & Custom Page Ranges.",
      "Real-time itemized cost estimate before submission and account-free status tracking via unguessable token.",
    ],
  },
  {
    icon: Printer,
    category: "Windows Desktop Core",
    title: "Real Windows Print Spooler Integration",
    points: [
      "Automatic discovery of installed USB & network Windows printers.",
      "Driver capability verification via Windows DeviceCapabilities — unsupported colour/duplex/paper settings are surfaced clearly, never silently ignored.",
      "High-DPI PDF, DOCX, and image printing directly to Windows GDI with real DEVMODE configuration.",
      "Honest Windows Spooler job tracking distinguishing Submitted, Processing, Completed, Failed, and Status Unknown.",
    ],
  },
  {
    icon: Cpu,
    category: "Queue Engine",
    title: "Concurrency-Safe Smart Queue",
    points: [
      "Atomic sequential queue numbering (SP-YYYY-00001) safe under simultaneous customer submissions.",
      "FIFO queue ordering with operator lock protection preventing duplicate prints across multiple staff.",
      "One-click failed job retry, cancellation support, and full audit history.",
      "Persistent local desktop SQLite cache preserves queued jobs across restarts or temporary internet drops.",
    ],
  },
  {
    icon: Lock,
    category: "Security & Privacy",
    title: "Enterprise-Grade Document Protection",
    points: [
      "Magic-byte signature verification blocks disguised executables and malformed archives.",
      "AES/Fernet encryption at rest with zero public file URLs — strictly authenticated downloads.",
      "Strict multi-shop tenant isolation; platform administrators cannot read customer documents.",
      "Configurable immediate deletion after successful printing or scheduled retention sweep (e.g., 1–24 hours).",
    ],
  },
  {
    icon: Users,
    category: "Team & Multi-Shop",
    title: "Role-Based Access Control",
    points: [
      "Owner, Manager, and Operator accounts with fine-grained permissions per shop.",
      "Operators focus on previewing, approving, and printing; only Owners/Managers adjust pricing or exports.",
      "Complete security audit trail logging logins, document downloads, approvals, rejections, and purges.",
    ],
  },
  {
    icon: BarChart3,
    category: "Revenue & Reporting",
    title: "Billing & Business Analytics",
    points: [
      "Configurable B&W, Colour, A3 multiplier, duplex discount, and bulk page-tier pricing rules.",
      "Daily, weekly, and monthly revenue dashboards plus B&W vs Colour page counts.",
      "Manual cash / UPI / card payment recording without forcing payment gateway fees.",
      "Instant CSV and formatted PDF report downloads for shop accounting.",
    ],
  },
];

export const FeaturesPage: React.FC = () => {
  return (
    <MarketingLayout>
      <section className="border-b border-slate-200 bg-slate-50/70 py-16 dark:border-slate-800 dark:bg-navy-900/60">
        <div className="mx-auto max-w-4xl px-4 text-center sm:px-6 lg:px-8">
          <h1 className="text-4xl font-extrabold tracking-tight text-navy-900 dark:text-white">
            Engineered for High-Volume Printing Operations
          </h1>
          <p className="mt-4 text-lg text-slate-600 dark:text-slate-300">
            Every feature in SmartPrinter connects real Windows printer hardware, real-time queues,
            and privacy-first document storage.
          </p>
        </div>
      </section>

      <section className="py-16">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
          <div className="grid gap-8 lg:grid-cols-2">
            {FEATURE_GROUPS.map((group) => {
              const Icon = group.icon;
              return (
                <div key={group.title} className="card p-7">
                  <div className="flex items-center gap-3">
                    <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-brand-50 text-brand-600 dark:bg-brand-800/30 dark:text-brand-400">
                      <Icon className="h-5 w-5" />
                    </span>
                    <div>
                      <p className="text-xs font-semibold uppercase tracking-wider text-brand-600 dark:text-brand-400">
                        {group.category}
                      </p>
                      <h2 className="text-xl font-bold text-navy-900 dark:text-white">
                        {group.title}
                      </h2>
                    </div>
                  </div>
                  <ul className="mt-5 space-y-2.5 text-sm text-slate-600 dark:text-slate-300">
                    {group.points.map((pt) => (
                      <li key={pt} className="flex items-start gap-2.5">
                        <FileCheck2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
                        <span>{pt}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              );
            })}
          </div>

          <div className="mt-14 grid gap-4 rounded-2xl border border-slate-200 bg-slate-50 p-6 dark:border-slate-800 dark:bg-navy-900 sm:grid-cols-3">
            <div className="flex items-start gap-3">
              <Bell className="mt-0.5 h-5 w-5 text-brand-600" />
              <div>
                <h3 className="text-sm font-bold text-navy-900 dark:text-white">
                  Instant Desktop Alerts
                </h3>
                <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
                  Native Windows system tray notifications and optional chime for every new request.
                </p>
              </div>
            </div>
            <div className="flex items-start gap-3">
              <RefreshCw className="mt-0.5 h-5 w-5 text-brand-600" />
              <div>
                <h3 className="text-sm font-bold text-navy-900 dark:text-white">
                  Offline Recovery
                </h3>
                <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
                  Automatic WebSocket reconnect and local queue cache keep your desk operational.
                </p>
              </div>
            </div>
            <div className="flex items-center justify-end">
              <Link to="/register" className="btn-primary w-full sm:w-auto">
                Start Your Shop <ArrowRight className="h-4 w-4" />
              </Link>
            </div>
          </div>
        </div>
      </section>
    </MarketingLayout>
  );
};
