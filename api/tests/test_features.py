"""Feature presets (``CODX_JUNIOR_ACTIVE_FEATURES`` + the admin override).

The 0.0.1 installer writes ``core`` by default: the company OS is hidden and the
instance starts in the project workspace. ``all`` reproduces the full product
and an unset variable keeps the historical all-features behaviour.

An admin can switch the preset at runtime from *Global Settings → Feature
presets*: the selection is persisted in the ``feature_preset`` section of Global
Settings and wins over the installer until it is cleared.
"""

import pytest

from codx.junior import features

# The autouse fixture replaces this seam; the override test needs the real one.
_REAL_SETTINGS_PRESET = features._settings_preset


@pytest.fixture(autouse=True)
def _reset_env(monkeypatch):
    monkeypatch.delenv(features.FEATURES_ENV, raising=False)
    # Hermetic default: no admin override, so these tests only depend on the
    # environment. Tests that need one patch ``_settings_preset`` themselves.
    monkeypatch.setattr(features, "_settings_preset", lambda: None)


def test_unset_means_all_for_existing_installations():
    profile, active = features.resolve_profile()

    assert profile == features.PROFILE_ALL
    assert len(active) > 40
    assert features.company_enabled() is True


def test_core_hides_the_company_shell_and_wizard(monkeypatch):
    monkeypatch.setenv(features.FEATURES_ENV, "core")

    profile, active = features.resolve_profile()

    assert profile == features.PROFILE_CORE
    assert "install" in active
    assert "workspace-shell" in active
    assert not any(feature.startswith("company") for feature in active)
    assert features.company_enabled() is False
    assert features.company_wizard_enabled() is False


def test_all_enables_the_company_first_product(monkeypatch):
    monkeypatch.setenv(features.FEATURES_ENV, "all")

    assert features.resolve_profile()[0] == features.PROFILE_ALL
    assert features.company_enabled() is True
    assert features.company_wizard_enabled() is True


def test_a_custom_set_can_expand_core_and_add_a_feature(monkeypatch):
    monkeypatch.setenv(features.FEATURES_ENV, "core,mcp")

    profile, active = features.resolve_profile()

    assert profile == features.PROFILE_CUSTOM
    assert "mcp" in active
    assert "workspace-shell" in active
    assert features.company_enabled() is False


def test_a_company_feature_turns_the_company_shell_on(monkeypatch):
    monkeypatch.setenv(features.FEATURES_ENV, "core,company-business")

    assert features.company_enabled() is True


def test_the_ciso_view_does_not_force_the_company_shell(monkeypatch):
    """
    "All features, no company view": `company-security` (the project-scoped
    CISO surface) must be usable in the workspace shell, so it must not switch
    the company-first product on.
    """
    monkeypatch.setenv(features.FEATURES_ENV, "core,company-security,calendar,meetings,teams")

    _, active = features.resolve_profile()

    assert "company-security" in active
    assert features.company_enabled() is False
    assert features.describe()["company"] is False
    # The workspace surfaces the user asked for stay exposed.
    assert {"calendar", "meetings", "teams"} <= set(active)
    assert "company-business" in features.hidden_features()


def test_unknown_ids_do_not_enable_a_hidden_surface(monkeypatch):
    monkeypatch.setenv(features.FEATURES_ENV, "core,definitely-not-a-feature")

    profile, active = features.resolve_profile()

    assert profile == features.PROFILE_CUSTOM
    assert "definitely-not-a-feature" not in active
    assert features.is_active("definitely-not-a-feature") is False


def test_describe_is_the_public_payload(monkeypatch):
    monkeypatch.setenv(features.FEATURES_ENV, "core")

    payload = features.describe()

    assert payload["version"] == "0.0.1"
    assert payload["profile"] == "core"
    assert payload["company"] is False
    assert payload["company_wizard"] is False
    assert payload["manifest_hash"]
    assert "company-business" in payload["hidden"]
    # The panel needs to know where the resolved preset comes from.
    assert payload["source"] == "install"
    assert payload["install_profile"] == "core"


