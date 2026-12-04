# Kiểm chứng ngày 03–04/12/2026

## Đã chạy trên máy phát triển

- `npm run check`: 7/7 test database đạt; TypeScript và Vite build production đạt.
- Migration `001_studio.sql` được thực thi trên PostgreSQL nhúng PGlite, không dùng mock SQL. Test tạo role anon/authenticated/service_role, bật RLS và đổi người dùng để kiểm tra truy cập.
- Test nhập 25 tài khoản thành công; user khác không đọc được; sửa owner, tự thêm membership, cập nhật job trực tiếp và gọi worker RPC bị chặn.
- Claim đồng thời khi có lease đang hiệu lực trả null; lease hết hạn được nhận lại với token mới; token cũ không cập nhật được. Complete lặp lại trả receipt an toàn, không tạo video trùng.
- Kiểm tra giờ Việt Nam: 08:00 Asia/Ho_Chi_Minh tương ứng 01:00 UTC. Materialize lịch hai lần chỉ tạo một job.
- Chạm giới hạn lượt/ngày hoặc dung lượng storage thì không nhận thêm job.
- Python unittest: 9/9 test đạt, gồm `/tick` yêu cầu secret, `/healthz` không lộ credential, key Supabase mới không bị dùng như JWT và phản hồi commit mất không làm xóa video đã lưu. Test mở HTTP localhost thật.
- `scripts/smoke_render.py`: dựng MP4 15 giây, 360×640, chữ tiếng Việt, H.264/AAC; file được giải mã toàn bộ thành công bằng FFmpeg. Kích thước lượt kiểm tra: 90.698 byte.
- `npm install` báo không phát hiện vulnerability tại thời điểm cài dependency.
- Bản build production phục vụ ở localhost trả HTTP 200; file `_headers` bảo mật được copy vào `dist`. Header phải được kiểm tra lại trên Pages vì Vite preview không áp dụng `_headers`.
- Đã xem một frame lấy từ MP4: chữ tiếng Việt có dấu hiển thị đúng, nội dung nằm trong vùng an toàn.

## Đã chạy trên GitHub Actions

