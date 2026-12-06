# Nghiệm thu ngày 05/12/2026

Website, database và worker đã kết nối thực. Một tác vụ do người dùng Supabase đăng nhập tạo đã được cron cloud nhận, Gemini viết kịch bản, Python/FFmpeg dựng video có giọng đọc và lưu vào kho riêng tư. Không dùng worker trên Mac để dựng video nghiệm thu.

## Toàn luồng trên cloud

Chạy `scripts/smoke_cloud.py --run` lúc **15:11–15:16 ngày 05/12/2026, giờ Việt Nam** (08:11–08:16 UTC). Báo cáo `artifacts/cloud-smoke-report.json` có `passed=true`, `cleanup_complete=true`, không có lỗi dọn dữ liệu.

| Kiểm tra | Kết quả |
|---|---|
| Hai user tạm bằng Admin API, đăng nhập mật khẩu qua publishable key | Đạt; không gửi email hoặc đổi cấu hình xác nhận email |
| Nhập và đọc 25 tài khoản TikTok | Đạt |
| Cách ly accounts/workspace giữa hai user | Đạt |
| User thường không được gọi worker RPC | Đạt |
| Enqueue qua JWT user, chờ cron; không gọi `/tick` trực tiếp | Đạt |
| Cron → Gemini → FFmpeg → private Storage → completed | Đạt ngay lượt thử đầu |
| User sở hữu lấy signed URL và tải video | Đạt |
| User thứ hai và URL bucket công khai bị từ chối | Đạt |
| Giải mã toàn bộ MP4 bằng FFmpeg | Đạt; 15 giây, 720×1280, AAC, 308.846 byte |
| Xóa video, jobs, accounts, workspaces và user của test | Đạt; kiểm tra lại có 0 user/workspace thử còn lại |

Job nghiệm thu: `9baaa993-9800-4b22-93ae-0a433027484e`. File tải về `artifacts/cloud-smoke.mp4`; frame trích `artifacts/cloud-frame.png` đã xem, chữ tiếng Việt có dấu đúng và nằm trong vùng an toàn. Các artifact bị Git bỏ qua; không đưa video hoặc thông tin user thử vào repository. Job đã được dọn nên ID này là dấu vết báo cáo, không còn xuất hiện trong hàng đợi.

## Supabase và scheduler

- Project `qtwgpgmaphiyearlhkbc` đã áp dụng migration `001` và `002`; 8/8 bảng public bật RLS. Bucket `studio-videos` private, chỉ MP4, giới hạn 20 MB/file.
- `supabase/verify_cloud.sql` đã đạt với hai user/25 kênh: bootstrap idempotent, enqueue RPC, chặn sửa trạng thái/owner/membership và truy cập chéo workspace. Script rollback toàn bộ dữ liệu.
- Auth Site URL và redirect đúng Pages. Email enabled, autoconfirm false; giữ MFA/rate limit remote. API accounts ẩn danh bị từ chối HTTP 401 / SQL `42501`.
- Vault có hai mục worker; `anon` và `authenticated` không có SELECT trên `vault.decrypted_secrets`. Giá trị secret không được ghi vào source hoặc báo cáo.
- Cron `studio-production-5m` duy nhất, active, lịch `*/5 * * * *`. Lần kiểm tra cuối: run 08:20 UTC succeeded, `paused=false`, heartbeat 08:15:46 UTC, `last_error=null`. Không có việc thì cron không ping giữ worker thức.

## Render và Gemini

