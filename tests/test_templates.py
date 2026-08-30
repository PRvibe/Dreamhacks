"""Fast smoke coverage for every server-rendered page."""


def test_all_jinja_templates_compile(app):
    """Catch syntax errors even on pages a focused route test does not render."""

    template_names = app.jinja_env.list_templates()
    assert template_names
    for template_name in template_names:
        app.jinja_env.get_template(template_name)


def test_base_template_static_assets_are_served(client):
    for asset_path in ("/static/css/app.css", "/static/js/app.js"):
        response = client.get(asset_path)
        assert response.status_code == 200, f"missing referenced asset: {asset_path}"


def test_landing_page_renders(client):
    response = client.get("/")

    assert response.status_code == 200
    assert b"HappyWater" in response.data
