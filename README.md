# TikTok Content Studio V3 — Cloud Automation

Ứng dụng tiếng Việt dùng dữ liệu thật: React/TypeScript trên Cloudflare Pages, Supabase Auth/Postgres/Storage, Gemini tạo kịch bản và Python/FFmpeg dựng MP4 trên Render Free. Lịch và sản xuất chạy trên cloud, không phụ thuộc MacBook.

**Đã triển khai và nghiệm thu toàn luồng ngày 05/12/2026:** [mở TikTok Content Studio V3](https://tiktok-content-studio-v3.pages.dev/). Supabase Auth/RLS, kho riêng tư, Vault và cron mỗi 5 phút đã hoạt động. Worker [Render Free tại Oregon](https://dashboard.render.com/web/srv-dc9scltg1s2s739qc8l0) đã nhận việc từ cron, gọi Gemini và dựng thành công MP4 15 giây, 720×1280, có âm thanh. Kiểm thử đăng nhập, nhập 25 kênh, cách ly hai người dùng, signed URL và giải mã toàn bộ video đều đạt; dữ liệu thử đã dọn sạch. Đã kiểm tra giao diện Chrome trên máy tính và khung điện thoại 390×844.

**Không cần thẻ và không tự kích hoạt dịch vụ trả phí.** Đây là cấu hình có hạn mức cho cá nhân; không có cam kết chạy 24/7 hoặc sản xuất không giới hạn cho 20+ kênh. Worker mặc định chỉ cho phép 20 **lượt thử** mỗi ngày trên toàn dự án, mỗi workspace 10 lượt, một video tại một thời điểm.

## Chức năng đã triển khai

- Supabase Email Auth; tự tạo workspace riêng sau đăng nhập; gửi lại xác nhận email và khôi phục mật khẩu bằng liên kết có thời hạn.
- Nhập hàng loạt tối đa 100 tên kênh mỗi lần; quản lý trên 20 kênh, tìm kiếm và tạm dừng từng kênh.
- Gửi sản xuất nhiều kênh: chủ đề, phong cách, video 15/30/45/60 giây, giọng đọc tiếng Việt offline tùy chọn.
- Lịch mỗi ngày theo Asia/Ho_Chi_Minh; Supabase Cron mỗi 5 phút chỉ gọi worker khi thực sự có việc đến hạn.
- Gemini trả JSON có schema và được kiểm tra trước khi dựng video.
- Video thực H.264/AAC 720×1280, 24 fps, nền đồ họa chuyển động, chữ tiếng Việt và giọng tổng hợp espeak-ng. Không gọi Veo, tạo ảnh hay TTS trả phí.
- Hàng đợi có lease, giới hạn số lần thử, retry theo khoảng tăng dần, hủy/thử lại và chống nhận trùng trên database.
- Kho video riêng tư: xem/tải qua signed URL 5 phút, sao chép caption, xóa video để giải phóng dung lượng.
- Quản trị tên studio, giới hạn hằng ngày, tạm dừng sản xuất và xem heartbeat/lỗi worker.
- GitHub Actions kiểm thử phần mềm; Cloudflare Pages có thể dùng Git integration hoặc workflow triển khai thủ công.

Đây là công cụ **sản xuất** nội dung. Tên kênh là thông tin quản lý, không phải kết nối OAuth TikTok. Đăng video lên TikTok thực hiện thủ công. Tự đăng qua TikTok Content Posting API cần ứng dụng được xét duyệt và từng chủ tài khoản cấp quyền, chưa được triển khai trong bản này.

## Kiến trúc

```mermaid
flowchart LR
  U[Điện thoại / máy tính] --> P[Cloudflare Pages · React]
  P --> A[Supabase Auth + Postgres RLS]
  A --> Q[Lịch + hàng đợi bền vững]
  C[Supabase Cron mỗi 5 phút] --> Q
  C -->|Chỉ khi có việc · secret từ Vault| R[Render Free · Python HTTP worker]
  R -->|Nhận tác vụ bằng RPC| Q
  R --> G[Gemini Free · kịch bản JSON]
  R --> F[FFmpeg + Pillow + espeak-ng]
  F --> S[Supabase Storage riêng tư]
  P -->|Signed URL 5 phút| S
```

Worker là Docker **Web Service plan Free**, không tạo Render Background Worker/Cron Job trả phí. Render có thể ngủ sau 15 phút không có request, bị khởi động lại hoặc tạm dừng theo quota. Tác vụ đang làm được nhận lại sau khi lease 12 phút hết hạn. Một lần gọi chỉ xử lý một video, tối đa khoảng 10 phút dựng và tải lên. Cloud không phụ thuộc máy cá nhân.

## Chạy trên máy

Yêu cầu Node >=22.12, Python 3.12+, FFmpeg, font DejaVu Sans và espeak-ng nếu bật giọng đọc.

```sh
npm ci --ignore-scripts
cp .env.example .env
# Điền khóa Supabase publishable/anon trong .env. Không dùng service role key.
npm run dev
```

Áp dụng migration trước khi đăng nhập. Khi thiếu khóa, ứng dụng hiển thị hướng dẫn kết nối; không có dữ liệu mẫu hoặc số liệu giả.

```sh
python3 -m venv .venv
.venv/bin/pip install -r worker/requirements.txt
# Thiết lập biến môi trường từ worker/.env.example qua môi trường riêng.
# Không commit .env hoặc đưa khóa bí mật vào VITE_*.
.venv/bin/python -m worker.server
```

Không chạy worker riêng đồng thời nếu bạn muốn duy nhất cloud nhận việc. Database vẫn bảo vệ một tác vụ toàn cục tại một thời điểm.

## Kiểm thử

```sh
npm run check
.venv/bin/python -m unittest discover -s tests -p 'test_*.py' -v
.venv/bin/python scripts/smoke_render.py
# Trong Docker/Linux có espeak-ng:
python scripts/smoke_render.py --voice
```

`npm test` chạy migration trên PostgreSQL nhúng PGlite, dùng các role và RLS thực: 25 kênh, hai người dùng, quyền storage, chống tự nâng quyền, lease, retry và giới hạn quota. Test Python kiểm tra worker, HTTP auth, hủy tác vụ và không lộ secret qua lỗi. Smoke test tạo MP4 15 giây 360×640 rồi giải mã toàn bộ bằng FFmpeg; worker sản xuất mặc định 720×1280.

CI dựng một video fixture ngắn để kiểm thử encoder. CI không nhận tác vụ sản xuất từ Supabase và không có service role/Gemini key.

`python scripts/smoke_cloud.py --run` là kiểm thử cloud riêng, chỉ chạy sau khi Gemini Free được xác nhận, worker healthy và cron được bật. Cần biến môi trường `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_PUBLISHABLE_KEY` và FFmpeg. Script tạo hai user tạm qua Admin API, không gửi email hay tắt xác nhận email toàn hệ thống; nhập 25 kênh, chờ cron sản xuất một video 15 giây, kiểm tra private signed URL và giải mã MP4. Sau đó xóa dữ liệu/user thử, giữ video và báo cáo trong `artifacts/` bị Git bỏ qua. Không chạy script này trong workflow sản xuất hoặc in credential ra terminal.

## Triển khai và bảo mật

Lượt cloud đã đạt lúc 15:11–15:16 ngày 05/12/2026 (giờ Việt Nam), video 308.846 byte. Kết quả chi tiết và phạm vi chưa kiểm chứng nằm trong báo cáo nghiệm thu bên dưới.

Xem [hướng dẫn triển khai từng bước](docs/DEPLOYMENT.vi.md), [thiết kế bảo mật](docs/SECURITY.vi.md), [vận hành và hạn mức](docs/OPERATIONS.vi.md) và [kết quả kiểm thử](docs/VALIDATION.vi.md).

Project đích: `qtwgpgmaphiyearlhkbc`. Không có khóa bí mật trong repository. Chỉ Project ID không cấp quyền tạo schema, lấy khóa, đăng nhập hay triển khai.

GitHub Actions được giới hạn ở CI/CD vì [điều khoản GitHub](https://docs.github.com/en/site-policy/github-terms/github-terms-for-additional-products-and-features#actions) không phù hợp để dùng runner như bộ xử lý serverless cho ứng dụng. Không tạo cron GitHub để dựng video sản xuất.
