from app import main as app_main


def test_public_links_are_shared_qt_actions():
    """All help and update destinations should remain available."""
    assert app_main.REPO_LINK.endswith("/Goobs-WiFi-Scanner")
    assert app_main.WIKI_LINK.endswith("/wiki")
    assert app_main.ISSUES_LINK.endswith("/issues")
