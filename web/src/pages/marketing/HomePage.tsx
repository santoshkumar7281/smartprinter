import React from "react";
import { Link } from "react-router-dom";
import {
  ArrowRight,
  BarChart3,
  BellRing,
  CheckCircle2,
  ListOrdered,
  Printer,
  QrCode,
  ShieldCheck,
} from "lucide-react";
import { InteractiveProductPreview } from "../../components/InteractiveProductPreview";
import { MarketingLayout } from "../../components/MarketingLayout";

const CAPABILITIES = [
  {
    icon: QrCode,
    title: "QR-Based Printing",
    description:
      "Every shop gets a unique counter QR code and print-ready A4 poster. Customers scan with their phone camera and upload PDF, DOCX, JPG, or PNG files directly — no WhatsApp numbers exchanged.",
  },
  {
    icon: ListOrdered,
    title: "Smart Queue Management",
    description:
      "Automatic FIFO queue numbers (SP-2026-00001), concurrent multi-customer protection, and operator job locking prevent duplicate prints even during peak exam rush hours.",
  },
  {
    icon: BellRing,
    title: "Real-Time Notifications",
    description:
      "WebSocket push notifications deliver incoming jobs straight to the shop owner's Windows desktop app with optional audio alerts, document summary, copies, and price.",
  },
  {
    icon: ShieldCheck,
    title: "Secure Document Handling",
    description:
      "Magic-byte file validation, AES encryption at rest, zero public file URLs, strict multi-shop tenant isolation, and configurable auto-deletion after printing.",
  },
  {
    icon: Printer,
    title: "Native Windows Printer Integration",
    description:
      "Discovers USB and network printers via Windows drivers, checks driver capabilities for colour/duplex/paper size, submits real GDI print jobs, and tracks actual spooler status.",
  },
  {
    icon: BarChart3,
    title: "Business Analytics & Billing",
    description:
      "Automated per-page pricing for B&W, colour, duplex, and A3 jobs with daily, weekly, and monthly revenue dashboards plus one-click CSV and PDF exports.",
  },
];

const WORKFLOW_STEPS = [
  {
    step: "01",
    title: "Customer Scans Shop QR",
    text: "Walk-in customers point their mobile camera at your counter poster and open your shop's dedicated web page instantly — zero app downloads or sign-up required.",
  },
  {
    step: "02",
    title: "Upload & Configure Preferences",
    text: "Customers upload one or multiple documents, choose copies, B&W or colour, single or double-sided, paper size, and custom page ranges with instant transparent pricing.",
  },
  {
    step: "03",
    title: "Approve & Print on Windows PC",
    text: "Your Windows desktop app receives the request instantly with a queue number. Preview securely, verify settings against your printer's capabilities, and click Approve & Print.",
  },
  {
    step: "04",
    title: "Track, Collect & Auto-Purge",
    text: "Customers track live status on their phone using a secure unguessable token. Once printed, billing updates automatically and documents are wiped per your retention policy.",
  },
];

