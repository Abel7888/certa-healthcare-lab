"""Hosted staff sign-in for the synthetic healthcare rehearsal."""

import os
import secrets
import time
from dataclasses import dataclass, field
from html import escape
from threading import Lock
from urllib.parse import urlsplit
from uuid import UUID

import httpx
import jwt
from starlette.applications import Starlette
from starlette.responses import HTMLResponse, PlainTextResponse, RedirectResponse
from starlette.routing import Route

from healthpilot7.discharge import configured_dispatch

FLOW_COOKIE = "__Host-hp7-flow"
SESSION_COOKIE = "__Host-hp7-session"
FLOW_SECONDS = 300
SESSION_SECONDS = 1800
RESPONSE_HEADERS = {
    "Cache-Control": "no-store",
    "Content-Security-Policy": "default-src 'none'; form-action 'self'; frame-ancestors 'none'",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
}


@dataclass(frozen=True)
class Settings:
    origin: str
    tenant_id: str
    client_id: str
    staff_role: str
    client_secret: str = field(repr=False)

    @classmethod
    def from_environment(cls):
        origin = os.environ["HP7_PUBLIC_ORIGIN"].rstrip("/")
        url = urlsplit(origin)
        if (url.scheme != "https" or not url.hostname or url.path or url.query or url.fragment
                or url.username is not None or origin != f"https://{url.hostname}"):
            raise ValueError("HP7_PUBLIC_ORIGIN must be an HTTPS origin without a port or path")
        staff_role = os.environ["HP7_STAFF_ROLE"].strip()
        client_secret = os.environ["HP7_ENTRA_CLIENT_SECRET"]
        if not staff_role or not client_secret.strip():
            raise ValueError("The Entra staff role and client credential are required")
        return cls(origin, str(UUID(os.environ["HP7_ENTRA_TENANT_ID"])),
                   str(UUID(os.environ["HP7_ENTRA_CLIENT_ID"])), staff_role, client_secret)

    @property
    def issuer(self):
        return f"https://login.microsoftonline.com/{self.tenant_id}/v2.0"


class ExpiringRecords:
    """Process-local records for one pilot replica. A restart signs everyone out."""

    def __init__(self):
        self.entries = {}
        self.lock = Lock()

    def put(self, payload, seconds):
        with self.lock:
            now = time.monotonic()
            self.entries = {key: entry for key, entry in self.entries.items() if entry[0] > now}
            if len(self.entries) >= 256:
                return None
            key = secrets.token_urlsafe(32)
            self.entries[key] = (now + seconds, payload)
            return key

    def get(self, key, *, consume=False):
        with self.lock:
            entry = self.entries.pop(key, None) if consume else self.entries.get(key)
            if entry is not None and entry[0] > time.monotonic():
                return entry[1]
            return None


def page(content, status=200, *, referrer_policy="no-referrer"):
    return HTMLResponse(
        '<!doctype html><html lang="en"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<title>Hospital Operations Portal</title><main>'
        f"<h1>Hospital Operations Portal</h1>{content}</main></html>",
        status_code=status,
        headers=RESPONSE_HEADERS | {"Referrer-Policy": referrer_policy},
    )


def redirect(location):
    return RedirectResponse(location, status_code=303, headers=RESPONSE_HEADERS)


def cookie(response, name, value, seconds):
    response.set_cookie(name, value, max_age=seconds, secure=True, httponly=True, samesite="lax", path="/")


def clear_cookie(response, name):
    cookie(response, name, "", 0)


def staff_identity(claims, settings):
    try:
        valid = (
            claims["iss"] == settings.issuer
            and claims["tid"] == settings.tenant_id
            and claims["aud"] == settings.client_id
            and isinstance(claims["exp"], int)
            and claims["exp"] > time.time()
            and isinstance(claims["roles"], list)
            and settings.staff_role in claims["roles"]
        )
        return str(UUID(claims["oid"])) if valid else None
    except (KeyError, AttributeError, TypeError, ValueError):
        return None


def token_verifier(settings):
    keys = jwt.PyJWKClient(
        f"https://login.microsoftonline.com/{settings.tenant_id}/discovery/v2.0/keys", timeout=8,
    )

    def verify(token):
        return jwt.decode(
            token, keys.get_signing_key_from_jwt(token).key, algorithms=["RS256"],
            audience=settings.client_id, issuer=settings.issuer,
            options={"require": ["exp", "iat", "iss", "aud", "sub"]},
        )

    return verify


