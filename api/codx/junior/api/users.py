import logging
import datetime
from fastapi import APIRouter, HTTPException, Request, Response, Depends
import httpx

from codx.junior.engine import (
  CODXJuniorSession,
)

from codx.junior.security.user_management import (
    AmbiguousLogin,
    UserSecurityManager,
    get_authenticated_user,
    get_optional_authenticated_user,
    is_github_admin_account,
    _redact_token,
    redact_user,
)
from codx.junior.security.workspace_api import (
    AUTH_ERROR_INVALID,
    auth_error_detail,
)
from codx.junior.model.user import CodxUser, CodxUserLogin
from codx.junior.security.user_roles import effective_role_payload
from codx.junior.model.model import GlobalSettings
from codx.junior.security.github_oauth import GitHubOAuth, GITHUB_CLIENTS

from codx.junior.global_settings import get_oauth_provider, read_global_settings, write_global_settings
from codx.junior.analytics.analytics import Analytics
from codx.junior.globals import ANALYTICS_DATA_PATH

logger = logging.getLogger(__name__)

router = APIRouter()


# The SAME body for "unknown identifier" and "wrong password": a client cannot
# distinguish them, so a login attempt is not a user-enumeration oracle. An
# identifier that matches several accounts is rejected separately (409) instead
# of silently picking one.
INVALID_LOGIN_DETAIL = auth_error_detail(
    AUTH_ERROR_INVALID, "Invalid username or password."
)


@router.get("/forward-auth")
async def proxy_forward_auth(request: Request):
    """Traefik forwardAuth probe.

    This runs for every proxied request (static assets included), so it must
    stay silent unless the log level is debug. Values are never logged: the
    ``cookie`` header carries the ``codx-session`` JWT and the upstream IdP
    cookie, so only the header names and the cookie names are reported.
    """
    if logger.isEnabledFor(logging.DEBUG):
        logger.debug(
            "[proxy_forward_auth] header names: %s",
            sorted(request.headers.keys()),
        )
        cookie_names = [
            part.split("=", 1)[0]
            for part in request.headers.get("cookie", "").split(";")
            if "=" in part
        ]
        logger.debug(
            "[proxy_forward_auth] cookie names: %s cookie:%s",
            cookie_names,
            _redact_token(request.headers.get("cookie")),
        )

    return "ok"

@router.get("/users/oauth-login-url/{oauth_provider}")
async def get_oauth_login_url(oauth_provider: str, request: Request):
    """Generate and return the OAuth login URL."""
    redirect_uri = request.query_params.get("redirect_uri")
    provider_info = get_oauth_provider(oauth_provider)
    if not provider_info:
        logger.error(f"OAuth provider not found: {oauth_provider}")
        return {"error": f"Provider {oauth_provider} not supported"}

    if oauth_provider == "github":
        github_oauth = GitHubOAuth(client_id=provider_info.client_id, client_secret=provider_info.secret, redirect_uri=redirect_uri)
        auth_url = github_oauth.get_authorization_url()
        return { "auth_url": auth_url }

    return {"error": "Provider not supported"}

