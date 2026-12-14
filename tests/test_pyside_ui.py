import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import main as app_main


def test_signal_strength_bands():
    """Signal colors should preserve the existing quality thresholds."""
    assert app_main.signal_tag_for_percentage("82%") == "strong"
    assert app_main.signal_tag_for_percentage("65") == "good"
    assert app_main.signal_tag_for_percentage("51") == "fair"
    assert app_main.signal_tag_for_percentage("20") == "weak"
    assert app_main.signal_tag_for_percentage("invalid") is None


def test_main_window_builds_offscreen():
    """The Qt main window and core controls should build in headless CI."""
    application = app_main.QApplication.instance()
    if application is None:
        application = app_main.QApplication([])
    window = app_main.MainWindow()
    assert window.network_table.columnCount() == 4
    assert window.scan_button.text() == "Scan Wi-Fi"
    assert window.speedtest_button.text() == "Speed Test"
    window.close()
    application.processEvents()


def test_speedtest_worker_updates_result(monkeypatch):
    """The speedtest button should complete through Qt worker signals."""
    application = app_main.QApplication.instance()
    if application is None:
        application = app_main.QApplication([])

    def fake_run_speedtest(status_callback=None, source_ip=None):
        if status_callback is not None:
            status_callback("latency")
            status_callback("download")
            status_callback("upload")
        return app_main.SpeedtestResult(
            download_mbps=125.25,
            upload_mbps=40.5,
        )

    monkeypatch.setattr(app_main, "get_interface_ipv4", lambda _interface: None)
    monkeypatch.setattr(app_main, "run_speedtest", fake_run_speedtest)

    window = app_main.MainWindow()
    window.trigger_speedtest()
    window.thread_pool.waitForDone(5000)
    application.processEvents()

    assert "125.25" in window.speedtest_result_label.text()
    assert "40.50" in window.speedtest_result_label.text()
    assert window.speedtest_button.isEnabled()
    window.close()


def test_fetch_public_ip_reads_json(monkeypatch):
    """ipify JSON response should populate the public IP string."""
    class FakeResponse:
        status = 200

        def read(self):
            return b'{"ip":"203.0.113.10"}'

    class FakeConnection:
        def __init__(self, *_args, **_kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def request(self, *_args, **_kwargs):
            return None

        def getresponse(self):
            return FakeResponse()

    monkeypatch.setattr(
        app_main.http.client,
        "HTTPSConnection",
        FakeConnection,
    )

    assert app_main.fetch_public_ip() == "203.0.113.10"