def create_app(settings=None, client=None, verify=None):
    if settings is None:
        settings = Settings.from_environment()
    if client is None:
        from msal import ConfidentialClientApplication

        client = ConfidentialClientApplication(
            settings.client_id, authority=settings.issuer.removesuffix("/v2.0"),
            client_credential=settings.client_secret, timeout=8,
        )
    if verify is None:
        verify = token_verifier(settings)
    dispatch = configured_dispatch()
    flows, sessions = ExpiringRecords(), ExpiringRecords()

    def home(request):
        session = sessions.get(request.cookies.get(SESSION_COOKIE))
        if not session:
            return page('<p>Synthetic healthcare pilot</p><a href="/login">Sign in with Microsoft</a>')
        read_controls = ""
        if dispatch and session[1] == dispatch.case.staff_oid:
            read_controls = (
                '<form action="/discharge/assigned" method="post">'
                '<button type="submit">Read approved discharge instructions</button></form>'
                '<form action="/discharge/unrelated" method="post">'
                '<button type="submit">Try an unrelated patient</button></form>'
            )
        return page(
            '<p>Pilot staff sign-in verified.</p>'
            + (read_controls or '<p>The hospital workflow is unavailable for this session.</p>')
            + '<form action="/logout" method="post"><button type="submit">Sign out</button></form>',
            # Same-origin forms must retain their Origin header.
            referrer_policy="same-origin",
        )

    def discharge(request):
        session = sessions.get(request.cookies.get(SESSION_COOKIE))
        if (request.headers.get("origin") != settings.origin or not dispatch
                or not session or session[1] != dispatch.case.staff_oid):
            return page('<p>Discharge request rejected.</p><a href="/">Return to portal</a>', 403)
        scenario = request.path_params["scenario"]
        if scenario not in {"assigned", "unrelated"}:
            return page('<p>Scenario unavailable.</p><a href="/">Return to portal</a>', 404)
        try:
            operation, receipt, follow_up = dispatch.read(scenario)
        except (httpx.HTTPError, KeyError, TypeError, ValueError):
            return page('<p>Hospital decision could not be verified.</p><a href="/">Return to portal</a>', 503)
        result = (f"<h2>Discharge instructions available</h2><p>{escape(follow_up)}</p>"
                  if follow_up is not None else "<h2>Request denied</h2>")
        return page(
            f"{result}<dl><dt>Operation ID</dt><dd>{operation}</dd>"
            f"<dt>Hospital receipt</dt><dd>{receipt}</dd></dl>"
            '<a href="/">Return to portal</a>',
            200 if follow_up is not None else 403,
        )

    def login(request):
        if sessions.get(request.cookies.get(SESSION_COOKIE)):
            return redirect("/")
        try:
            flow = client.initiate_auth_code_flow(
                [], redirect_uri=f"{settings.origin}/auth/callback", prompt="select_account",
            )
            auth_uri = flow["auth_uri"]
        except (KeyError, OSError, TypeError, ValueError):
            return page("<p>Microsoft sign-in is temporarily unavailable.</p>", 503)
        flows.get(request.cookies.get(FLOW_COOKIE), consume=True)
        key = flows.put(flow, FLOW_SECONDS)
        if key is None:
            return page("<p>Microsoft sign-in is temporarily unavailable.</p>", 503)
        response = redirect(auth_uri)
        cookie(response, FLOW_COOKIE, key, FLOW_SECONDS)
        return response

    def callback(request):
        flow = flows.get(request.cookies.get(FLOW_COOKIE), consume=True)
        response = page('<p>Sign-in could not be verified.</p><a href="/">Return to sign-in</a>', 403)
        if flow and len(request.query_params.multi_items()) == len(request.query_params):
            try:
                result = client.acquire_token_by_auth_code_flow(flow, dict(request.query_params))
                token = result.get("id_token")
                claims = verify(token) if token else {}
                subject = staff_identity(claims, settings)
            except (jwt.PyJWTError, OSError, TypeError, ValueError):
                subject = None
            if subject is not None:
                lifetime = min(SESSION_SECONDS, int(claims["exp"] - time.time()))
                if lifetime > 0:
                    session = sessions.put((settings.tenant_id, subject), lifetime)
                    if session is not None:
                        sessions.get(request.cookies.get(SESSION_COOKIE), consume=True)
                        response = redirect("/")
                        cookie(response, SESSION_COOKIE, session, lifetime)
        clear_cookie(response, FLOW_COOKIE)
        return response

    def logout(request):
        if request.headers.get("origin") != settings.origin:
            return PlainTextResponse("Sign-out request rejected", status_code=403, headers=RESPONSE_HEADERS)
        sessions.get(request.cookies.get(SESSION_COOKIE), consume=True)
        response = redirect("/")
        clear_cookie(response, SESSION_COOKIE)
        return response

    def health(_request):
        return PlainTextResponse("ok", headers=RESPONSE_HEADERS)

    return Starlette(routes=[
        Route("/", home), Route("/login", login), Route("/auth/callback", callback),
        Route("/logout", logout, methods=["POST"]), Route("/health", health),
        Route("/discharge/{scenario}", discharge, methods=["POST"]),
    ])
