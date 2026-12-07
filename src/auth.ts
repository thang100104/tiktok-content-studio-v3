import type { SupabaseClient } from "@supabase/supabase-js";

type Auth = SupabaseClient["auth"];
export type AuthMode = "login" | "signup" | "recovery";

export function authIssue(error: unknown) {
  const value = error && typeof error === "object"
    ? error as { code?: string; message?: string; status?: number }
    : {};
  // Match known legacy messages too, without reflecting arbitrary upstream text.
  const legacy: Record<string, string> = {
    "Invalid login credentials": "invalid_credentials",
    "Email not confirmed": "email_not_confirmed",
    "Failed to fetch": "network_error",
    "User already registered": "user_already_exists",
  };
  const code = (typeof value.code === "string" ? value.code : "") || legacy[value.message || ""] || "unknown";
  const messages: Record<string, string> = {
    invalid_credentials: "Email hoặc mật khẩu chưa đúng. Kiểm tra email đã đăng ký; nếu quên mật khẩu, chọn “Quên mật khẩu?”.",
    email_not_confirmed: "Email chưa được xác nhận. Mở thư xác nhận của Supabase hoặc chọn “Gửi lại email xác nhận”.",
    email_address_not_authorized: "Hệ thống chưa được phép gửi thư tới email này. Hãy liên hệ người quản trị để cấu hình gửi email.",
    over_email_send_rate_limit: "Đã chạm giới hạn gửi email. Vui lòng chờ rồi thử lại; kiểm tra cả thư Spam và Quảng cáo.",
    over_request_rate_limit: "Bạn đã thử quá nhiều lần. Vui lòng chờ một lúc rồi thử lại.",
    email_address_invalid: "Địa chỉ email chưa hợp lệ. Hãy kiểm tra lại email.",
    validation_failed: "Thông tin chưa hợp lệ. Hãy kiểm tra email và mật khẩu.",
    weak_password: "Mật khẩu chưa đủ mạnh. Dùng ít nhất 8 ký tự và tránh mật khẩu dễ đoán.",
    same_password: "Mật khẩu mới phải khác mật khẩu hiện tại.",
    password_mismatch: "Hai mật khẩu chưa khớp. Hãy nhập lại.",
    user_already_exists: "Email này đã có tài khoản. Hãy đăng nhập hoặc chọn “Quên mật khẩu?”.",
    signup_disabled: "Studio đang tạm đóng đăng ký mới. Hãy liên hệ người quản trị.",
    email_provider_disabled: "Studio chưa bật đăng nhập bằng email. Hãy liên hệ người quản trị.",
    otp_expired: "Liên kết email đã hết hạn hoặc đã được dùng. Hãy yêu cầu một email mới và mở liên kết mới nhất.",
    session_not_found: "Phiên xác thực đã hết hạn. Hãy yêu cầu lại email khôi phục mật khẩu.",
    session_expired: "Phiên xác thực đã hết hạn. Hãy đăng nhập hoặc yêu cầu lại email khôi phục mật khẩu.",
    network_error: "Không kết nối được tới hệ thống đăng nhập. Kiểm tra mạng rồi thử lại.",
    unexpected_failure: "Hệ thống chưa xử lý được yêu cầu. Nếu không nhận được thư, hãy liên hệ người quản trị kiểm tra cấu hình email.",
  };
  return {
    code,
    confirmEmail: code === "email_not_confirmed",
    rateLimited: value.status === 429 || code.startsWith("over_"),
    message: messages[code] || (value.status === 429
      ? messages.over_request_rate_limit
      : "Chưa xác thực được. Vui lòng thử lại; nếu vẫn lỗi, hãy liên hệ người quản trị."),
  };
}

export async function submitCredentials(
  auth: Pick<Auth, "signUp" | "signInWithPassword">,
  mode: "login" | "signup", email: string, password: string, redirect: string,
) {
  const credentials = { email: email.trim(), password };
  const result = mode === "signup"
    ? await auth.signUp({ ...credentials, options: { emailRedirectTo: redirect } })
    : await auth.signInWithPassword(credentials);
  if (result.error) throw result.error;
  if (result.data.session) return "signed_in";
  if (mode === "signup") return "confirm_email";
  throw { code: "session_not_found" };
}

export async function sendAuthEmail(
  auth: Pick<Auth, "resend" | "resetPasswordForEmail">,
  kind: "confirmation" | "recovery", email: string, redirect: string,
) {
  const result = kind === "confirmation"
    ? await auth.resend({ type: "signup", email: email.trim(), options: { emailRedirectTo: redirect } })
    : await auth.resetPasswordForEmail(email.trim(), { redirectTo: redirect });
  if (result.error) throw result.error;
}

export async function saveRecoveredPassword(
  auth: Pick<Auth, "getUser" | "updateUser">, password: string, confirmation: string,
) {
  if (password !== confirmation) throw { code: "password_mismatch" };
  if (password.length < 8) throw { code: "weak_password" };
  // A URL flag alone never grants permission to change a password.
  const session = await auth.getUser();
  if (session.error) throw session.error;
  if (!session.data.user) throw { code: "session_not_found" };
  const result = await auth.updateUser({ password });
  if (result.error) throw result.error;
}

export function authCallback(hash: string) {
  const params = new URLSearchParams(hash.replace(/^#/, ""));
  const failed = params.has("error") || params.has("error_code");
  return {
    recovery: !failed && params.get("type") === "recovery" && params.has("access_token"),
    error: failed ? authIssue({ code: params.get("error_code") || "unknown" }).message : "",
  };
}
