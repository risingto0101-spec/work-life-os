# -*- coding: utf-8 -*-
"""Phase 8（V2.1）：AI 建任务的空间判定。

覆盖三件事：
1. 本地分类器该准的准、该不确定的敢说不确定（不猜）；
2. AI 给的空间与规则冲突时的取舍；
3. 应用动作时真的按判定结果落库，用户改了空间会学习。
"""
from __future__ import annotations

import json

import pytest

from app.database import SessionLocal
from app.models import AiSuggestion, Project, Task
from app.services import ai_service, space_router


# ---------- 1. 分类器本身 ----------


def test_work_keywords_go_work():
    r = space_router.classify("整理客户合同并报价", current_space="life")
    assert r["space"] == "work"
    assert r["confidence"] >= 0.75
    assert not r["need_confirm"]


def test_life_keywords_go_life():
    r = space_router.classify("周六去买菜，顺便取快递", current_space="work")
    assert r["space"] == "life"
    assert not r["need_confirm"]


def test_empty_title_must_confirm():
    r = space_router.classify("", current_space="life")
    assert r["space"] is None
    assert r["need_confirm"] is True


def test_neutral_word_must_confirm():
    # 「看一下」既不像工作也不像生活，只能问
    r = space_router.classify("看一下那个东西", current_space="work")
    assert r["space"] is None
    assert r["need_confirm"] is True


def test_single_hit_is_not_enough():
    # 只命中一个词的置信度约 0.70，低于阈值 → 让人确认，不许硬猜
    r = space_router.classify("体检", current_space="work")
    assert r["space"] is None or r["confidence"] < 0.75
    assert r["need_confirm"] is True


def test_both_sides_conflict_must_confirm():
    r = space_router.classify("买一台服务器", current_space="life")
    assert r["need_confirm"] is True


def test_project_space_is_strong_signal():
    r = space_router.classify("写点东西", project_space="work", current_space="life")
    assert r["space"] == "work"
    assert r["confidence"] >= 0.75


def test_current_space_is_only_a_weak_prior():
    # 在生活空间里说工作的事，词表必须压过「你现在在哪」
    r = space_router.classify("准备周报和汇报材料", current_space="life")
    assert r["space"] == "work"


def test_learned_rule_wins():
    rules = {"买菜": "work"}  # 故意反常识，验证纠正记录确实生效
    r = space_router.classify("买菜", rules=rules)
    assert r["space"] == "work"


def test_multi_hit_confidence_is_high():
    r = space_router.classify("跟客户开会，然后写周报和汇报材料")
    assert r["confidence"] >= 0.9


def test_pick_keyword_prefers_existing_rule():
    kw = space_router.pick_keyword("买菜", {"买菜": "work"})
    assert kw == "买菜"


def test_pick_keyword_falls_back_to_short_prefix():
    kw = space_router.pick_keyword("把那个东西搬到另一个地方去")
    assert kw
    assert len(kw) <= 6


# ---------- 2. 动作级判定 ----------


@pytest.fixture()
def db():
    from app.services.db_init import ensure_schema

    ensure_schema()
    session = SessionLocal()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


def _action(kind="create_task", title="", space_hint=None, project_id=None):
    after = {"title": title}
    if project_id:
        after["project_id"] = project_id
    return {
        "kind": kind,
        "after": after,
        "space_hint": space_hint,
        "invalid": False,
        "stale": False,
    }


def test_ai_hint_used_when_rule_has_nothing(db):
    actions = ai_service.resolve_action_spaces(db, [_action(title="看一下资料", space_hint="work")], "life")
    assert actions[0]["space"] == "work"
    assert actions[0]["space_source"] == "ai"


def test_rule_beats_ai_hint_when_confident(db):
    actions = ai_service.resolve_action_spaces(
        db, [_action(title="整理客户合同并报价", space_hint="life")], "life"
    )
    assert actions[0]["space"] == "work"
    assert actions[0]["space_conflict"] is True


