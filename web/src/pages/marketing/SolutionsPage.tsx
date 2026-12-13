import React from "react";
import { Link } from "react-router-dom";
import { ArrowRight, Building2, GraduationCap, Laptop, Store } from "lucide-react";
import { MarketingLayout } from "../../components/MarketingLayout";

const SOLUTIONS = [
  {
    icon: Store,
    title: "Xerox & Photocopy Shops",
    subtitle: "Eliminate WhatsApp clutter & lost files at busy street counters",
    benefits: [
      "Stop saving unknown customer phone numbers just to receive PDFs.",
      "Auto-count pages across multi-file submissions and calculate exact bills upfront.",
      "Auto-delete sensitive Aadhaar, PAN, and banking documents immediately after printing.",
    ],
  },
  {
    icon: Laptop,
    title: "Cyber Cafes & Digital Print Centres",
    subtitle: "Manage colour lasers, heavy duplex machines, and multiple operators",
    benefits: [
      "Route B&W bulk jobs and A3 colour prints to dedicated installed Windows printers.",
      "Assign Manager and Operator accounts with separate permissions and audit logs.",
      "Prevent two operators from printing the same customer's job twice.",
    ],
  },
  {
    icon: GraduationCap,
    title: "Colleges & Educational Institutions",
    subtitle: "Handle 50+ simultaneous student assignment uploads without chaos",
    benefits: [
      "Concurrency-safe queue numbering (SP-YYYY-00001) keeps exam-week lines orderly.",
      "Students wait comfortably while watching live status updates on their phone.",
      "Volume discount pricing rules support student bulk rates automatically.",
    ],
  },
  {
    icon: Building2,
    title: "Office & Shared Print Centres",
    subtitle: "Auditable internal document handling with strict tenant isolation",
    benefits: [
      "Encrypted storage at rest and zero public document URLs protect internal reports.",
      "Complete audit logs record who previewed, printed, and purged every document.",
      "Export monthly CSV and PDF usage reports for departmental billing.",
    ],
  },
];

export const SolutionsPage: React.FC = () => {
  return (
    <MarketingLayout>
      <section className="border-b border-slate-200 bg-slate-50/70 py-16 dark:border-slate-800 dark:bg-navy-900/60">
        <div className="mx-auto max-w-4xl px-4 text-center sm:px-6 lg:px-8">
          <h1 className="text-4xl font-extrabold tracking-tight text-navy-900 dark:text-white">
            Tailored for Every Printing Environment
          </h1>
          <p className="mt-4 text-lg text-slate-600 dark:text-slate-300">
            Whether you run a neighborhood xerox shop or a multi-printer college print centre,
            SmartPrinter adapts to your printers, staff, and pricing.
          </p>
        </div>
      </section>

      <section className="py-16">
        <div className="mx-auto grid max-w-7xl gap-8 px-4 sm:px-6 md:grid-cols-2 lg:px-8">
          {SOLUTIONS.map((sol) => {
            const Icon = sol.icon;
            return (
              <div key={sol.title} className="card flex flex-col justify-between p-7">
                <div>
                  <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-brand-50 text-brand-600 dark:bg-brand-800/30 dark:text-brand-400">
                    <Icon className="h-6 w-6" />
                  </div>
                  <h2 className="mt-4 text-xl font-bold text-navy-900 dark:text-white">
                    {sol.title}
                  </h2>
                  <p className="mt-1 text-sm font-medium text-brand-600 dark:text-brand-400">
                    {sol.subtitle}
                  </p>
                  <ul className="mt-4 space-y-2 text-sm text-slate-600 dark:text-slate-300">
                    {sol.benefits.map((b) => (
                      <li key={b} className="flex gap-2">
                        <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-brand-600" />
                        <span>{b}</span>
                      </li>
                    ))}
                  </ul>
                </div>
                <div className="mt-6 border-t border-slate-100 pt-4 dark:border-slate-800">
                  <Link
                    to="/register"
                    className="inline-flex items-center gap-1.5 text-sm font-semibold text-brand-600 hover:text-brand-700 dark:text-brand-400"
                  >
                    Configure for your counter <ArrowRight className="h-4 w-4" />
                  </Link>
                </div>
              </div>
            );
          })}
        </div>
      </section>
    </MarketingLayout>
  );
};
