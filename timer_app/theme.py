"""Tema panel operator: Terang, Gelap, atau Ikuti Windows.

==> UBAH WARNA PANEL OPERATOR DI SINI (LIGHT / DARK) <==
Tema hanya memengaruhi jendela kendali (sidebar, tab, input, tombol, menu,
dialog, daftar lap). Tampilan timer di proyektor TIDAK terpengaruh: warnanya
tetap dari tab Tampilan dan digambar sendiri oleh display.TimerDisplay.
"""
from __future__ import annotations

import sys

from PySide6.QtGui import QColor, QGuiApplication, QPalette

THEME_CHOICES = {"light": "Terang", "dark": "Gelap", "system": "Ikuti Windows"}

LIGHT = {
    "window": "#F6F8FA", "panel": "#FFFFFF", "sidebar": "#E9EDF1", "text": "#1F2328",
    "muted": "#57606A", "border": "#C4CBD3", "input": "#FFFFFF", "hover": "#EAEEF2",
    "pressed": "#D8DEE4", "accent": "#0969DA", "accent_hover": "#0757B8", "accent_text": "#0969DA", "on_accent": "#FFFFFF",
    "disabled_text": "#6E7781", "disabled_bg": "#E6EAEF", "focus": "#0969DA",
    "start": "#1A7F37", "start_hover": "#116329", "pause": "#9A6700", "pause_hover": "#7D4E00",
    "reset": "#CF222E", "reset_hover": "#A40E26", "on_color": "#FFFFFF",
    "error_bg": "#FFEBE9", "error_text": "#A40E26", "error_border": "#FF8182",
    "info_bg": "#DDF4FF", "info_text": "#0A3069", "info_border": "#54AEFF",
    "selection": "#0969DA", "on_selection": "#FFFFFF", "alt_row": "#F3F5F7", "header": "#EAEEF2",
    "tooltip_bg": "#1F2328", "tooltip_text": "#FFFFFF",
}
DARK = {
    "window": "#0D1117", "panel": "#161B22", "sidebar": "#010409", "text": "#E6EDF3",
    "muted": "#9DA7B3", "border": "#3D444D", "input": "#0D1117", "hover": "#21262D",
    "pressed": "#30363D", "accent": "#1F6FEB", "accent_hover": "#388BFD", "accent_text": "#58A6FF", "on_accent": "#FFFFFF",
    "disabled_text": "#8B949E", "disabled_bg": "#21262D", "focus": "#58A6FF",
    "start": "#238636", "start_hover": "#2EA043", "pause": "#9E6A03", "pause_hover": "#BB8009",
    "reset": "#C93C37", "reset_hover": "#DA3633", "on_color": "#FFFFFF",
    "error_bg": "#3B1219", "error_text": "#FFA198", "error_border": "#8E1519",
    "info_bg": "#0C2D6B", "info_text": "#C2E0FF", "info_border": "#1F6FEB",
    "selection": "#1F6FEB", "on_selection": "#FFFFFF", "alt_row": "#11161D", "header": "#21262D",
    "tooltip_bg": "#E6EDF3", "tooltip_text": "#0D1117",
}
COLORS = {"light": LIGHT, "dark": DARK}


# --------------------------------------------------------------- deteksi
def _windows_registry_dark() -> bool | None:
    if sys.platform != "win32":
        return None
    try:
        import winreg
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                             r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize")
        value, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
        return int(value) == 0
    except OSError:
        return None


def system_is_dark() -> bool:
    """Tema aplikasi Windows saat ini (Pengaturan > Personalisasi > Warna)."""
    try:
        from PySide6.QtCore import Qt
        scheme = QGuiApplication.styleHints().colorScheme()
        if scheme == Qt.ColorScheme.Dark:
            return True
        if scheme == Qt.ColorScheme.Light:
            return False
    except Exception:
        pass
    reg = _windows_registry_dark()
    return bool(reg)


def resolve(choice: str, system_dark=None) -> str:
    if choice in ("light", "dark"):
        return choice
    dark = system_is_dark() if system_dark is None else system_dark
    return "dark" if dark else "light"


# --------------------------------------------------------------- kontras
def _lum(hex_color: str) -> float:
    c = QColor(hex_color)

    def ch(v):
        v = v / 255.0
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * ch(c.red()) + 0.7152 * ch(c.green()) + 0.0722 * ch(c.blue())


