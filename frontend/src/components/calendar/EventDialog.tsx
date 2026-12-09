import React, { useEffect, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, CalendarClock, Loader2, Trash2, X } from "lucide-react";
import { ApiError, CalendarConflict, CrossSpaceBusy, Domain, api } from "../../lib/api";
import { EVENT_TYPE_OPTIONS } from "../../lib/calendar";
import { formatMinutes, fromLocalInput } from "../../lib/tasks";
import { useToast } from "../Toast";

export type EventDraft = {
  id?: string;
  title: string;
  event_type: string;
  start: string; // 本地时间 "YYYY-MM-DDTHH:mm"
  end: string;
  note: string;
  buffer_minutes: number;
  domain_id: string | null;
  task_id?: string | null;
  task_title?: string | null;
  is_fixed?: boolean;
  source?: string;
};

export default function EventDialog(props: {
  draft: EventDraft | null;
  domains: Domain[];
  onClose: () => void;
  onSaved: () => void;
}) {
  if (!props.draft) return null;
  return <DialogInner key={props.draft.id || "new"} {...props} draft={props.draft} />;
}

function DialogInner(props: {
  draft: EventDraft;
  domains: Domain[];
  onClose: () => void;
  onSaved: () => void;
}) {
  const toast = useToast();
  const qc = useQueryClient();
  const editing = !!props.draft.id;

  const [title, setTitle] = useState(props.draft.title);
  const [eventType, setEventType] = useState(props.draft.event_type || "other");
  const [start, setStart] = useState(props.draft.start);
  const [end, setEnd] = useState(props.draft.end);
  const [note, setNote] = useState(props.draft.note || "");
  const [buffer, setBuffer] = useState(String(props.draft.buffer_minutes ?? 0));
  const [domainId, setDomainId] = useState(props.draft.domain_id || "");
  const [saving, setSaving] = useState(false);
  const [conflicts, setConflicts] = useState<CalendarConflict[]>([]);
  const [crossSpace, setCrossSpace] = useState<CrossSpaceBusy[]>([]);
  const [confirmDelete, setConfirmDelete] = useState(false);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") props.onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [props.onClose]);

  const minutes = (() => {
    const s = fromLocalInput(start);
    const e = fromLocalInput(end);
    if (!s || !e) return null;
    const diff = (new Date(e).getTime() - new Date(s).getTime()) / 60000;
    return isNaN(diff) ? null : diff;
  })();

  const invalid = !start || !end || (minutes !== null && minutes <= 0);

  async function save(force: boolean) {
    if (invalid) {
      toast.error("结束时间必须晚于开始时间");
      return;
    }
    setSaving(true);
    const body: Record<string, unknown> = {
      title: title.trim() || null,
      event_type: eventType,
      start: fromLocalInput(start),
      end: fromLocalInput(end),
      note: note.trim() || null,
      buffer_minutes: Number(buffer) || 0,
      domain_id: domainId || null,
      force,
    };
    try {
      const saved: any = editing
        ? await api.put("/calendar/events/" + props.draft.id, body)
        : await api.post("/calendar/events", body);
      setCrossSpace((saved?.cross_space || []) as CrossSpaceBusy[]);
      toast.success(editing ? "日程已保存" : "日程已添加");
      qc.invalidateQueries({ queryKey: ["calendar"] });
      qc.invalidateQueries({ queryKey: ["dashboard"] });
      props.onSaved();
    } catch (e) {
      const err = e as ApiError;
      if (err.code === 40901 && err.data?.conflicts) {
        setConflicts(err.data.conflicts as CalendarConflict[]);
        setCrossSpace((err.data?.cross_space || []) as CrossSpaceBusy[]);
      } else {
        toast.error(err.message || "保存失败");
      }
    } finally {
      setSaving(false);
    }
  }

  async function remove() {
    if (!confirmDelete) {
      setConfirmDelete(true);
      return;
    }
    setSaving(true);
    try {
      if (props.draft.task_id) {
        await api.post("/calendar/unschedule-task", { task_id: props.draft.task_id });
        toast.success("已从日历移除，任务本身保留");
      } else {
        await api.del("/calendar/events/" + props.draft.id + "?confirm=true");
        toast.success("日程已删除");
      }
      qc.invalidateQueries({ queryKey: ["calendar"] });
      qc.invalidateQueries({ queryKey: ["dashboard"] });
      props.onSaved();
    } catch (e) {
      toast.error((e as Error).message || "删除失败");
    } finally {
      setSaving(false);
    }
  }

  const typeMeta = EVENT_TYPE_OPTIONS.find((t) => t.value === eventType) || EVENT_TYPE_OPTIONS[6];

  return (
    <div className="fixed inset-0 z-40 flex justify-end">
      <div className="absolute inset-0 bg-slate-900/25 backdrop-blur-[1px]" onClick={props.onClose} />
      <div className="relative w-full sm:w-[420px] h-full bg-white shadow-2xl flex flex-col animate-in">
        <div className="h-12 shrink-0 px-4 flex items-center gap-2 border-b border-[#e0e0e0]">
          <CalendarClock size={15} className="text-slate-500" />
          <span className="text-[13px] font-medium text-slate-700">{editing ? "编辑日程" : "新建日程"}</span>
          {props.draft.is_fixed && (
            <span className="badge bg-slate-100 text-slate-500">固定作息</span>
          )}
          <div className="flex-1" />
          <button
            onClick={props.onClose}
            className="w-8 h-8 rounded-lg text-slate-500 hover:text-slate-700 hover:bg-slate-100 flex items-center justify-center"
          >
            <X size={16} />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto px-4 py-4 space-y-3.5">
          {props.draft.task_id && (
            <div className="rounded-lg bg-indigo-50/70 border border-indigo-200 px-3 py-2">
              <div className="text-[11px] text-indigo-500">此时间块来自任务</div>
              <div className="text-[13px] font-medium text-indigo-800 mt-0.5">{props.draft.task_title}</div>
              <div className="text-[11px] text-indigo-500 mt-1">改动时间会同步到任务；移除只取消排期，不删任务。</div>
            </div>
          )}

          <label className="block">
            <span className="label">标题</span>
            <input
              className="input"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder={typeMeta.label}
            />
          </label>

          <div>
            <span className="label">类型</span>
            <div className="flex flex-wrap gap-1.5">
              {EVENT_TYPE_OPTIONS.map((t) => (
                <button
                  key={t.value}
                  onClick={() => setEventType(t.value)}
                  className={
                    "h-7 px-2.5 rounded-md text-[12px] border transition " +
                    (eventType === t.value
                      ? "border-transparent text-white"
                      : "border-slate-300 text-slate-600 hover:bg-slate-50")
                  }
                  style={eventType === t.value ? { backgroundColor: t.color } : undefined}
                >
                  {t.label}
                </button>
              ))}
            </div>
          </div>

          <div className="grid grid-cols-2 gap-2.5">
            <label className="block">
              <span className="label">开始</span>
              <input
                type="datetime-local"
                className="input"
                value={start}
                onChange={(e) => setStart(e.target.value)}
              />
            </label>
            <label className="block">
              <span className="label">结束</span>
              <input type="datetime-local" className="input" value={end} onChange={(e) => setEnd(e.target.value)} />
            </label>
          </div>

          {minutes !== null && minutes > 0 && (
            <div className="text-[12px] text-slate-500 -mt-1.5">时长 {formatMinutes(minutes)}</div>
          )}

          <div className="grid grid-cols-2 gap-2.5">
            <label className="block">
              <span className="label">领域（配色）</span>
              <select className="input" value={domainId} onChange={(e) => setDomainId(e.target.value)}>
                <option value="">不指定</option>
                {props.domains.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.name}
                  </option>
                ))}
              </select>
            </label>
            <label className="block">
              <span className="label">缓冲（分钟）</span>
              <input
                type="number"
                min={0}
                max={240}
                step={5}
                className="input"
                value={buffer}
                onChange={(e) => setBuffer(e.target.value)}
              />
            </label>
          </div>

          <label className="block">
            <span className="label">备注</span>
            <textarea
              className="input min-h-[64px] resize-y"
              value={note}
              onChange={(e) => setNote(e.target.value)}
              placeholder="可选"
            />
          </label>

          {conflicts.length > 0 && (
            <div className="rounded-lg border border-rose-200 bg-rose-50/70 px-3 py-2.5">
              <div className="flex items-center gap-1.5 text-[12px] font-medium text-rose-700">
                <AlertTriangle size={13} /> 与 {conflicts.length} 个日程时间重叠
              </div>
              <ul className="mt-1.5 space-y-1">
                {conflicts.map((c, i) => {
                  const other = c.a_id === "__new__" ? c.b_title : c.a_title;
                  return (
                    <li key={i} className="text-[12px] text-rose-700/90">
                      · {other}（重叠 {c.minutes} 分钟）
                    </li>
                  );
                })}
              </ul>
              <div className="text-[11px] text-rose-500 mt-1.5">
                系统不会静默覆盖。确认要这样安排，点下面的「仍然保存」。
              </div>
            </div>
          )}

          {crossSpace.length > 0 && conflicts.length === 0 && (
            <div className="rounded-lg border border-slate-300 bg-slate-50 px-3 py-2.5">
              <div className="flex items-center gap-1.5 text-[12px] font-medium text-slate-600">
                <AlertTriangle size={13} /> 与另一空间的 {crossSpace.length} 个安排重叠
              </div>
              <ul className="mt-1.5 space-y-1">
                {crossSpace.map((c, i) => (
                  <li key={i} className="text-[12px] text-slate-500">
                    · {c.space_label} · {c.start.slice(11, 16)}–{c.end.slice(11, 16)}（重叠 {c.minutes} 分钟）
                  </li>
                ))}
              </ul>
              <div className="text-[11px] text-slate-500 mt-1.5">
                两个空间可以共用同一时段，保存不受影响；在对方空间里只会显示「已被占用」。
              </div>
            </div>
          )}
        </div>

        <div className="shrink-0 px-4 py-3 border-t border-[#e0e0e0] flex items-center gap-2">
          <button
            onClick={remove}
            disabled={saving || !editing}
            className={
              "h-8 px-2.5 rounded-lg text-[12px] flex items-center gap-1.5 disabled:opacity-40 " +
              (confirmDelete ? "bg-rose-600 text-white" : "text-rose-600 hover:bg-rose-50")
            }
          >
            <Trash2 size={13} />
            {confirmDelete ? "确认删除？" : props.draft.task_id ? "取消排期" : "删除"}
          </button>
          <div className="flex-1" />
          <button onClick={props.onClose} className="btn-ghost h-8">
            取消
          </button>
          <button
            onClick={() => save(conflicts.length > 0)}
            disabled={saving || invalid}
            className="btn-primary h-8"
          >
            {saving && <Loader2 size={13} className="animate-spin" />}
            {conflicts.length > 0 ? "仍然保存" : "保存"}
          </button>
        </div>
      </div>
    </div>
  );
}