@router.post("/users/oauth-login")
async def oauth_login(request: Request):
    """Handle OAuth login and fetch user token using the provided code."""
    payload = await request.json()
    oauth_provider = payload["oauth_provider"] 
    provider_info = get_oauth_provider(oauth_provider)
    if not provider_info:
        logger.error(f"OAuth provider not found: {oauth_provider}")
        return {"error": f"Provider {oauth_provider} not supported"}
    
    if oauth_provider == "github":
        code = payload["code"]
        state = payload["state"]
        redirect_uri = payload["redirect_uri"]
        github_only = payload.get("github_only", False)  # Flag to create GitHub-only user
        
        github_oauth = GITHUB_CLIENTS[state]
        token_data = github_oauth.get_access_token(code=code)
        
        if token_data:
            logger.info("github_oauth token_data: %s", token_data)
            user_info = github_oauth.get_user_info(token_data['access_token'])
            user_security = UserSecurityManager()
            codx_user = user_security.find_github_user(account=user_info["login"])
            
            if codx_user:
                # Check if this GitHub account is in the admin list
                if is_github_admin_account(user_info["login"]):
                    logger.info(
                        "GitHub user '%s' is in GITHUB_ADMINS list, granting admin role",
                        user_info["login"]
                    )
                    codx_user.role = "admin"
                    codx_user.github_admin = True
                else:
                    codx_user.github_admin = False
                
                logged_user = user_security.login_user(
                    user=CodxUserLogin(**codx_user.__dict__), 
                    oauth_password=state
                )
                
                # Update the user in global settings if role/github_admin changed
                if logged_user and (logged_user.role != codx_user.role or logged_user.github_admin != codx_user.github_admin):
                    stored_user = user_security.find_user(username=logged_user.username)
                    if stored_user:
                        stored_user.role = codx_user.role
                        stored_user.github_admin = codx_user.github_admin
                        user_security.save_settings()
                        logger.info(
                            "Updated user '%s' role to '%s' and github_admin to %s",
                            logged_user.username,
                            codx_user.role,
                            codx_user.github_admin
                        )
                
                return logged_user
            else:
                # New user creation with GitHub OAuth
                logger.info(
                    "Creating new GitHub user '%s' (github_only=%s)",
                    user_info["login"],
                    github_only
                )
                
                # Create new user with GitHub account
                new_user = CodxUser(
                    username=user_info["login"],
                    email=user_info.get("email", ""),
                    avatar=user_info.get("avatar_url", ""),
                    github=user_info["login"],
                    github_only=github_only,  # Set GitHub-only flag
                    role="admin" if is_github_admin_account(user_info["login"]) else "user",
                    github_admin=is_github_admin_account(user_info["login"])
                )
                
                # Add user to global settings
                global_settings = read_global_settings()
                global_settings.users.append(new_user)
                
                # Create user login entry without password for GitHub-only users
                if github_only:
                    # GitHub-only: no password, use GitHub as auth mechanism
                    new_login = CodxUserLogin(
                        username=new_user.username,
                        email=new_user.email,
                        password=""  # Empty password for GitHub-only users
                    )
                    logger.info(
                        "GitHub-only user '%s' created without password",
                        new_user.username
                    )
                else:
                    # Regular GitHub user: create with oauth token as password
                    new_login = CodxUserLogin(
                        username=new_user.username,
                        email=new_user.email,
                        password=state  # Use OAuth state as temporary credential
                    )
                
                global_settings.user_logins.append(new_login)
                write_global_settings(global_settings)
                
                logger.info(
                    "New user '%s' created via GitHub OAuth (github_only=%s)",
                    new_user.username,
                    github_only
                )
                
                # Now login the user
                logged_user = user_security.login_user(
                    user=CodxUserLogin(**new_user.__dict__),
                    oauth_password=state
                )
                
                return logged_user

    logger.error(f"GitHub OAuth login failed for provider: {oauth_provider}")
    return {"error": "OAuth login failed"}

def _ensure_default_company_membership(user: CodxUser = None):
    """
    Enroll a user in the installation's default company on login.

    A company is the top-level element of the product. The default company is
    created with every project linked; a user therefore belongs to it from the
    first login instead of having to be invited. Existing installations that
    acquire the default company later are covered too.

    Best effort: login must never fail because the company store or the user
    document cannot be written.
    """
    if not user or not getattr(user, "username", None):
        return user
    # Already a company member: nothing to provision (and no project scan).
    if getattr(user, "companies", None):
        return user
    try:
        from codx.junior.company.manager import CompanyManager

        manager = CompanyManager()
        company = manager.ensure_default_company(actor=user.username)
        security = UserSecurityManager()
        memberships = list(getattr(user, "companies", None) or [])
        if not any(item.company_id == company.id for item in memberships):
            security.add_company_member(
                company_id=company.id,
                username=user.username,
                role="admin" if user.role in ("admin", "company_admin") else "member",
                title="Owner" if user.role in ("admin", "company_admin") else "",
            )
            stored = security.find_user(username=user.username)
            if stored is not None:
                user.companies = list(stored.companies or [])
    except Exception as ex:  # pragma: no cover - never block login
        logger.warning("Could not enroll '%s' in the default company: %s", user.username, ex)
    return user


@router.post("/users/login")
async def user_login(request: Request, response: Response):
    """
    Log in with a username **or email** and a password.

    Body:
        {"username": "<username or email>", "password": "<password>"}

    The identifier is matched against ``username`` first and then against the
    account email, case-insensitively, so the customer can sign in with the
    email they registered instead of a generated username.

    Returns:
        The authenticated user, including its session ``token`` and the
        ``codx-session`` cookie.

    Raises:
        HTTPException 401: Wrong password or unknown identifier. Both answer
            with the SAME body (``{"code": "invalid_credentials", ...}``) so
            the endpoint cannot be used to enumerate accounts.
        HTTPException 409: The identifier matches more than one account. The
            client must send the username to disambiguate.
    """
    body = await request.json()
    oauth_provider = body.get("oauth_provider")
    if oauth_provider:
        # Fetch OAuth URL and return it to redirect the user
        oauth_data = await get_oauth_login_url(oauth_provider=oauth_provider)
        return oauth_data

    login_credentials = CodxUserLogin(**body)
    # A request that already carries a valid credential (session JWT or the
    # scoped workspace token) logs in directly; this is what makes the endpoint
    # usable from a machine client that only holds an API key.
    user = _ensure_default_company_membership(
        get_optional_authenticated_user(request=request)
    )
    logger.info(
        "user_login user: %s - body: %s",
        redact_user(user),
        redact_user(login_credentials),
    )
    if user:
        response.set_cookie(key="codx-session", value=user.token)
        return user
    response.set_cookie(key="codx-session", value="")

    identifier = str(login_credentials.username or "").strip() or str(
        login_credentials.email or ""
    ).strip()
    password = login_credentials.password or ""
    if not identifier or not password:
        logger.info("user_login: missing identifier or password")
        raise HTTPException(status_code=401, detail=INVALID_LOGIN_DETAIL)

    user_security_manager = UserSecurityManager()
    try:
        username, matched_field = user_security_manager.resolve_login(identifier)
    except AmbiguousLogin as ex:
        logger.warning("user_login: %s", ex)
        raise HTTPException(
            status_code=409,
            detail={
                "code": "ambiguous_login",
                "message": (
                    "That email matches several accounts; sign in with the "
                    "username instead."
                ),
            },
        ) from None

    if not username:
        # Same answer as a wrong password: never reveal whether the account
        # exists.
        logger.info("user_login: no account matches the identifier")
        raise HTTPException(status_code=401, detail=INVALID_LOGIN_DETAIL)

    user = user_security_manager.login_user(
        user=CodxUserLogin(
            username=username,
            password=password,
            email=login_credentials.email,
        ),
        # The legacy "an account with no credential adopts its first password"
        # bootstrap is a username flow. An email login must verify an existing
        # credential, so a wrong password is a 401 and not a credential write.
        allow_credential_creation=(matched_field == "username"),
    )
    if not user:
        raise HTTPException(status_code=401, detail=INVALID_LOGIN_DETAIL)

    return _ensure_default_company_membership(user)

