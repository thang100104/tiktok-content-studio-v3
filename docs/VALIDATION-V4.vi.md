# Nghiệm thu V4 — 07–08/12/2026

Nhánh `v4-ai-video-pro`, [PR #1](https://github.com/thang100104/tiktok-content-studio-v3/pull/1). Đây là báo cáo bản thử; chưa phê duyệt cập nhật production.

## Kiểm thử phần mềm

- 17 kiểm thử JavaScript đạt:10 database PostgreSQL/PGlite và7 Auth. Migration001/002/003 được thực thi trên database thử, kiểm tra25 kênh, RLS/cross-user, lease, hạn mức, lịch, giữ dữ liệu V3,90s/options/batch, progress/cooldown và duyệt/dựng lại.
- 25 kiểm thử Python đạt, gồm tách credential khỏi child process, nguồn/giấy phép, SSRF, lời đọc quá ngắn được viết lại có giới hạn, Gemini retry/backoff, dừng khi quota, checkpoint có tài liệu/review, preview không nhận queue production và bảo toàn kết quả commit.
- TypeScript/Vite production build đạt. Bundle có cảnh báo kích thước chunk khoảng513KB; không phải lỗi build.
- Fixture45s gồm6 cảnh và Piper neural đã dựng, FFprobe chấp nhận và FFmpeg giải mã toàn bộ; file local `artifacts/smoke-six-voice.mp4`,1.554.143 byte. Fixture không gọi Gemini/media/cloud và không được coi là video nghiệm thu cloud.
- CI tại [bf338fa](https://github.com/thang100104/tiktok-content-studio-v3/actions/runs/47810703631) đạt, gồm regression45s/6 cảnh. CI bản bổ sung checkpoint cần xác nhận riêng trước bàn giao.

## Nghiệm thu cloud

Preview riêng `tiktok-studio-v4-preview`, ID `srv-dcb7icvlk1mc73ckg10g`, Oregon, planFree, một instance, autodeploy tắt, `PREVIEW_ONLY=true`. `/tick` bị chặn; không nhận hàng đợi V3. Chủ tài khoản đã cho phép sao chép hai khóa hiện có vào service thử. Secret gọi preview được tạo riêng, không đưa vào source/frontend.

Kịch bản thử dùng niche và lịch sử của kênh `@bianmoingay.vn` hiện có, không sửa kênh thật. Chủ đề cố định “Điều gì xảy ra nếu Mặt Trời đột nhiên biến mất?”,45 giây,6 cảnh. Kiểm tra private Storage dùng namespace/Authuser riêng được tạo sau render và dọn sau kiểm tra.

Hai lượt đầu dùng Gemini3.5 Flash-Lite bị503 trước render. Đã thêm retry tạm thời có giới hạn; không chuyển sang dịch vụ tính phí. Chẩn đoán từ máy với khóa hiện có cho thấy cả3.5 và3.1 Flash-Lite trả200. Riêng preview được cấu hình3.1 Flash-Lite có Free tier; production vẫn giữ model cũ.

Lượt3.1 đã chạy Gemini, viết lại độ dài lời đọc, đối chiếu bằng chứng NASA, tổng hợp Piper và dựng/ghép6 cảnh trên Render. FFprobe từ chối thông số MP4; hệ thống dừng trước upload và **chưa đạt nghiệm thu**. Đã sửa playlist để dùng thời lượng theo frame, tránh AAC padding dịch mốc cảnh, bổ sung chẩn đoán và tải candidate bị từ chối qua endpoint có xác thực. Các lượt sau bị Gemini503 hoặc điều kiện hook8 từ quá chặt; đã tái hiện câu9 từ, sửa điều kiện và kiểm thử. Tạo mới bằng Gemini vẫn đang bị503.

Chế độ checkpoint được bổ sung để kiểm tra riêng phần dựng cloud: dùng phản hồi Gemini3.1 thực đã lưu, rà soát lại bộ nguồn NASA, sửa câu khẳng định quá rộng, đặt CTA cuối và truy vấn media theo vật thể cụ thể. Đây là kịch bản có biên tập, không phải fixture giả lập hoặc kết quả tạo mới trên Render. Báo cáo phải giữ `end_to_end=false` cho chế độ này; chỉ ghi đạt phần dựng sau khi có MP4/stream/giải mã/âm thanh/hình ảnh/phụ đề và Storage/cleanup.

## Production và Cloudflare

Website chính vẫn trả451/1026; lần đọc gần nhất Ray `a6631e8439c41181-HKG`. Backend production `/healthz` trả200/version3.0.0. Chưa merge main, chưa deploy V4 lên worker production, chưa áp dụng migration003, chưa đổi Vault/cron hoặc lịch/kênh/video hiện có.

Phản hồi chính thức cần chủ tài khoản kiểm tra và gửi qua quy trình Cloudflare. Bản hỏi làm rõ/khắc phục được chuẩn bị riêng, chưa gửi; thư và thông tin báo cáo riêng không đưa lên GitHub. Hướng dẫn kỹ thuật tại [CLOUDFLARE-451.vi.md](CLOUDFLARE-451.vi.md). V4 dùng nhận diện độc lập và disclaimer, chưa deploy production. Không đổi hostname/hosting để né hạn chế.

## Giới hạn cần giữ khi bàn giao

- Chưa thử Pexels/Pixabay live vì chưa có khóa Free của hai nguồn; NASA/Commons không cần khóa. Media tự động vẫn cần duyệt ngữ cảnh và quyền của bản đăng cuối.
- Giọng nữ dùng Piper neural; giọng nam vẫn eSpeak cơ bản. Chưa đánh giá bằng người nghe trên điện thoại thật; đo PCM/giải mã không thay thế việc duyệt phát âm.
- Đã quan sát dashboard desktop và chọn mẫu khoa học trong Chrome. Chưa hoàn tất kiểm tra responsive V4 trên thiết bị thật/Safari hoặc toàn bộ thao tác authenticated trong browser. Kiểm thử database/Auth thực hiện riêng qua test/API.
- Render Free có sleep/cold start,750 giờ dùng chung và giới hạn băng thông. Không có bảo đảm24/7 hoặc20 video/ngày chỉ vì quản lý được20+ kênh. Gemini billing tắt dựa trên xác nhận của người vận hành; worker không có quyền kiểm toán tài khoản billing.
- Không có TikTok app/scopes được duyệt; tải MP4/caption/credit và đăng thủ công.
- Chỉ nâng production sau nghiệm thu đạt, giải quyết451 chính thức và người dùng phê duyệt.