def contrast(a: str, b: str) -> float:
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


# --------------------------------------------------------------- palet & QSS
def palette(name: str) -> QPalette:
    c = COLORS[name]
    p = QPalette()
    roles = {
        QPalette.Window: c["window"], QPalette.WindowText: c["text"], QPalette.Base: c["input"],
        QPalette.AlternateBase: c["alt_row"], QPalette.Text: c["text"], QPalette.Button: c["panel"],
        QPalette.ButtonText: c["text"], QPalette.BrightText: c["error_text"],
        QPalette.Highlight: c["selection"], QPalette.HighlightedText: c["on_selection"],
        QPalette.ToolTipBase: c["tooltip_bg"], QPalette.ToolTipText: c["tooltip_text"],
        QPalette.PlaceholderText: c["muted"], QPalette.Link: c["accent"],
        QPalette.Light: c["panel"], QPalette.Midlight: c["hover"], QPalette.Mid: c["border"],
        QPalette.Dark: c["border"], QPalette.Shadow: "#000000",
    }
    for role, col in roles.items():
        p.setColor(QPalette.All, role, QColor(col))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        p.setColor(QPalette.Disabled, role, QColor(c["disabled_text"]))
    p.setColor(QPalette.Disabled, QPalette.Button, QColor(c["disabled_bg"]))
    p.setColor(QPalette.Disabled, QPalette.Base, QColor(c["disabled_bg"]))
    return p


