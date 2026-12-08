import { createClient } from "@supabase/supabase-js";
import type { RenderMetadata } from "./production";
export const projectUrl =
  import.meta.env.VITE_SUPABASE_URL ||
  "https://qtwgpgmaphiyearlhkbc.supabase.co";
const key = import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY || "";
function isPublicKey(value: string) {
  if (value.startsWith("sb_publishable_")) return true;
  try {
    return (
      JSON.parse(
        atob(value.split(".")[1].replace(/-/g, "+").replace(/_/g, "/")),
      ).role === "anon"
    );
  } catch {
    return false;
  }
}
export const configured = isPublicKey(key);
export const db = configured ? createClient(projectUrl, key) : null;
export const labels: Record<string, string> = {
  queued: "Đang chờ",
  generating: "Viết kịch bản",
  rendering: "Đang dựng",
  uploading: "Đang lưu",
  completed: "Hoàn tất",
  failed: "Cần kiểm tra",
  cancelled: "Đã hủy",
};
export const activeStates = ["generating", "rendering", "uploading"];
export const date = (value: string) =>
  new Intl.DateTimeFormat("vi-VN", {
    dateStyle: "short",
    timeStyle: "short",
    timeZone: "Asia/Ho_Chi_Minh",
  }).format(new Date(value));
export const bytes = (n: number) => `${(n / 1_000_000).toFixed(1)} MB`;
export function assertResult<T extends { error: { message: string } | null }>(
  result: T,
): T {
  if (result.error) throw new Error(result.error.message);
  return result;
}
export type Account = {
  id: string;
  workspace_id: string;
  handle: string;
  niche: string;
  active: boolean;
};
export type Workspace = {
  id: string;
  name: string;
  daily_limit: number;
  paused: boolean;
};
export type Job = {
  id: string;
  account_id: string;
  topic: string;
  style: string;
  duration: number;
  status: string;
  step: string;
  attempts: number;
  created_at: string;
  scheduled_for: string;
  error: string | null;
  script: unknown;
  pipeline_version?: number;
  progress?: number;
};
export type Schedule = {
  id: string;
  account_id: string;
  topic: string;
  local_time: string;
  timezone: string;
  next_run_at: string;
  enabled: boolean;
};
export type Video = {
  id: string;
  account_id: string;
  title: string;
  caption: string;
  storage_path: string;
  bytes: number;
  duration: number;
  created_at: string;
  job_id: string;
  render_metadata?: RenderMetadata;
  review_status?: "pending" | "approved" | "changes_requested";
  review_notes?: string;
};
export type Health = {
  heartbeat_at: string | null;
  last_error: string | null;
  paused: boolean;
  daily_limit: number;
  quota_until?: string | null;
};