@router.put("/users")
async def user_update(request: Request, user: CodxUser = Depends(get_authenticated_user)):
    body = await request.json()
    user_security_manager = UserSecurityManager()
    user_changes = CodxUser(**body)
    if user.username != user_changes.username:
      logger.error(f"User {redact_user(user)} not match {redact_user(user_changes)}")
      raise Exception("Invalid data")
    return user_security_manager.update_user(user_changes)

@router.get("/users")
def list_update():
    return UserSecurityManager().list_user()


@router.get("/users/me/refresh")
async def refresh_user_info(request: Request, user: CodxUser = Depends(get_authenticated_user)):
    """
    Return the authenticated user's profile enriched with today's token
    consumption and effective per-rule limits.

    Response shape
    --------------
    {
      ...user fields...,
      "token_usage_today": {
        "input_tokens":  <int>,
        "output_tokens": <int>,
        "total_tokens":  <int>,
        "calls":         <int>,
        "total_duration_seconds": <float>
      },
      "token_limits_today": [
        {
          "rule_index":       <int>,
          "provider":         <str|null>,
          "model":            <str|null>,
          "limit_per_day":    <int>,
          "effective_limit":  <int|null>,   # null → unlimited
          "tokens_used":      <int>,
          "tokens_remaining": <int|null>,   # null → unlimited
          "extension":        <dict|null>
        },
        ...
      ]
    }
    """
    today = datetime.date.today().isoformat()

    # ── Token usage for today ──────────────────────────────────────────────────
    try:
        analytics = Analytics(analytics_path=ANALYTICS_DATA_PATH)
        usage_today = analytics.get_total_usage(
            start_date=today,
            end_date=today,
            username=user.username,
        )
    except Exception as exc:
        logger.warning("refresh_user_info: could not read analytics for %s: %s", user.username, exc)
        usage_today = {
            "input_tokens": 0,
            "output_tokens": 0,
            "total_tokens": 0,
            "calls": 0,
            "total_duration_seconds": 0.0,
        }

    total_tokens_used_today = usage_today.get("total_tokens", 0)

    # ── Per-rule effective limits ──────────────────────────────────────────────
    limits_today = []
    for idx, rule in enumerate(user.token_limit_rules or []):
        effective = rule.effective_limit(today)
        remaining = None if effective is None else max(0, effective - total_tokens_used_today)
        limits_today.append({
            "rule_index": idx,
            "provider": rule.provider,
            "model": rule.model,
            "limit_per_day": rule.limit_per_day,
            "effective_limit": effective,
            "tokens_used": total_tokens_used_today,
            "tokens_remaining": remaining,
            "extension": rule.extension.dict() if rule.extension else None,
        })

    # ── Build response ─────────────────────────────────────────────────────────
    user_dict = user.dict()
    user_dict["token_usage_today"] = usage_today
    user_dict["token_limits_today"] = limits_today

    # The resolved role is what the shell reads to hide the sections the API
    # refuses, and what the account screen reads to explain the limits. It is
    # resolved defensively: an account must still load its profile when the role
    # catalogue cannot be read.
    try:
        user_dict["role_profile"] = effective_role_payload(user)
    except Exception as exc:  # pragma: no cover - defensive
        logger.warning(
            "refresh_user_info: cannot resolve the role profile of %s: %s",
            user.username,
            exc,
        )
        user_dict["role_profile"] = None

    logger.info(
        "refresh_user_info: user=%s today=%s total_tokens=%d rules=%d",
        user.username,
        today,
        total_tokens_used_today,
        len(limits_today),
    )

    return user_dict