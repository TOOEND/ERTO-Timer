"""Jendela kendali utama."""
from __future__ import annotations

import copy
import sys

from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import (QAction, QActionGroup, QColor, QGuiApplication, QIcon, QKeySequence,
                           QPainter, QPen, QPixmap)
from PySide6.QtWidgets import (
    QAbstractItemView, QAbstractSpinBox, QApplication, QButtonGroup, QCheckBox, QColorDialog,
    QComboBox, QFileDialog, QFormLayout, QGridLayout, QGroupBox, QHBoxLayout, QHeaderView,
    QInputDialog, QKeySequenceEdit, QLabel, QLineEdit, QMainWindow, QMessageBox, QPlainTextEdit,
    QPushButton, QRadioButton, QScrollArea, QSizePolicy, QSlider, QSpinBox, QStackedWidget,
    QTableWidget, QTableWidgetItem, QTabWidget, QTextEdit, QToolButton, QVBoxLayout, QWidget,
)

from . import config
from . import theme as theme_mod
from .display import STATUS_STYLES, DisplayWindow, TimerDisplay
from .engine import FINISHED, IDLE, PAUSED, RUNNING, TimerEngine, format_time
from .fonts import digit_font_families, resolve_digit_family
from .presets_io import PresetFileError, export_presets, import_presets
from .sound_library import (MAX_SECONDS, SoundFileError, cleanup_unused, import_sound,
                            referenced_files)
from .sounds import (END_SOUNDS, SLOT_LABEL, SLOTS, TICK_SOUNDS, SoundPlayer,
                     sanitize_sound_cfg)
from .stopwatch import Stopwatch, format_elapsed, laps_to_csv, laps_to_tsv, quantize_laps
from .storage import sanitize_status_cfg
from .theme import THEME_CHOICES

FILE_DIALOG_OPTS = QFileDialog.DontUseNativeDialog   # dialog ikut tema aplikasi


def mode_icon(kind: str, color: str) -> QIcon:
    """Ikon sederhana buatan sendiri untuk sidebar (bukan aset pihak lain)."""
    pm = QPixmap(64, 64)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    pen = QPen(QColor(color), 5)
    pen.setCapStyle(Qt.RoundCap)
    p.setPen(pen)
    if kind == "countdown":          # jam pasir
        p.drawLine(16, 10, 48, 10)
        p.drawLine(16, 54, 48, 54)
        p.drawLine(20, 12, 44, 52)
        p.drawLine(44, 12, 20, 52)
    else:                            # stopwatch: lingkaran + tombol + jarum
        p.drawEllipse(QRectF(12, 16, 40, 40))
        p.drawLine(32, 8, 32, 14)
        p.drawLine(26, 7, 38, 7)
        p.drawLine(QPointF(32, 36), QPointF(32, 24))
        p.drawLine(QPointF(32, 36), QPointF(40, 40))
    p.end()
    return QIcon(pm)


