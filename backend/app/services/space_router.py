# -*- coding: utf-8 -*-
"""空间判定：一条任务是 LifeOS 还是 WorkOS。

为什么要单独一层，而不是让模型自己猜：
1. 模型没有「空间」概念，之前所有动作都直接沿用当前界面所在的空间，
   在 WorkOS 里说「买菜」，任务就落进工作空间。
2. 模型调用要花钱、要联网，判定这种活用本地词表就够，而且可解释——
   每条判定都能说清「因为命中了哪些词」。
3. 判不准时必须敢说「不确定」，交给人确认，而不是硬猜。

评分算法（可解释、可调）：
- 词表命中 +1.0，用户纠正记录 +1.5（纠正比内置词更可信）
- 所属项目空间 +2.0（项目归属是最强证据）
- 当前界面所在空间只给 +0.25 的弱先验，不能压过词表
- 置信度 = 优势占比 × min(1, 0.55 + 0.15 × 证据总量)
  单命中约 0.70（会问），双命中约 0.85（自动），三处以上接近 1.0
- 置信度 < 0.75 或两侧势均 → need_confirm，不猜
"""
from __future__ import annotations

from typing import Dict, List, Optional

from ..spaces import LIFE, WORK

THRESHOLD = 0.75

# 工作侧词表：会议、汇报、客户、代码、招聘、行政、财务、出差、绩效…
WORK_WORDS = (
    "会议", "开会", "例会", "周会", "评审", "对齐", "排期", "复盘", "汇报", "述职",
    "周报", "日报", "月报", "季报", "报表", "数据", "需求", "方案", "文档", "演示",
    "客户", "甲方", "乙方", "商务", "合同", "报价", "招标", "投标", "订单", "回款",
    "发票", "报销", "预算", "财务", "审计", "合规", "法务", "人事", "招聘", "面试",
    "入职", "离职", "绩效", "考核", "培训", "团建", "出差", "加班", "上线", "发布",
    "版本", "测试", "缺陷", "bug", "代码", "评审", "接口", "服务器", "部署", "运维",
    "老板", "领导", "同事", "下属", "部门", "公司", "工作", "项目", "任务", "kpi",
    "okr", "季度", "年终", "汇报材料", "ppt", "邮件", "工单", "排障", "值班",
)

# 生活侧词表：家庭、健康、家务、社交、学习、财务（个人）、休闲、证件…
LIFE_WORDS = (
    "买菜", "做饭", "洗碗", "打扫", "收拾", "洗衣", "晾衣", "倒垃圾", "取快递", "快递",
    "缴费", "水电", "物业", "房租", "房贷", "还款", "信用卡", "医保", "社保", "公积金",
    "体检", "看病", "挂号", "复诊", "吃药", "疫苗", "牙医", "健身", "跑步", "游泳", "体检报告",
    "爸妈", "父母", "家里", "孩子", "老婆", "老公", "家人", "亲戚", "朋友", "聚会", "生日",
    "婚礼", "随礼", "探望", "打电话", "回家", "旅行", "旅游", "出行", "订票", "机票", "酒店",
    "读书", "看书", "学习", "英语", "背单词", "考试", "证书", "驾照", "年检", "保险",
    "理发", "修手机", "搬家", "收纳", "宠物", "浇花", "遛狗", "追剧", "游戏", "休息", "睡觉",
    "看完", "买", "逛", "预约", "菜", "水果", "超市", "药店", "医院", "银行",
)

WORK_SET = tuple(w.lower() for w in WORK_WORDS)
LIFE_SET = tuple(w.lower() for w in LIFE_WORDS)


def _hits(text: str, words) -> List[str]:
    low = (text or "").lower()
    return [w for w in words if w and w in low]


def load_rules(db) -> Dict[str, str]:
    """读纠正记录：同一词取 hits 高的空间；打平则丢弃，避免来回摇摆。"""
    from ..models import SpaceCorrection

    rules: Dict[str, str] = {}
    scores: Dict[str, Dict[str, int]] = {}
    for row in db.query(SpaceCorrection).all():
        scores.setdefault(row.keyword, {})[row.space] = row.hits or 1
    for keyword, by_space in scores.items():
        ranked = sorted(by_space.items(), key=lambda kv: kv[1], reverse=True)
        if len(ranked) == 1 or ranked[0][1] > ranked[1][1]:
            rules[keyword] = ranked[0][0]
    return rules


