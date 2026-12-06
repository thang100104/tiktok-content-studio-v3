# Bảo mật

## Ranh giới quyền

Website chỉ có publishable/anon key, dùng JWT Supabase Auth của người đang đăng nhập. `src/lib.ts` từ chối key có định dạng `sb_secret_*` hoặc legacy JWT mang role khác `anon`. Kiểm tra phía client không thay thế việc giữ secret ngoài bundle.

Đăng ký chưa có session không được coi là đăng nhập thành công. Gửi lại email/khôi phục dùng API Auth công khai của Supabase với thông báo tiếp nhận chung, có thời gian chờ trên giao diện và hạn mức phía server. Form đổi mật khẩu gọi `getUser()` xác thực phiên trước `updateUser()`; cờ `type=recovery` trong URL không cấp quyền. Không dùng Admin API, không tự xác nhận email, không lưu mật khẩu trong storage/log và không tắt xác nhận email để sửa lỗi đăng nhập. Callback lỗi chỉ ánh xạ mã cho phép, không phản chiếu token hoặc mô tả URL tùy ý.

Toàn bộ bảng public được bật RLS và thu hồi quyền mặc định. Các bảng có dữ liệu người dùng áp dụng `has_role(workspace_id)` qua bảng memberships. Hàm này là SECURITY DEFINER với `search_path=''` và chỉ đọc membership của `auth.uid()`; tránh policy tự gọi lặp lại chính mình.

| Dữ liệu | Người dùng trong workspace | Editor | Owner/Admin | Service role |
|---|---|---|---|---|
| Workspace | Đọc | Đọc | Sửa tên, paused, daily_limit | Toàn quyền |
| Membership | Đọc | Đọc | Không sửa qua client | Quản lý trong Dashboard |
| Kênh, lịch | Đọc | Tạo/sửa/xóa trong workspace | Như editor | Toàn quyền |
| Job | Đọc | Chỉ enqueue/cancel/retry qua RPC | Như editor | Claim/progress/complete/fail |
| Video | Đọc/signed URL | Xóa file và metadata | Như editor | Upload/complete |
| Lượt thử | Đọc trong workspace | Không ghi | Không ghi | Ghi |
| Health | Đọc trạng thái vận hành chung | Không ghi | Không ghi | Ghi |

Bootstrap tạo một workspace theo owner duy nhất; không cho người dùng tự thêm membership hay tự nhận workspace của người khác. UI hiện dùng workspace của chính người đăng nhập. Các role được chuẩn bị trong database để mở rộng, chưa có giao diện quản lý nhóm dùng chung.

Khóa ngoại ghép `(workspace_id,account_id)` chặn tham chiếu kênh của workspace khác. Column grants chặn thay đổi owner/workspace/status từ client. Enqueue/control kiểm tra role trong thân hàm, khóa theo workspace và giới hạn hàng đợi 100 job. Worker claim dùng khóa advisory toàn cục; chỉ một video được nhận cùng lúc, bao gồm khi có nhiều HTTP request hoặc nhiều instance.

## Storage

Bucket `studio-videos` là private, chỉ nhận `video/mp4`, tối đa 20 MB/file. Client không có policy upload. File được lưu theo `workspace_id/job_id/lease_token.mp4`. Policy đọc/xóa tra metadata video và membership thực tế, không chỉ dựa vào tên folder do client tự đặt. Signed URL có hạn 300 giây; người có link có thể xem cho đến khi hết hạn, nên không đăng link này lên nơi công khai.

Worker kiểm tra giới hạn tổng dung lượng **toàn bộ bucket trong project** trước khi claim, chừa 20 MB cho một upload. Ngưỡng mặc định 750 MB, thấp hơn quota Storage Free công bố. Nếu có ứng dụng khác upload song song, ngưỡng này không phải quota tuyệt đối của toàn project. Không dùng chung project cho workload khác nếu cần ước lượng chặt.

Complete dùng token lease và path chính xác, lặp lại an toàn. Nếu mất phản hồi HTTP sau commit, worker kiểm tra receipt trước khi xóa file. Nếu không xác định được kết quả, giữ file để tránh xóa nhầm video đã commit; dùng audit storage để tìm orphan.

## Secret và HTTP worker

`SUPABASE_SERVICE_ROLE_KEY` bỏ qua RLS; chỉ đặt ở Render Secrets. `GEMINI_API_KEY` chỉ ở Render. `WORKER_SECRET` xuất hiện trong Render và Supabase Vault. Supabase Cron đọc Vault bên trong hàm không được cấp execute cho anon/authenticated/service_role.

Endpoint `/tick` dùng HTTPS từ Render và so sánh Bearer secret bằng `hmac.compare_digest`. Giới hạn request body 4 KB, timeout đọc 5 giây, một thread sản xuất, một job mỗi lượt. `/healthz` không trả key hoặc trạng thái cấu hình nhạy cảm. Không bật CORS vì trình duyệt không cần gọi worker.

Không ghi header, URL upstream, payload hay exception tùy ý vào log/error người dùng. FFmpeg/espeak được gọi bằng mảng tham số với `shell=False`; lời đọc đi qua file UTF-8 được ứng dụng tạo. Không lấy URL media tùy ý từ Gemini/người dùng, tránh SSRF và tải nội dung chưa rõ quyền sử dụng.

Pages có CSP chỉ cho kết nối tới Supabase project đích, chặn iframe nhúng website và không chạy script bên ngoài. Nếu đổi project, cập nhật `public/_headers` cùng biến môi trường.

Lỗi cloud chỉ hiển thị giai đoạn xử lý, tên dịch vụ, mã HTTP và phân loại từ allowlist cố định. Không chuyển tiếp thông báo upstream tùy ý; regression test xác nhận response chứa secret không bị phản chiếu ra lỗi người dùng. Credential từng được chia sẻ trong chat nên được người vận hành thay mới trong Dashboard dịch vụ và Render Environment; không đăng khóa mới vào chat hoặc repository.

## Giới hạn kiểm chứng

Test local dùng PostgreSQL PGlite để thực thi RLS thật trên bảng và kiểm tra storage policy. Ngày 05/12/2026 đã nghiệm thu thêm trên Supabase cloud: hai user thật tạm thời, 25 kênh, chặn worker RPC của user, private signed URL, chặn đọc storage chéo user, cron/pg_net/Vault và video từ worker Oregon. Dữ liệu thử đã dọn sạch. Service role vẫn là credential quyền rộng của Supabase; nếu bị lộ, thu hồi/rotate theo Dashboard rồi cập nhật Render Secrets. Giữ tài khoản Render và Supabase chỉ cho người vận hành được phép.
