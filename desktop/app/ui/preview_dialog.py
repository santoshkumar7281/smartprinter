import io
from typing import List, Optional

from PIL import Image
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
)

from app.printing.renderer import render_document_pages


def _pil_to_qpixmap(img: Image.Image) -> QPixmap:
    rgb = img.convert("RGB")
    data = rgb.tobytes("raw", "RGB")
    qimg = QImage(data, rgb.width, rgb.height, rgb.width * 3, QImage.Format_RGB888)
    return QPixmap.fromImage(qimg.copy())


class DocumentPreviewDialog(QDialog):
    """
    Secure in-memory document preview dialog supporting PDF, DOCX, JPG, JPEG, and PNG.
    Clears decoded images from memory upon closing; never writes unencrypted files to public paths.
    """

    def __init__(
        self,
        *,
        queue_number: str,
        filename: str,
        file_extension: str,
        raw_bytes: bytes,
        page_range: str = "all",
        copies: int = 1,
        color_mode: str = "bw",
        sides: str = "single",
        paper_size: str = "A4",
        capability_warnings: Optional[List[str]] = None,
        allow_print_action: bool = True,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Secure Document Preview — {queue_number} ({filename})")
        self.resize(860, 720)
        self.print_requested = False
        self._zoom = 1.0
        self._page_idx = 0

        rendered = render_document_pages(
            raw_bytes,
            file_extension,
            page_range=page_range,
            dpi=130,
            grayscale=(color_mode.lower() != "color"),
        )
        self._pixmaps: List[QPixmap] = [_pil_to_qpixmap(im) for im in rendered.images]
        self._selected_pages = rendered.selected_pages
        self._total_pages = rendered.total_pages

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(10)

        meta = QLabel(
            f"<b>{queue_number}</b> • {filename} • Showing {len(self._pixmaps)} of {self._total_pages} page(s) "
            f"(range: {page_range}) • {copies} copy(s) • {'Colour' if color_mode == 'color' else 'B&W'} • "
            f"{'Duplex' if sides == 'double' else 'Single'} • {paper_size} • Renderer: {rendered.renderer_used}"
        )
        meta.setWordWrap(True)
        root.addWidget(meta)

        if capability_warnings:
            warn_box = QLabel("⚠ Printer Capability Notice:\n• " + "\n• ".join(capability_warnings))
            warn_box.setWordWrap(True)
            warn_box.setStyleSheet(
                "background:#FEF3C7; color:#92400E; border:1px solid #F59E0B; border-radius:8px; padding:8px; font-weight:600;"
            )
            root.addWidget(warn_box)

        # Toolbar
        toolbar = QHBoxLayout()
        self.prev_btn = QPushButton("◀ Previous")
        self.prev_btn.setObjectName("SecondaryBtn")
        self.prev_btn.clicked.connect(self._prev_page)

        self.page_lbl = QLabel("")
        self.page_lbl.setAlignment(Qt.AlignCenter)

        self.next_btn = QPushButton("Next ▶")
        self.next_btn.setObjectName("SecondaryBtn")
        self.next_btn.clicked.connect(self._next_page)

        zoom_out = QPushButton("Zoom -")
        zoom_out.setObjectName("SecondaryBtn")
        zoom_out.clicked.connect(lambda: self._set_zoom(max(0.4, self._zoom - 0.15)))

        zoom_in = QPushButton("Zoom +")
        zoom_in.setObjectName("SecondaryBtn")
        zoom_in.clicked.connect(lambda: self._set_zoom(min(2.5, self._zoom + 0.15)))

        toolbar.addWidget(self.prev_btn)
        toolbar.addWidget(self.page_lbl, 1)
        toolbar.addWidget(self.next_btn)
        toolbar.addSpacing(12)
        toolbar.addWidget(zoom_out)
        toolbar.addWidget(zoom_in)
        root.addLayout(toolbar)

        # Scrollable canvas
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setAlignment(Qt.AlignCenter)
        self.img_label = QLabel()
        self.img_label.setAlignment(Qt.AlignCenter)
        self.scroll.setWidget(self.img_label)
        root.addWidget(self.scroll, 1)

        # Footer buttons
        footer = QHBoxLayout()
        footer.addStretch()
        close_btn = QPushButton("Close Preview")
        close_btn.setObjectName("SecondaryBtn")
        close_btn.clicked.connect(self.reject)
        footer.addWidget(close_btn)

        if allow_print_action:
            print_btn = QPushButton("Approve & Print Now")
            print_btn.setObjectName("PrimaryBtn")
            print_btn.clicked.connect(self._on_approve_and_print)
            footer.addWidget(print_btn)
        root.addLayout(footer)

        self._render_current()

    def _render_current(self) -> None:
        if not self._pixmaps:
            return
        pm = self._pixmaps[self._page_idx]
        scaled = pm.scaled(
            int(pm.width() * self._zoom),
            int(pm.height() * self._zoom),
            Qt.KeepAspectRatio,
            Qt.SmoothTransformation,
        )
        self.img_label.setPixmap(scaled)
        actual_pg = self._selected_pages[self._page_idx]
        self.page_lbl.setText(
            f"Page {actual_pg} ({self._page_idx + 1} / {len(self._pixmaps)}) — {int(self._zoom * 100)}%"
        )
        self.prev_btn.setEnabled(self._page_idx > 0)
        self.next_btn.setEnabled(self._page_idx < len(self._pixmaps) - 1)

    def _prev_page(self) -> None:
        if self._page_idx > 0:
            self._page_idx -= 1
            self._render_current()

    def _next_page(self) -> None:
        if self._page_idx < len(self._pixmaps) - 1:
            self._page_idx += 1
            self._render_current()

    def _set_zoom(self, factor: float) -> None:
        self._zoom = factor
        self._render_current()

    def _on_approve_and_print(self) -> None:
        self.print_requested = True
        self.accept()

    def closeEvent(self, event) -> None:
        self._pixmaps.clear()
        self.img_label.clear()
        super().closeEvent(event)
