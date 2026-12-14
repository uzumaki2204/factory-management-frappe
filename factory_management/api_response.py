"""Return QC/UQQC business data directly at the HTTP boundary."""

import gzip

import frappe


MODULES = (
    "quality_control.api.", "quality_control.qc_reports.",
    "uqqc.qcbrother_reports.", "uqqc.api.",
    "factory_management.api.",
    "factory_management.qc_reports.",
    "factory_management.qcbrother_reports.",
    "factory_management.uqqc.api.",
)
COMPRESSIBLE_METHODS = {"quality_control.api.bootstrap", "uqqc.qcbrother_reports.inspection_summary",
                        "uqqc.qcbrother_reports.inspection_aggregate", "factory_management.api.bootstrap", "uqqc-bootstrap",
                        "factory_management.qcbrother_reports.inspection_summary",
                        "factory_management.qcbrother_reports.inspection_aggregate"}


def direct_qc_response(response, request):
    if not 200 <= response.status_code < 300 or not response.is_json:
        return
    method = _request_method(request)
    if not is_qc_method(method):
        return
    payload = response.get_json(silent=True)
    if isinstance(payload, dict) and "message" in payload and not any(
            key in payload for key in ("exc", "exc_type", "exception")):
        response.set_data(frappe.as_json(payload["message"]))
    if method not in COMPRESSIBLE_METHODS or response.headers.get("Content-Encoding"):
        return
    body = response.get_data()
    if len(body) < 1024:
        return
    vary = response.headers.get("Vary", "")
    if "accept-encoding" not in vary.lower():
        response.headers["Vary"] = ", ".join(part for part in (vary, "Accept-Encoding") if part)
    accepted = getattr(request, "accept_encodings", None)
    if accepted is not None and accepted.quality("gzip") > 0:
        response.set_data(gzip.compress(body, compresslevel=6))
        response.headers["Content-Encoding"] = "gzip"


def is_qc_method(method):
    if method.startswith(MODULES) or method == "qc-inspection-summary":
        return True
    return method in {
        "uqqc-bootstrap", "uqqc-device-register", "uqqc-device-check", "uqqc-inspections-sync",
        "uqqc-inspections-snapshot", "uqqc-inspections-detail-snapshot", "uqqc-knowledge",
    }


def _request_method(request):
    for prefix in ("/api/method/", "/api/v1/method/"):
        if request.path.startswith(prefix):
            return request.path[len(prefix):].rstrip("/")
    if request.path.rstrip("/") in ("", "/api/method", "/api/v1/method"):
        return frappe.form_dict.get("cmd", "") or ""
    return ""
