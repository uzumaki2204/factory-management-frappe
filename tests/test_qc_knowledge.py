"""Exercise the production visibility query, private files and range responses without a site."""

import importlib.util
import json
import re
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as Obj
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1] / "factory_management"
DEVICE = "72654e23-a987-4521-b75d-d9659ba939ff"


class KnowledgeTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.executescript("""
            CREATE TABLE `tabQC Knowledge Article`(name,title,summary,body,priority,modified,status,audience);
            INSERT INTO `tabQC Knowledge Article` VALUES
            ('common','Common','','<b>OK</b><img src="/private/files/x"><script>bad()</script>',0,1,'Published','Both'),
            ('tagged','Tagged','','',1,1,'Published','QC'), ('other','Other','','',2,1,'Published','UQQC'),
            ('draft','Draft','','',3,1,'Draft','Both');
            CREATE TABLE `tabQC Knowledge Article Product`(name,parent,parenttype,parentfield,product);
            INSERT INTO `tabQC Knowledge Article Product` VALUES
            ('1','tagged','QC Knowledge Article','products','A'), ('2','tagged','QC Knowledge Article','products','B');
            CREATE TABLE tabProduct(name,customer,is_active);
            INSERT INTO tabProduct VALUES ('A','customer',1);
            CREATE TABLE tabCustomer(name,customer_code,customer_name,is_active);
            INSERT INTO tabCustomer VALUES ('customer',' uniqlo ','',1);
            CREATE TABLE `tabProduct Variant`(product,market,product_color,size,is_active);
            INSERT INTO `tabProduct Variant` VALUES ('A','m','c','s',1);
            CREATE TABLE tabMarket(name,is_active); INSERT INTO tabMarket VALUES ('m',1);
            CREATE TABLE `tabProduct Color`(name,is_active); INSERT INTO `tabProduct Color` VALUES ('c',1);
            CREATE TABLE tabProductSize(name,is_active); INSERT INTO tabProductSize VALUES ('s',1);
        """)

        def sql(query, args, as_dict=False):
            query = re.sub(r"%\((\w+)\)s", r":\1", query).replace("%s", "?")
            cursor = self.db.execute(query, args)
            fields = [col[0] for col in cursor.description]
            return [Obj(**dict(zip(fields, row))) if as_dict else row for row in cursor]

        def invalid(message):
            raise ValueError(message)

        self.frappe = Obj(whitelist=lambda **kw: lambda f: f, PermissionError=PermissionError,
                          db=Obj(sql=sql, exists=Mock(return_value=True)), local=Obj(response_headers={}),
                          throw=invalid, _=str, get_all=Mock(return_value=[]), get_doc=Mock(),
                          get_installed_apps=lambda: ["factory_management", "quality_control", "uqqc"])
        self.qc, self.uqqc = Mock(), Mock()
        modules = patch.dict(sys.modules, {
            'frappe': self.frappe, 'quality_control.api': Obj(_approved_device=self.qc),
            'uqqc.access': Obj(approved_device=self.uqqc, active_endpoint=Mock()),
            'frappe.core.api.file': Obj(get_max_file_size=lambda: 4096),
        })
        modules.start()
        self.addCleanup(modules.stop)
        spec = importlib.util.spec_from_file_location('knowledge', ROOT / 'qc_knowledge.py')
        self.k = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.k)

    def test_role_and_duplicate_products(self):
        schema = json.loads((ROOT / 'doctype_metadata/qc_knowledge_article.json').read_text(encoding='utf8'))['doctype']
        self.assertEqual({p['role'] for p in schema['permissions']}, {'System Manager', 'QC Content Manager'})
        self.assertEqual(schema['make_attachments_public'], 0)
        self.assertTrue(all(row['share'] == 0 for row in schema['permissions']))
        product = json.loads((ROOT / 'doctype_metadata/product.json').read_text(encoding='utf8'))['doctype']
        role = next(row for row in product['permissions'] if row['role'] == 'QC Content Manager')
        self.assertEqual(role['select'], 1)
        self.assertTrue(all(role[key] == 0 for key in ('read', 'write', 'delete', 'create', 'share', 'export')))
        with self.assertRaises(ValueError):
            self.k.validate_article(Obj(products=[Obj(product='A'), Obj(product='A')]))

    def test_list_and_detail_use_same_filter(self):
        for surface, product, expected in [('qc', 'A', ['tagged', 'common']), ('qc', 'B', ['tagged', 'common']),
                                           ('qc', 'C', ['common']), ('uqqc', 'A', ['other', 'common'])]:
            data = self.k.read(surface, DEVICE, product)
            self.assertEqual(data['total'], len(expected))
            self.assertEqual([item.name for item in data['items']], expected)
            for name in ('common', 'tagged', 'other', 'draft'):
                if name in expected:
                    self.assertEqual(self.k._article(surface, product, name).name, name)
                else:
                    with self.assertRaises(PermissionError):
                        self.k._article(surface, product, name)
        self.db.execute('UPDATE tabMarket SET is_active=0')
        with self.assertRaises(PermissionError):
            self.k.read('uqqc', DEVICE, 'A')
        for device, product in [(None, 'A'), ('invalid', 'A'), (DEVICE, ['!=', 'A'])]:
            with self.assertRaises(PermissionError):
                self.k.read('qc', device, product)
        for surface, gate in [('qc', self.qc), ('uqqc', self.uqqc)]:
            gate.side_effect = PermissionError
            with self.assertRaises(PermissionError):
                self.k.read(surface, DEVICE, 'A', 'common')
            gate.assert_called_with(DEVICE)

    def test_attachment_boundary(self):
        with tempfile.TemporaryDirectory() as root:
            self.frappe.get_site_path = lambda *args: str(Path(root, *args))
            folder = Path(root, 'private', 'files', self.k.DISK_FOLDER)
            folder.mkdir(parents=True)
            path = folder / 'test.pdf'
            path.write_bytes(b'%PDF-1.7')
            file = Obj(is_private=1, is_folder=0, file_name=path.name, attached_to_doctype=self.k.ARTICLE,
                       attached_to_name='common', file_url=f'/private/files/{self.k.DISK_FOLDER}/test.pdf',
                       get_full_path=lambda: path)
            self.assertEqual(self.k._check_file(file, 'common'), 'application/pdf')
            outside = Path(root, 'private', 'files', 'outside.pdf')
            outside.write_bytes(b'%PDF-1.7')
            for changes in ({'is_private': 0}, {'file_url': '/files/test.pdf'}, {'file_url': '/private/files/outside.pdf', 'get_full_path': lambda: outside},
                            {'attached_to_name': 'draft'}, {'attached_to_doctype': 'Product'}, {'file_name': 'x.html'}):
                with patch.multiple(file, **changes), self.assertRaises((PermissionError, ValueError)):
                    self.k._check_file(file, 'common')
            path.write_bytes(b'<html>')
            with self.assertRaises(ValueError):
                self.k._check_file(file, 'common')

    def test_editor_embedded_image_upload_accepts_private_flag_only(self):
        with tempfile.TemporaryDirectory() as root:
            self.frappe.get_site_path = lambda *args: str(Path(root, *args))
            self.frappe.db.set_value = Mock()
            utils_mod = Obj(
                get_file_name=lambda name, suffix=None: f"{Path(name).stem}{suffix or 'x'}{Path(name).suffix}",
                get_safe_file_name=lambda name: name.replace('/', '_'),
                get_content_hash=lambda data: 'abcdef123456',
                delete_file=Mock(),
            )

            class BaseFile:
                def before_insert(self):
                    self.saved = True
                    self.save_file_on_filesystem()

                def save_file(self, **kwargs):
                    self.ignore_existing = kwargs.get('ignore_existing_file_check')
                    return self.save_file_on_filesystem()

                def write_file(self):
                    p = Path(self.get_full_path())
                    p.parent.mkdir(parents=True, exist_ok=True)
                    p.write_bytes(b'\x89PNG\r\n\x1a\n' + bytes(16))
                    return str(p)

                def get_full_path(self):
                    return str(Path(root, *self.file_url.lstrip('/').split('/')))

                def validate(self):
                    self.saved = True

            class ArticleFile(self.k.PrivateArticleFile, BaseFile):
                def __init__(self, is_private, doctype=self.k.ARTICLE):
                    self.attached_to_doctype = doctype
                    self.attached_to_name = 'common'
                    self.is_private = is_private
                    self.file_name = 'img.png'
                    self.file_url = ''
                    self.folder = 'Home/Attachments'
                    self.content_hash = 'abcdef123456'
                    self.thumbnail_url = None
                    self.saved = False

                def get_doc_before_save(self):
                    return Obj(is_private=1, file_url=f'/private/files/{self.k_mod.DISK_FOLDER}/img.png')

            ArticleFile.k_mod = self.k
            with patch.dict(sys.modules, {'frappe.core.doctype.file.utils': utils_mod}):
                for flag in (True, 1, '1'):
                    file = ArticleFile(flag)
                    file.before_insert()
                    self.assertTrue(file.saved)
                    self.assertEqual(file.folder, self.k.FOLDER)
                    self.assertTrue(file.file_url.startswith(self.k.URL_PREFIX))
                    self.assertTrue(Path(file.get_full_path()).is_file())
                    file.delete_file_from_filesystem()
                    self.assertFalse(Path(file.get_full_path()).exists())
                existing = ArticleFile(1)
                existing.save_file(ignore_existing_file_check=False)
                self.assertTrue(existing.ignore_existing)
                for flag in (False, 0, '0'):
                    file = ArticleFile(flag)
                    with self.assertRaises(PermissionError):
                        file.before_insert()
                    self.assertFalse(file.saved)
                with patch.object(self.k, '_check_file'):
                    for flag in (True, 1, '1'):
                        file = ArticleFile(flag)
                        file.validate()
                        self.assertTrue(file.saved)
                        self.assertEqual(file.folder, self.k.FOLDER)
                for flag in (False, 0, '0'):
                    file = ArticleFile(flag)
                    with self.assertRaises(PermissionError):
                        file.validate()
                    self.assertFalse(file.saved)

    def test_migrate_article_files_moves_legacy_files_to_dedicated_folder(self):
        with tempfile.TemporaryDirectory() as root:
            self.frappe.get_site_path = lambda *args: str(Path(root, *args))
            utils_mod = Obj(
                get_file_name=lambda name, suffix=None: f"{Path(name).stem}{suffix or 'x'}{Path(name).suffix}",
                get_safe_file_name=lambda name: name.replace('/', '_'),
            )
            legacy_dir = Path(root, 'private', 'files')
            legacy_dir.mkdir(parents=True)
            legacy_file = legacy_dir / 'legacy.pdf'
            legacy_file.write_bytes(b'%PDF-1.7')
            inserted = []
            self.frappe.db.exists = lambda dt, flt=None: False if (dt == 'File' and isinstance(flt, dict)) else (flt == 'Home')
            self.frappe.get_doc = lambda data: Obj(insert=lambda ignore_permissions=False: inserted.append(data))
            self.frappe.get_all = lambda *a, **kw: [{
                'name': 'f1', 'file_name': 'legacy.pdf', 'file_url': '/private/files/legacy.pdf',
                'folder': 'Home/Attachments', 'attached_to_name': 'common', 'content_hash': '123456',
            }]
            self.frappe.db.get_value = lambda dt, dn, field: '<img src="/private/files/legacy.pdf">'
            set_calls = []
            self.frappe.db.set_value = lambda dt, dn, field, val=None, update_modified=False: set_calls.append((dt, dn, field, val))
            with patch.dict(sys.modules, {'frappe.core.doctype.file.utils': utils_mod}):
                self.k.migrate_article_files()
            self.assertEqual(inserted[0]['file_name'], self.k.FOLDER_NAME)
            self.assertFalse(legacy_file.exists())
            self.assertTrue((legacy_dir / self.k.DISK_FOLDER / 'legacy.pdf').is_file())
            self.assertEqual(set_calls[0], (self.k.ARTICLE, 'common', 'body', f'<img src="{self.k.URL_PREFIX}legacy.pdf">'))
            self.assertEqual(set_calls[1][2]['folder'], self.k.FOLDER)
            self.assertEqual(set_calls[1][2]['file_url'], f'{self.k.URL_PREFIX}legacy.pdf')

    @unittest.skipUnless(importlib.util.find_spec('werkzeug') and importlib.util.find_spec('nh3'), 'Frappe runtime dependencies')
    def test_media_range_expiry_and_revocation(self):
        from urllib.parse import urlencode
        from werkzeug.exceptions import RequestedRangeNotSatisfiable
        from werkzeug.utils import send_file
        from werkzeug.wrappers import Request

        with tempfile.TemporaryDirectory() as root:
            self.frappe.get_site_path = lambda *args: str(Path(root, *args))
            folder = Path(root, 'private', 'files', self.k.DISK_FOLDER)
            folder.mkdir(parents=True)
            path = folder / 'clip.mp4'
            path.write_bytes(b'\x00\x00\x00\x18ftypisom' + bytes(128))
            self.frappe.get_all.return_value = ['file']
            self.frappe.get_doc.return_value = Obj(is_private=1, is_folder=0, file_name=path.name,
                attached_to_doctype=self.k.ARTICLE, attached_to_name='common',
                file_url=f'/private/files/{self.k.DISK_FOLDER}/clip.mp4',
                unique_url=f'/private/files/{self.k.DISK_FOLDER}/clip.mp4?fid=file', get_full_path=lambda: path)
            verify = Mock(return_value=True)

            def send(private_path, filename):
                self.assertEqual(private_path, f'/files/{self.k.DISK_FOLDER}/clip.mp4')
                return send_file(path, self.frappe.request.environ, conditional=True, download_name=filename)

            sys.modules.update({
                'frappe.utils.password': Obj(encrypt=lambda _: 'opaque', decrypt=lambda _: DEVICE),
                'frappe.utils.verified_command': Obj(verify_request=verify, get_signed_params=lambda p: urlencode(p) + '&_signature=test'),
                'frappe.utils.response': Obj(send_private_file=send),
            })
            self.k.time = lambda: 1000
            detail = self.k.read('qc', DEVICE, 'A', 'common')
            self.assertEqual(detail.body, '<b>OK</b>')
            url = detail.files[0]['url']
            self.assertNotIn(DEVICE, url)
            self.assertNotIn('/private/', url)
            self.frappe.request = Request.from_values(path=url, headers={'Range': 'bytes=4-7'})
            with self.k.media() as response:
                response.direct_passthrough = False
                self.assertEqual(response.status_code, 206)
                self.assertEqual(response.data, b'ftyp')
                self.assertEqual(response.headers['Content-Disposition'], 'inline')
                self.assertIn('no-store', response.headers['Cache-Control'])
            self.frappe.request = Request.from_values(path=url, headers={'Range': 'bytes=800-'})
            with self.assertRaises(RequestedRangeNotSatisfiable):
                self.k.media()
            self.frappe.request = Request.from_values(path=url)
            verify.return_value = False
            with self.assertRaises(PermissionError):
                self.k.media()
            verify.return_value = True
            self.qc.side_effect = PermissionError
            with self.assertRaises(PermissionError):
                self.k.media()
            self.qc.side_effect = None
            self.k.time = lambda: 1300
            with self.assertRaises(PermissionError):
                self.k.media()

    @unittest.skipUnless(importlib.util.find_spec('nh3'), 'Frappe runtime dependency')
    def test_editor_images_use_signed_urls_and_external_images_are_removed(self):
        from urllib.parse import urlencode

        with tempfile.TemporaryDirectory() as root:
            self.frappe.get_site_path = lambda *args: str(Path(root, *args))
            folder = Path(root, 'private', 'files', self.k.DISK_FOLDER)
            folder.mkdir(parents=True)
            path = folder / 'photo.png'
            path.write_bytes(b'\x89PNG\r\n\x1a\n' + bytes(24))
            pdf = folder / 'spec.pdf'
            pdf.write_bytes(b'%PDF-1.7')
            docs = {
                'photo': Obj(is_private=1, is_folder=0, file_name='photo.png',
                    attached_to_doctype=self.k.ARTICLE, attached_to_name='common',
                    file_url=f'/private/files/{self.k.DISK_FOLDER}/photo.png',
                    unique_url=f'/private/files/{self.k.DISK_FOLDER}/photo.png?fid=photo', get_full_path=lambda: path),
                'spec': Obj(is_private=1, is_folder=0, file_name='spec.pdf',
                    attached_to_doctype=self.k.ARTICLE, attached_to_name='common',
                    file_url=f'/private/files/{self.k.DISK_FOLDER}/spec.pdf',
                    unique_url=f'/private/files/{self.k.DISK_FOLDER}/spec.pdf?fid=spec', get_full_path=lambda: pdf),
            }
            self.frappe.get_all.return_value = ['photo', 'spec']
            self.frappe.get_doc = lambda dt, name: docs[name]
            with patch.dict(sys.modules, {
                'frappe.utils.password': Obj(encrypt=lambda _: 'opaque'),
                'frappe.utils.verified_command': Obj(get_signed_params=lambda args: urlencode(args) + '&_signature=test'),
            }):
                self.db.execute('UPDATE `tabQC Knowledge Article` SET body=? WHERE name=?', (
                    f'<p><img src="/private/files/{self.k.DISK_FOLDER}/photo.png?fid=photo" alt="Work"><img src="https://evil.test/t.png">'
                    '<img src="/files/public.png" alt="public" title="src="><script>alert(1)</script></p>', 'common'))
                detail = self.k.read('qc', DEVICE, 'A', 'common')
            self.assertEqual(len(detail.files), 2)
            self.assertIn('alt="Work"', detail.body)
            self.assertIn(detail.files[0]['url'].replace('&', '&amp;'), detail.body)
            self.assertNotIn('/private/files/', detail.body)
            self.assertNotIn('evil.test', detail.body)
            self.assertNotIn('/files/public.png', detail.body)
            self.assertNotIn('title="src="', detail.body)
            self.assertEqual(detail.body.count('<img'), 1)
            self.assertNotIn('<script', detail.body)