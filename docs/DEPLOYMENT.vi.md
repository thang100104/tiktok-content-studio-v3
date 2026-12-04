# Triển khai trên tài khoản của bạn

Không đăng ký trial yêu cầu thẻ, không thêm phương thức thanh toán, không chuyển sang gói trả phí. Nếu một bước yêu cầu thẻ để xác minh tài khoản, dừng tại đó. Mã nguồn không tự nâng cấp hoặc gọi API billing của dịch vụ nào.

## 1. Supabase project qtwgpgmaphiyearlhkbc

**Đã thực hiện ngày 04/12/2026:** áp dụng migration `001` và `002`, bật RLS cả 8 bảng, cấu hình Auth về URL Pages, giữ xác nhận email. Script `supabase/verify_cloud.sql` đã đạt trên database cloud bằng transaction rollback. Không chạy lại migration `001` trên project này. Vault đã có cấu hình worker; cron sản xuất chưa bật vì còn chờ khóa Gemini.

Mở [project Supabase](https://supabase.com/dashboard/project/qtwgpgmaphiyearlhkbc). Kiểm tra organization đang ở Free plan.

1. SQL Editor: chạy toàn bộ `supabase/migrations/001_studio.sql` **một lần**. Migration được bao trong transaction; không dùng chức năng xóa schema để chạy lại.
2. Chạy `supabase/migrations/002_cloud_scheduler.sql`. Bước này tạo extension và hàm; chưa bật lịch chạy tự động.
3. Authentication → Providers → Email: bật đăng nhập Email và xác nhận email. Không tắt xác nhận email trên triển khai công khai.
4. Project Settings → API Keys: lấy **publishable key** (`sb_publishable_...`) hoặc legacy anon JWT cho website. Lấy service role/secret key riêng để cấu hình worker. Tuyệt đối không đặt service role key vào `VITE_*`.
5. Sau khi có URL Cloudflare Pages, Authentication → URL Configuration: đặt Site URL và Redirect URL chính xác bằng URL website. Chỉ thêm URL preview bạn dùng, tránh wildcard rộng.
6. Tạo tài khoản quản trị đầu tiên qua giao diện đăng ký, xác nhận email và đăng nhập. Với studio riêng, sau đó tắt “Allow new users to sign up” trong Supabase. Người dùng mới nếu cần được tạo/mời trong Supabase Dashboard. Mỗi người dùng hiện có workspace riêng; chưa có giao diện mời thành viên vào chung workspace.

SMTP mặc định của Supabase có giới hạn và có thể chỉ gửi đến thành viên organization. Nếu đăng ký không nhận email, dùng Supabase Authentication → Add user để tạo tài khoản theo quy trình của Supabase; không tắt bảo vệ chỉ để bỏ qua lỗi gửi mail. SMTP riêng chỉ cấu hình khi có nguồn miễn phí phù hợp, không tự đăng ký dịch vụ trả phí.

Kiểm tra RLS:

```sql
select tablename, rowsecurity
from pg_tables
where schemaname='public' and tablename in
 ('workspaces','memberships','accounts','schedules','jobs','videos','job_attempts','worker_health');
-- Tất cả rowsecurity phải là true.
select id, public, file_size_limit from storage.buckets where id='studio-videos';
-- public = false, file_size_limit = 20000000.
```

CLI nếu đã có Supabase access token: `npx supabase@2 link --project-ref qtwgpgmaphiyearlhkbc` rồi `npx supabase@2 db push`. Chỉ dùng nếu đã kiểm tra migration history của project. SQL Editor là cách đơn giản cho project chưa có lịch sử migration CLI.

Project này đã áp dụng SQL qua Management API, không dùng migration history CLI. Để kiểm tra lại mà không để lại dữ liệu thử, dùng `supabase db query --linked --project-ref qtwgpgmaphiyearlhkbc --file supabase/verify_cloud.sql`. Script yêu cầu quyền quản trị, tạo hai user tạm trong transaction, kiểm tra 25 kênh/quyền truy cập rồi rollback; không gửi email hay gọi renderer.

Cấu hình `supabase/config.toml` chỉ khai báo URL Auth và yêu cầu xác nhận email. CLI `2.122.1` giữ nguyên các trường không khai báo. Luôn xem `config diff` trước `config push`; không ghi đè các giá trị MFA/rate limit của project bằng mặc định local.

## 2. Gemini Free

Trong [Google AI Studio](https://aistudio.google.com/api-keys), tạo API key của project **Free, không liên kết Cloud Billing**. Kiểm tra [pricing](https://ai.google.dev/gemini-api/docs/pricing) và [hạn mức hiện có](https://ai.google.dev/gemini-api/docs/rate-limits) trên chính tài khoản đó.

Model mặc định: `gemini-3.5-flash-lite`. Worker cũng chấp nhận `gemini-3.1-flash-lite` sau khi bạn kiểm tra model còn khả dụng trên Free tier. Không tự chuyển model khi hết quota. Nếu model ngừng hoạt động, cập nhật allowlist trong `worker/api.py` sau khi kiểm tra lại giá; không bỏ chốt bảo vệ để dùng model tùy ý.

Worker chỉ dùng API tạo văn bản JSON, không tools/grounding/Veo/image/TTS. Nội dung Free tier có thể được dùng để cải thiện sản phẩm Google; không gửi dữ liệu nhạy cảm hoặc tài liệu chưa được phép chia sẻ.

## 3. Render Free — Python/FFmpeg

**Dịch vụ đã tạo:** [tiktok-studio-renderer](https://dashboard.render.com/web/srv-dc94kss9v7es7397m3dg), ID `srv-dc94kss9v7es7397m3dg`, URL `https://tiktok-studio-renderer.onrender.com`, Docker, Singapore, plan Free, autodeploy off. Không tạo thêm dịch vụ trùng tên. Supabase server key và worker secret đã được lưu vào Environment. Còn cần `GEMINI_API_KEY` và xác nhận `FREE_TIER_CONFIRMED=true`; sau đó deploy lại và nghiệm thu. Image Docker đầu đã build thành công; lần khởi động đầu dừng do chưa đủ biến bắt buộc.

Mở [Render Dashboard](https://dashboard.render.com/), dùng tài khoản hiện có. Tạo **Web Service**, kết nối repository `thang100104/tiktok-content-studio-v3`, chọn runtime Docker, Dockerfile ở gốc. Chọn **Free**. Không chọn Background Worker hoặc Cron Job. Không tạo database Render; dữ liệu nằm trong Supabase.

Bạn có thể dùng Blueprint `render.yaml` nếu Render cho tạo mà không yêu cầu thẻ; nếu yêu cầu thẻ thì dừng Blueprint và dùng Web Service thủ công chỉ khi luồng đó vẫn miễn phí.

Biến môi trường/Secrets:

| Tên | Giá trị | Bí mật |
|---|---|---|
| `SUPABASE_URL` | `https://qtwgpgmaphiyearlhkbc.supabase.co` | Không |
| `SUPABASE_SERVICE_ROLE_KEY` | Service role/secret key của project | Có |
| `GEMINI_API_KEY` | Key project Free chưa bật billing | Có |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | Không |
| `WORKER_SECRET` | Chuỗi ngẫu nhiên >=32 ký tự | Có |
| `FREE_TIER_CONFIRMED` | `true` sau khi tự xác nhận Google billing tắt | Không |

`FREE_TIER_CONFIRMED` là xác nhận của người vận hành, không phải API kiểm tra billing. Dùng khóa dự án đã bật billing vẫn có thể phát sinh phí dù giới hạn ứng dụng nhỏ. Không sử dụng khóa đó với cấu hình 0 đồng.

Tạo worker secret bằng trình quản lý mật khẩu, hoặc `python3 -c 'import secrets; print(secrets.token_urlsafe(32))'` trên máy của bạn. Điền trực tiếp vào Render Secrets và Supabase Vault; không gửi vào chat/commit/issue/GitHub Actions.

Deploy, chờ `/healthz` trả `{"status":"ok","version":"3.0.0"}`. Nếu chưa xác nhận Free tier, worker cố ý từ chối khởi động. `/healthz` không kiểm tra quyền Supabase/Gemini; kiểm tra toàn luồng bằng tác vụ thật ở bước 6.

## 4. Supabase Vault và lịch cloud

Hai mục Vault bên dưới đã được tạo cho project này. Kiểm tra quyền đã đạt: role `anon` và `authenticated` không có quyền SELECT trên `vault.decrypted_secrets`. Cron sản xuất hiện có 0 job; không bật trước khi worker và Gemini sẵn sàng.

Supabase Database → Vault, thêm hai secret qua Dashboard:

| Tên | Giá trị |
|---|---|
| `studio_worker_url` | `https://TEN-DICH-VU.onrender.com/tick` |
| `studio_worker_secret` | Trùng chính xác `WORKER_SECRET` trên Render |

Sau đó chạy `supabase/enable_cloud.sql` trong SQL Editor. SQL chỉ chứa tên secret, không chứa giá trị khóa.

```sql
select jobname, schedule, active from cron.job where jobname='studio-production-5m';
-- Một hàng, */5 * * * *, true.
```

Lịch chạy trong Postgres cloud, tiếp tục hoạt động khi máy cá nhân tắt. Cron gọi worker chỉ khi có việc thật đến hạn, không ping để giữ Render thức. Một cold start có thể làm request đầu tiên hết timeout; lần cron kế tiếp thử lại. Các job được nhận theo lease, không nhân đôi video khi hai request trùng nhau.

## 5. Cloudflare Pages Free

Cách ưu tiên: Cloudflare Dashboard → Workers & Pages → Create → **Pages** → Connect to Git, chọn repository đã có. Nếu cấp quyền GitHub lần đầu, chỉ cho phép repository này. Chọn Free plan; không bật Workers Paid hoặc R2 (không cần R2).

- Production branch: `main`.
- Framework preset: Vite hoặc None.
- Build command: `npm run build`.
- Build output directory: `dist`.
- Root directory: gốc repository.
- Node version: `22` hoặc `24`.
- Environment variables cho Production (và Preview nếu dùng):
  - `VITE_SUPABASE_URL=https://qtwgpgmaphiyearlhkbc.supabase.co`
  - `VITE_SUPABASE_PUBLISHABLE_KEY=<publishable hoặc anon key>`

Deploy. URL nhận được dạng `https://tiktok-content-studio-v3.pages.dev` hoặc tên Cloudflare thực tế cấp. Không coi URL dự kiến là URL đã triển khai. Bổ sung URL thực vào cấu hình Auth ở bước 1. Mỗi thay đổi biến `VITE_*` cần build/deploy lại vì chúng được đóng gói vào JavaScript.

Cách CLI, sau khi tự đăng nhập `npx wrangler@4 login --scopes account:read user:read pages:write` (không cần quyền billing):

Nếu callback localhost không hoàn tất, dùng `npx wrangler@4 login --device --scopes account:read user:read pages:write --use-keyring`, nhập mã thiết bị vào trang Cloudflare chính thức được CLI hiển thị. Mã có thời hạn; không đưa OAuth token vào chat. Giữ Keychain bật để bảo vệ credential trên máy.

```sh
npm ci --ignore-scripts
npm run check
npx wrangler@4 pages project create tiktok-content-studio-v3 --production-branch main --force
npx wrangler@4 pages deploy dist --project-name tiktok-content-studio-v3 --branch main
```

Không chạy `project create` nếu project Pages cùng tên đã tồn tại. Chọn Git integration **hoặc** Direct Upload cho project theo [tài liệu Cloudflare](https://developers.cloudflare.com/pages/get-started/direct-upload/), vì không thể tự do chuyển kiểu project sau khi tạo.

Với Wrangler 4.170.0, `--force` ở lệnh tạo mới giữ project trên Cloudflare Pages thay vì tự chuyển sang Workers. Sau khi project đã tồn tại, không thêm `--force` vào lệnh deploy/list. Project `tiktok-content-studio-v3` đã được tạo và triển khai theo kiểu Direct Upload.

Workflow `pages.yml` là lựa chọn khác cho Direct Upload, mặc định bị vô hiệu hóa: đặt repository variable `PAGES_DEPLOY_ENABLED=true`, `CLOUDFLARE_ACCOUNT_ID`, `VITE_SUPABASE_PUBLISHABLE_KEY` và secret `CLOUDFLARE_API_TOKEN` chỉ có quyền Pages Edit. Tạo Pages project trước, rồi chạy workflow thủ công. Không cần lưu Gemini/service role key trong GitHub. Nếu dùng Git integration, giữ workflow này tắt.

## 6. Nghiệm thu thật trên cloud

1. Đăng nhập website, thêm 25 kênh và kiểm tra tìm kiếm/tạm dừng.
2. Tạo **một** video 15 giây trước. Theo dõi queued → generating → rendering → uploading → completed. Tối đa khoảng 5 phút chờ cron, thêm cold start và thời gian dựng.
3. Phát video trong kho, tải MP4, kiểm tra tiếng Việt/giọng/caption. Đăng TikTok thủ công sau khi xem lại.
4. Tạo lịch ở giờ sắp tới, tắt MacBook, mở website trên điện thoại sau giờ đó để kiểm tra video.
5. Dùng tài khoản Supabase thứ hai kiểm tra không nhìn thấy kênh/job/video của tài khoản thứ nhất.
6. Kiểm tra Supabase/Render/Gemini vẫn ở Free, không có phương thức thanh toán; xem quota trên Dashboard của từng dịch vụ.

Nếu cloud chưa được cấu hình, không thể khẳng định các bước nghiệm thu này đã đạt chỉ dựa trên test local.
