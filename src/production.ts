import templates from "../shared/templates.json";
export { templates };
export const v4Enabled = import.meta.env.VITE_V4_ENABLED === "true";
export type VideoOptions = {
  template: string; resolution: string; media_source: string; voice_id: string;
  speed: number; narrative: string; music: boolean; subtitles: boolean;
  auto_idea: boolean; reference_urls: string[];
};
export function productionOptions(form: FormData): VideoOptions {
  return {
    template: String(form.get("template") || "cosmos"), resolution: String(form.get("resolution") || "auto"),
    media_source: String(form.get("media_source") || "auto"), voice_id: String(form.get("voice_id") || "female"),
    speed: Number(form.get("speed") || 1), narrative: String(form.get("narrative") || "documentary"),
    music: form.get("music") === "on", subtitles: form.get("subtitles") === "on", auto_idea: form.get("auto_idea") === "on",
    reference_urls: String(form.get("reference_urls") || "").split(/\s+/).filter(Boolean),
  };
}
export type RenderMetadata = {
  version?: number; width?: number; height?: number; fps?: number; resolution_fallback?: string;
  warnings?: string[]; voice_credits?: string[]; music_credit?: string;
  subtitles?: { srt: string; ass: string };
  credits?: { provider: string; author: string; license: string; license_url: string; source_url: string; title: string }[];
};
export function captionWithCredits(caption: string, metadata?: RenderMetadata) {
  const credits = [...new Set((metadata?.credits || []).map(c => `${c.provider}: ${c.author} · ${c.license}${c.source_url ? " · " + c.source_url : ""}`))];
  return [caption, ...credits, ...(metadata?.voice_credits || []), metadata?.music_credit].filter(Boolean).join("\n\n");
}
export function downloadText(name: string, value: string) {
  const url = URL.createObjectURL(new Blob([value], { type: "text/plain;charset=utf-8" }));
  const anchor = document.createElement("a"); anchor.href = url; anchor.download = name; anchor.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
