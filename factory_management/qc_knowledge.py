"""Published QC documents. Device access never grants Desk or File permissions."""

from pathlib import Path
import re
from time import time
from uuid import UUID

import frappe

ARTICLE = "QC Knowledge Article"
MEDIA = "/api/method/factory_management.qc_knowledge.media"
TTL = 300
PAGE = 20
TAGS = {"p", "br", "b", "strong", "i", "em", "u", "s", "ol", "ul", "li", "blockquote", "pre", "code",
        "h1", "h2", "h3", "h4", "h5", "h6", "sub", "sup", "table", "thead", "tbody", "tr", "td", "th"}


def _require(condition):
    if not condition:
        raise frappe.PermissionError


def _identifier(value):
    _require(isinstance(value, str) and 0 < len(value) <= 140 and value == value.strip())
    return value


def validate_article(doc, method=None):
    products = [row.product for row in doc.products]
    if len(products) != len(set(products)):
        frappe.throw(frappe._("Duplicate product in QC article."))


def _authorize(surface, device, product):
    from factory_management.api import _approved_device
    from factory_management.uqqc.access import approved_device

    _require(surface in ("qc", "uqqc"))
    try:
        _require(str(UUID(_identifier(device))) == device.lower())
    except ValueError:
        raise frappe.PermissionError from None
    _identifier(product)
    if surface == "qc":
        _approved_device(device)
        _require(frappe.db.exists("Product", {"name": product, "is_active": 1}))
        return
    approved_device(device)
    # Same active variant dimensions and customer as /uqqc validVariants().
    _require(frappe.db.sql("""
        SELECT 1 FROM `tabProduct` p
        JOIN `tabCustomer` c ON c.name=p.customer AND c.is_active=1
        JOIN `tabProduct Variant` v ON v.product=p.name AND v.is_active=1
        JOIN `tabMarket` m ON m.name=v.market AND m.is_active=1
        JOIN `tabProduct Color` pc ON pc.name=v.product_color AND pc.is_active=1
        JOIN `tabProductSize` s ON s.name=v.size AND s.is_active=1
        WHERE p.name=%s AND p.is_active=1
          AND (UPPER(TRIM(c.customer_code))='UNIQLO' OR UPPER(TRIM(c.customer_name))='UNIQLO') LIMIT 1
    """, (product,)))


VISIBLE = """
    FROM `tabQC Knowledge Article` a
    LEFT JOIN `tabQC Knowledge Article Product` t ON t.parent=a.name
      AND t.parenttype='QC Knowledge Article' AND t.parentfield='products'
    WHERE a.status='Published' AND a.audience IN ('Both', %(audience)s)
      AND (t.name IS NULL OR t.product=%(product)s)
"""


def _article(surface, product, article):
    rows = frappe.db.sql("SELECT a.name, a.title, a.summary, a.body " + VISIBLE + " AND a.name=%(article)s LIMIT 1",
                         {"article": _identifier(article), "product": product, "audience": surface.upper()}, as_dict=True)
    _require(rows)
    return rows[0]


def read(surface, device, product, article=None, offset=0):
    frappe.local.response_headers["Cache-Control"] = "private, no-store"
    _authorize(surface, device, product)
    if article is None:
        _require(type(offset) is int and 0 <= offset <= 1_000_000)
        args = {"product": product, "audience": surface.upper(), "offset": offset, "limit": PAGE}
        total = frappe.db.sql("SELECT COUNT(DISTINCT a.name) " + VISIBLE, args)[0][0]
        items = frappe.db.sql("SELECT DISTINCT a.name, a.title, a.summary, a.priority, a.modified " + VISIBLE +
                              " ORDER BY a.priority DESC, a.modified DESC, a.name LIMIT %(limit)s OFFSET %(offset)s",
                              args, as_dict=True)
        return {"items": items, "total": total, "pageSize": PAGE}

    import nh3
    from frappe.utils.password import encrypt
    from frappe.utils.verified_command import get_signed_params

    row = _article(surface, product, article)
    row.files = []
    image_urls = {}
    # A shared preview URL must not reveal the reusable device ID.
    params = {"scope": "qc-media-v1", "surface": surface, "device": encrypt(device), "product": product,
              "article": row.name, "exp": int(time()) + TTL}
    for name in frappe.get_all("File", filters={"attached_to_doctype": ARTICLE, "attached_to_name": row.name,
                                               "is_private": 1, "is_folder": 0}, pluck="name", order_by="creation asc"):
        file = frappe.get_doc("File", name)
        mime = _check_file(file, row.name)
        url = MEDIA + "?" + get_signed_params({**params, "file": name})
        row.files.append({"name": file.file_name, "mime": mime, "url": url})
        if mime.startswith("image/"):
            image_urls[file.unique_url] = url
            image_urls[file.file_url] = url
        # Only private images attached to this article may survive rich-text rendering.
        row.body = nh3.clean(row.body or "", tags=TAGS | {"img"}, attributes={"img": {"src", "alt", "title"}},
                             attribute_filter=lambda tag, attr, value: image_urls.get(value) if attr == "src" else value)
    # nh3 double-quotes every attribute and escapes quotes inside attribute values.
    row.body = re.sub(r'<img(?:\s+(?:alt|title)="[^"]*")*\s*>', "", row.body)
    row.ttl = TTL
    return row


