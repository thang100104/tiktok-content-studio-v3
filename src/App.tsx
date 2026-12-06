import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type FormEvent,
  type ReactNode,
} from "react";
import type { User } from "@supabase/supabase-js";
import {
  authCallback,
  authIssue,
  saveRecoveredPassword,
  sendAuthEmail,
  submitCredentials,
  type AuthMode,
} from "./auth";
import {
  Activity,
  ArrowUpRight,
  CalendarDays,
  Check,
  CheckCircle2,
  ChevronRight,
  Clapperboard,
  Cloud,
  Copy,
  Download,
  Film,
  FolderOpen,
  LayoutDashboard,
  ListVideo,
  LoaderCircle,
  LogIn,
  LogOut,
  Menu,
  MoreHorizontal,
  Pause,
  Play,
  Plus,
  RefreshCw,
  Search,
  Settings2,
  ShieldCheck,
  Sparkles,
  Trash2,
  Users,
  WandSparkles,
  X,
  Zap,
} from "lucide-react";
import {
  activeStates,
  assertResult as ok,
  bytes,
  configured,
  date,
  db,
  labels,
  projectUrl,
  type Account,
  type Health,
  type Job,
  type Schedule,
  type Video,
  type Workspace,
} from "./lib";

const navigation = [
  { id: "overview", label: "Tổng quan", icon: LayoutDashboard },
  { id: "accounts", label: "Tài khoản TikTok", icon: Users },
  { id: "create", label: "Xưởng nội dung", icon: WandSparkles },
  { id: "library", label: "Kho video", icon: FolderOpen },
  { id: "calendar", label: "Lịch sản xuất", icon: CalendarDays },
  { id: "queue", label: "Hàng đợi", icon: ListVideo },
  { id: "settings", label: "Quản trị", icon: Settings2 },
];
const initialAuthCallback = authCallback(window.location.hash);
function Button({
  children,
  secondary = false,
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & { secondary?: boolean }) {
  return (
    <button className={secondary ? "button secondary" : "button"} {...props}>
      {children}
    </button>
  );
}
function Empty({
  icon: Icon = Film,
  title,
  children,
  action,
}: {
  icon?: typeof Film;
  title: string;
  children: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div className="empty">
      <div className="empty-icon">
        <Icon size={28} />
      </div>
      <h3>{title}</h3>
      <p>{children}</p>
      {action}
    </div>
  );
}
function Modal({
  title,
  children,
  onClose,
}: {
  title: string;
  children: ReactNode;
  onClose: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current!;
    d.showModal();
    return () => d.close();
  }, []);
  return (
    <dialog
      ref={ref}
      onCancel={onClose}
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="modal-head">
        <h2>{title}</h2>
        <button className="icon-button" aria-label="Đóng" onClick={onClose}>
          <X />
        </button>
      </div>
      {children}
    </dialog>
  );
}

