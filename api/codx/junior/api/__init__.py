"""
Shared API utilities used across multiple routers.
"""

import logging
import os
import importlib
from pathlib import Path
from typing import List

from fastapi import Depends, HTTPException, Request

from codx.junior.model.model import CodxUser
from codx.junior.security.user_management import get_authenticated_user
from codx.junior.engine import CODXJuniorSession

logger = logging.getLogger(__name__)


def require_admin(user: CodxUser = Depends(get_authenticated_user)) -> CodxUser:
    """Dependency that raises 403 unless the authenticated user is an admin."""
    if not user or user.role != "admin":
        logger.error("Access denied for user: %s", user.username if user else "anonymous")
        raise HTTPException(status_code=403, detail="Access denied. Admins only.")
    return user

def get_current_session(request: Request) -> CODXJuniorSession:
    """
    Extract (or build) the ``CODXJuniorSession`` of the incoming request.

    The session is normally injected into ``request.state`` by the middleware.
    It is absent in two legitimate situations: a request that carried no
    ``codx_path`` (the middleware stays fast on purpose) and a probe from a
    machine client that only knows the instance URL.

    Those two cases used to escape as ``AttributeError``, so every
    project-scoped route answered ``500`` to an unauthenticated caller and an
    external client read it as "the server is broken". They now go through
    :func:`codx.junior.app.require_project_session`, the same write path used by
    ``POST /api/chats/tasks``: the default project is resolved when there is
    one, otherwise the caller gets an actionable ``422``.

    Args:
        request: The incoming HTTP request.

    Returns:
        The request's ``CODXJuniorSession``.

    Raises:
        HTTPException: 422 when no project can be resolved for the request.
    """
    session = getattr(request.state, "codx_junior_session", None)
    if session is not None:
        return session

    # Imported lazily: ``app`` imports this package for router discovery, so a
    # module level import would be circular.
    from codx.junior.app import require_project_session

    return require_project_session(request)


def discover_routers() -> List[dict]:
    """
    Dynamically discover all routers in the api package.
    Each router module should export a 'router' attribute.
    
    Returns:
        List of dicts with 'router', 'prefix', and 'module' keys.
    """
    routers = []
    api_package_path = Path(__file__).parent
    
    # Get all Python files in the api directory (excluding __init__.py and test files)
    router_files = [
        f.stem for f in api_package_path.glob('*.py')
        if f.is_file() and f.stem not in ['__init__', '__pycache__']
        and not f.name.startswith('test_')
    ]
    
    for module_name in sorted(router_files):
        try:
            # Import the module dynamically
            module = importlib.import_module(f'codx.junior.api.{module_name}')
            
            # Check if module has a 'router' attribute
            if hasattr(module, 'router'):
                router_obj = getattr(module, 'router')
                routers.append({
                    'router': router_obj,
                    'prefix': '/api',
                    'module': module_name
                })
                logger.info(f"Loaded router from module: {module_name}")
            else:
                logger.debug(f"Module {module_name} does not export 'router' attribute")
        except ImportError as e:
            logger.error(f"Failed to import router module {module_name}: {e}")
        except Exception as e:
            logger.error(f"Error loading router from {module_name}: {e}")
    
    logger.info(f"Successfully discovered {len(routers)} routers")
    return routers

# Made with ❤️ by codx-junior