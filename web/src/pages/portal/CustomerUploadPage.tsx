import React, { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  AlertCircle,
  CheckCircle2,
  FileText,
  Info,
  Printer,
  ShieldCheck,
  Trash2,
  Upload,
} from "lucide-react";
import { apiRequest } from "../../api/client";
import type {
  CustomerSubmissionResponse,
  PriceQuoteResponse,
  PublicShopInfo,
} from "../../types/api";

interface PendingFileItem {
  id: string;
  file: File;
  estimatedPages: number;
  copies: number;
  color_mode: "bw" | "color";
  sides: "single" | "double";
  paper_size: string;
  page_range: string;
  orientation: "portrait" | "landscape";
}

async function estimateClientFilePages(file: File): Promise<number> {
  const ext = file.name.split(".").pop()?.toLowerCase() || "";
  if (ext === "jpg" || ext === "jpeg" || ext === "png") return 1;
  if (ext === "pdf") {
    try {
      const buf = await file.arrayBuffer();
      const text = new TextDecoder("latin1").decode(buf);
      const matches = text.match(/\/Type\s*\/Page\b/g);
      if (matches && matches.length > 0) return matches.length;
    } catch {
      // fallback
    }
  }
  return 1;
}

export const CustomerUploadPage: React.FC = () => {
  const { shopSlug } = useParams<{ shopSlug: string }>();
  const navigate = useNavigate();

  const [shop, setShop] = useState<PublicShopInfo | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  const [files, setFiles] = useState<PendingFileItem[]>([]);
  const [quote, setQuote] = useState<PriceQuoteResponse | null>(null);
  const [quoteError, setQuoteError] = useState<string | null>(null);
  const [customerName, setCustomerName] = useState("");
  const [customerPhone, setCustomerPhone] = useState("");
  const [customerNote, setCustomerNote] = useState("");

  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);

  useEffect(() => {
    if (!shopSlug) return;
    setLoading(true);
    apiRequest<PublicShopInfo>(`/public/shops/${shopSlug}`, { auth: false })
      .then((data) => {
        setShop(data);
        setLoadError(null);
      })
      .catch((err) => {
        setLoadError(err instanceof Error ? err.message : "Shop could not be loaded.");
      })
      .finally(() => setLoading(false));
  }, [shopSlug]);

  const refreshQuote = useCallback(async () => {
    if (!shopSlug || files.length === 0) {
      setQuote(null);
      setQuoteError(null);
      return;
    }
    try {
      const q = await apiRequest<PriceQuoteResponse>(`/public/shops/${shopSlug}/quote`, {
        method: "POST",
        auth: false,
        body: JSON.stringify({
          items: files.map((f) => ({
            filename: f.file.name,
            page_count: f.estimatedPages,
            copies: f.copies,
            color_mode: f.color_mode,
            sides: f.sides,
            paper_size: f.paper_size,
            page_range: f.page_range || "all",
            orientation: f.orientation,
          })),
        }),
      });
      setQuote(q);
      setQuoteError(null);
    } catch (err) {
      setQuoteError(err instanceof Error ? err.message : "Invalid printing option.");
    }
  }, [shopSlug, files]);

  useEffect(() => {
    const timer = setTimeout(() => {
      refreshQuote();
    }, 200);
    return () => clearTimeout(timer);
  }, [refreshQuote]);

  const handleFilesAdded = async (fileList: FileList | null) => {
    if (!fileList || !shop) return;
    setSubmitError(null);
    const allowed = new Set(shop.accepted_file_types.map((e) => e.toLowerCase()));
    const maxBytes = shop.max_upload_size_mb * 1024 * 1024;
    const next: PendingFileItem[] = [];

    for (const file of Array.from(fileList)) {
      const ext = file.name.split(".").pop()?.toLowerCase() || "";
      if (!allowed.has(ext)) {
        setSubmitError(
          `File "${file.name}" (.${ext}) is not allowed. Accepted: ${shop.accepted_file_types
            .map((e) => e.toUpperCase())
            .join(", ")}.`
        );
        continue;
      }
      if (file.size > maxBytes) {
        setSubmitError(`"${file.name}" exceeds the ${shop.max_upload_size_mb} MB shop limit.`);
        continue;
      }
      const pages = await estimateClientFilePages(file);
      next.push({
        id: `${file.name}-${Date.now()}-${Math.random()}`,
        file,
        estimatedPages: pages,
        copies: 1,
        color_mode: "bw",
        sides: "single",
        paper_size: shop.supported_paper_sizes[0] || "A4",
        page_range: "all",
        orientation: "portrait",
      });
    }

    setFiles((prev) => {
      const combined = [...prev, ...next];
      if (combined.length > shop.max_files_per_request) {
        setSubmitError(`Maximum ${shop.max_files_per_request} files allowed per print request.`);
        return combined.slice(0, shop.max_files_per_request);
      }
      return combined;
    });
  };

  const updateItem = (id: string, patch: Partial<PendingFileItem>) => {
    setFiles((prev) => prev.map((item) => (item.id === id ? { ...item, ...patch } : item)));
  };

  const removeItem = (id: string) => {
    setFiles((prev) => prev.filter((item) => item.id !== id));
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!shopSlug || files.length === 0) {
      setSubmitError("Please upload at least one document before submitting.");
      return;
    }
    setSubmitError(null);
    setSubmitting(true);
    try {
      const formData = new FormData();
      files.forEach((item) => formData.append("files", item.file));
      formData.append(
        "options_json",
        JSON.stringify(
          files.map((item) => ({
            copies: item.copies,
            color_mode: item.color_mode,
            sides: item.sides,
            paper_size: item.paper_size,
            page_range: item.page_range.trim() || "all",
            orientation: item.orientation,
          }))
        )
      );
      if (customerName.trim()) formData.append("customer_name", customerName.trim());
      if (customerPhone.trim()) formData.append("customer_phone", customerPhone.trim());
      if (customerNote.trim()) formData.append("customer_note", customerNote.trim());

      const res = await apiRequest<CustomerSubmissionResponse>(
        `/public/shops/${shopSlug}/requests`,
        {
          method: "POST",
          auth: false,
          body: formData,
        }
      );
      navigate(`/track/${res.tracking_token}`, { state: { submitted: res } });
    } catch (err) {
      setSubmitError(err instanceof Error ? err.message : "Upload failed. Please try again.");
    } finally {
      setSubmitting(false);
    }
  };

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 p-6 dark:bg-navy-950">
        <p className="text-sm font-medium text-slate-600 dark:text-slate-300">
          Loading printing shop portal...
        </p>
      </div>
    );
  }

  if (loadError || !shop) {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center bg-slate-50 p-6 text-center dark:bg-navy-950">
        <AlertCircle className="h-10 w-10 text-rose-500" />
        <h1 className="mt-3 text-xl font-bold text-navy-900 dark:text-white">Shop Unavailable</h1>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
          {loadError || "This QR code does not match an active printing shop."}
        </p>
        <Link to="/" className="btn-primary mt-6">
          Visit SmartPrinter Home
        </Link>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-50 pb-28 dark:bg-navy-950">
      {/* Shop Header */}
      <header className="bg-navy-900 text-white">
        <div className="mx-auto max-w-2xl px-4 py-5 sm:px-6">
          <div className="flex items-center gap-3.5">
            {shop.has_logo && shop.logo_url ? (
              <img
                src={shop.logo_url}
                alt={shop.name}
                className="h-12 w-12 rounded-xl border border-slate-700 bg-white object-contain p-1"
              />
            ) : (
              <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-brand-600 text-white">
                <Printer className="h-6 w-6" />
              </div>
            )}
            <div className="min-w-0 flex-1">
              <h1 className="truncate text-lg font-extrabold">{shop.name}</h1>
              <p className="truncate text-xs text-slate-300">
                {shop.address}, {shop.city}
              </p>
            </div>
            <span
              className={`shrink-0 rounded-full px-2.5 py-1 text-xs font-semibold ${
                shop.is_accepting_requests
                  ? "bg-emerald-500/20 text-emerald-300"
                  : "bg-rose-500/20 text-rose-300"
              }`}
            >
              {shop.is_accepting_requests ? "Accepting Prints" : "Closed"}
            </span>
          </div>

          <div className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-1 rounded-xl bg-navy-800/80 px-3.5 py-2 text-xs text-slate-300">
            <span>
              B&amp;W: <strong className="text-white">{shop.currency} {shop.bw_price_per_page}/pg</strong>
            </span>
            <span>
              Colour: <strong className="text-white">{shop.currency} {shop.color_price_per_page}/pg</strong>
            </span>
            <span>
              Max: <strong className="text-white">{shop.max_upload_size_mb} MB</strong>
            </span>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-2xl space-y-5 px-4 pt-5 sm:px-6">
        {/* Shop Instructions */}
        <div className="flex items-start gap-2.5 rounded-2xl border border-brand-200 bg-brand-50/70 p-4 text-xs text-slate-700 dark:border-brand-800/50 dark:bg-navy-900 dark:text-slate-300">
          <Info className="mt-0.5 h-4 w-4 shrink-0 text-brand-600" />
          <div>
            <p className="font-semibold text-navy-900 dark:text-white">Printing Instructions</p>
            <p className="mt-0.5 leading-relaxed">{shop.printing_instructions}</p>
          </div>
        </div>

        {!shop.is_accepting_requests && (
          <div className="rounded-2xl border border-rose-200 bg-rose-50 p-4 text-sm font-medium text-rose-700 dark:border-rose-800 dark:bg-rose-950/40 dark:text-rose-300">
            This shop is currently not accepting new print requests. Please check with the counter.
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-5">
          {/* Upload Zone */}
          <div className="card p-5">
            <label
              htmlFor="customer-file-input"
              className="flex cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed border-slate-300 bg-slate-50/70 px-4 py-8 text-center transition hover:border-brand-500 hover:bg-brand-50/30 dark:border-slate-700 dark:bg-navy-800/50"
            >
              <div className="flex h-12 w-12 items-center justify-center rounded-full bg-brand-100 text-brand-600 dark:bg-brand-800/40 dark:text-brand-300">
                <Upload className="h-6 w-6" />
              </div>
              <p className="mt-3 text-sm font-bold text-navy-900 dark:text-white">
                Tap to select or drop documents here
              </p>
              <p className="mt-1 text-xs text-slate-500">
                Supported: {shop.accepted_file_types.map((e) => e.toUpperCase()).join(", ")} • Up to{" "}
                {shop.max_files_per_request} files ({shop.max_upload_size_mb} MB each)
              </p>
              <input
                id="customer-file-input"
                type="file"
                multiple
                disabled={!shop.is_accepting_requests}
                accept={shop.accepted_file_types.map((e) => `.${e}`).join(",")}
                onChange={(e) => handleFilesAdded(e.target.files)}
                className="sr-only"
              />
            </label>

            {submitError && (
              <div className="mt-4 rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs font-medium text-rose-700 dark:border-rose-800 dark:bg-rose-950/40 dark:text-rose-300">
                {submitError}
              </div>
            )}
          </div>

          {/* Per-Document Printing Options */}
          {files.length > 0 && (
            <div className="space-y-4">
              <h2 className="text-sm font-bold uppercase tracking-wider text-slate-600 dark:text-slate-300">
                Configure Printing Preferences ({files.length})
              </h2>

              {files.map((item, index) => {
                const priced = quote?.items[index];
                return (
                  <div key={item.id} className="card space-y-4 p-4 sm:p-5">
                    <div className="flex items-start justify-between gap-3">
                      <div className="flex items-center gap-3 min-w-0">
                        <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-brand-50 text-brand-600 dark:bg-brand-800/30 dark:text-brand-400">
                          <FileText className="h-5 w-5" />
                        </span>
                        <div className="min-w-0">
                          <p className="truncate text-sm font-bold text-navy-900 dark:text-white">
                            {item.file.name}
                          </p>
                          <p className="text-xs text-slate-500">
                            {(item.file.size / 1024).toFixed(1)} KB • ~{item.estimatedPages} page(s)
                            {priced && ` • ${shop.currency} ${priced.line_total}`}
                          </p>
                        </div>
                      </div>
                      <button
                        type="button"
                        onClick={() => removeItem(item.id)}
                        aria-label={`Remove ${item.file.name}`}
                        className="rounded-lg p-1.5 text-slate-400 hover:bg-rose-50 hover:text-rose-600 dark:hover:bg-rose-950/40"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </div>

                    <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
                      <div>
                        <label className="label-text">Copies</label>
                        <input
                          type="number"
                          min={1}
                          max={200}
                          value={item.copies}
                          onChange={(e) =>
                            updateItem(item.id, { copies: Math.max(1, Number(e.target.value) || 1) })
                          }
                          className="input-field py-2"
                        />
                      </div>

                      <div>
                        <label className="label-text">Colour Mode</label>
                        <select
                          value={item.color_mode}
                          onChange={(e) =>
                            updateItem(item.id, {
                              color_mode: e.target.value as "bw" | "color",
                            })
                          }
                          className="input-field py-2"
                        >
                          <option value="bw">Black &amp; White</option>
                          <option value="color">
                            Colour {!shop.supports_color ? "(Check Shop)" : ""}
                          </option>
                        </select>
                      </div>

                      <div>
                        <label className="label-text">Sides</label>
                        <select
                          value={item.sides}
                          onChange={(e) =>
                            updateItem(item.id, {
                              sides: e.target.value as "single" | "double",
                            })
                          }
                          className="input-field py-2"
                        >
                          <option value="single">Single-Sided</option>
                          <option value="double">
                            Double-Sided {!shop.supports_duplex ? "(Manual)" : ""}
                          </option>
                        </select>
                      </div>

                      <div>
                        <label className="label-text">Paper Size</label>
                        <select
                          value={item.paper_size}
                          onChange={(e) => updateItem(item.id, { paper_size: e.target.value })}
                          className="input-field py-2"
                        >
                          {shop.supported_paper_sizes.map((sz) => (
                            <option key={sz} value={sz}>
                              {sz}
                            </option>
                          ))}
                        </select>
                      </div>

                      <div>
                        <label className="label-text">Page Range</label>
                        <input
                          type="text"
                          value={item.page_range}
                          onChange={(e) => updateItem(item.id, { page_range: e.target.value })}
                          placeholder="all or 1-3, 5"
                          className="input-field py-2"
                        />
                      </div>

                      <div>
                        <label className="label-text">Orientation</label>
                        <select
                          value={item.orientation}
                          onChange={(e) =>
                            updateItem(item.id, {
                              orientation: e.target.value as "portrait" | "landscape",
                            })
                          }
                          className="input-field py-2"
                        >
                          <option value="portrait">Portrait</option>
                          <option value="landscape">Landscape</option>
                        </select>
                      </div>
                    </div>
                  </div>
                );
              })}

              {/* Optional Customer Info */}
              <div className="card space-y-3 p-4 sm:p-5">
                <h3 className="text-xs font-bold uppercase tracking-wider text-slate-600 dark:text-slate-300">
                  Optional Pickup Details (No Account Needed)
                </h3>
                <div className="grid gap-3 sm:grid-cols-2">
                  <input
                    type="text"
                    placeholder="Your Name (optional)"
                    value={customerName}
                    onChange={(e) => setCustomerName(e.target.value)}
                    className="input-field py-2"
                  />
                  <input
                    type="tel"
                    placeholder="Mobile (optional)"
                    value={customerPhone}
                    onChange={(e) => setCustomerPhone(e.target.value)}
                    className="input-field py-2"
                  />
                </div>
                <input
                  type="text"
                  placeholder="Special note for operator (e.g. spiral bind, staple top-left)"
                  value={customerNote}
                  onChange={(e) => setCustomerNote(e.target.value)}
                  className="input-field py-2"
                />
              </div>
            </div>
          )}

          {quoteError && (
            <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-800 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-200">
              {quoteError}
            </div>
          )}

          {/* Privacy Assurance */}
          <div className="flex items-center justify-center gap-2 text-center text-xs text-slate-500">
            <ShieldCheck className="h-4 w-4 text-emerald-600" />
            Files are encrypted in private storage and auto-deleted after printing/retention window.
          </div>

          {/* Sticky Bottom Checkout Summary Bar */}
          {files.length > 0 && (
            <div className="fixed inset-x-0 bottom-0 z-30 border-t border-slate-200 bg-white/95 p-4 shadow-lg backdrop-blur dark:border-slate-800 dark:bg-navy-900/95">
              <div className="mx-auto flex max-w-2xl items-center justify-between gap-4">
                <div>
                  <p className="text-xs text-slate-500 dark:text-slate-400">
                    Estimated Cost ({quote ? `${quote.total_pages} pages` : `${files.length} file(s)`})
                  </p>
                  <p className="text-xl font-extrabold text-navy-900 dark:text-white">
                    {shop.currency} {quote ? quote.estimated_price : "—"}
                  </p>
                </div>
                <button
                  type="submit"
                  disabled={submitting || !shop.is_accepting_requests || Boolean(quoteError)}
                  className="btn-primary px-6 py-3 text-sm"
                >
                  <CheckCircle2 className="h-4 w-4" />
                  {submitting ? "Uploading..." : "Submit Print Request"}
                </button>
              </div>
            </div>
          )}
        </form>
      </main>
    </div>
  );
};
