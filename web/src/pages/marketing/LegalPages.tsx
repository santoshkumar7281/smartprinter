import React from "react";
import { MarketingLayout } from "../../components/MarketingLayout";

export const PrivacyPolicyPage: React.FC = () => {
  return (
    <MarketingLayout>
      <div className="mx-auto max-w-4xl px-4 py-16 sm:px-6 lg:px-8">
        <h1 className="text-3xl font-extrabold tracking-tight text-navy-900 dark:text-white">
          Privacy Policy
        </h1>
        <p className="mt-2 text-sm text-slate-500">Effective Date: January 1, 2026</p>

        <div className="mt-8 space-y-6 text-sm leading-relaxed text-slate-700 dark:text-slate-300">
          <section>
            <h2 className="text-lg font-bold text-navy-900 dark:text-white">
              1. Document Confidentiality &amp; Zero Public URLs
            </h2>
            <p className="mt-2">
              SmartPrinter encrypts all customer-uploaded documents at rest using authenticated
              symmetric encryption and stores them strictly outside any publicly served folder.
              Documents can only be accessed by authenticated, active staff members belonging to the
              exact shop that received the request. Platform administrators do not have default
              access to customer files.
            </p>
          </section>

          <section>
            <h2 className="text-lg font-bold text-navy-900 dark:text-white">
              2. Mandatory Document Retention &amp; Automatic Deletion
            </h2>
            <p className="mt-2">
              Customer documents are never retained indefinitely. Each shop configures a bounded
              retention policy (default 24 hours, or immediate erasure upon print completion via
              &ldquo;Delete After Print&rdquo;). An automated background sweeper overwrites and
              permanently deletes expired document files and records the deletion in the shop audit
              log.
            </p>
          </section>

          <section>
            <h2 className="text-lg font-bold text-navy-900 dark:text-white">
              3. Data We Collect
            </h2>
            <p className="mt-2">
              For shop accounts, we store business contact details, shop address, configured printer
              metadata, pricing settings, and staff accounts. For walk-in customers, no account is
              required; only the uploaded document, print options, optional name/note, and a
              randomly generated tracking token are processed to fulfill the print request.
            </p>
          </section>

          <section>
            <h2 className="text-lg font-bold text-navy-900 dark:text-white">
              4. Security Controls &amp; Audit Logging
            </h2>
            <p className="mt-2">
              Passwords are hashed with Argon2id, sessions use short-lived JWT access tokens with
              revocation support, uploads undergo file-signature validation and optional ClamAV
              malware scanning, and all document downloads, approvals, and deletions are recorded in
              audit logs.
            </p>
          </section>
        </div>
      </div>
    </MarketingLayout>
  );
};

export const TermsPage: React.FC = () => {
  return (
    <MarketingLayout>
      <div className="mx-auto max-w-4xl px-4 py-16 sm:px-6 lg:px-8">
        <h1 className="text-3xl font-extrabold tracking-tight text-navy-900 dark:text-white">
          Terms &amp; Conditions
        </h1>
        <p className="mt-2 text-sm text-slate-500">Effective Date: January 1, 2026</p>

        <div className="mt-8 space-y-6 text-sm leading-relaxed text-slate-700 dark:text-slate-300">
          <section>
            <h2 className="text-lg font-bold text-navy-900 dark:text-white">
              1. Service Scope
            </h2>
            <p className="mt-2">
              SmartPrinter provides cloud queue orchestration, customer QR upload portals, and a
              Windows 10/11 desktop printing application for commercial printing shops and
              institutional print centres. Shop owners remain solely responsible for maintaining
              their physical printers, drivers, paper, toner, and counter pricing.
            </p>
          </section>

          <section>
            <h2 className="text-lg font-bold text-navy-900 dark:text-white">
              2. Acceptable Use &amp; File Safety
            </h2>
            <p className="mt-2">
              Uploading malicious software, spoofed file formats, unlawful content, or attempting to
              bypass tenant isolation or rate limits is strictly prohibited and may result in
              immediate suspension of shop or user access.
            </p>
          </section>

          <section>
            <h2 className="text-lg font-bold text-navy-900 dark:text-white">
              3. Pricing &amp; Billing Accuracy
            </h2>
            <p className="mt-2">
              Estimated prices shown to customers are computed from the shop&rsquo;s configured
              per-page rules and detected page counts. Final settlement occurs directly between the
              customer and the printing shop at pickup unless the shop explicitly configures a third
              party payment workflow.
            </p>
          </section>

          <section>
            <h2 className="text-lg font-bold text-navy-900 dark:text-white">
              4. Windows Compatibility &amp; Updates
            </h2>
            <p className="mt-2">
              The desktop application is officially verified for Windows 10 and Windows 11 (64-bit).
              Legacy operating systems (Windows 7/8) are unsupported unless explicitly certified in a
              dedicated enterprise agreement.
            </p>
          </section>
        </div>
      </div>
    </MarketingLayout>
  );
};
