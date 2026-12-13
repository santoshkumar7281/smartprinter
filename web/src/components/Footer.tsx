import React from "react";
import { Link } from "react-router-dom";
import { Printer, ShieldCheck } from "lucide-react";

export const Footer: React.FC = () => {
  return (
    <footer className="border-t border-slate-200 bg-navy-900 text-slate-300 dark:border-slate-800 dark:bg-navy-950">
      <div className="mx-auto max-w-7xl px-4 py-14 sm:px-6 lg:px-8">
        <div className="grid gap-10 md:grid-cols-2 lg:grid-cols-4">
          <div className="space-y-4">
            <Link to="/" className="flex items-center gap-2.5">
              <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-brand-600 text-white">
                <Printer className="h-5 w-5" />
              </span>
              <span className="text-lg font-extrabold tracking-tight text-white">
                Smart<span className="text-brand-500">Printer</span>
              </span>
            </Link>
            <p className="text-sm leading-relaxed text-slate-400">
              QR-based smart printing management software built for xerox shops, photocopy
              centres, cyber cafes, and college printing desks.
            </p>
            <div className="inline-flex items-center gap-2 rounded-lg border border-slate-800 bg-navy-800/70 px-3 py-1.5 text-xs text-slate-300">
              <ShieldCheck className="h-4 w-4 text-emerald-400" />
              Encrypted uploads &amp; automated document purge
            </div>
          </div>

          <div>
            <h3 className="text-xs font-semibold uppercase tracking-wider text-white">Product</h3>
            <ul className="mt-4 space-y-2.5 text-sm">
              <li><Link to="/features" className="hover:text-white">Features</Link></li>
              <li><Link to="/how-it-works" className="hover:text-white">How It Works</Link></li>
              <li><Link to="/solutions" className="hover:text-white">Solutions</Link></li>
              <li><Link to="/pricing" className="hover:text-white">Pricing</Link></li>
            </ul>
          </div>

          <div>
            <h3 className="text-xs font-semibold uppercase tracking-wider text-white">Company</h3>
            <ul className="mt-4 space-y-2.5 text-sm">
              <li><Link to="/about" className="hover:text-white">About Us</Link></li>
              <li><Link to="/faq" className="hover:text-white">FAQ</Link></li>
              <li><Link to="/contact" className="hover:text-white">Contact &amp; Support</Link></li>
              <li><Link to="/register" className="hover:text-white">Register Your Shop</Link></li>
            </ul>
          </div>

          <div>
            <h3 className="text-xs font-semibold uppercase tracking-wider text-white">Legal &amp; Access</h3>
            <ul className="mt-4 space-y-2.5 text-sm">
              <li><Link to="/privacy" className="hover:text-white">Privacy Policy</Link></li>
              <li><Link to="/terms" className="hover:text-white">Terms &amp; Conditions</Link></li>
              <li><Link to="/login" className="hover:text-white">Shop Owner Login</Link></li>
              <li><Link to="/s/apex-xerox-pune" className="hover:text-white">Try Demo QR Portal</Link></li>
            </ul>
          </div>
        </div>

        <div className="mt-12 flex flex-col items-center justify-between gap-4 border-t border-slate-800 pt-8 text-xs text-slate-500 sm:flex-row">
          <p>&copy; {new Date().getFullYear()} SmartPrinter Technologies. All rights reserved.</p>
          <p>Windows 10 &amp; Windows 11 Desktop Agent • Tenant-Isolated Architecture</p>
        </div>
      </div>
    </footer>
  );
};
