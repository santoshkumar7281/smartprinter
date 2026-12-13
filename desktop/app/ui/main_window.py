import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

from PySide6.QtCore import QByteArray, Qt, QTimer
from PySide6.QtGui import QAction, QIcon, QPainter, QPixmap, QColor
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QStackedWidget,
    QSystemTrayIcon,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.api.client import DesktopApiError, SmartPrinterApiClient
from app.api.local_bridge import LocalPrinterBridgeServer
from app.api.ws_worker import ShopWebSocketWorker
from app.config import DesktopConfig
from app.printing.windows_spooler import (
    PrintOptions,
    PrinterInfo,
    check_capability_warnings,
    discover_windows_printers,
    print_document_to_windows_spooler,
)
from app.storage.local_cache import LocalQueueCache
from app.ui.preview_dialog import DocumentPreviewDialog
from app.ui.print_worker import PrintExecutionWorker
from app.ui.sound import play_notification_sound
from app.ui.styles import DARK_QSS, LIGHT_QSS

logger = logging.getLogger(__name__)


def _make_app_icon() -> QIcon:
    pm = QPixmap(64, 64)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor("#0B1324"))
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(4, 4, 56, 56, 14, 14)
    p.setBrush(QColor("#2563EB"))
    p.drawRoundedRect(14, 22, 36, 22, 4, 4)
    p.setBrush(QColor("#FFFFFF"))
    p.drawRect(20, 12, 24, 12)
    p.drawRect(20, 38, 24, 14)
    p.end()
    return QIcon(pm)


class KpiCard(QFrame):
    def __init__(self, title: str, value: str = "0") -> None:
        super().__init__()
        self.setProperty("class", "Card")
        self.setFrameShape(QFrame.StyledPanel)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(4)
        self.title_lbl = QLabel(title.upper())
        self.title_lbl.setStyleSheet("font-size: 10px; font-weight: 700; color: #64748B;")
        self.value_lbl = QLabel(value)
        self.value_lbl.setStyleSheet("font-size: 22px; font-weight: 800;")
        lay.addWidget(self.title_lbl)
        lay.addWidget(self.value_lbl)

    def set_value(self, value: str) -> None:
        self.value_lbl.setText(value)


