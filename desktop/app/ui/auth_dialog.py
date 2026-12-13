from typing import Any, Dict, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from app.api.client import DesktopApiError, SmartPrinterApiClient
from app.config import DesktopConfig
from app.printing.windows_spooler import discover_windows_printers


class AuthDialog(QDialog):
    """Commercial Sign-In & Quick Shop Registration dialog for SmartPrinter Desktop."""

    def __init__(self, api: SmartPrinterApiClient, config: DesktopConfig, parent=None) -> None:
        super().__init__(parent)
        self.api = api
        self.config = config
        self.auth_result: Optional[Dict[str, Any]] = None

        self.setWindowTitle("SmartPrinter Desktop — Sign In or Register Shop")
        self.setMinimumWidth(520)

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(14)

        title = QLabel("SmartPrinter Desktop")
        title.setStyleSheet("font-size: 22px; font-weight: 800; color: #0B1324;")
        subtitle = QLabel("Connect your Windows printing counter to live customer QR queues.")
        subtitle.setStyleSheet("color: #475569; font-size: 13px;")
        root.addWidget(title)
        root.addWidget(subtitle)

        # Server URL bar
        srv_row = QHBoxLayout()
        srv_row.addWidget(QLabel("Server URL:"))
        self.server_input = QLineEdit(config.api_base_url)
        self.server_input.setPlaceholderText("http://127.0.0.1:8000")
        srv_row.addWidget(self.server_input)
        root.addLayout(srv_row)

        self.tabs = QTabWidget()
        root.addWidget(self.tabs)

        # Tab 1: Login
        login_tab = QWidget()
        lf = QFormLayout(login_tab)
        lf.setSpacing(10)
        self.login_email = QLineEdit(config.saved_email)
        self.login_email.setPlaceholderText("owner@myshop.in")
        self.login_pwd = QLineEdit()
        self.login_pwd.setEchoMode(QLineEdit.Password)
        self.login_pwd.setPlaceholderText("Enter password")
        lf.addRow("Business Email:", self.login_email)
        lf.addRow("Password:", self.login_pwd)

        self.login_btn = QPushButton("Sign In to Shop Counter")
        self.login_btn.setObjectName("PrimaryBtn")
        self.login_btn.clicked.connect(self._handle_login)
        lf.addRow(self.login_btn)
        self.tabs.addTab(login_tab, "Shop Sign In")

        # Tab 2: Register New Shop
        reg_tab = QWidget()
        rf = QFormLayout(reg_tab)
        rf.setSpacing(8)
        self.reg_shop_name = QLineEdit()
        self.reg_owner_name = QLineEdit()
        self.reg_email = QLineEdit()
        self.reg_mobile = QLineEdit()
        self.reg_address = QLineEdit()
        self.reg_city = QLineEdit()
        self.reg_state = QLineEdit()
        self.reg_pincode = QLineEdit()
        self.reg_pwd = QLineEdit()
        self.reg_pwd.setEchoMode(QLineEdit.Password)
        self.reg_confirm = QLineEdit()
        self.reg_confirm.setEchoMode(QLineEdit.Password)

        rf.addRow("Shop Name *:", self.reg_shop_name)
        rf.addRow("Owner Name *:", self.reg_owner_name)
        rf.addRow("Business Email *:", self.reg_email)
        rf.addRow("Mobile Number *:", self.reg_mobile)
        rf.addRow("Address *:", self.reg_address)
        rf.addRow("City *:", self.reg_city)
        rf.addRow("State *:", self.reg_state)
        rf.addRow("Pincode *:", self.reg_pincode)
        rf.addRow("Password *:", self.reg_pwd)
        rf.addRow("Confirm Password *:", self.reg_confirm)

        self.reg_btn = QPushButton("Register Shop & Auto-Sync Windows Printers")
        self.reg_btn.setObjectName("PrimaryBtn")
        self.reg_btn.clicked.connect(self._handle_register)
        rf.addRow(self.reg_btn)
        self.tabs.addTab(reg_tab, "Register New Shop")

        self.status_lbl = QLabel("")
        self.status_lbl.setWordWrap(True)
        self.status_lbl.setStyleSheet("color: #DC2626; font-weight: 600;")
        root.addWidget(self.status_lbl)

    def _apply_server(self) -> None:
        url = self.server_input.text().strip() or "http://127.0.0.1:8000"
        self.api.set_base_url(url)
        self.config.api_base_url = url

    def _handle_login(self) -> None:
        self.status_lbl.setText("")
        self._apply_server()
        email = self.login_email.text().strip()
        pwd = self.login_pwd.text()
        if not email or not pwd:
            self.status_lbl.setText("Please enter both email and password.")
            return
        self.login_btn.setEnabled(False)
        try:
            res = self.api.login(email, pwd)
            user = res["user"]
            if not user.get("shops"):
                self.status_lbl.setText("This account has no shop assigned. Use a shop owner/staff login.")
                return
            self.config.saved_email = email
            self.config.refresh_token = res["refresh_token"]
            self.config.selected_shop_id = user["shops"][0]["shop_id"]
            self.config.save()
            self.auth_result = res
            self.accept()
        except DesktopApiError as exc:
            self.status_lbl.setText(str(exc))
        finally:
            self.login_btn.setEnabled(True)

    def _handle_register(self) -> None:
        self.status_lbl.setText("")
        self._apply_server()
        payload = {
            "shop_name": self.reg_shop_name.text().strip(),
            "owner_name": self.reg_owner_name.text().strip(),
            "business_email": self.reg_email.text().strip(),
            "mobile_number": self.reg_mobile.text().strip(),
            "address": self.reg_address.text().strip(),
            "city": self.reg_city.text().strip(),
            "state": self.reg_state.text().strip(),
            "pincode": self.reg_pincode.text().strip(),
            "password": self.reg_pwd.text(),
            "confirm_password": self.reg_confirm.text(),
        }
        if payload["password"] != payload["confirm_password"]:
            self.status_lbl.setText("Passwords do not match.")
            return
        self.reg_btn.setEnabled(False)
        try:
            res = self.api.register_shop(payload)
            shop_id = res["user"]["shops"][0]["shop_id"]
            # Automatically verify in dev if code returned and sync detected Windows printers!
            try:
                detected = [p.to_api_dict() for p in discover_windows_printers()]
                if detected:
                    self.api.sync_printers(shop_id, detected)
            except Exception:
                pass

            self.config.saved_email = payload["business_email"]
            self.config.refresh_token = res["refresh_token"]
            self.config.selected_shop_id = shop_id
            self.config.save()

            dev_code = res.get("verification_code_dev")
            if dev_code:
                QMessageBox.information(
                    self,
                    "Shop Registered",
                    f"Shop registered successfully!\nVerification code (dev): {dev_code}",
                )
            self.auth_result = res
            self.accept()
        except DesktopApiError as exc:
            self.status_lbl.setText(str(exc))
        finally:
            self.reg_btn.setEnabled(True)
