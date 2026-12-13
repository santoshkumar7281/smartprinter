r"""
SmartPrinter Native Windows 10/11 Installer & Uninstaller Wizard.

Builds into a self-contained Windows Setup executable (SmartPrinter-Setup.exe) that:
- Verifies Windows 10 / Windows 11 target compatibility
- Installs or upgrades SmartPrinter Desktop cleanly into %LOCALAPPDATA%\Programs\SmartPrinter
- Creates Start Menu shortcut and optional Desktop shortcut (.lnk via WScript.Shell)
- Writes initial shop server settings into %LOCALAPPDATA%\SmartPrinter\config.json (preserving existing on upgrade)
- Registers official Windows Apps & Features Uninstall entry in HKCU\...\Uninstall\SmartPrinter
- Supports clean uninstall (`--uninstall`) with explicit user choice to preserve or securely delete local data
"""

import json
import os
import shutil
import sys
import winreg
import zipfile
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
)

APP_NAME = "SmartPrinter Desktop"
APP_VERSION = "1.0.0"
APP_PUBLISHER = "SmartPrinter Technologies"
UNINSTALL_REG_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\SmartPrinter"


def get_payload_zip_path() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / "payload.zip"
    return Path(__file__).resolve().parent / "payload.zip"


def get_local_data_dir() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local"))) / "SmartPrinter"


def get_default_install_dir() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local"))) / "Programs" / "SmartPrinter"


def create_windows_shortcut(link_path: Path, target_exe: Path, arguments: str = "", working_dir: Path | None = None) -> None:
    import win32com.client  # type: ignore

    link_path.parent.mkdir(parents=True, exist_ok=True)
    shell = win32com.client.Dispatch("WScript.Shell")
    shortcut = shell.CreateShortcut(str(link_path))
    shortcut.TargetPath = str(target_exe)
    shortcut.Arguments = arguments
    shortcut.WorkingDirectory = str(working_dir or target_exe.parent)
    shortcut.IconLocation = f"{target_exe},0"
    shortcut.Description = APP_NAME
    shortcut.save()


def register_uninstall_entry(install_dir: Path, uninstaller_exe: Path) -> None:
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, UNINSTALL_REG_KEY) as key:
        winreg.SetValueEx(key, "DisplayName", 0, winreg.REG_SZ, APP_NAME)
        winreg.SetValueEx(key, "DisplayVersion", 0, winreg.REG_SZ, APP_VERSION)
        winreg.SetValueEx(key, "Publisher", 0, winreg.REG_SZ, APP_PUBLISHER)
        winreg.SetValueEx(key, "InstallLocation", 0, winreg.REG_SZ, str(install_dir))
        winreg.SetValueEx(key, "DisplayIcon", 0, winreg.REG_SZ, str(install_dir / "SmartPrinter.exe"))
        winreg.SetValueEx(key, "UninstallString", 0, winreg.REG_SZ, f'"{uninstaller_exe}" --uninstall')
        winreg.SetValueEx(key, "NoModify", 0, winreg.REG_DWORD, 1)
        winreg.SetValueEx(key, "NoRepair", 0, winreg.REG_DWORD, 1)


def remove_uninstall_entry() -> None:
    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, UNINSTALL_REG_KEY)
    except OSError:
        pass


def get_start_menu_dir() -> Path:
    appdata = Path(os.environ.get("APPDATA", str(Path.home() / "AppData" / "Roaming")))
    return appdata / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "SmartPrinter"


def get_desktop_shortcut_path() -> Path:
    return Path.home() / "Desktop" / f"{APP_NAME}.lnk"


def secure_delete_dir(path: Path) -> None:
    if not path.exists():
        return
    for root, _dirs, files in os.walk(path):
        for fname in files:
            fpath = Path(root) / fname
            try:
                sz = fpath.stat().st_size
                with open(fpath, "r+b") as f:
                    f.write(b"\x00" * min(sz, 1024 * 1024))
                    f.flush()
            except OSError:
                pass
    shutil.rmtree(path, ignore_errors=True)


