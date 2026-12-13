import base64
import json
import logging
import os
from dataclasses import asdict, dataclass
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


def get_app_data_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    root = Path(base) / "SmartPrinter"
    root.mkdir(parents=True, exist_ok=True)
    return root


def configure_desktop_logging() -> Path:
    log_dir = get_app_data_dir() / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "smartprinter_desktop.log"
    root = logging.getLogger()
    if not root.handlers:
        root.setLevel(logging.INFO)
        fmt = logging.Formatter("%(asctime)s | %(levelname)-8s | %(name)s | %(message)s")
        fh = RotatingFileHandler(log_file, maxBytes=5 * 1024 * 1024, backupCount=3, encoding="utf-8")
        fh.setFormatter(fmt)
        root.addHandler(fh)
        sh = logging.StreamHandler()
        sh.setFormatter(fmt)
        root.addHandler(sh)
    return log_file


def _dpapi_protect(plaintext: str) -> str:
    if not plaintext:
        return ""
    try:
        import win32crypt  # type: ignore

        blob = win32crypt.CryptProtectData(plaintext.encode("utf-8"), "SmartPrinterToken", None, None, None, 0)
        return "dpapi:" + base64.b64encode(blob).decode("ascii")
    except Exception:
        return "plain:" + base64.b64encode(plaintext.encode("utf-8")).decode("ascii")


def _dpapi_unprotect(encoded: str) -> str:
    if not encoded:
        return ""
    try:
        if encoded.startswith("dpapi:"):
            import win32crypt  # type: ignore

            raw = base64.b64decode(encoded[6:])
            _, decrypted = win32crypt.CryptUnprotectData(raw, None, None, None, 0)
            return decrypted.decode("utf-8")
        if encoded.startswith("plain:"):
            return base64.b64decode(encoded[6:]).decode("utf-8")
        return encoded
    except Exception:
        return ""


@dataclass
class DesktopConfig:
    api_base_url: str = "http://127.0.0.1:8000"
    theme: str = "light"
    sound_enabled: bool = True
    local_bridge_enabled: bool = True
    local_bridge_port: int = 47891
    selected_shop_id: Optional[str] = None
    selected_printer_name: Optional[str] = None
    saved_email: str = ""
    protected_refresh_token: str = ""
    auto_sync_interval_seconds: int = 20

    @property
    def refresh_token(self) -> str:
        return _dpapi_unprotect(self.protected_refresh_token)

    @refresh_token.setter
    def refresh_token(self, value: str) -> None:
        self.protected_refresh_token = _dpapi_protect(value) if value else ""

    @classmethod
    def config_path(cls) -> Path:
        return get_app_data_dir() / "config.json"

    @classmethod
    def load(cls) -> "DesktopConfig":
        path = cls.config_path()
        if not path.exists():
            return cls()
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            valid_fields = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
            return cls(**valid_fields)
        except Exception as exc:
            logger.warning("Could not load config.json (%s); using defaults.", exc)
            return cls()

    def save(self) -> None:
        path = self.config_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")