def test_the_api_router_exposes_the_payload(monkeypatch):
    monkeypatch.setenv(features.FEATURES_ENV, "core")
    from codx.junior.api.features import api_features

    payload = api_features()

    assert payload["profile"] == "core"
    assert payload["company"] is False


# ---------------------------------------------------------------------------
# Admin preset override (Global Settings -> Feature presets)
# ---------------------------------------------------------------------------

def test_an_admin_preset_overrides_the_installer(monkeypatch):
    monkeypatch.setenv(features.FEATURES_ENV, "core")
    monkeypatch.setattr(
        features, "_settings_preset", lambda: {"profile": "all", "features": []}
    )

    profile, active = features.resolve_profile()

    assert profile == features.PROFILE_ALL
    assert features.company_enabled() is True
    payload = features.describe()
    assert payload["source"] == "settings"
    # The installer value is still reported: it is what "install" falls back to.
    assert payload["install_profile"] == "core"


def test_a_custom_admin_preset_keeps_only_known_ids(monkeypatch):
    monkeypatch.setenv(features.FEATURES_ENV, "all")
    monkeypatch.setattr(
        features,
        "_settings_preset",
        lambda: {"profile": "custom", "features": ["install", "mcp", "not-a-feature"]},
    )

    profile, active = features.resolve_profile()

    assert profile == features.PROFILE_CUSTOM
    assert active == ["install", "mcp"]
    assert features.company_enabled() is False


def test_the_override_is_read_from_global_settings(monkeypatch):
    from codx.junior import global_settings as global_settings_module
    from codx.junior.model.model import FeaturePresetSettings, GlobalSettings

    settings = GlobalSettings()
    monkeypatch.setattr(
        global_settings_module, "read_global_settings", lambda refresh=False: settings
    )
    # Restore the real implementation: the autouse fixture replaced the seam.
    monkeypatch.setattr(features, "_settings_preset", _REAL_SETTINGS_PRESET)

    settings.feature_preset = FeaturePresetSettings(profile="Core", features=[])
    assert features._settings_preset() == {"profile": "core", "features": []}

    settings.feature_preset = FeaturePresetSettings(
        profile="custom", features=["install", " MCP "]
    )
    assert features._settings_preset() == {"profile": "custom", "features": ["install", "mcp"]}

    # No profile means "follow the installer".
    settings.feature_preset = FeaturePresetSettings(profile="", features=["install"])
    assert features._settings_preset() is None

    # The install pseudo-profile is the same as no override.
    settings.feature_preset = FeaturePresetSettings(profile="install")
    assert features._settings_preset() is None


def test_the_catalog_lists_every_switchable_preset(monkeypatch):
    monkeypatch.setenv(features.FEATURES_ENV, "core")

    data = features.catalog()

    ids = [preset["id"] for preset in data["presets"]]
    assert ids[0] == features.PROFILE_INSTALL
    assert features.PROFILE_CORE in ids
    assert features.PROFILE_ALL in ids
    assert ids[-1] == features.PROFILE_CUSTOM
    assert data["source"] == "install"
    assert data["profile"] == features.PROFILE_CORE
    assert data["install_profile"] == features.PROFILE_CORE
    assert data["environment_variable"] == features.FEATURES_ENV
    # Exactly one preset is in charge, and it is the "installation default".
    selected = [preset["id"] for preset in data["presets"] if preset["selected"]]
    assert selected == [features.PROFILE_INSTALL]
    # The checkbox list of the panel is grouped by area and reflects the state.
    assert data["areas"]
    core_ids = {preset["id"] for preset in data["presets"] if preset["id"] == "core"}
    assert core_ids == {"core"}
    states = {
        feature["id"]: feature["enabled"]
        for area in data["areas"]
        for feature in area["features"]
    }
    assert states["install"] is True
    assert states.get("company-business") is False


