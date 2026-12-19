#!/usr/bin/env python3
"""PySide6 application entry point for Goobs WiFi Scanner."""

from __future__ import annotations

import csv
import http.client
import json
import os
import socket
import sys
import time
import webbrowser

from PySide6.QtCore import (
    QObject,
    QRunnable,
    QThreadPool,
    QTimer,
    Signal,
)
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenuBar,
    QMessageBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.version import get_app_version
from models.network import NetworkRecord
from services.speedtest import SpeedtestResult, run_speedtest
from services.wifi_scan import (
    ALL_WIFI_INTERFACES,
    get_wifi_interfaces,
    scan_wifi_networks,
)
from utils.subprocess_utils import run_bounded_command

APP_VERSION = get_app_version()
REPO_LINK = "https://github.com/GoobyFRS/Goobs-WiFi-Scanner"
WIKI_LINK = "https://github.com/GoobyFRS/Goobs-WiFi-Scanner/wiki"
ISSUES_LINK = "https://github.com/GoobyFRS/Goobs-WiFi-Scanner/issues"
THEME_OPTIONS = ("Light", "Dark")
DEFAULT_THEME = "Light"

LIGHT_COLORS = {
    "window": "#f4f7fb",
    "panel": "#ffffff",
    "text": "#172033",
    "muted": "#64748b",
    "border": "#d7deea",
    "control": "#ffffff",
    "accent": "#2563eb",
    "accent_hover": "#1d4ed8",
    "table_header": "#e8eef7",
    "selection": "#dbeafe",
    "strong": "#86efac",
    "good": "#bbf7d0",
    "fair": "#fde68a",
    "weak": "#fecaca",
}

DARK_COLORS = {
    "window": "#111827",
    "panel": "#1f2937",
    "text": "#f8fafc",
    "muted": "#aab4c3",
    "border": "#374151",
    "control": "#273447",
    "accent": "#60a5fa",
    "accent_hover": "#93c5fd",
    "table_header": "#303d51",
    "selection": "#3b536f",
    "strong": "#166534",
    "good": "#3f6f50",
    "fair": "#806f24",
    "weak": "#813f3f",
}


class WorkerSignals(QObject):
    """Signals emitted by QRunnable workers."""

    finished = Signal(object)
    error = Signal(object)
    phase = Signal(str)


class CallableWorker(QRunnable):
    """Run a bounded callable without blocking the Qt event loop."""

    def __init__(self, callable_object, *arguments):
        super().__init__()
        self.callable_object = callable_object
        self.arguments = arguments
        self.signals = WorkerSignals()
        self.setAutoDelete(True)

    def run(self) -> None:
        """Execute the worker and emit its result or failure."""
        try:
            result = self.callable_object(*self.arguments)
            self.signals.finished.emit(result)
        except Exception as error:
            self.signals.error.emit(error)


def build_public_ip_status(current_time: str, public_ip: str | None) -> str:
    """Build compact footer text for the clock and public IP."""
    public_ip_value = (
        public_ip.strip()
        if isinstance(public_ip, str) and public_ip.strip()
        else "unavailable"
    )
    return f"Last Updated: {current_time} | Public IP: {public_ip_value}"


def fetch_public_ip() -> str | None:
    """Fetch the current public IP from ipify JSON API."""
    connection = http.client.HTTPSConnection("api.ipify.org", timeout=10)
    try:
        connection.request(
            "GET",
            "/?format=json",
            headers={"Accept": "application/json"},
        )
        response = connection.getresponse()
        if response.status < 200 or response.status >= 300:
            return None
        payload = json.loads(response.read().decode("utf-8", errors="strict"))
        public_ip = payload.get("ip")
        if not isinstance(public_ip, str):
            return None
        public_ip = public_ip.strip()
        if not public_ip:
            return None
        socket.inet_pton(socket.AF_INET, public_ip)
        return public_ip
    except (
        http.client.HTTPException,
        json.JSONDecodeError,
        OSError,
        TimeoutError,
        ValueError,
    ):
        return None
    finally:
        connection.close()


def get_interface_ipv4(interface_name: str | None) -> str | None:
    """Return the first IPv4 address assigned to a selected interface."""
    if not interface_name or interface_name == ALL_WIFI_INTERFACES:
        return None

    result = run_bounded_command(
        ["netsh", "interface", "ipv4", "show", "addresses", f"name={interface_name}"],
        timeout_seconds=15,
    )
    if result.returncode != 0:
        return None

    for line in result.stdout.splitlines():
        cleaned = line.strip()
        if cleaned.lower().startswith("ip address"):
            address = cleaned.split(":", 1)[-1].strip()
            try:
                socket.inet_pton(socket.AF_INET, address)
            except OSError:
                continue
            return address
    return None


