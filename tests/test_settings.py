from app import main as app_main


def test_theme_options_use_light_as_default():
    """Light should remain the default while Dark is a placeholder option."""
    assert app_main.THEME_OPTIONS == ("Light", "Dark")
    assert app_main.DEFAULT_THEME == "Light"
