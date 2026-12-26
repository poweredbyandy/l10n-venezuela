"""Client for the new SENIAT taxpayer API (apicontri.seniat.gob.ve).

The public portal (https://www.seniat.gob.ve/consultas/rif) talks to this
API from the browser.  Every taxpayer lookup is gated behind a captcha:

1. ``GET /captcha/token`` returns an opaque token.
2. ``GET /captcha?token=<token>`` returns the image with the challenge.
3. ``POST /captcha`` with ``{"token": ..., "code": ...}`` validates it.
4. ``GET /v1/consulta-rif?rif=<RIF>&captchaToken=<token>`` returns the data.

The token tolerates failed lookups and repeated validations, but it is
consumed by the first successful lookup and has a short (around one
minute) time to live, so the wizard must query right after the user types
the code.
"""

import base64
import logging
import re

import requests

from odoo import _

_logger = logging.getLogger(__name__)

API_BASE_PARAM = "l10n_ve_vat_seniat.api_base_url"
DEFAULT_API_BASE = "https://apicontri.seniat.gob.ve/api"
USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)
TIMEOUT = (10, 30)

RIF_RE = re.compile(r"^([VEPJGC])(\d{1,9})$")

NOT_FOUND_CODE = "RIF_INQUIRY_NOT_FOUND"


class SeniatApiError(Exception):
    """Raised when the SENIAT API answers with a problem document."""

    def __init__(self, message, code=None, status=None):
        super().__init__(message)
        self.code = code
        self.status = status


def _error_message(code, status, fallback=None):
    messages = {
        "TAXPAYER_RIF_INVALID": _(
            "El RIF lleva una letra (V, E, J, P, G o C) y 9 dígitos."
        ),
        "RIF_INQUIRY_NATIONAL_ID_INVALID": _(
            "La cédula lleva de 6 a 8 dígitos, sin letra ni puntos."
        ),
        "RIF_INQUIRY_CRITERIA_REQUIRED": _("Escribe el RIF o la cédula."),
        "RIF_INQUIRY_CAPTCHA_REQUIRED": _(
            "Por seguridad, escribe el código de verificación y vuelve a buscar."
        ),
        "RIF_INQUIRY_CAPTCHA_INVALID": _(
            "El código de verificación venció o ya se usó. "
            "Escribe el del recuadro nuevo y vuelve a buscar."
        ),
        "RIF_INQUIRY_CAPTCHA_UNAVAILABLE": _(
            "El servicio de verificación del SENIAT no está disponible "
            "en este momento. Intenta de nuevo en unos minutos."
        ),
        NOT_FOUND_CODE: _("No existe el contribuyente solicitado."),
    }
    if code in messages:
        return messages[code]
    if status == 429:
        return _(
            "Hiciste muchas consultas seguidas. "
            "Espera unos minutos y vuelve a intentarlo."
        )
    if status and status >= 500:
        return _(
            "La consulta del SENIAT no está disponible en este momento. "
            "Intenta de nuevo en unos minutos."
        )
    return fallback or _(
        "No se pudo completar la consulta del SENIAT. Intenta nuevamente."
    )


def _base_url(env):
    base = DEFAULT_API_BASE
    if env is not None:
        base = (
            env["ir.config_parameter"]
            .sudo()
            .get_param(API_BASE_PARAM, DEFAULT_API_BASE)
        )
    return (base or DEFAULT_API_BASE).strip().rstrip("/")


def _request(env, method, path, **kwargs):
    url = _base_url(env) + path
    headers = kwargs.pop("headers", None) or {}
    headers.setdefault("User-Agent", USER_AGENT)
    headers.setdefault("Accept", "application/json")
    try:
        response = requests.request(
            method, url, headers=headers, timeout=TIMEOUT, **kwargs
        )
    except requests.RequestException as exc:
        _logger.warning("SENIAT API %s %s failed: %s", method, path, exc)
        raise SeniatApiError(
            _("No se pudo contactar el servicio del SENIAT: %s") % (exc,),
            code="NETWORK_ERROR",
        ) from exc
    if response.status_code >= 400:
        _logger.info(
            "SENIAT API %s %s -> HTTP %s", method, path, response.status_code
        )
        try:
            problem = response.json()
        except ValueError:
            problem = {}
        if not isinstance(problem, dict):
            problem = {}
        code = problem.get("code")
        raise SeniatApiError(
            _error_message(code, response.status_code, problem.get("message")),
            code=code,
            status=response.status_code,
        )
    return response


def normalize_rif(rif):
    """Return the canonical ``<letter><9 digits>`` form of a RIF.

    Accepts dashes, dots and spaces, the ``VE`` country prefix used by
    ``base_vat`` and numbers shorter than 9 digits, which are left padded
    with zeros as the SENIAT form itself suggests.
    """
    value = re.sub(r"[^A-Za-z0-9]", "", rif or "").upper()
    if value.startswith("VE") and len(value) > 2 and value[2].isalpha():
        value = value[2:]
    match = RIF_RE.match(value)
    if not match:
        raise ValueError(_("RIF no válido: %s") % (rif,))
    letter, digits = match.groups()
    return letter + digits.zfill(9)


