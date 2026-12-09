import { useEffect, useMemo, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  Check,
  Copy,
  Database,
  Download,
  HardDriveDownload,
  KeyRound,
  Loader2,
  Plus,
  RotateCcw,
  Save,
  Trash2,
  User,
} from "lucide-react";
import {
  api,
  BackupItem,
  Domain,
  Rule,
  SettingsPayload,
  SystemInfo,
} from "../lib/api";
import { Badge, Card, Field, PageHeader, SectionTitle, Skeleton, Toggle } from "../components/ui";
import { useToast } from "../components/Toast";

const TABS = [
  { key: "profile", label: "基本信息" },
  { key: "schedule", label: "作息模板" },
  { key: "planning", label: "规划偏好" },
  { key: "domains", label: "领域" },
  { key: "rules", label: "个人规则" },
  { key: "ai", label: "AI 配置" },
  { key: "data", label: "数据与备份" },
];

const WEEKDAYS = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"];

function bytes(n: number) {
  if (n < 1024) return n + " B";
  if (n < 1024 * 1024) return (n / 1024).toFixed(1) + " KB";
  return (n / 1024 / 1024).toFixed(2) + " MB";
}

export default function SettingsPage() {
  const [tab, setTab] = useState("profile");
  const qc = useQueryClient();
  const toast = useToast();

  const settingsQuery = useQuery({
    queryKey: ["settings"],
    queryFn: () => api.get<SettingsPayload>("/settings"),
  });
  const infoQuery = useQuery({
    queryKey: ["system-info"],
    queryFn: () => api.get<SystemInfo>("/system/info"),
  });

  const refresh = async () => {
    await qc.invalidateQueries({ queryKey: ["settings"] });
    await qc.invalidateQueries({ queryKey: ["dashboard"] });
  };

  return (
    <div className="animate-in">
      <PageHeader
        title="设置"
        description="这里的每一项都是初始配置，随时可以改。改完立即生效，不需要重启。"
      />

      <div className="grid grid-cols-1 lg:grid-cols-[180px_1fr] gap-4 items-start">
        <div className="card p-1.5 lg:sticky lg:top-[72px] flex lg:flex-col gap-1 overflow-x-auto">
          {TABS.map((t) => (
            <button
              key={t.key}
              onClick={() => setTab(t.key)}
              className={
                "h-9 px-3 rounded-lg text-[13px] text-left whitespace-nowrap transition " +
                (tab === t.key
                  ? "bg-slate-100 text-slate-900 font-medium"
                  : "text-slate-500 hover:bg-slate-50 hover:text-slate-700")
              }
            >
              {t.label}
            </button>
          ))}
        </div>

        <div className="min-w-0">
          {settingsQuery.isLoading || !settingsQuery.data ? (
            <Card>
              <Skeleton className="h-5 w-40 mb-4" />
              <Skeleton className="h-9 w-full mb-3" />
              <Skeleton className="h-9 w-full mb-3" />
              <Skeleton className="h-9 w-2/3" />
            </Card>
          ) : (
            <>
              {tab === "profile" && (
                <ProfileSection settings={settingsQuery.data} onSaved={refresh} />
              )}
              {tab === "schedule" && (
                <ScheduleSection settings={settingsQuery.data} onSaved={refresh} />
              )}
              {tab === "planning" && (
                <PlanningSection settings={settingsQuery.data} onSaved={refresh} />
              )}
              {tab === "domains" && <DomainsSection onSaved={refresh} />}
              {tab === "rules" && (
                <RulesSection settings={settingsQuery.data} onSaved={refresh} />
              )}
              {tab === "ai" && <AiSection settings={settingsQuery.data} onSaved={refresh} />}
              {tab === "data" && <DataSection info={infoQuery.data} />}
            </>
          )}
        </div>
      </div>
    </div>
  );
}