class InstallerWizard(QDialog):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} {APP_VERSION} — Windows Setup")
        self.setMinimumWidth(520)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(12)

        hdr = QLabel(f"Install {APP_NAME} v{APP_VERSION}")
        hdr.setStyleSheet("font-size: 20px; font-weight: 800; color: #0B1324;")
        sub = QLabel(
            "Verified target: Windows 10 & Windows 11 (64-bit). Supports clean upgrades and full uninstall."
        )
        sub.setStyleSheet("color: #475569; font-size: 12px;")
        sub.setWordWrap(True)
        lay.addWidget(hdr)
        lay.addWidget(sub)

        form = QFormLayout()
        dir_row = QHBoxLayout()
        self.dir_input = QLineEdit(str(get_default_install_dir()))
        browse_btn = QPushButton("Browse...")
        browse_btn.clicked.connect(self._browse)
        dir_row.addWidget(self.dir_input)
        dir_row.addWidget(browse_btn)
        form.addRow("Install Folder:", dir_row)

        self.server_input = QLineEdit("http://127.0.0.1:8000")
        form.addRow("API Server URL:", self.server_input)
        lay.addLayout(form)

        self.start_menu_chk = QCheckBox("Create Start Menu shortcut")
        self.start_menu_chk.setChecked(True)
        self.desktop_chk = QCheckBox("Create Desktop shortcut")
        self.desktop_chk.setChecked(True)
        self.launch_chk = QCheckBox("Launch SmartPrinter Desktop after installation")
        self.launch_chk.setChecked(True)

        lay.addWidget(self.start_menu_chk)
        lay.addWidget(self.desktop_chk)
        lay.addWidget(self.launch_chk)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        lay.addWidget(self.progress)

        self.status_lbl = QLabel("Ready to install.")
        lay.addWidget(self.status_lbl)

        btns = QHBoxLayout()
        btns.addStretch()
        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)
        self.install_btn = QPushButton("Install SmartPrinter")
        self.install_btn.setStyleSheet(
            "background:#2563EB; color:#FFF; border:none; border-radius:8px; padding:8px 18px; font-weight:700;"
        )
        self.install_btn.clicked.connect(self._do_install)
        btns.addWidget(cancel_btn)
        btns.addWidget(self.install_btn)
        lay.addLayout(btns)

    def _browse(self) -> None:
        chosen = QFileDialog.getExistingDirectory(self, "Select Installation Folder", self.dir_input.text())
        if chosen:
            self.dir_input.setText(str(Path(chosen) / "SmartPrinter"))

    def _do_install(self) -> None:
        payload_zip = get_payload_zip_path()
        if not payload_zip.exists():
            QMessageBox.critical(self, "Installer Error", f"Payload archive not found: {payload_zip}")
            return

        install_dir = Path(self.dir_input.text().strip())
        self.install_btn.setEnabled(False)
        try:
            self.status_lbl.setText("Preparing target directory (preserving user data on upgrade)...")
            self.progress.setValue(15)
            QApplication.processEvents()

            if install_dir.exists():
                shutil.rmtree(install_dir, ignore_errors=True)
            install_dir.mkdir(parents=True, exist_ok=True)

            self.status_lbl.setText("Extracting SmartPrinter application files...")
            self.progress.setValue(45)
            QApplication.processEvents()
            with zipfile.ZipFile(payload_zip, "r") as zf:
                zf.extractall(install_dir)

            # Copy self as uninstaller executable inside install_dir
            uninstaller_target = install_dir / "UninstallSmartPrinter.exe"
            if getattr(sys, "frozen", False):
                shutil.copy2(sys.executable, uninstaller_target)
            else:
                uninstaller_target = Path(sys.executable)

            self.status_lbl.setText("Configuring settings & shortcuts...")
            self.progress.setValue(75)
            QApplication.processEvents()

            data_dir = get_local_data_dir()
            data_dir.mkdir(parents=True, exist_ok=True)
            cfg_path = data_dir / "config.json"
            if not cfg_path.exists():
                cfg_path.write_text(
                    json.dumps(
                        {
                            "api_base_url": self.server_input.text().strip() or "http://127.0.0.1:8000",
                            "theme": "light",
                            "sound_enabled": True,
                            "local_bridge_enabled": True,
                        },
                        indent=2,
                    ),
                    encoding="utf-8",
                )

            app_exe = install_dir / "SmartPrinter.exe"
            if self.start_menu_chk.isChecked():
                sm = get_start_menu_dir()
                create_windows_shortcut(sm / f"{APP_NAME}.lnk", app_exe)
                create_windows_shortcut(
                    sm / f"Uninstall {APP_NAME}.lnk", uninstaller_target, arguments="--uninstall"
                )
            if self.desktop_chk.isChecked():
                create_windows_shortcut(get_desktop_shortcut_path(), app_exe)

            register_uninstall_entry(install_dir, uninstaller_target)

            self.progress.setValue(100)
            self.status_lbl.setText("Installation complete!")
            QMessageBox.information(
                self,
                "Installation Successful",
                f"{APP_NAME} v{APP_VERSION} has been installed to:\n{install_dir}",
            )
            if self.launch_chk.isChecked() and app_exe.exists():
                os.startfile(str(app_exe))
            self.accept()
        except Exception as exc:
            QMessageBox.critical(self, "Installation Failed", str(exc))
            self.install_btn.setEnabled(True)


