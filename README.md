# Factory Management cho Frappe

## Flow Agent

App đăng ký Agent site-managed **Trợ lý Kim Thành Group** khi Frappe Flow đã cài. Agent tạo mới mặc định tắt, không public và dùng vai trò `System Manager`. Khi migration lại, app đồng bộ mô tả, hướng dẫn từ `factory_management/flow_agent/instructions.md` và giữ nguyên trạng thái bật/tắt cũng như các tool đọc mà quản trị viên đã gắn thêm.

Các tool chỉ đọc của app (`factory_context`, `factory_search`, `factory_get_record`, `factory_list_doctypes`) kiểm tra quyền Frappe hiện hành và trả kèm đường dẫn bản ghi `/desk/...`. Nếu `quality_control` hoặc `uqqc` đã cài, Agent tự gắn các Flow Tool báo cáo tương ứng khi chúng đã được đăng ký: `quality_control/read_qc_report`, `uqqc/read_uqqc_report` và `uqqc/find_uqqc_report_filters`. Các tool tùy chọn này không tạo dependency giữa app và không làm migrate thất bại nếu app báo cáo chưa cài. Chúng dùng quyền của User đang chat.

Sau migration, quản trị viên có thể kiểm tra cấu hình bằng:

```text
pilot frappe --site SITE execute factory_management.flow_agent.setup.verify
```

Bật Agent trong Desk sau khi kiểm tra tool và quyền. Không thêm Knowledge Base hoặc Skill dùng chung nếu chưa rà soát dữ liệu được chia sẻ.

`factory_management` quản lý KTG Master Data, Factory Device, Data Epoch, API Management và Trim. Ba app nghiệp vụ dùng chung site và database.

| Repo trong `uzumaki2204` | App | Phiên bản sau tách | Cài trước |
|---|---|---|---|
| `factory-management-frappe` | `factory_management` | `0.1.102` | Frappe `>=16.53.0,<17` |
| `quality-control-frappe` | `quality_control` | `0.1.0` | `factory_management` |
| `spl-frappe` | `spl` | `0.1.0` | `factory_management` |
| `uqqc-frappe` | `uqqc` | `0.1.0` | `factory_management`, `spl` |

## Cài site mới bằng Pilot

1. Dùng Python 3.14 và MariaDB. Chọn repo và nhánh `version-16` sau khi phát hành.
2. Cài `factory_management` trước. Cài các app cần dùng theo bảng trên. Không dùng nhánh `transition` cho site mới.
3. Trước khi cài QC hoặc UQQC, bật Server Scripts trên site được quản lý riêng.
4. Chạy `pilot frappe --site SITE migrate` nếu Pilot chưa chạy. Build assets và khởi động lại các dịch vụ.
5. Kiểm tra Desk, quyền người dùng và worker `long`. Sau lần tách đầu tiên, cập nhật riêng từng app theo giới hạn phiên bản đã khai báo.

## Nâng cấp site đang dùng bản gộp

**Chỉ thử trên bản sao staging trước. Không gỡ app, không xóa Module Def, không chạy reset dữ liệu.**
Thay `SITE` bằng tên site thật. Kiểm tra tất cả site dùng chung bench trước khi đổi mã.

