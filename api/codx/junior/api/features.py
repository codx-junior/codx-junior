"""
Feature preset API (``/api/features``).

The client loads ``GET /api/features`` once before resolving the shell: a
``core`` install gets the project workspace by default and never opens the
company wizard, while an ``all`` install keeps the company-first product. The
endpoint is public (the profile is not a secret) and cheap: the manifest is
cached in the process.

The *maintenance* endpoints below are admin only. They are the backend of
*Global Settings → Feature presets*, where an admin switches the whole
installation between presets (``install``, ``all``, ``core``, ``custom``...)
instead of reinstalling with a different ``CODX_JUNIOR_ACTIVE_FEATURES``.

See :mod:`codx.junior.features` for the presets and the manifest.
"""

from typing import List

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from codx.junior.features import catalog, describe, save_preset
from codx.junior.model.model import CodxUser

from . import require_admin

router = APIRouter()


@router.get("/features")
def api_features():
    """
    Return the resolved feature profile.

    Shape::

        {
          "version": "0.0.1",
          "profile": "core" | "all" | "custom",
          "active": ["install", ...],
          "hidden": ["company-business", ...],
          "company": false,
          "company_wizard": false,
          "manifest_hash": "...",
          "source": "install" | "settings",
          "install_profile": "core"
        }
    """
    return describe()


class FeaturePresetPayload(BaseModel):
    """
    Body of ``PUT /api/features/presets``.

    ``profile`` is a preset id from ``GET /api/features/presets``; ``install``
    clears the admin override and follows the installer again. ``features`` is
    only read when ``profile`` is ``custom``.
    """

    profile: str = Field(
        default="",
        description="Preset id: 'install', 'all', 'core', 'custom' or a manifest profile",
    )
    features: List[str] = Field(
        default_factory=list,
        description="Feature ids kept when profile is 'custom'",
    )


@router.get("/features/presets")
def api_feature_presets(user: CodxUser = Depends(require_admin)) -> dict:
    """
    Preset maintenance catalog (admin only).

    Returns every switchable preset, which one is in charge (and whether it
    comes from the installer or from this settings panel), the feature catalog
    grouped by area and the manifest identity so the UI can warn about a stale
    client.
    """
    return catalog()


@router.put("/features/presets")
def api_save_feature_preset(
    payload: FeaturePresetPayload,
    user: CodxUser = Depends(require_admin),
) -> dict:
    """
    Switch the preset of this installation (admin only).

    The selection is persisted in the ``feature_preset`` section of Global
    Settings, so it survives a restart and is exported with the settings. The
    response is the fresh :func:`codx.junior.features.catalog` payload.
    """
    try:
        return save_preset(payload.profile, payload.features, updated_by=user.username)
    except ValueError as ex:
        raise HTTPException(status_code=422, detail=str(ex)) from ex
