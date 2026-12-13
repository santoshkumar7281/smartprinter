import React, { useState } from "react";
import { CheckCircle2, Mail, MapPin, Phone, Send } from "lucide-react";
import { apiRequest } from "../../api/client";
import { MarketingLayout } from "../../components/MarketingLayout";
import type { SupportTicketItem } from "../../types/api";

export const ContactPage: React.FC = () => {
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [subject, setSubject] = useState("");
  const [message, setMessage] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [ticket, setTicket] = useState<SupportTicketItem | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const created = await apiRequest<SupportTicketItem>("/public/support/contact", {
        method: "POST",
        auth: false,
        body: JSON.stringify({
          name,
          email,
          phone: phone || null,
          subject,
          message,
        }),
      });
      setTicket(created);
      setName("");
      setEmail("");
      setPhone("");
      setSubject("");
      setMessage("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not send message. Please try again.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <MarketingLayout>
      <section className="border-b border-slate-200 bg-slate-50/70 py-16 dark:border-slate-800 dark:bg-navy-900/60">
        <div className="mx-auto max-w-4xl px-4 text-center sm:px-6 lg:px-8">
          <h1 className="text-4xl font-extrabold tracking-tight text-navy-900 dark:text-white">
            Contact SmartPrinter Support &amp; Sales
          </h1>
          <p className="mt-4 text-lg text-slate-600 dark:text-slate-300">
            Need help configuring network printers, deploying across a campus, or choosing a plan?
            Send us a message and our team will respond promptly.
          </p>
        </div>
      </section>

      <section className="py-16">
        <div className="mx-auto grid max-w-6xl gap-10 px-4 sm:px-6 lg:grid-cols-3 lg:px-8">
          <div className="space-y-5">
            <div className="card p-6">
              <div className="flex items-start gap-3">
                <Mail className="mt-0.5 h-5 w-5 text-brand-600" />
                <div>
                  <h2 className="text-sm font-bold text-navy-900 dark:text-white">Email</h2>
                  <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">
                    support@smartprinter.in
                  </p>
                </div>
              </div>
            </div>
            <div className="card p-6">
              <div className="flex items-start gap-3">
                <Phone className="mt-0.5 h-5 w-5 text-brand-600" />
                <div>
                  <h2 className="text-sm font-bold text-navy-900 dark:text-white">
                    Onboarding Desk
                  </h2>
                  <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">
                    Mon–Sat, 9:00 AM – 7:00 PM IST
                  </p>
                </div>
              </div>
            </div>
            <div className="card p-6">
              <div className="flex items-start gap-3">
                <MapPin className="mt-0.5 h-5 w-5 text-brand-600" />
                <div>
                  <h2 className="text-sm font-bold text-navy-900 dark:text-white">Headquarters</h2>
                  <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">
                    Bengaluru &amp; Pune, India — serving print centres nationwide.
                  </p>
                </div>
              </div>
            </div>
          </div>

          <div className="card p-7 lg:col-span-2">
            {ticket ? (
              <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-6 dark:border-emerald-800/50 dark:bg-emerald-950/30">
                <div className="flex items-center gap-2 text-emerald-700 dark:text-emerald-300">
                  <CheckCircle2 className="h-5 w-5" />
                  <h2 className="text-lg font-bold">Support Request Received</h2>
                </div>
                <p className="mt-2 text-sm text-slate-700 dark:text-slate-300">
                  Thank you, <strong>{ticket.name}</strong>. Your inquiry &ldquo;{ticket.subject}
                  &rdquo; has been logged with ticket ID{" "}
                  <code className="rounded bg-white px-1.5 py-0.5 font-mono text-xs dark:bg-navy-900">
                    {ticket.id}
                  </code>
                  .
                </p>
                <button
                  type="button"
                  onClick={() => setTicket(null)}
                  className="btn-secondary mt-4"
                >
                  Send Another Inquiry
                </button>
              </div>
            ) : (
              <form onSubmit={handleSubmit} className="space-y-4">
                <h2 className="text-xl font-bold text-navy-900 dark:text-white">
                  Send Us a Message
                </h2>
                {error && (
                  <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700 dark:border-rose-800 dark:bg-rose-950/40 dark:text-rose-300">
                    {error}
                  </div>
                )}
                <div className="grid gap-4 sm:grid-cols-2">
                  <div>
                    <label htmlFor="contact-name" className="label-text">
                      Full Name *
                    </label>
                    <input
                      id="contact-name"
                      type="text"
                      required
                      minLength={2}
                      value={name}
                      onChange={(e) => setName(e.target.value)}
                      placeholder="Rajesh Sharma"
                      className="input-field"
                    />
                  </div>
                  <div>
                    <label htmlFor="contact-email" className="label-text">
                      Business Email *
                    </label>
                    <input
                      id="contact-email"
                      type="email"
                      required
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      placeholder="owner@myprintshop.in"
                      className="input-field"
                    />
                  </div>
                </div>
                <div className="grid gap-4 sm:grid-cols-2">
                  <div>
                    <label htmlFor="contact-phone" className="label-text">
                      Phone Number
                    </label>
                    <input
                      id="contact-phone"
                      type="tel"
                      value={phone}
                      onChange={(e) => setPhone(e.target.value)}
                      placeholder="+91 98765 43210"
                      className="input-field"
                    />
                  </div>
                  <div>
                    <label htmlFor="contact-subject" className="label-text">
                      Subject *
                    </label>
                    <input
                      id="contact-subject"
                      type="text"
                      required
                      minLength={3}
                      value={subject}
                      onChange={(e) => setSubject(e.target.value)}
                      placeholder="Multi-printer setup inquiry"
                      className="input-field"
                    />
                  </div>
                </div>
                <div>
                  <label htmlFor="contact-message" className="label-text">
                    Message *
                  </label>
                  <textarea
                    id="contact-message"
                    required
                    minLength={10}
                    rows={5}
                    value={message}
                    onChange={(e) => setMessage(e.target.value)}
                    placeholder="Tell us about your shop, printer models, and how we can help..."
                    className="input-field"
                  />
                </div>
                <button type="submit" disabled={submitting} className="btn-primary">
                  <Send className="h-4 w-4" />
                  {submitting ? "Sending..." : "Submit Support Request"}
                </button>
              </form>
            )}
          </div>
        </div>
      </section>
    </MarketingLayout>
  );
};