- Worker đang chạy: [tiktok-studio-renderer-us](https://dashboard.render.com/web/srv-dc9scltg1s2s739qc8l0), ID `srv-dc9scltg1s2s739qc8l0`, Oregon, Docker, một instance. Render API xác nhận plan `free`, không suspend, autodeploy `no`.
- URL `https://tiktok-studio-renderer-us.onrender.com/healthz` trả HTTP 200 với status ok/version 3.0.0. Endpoint `/tick` yêu cầu Bearer secret; request thiếu secret đã bị từ chối.
- Deployment `dep-dc9sd5d9el5s73ff9cng` live, source `3d2f283acdebc437428a4e50e23dc8decb68d3b0`.
- Người vận hành xác nhận dự án Gemini Free, chưa liên kết billing; `FREE_TIER_CONFIRMED=true`. Gemini text model `gemini-3.5-flash-lite` đã trả kịch bản hợp lệ và được sử dụng trong video cloud. Không gọi model trả phí, Veo, image, grounding hoặc TTS; giọng đọc dùng espeak-ng trong container.
- Worker cũ `srv-dc94kss9v7es7397m3dg` tại Singapore gặp Gemini HTTP 400/FAILED_PRECONDITION do vị trí IP. Đã suspend worker đó, đổi Vault sang Oregon và chạy lại thành công. Không xóa jobs của người dùng hoặc đổi gói để giải quyết.
- `render.yaml` đặt Oregon/Free; Render CLI Blueprint validate trả `valid=true`. Chỉ validate, không apply để tạo trùng dịch vụ.

## Kiểm thử phần mềm

[CI 47497015805](https://github.com/thang100104/tiktok-content-studio-v3/actions/runs/47497015805), commit `3d2f283acdebc437428a4e50e23dc8decb68d3b0`, đã **success**:

- 7/7 test PostgreSQL PGlite thực thi migration/RLS, không mock SQL. Bao gồm 25 kênh, cách ly user, chống nâng quyền, khóa lease, retry/quota, complete lặp và lịch theo giờ Việt Nam.
- TypeScript và Vite build production đạt.
- 10/10 unittest Python đạt: HTTP auth, hủy tác vụ, không lộ credential, Supabase secret key mới, bảo toàn video khi phản hồi commit mất và lọc lỗi upstream có secret.
- Ubuntu/Python 3.12/FFmpeg/espeak-ng/DejaVu dựng fixture 15 giây 360×640 có giọng đọc và giải mã toàn bộ thành công. CI chỉ chạy fixture kiểm thử, không lấy jobs sản xuất hoặc giữ Gemini/service role key.

## Website và giao diện

- Production: [tiktok-content-studio-v3.pages.dev](https://tiktok-content-studio-v3.pages.dev/), Direct Upload. Bản nghiệm thu 05/12: deployment [707a14dc](https://707a14dc.tiktok-content-studio-v3.pages.dev) dùng source frontend `eb54045`. Cập nhật Auth ngày 06/12 được ghi riêng bên dưới.
- HTTP 200, tiêu đề đúng; CSP, X-Frame-Options DENY, nosniff, Referrer-Policy và Permissions-Policy đã kiểm tra trên phản hồi Pages thật.
- JavaScript `index-DiuatUcn.js` 496.098 byte và CSS 29.652 byte đã so SHA-256 khớp với `dist`. Frontend chỉ chứa Supabase publishable key, không server key/Gemini key.
- Native Chrome đã kiểm tra trực quan trang tổng quan, chuyển sang Xưởng nội dung và mở/đóng form đăng nhập. Ở responsive viewport 390×844, form đăng nhập, bố cục xưởng và menu bên hiển thị vừa khung; bấm menu và chuyển về Tổng quan hoạt động.
- Browser QA dùng trạng thái chưa đăng nhập; luồng đăng nhập và dữ liệu thực được kiểm tra qua API trong smoke cloud. Không coi đây là kiểm thử đầy đủ mọi thao tác trong browser. Console có phản hồi 400 của yêu cầu đăng nhập bị từ chối; không dùng phản hồi đó làm bằng chứng đăng nhập thành công.
- Cloudflare OAuth chỉ account/user read và Pages write, không billing write; credential CLI giữ trong Keychain. Không bật Workers Paid/R2.

## Phạm vi và giới hạn

- Việc sản xuất và lập lịch đã diễn ra trên cloud. Chưa thực hiện tắt MacBook vật lý; máy phát triển chỉ điều phối kiểm thử và tải/giải mã kết quả.
- Chưa kiểm tra trên điện thoại thật/Safari hoặc đo cold start sau một khoảng idle 15 phút có kiểm soát. Render Free có thể ngủ, restart hoặc suspend theo quota; không có SLA/cam kết chạy 24/7.
- Free tier phụ thuộc nhà cung cấp và quota hiện có. Giới hạn mặc định là 20 lượt thử/ngày toàn project, 10/workspace; 25 kênh quản lý không chứng minh 25 video/ngày miễn phí. Giờ Free Render được chia sẻ trong workspace.
- Không có OAuth/đăng bài TikTok tự động. Người dùng kiểm tra video/caption rồi đăng thủ công.
- Không kích hoạt dịch vụ trả phí, không thêm thẻ và không bật Cloud Billing. Trạng thái Gemini Free dựa trên xác nhận rõ ràng của người vận hành; ứng dụng không có quyền tự kiểm toán billing Google.

## Cập nhật đăng nhập ngày 06/12/2026

- Sửa luồng signup không có session: giữ form và hướng dẫn xác nhận email, không báo đã đăng nhập. Phân biệt `invalid_credentials` và `email_not_confirmed` bằng thông báo tiếng Việt.
- Thêm gửi lại xác nhận, yêu cầu email khôi phục, form đặt mật khẩu mới sau callback hợp lệ; hỗ trợ email có khoảng trắng ở hai đầu và mật khẩu đăng nhập ngắn hơn 8 ký tự đã tồn tại trong Supabase. Đăng ký/mật khẩu mới vẫn yêu cầu ít nhất 8 ký tự.
- `npm run check`: 14/14 test đạt (7 database, 7 Auth), TypeScript/Vite production build đạt. Test Auth chạy mã TypeScript thực, kiểm tra đúng API gửi lại/khôi phục, giữ mã lỗi, không coi signup chưa có session là login, chặn đổi mật khẩu khi thiếu phiên hoặc nhập lệch và không phản chiếu secret từ callback.
- Đã áp dụng đúng hai redirect local `http://localhost:5173/` và `http://127.0.0.1:5173/` trên Supabase. CLI xác nhận giữ nguyên 7 trường remote-only, gồm MFA và rate limit; xác nhận email vẫn bật.
- HTTP local phục vụ đúng source Auth mới. Native Chrome quan sát được form giữ hướng dẫn sau đăng ký, các nút khôi phục/gửi lại và bộ đếm chờ gửi email. Không thao tác mật khẩu của người dùng.
- Kiểm thử này chưa chứng minh email khôi phục đã tới hộp thư hoặc tài khoản thực đã đăng nhập thành công. Người dùng phải mở thư mới nhất, tự xác nhận email/đặt mật khẩu. Không tự xác nhận user qua Admin API hoặc tắt bảo vệ email để bỏ qua bước này.
