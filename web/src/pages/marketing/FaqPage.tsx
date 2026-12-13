import React, { useState } from "react";
import { ChevronDown } from "lucide-react";
import { MarketingLayout } from "../../components/MarketingLayout";

const FAQS = [
  {
    q: "Do customers need to install an app or create an account?",
    a: "No. Customers simply scan your shop's QR code using their phone camera, upload PDF, DOCX, JPG, or PNG files in their mobile browser, pick printing preferences, and receive a live tracking link with an unguessable token.",
  },
  {
    q: "Which Windows versions and printers are supported?",
    a: "SmartPrinter Desktop targets Windows 10 and Windows 11 (64-bit) and works with any USB or network printer that has an installed Windows printer driver (HP, Canon, Epson, Brother, Ricoh, Konica Minolta, Xerox, Kyocera, etc.). Windows 7 and 8 are not advertised as supported without dedicated compatibility testing.",
  },
  {
    q: "How are customer documents kept private and secure?",
    a: "Every uploaded file is validated via magic bytes, encrypted at rest using Fernet/AES encryption, and stored outside any public web directory. Files are never accessible via public URLs, shops are strictly tenant-isolated, and documents are automatically deleted either immediately after printing or once your configured retention period expires.",
  },
  {
    q: "What happens if my shop's internet connection drops briefly?",
    a: "The Windows desktop application clearly displays an Online/Offline status indicator, keeps already synced pending requests in a local SQLite cache so nothing is lost across restarts, and automatically reconnects its WebSocket channel and re-synchronizes once internet access returns.",
  },
  {
    q: "What if a customer selects colour or duplex on a monochrome / single-sided printer?",
    a: "SmartPrinter inspects the Windows printer driver's real capabilities (DeviceCapabilities) before submitting a job. It never silently ignores unsupported settings — instead, it flags capability warnings to the operator before printing so you can switch printers or confirm with the customer.",
  },
  {
    q: "Do I have to integrate an online payment gateway?",
    a: "No. By default SmartPrinter calculates exact estimated and final bills automatically while letting you collect cash, UPI, or card payments directly at the counter with zero gateway commissions.",
  },
];

export const FaqPage: React.FC = () => {
  const [openIdx, setOpenIdx] = useState<number | null>(0);

  return (
    <MarketingLayout>
      <section className="border-b border-slate-200 bg-slate-50/70 py-16 dark:border-slate-800 dark:bg-navy-900/60">
        <div className="mx-auto max-w-4xl px-4 text-center sm:px-6 lg:px-8">
          <h1 className="text-4xl font-extrabold tracking-tight text-navy-900 dark:text-white">
            Frequently Asked Questions
          </h1>
          <p className="mt-4 text-lg text-slate-600 dark:text-slate-300">
            Clear answers about printer compatibility, customer privacy, offline handling, and
            pricing.
          </p>
        </div>
      </section>

      <section className="py-16">
        <div className="mx-auto max-w-3xl space-y-3 px-4 sm:px-6 lg:px-8">
          {FAQS.map((item, idx) => {
            const isOpen = openIdx === idx;
            return (
              <div key={item.q} className="card overflow-hidden">
                <button
                  type="button"
                  onClick={() => setOpenIdx(isOpen ? null : idx)}
                  className="flex w-full items-center justify-between gap-4 px-6 py-4 text-left"
                >
                  <span className="text-base font-semibold text-navy-900 dark:text-white">
                    {item.q}
                  </span>
                  <ChevronDown
                    className={`h-5 w-5 shrink-0 text-slate-500 transition-transform ${
                      isOpen ? "rotate-180" : ""
                    }`}
                  />
                </button>
                {isOpen && (
                  <div className="border-t border-slate-100 px-6 pb-5 pt-3 text-sm leading-relaxed text-slate-600 dark:border-slate-800 dark:text-slate-300">
                    {item.a}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </section>
    </MarketingLayout>
  );
};
