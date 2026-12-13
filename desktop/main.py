import sys
from pathlib import Path

# Ensure `desktop/` is on sys.path both in source and PyInstaller frozen bundles
if not getattr(sys, "frozen", False):
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from PySide6.QtWidgets import QApplication

from app.api.client import DesktopApiError, SmartPrinterApiClient
from app.config import DesktopConfig, configure_desktop_logging
from app.storage.local_cache import LocalQueueCache
from app.ui.auth_dialog import AuthDialog
from app.ui.main_window import SmartPrinterMainWindow
from app.ui.styles import DARK_QSS, LIGHT_QSS


def main() -> int:
    configure_desktop_logging()
    config = DesktopConfig.load()
    cache = LocalQueueCache()

    app = QApplication(sys.argv)
    app.setApplicationName("SmartPrinter Desktop")
    app.setOrganizationName("SmartPrinter")
    app.setStyleSheet(DARK_QSS if config.theme == "dark" else LIGHT_QSS)

    api = SmartPrinterApiClient(config.api_base_url)

    user = None
    shop_id = config.selected_shop_id

    # Attempt seamless token restore on launch
    saved_refresh = config.refresh_token
    if saved_refresh:
        try:
            refreshed = api.refresh_session(saved_refresh)
            user = refreshed["user"]
            config.refresh_token = refreshed["refresh_token"]
            if user.get("shops"):
                valid_ids = {s["shop_id"] for s in user["shops"]}
                if shop_id not in valid_ids:
                    shop_id = user["shops"][0]["shop_id"]
                config.selected_shop_id = shop_id
                config.save()
            else:
                user = None
        except DesktopApiError:
            user = None

    if user is None or not shop_id:
        dlg = AuthDialog(api, config)
        if dlg.exec() != AuthDialog.Accepted or not dlg.auth_result:
            api.close()
            return 0
        user = dlg.auth_result["user"]
        shop_id = config.selected_shop_id or user["shops"][0]["shop_id"]

    window = SmartPrinterMainWindow(
        api=api,
        config=config,
        cache=cache,
        user=user,
        shop_id=shop_id,
    )
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
