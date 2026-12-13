import React from "react";
import { Link } from "react-router-dom";
import { Award, ShieldCheck, Wrench } from "lucide-react";
import { MarketingLayout } from "../../components/MarketingLayout";

export const AboutPage: React.FC = () => {
  return (
    <MarketingLayout>
      <section className="border-b border-slate-200 bg-slate-50/70 py-16 dark:border-slate-800 dark:bg-navy-900/60">
        <div className="mx-auto max-w-4xl px-4 text-center sm:px-6 lg:px-8">
          <h1 className="text-4xl font-extrabold tracking-tight text-navy-900 dark:text-white">
            Built to Modernize Local Print Counters
          </h1>
          <p className="mt-4 text-lg text-slate-600 dark:text-slate-300">
            Millions of everyday documents are still printed through awkward personal WhatsApp
            chats, cluttered Downloads folders, and manual calculators. SmartPrinter exists to fix
            that permanently.
          </p>
        </div>
      </section>

      <section className="py-16">
        <div className="mx-auto max-w-5xl space-y-12 px-4 sm:px-6 lg:px-8">
          <div className="grid gap-6 md:grid-cols-3">
            <div className="card p-6">
              <ShieldCheck className="h-7 w-7 text-brand-600" />
              <h2 className="mt-4 text-lg font-bold text-navy-900 dark:text-white">
                Privacy by Default
              </h2>
              <p className="mt-2 text-sm text-slate-600 dark:text-slate-300">
                ID cards, exam hall tickets, and legal contracts should never linger forever in a
                shop&rsquo;s chat history. SmartPrinter encrypts every upload and deletes files
                automatically per shop policy.
              </p>
            </div>
            <div className="card p-6">
              <Wrench className="h-7 w-7 text-brand-600" />
              <h2 className="mt-4 text-lg font-bold text-navy-900 dark:text-white">
                Real Hardware Engineering
              </h2>
              <p className="mt-2 text-sm text-slate-600 dark:text-slate-300">
                We integrate directly with Windows Print Spooler APIs and installed printer drivers
                instead of flimsy browser print popups, reporting honest job statuses and driver
                capabilities.
              </p>
            </div>
            <div className="card p-6">
              <Award className="h-7 w-7 text-brand-600" />
              <h2 className="mt-4 text-lg font-bold text-navy-900 dark:text-white">
                Zero Operator Friction
              </h2>
              <p className="mt-2 text-sm text-slate-600 dark:text-slate-300">
                Non-technical shop owners can manage 50+ students in line with large queue numbers,
                one-click document preview, instant approval, and clear daily earnings reports.
              </p>
            </div>
          </div>

          <div className="card p-8">
            <h2 className="text-2xl font-bold text-navy-900 dark:text-white">
              Our Reliability Commitment
            </h2>
            <p className="mt-3 text-sm leading-relaxed text-slate-600 dark:text-slate-300">
              Printing shops operate on tight margins and cannot afford dropped queues or frozen
              counters. SmartPrinter is engineered with database-backed FIFO queue locking,
              tenant-isolated storage, offline desktop queue caching, automatic WebSocket
              reconnection, and full Windows 10 &amp; Windows 11 installer packaging.
            </p>
            <div className="mt-6 flex flex-wrap gap-3">
              <Link to="/register" className="btn-primary">
                Register Your Shop
              </Link>
              <Link to="/contact" className="btn-secondary">
                Contact Our Engineering Team
              </Link>
            </div>
          </div>
        </div>
      </section>
    </MarketingLayout>
  );
};