# --------------------------------------------------------------------------
def keep_display_awake(on: bool) -> None:
    """Cegah layar mati / screensaver selama timer berjalan (Windows)."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        ES_CONTINUOUS, ES_SYSTEM, ES_DISPLAY = 0x80000000, 0x00000001, 0x00000002
        flags = ES_CONTINUOUS | (ES_SYSTEM | ES_DISPLAY if on else 0)
        ctypes.windll.kernel32.SetThreadExecutionState(flags)
    except Exception:
        pass


class ColorButton(QPushButton):
    def __init__(self, color="#FFFFFF", on_change=None):
        super().__init__()
        self._on_change = on_change
        self.setFixedWidth(110)
        self.clicked.connect(self._pick)
        self.set_color(color)

    def set_color(self, color: str) -> None:
        self.color = QColor(color).name()
        light = QColor(color).lightness() > 140
        self.setText(self.color.upper())
        self.setStyleSheet(
            f"background:{self.color}; color:{'#000' if light else '#FFF'};"
            "border:1px solid #8C959F; border-radius:6px; font-family:Consolas,monospace;")

    def _pick(self):
        c = QColorDialog.getColor(QColor(self.color), self.window(), "Pilih warna",
                                  QColorDialog.DontUseNativeDialog)
        if c.isValid():
            self.set_color(c.name())
            if self._on_change:
                self._on_change(self.color)


class ShortcutFilter(QObject):
    """Pintasan keyboard yang aktif di jendela kendali maupun tampilan."""

    def __init__(self, win: "MainWindow"):
        super().__init__(win)
        self.win = win

    def eventFilter(self, obj, ev):
        if ev.type() != QEvent.KeyPress or ev.isAutoRepeat():
            return False
        if QApplication.activeModalWidget() or QApplication.activePopupWidget():
            return False
        active = QApplication.activeWindow()
        if active not in (self.win, self.win.display_window):
            return False
        key = ev.key()
        if ev.modifiers() & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier):
            return False
        fw = QApplication.focusWidget()
        typing = isinstance(fw, (QTextEdit, QPlainTextEdit, QKeySequenceEdit)) or (
            isinstance(fw, QLineEdit) and not isinstance(fw.parent(), QAbstractSpinBox))
        if typing and key not in (Qt.Key_F11, Qt.Key_Escape):
            return False
        return self.win.handle_key(key)


class MainWindow(QMainWindow):
    def __init__(self, store, sound_player: SoundPlayer | None = None, clock=None, system_dark=None):
        super().__init__()
        self.store = store
        self.s = store.data
        self.sound = sound_player or SoundPlayer()
        self.sound.on_error = self._on_sound_error
        self.engine = TimerEngine(clock=clock) if clock else TimerEngine()
        self.stopwatch = Stopwatch(clock=clock) if clock else Stopwatch()
        self.mode = self.s["app"].get("mode", "countdown")
        self.preview_sim = "live"
        self._system_dark = system_dark          # None = baca dari Windows; tes boleh mengisi
        self.theme_name = "light"
        self.auto_answer = True                  # jawaban konfirmasi saat message_sink aktif (tes)
        self._last_sound_error = ""
        self.display_window = DisplayWindow(config.APP_NAME)
        self._display_was_windowed = False
        self._bindings = []            # (section, key, setter) untuk sinkronisasi
        self._loading = False
        self._last_state = None
        # Tujuan pesan untuk pengguna. Bawaan: kotak dialog. Tes menggantinya.
        self.message_sink = None

        self.setWindowTitle(f"{config.APP_NAME} {config.APP_VERSION}")
        self.resize(1300, 820)

        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(400)
        self._save_timer.timeout.connect(self.save_settings)
        self._sound_prep_timer = QTimer(self)   # siapkan file volume setelah slider berhenti
        self._sound_prep_timer.setSingleShot(True)
        self._sound_prep_timer.setInterval(350)
        self._sound_prep_timer.timeout.connect(self.sound.prepare)

        self._build_ui()
        self._connect()
        self.refresh_screens()
        self.refresh_presets(select=self.s.get("last_preset", ""))
        self._load_duration_from_settings()
        self.set_theme(self.s["app"].get("theme", "system"), save=False)
        self.apply_settings(save=False)
        self._apply_mode(self.mode)
        self.on_state_changed(self.engine.state)
        self.on_sw_state_changed(self.stopwatch.state)
        self.spin_m.setFocus()
        try:   # ikuti perubahan tema Windows secara langsung
            QGuiApplication.styleHints().colorSchemeChanged.connect(self._on_system_scheme_changed)
        except Exception:
            pass

        self.key_filter = ShortcutFilter(self)
        QApplication.instance().installEventFilter(self.key_filter)
        for note in getattr(store, "notices", []):
            self.statusBar().showMessage(note, 8000)

    # ================================================================ pesan
    def notify(self, title: str, text: str, kind: str = "warning") -> None:
        """Tampilkan pesan ke pengguna (dialog), atau ke message_sink saat diuji."""
        if self.message_sink is not None:
            self.message_sink.append((kind, title, text))
            return
        box = {"warning": QMessageBox.warning, "info": QMessageBox.information,
               "error": QMessageBox.critical}.get(kind, QMessageBox.warning)
        box(self, title, text)

    def ask(self, title: str, text: str) -> bool:
        """Konfirmasi Ya/Tidak (dialog), atau jawaban otomatis saat diuji."""
        if self.message_sink is not None:
            self.message_sink.append(("question", title, text))
            return bool(self.auto_answer)
        box = QMessageBox(QMessageBox.Question, title, text, parent=self)
        yes = box.addButton("Ya", QMessageBox.YesRole)
        box.addButton("Tidak", QMessageBox.NoRole)
        box.setDefaultButton(yes)
        box.exec()
        return box.clickedButton() is yes

    # ================================================================ UI
    def _build_ui(self):
        central = QWidget(objectName="central")
        self.setCentralWidget(central)
        outer = QHBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # ---------------- sidebar: pilihan mode (mudah ditemukan)
        self.sidebar = QWidget(objectName="sidebar")
        self.sidebar.setFixedWidth(104)
        sb = QVBoxLayout(self.sidebar)
        sb.setContentsMargins(8, 12, 8, 12)
        sb.setSpacing(6)
        self.mode_buttons = {}
        self.mode_group = QButtonGroup(self)
        self.mode_group.setExclusive(True)
        for key, label, tip in (("countdown", "Hitung\nMundur", "Mode hitung mundur (Ctrl+1)"),
                                ("stopwatch", "Stopwatch", "Mode stopwatch dengan lap (Ctrl+2)")):
            b = QToolButton(objectName="mode")
            b.setText(label)
            b.setToolTip(tip)
            b.setCheckable(True)
            b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            b.setIconSize(QSize(30, 30))
            b.setMinimumHeight(78)
            b.setFocusPolicy(Qt.TabFocus)      # fokus hanya lewat Tab (penanda fokus putus-putus)
            b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            b.clicked.connect(lambda _=False, k=key: self.request_mode(k))
            self.mode_group.addButton(b)
            self.mode_buttons[key] = b
            sb.addWidget(b)
        sb.addStretch(1)
        outer.addWidget(self.sidebar)

        body = QWidget()
        outer.addWidget(body, 1)
        root = QHBoxLayout(body)
        root.setContentsMargins(12, 10, 12, 6)
        root.setSpacing(12)

        # ---------------- kolom kiri: kendali per mode + layar tampilan
        left_w = QWidget()
        left_w.setMinimumWidth(410)
        left_w.setMaximumWidth(470)
        left = QVBoxLayout(left_w)
        left.setContentsMargins(0, 0, 0, 0)
        root.addWidget(left_w, 0)
        self.mode_stack = QStackedWidget()
        self.mode_stack.addWidget(self._build_countdown_page())
        self.mode_stack.addWidget(self._build_stopwatch_page())
        left.addWidget(self.mode_stack, 1)

        g = QGroupBox("Layar tampilan")
        v = QVBoxLayout(g)
        row = QHBoxLayout()
        row.addWidget(QLabel("Tampilkan di:"))
        self.screen_combo = QComboBox()
        self.screen_combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        row.addWidget(self.screen_combo, 1)
        v.addLayout(row)
        row = QHBoxLayout()
        self.btn_full = QPushButton("⛶  Layar Penuh (F11)", objectName="accent")
        self.btn_window = QPushButton("Jendela")
        self.btn_close_disp = QPushButton("Tutup")
        row.addWidget(self.btn_full, 2)
        row.addWidget(self.btn_window, 1)
        row.addWidget(self.btn_close_disp, 1)
        v.addLayout(row)
        self.screen_hint = QLabel(objectName="hint")
        self.screen_hint.setWordWrap(True)
        v.addWidget(self.screen_hint)
        left.addWidget(g)

        self.keys_hint = QLabel(objectName="hint")
        self.keys_hint.setWordWrap(True)
        left.addWidget(self.keys_hint)

        for b in left_w.findChildren(QPushButton):
            b.setFocusPolicy(Qt.NoFocus)   # agar Space tidak "mengklik" tombol

        # ---------------- kolom kanan: pratinjau & pengaturan
        right = QVBoxLayout()
        root.addLayout(right, 1)
        head = QHBoxLayout()
        head.addWidget(QLabel("Pratinjau:", objectName="hint"))
        self.sim_buttons = {}
        self.sim_group = QButtonGroup(self)
        self.sim_group.setExclusive(True)
        for key, label in (("live", "Langsung"), ("idle", "Siap"), ("running", "Berjalan"),
                           ("paused", "Jeda"), ("finished", "Waktu Habis")):
            b = QPushButton(label, objectName="chip")
            b.setCheckable(True)
            b.setFocusPolicy(Qt.NoFocus)
            b.setToolTip("Simulasi hanya di pratinjau; timer dan layar proyektor tidak berubah."
                         if key != "live" else "Pratinjau mengikuti timer yang sebenarnya.")
            b.clicked.connect(lambda _=False, k=key: self.set_preview_sim(k))
            self.sim_group.addButton(b)
            self.sim_buttons[key] = b
            head.addWidget(b)
        self.sim_buttons["live"].setChecked(True)
        head.addStretch(1)
        right.addLayout(head)
        self.preview = TimerDisplay()
        self.preview.setMinimumHeight(240)
        self.preview.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        right.addWidget(self.preview, 3)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._scroll(self._build_appearance_tab()), "Tampilan")
        self.tabs.addTab(self._scroll(self._build_status_tab()), "Status")
        self.tabs.addTab(self._scroll(self._build_warning_tab()), "Peringatan")
        self.sound_tab_index = self.tabs.addTab(self._scroll(self._build_sound_tab()), "Suara")
        self.tabs.addTab(self._scroll(self._build_app_tab()), "Aplikasi")
        right.addWidget(self.tabs, 4)

        self.state_label = QLabel()
        self.statusBar().addPermanentWidget(self.state_label)
        self._build_menu()

    def _build_countdown_page(self):
        page = QWidget()
        left = QVBoxLayout(page)
        left.setContentsMargins(0, 0, 0, 0)
        g = QGroupBox("Durasi hitung mundur")
        gl = QGridLayout(g)
        self.spin_h, self.spin_m, self.spin_s = QSpinBox(), QSpinBox(), QSpinBox()
        for i, (sp, mx, lab) in enumerate(((self.spin_h, 23, "Jam"), (self.spin_m, 59, "Menit"),
                                           (self.spin_s, 59, "Detik"))):
            sp.setObjectName("time")
            sp.setRange(0, mx)
            sp.setAlignment(Qt.AlignCenter)
            sp.setWrapping(mx == 59)
            sp.setAccelerated(True)
            gl.addWidget(QLabel(lab, alignment=Qt.AlignCenter), 0, i)
            gl.addWidget(sp, 1, i)
        left.addWidget(g)

        g = QGroupBox("Kendali")
        v = QVBoxLayout(g)
        row = QHBoxLayout()
        self.btn_start = QPushButton("▶  Mulai", objectName="start")
        self.btn_pause = QPushButton("‖  Jeda", objectName="pause")
        self.btn_reset = QPushButton("⟲  Reset", objectName="reset")
        for b in (self.btn_start, self.btn_pause, self.btn_reset):
            b.setMinimumHeight(48)
            row.addWidget(b)
        v.addLayout(row)
        row = QHBoxLayout()
        self.adjust_buttons = []
        for label, delta in ((f"−{config.STEP_LARGE // 60} mnt", -config.STEP_LARGE),
                             (f"−{config.STEP_SMALL} dtk", -config.STEP_SMALL),
                             (f"+{config.STEP_SMALL} dtk", config.STEP_SMALL),
                             (f"+{config.STEP_LARGE // 60} mnt", config.STEP_LARGE)):
            b = QPushButton(label)
            b.clicked.connect(lambda _=False, d=delta: self.engine.adjust(d))
            self.adjust_buttons.append(b)
            row.addWidget(b)
        v.addLayout(row)
        left.addWidget(g)

        g = QGroupBox("Preset")
        v = QVBoxLayout(g)
        self.preset_combo = QComboBox()
        v.addWidget(self.preset_combo)
        row = QHBoxLayout()
        self.btn_preset_load = QPushButton("Muat")
        self.btn_preset_new = QPushButton("Simpan baru…")
        self.btn_preset_update = QPushButton("Perbarui")
        self.btn_preset_delete = QPushButton("Hapus")
        for b in (self.btn_preset_load, self.btn_preset_new, self.btn_preset_update, self.btn_preset_delete):
            row.addWidget(b)
        v.addLayout(row)
        row = QHBoxLayout()
        self.btn_preset_export = QPushButton("Ekspor semua…")
        self.btn_preset_import = QPushButton("Impor…")
        self.btn_preset_export.setToolTip("Simpan semua preset beserta file suaranya ke satu file "
                                          f"{config.PRESET_EXT} untuk dipindah ke PC lain.")
        self.btn_preset_import.setToolTip(f"Tambahkan preset dari file {config.PRESET_EXT}.")
        row.addWidget(self.btn_preset_export)
        row.addWidget(self.btn_preset_import)
        row.addStretch(1)
        v.addLayout(row)
        hint = QLabel("Preset menyimpan durasi, judul, detik peringatan, pilihan suara, "
                      "serta gaya dan teks status.", objectName="hint")
        hint.setWordWrap(True)
        v.addWidget(hint)
        left.addWidget(g)
        left.addStretch(1)
        return page

    def _build_stopwatch_page(self):
        page = QWidget()
        left = QVBoxLayout(page)
        left.setContentsMargins(0, 0, 0, 0)
        g = QGroupBox("Stopwatch")
        v = QVBoxLayout(g)
        self.sw_readout = QLabel("00:00.00", alignment=Qt.AlignCenter, objectName="readout")
        f = self.sw_readout.font()
        f.setPointSize(26)
        f.setBold(True)
        self.sw_readout.setFont(f)
        v.addWidget(self.sw_readout)
        row = QHBoxLayout()
        self.sw_start = QPushButton("▶  Mulai", objectName="start")
        self.sw_pause = QPushButton("‖  Jeda", objectName="pause")
        self.sw_lap = QPushButton("⚑  Lap", objectName="lap")
        self.sw_reset = QPushButton("⟲  Reset", objectName="reset")
        for b in (self.sw_start, self.sw_pause, self.sw_lap, self.sw_reset):
            b.setMinimumHeight(48)
            row.addWidget(b)
        v.addLayout(row)
        left.addWidget(g)

        g = QGroupBox("Daftar lap")
        v = QVBoxLayout(g)
        self.lap_table = QTableWidget(0, 3)
        self.lap_table.setHorizontalHeaderLabels(["Lap", "Waktu lap", "Total"])
        self.lap_table.verticalHeader().setVisible(False)
        self.lap_table.setAlternatingRowColors(True)
        self.lap_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.lap_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        hdr = self.lap_table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(1, QHeaderView.Stretch)
        hdr.setSectionResizeMode(2, QHeaderView.Stretch)
        self.lap_table.setMinimumHeight(160)
        v.addWidget(self.lap_table, 1)
        row = QHBoxLayout()
        self.btn_lap_copy = QPushButton("Salin")
        self.btn_lap_copy.setToolTip("Salin daftar lap ke clipboard (bisa ditempel di Excel/Word)")
        self.btn_lap_csv = QPushButton("Ekspor CSV…")
        self.lap_summary = QLabel(objectName="hint")
        row.addWidget(self.btn_lap_copy)
        row.addWidget(self.btn_lap_csv)
        row.addStretch(1)
        row.addWidget(self.lap_summary)
        v.addLayout(row)
        left.addWidget(g, 1)
        return page

    def _build_menu(self):
        mb = self.menuBar()
        m = mb.addMenu("&Berkas")
        self.act_export = m.addAction("Ekspor semua preset…", lambda: self.export_presets_dialog())
        self.act_import = m.addAction("Impor preset…", lambda: self.import_presets_dialog())
        m.addSeparator()
        self.act_lap_csv = m.addAction("Ekspor lap ke CSV…", lambda: self.export_laps_csv())
        m.addSeparator()
        m.addAction("Keluar", self.close)
        m = mb.addMenu("&Mode")
        self.mode_actions = {}
        grp = QActionGroup(self)
        for key, label, sc in (("countdown", "Hitung Mundur", "Ctrl+1"), ("stopwatch", "Stopwatch", "Ctrl+2")):
            act = QAction(label, self, checkable=True)
            act.setShortcut(QKeySequence(sc))
            act.triggered.connect(lambda _=False, k=key: self.request_mode(k))
            grp.addAction(act)
            m.addAction(act)
            self.mode_actions[key] = act
        m = mb.addMenu("&Tampilan")
        self.theme_actions = {}
        tm = m.addMenu("Tema panel operator")
        grp = QActionGroup(self)
        for key, label in THEME_CHOICES.items():
            act = QAction(label, self, checkable=True)
            act.triggered.connect(lambda _=False, k=key: self.set_theme(k))
            grp.addAction(act)
            tm.addAction(act)
            self.theme_actions[key] = act
        m.addSeparator()
        m.addAction("Layar penuh di layar terpilih (F11)", self.toggle_fullscreen)
        m.addAction("Tutup jendela tampilan", self.hide_display)
        m = mb.addMenu("Ba&ntuan")
        m.addAction(f"Tentang {config.APP_NAME}", self.show_about)

    def _scroll(self, w):
        sa = QScrollArea()
        sa.setWidgetResizable(True)
        sa.setFrameShape(QScrollArea.NoFrame)
        sa.setWidget(w)
        return sa

    # ---- helper binding: widget <-> self.s[section][key]
    def _set(self, sec, key, value):
        if self._loading:
            return
        self.s[sec][key] = value
        self.apply_settings()

    def _check(self, text, sec, key):
        cb = QCheckBox(text)
        cb.setChecked(bool(self.s[sec][key]))
        cb.toggled.connect(lambda v: self._set(sec, key, bool(v)))
        self._bindings.append((sec, key, cb.setChecked))
        return cb

    def _color(self, sec, key):
        btn = ColorButton(self.s[sec][key], lambda c: self._set(sec, key, c))
        self._bindings.append((sec, key, btn.set_color))
        return btn

    def _slider(self, sec, key, lo, hi, suffix="%"):
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        sl = QSlider(Qt.Horizontal)
        sl.setRange(lo, hi)
        lab = QLabel()
        lab.setMinimumWidth(44)
        sl.valueChanged.connect(lambda v: lab.setText(f"{v}{suffix}"))
        sl.setValue(int(self.s[sec][key]))
        lab.setText(f"{sl.value()}{suffix}")
        sl.valueChanged.connect(lambda v: self._set(sec, key, int(v)))
        h.addWidget(sl, 1)
        h.addWidget(lab)
        self._bindings.append((sec, key, sl.setValue))
        w.slider = sl
        return w

    def _line(self, sec, key):
        le = QLineEdit(self.s[sec][key])
        le.textChanged.connect(lambda t: self._set(sec, key, t))
        self._bindings.append((sec, key, le.setText))
        return le

    def _build_appearance_tab(self):
        w = QWidget()
        f = QFormLayout(w)
        f.setLabelAlignment(Qt.AlignRight)
        a = "appearance"
        self.title_edit = self._line(a, "title")
        row = QHBoxLayout()
        row.addWidget(self.title_edit, 1)
        row.addWidget(self._check("Tampilkan", a, "show_title"))
        f.addRow("Teks judul:", row)
        f.addRow("Ukuran judul:", self._slider(a, "title_scale", 3, 25))
        # Hanya font yang punya angka biasa (tanpa font simbol seperti Segoe MDL2 Assets)
        self.font_combo = QComboBox()
        self.font_combo.setMaxVisibleItems(18)
        for fam in digit_font_families():
            self.font_combo.addItem(fam, fam)
        self.font_combo.activated.connect(lambda _i: self._set(a, "font_family", self.font_combo.currentData()))
        self._bindings.append((a, "font_family", self._select_font_item))
        row = QHBoxLayout()
        row.addWidget(self.font_combo, 1)
        row.addWidget(self._check("Tebal", a, "font_bold"))
        f.addRow("Huruf:", row)
        self.font_note = QLabel(objectName="error")
        self.font_note.setWordWrap(True)
        self.font_note.setVisible(False)
        f.addRow("", self.font_note)
        self._select_font_item(self.s[a]["font_family"])
        self.digit_scale = self._slider(a, "digit_scale", 30, 100)
        f.addRow("Ukuran angka:", self.digit_scale)

        def pair(k1, k2, l1="Angka", l2="Latar"):
            r = QHBoxLayout()
            r.addWidget(QLabel(l1))
            r.addWidget(self._color(a, k1))
            r.addSpacing(12)
            r.addWidget(QLabel(l2))
            r.addWidget(self._color(a, k2))
            r.addStretch(1)
            return r
        f.addRow("Warna normal:", pair("digit_color", "background_color"))
        f.addRow("Warna peringatan:", pair("warning_digit_color", "warning_background_color"))
        f.addRow("Warna waktu habis:", pair("finished_digit_color", "finished_background_color"))
        f.addRow("Warna judul & progres:", pair("title_color", "progress_color", "Judul", "Progres"))
        f.addRow("", self._check("Tampilkan bilah progres", a, "show_progress"))
        f.addRow("", self._check("Sembunyikan kursor mouse di layar penuh", "display", "hide_cursor"))
        btn = QPushButton("Kembalikan tampilan, peringatan, dan suara ke bawaan")
        btn.setFocusPolicy(Qt.NoFocus)
        btn.clicked.connect(self.reset_appearance)
        f.addRow("", btn)
        return w

    def _select_font_item(self, family):
        """Pilih font di daftar. Font yang tidak ada di daftar (mis. font simbol dari
        preset lama) tetap ditampilkan & disimpan apa adanya, tapi angka memakai
        font pengganti — lihat fonts.resolve_digit_family."""
        combo = self.font_combo
        for i in range(combo.count() - 1, -1, -1):
            if combo.itemData(i, Qt.UserRole + 1):
                combo.removeItem(i)
        idx = combo.findData(family)
        if idx < 0:
            used, _reason = resolve_digit_family(family)
            combo.insertItem(0, f"{family}  (tidak cocok untuk angka → memakai {used})", family)
            combo.setItemData(0, True, Qt.UserRole + 1)
            idx = 0
        combo.setCurrentIndex(idx)

    def _update_font_note(self):
        note = self.preview.font_note
        self.font_note.setText(f"⚠ {note}. Angka memakai font “{self.preview.family}”. "
                               "Pengaturan/preset tidak diubah; pilih font lain bila perlu." if note else "")
        self.font_note.setVisible(bool(note))

    def _build_status_tab(self):
        w = QWidget()
        root = QVBoxLayout(w)
        root.setSpacing(8)
        a = "appearance"
        g = QGroupBox("Gaya tampilan status (saat JEDA dan WAKTU HABIS)")
        v = QVBoxLayout(g)
        self.status_style_buttons = {}
        self.status_style_group = QButtonGroup(self)
        desc = {
            "classic": "Angka waktu besar, teks status kecil di bawahnya (tampilan awal).",
            "banner": "Angka waktu tetap terbaca, teks status besar dalam pita di area utama.",
            "full": "Teks status menjadi fokus utama; sisa waktu lebih kecil di bawah teks.",
        }
        for key, label in STATUS_STYLES.items():
            rb = QRadioButton(f"{label}")
            rb.toggled.connect(lambda on, k=key: on and not self._loading and self._on_status_style(k))
            self.status_style_group.addButton(rb)
            self.status_style_buttons[key] = rb
            v.addWidget(rb)
            lab = QLabel(desc[key], objectName="hint")
            lab.setWordWrap(True)
            lab.setContentsMargins(24, 0, 0, 4)
            v.addWidget(lab)
        self._bindings.append((a, "status_style", self._select_status_style))
        self._select_status_style(self.s[a]["status_style"])
        root.addWidget(g)

        g = QGroupBox("Teks status")
        f = QFormLayout(g)
        f.setLabelAlignment(Qt.AlignRight)
        self.paused_edit = self._line(a, "paused_text")
        self.paused_edit.setPlaceholderText("JEDA")
        self.finished_edit = self._line(a, "finished_text")
        self.finished_edit.setPlaceholderText("WAKTU HABIS")
        for le in (self.paused_edit, self.finished_edit):
            le.setMaxLength(120)
        self.paused_edit.textEdited.connect(lambda _t: self.set_preview_sim("paused"))
        self.finished_edit.textEdited.connect(lambda _t: self.set_preview_sim("finished"))
        f.addRow("Teks saat jeda:", self.paused_edit)
        f.addRow("Teks waktu habis:", self.finished_edit)
        note = QLabel("Contoh: ISTIRAHAT, SESI SELESAI. Teks hanya mengubah tampilan, bukan cara kerja "
                      "timer. Teks panjang otomatis dikecilkan dan boleh menjadi dua baris. "
                      "Bila dikosongkan, dipakai teks bawaan. Gunakan tombol Pratinjau (Jeda / Waktu "
                      "Habis) di atas untuk melihat hasilnya tanpa menunggu timer.", objectName="hint")
        note.setWordWrap(True)
        f.addRow("", note)
        root.addWidget(g)
        root.addStretch(1)
        return w

    def _on_status_style(self, style):
        self._set("appearance", "status_style", style)
        if self.preview_sim in ("live", "idle", "running"):     # tunjukkan contoh langsung
            self.set_preview_sim("finished" if self.mode == "countdown" else "paused")

    def _select_status_style(self, style):
        rb = self.status_style_buttons.get(style) or self.status_style_buttons["classic"]
        prev = self._loading
        self._loading = True
        try:
            rb.setChecked(True)
        finally:
            self._loading = prev

    def _build_app_tab(self):
        w = QWidget()
        root = QVBoxLayout(w)
        g = QGroupBox("Tema panel operator")
        v = QVBoxLayout(g)
        self.theme_buttons = {}
        self.theme_group = QButtonGroup(self)
        for key, label in THEME_CHOICES.items():
            rb = QRadioButton(label)
            rb.toggled.connect(lambda on, k=key: on and not self._loading and self.set_theme(k))
            self.theme_group.addButton(rb)
            self.theme_buttons[key] = rb
            v.addWidget(rb)
        lab = QLabel("Tema hanya mengubah jendela kendali ini (tombol, tab, menu, dialog, daftar lap). "
                     "Warna timer di proyektor tetap mengikuti tab Tampilan.", objectName="hint")
        lab.setWordWrap(True)
        v.addWidget(lab)
        root.addWidget(g)
        g = QGroupBox("Data aplikasi")
        v = QVBoxLayout(g)
        from .storage import settings_dir
        self.data_label = QLabel(f"Pengaturan, preset, dan salinan suara disimpan di:<br><b>{settings_dir()}</b>")
        self.data_label.setWordWrap(True)
        self.data_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        v.addWidget(self.data_label)
        root.addWidget(g)
        root.addStretch(1)
        return w

    def _build_warning_tab(self):
        w = QWidget()
        root = QVBoxLayout(w)
        root.setSpacing(8)
        sec = "warning"

        # Ringkasan di atas agar langsung terlihat
        self.warning_summary = QLabel(objectName="summary")
        self.warning_summary.setWordWrap(True)
        root.addWidget(self.warning_summary)

        # 1) Kapan peringatan dimulai
        g = QGroupBox("Kapan peringatan dimulai")
        row = QHBoxLayout(g)
        row.addWidget(QLabel("Mulai pada"))
        self.warn_spin = QSpinBox()
        self.warn_spin.setRange(1, 3600)
        self.warn_spin.setSuffix(" detik terakhir")
        self.warn_spin.setMinimumWidth(170)
        self.warn_spin.setValue(int(self.s[sec]["start_seconds"]))
        self.warn_spin.valueChanged.connect(lambda v: self._set(sec, "start_seconds", int(v)))
        self._bindings.append((sec, "start_seconds", self.warn_spin.setValue))
        row.addWidget(self.warn_spin)
        row.addSpacing(16)
        row.addWidget(QLabel("Pilihan cepat:"))
        self.warn_quick = {}
        for n in config.WARNING_QUICK_CHOICES:
            b = QPushButton(f"{n // 60} mnt" if n >= 60 and n % 60 == 0 else f"{n} dtk", objectName="chip")
            b.setCheckable(True)
            b.setFocusPolicy(Qt.NoFocus)
            b.clicked.connect(lambda _=False, n=n: self.warn_spin.setValue(n))
            self.warn_quick[n] = b
            row.addWidget(b)
        row.addStretch(1)
        root.addWidget(g)

        # 2) Jenis peringatan
        g = QGroupBox("Jenis peringatan — boleh dipilih lebih dari satu")
        grid = QGridLayout(g)
        grid.setHorizontalSpacing(28)
        grid.setVerticalSpacing(0)
        items = [
            ("tick_enabled", "Bunyi setiap detik", "Suara dan volumenya diatur di tab Suara."),
            ("color_enabled", "Ubah warna angka dan latar", "Warna peringatan diatur di tab Tampilan."),
            ("blink_enabled", "Angka berkedip", "Angka menghilang sesaat setiap detik."),
            ("end_sound_enabled", "Suara saat waktu habis", "Berbunyi sekali saat mencapai 00:00."),
        ]
        for i, (key, text, hint) in enumerate(items):
            r, c = divmod(i, 2)
            grid.addWidget(self._check(text, sec, key), r * 2, c)
            lab = QLabel(hint, objectName="hint")
            lab.setWordWrap(True)
            lab.setContentsMargins(24, 0, 0, 8)
            grid.addWidget(lab, r * 2 + 1, c)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        root.addWidget(g)

        # 3) Setelah waktu habis
        g = QGroupBox("Setelah waktu habis")
        v = QVBoxLayout(g)
        v.addWidget(self._check("Lanjut hitung kelebihan waktu (tampil +00:15)", sec, "overtime"))
        lab = QLabel("Jika tidak dicentang, timer berhenti di 00:00.", objectName="hint")
        lab.setContentsMargins(24, 0, 0, 0)
        v.addWidget(lab)
        root.addWidget(g)

        root.addStretch(1)
        return w

    def _update_warning_summary(self):
        w, snd = self.s["warning"], self.s["sound"]
        n = int(w["start_seconds"])
        when = f"{n // 60} menit" if n >= 60 and n % 60 == 0 else f"{n} detik"

        def sound_name(slot):
            c = snd[slot]
            if c["source"] == "none":
                return "tanpa suara"
            if c["source"] == "file":
                return f"file “{c['original_name'] or c['file']}”"
            cat = TICK_SOUNDS if slot == "tick" else END_SOUNDS
            return cat.get(c["builtin"], ("?",))[0]
        during = []
        if w["tick_enabled"]:
            during.append(f"bunyi tiap detik ({sound_name('tick')}, {snd['tick']['volume']}%)")
        if w["color_enabled"]:
            during.append("warna berubah")
        if w["blink_enabled"]:
            during.append("angka berkedip")
        end = []
        if w["end_sound_enabled"]:
            end.append(f"bunyi {sound_name('end')} ({snd['end']['volume']}%)")
        end.append("lanjut hitung kelebihan waktu" if w["overtime"] else "timer berhenti di 00:00")
        self.warning_summary.setText(
            f"<b>Ringkasan:</b> pada {when} terakhir → "
            f"{', '.join(during) if during else 'tidak ada peringatan'}.<br>"
            f"Saat 00:00 → {', '.join(end)}.")
        for k, b in self.warn_quick.items():
            b.setChecked(k == n)

    # ---------------------------------------------------------------- suara
    def _build_sound_tab(self):
        w = QWidget()
        root = QVBoxLayout(w)
        root.setSpacing(10)
        self.sound_ui = {}
        self.sound_device_label = QLabel(objectName="error")   # perangkat suara / galat putar
        self.sound_device_label.setWordWrap(True)
        self.sound_device_label.setVisible(False)
        root.addWidget(self.sound_device_label)
        root.addWidget(self._build_sound_group("tick", "Bunyi peringatan tiap detik"))
        root.addWidget(self._build_sound_group("end", "Bunyi saat waktu habis"))
        note = QLabel(
            "Format yang didukung: <b>WAV</b>. File yang Anda pilih disalin ke folder data aplikasi, "
            "jadi tetap berbunyi walau file asal di Downloads dipindah atau dihapus, dan ikut "
            "tersimpan saat preset diekspor. Bunyi tiap detik maksimal "
            f"{MAX_SECONDS['tick']:.0f} detik, bunyi waktu habis maksimal {MAX_SECONDS['end']:.0f} detik "
            "(lebih panjang akan dipotong). Volume relatif terhadap volume Windows.",
            objectName="hint")
        note.setWordWrap(True)
        root.addWidget(note)
        root.addStretch(1)
        return w

    def _build_sound_group(self, slot, title):
        catalog = TICK_SOUNDS if slot == "tick" else END_SOUNDS
        g = QGroupBox(title)
        f = QFormLayout(g)
        f.setLabelAlignment(Qt.AlignRight)
        combo = QComboBox()
        combo.addItem("Tanpa suara", "none")
        for k, (label, _) in catalog.items():
            combo.addItem(f"Bawaan: {label}", f"builtin:{k}")
        combo.addItem("File sendiri…", "file")
        combo.activated.connect(lambda _i, s=slot: self._on_sound_source_chosen(s))
        f.addRow("Sumber:", combo)
        status = QLabel(objectName="error")     # pesan bila file hilang/rusak
        status.setWordWrap(True)
        status.setVisible(False)
        f.addRow("", status)

        file_row = QHBoxLayout()
        file_lab = QLabel()
        file_lab.setWordWrap(True)
        file_lab.setTextInteractionFlags(Qt.TextSelectableByMouse)
        pick = QPushButton("📂 Pilih File…")
        pick.clicked.connect(lambda _=False, s=slot: self.choose_sound_file(s))
        file_row.addWidget(file_lab, 1)
        file_row.addWidget(pick)
        f.addRow("File:", file_row)

        vol_w = QWidget()
        vh = QHBoxLayout(vol_w)
        vh.setContentsMargins(0, 0, 0, 0)
        slider = QSlider(Qt.Horizontal)
        slider.setRange(0, 100)
        vol_lab = QLabel()
        vol_lab.setMinimumWidth(44)
        slider.valueChanged.connect(lambda v, lab=vol_lab: lab.setText(f"{v}%"))
        slider.valueChanged.connect(lambda v, s=slot: self._set_sound(s, volume=int(v)))
        vh.addWidget(slider, 1)
        vh.addWidget(vol_lab)
        f.addRow("Volume:", vol_w)

        row = QHBoxLayout()
        play = QPushButton("▶ Dengarkan")
        stop = QPushButton("■ Hentikan")
        play.clicked.connect(lambda _=False, s=slot: self.preview_sound(s))
        stop.clicked.connect(self.stop_sounds)
        row.addWidget(play)
        row.addWidget(stop)
        row.addStretch(1)
        f.addRow("", row)

        for b in (pick, play, stop):
            b.setFocusPolicy(Qt.NoFocus)
        self.sound_ui[slot] = {"combo": combo, "file": file_lab, "pick": pick, "slider": slider,
                               "vol_label": vol_lab, "play": play, "stop": stop, "status": status}
        return g

    def _set_sound(self, slot, **kw):
        if self._loading:
            return
        self.s["sound"][slot].update(kw)
        self.apply_settings()

    def _on_sound_source_chosen(self, slot):
        data = self.sound_ui[slot]["combo"].currentData() or "none"
        if data == "file":
            if self.s["sound"][slot].get("file"):
                self._set_sound(slot, source="file")
            elif not self.choose_sound_file(slot):
                self._sync_sound_widgets()          # dibatalkan: kembalikan pilihan lama
        elif data.startswith("builtin:"):
            self._set_sound(slot, source="builtin", builtin=data.split(":", 1)[1])
        else:
            self._set_sound(slot, source="none")

    def choose_sound_file(self, slot, path=None) -> bool:
        """Pilih file suara, periksa, lalu salin ke folder data aplikasi."""
        if path is None:
            path, _ = QFileDialog.getOpenFileName(
                self, f"Pilih file untuk {SLOT_LABEL[slot]}", "",
                "File suara WAV (*.wav *.wave);;Semua file (*.*)", options=FILE_DIALOG_OPTS)
            if not path:
                return False
        try:
            info = import_sound(path, slot)
        except SoundFileError as e:
            self.notify("File suara tidak bisa dipakai", str(e))
            return False
        except OSError as e:
            self.notify("Gagal menyalin suara",
                        f"Salinan suara tidak bisa disimpan ke folder data aplikasi:\n{e}", "error")
            return False
        self._set_sound(slot, source="file", file=info["file"], original_name=info["original_name"])
        msg = (f"Suara “{info['original_name']}” ({info['seconds']:.1f} dtk) disalin ke data aplikasi "
               f"untuk {SLOT_LABEL[slot]}.")
        if info["trimmed"]:
            msg += f" File lebih dari {MAX_SECONDS[slot]:.0f} detik, jadi dipotong."
        self.statusBar().showMessage(msg, 8000)
        self._cleanup_sounds()
        self.schedule_save()
        return True

    def preview_sound(self, slot):
        self.sound.stop_all()
        cfg = self.s["sound"][slot]
        if cfg["source"] == "none":
            self.statusBar().showMessage(f"{SLOT_LABEL[slot].capitalize()}: Tanpa suara dipilih.", 4000)
            return
        if cfg["volume"] == 0:
            self.statusBar().showMessage(f"{SLOT_LABEL[slot].capitalize()}: volume 0%.", 4000)
            return
        self.sound.play(slot)

    def stop_sounds(self):
        self.sound.stop_all()

    def _sync_sound_widgets(self):
        prev = self._loading
        self._loading = True
        try:
            for slot in SLOTS:
                ui, cfg = self.sound_ui[slot], self.s["sound"][slot]
                combo = ui["combo"]
                file_idx = combo.findData("file")
                combo.setItemText(file_idx, f"File sendiri: {cfg['original_name']}"
                                  if cfg["file"] else "File sendiri…")
                if cfg["source"] == "none":
                    idx = combo.findData("none")
                elif cfg["source"] == "file":
                    idx = file_idx
                else:
                    idx = combo.findData(f"builtin:{cfg['builtin']}")
                combo.setCurrentIndex(max(0, idx))
                ui["file"].setText(f"<b>{cfg['original_name']}</b> <span style='color:#57606A'>"
                                   f"(salinan: {cfg['file']})</span>" if cfg["file"]
                                   else "<span style='color:#57606A'>Belum ada file. "
                                        "Klik “Pilih File…”.</span>")
                ui["slider"].setValue(int(cfg["volume"]))
                ui["vol_label"].setText(f"{int(cfg['volume'])}%")
                on = cfg["source"] != "none"
                ui["slider"].setEnabled(on)
                ui["play"].setEnabled(on)
        finally:
            self._loading = prev
        self._update_sound_status()

    def _update_sound_status(self):
        any_problem = False
        for slot in SLOTS:
            msg = self.sound.problems.get(slot, "")
            lab = self.sound_ui[slot]["status"]
            lab.setText("⚠ " + msg if msg else "")
            lab.setVisible(bool(msg))
            any_problem |= bool(msg)
        general = self.sound.device_problem or self._last_sound_error
        self.sound_device_label.setText("⚠ " + general if general else "")
        self.sound_device_label.setVisible(bool(general))
        any_problem |= bool(general)
        self.tabs.setTabText(self.sound_tab_index, "Suara ⚠" if any_problem else "Suara")

    def _cleanup_sounds(self):
        try:
            cleanup_unused(referenced_files(self.s))
        except OSError:
            pass

    # ================================================================ sinyal
    def _connect(self):
        for sp in (self.spin_h, self.spin_m, self.spin_s):
            sp.valueChanged.connect(self._on_duration_spin)
        self.btn_start.clicked.connect(self.start_or_resume)
        self.btn_pause.clicked.connect(self.pause_or_resume)
        self.btn_reset.clicked.connect(self.engine.reset)
        self.btn_full.clicked.connect(self.show_display_fullscreen)
        self.btn_window.clicked.connect(self.show_display_windowed)
        self.btn_close_disp.clicked.connect(self.hide_display)
        self.screen_combo.currentIndexChanged.connect(self._on_screen_selected)
        self.btn_preset_load.clicked.connect(lambda: self.load_preset(self.preset_combo.currentText()))
        self.preset_combo.activated.connect(lambda _: self.load_preset(self.preset_combo.currentText()))
        self.btn_preset_new.clicked.connect(lambda: self.save_new_preset())
        self.btn_preset_update.clicked.connect(self.update_preset)
        self.btn_preset_delete.clicked.connect(self.delete_preset)
        self.btn_preset_export.clicked.connect(lambda: self.export_presets_dialog())
        self.btn_preset_import.clicked.connect(lambda: self.import_presets_dialog())

        self.engine.updated.connect(self.refresh_display)
        self.engine.state_changed.connect(self.on_state_changed)
        self.engine.second_changed.connect(self.on_second_changed)
        self.engine.finished.connect(self.on_finished)

        self.sw_start.clicked.connect(self.sw_start_clicked)
        self.sw_pause.clicked.connect(self.sw_pause_clicked)
        self.sw_reset.clicked.connect(self.stopwatch.reset)
        self.sw_lap.clicked.connect(self.stopwatch.lap)
        self.btn_lap_copy.clicked.connect(self.copy_laps)
        self.btn_lap_csv.clicked.connect(lambda: self.export_laps_csv())
        self.stopwatch.updated.connect(self.refresh_stopwatch)
        self.stopwatch.state_changed.connect(self.on_sw_state_changed)
        self.stopwatch.lap_added.connect(self._on_lap_added)
        self.stopwatch.laps_cleared.connect(self._on_laps_cleared)

        self.display_window.toggle_fullscreen_requested.connect(self.toggle_fullscreen)

        app = QGuiApplication.instance()
        app.screenAdded.connect(lambda _s: self.refresh_screens())
        app.screenRemoved.connect(lambda _s: self.refresh_screens())

    # ================================================================ durasi
    def _load_duration_from_settings(self):
        d = self.s["duration"]
        self._set_spins(d["h"], d["m"], d["s"])

    def _set_spins(self, h, m, s):
        for sp, v in ((self.spin_h, h), (self.spin_m, m), (self.spin_s, s)):
            sp.blockSignals(True)
            sp.setValue(int(v))
            sp.blockSignals(False)
        self._on_duration_spin()

    def _on_duration_spin(self, *_):
        h, m, s = self.spin_h.value(), self.spin_m.value(), self.spin_s.value()
        self.s["duration"] = {"h": h, "m": m, "s": s}
        self.engine.set_duration(h * 3600 + m * 60 + s)
        self._sync_buttons()
        self.schedule_save()

    def start_or_resume(self):
        if self.engine.state == IDLE:
            self.engine.start()

    def pause_or_resume(self):
        if self.engine.state != IDLE:
            self.engine.toggle()

    # ================================================================ pintasan
    def handle_key(self, key) -> bool:
        sw = self.mode == "stopwatch"
        if key == Qt.Key_Space:
            self.stopwatch.toggle() if sw else self.engine.toggle()
        elif key == Qt.Key_R:
            self.stopwatch.reset() if sw else self.engine.reset()
        elif key == Qt.Key_L and sw:
            self.stopwatch.lap()
        elif key == Qt.Key_F11:
            self.toggle_fullscreen()
        elif key == Qt.Key_Escape:
            return self.exit_fullscreen()
        elif key in (Qt.Key_Plus, Qt.Key_Equal) and not sw:
            self.engine.adjust(config.STEP_LARGE)
        elif key in (Qt.Key_Minus, Qt.Key_Underscore) and not sw:
            self.engine.adjust(-config.STEP_LARGE)
        else:
            return False
        return True

    # ================================================================ tampilan
    def apply_settings(self, save=True):
        a = dict(self.s["appearance"])
        self.preview.set_appearance(a)
        self.display_window.display.set_appearance(a)
        self.display_window.hide_cursor = bool(self.s["display"]["hide_cursor"])
        self.engine.overtime = bool(self.s["warning"]["overtime"])
        self.sound.configure(self.s["sound"])
        self._sound_prep_timer.start()
        self._sync_sound_widgets()
        self._update_warning_summary()
        self._update_font_note()
        self.refresh_current()
        if save:
            self.schedule_save()

    def display_mode(self, rem: float, st=None) -> str:
        st = self.engine.state if st is None else st
        w = self.s["warning"]
        if st == FINISHED:
            return "finished"
        if st in (RUNNING, PAUSED) and w["color_enabled"] and 0 < rem and \
                int(-(-rem // 1)) <= int(w["start_seconds"]):
            return "warning"
        return "normal"

    def status_text(self, which: str) -> str:
        """Teks status kustom; bila kosong dipakai teks bawaan. Hanya tampilan."""
        key = "paused_text" if which == "paused" else "finished_text"
        txt = (self.s["appearance"].get(key) or "").strip()
        return txt or config.DEFAULT_SETTINGS["appearance"][key]

    def refresh_current(self):
        if self.mode == "stopwatch":
            self.refresh_stopwatch(self.stopwatch.elapsed())
        else:
            self.refresh_display(self.engine.remaining())
        if self.preview_sim != "live":
            self._render_sim()

    def _countdown_view(self, rem: float, st: str, running: bool):
        w = self.s["warning"]
        mode = self.display_mode(rem, st)
        status = ""
        if st == FINISHED:
            status = self.status_text("finished")
            if not running and w["overtime"] and rem < 0:
                status = f"{status} — {self.status_text('paused')}"
        elif st == PAUSED:
            status = self.status_text("paused")
        in_warning = st == RUNNING and 0 < rem <= w["start_seconds"]
        blink = bool(w["blink_enabled"] and in_warning and (rem % 1.0) < 0.3)
        dur = self.engine.duration
        progress = max(0.0, min(1.0, rem / dur)) if dur > 0 else 0.0
        return dict(text=format_time(rem), status=status, progress=progress, mode=mode, blink_hidden=blink)

    def refresh_display(self, rem: float):
        if self.mode != "countdown":
            return
        st = self.engine.state
        view = self._countdown_view(rem, st, self.engine.is_running)
        self.display_window.display.set_state(**view)
        if self.preview_sim == "live":
            self.preview.set_state(**view)
        names = {IDLE: "Siap", RUNNING: "Berjalan", PAUSED: "Dijeda", FINISHED: "Waktu habis"}
        self.state_label.setText(f"Hitung mundur: {names.get(st, st)}  ·  Sisa {format_time(rem)}")

    # ---- simulasi keadaan di pratinjau (tidak mengubah timer / proyektor)
    def set_preview_sim(self, key: str):
        if self.mode == "stopwatch" and key == "finished":
            key = "paused"
        self.preview_sim = key
        btn = self.sim_buttons.get(key)
        if btn and not btn.isChecked():
            btn.setChecked(True)
        self.refresh_current()

    def _render_sim(self):
        key = self.preview_sim
        if self.mode == "stopwatch":
            el = {"idle": 0.0, "running": 83.4, "paused": 83.4}[key]
            st = {"idle": "idle", "running": "running", "paused": "paused"}[key]
            self.preview.set_state(**self._stopwatch_view(el, st))
            return
        dur = self.engine.duration or 600
        rem = {"idle": dur, "running": dur * 0.62, "paused": dur * 0.62, "finished": 0.0}[key]
        st = {"idle": IDLE, "running": RUNNING, "paused": PAUSED, "finished": FINISHED}[key]
        self.preview.set_state(**self._countdown_view(rem, st, key == "running"))

    def on_second_changed(self, sec: int):
        w = self.s["warning"]
        if self.mode == "countdown" and self.engine.state == RUNNING and w["tick_enabled"] and 0 < sec <= int(w["start_seconds"]):
            self.sound.play("tick")

    def on_finished(self):
        if self.s["warning"]["end_sound_enabled"]:
            self.sound.play("end")

    def on_state_changed(self, st: str):
        idle = st == IDLE
        for sp in (self.spin_h, self.spin_m, self.spin_s):
            sp.setEnabled(idle)
        if idle and self._last_state not in (None, IDLE):
            self.sound.stop_all()              # Reset menghentikan bunyi yang masih berjalan
        self._last_state = st
        self._sync_buttons()
        keep_display_awake(self.engine.is_running or self.stopwatch.is_running)
        self.refresh_display(self.engine.remaining())

    def _restyle(self, button, name):
        if button.objectName() != name:
            button.setObjectName(name)
            button.style().unpolish(button)
            button.style().polish(button)

    def _sync_buttons(self):
        """Label & status tombol selalu mengikuti keadaan timer.

        Diam      : [Mulai ✓]  [Jeda ✗]    [Reset ✗]
        Berjalan  : [Mulai ✗]  [Jeda ✓]    [Reset ✓]   (termasuk hitung kelebihan waktu)
        Dijeda    : [Mulai ✗]  [Lanjut ✓]  [Reset ✓]
        Habis     : [Mulai ✗]  [Jeda ✗]    [Reset ✓]   (jika kelebihan waktu tidak dihitung)
        """
        e = self.engine
        st, running = e.state, e.is_running
        can_resume = not running and (st == PAUSED or (st == FINISHED and e.overtime))
        self.btn_start.setText("▶  Mulai")
        self.btn_start.setEnabled(st == IDLE and e.duration > 0)
        self.btn_start.setToolTip("Mulai hitung mundur (Space)" if e.duration > 0
                                  else "Isi durasi lebih dari 0 detik")
        if running:
            self.btn_pause.setText("‖  Jeda")
            self.btn_pause.setToolTip("Jeda (Space)")
            self.btn_pause.setEnabled(True)
            self._restyle(self.btn_pause, "pause")
        elif can_resume:
            self.btn_pause.setText("▶  Lanjut")
            self.btn_pause.setToolTip("Lanjutkan (Space)")
            self.btn_pause.setEnabled(True)
            self._restyle(self.btn_pause, "start")
        else:
            self.btn_pause.setText("‖  Jeda")
            self.btn_pause.setToolTip("Belum berjalan" if st == IDLE else "Waktu habis — tekan Reset (R)")
            self.btn_pause.setEnabled(False)
            self._restyle(self.btn_pause, "pause")
        self.btn_reset.setEnabled(st != IDLE)

    # ================================================================ layar
    def refresh_screens(self):
        screens = QGuiApplication.screens()
        primary = QGuiApplication.primaryScreen()
        wanted = self.s["display"].get("screen") or ""
        self.screen_combo.blockSignals(True)
        self.screen_combo.clear()
        for i, sc in enumerate(screens):
            g = sc.geometry()
            nice = sc.model() or sc.name() or "Monitor"
            label = f"Layar {i + 1}: {nice} ({g.width()}×{g.height()})"
            if sc is primary:
                label += " — utama"
            self.screen_combo.addItem(label, sc.name())
        idx = self.screen_combo.findData(wanted) if wanted else -1
        if idx < 0:   # bawaan: layar non-utama (proyektor) bila ada
            idx = next((i for i, sc in enumerate(screens) if sc is not primary), 0)
        self.screen_combo.setCurrentIndex(idx)
        self.screen_combo.blockSignals(False)
        if len(screens) > 1:
            self.screen_hint.setText("Mode proyektor: timer tampil penuh di layar terpilih, "
                                     "tombol kendali tetap di laptop.")
        else:
            self.screen_hint.setText("Hanya satu layar terdeteksi. Saat layar penuh, gunakan pintasan "
                                     "keyboard (Space, R, Esc). Klik dua kali tampilan untuk keluar.")

    def _on_screen_selected(self, _i):
        self.s["display"]["screen"] = self.screen_combo.currentData() or ""
        self.schedule_save()
        if self.display_window.isVisible() and self.display_window.isFullScreen():
            self.show_display_fullscreen()

    def target_screen(self):
        name = self.screen_combo.currentData()
        for sc in QGuiApplication.screens():
            if sc.name() == name:
                return sc
        return QGuiApplication.primaryScreen()

    def show_display_fullscreen(self):
        dw = self.display_window
        sc = self.target_screen()
        geo = sc.geometry()
        if not dw.isFullScreen():
            self._display_was_windowed = dw.isVisible()
        if dw.isFullScreen():
            dw.showNormal()
        dw.move(geo.topLeft())
        if not dw.isVisible():
            dw.resize(min(960, geo.width()), min(540, geo.height()))
            dw.show()
        if dw.windowHandle() is not None:
            dw.windowHandle().setScreen(sc)
        dw.setGeometry(geo)
        dw.showFullScreen()
        dw.raise_()
        if sc is self.screen() and len(QGuiApplication.screens()) > 1:
            dw.activateWindow()
        elif sc is not self.screen():
            self.activateWindow()       # kendali tetap aktif di laptop
        else:
            dw.activateWindow()

    def show_display_windowed(self):
        dw = self.display_window
        if dw.isFullScreen():
            dw.showNormal()
        if not dw.isVisible():
            geo = self.target_screen().availableGeometry()
            dw.resize(min(960, geo.width() - 80), min(540, geo.height() - 80))
            dw.move(geo.center() - dw.rect().center())
            dw.show()
        dw.raise_()

    def hide_display(self):
        dw = self.display_window
        dw.unsetCursor()
        dw.hide()
        dw.setWindowState(Qt.WindowNoState)     # jangan simpan status layar penuh saat tersembunyi
        self.activateWindow()

    def toggle_fullscreen(self):
        if self.display_window.isVisible() and self.display_window.isFullScreen():
            self.exit_fullscreen()
        else:
            self.show_display_fullscreen()

    def exit_fullscreen(self) -> bool:
        dw = self.display_window
        if not (dw.isVisible() and dw.isFullScreen()):
            return False
        if self._display_was_windowed:
            dw.showNormal()
            dw.unsetCursor()
        else:
            self.hide_display()
        self.activateWindow()
        return True

    # ================================================================ preset
    def refresh_presets(self, select=""):
        self.preset_combo.blockSignals(True)
        self.preset_combo.clear()
        for p in self.s["presets"]:
            self.preset_combo.addItem(f"{p['name']}", p["name"])
        i = self.preset_combo.findData(select)
        if i >= 0:
            self.preset_combo.setCurrentIndex(i)
        self.preset_combo.blockSignals(False)
        has = self.preset_combo.count() > 0
        for b in (self.btn_preset_load, self.btn_preset_update, self.btn_preset_delete):
            b.setEnabled(has)

    def _find_preset(self, name):
        return next((p for p in self.s["presets"] if p["name"] == name), None)

    def load_preset(self, name, confirm=True):
        p = self._find_preset(name)
        if not p:
            return False
        if self.mode != "countdown" and not self.request_mode("countdown", confirm=confirm):
            return False
        if confirm and self.engine.state in (RUNNING, PAUSED, FINISHED):
            if not self.ask("Muat preset", f"Timer sedang dipakai. Muat “{name}” dan reset timer?"):
                return False
        self.engine.reset()
        self._set_spins(p.get("h", 0), p.get("m", 0), p.get("s", 0))
        if "title" in p:
            self.title_edit.setText(p["title"])
        if "warn" in p:
            self.warn_spin.setValue(int(p["warn"]))
        # Gaya & teks status: preset lama (tanpa data ini) dimuat dengan gaya Klasik.
        st_cfg = sanitize_status_cfg(p.get("status"))
        if "status" not in p:
            st_cfg = {"style": "classic"}
        prev = self._loading
        self._loading = True
        try:
            self.s["appearance"]["status_style"] = st_cfg["style"]
            self._select_status_style(st_cfg["style"])
            for k, le in (("paused_text", self.paused_edit), ("finished_text", self.finished_edit)):
                if k in st_cfg:
                    self.s["appearance"][k] = st_cfg[k]
                    le.setText(st_cfg[k])
        finally:
            self._loading = prev
        self.apply_settings()
        if isinstance(p.get("sound"), dict):
            self.s["sound"] = sanitize_sound_cfg(p["sound"])
            self.apply_settings()
            problems = [m for m in self.sound.problems.values() if m]
            if problems:
                self.notify("Suara preset bermasalah", f"Preset “{name}”:\n\n" + "\n\n".join(problems))
        self.s["last_preset"] = name
        self.statusBar().showMessage(f"Preset dimuat: {name}", 3000)
        self.schedule_save()
        return True

    def _current_as_preset(self, name):
        return {"name": name, "h": self.spin_h.value(), "m": self.spin_m.value(), "s": self.spin_s.value(),
                "title": self.s["appearance"]["title"], "warn": int(self.s["warning"]["start_seconds"]),
                "sound": copy.deepcopy(self.s["sound"]),
                "status": {"style": self.s["appearance"]["status_style"],
                           "paused_text": self.s["appearance"]["paused_text"],
                           "finished_text": self.s["appearance"]["finished_text"]}}

    def save_new_preset(self, name=None):
        if name is None:
            d = self.s["duration"]
            suggestion = f"{self.s['appearance']['title'] or 'Timer'} {d['h'] * 60 + d['m']} menit"
            name, ok = QInputDialog.getText(self, "Simpan preset", "Nama preset:", text=suggestion)
            if not ok:
                return False
        name = (name or "").strip()
        if not name:
            return False
        existing = self._find_preset(name)
        if existing:
            existing.update(self._current_as_preset(name))
        else:
            self.s["presets"].append(self._current_as_preset(name))
        self.s["last_preset"] = name
        self.refresh_presets(select=name)
        self.schedule_save()
        return True

    def update_preset(self):
        name = self.preset_combo.currentData()
        if name:
            return self.save_new_preset(name)
        return False

    def delete_preset(self, confirm=True):
        name = self.preset_combo.currentData()
        if not name:
            return False
        if confirm and not self.ask("Hapus preset", f"Hapus preset “{name}”?"):
            return False
        self.s["presets"] = [p for p in self.s["presets"] if p["name"] != name]
        self.refresh_presets()
        self._cleanup_sounds()
        self.schedule_save()
        return True

    def export_presets_dialog(self, path=None) -> bool:
        if not self.s["presets"]:
            self.notify("Ekspor preset", "Belum ada preset untuk diekspor.", "info")
            return False
        ext = config.PRESET_EXT
        if path is None:
            path, _ = QFileDialog.getSaveFileName(self, "Ekspor semua preset", f"Preset {config.APP_NAME}{ext}",
                                                  f"Preset {config.APP_NAME} (*{ext})", options=FILE_DIALOG_OPTS)
            if not path:
                return False
        if not str(path).lower().endswith(ext):
            path = f"{path}{ext}"
        try:
            res = export_presets(self.s["presets"], path)
        except PresetFileError as e:
            self.notify("Ekspor gagal", str(e), "error")
            return False
        msg = f"{res['presets']} preset dan {res['sounds']} file suara disimpan ke:\n{path}"
        if res["missing"]:
            msg += ("\n\nSuara berikut tidak ditemukan sehingga tidak ikut tersimpan "
                    "(di PC tujuan akan memakai suara bawaan):\n• " + "\n• ".join(res["missing"]))
        self.notify("Ekspor selesai", msg, "warning" if res["missing"] else "info")
        return True

    def import_presets_dialog(self, path=None) -> bool:
        if path is None:
            ext = config.PRESET_EXT
            path, _ = QFileDialog.getOpenFileName(self, "Impor preset", "",
                                                  f"Preset {config.APP_NAME} (*{ext});;Semua file (*.*)",
                                                  options=FILE_DIALOG_OPTS)
            if not path:
                return False
        try:
            res = import_presets(path, {p["name"] for p in self.s["presets"]})
        except PresetFileError as e:
            self.notify("Impor gagal", str(e), "error")
            return False
        self.s["presets"].extend(res["presets"])
        self.refresh_presets(select=res["presets"][0]["name"])
        self.schedule_save()
        msg = f"{len(res['presets'])} preset diimpor:\n• " + "\n• ".join(p["name"] for p in res["presets"])
        if res["renamed"]:
            msg += "\n\nNama sudah dipakai, jadi diganti:\n• " + "\n• ".join(f"{a} → {b}" for a, b in res["renamed"])
        if res["warnings"]:
            msg += "\n\nPerhatian:\n• " + "\n• ".join(res["warnings"])
        self.notify("Impor selesai", msg, "warning" if res["warnings"] else "info")
        return True

    # ================================================================ tema
    def set_theme(self, choice: str, save: bool = True):
        if choice not in THEME_CHOICES:
            choice = "system"
        self.s["app"]["theme"] = choice
        self.theme_name = theme_mod.apply(QApplication.instance(), choice, self._system_dark)
        prev = self._loading
        self._loading = True
        try:
            self.theme_buttons[choice].setChecked(True)
            self.theme_actions[choice].setChecked(True)
        finally:
            self._loading = prev
        col = theme_mod.COLORS[self.theme_name]
        for key, b in self.mode_buttons.items():
            b.setIcon(mode_icon(key, col["accent_text"] if b.isChecked() else col["muted"]))
        for b in self.findChildren(QPushButton):     # warna khusus tombol perlu dipoles ulang
            b.style().unpolish(b)
            b.style().polish(b)
        if save:
            self.schedule_save()

    def _on_system_scheme_changed(self, *_):
        if self.s["app"].get("theme") == "system":
            self.set_theme("system", save=False)

    # ================================================================ mode
    def _engine_busy(self, mode: str) -> bool:
        if mode == "countdown":
            return self.engine.state != IDLE
        return self.stopwatch.busy

    def request_mode(self, mode: str, confirm: bool = True) -> bool:
        """Ganti mode. Jika mode sekarang sedang dipakai, minta konfirmasi lalu reset."""
        if mode not in ("countdown", "stopwatch"):
            return False
        if mode == self.mode:
            self._apply_mode(mode)
            return True
        old = self.mode
        if self._engine_busy(old):
            names = {"countdown": "Hitung mundur", "stopwatch": "Stopwatch"}
            running = self.engine.is_running if old == "countdown" else self.stopwatch.is_running
            what = "sedang berjalan" if running else "sedang dipakai (dijeda / ada data)"
            extra = " Daftar lap akan dihapus." if old == "stopwatch" and self.stopwatch.laps else ""
            if confirm and not self.ask("Ganti mode",
                                        f"{names[old]} {what}. Ganti ke {names[mode]} akan menghentikan dan "
                                        f"mereset {names[old].lower()}.{extra} Lanjutkan?"):
                self._apply_mode(old)            # kembalikan tanda pilihan sidebar/menu
                return False
        if old == "countdown":
            self.engine.reset()
        else:
            self.stopwatch.reset()
        self.sound.stop_all()
        self._apply_mode(mode)
        self.schedule_save()
        return True

    def _apply_mode(self, mode: str):
        self.mode = mode
        self.s["app"]["mode"] = mode
        self.mode_stack.setCurrentIndex(0 if mode == "countdown" else 1)
        prev = self._loading
        self._loading = True
        try:
            self.mode_buttons[mode].setChecked(True)
            self.mode_actions[mode].setChecked(True)
        finally:
            self._loading = prev
        col = theme_mod.COLORS[self.theme_name]
        for key, b in self.mode_buttons.items():
            b.setIcon(mode_icon(key, col["accent_text"] if key == mode else col["muted"]))
        self.sim_buttons["finished"].setEnabled(mode == "countdown")
        if self.preview_sim == "finished" and mode != "countdown":
            self.preview_sim = "live"
            self.sim_buttons["live"].setChecked(True)
        self.act_lap_csv.setEnabled(mode == "stopwatch")
        if mode == "countdown":
            self.keys_hint.setText("<b>Pintasan:</b> Space = mulai/jeda/lanjut · R = reset · F11 = layar penuh · "
                                   "Esc = keluar layar penuh · + / − = tambah/kurangi 1 menit · "
                                   "Ctrl+2 = Stopwatch")
        else:
            self.keys_hint.setText("<b>Pintasan:</b> Space = mulai/jeda/lanjut · L = lap · R = reset · "
                                   "F11 = layar penuh · Esc = keluar layar penuh · Ctrl+1 = Hitung Mundur")
        self._sync_buttons()
        self._sync_sw_buttons()
        keep_display_awake(self.engine.is_running or self.stopwatch.is_running)
        if self.preview_sim != "live":
            self.set_preview_sim(self.preview_sim)
        self.refresh_current()

    # ================================================================ stopwatch
    def sw_start_clicked(self):
        if self.stopwatch.state == "idle":
            self.stopwatch.start()

    def sw_pause_clicked(self):
        if self.stopwatch.state != "idle":
            self.stopwatch.toggle()

    def _stopwatch_view(self, elapsed: float, st: str):
        full = format_elapsed(elapsed, 1)          # mm:ss.d
        main, frac = full.rsplit(".", 1)
        status = self.status_text("paused") if st == "paused" else ""
        return dict(text=main, suffix="." + frac, status=status, progress=0.0, mode="normal",
                    blink_hidden=False, show_progress=False)

    def refresh_stopwatch(self, elapsed: float):
        self.sw_readout.setText(format_elapsed(elapsed, 2))
        if self.mode != "stopwatch":
            return
        st = self.stopwatch.state
        view = self._stopwatch_view(elapsed, st)
        self.display_window.display.set_state(**view)
        if self.preview_sim == "live":
            self.preview.set_state(**view)
        names = {"idle": "Siap", "running": "Berjalan", "paused": "Dijeda"}
        self.state_label.setText(f"Stopwatch: {names[st]}  ·  {format_elapsed(elapsed, 2)}"
                                 f"  ·  {len(self.stopwatch.laps)} lap")

    def on_sw_state_changed(self, st: str):
        self._sync_sw_buttons()
        keep_display_awake(self.engine.is_running or self.stopwatch.is_running)
        self.refresh_stopwatch(self.stopwatch.elapsed())

    def _sync_sw_buttons(self):
        """Diam: [Mulai ✓][Jeda ✗][Lap ✗][Reset ✗] · Berjalan: [Mulai ✗][Jeda ✓][Lap ✓][Reset ✓]
        Dijeda: [Mulai ✗][Lanjut ✓][Lap ✗][Reset ✓]"""
        sw = self.stopwatch
        st = sw.state
        self.sw_start.setEnabled(st == "idle")
        if st == "running":
            self.sw_pause.setText("‖  Jeda")
            self.sw_pause.setEnabled(True)
            self._restyle(self.sw_pause, "pause")
        elif st == "paused":
            self.sw_pause.setText("▶  Lanjut")
            self.sw_pause.setEnabled(True)
            self._restyle(self.sw_pause, "start")
        else:
            self.sw_pause.setText("‖  Jeda")
            self.sw_pause.setEnabled(False)
            self._restyle(self.sw_pause, "pause")
        self.sw_lap.setEnabled(st == "running")
        self.sw_reset.setEnabled(sw.busy)
        has = bool(sw.laps)
        self.btn_lap_copy.setEnabled(has)
        self.btn_lap_csv.setEnabled(has)
        self.lap_summary.setText(f"{len(sw.laps)} lap" if has else "Belum ada lap")

    def _on_lap_added(self, n: int, lap: float, total: float):
        n, lap, total = quantize_laps(self.stopwatch.laps)[-1]   # sama dengan Salin/CSV
        self.lap_table.insertRow(0)                 # lap terbaru di atas
        for col, text in enumerate((str(n), format_elapsed(lap, 2), format_elapsed(total, 2))):
            item = QTableWidgetItem(text)
            item.setTextAlignment(Qt.AlignCenter)
            self.lap_table.setItem(0, col, item)
        self._sync_sw_buttons()
        self.statusBar().showMessage(f"Lap {n}: {format_elapsed(lap, 2)} (total {format_elapsed(total, 2)})", 4000)

    def _on_laps_cleared(self):
        self.lap_table.setRowCount(0)
        self._sync_sw_buttons()

    def copy_laps(self) -> str:
        text = laps_to_tsv(self.stopwatch.laps)
        QGuiApplication.clipboard().setText(text)
        self.statusBar().showMessage(f"{len(self.stopwatch.laps)} lap disalin ke clipboard.", 4000)
        return text

    def export_laps_csv(self, path=None) -> bool:
        if not self.stopwatch.laps:
            self.notify("Ekspor lap", "Belum ada lap untuk diekspor.", "info")
            return False
        if path is None:
            path, _ = QFileDialog.getSaveFileName(self, "Ekspor lap ke CSV", "Lap ERTO Timer.csv",
                                                  "File CSV (*.csv)", options=FILE_DIALOG_OPTS)
            if not path:
                return False
        if not str(path).lower().endswith(".csv"):
            path = f"{path}.csv"
        try:
            with open(path, "w", encoding="utf-8-sig", newline="") as f:
                f.write(laps_to_csv(self.stopwatch.laps))
        except OSError as e:
            self.notify("Ekspor lap gagal", f"File tidak bisa disimpan:\n{path}\n{e.strerror or e}", "error")
            return False
        self.statusBar().showMessage(f"{len(self.stopwatch.laps)} lap diekspor ke {path}", 6000)
        return True

    # ================================================================ lain-lain
    def _on_sound_error(self, msg: str):
        """Dipanggil SoundPlayer saat suara gagal. Tidak pernah menghentikan timer."""
        self._last_sound_error = msg
        self.statusBar().showMessage("⚠ " + msg, 8000)
        self._update_sound_status()

    def show_about(self):
        self.notify(f"Tentang {config.APP_NAME}",
                    f"{config.APP_NAME} {config.APP_VERSION}\nTimer presentasi & stopwatch offline untuk "
                    "proyektor.\nPengaturan: tab Tampilan, Status, Peringatan, Suara, Aplikasi.", "info")

    # ================================================================ simpan
    def reset_appearance(self):
        self.store.reset_appearance()
        self.s = self.store.data
        self._loading = True
        try:
            for sec, key, setter in self._bindings:
                setter(self.s[sec][key])
        finally:
            self._loading = False
        self.apply_settings()
        self._cleanup_sounds()

    def schedule_save(self):
        self._save_timer.start()

    def save_settings(self):
        try:
            self.store.save()
        except OSError as e:
            self.statusBar().showMessage(f"Gagal menyimpan pengaturan: {e}", 6000)

    def closeEvent(self, e):
        app = QApplication.instance()
        if app is not None:
            app.removeEventFilter(self.key_filter)     # jangan tinggalkan filter keyboard
        self.stopwatch.pause()
        self.sound.stop_all()
        keep_display_awake(False)
        self.save_settings()
        self.display_window.close()
        super().closeEvent(e)