def new_captcha(env):
    """Return ``{"token": str, "image": base64 bytes}`` for a new challenge."""
    token_response = _request(
        env, "GET", "/captcha/token", headers={"Accept": "text/plain"}
    )
    token = (token_response.text or "").strip().strip('"')
    if not token:
        raise SeniatApiError(
            _("El SENIAT no entregó un código de verificación."),
            code="CAPTCHA_TOKEN_MISSING",
            status=token_response.status_code,
        )
    image_response = _request(
        env,
        "GET",
        "/captcha",
        params={"token": token},
        headers={"Accept": "image/png"},
    )
    if not image_response.content:
        raise SeniatApiError(
            _("El SENIAT no entregó la imagen del código de verificación."),
            code="CAPTCHA_IMAGE_MISSING",
            status=image_response.status_code,
        )
    return {
        "token": token,
        "image": base64.b64encode(image_response.content),
    }


def validate_captcha(env, token, code):
    """Validate ``code`` against ``token``.  Return True when it matches."""
    url = _base_url(env) + "/captcha"
    try:
        response = requests.request(
            "POST",
            url,
            headers={
                "User-Agent": USER_AGENT,
                "Accept": "application/json",
                "Content-Type": "application/json",
            },
            json={"token": token, "code": (code or "").strip().upper()},
            timeout=TIMEOUT,
        )
    except requests.RequestException as exc:
        raise SeniatApiError(
            _("No se pudo contactar el servicio del SENIAT: %s") % (exc,),
            code="NETWORK_ERROR",
        ) from exc
    if response.status_code == 400:
        return False
    if response.status_code >= 400:
        try:
            problem = response.json()
        except ValueError:
            problem = {}
        code = problem.get("code") if isinstance(problem, dict) else None
        raise SeniatApiError(
            _error_message(code, response.status_code),
            code=code,
            status=response.status_code,
        )
    try:
        payload = response.json()
    except ValueError:
        payload = response.text
    return payload is True or str(payload).strip().strip('"').lower() == "true"


def query_taxpayer(env, rif, captcha_token=None):
    """Query one taxpayer.

    Return the mapped dict or ``None`` when the RIF does not exist.
    Raise :class:`SeniatApiError` for any other problem (including a
    captcha that expired or was already consumed).
    """
    params = {"rif": normalize_rif(rif)}
    if captcha_token:
        params["captchaToken"] = captcha_token
    try:
        response = _request(env, "GET", "/v1/consulta-rif", params=params)
    except SeniatApiError as exc:
        if exc.status == 404 and exc.code == NOT_FOUND_CODE:
            return None
        raise
    payload = response.json()
    if not isinstance(payload, dict):
        raise SeniatApiError(
            _("La respuesta del SENIAT no se pudo interpretar."),
            code="UNEXPECTED_PAYLOAD",
        )
    name = (payload.get("name") or "").strip()
    if not payload.get("rif") or not name:
        raise SeniatApiError(
            _("La respuesta del SENIAT no se pudo interpretar."),
            code="UNEXPECTED_PAYLOAD",
        )
    return {
        "rif": (payload.get("rif") or "").strip(),
        "name": name,
        "expired": payload.get("expired") is True,
        "personal_signatures": payload.get("personalSignatures") or [],
        "economic_activity": (payload.get("economicActivity") or "").strip()
        or None,
        "condition": (payload.get("condition") or "").strip(),
        "retention_note": (payload.get("retentionNote") or "").strip(),
    }


def query_rif(rif, captcha_token=None, env=None):
    """Legacy entry point kept for ``partner_autocomplete_rif``.

    The old BuscaRif scraper resolved the captcha with OCR, which the new
    API no longer allows: the challenge has to be typed by a person, so
    the contact wizard is the supported path.  Unattended callers get a
    structured ``captcha_required`` answer instead of an exception.
    """
    if env is None or not captcha_token:
        return {"ok": False, "reason": "captcha_required"}
    try:
        data = query_taxpayer(env, rif, captcha_token)
    except SeniatApiError as exc:
        return {"ok": False, "reason": exc.code or "seniat_error", "detail": str(exc)}
    except ValueError as exc:
        return {"ok": False, "reason": "invalid_rif", "detail": str(exc)}
    if data is None:
        return {
            "ok": False,
            "reason": NOT_FOUND_CODE,
            "contribuyente": False,
        }
    return {
        "ok": True,
        "contribuyente": True,
        "rif": data["rif"],
        "nombre": data["name"],
        "condicion": data["condition"],
        "retencion": data["retention_note"],
        "seniat_tipo_contribuyente_label": data["condition"],
        "seniat_retencion_pct_label": data["retention_note"],
    }
