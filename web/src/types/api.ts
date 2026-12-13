export interface ShopMembershipSummary {
  shop_id: string;
  shop_name: string;
  shop_slug: string;
  role: "owner" | "manager" | "operator" | string;
  status: string;
  onboarding_step: number;
  onboarding_completed: boolean;
}

export interface UserProfile {
  id: string;
  email: string;
  full_name: string;
  phone?: string | null;
  is_email_verified: boolean;
  is_platform_admin: boolean;
  created_at: string;
  shops: ShopMembershipSummary[];
}

export interface AuthTokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  user: UserProfile;
  verification_code_dev?: string | null;
}

export interface PrinterItem {
  id: string;
  shop_id: string;
  name: string;
  system_name: string;
  driver_name?: string | null;
  port_name?: string | null;
  is_default: boolean;
  is_online: boolean;
  status_text: string;
  supports_color: boolean;
  supports_duplex: boolean;
  supported_paper_sizes: string[];
  default_paper_size: string;
  max_copies: number;
  capabilities_json: Record<string, unknown>;
  last_heartbeat_at?: string | null;
}

export interface ShopSettings {
  bw_price_per_page: string;
  color_price_per_page: string;
  duplex_discount_percent: string;
  a3_multiplier: string;
  currency: string;
  accepted_file_types: string[];
  supported_paper_sizes: string[];
  max_upload_size_mb: number;
  max_files_per_request: number;
  operating_hours: Record<string, { open: string; close: string; closed: boolean }>;
  printing_instructions: string;
  delete_after_print: boolean;
  retention_hours: number;
  notify_sound_enabled: boolean;
  require_approval: boolean;
}

export interface ShopDetail {
  id: string;
  slug: string;
  name: string;
  owner_name: string;
  business_email: string;
  mobile_number: string;
  address: string;
  city: string;
  state: string;
  pincode: string;
  has_logo: boolean;
  logo_url?: string | null;
  is_active: boolean;
  is_accepting_requests: boolean;
  status: string;
  onboarding_step: number;
  onboarding_completed: boolean;
  subscription_status: string;
  desktop_online: boolean;
  desktop_last_seen_at?: string | null;
  customer_upload_url: string;
  settings: ShopSettings;
  printers: PrinterItem[];
  created_at: string;
}

export interface PublicShopInfo {
  id: string;
  slug: string;
  name: string;
  city: string;
  state: string;
  address: string;
  has_logo: boolean;
  logo_url?: string | null;
  is_accepting_requests: boolean;
  desktop_online: boolean;
  availability_status: string;
  printing_instructions: string;
  operating_hours: Record<string, { open: string; close: string; closed: boolean }>;
  bw_price_per_page: string;
  color_price_per_page: string;
  duplex_discount_percent: string;
  a3_multiplier: string;
  currency: string;
  accepted_file_types: string[];
  supported_paper_sizes: string[];
  max_upload_size_mb: number;
  max_files_per_request: number;
  supports_color: boolean;
  supports_duplex: boolean;
}

export interface PrintDocumentItem {
  id: string;
  original_filename: string;
  mime_type: string;
  file_extension: string;
  file_size_bytes: number;
  page_count: number;
  selected_page_count: number;
  copies: number;
  color_mode: "bw" | "color" | string;
  sides: "single" | "double" | string;
  paper_size: string;
  page_range: string;
  orientation: "portrait" | "landscape" | string;
  unit_price_per_page: string;
  line_total: string;
  malware_scan_status: string;
  is_deleted: boolean;
  created_at: string;
}

export interface PrintJobItem {
  id: string;
  document_id?: string | null;
  printer_id?: string | null;
  printer_system_name: string;
  windows_spooler_job_id?: number | null;
  attempt_number: number;
  spooler_status: string;
  raw_spooler_state?: string | null;
  capability_warnings: string[];
  error_message?: string | null;
  submitted_at: string;
  started_at?: string | null;
  completed_at?: string | null;
}

export interface PrintRequestItem {
  id: string;
  shop_id: string;
  queue_number: string;
  queue_position?: number | null;
  tracking_token?: string | null;
  status: string;
  customer_name?: string | null;
  customer_phone?: string | null;
  customer_note?: string | null;
  rejection_reason?: string | null;
  printer_id?: string | null;
  total_pages: number;
  bw_pages: number;
  color_pages: number;
  total_copies: number;
  estimated_price: string;
  final_price?: string | null;
  currency: string;
  payment_status: string;
  documents_purged: boolean;
  retention_expires_at: string;
  version: number;
  documents: PrintDocumentItem[];
  jobs: PrintJobItem[];
  created_at: string;
  updated_at: string;
  completed_at?: string | null;
}

