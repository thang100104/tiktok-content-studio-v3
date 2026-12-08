# TikTok Content Studio V4 — AI Video Pro

Nâng cấp thực trên nhánh `v4-ai-video-pro`: Gemini tạo kịch bản nhiều phân cảnh và đối chiếu nguồn, Python/FFmpeg dựng footage/ảnh có quyền sử dụng, giọng nữ neural Piper tiếng Việt, phụ đề động, nhạc và chuyển cảnh. React/TypeScript tiếng Việt, Supabase Auth/RLS/private Storage và lịch cloud hiện có được giữ lại.

**Trạng thái:** mã V4 đang nghiệm thu. Main, worker V3, Vault/cron và dữ liệu người dùng chưa được nâng cấp. Migration003 và `VITE_V4_ENABLED=true` chỉ bật sau khi kiểm thử đạt và người dùng phê duyệt. Website chính hiện trả451/Cloudflare1026; cần giải quyết qua Trust & Safety, không đổi domain để né hạn chế.

## V4 có gì

- 10 mẫu, video9:16,30FPS,H.264/AAC;15/30/45/60/90s; ưu tiên1080p và giảm720p trên máy dưới768MB RAM.
- Footage trước ảnh; Pexels/Pixabay tùy khóa Free, NASA/Commons không cần khóa. Lưu credit/giấy phép; thiếu media dùng minh họa tự dựng có nhãn.
- Piper VAIS-1000 nữ neural offline, model/checksum cố định. Nam/eSpeak vẫn là giọng cơ bản. Tốc độ và nhịp kể tùy chọn.
- Phụ đề theo cụm đo từ âm thanh thật, nổi bật từ khóa, font Việt, SRT/ASS tải được; nhạc tự tổng hợp CC0, ducking/loudnorm.
- Theo dõi tiến độ, duyệt video, tạo tác vụ dựng lại giữ bản cũ, tải MP4 và caption kèm credit.
- Lịch riêng mỗi kênh, góc nhìn mới từ niche/lịch sử và tài liệu nguồn; hàng đợi một video, retry/lease/quota. Gemini429 có cooldown toàn cục.
- Kiểm tra FFprobe trước upload, bitrate cap/nén dưới20MB, file tạm tự dọn.

Thông tin thực tế cần tài liệu nguồn, vẫn phải người dùng duyệt. Không có bảo đảm AI tự xác minh mọi dữ kiện. Chưa có OAuth/Posting TikTok vì chưa có app/scopes được duyệt; tải và đăng thủ công, không lưu mật khẩu TikTok.

## Chạy trên máy

```sh
npm ci --ignore-scripts
cp .env.example .env.local
# Điền public Supabase key, giữ VITE_V4_ENABLED=false trong lúc thử.
npm run dev
```

Python3.12 + FFmpeg/FFprobe có libass + DejaVu + eSpeak-ng:

```sh
python3.12 -m venv .venv
.venv/bin/pip install -r worker/requirements.txt
.venv/bin/python -m worker.download_voice /path/to/voices
# Đặt PIPER_MODEL vào môi trường riêng, xem worker/.env.example.
```

Không đặt Gemini/service role key trongVITE hoặc commit. Docker đã cài encoder/font/voice, không cần khóa TTS hay thẻ.

## Kiểm thử

```sh
npm run check
.venv/bin/python -m unittest discover -s tests -p 'test_*.py' -v
.venv/bin/python scripts/smoke_render.py --voice
# Regression ghép 6 cảnh với thời lượng khác nhau:
.venv/bin/python scripts/smoke_render.py --voice --six-scenes
```

Test database chạy PostgreSQL/PGlite thật:25 kênh, RLS/cross-user, lease/quota/lịch, migration giữ dữ liệu,90s/options/batch, progress và duyệt/dựng lại. Smoke dựng fixture MP4 thật và giải mã toàn bộ; không gọi API cloud/media. GitHub Actions chỉ CI/CD, không xử lý hàng đợi sản xuất.

## Triển khai

Xem [thiết kế, cấu hình và cổng phê duyệt V4](docs/V4.vi.md), [nghiệm thu V4](docs/VALIDATION-V4.vi.md), [triển khai V3 hiện có](docs/DEPLOYMENT.vi.md), [bảo mật](docs/SECURITY.vi.md), [vận hành/hạn mức](docs/OPERATIONS.vi.md) và [báo cáo V3](docs/VALIDATION.vi.md).

Dùng Render Web Service Free một instance; không bật billing/thẻ/paid worker/paid cron. Preview backend riêng dùng `PREVIEW_ONLY=true`, không nhận hàng đợi V3; suspend sau test. Free có sleep/cold start,750h chung workspace, hạn mức API/storage/egress, không SLA24/7. 20+ kênh quản lý không đồng nghĩa20+ video/ngày miễn phí.

Repo: https://github.com/thang100104/tiktok-content-studio-v3 · Supabase project `qtwgpgmaphiyearlhkbc`. Địa chỉ production hiện có: https://tiktok-content-studio-v3.pages.dev/ (đang451; không coi là hoạt động).
