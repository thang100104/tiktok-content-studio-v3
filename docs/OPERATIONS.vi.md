# Vận hành với ngân sách 0 đồng

## Hạn mức và chính sách đã kiểm tra ngày 03/12/2026

| Dịch vụ | Thiết kế dùng | Giới hạn và cách xử lý |
|---|---|---|
| [Cloudflare Pages Free](https://developers.cloudflare.com/pages/platform/limits/) | Static Vite, không Workers compute, không R2 | Tài liệu Free liệt kê 500 build/tháng. Tránh build mỗi video; video nằm trong Supabase. |
| [Supabase Free](https://supabase.com/pricing) | Postgres/Auth/Storage/Cron | Tài liệu liệt kê database 500 MB, storage 1 GB; project ít hoạt động có thể bị pause. Worker dừng trước 750 MB storage. Không nâng cấp khi chạm giới hạn. |
| [Gemini Free](https://ai.google.dev/gemini-api/docs/pricing) | Văn bản JSON, model Flash-Lite thuộc allowlist | Quota phụ thuộc model/tài khoản. HTTP 429 giữ retry có giới hạn; không chuyển sang paid model. Kiểm tra billing tắt trên project thật. |
| [Render Free](https://render.com/docs/free) | Một Docker Web Service | 750 giờ Free/workspace/tháng, có sleep/cold start/restart và giới hạn outbound/build. Không có payment method thì quota hết dẫn tới tạm dừng theo tài liệu. Render không khuyến nghị Free cho production có yêu cầu SLA. |
| [GitHub Actions](https://docs.github.com/en/site-policy/github-terms/github-terms-for-additional-products-and-features#actions) | CI/CD gắn với repository | Không dùng như serverless render farm. Repo private có hạn mức minutes; không bật paid usage. CI có timeout và không chạy lịch. |

Hạn mức có thể thay đổi, cấu hình ứng dụng không chứng minh trạng thái billing thực của tài khoản. Không gắn thẻ/Cloud Billing là điều kiện vận hành. Không mở nhiều tài khoản/repository để lách quota. Nếu nhà cung cấp từ chối Free hoặc yêu cầu thẻ thì phần đó chưa thể vận hành theo yêu cầu 0 đồng; không tự động chọn dịch vụ trả phí thay thế.

## Công suất

Quản lý 20–100+ tên kênh không có chi phí API TikTok vì bản này chưa kết nối API đăng bài. Sản xuất video tốn Gemini quota, CPU, dung lượng và băng thông. Mặc định mỗi workspace tối đa 10 lượt/ngày và toàn project 20 lượt/ngày (ngày UTC). Mỗi retry được tính thêm; nhiều kênh có thể chờ qua ngày tiếp theo. Không cam kết 20 video/ngày hoặc một video/kênh/ngày trên Free.

Hàng đợi tối đa 100 tác vụ chưa xong mỗi workspace. Lịch bỏ qua các ngày đã lỡ khi tạo được lượt kế tiếp, tránh bùng hàng nghìn video sau khi dịch vụ được khôi phục. Khi hàng đợi đầy, lịch giữ trạng thái đến hạn cho đến khi có chỗ. Tạm dừng kênh/workspace ngăn nhận **job mới**; không ngắt FFmpeg đang chạy. Dùng “Hủy tác vụ” để thu hồi lease job cụ thể.

Video tối đa 20 MB; video thông thường nhỏ hơn tùy nội dung. Dung lượng 750 MB tương đương khoảng 37 file ở mức tối đa, không phải kho lưu trữ lâu dài. Tải về và xóa video đã đăng. Tải/phát nhiều lần cũng tiêu tốn egress; kiểm tra Dashboard Supabase/Render, không dùng kho như CDN công cộng.

Job attempts và cron logs cũng chiếm database. Theo dõi kích thước database trong Supabase. Không có tác vụ tự xóa lịch sử người dùng; khi cần retention phải lựa chọn và triển khai riêng sau khi xuất dữ liệu cần giữ.

## Khi video không chạy

1. Website → Quản trị: kiểm tra paused, lượt dùng hôm nay, heartbeat và thông báo lỗi.
2. Supabase → Cron: job `studio-production-5m` đang active? Vault đã có đúng hai secret? SQL migration 002 đã chạy?
3. Render: service đang Free và healthy? `FREE_TIER_CONFIRMED=true`? Key đúng project? Đã vượt quota/bị suspend?
4. Không có heartbeat: kiểm tra `net._http_response` gần đây trong SQL Editor. Chỉ xem status/error, không in request headers có Bearer secret. Cold start có thể làm lần gọi đầu timeout; chờ lần sau.
5. Gemini HTTP 429: quota Free hết. Sau tối đa 3 lượt tự thử, job sang failed; chờ quota khôi phục rồi bấm thử lại. HTTP 400/401/403/404 không tự lặp vì cần sửa nội dung/key/model/quyền.
6. Storage gần đầy: tải video cần giữ rồi xóa trong kho. Không xóa record metadata trước file bằng SQL thủ công.
7. Worker crash: lease 12 phút cho phép nhận lại. Chỉ metadata và job bền vững; file tạm trên Render có thể mất khi restart.

Nếu lỗi ghi `Gemini trả HTTP 400 (FAILED_PRECONDITION)` và vị trí IP không được hỗ trợ, kiểm tra [khu vực khả dụng của Gemini](https://aistudio.google.com/docs/available-regions). Ngày 05/12/2026, worker Singapore của project gặp lỗi này; chuyển worker Free sang Oregon và cập nhật Vault đã giải quyết, video toàn luồng đã đạt. Worker Singapore hiện suspend; không bật lại hoặc tạo nhiều worker để thử quota. Khi chuyển vùng, tạm dừng nhận việc, cấu hình đầy đủ secrets trên worker mới, kiểm tra health rồi đổi URL trong Vault. Không đổi sang model/dịch vụ trả phí để xử lý lỗi vị trí.

## Dừng khẩn cấp

Trang Quản trị tạm dừng workspace. Dừng toàn hệ thống bằng SQL trong Supabase Dashboard:

```sql
update public.worker_health set paused=true where id=1;
select cron.unschedule('studio-production-5m');
```

Để chạy lại, `update public.worker_health set paused=false where id=1;` rồi chạy lại `supabase/enable_cloud.sql`. Không cần bật gói trả phí.

## Audit file mồ côi

`python scripts/audit_storage.py` dùng biến môi trường `SUPABASE_URL` và `SUPABASE_SERVICE_ROLE_KEY` trong phiên riêng. Script chỉ đọc danh sách, in path/tuổi file không có metadata video và bỏ qua file mới dưới 24 giờ; không xóa. Kiểm tra trước khi dọn storage qua Dashboard. Một upload đã lưu nhưng phản hồi mạng thất lạc có thể tạo orphan; thiết kế ưu tiên giữ file hơn xóa nhầm.