def test_unclear_action_needs_confirm(db):
    actions = ai_service.resolve_action_spaces(db, [_action(title="处理一下那个")], "work")
    assert actions[0]["space"] is None
    assert actions[0]["space_need_confirm"] is True


def test_existing_task_follows_its_own_space(db):
    task = Task(title="已有任务", space="work", status="todo")
    db.add(task)
    db.flush()
    action = {"kind": "complete_task", "target_id": task.id, "invalid": False, "stale": False}
    actions = ai_service.resolve_action_spaces(db, [action], "life")
    assert actions[0]["space"] == "work"
    assert actions[0]["space_source"] == "object"


def test_space_summary_counts():
    actions = [
        {"space": "work", "invalid": False},
        {"space": "work", "invalid": False},
        {"space": "life", "invalid": False},
        {"space": None, "invalid": False},
    ]
    assert ai_service.space_summary(actions) == {"life": 1, "work": 2, "unclear": 1}


# ---------- 3. 落库行为 ----------


def _suggestion(db, actions, space="work"):
    row = AiSuggestion(
        scene="temp_task",
        space=space,
        status="pending",
        payload=json.dumps({"scene": "temp_task", "space": space, "proposed_actions": actions}, ensure_ascii=False),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def test_apply_uses_action_space_not_current(db):
    """核心回归：在 WorkOS 里说「买菜」，任务必须落 LifeOS。"""
    actions = [
        {
            "kind": "create_task",
            "after": {"title": "买菜和取快递"},
            "space": "life",
            "invalid": False,
            "stale": False,
        }
    ]
    row = _suggestion(db, actions, space="work")
    result = ai_service.apply_suggestion(db, row, ["0"])
    assert result["ok"] == 1
    task = db.query(Task).filter(Task.id == result["results"][0]["task_id"]).first()
    assert task.space == "life"
    assert result["by_space"] == {"life": 1, "work": 0}


def test_apply_without_space_is_rejected(db):
    actions = [{"kind": "create_task", "after": {"title": "处理一下"}, "space": None,
                "invalid": False, "stale": False}]
    row = _suggestion(db, actions, space="work")
    with pytest.raises(ValueError) as exc:
        ai_service.apply_suggestion(db, row, ["0"])
    assert "空间" in str(exc.value)


def test_override_space_and_learn(db):
    actions = [
        {"kind": "create_task", "after": {"title": "整理报销单"}, "space": "work",
         "invalid": False, "stale": False}
    ]
    row = _suggestion(db, actions, space="work")
    result = ai_service.apply_suggestion(db, row, ["0"], space_overrides={"0": "life"})
    assert result["results"][0]["space"] == "life"
    task = db.query(Task).filter(Task.id == result["results"][0]["task_id"]).first()
    assert task.space == "life"
    rules = space_router.load_rules(db)
    assert rules.get("整理报销单") == "life" or "报销" in rules


def test_cross_space_project_is_blocked(db):
    project = Project(name="工作项目", space="work", status="active")
    db.add(project)
    db.flush()
    actions = [
        {
            "kind": "create_task",
            "after": {"title": "买菜", "project_id": project.id},
            "space": "life",
            "invalid": False,
            "stale": False,
        }
    ]
    row = _suggestion(db, actions, space="life")
    with pytest.raises(ValueError) as exc:
        ai_service.apply_suggestion(db, row, ["0"])
    assert "项目属于" in str(exc.value)


def test_undo_soft_deletes_created_task(db):
    actions = [
        {"kind": "create_task", "after": {"title": "待撤销的任务"}, "space": "life",
         "invalid": False, "stale": False}
    ]
    row = _suggestion(db, actions, space="life")
    result = ai_service.apply_suggestion(db, row, ["0"])
    task_id = result["results"][0]["task_id"]
    undo = ai_service.undo_suggestion(db, row)
    assert undo["undone"] == 1
    task = db.query(Task).filter(Task.id == task_id).first()
    assert task.deleted_at is not None
