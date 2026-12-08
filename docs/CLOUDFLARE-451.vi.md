# Điều tra Cloudflare451 — cập nhật 09/12/2026

Quan sát bằng HTTPS từ môi trường hiện tại, không dùng proxy/VPN hoặc đổi domain:

- `https://tiktok-content-studio-v3.pages.dev/`: HTTP451, `Server: cloudflare`, body `error code: 1026`, Ray `a6612f857aaeddc9-HKG`.
- Wrangler vẫn liệt kê project Direct Upload và production deployment `916996c4-6f1a-479c-ab16-bacac394f09d` từ main `1a4ad6f`. Không có bằng chứng lỗi build mới hoặc mất mã frontend.
- Backend `https://tiktok-studio-renderer-us.onrender.com/healthz`:200, V3.0.0. Supabase cron hiện có vẫn active. Chưa đổi backend/database để chữa lỗi frontend.
- Cloudflare [tài liệu error categories](https://developers.cloudflare.com/fundamentals/reference/error-responses/) xếp1026 vào nhóm legal. Mã này không tự cho biết người khiếu nại, lý do cụ thể, phạm vi địa lý hay kết luận vi phạm. Cần thông báo tài khoản/report ID và phản hồi của Cloudflare.
- Quyền Wrangler hiện có user/account read và Pages write; không có quyền Trust & Safety để đọc/kháng nghị báo cáo. Không tự mở rộng OAuth sang billing. Cần đúng phiên Dashboard của chủ tài khoản. Thư trao đổi, thông tin người khiếu nại và report ID riêng được giữ ngoài kho mã public.
- Chủ tài khoản đã cung cấp thông báo Trust & Safety: hạn chế liên quan khiếu nại nhãn hiệu. Đây không phải lỗi build. Thông báo chỉ định kênh phản hồi chính thức và có yêu cầu riêng nếu chọn gửi counter-notice; nội dung riêng được giữ ngoài Git.

Không công bố deployment hash như đường truy cập thay thế cho website bị hạn chế. Không tạo hostname mới, chuyển hosting, đổi vùng truy cập hoặc triển khai lại để tránh451. Frontend V4 giữ ở local/PR cho tới khi xác minh và giải quyết hạn chế.

## Quy trình chính thức

Chủ tài khoản đăng nhập Cloudflare → Abuse reports/Trust & Safety, đọc report/mitigation liên quan project. Theo [hướng dẫn xem báo cáo](https://developers.cloudflare.com/fundamentals/reference/report-abuse/submit-report/), quyền Admin/Super Admin/Trust & Safety thích hợp là điều kiện để xem. Nếu có mitigation, dùng mục request review/appeal của báo cáo; nếu không thấy, mở support case chính thức từ Dashboard và dẫn project/deployment/Ray.

Không gửi khóa, token, thông tin người dùng Studio hoặc video riêng vào ticket. Nếu yêu cầu counter-notice có tuyên bố pháp lý, không tự ký thay chủ tài khoản; chủ tài khoản phải xem và thực hiện phần đó.

Bản hỏi làm rõ và đề xuất khắc phục riêng đã được chuẩn bị cho chủ tài khoản, chưa gửi. Bản này không thay thế counter-notice, không chứa tuyên thệ hoặc chấp thuận thẩm quyền xét xử thay chủ tài khoản.

## Nhận diện độc lập trong bản V4 chờ duyệt

Tiêu đề và mô tả công khai dùng “Content Studio V4”; footer nêu rõ ứng dụng độc lập, không liên kết hoặc được TikTok bảo trợ, hiển thị cả trên mobile. Giao diện dùng biểu tượng clapperboard riêng và chỉ yêu cầu tài khoản Studio. Các thay đổi này chưa deploy lên website bị hạn chế và không phải xác nhận quyền sử dụng nhãn hiệu hoặc cam kết Cloudflare sẽ khôi phục. Cần chủ tài khoản gửi nội dung khắc phục qua quy trình chính thức và chờ kết quả.

## Nội dung yêu cầu hỗ trợ đã chuẩn bị (chưa gửi)

Subject: Request clarification and review of451/1026 on Pages project tiktok-content-studio-v3

Hello Cloudflare Trust & Safety,

I am requesting clarification and an official review of the restriction on `https://tiktok-content-studio-v3.pages.dev/`, which returns HTTP451 with Cloudflare error1026. The Pages project still lists production deployment `916996c4-6f1a-479c-ab16-bacac394f09d`, branchmain, commit `1a4ad6f`. An observed Ray ID is `a6612f857aaeddc9-HKG`.

This project is an independent content planning and video editing application using Supabase authentication. The application asks for a Studio account, not TikTok credentials; it does not collect TikTok passwords/cookies or implement unofficial posting APIs. Its V4 branch adds source/license tracking and human review for edited media. Public source is at `https://github.com/thang100104/tiktok-content-studio-v3`.

Please identify the report/mitigation ID, the specific reason and the required remediation or review procedure. We are preserving the restriction while investigating and are not requesting a way around any legal requirement. We can supply relevant technical details through the official support process.

Thank you.
