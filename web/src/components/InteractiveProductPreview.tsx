import React, { useState } from "react";
import {
  Bell,
  CheckCircle2,
  FileText,
  Monitor,
  Printer,
  QrCode,
  Smartphone,
  XCircle,
} from "lucide-react";

type SimStage = "configure" | "waiting" | "printing" | "completed" | "rejected";

export const InteractiveProductPreview: React.FC = () => {
  const [copies, setCopies] = useState(2);
  const [colorMode, setColorMode] = useState<"bw" | "color">("bw");
  const [sides, setSides] = useState<"single" | "double">("double");
  const [stage, setStage] = useState<SimStage>("configure");

  const pages = 6;
  const unitRate = colorMode === "color" ? 10 : 2;
  const discount = sides === "double" ? 0.9 : 1;
  const totalPrice = (pages * copies * unitRate * discount).toFixed(2);

  return (
    <div className="card overflow-hidden border-slate-200/90 bg-slate-50/80 p-4 dark:border-slate-800 dark:bg-navy-900/80 sm:p-6">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 pb-3 dark:border-slate-800">
        <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-slate-600 dark:text-slate-300">
          <QrCode className="h-4 w-4 text-brand-600" />
          Interactive Workflow Preview
        </div>
        <div className="flex items-center gap-2 text-xs">
          <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-100 px-2.5 py-0.5 font-medium text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-300">
            <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
            WebSocket Live
          </span>
          <button
            type="button"
            onClick={() => setStage("configure")}
            className="rounded-lg border border-slate-200 bg-white px-2.5 py-1 font-medium text-slate-600 hover:bg-slate-100 dark:border-slate-700 dark:bg-navy-800 dark:text-slate-300"
          >
            Reset Demo
          </button>
        </div>
      </div>

      <div className="grid gap-5 lg:grid-cols-2">
        {/* Left: Customer Mobile View */}
        <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-700 dark:bg-navy-950">
          <div className="mb-3 flex items-center justify-between">
            <div className="flex items-center gap-2 text-xs font-semibold text-navy-900 dark:text-white">
              <Smartphone className="h-4 w-4 text-brand-600" />
              Customer Phone (No App Needed)
            </div>
            <span className="rounded-md bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-600 dark:bg-navy-800 dark:text-slate-300">
              /s/apex-xerox-pune
            </span>
          </div>

          <div className="rounded-xl border border-slate-100 bg-slate-50 p-3 dark:border-slate-800 dark:bg-navy-900">
            <div className="flex items-center gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-brand-100 text-brand-700 dark:bg-brand-800/40 dark:text-brand-300">
                <FileText className="h-5 w-5" />
              </div>
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm font-semibold text-navy-900 dark:text-white">
                  Semester_Project_Report.pdf
                </p>
                <p className="text-xs text-slate-500">{pages} pages • 1.8 MB • Verified PDF</p>
              </div>
            </div>

            {stage === "configure" ? (
              <div className="mt-3 space-y-3">
                <div className="grid grid-cols-3 gap-2">
                  <div>
                    <span className="block text-[11px] font-medium text-slate-500">Copies</span>
                    <div className="mt-1 flex items-center rounded-lg border border-slate-200 bg-white dark:border-slate-700 dark:bg-navy-800">
                      <button
                        type="button"
                        onClick={() => setCopies((c) => Math.max(1, c - 1))}
                        className="px-2 py-1 text-sm font-bold text-slate-600 dark:text-slate-200"
                      >
                        -
                      </button>
                      <span className="flex-1 text-center text-xs font-semibold">{copies}</span>
                      <button
                        type="button"
                        onClick={() => setCopies((c) => Math.min(20, c + 1))}
                        className="px-2 py-1 text-sm font-bold text-slate-600 dark:text-slate-200"
                      >
                        +
                      </button>
                    </div>
                  </div>
                  <div>
                    <span className="block text-[11px] font-medium text-slate-500">Colour</span>
                    <button
                      type="button"
                      onClick={() => setColorMode((m) => (m === "bw" ? "color" : "bw"))}
                      className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-xs font-semibold text-slate-800 dark:border-slate-700 dark:bg-navy-800 dark:text-slate-100"
                    >
                      {colorMode === "bw" ? "B&W (₹2)" : "Colour (₹10)"}
                    </button>
                  </div>
                  <div>
                    <span className="block text-[11px] font-medium text-slate-500">Sides</span>
                    <button
                      type="button"
                      onClick={() => setSides((s) => (s === "single" ? "double" : "single"))}
                      className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-xs font-semibold text-slate-800 dark:border-slate-700 dark:bg-navy-800 dark:text-slate-100"
                    >
                      {sides === "single" ? "Single" : "Duplex (-10%)"}
                    </button>
                  </div>
                </div>

                <div className="flex items-center justify-between rounded-lg bg-navy-900 px-3 py-2 text-white dark:bg-navy-800">
                  <span className="text-xs text-slate-300">
                    Estimated ({pages * copies} pages)
                  </span>
                  <span className="text-sm font-bold">₹{totalPrice}</span>
                </div>

                <button
                  type="button"
                  onClick={() => setStage("waiting")}
                  className="btn-primary w-full py-2 text-xs"
                >
                  Submit Print Request to Shop
                </button>
              </div>
            ) : (
              <div className="mt-3 space-y-2.5">
                <div className="flex items-center justify-between rounded-lg bg-brand-50 px-3 py-2 dark:bg-brand-800/20">
                  <div>
                    <p className="text-[11px] font-medium text-slate-500 dark:text-slate-400">
                      Queue Number
                    </p>
                    <p className="text-base font-extrabold tracking-tight text-brand-700 dark:text-brand-300">
                      SP-2026-00042
                    </p>
                  </div>
                  <span
                    className={`rounded-full px-2.5 py-1 text-xs font-semibold ${
                      stage === "completed"
                        ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-900/50 dark:text-emerald-300"
                        : stage === "rejected"
                        ? "bg-rose-100 text-rose-800 dark:bg-rose-900/50 dark:text-rose-300"
                        : stage === "printing"
                        ? "bg-brand-100 text-brand-800 dark:bg-brand-800/60 dark:text-brand-200"
                        : "bg-amber-100 text-amber-800 dark:bg-amber-900/50 dark:text-amber-300"
                    }`}
                  >
                    {stage === "waiting" && "Waiting Approval"}
                    {stage === "printing" && "Printing on Counter 1"}
                    {stage === "completed" && "Ready for Pickup"}
                    {stage === "rejected" && "Rejected by Shop"}
                  </span>
                </div>
                <p className="text-xs text-slate-500">
                  {stage === "waiting" && "Sent instantly to the shop counter PC. Click Approve on the right panel."}
                  {stage === "printing" && "Windows Print Spooler job #108 is actively printing your pages."}
                  {stage === "completed" && `Done! Collect your printouts at the counter. Total: ₹${totalPrice}.`}
                  {stage === "rejected" && "Reason: Requested A3 paper temporarily out of stock."}
                </p>
              </div>
            )}
          </div>
        </div>

        {/* Right: Windows Desktop App View */}
        <div className="rounded-2xl border border-slate-200 bg-navy-900 p-4 text-white shadow-sm dark:border-slate-700">
          <div className="mb-3 flex items-center justify-between">
            <div className="flex items-center gap-2 text-xs font-semibold">
              <Monitor className="h-4 w-4 text-brand-400" />
              Shop Owner Windows Desktop App
            </div>
            <span className="text-[11px] text-emerald-400">HP LaserJet M404dn • Ready</span>
          </div>

          {stage === "configure" ? (
            <div className="flex h-48 flex-col items-center justify-center rounded-xl border border-dashed border-slate-700 bg-navy-800/60 p-4 text-center">
              <Bell className="mb-2 h-7 w-7 text-slate-500" />
              <p className="text-sm font-medium text-slate-200">Listening for QR Requests</p>
              <p className="mt-1 text-xs text-slate-400">
                Click &ldquo;Submit Print Request to Shop&rdquo; on the left to watch the live
                desktop popup appear.
              </p>
            </div>
          ) : (
            <div className="space-y-3 rounded-xl border border-slate-700 bg-navy-800 p-3.5">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <span className="inline-flex items-center gap-1 text-[11px] font-semibold uppercase tracking-wide text-brand-400">
                    <Bell className="h-3.5 w-3.5" /> Incoming Request
                  </span>
                  <h4 className="mt-0.5 text-base font-bold">SP-2026-00042</h4>
                </div>
                <span className="rounded-lg bg-navy-900 px-2.5 py-1 text-sm font-bold text-emerald-400">
                  ₹{totalPrice}
                </span>
              </div>

              <div className="grid grid-cols-2 gap-2 rounded-lg bg-navy-900/80 p-2.5 text-xs text-slate-300">
                <div>File: Semester_Project.pdf</div>
                <div>Copies: {copies} ({pages * copies} pg)</div>
                <div>Mode: {colorMode === "bw" ? "Black & White" : "Colour"}</div>
                <div>Sides: {sides === "double" ? "Duplex" : "Single-sided"}</div>
              </div>

              {stage === "waiting" && (
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() => {
                      setStage("printing");
                      setTimeout(() => setStage("completed"), 1100);
                    }}
                    className="flex flex-1 items-center justify-center gap-1.5 rounded-lg bg-brand-600 px-3 py-2 text-xs font-semibold text-white transition hover:bg-brand-500"
                  >
                    <Printer className="h-3.5 w-3.5" /> Approve &amp; Print
                  </button>
                  <button
                    type="button"
                    onClick={() => setStage("rejected")}
                    className="flex items-center justify-center gap-1 rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs font-semibold text-rose-300 hover:bg-rose-500/20"
                  >
                    <XCircle className="h-3.5 w-3.5" /> Reject
                  </button>
                </div>
              )}

              {stage === "printing" && (
                <div className="flex items-center gap-2 rounded-lg bg-brand-600/20 px-3 py-2 text-xs font-medium text-brand-200">
                  <Printer className="h-4 w-4 animate-pulse" />
                  Spooling to HP LaserJet Pro M404dn (Job #108)...
                </div>
              )}

              {stage === "completed" && (
                <div className="flex items-center gap-2 rounded-lg bg-emerald-500/15 px-3 py-2 text-xs font-medium text-emerald-300">
                  <CheckCircle2 className="h-4 w-4" />
                  Completed &amp; logged to daily revenue. Encrypted file scheduled for purge.
                </div>
              )}

              {stage === "rejected" && (
                <div className="flex items-center gap-2 rounded-lg bg-rose-500/15 px-3 py-2 text-xs font-medium text-rose-300">
                  <XCircle className="h-4 w-4" />
                  Customer notified immediately on their tracking link.
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