def test_saving_a_preset_persists_one_settings_section(monkeypatch):
    written = {}
    monkeypatch.setattr(
        features,
        "_write_settings_section",
        lambda section, data: written.update({section: data}),
    )

    result = features.save_preset("all", updated_by="admin")

    stored = written[features.SETTINGS_SECTION]
    assert stored["profile"] == "all"
    assert stored["features"] == []
    assert stored["updated_by"] == "admin"
    assert stored["updated_at"]
    assert result["presets"], "the writer returns the fresh catalog"


def test_saving_a_custom_preset_normalises_the_ids(monkeypatch):
    written = {}
    monkeypatch.setattr(
        features,
        "_write_settings_section",
        lambda section, data: written.update({section: data}),
    )

    features.save_preset("custom", ["MCP", "install", "install", "nope"])

    assert written[features.SETTINGS_SECTION]["profile"] == "custom"
    assert written[features.SETTINGS_SECTION]["features"] == ["mcp", "install"]


def test_the_install_preset_clears_the_override(monkeypatch):
    written = {}
    monkeypatch.setattr(
        features,
        "_write_settings_section",
        lambda section, data: written.update({section: data}),
    )

    features.save_preset(features.PROFILE_INSTALL)

    assert written[features.SETTINGS_SECTION]["profile"] == ""
    assert written[features.SETTINGS_SECTION]["features"] == []


def test_a_custom_preset_without_known_ids_is_rejected(monkeypatch):
    def _must_not_write(section, data):
        pytest.fail("an empty custom preset must never be persisted")

    monkeypatch.setattr(features, "_write_settings_section", _must_not_write)

    with pytest.raises(ValueError):
        features.save_preset(features.PROFILE_CUSTOM, ["definitely-not-a-feature"])


def test_an_unknown_preset_is_rejected(monkeypatch):
    def _must_not_write(section, data):
        pytest.fail("an unknown preset must never be persisted")

    monkeypatch.setattr(features, "_write_settings_section", _must_not_write)

    with pytest.raises(ValueError):
        features.save_preset("nonsense")


# ---------------------------------------------------------------------------
# API surface: admin only
# ---------------------------------------------------------------------------

def test_the_preset_endpoints_are_admin_only():
    from fastapi import HTTPException

    from codx.junior.api import features as api_features_module
    from codx.junior.api import require_admin
    from codx.junior.model.model import CodxUser

    developer = CodxUser(username="dev", role="user")

    # The guard is a FastAPI dependency: calling a path operation by hand skips
    # `Depends`, so the check is asserted directly AND on the declared routes.
    with pytest.raises(HTTPException) as read_error:
        require_admin(developer)
    assert read_error.value.status_code == 403

    guarded = [
        route.path
        for route in api_features_module.router.routes
        if require_admin in [dep.call for dep in route.dependant.dependencies]
    ]
    assert guarded.count("/features/presets") == 2, "both preset endpoints must be admin only"

    payload = api_features_module.FeaturePresetPayload(profile="all")
    assert payload.profile == "all"
def test_an_admin_switches_the_preset_through_the_api(monkeypatch):
    from codx.junior.api import features as api_features_module
    from codx.junior.model.model import CodxUser

    written = {}
    monkeypatch.setattr(
        features,
        "_write_settings_section",
        lambda section, data: written.update({section: data}),
    )
    admin = CodxUser(username="admin", role="admin")

    payload = api_features_module.FeaturePresetPayload(profile="core")
    result = api_features_module.api_save_feature_preset(payload, admin)

    assert written[features.SETTINGS_SECTION]["profile"] == "core"
    assert written[features.SETTINGS_SECTION]["updated_by"] == "admin"
    assert result["presets"]
    assert api_features_module.api_feature_presets(admin)["presets"]


def test_the_api_rejects_an_unknown_preset(monkeypatch):
    from fastapi import HTTPException

    from codx.junior.api import features as api_features_module
    from codx.junior.model.model import CodxUser

    monkeypatch.setattr(features, "_write_settings_section", lambda section, data: None)
    admin = CodxUser(username="admin", role="admin")

    payload = api_features_module.FeaturePresetPayload(profile="nonsense")
    with pytest.raises(HTTPException) as error:
        api_features_module.api_save_feature_preset(payload, admin)
    assert error.value.status_code == 422
