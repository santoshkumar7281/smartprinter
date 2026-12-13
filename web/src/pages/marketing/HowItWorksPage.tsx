import React from "react";
import { Link } from "react-router-dom";
import { ArrowRight, CheckCircle2, Monitor, Smartphone } from "lucide-react";
import { MarketingLayout } from "../../components/MarketingLayout";

const SHOP_STEPS = [
  "Register your shop profile, address, and verify your business email.",
  "Install the SmartPrinter Windows 10/11 desktop app and sign in.",
  "Auto-detect connected USB & network printers and verify colour/duplex capabilities.",
  "Set B&W/colour per-page rates, supported paper sizes, and document retention policy.",
  "Download and print your shop's unique A4 QR Counter Poster.",
  "Receive live requests, preview securely, approve & print, and export daily billing.",
];

const CUSTOMER_STEPS = [
  "Scan the SmartPrinter QR poster displayed at the printing counter.",
  "See shop availability, pricing per page, and printing instructions immediately.",
  "Select one or more PDF, DOCX, JPG, or PNG files directly from phone storage.",
  "Choose copies, B&W or colour, duplex, paper size, and custom page ranges with instant price preview.",
  "Submit to receive a sequential queue number (e.g. SP-2026-00001) and live status link.",
  "Watch real-time progress (Waiting → Approved → Printing → Completed) and collect at the counter.",
];

export const HowItWorksPage: React.FC = () => {
  return (
    <MarketingLayout>
      <section className="border-b border-slate-200 bg-slate-50/70 py-16 dark:border-slate-800 dark:bg-navy-900/60">
        <div className="mx-auto max-w-4xl px-4 text-center sm:px-6 lg:px-8">
          <h1 className="text-4xl font-extrabold tracking-tight text-navy-900 dark:text-white">
            How SmartPrinter Works
          </h1>
          <p className="mt-4 text-lg text-slate-600 dark:text-slate-300">
            Designed so a non-technical shop operator can go live in under 10 minutes and customers
            can upload documents in 20 seconds.
          </p>
        </div>
      </section>

      <section className="py-16">
        <div className="mx-auto grid max-w-7xl gap-8 px-4 sm:px-6 lg:grid-cols-2 lg:px-8">
          <div className="card p-8">
            <div className="flex items-center gap-3">
              <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-navy-900 text-white dark:bg-brand-600">
                <Monitor className="h-5 w-5" />
              </span>
              <div>
                <p className="text-xs font-semibold uppercase tracking-wider text-brand-600">
                  For Shop Owners
                </p>
                <h2 className="text-2xl font-bold text-navy-900 dark:text-white">
                  6-Step Counter Setup
                </h2>
              </div>
            </div>
            <ol className="mt-6 space-y-4">
              {SHOP_STEPS.map((step, i) => (
                <li key={step} className="flex items-start gap-3">
                  <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-brand-600 text-xs font-bold text-white">
                    {i + 1}
                  </span>
                  <span className="text-sm leading-relaxed text-slate-700 dark:text-slate-300">
                    {step}
                  </span>
                </li>
              ))}
            </ol>
            <div className="mt-8">
              <Link to="/register" className="btn-primary w-full">
                Launch 6-Step Onboarding <ArrowRight className="h-4 w-4" />
              </Link>
            </div>
          </div>

          <div className="card p-8">
            <div className="flex items-center gap-3">
              <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-brand-600 text-white">
                <Smartphone className="h-5 w-5" />
              </span>
              <div>
                <p className="text-xs font-semibold uppercase tracking-wider text-brand-600">
                  For Walk-In Customers
                </p>
                <h2 className="text-2xl font-bold text-navy-900 dark:text-white">
                  Account-Free QR Upload
                </h2>
              </div>
            </div>
            <ul className="mt-6 space-y-4">
              {CUSTOMER_STEPS.map((step) => (
                <li key={step} className="flex items-start gap-3">
                  <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-emerald-600" />
                  <span className="text-sm leading-relaxed text-slate-700 dark:text-slate-300">
                    {step}
                  </span>
                </li>
              ))}
            </ul>
            <div className="mt-8">
              <Link to="/s/apex-xerox-pune" className="btn-secondary w-full">
                Try Live Demo QR Upload Page <ArrowRight className="h-4 w-4" />
              </Link>
            </div>
          </div>
        </div>
      </section>
    </MarketingLayout>
  );
};