1. Sao lưu DB, public/private files, cấu hình site, khóa mã hóa và phiên bản code. Thử khôi phục.
2. Lưu số bản ghi, ID thiết bị, Data Epoch, quyền, nội dung Web Page và Server Script. Xuất metadata nếu đã chỉnh trực tiếp trên site.
3. Cập nhật Core nhánh `transition` (`0.1.100`). Chạy migrate để hoàn tất 42 patch cũ. Không bỏ qua patch lỗi.
4. Vẫn dùng Core `0.1.100`, cài nhánh `transition` (`0.0.1`) lần lượt cho `quality_control`, `spl`, `uqqc`. Các bản này chỉ đăng ký app.
5. Bật maintenance. Dừng lịch chạy, chờ các job cũ hoàn tất rồi dừng worker. Giữ DB và Redis hoạt động.
6. Chuẩn bị đủ bốn bản sau tách trong bảng trước khi chạy migrate. Không để Pilot tự migrate giữa các lần đổi mã. Nếu Pilot không hỗ trợ, dùng bench staging riêng đã có đủ mã và khôi phục bản sao site từ bước 4.
7. Chạy `pilot frappe --site SITE migrate` hai lần. Build lại assets cho cả bốn app. Khởi động lại worker và web.
8. Đối chiếu số liệu, liên kết, quyền và bản ghi `UQQC Report State/current`. Kiểm tra mỗi lịch SPL, backfill và cleanup chỉ đăng ký một lần.
9. Thử `/qc`, `/uqqc`, đồng bộ offline, import SPL, Trim và các API cũ. Đối chiếu `poNumbers`, `plannedQuantity`, daily và lifetime với bản gộp.
10. Chỉ mở lại site và lịch chạy khi mọi kiểm tra đạt. Nếu lỗi, giữ maintenance và khôi phục cùng bộ code, DB, files và cấu hình đã sao lưu.

`factory_dashboard` sau tách cần `quality_control`. Cutting Machine tiếp tục dùng đường dẫn import SQL cũ. Không dùng bộ cài Docker chỉ chứa Core để nâng cấp site bản gộp.

## Đồng bộ cấu hình DocType giữa các máy

Metadata DocType được quản lý bằng snapshot JSON trong `factory_management/doctype_metadata/`. Snapshot gồm fields, Naming, Settings, Permissions, Actions, Links, States, Custom Fields, Property Setters và các Role được tham chiếu; tab Connections của Frappe được tạo từ các Link/field này. Snapshot không chứa tài khoản người dùng hoặc phân công Role cho người dùng. Khi có snapshot, `bench migrate` áp dụng metadata đó cho các DocType do app quản lý. Bản ghi master, sự kiện và dữ liệu người dùng vẫn được giữ.

Để đưa cấu hình đang có trên máy nguồn vào app, trước hết cài bản app có hỗ trợ xuất metadata lên máy đó và chạy migrate. Lần nâng cấp đầu giữ nguyên metadata hiện tại của DocType đã tồn tại. Sau đó chạy:

