"""Published QC documents. Device access never grants Desk or File permissions."""

from pathlib import Path
import re
import shutil
from time import time
from uuid import UUID

import frappe

ARTICLE = "QC Knowledge Article"
FOLDER = "Home/QC Knowledge"
FOLDER_NAME = "QC Knowledge"
DISK_FOLDER = "qc_knowledge"
URL_PREFIX = f"/private/files/{DISK_FOLDER}/"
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
    _require(surface in ("qc", "uqqc"))
    try:
        _require(str(UUID(_identifier(device))) == device.lower())
    except ValueError:
        raise frappe.PermissionError from None
    _identifier(product)
    if surface == "qc":
        _require("quality_control" in frappe.get_installed_apps())
        from quality_control.api import _approved_device
        _approved_device(device)
        _require(frappe.db.exists("Product", {"name": product, "is_active": 1}))
        return
    _require("uqqc" in frappe.get_installed_apps())
    from uqqc.access import approved_device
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


def _disk_root():
    return Path(frappe.get_site_path("private", "files", DISK_FOLDER)).resolve()


def _unique_target(filename, suffix=None):
    from frappe.core.doctype.file.utils import get_file_name, get_safe_file_name

    root = _disk_root()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    safe_name = get_safe_file_name(filename)
    target = root / safe_name
    if target.exists() and suffix:
        safe_name = get_safe_file_name(get_file_name(filename, suffix))
        target = root / safe_name
    while target.exists():
        safe_name = get_safe_file_name(get_file_name(filename))
        target = root / safe_name
    return safe_name, target


def ensure_folder():
    if not frappe.db.exists("File", "Home"):
        frappe.get_doc({"doctype": "File", "is_folder": 1, "is_home_folder": 1, "file_name": "Home"}).insert(ignore_permissions=True)
    if not frappe.db.exists("File", FOLDER):
        frappe.get_doc({"doctype": "File", "is_folder": 1, "folder": "Home", "file_name": FOLDER_NAME}).insert(ignore_permissions=True)
    _disk_root().mkdir(mode=0o700, parents=True, exist_ok=True)


def migrate_article_files():
    ensure_folder()
    private_root = Path(frappe.get_site_path("private", "files")).resolve()
    disk_root = _disk_root()
    files = frappe.get_all(
        "File",
        filters={"attached_to_doctype": ARTICLE, "is_private": 1, "is_folder": 0},
        fields=["name", "file_name", "file_url", "folder", "attached_to_name", "content_hash"],
    )
    for row in files:
        old_url = row.get("file_url") or ""
        updates = {}
        if row.get("folder") != FOLDER:
            updates["folder"] = FOLDER
        if old_url.startswith("/private/files/") and not old_url.startswith(URL_PREFIX):
            source = (private_root / old_url.removeprefix("/private/files/")).resolve()
            if source.parent == private_root and source.is_file():
                suffix = (row.get("content_hash") or "")[-6:] or None
                safe_name, target = _unique_target(row.get("file_name") or source.name, suffix)
                if target.parent == disk_root:
                    shutil.copy2(source, target)
                    new_url = URL_PREFIX + safe_name
                    updates["file_url"] = new_url
                    updates["file_name"] = safe_name
                    if not frappe.db.exists("File", {"file_url": old_url, "name": ["!=", row["name"]]}):
                        source.unlink(missing_ok=True)
                    if row.get("attached_to_name"):
                        body = frappe.db.get_value(ARTICLE, row["attached_to_name"], "body") or ""
                        if old_url in body:
                            frappe.db.set_value(ARTICLE, row["attached_to_name"], "body",
                                                body.replace(old_url, new_url), update_modified=False)
        if updates:
            frappe.db.set_value("File", row["name"], updates, update_modified=False)


def _check_file(file, article):
    from frappe.core.api.file import get_max_file_size

    _require(file.attached_to_doctype == ARTICLE and article and file.attached_to_name == article)
    _require(file.is_private == 1 and (file.file_url or "").startswith(URL_PREFIX) and not file.is_folder)
    root = _disk_root()
    path = Path(file.get_full_path()).resolve()
    _require(path.parent == root and file.file_url == URL_PREFIX + path.name and path.is_file())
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
            ensure_folder()
            self.folder = FOLDER
        super().before_insert()
        if self.attached_to_doctype == ARTICLE and (self.file_url or "").startswith("/private/files/") and not self.file_url.startswith(URL_PREFIX):
            private_root = Path(frappe.get_site_path("private", "files")).resolve()
            source = Path(self.get_full_path()).resolve()
            _require(source.parent == private_root and source.is_file())
            safe_name, target = _unique_target(self.file_name or source.name, (self.content_hash or "")[-6:] or None)
            shutil.copy2(source, target)
            self.file_name = safe_name
            self.file_url = URL_PREFIX + safe_name

    def save_file(self, content=None, decode=False, ignore_existing_file_check=False, overwrite=False):
        if self.attached_to_doctype == ARTICLE:
            # Never reuse a file stored outside the dedicated QC knowledge folder.
            ignore_existing_file_check = True
        return super().save_file(content=content, decode=decode,
                                 ignore_existing_file_check=ignore_existing_file_check, overwrite=overwrite)

    def save_file_on_filesystem(self):
        if self.attached_to_doctype != ARTICLE:
            return super().save_file_on_filesystem()
        safe_name, _ = _unique_target(self.file_name, (self.content_hash or "")[-6:] or None)
        self.file_name = safe_name
        self.file_url = URL_PREFIX + safe_name
        fpath = self.write_file()
        return {"file_name": Path(fpath).name, "file_url": self.file_url}

    def generate_content_hash(self):
        if self.attached_to_doctype == ARTICLE and (self.file_url or "").startswith(URL_PREFIX):
            if self.content_hash or self.is_remote_file:
                return
            from frappe.core.doctype.file.utils import get_content_hash

            path = Path(self.get_full_path()).resolve()
            _require(path.parent == _disk_root() and path.is_file())
            self.content_hash = get_content_hash(path.read_bytes())
            return
        super().generate_content_hash()

    def delete_file_from_filesystem(self, only_thumbnail=False):
        if not only_thumbnail and (self.file_url or "").startswith(URL_PREFIX):
            path = Path(self.get_full_path()).resolve()
            if path.parent == _disk_root() and path.is_file():
                path.unlink()
            from frappe.core.doctype.file.utils import delete_file

            delete_file(self.thumbnail_url)
            return
        super().delete_file_from_filesystem(only_thumbnail=only_thumbnail)

    def validate(self):
        old = self.get_doc_before_save()
        if old and old.is_private and self.is_private not in (True, 1, "1"):
            _require(not frappe.db.exists("File", {"file_url": old.file_url, "attached_to_doctype": ARTICLE}))
        if self.attached_to_doctype == ARTICLE:
            _require(self.is_private in (True, 1, "1"))
            self.folder = FOLDER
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
        _require("uqqc" in frappe.get_installed_apps())
        from uqqc.access import active_endpoint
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