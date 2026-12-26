"""Tampilan angka timer (dipakai untuk pratinjau & layar proyektor)."""
from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter
from PySide6.QtWidgets import QWidget


STATUS_STYLES = {"classic": "Klasik", "banner": "Banner", "full": "Teks penuh"}


def _font(family: str, px: float, bold: bool) -> QFont:
    f = QFont(family)
    f.setPixelSize(max(1, int(px)))
    f.setBold(bold)
    f.setStyleStrategy(QFont.PreferAntialias)
    return f


def _two_line_splits(text: str):
    words = text.split()
    for i in range(1, len(words)):
        yield [" ".join(words[:i]), " ".join(words[i:])]


def fit_text(text: str, family: str, bold: bool, w: float, h: float, max_lines: int = 2):
    """Cari ukuran huruf terbesar agar `text` muat di kotak w×h, 1 atau 2 baris.

    Kembalikan (pixel_size, [baris...]). Dijamin tidak terpotong: hasil akhir
    diverifikasi ulang dengan metrik pada ukuran sebenarnya.
    """
    text = " ".join((text or "").split())
    if not text or w < 4 or h < 4:
        return 0, []
    ref = 100.0
    fm = QFontMetricsF(_font(family, ref, bold))
    candidates = [[text]]
    if max_lines >= 2:
        candidates += list(_two_line_splits(text))
    best = (0.0, [text])
    for lines in candidates:
        maxw = max(fm.horizontalAdvance(t) for t in lines)
        px = ref * min(w / max(1.0, maxw), h / (len(lines) * fm.height()))
        if px > best[0] + 0.01:
            best = (px, lines)
    px, lines = int(best[0]), best[1]
    while px > 1:
        fm2 = QFontMetricsF(_font(family, px, bold))
        if max(fm2.horizontalAdvance(t) for t in lines) <= w and len(lines) * fm2.height() <= h:
            break
        px -= 1
    return max(1, px), lines


