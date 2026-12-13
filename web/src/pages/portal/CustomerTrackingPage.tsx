import React, { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  FileText,
  Printer,
  RefreshCw,
  Wifi,
  WifiOff,
  XCircle,
} from "lucide-react";
import { apiRequest, buildWsUrl } from "../../api/client";
import { StatusBadge } from "../../components/StatusBadge";
import type { CustomerTrackingInfo } from "../../types/api";

const PROGRESS_STEPS = [
  { key: "WAITING_APPROVAL", label: "Queued" },
  { key: "APPROVED", label: "Approved" },
  { key: "PRINTING", label: "Printing" },
  { key: "COMPLETED", label: "Ready" },
];

function getStepIndex(status: string): number {
  if (status === "UPLOADED" || status === "WAITING_APPROVAL") return 0;
  if (status === "APPROVED") return 1;
  if (status === "PRINTING") return 2;
  if (status === "COMPLETED") return 3;
  return -1;
}

export const CustomerTrackingPage: React.FC = () => {
  const { trackingToken } = useParams<{ trackingToken: string }>();
  const [info, setInfo] = useState<CustomerTrackingInfo | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [wsLive, setWsLive] = useState(false);
  const [cancelling, setCancelling] = useState(false);

  const fetchStatus = useCallback(async () => {
    if (!trackingToken) return;
    try {
      const data = await apiRequest<CustomerTrackingInfo>(`/public/track/${trackingToken}`, {
        auth: false,
      });
      setInfo(data);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load print request.");
    } finally {
      setLoading(false);
    }
  }, [trackingToken]);

  useEffect(() => {
    fetchStatus();
  }, [fetchStatus]);

  // Real-time WebSocket updates + fallback polling every 15s
  useEffect(() => {
    if (!trackingToken) return;
    let ws: WebSocket | null = null;
    let closed = false;

    const connect = () => {
      try {
        ws = new WebSocket(buildWsUrl(`/ws/track/${trackingToken}`));
        ws.onopen = () => setWsLive(true);
        ws.onmessage = () => {
          fetchStatus();
        };
        ws.onclose = () => {
          setWsLive(false);
          if (!closed) setTimeout(connect, 5000);
        };
        ws.onerror = () => setWsLive(false);
      } catch {
        setWsLive(false);
      }
    };

    connect();
    const poll = setInterval(fetchStatus, 15000);
    return () => {
      closed = true;
      clearInterval(poll);
      ws?.close();
    };
  }, [trackingToken, fetchStatus]);

  const handleCancel = async () => {
    if (!trackingToken) return;
    setCancelling(true);
    try {
      const updated = await apiRequest<CustomerTrackingInfo>(
        `/public/track/${trackingToken}/cancel`,
        { method: "POST", auth: false }
      );
      setInfo(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not cancel request.");
    } finally {
      setCancelling(false);
    }
  };

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 p-6 dark:bg-navy-950">
        <p className="text-sm font-medium text-slate-600 dark:text-slate-300">
          Loading live status...
        </p>
      </div>
    );
  }

  if (error || !info) {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center bg-slate-50 p-6 text-center dark:bg-navy-950">
        <AlertTriangle className="h-10 w-10 text-rose-500" />
        <h1 className="mt-3 text-xl font-bold text-navy-900 dark:text-white">
          Tracking Link Invalid
        </h1>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">{error}</p>
      </div>
    );
  }

  const currentIdx = getStepIndex(info.status);

  return (
    <div className="min-h-screen bg-slate-50 pb-14 dark:bg-navy-950">
      <header className="bg-navy-900 text-white">
        <div className="mx-auto flex max-w-xl items-center justify-between px-4 py-4 sm:px-6">
          <div className="flex items-center gap-2.5">
            <Printer className="h-5 w-5 text-brand-400" />
            <span className="text-sm font-bold">{info.shop_name}</span>
          </div>
          <span
            className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium ${
              wsLive ? "bg-emerald-500/20 text-emerald-300" : "bg-slate-700 text-slate-300"
            }`}
          >
            {wsLive ? <Wifi className="h-3.5 w-3.5" /> : <WifiOff className="h-3.5 w-3.5" />}
            {wsLive ? "Live Updates" : "Auto-Refresh"}
          </span>
        </div>
      </header>

      <main className="mx-auto max-w-xl space-y-5 px-4 pt-6 sm:px-6">
        {/* Queue Ticket Hero Card */}
        <div className="card p-6 text-center">
          <p className="text-xs font-semibold uppercase tracking-widest text-slate-500">
            Your Queue Number
          </p>
          <h1 className="mt-1 text-4xl font-extrabold tracking-tight text-navy-900 dark:text-white">
            {info.queue_number}
          </h1>
          <div className="mt-3 flex items-center justify-center gap-2">
            <StatusBadge status={info.status} />
            {info.queue_position && (
              <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-semibold text-slate-600 dark:bg-navy-800 dark:text-slate-300">
                Position #{info.queue_position} in queue
              </span>
            )}
          </div>

          {currentIdx >= 0 && (
            <div className="mt-6 grid grid-cols-4 gap-2">
              {PROGRESS_STEPS.map((st, idx) => {
                const reached = idx <= currentIdx;
                return (
                  <div key={st.key} className="space-y-1.5">
                    <div
                      className={`h-2 rounded-full ${
                        reached ? "bg-brand-600" : "bg-slate-200 dark:bg-slate-800"
                      }`}
                    />
                    <span
                      className={`block text-[11px] font-semibold ${
                        reached ? "text-brand-700 dark:text-brand-400" : "text-slate-400"
                      }`}
                    >
                      {st.label}
                    </span>
                  </div>
                );
              })}
            </div>
          )}

          {info.status === "COMPLETED" && (
            <div className="mt-5 flex items-center justify-center gap-2 rounded-xl bg-emerald-50 px-4 py-3 text-sm font-semibold text-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-300">
              <CheckCircle2 className="h-5 w-5" />
              Ready! Show {info.queue_number} at the counter to collect your prints.
            </div>
          )}

          {info.status === "REJECTED" && (
            <div className="mt-5 rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-800 dark:bg-rose-950/40 dark:text-rose-300">
              <div className="flex items-center justify-center gap-1.5 font-semibold">
                <XCircle className="h-4 w-4" /> Request Rejected
              </div>
              {info.rejection_reason && <p className="mt-1 text-xs">{info.rejection_reason}</p>}
            </div>
          )}

          {info.status === "FAILED" && (
            <div className="mt-5 rounded-xl bg-amber-50 px-4 py-3 text-xs text-amber-800 dark:bg-amber-950/40 dark:text-amber-300">
              Printing encountered a hardware issue at the counter. The operator can retry your job.
            </div>
          )}
        </div>

        {/* Summary & Documents */}
        <div className="card p-5">
          <div className="flex items-center justify-between border-b border-slate-100 pb-3 dark:border-slate-800">
            <h2 className="text-sm font-bold text-navy-900 dark:text-white">Order Summary</h2>
            <span className="text-base font-extrabold text-brand-600 dark:text-brand-400">
              {info.currency} {info.final_price || info.estimated_price}
            </span>
          </div>

          <div className="mt-3 space-y-2.5">
            {info.documents.map((doc) => (
              <div
                key={doc.id}
                className="flex items-center justify-between rounded-xl bg-slate-50 px-3.5 py-2.5 text-xs dark:bg-navy-800"
              >
                <div className="flex items-center gap-2.5 min-w-0">
                  <FileText className="h-4 w-4 shrink-0 text-brand-600" />
                  <div className="min-w-0">
                    <p className="truncate font-semibold text-navy-900 dark:text-white">
                      {doc.original_filename}
                    </p>
                    <p className="text-slate-500">
                      {doc.selected_page_count} pg × {doc.copies} •{" "}
                      {doc.color_mode === "color" ? "Colour" : "B&W"} •{" "}
                      {doc.sides === "double" ? "Duplex" : "Single"} • {doc.paper_size}
                    </p>
                  </div>
                </div>
                <span className="shrink-0 font-bold text-slate-700 dark:text-slate-200">
                  {info.currency} {doc.line_total}
                </span>
              </div>
            ))}
          </div>

          <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-4 text-xs text-slate-500 dark:border-slate-800">
            <span className="inline-flex items-center gap-1">
              <Clock className="h-3.5 w-3.5" />
              Total: {info.total_pages} pages ({info.bw_pages} B&amp;W, {info.color_pages} Colour)
            </span>
            <button
              type="button"
              onClick={fetchStatus}
              className="inline-flex items-center gap-1 font-semibold text-brand-600 hover:underline"
            >
              <RefreshCw className="h-3.5 w-3.5" /> Refresh
            </button>
          </div>
        </div>

        {/* Actions */}
        <div className="flex flex-wrap gap-3">
          {info.can_cancel && (
            <button
              type="button"
              disabled={cancelling}
              onClick={handleCancel}
              className="btn-danger flex-1"
            >
              {cancelling ? "Cancelling..." : "Cancel Print Request"}
            </button>
          )}
          <Link to={`/s/${info.shop_slug}`} className="btn-secondary flex-1">
            Submit Another Document
          </Link>
        </div>
      </main>
    </div>
  );
};
