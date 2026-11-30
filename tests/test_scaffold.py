def test_scaffold_package_imports():
    import fpi
    from fpi.config import Settings

    assert fpi is not None
    assert Settings().timezone == "UTC"