def _mime(header):
    if header.startswith(b"%PDF-"):
        return "application/pdf", {".pdf"}
    if header.startswith(b"\xff\xd8\xff"):
        return "image/jpeg", {".jpg", ".jpeg", ".jpe"}
    if header.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png", {".png"}
    if header.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif", {".gif"}
    if header.startswith(b"RIFF") and header[8:12] == b"WEBP":
        return "image/webp", {".webp"}
    if header[4:8] == b"ftyp" and header[8:12] in (b"isom", b"iso2", b"mp41", b"mp42", b"avc1", b"M4V "):
        return "video/mp4", {".mp4"}
    return None, set()


def _check_file(file, article):
    from frappe.core.api.file import get_max_file_size

    _require(file.attached_to_doctype == ARTICLE and article and file.attached_to_name == article)
    _require(file.is_private == 1 and (file.file_url or "").startswith("/private/files/") and not file.is_folder)
    root = Path(frappe.get_site_path("private", "files")).resolve()
    path = Path(file.get_full_path()).resolve()
    _require(path.parent == root and file.file_url == "/private/files/" + path.name and path.is_file())
    _require(0 < path.stat().st_size <= get_max_file_size())
    with path.open("rb") as stream:
        mime, extensions = _mime(stream.read(16))
    if path.suffix.lower() not in extensions or Path(file.file_name).suffix.lower() not in extensions:
        frappe.throw(frappe._("Invalid QC file. Use PDF, JPEG, PNG, WebP or MP4."))
    return mime


class PrivateArticleFile:
    # File.before_insert writes the blob; File.validate can move a shared blob to public.
    def before_insert(self):
        if self.attached_to_doctype == ARTICLE:
            _require(self.attached_to_name and self.is_private in (True, 1, "1"))
        super().before_insert()

    def validate(self):
        old = self.get_doc_before_save()
        if old and old.is_private and self.is_private not in (True, 1, "1"):
            _require(not frappe.db.exists("File", {"file_url": old.file_url, "attached_to_doctype": ARTICLE}))
        if self.attached_to_doctype == ARTICLE:
            _require(self.is_private in (True, 1, "1"))
        super().validate()
        if self.attached_to_doctype == ARTICLE:
            _check_file(self, self.attached_to_name)


@frappe.whitelist(allow_guest=True, methods=["GET"])
def media():
    from frappe.utils.password import decrypt
    from frappe.utils.response import send_private_file
    from frappe.utils.verified_command import verify_request

    request = frappe.request
    _require(request.path == MEDIA and request.query_string.count(b"&_signature=") == 1 and verify_request())
    args = request.args
    _require(args.get("scope") == "qc-media-v1" and 0 < args.get("exp", 0, type=int) - int(time()) <= TTL)
    surface = args["surface"]
    if surface == "uqqc":
        from factory_management.uqqc.access import active_endpoint
        active_endpoint("knowledge")
    _authorize(surface, decrypt(args["device"]), args["product"])
    row = _article(surface, args["product"], args["article"])
    file = frappe.get_doc("File", _identifier(args["file"]))
    mime = _check_file(file, row.name)
    response = send_private_file(file.file_url.removeprefix("/private"), filename=file.file_name)
    response.headers.update({"Content-Type": mime, "Content-Disposition": "inline", "Cache-Control": "private, no-store",
                             "X-Content-Type-Options": "nosniff", "Cross-Origin-Resource-Policy": "same-origin",
                             "X-Frame-Options": "SAMEORIGIN", "Referrer-Policy": "no-referrer"})
    return response