[Lượt CI 47030808166](https://github.com/thang100104/tiktok-content-studio-v3/actions/runs/47030808166) của commit `db6c4ba51e4bd82ed61469c9a83a783056bde71a` kết thúc **success** lúc 10:52 ngày 03/12/2026 (giờ Việt Nam).

- Ubuntu, Node 22, Python 3.12: cài dependency, 7 test PostgreSQL và build frontend đều đạt.
- Cả 9 test Python đạt.
- Cài FFmpeg/espeak-ng/DejaVu rồi chạy `python scripts/smoke_render.py --voice`: dựng và giải mã MP4 có giọng đọc tiếng Việt thành công.
- Đây là kiểm thử trên cloud cho phần mềm và encoder, chưa phải nghiệm thu kết nối Gemini/Supabase/Render sản xuất.

[Lượt CI 47269605176](https://github.com/thang100104/tiktok-content-studio-v3/actions/runs/47269605176) của commit `eb540458dfae729ab711a5c61e7cfd3088fd2356` ngày 04/12/2026 cũng đã **success**, gồm database tests, build frontend, Python tests và smoke render có giọng đọc.

## Cloudflare Pages đã triển khai

- Website production: [tiktok-content-studio-v3.pages.dev](https://tiktok-content-studio-v3.pages.dev/).
- Bản đầu ngày 03/12: deployment `4d7c4860-ffac-45cb-9dc0-d722fb852cf2`. Bản cập nhật ngày 04/12 dùng [deployment `707a14dc`](https://707a14dc.tiktok-content-studio-v3.pages.dev), branch `main`, source ứng dụng `eb54045`.
- URL production trả HTTP 200 và đúng tiêu đề `TikTok Content Studio V3`.
- Đã xác nhận CSP, X-Frame-Options DENY, X-Content-Type-Options nosniff, Referrer-Policy và Permissions-Policy trên phản hồi thật từ Pages.
- Đã tải JavaScript/CSS từ production và so sánh SHA-256 với `dist`: cả hai khớp hoàn toàn với bản build đã kiểm thử.
- OAuth chỉ có account/user read và Pages write, không có billing write. Credential được mã hóa với khóa bảo vệ trong macOS Keychain.
- Bản ngày 04/12 đã build với Supabase publishable key và project URL thật. Tải lại HTML production xác nhận asset mới `index-DiuatUcn.js`; cả JavaScript 496.098 byte và CSS 29.652 byte có SHA-256 khớp với `dist`. Bundle production có khóa publishable, đủ điều kiện bật giao diện đăng nhập.

## Supabase cloud đã cấu hình ngày 04/12/2026

- Đăng nhập Supabase CLI chính thức thành công và dùng project `qtwgpgmaphiyearlhkbc`.
- Áp dụng `001_studio.sql` và `002_cloud_scheduler.sql` thành công. Truy vấn database xác nhận 8 bảng public và cả 8 bật RLS.
- `supabase/verify_cloud.sql` chạy thành công trên cloud: hai user tạm, tạo 25 kênh, bootstrap idempotent, tạo hàng đợi qua RPC; chặn tự sửa trạng thái, đọc/ghi chéo workspace và thêm membership để nâng quyền. Kiểm tra bucket riêng tư tối đa 20 MB và quyền gọi RPC cloud. Toàn bộ test được rollback.
- Auth Site URL và redirect URL trỏ đúng website Pages. `config push` báo chỉ đổi hai trường URL và giữ nguyên 7 trường remote-only, gồm MFA và rate limit.
- Gọi `/auth/v1/settings` thật bằng publishable key trả HTTP 200: Email enabled, mailer autoconfirm false. Đọc `/rest/v1/accounts` bằng quyền ẩn danh trả HTTP 401 / PostgreSQL `42501`.
- Khóa publishable đã được cấu hình thành GitHub repository variable; không đưa service role/Gemini key vào repository hoặc frontend.
- Vault đã có `studio_worker_url` và `studio_worker_secret`. Truy vấn xác nhận có 2 mục, 0 cron sản xuất và cả `anon`/`authenticated` đều không được SELECT `vault.decrypted_secrets`. Chưa áp dụng `enable_cloud.sql` hoặc nghiệm thu scheduler.

## Render Free đã tạo ngày 04/12/2026

- Render CLI được cấp quyền thành công. Worker mới ID `srv-dc94kss9v7es7397m3dg`, tên `tiktok-studio-renderer`, repository đúng project, region Singapore, runtime Docker và API xác nhận plan `free`.
- URL dịch vụ được cấp: `https://tiktok-studio-renderer.onrender.com`. Chưa coi URL này healthy khi chưa đủ cấu hình.
- Đã lưu Supabase server credential và `WORKER_SECRET` qua Render API; giữ giá trị trong memory, không ghi ra file, tham số lệnh, log hay repository. SQL Vault được gửi qua stdin.
- Deploy đầu `dep-dc94kt49v7es7397m4p0` build Docker thành công nhưng `update_failed`: log ứng dụng báo thiếu biến môi trường bắt buộc. Tại lần kiểm tra, chưa có `GEMINI_API_KEY` và `FREE_TIER_CONFIRMED=false`.
- `scripts/smoke_cloud.py` đã kiểm tra cú pháp và CLI help. Chưa chạy kiểm thử toàn luồng; script cần Gemini, worker healthy và cron. Không coi việc có script là kết quả test đã đạt.

## Các phần cloud còn chờ cấu hình

- Chưa gọi Gemini thật vì chưa có API key của project Free chưa bật billing.
- Chưa có bản Render healthy vì còn chờ khóa Gemini Free và xác nhận billing tắt từ người vận hành.
- Chưa nghiệm thu Supabase Cron/pg_net/Vault, cold start Render, sản xuất khi MacBook tắt, hoặc signed URL bằng tài khoản cloud thật.
- Chưa kiểm tra tương tác trực quan trong trình duyệt: quyền điều khiển máy tính không được cấp. CSS có breakpoint điện thoại/máy tính, nhưng build thành công không thay thế browser QA.
- Giọng espeak-ng chưa chạy trên máy Mac hiện tại; phần này đã được kiểm chứng đạt trên CI Linux như ghi ở trên.
- Chưa có cam kết công suất/SLA trên Free tier. Quản lý 25 kênh đã test không chứng minh có thể sản xuất 25 video mỗi ngày miễn phí.

Khi Render và Gemini sẵn sàng, thực hiện checklist nghiệm thu toàn luồng trong `docs/DEPLOYMENT.vi.md` và cập nhật báo cáo bằng kết quả thực tế.
