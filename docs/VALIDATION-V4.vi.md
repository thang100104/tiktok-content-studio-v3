# Nghiệm thu V4 — 07–09/12/2026

Nhánh `v4-ai-video-pro`, [PR #1](https://github.com/thang100104/tiktok-content-studio-v3/pull/1). Đây là báo cáo bản thử; chưa phê duyệt cập nhật production.

## Kiểm thử phần mềm

- 17 kiểm thử JavaScript đạt:10 database PostgreSQL/PGlite và7 Auth. Migration001/002/003 được thực thi trên database thử, kiểm tra25 kênh, RLS/cross-user, lease, hạn mức, lịch, giữ dữ liệu V3,90s/options/batch, progress/cooldown và duyệt/dựng lại.
- 25 kiểm thử Python đạt, gồm tách credential khỏi child process, nguồn/giấy phép, SSRF, lời đọc quá ngắn được viết lại có giới hạn, Gemini retry/backoff, dừng khi quota, checkpoint có tài liệu/review, preview không nhận queue production và bảo toàn kết quả commit.
- TypeScript/Vite production build đạt. Bundle có cảnh báo kích thước chunk khoảng513KB; không phải lỗi build.
- Fixture45s gồm6 cảnh và Piper neural đã dựng, FFprobe chấp nhận và FFmpeg giải mã toàn bộ; file local `artifacts/smoke-six-voice.mp4`,1.554.143 byte. Fixture không gọi Gemini/media/cloud và không được coi là video nghiệm thu cloud.
- CI tại [3c62221](https://github.com/thang100104/tiktok-content-studio-v3/actions/runs/48111306228) đạt, gồm bản checkpoint, sửa timestamp và regression45s/6 cảnh.

## Nghiệm thu cloud

Preview riêng `tiktok-studio-v4-preview`, ID `srv-dcb7icvlk1mc73ckg10g`, Oregon, planFree, một instance, autodeploy tắt, `PREVIEW_ONLY=true`. `/tick` bị chặn; không nhận hàng đợi V3. Chủ tài khoản đã cho phép sao chép hai khóa hiện có vào service thử. Secret gọi preview được tạo riêng, không đưa vào source/frontend.

Kịch bản thử dùng niche và lịch sử của kênh `@bianmoingay.vn` hiện có, không sửa kênh thật. Chủ đề cố định “Điều gì xảy ra nếu Mặt Trời đột nhiên biến mất?”,45 giây,6 cảnh. Kiểm tra private Storage dùng namespace/Authuser riêng được tạo sau render và dọn sau kiểm tra.

Hai lượt đầu dùng Gemini3.5 Flash-Lite bị503 trước render. Đã thêm retry tạm thời có giới hạn; không chuyển sang dịch vụ tính phí. Chẩn đoán từ máy với khóa hiện có cho thấy cả3.5 và3.1 Flash-Lite trả200. Riêng preview được cấu hình3.1 Flash-Lite có Free tier; production vẫn giữ model cũ.

Lượt3.1 đã chạy Gemini, viết lại độ dài lời đọc, đối chiếu bằng chứng NASA, tổng hợp Piper và dựng/ghép6 cảnh trên Render. FFprobe từ chối thông số MP4; hệ thống dừng trước upload và **chưa đạt nghiệm thu**. Đã sửa playlist để dùng thời lượng theo frame, tránh AAC padding dịch mốc cảnh, bổ sung chẩn đoán và tải candidate bị từ chối qua endpoint có xác thực. Các lượt sau bị Gemini503 hoặc điều kiện hook8 từ quá chặt; đã tái hiện câu9 từ, sửa điều kiện và kiểm thử. Tạo mới bằng Gemini vẫn đang bị503.

Lượt checkpoint đầu dựng đủ1.350frame/45s nhưng video bắt đầu trễ0,022s do AAC priming, làm average FPS thành30,015329. Đã tái hiện trên MP4 thật; dùng bộ lọc packet timestamp để đưa video về0/30FPS mà không mã hóa lại. Bản chẩn đoán local đạt FFprobe và giải mã, không coi là kết quả cloud sau sửa. Rà khung hình còn phát hiện clip DoubleEclipse chứa tiêu đề/diagram bị crop; đã loại khỏi allowlist, cùng clip Year7 vượt25MB. Chỉ giữ clip transit đã kiểm tra; cảnh khác tìm Commons hoặc minh họa có nhãn.

Chế độ checkpoint được bổ sung để kiểm tra riêng phần dựng cloud: dùng phản hồi Gemini3.1 thực đã lưu, rà soát lại bộ nguồn NASA, sửa câu khẳng định quá rộng, đặt CTA cuối và truy vấn media theo vật thể cụ thể. Đây là kịch bản có biên tập, không phải fixture giả lập hoặc kết quả tạo mới trên Render. Báo cáo phải giữ `end_to_end=false` cho chế độ này; chỉ ghi đạt phần dựng sau khi có MP4/stream/giải mã/âm thanh/hình ảnh/phụ đề và Storage/cleanup.

### Kết quả dựng cloud từ checkpoint đã rà soát

Commit `3c622217ca3edd1f86aaf8ee00ddf08feb4e20ae`, deploy preview `dep-dcc3bgm8bjmc73aqctf0`: **đạt phần dựng cloud**, chưa đạt end-to-end tạo mới. Tổng thời gian preview266,8s. MP4 thật tải từ Render:45s,720×1280,30FPS,H.264/AAC,5.453.591byte. SHA256 `bae60835d86480a2dfdd8ea96cbafbf90f3ff35a8336be63c769afcd73ce56b9`.

- FFprobe chấp nhận, FFmpeg giải mã toàn bộ; PCM peak0,86562/RMS0,15152, không im lặng. Sáu cảnh đều dùng Piper.
- Sáu cảnh có media thật: hai đoạn NASA/SDO transit (cùng nguồn), ba ảnh Commons public-domain và ảnh ALMA CC BY4.0 của ESO/B. Tafreshi. Báo cáo lưu nguồn/tác giả/giấy phép/chỉnh sửa; không phải sáu nguồn độc lập hoặc sáu cảnh footage.
- Đã xem khung hình tại2/9/17/25/33/41s: Mặt Trời, ánh sáng đêm Trái Đất, Earthrise, ISS và bầu trời/ALMA; không còn tiêu đề tiếng Anh bị crop của clip cũ. Phụ đề tiếng Việt có viền/nhấn từ khóa, nằm trong khung an toàn. Đây là kiểm tra khung hình, chưa thay thế người nghe duyệt phát âm/video trên điện thoại.
- Private Storage upload và metadata commit đạt; namespace/Authuser thử được dọn, `cleanup_complete=true`. Không tạo video trong workspace thật.
- Artifact local (ngoài Git): `artifacts/v4-checkpoint-video.mp4`, `v4-checkpoint-report.json`, SRT/ASS cùng tiền tố. Báo cáo giữ `render_acceptance_passed=true`, `end_to_end=false`, `passed=false` vì dùng kịch bản Gemini đã biên tập, không giả nhận tạo mới cloud.

Lượt cuối sau khi restart preview dùng chế độ `cloud_gemini` thật đã dừng ở bước tạo kịch bản với lỗi không kết nối được Gemini sau retry có giới hạn; chưa tới render hoặc Storage. Các lượt trước trả503. Do đó chưa đạt nghiệm thu tạo mới end-to-end; không bật billing hoặc đổi model trả phí để vượt lỗi. Sau khi tải artifact, preview được suspend để giữ hạn mức Free.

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