QSS_TEMPLATE = """
QWidget { font-size: 10pt; }
QMainWindow, QWidget#central, QDialog, QMessageBox { background: {window}; color: {text}; }
QWidget#sidebar { background: {sidebar}; border-right: 1px solid {border}; }
QToolButton#mode {
    background: transparent; color: {muted}; border: none; border-radius: 8px;
    padding: 8px 4px; font-size: 9pt; font-weight: 600;
}
QToolButton#mode:hover { background: {hover}; color: {text}; }
QToolButton#mode:checked { background: {panel}; color: {accent_text}; border: 1px solid {border}; }
QToolButton#mode:focus { border: 2px dashed {focus}; }
QGroupBox {
    font-weight: 600; border: 1px solid {border}; border-radius: 8px;
    margin-top: 14px; padding: 10px 8px 8px 8px; background: {panel}; color: {text};
}
QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px; color: {muted}; }
QLabel { color: {text}; background: transparent; }
QLabel:disabled { color: {disabled_text}; }
QLabel#hint { color: {muted}; }
QLabel#error { color: {error_text}; background: {error_bg}; border: 1px solid {error_border};
    border-radius: 6px; padding: 6px; }
QLabel#summary { background: {info_bg}; border: 1px solid {info_border}; border-radius: 6px;
    padding: 8px; color: {info_text}; }
QPushButton {
    padding: 6px 12px; border: 1px solid {border}; border-radius: 6px;
    background: {panel}; color: {text};
}
QPushButton:hover { background: {hover}; }
QPushButton:pressed { background: {pressed}; }
QPushButton:focus { border: 2px solid {focus}; }
QPushButton:disabled { color: {disabled_text}; background: {disabled_bg}; border-color: {border}; }
QPushButton#start  { background: {start}; color: {on_color}; border-color: {start}; font-size: 13pt; font-weight: 700; }
QPushButton#start:hover { background: {start_hover}; }
QPushButton#pause  { background: {pause}; color: {on_color}; border-color: {pause}; font-size: 13pt; font-weight: 700; }
QPushButton#pause:hover { background: {pause_hover}; }
QPushButton#reset  { background: {reset}; color: {on_color}; border-color: {reset}; font-size: 13pt; font-weight: 700; }
QPushButton#reset:hover { background: {reset_hover}; }
QPushButton#lap    { background: {accent}; color: {on_accent}; border-color: {accent}; font-size: 13pt; font-weight: 700; }
QPushButton#lap:hover { background: {accent_hover}; }
QPushButton#start:disabled, QPushButton#pause:disabled, QPushButton#reset:disabled, QPushButton#lap:disabled {
    background: {disabled_bg}; color: {disabled_text}; border-color: {border};
}
QPushButton#accent { background: {accent}; color: {on_accent}; border-color: {accent}; font-weight: 600; }
QPushButton#accent:hover { background: {accent_hover}; }
QPushButton#chip { padding: 4px 10px; border-radius: 12px; }
QPushButton#chip:checked { background: {accent}; color: {on_accent}; border-color: {accent}; }
QLineEdit, QSpinBox, QComboBox, QPlainTextEdit {
    background: {input}; color: {text}; border: 1px solid {border}; border-radius: 6px; padding: 3px 6px;
    selection-background-color: {selection}; selection-color: {on_selection};
}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus { border: 2px solid {focus}; }
QLineEdit:disabled, QSpinBox:disabled, QComboBox:disabled { color: {disabled_text}; background: {disabled_bg}; }
QSpinBox#time { font-size: 20pt; font-weight: 700; padding: 2px 4px; min-width: 70px; }
QSpinBox::up-button, QSpinBox::down-button { subcontrol-origin: border; width: 18px; background: {hover};
    border-left: 1px solid {border}; }
QSpinBox::up-button { subcontrol-position: top right; border-top-right-radius: 6px; }
QSpinBox::down-button { subcontrol-position: bottom right; border-bottom-right-radius: 6px; }
QSpinBox::up-button:hover, QSpinBox::down-button:hover { background: {pressed}; }
QSpinBox::up-arrow { image: url({img_up}); width: 10px; height: 10px; }
QSpinBox::down-arrow { image: url({img_down}); width: 10px; height: 10px; }
QSpinBox::up-arrow:disabled { image: url({img_up_dis}); }
QSpinBox::down-arrow:disabled { image: url({img_down_dis}); }
QComboBox::drop-down { subcontrol-origin: padding; subcontrol-position: center right; width: 22px; border: none; }
QComboBox::down-arrow { image: url({img_down}); width: 10px; height: 10px; }
QComboBox::down-arrow:disabled { image: url({img_down_dis}); }
QCheckBox::indicator, QRadioButton::indicator { width: 14px; height: 14px; background: {input};
    border: 2px solid {muted}; }
QCheckBox::indicator { border-radius: 4px; }
QRadioButton::indicator { border-radius: 9px; }
QCheckBox::indicator:hover, QRadioButton::indicator:hover { border-color: {accent_text}; }
QCheckBox::indicator:checked { background: {accent}; border-color: {accent}; image: url({img_check}); }
QRadioButton::indicator:checked { border-color: {accent};
    background: qradialgradient(cx:0.5, cy:0.5, radius:0.5, fx:0.5, fy:0.5, stop:0 {on_accent},
                stop:0.38 {on_accent}, stop:0.48 {accent}, stop:1 {accent}); }
QCheckBox::indicator:disabled, QRadioButton::indicator:disabled { border-color: {disabled_text};
    background: {disabled_bg}; }
QCheckBox::indicator:focus, QRadioButton::indicator:focus { border: 2px solid {focus}; }
QLabel#readout { font-size: 30pt; font-weight: 700; color: {text}; }
QComboBox QAbstractItemView { background: {panel}; color: {text}; border: 1px solid {border};
    selection-background-color: {selection}; selection-color: {on_selection}; }
QCheckBox, QRadioButton { color: {text}; spacing: 6px; }
QCheckBox:disabled, QRadioButton:disabled { color: {disabled_text}; }
QCheckBox:focus, QRadioButton:focus { color: {accent_text}; text-decoration: underline; }
QSlider::groove:horizontal { height: 6px; background: {border}; border-radius: 3px; }
QSlider::sub-page:horizontal { background: {accent}; border-radius: 3px; }
QSlider::handle:horizontal { background: {panel}; border: 2px solid {accent}; width: 14px; margin: -6px 0; border-radius: 8px; }
QSlider::handle:horizontal:focus { border: 3px solid {focus}; }
QSlider::sub-page:horizontal:disabled { background: {disabled_text}; }
QSlider::handle:horizontal:disabled { border-color: {disabled_text}; }
QTabWidget::pane { border: 1px solid {border}; border-radius: 6px; background: {panel}; top: -1px; }
QTabBar::tab { background: {window}; color: {muted}; border: 1px solid {border}; border-bottom: none;
    padding: 6px 14px; border-top-left-radius: 6px; border-top-right-radius: 6px; margin-right: 2px; }
QTabBar::tab:selected { background: {panel}; color: {text}; font-weight: 600; }
QTabBar::tab:hover { color: {text}; }
QTabBar::tab:focus { color: {accent_text}; }
QScrollArea, QScrollArea > QWidget > QWidget { background: {panel}; }
QMenuBar { background: {window}; color: {text}; border-bottom: 1px solid {border}; }
QMenuBar::item:selected { background: {hover}; }
QMenu { background: {panel}; color: {text}; border: 1px solid {border}; }
QMenu::item { padding: 5px 24px 5px 22px; }
QMenu::item:selected { background: {selection}; color: {on_selection}; }
QMenu::item:disabled { color: {disabled_text}; }
QMenu::separator { height: 1px; background: {border}; margin: 4px 8px; }
QTableWidget, QTableView { background: {input}; alternate-background-color: {alt_row}; color: {text};
    gridline-color: {border}; border: 1px solid {border}; border-radius: 6px;
    selection-background-color: {selection}; selection-color: {on_selection}; }
QTableView:focus { border: 2px solid {focus}; }
QHeaderView::section { background: {header}; color: {text}; border: none; border-bottom: 1px solid {border};
    padding: 4px 6px; font-weight: 600; }
QTableCornerButton::section { background: {header}; border: none; }
QStatusBar { background: {window}; color: {muted}; }
QToolTip { background: {tooltip_bg}; color: {tooltip_text}; border: 1px solid {border}; padding: 4px; }
QScrollBar:vertical { background: {window}; width: 12px; }
QScrollBar::handle:vertical { background: {border}; border-radius: 5px; min-height: 24px; margin: 2px; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; width: 0; }
"""