def classify(
    title: str,
    description: Optional[str] = None,
    project_space: Optional[str] = None,
    current_space: Optional[str] = None,
    rules: Optional[Dict[str, str]] = None,
) -> dict:
    """返回 {space, confidence, reason, signals, need_confirm}。

    space 为 None 时表示「判不出来」，调用方必须让用户确认，不许兜底。
    """
    text = (title or "") + " " + (description or "")
    signals = []
    score = {LIFE: 0.0, WORK: 0.0}

    work_hits = _hits(text, WORK_SET)
    life_hits = _hits(text, LIFE_SET)
    if work_hits:
        score[WORK] += 1.0 * min(3, len(work_hits))
        signals.append({"type": "keyword", "space": WORK, "words": work_hits[:4], "weight": 1.0})
    if life_hits:
        score[LIFE] += 1.0 * min(3, len(life_hits))
        signals.append({"type": "keyword", "space": LIFE, "words": life_hits[:4], "weight": 1.0})

    learned = []
    for word, space in (rules or {}).items():
        if word and word in text.lower():
            score[space] += 1.5
            learned.append(word)

    # 项目归属是最强证据：直接按项目空间，不再比权重
    if project_space in (LIFE, WORK):
        signals.append({"type": "project", "space": project_space, "weight": 2.0})
        label = "工作" if project_space == WORK else "生活"
        return {
            "space": project_space,
            "confidence": 0.88,
            "reason": "所属项目在%s空间" % label,
            "signals": signals,
            "need_confirm": False,
        }

    # 用户纠正过的词也是强证据：只要命中的规则都指向同一个空间，就照办
    if learned:
        learned_spaces = {(rules or {})[w] for w in learned}
        if len(learned_spaces) == 1:
            space = learned_spaces.pop()
            label = "工作" if space == WORK else "生活"
            signals.append({"type": "learned", "space": space, "words": learned[:4], "weight": 1.5})
            return {
                "space": space,
                "confidence": 0.86,
                "reason": "你之前把「%s」这类事放在%s空间" % (learned[0], label),
                "signals": signals,
                "need_confirm": False,
            }
        return {
            "space": None,
            "confidence": 0.4,
            "reason": "你之前的纠正互相矛盾，需要你指定",
            "signals": signals,
            "need_confirm": True,
        }

    if current_space in (LIFE, WORK):
        # 弱先验：只是「你现在在哪」，不能替用户决定
        score[current_space] += 0.25

    total = score[LIFE] + score[WORK]
    if total <= 0:
        return {
            "space": None,
            "confidence": 0.0,
            "reason": "没有可用线索，需要你指定空间",
            "signals": signals,
            "need_confirm": True,
        }

    top_space = WORK if score[WORK] >= score[LIFE] else LIFE
    share = score[top_space] / total
    confidence = round(share * min(1.0, 0.55 + 0.15 * total), 2)

    # 两侧都有实打实的证据且差距小 → 不要赌
    if score[LIFE] >= 1.0 and score[WORK] >= 1.0 and abs(score[LIFE] - score[WORK]) <= 0.5:
        return {
            "space": None,
            "confidence": confidence,
            "reason": "这句话同时像工作和生活的事，需要你指定",
            "signals": signals,
            "need_confirm": True,
        }

    if confidence < THRESHOLD:
        return {
            "space": None,
            "confidence": confidence,
            "reason": "线索不够明确，需要你指定空间",
            "signals": signals,
            "need_confirm": True,
        }

    label = "工作" if top_space == WORK else "生活"
    boss = signals[0]
    if boss["type"] == "project":
        reason = "所属项目在%s空间" % label
    elif boss["type"] == "learned":
        reason = "你之前把这类事放在%s空间" % label
    else:
        reason = "命中%s词：%s" % (label, "、".join(boss.get("words") or [])[:20])
    return {
        "space": top_space,
        "confidence": confidence,
        "reason": reason,
        "signals": signals,
        "need_confirm": False,
    }


def pick_keyword(title: str, learned_rules: Optional[Dict[str, str]] = None) -> Optional[str]:
    """从标题里挑一个「值得记住」的词。

    优先用已经存在的规则词（重复纠正才能涨 hits），其次用命中的词表词，
    最后退化成标题里的前 6 个字。整句都记会把规则表塞爆，也记不准。
    """
    text = (title or "").strip()
    if not text:
        return None
    for word in (learned_rules or {}):
        if word and word in text.lower():
            return word
    hits = _hits(text, WORK_SET) + _hits(text, LIFE_SET)
    if hits:
        return max(hits, key=len)
    cleaned = "".join(ch for ch in text if ch.isalnum() or "\u4e00" <= ch <= "\u9fff")
    return cleaned[:6] or None


def learn(db, keyword: Optional[str], space: str) -> None:
    """记一次用户纠正。同词同空间累加 hits，不同空间另起一行。"""
    from ..models import SpaceCorrection

    if not keyword or space not in (LIFE, WORK):
        return
    row = (
        db.query(SpaceCorrection)
        .filter(SpaceCorrection.keyword == keyword, SpaceCorrection.space == space)
        .first()
    )
    if row:
        row.hits = (row.hits or 1) + 1
    else:
        db.add(SpaceCorrection(keyword=keyword, space=space, hits=1))
    db.flush()
