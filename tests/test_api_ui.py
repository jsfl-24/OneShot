"""Tests for the static temp UI mounted at /ui."""


def test_ui_index_served(client):
    response = client.get("/ui")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert "OneShot" in response.text


def test_ui_assets_served(client):
    for asset in ("/ui/styles.css", "/ui/app.js"):
        response = client.get(asset)
        assert response.status_code == 200


def test_ui_assets_no_cache(client):
    for asset in ("/ui", "/ui/app.js", "/ui/styles.css"):
        response = client.get(asset)
        assert response.status_code == 200
        assert "no-cache" in response.headers["cache-control"]


def test_ui_mount_does_not_break_api(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_ui_contains_workspace_markers(client):
    response = client.get("/ui")
    assert response.status_code == 200
    for marker in (
        'data-tab="shots"',
        'id="activity-console"',
        'id="task-card"',
        'id="project-constraints"',
        'id="btn-generate-all"',
    ):
        assert marker in response.text


def test_ui_javascript_uses_shot_and_constraint_endpoints(client):
    response = client.get("/ui/app.js")
    assert response.status_code == 200
    for endpoint in ("/shots/generate", "/generate-shots-stream", "/constraints"):
        assert endpoint in response.text
    for function_marker in ("setActionState", "consumeSse", "data-tip"):
        assert function_marker in response.text


def test_ui_javascript_defines_api_helper(client):
    response = client.get("/ui/app.js")
    assert response.status_code == 200
    assert "function api(" in response.text


def test_ui_replacement_dialog_and_reapproval(client):
    html = client.get("/ui").text
    script = client.get("/ui/app.js").text
    assert '<dialog id="replacement-dialog"' in html
    assert 'value="cancel" autofocus' in html
    assert 'value="replace"' in html
    for marker in (
        "/shots/replacement-preview",
        "scene.edited_count",
        "scene.unknown_count",
        "confirmed_snapshot_id",
        "Saving changes returns this shot to draft",
        "Shot generation ended before completion",
    ):
        assert marker in script


def test_ui_javascript_has_project_delete(client):
    response = client.get("/ui/app.js")
    assert response.status_code == 200
    for marker in ("entry-delete", "deleteProject", 'method: "DELETE"', "window.confirm"):
        assert marker in response.text


def test_ui_constraints_review_and_inline_panel(client):
    index = client.get("/ui")
    script = client.get("/ui/app.js")
    assert index.status_code == 200
    assert script.status_code == 200
    served = index.text + script.text
    for marker in (
        "no-restrictions",
        "confirm-project-constraints",
        "saved-overrides",
        "body.confirm = true",
        "Unanswered",
        "Unrestricted",
        "data-inherited",
        "constraint_warnings",
        "scene-inline-constraints",
        "reviewProjectSettings",
    ):
        assert marker in served
    assert "cd-skip" not in served
    assert "openConstraintsDialog" not in served


def test_ui_location_review_and_playback(client):
    script = client.get("/ui/app.js").text
    for marker in (
        "/location",
        "main_location",
        "location_unresolved",
        "requires_establishing",
        "is_establishing",
        "playbackOrder",
        "opening.version",
        "opening.first_shot_id",
        "Approve the opening shot first.",
        "Insert opening draft",
    ):
        assert marker in script


def test_ui_setup_workflow_markers(client):
    index = client.get("/ui")
    assert index.status_code == 200
    for marker in (
        'class="setup-steps"',
        'id="btn-continue-to-shots"',
        'id="shot-constraints-summary"',
    ):
        assert marker in index.text


def test_ui_pipeline_no_longer_generates_shots(client):
    index = client.get("/ui")
    script = client.get("/ui/app.js")
    assert index.status_code == 200
    assert script.status_code == 200
    served = index.text + script.text
    assert "pipeline-generate-shots" not in served
    assert "generate_shots=false" in script.text


def test_ui_stage_shell_and_hash_routing(client):
    index = client.get("/ui")
    script = client.get("/ui/app.js")
    assert index.status_code == 200
    assert script.status_code == 200
    for marker in (
        'class="stage-rail"',
        'data-tab="script"',
        'data-tab="scenes"',
        'data-tab="constraints"',
        'data-tab="storyboard"',
        'id="activity-toggle"',
        'id="activity-close"',
        'class="drawer-scrim"',
        'id="app-context"',
    ):
        assert marker in index.text
    for marker in (
        "function stageFromHash",
        "hashchange",
        "function setActivityDrawer",
        "function renderStageStatus",
    ):
        assert marker in script.text
    assert "unpkg.com" not in index.text
    assert 'data-tab="pipeline"' not in index.text