export interface CustomerTrackingInfo {
  queue_number: string;
  queue_position?: number | null;
  shop_name: string;
  shop_slug: string;
  status: string;
  rejection_reason?: string | null;
  total_pages: number;
  bw_pages: number;
  color_pages: number;
  total_copies: number;
  estimated_price: string;
  final_price?: string | null;
  currency: string;
  can_cancel: boolean;
  documents: PrintDocumentItem[];
  jobs: PrintJobItem[];
  created_at: string;
  updated_at: string;
  completed_at?: string | null;
}

export interface CustomerSubmissionResponse {
  request_id: string;
  queue_number: string;
  queue_position?: number | null;
  tracking_token: string;
  tracking_url: string;
  status: string;
  total_pages: number;
  bw_pages: number;
  color_pages: number;
  total_copies: number;
  estimated_price: string;
  currency: string;
  documents: PrintDocumentItem[];
  created_at: string;
}

export interface PriceQuoteResponse {
  currency: string;
  total_pages: number;
  bw_pages: number;
  color_pages: number;
  total_copies: number;
  estimated_price: string;
  items: {
    filename: string;
    page_count: number;
    selected_page_count: number;
    copies: number;
    color_mode: string;
    sides: string;
    paper_size: string;
    page_range: string;
    orientation: string;
    unit_price_per_page: string;
    line_total: string;
  }[];
}

export interface DashboardStats {
  total_requests_today: number;
  pending_requests: number;
  currently_printing: number;
  completed_requests_today: number;
  failed_requests_today: number;
  today_revenue: string;
  currency: string;
  desktop_online: boolean;
  active_printers: number;
}

export interface BillingAnalytics {
  currency: string;
  daily_earnings: string;
  weekly_earnings: string;
  monthly_earnings: string;
  total_revenue_all_time: string;
  total_printing_pages: number;
  bw_page_count: number;
  color_page_count: number;
  completed_requests: number;
  failed_requests: number;
  cancelled_requests: number;
  rejected_requests: number;
  pending_requests: number;
  daily_series: {
    date: string;
    requests: number;
    completed: number;
    pages: number;
    revenue: string;
  }[];
}

export interface EmployeeItem {
  id: string;
  user_id: string;
  shop_id: string;
  email: string;
  full_name: string;
  phone?: string | null;
  role: string;
  is_active: boolean;
  created_at: string;
}

export interface PricingRuleItem {
  id: string;
  shop_id: string;
  name: string;
  paper_size: string;
  color_mode: string;
  sides: string;
  min_pages: number;
  max_pages?: number | null;
  price_per_page: string;
  is_active: boolean;
}

export interface SubscriptionPlanItem {
  id: string;
  code: string;
  name: string;
  description: string;
  monthly_price_inr: string;
  max_printers: number;
  max_employees: number;
  max_monthly_requests: number;
  features_json: string[];
  is_active: boolean;
}

export interface SupportTicketItem {
  id: string;
  shop_id?: string | null;
  name: string;
  email: string;
  phone?: string | null;
  subject: string;
  message: string;
  status: string;
  admin_notes?: string | null;
  created_at: string;
  updated_at: string;
}

export interface AdminShopSummary {
  id: string;
  slug: string;
  name: string;
  owner_name: string;
  business_email: string;
  city: string;
  state: string;
  status: string;
  is_active: boolean;
  subscription_status: string;
  subscription_plan_name?: string | null;
  onboarding_completed: boolean;
  desktop_online: boolean;
  total_requests: number;
  total_printers: number;
  created_at: string;
}

export interface PlatformHealth {
  status: string;
  database_ok: boolean;
  storage_ok: boolean;
  redis_configured: boolean;
  active_ws_shop_connections: number;
  active_ws_customer_connections: number;
  total_shops: number;
  active_shops: number;
  suspended_shops: number;
  total_users: number;
  total_requests: number;
  requests_last_24h: number;
  open_support_requests: number;
  server_time_utc: string;
}

export interface AuditLogItem {
  id: string;
  shop_id?: string | null;
  actor_user_id?: string | null;
  actor_type: string;
  action: string;
  resource_type: string;
  resource_id?: string | null;
  ip_address?: string | null;
  metadata_json: Record<string, unknown>;
  created_at: string;
}