def _icon_images(name: str) -> dict:
    """Panah & centang kecil (PNG) berwarna sesuai tema, dibuat saat dijalankan."""
    import tempfile
    from pathlib import Path
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QImage, QPainter, QPen, QPolygonF
    c = COLORS[name]
    d = Path(tempfile.gettempdir()) / "ERTOTimer_theme_v1"
    d.mkdir(parents=True, exist_ok=True)
    specs = {"img_up": ("up", c["text"]), "img_down": ("down", c["text"]),
             "img_up_dis": ("up", c["disabled_text"]), "img_down_dis": ("down", c["disabled_text"]),
             "img_check": ("check", c["on_accent"])}
    out = {}
    for key, (shape, color) in specs.items():
        path = d / f"{name}_{key}_{color.strip('#')}.png"
        if not path.exists():
            img = QImage(40, 40, QImage.Format_ARGB32)
            img.fill(Qt.transparent)
            p = QPainter(img)
            p.setRenderHint(QPainter.Antialiasing)
            if shape == "check":
                pen = QPen(QColor(color), 6)
                pen.setCapStyle(Qt.RoundCap)
                pen.setJoinStyle(Qt.RoundJoin)
                p.setPen(pen)
                p.drawPolyline([QPointF(8, 21), QPointF(17, 30), QPointF(33, 11)])
            else:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(color))
                pts = [QPointF(6, 28), QPointF(34, 28), QPointF(20, 12)] if shape == "up" else \
                      [QPointF(6, 12), QPointF(34, 12), QPointF(20, 28)]
                p.drawPolygon(QPolygonF(pts))
            p.end()
            img.save(str(path))
        out[key] = path.as_posix()
    return out


def stylesheet(name: str) -> str:
    qss = QSS_TEMPLATE
    values = dict(COLORS[name])
    try:
        values.update(_icon_images(name))
    except Exception:
        pass
    for k, v in values.items():
        qss = qss.replace("{" + k + "}", v)
    return qss


def apply(app, choice: str, system_dark=None) -> str:
    """Terapkan tema ke seluruh aplikasi (termasuk dialog). Kembalikan 'light'/'dark'."""
    name = resolve(choice, system_dark)
    if app.property("erto_theme") == name:
        return name                      # sudah aktif: hindari memoles ulang semua widget
    app.setPalette(palette(name))
    app.setStyleSheet(stylesheet(name))
    app.setProperty("erto_theme", name)
    return name
