# Factory Management cho Frappe

Đây là app Frappe dùng chung cho dữ liệu nhà máy, thiết bị, QC và UQQC. Phương thức cài đặt chính là lấy app từ [repo GitHub công khai](https://github.com/uzumaki2204/factory-management-frappe) bằng Bench, giống cách cài ERPNext. App này được cài vào Bench và site Frappe đã có sẵn; nó không tự cài hệ điều hành, Bench hoặc tạo site.

## Cài vào Bench đã có sẵn

Đảm bảo Bench đang chạy Frappe 16.53.0 trở lên trong nhánh v16, sau đó chạy dưới tài khoản sở hữu Bench:

```bash
cd ~/frappe-bench
bench get-app --branch version-16 factory_management https://github.com/uzumaki2204/factory-management-frappe.git
bench --site <ten-site> set-config server_script_enabled 1
bench --site <ten-site> install-app factory_management
bench --site <ten-site> migrate
bench --site <ten-site> execute factory_management.provision.ensure_qc_inspection_summary
bench build --app factory_management
bench restart
```

Tên app Frappe là `factory_management`; vì vậy lệnh `get-app` ghi rõ tên này trước URL repo. Repo công khai nên máy cài không cần SSH deploy key để tải mã nguồn. Khi muốn ghim đúng một bản phát hành, thay `version-16` bằng tag, ví dụ `v0.1.20`.

Trong Pilot, chọn repo `uzumaki2204/factory-management-frappe` và nhánh `version-16`. Giá trị `project.name` trong `pyproject.toml` phải là `factory_management` để Pilot tìm thấy `factory_management/hooks.py`. Nếu app đã có trên bench, dùng chức năng cập nhật app thay vì import lại.

Khi nâng cấp, tạo bản sao lưu trước, lấy mã mới từ `version-16`, rồi chạy migrate, build và restart. App tự chạy `after_install` và `after_migrate` để tạo schema, trang QC/UQQC và API UQQC. Lệnh `ensure_qc_inspection_summary` ở trên tạo Server Script QC còn lại. Server Scripts phải được bật trước khi cài app.

## Đồng bộ cấu hình DocType giữa các máy

Metadata DocType được quản lý bằng snapshot JSON trong `factory_management/doctype_metadata/`. Snapshot gồm fields, Naming, Settings, Permissions, Actions, Links, States, Custom Fields, Property Setters và các Role được tham chiếu; tab Connections của Frappe được tạo từ các Link/field này. Snapshot không chứa tài khoản người dùng hoặc phân công Role cho người dùng. Khi có snapshot, `bench migrate` áp dụng metadata đó cho các DocType do app quản lý. Bản ghi master, sự kiện và dữ liệu người dùng vẫn được giữ.

Để đưa cấu hình đang có trên máy nguồn vào app, trước hết cài bản app có hỗ trợ xuất metadata lên máy đó và chạy migrate. Lần nâng cấp đầu giữ nguyên metadata hiện tại của DocType đã tồn tại. Sau đó chạy:

```bash
bench --site <ten-site> execute factory_management.install.export_doctype_metadata
```

Lệnh tạo JSON trong `apps/factory_management/factory_management/doctype_metadata/`. Lấy các file này về repo, commit và phát hành app. Cài/nâng cấp bản phát hành đó trên máy đích rồi chạy `bench --site <ten-site> migrate` để áp dụng cấu hình nguồn. Các snapshot là nguồn chuẩn sau khi đã xuất; chỉnh sửa DocType trực tiếp trên máy đích cần được xuất về repo nếu muốn giữ qua lần nâng cấp tiếp theo.

Nếu không có snapshot cho một DocType, app giữ định nghĩa đang có trên site; với DocType mới, app tạo theo cấu hình mặc định trong mã nguồn.

Trên máy mới, cần cài Bench/Frappe và tạo site trước khi chạy các lệnh này. Các bộ cài native và Docker bên dưới vẫn có thể dùng như lựa chọn dựng môi trường hoặc triển khai stack Docker; chúng là bộ cài hạ tầng bổ sung, không phải cách cài app Bench thông thường.

## Bộ cài phụ trợ cho stack Frappe Docker hiện có

Tải `factory-management-frappe-docker-v0.1.20.tar.gz` cùng `SHA256SUMS-docker-v0.1.20` lên máy đang chạy Frappe Docker, kiểm tra checksum, giải nén rồi chạy:

```bash
sha256sum -c SHA256SUMS-docker-v0.1.20
tar -xzf factory-management-frappe-docker-v0.1.20.tar.gz
cd factory-management-frappe-docker-v0.1.20
sudo ./install-docker.sh
```

Bộ cài đọc Compose project và image đang chạy từ metadata Docker, rồi kiểm tra Frappe 16.53.0, kiến trúc `linux/amd64` và `PULL_POLICY=never` hoặc `missing`. Cả hai chính sách đều dùng image đã có trên máy; Compose chỉ kéo image với `missing` khi image chưa có trong cache. Trước khi triển khai, script yêu cầu xác nhận, sao lưu database cùng files của từng site, tạo image mới dựa trên image Frappe cục bộ và chỉ sửa `CUSTOM_TAG` trong `.env`. Sau đó nó tạo lại các dịch vụ backend, frontend, websocket, worker và scheduler; database cùng Redis không bị tạo lại. Script bật maintenance mode trong khi cài app, bật Server Scripts và chạy migrate. Các bản sao lưu và bản `.env` gốc được giữ trong thư mục `backups/factory-management-*` cạnh dự án Compose.

Không dùng gói Docker này cho máy chưa có stack Frappe Docker. Nếu máy có nhiều backend Compose, truyền tên container cần triển khai qua `FRAPPE_BACKEND_CONTAINER`. Gói không tự chạy trên máy Production khi được tạo; quản trị viên chủ động tải lên và chạy lệnh cài đặt.

## Bộ cài phụ trợ tạo Bench mới trên Ubuntu 24.04 trở lên

Bộ cài native tạo một Bench production mới, cài Frappe 16.53.0 và app Factory Management, rồi tạo site dùng địa chỉ IPv4 của máy làm tên site. Bộ cài không nhập dữ liệu khách hàng, sản phẩm, chuyền, thiết bị, lịch sử kiểm tra hoặc token.

Tải gói `factory-management-frappe-v0.1.20.tar.gz` cùng `SHA256SUMS-native-v0.1.20`, kiểm tra SHA-256, giải nén rồi chạy:

```bash
sha256sum -c SHA256SUMS-native-v0.1.20
tar -xzf factory-management-frappe-v0.1.20.tar.gz
cd factory-management-frappe-v0.1.20
sudo ./install.sh
```

Bộ cài hỗ trợ Ubuntu 24.04 trở lên, kiến trúc x86_64, và cần Internet để lấy các phụ thuộc hệ điều hành. Nó tạo user Linux `frappe`, Bench tại `/opt/frappe-bench`, MariaDB 11.8, Redis, Nginx và Supervisor. Gói wkhtmltopdf được chọn theo phiên bản Ubuntu và xác minh SHA-256 trước khi cài: bản upstream Jammy trên Ubuntu 24.04, bản Noble tương thích cho Ubuntu 24.10–25.10, và bản Resolute cho Ubuntu 26.04 trở lên. Các bản Noble/Resolute được ghim từ [release 2026-05-06 của newinnovations/wkhtml-packaging](https://github.com/newinnovations/wkhtml-packaging/releases/tag/2026-05-06). Nhập mật khẩu cho tài khoản MariaDB cục bộ khi được hỏi; `bench new-site` sẽ hỏi lại mật khẩu đó và mật khẩu Administrator. Không dùng một Bench hoặc MariaDB đã có dữ liệu: bộ cài từ chối nếu thư mục Bench đích đã tồn tại.

Mở `http://<IP-LAN>/` để truy cập. Nếu firewall của máy đang bật, quản trị viên cần cho phép TCP/80 từ mạng LAN. Repo hiện công khai; bộ cài này tải mã nguồn mà không cần SSH deploy key.

## Phát hành

Tăng phiên bản trong `pyproject.toml`, `factory_management/__init__.py` và `release-manifest.json` đồng thời. Sau đó chạy `./release.sh --publish`. Lệnh phát hành cùng commit thành tag `v<version>`, nhánh `main` và nhánh tương thích Frappe đã khai báo trong manifest (hiện là `version-16`) lên repo công khai `uzumaki2204/factory-management-frappe`. Máy cài chỉ cần quyền đọc repo; người phát hành vẫn cần quyền ghi GitHub.

Script cũng tạo hai archive phụ trợ từ cùng tag trong `dist/`: bộ cài native và bộ triển khai stack Docker. `SHA256SUMS` ghi cả hai checksum; các tệp `SHA256SUMS-native-<tag>` và `SHA256SUMS-docker-<tag>` dùng khi chuyển riêng từng archive. Luồng Bench qua Git là phương thức cài app được khuyến nghị.

Manifest ghi Frappe 16.53.0 làm phiên bản chuẩn kiểm tra theo revision `e8d41dd0061a32ee781caefe5d0b0d2bb7c15362` ([bản phát hành chính thức](https://github.com/frappe/frappe/releases/tag/v16.53.0)). Metadata Bench trong `pyproject.toml` khai báo app tương thích Frappe `>=16.53.0,<17.0.0`. Các phụ thuộc runtime theo [hướng dẫn cài Frappe](https://docs.frappe.io/framework/user/en/installation). Bench tải mã bằng `get-app`, cài app vào site bằng `install-app` và cập nhật schema bằng `migrate` theo [tài liệu Bench](https://docs.frappe.io/framework/user/en/bench/bench-commands).

## Nhập PO từ SPL

Từ bản `0.1.45`, trang Desk `/desk/factory-management/spl-po-import` trong module **Factory Management** cho System Manager kiểm tra kết nối, lấy workbook SPL, xem trước theo trang, chọn dòng và xác nhận nhập. Bản `0.1.46` thêm biểu tượng **Import SPL** trên màn hình Desktop của System Manager. Bản `0.1.47` sửa preview khi thiếu master: cảnh báo sẽ tạo mới Product, Product Color, ProductSize và Production Season hiển thị đúng, sau đó importer tạo master khi xác nhận nhập. Bản `0.1.48` cho bảng xem trước dùng hết chiều rộng Desk và hiển thị tiến độ cùng số PO/dòng đã nhập, PO lỗi ngay cạnh nút nhập khi tác vụ hoàn tất. Bản `0.1.49` chuẩn hóa đường dẫn snapshot để nút nhập chấp nhận bản xem trước được lưu ở dạng tương đối hoặc tuyệt đối. Có thể tải lên workbook `.xls` hoặc `.xlsx` riêng tư thay cho tải trực tiếp. Trang dùng các DocType **SPL Purchase Order**, **SPL Purchase Order Item**, **SPL Import Settings** và **SPL Import Run**; `bench migrate` tạo schema qua patch `add_spl_po_import` và đăng ký lịch.

Trong **SPL Import Settings**, chọn Customer, nhập tài khoản/mật khẩu SPL và chọn chứng chỉ PFX/P12 đã tải lên dạng **Private File** cùng mật khẩu chứng chỉ. URL mặc định là `https://spl.fastretailing.com`; chỉ HTTPS và host trong `spl_po_allowed_hosts` của site config được phép. Mặc định chỉ cho phép `spl.fastretailing.com`. Không lưu password hoặc token trong workbook, snapshot và lịch sử nhập. Các bộ lọc SPL mặc định tương ứng project .NET; có thể điều chỉnh trong Settings. Bản `0.1.50` thêm lựa chọn Answer Status và Document Status theo mã và tên; bản `0.1.51` sửa tải client selector trên Desk; bản `0.1.52` dàn phần cài đặt thành hai cột.

Preview có hiệu lực 15 phút và nằm trong `sites/<site>/private/files/spl_po/`. Nút nhập xác nhận đúng snapshot đã xem; mỗi PO/revision là một giao dịch và nhập lại sẽ cập nhật các dòng của PO đó. Chỉ chọn một PO nếu đã chọn đủ tất cả dòng của PO. Trong **SPL Import Settings**, chọn Answer Status và Document Status bằng danh sách checkbox hiển thị cả mã lẫn tên. Master thiếu được hiển thị trong preview và tự tạo khi nhập; Product tạo inactive như importer .NET. Kiểm tra bản ghi **SPL Import Run** để xem PO thất bại và xử lý dữ liệu trước khi nhập lại.

Desk gọi các method System Manager `factory_management.spl_po.api.test_connection`, `start_preview`, `get_run`, `get_preview_page` và `start_import` qua `/api/method/`. `start_preview` nhận tùy chọn `file_url` của Private File; `get_run` trả `run_name`, trạng thái và `snapshot_token` khi preview sẵn sàng; `get_preview_page` nhận `run_name`, `token`, `page`; `start_import` nhận `run_name`, `token`, `selected_rows="all"` và `excluded_rows` (JSON array). Các method tạo tác vụ chỉ nhận POST và đưa công việc vào queue `long`.

Lịch mặc định tắt. Khi bật, nhập các giờ địa phương dạng `08:00,13:00` trong **Schedule Times** và múi giờ IANA (mặc định `Asia/Ho_Chi_Minh`); Frappe scheduler kiểm tra mỗi phút và tự tải/nhập. Cần worker queue `long` hoạt động. Trước khi cập nhật Pilot, chạy `bench --site <site> backup --with-files`; sau cập nhật app, chạy migrate nếu Pilot chưa thực hiện, kiểm tra Settings, preview bằng workbook đã làm sạch rồi mới nhập dữ liệu thật.

Kiểm thử parser/gateway không cần site (cài thêm extra `.[test]` để tạo fixture `.xls`): `python -m unittest discover -s tests -p 'test_spl_po*.py' -v`. Kiểm thử upsert trên site thử: `bench --site <site-thu> run-tests --app factory_management --module factory_management.spl_po.test_spl_po_frappe`.

## Nhập đơn Trim từ workbook

Trong danh sách **Trim** của Frappe Desk, System Manager hoặc Trim Manager chọn **Import Trim**. Trang import nhận file `.xlsx` dạng `ExcelOut(Trim)` (tối đa 20 MB và 50.000 dòng), tải lên dưới dạng Private File, hiển thị preview 100 dòng mỗi trang và tổng số đơn/dòng theo trạng thái. Sau khi kiểm tra, chọn **Import All Orders** và theo dõi kết quả ở **Import History**.

Vai trò **Trim Manager** có thể tạo, xem, sửa, xóa đơn Trim và nhập Excel. Khi sửa đơn trong Desk, hệ thống tính lại Source Key từ Order No. và Revision No., đồng thời tính tổng số lượng từ các dòng chi tiết. Đơn trùng cặp mã bị từ chối. Nhập lại Excel cùng cặp mã sẽ ghi đè thông tin đơn và dòng chi tiết.

Một bản ghi Trim ứng với cặp `Order No.` và `Revision No.`; mỗi dòng Excel thành một Trim Item. Các cột nguyên liệu và nhà cung cấp nguyên liệu được giữ ở dòng chi tiết dù `Trim Description`, `Trim Item No.` và `Trim Supplier` để trống. `Document Status` giữ nguyên `New`, `Change` hoặc `Cancel`. Nhập lại cùng đơn/revision cập nhật bản ghi và thay thế các dòng chi tiết của đơn đó. Import xử lý từng đơn riêng và ghi các đơn lỗi vào Trim Import Run. `bench migrate` tạo DocType và trang Desk; worker queue `long` cần hoạt động để xử lý file.

## Generation dữ liệu sau khi làm mới QC

`GET /api/method/factory_management.api.data_epoch` trả trực tiếp `{generation, resetAtUtc}`. Trước lần làm mới, `generation` rỗng. Sau lần làm mới, các lệnh ghi/đăng ký/kiểm tra thiết bị QC và UQQC cần header `X-Factory-Data-Epoch` bằng generation hiện tại; request cũ bị từ chối. Client QC/UQQC đọc generation trước khi đồng bộ và xóa queue, cache cũ khi generation đổi. DocType `Factory Data Epoch` chỉ lưu generation của site. Luồng làm mới do MigrationFrappe chạy cục bộ bằng Bench trong Docker; không có API HTTP để xóa dữ liệu.

`GET /api/method/factory_management.api.bootstrap` trả danh mục QC cho thiết bị đã duyệt. Gửi `catalog_version` từ phản hồi trước để kiểm tra thay đổi. Nếu phiên bản khớp, API chỉ trả phiên bản, `unchanged` và đồng hồ máy chủ. Nếu phiên bản cũ hoặc bị bỏ trống, API trả danh mục đầy đủ. Client QC lưu danh mục và phiên bản để dùng offline. Client không gửi phiên bản vẫn nhận danh mục đầy đủ. Nếu client hỗ trợ `Accept-Encoding: gzip`, API nén phản hồi đầy đủ.

Lần làm mới lấy master, thiết bị và `QCInspections` từ SQL Server .NET, dựng lại danh mục lỗi UQQC từ QC và để trống sự kiện UQQC. Cần backup và kiểm tra xung đột Link với app khác trước khi chạy. Không thay đổi dữ liệu QCBrother trong SQL Server.

## Tài liệu QC theo mã hàng

Sau `bench --site <site> migrate`, cấp role **QC Content Manager** hoặc dùng **System Manager**. Mở **Quality Control > Tài liệu QC** (`QC Knowledge Article`). Chọn QC, UQQC hoặc cả hai, chọn nhiều mã hàng hoặc để trống cho bài chung. Số ưu tiên lớn hơn hiện trước.

Lưu nháp, đính kèm tệp **Private** ở thanh bên rồi chuyển sang **Đã xuất bản**. Dùng PDF, JPEG, PNG, GIF, WebP hoặc MP4 (khuyến nghị H.264/AAC), theo giới hạn dung lượng của site. Tệp đính kèm và ảnh trong bài viết được lưu riêng trong thư mục `Home/QC Knowledge` (`sites/<site>/private/files/qc_knowledge/`). Trên tablet, chọn mã hàng và nhấn **Tài liệu**. Cần kết nối mạng, trình duyệt hỗ trợ PDF nhúng và proxy chuyển tiếp HTTP Range.

`POST /api/method/factory_management.api.knowledge` và `POST /api/method/uqqc-knowledge` nhận `id` thiết bị, `product` (Product.name), `offset` hoặc `article`. Không cấp quyền Guest cho DocType. UUID thiết bị không phải bí mật: người biết UUID đang hoạt động có thể gọi API như thiết bị đó. URL xem tệp có chữ ký dùng được trong 5 phút, kiểm tra lại quyền mỗi lần truy cập. Không chia sẻ URL. Thu hồi quyền không xóa dữ liệu đã hiển thị trên thiết bị.

## UQQC

Từ bản `0.1.54`, các trường Link trong **UQQC Inspection Event** hiển thị **Defect Position** và **Defect** theo `code`, **Device** theo `device_name`. Metadata `title_field` và `show_title_field_in_link` áp dụng nhãn này cho form, danh sách và ô chọn Link. Patch `set_uqqc_link_titles` cập nhật site đã cài và xóa cache metadata khi migrate; khóa bản ghi và các liên kết dữ liệu được giữ nguyên.

### Báo cáo UQQC với dữ liệu lớn

Từ bản `0.1.95`, trang `/desk/uqqc/uqqc-report` đọc hai bảng nội bộ **UQQC Report Daily** và **UQQC Report Lifetime**. Bảng daily lưu nhóm ngày UTC+7, thiết bị, chuyền, sản phẩm, thị trường, màu và size. Bảng lifetime lưu nhóm thiết bị, chuyền và sản phẩm. Cả hai dùng bộ đếm BIGINT. Metadata dùng Int tương thích Frappe v16; migration giữ cột database ở dạng 64 bit. Tên hiển thị, công ty và QC vẫn được lấy từ master khi đọc. Các cột lũy kế luôn gồm toàn bộ lịch sử; không cắt theo ngày đang chọn.

Sau khi cập nhật mã, chạy migrate và build của app. Migration tạo index và đưa backfill vào queue `long`; cần worker `long` và scheduler đang chạy. Backfill xử lý tối đa 500 event mỗi giao dịch. Marker `uqqc_report_counted` và bộ đếm được ghi cùng giao dịch, nên chạy lại không cộng trùng. Trước khi chuyển trạng thái sang **Ready**, worker đối chiếu từng nhóm và tổng với dữ liệu gốc. Trang báo cáo hiển thị thông báo chuẩn bị dữ liệu cho đến khi bước này hoàn tất; chọn **Refresh** để tải lại.

```bash
pilot frappe --site SITE migrate
pilot -b BENCH build --apps factory_management --force
pilot frappe --site SITE set-config allow_tests true
pilot frappe --site SITE run-tests --app factory_management --module factory_management.uqqc.test_report_rollups
pilot frappe --site SITE set-config allow_tests false
```

Theo dõi bản ghi `UQQC Report State/current` trong database. Khi backfill lỗi, trạng thái là **Failed** và trường `error` giữ traceback. Sau khi xử lý nguyên nhân, System Manager có thể chạy `pilot frappe --site SITE execute factory_management.uqqc.report_schema.retry_backfill`. Khóa theo kết nối MariaDB tự nhả khi worker bị dừng. Scheduler có thể tạo tác vụ tiếp tục vào phút kế tiếp nếu job RQ cũ bị bỏ dở. Scheduler chỉ tiếp tục tác vụ **Building**, tránh lặp lại query đối chiếu khi dữ liệu đang lỗi. Không sửa bộ đếm hoặc marker bằng SQL. Các đường ghi của app qua Document hooks cập nhật bộ đếm ngay khi thêm, sửa hoặc xóa event. Các luồng reset dữ liệu có sẵn cũng xóa bộ đếm trong cùng giao dịch.

Báo cáo tải 100 dòng mỗi trang, hỗ trợ khoảng ngày dài tùy ý. Nút **Previous/Next** dùng cursor; số liệu trên thẻ và dòng tổng tính cho toàn bộ bộ lọc. Lũy kế cuối bảng chỉ cộng một lần cho mỗi nhóm QC/công ty/mã hàng. Dữ liệu trên các trang là dữ liệu hiện tại; chọn Refresh để thấy các nhóm được nhập bổ sung trước cursor. CSV sử dụng một query với snapshot nhất quán và đọc từng dòng qua unbuffered cursor.

Nút **Export CSV** tạo tác vụ queue `long`. File được lưu riêng và chỉ chủ tác vụ có quyền tải. Link tải xuất hiện khi tác vụ hoàn tất. File hoàn tất hoặc lỗi được dọn sau bảy ngày. Hai báo cáo Desk **UQQC Item Summary** và **UQQC Device Details** dùng cùng nguồn tổng hợp; mỗi lần hiển thị tối đa 500 dòng và thông báo mở trang UQQC Report để xem hoặc xuất đầy đủ.

Các API báo cáo yêu cầu quyền hiện có:

- `factory_management.uqqc.report_filters.run_report`: thêm `cursor`, `page_size` mặc định 100, tối đa 500. Phản hồi `{columns, result, next_cursor, metrics}`; client cũ phải chuyển sang đọc từng trang.
- `factory_management.uqqc.report_filters.get_filter_options`: bắt buộc `from_date/to_date`; nhận `field`, `filters`, `search`, `after`. Phản hồi `{options: [{value, label}], next_after}`, tối đa 100 lựa chọn mỗi trang. Không còn trả mọi tổ hợp chiều trong `rows`.
- `factory_management.uqqc.report_filters.resolve_filters`: giữ trường vừa sửa rồi loại các lựa chọn không còn tổ hợp phù hợp theo ngày và các lựa chọn đã giữ.
- `factory_management.uqqc.report_export.start_export` (POST): nhận cùng ngày/loại/bộ lọc, trả `{name, status}`. `get_export` (GET) nhận `name` và trả trạng thái, số dòng, `file_url` hoặc lỗi.

Trước khi triển khai production, chạy kiểm thử tích hợp trên site MariaDB đã migrate với dữ liệu đại diện vài triệu event. Đối chiếu raw/daily/lifetime, kiểm tra đồng bộ đồng thời với backfill, và đo `EXPLAIN`, thời gian trang đầu/trang sâu, bộ lọc và CSV. Request báo cáo không được đọc bảng `tabUQQC Inspection Event`. Query đối chiếu toàn bảng chỉ chạy trong worker backfill. Các kiểm thử SQL cục bộ dùng SQLite để xác nhận phép tính và cursor; chúng không thay cho đo tải MariaDB.

### Import sự kiện UQQC bằng mã

Data Import của **UQQC Inspection Event** chỉ nhận **Insert New Records**. Provider của app cho phép dùng ID bản ghi hoặc mã hiển thị ở các cột Link: Device theo `device_name`, Line theo `line_code`, Product theo `product_code`, Color theo `color_code`, Size theo `size_code` hoặc `size_label`, Market/Defect/Defect Position theo `code`. ID bản ghi Frappe trong cột **ID** phải để trống. Provider tự tạo `Local Event ID` ổn định khi ô trống, kể cả khi có nhiều dòng giống nhau; nhập nguyên file nếu dựa vào ID tự tạo. Nếu chia file, điền `Local Event ID` cố định và duy nhất trước khi chia. Nhập lại cùng dữ liệu không tạo bản ghi trùng.

`Occurred At` và `Synced At` không kèm múi giờ được hiểu là giờ Việt Nam rồi lưu UTC. Provider dùng giờ server cho `Synced At` trống, giữ giá trị hợp lệ có sẵn và chặn ngày ở tương lai hoặc trước `Occurred At`. Trước khi nhập file lịch sử, sửa các ngày `Synced At` bị Excel tự tăng, bổ sung mã danh mục còn thiếu và sửa Device/Line khác công ty. Preview sẽ báo mã và dòng lỗi, đồng thời chặn cả lần nhập trước khi ghi dữ liệu. Product đã ngừng hoạt động, tổ hợp Product Variant cũ không tồn tại và `Quantity > 1` vẫn được nhận để giữ lịch sử. Nên thử trước bằng file nhỏ, đối chiếu InspectionSummary rồi mới nhập toàn bộ; sao lưu site trước lần nhập thật.

Từ bản **0.1.85**, Pilot cần cập nhật app từ nhánh `version-16` và chạy migrate. Patch `set_factory_device_script_naming` áp dụng Naming Rule **By script** và bắt buộc **Device Name** cho site đã cài. Sau cập nhật, tải lại Desk để nhận metadata mới; không cần Client Script ẩn Name.

Từ bản **0.1.86**, form Factory Device lọc Factory theo Company và Line theo Factory. Chưa chọn cấp trên thì danh sách cấp dưới trống; đổi Company sẽ xóa Factory/Line đang chọn, đổi Factory sẽ xóa Line. Cập nhật app qua Pilot và tải lại Desk để nhận bộ lọc.

### ID Factory Device

Factory Device dùng khóa chính Frappe `name` với giá trị UUID. Hook `before_naming` chuẩn bị UUID và kiểm tra ID được cung cấp; hook `autoname` gán UUID theo quy tắc `By script`, giữ kiểu cột khóa chính hiện có. Form không yêu cầu nhập Name; Device Name là bắt buộc. Khi nâng cấp, migration kiểm tra mọi `device_id` cũ bằng `name`, giữ nguyên ID hiện có và Link từ QC/UQQC, rồi xóa `device_id`, `device_uid` và DocType `Factory Device Client`. Thiết bị không còn token; API tablet dùng tham số `id`, vẫn nhận tạm `device_id`/`deviceId` và trả alias `device_id` cho client cũ. Trước khi chạy migration trên site có dữ liệu, sao lưu database cùng public/private files bằng `bench --site <site> backup --with-files`, sau đó chạy `bench --site <site> migrate` và kiểm tra lại các liên kết thiết bị. Nếu hai ID cũ không khớp, migration dừng trước khi xóa cột.

UQQC dùng stylesheet mặc định `desk.bundle.css` và các thành phần chuẩn của Frappe Desk, không có CSS tùy biến riêng. Với trang đã tồn tại, chạy `bench --site <site> execute factory_management.uqqc.web_page.apply_desk_style` để áp dụng lại bố cục mặc định và xóa CSS của Web Page; lệnh này thay thế HTML hiện tại của riêng trang UQQC.

Trang tablet nằm tại `/uqqc`, có shortcut **UQQC** trong Desk. Module **UQQC**, package `factory_management.uqqc`, DocType **UQQC Inspection Event** và toàn bộ tài nguyên `/assets/factory_management/uqqc/` được đặt riêng. QC và UQQC dùng chung **Factory Device** trong module **Factory Management**. ID bản ghi Frappe (`name`) là định danh duy nhất; hai trang kiểm tra ID, trạng thái Approved và Active. UQQC còn yêu cầu thiết bị được gán Công ty. Migration xóa **Factory Device Client** và token cũ. Chỉ **System Manager** được sửa Web Page UQQC và quản lý thiết bị.

Danh mục lỗi QC dùng hai DocType **QC Defect** và **QC Defect Position**. Mỗi DocType lưu cả bản ghi nhóm và bản ghi lỗi/vị trí, phân biệt bằng `record_type` và liên kết nhóm tự tham chiếu. UQQC dùng hai DocType độc lập tương ứng mang tiền tố **UQQC**. Migration chuyển các nhóm cũ sang DocType gộp, giữ nguyên tên bản ghi được liên kết trong sự kiện, mục yêu thích và ánh xạ dữ liệu, rồi xóa DocType nhóm cũ. Dữ liệu QC và UQQC tiếp tục được quản lý độc lập; API tablet giữ nguyên URL và payload. Import `QCDefect*` từ .NET chỉ cập nhật QC. **System Manager** và người có role **UQQC Catalog Manager** được quản lý danh mục UQQC trong Desk.

Chạy `bench --site <site> migrate` khi cài/nâng cấp app; patch `separate_uqqc_defects` sao chép danh mục và chuyển Link của sự kiện UQQC. Lệnh `bench --site <site> execute factory_management.uqqc.provision.ensure` chỉ tạo schema, Web Page, Server Scripts và hợp đồng còn thiếu; không chạy patch sao chép dữ liệu. Site cần bật Server Scripts như API QC hiện tại. Provision không ghi đè nội dung đã sửa trong Desk.

| Phương thức | API Method | Chức năng |
| --- | --- | --- |
| GET | `/api/method/uqqc-bootstrap` | Master data dùng chung, danh mục lỗi UQQC và đồng hồ site; nhận `id` và tùy chọn `catalogVersion` trong query |
| POST | `/api/method/uqqc-device-register` | Kiểm tra ID thiết bị đã có |
| POST | `/api/method/uqqc-device-check` | Kiểm tra trạng thái thiết bị |
| POST | `/api/method/uqqc-inspections-sync` | Gửi `events`, `passEvents`, `reworkEvents`; tối đa 500 sự kiện |
| POST | `/api/method/uqqc-inspections-snapshot` | Tổng hợp một lựa chọn trong ngày |
| POST | `/api/method/uqqc-inspections-detail-snapshot` | Toàn bộ lựa chọn của thiết bị trong ngày |
| POST | `/api/method/uqqc-knowledge` | Danh sách hoặc chi tiết tài liệu QC theo mã hàng |

Lần gọi bootstrap đầu trả toàn bộ danh mục và `catalogVersion`. Client gửi lại phiên bản này khi làm mới định kỳ; nếu danh mục không đổi, API chỉ trả `catalogVersion`, `unchanged: true` và thời gian máy chủ. Client giữ danh mục cũ và vẫn cập nhật ngày báo cáo khi qua ngày mới. Nếu danh mục thay đổi, API trả toàn bộ dữ liệu như trước. Với request hỗ trợ `Accept-Encoding: gzip`, phản hồi bootstrap đầy đủ được nén gzip ở HTTP boundary; phản hồi nhỏ giữ dạng JSON thông thường. Patch `refresh_uqqc_bootstrap_contract` cập nhật tham số tài liệu của operation hiện có khi migrate.

Các POST nhận JSON có `id`; snapshot cần thêm `lineId`, `productId`, `colorId`, `sizeId`, `marketId`. Phản hồi thành công trả trực tiếp đối tượng JSON. `defectId` và `defectPositionId` trong API đồng bộ phải thuộc danh mục UQQC đang hoạt động. Giai đoạn tương thích còn nhận `deviceId` và `device_id`; phản hồi có alias `device_id`. Server Scripts gọi các dịch vụ kiểm tra dữ liệu trong package UQQC.

Tablet gửi `id` của Factory Device, không gửi token. Thiết bị phải được duyệt, đang hoạt động và gán công ty. Người biết ID của một thiết bị đủ điều kiện có thể gọi API tablet QC/UQQC tương ứng; ID không phải bí mật.

Trong **API Management**, chọn Service **UQQC API**. Tắt Endpoint hoặc Service sẽ chặn mọi cách gọi API tương ứng. Các endpoint tablet dùng điều kiện trạng thái thiết bị, không dùng Allowed Roles.

Resource ngôn ngữ dùng chung frontend/backend là `factory_management/public/uqqc/i18n.json` (Việt/Anh). Trang mặc định tiếng Việt; mở `/uqqc?lang=en` để dùng tiếng Anh. Dữ liệu thời gian lưu UTC, ngày tổng hợp theo múi giờ Frappe site. Hai lỗi trên cùng một `defectPieceId` tính là hai lỗi nhưng một sản phẩm lỗi. Gửi lại cùng mã sự kiện được xác nhận mà không ghi thêm; dùng lại mã với nội dung khác bị từ chối và giữ hàng đợi trên tablet.

Khi MariaDB báo deadlock hoặc xung đột snapshot giữa các yêu cầu đồng thời, API sync trả HTTP 409 với `exc_type=UQQCSyncRetryError`; Frappe rollback toàn bộ yêu cầu. Tablet giữ nguyên hàng đợi và tự thử lại, không coi đây là mất kết nối. API consumer khác cần gửi lại cùng mã sự kiện sau khi yêu cầu đang chạy hoàn tất.

Chạy kiểm tra JavaScript bằng `node --test tests/uqqc-client.test.js` từ thư mục app. Kiểm tra tích hợp Server Scripts bằng `bench --site <site> execute factory_management.uqqc.verification.run`; dữ liệu thử và thay đổi phân quyền được rollback trong `finally`. Nên chạy khi site không đang thay đổi master data. HTTPS cần thiết để trình duyệt cho phép camera và mở lại PWA khi mất mạng; địa chỉ HTTP nội bộ vẫn dùng nhập mã thiết bị và hàng đợi khi trang đang mở.

## Làm gọn sự kiện QC/UQQC trên site đã có dữ liệu

Bản này giữ `Local Event ID` cho đồng bộ offline. QC bỏ `Event Key`, `Entity Type`, `Entity ID` và `Payload`; UQQC bỏ `Fingerprint`, `Event UID` và cột lưu `Server Date Key`. API UQQC vẫn trả `serverDateKey` tính theo múi giờ site. Trước khi chạy lệnh dưới đây, sao lưu **database và public/private files** của từng site, bật maintenance và cập nhật app trên site đó. Lệnh xóa toàn bộ bản ghi trong hai DocType sự kiện, đổi data epoch để hàng đợi tablet cũ không gửi lại, và chỉ xóa bảy cột được nêu. Các danh mục và thiết bị không bị xóa. Lệnh được gọi thủ công để nâng cấp app trên site khác không tự xóa lịch sử.

```bash
bench --site <site> migrate
bench --site <site> execute factory_management.patches.retire_inspection_event_fields.execute
bench --site <site> clear-cache
```

Sau đó kiểm tra hai bảng sự kiện trống và mở QC/UQQC trên tablet để đăng ký lại generation. Nếu bước thực thi lỗi, giữ maintenance và khôi phục bản backup trước khi mở site.

## Chuyền trong KTG Master Data

`Production Line`, `Line Group` và `Line Group Assignment` thuộc module **KTG Master Data**. Bản ghi **Production Line** mới dùng `hash` làm tên bản ghi (`name`) và hiển thị `line_code` qua `title_field`; các bản ghi hiện có giữ nguyên tên để bảo toàn Link tham chiếu. `line_code` bắt buộc có giá trị và không được trùng trong cùng `Company` (không phân biệt hoa thường), nhưng được phép trùng giữa các `Company` khác nhau. Bản ghi **Line Group** mới dùng `group_code` làm tên; các tên bản ghi hiện có được giữ để bảo toàn Link.

DocType `Size` được đổi thành **ProductSize**, thuộc **KTG Master Data** và dùng `size_label` làm tên cho bản ghi mới. Migration Frappe đổi tên DocType/bảng và cập nhật các trường Link, nhưng giữ nguyên tên các bản ghi size hiện có để bảo toàn dữ liệu tham chiếu. Nhãn size cần có giá trị, không trùng và không vượt quá 140 ký tự.

`Factory`, `Product Color` và `Production Season` cũng thuộc **KTG Master Data**, lần lượt dùng `factory_code`, `color_code` và `season_code` để đặt tên bản ghi mới. **QC Defect** vẫn thuộc **Quality Control** và dùng `code`. Thay đổi quy tắc không đổi tên các bản ghi hiện có để giữ nguyên Link; mã dùng để tạo tên mới cần duy nhất trong DocType.

`Product Variant` dùng trường `product_color` (nhãn **Product Color**) Link tới danh mục `Product Color`. Khi nâng cấp, app chuyển giá trị `qc_color` và các giá trị `color` khớp chính xác tên bản ghi `Product Color` sang trường mới, sau đó gỡ hai trường cũ. Migrate dừng trước khi gỡ trường nếu có mã màu không khớp hoặc các giá trị mâu thuẫn. Tích hợp dùng trực tiếp Frappe Resource API cần đổi fieldname `qc_color` thành `product_color`; payload QC/UQQC tiếp tục dùng `colorId`, `color_id` và `colors`.

## Tài liệu API

Từ màn hình `/desk`, chọn **QC** để mở trang QC trong tab mới hoặc **API Docs** để mở tài liệu và quản lý API trong Desk. Biểu tượng API Docs chỉ hiển thị cho System Manager.

- Trong Desk, mở module **API Management** → **API Documentation**.
- **API Documentation Service** quản lý từng dịch vụ, phiên bản, URL máy chủ và URL OpenAPI có sẵn.
- **API Documentation Endpoint** quản lý đường dẫn, phương thức, tham số, schema phản hồi và bảng **Allowed Roles** của từng API báo cáo QC.
- Catalog QC mô tả `/api/method/qc-inspection-summary`, `/api/method/factory_management.api.report_summary` và `/api/method/factory_management.api.report_detail`. Swagger UI cho phép xem schema, role được phép, gọi thử API và tải tệp OpenAPI JSON.
- Trang tài liệu và API xuất hợp đồng chỉ dành cho vai trò **System Manager**. Chỉnh sửa hợp đồng cập nhật tài liệu; mã xử lý của API được sửa tại Server Script hoặc mã app tương ứng.

Khi **Base URL** của service để trống, OpenAPI dùng đường dẫn gốc `/`. Swagger UI gọi API theo origin của trang đang mở, nên trang HTTPS gọi HTTPS và trang HTTP gọi HTTP. Nếu Base URL được đặt cùng host nhưng khác giao thức, Swagger cũng dùng giao thức của trang hiện tại. Chuyển hướng HTTP sang HTTPS tại proxy/CDN được cấu hình riêng ngoài app Frappe.

Để cấp quyền đọc báo cáo, mở **User → Roles** và gán `QC Report Reader` cho User cần gọi API. Sau đó mở **API Management → API Documentation Endpoint → Allowed Roles** để chọn role được phép ở từng API. Các API báo cáo nhận `QC Report Reader` khi được tạo lần đầu; thay đổi trong Desk được giữ lại sau các lần nâng cấp tiếp theo. Một User có nhiều role chỉ cần khớp một role được phép; System Manager và Administrator cũng phải có role khớp. API key và API secret dùng quyền của User sở hữu chúng. Các API tablet dùng `id` của Factory Device.

### Báo cáo InspectionSummary và InspectionAggregate từ UQQC

Từ bản `0.1.53`, service **QC API** có hai GET method. Từ `0.1.56`, các API QC/UQQC trả dữ liệu thành công trực tiếp: báo cáo trả mảng `[...]`, API tablet trả đối tượng `{...}`, không bọc trong `message`. Lỗi giữ cấu trúc và HTTP status của Frappe. Client QC/UQQC đọc được cả hai cấu trúc trong thời gian nâng cấp; các client bên ngoài cần bỏ truy cập `.message`. RPC quản trị tài liệu và API hệ thống Frappe giữ hợp đồng riêng. Patch `unwrap_qc_api_responses` cập nhật schema/example của các operation hiện có và nâng service mặc định lên `2.0.0`, giữ các chỉnh sửa khác trong Desk. Tải lại trang tablet sau khi nâng cấp để nhận client mới; phiên bản asset và service worker cũng được tăng.

- `/api/method/factory_management.qcbrother_reports.inspection_summary`: query bắt buộc `occurredOnFrom`, `occurredOnTo`, tối đa 7 ngày tính cả hai đầu; filter tùy chọn `companyId`, `companyCode`, `qc`, `sampleCode`, `eventNo`.
- `/api/method/factory_management.qcbrother_reports.inspection_aggregate`: cùng query ngày và filter công ty/QC/mã hàng, tối đa 31 ngày; không nhận filter `eventNo`.

`InspectionSummary` đọc `UQQC Inspection Event` và master data trong Frappe. Defect có `eventNo` rỗng; pass và rework có `PASS` và `REWORK`. Sự kiện được gộp theo ngày local và các chiều của DTO, cộng `quantity`. `deviceNo` lấy từ `Factory Device.device_name`; `deviceQc` là mã `QC1` hoặc `QC2` xuất hiện đầu tiên trong tên đó. `poNumbers` tra `SPL Purchase Order Item` theo mã hàng, thị trường của PO, màu và size; với mỗi số PO chỉ dùng revision mới nhất nếu trạng thái chứng từ và trạng thái PO hợp lệ. Filter `companyId` vẫn nhận UUID .NET: chỉ khi filter này được truyền, API dùng SQL Server để tìm mã công ty tương ứng rồi lọc sự kiện Frappe. Các filter khác và truy vấn Power Query hiện tại giữ nguyên.

`InspectionAggregate` đọc `UQQC Inspection Event` và master data trong Frappe; không kết nối SQL Server. Số lượng lỗi, PASS và REWORK được gộp theo ngày local, serial và biến thể. Total lịch sử tính từ toàn bộ sự kiện UQQC theo QC + công ty + mã hàng, bỏ qua ngày, thị trường, màu, size và serial. `plannedQuantity` đọc `SPL Purchase Order Item` theo mã hàng, thị trường, màu và size, chỉ dùng revision PO mới nhất có trạng thái chứng từ `New` hoặc `Change`. UUID `companyId` của .NET không có ánh xạ trong Frappe nên Aggregate trả HTTP 400 nếu filter này được truyền; dùng `companyCode` để lọc.

Cấu hình riêng cho site bằng khóa `qcbrother_sqlserver` trong `site_config.json` (không commit tệp này). Dùng thông tin kết nối thực tế thay cho các placeholder sau:

```json
{
  "qcbrother_sqlserver": {
    "host": "<sql-server-host>",
    "port": 1433,
    "database": "<database>",
    "user": "<sql-login>",
    "password": "<sql-password>",
    "time_zone": "Asia/Ho_Chi_Minh",
    "connect_timeout": 10,
    "query_timeout": 60,
    "trust_server_certificate": false
  }
}
```

`time_zone` phải khớp timezone local của báo cáo; mặc định dùng System Settings của site. Sự kiện UQQC lưu UTC; `occurredOn` trả đầu ngày ISO 8601 kèm UTC offset ở cả hai API. Cấu hình SQL Server phía trên chỉ còn dùng khi Summary nhận filter `companyId`. Kết nối SQL luôn mã hóa; chỉ bật `trust_server_certificate` khi cấu hình nguồn dùng chứng chỉ nội bộ được tin cậy theo chính sách triển khai. Runtime cần dependency `mssql-python` và các thư viện Linux `libltdl7`, `libkrb5-3`, `libgssapi-krb5-2` cho filter Summary đó.

Chạy migrate để seed hai endpoint còn thiếu vào API Documentation. Các patch `refresh_uqqc_summary_contract` và `refresh_uqqc_aggregate_contract` cập nhật ví dụ và mô tả lỗi nguồn của các operation hiện có nếu chúng chưa được chỉnh trong Desk; không thay đổi metadata DocType. Lỗi query/ngày trả HTTP 400, thiếu quyền trả 403, lỗi nguồn dữ liệu trả 503 mà không trả thông tin kết nối.

Kiểm tra logic độc lập bằng `python -m unittest discover -s tests -p test_qcbrother_reports.py` và `python -m unittest discover -s tests -p test_uqqc_summary_source.py`. Sau khi nâng cấp site, đối chiếu cả hai API với UQQC Inspection Event và kiểm tra `QCBrother_Raw` có defect, PASS, REWORK; Aggregate phải có số liệu theo ngày, total lịch sử và plannedQuantity từ SPL PO.

Sau khi cài app, chạy `bench --site <site> migrate`. API `qc-inspection-summary` là Server Script; để tạo nó trên site mới, bật `server_script_enabled` và chạy `bench --site <site> execute factory_management.provision.ensure_qc_inspection_summary`.

## Trang QC trong Desk

Sau khi migrate, vào **Website → Web Page**, mở bản ghi **QC** (route `/qc`) để sửa HTML và CSS. Trang được tạo một lần; các lần migrate tiếp theo không ghi đè thay đổi trong Desk. Chỉ **System Manager** được sửa bản ghi QC. Trang `/qc` vẫn mở được cho tablet chưa đăng nhập; đăng ký thiết bị và dữ liệu QC tiếp tục dùng API của app.

Khi phân phối QC cho site khác, xuất bản Web Page đã duyệt từ Desk rồi nhập trên site đích. Nếu site đích chưa có Web Page route `qc`, lần migrate đầu sẽ tạo bản mặc định đi kèm app. JavaScript QC, manifest và service worker vẫn được phát hành cùng mã app. Địa chỉ HTTP trong mạng nội bộ không cho service worker hoạt động trên phần lớn trình duyệt; dùng HTTPS nếu cần mở lại trang khi mất mạng.

Khi thêm microservice khác, có thể nhập URL OpenAPI của dịch vụ vào bản ghi Service. Trình duyệt cần được phép đọc URL đó qua CORS nếu nó nằm ở miền khác Frappe.