// ---------------- 基本信息 ----------------
function ProfileSection(props: { settings: SettingsPayload; onSaved: () => Promise<void> }) {
  const toast = useToast();
  const [name, setName] = useState(props.settings.profile.name);
  const [workdays, setWorkdays] = useState<number[]>(props.settings.work.workdays);
  const [saving, setSaving] = useState(false);

  const dirty =
    name !== props.settings.profile.name ||
    workdays.join(",") !== props.settings.work.workdays.join(",");

  const toggleDay = (idx: number) => {
    setWorkdays((prev) =>
      prev.includes(idx) ? prev.filter((d) => d !== idx) : [...prev, idx].sort()
    );
  };

  const save = async () => {
    setSaving(true);
    try {
      await api.put("/settings/profile", { name: name.trim() || "我" });
      await api.put("/settings/work", {
        workdays,
        weekend: [0, 1, 2, 3, 4, 5, 6].filter((d) => !workdays.includes(d)),
      });
      await props.onSaved();
      toast.success("已保存");
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <Card>
      <SectionTitle hint="只影响界面称呼，不影响数据">基本信息</SectionTitle>
      <div className="grid sm:grid-cols-2 gap-4">
        <Field label="怎么称呼你">
          <input className="input" value={name} onChange={(e) => setName(e.target.value)} />
        </Field>
        <Field label="时区" hint="首期固定为本地时间，暂不可改">
          <input className="input bg-slate-50 text-slate-500" value={props.settings.profile.timezone} disabled />
        </Field>
      </div>

      <div className="mt-5">
        <span className="label">工作日</span>
        <div className="flex flex-wrap gap-2">
          {WEEKDAYS.map((d, idx) => {
            const active = workdays.includes(idx);
            return (
              <button
                key={d}
                onClick={() => toggleDay(idx)}
                className={
                  "h-8 px-3 rounded-lg text-[13px] border transition " +
                  (active
                    ? "bg-indigo-50 border-indigo-300 text-indigo-700"
                    : "bg-white border-[#c6c6c6] text-slate-500 hover:border-slate-300")
                }
              >
                {active && <Check size={12} className="inline mr-1 -mt-0.5" />}
                {d}
              </button>
            );
          })}
        </div>
        <p className="text-[12px] text-slate-500 mt-2">
          休息日默认保留家庭、伴侣与自由活动时间，不会自动排满学习任务。
        </p>
      </div>

      <SaveBar dirty={dirty} saving={saving} onSave={save} />
    </Card>
  );
}

// ---------------- 作息模板 ----------------
const TIME_FIELDS: { key: string; label: string; hint?: string }[] = [
  { key: "wake", label: "起床" },
  { key: "leave_home", label: "出门" },
  { key: "arrive_office", label: "到公司" },
  { key: "breakfast_end", label: "早餐结束" },
  { key: "lunch_start", label: "午休开始" },
  { key: "lunch_end", label: "下午工作开始" },
  { key: "work_end", label: "正常下班" },
  { key: "home_arrive", label: "到家" },
  { key: "dinner_end", label: "晚餐结束" },
  { key: "free_start", label: "个人时间开始" },
  { key: "free_end", label: "个人时间结束" },
  { key: "wash_before", label: "洗漱" },
];

function ScheduleSection(props: { settings: SettingsPayload; onSaved: () => Promise<void> }) {
  const toast = useToast();
  const initial = props.settings.schedule;
  const [form, setForm] = useState<Record<string, string | number>>({ ...initial });
  const [saving, setSaving] = useState(false);

  const dirty = useMemo(
    () => TIME_FIELDS.some((f) => form[f.key] !== (initial as unknown as Record<string, string>)[f.key]),
    [form, initial]
  );

  const save = async () => {
    setSaving(true);
    try {
      await api.put("/settings/schedule", form);
      await props.onSaved();
      toast.success("作息模板已保存");
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <Card>
      <SectionTitle hint="Phase 3 会把这些时间一键铺进日历">作息模板</SectionTitle>
      <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3.5">
        {TIME_FIELDS.map((f) => (
          <Field key={f.key} label={f.label}>
            <input
              type="time"
              className="input"
              value={String(form[f.key] || "00:00")}
              onChange={(e) => setForm({ ...form, [f.key]: e.target.value })}
            />
          </Field>
        ))}
      </div>
      <div className="mt-4 grid sm:grid-cols-2 gap-3.5">
        <Field label="下班前收尾用时（分钟）" hint="默认 10 分钟，用于结束工作状态">
          <input
            type="number"
            min={0}
            max={60}
            className="input"
            value={Number(form.shutdown_minutes ?? 10)}
            onChange={(e) => setForm({ ...form, shutdown_minutes: Number(e.target.value) })}
          />
        </Field>
      </div>
      <p className="text-[12px] text-slate-500 mt-3 leading-relaxed">
        这些只是参考值，不是硬性要求。实际下班时间浮动、临时加班都由你在日历里手动调整。
      </p>
      <SaveBar dirty={dirty} saving={saving} onSave={save} />
    </Card>
  );
}

// ---------------- 规划偏好 ----------------
function PlanningSection(props: { settings: SettingsPayload; onSaved: () => Promise<void> }) {
  const toast = useToast();
  const initial = props.settings.planning;
  const [form, setForm] = useState({ ...initial });
  const [saving, setSaving] = useState(false);
  const dirty = JSON.stringify(form) !== JSON.stringify(initial);

  const save = async () => {
    setSaving(true);
    try {
      await api.put("/settings/planning", form);
      await props.onSaved();
      toast.success("规划偏好已保存");
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <Card>
      <SectionTitle>规划偏好</SectionTitle>
      <div className="grid sm:grid-cols-3 gap-4">
        <Field label="每天核心任务上限" hint="超过上限时系统只提示，不强制">
          <input
            type="number"
            min={1}
            max={10}
            className="input"
            value={form.max_core_tasks}
            onChange={(e) => setForm({ ...form, max_core_tasks: Number(e.target.value) })}
          />
        </Field>
        <Field label="可安排时间使用比例（%）" hint="剩余部分保留为弹性">
          <input
            type="number"
            min={40}
            max={100}
            className="input"
            value={form.load_ratio}
            onChange={(e) => setForm({ ...form, load_ratio: Number(e.target.value) })}
          />
        </Field>
        <Field label="任务间缓冲（分钟）" hint="安排任务时自动留出的间隙">
          <input
            type="number"
            min={0}
            max={60}
            className="input"
            value={form.buffer_minutes}
            onChange={(e) => setForm({ ...form, buffer_minutes: Number(e.target.value) })}
          />
        </Field>
      </div>

      <div className="mt-4 flex items-center justify-between rounded-xl bg-slate-50 border border-slate-200 px-3.5 py-3">
        <div>
          <div className="text-[13px] text-slate-700 font-medium">允许默认填满休息日</div>
          <div className="text-[12px] text-slate-500 mt-0.5">关闭时，休息日只推荐温和安排</div>
        </div>
        <Toggle
          checked={form.allow_fill_weekend}
          onChange={(v) => setForm({ ...form, allow_fill_weekend: v })}
        />
      </div>

      <SaveBar dirty={dirty} saving={saving} onSave={save} />
    </Card>
  );
}

// ---------------- 领域 ----------------
function DomainsSection(props: { onSaved: () => Promise<void> }) {
  const toast = useToast();
  const qc = useQueryClient();
  const { data, isLoading } = useQuery({
    queryKey: ["domains"],
    queryFn: () => api.get<Domain[]>("/domains"),
  });
  const [newName, setNewName] = useState("");
  const [newColor, setNewColor] = useState("#0f62fe");
  const [busy, setBusy] = useState(false);

  const reload = async () => {
    await qc.invalidateQueries({ queryKey: ["domains"] });
    await props.onSaved();
  };

  const add = async () => {
    if (!newName.trim()) return;
    setBusy(true);
    try {
      await api.post("/domains", { name: newName.trim(), color: newColor });
      setNewName("");
      await reload();
      toast.success("领域已添加");
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const patch = async (id: string, body: Record<string, unknown>) => {
    try {
      await api.put("/domains/" + id, body);
      await reload();
    } catch (e) {
      toast.error((e as Error).message);
    }
  };

  const remove = async (d: Domain) => {
    if (!window.confirm("删除领域「" + d.name + "」？\n历史任务会保留，但不再归属此领域。")) return;
    try {
      await api.del("/domains/" + d.id + "?confirm=true");
      await reload();
      toast.success("已删除");
    } catch (e) {
      toast.error((e as Error).message);
    }
  };

  return (
    <Card>
      <SectionTitle hint="可新增、改名、改色、隐藏">管理领域</SectionTitle>

      {isLoading ? (
        <div className="space-y-2">
          <Skeleton className="h-9 w-full" />
          <Skeleton className="h-9 w-full" />
        </div>
      ) : (
        <div className="space-y-1.5">
          {(data || []).map((d) => (
            <div
              key={d.id}
              className="flex items-center gap-2.5 rounded-lg border border-[#e0e0e0] bg-white px-2.5 py-2"
            >
              <input
                type="color"
                value={d.color}
                onChange={(e) => patch(d.id, { color: e.target.value })}
                className="w-6 h-6 rounded cursor-pointer border border-slate-300 bg-white p-0"
                title="更改颜色"
              />
              <input
                defaultValue={d.name}
                onBlur={(e) => {
                  const v = e.target.value.trim();
                  if (v && v !== d.name) patch(d.id, { name: v });
                  else e.target.value = d.name;
                }}
                className="flex-1 h-8 px-2 rounded-md border border-transparent hover:border-slate-300 focus:border-indigo-300 focus:bg-white bg-transparent text-[13px] text-slate-700 outline-none"
              />
              {d.is_hidden && <Badge tone="slate">已隐藏</Badge>}
              <div className="flex items-center gap-1.5 pl-1">
                <Toggle checked={!d.is_hidden} onChange={(v) => patch(d.id, { is_hidden: !v })} />
                <button
                  onClick={() => remove(d)}
                  className="w-7 h-7 rounded-md text-slate-500 hover:text-rose-600 hover:bg-rose-50 flex items-center justify-center"
                  title="删除"
                >
                  <Trash2 size={14} />
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      <div className="mt-4 flex items-center gap-2">
        <input
          type="color"
          value={newColor}
          onChange={(e) => setNewColor(e.target.value)}
          className="w-8 h-9 rounded-lg cursor-pointer border border-slate-300 bg-white p-0.5"
        />
        <input
          className="input flex-1"
          placeholder="新领域名称，例如「写作」"
          value={newName}
          onChange={(e) => setNewName(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && add()}
        />
        <button className="btn-primary" onClick={add} disabled={busy || !newName.trim()}>
          <Plus size={14} /> 添加
        </button>
      </div>
    </Card>
  );
}

// ---------------- 个人规则 ----------------
function RulesSection(props: { settings: SettingsPayload; onSaved: () => Promise<void> }) {
  const toast = useToast();
  const [rules, setRules] = useState<Rule[]>(props.settings.rules || []);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    setRules(props.settings.rules || []);
  }, [props.settings.rules]);

  const act = async (fn: () => Promise<unknown>) => {
    setBusy(true);
    try {
      await fn();
      await props.onSaved();
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const add = () =>
    act(async () => {
      if (!text.trim()) return;
      const payload = await api.post<Rule[]>("/rules", { text: text.trim() });
      setRules(payload);
      setText("");
      toast.success("规则已添加");
    });

  return (
    <Card>
      <SectionTitle hint="AI 规划时会参考这些规则">个人管理规则</SectionTitle>

      <div className="space-y-1.5">
        {rules.map((r) => (
          <div
            key={r.id}
            className="flex items-start gap-2.5 rounded-lg border border-[#e0e0e0] px-2.5 py-2"
          >
            <div className="pt-0.5">
              <Toggle
                checked={r.enabled}
                onChange={(v) =>
                  act(async () => {
                    const next = await api.put<Rule[]>("/rules/" + r.id, { enabled: v });
                    setRules(next);
                  })
                }
                disabled={busy}
              />
            </div>
            <input
              defaultValue={r.text}
              onBlur={(e) => {
                const v = e.target.value.trim();
                if (v && v !== r.text)
                  act(async () => {
                    const next = await api.put<Rule[]>("/rules/" + r.id, { text: v });
                    setRules(next);
                  });
                else e.target.value = r.text;
              }}
              className={
                "flex-1 h-8 px-2 rounded-md border border-transparent hover:border-slate-300 focus:border-indigo-300 text-[13px] outline-none bg-transparent " +
                (r.enabled ? "text-slate-700" : "text-slate-500 line-through")
              }
            />
            <button
              onClick={() =>
                act(async () => {
                  if (!window.confirm("删除这条规则？")) return;
                  const next = await api.del<Rule[]>("/rules/" + r.id);
                  setRules(next);
                })
              }
              className="w-7 h-7 mt-0.5 rounded-md text-slate-500 hover:text-rose-600 hover:bg-rose-50 flex items-center justify-center"
            >
              <Trash2 size={14} />
            </button>
          </div>
        ))}
      </div>

      <div className="mt-4 flex gap-2">
        <input
          className="input flex-1"
          placeholder="新增一条你自己的规则，例如「晚上 21:00 后不处理工作消息」"
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && add()}
        />
        <button className="btn-primary" onClick={add} disabled={busy || !text.trim()}>
          <Plus size={14} /> 添加
        </button>
      </div>
      <p className="text-[12px] text-slate-500 mt-2.5">
        规则可以随时停用或删除，不会被当成不可更改的硬约束。
      </p>
    </Card>
  );
}

// ---------------- AI ----------------
function AiSection(props: { settings: SettingsPayload; onSaved: () => Promise<void> }) {
  const toast = useToast();
  const [form, setForm] = useState({ ...props.settings.ai });
  const [keyInput, setKeyInput] = useState("");
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState<null | { ok: boolean; text: string }>(null);
  const [saving, setSaving] = useState(false);

  const save = async () => {
    setSaving(true);
    try {
      await api.put("/settings/ai", {
        enabled: form.enabled,
        base_url: form.base_url,
        model: form.model,
        temperature: form.temperature,
        timeout_seconds: form.timeout_seconds,
      });
      if (keyInput.trim()) {
        await api.post("/settings/ai/key", { api_key: keyInput.trim() });
        setKeyInput("");
      }
      await props.onSaved();
      toast.success("AI 配置已保存");
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setSaving(false);
    }
  };

  const test = async () => {
    setTesting(true);
    setTestResult(null);
    try {
      const r = await api.post<{
        ok: boolean;
        latency_ms: number;
        model_listed: boolean | null;
        models: string[];
      }>("/ai/test");
      setTestResult({
        ok: true,
        text:
          "连接正常 · " +
          r.latency_ms +
          "ms" +
          (r.model_listed === false ? "（注意：模型名不在返回列表中）" : ""),
      });
    } catch (e) {
      setTestResult({ ok: false, text: (e as Error).message });
    } finally {
      setTesting(false);
    }
  };

  const clearKey = async () => {
    if (!window.confirm("清除已保存的 API Key？清除后 AI 功能不可用，基础功能不受影响。")) return;
    await api.del("/settings/ai/key");
    await props.onSaved();
    toast.success("已清除");
  };

  return (
    <div className="space-y-4">
      <Card>
        <SectionTitle hint="兼容 DeepSeek / 通义 / Kimi 等 OpenAI 格式服务">AI 服务配置</SectionTitle>

        <div className="flex items-center justify-between rounded-xl bg-slate-50 border border-slate-200 px-3.5 py-3 mb-4">
          <div>
            <div className="text-[13px] font-medium text-slate-700">启用 AI 功能</div>
            <div className="text-[12px] text-slate-500 mt-0.5">
              关闭后不发送任何数据；任务、日历、复盘照常使用
            </div>
          </div>
          <Toggle checked={form.enabled} onChange={(v) => setForm({ ...form, enabled: v })} />
        </div>

        <div className="grid sm:grid-cols-2 gap-3.5">
          <Field label="Base URL" hint="一般以 /v1 结尾">
            <input
              className="input font-mono text-[12px]"
              value={form.base_url}
              onChange={(e) => setForm({ ...form, base_url: e.target.value })}
              placeholder="https://api.deepseek.com/v1"
            />
          </Field>
          <Field label="模型名称">
            <input
              className="input font-mono text-[12px]"
              value={form.model}
              onChange={(e) => setForm({ ...form, model: e.target.value })}
              placeholder="deepseek-chat"
            />
          </Field>
          <Field label="API Key" hint={form.has_key ? "已保存 " + form.key_hint + "，留空则不修改" : "仅保存在本机后端，不会出现在浏览器请求中"}>
            <input
              type="password"
              className="input font-mono text-[12px]"
              value={keyInput}
              onChange={(e) => setKeyInput(e.target.value)}
              placeholder={form.has_key ? "••••••••（已配置）" : "sk-..."}
            />
          </Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Temperature">
              <input
                type="number"
                step="0.1"
                min={0}
                max={2}
                className="input"
                value={form.temperature}
                onChange={(e) => setForm({ ...form, temperature: Number(e.target.value) })}
              />
            </Field>
            <Field label="超时（秒）">
              <input
                type="number"
                min={5}
                max={300}
                className="input"
                value={form.timeout_seconds}
                onChange={(e) => setForm({ ...form, timeout_seconds: Number(e.target.value) })}
              />
            </Field>
          </div>
        </div>

        <div className="mt-4 flex flex-wrap items-center gap-2">
          <button className="btn-primary" onClick={save} disabled={saving}>
            {saving ? <Loader2 size={14} className="animate-spin" /> : <Save size={14} />}
            保存配置
          </button>
          <button className="btn-ghost" onClick={test} disabled={testing}>
            {testing ? <Loader2 size={14} className="animate-spin" /> : <KeyRound size={14} />}
            测试连接
          </button>
          {form.has_key && (
            <button className="btn-quiet text-rose-500" onClick={clearKey}>
              清除 Key
            </button>
          )}
          {testResult && (
            <span
              className={
                "text-[12px] " + (testResult.ok ? "text-emerald-600" : "text-rose-600")
              }
            >
              {testResult.text}
            </span>
          )}
        </div>
      </Card>

      <Card>
        <SectionTitle>数据发送范围</SectionTitle>
        <p className="text-[12px] text-slate-500 leading-relaxed mb-3">
          AI 请求只携带当前功能所需的最小上下文，不会上传完整数据库。以下开关在 Phase 5 生效。
        </p>
        <div className="grid sm:grid-cols-2 gap-2">
          {[
            ["tasks", "任务标题与耗时"],
            ["calendar", "当日日程时间块"],
            ["projects", "项目与阶段"],
            ["reviews", "历史复盘摘要"],
            ["rules", "生效中的个人规则"],
          ].map(([k, label]) => (
            <div key={k} className="flex items-center justify-between rounded-lg border border-[#e0e0e0] px-3 py-2">
              <span className="text-[13px] text-slate-600">{label}</span>
              <Toggle
                checked={!!form.send_scope[k]}
                onChange={(v) =>
                  setForm({ ...form, send_scope: { ...form.send_scope, [k]: v } })
                }
              />
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}

// ---------------- 数据与备份 ----------------
function DataSection(props: { info?: SystemInfo }) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const { data, isLoading, refetch } = useQuery({
    queryKey: ["backups"],
    queryFn: () => api.get<BackupItem[]>("/backup/list"),
  });

  const createBackup = async () => {
    setBusy(true);
    try {
      await api.post("/backup/create");
      await refetch();
      toast.success("备份完成");
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const restore = async (item: BackupItem) => {
    const ok = window.confirm(
      "恢复备份 " + item.id + "？\n\n当前数据会先自动备份一份，再被该备份覆盖。恢复后请关闭窗口并重新启动服务。"
    );
    if (!ok) return;
    try {
      await api.post("/backup/restore", { id: item.id, confirm: true });
      toast.success("已恢复，请重启服务");
    } catch (e) {
      toast.error((e as Error).message);
    }
  };

  const copyPath = async () => {
    if (!props.info) return;
    try {
      await navigator.clipboard.writeText(props.info.data_dir);
      toast.success("路径已复制");
    } catch {
      toast.info(props.info.data_dir);
    }
  };

  return (
    <div className="space-y-4">
      <Card>
        <SectionTitle>存储位置</SectionTitle>
        <div className="rounded-xl bg-slate-50 border border-slate-200 px-3.5 py-3">
          <div className="flex items-center gap-2 text-[13px] text-slate-700 break-all font-mono">
            <Database size={13} className="text-slate-500 shrink-0" />
            {props.info?.db_path || "读取中…"}
          </div>
          <div className="mt-1.5 text-[12px] text-slate-500">
            数据库大小 {props.info ? bytes(props.info.db_size_bytes) : "—"} · 换电脑时复制整个 data 文件夹
          </div>
        </div>
        <div className="mt-3 flex flex-wrap gap-2">
          <button className="btn-ghost" onClick={copyPath}>
            <Copy size={14} /> 复制数据目录
          </button>
          <a className="btn-ghost" href="/api/v1/backup/export" target="_blank" rel="noreferrer">
            <Download size={14} /> 导出全部数据（JSON）
          </a>
        </div>
      </Card>

      <Card>
        <SectionTitle hint="最多保留最近 30 份">本地备份</SectionTitle>
        <button className="btn-primary" onClick={createBackup} disabled={busy}>
          {busy ? <Loader2 size={14} className="animate-spin" /> : <HardDriveDownload size={14} />}
          立即备份
        </button>

        <div className="mt-4">
          {isLoading ? (
            <Skeleton className="h-10 w-full" />
          ) : (data || []).length === 0 ? (
            <div className="text-[13px] text-slate-500 py-6 text-center border border-dashed border-slate-300 rounded-xl">
              还没有备份。建议在每次大改动前点一下「立即备份」。
            </div>
          ) : (
            <div className="space-y-1.5">
              {(data || []).map((b) => (
                <div
                  key={b.id}
                  className="flex items-center gap-3 rounded-lg border border-[#e0e0e0] px-3 py-2"
                >
                  <span className="text-[13px] text-slate-700 font-mono">{b.id}</span>
                  <span className="text-[12px] text-slate-500">{bytes(b.size_bytes)}</span>
                  <span className="text-[12px] text-slate-500">{b.reason === "manual" ? "手动" : b.reason}</span>
                  <button
                    onClick={() => restore(b)}
                    className="ml-auto btn-quiet h-7 px-2 text-[12px]"
                  >
                    <RotateCcw size={12} /> 恢复
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="mt-4 flex gap-2 rounded-xl bg-amber-50/60 border border-amber-100 px-3.5 py-3">
          <AlertTriangle size={14} className="text-amber-600 mt-0.5 shrink-0" />
          <p className="text-[12px] text-amber-800 leading-relaxed">
            恢复会覆盖当前数据。系统会先自动保存一份「恢复前」备份，但请仍然谨慎操作。
          </p>
        </div>
      </Card>

      <Card>
        <SectionTitle>运行信息</SectionTitle>
        <div className="grid sm:grid-cols-2 gap-x-6 gap-y-2 text-[13px]">
          <InfoRow label="版本" value={props.info ? props.info.version + " · " + props.info.phase : "—"} />
          <InfoRow label="Python" value={props.info?.python || "—"} />
          <InfoRow label="监听地址" value={props.info ? props.info.host + ":" + props.info.port : "—"} />
          <InfoRow label="系统" value={props.info?.platform || "—"} />
        </div>
      </Card>
    </div>
  );
}

function InfoRow(props: { label: string; value: string }) {
  return (
    <div className="flex items-center justify-between gap-3">
      <span className="text-slate-500">{props.label}</span>
      <span className="text-slate-700 text-right break-all">{props.value}</span>
    </div>
  );
}

function SaveBar(props: { dirty: boolean; saving: boolean; onSave: () => void }) {
  return (
    <div className="mt-5 pt-4 border-t border-[#e0e0e0] flex items-center gap-3">
      <button className="btn-primary" onClick={props.onSave} disabled={props.saving || !props.dirty}>
        {props.saving ? <Loader2 size={14} className="animate-spin" /> : <Save size={14} />}
        保存
      </button>
      <span className="text-[12px] text-slate-500">
        {props.dirty ? "有未保存的修改" : "已是最新"}
      </span>
    </div>
  );
}