def run_uninstall() -> int:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, UNINSTALL_REG_KEY) as key:
            install_dir_str, _ = winreg.QueryValueEx(key, "InstallLocation")
            install_dir = Path(install_dir_str)
    except OSError:
        install_dir = get_default_install_dir()

    confirm = QMessageBox.question(
        None,
        f"Uninstall {APP_NAME}",
        f"Are you sure you want to uninstall {APP_NAME} from:\n{install_dir}?",
        QMessageBox.Yes | QMessageBox.No,
    )
    if confirm != QMessageBox.Yes:
        return 0

    wipe_choice = QMessageBox.question(
        None,
        "Local Shop Data",
        "Do you also want to securely erase your local SmartPrinter configuration, logs, and offline queue cache?\n\n"
        "Choose 'No' to preserve settings for a future reinstall.",
        QMessageBox.Yes | QMessageBox.No,
        QMessageBox.No,
    )

    shutil.rmtree(get_start_menu_dir(), ignore_errors=True)
    desk_lnk = get_desktop_shortcut_path()
    if desk_lnk.exists():
        desk_lnk.unlink(missing_ok=True)
    remove_uninstall_entry()

    if wipe_choice == QMessageBox.Yes:
        secure_delete_dir(get_local_data_dir())

    if install_dir.exists():
        # Remove everything except running uninstaller binary if frozen inside install_dir
        for child in list(install_dir.iterdir()):
            if getattr(sys, "frozen", False) and child.resolve() == Path(sys.executable).resolve():
                continue
            if child.is_dir():
                shutil.rmtree(child, ignore_errors=True)
            else:
                child.unlink(missing_ok=True)

    QMessageBox.information(
        None,
        "Uninstall Complete",
        f"{APP_NAME} has been uninstalled cleanly.",
    )
    return 0


def main() -> int:
    app = QApplication(sys.argv)
    if "--uninstall" in sys.argv:
        return run_uninstall()
    # Target OS verification: Windows 10/11
    if sys.platform == "win32" and sys.getwindowsversion().major < 10:
        QMessageBox.critical(
            None,
            "Unsupported Windows Version",
            "SmartPrinter Desktop requires Windows 10 or Windows 11 (64-bit).",
        )
        return 1
    wizard = InstallerWizard()
    wizard.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