class TimerDisplay(QWidget):
    """Menggambar judul, angka besar, status, dan bilah progres.

    Ukuran huruf dihitung otomatis agar angka memenuhi layar sesuai
    'digit_scale'. Setiap digit digambar di sel berlebar tetap sehingga
    angka tidak 'bergoyang' saat berubah.

    Gaya status (appearance['status_style']) untuk JEDA / WAKTU HABIS:
      classic : angka besar, teks status kecil di bawah (seperti versi awal)
      banner  : angka tetap besar di atas, teks status besar dalam pita di bawah
      full    : teks status menjadi fokus utama, angka lebih kecil di bawahnya
    Pratinjau, mode jendela, dan layar penuh memakai kelas yang sama sehingga
    hasilnya identik (hanya skala ukuran yang berbeda).
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_OpaquePaintEvent)
        self.setMinimumSize(160, 90)
        self.text = "10:00"
        self.suffix = ""                 # mis. ".3" (persepuluh detik stopwatch), lebih kecil
        self.status = ""
        self.progress = 1.0
        self.show_progress = True
        self.blink_hidden = False
        self.appearance: dict = {}
        self.mode = "normal"             # normal | warning | finished
        self.family = "Segoe UI"         # font yang benar-benar dipakai
        self.font_note = ""              # alasan bila font pengganti dipakai
        self.last_layout: dict = {}      # geometri terakhir (untuk pengujian)
        self._font_cache = {}

    # ------------------------------------------------------------------ API
    def set_appearance(self, appearance: dict) -> None:
        from .fonts import resolve_digit_family
        self.appearance = dict(appearance)
        self.family, self.font_note = resolve_digit_family(self.appearance.get("font_family", "Segoe UI"))
        self._font_cache.clear()
        self.update()

    def set_state(self, text, status, progress, mode, blink_hidden=False, suffix="", show_progress=True) -> None:
        new = (text, suffix, status, round(progress, 3), mode, blink_hidden, show_progress)
        old = (self.text, self.suffix, self.status, round(self.progress, 3), self.mode,
               self.blink_hidden, self.show_progress)
        self.text, self.suffix, self.status, self.progress = text, suffix, status, progress
        self.mode, self.blink_hidden, self.show_progress = mode, blink_hidden, show_progress
        if new != old:
            self.update()

    # ---------------------------------------------------------------- warna
    def colors(self):
        a = self.appearance
        if self.mode == "finished":
            return QColor(a.get("finished_digit_color", "#FF453A")), QColor(a.get("finished_background_color", "#3D0A0A"))
        if self.mode == "warning":
            return QColor(a.get("warning_digit_color", "#FFC107")), QColor(a.get("warning_background_color", "#2B2100"))
        return QColor(a.get("digit_color", "#FFFFFF")), QColor(a.get("background_color", "#0D1117"))

    def _bold(self):
        return bool(self.appearance.get("font_bold", True))

    def _base_font(self, px: float, bold=None) -> QFont:
        return _font(self.family, px, self._bold() if bold is None else bold)

    @staticmethod
    def _layout(fm: QFontMetricsF, text: str):
        digit_w = max(fm.horizontalAdvance(c) for c in "0123456789")
        widths = [digit_w if c.isdigit() else fm.horizontalAdvance(c) for c in text]
        return widths, sum(widths)

    SUFFIX_RATIO = 0.42

    def _digit_fonts(self, text: str, suffix: str, w: float, h: float):
        template = "".join("8" if c.isdigit() else c for c in text)
        stemplate = "".join("8" if c.isdigit() else c for c in suffix)
        key = (template, stemplate, int(w), int(h), self.family, self._bold())
        if key in self._font_cache:
            return self._font_cache[key]
        ref = 200.0
        fm = QFontMetricsF(self._base_font(ref))
        _, total_w = self._layout(fm, template)
        if stemplate:
            sfm = QFontMetricsF(self._base_font(ref * self.SUFFIX_RATIO))
            total_w += self._layout(sfm, stemplate)[1]
        digit_h = fm.tightBoundingRect("0123456789").height()
        px = ref * min(w / max(1.0, total_w), h / max(1.0, digit_h))
        fonts = (self._base_font(px), self._base_font(px * self.SUFFIX_RATIO))
        self._font_cache[key] = fonts
        return fonts

    # --------------------------------------------------------------- gambar
    def _draw_digits(self, p: QPainter, rect: QRectF, fg: QColor, scale: float):
        if self.blink_hidden or not self.text:
            return
        avail_w, avail_h = rect.width() * scale, rect.height() * scale
        f, sf = self._digit_fonts(self.text, self.suffix, avail_w, avail_h)
        fm = QFontMetricsF(f)
        widths, total_w = self._layout(fm, self.text)
        s_widths, s_total = ([], 0.0)
        if self.suffix:
            sfm = QFontMetricsF(sf)
            s_widths, s_total = self._layout(sfm, self.suffix)
        tight = fm.tightBoundingRect("0123456789")
        cy = rect.center().y()
        baseline = cy - tight.top() - tight.height() / 2.0      # pusatkan glyph
        x = rect.center().x() - (total_w + s_total) / 2.0
        p.setPen(fg)
        p.setFont(f)
        for c, cw in zip(self.text, widths):
            p.drawText(x + (cw - fm.horizontalAdvance(c)) / 2.0, baseline, c)
            x += cw
        if self.suffix:
            p.setFont(sf)
            for c, cw in zip(self.suffix, s_widths):
                p.drawText(x + (cw - sfm.horizontalAdvance(c)) / 2.0, baseline, c)
                x += cw
        self.last_layout["digits_rect"] = QRectF(rect.center().x() - (total_w + s_total) / 2.0,
                                                 baseline + tight.top(), total_w + s_total, tight.height())
        self.last_layout["digit_px"] = f.pixelSize()

    def _draw_status_text(self, p: QPainter, rect: QRectF, color: QColor):
        px, lines = fit_text(self.status, self.family, True, rect.width(), rect.height(), 2)
        if not lines:
            return
        f = self._base_font(px, bold=True)
        fm = QFontMetricsF(f)
        lh = fm.height()
        y = rect.center().y() - lh * len(lines) / 2.0
        p.setFont(f)
        p.setPen(color)
        for t in lines:
            p.drawText(QRectF(rect.left(), y, rect.width(), lh), Qt.AlignHCenter | Qt.AlignVCenter, t)
            y += lh
        self.last_layout.update(status_rect=QRectF(rect), status_lines=list(lines), status_px=px,
                                status_text_w=max(fm.horizontalAdvance(t) for t in lines),
                                status_text_h=lh * len(lines))

    def paintEvent(self, _event):
        a = self.appearance
        fg, bg = self.colors()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        W, H = float(self.width()), float(self.height())
        p.fillRect(self.rect(), bg)
        self.last_layout = {"style": None}

        pad = min(W, H) * 0.04
        top = pad
        bottom = H - pad

        # Bilah progres
        if a.get("show_progress", True) and self.show_progress:
            bar_h = max(4.0, H * 0.018)
            frac = max(0.0, min(1.0, self.progress))
            p.fillRect(QRectF(0, H - bar_h, W, bar_h), QColor(255, 255, 255, 28))
            col = QColor(a.get("progress_color", "#2EA043")) if self.mode == "normal" else fg
            p.fillRect(QRectF(0, H - bar_h, W * frac, bar_h), col)
            bottom -= bar_h

        # Judul
        title = a.get("title", "") if a.get("show_title", True) else ""
        if title:
            th = H * a.get("title_scale", 9) / 100.0
            px, lines = fit_text(title, self.family, True, W - 2 * pad, th * 0.8, 1)
            if lines:
                p.setFont(self._base_font(px, bold=True))
                p.setPen(QColor(a.get("title_color", "#C9D1D9")))
                p.drawText(QRectF(pad, top, W - 2 * pad, th), Qt.AlignHCenter | Qt.AlignVCenter, lines[0])
            top += th

        main = QRectF(pad, top, W - 2 * pad, max(1.0, bottom - top))
        scale = max(10, min(100, int(a.get("digit_scale", 90)))) / 100.0
        style = a.get("status_style", "classic")
        if style not in STATUS_STYLES:
            style = "classic"

        if not self.status:
            self._draw_digits(p, main, fg, scale)
        elif style == "banner":
            # angka tetap terbaca di atas, pita status besar di bawah
            gap = main.height() * 0.04
            digits = QRectF(main.left(), main.top(), main.width(), main.height() * 0.54)
            band = QRectF(main.left(), digits.bottom() + gap, main.width(), main.bottom() - digits.bottom() - gap)
            p.setPen(Qt.NoPen)
            p.setBrush(fg)
            radius = min(band.height(), band.width()) * 0.12
            p.drawRoundedRect(band, radius, radius)
            p.setBrush(Qt.NoBrush)
            inner = band.adjusted(band.height() * 0.12, band.height() * 0.10,
                                  -band.height() * 0.12, -band.height() * 0.10)
            self._draw_status_text(p, inner, bg)
            self._draw_digits(p, digits, fg, scale)
            self.last_layout["band_rect"] = band
        elif style == "full":
            # teks status jadi fokus utama; sisa waktu lebih kecil di bawah
            text_rect = QRectF(main.left(), main.top(), main.width(), main.height() * 0.64)
            digits = QRectF(main.left(), text_rect.bottom(), main.width(), main.bottom() - text_rect.bottom())
            self._draw_status_text(p, text_rect.adjusted(0, main.height() * 0.02, 0, -main.height() * 0.02), fg)
            self._draw_digits(p, digits, fg, min(scale, 0.85))
        else:
            # klasik: angka besar, status kecil di bawah
            status_h = H * 0.10
            status = QRectF(main.left(), main.bottom() - status_h, main.width(), status_h)
            self._draw_status_text(p, status, fg)
            self._draw_digits(p, QRectF(main.left(), main.top(), main.width(), main.height() - status_h),
                              fg, scale)
        self.last_layout["style"] = style if self.status else None
        p.end()


class DisplayWindow(QWidget):
    """Jendela terpisah untuk proyektor / layar penuh."""

    closed = Signal()
    toggle_fullscreen_requested = Signal()

    def __init__(self, title="ERTO Timer"):
        super().__init__(None, Qt.Window)
        self.setWindowTitle(title + " — Tampilan")
        self.display = TimerDisplay(self)
        self.setMouseTracking(True)
        self.display.setMouseTracking(True)
        self.resize(960, 540)
        self.hide_cursor = True
        self._cursor_timer = QTimer(self)
        self._cursor_timer.setSingleShot(True)
        self._cursor_timer.setInterval(2000)
        self._cursor_timer.timeout.connect(self._hide_cursor)

    def resizeEvent(self, e):
        self.display.setGeometry(self.rect())
        super().resizeEvent(e)

    def showEvent(self, e):
        self.display.setGeometry(self.rect())
        self._cursor_timer.start()
        super().showEvent(e)

    def _hide_cursor(self):
        if self.hide_cursor and self.isFullScreen():
            self.setCursor(Qt.BlankCursor)

    def mouseMoveEvent(self, e):
        self.unsetCursor()
        self._cursor_timer.start()
        super().mouseMoveEvent(e)

    def mouseDoubleClickEvent(self, e):
        self.toggle_fullscreen_requested.emit()

    def closeEvent(self, e):
        self.closed.emit()
        super().closeEvent(e)
