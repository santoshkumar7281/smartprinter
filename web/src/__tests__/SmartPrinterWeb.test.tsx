import React from "react";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../App";
import { AuthProvider } from "../context/AuthContext";
import { ThemeProvider } from "../context/ThemeContext";

function renderAt(path: string) {
  return render(
    <ThemeProvider>
      <AuthProvider>
        <MemoryRouter initialEntries={[path]}>
          <AppRoutes />
        </MemoryRouter>
      </AuthProvider>
    </ThemeProvider>
  );
}

describe("SmartPrinter Web Platform", () => {
  beforeEach(() => {
    localStorage.clear();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders exact hero headline, CTAs, and interactive workflow preview on Homepage", async () => {
    const user = userEvent.setup();
    renderAt("/");

    expect(
      screen.getByRole("heading", { name: /Printing Made Smarter\. Queues Made Simpler\./i })
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Accept printing requests through a simple QR code/i)
    ).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: /Start Your Shop/i }).length).toBeGreaterThan(0);
    expect(screen.getByRole("link", { name: /Explore Features/i })).toBeInTheDocument();

    // Interactive product preview workflow transitions
    await user.click(screen.getByRole("button", { name: /Submit Print Request to Shop/i }));
    expect(screen.getAllByText(/SP-2026-00042/i).length).toBeGreaterThan(0);
    await user.click(screen.getByRole("button", { name: /Approve & Print/i }));
    expect(screen.getByText(/Printing on Counter 1/i)).toBeInTheDocument();
  });

  it("validates Step 1 shop registration form and advances to Step 2", async () => {
    const user = userEvent.setup();
    renderAt("/register");

    expect(screen.getByText(/Step 1: Shop Details/i)).toBeInTheDocument();
    await user.type(screen.getByLabelText(/Shop Name/i), "Prime Print Hub");
    await user.type(screen.getByLabelText(/Owner Name/i), "Meera Kulkarni");
    await user.type(screen.getByLabelText(/Business Email/i), "meera@primeprint.in");
    await user.type(screen.getByLabelText(/Mobile Number/i), "+919822001122");
    await user.type(screen.getByLabelText(/Shop Address/i), "22 Main Road");
    await user.type(screen.getByLabelText(/City/i), "Pune");
    await user.type(screen.getByLabelText(/State/i), "Maharashtra");
    await user.type(screen.getByLabelText(/Pincode/i), "411001");

    await user.click(screen.getByRole("button", { name: /Continue to Account Creation/i }));
    expect(screen.getByText(/Step 2: Account Creation/i)).toBeInTheDocument();
  });

  it("validates uploads and updates printing options on Customer QR Portal", async () => {
    const mockShop = {
      id: "shop-1",
      slug: "apex-xerox-pune",
      name: "Apex Xerox & Digital Print Centre",
      city: "Pune",
      state: "Maharashtra",
      address: "Shop 12, FC Road",
      has_logo: false,
      logo_url: null,
      is_accepting_requests: true,
      desktop_online: true,
      availability_status: "open",
      printing_instructions: "Upload PDF or images and collect at Counter 1.",
      operating_hours: {},
      bw_price_per_page: "2.00",
      color_price_per_page: "10.00",
      duplex_discount_percent: "0.00",
      a3_multiplier: "2.00",
      currency: "INR",
      accepted_file_types: ["pdf", "docx", "jpg", "jpeg", "png"],
      supported_paper_sizes: ["A4", "A3"],
      max_upload_size_mb: 25,
      max_files_per_request: 10,
      supports_color: true,
      supports_duplex: true,
    };

    const mockQuote = {
      currency: "INR",
      total_pages: 2,
      bw_pages: 0,
      color_pages: 2,
      total_copies: 2,
      estimated_price: "20.00",
      items: [
        {
          filename: "resume.pdf",
          page_count: 1,
          selected_page_count: 1,
          copies: 2,
          color_mode: "color",
          sides: "single",
          paper_size: "A4",
          page_range: "all",
          orientation: "portrait",
          unit_price_per_page: "10.00",
          line_total: "20.00",
        },
      ],
    };

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes("/quote")) {
        return new Response(JSON.stringify(mockQuote), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      return new Response(JSON.stringify(mockShop), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    });

    const user = userEvent.setup({ applyAccept: false });
    renderAt("/s/apex-xerox-pune");

    await waitFor(() =>
      expect(screen.getByText(/Apex Xerox & Digital Print Centre/i)).toBeInTheDocument()
    );

    const fileInput = document.getElementById("customer-file-input") as HTMLInputElement;
    const badFile = new File(["#!/bin/sh"], "evil.exe", { type: "application/octet-stream" });
    await user.upload(fileInput, badFile);

    await waitFor(() => expect(screen.getByText(/is not allowed/i)).toBeInTheDocument());

    // Valid PDF upload
    const pdfFile = new File(["%PDF-1.4\n/Type /Page\n"], "resume.pdf", {
      type: "application/pdf",
    });
    await user.upload(fileInput, pdfFile);

    await waitFor(() => expect(screen.getByText(/resume\.pdf/i)).toBeInTheDocument());
    await waitFor(() =>
      expect(screen.getAllByText(/INR 20\.00/i).length).toBeGreaterThanOrEqual(2)
    );
  });

  it("supports dark/light theme toggling and mobile menu responsiveness", async () => {
    const user = userEvent.setup();
    renderAt("/features");

    expect(
      screen.getByRole("heading", { name: /Engineered for High-Volume Printing Operations/i })
    ).toBeInTheDocument();

    const themeButtons = screen.getAllByRole("button", { name: /Toggle color theme/i });
    await user.click(themeButtons[0]);
    expect(document.documentElement.classList.contains("dark")).toBe(true);

    const mobileMenuBtn = screen.getByRole("button", { name: /Toggle menu/i });
    await user.click(mobileMenuBtn);
    expect(screen.getAllByRole("link", { name: /Pricing/i }).length).toBeGreaterThanOrEqual(2);
  });

  it("renders Customer Tracking Page with queue number, status stepper, and cancel action", async () => {
    const trackingData = {
      queue_number: "SP-2026-00019",
      queue_position: 2,
      shop_name: "Apex Xerox & Digital Print Centre",
      shop_slug: "apex-xerox-pune",
      status: "WAITING_APPROVAL",
      rejection_reason: null,
      total_pages: 4,
      bw_pages: 4,
      color_pages: 0,
      total_copies: 1,
      estimated_price: "8.00",
      final_price: null,
      currency: "INR",
      can_cancel: true,
      documents: [
        {
          id: "doc-1",
          original_filename: "notes.pdf",
          mime_type: "application/pdf",
          file_extension: "pdf",
          file_size_bytes: 2048,
          page_count: 4,
          selected_page_count: 4,
          copies: 1,
          color_mode: "bw",
          sides: "single",
          paper_size: "A4",
          page_range: "all",
          orientation: "portrait",
          unit_price_per_page: "2.00",
          line_total: "8.00",
          malware_scan_status: "skipped",
          is_deleted: false,
          created_at: new Date().toISOString(),
        },
      ],
      jobs: [],
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
      completed_at: null,
    };

    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify(trackingData), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      })
    );

    renderAt("/track/unguessable-token-xyz");

    await waitFor(() => expect(screen.getByText("SP-2026-00019")).toBeInTheDocument());
    expect(screen.getByText(/Position #2 in queue/i)).toBeInTheDocument();
    expect(screen.getByText(/notes\.pdf/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Cancel Print Request/i })).toBeInTheDocument();
  });

  it("translates raw 'Failed to fetch' network errors into clear messages with Retry", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValue(new TypeError("Failed to fetch"));

    renderAt("/s/sri-sai-select");

    await waitFor(() =>
      expect(
        screen.getByText(/Cannot connect to printing server\. Please check your internet connection/i)
      ).toBeInTheDocument()
    );
    expect(screen.queryByText(/^Failed to fetch$/i)).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Retry/i })).toBeInTheDocument();
  });
});
