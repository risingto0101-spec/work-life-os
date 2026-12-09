# -*- coding: utf-8 -*-
"""日历与时间规划服务（Phase 3）。

核心概念：
1. **唯一真相**：任务被排进日程后，写一条 calendar_events（task_id 指向任务），
   同时把任务的 planned_start/planned_end 同步过去。日历拖动 → 任务字段跟着变，
   任务里改计划时间 → 对应的日程块跟着变。绝不允许两处各存一份互不相干的时间。
2. **冲突不静默**：任何会与已有日程重叠的写入，默认返回冲突清单要求二次确认；
   只有显式 force=true 才写入。
3. **作息模板**：固定项（上班/午休/晚餐等）由设置页的作息时间点生成，is_fixed=True，
   参与冲突检测但不计入"计划负荷"（因为那是必须发生的时间，不是自己排的活）。
4. **计划负荷** = 已排的非固定块时长 / 当日可安排时段总长，超过 planing.load_ratio 预警。
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta
from types import SimpleNamespace
from typing import Dict, List, Optional, Tuple

from ..models import CalendarEvent, Domain, Task
from ..spaces import LIFE, SPACES, WORK, normalize_space, other_space
from . import task_service

EVENT_TYPES: Dict[str, Tuple[str, str]] = {
    "work": ("工作", "#4b41b5"),
    "study": ("学习", "#4d545f"),
    "family": ("家庭", "#8b4239"),
    "life": ("生活事务", "#9a7a3b"),
    "rest": ("休息", "#507a67"),
    "sleep": ("睡眠", "#5e6672"),
    "other": ("其他", "#8f97a3"),
}

# 日程的空间归属：life / work 为用户可见的两个空间；shared 是作息模板这类
# 「两个空间都该看到的日常框架」，它不属于任何一方，因此在两边都显示详情。
EVENT_SPACES = (LIFE, WORK, "shared")
MASKED_TITLE = "该时间段已被占用"

SOURCE_LABEL = {
    "manual": "手动添加",
    "template": "作息模板",
    "task": "任务排期",
    "ai": "AI 建议",
}

OPEN_STATUSES = task_service.OPEN_STATUSES


def now() -> datetime:
    return datetime.now()


def _iso(value: Optional[datetime]) -> Optional[str]:
    return value.isoformat(timespec="seconds") if value else None


def _minutes(delta: timedelta) -> int:
    return int(round(delta.total_seconds() / 60.0))


def _ev_space(ev) -> str:
    value = getattr(ev, "space", None) or LIFE
    return value if value in EVENT_SPACES else LIFE


def _visible_in(ev_space: str, space: str) -> bool:
    """这个块在当前空间是否能看到详情。作息模板(shared)两边都算自己的。"""
    return ev_space == "shared" or ev_space == normalize_space(space)


def masked_payload(ev) -> dict:
    """另一个空间的块：只暴露「被占用」这个事实，不带标题/类型/领域/备注。"""
    return {
        "id": ev.id,
        "title": MASKED_TITLE,
        "start": _iso(ev.start),
        "end": _iso(ev.end),
        "event_type": "masked",
        "event_type_label": MASKED_TITLE,
        "color": "#dfe3ea",
        "is_fixed": True,
        "buffer_minutes": 0,
        "note": None,
        "task_id": None,
        "task_title": None,
        "domain_id": None,
        "domain_name": None,
        "domain_color": None,
        "source": "masked",
        "source_label": "另一空间",
        "space": ev.space,
        "masked": True,
        "duration_minutes": _minutes(ev.end - ev.start),
        "has_conflict": False,
        "created_at": None,
    }


# ---------------- 时间工具 ----------------


def parse_hm(value: Optional[str], fallback: str = "00:00") -> time:
    text = (value or fallback).strip()
    try:
        hour, minute = text.split(":")[:2]
        return time(int(hour), int(minute))
    except Exception:
        return parse_hm(fallback, "00:00")


def _at(day: date, hm) -> datetime:
    return datetime.combine(day, hm if isinstance(hm, time) else parse_hm(str(hm)))


def day_bounds(day: date) -> Tuple[datetime, datetime]:
    start = datetime.combine(day, time.min)
    return start, start + timedelta(days=1)


def range_bounds(start: datetime, end: datetime) -> Tuple[datetime, datetime]:
    if end <= start:
        raise ValueError("结束时间必须晚于开始时间")
    if (end - start) > timedelta(days=62):
        raise ValueError("一次最多查询 62 天")
    return start, end


# ---------------- 容量与负荷 ----------------


def workdays_of(settings_work: dict) -> List[int]:
    days = settings_work.get("workdays") or [0, 1, 2, 3, 4]
    return [int(d) for d in days]


def capacity_windows(day: date, schedule: dict, workdays: List[int]) -> List[Tuple[datetime, datetime]]:
    """当日"可以自己安排事情"的时间段。

    工作日 = 上班时段（扣除午休）+ 晚间自由时段
    周末   = 白天（早饭后到晚饭前）
    """
    breakfast_end = parse_hm(schedule.get("breakfast_end"), "08:45")
    lunch_start = parse_hm(schedule.get("lunch_start"), "12:00")
    lunch_end = parse_hm(schedule.get("lunch_end"), "12:30")
    work_end = parse_hm(schedule.get("work_end"), "17:15")
    dinner_end = parse_hm(schedule.get("dinner_end"), "19:30")
    free_end = parse_hm(schedule.get("free_end"), "21:00")

    raw: List[Tuple[time, time]] = []
    if day.weekday() in workdays:
        raw.append((breakfast_end, lunch_start))
        raw.append((lunch_end, work_end))
        raw.append((dinner_end, free_end))
    else:
        raw.append((breakfast_end, lunch_start))
        raw.append((lunch_end, dinner_end))

    windows = []
    for begin, finish in raw:
        if finish <= begin:
            continue
        windows.append((_at(day, begin), _at(day, finish)))
    return windows


def _overlap_minutes(a_start, a_end, b_start, b_end) -> int:
    start = max(a_start, b_start)
    end = min(a_end, b_end)
    return _minutes(end - start) if end > start else 0


def day_load(events: List[CalendarEvent], day: date, schedule: dict, workdays: List[int]) -> dict:
    windows = capacity_windows(day, schedule, workdays)
    capacity = sum(_minutes(end - begin) for begin, end in windows)

    planned = 0
    for ev in events:
        if ev.is_fixed or ev.event_type == "sleep":
            continue
        day_start, day_end = day_bounds(day)
        planned += _overlap_minutes(ev.start, ev.end, day_start, day_end)

    ratio = int(round(planned * 100.0 / capacity)) if capacity else 0
    return {
        "date": day.isoformat(),
        "capacity_minutes": capacity,
        "planned_minutes": planned,
        "free_minutes": max(capacity - planned, 0),
        "ratio": ratio,
        "is_workday": day.weekday() in workdays,
        "windows": [
            {"start": _iso(begin), "end": _iso(end), "minutes": _minutes(end - begin)}
            for begin, end in windows
        ],
    }


# ---------------- 冲突检测 ----------------


def _is_container(ev) -> bool:
    """「工作」固定块是时间容器，不是占用：把活排在上班时段里是正常安排，不算冲突。
    午休、晚餐、通勤这类固定块是真正被占用的时间，撞上就算冲突。
    """
    return bool(getattr(ev, "is_fixed", False)) and getattr(ev, "event_type", "") == "work"


def detect_conflicts(events: List[CalendarEvent], space: Optional[str] = None) -> List[dict]:
    """space 给定时只比同一空间内的重叠——跨空间的冲突单独提示，不算「冲突」。"""
    live = [e for e in events if e.deleted_at is None]
    if space:
        live = [e for e in live if _visible_in(_ev_space(e), space)]
    live.sort(key=lambda e: (e.start, e.end))
    result = []
    for i in range(len(live)):
        for j in range(i + 1, len(live)):
            a, b = live[i], live[j]
            if b.start >= a.end:
                break
            if _is_container(a) or _is_container(b):
                continue
            minutes = _overlap_minutes(a.start, a.end, b.start, b.end)
            if minutes <= 0:
                continue
            result.append(
                {
                    "a_id": a.id,
                    "a_title": a.title or EVENT_TYPES.get(a.event_type, ("其他",))[0],
                    "b_id": b.id,
                    "b_title": b.title or EVENT_TYPES.get(b.event_type, ("其他",))[0],
                    "start": _iso(max(a.start, b.start)),
                    "end": _iso(min(a.end, b.end)),
                    "minutes": minutes,
                    "a_type": a.event_type,
                    "b_type": b.event_type,
                }
            )
    return result


def conflicts_between(
    db,
    start: datetime,
    end: datetime,
    exclude_ids: Optional[List[str]] = None,
    space: Optional[str] = None,
) -> List[dict]:
    exclude = set(exclude_ids or [])
    rows = (
        db.query(CalendarEvent)
        .filter(
            CalendarEvent.deleted_at.is_(None),
            CalendarEvent.start < end,
            CalendarEvent.end > start,
        )
        .all()
    )
    rows = [r for r in rows if r.id not in exclude]
    return detect_conflicts(rows, space)


# ---------------- 序列化 ----------------


def event_payload(
    ev: CalendarEvent,
    task: Optional[Task] = None,
    conflict_ids: Optional[set] = None,
    domain: Optional[Domain] = None,
) -> dict:
    label, color = EVENT_TYPES.get(ev.event_type, EVENT_TYPES["other"])
    # 任务排期块优先用所属领域的颜色，日历上更容易分辨这块是什么事
    if task is not None and domain is not None:
        color = domain.color
    conflict_ids = conflict_ids or set()
    return {
        "id": ev.id,
        "title": ev.title or label,
        "start": _iso(ev.start),
        "end": _iso(ev.end),
        "event_type": ev.event_type,
        "event_type_label": label,
        "color": color,
        "is_fixed": bool(ev.is_fixed),
        "buffer_minutes": ev.buffer_minutes or 0,
        "note": ev.note,
        "task_id": ev.task_id,
        "task_title": task.title if task else None,
        "domain_id": ev.domain_id,
        "domain_name": domain.name if domain else None,
        "domain_color": domain.color if domain else None,
        "space": _ev_space(ev),
        "masked": False,
        "source": ev.source or "manual",
        "source_label": SOURCE_LABEL.get(ev.source or "manual", "手动添加"),
        "duration_minutes": _minutes(ev.end - ev.start),
        "has_conflict": ev.id in conflict_ids,
        "created_at": _iso(ev.created_at),
    }


def serialize_events(
    db, events: List[CalendarEvent], space: Optional[str] = None
) -> Tuple[List[dict], List[dict]]:
    """space 给定时：另一空间的块被替换成「该时间段已被占用」，冲突也只算本空间。"""
    conflicts = detect_conflicts(events, space)
    conflict_ids = set()
    for c in conflicts:
        conflict_ids.add(c["a_id"])
        conflict_ids.add(c["b_id"])
    task_ids = {e.task_id for e in events if e.task_id}
    tasks = {}
    if task_ids:
        for row in db.query(Task).filter(Task.id.in_(task_ids)).all():
            tasks[row.id] = row
    domain_ids = {e.domain_id for e in events if e.domain_id}
    domain_ids.update(t.domain_id for t in tasks.values() if t.domain_id)
    domains = {}
    if domain_ids:
        for row in db.query(Domain).filter(Domain.id.in_(domain_ids)).all():
            domains[row.id] = row

    payload = []
    for e in events:
        if space and not _visible_in(_ev_space(e), space):
            payload.append(masked_payload(e))
            continue
        task = tasks.get(e.task_id)
        dom_id = task.domain_id if (task and task.domain_id) else e.domain_id
        payload.append(event_payload(e, task, conflict_ids, domains.get(dom_id)))
    payload.sort(key=lambda x: (x["start"] or "", x["end"] or ""))
    return payload, conflicts


# ---------------- 查询 ----------------


def list_events(
    db, start: datetime, end: datetime, spaces: Optional[List[str]] = None
) -> List[CalendarEvent]:
    query = db.query(CalendarEvent).filter(
        CalendarEvent.deleted_at.is_(None),
        CalendarEvent.start < end,
        CalendarEvent.end > start,
    )
    if spaces:
        query = query.filter(CalendarEvent.space.in_(spaces))
    return query.order_by(CalendarEvent.start.asc()).all()


def _spaces_for(space: Optional[str]) -> Optional[List[str]]:
    """看某个空间时，自己 + shared + 另一空间（另一空间会被脱敏）。"""
    if not space:
        return None
    return [normalize_space(space), other_space(space), "shared"]


def get_event(db, event_id: str) -> CalendarEvent:
    row = (
        db.query(CalendarEvent)
        .filter(CalendarEvent.id == event_id, CalendarEvent.deleted_at.is_(None))
        .first()
    )
    if not row:
        raise ValueError("日程不存在（可能已被删除）")
    return row


def unscheduled_tasks(db, limit: int = 50, space: Optional[str] = None) -> List[dict]:
    """待安排任务：未排期、未完成的活跃任务，按优先级与截止时间排序。"""
    query = db.query(Task).filter(
        Task.deleted_at.is_(None),
        Task.status.in_(OPEN_STATUSES),
        Task.planned_start.is_(None),
    )
    if space:
        query = query.filter(Task.space == normalize_space(space))
    rows = query.all()
    rows.sort(
        key=lambda t: (
            task_service.PRIORITY_ORDER.get(t.priority, 9),
            t.due_date or datetime.max,
            t.created_at,
        )
    )
    picked = rows[:limit]
    return [
        {
            "id": t.id,
            "title": t.title,
            "status": t.status,
            "priority": t.priority,
            "quadrant": task_service.quadrant_of(t),
            "estimated_duration": t.estimated_duration,
            "due_date": _iso(t.due_date),
            "domain_id": t.domain_id,
            "is_overdue": bool(
                t.due_date and t.due_date < datetime.combine(date.today(), time.min)
            ),
        }
        for t in picked
    ]


def day_detail(
    db,
    day: date,
    schedule: dict,
    workdays: List[int],
    max_core: int = 3,
    space: Optional[str] = None,
) -> dict:
    start, end = day_bounds(day)
    events = list_events(db, start, end, _spaces_for(space))
    payload, conflicts = serialize_events(db, events, space)
    own = [e for e in events if _visible_in(_ev_space(e), space or LIFE)]
    return {
        "date": day.isoformat(),
        "weekday": day.weekday(),
        "space": normalize_space(space) if space else None,
        "events": payload,
        "conflicts": conflicts,
        "load": day_load(own, day, schedule, workdays),
        "unscheduled": unscheduled_tasks(db, space=space),
        "max_core_tasks": max_core,
    }


def week_detail(
    db, start_day: date, schedule: dict, workdays: List[int], space: Optional[str] = None
) -> dict:
    start = datetime.combine(start_day, time.min)
    end = start + timedelta(days=7)
    events = list_events(db, start, end, _spaces_for(space))
    payload, conflicts = serialize_events(db, events, space)
    days = []
    for offset in range(7):
        day = start_day + timedelta(days=offset)
        day_events = [
            e for e in events if e.start.date() == day and _visible_in(_ev_space(e), space or LIFE)
        ]
        days.append(
            {
                "date": day.isoformat(),
                "weekday": day.weekday(),
                "load": day_load(day_events, day, schedule, workdays),
                "event_count": len(day_events),
                "task_count": len([e for e in day_events if e.task_id]),
            }
        )
    week_conflicts = [
        c for c in conflicts if c["start"][:10] >= start_day.isoformat()
    ]
    return {
        "start": start_day.isoformat(),
        "end": (start_day + timedelta(days=6)).isoformat(),
        "events": payload,
        "days": days,
        "conflicts": week_conflicts,
        "unscheduled": unscheduled_tasks(db, space=space),
    }


def month_detail(
    db, year: int, month: int, schedule: dict, workdays: List[int], space: Optional[str] = None
) -> dict:
    if not (1 <= month <= 12):
        raise ValueError("月份必须在 1–12 之间")
    first = date(year, month, 1)
    if month == 12:
        next_first = date(year + 1, 1, 1)
    else:
        next_first = date(year, month + 1, 1)
    start = datetime.combine(first, time.min)
    end = datetime.combine(next_first, time.min)
    events = list_events(db, start, end, _spaces_for(space))
    conflicts = detect_conflicts(events, space)
    conflict_days = {c["start"][:10] for c in conflicts}

    days = []
    cursor = first
    while cursor < next_first:
        day_events = [
            e for e in events if e.start.date() == cursor and _visible_in(_ev_space(e), space or LIFE)
        ]
        tasks = [e for e in day_events if e.task_id]
        load = day_load(day_events, cursor, schedule, workdays)
        days.append(
            {
                "date": cursor.isoformat(),
                "weekday": cursor.weekday(),
                "event_count": len(day_events),
                "task_count": len(tasks),
                "load": load,
                "has_conflict": cursor.isoformat() in conflict_days,
                "titles": [
                    {
                        "title": (
                            MASKED_TITLE
                            if event_payload(e).get("masked") or not _visible_in(_ev_space(e), space or LIFE)
                            else (e.title or EVENT_TYPES.get(e.event_type, ("其他",))[0])
                        ),
                        "color": "#dfe3ea" if not _visible_in(_ev_space(e), space or LIFE) else EVENT_TYPES.get(e.event_type, EVENT_TYPES["other"])[1],
                        "masked": not _visible_in(_ev_space(e), space or LIFE),
                    }
                    for e in day_events[:4]
                ],
            }
        )
        cursor += timedelta(days=1)
    return {
        "year": year,
        "month": month,
        "days": days,
        "conflict_days": sorted(conflict_days),
    }


# ---------------- 容量计算辅助 ----------------


def _busy(db, start: datetime, end: datetime, exclude_id: Optional[str] = None) -> List[Tuple[datetime, datetime]]:
    rows = list_events(db, start, end)
    return [(e.start, e.end) for e in rows if e.id != exclude_id]


def next_free_slot(
    db,
    day: date,
    duration: int,
    schedule: dict,
    workdays: List[int],
    buffer_minutes: int = 0,
) -> Optional[Tuple[datetime, datetime]]:
    """在当日可安排时段里找第一个足够长的空档。找不到返回 None。"""
    duration = max(5, int(duration))
    windows = capacity_windows(day, schedule, workdays)
    busy = sorted(_busy(db, *day_bounds(day)))
    for begin, finish in windows:
        cursor = begin
        for b_start, b_end in busy:
            if b_end <= cursor:
                continue
            if b_start >= finish:
                break
            if _minutes(b_start - cursor) >= duration + buffer_minutes:
                return cursor, cursor + timedelta(minutes=duration)
            cursor = max(cursor, b_end)
        if _minutes(finish - cursor) >= duration:
            return cursor, cursor + timedelta(minutes=duration)
    return None


# ---------------- 写操作 ----------------


def _clean_title(value: Optional[str], event_type: str) -> str:
    text = (value or "").strip()
    if not text:
        text = EVENT_TYPES.get(event_type, EVENT_TYPES["other"])[0]
    if len(text) > 200:
        raise ValueError("日程标题不能超过 200 字")
    return text


def _validate_type(event_type: str) -> str:
    if event_type not in EVENT_TYPES:
        raise ValueError("日程类型只能是：" + "、".join(EVENT_TYPES.keys()))
    return event_type


def _validate_window(start: datetime, end: datetime):
    if not start or not end:
        raise ValueError("开始与结束时间不能为空")
    if end <= start:
        raise ValueError("结束时间必须晚于开始时间")
    if end - start > timedelta(hours=24):
        raise ValueError("单个时间块不能超过 24 小时")


def find_conflicts(
    db,
    start: datetime,
    end: datetime,
    exclude_ids: Optional[List[str]] = None,
    space: Optional[str] = None,
) -> List[dict]:
    """检查把 [start, end) 放进日历会撞上谁（只算同一空间内，跨空间另算提示）。"""
    exclude = set(exclude_ids or [])
    rows = (
        db.query(CalendarEvent)
        .filter(
            CalendarEvent.deleted_at.is_(None),
            CalendarEvent.start < end,
            CalendarEvent.end > start,
        )
        .all()
    )
    rows = [r for r in rows if r.id not in exclude]
    if space:
        rows = [r for r in rows if _visible_in(_ev_space(r), space)]
    candidate = SimpleNamespace(
        id="__new__",
        title="本次安排",
        start=start,
        end=end,
        event_type="other",
        deleted_at=None,
    )
    pairs = detect_conflicts(rows + [candidate])
    return [c for c in pairs if "__new__" in (c["a_id"], c["b_id"])]


def cross_space_overlaps(
    db, start: datetime, end: datetime, space: Optional[str], exclude_ids: Optional[List[str]] = None
) -> List[dict]:
    """另一个空间在同一时段的占用。只返回时间，不返回任何标题/类型/领域。

    按产品规则：跨空间的时间冲突「允许存在」，所以这里不拦截，只作为提示。
    """
    if not space:
        return []
    exclude = set(exclude_ids or [])
    target = other_space(space)
    rows = (
        db.query(CalendarEvent)
        .filter(
            CalendarEvent.deleted_at.is_(None),
            CalendarEvent.start < end,
            CalendarEvent.end > start,
            CalendarEvent.space == target,
        )
        .all()
    )
    out = []
    for row in rows:
        if row.id in exclude:
            continue
        minutes = _overlap_minutes(row.start, row.end, start, end)
        if minutes <= 0:
            continue
        out.append(
            {
                "space": target,
                "space_label": SPACES.get(target, target),
                "start": _iso(max(row.start, start)),
                "end": _iso(min(row.end, end)),
                "minutes": minutes,
                "title": MASKED_TITLE,
            }
        )
    return out


def create_event(
    db, payload: dict, force: bool = False, space: Optional[str] = None
) -> Tuple[Optional[CalendarEvent], List[dict]]:
    start = payload.get("start")
    end = payload.get("end")
    _validate_window(start, end)
    event_type = _validate_type(payload.get("event_type") or "other")
    title = _clean_title(payload.get("title"), event_type)
    buffer_minutes = int(payload.get("buffer_minutes") or 0)
    if buffer_minutes < 0 or buffer_minutes > 240:
        raise ValueError("缓冲时间需在 0–240 分钟之间")

    ev_space = payload.get("space") or space or LIFE
    if ev_space not in EVENT_SPACES:
        ev_space = LIFE

    conflicts = find_conflicts(db, start, end, space=ev_space if ev_space != "shared" else None)
    if conflicts and not force:
        return None, conflicts

    row = CalendarEvent(
        title=title,
        space=ev_space,
        start=start,
        end=end,
        event_type=event_type,
        is_fixed=bool(payload.get("is_fixed")),
        buffer_minutes=buffer_minutes,
        note=(payload.get("note") or None),
        domain_id=payload.get("domain_id") or None,
        source=payload.get("source") or "manual",
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row, []


def update_event(db, event: CalendarEvent, payload: dict, force: bool = False) -> Tuple[Optional[CalendarEvent], List[dict]]:
    start = payload.get("start", event.start)
    end = payload.get("end", event.end)
    _validate_window(start, end)

    ev_space = _ev_space(event)
    conflicts = find_conflicts(
        db, start, end, exclude_ids=[event.id], space=None if ev_space == "shared" else ev_space
    )
    if conflicts and not force:
        return None, conflicts

    if "title" in payload:
        event.title = _clean_title(payload["title"], payload.get("event_type") or event.event_type)
    if "event_type" in payload and payload["event_type"]:
        event.event_type = _validate_type(payload["event_type"])
    if "buffer_minutes" in payload and payload["buffer_minutes"] is not None:
        buffer_minutes = int(payload["buffer_minutes"])
        if buffer_minutes < 0 or buffer_minutes > 240:
            raise ValueError("缓冲时间需在 0–240 分钟之间")
        event.buffer_minutes = buffer_minutes
    if "note" in payload:
        value = payload["note"]
        event.note = (str(value).strip() or None) if value is not None else None
    if "domain_id" in payload:
        event.domain_id = payload["domain_id"] or None
    if "is_fixed" in payload and payload["is_fixed"] is not None:
        event.is_fixed = bool(payload["is_fixed"])

    event.start = start
    event.end = end

    # 与任务的双向同步：日历块改了，任务计划时间必须跟着改
    if event.task_id:
        task = db.query(Task).filter(Task.id == event.task_id).first()
        if task:
            task.planned_start = start
            task.planned_end = end

    db.commit()
    db.refresh(event)
    return event, []


def delete_event(db, event: CalendarEvent) -> None:
    if event.task_id:
        task = db.query(Task).filter(Task.id == event.task_id).first()
        if task:
            task.planned_start = None
            task.planned_end = None
    event.deleted_at = now()
    db.commit()


# ---------------- 任务排期 ----------------


def schedule_task(
    db,
    task: Task,
    start: Optional[datetime] = None,
    end: Optional[datetime] = None,
    duration: Optional[int] = None,
    buffer_minutes: Optional[int] = None,
    force: bool = False,
    auto_place_day: Optional[date] = None,
) -> Tuple[str, Optional[CalendarEvent], List[dict], Optional[str]]:
    """把任务排进日历。

    返回 (状态, 事件, 冲突, 提示语)。状态：ok / conflict / failed
    """
    if task.status == "done":
        raise ValueError("已完成的任务不需要再排期，请先重新打开")
    if task.status == "cancelled":
        raise ValueError("已取消的任务不能排期，请先恢复")

    minutes = duration or task.estimated_duration or 30
    if minutes < 5:
        raise ValueError("排期时长至少 5 分钟")

    if start is None and auto_place_day is not None:
        found = next_free_slot(db, auto_place_day, minutes, _schedule(db), _workdays(db))
        if not found:
            return "failed", None, [], "当天已经没有足够长的空档，请换一天或缩短时长"
        start, end = found
    if start is None:
        raise ValueError("请提供开始时间，或指定 auto_place_day 让系统找空档")
    if end is None:
        end = start + timedelta(minutes=minutes)
    _validate_window(start, end)

    task_space = normalize_space(task.space)
    conflicts = find_conflicts(
        db, start, end, exclude_ids=_existing_event_ids(db, task.id), space=task_space
    )
    if conflicts and not force:
        return "conflict", None, conflicts, "与 %d 个日程时间重叠" % len(conflicts)

    row = _existing_event(db, task.id)
    if row:
        row.start = start
        row.end = end
        row.space = task_space
        if buffer_minutes is not None:
            row.buffer_minutes = buffer_minutes
    else:
        row = CalendarEvent(
            title=task.title,
            task_id=task.id,
            space=task_space,
            start=start,
            end=end,
            event_type=_event_type_for(task),
            is_fixed=False,
            buffer_minutes=buffer_minutes if buffer_minutes is not None else 0,
            domain_id=task.domain_id,
            source="task",
        )
        db.add(row)

    task.planned_start = start
    task.planned_end = end
    db.commit()
    db.refresh(row)
    return "ok", row, [], "已排入日历"


def _event_type_for(task: Task) -> str:
    """任务块的类型统一记 other，颜色由任务所属领域决定（见 event_payload）。"""
    del task
    return "other"


def _existing_event(db, task_id: str) -> Optional[CalendarEvent]:
    return (
        db.query(CalendarEvent)
        .filter(CalendarEvent.task_id == task_id, CalendarEvent.deleted_at.is_(None))
        .order_by(CalendarEvent.start.asc())
        .first()
    )


def _existing_event_ids(db, task_id: str) -> List[str]:
    rows = (
        db.query(CalendarEvent.id)
        .filter(CalendarEvent.task_id == task_id, CalendarEvent.deleted_at.is_(None))
        .all()
    )
    return [r[0] for r in rows]


def unschedule_task(db, task: Task) -> int:
    rows = (
        db.query(CalendarEvent)
        .filter(CalendarEvent.task_id == task.id, CalendarEvent.deleted_at.is_(None))
        .all()
    )
    stamp = now()
    for row in rows:
        row.deleted_at = stamp
    task.planned_start = None
    task.planned_end = None
    db.commit()
    return len(rows)


def sync_from_task(db, task: Task) -> None:
    """任务侧改了计划时间后，同步对应的日程块（保持单一真相）。

    - 计划时间被清空 → 对应日程块软删除
    - 计划时间被填写/修改 → 有块就改，没块就建
    """
    row = _existing_event(db, task.id)
    if not task.planned_start or not task.planned_end:
        if row:
            row.deleted_at = now()
            db.commit()
        return
    if task.planned_end <= task.planned_start:
        raise ValueError("计划结束时间必须晚于开始时间")
    task_space = normalize_space(task.space)
    if row:
        row.start = task.planned_start
        row.end = task.planned_end
        row.title = task.title
        row.domain_id = task.domain_id
        row.space = task_space
    else:
        db.add(
            CalendarEvent(
                title=task.title,
                task_id=task.id,
                space=task_space,
                start=task.planned_start,
                end=task.planned_end,
                event_type="other",
                is_fixed=False,
                buffer_minutes=0,
                domain_id=task.domain_id,
                source="task",
            )
        )
    db.commit()


def _schedule(db) -> dict:
    from .settings_service import get_setting

    return get_setting(db, "schedule", {}) or {}


def _workdays(db) -> List[int]:
    from .settings_service import get_setting

    return workdays_of(get_setting(db, "work", {}) or {})


# ---------------- 作息模板 ----------------


def _template_blocks(day: date, schedule: dict, workdays: List[int]) -> List[dict]:
    """根据作息时间点生成固定块。周末只保留三餐。"""
    breakfast_end = parse_hm(schedule.get("breakfast_end"), "08:45")
    lunch_start = parse_hm(schedule.get("lunch_start"), "12:00")
    lunch_end = parse_hm(schedule.get("lunch_end"), "12:30")
    work_end = parse_hm(schedule.get("work_end"), "17:15")
    home_arrive = parse_hm(schedule.get("home_arrive"), "18:40")
    dinner_end = parse_hm(schedule.get("dinner_end"), "19:30")
    wash_before = parse_hm(schedule.get("wash_before"), "23:00")
    arrive_office = parse_hm(schedule.get("arrive_office"), "08:30")

    blocks: List[dict] = []
    if day.weekday() in workdays:
        blocks.append({"title": "早餐", "start": arrive_office, "end": breakfast_end, "event_type": "life"})
        blocks.append({"title": "工作（上午）", "start": breakfast_end, "end": lunch_start, "event_type": "work"})
        blocks.append({"title": "午休", "start": lunch_start, "end": lunch_end, "event_type": "rest"})
        blocks.append({"title": "工作（下午）", "start": lunch_end, "end": work_end, "event_type": "work"})
        blocks.append({"title": "通勤回家", "start": work_end, "end": home_arrive, "event_type": "life"})
        blocks.append({"title": "晚餐", "start": home_arrive, "end": dinner_end, "event_type": "life"})
    else:
        blocks.append({"title": "早餐", "start": time(8, 0), "end": time(8, 30), "event_type": "life"})
        blocks.append({"title": "午餐", "start": lunch_start, "end": lunch_end, "event_type": "life"})
        blocks.append({"title": "晚餐", "start": home_arrive, "end": dinner_end, "event_type": "life"})

    rest_start = (datetime.combine(day, wash_before) - timedelta(minutes=30)).time()
    blocks.append({"title": "洗漱休息", "start": rest_start, "end": wash_before, "event_type": "rest"})

    result = []
    for block in blocks:
        start = _at(day, block["start"])
        end = _at(day, block["end"])
        if end <= start:
            continue
        result.append(
            {
                "title": block["title"],
                "start": start,
                "end": end,
                "event_type": block["event_type"],
            }
        )
    return result


def apply_template(db, start_day: date, end_day: date, overwrite: bool = False) -> dict:
    """把作息模板铺到 [start_day, end_day]。幂等：已存在的同名同起点固定块跳过。"""
    if end_day < start_day:
        raise ValueError("结束日期不能早于开始日期")
    if (end_day - start_day).days > 62:
        raise ValueError("一次最多铺 62 天")

    schedule = _schedule(db)
    workdays = _workdays(db)
    created, skipped, removed = 0, 0, 0

    cursor = start_day
    while cursor <= end_day:
        day_start, day_end = day_bounds(cursor)
        existing = (
            db.query(CalendarEvent)
            .filter(
                CalendarEvent.deleted_at.is_(None),
                CalendarEvent.source == "template",
                CalendarEvent.start >= day_start,
                CalendarEvent.start < day_end,
            )
            .all()
        )
        if overwrite:
            for row in existing:
                row.deleted_at = now()
                removed += 1
            existing = []

        for block in _template_blocks(cursor, schedule, workdays):
            same = [
                e
                for e in existing
                if e.title == block["title"] and e.start == block["start"]
            ]
            if same:
                skipped += 1
                continue
            db.add(
                CalendarEvent(
                    title=block["title"],
                    space="shared",
                    start=block["start"],
                    end=block["end"],
                    event_type=block["event_type"],
                    is_fixed=True,
                    buffer_minutes=0,
                    source="template",
                )
            )
            created += 1
        cursor += timedelta(days=1)

    db.commit()
    message = "已铺设 %d 个固定时间块" % created
    if skipped:
        message += "，跳过 %d 个已存在" % skipped
    if removed:
        message += "，替换 %d 个旧块" % removed
    return {"created": created, "skipped": skipped, "removed": removed, "message": message}


def clear_template(db, start_day: date, end_day: date) -> int:
    start = datetime.combine(start_day, time.min)
    end = datetime.combine(end_day + timedelta(days=1), time.min)
    rows = (
        db.query(CalendarEvent)
        .filter(
            CalendarEvent.deleted_at.is_(None),
            CalendarEvent.source == "template",
            CalendarEvent.start >= start,
            CalendarEvent.start < end,
        )
        .all()
    )
    stamp = now()
    for row in rows:
        row.deleted_at = stamp
    db.commit()
    return len(rows)