def signal_tag_for_percentage(signal_value) -> str | None:
    """Map signal strength to a named quality band."""
    if signal_value is None:
        return None
    try:
        percentage = int(str(signal_value).replace("%", "").strip())
    except (TypeError, ValueError):
        return None

    if percentage >= 80:
        return "strong"
    if percentage >= 65:
        return "good"
    if percentage >= 50:
        return "fair"
    if percentage >= 0:
        return "weak"
    return None


def signal_sort_key(network) -> int:
    """Return a sortable signal strength value."""
    signal_value = getattr(network, "signal_strength", None)
    if signal_value is None and isinstance(network, (list, tuple)):
        signal_value = network[2]
    if signal_value is None:
        return -1
    try:
        return int(str(signal_value).replace("%", "").strip())
    except (TypeError, ValueError):
        return -1


class SettingsDialog(QDialog):
    """Application settings dialog."""

    def __init__(self, main_window: "MainWindow"):
        super().__init__(main_window)
        self.main_window = main_window
        self.setWindowTitle("Settings")
        self.setModal(True)
        self.setMinimumWidth(380)

        layout = QFormLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)

        interface_options = [ALL_WIFI_INTERFACES]
        try:
            interface_options.extend(get_wifi_interfaces())
        except RuntimeError as error:
            QMessageBox.warning(self, "NIC Detection", str(error))

        self.interface_selector = QComboBox()
        self.interface_selector.addItems(interface_options)
        selected_interface = main_window.selected_interface or ALL_WIFI_INTERFACES
        self.interface_selector.setCurrentText(selected_interface)
        self.interface_selector.currentTextChanged.connect(
            main_window.apply_interface_selection
        )

        self.theme_selector = QComboBox()
        self.theme_selector.addItems(THEME_OPTIONS)
        self.theme_selector.setCurrentText(main_window.theme)
        self.theme_selector.currentTextChanged.connect(main_window.apply_theme)

        layout.addRow("NIC:", self.interface_selector)
        layout.addRow("Theme:", self.theme_selector)

        notice = QLabel("Theme changes apply immediately.")
        notice.setObjectName("muted")
        layout.addRow(notice)

        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)


