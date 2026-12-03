"""
Tests of the user API (``codx.junior.api.users``).

The account screen reads ``GET /api/users/me/refresh`` to draw the profile of
the caller and, now, the **role** it carries: which sections the shell may
render, which profile rules apply and what the limits are. The role payload is
the contract between the role catalogue
(:mod:`codx.junior.security.user_roles`) and the UI, so it is pinned here.
"""

import asyncio
import pathlib
import types

import pytest

from codx.junior import global_settings as gs
from codx.junior.api.users import refresh_user_info
from codx.junior.model.model import CodxUser
from codx.junior.security import user_roles
from codx.junior.settings_manager import GlobalSettingsManager


@pytest.fixture()
def isolated_settings(tmp_path, monkeypatch):
    """Point the settings manager at a throwaway config folder."""
    monkeypatch.setenv("CODX_JUNIOR_CONFIG_FOLDER", str(tmp_path))

    manager = GlobalSettingsManager()
    manager.config_folder = str(tmp_path)
    manager.settings_dir = pathlib.Path(tmp_path) / "settings"
    manager.history_dir = pathlib.Path(tmp_path) / "history"
    manager._ensure_dirs()
    monkeypatch.setattr(gs, "_manager", manager)
    gs.invalidate_global_settings_cache()
    gs.write_global_settings(gs.read_global_settings(refresh=True))

    # The analytics store is not part of this contract.
    monkeypatch.setattr(user_roles, "role_token_usage_today", lambda username: 0)

    yield manager

    gs.invalidate_global_settings_cache()


def test_refresh_user_info_reports_the_restricted_role(isolated_settings):
    """An external collaborator is reported with its limits and its surfaces."""
    user = CodxUser(username="guest", role="external_collaborator")

    data = asyncio.run(refresh_user_info(types.SimpleNamespace(), user))
    profile = data["role_profile"]

    assert profile["id"] == "external_collaborator"
    assert profile["prompt_injection_guard"] is True
    assert profile["allow_delegation"] is False
    assert profile["limits"]["max_tokens_per_day"] == 50000
    assert profile["limits"]["max_profiles"] == 1
    # The granted list is already intersected with the installation preset, so
    # it is a subset of the role allowlist: a surface this deployment does not
    # expose is never advertised, and nothing internal can leak.
    granted = set(profile["features"])
    assert granted <= set(user_roles.EXTERNAL_COLLABORATOR_FEATURES)
    assert "infra" not in granted
    assert "git-review" not in granted
    # The token report of the account is still there: the role is additive.
    assert "token_usage_today" in data
    assert "token_limits_today" in data


def test_refresh_user_info_keeps_the_default_account_unrestricted(isolated_settings):
    """A normal installation is unchanged: the ``user`` role grants everything."""
    data = asyncio.run(
        refresh_user_info(types.SimpleNamespace(), CodxUser(username="bob", role="user"))
    )

    profile = data["role_profile"]
    assert profile["id"] == "user"
    assert profile["prompt_injection_guard"] is False
    assert profile["allow_delegation"] is True
    assert profile["limits"] == {"max_tokens_per_day": None, "max_profiles": None}


def test_refresh_user_info_survives_a_broken_catalogue(isolated_settings, monkeypatch):
    """The account must still load when the role catalogue cannot be read."""

    def _boom(user):
        raise RuntimeError("catalogue unavailable")

    monkeypatch.setattr("codx.junior.api.users.effective_role_payload", _boom)

    data = asyncio.run(
        refresh_user_info(types.SimpleNamespace(), CodxUser(username="bob", role="user"))
    )

    assert data["role_profile"] is None
    assert data["username"] == "bob"