export const HomePage: React.FC = () => {
  return (
    <MarketingLayout>
      {/* Hero */}
      <section className="relative overflow-hidden border-b border-slate-200/80 bg-gradient-to-b from-slate-50 via-white to-white dark:border-slate-800 dark:from-navy-900 dark:via-navy-950 dark:to-navy-950">
        <div className="mx-auto max-w-7xl px-4 pb-16 pt-14 sm:px-6 lg:px-8 lg:pb-24 lg:pt-20">
          <div className="mx-auto max-w-3xl text-center">
            <span className="inline-flex items-center gap-2 rounded-full border border-brand-200 bg-brand-50 px-3.5 py-1 text-xs font-semibold text-brand-700 dark:border-brand-800/60 dark:bg-brand-800/20 dark:text-brand-300">
              Built for Xerox Shops, Photocopy Centres &amp; Campus Print Desks
            </span>
            <h1 className="mt-6 text-4xl font-extrabold tracking-tight text-navy-900 dark:text-white sm:text-5xl lg:text-6xl">
              Printing Made Smarter. Queues Made Simpler.
            </h1>
            <p className="mt-6 text-lg leading-relaxed text-slate-600 dark:text-slate-300">
              Accept printing requests through a simple QR code. Manage documents, control
              printing, and serve customers faster — without WhatsApp confusion.
            </p>
            <div className="mt-8 flex flex-wrap items-center justify-center gap-3.5">
              <Link to="/register" className="btn-primary px-6 py-3 text-base">
                Start Your Shop
                <ArrowRight className="h-4 w-4" />
              </Link>
              <Link to="/features" className="btn-secondary px-6 py-3 text-base">
                Explore Features
              </Link>
            </div>
            <div className="mt-8 flex flex-wrap items-center justify-center gap-x-6 gap-y-2 text-xs font-medium text-slate-500 dark:text-slate-400">
              <span className="inline-flex items-center gap-1.5">
                <CheckCircle2 className="h-4 w-4 text-emerald-600" /> Windows 10 &amp; 11 Desktop App
              </span>
              <span className="inline-flex items-center gap-1.5">
                <CheckCircle2 className="h-4 w-4 text-emerald-600" /> Works with USB &amp; Network Printers
              </span>
              <span className="inline-flex items-center gap-1.5">
                <CheckCircle2 className="h-4 w-4 text-emerald-600" /> Automatic Document Deletion
              </span>
            </div>
          </div>

          <div className="mx-auto mt-14 max-w-5xl">
            <InteractiveProductPreview />
          </div>
        </div>
      </section>

      {/* Core Capabilities */}
      <section className="py-20">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
          <div className="mx-auto max-w-2xl text-center">
            <h2 className="text-3xl font-extrabold tracking-tight text-navy-900 dark:text-white sm:text-4xl">
              Everything a Modern Printing Counter Needs
            </h2>
            <p className="mt-4 text-base text-slate-600 dark:text-slate-300">
              Replace messy chat threads, misplaced USB drives, and manual page counting with one
              integrated workflow engineered for real print shops.
            </p>
          </div>

          <div className="mt-14 grid gap-6 md:grid-cols-2 lg:grid-cols-3">
            {CAPABILITIES.map((cap) => {
              const Icon = cap.icon;
              return (
                <div key={cap.title} className="card p-6 transition hover:border-brand-300 dark:hover:border-brand-700">
                  <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-brand-50 text-brand-600 dark:bg-brand-800/30 dark:text-brand-400">
                    <Icon className="h-5 w-5" />
                  </div>
                  <h3 className="mt-4 text-lg font-bold text-navy-900 dark:text-white">
                    {cap.title}
                  </h3>
                  <p className="mt-2 text-sm leading-relaxed text-slate-600 dark:text-slate-300">
                    {cap.description}
                  </p>
                </div>
              );
            })}
          </div>
        </div>
      </section>

      {/* Real Workflow */}
      <section className="border-y border-slate-200 bg-slate-50/70 py-20 dark:border-slate-800 dark:bg-navy-900/50">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
          <div className="flex flex-col justify-between gap-4 md:flex-row md:items-end">
            <div className="max-w-2xl">
              <h2 className="text-3xl font-extrabold tracking-tight text-navy-900 dark:text-white">
                From Counter QR Scan to Printed Pages in Under a Minute
              </h2>
              <p className="mt-3 text-base text-slate-600 dark:text-slate-300">
                Built around how xerox and photocopy counters actually operate — keeping full
                approval control in the shop operator&rsquo;s hands.
              </p>
            </div>
            <Link to="/how-it-works" className="btn-secondary shrink-0">
              See Full Setup Guide <ArrowRight className="h-4 w-4" />
            </Link>
          </div>

          <div className="mt-12 grid gap-6 md:grid-cols-2 lg:grid-cols-4">
            {WORKFLOW_STEPS.map((item) => (
              <div key={item.step} className="card p-6">
                <span className="text-xs font-extrabold tracking-widest text-brand-600 dark:text-brand-400">
                  STEP {item.step}
                </span>
                <h3 className="mt-2 text-base font-bold text-navy-900 dark:text-white">
                  {item.title}
                </h3>
                <p className="mt-2 text-sm leading-relaxed text-slate-600 dark:text-slate-300">
                  {item.text}
                </p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Bottom CTA */}
      <section className="py-20">
        <div className="mx-auto max-w-5xl px-4 sm:px-6 lg:px-8">
          <div className="rounded-3xl bg-navy-900 px-8 py-14 text-center text-white shadow-xl dark:border dark:border-slate-800 dark:bg-navy-900 sm:px-14">
            <h2 className="text-3xl font-extrabold tracking-tight sm:text-4xl">
              Ready to Retire WhatsApp Printing at Your Shop?
            </h2>
            <p className="mx-auto mt-4 max-w-2xl text-base text-slate-300">
              Register your shop, configure your Windows printers, print your counter QR poster,
              and start accepting organized printing queues today.
            </p>
            <div className="mt-8 flex flex-wrap items-center justify-center gap-3.5">
              <Link to="/register" className="btn-primary px-7 py-3 text-base">
                Start Your Shop Now <ArrowRight className="h-4 w-4" />
              </Link>
              <Link
                to="/contact"
                className="inline-flex items-center justify-center rounded-xl border border-slate-700 bg-navy-800 px-6 py-3 text-base font-semibold text-white transition hover:bg-navy-700"
              >
                Talk to Our Team
              </Link>
            </div>
          </div>
        </div>
      </section>
    </MarketingLayout>
  );
};