class MainWindow(QMainWindow):
    """Primary application window."""

    def __init__(self) -> None:
        super().__init__()
        self.thread_pool = QThreadPool.globalInstance()
        self.thread_pool.setMaxThreadCount(3)
        self.selected_interface: str | None = None
        self.theme = DEFAULT_THEME
        self.public_ip = "unavailable"
        self.public_ip_task_running = False
        self.scan_in_progress = False
        self.speedtest_in_progress = False
        self.last_speedtest_result: SpeedtestResult | None = None
        self.scan_timer = QTimer(self)
        self.scan_timer.setSingleShot(True)
        self.scan_timer.timeout.connect(self.scan_wifi)

        self.setWindowTitle(f"Goobs WiFi Scanner - {APP_VERSION}")
        self.resize(720, 480)
        self._build_layout()
        self._build_menu()
        self.apply_theme(DEFAULT_THEME)

        self.timestamp_timer = QTimer(self)
        self.timestamp_timer.timeout.connect(self.update_timestamp)
        self.timestamp_timer.start(1000)

        self.update_timestamp()
        self.scan_wifi()
        self.refresh_public_ip()

    def _build_layout(self) -> None:
        """Build the main table, controls, and footer."""
        central = QWidget()
        central_layout = QVBoxLayout(central)
        central_layout.setContentsMargins(12, 12, 12, 10)
        central_layout.setSpacing(8)

        self.network_table = QTableWidget(0, 4)
        self.network_table.setHorizontalHeaderLabels(
            ["SSID", "MAC Address", "Signal Strength", "Channel"]
        )
        self.network_table.setAlternatingRowColors(True)
        self.network_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.network_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.network_table.verticalHeader().setVisible(False)
        self.network_table.horizontalHeader().setStretchLastSection(True)
        for index, width in enumerate((220, 180, 150, 100)):
            self.network_table.setColumnWidth(index, width)

        controls = QHBoxLayout()
        controls.setSpacing(8)
        controls.addWidget(QLabel("Reference:"))
        self.reference_entry = QLineEdit()
        self.reference_entry.setPlaceholderText("INC000012345")
        self.reference_entry.setFixedWidth(180)
        controls.addWidget(self.reference_entry)

        controls.addWidget(QLabel("Department:"))
        self.department_entry = QLineEdit()
        self.department_entry.setPlaceholderText("Men's Shoes")
        self.department_entry.setFixedWidth(180)
        controls.addWidget(self.department_entry)

        controls.addStretch()
        self.scan_button = self._create_button("Scan Wi-Fi", self.scan_wifi)
        controls.addWidget(self.scan_button)

        speed_layout = QHBoxLayout()
        speed_layout.setSpacing(8)
        speed_layout.addStretch()
        self.speed_status_dot = QLabel()
        self.speed_status_dot.setObjectName("statusDot")
        self.speed_status_dot.setFixedSize(14, 14)
        speed_layout.addWidget(self.speed_status_dot)
        self.speedtest_button = self._create_button(
            "Speed Test",
            self.trigger_speedtest,
        )
        speed_layout.addWidget(self.speedtest_button)
        self.speedtest_result_label = QLabel(
            "UL: 0.00 Mbps | DL: 0.00 Mbps"
        )
        self.speedtest_result_label.setObjectName("speedStatus")

        footer = QHBoxLayout()
        self.timestamp_label = QLabel("Last Updated: --:--:--")
        self.timestamp_label.setObjectName("muted")
        self.public_ip_label = QLabel("Public IP: unavailable")
        self.public_ip_label.setObjectName("muted")
        footer.addWidget(self.timestamp_label)
        footer.addStretch()
        footer.addWidget(self.public_ip_label)

        central_layout.addWidget(self.network_table)
        central_layout.addLayout(controls)
        central_layout.addLayout(speed_layout)
        central_layout.addWidget(self.speedtest_result_label)
        central_layout.addLayout(footer)
        self.setCentralWidget(central)

    def _create_button(self, text: str, callback) -> object:
        """Create a consistently styled button."""
        from PySide6.QtWidgets import QPushButton

        button = QPushButton(text)
        button.clicked.connect(callback)
        return button

    def _build_menu(self) -> None:
        """Build File and Help menus."""
        menu_bar: QMenuBar = self.menuBar()
        file_menu = menu_bar.addMenu("File")
        file_menu.addAction("Export CSV", self.export_csv)
        file_menu.addAction("Settings", self.show_settings)
        file_menu.addSeparator()
        file_menu.addAction("Exit", self.close)

        help_menu = menu_bar.addMenu("Help")
        help_menu.addAction("Check for Updates", self.show_check_for_updates)
        help_menu.addAction("Report an Issue", self.open_issues)
        help_menu.addAction("Open Wiki", self.open_wiki)

    def apply_theme(self, theme: str) -> None:
        """Apply a supported application theme."""
        if theme not in THEME_OPTIONS:
            raise ValueError(f"Unsupported theme: {theme}")

        self.theme = theme
        colors = LIGHT_COLORS if theme == "Light" else DARK_COLORS
        stylesheet = f"""
            QMainWindow, QDialog, QWidget {{
                background-color: {colors["window"]};
                color: {colors["text"]};
                font-size: 10pt;
            }}
            QTableWidget {{
                alternate-background-color: {colors["panel"]};
                background-color: {colors["panel"]};
                border: 1px solid {colors["border"]};
                gridline-color: {colors["border"]};
                selection-background-color: {colors["selection"]};
                selection-color: {colors["text"]};
            }}
            QHeaderView::section {{
                background-color: {colors["table_header"]};
                color: {colors["text"]};
                border: none;
                border-right: 1px solid {colors["border"]};
                padding: 6px;
                font-weight: 600;
            }}
            QLineEdit, QComboBox {{
                background-color: {colors["control"]};
                color: {colors["text"]};
                border: 1px solid {colors["border"]};
                border-radius: 4px;
                padding: 5px;
            }}
            QPushButton {{
                background-color: {colors["accent"]};
                color: {"#ffffff" if theme == "Light" else "#111827"};
                border: none;
                border-radius: 5px;
                padding: 6px 12px;
                font-weight: 600;
            }}
            QPushButton:hover {{ background-color: {colors["accent_hover"]}; }}
            QPushButton:disabled {{ background-color: {colors["muted"]}; }}
            QMenuBar, QMenu {{
                background-color: {colors["panel"]};
                color: {colors["text"]};
            }}
            QMenu::item:selected {{
                background-color: {colors["selection"]};
            }}
            QLabel#muted {{ color: {colors["muted"]}; }}
            QLabel#speedStatus {{ font-size: 9pt; padding-top: 2px; }}
            QLabel#statusDot {{
                border-radius: 7px;
                background-color: #f4b400;
            }}
        """
        self.setStyleSheet(stylesheet)
        self._refresh_table_colors()

    def _refresh_table_colors(self) -> None:
        """Refresh signal-strength row colors after a theme change."""
        colors = LIGHT_COLORS if self.theme == "Light" else DARK_COLORS
        color_map = {
            "strong": QColor(colors["strong"]),
            "good": QColor(colors["good"]),
            "fair": QColor(colors["fair"]),
            "weak": QColor(colors["weak"]),
        }
        for row in range(self.network_table.rowCount()):
            signal_item = self.network_table.item(row, 2)
            if signal_item is None:
                continue
            tag = signal_tag_for_percentage(signal_item.text())
            if tag is not None:
                for column in range(4):
                    item = self.network_table.item(row, column)
                    if item is not None:
                        item.setBackground(color_map[tag])

    def scan_wifi(self) -> None:
        """Start a Wi-Fi scan in the global thread pool."""
        if self.scan_in_progress:
            return
        self.scan_in_progress = True
        self.scan_button.setEnabled(False)
        worker = CallableWorker(scan_wifi_networks, self.selected_interface)
        worker.signals.finished.connect(self._apply_scan_results)
        worker.signals.error.connect(self._apply_scan_error)
        self.thread_pool.start(worker)

    def _apply_scan_results(self, networks) -> None:
        """Render sorted scan results and schedule the next scan."""
        sorted_networks = sorted(networks, key=signal_sort_key, reverse=True)
        self.network_table.setRowCount(0)
        for network in sorted_networks:
            row = self.network_table.rowCount()
            self.network_table.insertRow(row)
            if isinstance(network, NetworkRecord):
                values = (
                    network.ssid,
                    network.mac_address,
                    network.signal_strength,
                    network.channel,
                )
            else:
                values = tuple(network)
            for column, value in enumerate(values[:4]):
                self.network_table.setItem(
                    row,
                    column,
                    QTableWidgetItem(str(value)),
                )
        self._finish_scan()

    def _apply_scan_error(self, error: Exception) -> None:
        """Display an explicit scan error in the timestamp area."""
        self.timestamp_label.setText(f"Scan Error: {error}")
        self._finish_scan()

    def _finish_scan(self) -> None:
        """Restore scan controls and schedule another scan."""
        self.scan_in_progress = False
        self.scan_button.setEnabled(True)
        self._refresh_table_colors()
        self.scan_timer.start(6000)

    def apply_interface_selection(self, interface_name: str) -> None:
        """Apply a NIC selection and refresh network-dependent tasks."""
        self.selected_interface = (
            None if interface_name == ALL_WIFI_INTERFACES else interface_name
        )
        self.scan_wifi()
        self.refresh_public_ip()

    def refresh_public_ip(self) -> None:
        """Fetch public IP once unless a request is already running."""
        if self.public_ip_task_running:
            return
        self.public_ip_task_running = True
        worker = CallableWorker(fetch_public_ip)
        worker.signals.finished.connect(self._apply_public_ip)
        worker.signals.error.connect(self._apply_public_ip_error)
        self.thread_pool.start(worker)

    def _apply_public_ip(self, public_ip: str | None) -> None:
        """Apply the public IP result."""
        self.public_ip_task_running = False
        self.public_ip = public_ip or "unavailable"
        self.update_timestamp()

    def _apply_public_ip_error(self, _error: Exception) -> None:
        """Use unavailable state for public-IP failures."""
        self.public_ip_task_running = False
        self.public_ip = "unavailable"
        self.update_timestamp()

    def update_timestamp(self) -> None:
        """Refresh footer status once per second."""
        current_time = time.strftime("%H:%M:%S")
        self.timestamp_label.setText(
            f"Last Updated: {current_time}"
        )
        self.public_ip_label.setText(f"Public IP: {self.public_ip}")

    def trigger_speedtest(self) -> None:
        """Start a speedtest without blocking the Qt event loop."""
        if self.speedtest_in_progress:
            return
        self.speedtest_in_progress = True
        self.speedtest_button.setEnabled(False)
        self._set_speedtest_state("running")

        source_ip = get_interface_ipv4(self.selected_interface)

        def run_with_source_ip() -> SpeedtestResult:
            return run_speedtest(
                status_callback=lambda phase: worker.signals.phase.emit(phase),
                source_ip=source_ip,
            )

        worker = CallableWorker(run_with_source_ip)
        worker.signals.phase.connect(self._apply_speedtest_phase)
        worker.signals.finished.connect(self._apply_speedtest_result)
        worker.signals.error.connect(self._apply_speedtest_error)
        self.thread_pool.start(worker)

    def _apply_speedtest_phase(self, phase: str) -> None:
        """Apply a speedtest measurement phase on the Qt event thread."""
        self._set_speedtest_state("running", phase=phase)

    def _set_speedtest_state(
        self,
        state: str,
        result: SpeedtestResult | None = None,
        error_message: str | None = None,
        phase: str | None = None,
    ) -> None:
        """Update the speedtest dot and result text."""
        dot_colors = {
            "idle": "#f4b400",
            "running": "#2563eb",
            "success": "#2e7d32",
            "error": "#d32f2f",
        }
        self.speed_status_dot.setStyleSheet(
            "border-radius: 7px;"
            f"background-color: {dot_colors.get(state, dot_colors['idle'])};"
        )

        if state == "running":
            labels = {
                "upload": "Testing Upload...",
                "download": "Testing Download...",
                "latency": "Testing Latency...",
            }
            self.speedtest_result_label.setText(
                labels.get(phase, "Testing...")
            )
            return
        self.speedtest_button.setEnabled(True)
        if state == "idle":
            self.speedtest_result_label.setText(
                "UL: 0.00 Mbps | DL: 0.00 Mbps"
            )
        elif state == "success" and result is not None:
            self.speedtest_result_label.setText(
                f"UL: {result.upload_mbps:.2f} Mbps"
                f" | DL: {result.download_mbps:.2f} Mbps"
            )
        else:
            self.speedtest_result_label.setText(
                error_message or "Test failed"
            )

    def _apply_speedtest_result(self, result: SpeedtestResult | None) -> None:
        """Apply a successful speedtest result."""
        self.speedtest_in_progress = False
        self.last_speedtest_result = result
        self._set_speedtest_state("success", result=result)

    def _apply_speedtest_error(self, error: Exception) -> None:
        """Apply an explicit speedtest error."""
        self.speedtest_in_progress = False
        message = str(error).strip() or "Test failed"
        if len(message) > 120:
            message = message[:117] + "..."
        self._set_speedtest_state("error", error_message=message)

    def show_settings(self) -> None:
        """Open application settings."""
        SettingsDialog(self).exec()

    def export_csv(self) -> None:
        """Export visible network table rows to a CSV file."""
        timestamp = time.strftime("%Y%m%d_%H%M%S")
        default_name = f"wireless_scan_{timestamp}.csv"
        path, _filter = QFileDialog.getSaveFileName(
            self,
            "Export Wireless Scan",
            default_name,
            "CSV files (*.csv)",
        )
        if not path:
            return
        try:
            with open(path, "w", newline="", encoding="utf-8") as csv_file:
                writer = csv.writer(csv_file)
                writer.writerow(
                    ["SSID", "MAC Address", "Signal Strength", "Channel"]
                )
                for row in range(self.network_table.rowCount()):
                    values = [
                        self.network_table.item(row, column).text()
                        for column in range(4)
                        if self.network_table.item(row, column) is not None
                    ]
                    writer.writerow(values)
        except (OSError, csv.Error) as error:
            QMessageBox.critical(
                self,
                "Export Error",
                f"Failed to export CSV: {error}",
            )

    def show_check_for_updates(self) -> None:
        """Open the project repository in the default browser."""
        webbrowser.open(REPO_LINK)

    def open_wiki(self) -> None:
        """Open the project wiki in the default browser."""
        webbrowser.open(WIKI_LINK)

    def open_issues(self) -> None:
        """Open the GitHub issues page in the default browser."""
        webbrowser.open(ISSUES_LINK)


def ensure_standard_streams() -> None:
    """Replace missing stdout/stderr with a null sink.

    Windowed (``--noconsole``) builds start with ``sys.stdout`` and
    ``sys.stderr`` set to ``None``, which breaks libraries such as speedtest-cli
    that call ``.fileno()`` on them.
    """
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")


def main() -> int:
    """Create and run the PySide6 application."""
    ensure_standard_streams()
    application = QApplication(sys.argv)
    application.setApplicationName("Goobs WiFi Scanner")
    window = MainWindow()
    window.show()
    return application.exec()


if __name__ == "__main__":
    raise SystemExit(main())