export default function App() {
  const [page, setPage] = useState("overview"),
    [menu, setMenu] = useState(false),
    [user, setUser] = useState<User | null>(null);
  const [workspace, setWorkspace] = useState<Workspace | null>(null),
    [accounts, setAccounts] = useState<Account[]>([]),
    [jobs, setJobs] = useState<Job[]>([]),
    [videos, setVideos] = useState<Video[]>([]),
    [schedules, setSchedules] = useState<Schedule[]>([]),
    [health, setHealth] = useState<Health | null>(null);
  const [busy, setBusy] = useState(false),
    [loading, setLoading] = useState(false),
    [notice, setNotice] = useState(""),
    [error, setError] = useState(""),
    [auth, setAuth] = useState(false),
    [authError, setAuthError] = useState(""),
    [recovering, setRecovering] = useState(initialAuthCallback.recovery),
    [addAccounts, setAddAccounts] = useState(false),
    [detail, setDetail] = useState<Job | null>(null),
    [preview, setPreview] = useState<{ url: string; video: Video } | null>(
      null,
    ),
    [search, setSearch] = useState(""),
    [filter, setFilter] = useState("all");
  const [videoCount, setVideoCount] = useState(0),
    [queueCount, setQueueCount] = useState(0),
    [dailyUsage, setDailyUsage] = useState(0),
    [videoBytes, setVideoBytes] = useState(0);
  const requestSequence = useRef(0);

  useEffect(() => {
    if (!db) return;
    if (initialAuthCallback.error) {
      setAuthError(initialAuthCallback.error);
      setAuth(true);
      window.history.replaceState(null, "", window.location.pathname + window.location.search);
    }
    db.auth.getSession().then(({ data, error }) => {
      if (error) setError(authIssue(error).message);
      setUser(data.session?.user ?? null);
    });
    const { data } = db.auth.onAuthStateChange((event, session) => {
      setUser(session?.user ?? null);
      if (event === "PASSWORD_RECOVERY") {
        setAuth(false);
        setRecovering(true);
      }
      if (event === "SIGNED_OUT") setRecovering(false);
    });
    return () => data.subscription.unsubscribe();
  }, []);
  const load = useCallback(
    async (silent = false) => {
      if (!db || !user) return;
      const seq = ++requestSequence.current;
      if (!silent) setLoading(true);
      try {
        const w = ok(await db.rpc("bootstrap_workspace")).data as string;
        const start = new Date();
        start.setUTCHours(0, 0, 0, 0);
        const results = await Promise.all([
          db.from("workspaces").select("*").eq("id", w).single(),
          db
            .from("accounts")
            .select("*")
            .eq("workspace_id", w)
            .order("created_at"),
          db
            .from("jobs")
            .select("*")
            .eq("workspace_id", w)
            .order("created_at", { ascending: false })
            .limit(200),
          db
            .from("videos")
            .select("*", { count: "exact" })
            .eq("workspace_id", w)
            .order("created_at", { ascending: false })
            .limit(100),
          db
            .from("schedules")
            .select("*")
            .eq("workspace_id", w)
            .order("next_run_at")
            .limit(500),
          db
            .from("worker_health")
            .select("heartbeat_at,last_error,paused,daily_limit")
            .eq("id", 1)
            .single(),
          db
            .from("jobs")
            .select("id", { count: "exact", head: true })
            .eq("workspace_id", w)
            .eq("status", "queued"),
          db
            .from("job_attempts")
            .select("id", { count: "exact", head: true })
            .eq("workspace_id", w)
            .gte("started_at", start.toISOString()),
          db.rpc("workspace_storage_usage", { w }),
        ]);
        results.forEach(ok);
        if (seq !== requestSequence.current) return;
        setWorkspace(results[0].data as Workspace);
        setAccounts(results[1].data as Account[]);
        setJobs(results[2].data as Job[]);
        setVideos(results[3].data as Video[]);
        setVideoCount(results[3].count ?? 0);
        setSchedules(results[4].data as Schedule[]);
        setHealth(results[5].data as Health);
        setQueueCount(results[6].count ?? 0);
        setDailyUsage(results[7].count ?? 0);
        setVideoBytes(Number(results[8].data ?? 0));
      } catch (e) {
        if (seq === requestSequence.current)
          setError(e instanceof Error ? e.message : "Không tải được dữ liệu.");
      } finally {
        if (seq === requestSequence.current) setLoading(false);
      }
    },
    [user],
  );
  useEffect(() => {
    if (user) {
      void load();
      const timer = setInterval(() => {
        if (document.visibilityState === "visible") void load(true);
      }, 30000);
      return () => clearInterval(timer);
    }
    ++requestSequence.current;
    setWorkspace(null);
    setAccounts([]);
    setJobs([]);
    setVideos([]);
    setSchedules([]);
    setHealth(null);
    setQueueCount(0);
    setVideoCount(0);
    setDailyUsage(0);
    setVideoBytes(0);
    setLoading(false);
    setDetail(null);
    setPreview(null);
  }, [user, load]);
  useEffect(() => {
    if (!notice) return;
    const timer = setTimeout(() => setNotice(""), 6500);
    return () => clearTimeout(timer);
  }, [notice]);
  const act = async (task: () => Promise<void>, success?: string) => {
    setBusy(true);
    setError("");
    try {
      await task();
      if (success) setNotice(success);
      await load(true);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Có lỗi xảy ra.");
    } finally {
      setBusy(false);
    }
  };
  const requireAuth = () => {
    if (!user) {
      setAuth(true);
      return false;
    }
    return Boolean(workspace);
  };
  const goto = (value: string) => {
    setPage(value);
    setMenu(false);
    setSearch("");
    setFilter("all");
  };
  const channel = (id: string) =>
    accounts.find((a) => a.id === id)?.handle || "Kênh đã lưu";
  const controls = (j: Job) => (
    <div className="row-actions">
      <button
        className="icon-button"
        title="Chi tiết"
        onClick={() => setDetail(j)}
      >
        <MoreHorizontal size={18} />
      </button>
      {["failed", "cancelled"].includes(j.status) ? (
        <button
          className="icon-button"
          title="Thử lại"
          disabled={busy}
          onClick={() =>
            void act(async () => {
              ok(await db!.rpc("control_job", { j: j.id, action: "retry" }));
            }, "Đã đưa vào hàng đợi")
          }
        >
          <RefreshCw size={16} />
        </button>
      ) : (
        j.status !== "completed" && (
          <button
            className="icon-button"
            title="Hủy tác vụ"
            disabled={busy}
            onClick={() =>
              void act(async () => {
                ok(await db!.rpc("control_job", { j: j.id, action: "cancel" }));
              })
            }
          >
            <X size={16} />
          </button>
        )
      )}
    </div>
  );
  const jobTable = (rows: Job[]) =>
    rows.length ? (
      <div className="table-scroll">
        <table>
          <thead>
            <tr>
              <th>Nội dung</th>
              <th>Kênh</th>
              <th>Trạng thái</th>
              <th>Thời gian</th>
              <th>
                <span className="sr-only">Thao tác</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {rows.map((j) => (
              <tr key={j.id}>
                <td>
                  <div className="job-title">
                    <div className="small-thumbnail">
                      <Film size={18} />
                    </div>
                    <div>
                      <strong>{j.topic}</strong>
                      <small>
                        {j.duration}s · {j.style}
                      </small>
                    </div>
                  </div>
                </td>
                <td className="nowrap">@{channel(j.account_id)}</td>
                <td>
                  <span className={`badge ${j.status}`}>
                    {activeStates.includes(j.status) && (
                      <LoaderCircle className="spin" size={12} />
                    )}{" "}
                    {labels[j.status]}
                  </span>
                </td>
                <td className="nowrap muted">{date(j.created_at)}</td>
                <td>{controls(j)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    ) : (
      <Empty title="Chưa có tác vụ sản xuất">
        Tạo video đầu tiên hoặc đặt lịch để cloud tự xử lý.
      </Empty>
    );

  return (
    <div className="app-shell">
      {menu && (
        <div className="sidebar-overlay" onClick={() => setMenu(false)} />
      )}
      <aside className={`sidebar ${menu ? "open" : ""}`}>
        <a
          className="brand"
          href="#"
          onClick={(e) => {
            e.preventDefault();
            goto("overview");
          }}
        >
          <div className="brand-mark">
            <Clapperboard size={23} />
          </div>
          <div>
            CONTENT
            <span>
              STUDIO <b>V3</b>
            </span>
          </div>
        </a>
        <div className="workspace-switch">
          <div className="workspace-avatar">S</div>
          <div>
            <strong>{workspace?.name || "Không gian của bạn"}</strong>
            <small>Cloud Automation</small>
          </div>
          <ChevronRight size={15} />
        </div>
        <div className="nav-caption">KHÔNG GIAN LÀM VIỆC</div>
        <nav>
          {navigation.map((n) => (
            <button
              key={n.id}
              className={page === n.id ? "nav-item selected" : "nav-item"}
              onClick={() => goto(n.id)}
            >
              <n.icon size={19} />
              <span>{n.label}</span>
              {n.id === "queue" && queueCount > 0 && <b>{queueCount}</b>}
              {n.id === "create" && <span className="ai-tag">AI</span>}
            </button>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="free-card">
            <div>
              <ShieldCheck size={18} />
              <strong>Chế độ miễn phí</strong>
            </div>
            <p>Giới hạn rõ ràng. Chủ động dừng khi chạm hạn mức.</p>
            <span>Không thêm phương thức thanh toán</span>
          </div>
          <button
            className="user-card"
            onClick={() =>
              user
                ? void act(async () => {
                    ok(await db!.auth.signOut());
                  })
                : setAuth(true)
            }
          >
            <div className="user-avatar">
              {user?.email?.[0].toUpperCase() || "S"}
            </div>
            <div>
              <strong>
                {user?.email?.split("@")[0] || "Đăng nhập Studio"}
              </strong>
              <small>
                {user ? "Tài khoản Supabase" : "Kết nối không gian của bạn"}
              </small>
            </div>
            {user ? <LogOut size={17} /> : <LogIn size={17} />}
          </button>
        </div>
      </aside>
      <div className="main-shell">
        <header className="topbar">
          <div className="breadcrumb">
            <button
              className="icon-button mobile-only"
              aria-label="Mở menu"
              onClick={() => setMenu(true)}
            >
              <Menu />
            </button>
            <span>Không gian làm việc</span>
            <ChevronRight size={14} />
            <strong>{navigation.find((n) => n.id === page)?.label}</strong>
          </div>
          <div className="topbar-right">
            <span className="cloud-label">
              <Cloud size={16} /> Cloud Studio
            </span>
            <button
              className="icon-button"
              title="Làm mới dữ liệu"
              disabled={loading || !user}
              onClick={() => void load()}
            >
              <RefreshCw size={17} className={loading ? "spin" : ""} />
            </button>
            <div className="top-avatar">
              {user?.email?.[0].toUpperCase() || "S"}
            </div>
          </div>
        </header>
        <main>
          {error && (
            <div role="alert" className="alert error">
              <span>{error}</span>
              <button aria-label="Đóng thông báo" onClick={() => setError("")}>
                <X size={17} />
              </button>
            </div>
          )}
          {notice && (
            <div role="status" className="alert success">
              <CheckCircle2 size={18} />
              <span>{notice}</span>
            </div>
          )}
          {!configured && (
            <div className="alert setup">
              <Settings2 size={19} />
              <span>
                <strong>Hoàn tất kết nối Supabase.</strong> Thêm khóa
                publishable vào Cloudflare Pages để đăng nhập và sử dụng dữ liệu
                thật.
              </span>
              <button onClick={() => goto("settings")}>Xem hướng dẫn</button>
            </div>
          )}
          {configured && !user && (
            <div className="alert setup">
              <ShieldCheck size={19} />
              <span>
                Đăng nhập để quản lý các kênh và sản xuất video trong không gian
                riêng của bạn.
              </span>
              <button onClick={() => setAuth(true)}>Đăng nhập</button>
            </div>
          )}

          {page === "overview" && (
            <>
              <div className="page-heading">
                <div>
                  <div className="eyebrow">CONTENT OPERATING SYSTEM</div>
                  <h1>
                    Một studio. Mọi kênh của bạn<span>.</span>
                  </h1>
                  <p>
                    Lên ý tưởng, tự động sản xuất và quản lý nội dung tại một
                    nơi.
                  </p>
                </div>
                <Button onClick={() => goto("create")}>
                  <Plus size={18} />
                  Tạo video mới
                </Button>
              </div>
              <section className="hero-panel">
                <div className="hero-copy">
                  <span className="pill">
                    <Sparkles size={14} /> SÁNG TẠO CÙNG GEMINI
                  </span>
                  <h2>
                    Ý tưởng của bạn.
                    <br />
                    Cloud lo phần còn lại.
                  </h2>
                  <p>
                    Từ một chủ đề đến video dọc hoàn chỉnh.
                    <br />
                    Đặt lịch một lần, tiếp tục sáng tạo mỗi ngày.
                  </p>
                  <button
                    className="hero-button"
                    onClick={() => goto("create")}
                  >
                    <WandSparkles size={17} />
                    Bắt đầu sản xuất
                  </button>
                  <div className="hero-foot">
                    <Check size={13} /> Gemini AI <i /> Python + FFmpeg <i />{" "}
                    Supabase
                  </div>
                </div>
                <div className="hero-art" aria-hidden="true">
                  <div className="orbit orbit-one" />
                  <div className="orbit orbit-two" />
                  <div className="art-tag">
                    <Cloud size={14} /> CLOUD RENDER
                  </div>
                  <div className="video-stack stack-back" />
                  <div className="video-stack stack-front">
                    <div className="fake-camera" />
                    <div className="mini-wave">✦</div>
                    <span>Ý TƯỞNG NHỎ</span>
                    <strong>
                      Tạo nên
                      <br />
                      điều lớn.
                    </strong>
                    <div className="mini-play">
                      <Play size={20} fill="currentColor" />
                    </div>
                    <div className="mini-bars">
                      <i />
                      <i />
                      <i />
                      <i />
                    </div>
                    <small>9:16 · VIDEO STUDIO</small>
                  </div>
                  <div className="floating-spark">
                    <Sparkles size={22} />
                  </div>
                </div>
              </section>
              <section className="stats-grid">
                <Stat
                  icon={Users}
                  label="Tài khoản TikTok"
                  value={accounts.length}
                  detail={`${accounts.filter((a) => a.active).length} kênh đang hoạt động`}
                  tone="purple"
                />
                <Stat
                  icon={Film}
                  label="Video sẵn sàng"
                  value={videoCount}
                  detail="Lưu trong kho riêng tư"
                  tone="teal"
                />
                <Stat
                  icon={ListVideo}
                  label="Đang chờ sản xuất"
                  value={queueCount}
                  detail={`${jobs.filter((j) => activeStates.includes(j.status)).length} tác vụ đang xử lý`}
                  tone="orange"
                />
                <Stat
                  icon={CalendarDays}
                  label="Lịch đang bật"
                  value={schedules.filter((s) => s.enabled).length}
                  detail="Theo giờ Việt Nam"
                  tone="blue"
                />
              </section>
              <div className="dashboard-columns">
                <section className="panel">
                  <div className="panel-heading">
                    <div>
                      <h2>Hoạt động sản xuất</h2>
                      <p>Các tác vụ gần đây trong studio</p>
                    </div>
                    <button
                      className="text-button"
                      onClick={() => goto("queue")}
                    >
                      Xem tất cả <ChevronRight size={15} />
                    </button>
                  </div>
                  {jobTable(jobs.slice(0, 5))}
                </section>
                <section className="panel pipeline-panel">
                  <div className="panel-heading">
                    <div>
                      <h2>Quy trình tự động</h2>
                      <p>Từ ý tưởng đến thành phẩm</p>
                    </div>
                    <Zap size={18} />
                  </div>
                  <div className="pipeline">
                    {[
                      {
                        i: Sparkles,
                        t: "Viết kịch bản",
                        d: "Gemini tạo hook, nội dung, caption",
                      },
                      {
                        i: Clapperboard,
                        t: "Dựng video",
                        d: "FFmpeg · 720 × 1280 · H.264",
                      },
                      {
                        i: FolderOpen,
                        t: "Lưu vào thư viện",
                        d: "Kho riêng tư, tải về khi cần",
                      },
                    ].map((s, i) => (
                      <div className="pipeline-step" key={s.t}>
                        <div className={`pipeline-icon step-${i}`}>
                          <s.i size={20} />
                        </div>
                        <div>
                          <strong>{s.t}</strong>
                          <small>{s.d}</small>
                        </div>
                      </div>
                    ))}
                  </div>
                  <div className="worker-status">
                    <span
                      className={`status-dot ${health?.heartbeat_at ? "live" : ""}`}
                    />
                    <div>
                      <strong>
                        {health?.paused
                          ? "Cloud đang tạm dừng"
                          : health?.heartbeat_at
                            ? "Lần liên lạc gần nhất"
                            : "Chưa có tín hiệu từ worker"}
                      </strong>
                      <small>
                        {health?.heartbeat_at
                          ? date(health.heartbeat_at)
                          : "Cấu hình cloud trong trang Quản trị"}
                      </small>
                    </div>
                  </div>
                </section>
              </div>
              <div className="footnote">
                <ShieldCheck size={15} /> Dữ liệu tách biệt bằng Supabase RLS ·
                Video chỉ được xem qua liên kết có thời hạn
              </div>
            </>
          )}

          {page === "accounts" && (
            <>
              <PageTitle
                title="Mọi kênh, một không gian"
                subtitle="Quản lý hơn 20 tài khoản. Nhập nhiều kênh trong một lần."
                action={
                  <Button
                    onClick={() => {
                      if (requireAuth()) setAddAccounts(true);
                    }}
                  >
                    <Plus size={18} />
                    Thêm tài khoản
                  </Button>
                }
              />
              <SearchBox
                value={search}
                onChange={setSearch}
                placeholder="Tìm theo tên kênh hoặc chủ đề…"
              />
              {accounts.length ? (
                <div className="account-grid">
                  {accounts
                    .filter((a) =>
                      `${a.handle} ${a.niche}`
                        .toLowerCase()
                        .includes(search.toLowerCase()),
                    )
                    .map((a, i) => (
                      <section className="panel account-card" key={a.id}>
                        <div className="account-top">
                          <div className={`account-avatar color-${i % 4}`}>
                            {a.handle.slice(0, 2).toUpperCase()}
                          </div>
                          <span
                            className={`badge ${a.active ? "completed" : "cancelled"}`}
                          >
                            {a.active ? "Hoạt động" : "Tạm dừng"}
                          </span>
                        </div>
                        <h2>@{a.handle}</h2>
                        <p>{a.niche}</p>
                        <div className="account-bottom">
                          <span>
                            {videos.filter((v) => v.account_id === a.id).length}{" "}
                            video gần đây
                          </span>
                          <button
                            className="text-button"
                            disabled={busy}
                            onClick={() =>
                              void act(async () => {
                                ok(
                                  await db!
                                    .from("accounts")
                                    .update({ active: !a.active })
                                    .eq("id", a.id),
                                );
                              })
                            }
                          >
                            {a.active ? (
                              <Pause size={16} />
                            ) : (
                              <Play size={16} />
                            )}{" "}
                            {a.active ? "Tạm dừng" : "Tiếp tục"}
                          </button>
                        </div>
                      </section>
                    ))}
                </div>
              ) : (
                <section className="panel">
                  <Empty
                    icon={Users}
                    title="Kết nối hành trình sáng tạo"
                    action={
                      <Button
                        secondary
                        onClick={() => {
                          if (requireAuth()) setAddAccounts(true);
                        }}
                      >
                        <Plus size={17} />
                        Thêm kênh đầu tiên
                      </Button>
                    }
                  >
                    Lưu tên kênh và chủ đề của từng tài khoản. Không cần cung
                    cấp mật khẩu TikTok.
                  </Empty>
                </section>
              )}
              <p className="footnote">
                Danh sách kênh phục vụ sản xuất nội dung. Đăng video lên TikTok
                thực hiện thủ công sau khi duyệt.
              </p>
            </>
          )}

          {page === "create" && (
            <>
              <PageTitle
                title="Biến ý tưởng thành video"
                subtitle="Gemini viết nội dung. Python và FFmpeg hoàn thiện video trên cloud."
              />
              <ProductionForm
                accounts={accounts}
                busy={busy}
                onSubmit={(form, ids, scheduled) => {
                  if (!requireAuth()) return;
                  void act(
                    async () => {
                      if (scheduled) {
                        ok(
                          await db!
                            .from("schedules")
                            .insert(
                              ids.map((id) => ({
                                workspace_id: workspace!.id,
                                account_id: id,
                                topic: form.get("topic"),
                                style: form.get("style"),
                                duration: Number(form.get("duration")),
                                voice: form.get("voice") === "on",
                                local_time: form.get("time"),
                                timezone: "Asia/Ho_Chi_Minh",
                              })),
                            ),
                        );
                        goto("calendar");
                      } else {
                        ok(
                          await db!.rpc("enqueue_jobs", {
                            w: workspace!.id,
                            account_ids: ids,
                            topic_text: form.get("topic"),
                            style_text: form.get("style"),
                            seconds: Number(form.get("duration")),
                            with_voice: form.get("voice") === "on",
                          }),
                        );
                        goto("queue");
                      }
                    },
                    scheduled
                      ? "Đã tạo lịch sản xuất mỗi ngày"
                      : "Đã đưa vào hàng đợi cloud",
                  );
                }}
              />
            </>
          )}

          {page === "queue" && (
            <>
              <PageTitle
                title="Hàng đợi sản xuất"
                subtitle="Cloud nhận từng tác vụ, tự thử lại khi gián đoạn. Hiển thị 200 tác vụ mới nhất."
                action={
                  <Button onClick={() => goto("create")}>
                    <Plus size={18} />
                    Tạo video
                  </Button>
                }
              />
              <div className="filters">
                <SearchBox
                  value={search}
                  onChange={setSearch}
                  placeholder="Tìm chủ đề video…"
                />
                <select
                  aria-label="Lọc trạng thái"
                  value={filter}
                  onChange={(e) => setFilter(e.target.value)}
                >
                  <option value="all">Tất cả trạng thái</option>
                  {Object.entries(labels).map(([key, value]) => (
                    <option key={key} value={key}>
                      {value}
                    </option>
                  ))}
                </select>
              </div>
              <section className="panel">
                {jobTable(
                  jobs.filter(
                    (j) =>
                      (filter === "all" || j.status === filter) &&
                      j.topic.toLowerCase().includes(search.toLowerCase()),
                  ),
                )}
              </section>
            </>
          )}

          {page === "library" && (
            <>
              <PageTitle
                title="Kho ý tưởng đã thành hình"
                subtitle={`${videoCount} video trong kho · ${bytes(videoBytes)} · hiển thị 100 video mới nhất`}
              />
              <SearchBox
                value={search}
                onChange={setSearch}
                placeholder="Tìm video…"
              />
              {videos.length ? (
                <div className="video-grid">
                  {videos
                    .filter((v) =>
                      v.title.toLowerCase().includes(search.toLowerCase()),
                    )
                    .map((v, i) => (
                      <section className="panel video-card" key={v.id}>
                        <button
                          className={`video-cover cover-${i % 3}`}
                          onClick={() =>
                            void act(async () => {
                              const result = ok(
                                await db!.storage
                                  .from("studio-videos")
                                  .createSignedUrl(v.storage_path, 300),
                              );
                              setPreview({
                                url: result.data!.signedUrl,
                                video: v,
                              });
                            })
                          }
                        >
                          <span className="video-channel">
                            @{channel(v.account_id)}
                          </span>
                          <span className="cover-title">{v.title}</span>
                          <span className="cover-play">
                            <Play fill="currentColor" />
                          </span>
                          <span className="duration">{v.duration}s · 9:16</span>
                        </button>
                        <div className="video-info">
                          <h3>{v.title}</h3>
                          <p>
                            {date(v.created_at)} · {bytes(v.bytes)}
                          </p>
                          <div className="video-actions">
                            <button
                              className="text-button"
                              onClick={() =>
                                void act(async () => {
                                  const r = ok(
                                    await db!.storage
                                      .from("studio-videos")
                                      .createSignedUrl(v.storage_path, 300, {
                                        download: `studio-${v.id}.mp4`,
                                      }),
                                  );
                                  const a = document.createElement("a");
                                  a.href = r.data!.signedUrl;
                                  a.rel = "noopener";
                                  a.click();
                                })
                              }
                            >
                              <Download size={16} />
                              Tải video
                            </button>
                            <button
                              className="icon-button"
                              title="Sao chép caption"
                              onClick={() =>
                                void act(async () => {
                                  await navigator.clipboard.writeText(
                                    v.caption,
                                  );
                                }, "Đã sao chép caption")
                              }
                            >
                              <Copy size={16} />
                            </button>
                            <button
                              className="icon-button danger"
                              title="Xóa video"
                              disabled={busy}
                              onClick={() => {
                                if (
                                  window.confirm(
                                    "Xóa vĩnh viễn video này để giải phóng dung lượng?",
                                  )
                                )
                                  void act(async () => {
                                    ok(
                                      await db!.storage
                                        .from("studio-videos")
                                        .remove([v.storage_path]),
                                    );
                                    ok(
                                      await db!
                                        .from("videos")
                                        .delete()
                                        .eq("id", v.id),
                                    );
                                  }, "Đã xóa video");
                              }}
                            >
                              <Trash2 size={16} />
                            </button>
                          </div>
                        </div>
                      </section>
                    ))}
                </div>
              ) : (
                <section className="panel">
                  <Empty
                    title="Thư viện đang chờ video đầu tiên"
                    action={
                      <Button secondary onClick={() => goto("create")}>
                        <WandSparkles size={17} />
                        Tạo video đầu tiên
                      </Button>
                    }
                  >
                    Video hoàn tất sẽ xuất hiện tại đây với bản xem trước,
                    caption và nút tải xuống.
                  </Empty>
                </section>
              )}
            </>
          )}

          {page === "calendar" && (
            <>
              <PageTitle
                title="Đều đặn mỗi ngày"
                subtitle="Lịch sản xuất dùng giờ Việt Nam (UTC+7). Lịch hẹn có thể trễ khi cloud khởi động hoặc hết hạn mức."
                action={
                  <Button onClick={() => goto("create")}>
                    <Plus size={18} />
                    Đặt lịch mới
                  </Button>
                }
              />
              {schedules.length ? (
                <div className="schedule-list">
                  {schedules.map((s) => (
                    <section className="panel schedule-card" key={s.id}>
                      <div className="schedule-time">
                        <CalendarDays size={18} />
                        <strong>{s.local_time.slice(0, 5)}</strong>
                        <small>Mỗi ngày · UTC+7</small>
                      </div>
                      <div className="schedule-content">
                        <span
                          className={`badge ${s.enabled ? "completed" : "cancelled"}`}
                        >
                          {s.enabled ? "Đang bật" : "Tạm dừng"}
                        </span>
                        <h3>{s.topic}</h3>
                        <p>
                          @{channel(s.account_id)} · Tiếp theo:{" "}
                          {date(s.next_run_at)}
                        </p>
                      </div>
                      <div className="row-actions">
                        <button
                          className="icon-button"
                          title={s.enabled ? "Tạm dừng lịch" : "Bật lịch"}
                          disabled={busy}
                          onClick={() =>
                            void act(async () => {
                              ok(
                                await db!
                                  .from("schedules")
                                  .update({ enabled: !s.enabled })
                                  .eq("id", s.id),
                              );
                            })
                          }
                        >
                          {s.enabled ? <Pause size={18} /> : <Play size={18} />}
                        </button>
                        <button
                          className="icon-button danger"
                          title="Xóa lịch"
                          disabled={busy}
                          onClick={() => {
                            if (window.confirm("Xóa lịch sản xuất này?"))
                              void act(async () => {
                                ok(
                                  await db!
                                    .from("schedules")
                                    .delete()
                                    .eq("id", s.id),
                                );
                              });
                          }}
                        >
                          <Trash2 size={18} />
                        </button>
                      </div>
                    </section>
                  ))}
                </div>
              ) : (
                <section className="panel">
                  <Empty
                    icon={CalendarDays}
                    title="Dành thời gian cho ý tưởng lớn"
                  >
                    Tạo lịch mỗi ngày cho từng kênh. Supabase Cron đưa video vào
                    hàng đợi ngay cả khi máy tính tắt.
                  </Empty>
                </section>
              )}
            </>
          )}

          {page === "settings" && (
            <>
              <PageTitle
                title="Điều hành studio"
                subtitle="Kết nối dịch vụ, kiểm soát hạn mức và bảo vệ dữ liệu."
              />
              <div className="settings-grid">
                <section className="panel settings-panel">
                  <h2>
                    <Settings2 size={20} />
                    Không gian làm việc
                  </h2>
                  <form
                    onSubmit={(e) => {
                      e.preventDefault();
                      if (!requireAuth()) return;
                      const f = new FormData(e.currentTarget);
                      void act(async () => {
                        ok(
                          await db!
                            .from("workspaces")
                            .update({
                              name: String(f.get("name")),
                              daily_limit: Number(f.get("daily_limit")),
                            })
                            .eq("id", workspace!.id),
                        );
                      }, "Đã lưu cài đặt");
                    }}
                  >
                    <label>
                      Tên studio
                      <input
                        key={workspace?.name}
                        name="name"
                        defaultValue={workspace?.name || "Studio của tôi"}
                        maxLength={100}
                        required
                      />
                    </label>
                    <label>
                      Lượt xử lý tối đa / ngày (UTC)
                      <input
                        key={workspace?.daily_limit}
                        name="daily_limit"
                        type="number"
                        min={1}
                        max={30}
                        defaultValue={workspace?.daily_limit || 10}
                        required
                      />
                    </label>
                    <p className="field-help">
                      Đã dùng {dailyUsage} lượt hôm nay. Mỗi lần thử lại cũng
                      tính một lượt. Giới hạn chung của worker:{" "}
                      {health?.daily_limit || 20} lượt/ngày.
                    </p>
                    <Button disabled={busy}>Lưu cài đặt</Button>
                  </form>
                  <hr />
                  <Button
                    secondary
                    disabled={busy || !workspace}
                    onClick={() =>
                      void act(
                        async () => {
                          ok(
                            await db!
                              .from("workspaces")
                              .update({ paused: !workspace!.paused })
                              .eq("id", workspace!.id),
                          );
                        },
                        workspace?.paused
                          ? "Đã tiếp tục sản xuất"
                          : "Đã tạm dừng nhận tác vụ mới",
                      )
                    }
                  >
                    {workspace?.paused ? (
                      <Play size={17} />
                    ) : (
                      <Pause size={17} />
                    )}{" "}
                    {workspace?.paused
                      ? "Tiếp tục sản xuất"
                      : "Tạm dừng sản xuất"}
                  </Button>
                </section>
                <section className="panel settings-panel">
                  <h2>
                    <Activity size={20} />
                    Tình trạng kết nối
                  </h2>
                  <Service
                    name="Supabase Auth & Database"
                    status={
                      configured
                        ? "Đã cấu hình khóa công khai"
                        : "Cần khóa publishable"
                    }
                    good={configured}
                  />
                  <Service
                    name="Python + FFmpeg"
                    status={
                      health?.heartbeat_at
                        ? `Gần nhất: ${date(health.heartbeat_at)}`
                        : "Chưa nhận heartbeat"
                    }
                    good={Boolean(health?.heartbeat_at)}
                  />
                  <Service
                    name="Gemini AI"
                    status="Khóa riêng nằm trong Render Secrets"
                  />
                  <Service
                    name="Cloudflare Pages"
                    status="Giao diện tĩnh · triển khai từ GitHub"
                  />
                  <div className="quota-card">
                    <strong>Dung lượng video: {bytes(videoBytes)}</strong>
                    <p>
                      Worker dừng khi tổng storage của dự án gần 750 MB. Tải về
                      và xóa video cũ để tiếp tục.
                    </p>
                  </div>
                  {health?.last_error && (
                    <div className="alert error">{health.last_error}</div>
                  )}
                </section>
                <section className="panel settings-panel setup-instructions">
                  <h2>
                    <ShieldCheck size={20} />
                    Cấu hình triển khai
                  </h2>
                  <ol>
                    <li>
                      <strong>Supabase</strong>
                      <p>
                        Áp dụng hai migration trong thư mục{" "}
                        <code>supabase/migrations</code>. Bật Email Auth, đặt
                        Site URL bằng địa chỉ Pages. Dùng Free plan.
                      </p>
                    </li>
                    <li>
                      <strong>Cloudflare Pages</strong>
                      <p>
                        Build: <code>npm run build</code> · Output:{" "}
                        <code>dist</code>. Thêm <code>VITE_SUPABASE_URL</code>{" "}
                        và <code>VITE_SUPABASE_PUBLISHABLE_KEY</code>, sau đó
                        triển khai lại.
                      </p>
                    </li>
                    <li>
                      <strong>Render Free</strong>
                      <p>
                        Tạo Docker Web Service theo <code>render.yaml</code>.
                        Thêm service role key, Gemini API key và worker secret
                        vào Secrets. Chỉ xác nhận{" "}
                        <code>FREE_TIER_CONFIRMED=true</code> sau khi kiểm tra
                        Gemini chưa bật billing.
                      </p>
                    </li>
                    <li>
                      <strong>Tự động hóa trên cloud</strong>
                      <p>
                        Thêm URL worker và worker secret vào Supabase Vault,
                        chạy <code>supabase/enable_cloud.sql</code>. Cron chỉ
                        đánh thức worker khi có video đến hạn.
                      </p>
                    </li>
                  </ol>
                  <p className="field-help">
                    Project: <code>{projectUrl.replace("https://", "")}</code>.
                    Khóa service role và Gemini không được đưa vào giao diện
                    hoặc GitHub.
                  </p>
                </section>
                <section className="panel settings-panel">
                  <h2>
                    <Cloud size={20} />
                    Cam kết chi phí 0 đồng
                  </h2>
                  <p>
                    Không thêm thẻ, không bật billing hoặc nâng cấp dịch vụ. Nếu
                    hệ thống yêu cầu thẻ để xác minh, dừng cấu hình tại bước đó.
                  </p>
                  <div className="note">
                    Quản lý hơn 20 kênh không đồng nghĩa dựng hàng loạt không
                    giới hạn. Free tier có hạn mức, có thể ngủ hoặc bị tạm dừng.
                    Hệ thống lưu hàng đợi để tiếp tục sau.
                  </div>
                  <p>
                    GitHub Actions chỉ chạy CI/CD. Bộ dựng video xử lý trên
                    Render theo yêu cầu HTTP được xác thực.
                  </p>
                  <p>
                    Giọng đọc tiếng Việt dùng espeak-ng offline; chất lượng
                    giọng tổng hợp cơ bản. Video dùng nền đồ họa chuyển động và
                    chữ do ứng dụng dựng.
                  </p>
                  <p className="field-help">
                    Đăng TikTok: tải video, xem lại nội dung rồi đăng thủ công.
                    Studio không lưu mật khẩu hay cookie TikTok.
                  </p>
                </section>
              </div>
            </>
          )}
        </main>
        <footer>
          CONTENT STUDIO <b>V3</b>
          <span>Được xây cho những ý tưởng không ngừng.</span>
          <span>VI · GMT+7</span>
        </footer>
      </div>
      {auth && !recovering && (
        <AuthModal
          initialError={authError}
          onClose={() => { setAuth(false); setAuthError(""); }}
          onSuccess={setNotice}
        />
      )}
      {recovering && (
        <PasswordRecoveryModal
          onClose={() => setRecovering(false)}
          onSuccess={setNotice}
        />
      )}
      {addAccounts && (
        <Modal
          title="Thêm tài khoản TikTok"
          onClose={() => setAddAccounts(false)}
        >
          <form
            onSubmit={(e) => {
              e.preventDefault();
              const f = new FormData(e.currentTarget);
              const handles = [
                ...new Set(
                  String(f.get("handles"))
                    .split(/[\s,;]+/)
                    .map((s) => s.replace(/^@/, "").trim())
                    .filter(Boolean),
                ),
              ];
              if (handles.length > 100) {
                setError("Nhập tối đa 100 kênh mỗi lần.");
                return;
              }
              if (handles.some((h) => !/^[A-Za-z0-9_.]{2,24}$/.test(h))) {
                setError(
                  "Tên kênh cần 2–24 ký tự: chữ, số, dấu chấm hoặc gạch dưới.",
                );
                return;
              }
              void act(async () => {
                ok(
                  await db!.from("accounts").upsert(
                    handles.map((handle) => ({
                      workspace_id: workspace!.id,
                      handle,
                      niche: String(f.get("niche")),
                    })),
                    {
                      onConflict: "workspace_id,handle",
                      ignoreDuplicates: true,
                    },
                  ),
                );
                setAddAccounts(false);
              }, "Đã lưu các kênh; tên trùng được bỏ qua");
            }}
          >
            <label>
              Tên kênh, mỗi dòng một tài khoản
              <textarea
                name="handles"
                rows={6}
                placeholder={"@kenh_cua_ban\n@kenh_thu_hai"}
                required
              />
            </label>
            <label>
              Chủ đề chung
              <input
                name="niche"
                placeholder="Ví dụ: Kiến thức, đời sống, du lịch"
                maxLength={120}
                required
              />
            </label>
            <p className="field-help">
              Nhập tối đa 100 kênh một lần. Không cần mật khẩu TikTok.
            </p>
            <Button disabled={busy}>
              {busy ? (
                <LoaderCircle className="spin" size={17} />
              ) : (
                <Plus size={17} />
              )}
              Lưu tài khoản
            </Button>
          </form>
        </Modal>
      )}
      {detail && (
        <Modal title="Chi tiết sản xuất" onClose={() => setDetail(null)}>
          <span className={`badge ${detail.status}`}>
            {labels[detail.status]}
          </span>
          <h3>{detail.topic}</h3>
          <p>
            {detail.step} · Đã thử {detail.attempts} lần
          </p>
          {detail.error && <div className="alert error">{detail.error}</div>}
          {detail.script ? (
            <pre className="script-view">
              {JSON.stringify(detail.script, null, 2)}
            </pre>
          ) : (
            <p className="muted">
              Kịch bản sẽ xuất hiện sau khi Gemini hoàn thành.
            </p>
          )}
        </Modal>
      )}
      {preview && (
        <Modal title={preview.video.title} onClose={() => setPreview(null)}>
          <video
            className="player"
            controls
            autoPlay
            playsInline
            src={preview.url}
          />
          <p className="caption-text">{preview.video.caption}</p>
          <p className="field-help">
            Liên kết xem có hiệu lực 5 phút. Mở lại video để tạo liên kết mới.
          </p>
        </Modal>
      )}
    </div>
  );
}

function Stat({
  icon: Icon,
  label,
  value,
  detail,
  tone,
}: {
  icon: typeof Film;
  label: string;
  value: number;
  detail: string;
  tone: string;
}) {
  return (
    <div className="panel stat">
      <div className="stat-label">
        {label}
        <div className={`stat-icon ${tone}`}>
          <Icon size={19} />
        </div>
      </div>
      <strong>{value.toLocaleString("vi-VN")}</strong>
      <small>{detail}</small>
    </div>
  );
}
function PageTitle({
  title,
  subtitle,
  action,
}: {
  title: string;
  subtitle: string;
  action?: ReactNode;
}) {
  return (
    <div className="page-heading">
      <div>
        <div className="eyebrow">CONTENT STUDIO / V3</div>
        <h1>{title}</h1>
        <p>{subtitle}</p>
      </div>
      {action}
    </div>
  );
}
function SearchBox({
  value,
  onChange,
  placeholder,
}: {
  value: string;
  onChange: (v: string) => void;
  placeholder: string;
}) {
  return (
    <div className="search-box">
      <Search size={18} />
      <input
        type="search"
        aria-label={placeholder}
        placeholder={placeholder}
        value={value}
        onChange={(e) => onChange(e.target.value)}
      />
    </div>
  );
}
function Service({
  name,
  status,
  good = false,
}: {
  name: string;
  status: string;
  good?: boolean;
}) {
  return (
    <div className="service">
      <div className={`service-icon ${good ? "good" : ""}`}>
        {good ? <CheckCircle2 size={19} /> : <Cloud size={19} />}
      </div>
      <div>
        <strong>{name}</strong>
        <small>{status}</small>
      </div>
    </div>
  );
}
function ProductionForm({
  accounts,
  busy,
  onSubmit,
}: {
  accounts: Account[];
  busy: boolean;
  onSubmit: (f: FormData, ids: string[], scheduled: boolean) => void;
}) {
  const [selected, setSelected] = useState<string[]>([]),
    [scheduled, setScheduled] = useState(false),
    [topic, setTopic] = useState("");
  const available = accounts.filter((a) => a.active);
  return (
    <div className="creation-layout">
      <form
        className="panel production-form"
        onSubmit={(e) => {
          e.preventDefault();
          onSubmit(new FormData(e.currentTarget), selected, scheduled);
        }}
      >
        <div className="section-kicker">
          <Sparkles size={17} /> THIẾT KẾ NỘI DUNG
        </div>
        <label>
          Hôm nay bạn muốn kể điều gì?
          <textarea
            name="topic"
            rows={4}
            minLength={3}
            maxLength={1000}
            required
            value={topic}
            onChange={(e) => setTopic(e.target.value)}
            placeholder="Ví dụ: 3 thói quen buổi sáng giúp bạn bắt đầu ngày mới nhiều năng lượng hơn…"
          />
        </label>
        <div className="form-two">
          <label>
            Phong cách
            <select name="style">
              <option>Chia sẻ kiến thức</option>
              <option>Kể chuyện gần gũi</option>
              <option>Mẹo nhanh thực tế</option>
              <option>Truyền cảm hứng</option>
            </select>
          </label>
          <label>
            Thời lượng
            <select name="duration">
              <option value="15">15 giây</option>
              <option value="30">30 giây</option>
              <option value="45">45 giây</option>
              <option value="60">60 giây</option>
            </select>
          </label>
        </div>
        <label className="check-label">
          <input type="checkbox" name="voice" defaultChecked />
          <span>
            Giọng đọc tiếng Việt offline
            <small>espeak-ng · Không dùng API giọng đọc trả phí</small>
          </span>
        </label>
        <div className="form-section">
          <div className="section-heading">
            <h3>
              Chọn tài khoản <span>({selected.length})</span>
            </h3>
            <button
              type="button"
              className="text-button"
              onClick={() =>
                setSelected(
                  selected.length === available.length
                    ? []
                    : available.map((a) => a.id),
                )
              }
            >
              {selected.length === available.length ? "Bỏ chọn" : "Chọn tất cả"}
            </button>
          </div>
          {available.length ? (
            <div className="channel-picker">
              {available.map((a) => (
                <label
                  className={
                    selected.includes(a.id)
                      ? "channel-chip checked"
                      : "channel-chip"
                  }
                  key={a.id}
                >
                  <input
                    type="checkbox"
                    checked={selected.includes(a.id)}
                    onChange={(e) =>
                      setSelected(
                        e.target.checked
                          ? [...selected, a.id]
                          : selected.filter((i) => i !== a.id),
                      )
                    }
                  />
                  @{a.handle}
                </label>
              ))}
            </div>
          ) : (
            <p className="note">
              Thêm tài khoản ở mục Tài khoản TikTok trước khi tạo video.
            </p>
          )}
        </div>
        <div className="form-section">
          <label className="check-label">
            <input
              type="checkbox"
              checked={scheduled}
              onChange={(e) => setScheduled(e.target.checked)}
            />
            <span>
              Sản xuất tự động mỗi ngày
              <small>Cùng chủ đề, kịch bản mới theo từng lượt chạy</small>
            </span>
          </label>
          {scheduled && (
            <label>
              Giờ sản xuất (Việt Nam)
              <input name="time" type="time" defaultValue="08:00" required />
            </label>
          )}
        </div>
        <div className="form-submit">
          <p>{selected.length || 0} video / lượt · Tỷ lệ 9:16</p>
          <Button disabled={busy || !selected.length}>
            {busy ? (
              <LoaderCircle className="spin" size={17} />
            ) : scheduled ? (
              <CalendarDays size={17} />
            ) : (
              <WandSparkles size={17} />
            )}{" "}
            {scheduled ? "Lưu lịch sản xuất" : "Bắt đầu sản xuất"}
          </Button>
        </div>
      </form>
      <aside className="creation-aside">
        <div className="phone-preview">
          <div className="fake-camera" />
          <span className="preview-label">BẢN XEM BỐ CỤC</span>
          <Sparkles size={38} />
          <h2>{topic || "Ý tưởng của bạn bắt đầu từ đây."}</h2>
          <div className="preview-line" />
          <p>
            Video dọc 720 × 1280
            <br />
            Chữ tiếng Việt · Giọng đọc offline
          </p>
          <span className="preview-bottom">CONTENT STUDIO V3</span>
        </div>
        <p className="field-help">
          Đây là bản xem bố cục. Video thực sẽ được dựng từ kịch bản Gemini và
          lưu vào kho.
        </p>
        <div className="note">
          <ShieldCheck size={18} />
          <span>
            Chỉ dùng khóa Gemini của dự án Free chưa bật billing. Hết quota, tác
            vụ sẽ chờ hoặc báo lỗi.
          </span>
        </div>
      </aside>
    </div>
  );
}
function AuthModal({
  onClose,
  onSuccess,
  initialError = "",
}: {
  onClose: () => void;
  onSuccess: (s: string) => void;
  initialError?: string;
}) {
  const [mode, setMode] = useState<AuthMode>("login"),
    [email, setEmail] = useState(""),
    [password, setPassword] = useState(""),
    [waiting, setWaiting] = useState(false),
    [error, setError] = useState(initialError),
    [message, setMessage] = useState(""),
    [confirmationNeeded, setConfirmationNeeded] = useState(false),
    [cooldown, setCooldown] = useState(0);
  const emailInput = useRef<HTMLInputElement>(null);
  const redirect = window.location.origin + "/";
  useEffect(() => {
    if (!cooldown) return;
    const timer = window.setTimeout(() => setCooldown(n => n - 1), 1000);
    return () => window.clearTimeout(timer);
  }, [cooldown]);
  function changeMode(next: AuthMode) {
    setMode(next);
    setPassword("");
    setError("");
    setMessage("");
  }
  function showError(value: unknown) {
    const issue = authIssue(value);
    setError(issue.message);
    if (issue.confirmEmail) setConfirmationNeeded(true);
    if (issue.rateLimited) setCooldown(60);
  }
  async function emailRequest(kind: "confirmation" | "recovery") {
    if (!emailInput.current?.reportValidity() || waiting || cooldown) return;
    setWaiting(true);
    setError("");
    setMessage("");
    try {
      await sendAuthEmail(db!.auth, kind, email, redirect);
      setCooldown(60);
      setMessage(kind === "confirmation"
        ? "Yêu cầu gửi lại đã được tiếp nhận. Nếu email đang chờ xác nhận, hãy kiểm tra Hộp thư đến, Spam và Quảng cáo, rồi mở liên kết mới nhất."
        : "Yêu cầu khôi phục đã được tiếp nhận. Nếu email có tài khoản, hãy mở liên kết trong thư mới nhất để đặt mật khẩu mới. Kiểm tra cả Spam và Quảng cáo.");
    } catch (value) {
      showError(value);
    } finally {
      setWaiting(false);
    }
  }
  return (
    <Modal
      title={mode === "signup" ? "Tạo tài khoản Studio" : mode === "recovery" ? "Khôi phục mật khẩu" : "Chào mừng trở lại"}
      onClose={onClose}
    >
      <p className="muted">
        {mode === "signup"
          ? "Dùng email bạn có thể mở. Bạn cần xác nhận email trước khi đăng nhập."
          : mode === "recovery"
            ? "Nhập email đã đăng ký để nhận liên kết đặt mật khẩu mới."
            : "Đăng nhập vào không gian riêng bằng email và mật khẩu đã đăng ký."}
      </p>
      {!configured ? (
        <div className="note">Studio chưa được cấu hình kết nối đăng nhập. Hãy liên hệ người quản trị.</div>
      ) : (
        <form onSubmit={async (e: FormEvent<HTMLFormElement>) => {
          e.preventDefault();
          if (waiting) return;
          if (mode === "recovery") { await emailRequest("recovery"); return; }
          setWaiting(true);
          setError("");
          setMessage("");
          try {
            const outcome = await submitCredentials(db!.auth, mode, email, password, redirect);
            if (outcome === "confirm_email") {
              setPassword("");
              setMode("login");
              setConfirmationNeeded(true);
              setCooldown(60);
              setMessage("Yêu cầu đăng ký đã được tiếp nhận. Mở email xác nhận của Supabase trước khi đăng nhập. Kiểm tra cả Spam và Quảng cáo. Nếu đã có tài khoản, dùng mật khẩu hiện tại hoặc chọn “Quên mật khẩu?”.");
            } else {
              onSuccess("Đã đăng nhập Studio.");
              onClose();
            }
          } catch (value) {
            showError(value);
          } finally {
            setWaiting(false);
          }
        }}>
          <label>
            Email
            <input ref={emailInput} name="email" type="email" autoComplete="email"
              value={email} onChange={e => {
                setEmail(e.target.value);
                setError(""); setMessage(""); setConfirmationNeeded(false);
              }} disabled={waiting} required />
          </label>
          {mode !== "recovery" && <label>
            Mật khẩu
            <input name="password" type="password"
              autoComplete={mode === "signup" ? "new-password" : "current-password"}
              value={password} onChange={e => setPassword(e.target.value)}
              minLength={mode === "signup" ? 8 : undefined} disabled={waiting} required />
          </label>}
          {message && <div role="status" className="alert success">{message}</div>}
          {error && <div role="alert" className="alert error">{error}</div>}
          {confirmationNeeded && <p className="auth-help">Chưa xác nhận email thì chưa thể đăng nhập. Hãy dùng liên kết trong thư mới nhất.</p>}
          <Button disabled={waiting || (mode === "recovery" && cooldown > 0)}>
            {waiting ? <LoaderCircle size={17} className="spin" /> : <LogIn size={17} />} {mode === "signup" ? "Tạo tài khoản" : mode === "recovery" ? "Gửi liên kết khôi phục" : "Đăng nhập"}
          </Button>
          {mode === "login" && <div className="auth-actions">
            <button type="button" className="text-button" disabled={waiting} onClick={() => changeMode("recovery")}>Quên mật khẩu?</button>
            <button type="button" className="text-button" disabled={waiting || cooldown > 0} onClick={() => emailRequest("confirmation")}>Gửi lại email xác nhận</button>
          </div>}
          {cooldown > 0 && <p role="status" className="auth-help">Có thể yêu cầu email tiếp theo sau {cooldown} giây.</p>}
          <button type="button" className="text-button auth-switch" disabled={waiting}
            onClick={() => changeMode(mode === "login" ? "signup" : "login")}>
            {mode === "login" ? "Chưa có tài khoản? Đăng ký" : "Quay lại đăng nhập"}
          </button>
        </form>
      )}
    </Modal>
  );
}

function PasswordRecoveryModal({ onClose, onSuccess }: {
  onClose: () => void;
  onSuccess: (s: string) => void;
}) {
  const [waiting, setWaiting] = useState(false), [error, setError] = useState("");
  return <Modal title="Đặt mật khẩu mới" onClose={onClose}>
    <p className="muted">Nhập mật khẩu mới cho tài khoản của bạn. Không gửi mật khẩu cho người khác.</p>
    <form onSubmit={async e => {
      e.preventDefault();
      if (waiting) return;
      const form = e.currentTarget;
      const values = new FormData(form);
      setWaiting(true); setError("");
      try {
        await saveRecoveredPassword(db!.auth, String(values.get("password")), String(values.get("confirmation")));
        form.reset();
        onSuccess("Đã đổi mật khẩu. Bạn có thể tiếp tục sử dụng Studio.");
        onClose();
      } catch (value) { setError(authIssue(value).message); }
      finally { setWaiting(false); }
    }}>
      <label>Mật khẩu mới<input name="password" type="password" autoComplete="new-password" minLength={8} disabled={waiting} required /></label>
      <label>Nhập lại mật khẩu mới<input name="confirmation" type="password" autoComplete="new-password" minLength={8} disabled={waiting} required /></label>
      {error && <div role="alert" className="alert error">{error}</div>}
      <Button disabled={waiting}>{waiting && <LoaderCircle className="spin" size={17} />} Lưu mật khẩu mới</Button>
    </form>
  </Modal>;
}
