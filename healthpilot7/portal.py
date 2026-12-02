"""Hosted staff sign-in for the synthetic healthcare rehearsal."""

import os
import secrets
import time
from dataclasses import dataclass, field
from html import escape
from pathlib import Path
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
STYLESHEET = Path(__file__).resolve().parents[1] / "healthpilot3" / "portal.css"
RESPONSE_HEADERS = {
    "Cache-Control": "no-store",
    "Content-Security-Policy": "default-src 'none'; style-src 'self'; form-action 'self'; frame-ancestors 'none'",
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


def page(content, status=200, *, referrer_policy="no-referrer", staff=None, sign_out=False):
    account = "<span>Synthetic healthcare pilot</span>"
    if staff:
        account = f'<span>Signed in as <strong>{escape(staff)}</strong></span>'
    if sign_out:
        account += ('<form class="sign-out" action="/logout" method="post">'
                    '<button type="submit">Sign out</button></form>')
    return HTMLResponse(
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<title>Hospital Operations Portal</title><link rel="stylesheet" href="/portal.css"></head><body>'
        '<header class="masthead"><div class="masthead-inner"><a href="/">Hospital Operations Portal</a>'
        f'<div class="account">{account}</div></div></header>'
        f'<main class="workspace single">{content}</main></body></html>',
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


def display_name(claims):
    for name in (claims.get("name"), claims.get("preferred_username")):
        if isinstance(name, str) and name.strip():
            return name.strip()[:120]
    return None


def staff_name(session):
    return session[2] or f"Staff {session[1][:8]}"


def case_header(session, settings):
    return (
        '<section class="case" aria-labelledby="case-title"><div>'
        '<h1 id="case-title">Discharge follow-up</h1><p>Synthetic patient case</p></div>'
        f'<dl><dt>Signed-in staff</dt><dd>{escape(staff_name(session))}</dd>'
        f'<dt>Staff role</dt><dd>{escape(settings.staff_role)}</dd></dl></section>'
    )


def steps(read_done=False):
    later = '<small>Not yet connected in the hosted pilot</small>'
    first = "done" if read_done else "current"
    return (
        '<ol class="steps" aria-label="Case steps">'
        f'<li class="{first}"><span>1</span>Read discharge instructions</li>'
        f'<li class="waiting"><span>2</span>Create follow-up task{later}</li>'
        f'<li class="waiting"><span>3</span>Book appointment{later}</li></ol>'
    )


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
    stylesheet = STYLESHEET.read_text(encoding="utf-8")
    flows, sessions = ExpiringRecords(), ExpiringRecords()

    def home(request):
        session = sessions.get(request.cookies.get(SESSION_COOKIE))
        if not session:
            return page(
                '<section class="signin" aria-labelledby="signin-title">'
                '<h1 id="signin-title">Hospital Operations Portal</h1>'
                '<p>Synthetic healthcare pilot for discharge follow-up. Pilot staff only.</p>'
                '<a class="button" href="/login">Sign in with Microsoft</a>'
                '<p class="empty">Use the Microsoft account assigned to the pilot staff role.</p></section>'
            )
        if not (dispatch and session[1] == dispatch.case.staff_oid):
            content = ('<section class="workflow"><h2>Pilot staff sign-in verified</h2>'
                       '<p class="empty">The hospital workflow is unavailable for this session.</p></section>')
        else:
            content = (
                case_header(session, settings)
                + steps()
                + '<section class="workflow" aria-labelledby="read-title">'
                '<h2 id="read-title">1. Read discharge instructions</h2>'
                '<p class="agent">Patient Services agent · assigned patient</p>'
                '<form action="/discharge/assigned" method="post">'
                '<button type="submit">Read approved discharge instructions</button></form></section>'
                '<section class="workflow safety" aria-labelledby="safety-title">'
                '<h2 id="safety-title">Safety check</h2>'
                '<p class="agent">The Hospital API must deny a patient outside the assignment.</p>'
                '<form action="/discharge/unrelated" method="post">'
                '<button class="secondary" type="submit">Try an unrelated patient</button></form></section>'
            )
        return page(
            content, staff=staff_name(session), sign_out=True,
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
        if follow_up is not None:
            title, outcome = "1. Read discharge instructions", (
                '<div class="result allowed" role="status"><strong>Discharge instructions available</strong>'
                f'<span>Allowed · HTTP 200</span></div><p class="instruction">{escape(follow_up)}</p>')
        else:
            title, outcome = "Safety check: unrelated patient", (
                '<div class="result denied" role="status"><strong>Request denied</strong>'
                '<span>Denied · HTTP 403</span></div>')
        return page(
            case_header(session, settings) + steps(follow_up is not None)
            + f'<section class="workflow"><h2>{title}</h2>{outcome}'
            f"<dl><dt>Operation ID</dt><dd><code>{operation}</code></dd>"
            f"<dt>Hospital receipt</dt><dd><code>{receipt}</code></dd></dl>"
            '<p><a href="/">Return to portal</a></p></section>',
            200 if follow_up is not None else 403, staff=staff_name(session),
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
                    session = sessions.put((settings.tenant_id, subject, display_name(claims)), lifetime)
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

    def styles(_request):
        return PlainTextResponse(stylesheet, media_type="text/css", headers=RESPONSE_HEADERS)

    return Starlette(routes=[
        Route("/", home), Route("/login", login), Route("/auth/callback", callback),
        Route("/logout", logout, methods=["POST"]), Route("/health", health), Route("/portal.css", styles),
        Route("/discharge/{scenario}", discharge, methods=["POST"]),
    ])
