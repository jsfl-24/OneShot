"""Keep the FastAPI entry points available after retiring the HTML harness."""

import pytest


@pytest.mark.parametrize("path", ["/ui", "/ui/", "/ui/app.js", "/ui/styles.css"])
def test_html_harness_is_retired(client, path):
    assert client.get(path, follow_redirects=False).status_code == 404


def test_api_entry_points_remain_available(client):
    assert client.get("/health").json()["status"] == "ok"
    assert client.get("/projects/catalog").status_code == 200
    assert client.get("/openapi.json").status_code == 200