```bash
pilot frappe --site SITE execute factory_management.install.export_doctype_metadata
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

## Nhập đơn Trim từ workbook

Trong danh sách **Trim** của Frappe Desk, System Manager hoặc Trim Manager chọn **Import Trim**. Trang import nhận file `.xlsx` dạng `ExcelOut(Trim)` (tối đa 20 MB và 50.000 dòng), tải lên dưới dạng Private File, hiển thị preview 100 dòng mỗi trang và tổng số đơn/dòng theo trạng thái. Sau khi kiểm tra, chọn **Import All Orders** và theo dõi kết quả ở **Import History**.

Vai trò **Trim Manager** có thể tạo, xem, sửa, xóa đơn Trim và nhập Excel. Khi sửa đơn trong Desk, hệ thống tính lại Source Key từ Order No. và Revision No., đồng thời tính tổng số lượng từ các dòng chi tiết. Đơn trùng cặp mã bị từ chối. Nhập lại Excel cùng cặp mã sẽ ghi đè thông tin đơn và dòng chi tiết.

Một bản ghi Trim ứng với cặp `Order No.` và `Revision No.`; mỗi dòng Excel thành một Trim Item. Các cột nguyên liệu và nhà cung cấp nguyên liệu được giữ ở dòng chi tiết dù `Trim Description`, `Trim Item No.` và `Trim Supplier` để trống. `Document Status` giữ nguyên `New`, `Change` hoặc `Cancel`. Nhập lại cùng đơn/revision cập nhật bản ghi và thay thế các dòng chi tiết của đơn đó. Import xử lý từng đơn riêng và ghi các đơn lỗi vào Trim Import Run. `bench migrate` tạo DocType và trang Desk; worker queue `long` cần hoạt động để xử lý file.

## Generation dữ liệu sau khi làm mới QC

`GET /api/method/factory_management.api.data_epoch` trả trực tiếp `{generation, resetAtUtc}`. Trước lần làm mới, `generation` rỗng. Sau lần làm mới, các lệnh ghi/đăng ký/kiểm tra thiết bị QC và UQQC cần header `X-Factory-Data-Epoch` bằng generation hiện tại; request cũ bị từ chối. Client QC/UQQC đọc generation trước khi đồng bộ và xóa queue, cache cũ khi generation đổi. DocType `Factory Data Epoch` chỉ lưu generation của site. Luồng làm mới do MigrationFrappe chạy cục bộ bằng Bench trong Docker; không có API HTTP để xóa dữ liệu.

## Tài liệu QC theo mã hàng

Sau `bench --site <site> migrate`, cấp role **QC Content Manager** hoặc dùng **System Manager**. Mở **Quality Control** hoặc **UQQC > Tài liệu QC** (`QC Knowledge Article`). Chọn QC, UQQC hoặc cả hai, chọn nhiều mã hàng hoặc để trống cho bài chung. Số ưu tiên lớn hơn hiện trước.

Lưu nháp, đính kèm tệp **Private** ở thanh bên rồi chuyển sang **Đã xuất bản**. Dùng PDF, JPEG, PNG, GIF, WebP hoặc MP4 (khuyến nghị H.264/AAC), theo giới hạn dung lượng của site. Tệp đính kèm và ảnh trong bài viết được lưu riêng trong thư mục `Home/QC Knowledge` (`sites/<site>/private/files/qc_knowledge/`). Trên tablet, chọn mã hàng và nhấn **Tài liệu**. Cần kết nối mạng, trình duyệt hỗ trợ PDF nhúng và proxy chuyển tiếp HTTP Range.

`POST /api/method/factory_management.api.knowledge` (chuyển tiếp tới `quality_control.api.knowledge`) và `POST /api/method/uqqc-knowledge` nhận `id` thiết bị, `product` (Product.name), `offset` hoặc `article`. Không cấp quyền Guest cho DocType. UUID thiết bị không phải bí mật: người biết UUID đang hoạt động có thể gọi API như thiết bị đó. URL xem tệp có chữ ký (`/api/method/factory_management.qc_knowledge.media`) dùng được trong 5 phút, kiểm tra lại quyền mỗi lần truy cập. Không chia sẻ URL. Thu hồi quyền không xóa dữ liệu đã hiển thị trên thiết bị.

Từ bản **0.1.85**, Pilot cần cập nhật app từ nhánh `version-16` và chạy migrate. Patch `set_factory_device_script_naming` áp dụng Naming Rule **By script** và bắt buộc **Device Name** cho site đã cài. Sau cập nhật, tải lại Desk để nhận metadata mới; không cần Client Script ẩn Name.

Từ bản **0.1.86**, form Factory Device lọc Factory theo Company và Line theo Factory. Chưa chọn cấp trên thì danh sách cấp dưới trống; đổi Company sẽ xóa Factory/Line đang chọn, đổi Factory sẽ xóa Line. Cập nhật app qua Pilot và tải lại Desk để nhận bộ lọc.

### ID Factory Device

Factory Device dùng khóa chính Frappe `name` với giá trị UUID. Hook `before_naming` chuẩn bị UUID và kiểm tra ID được cung cấp; hook `autoname` gán UUID theo quy tắc `By script`, giữ kiểu cột khóa chính hiện có. Form không yêu cầu nhập Name; Device Name là bắt buộc. Khi nâng cấp, migration kiểm tra mọi `device_id` cũ bằng `name`, giữ nguyên ID hiện có và Link từ QC/UQQC, rồi xóa `device_id`, `device_uid` và DocType `Factory Device Client`. Thiết bị không còn token; API tablet dùng tham số `id`, vẫn nhận tạm `device_id`/`deviceId` và trả alias `device_id` cho client cũ. Trước khi chạy migration trên site có dữ liệu, sao lưu database cùng public/private files bằng `bench --site <site> backup --with-files`, sau đó chạy `bench --site <site> migrate` và kiểm tra lại các liên kết thiết bị. Nếu hai ID cũ không khớp, migration dừng trước khi xóa cột.

## Chuyền trong KTG Master Data

`Production Line`, `Line Group` và `Line Group Assignment` thuộc module **KTG Master Data**. Bản ghi **Production Line** mới dùng `hash` làm tên bản ghi (`name`) và hiển thị `line_code` qua `title_field`; các bản ghi hiện có giữ nguyên tên để bảo toàn Link tham chiếu. `line_code` bắt buộc có giá trị và không được trùng trong cùng `Company` (không phân biệt hoa thường), nhưng được phép trùng giữa các `Company` khác nhau. Bản ghi **Line Group** mới dùng `group_code` làm tên; các tên bản ghi hiện có được giữ để bảo toàn Link.

DocType `Size` được đổi thành **ProductSize**, thuộc **KTG Master Data** và dùng `size_label` làm tên cho bản ghi mới. Migration Frappe đổi tên DocType/bảng và cập nhật các trường Link, nhưng giữ nguyên tên các bản ghi size hiện có để bảo toàn dữ liệu tham chiếu. Nhãn size cần có giá trị, không trùng và không vượt quá 140 ký tự.

`Factory`, `Product Color` và `Production Season` cũng thuộc **KTG Master Data**, lần lượt dùng `factory_code`, `color_code` và `season_code` để đặt tên bản ghi mới. **QC Defect** vẫn thuộc **Quality Control** và dùng `code`. Thay đổi quy tắc không đổi tên các bản ghi hiện có để giữ nguyên Link; mã dùng để tạo tên mới cần duy nhất trong DocType.

`Product Variant` dùng trường `product_color` (nhãn **Product Color**) Link tới danh mục `Product Color`. Khi nâng cấp, app chuyển giá trị `qc_color` và các giá trị `color` khớp chính xác tên bản ghi `Product Color` sang trường mới, sau đó gỡ hai trường cũ. Migrate dừng trước khi gỡ trường nếu có mã màu không khớp hoặc các giá trị mâu thuẫn. Tích hợp dùng trực tiếp Frappe Resource API cần đổi fieldname `qc_color` thành `product_color`; payload QC/UQQC tiếp tục dùng `colorId`, `color_id` và `colors`.

## Tài liệu API

- Trong Desk, mở module **API Management** → **API Documentation**.
- **API Documentation Service** quản lý từng dịch vụ, phiên bản, URL máy chủ và URL OpenAPI có sẵn.

- Trang tài liệu và API xuất hợp đồng chỉ dành cho vai trò **System Manager**. Chỉnh sửa hợp đồng cập nhật tài liệu; mã xử lý của API được sửa tại Server Script hoặc mã app tương ứng.

Khi **Base URL** của service để trống, OpenAPI dùng đường dẫn gốc `/`. Swagger UI gọi API theo origin của trang đang mở, nên trang HTTPS gọi HTTPS và trang HTTP gọi HTTP. Nếu Base URL được đặt cùng host nhưng khác giao thức, Swagger cũng dùng giao thức của trang hiện tại. Chuyển hướng HTTP sang HTTPS tại proxy/CDN được cấu hình riêng ngoài app Frappe.

Khi thêm microservice khác, có thể nhập URL OpenAPI của dịch vụ vào bản ghi Service. Trình duyệt cần được phép đọc URL đó qua CORS nếu nó nằm ở miền khác Frappe.