class SmartPrinterMainWindow(QMainWindow):
    def __init__(
        self,
        *,
        api: SmartPrinterApiClient,
        config: DesktopConfig,
        cache: LocalQueueCache,
        user: Dict[str, Any],
        shop_id: str,
    ) -> None:
        super().__init__()
        self.api = api
        self.config = config
        self.cache = cache
        self.user = user
        self.shop_id = shop_id

        self.shop_detail: Optional[Dict[str, Any]] = None
        self.local_printers: List[PrinterInfo] = []
        self.cloud_printer_id_map: Dict[str, str] = {}
        self.active_requests: List[Dict[str, Any]] = []
        self.history_requests: List[Dict[str, Any]] = []
        self.is_online = False
        self._print_worker: Optional[PrintExecutionWorker] = None
        self._ws_worker: Optional[ShopWebSocketWorker] = None
        self._bridge: Optional[LocalPrinterBridgeServer] = None

        self.setWindowTitle("SmartPrinter Desktop — Printing Counter Control")
        self.setWindowIcon(_make_app_icon())
        self.resize(1260, 780)

        self._setup_tray()
        self._build_ui()
        self._apply_theme()

        # Start optional localhost bridge for web onboarding printer detection
        if self.config.local_bridge_enabled:
            self._bridge = LocalPrinterBridgeServer(port=self.config.local_bridge_port)
            self._bridge.start()

        # Periodic sync & heartbeat timer
        self._sync_timer = QTimer(self)
        self._sync_timer.setInterval(max(10, self.config.auto_sync_interval_seconds) * 1000)
        self._sync_timer.timeout.connect(self._periodic_sync)
        self._sync_timer.start()

        # Initial load
        self._refresh_local_printers(sync_cloud=True)
        self._refresh_all_data()
        self._start_websocket()

    def _setup_tray(self) -> None:
        self.tray = QSystemTrayIcon(_make_app_icon(), self)
        menu = QMenu()
        open_act = QAction("Open SmartPrinter", self)
        open_act.triggered.connect(self.showNormal)
        quit_act = QAction("Exit SmartPrinter", self)
        quit_act.triggered.connect(QApplication.instance().quit)
        menu.addAction(open_act)
        menu.addSeparator()
        menu.addAction(quit_act)
        self.tray.setContextMenu(menu)
        self.tray.setToolTip("SmartPrinter Desktop")
        self.tray.show()

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        outer = QHBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # Sidebar
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(220)
        sb_lay = QVBoxLayout(sidebar)
        sb_lay.setContentsMargins(14, 18, 14, 18)
        sb_lay.setSpacing(6)

        brand = QLabel("SmartPrinter")
        brand.setStyleSheet("color: #FFFFFF; font-size: 19px; font-weight: 800; padding: 6px 8px;")
        sb_lay.addWidget(brand)
        ver = QLabel("Windows Counter Edition")
        ver.setStyleSheet("color: #64748B; font-size: 11px; padding: 0 8px 12px 8px;")
        sb_lay.addWidget(ver)

        self.nav_buttons: List[QPushButton] = []
        nav_items = [
            "Dashboard & Queue",
            "Windows Printers",
            "Shop QR & Poster",
            "History & Billing",
            "Settings",
        ]
        for idx, label in enumerate(nav_items):
            btn = QPushButton(label)
            btn.clicked.connect(lambda _=False, i=idx: self._switch_page(i))
            sb_lay.addWidget(btn)
            self.nav_buttons.append(btn)

        sb_lay.addStretch()

        self.user_lbl = QLabel(f"{self.user.get('full_name', '')}\n{self.user.get('email', '')}")
        self.user_lbl.setStyleSheet("color: #94A3B8; font-size: 11px; padding: 8px;")
        sb_lay.addWidget(self.user_lbl)

        outer.addWidget(sidebar)

        # Right column: TopBar + Stacked Content
        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(0)

        topbar = QFrame()
        topbar.setObjectName("TopBar")
        topbar.setFixedHeight(58)
        tb_lay = QHBoxLayout(topbar)
        tb_lay.setContentsMargins(18, 0, 18, 0)

        self.shop_title_lbl = QLabel("Loading Shop...")
        self.shop_title_lbl.setStyleSheet("font-size: 15px; font-weight: 700;")
        tb_lay.addWidget(self.shop_title_lbl)
        tb_lay.addStretch()

        self.conn_badge = QLabel("Connecting...")
        self.conn_badge.setStyleSheet(
            "background:#FEF3C7; color:#92400E; border-radius:10px; padding:4px 10px; font-size:12px; font-weight:700;"
        )
        tb_lay.addWidget(self.conn_badge)

        refresh_btn = QPushButton("Sync Now")
        refresh_btn.setObjectName("SecondaryBtn")
        refresh_btn.clicked.connect(self._refresh_all_data)
        tb_lay.addWidget(refresh_btn)

        theme_btn = QPushButton("Theme")
        theme_btn.setObjectName("SecondaryBtn")
        theme_btn.clicked.connect(self._toggle_theme)
        tb_lay.addWidget(theme_btn)

        right.addWidget(topbar)

        self.pages = QStackedWidget()
        right.addWidget(self.pages, 1)

        self._build_dashboard_page()
        self._build_printers_page()
        self._build_qr_page()
        self._build_billing_page()
        self._build_settings_page()

        outer.addLayout(right, 1)
        self._switch_page(0)

    def _build_dashboard_page(self) -> None:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(14)

        # 6 KPI Cards
        kpi_grid = QGridLayout()
        kpi_grid.setSpacing(10)
        self.kpi_today = KpiCard("Requests Today", "0")
        self.kpi_pending = KpiCard("Pending Queue", "0")
        self.kpi_printing = KpiCard("Printing Now", "0")
        self.kpi_completed = KpiCard("Completed Today", "0")
        self.kpi_failed = KpiCard("Failed Today", "0")
        self.kpi_revenue = KpiCard("Today's Revenue", "INR 0.00")

        for i, card in enumerate(
            [
                self.kpi_today,
                self.kpi_pending,
                self.kpi_printing,
                self.kpi_completed,
                self.kpi_failed,
                self.kpi_revenue,
            ]
        ):
            kpi_grid.addWidget(card, 0, i)
        lay.addLayout(kpi_grid)

        # Target Printer Selector + Action Bar
        bar = QHBoxLayout()
        bar.addWidget(QLabel("Target Printer:"))
        self.printer_combo = QComboBox()
        self.printer_combo.setMinimumWidth(280)
        self.printer_combo.currentTextChanged.connect(self._on_printer_selected)
        bar.addWidget(self.printer_combo)

        self.printer_cap_lbl = QLabel("")
        self.printer_cap_lbl.setStyleSheet("color: #64748B; font-size: 12px;")
        bar.addWidget(self.printer_cap_lbl, 1)

        self.preview_btn = QPushButton("Preview")
        self.preview_btn.setObjectName("SecondaryBtn")
        self.preview_btn.clicked.connect(self._preview_selected_request)

        self.approve_btn = QPushButton("Approve & Print")
        self.approve_btn.setObjectName("PrimaryBtn")
        self.approve_btn.clicked.connect(self._approve_and_print_selected)

        self.reject_btn = QPushButton("Reject")
        self.reject_btn.setObjectName("DangerBtn")
        self.reject_btn.clicked.connect(self._reject_selected)

        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.setObjectName("SecondaryBtn")
        self.cancel_btn.clicked.connect(self._cancel_selected)

        self.retry_btn = QPushButton("Retry Failed")
        self.retry_btn.setObjectName("SecondaryBtn")
        self.retry_btn.clicked.connect(self._retry_selected)

        for b in [self.preview_btn, self.approve_btn, self.reject_btn, self.cancel_btn, self.retry_btn]:
            bar.addWidget(b)
        lay.addLayout(bar)

        # Live Queue Table
        self.queue_table = QTableWidget(0, 7)
        self.queue_table.setHorizontalHeaderLabels(
            ["Queue No.", "Documents", "Pages / Copies", "Options", "Price", "Status", "Customer / Note"]
        )
        self.queue_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.queue_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.queue_table.setSelectionMode(QTableWidget.SingleSelection)
        self.queue_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.queue_table.doubleClicked.connect(self._preview_selected_request)
        lay.addWidget(self.queue_table, 1)

        # Live Spooler Progress Strip
        self.spooler_status_lbl = QLabel("Ready — waiting for incoming QR print requests.")
        self.spooler_status_lbl.setStyleSheet(
            "background:#EFF6FF; color:#1E40AF; border:1px solid #BFDBFE; border-radius:8px; padding:8px 12px; font-weight:600;"
        )
        lay.addWidget(self.spooler_status_lbl)

        self.pages.addWidget(page)

    def _build_printers_page(self) -> None:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(12)

        hdr = QHBoxLayout()
        title = QLabel("Installed Windows Printers & Driver Capabilities")
        title.setStyleSheet("font-size: 17px; font-weight: 700;")
        hdr.addWidget(title)
        hdr.addStretch()

        detect_btn = QPushButton("Discover Printers & Sync Cloud")
        detect_btn.setObjectName("PrimaryBtn")
        detect_btn.clicked.connect(lambda: self._refresh_local_printers(sync_cloud=True))
        hdr.addWidget(detect_btn)
        lay.addLayout(hdr)

        self.printers_table = QTableWidget(0, 8)
        self.printers_table.setHorizontalHeaderLabels(
            ["Printer Name", "Driver", "Port", "Status", "Colour", "Duplex", "Paper Sizes", "Default"]
        )
        self.printers_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.printers_table.setEditTriggers(QTableWidget.NoEditTriggers)
        lay.addWidget(self.printers_table, 1)

        self.pages.addWidget(page)

    def _build_qr_page(self) -> None:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(14)

        title = QLabel("Shop Counter QR Code & Printable Poster")
        title.setStyleSheet("font-size: 17px; font-weight: 700;")
        lay.addWidget(title)

        body = QHBoxLayout()
        self.qr_img_lbl = QLabel("Loading Shop QR Code...")
        self.qr_img_lbl.setFixedSize(290, 290)
        self.qr_img_lbl.setAlignment(Qt.AlignCenter)
        self.qr_img_lbl.setStyleSheet(
            "background:#FFFFFF; border:1px solid #CBD5E1; border-radius:12px;"
        )
        body.addWidget(self.qr_img_lbl)

        controls = QVBoxLayout()
        controls.setSpacing(10)
        controls.addWidget(QLabel("Unique Customer Upload URL:"))
        self.qr_url_input = QLineEdit()
        self.qr_url_input.setReadOnly(True)
        controls.addWidget(self.qr_url_input)

        copy_btn = QPushButton("Copy Upload URL")
        copy_btn.setObjectName("SecondaryBtn")
        copy_btn.clicked.connect(self._copy_qr_url)

        save_png_btn = QPushButton("Download QR Code (PNG)")
        save_png_btn.setObjectName("SecondaryBtn")
        save_png_btn.clicked.connect(self._save_qr_png)

        save_pdf_btn = QPushButton("Download Printable Counter Poster (PDF)")
        save_pdf_btn.setObjectName("SecondaryBtn")
        save_pdf_btn.clicked.connect(self._save_qr_pdf)

        print_poster_btn = QPushButton("Print QR Poster Directly to Selected Printer")
        print_poster_btn.setObjectName("PrimaryBtn")
        print_poster_btn.clicked.connect(self._print_qr_poster_now)

        for b in [copy_btn, save_png_btn, save_pdf_btn, print_poster_btn]:
            controls.addWidget(b)
        controls.addStretch()
        body.addLayout(controls, 1)
        lay.addLayout(body)
        lay.addStretch()

        self.pages.addWidget(page)

    def _build_billing_page(self) -> None:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(12)

        hdr = QHBoxLayout()
        title = QLabel("Printing History & Billing Analytics")
        title.setStyleSheet("font-size: 17px; font-weight: 700;")
        hdr.addWidget(title)
        hdr.addStretch()

        csv_btn = QPushButton("Export CSV")
        csv_btn.setObjectName("SecondaryBtn")
        csv_btn.clicked.connect(self._export_csv)

        pdf_btn = QPushButton("Export PDF Report")
        pdf_btn.setObjectName("PrimaryBtn")
        pdf_btn.clicked.connect(self._export_pdf)

        mark_paid_btn = QPushButton("Mark Selected Paid")
        mark_paid_btn.setObjectName("SecondaryBtn")
        mark_paid_btn.clicked.connect(self._mark_history_paid)

        hdr.addWidget(mark_paid_btn)
        hdr.addWidget(csv_btn)
        hdr.addWidget(pdf_btn)
        lay.addLayout(hdr)

        grid = QGridLayout()
        self.bill_daily = KpiCard("Daily Earnings", "INR 0.00")
        self.bill_weekly = KpiCard("Weekly Earnings", "INR 0.00")
        self.bill_monthly = KpiCard("Monthly Earnings", "INR 0.00")
        self.bill_pages = KpiCard("Total Pages (B&W / Color)", "0")
        for i, c in enumerate([self.bill_daily, self.bill_weekly, self.bill_monthly, self.bill_pages]):
            grid.addWidget(c, 0, i)
        lay.addLayout(grid)

        self.history_table = QTableWidget(0, 7)
        self.history_table.setHorizontalHeaderLabels(
            ["Queue No.", "Created", "Documents", "Pages", "Amount", "Payment", "Status"]
        )
        self.history_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.history_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.history_table.setEditTriggers(QTableWidget.NoEditTriggers)
        lay.addWidget(self.history_table, 1)

        self.pages.addWidget(page)

    def _build_settings_page(self) -> None:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(14)

        title = QLabel("Shop Pricing, Privacy Retention & Desktop Settings")
        title.setStyleSheet("font-size: 17px; font-weight: 700;")
        lay.addWidget(title)

        form = QFormLayout()
        form.setSpacing(10)

        self.set_bw_price = QDoubleSpinBox()
        self.set_bw_price.setRange(0.0, 1000.0)
        self.set_bw_price.setDecimals(2)
        self.set_color_price = QDoubleSpinBox()
        self.set_color_price.setRange(0.0, 2000.0)
        self.set_color_price.setDecimals(2)
        self.set_retention = QSpinBox()
        self.set_retention.setRange(1, 720)
        self.set_delete_after_print = QCheckBox("Delete customer files immediately after successful print")
        self.set_sound_chk = QCheckBox("Play sound chime on new incoming print requests")
        self.set_sound_chk.setChecked(self.config.sound_enabled)

        form.addRow("B&W Price per Page:", self.set_bw_price)
        form.addRow("Colour Price per Page:", self.set_color_price)
        form.addRow("Document Retention (Hours):", self.set_retention)
        form.addRow("Privacy:", self.set_delete_after_print)
        form.addRow("Desktop Alerts:", self.set_sound_chk)
        lay.addLayout(form)

        btn_row = QHBoxLayout()
        save_btn = QPushButton("Save Shop & Desktop Settings")
        save_btn.setObjectName("PrimaryBtn")
        save_btn.clicked.connect(self._save_settings)
        btn_row.addWidget(save_btn)

        signout_btn = QPushButton("Sign Out")
        signout_btn.setObjectName("DangerBtn")
        signout_btn.clicked.connect(self._handle_signout)
        btn_row.addWidget(signout_btn)
        btn_row.addStretch()
        lay.addLayout(btn_row)
        lay.addStretch()

        self.pages.addWidget(page)

    def _switch_page(self, index: int) -> None:
        self.pages.setCurrentIndex(index)
        for i, btn in enumerate(self.nav_buttons):
            btn.setProperty("active", "true" if i == index else "false")
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        if index == 2:
            self._load_qr_preview()
        elif index == 3:
            self._load_billing_history()

    def _apply_theme(self) -> None:
        qss = DARK_QSS if self.config.theme == "dark" else LIGHT_QSS
        QApplication.instance().setStyleSheet(qss)

    def _toggle_theme(self) -> None:
        self.config.theme = "dark" if self.config.theme == "light" else "light"
        self.config.save()
        self._apply_theme()

    # --- WebSocket & Offline Synchronization ---

    def _start_websocket(self) -> None:
        self._stop_websocket()
        self._ws_worker = ShopWebSocketWorker(
            self.config.api_base_url,
            self.shop_id,
            lambda: self.api.access_token,
        )
        self._ws_worker.connection_changed.connect(self._on_connection_changed)
        self._ws_worker.request_created.connect(self._on_ws_request_created)
        self._ws_worker.request_updated.connect(lambda _data: self._refresh_queue_and_stats())
        self._ws_worker.start()

    def _stop_websocket(self) -> None:
        if self._ws_worker is not None:
            self._ws_worker.stop()
            self._ws_worker.wait(2000)
            self._ws_worker = None

    def _on_connection_changed(self, connected: bool, label: str) -> None:
        self.is_online = connected
        if connected:
            self.conn_badge.setText(f"● {label}")
            self.conn_badge.setStyleSheet(
                "background:#DCFCE7; color:#166534; border-radius:10px; padding:4px 10px; font-size:12px; font-weight:700;"
            )
            self._flush_offline_sync_queue()
            self._refresh_queue_and_stats()
        else:
            self.conn_badge.setText(f"● {label}")
            self.conn_badge.setStyleSheet(
                "background:#FEE2E2; color:#991B1B; border-radius:10px; padding:4px 10px; font-size:12px; font-weight:700;"
            )

    def _on_ws_request_created(self, data: Dict[str, Any]) -> None:
        qno = data.get("queue_number", "New Request")
        doc = data.get("document_name", "Document")
        copies = data.get("total_copies", 1)
        color = data.get("color_mode", "B&W")
        price = f"{data.get('currency', 'INR')} {data.get('estimated_price', '0.00')}"
        msg = f"{doc} • {copies} copy(s) • {color} • {price}"

        if self.config.sound_enabled:
            play_notification_sound()
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray.showMessage(f"SmartPrinter: {qno}", msg, QSystemTrayIcon.Information, 7000)
        self.spooler_status_lbl.setText(f"New print request received: {qno} — {msg}")
        self._refresh_queue_and_stats()

    def _periodic_sync(self) -> None:
        self._flush_offline_sync_queue()
        try:
            self.api.send_heartbeat(self.shop_id, [p.to_api_dict() for p in self.local_printers])
        except DesktopApiError:
            pass
        self._refresh_queue_and_stats()

    def _flush_offline_sync_queue(self) -> None:
        actions = self.cache.list_pending_sync_actions(self.shop_id)
        for item in actions:
            try:
                if item["action_type"] == "create_job":
                    self.api.create_print_job(self.shop_id, item["request_id"], item["payload"])
                elif item["action_type"] == "update_job":
                    payload = dict(item["payload"])
                    job_id = payload.pop("job_id")
                    self.api.update_print_job(self.shop_id, item["request_id"], job_id, payload)
                self.cache.remove_sync_action(item["id"])
            except DesktopApiError:
                self.cache.increment_sync_attempt(item["id"])
                break

    # --- Data Loading ---

    def _refresh_local_printers(self, sync_cloud: bool = False) -> None:
        try:
            self.local_printers = discover_windows_printers()
        except Exception as exc:
            logger.warning("Windows printer discovery failed: %s", exc)
            self.local_printers = []

        self.printer_combo.blockSignals(True)
        self.printer_combo.clear()
        for p in self.local_printers:
            self.printer_combo.addItem(p.system_name)
        if self.config.selected_printer_name:
            idx = self.printer_combo.findText(self.config.selected_printer_name)
            if idx >= 0:
                self.printer_combo.setCurrentIndex(idx)
        self.printer_combo.blockSignals(False)
        self._on_printer_selected(self.printer_combo.currentText())

        self.printers_table.setRowCount(len(self.local_printers))
        for row, p in enumerate(self.local_printers):
            vals = [
                p.system_name,
                p.driver_name,
                p.port_name,
                p.status_text,
                "Yes" if p.supports_color else "Mono Only",
                "Yes" if p.supports_duplex else "Single-Sided",
                ", ".join(p.supported_paper_sizes),
                "Default" if p.is_default else "",
            ]
            for col, val in enumerate(vals):
                self.printers_table.setItem(row, col, QTableWidgetItem(val))

        if sync_cloud and self.local_printers:
            try:
                synced = self.api.sync_printers(
                    self.shop_id, [p.to_api_dict() for p in self.local_printers]
                )
                self.cloud_printer_id_map = {p["system_name"]: p["id"] for p in synced}
            except DesktopApiError as exc:
                logger.warning("Could not sync printers to cloud (offline?): %s", exc)

    def _on_printer_selected(self, name: str) -> None:
        p = self._get_selected_printer()
        if p is None:
            self.printer_cap_lbl.setText("No Windows printer selected")
            return
        self.config.selected_printer_name = p.system_name
        self.config.save()
        self.printer_cap_lbl.setText(
            f"{p.status_text} • {'Colour' if p.supports_color else 'Mono'} • "
            f"{'Duplex' if p.supports_duplex else 'Simplex'} • {', '.join(p.supported_paper_sizes)}"
        )

    def _get_selected_printer(self) -> Optional[PrinterInfo]:
        cur = self.printer_combo.currentText()
        for p in self.local_printers:
            if p.system_name == cur:
                return p
        return self.local_printers[0] if self.local_printers else None

    def _refresh_all_data(self) -> None:
        try:
            self.shop_detail = self.api.get_shop(self.shop_id)
            self.shop_title_lbl.setText(
                f"{self.shop_detail['name']} ({self.shop_detail['city']})"
            )
            self.qr_url_input.setText(self.shop_detail.get("customer_upload_url", ""))
            s = self.shop_detail["settings"]
            self.set_bw_price.setValue(float(s["bw_price_per_page"]))
            self.set_color_price.setValue(float(s["color_price_per_page"]))
            self.set_retention.setValue(int(s["retention_hours"]))
            self.set_delete_after_print.setChecked(bool(s["delete_after_print"]))
            for p in self.shop_detail.get("printers", []):
                self.cloud_printer_id_map[p["system_name"]] = p["id"]
        except DesktopApiError as exc:
            logger.warning("Offline / failed fetching shop detail: %s", exc)
        self._refresh_queue_and_stats()

    def _refresh_queue_and_stats(self) -> None:
        try:
            stats = self.api.get_dashboard_stats(self.shop_id)
            cur = stats.get("currency", "INR")
            self.kpi_today.set_value(str(stats["total_requests_today"]))
            self.kpi_pending.set_value(str(stats["pending_requests"]))
            self.kpi_printing.set_value(str(stats["currently_printing"]))
            self.kpi_completed.set_value(str(stats["completed_requests_today"]))
            self.kpi_failed.set_value(str(stats["failed_requests_today"]))
            self.kpi_revenue.set_value(f"{cur} {stats['today_revenue']}")

            reqs = self.api.list_requests(self.shop_id, active_only=True)
            self.active_requests = reqs
            self.cache.upsert_requests(self.shop_id, reqs)
        except DesktopApiError:
            # Offline resilience: keep displaying locally cached pending requests!
            self.active_requests = self.cache.get_cached_requests(self.shop_id, active_only=True)
            self.spooler_status_lbl.setText(
                f"Offline mode — displaying {len(self.active_requests)} locally cached request(s). Will sync when online."
            )

        self._render_queue_table()

    def _render_queue_table(self) -> None:
        self.queue_table.setRowCount(len(self.active_requests))
        for row, req in enumerate(self.active_requests):
            docs = req.get("documents", [])
            doc_str = ", ".join(d["original_filename"] for d in docs) or "(No files)"
            opt_parts = []
            if docs:
                d0 = docs[0]
                opt_parts.append("Colour" if d0["color_mode"] == "color" else "B&W")
                opt_parts.append("Duplex" if d0["sides"] == "double" else "Single")
                opt_parts.append(d0["paper_size"])
                if d0.get("page_range", "all") != "all":
                    opt_parts.append(f"pg:{d0['page_range']}")
            note_bits = [b for b in [req.get("customer_name"), req.get("customer_note")] if b]
            vals = [
                req["queue_number"],
                doc_str,
                f"{req['total_pages']} pg / {req['total_copies']} copy(s)",
                " • ".join(opt_parts),
                f"{req.get('currency', 'INR')} {req.get('final_price') or req['estimated_price']}",
                req["status"],
                " — ".join(note_bits),
            ]
            for col, val in enumerate(vals):
                self.queue_table.setItem(row, col, QTableWidgetItem(val))

    def _selected_request(self) -> Optional[Dict[str, Any]]:
        row = self.queue_table.currentRow()
        if row < 0 or row >= len(self.active_requests):
            QMessageBox.information(self, "Select Request", "Please select a print request from the queue first.")
            return None
        return self.active_requests[row]

    # --- Queue Actions: Preview, Approve & Print, Reject, Cancel, Retry ---

    def _preview_selected_request(self) -> None:
        req = self._selected_request()
        if req is None:
            return
        docs = req.get("documents", [])
        if not docs:
            QMessageBox.warning(self, "No Documents", "This request contains no documents.")
            return
        doc = docs[0]
        if doc.get("is_deleted"):
            QMessageBox.information(self, "Purged", "Document has already been purged per retention policy.")
            return
        try:
            raw = self.api.download_document_bytes(self.shop_id, req["id"], doc["id"])
        except DesktopApiError as exc:
            QMessageBox.critical(self, "Download Failed", str(exc))
            return

        printer = self._get_selected_printer()
        warnings: List[str] = []
        if printer is not None:
            warnings = check_capability_warnings(
                printer,
                PrintOptions(
                    copies=int(doc.get("copies", 1)),
                    color_mode=doc.get("color_mode", "bw"),
                    sides=doc.get("sides", "single"),
                    paper_size=doc.get("paper_size", "A4"),
                    page_range=doc.get("page_range", "all"),
                    orientation=doc.get("orientation", "portrait"),
                ),
            )
        try:
            dlg = DocumentPreviewDialog(
                queue_number=req["queue_number"],
                filename=doc["original_filename"],
                file_extension=doc["file_extension"],
                raw_bytes=raw,
                page_range=doc.get("page_range", "all"),
                copies=int(doc.get("copies", 1)),
                color_mode=doc.get("color_mode", "bw"),
                sides=doc.get("sides", "single"),
                paper_size=doc.get("paper_size", "A4"),
                capability_warnings=warnings,
                allow_print_action=req["status"] in ("WAITING_APPROVAL", "APPROVED"),
                parent=self,
            )
            if dlg.exec() == DocumentPreviewDialog.Accepted and dlg.print_requested:
                self._start_print_job(req)
        except Exception as exc:
            QMessageBox.critical(self, "Preview Error", f"Unable to render preview: {exc}")

    def _approve_and_print_selected(self) -> None:
        req = self._selected_request()
        if req is not None:
            self._start_print_job(req)

    def _start_print_job(self, req: Dict[str, Any]) -> None:
        if self._print_worker is not None and self._print_worker.isRunning():
            QMessageBox.information(self, "Printer Busy", "Another print job is currently spooling. Please wait.")
            return

        printer = self._get_selected_printer()
        if printer is None:
            QMessageBox.critical(
                self, "No Printer", "No installed Windows printers were detected on this computer."
            )
            return

        # Never silently ignore unsupported driver settings!
        all_warnings: List[str] = []
        for doc in req.get("documents", []):
            all_warnings.extend(
                check_capability_warnings(
                    printer,
                    PrintOptions(
                        copies=int(doc.get("copies", 1)),
                        color_mode=doc.get("color_mode", "bw"),
                        sides=doc.get("sides", "single"),
                        paper_size=doc.get("paper_size", "A4"),
                        page_range=doc.get("page_range", "all"),
                        orientation=doc.get("orientation", "portrait"),
                    ),
                )
            )
        unique_warnings = list(dict.fromkeys(all_warnings))
        if unique_warnings:
            ans = QMessageBox.warning(
                self,
                "Printer Capability Warning",
                "The selected printer reported capability differences:\n\n• "
                + "\n• ".join(unique_warnings)
                + "\n\nDo you want to proceed printing on '"
                + printer.system_name
                + "' anyway?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if ans != QMessageBox.Yes:
                return

        self.approve_btn.setEnabled(False)
        self._print_worker = PrintExecutionWorker(
            api=self.api,
            cache=self.cache,
            shop_id=self.shop_id,
            request_data=req,
            printer=printer,
            printer_db_id=self.cloud_printer_id_map.get(printer.system_name),
        )
        self._print_worker.progress.connect(self.spooler_status_lbl.setText)
        self._print_worker.finished_result.connect(self._on_print_finished)
        self._print_worker.start()

    def _on_print_finished(self, ok: bool, message: str) -> None:
        self.approve_btn.setEnabled(True)
        self.spooler_status_lbl.setText(message)
        if not ok:
            QMessageBox.warning(self, "Printing Issue", message)
        self._refresh_queue_and_stats()

    def _reject_selected(self) -> None:
        req = self._selected_request()
        if req is None:
            return
        reason, ok = QInputDialog.getText(
            self,
            f"Reject {req['queue_number']}",
            "Enter rejection reason (visible to customer):",
            text="File formatting issue — please re-upload",
        )
        if ok and reason.strip():
            try:
                self.api.reject_request(self.shop_id, req["id"], reason.strip())
                self.spooler_status_lbl.setText(f"Rejected {req['queue_number']}.")
                self._refresh_queue_and_stats()
            except DesktopApiError as exc:
                QMessageBox.critical(self, "Reject Failed", str(exc))

    def _cancel_selected(self) -> None:
        req = self._selected_request()
        if req is None:
            return
        try:
            self.api.cancel_request(self.shop_id, req["id"])
            self.spooler_status_lbl.setText(f"Cancelled {req['queue_number']}.")
            self._refresh_queue_and_stats()
        except DesktopApiError as exc:
            QMessageBox.critical(self, "Cancel Failed", str(exc))

    def _retry_selected(self) -> None:
        req = self._selected_request()
        if req is None:
            return
        try:
            self.api.retry_request(self.shop_id, req["id"])
            self.spooler_status_lbl.setText(f"Queued {req['queue_number']} for retry.")
            self._refresh_queue_and_stats()
        except DesktopApiError as exc:
            QMessageBox.critical(self, "Retry Failed", str(exc))

    # --- QR Code Page Actions ---

    def _load_qr_preview(self) -> None:
        try:
            png_bytes = self.api.download_qr_png(self.shop_id)
            pm = QPixmap()
            pm.loadFromData(QByteArray(png_bytes), "PNG")
            self.qr_img_lbl.setPixmap(
                pm.scaled(265, 265, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            )
        except DesktopApiError as exc:
            self.qr_img_lbl.setText(f"Unable to load QR:\n{exc}")

    def _copy_qr_url(self) -> None:
        QApplication.clipboard().setText(self.qr_url_input.text())
        self.spooler_status_lbl.setText("Customer QR upload URL copied to clipboard.")

    def _save_qr_png(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Save QR PNG", "smartprinter-qr.png", "PNG (*.png)")
        if not path:
            return
        try:
            Path(path).write_bytes(self.api.download_qr_png(self.shop_id))
            QMessageBox.information(self, "Saved", f"QR PNG saved to {path}")
        except Exception as exc:
            QMessageBox.critical(self, "Save Error", str(exc))

    def _save_qr_pdf(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Save QR Poster PDF", "smartprinter-poster.pdf", "PDF (*.pdf)")
        if not path:
            return
        try:
            Path(path).write_bytes(self.api.download_qr_poster_pdf(self.shop_id))
            QMessageBox.information(self, "Saved", f"Printable QR Poster PDF saved to {path}")
        except Exception as exc:
            QMessageBox.critical(self, "Save Error", str(exc))

    def _print_qr_poster_now(self) -> None:
        printer = self._get_selected_printer()
        if printer is None:
            QMessageBox.warning(self, "No Printer", "No Windows printer is available.")
            return
        try:
            pdf_bytes = self.api.download_qr_poster_pdf(self.shop_id)
            res = print_document_to_windows_spooler(
                printer,
                pdf_bytes,
                "pdf",
                PrintOptions(copies=1, color_mode="color", sides="single", paper_size="A4"),
                job_title="SmartPrinter Shop QR Poster",
            )
            if res.spooler_status == "FAILED":
                QMessageBox.critical(self, "Print Poster Failed", res.error_message or "Unknown error")
            else:
                QMessageBox.information(
                    self,
                    "QR Poster Submitted",
                    f"QR Counter Poster submitted to '{printer.system_name}' (Spooler Job ID: {res.windows_spooler_job_id or 'N/A'}).",
                )
        except Exception as exc:
            QMessageBox.critical(self, "Error", str(exc))

    # --- Billing & History Actions ---

    def _load_billing_history(self) -> None:
        try:
            analytics = self.api.get_analytics(self.shop_id)
            cur = analytics["currency"]
            self.bill_daily.set_value(f"{cur} {analytics['daily_earnings']}")
            self.bill_weekly.set_value(f"{cur} {analytics['weekly_earnings']}")
            self.bill_monthly.set_value(f"{cur} {analytics['monthly_earnings']}")
            self.bill_pages.set_value(
                f"{analytics['total_printing_pages']} ({analytics['bw_page_count']} / {analytics['color_page_count']})"
            )

            self.history_requests = self.api.list_requests(self.shop_id, active_only=False)
            self.history_table.setRowCount(len(self.history_requests))
            for row, r in enumerate(self.history_requests):
                docs = ", ".join(d["original_filename"] for d in r.get("documents", []))
                vals = [
                    r["queue_number"],
                    r["created_at"][:19].replace("T", " "),
                    docs,
                    str(r["total_pages"]),
                    f"{cur} {r.get('final_price') or r['estimated_price']}",
                    r.get("payment_status", "pending").upper(),
                    r["status"],
                ]
                for col, val in enumerate(vals):
                    self.history_table.setItem(row, col, QTableWidgetItem(val))
        except DesktopApiError as exc:
            QMessageBox.warning(self, "Billing Unavailable", str(exc))

    def _mark_history_paid(self) -> None:
        row = self.history_table.currentRow()
        if row < 0 or row >= len(self.history_requests):
            return
        req = self.history_requests[row]
        try:
            self.api.record_payment(
                self.shop_id,
                req["id"],
                {
                    "amount": str(req.get("final_price") or req["estimated_price"]),
                    "method": "cash",
                    "status": "paid",
                },
            )
            self._load_billing_history()
        except DesktopApiError as exc:
            QMessageBox.critical(self, "Payment Error", str(exc))

    def _export_csv(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Export Billing CSV", "smartprinter-billing.csv", "CSV (*.csv)")
        if not path:
            return
        try:
            Path(path).write_bytes(self.api.export_csv(self.shop_id))
            QMessageBox.information(self, "Exported", f"CSV saved to {path}")
        except Exception as exc:
            QMessageBox.critical(self, "Export Error", str(exc))

    def _export_pdf(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Export Billing PDF", "smartprinter-billing.pdf", "PDF (*.pdf)")
        if not path:
            return
        try:
            Path(path).write_bytes(self.api.export_pdf(self.shop_id))
            QMessageBox.information(self, "Exported", f"PDF report saved to {path}")
        except Exception as exc:
            QMessageBox.critical(self, "Export Error", str(exc))

    # --- Settings Actions ---

    def _save_settings(self) -> None:
        self.config.sound_enabled = self.set_sound_chk.isChecked()
        self.config.save()
        try:
            self.api.update_shop_settings(
                self.shop_id,
                {
                    "bw_price_per_page": f"{self.set_bw_price.value():.2f}",
                    "color_price_per_page": f"{self.set_color_price.value():.2f}",
                    "retention_hours": self.set_retention.value(),
                    "delete_after_print": self.set_delete_after_print.isChecked(),
                    "notify_sound_enabled": self.config.sound_enabled,
                },
            )
            QMessageBox.information(self, "Settings Saved", "Shop and desktop settings updated.")
        except DesktopApiError as exc:
            QMessageBox.warning(self, "Partial Save", f"Local settings saved, cloud update failed: {exc}")

    def _handle_signout(self) -> None:
        self._stop_websocket()
        self.api.logout()
        self.config.refresh_token = ""
        self.config.save()
        self.close()

    def closeEvent(self, event) -> None:
        self._sync_timer.stop()
        self._stop_websocket()
        if self._bridge is not None:
            self._bridge.stop()
        self.tray.hide()
        self.api.close()
        super().closeEvent(event)
