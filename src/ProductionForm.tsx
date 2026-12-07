import { useState } from "react";
import { CalendarDays, Clapperboard, LoaderCircle, Sparkles, WandSparkles } from "lucide-react";
import type { Account } from "./lib";
import { templates, v4Enabled } from "./production";

export default function ProductionForm({ accounts, busy, onSubmit }: {
  accounts: Account[]; busy: boolean; onSubmit: (f: FormData, ids: string[], scheduled: boolean) => void;
}) {
  const [selected, setSelected] = useState<string[]>([]), [scheduled, setScheduled] = useState(false);
  const [template, setTemplate] = useState("cosmos"), [duration, setDuration] = useState("30"), [copies, setCopies] = useState(1);
  const available = accounts.filter(a => a.active);
  const current = templates.find(t => t.id === template)!;
  return <div className="creation-layout pro-layout">
    <form className="panel production-form" onSubmit={e => {
      e.preventDefault(); if (!v4Enabled) return;
      onSubmit(new FormData(e.currentTarget), selected, scheduled);
    }}>
      <div className="section-kicker"><Sparkles size={18} /> AI VIDEO PRO / V4</div>
      {!v4Enabled && <div className="note">Bản V4 đang chờ nghiệm thu và phê duyệt cập nhật database. Bạn có thể chọn cấu hình; việc gửi sản xuất V4 sẽ mở sau khi triển khai được duyệt.</div>}
      <fieldset className="template-fieldset"><legend>Chọn mẫu video</legend>
        <div className="template-grid">{templates.map(t => <label key={t.id} className={`template-card ${template === t.id ? "selected" : ""}`} style={{ "--template-accent": t.accent } as React.CSSProperties}>
          <input type="radio" name="template" value={t.id} checked={template === t.id} onChange={() => setTemplate(t.id)} />
          <Clapperboard size={21} /><strong>{t.name}</strong><small>{t.tone}</small>
        </label>)}</div>
      </fieldset>
      <label>Chủ đề hoặc định hướng của kênh
        <textarea name="topic" rows={3} minLength={3} maxLength={1000} required placeholder="Điều gì xảy ra nếu Mặt Trời đột nhiên biến mất?" />
      </label>
      <label className="check-label"><input type="checkbox" name="auto_idea" defaultChecked /><span>Tự chọn góc nhìn mới<small>Gemini tham khảo chủ đề kênh và 40 tiêu đề gần nhất để hạn chế lặp lại.</small></span></label>
      <input type="hidden" name="style" value={current.name} />
      <div className="form-two">
        <label>Thời lượng<select name="duration" value={duration} onChange={e => setDuration(e.target.value)}>{[15,30,45,60,90].map(n => <option key={n} value={n}>{n} giây</option>)}</select></label>
        <label>Độ phân giải<select name="resolution"><option value="auto">Tự động · ưu tiên 1080p</option><option value="1080">1080 × 1920 · có giảm tự động</option><option value="720">720 × 1280 · tiết kiệm tài nguyên</option></select></label>
        <label>Giọng đọc<select name="voice_id"><option value="female">Nữ · Piper neural tiếng Việt</option><option value="male">Nam · eSpeak dự phòng, giọng cơ bản</option><option value="espeak">eSpeak · giọng cơ bản</option></select></label>
        <label>Tốc độ đọc<select name="speed" defaultValue="1"><option value="0.8">Chậm · 0,8×</option><option value="1">Tự nhiên · 1×</option><option value="1.1">Nhanh vừa · 1,1×</option><option value="1.2">Nhanh · 1,2×</option></select></label>
        <label>Phong cách kể<select name="narrative"><option value="documentary">Thuyết minh</option><option value="mystery">Bí ẩn</option><option value="story">Kể chuyện</option><option value="knowledge">Chia sẻ kiến thức</option></select></label>
        <label>Nguồn hình ảnh<select name="media_source"><option value="auto">Tự động · ưu tiên footage</option><option value="nasa">NASA · danh mục đã kiểm tra</option><option value="commons">Wikimedia Commons</option><option value="pexels">Pexels · cần khóa server</option><option value="pixabay">Pixabay · cần khóa server</option></select></label>
      </div>
      <div className="form-two">
        <label className="check-label"><input type="checkbox" name="voice" defaultChecked /><span>Bật giọng đọc</span></label>
        <label className="check-label"><input type="checkbox" name="music" defaultChecked /><span>Nhạc nền & hiệu ứng nhẹ</span></label>
        <label className="check-label"><input type="checkbox" name="subtitles" defaultChecked /><span>Phụ đề động<small>Xuất kèm SRT và ASS.</small></span></label>
      </div>
      <label>Tài liệu tham khảo (tối đa 3 URL)
        <textarea name="reference_urls" rows={2} placeholder="https://science.nasa.gov/sun/facts/" />
      </label>
      <p className="field-help">Mẫu thông tin thực tế cần bài từ NASA, ESA, NOAA, NIST hoặc WHO để đối chiếu. Chủ đề Mặt Trời có sẵn bộ nguồn NASA. Mọi video vẫn cần bạn duyệt trước khi đăng.</p>
      <div className="form-section">
        <div className="section-heading"><h3>Chọn kênh ({selected.length})</h3><button className="text-button" type="button" onClick={() => setSelected(selected.length === available.length ? [] : available.map(a => a.id))}>{selected.length === available.length ? "Bỏ chọn" : "Chọn tất cả"}</button></div>
        {available.length ? <div className="channel-picker">{available.map(a => <label key={a.id} className={`channel-chip ${selected.includes(a.id) ? "checked" : ""}`}><input type="checkbox" checked={selected.includes(a.id)} onChange={e => setSelected(e.target.checked ? [...selected,a.id] : selected.filter(id => id !== a.id))} />@{a.handle}</label>)}</div> : <p className="note">Thêm kênh tại mục Tài khoản TikTok trước khi tạo video.</p>}
      </div>
      <div className="form-section">
        <label className="check-label"><input type="checkbox" checked={scheduled} onChange={e => setScheduled(e.target.checked)} /><span>Sản xuất tự động mỗi ngày<small>Lịch riêng cho từng kênh, tiếp tục trên cloud khi máy tính tắt.</small></span></label>
        {scheduled ? <label>Giờ Việt Nam<input name="time" type="time" defaultValue="08:00" required /></label> : <label>Số video mỗi kênh<select name="copies" value={copies} onChange={e => setCopies(Number(e.target.value))}>{[1,2,3,4,5].map(n => <option key={n} value={n}>{n} video</option>)}</select></label>}
      </div>
      <div className="form-submit"><p>{selected.length * (scheduled ? 1 : copies)} video / lượt · {duration}s · 9:16 · 30 FPS</p><button className="button" disabled={busy || !selected.length || !v4Enabled}>{busy ? <LoaderCircle className="spin" size={18} /> : scheduled ? <CalendarDays size={18} /> : <WandSparkles size={18} />}{scheduled ? "Lưu lịch sản xuất" : "Bắt đầu sản xuất"}</button></div>
    </form>
    <aside className="creation-aside pro-aside"><section className="panel settings-panel"><Clapperboard size={30} /><h2>{current.name}</h2><p>Footage theo từng cảnh, giọng Việt, phụ đề theo cụm và nhạc nền {current.music === "mystery" ? "bí ẩn" : "theo mẫu"}.</p><ul className="pro-checklist"><li>Hook trong 3 giây đầu</li><li>Video dọc H.264 + AAC</li><li>Chuyển cảnh nhẹ và Ken Burns</li><li>Nguồn và giấy phép kèm thành phẩm</li><li>Duyệt nội dung trước khi đăng</li></ul></section><p className="note">Render Free có thể ngủ hoặc hết hạn mức. Hàng đợi giữ công việc để tiếp tục; 1080p tự giảm xuống 720p khi RAM dưới 768 MB.</p></aside>
  </div>;
}
