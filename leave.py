# -*- coding: utf-8 -*-
"""请休假 + 替班联动：假种额度、分级审批、替班缺口、推荐与手动指定、替班校验与落库。"""
import json
from datetime import date, timedelta

import db
import rules
import scheduler as sch
import attendance
import biweek

LEAVE_TYPES = ["年假", "病假", "事假", "婚假", "产假/陪产假", "育儿假", "学习假"]
QUOTA_TYPES = ["年假", "调休", "病假", "事假", "婚假", "产假/陪产假", "育儿假", "学习假"]
FIXED_BASE = {"病假": 10.0, "事假": 5.0, "产假/陪产假": 158.0, "学习假": 5.0}
def _smart_gap_key(gap):
    """缺口是否属于新智能排班双周周期；是则返回存储 key（周期起始日）。"""
    if not gap:
        return ""
    try:
        import smart_schedule as _ss
        for k in (gap.get("month"), gap.get("period_key")):
            if k and _ss.is_managed_month(k):
                return k
    except Exception:
        pass
    return ""


SHIFT_TIME_TEXT = {"A": "A 班 08:00–16:00", "P": "P 班 16:00–24:00", "N": "N 班 24:00–08:00",
                   "一线": "一线（病房白班 08:00–16:00）", "夜班": "夜班（16:00–次日 08:00）",
                   "急诊": "急诊（16:00–次日 08:00）", "二线": "二线（24小时值班）", "手术日": "手术日", "门诊日": "门诊日",
                   "跟台": "跟台", "跟诊": "跟诊", "助教": "助教", "跟班": "手术跟班", "治疗": "治疗班（白班 08:00–16:00）", "早班": "早班 08:00–16:00",
                   "小夜": "小夜 16:00–24:00", "大夜": "大夜 24:00–08:00",
                   "病房白班·一线": "一线（08:00–16:00）", "病房夜班·一线": "一线（16:00–次日 08:00）",
                   "急诊夜班·一线": "急诊（16:00–次日 08:00）", "病房白班·二线": "二线（24小时值班）",
                   "病房夜班·二线": "二线（24小时值班）", "急诊夜班·二线": "急诊（24小时值班）"}
def quota_formula_text(cfg=None):
    """假种与额度说明（婚假/育儿假参数取规则配置，缺省默认 15 / 10 天 / 3 周岁）。"""
    cfg = cfg or {}
    try:
        marriage = int(cfg.get("leave_marriage_days", 15))
    except Exception:
        marriage = 15
    try:
        parental = int(cfg.get("leave_parental_days_per_child", 10))
    except Exception:
        parental = 10
    try:
        age_max = int(cfg.get("leave_parental_child_age_max", 3))
    except Exception:
        age_max = 3
    return ("年假按工龄自动计算：<1 年 0 天；1–10 年 5 天；10–20 年 10 天；≥20 年 15 天；"
            "调休 = 本月加班工时 ÷ 8（按周 >40h 部分累计）+ 人工调整；病假 10 天/年；事假 5 天/年；"
            "婚假一次性 %d 天（默认 15 天，规则配置页可按属地政策调整）；产假/陪产假 158 天；"
            "育儿假每孩每年 %d 天（%d 周岁以下子女，默认 10 天，参数可在规则配置页调整；默认按 1 名子女计，多孩可人工修正额度）；"
            "学习假 5 天/年；所有人工调整均需填写理由并留痕。" % (marriage, parental, age_max))


QUOTA_FORMULA_TEXT = quota_formula_text({})


def _comp_base_map(month=None):
    month = month or db.current_month()
    stats = attendance.get_attendance_stats(month)
    return {s["person_id"]: s["comp_days"] for s in stats}


def quota_adjust_sum(person_id, leave_type):
    with db.db() as conn:
        r = conn.execute("SELECT COALESCE(SUM(delta), 0) FROM quota_adjustments WHERE person_id=? AND leave_type=?",
                         (person_id, leave_type)).fetchone()
        return round(float(r[0] or 0), 2)


def used_days(person_id, leave_type):
    with db.db() as conn:
        r = conn.execute("SELECT COALESCE(SUM(days), 0) FROM leave_requests WHERE person_id=? AND leave_type=? AND status='已批准'",
                         (person_id, leave_type)).fetchone()
        return int(r[0] or 0)


def get_quota(person_id, leave_type, comp_map=None):
    person = db.get_person(person_id)
    if person is None:
        return {"base": 0.0, "adjust": 0.0, "total": 0.0, "used": 0.0, "remaining": 0.0}
    cfg = rules.get_config()
    if leave_type == "年假":
        base = float(db.annual_leave_base(person["hire_date"]))
    elif leave_type == "调休":
        if comp_map is None:
            comp_map = _comp_base_map()
        base = float(comp_map.get(person_id, 0.0))
    elif leave_type == "婚假":
        try:
            base = float(cfg.get("leave_marriage_days", 15))
        except Exception:
            base = 15.0
    elif leave_type == "育儿假":
        try:
            base = float(cfg.get("leave_parental_days_per_child", 10))
        except Exception:
            base = 10.0
    else:
        base = float(FIXED_BASE.get(leave_type, 0.0))
    adjust = quota_adjust_sum(person_id, leave_type)
    total = round(base + adjust, 2)
    used = float(used_days(person_id, leave_type))
    return {"base": base, "adjust": adjust, "total": total, "used": used, "remaining": round(total - used, 2)}


def get_all_quotas(month=None):
    persons = db.get_persons()
    comp_map = _comp_base_map(month)
    result = []
    for p in persons:
        item = {"person": p, "quotas": {}}
        for lt in QUOTA_TYPES:
            item["quotas"][lt] = get_quota(p["id"], lt, comp_map)
        result.append(item)
    return result


def add_quota_adjustment(person_id, leave_type, delta, reason, operator):
    actor, _err = db.require_actor()
    if _err:
        return _err
    if (not actor.get("is_approver")) or actor.get("role") not in ("科主任", "护士长"):
        return {"ok": False, "msg": "无权限：仅科主任、护士长可人工调整额度。"}
    operator = db.actor_display(actor)
    reason = (reason or "").strip()
    if leave_type not in QUOTA_TYPES:
        return {"ok": False, "msg": "假种无效。"}
    try:
        delta = round(float(delta), 2)
    except Exception:
        return {"ok": False, "msg": "调整天数必须是数字。"}
    if abs(delta) < 1e-9:
        return {"ok": False, "msg": "调整天数不能为 0。"}
    if not reason:
        return {"ok": False, "msg": "额度人工调整必须填写理由。"}
    person = db.get_person(person_id)
    if person is None:
        return {"ok": False, "msg": "人员不存在。"}
    before = get_quota(person_id, leave_type)
    with db.db() as conn:
        conn.execute("INSERT INTO quota_adjustments (person_id, leave_type, delta, reason, operator, created_at) VALUES (?,?,?,?,?,?)",
                     (person_id, leave_type, delta, reason, operator, db.now_str()))
    after = get_quota(person_id, leave_type)
    db.add_log(operator, "请休假", "额度人工调整", target="%s · %s额度" % (person["name"], leave_type),
               old_value="总额 %.1f 天（基础 %.1f + 调整 %+.1f）" % (before["total"], before["base"], before["adjust"]),
               new_value="总额 %.1f 天（基础 %.1f + 调整 %+.1f）" % (after["total"], after["base"], after["adjust"]),
               reason=reason, detail="本次调整 %+.1f 天" % delta)
    return {"ok": True}


# ---------------------------------------------------------------------------
# 请假申请与审批
# ---------------------------------------------------------------------------
def recommended_leave_date():
    """演示推荐请假日期：优先下月 4 日（若下月已有排班），否则本月最近的满足 c=3 的未过日期（4/11/18/25 日）。"""
    t = date.today()
    nm = db.add_months(t, 1)
    nm_str = nm.strftime("%Y-%m")
    if sch.get_month_status(nm_str) is not None and db.month_days(nm_str) >= 4:
        return date(nm.year, nm.month, 4)
    cm = db.current_month()
    if sch.get_month_status(cm) is not None:
        for d in (4, 11, 18, 25):
            if d > db.month_days(cm):
                continue
            dt = date(t.year, t.month, d)
            if dt >= t:
                return dt
    return date(nm.year, nm.month, 4)


def resolve_targets(person_id, start_date, end_date, month_hint=None):
    """解析某人在日期范围内的已排班次（双周优先，双周当日已排休则不回落月度；无覆盖双周时回落月度）。"""
    try:
        start = db.parse_date(start_date)
        end = db.parse_date(end_date)
    except Exception:
        return []
    if end < start:
        return []
    person = db.get_person(person_id)
    if person is None:
        return []
    targets = []
    period_cache = {}
    month_cache = {}
    smart_cache = {}
    try:
        import smart_schedule as _ss_mod
    except Exception:
        _ss_mod = None
    d = start
    while d <= end:
        ds = d.isoformat()
        ym = ds[:7]
        if _ss_mod is not None:
            _pk = biweek.period_key_for(d)
            if _pk not in smart_cache:
                smart_cache[_pk] = _ss_mod.is_managed_month(_pk)
            if ym not in smart_cache:
                smart_cache[ym] = _ss_mod.is_managed_month(ym)
            if smart_cache[_pk] or smart_cache[ym]:
                targets.extend(_ss_mod.assignments_for_leave(person_id, ds))
                d += timedelta(days=1)
                continue
        pk = biweek.period_key_for(d)
        if pk not in period_cache:
            pm = biweek.get_period(pk)
            period_cache[pk] = (pm, biweek.rows_lookup(biweek.get_period_rows(pk)) if pm is not None else {})
        pmeta, bw_map = period_cache[pk]
        bw_row = bw_map.get((person_id, ds)) if pmeta is not None else None
        handled = False
        if pmeta is not None and bw_row is not None:
            handled = True
            if bw_row["shift"] != "休":
                targets.append({"work_date": ds, "shift": bw_row["shift"], "group_name": bw_row["group_name"],
                                "scope": "双周", "period_key": pk, "month": ym})
        if not handled:
            if ym not in month_cache:
                mrows = sch.get_month_rows(ym) if sch.get_month_status(ym) is not None else []
                month_cache[ym] = sch.rows_lookup(mrows)
            mrow = month_cache[ym].get((person_id, ds))
            if mrow is not None and mrow["shift"] != "休":
                targets.append({"work_date": ds, "shift": mrow["shift"], "group_name": mrow["group_name"],
                                "scope": "月度", "period_key": "", "month": ym})
        d += timedelta(days=1)
    return targets


def compute_involved_shifts(person_id, start, end, month=None):
    """保持旧签名兼容：内部改为 resolve_targets（双周优先，其次月度）。"""
    try:
        return resolve_targets(person_id, start, end)
    except Exception:
        return []


def _has_schedule_source(start, end):
    """日期范围内是否存在双周周期或月度排班（用于提交请假时的可用性校验）；含新智能排班双周周期。"""
    has_bw = False
    has_month = False
    d = start
    try:
        import smart_schedule as _ss
    except Exception:
        _ss = None
    while d <= end:
        pk = biweek.period_key_for(d)
        if biweek.get_period(pk) is not None:
            has_bw = True
        if _ss is not None and _ss.is_managed_month(pk):
            has_bw = True
        if sch.get_month_status(d.isoformat()[:7]) is not None:
            has_month = True
        if has_bw and has_month:
            break
        d += timedelta(days=1)
    return has_bw, has_month


def submit_leave(person_id, leave_type, start, end, reason, operator, proxy_reason=""):
    reason = (reason or "").strip()
    proxy_reason = (proxy_reason or "").strip()
    actor0, _e0 = db.require_actor()
    if _e0:
        return _e0
    person_id = int(person_id) if person_id is not None else int(actor0["person_id"])
    actor, target, err = db.authorize_submission(person_id, proxy_reason=proxy_reason, allow_proxy=True)
    if err:
        return err
    person = target
    is_proxy = 1 if int(actor["person_id"]) != int(person["id"]) else 0
    try:
        start = db.parse_date(start)
        end = db.parse_date(end)
    except Exception:
        return {"ok": False, "msg": "请假起止日期格式无效，请使用 YYYY-MM-DD 或日期控件选择。"}
    if person["status"] != "在岗":
        return {"ok": False, "msg": "%s 当前状态为「%s」，不参与排班，无需请假。" % (person["name"], person["status"])}
    if leave_type not in LEAVE_TYPES:
        return {"ok": False, "msg": "假种无效。"}
    if not reason:
        return {"ok": False, "msg": "请填写请假事由。"}
    if end < start:
        return {"ok": False, "msg": "结束日期不能早于开始日期。"}
    if start.strftime("%Y-%m") != end.strftime("%Y-%m"):
        return {"ok": False, "msg": "请假的起止日期须在同一个自然月内（便于按当月排班计算涉及班次与替班缺口）。"}
    days = (end - start).days + 1
    has_bw, has_month = _has_schedule_source(start, end)
    if not has_bw and not has_month:
        return {"ok": False, "msg": "暂无排班（双周周期或月度排班），无法计算涉及班次，暂不能提交。请先在「智能排班」生成双周/月度草稿。"}
    quota = get_quota(person_id, leave_type)
    if quota["remaining"] < days:
        return {"ok": False, "msg": "%s 的%s额度不足：剩余 %.1f 天，本次申请 %d 天。请先人工调整额度。" % (
            person["name"], leave_type, quota["remaining"], days)}
    with db.db() as conn:
        overlap = conn.execute(
            "SELECT COUNT(*) FROM leave_requests WHERE person_id=? AND status != '已驳回' AND NOT (end_date < ? OR start_date > ?)",
            (person_id, start.isoformat(), end.isoformat())).fetchone()[0]
    if overlap > 0:
        return {"ok": False, "msg": "该人员在所选日期范围内已有请假申请（未驳回），请勿重复提交。"}
    involved = resolve_targets(person_id, start, end)
    notice_days = (start - date.today()).days
    advance_ok = 1 if notice_days >= 7 else 0
    required_role = "护士长" if person["category"] == "护士" else "科主任"
    basis_month = start.strftime("%Y-%m")
    now = db.now_str()
    actor_label = db.actor_display(actor)
    proxy_txt = ""
    if is_proxy:
        proxy_txt = "；代办人：%s（ID=%s，账号=%s，角色=%s），代办理由：%s，代办时间：%s" % (
            actor.get("name"), actor.get("person_id"), actor.get("account"), actor.get("role"), proxy_reason, now)
    with db.db() as conn:
        cur = conn.execute(
            "INSERT INTO leave_requests (person_id, leave_type, start_date, end_date, days, reason, status, basis_month, created_at, operator, "
            "notice_days, advance_ok, required_role, is_proxy, proxy_by_id, proxy_by_name, proxy_by_account, proxy_by_role, proxy_reason, proxy_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (person_id, leave_type, start.isoformat(), end.isoformat(), days, reason, "待审核", basis_month,
             now, actor_label, notice_days, advance_ok, required_role,
             is_proxy, actor["person_id"] if is_proxy else 0, actor.get("name") if is_proxy else "",
             actor.get("account") if is_proxy else "", actor.get("role") if is_proxy else "",
             proxy_reason if is_proxy else "", now if is_proxy else ""))
        leave_id = cur.lastrowid
        db.add_log(actor_label, "请休假", "提交请假申请（代办）" if is_proxy else "提交请假申请",
                   target="%s · %s · %s 至 %s（%d 天）" % (person["name"], leave_type, rules.fmt_md(start.isoformat()),
                                                     rules.fmt_md(end.isoformat()), days),
                   new_value="待审核（审核人：%s）" % required_role,
                   detail="事由：%s；提前期 %d 天（%s）；涉及班次 %d 个（双周优先/月度兜底）：%s；申请人：%s（ID=%s，账号=%s，类别=%s）；是否代办：%s%s" % (
                       reason, notice_days, "满足≥7天" if advance_ok else "不足7天需特批", len(involved),
                       "、".join("%s %s（%s，%s）" % (rules.fmt_md(x["work_date"]), x["shift"], x["group_name"], x.get("scope") or "月度") for x in involved) or "无",
                       person["name"], person["id"], person.get("account") or "", person.get("category") or "",
                       "是" if is_proxy else "否", proxy_txt),
                   conn=conn)
    return {"ok": True, "leave_id": leave_id, "involved": involved, "required_role": required_role,
            "notice_days": notice_days, "advance_ok": advance_ok, "is_proxy": bool(is_proxy)}


def required_level_text(person, shift, cfg):
    if (person.get("group_name") or "") == "手术跟班" or person.get("name") in ("马晓东", "高翔", "林小满"):
        return "手术跟台团队"
    if person["category"] == "护士":
        if cfg.get("substitute_level_mode") == "N2+":
            return "N2 及以上护理（同组带教能力）"
        return "%s 及以上护理" % (person.get("nurse_level") or "N2")
    if person["category"] == "医生":
        if shift in ("一线", "二线", "夜班", "急诊"):
            return "主治医师及以上"
        return "同类别医生"
    return "同类别医助"


def review_leave(leave_id, approve, opinion, operator):
    """单级审核：护士→护士长；医生/医助→科主任。服务端校验真实登录身份与归口。"""
    actor, _err = db.require_actor()
    if _err:
        return _err
    if (not actor.get("is_approver")) or actor.get("role") not in ("科主任", "护士长"):
        return {"ok": False, "msg": "无权限：仅对应审核人（科主任 / 护士长）可审核请假申请。"}
    opinion = (opinion or "").strip()
    with db.db() as conn:
        r = conn.execute(
            "SELECT l.*, p.name AS person_name, p.category, p.nurse_level, p.title FROM leave_requests l JOIN persons p ON p.id=l.person_id WHERE l.id=?",
            (leave_id,)).fetchone()
        if r is None:
            return {"ok": False, "msg": "请假申请不存在。"}
        lv = dict(r)
    required = lv.get("required_role") or ("护士长" if lv["category"] == "护士" else "科主任")
    if actor.get("role") != required:
        return {"ok": False, "msg": "跨归口审核被拒绝：该申请须由%s审核，%s无权审核。" % (required, actor.get("role"))}
    operator = db.actor_display(actor)
    if lv["status"] != "待审核":
        return {"ok": False, "msg": "当前状态为「%s」，不能审核。" % lv["status"]}
    now = db.now_str()
    target = "%s · %s %s 至 %s（%d 天）" % (lv["person_name"], lv["leave_type"], rules.fmt_md(lv["start_date"]),
                                           rules.fmt_md(lv["end_date"]), lv["days"])
    if not approve:
        if not opinion:
            return {"ok": False, "msg": "驳回必须填写审核意见。"}
        with db.db() as conn:
            conn.execute(
                "UPDATE leave_requests SET status='已驳回', reviewer=?, review_opinion=?, reviewed_at=?, "
                "second_reviewer=?, second_opinion=?, second_time=? WHERE id=?",
                (operator, opinion, now, operator, opinion, now, leave_id))
            db.add_log(operator, "请休假", "驳回（%s）" % required, target=target, old_value="待审核",
                       new_value="已驳回", reason=opinion, conn=conn)
        return {"ok": True, "status": "已驳回", "gaps": 0}
    if int(lv.get("advance_ok", 1) or 0) == 0 and not opinion:
        return {"ok": False, "msg": "不足提前 7 天，特批通过须填写审批说明。"}
    quota = get_quota(lv["person_id"], lv["leave_type"])
    if quota["remaining"] < lv["days"]:
        return {"ok": False, "msg": "额度不足：剩余 %.1f 天，本次请假 %d 天，无法批准。请先人工调整额度或驳回。" % (quota["remaining"], lv["days"])}
    cfg = rules.get_config()
    person = db.get_person(lv["person_id"])
    involved = resolve_targets(lv["person_id"], lv["start_date"], lv["end_date"])
    with db.db() as conn:
        conn.execute(
            "UPDATE leave_requests SET status='已批准', reviewer=?, review_opinion=?, reviewed_at=?, "
            "second_reviewer=?, second_opinion=?, second_time=? WHERE id=?",
            (operator, opinion, now, operator, opinion, now, leave_id))
        gap_desc = []
        for sh in involved:
            req = required_level_text(person, sh["shift"], cfg)
            scope = sh.get("scope") or "月度"
            _gmonth = sh.get("month") or sh["work_date"][:7]
            conn.execute(
                "INSERT INTO substitution_gaps (leave_id, person_id, month, gap_date, shift, group_name, required_level, status, created_at, scope, period_key) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (leave_id, lv["person_id"], _gmonth, sh["work_date"], sh["shift"], sh["group_name"], req, "待替班", now, scope, sh.get("period_key") or ""))
            gap_desc.append("%s %s 班（%s，%s）" % (rules.fmt_md(sh["work_date"]), sh["shift"], sh["group_name"], scope))
        special = ""
        if int(lv.get("advance_ok", 1) or 0) == 0:
            special = "；不足提前期 %d 天特批说明：%s" % (int(lv.get("notice_days") or 0), opinion)
        db.add_log(operator, "请休假", "审核通过（%s）" % required, target=target, old_value="待审核",
                   new_value="已批准", reason=opinion,
                   detail=(("自动生成替班缺口 %d 个（状态：待替班）：%s" % (len(involved), "、".join(gap_desc))) if involved else "请假期间无排班班次，不产生替班缺口") + special,
                   conn=conn)
    # v0.28：审批通过后考勤表即时显示「无需打卡」（静默重判，不新增日志、不影响请假返回）
    try:
        import attendance as att_mod
        att_mod.rejudge_month((lv.get("start_date") or "")[:7], operator, log=False)
    except Exception:
        pass
    return {"ok": True, "status": "已批准", "gaps": len(involved)}


def list_leaves():
    sql = ("SELECT l.*, p.name AS person_name, p.category, p.group_name, p.nurse_level, p.title "
           "FROM leave_requests l JOIN persons p ON p.id=l.person_id ORDER BY l.id DESC")
    with db.db() as conn:
        rows = db.rows_to_dicts(conn.execute(sql).fetchall())
    all_gaps = list_gaps()
    for r in rows:
        gaps = [g for g in all_gaps if g["leave_id"] == r["id"]]
        r["gaps"] = gaps
        if gaps:
            # 以缺口记录为准展示涉及班次（替班完成后请假人当日班次已变为休，仍能看到原排班；含双周/月度范围）
            r["involved"] = [{"work_date": g["gap_date"], "shift": g["shift"], "group_name": g["group_name"],
                              "scope": g.get("scope") or "月度", "period_key": g.get("period_key") or ""} for g in gaps]
            r["involved"].sort(key=lambda x: x["work_date"])
        else:
            r["involved"] = resolve_targets(r["person_id"], r["start_date"], r["end_date"])
    return rows


# ---------------------------------------------------------------------------
# 替班缺口、推荐、预演与确认
# ---------------------------------------------------------------------------
def list_gaps(status=None, month=None):
    sql = ("SELECT g.*, p.name AS person_name, p.category, p.group_name AS home_group, p.nurse_level, p.title, "
           "f.name AS filled_by_name, l.leave_type, l.start_date AS leave_start, l.end_date AS leave_end "
           "FROM substitution_gaps g JOIN persons p ON p.id=g.person_id "
           "LEFT JOIN persons f ON f.id=g.filled_by LEFT JOIN leave_requests l ON l.id=g.leave_id WHERE 1=1")
    args = []
    if status:
        sql += " AND g.status=?"
        args.append(status)
    if month:
        sql += " AND g.month=?"
        args.append(month)
    sql += " ORDER BY g.gap_date, g.id"
    with db.db() as conn:
        return db.rows_to_dicts(conn.execute(sql, args).fetchall())


def get_gap(gap_id):
    for g in list_gaps():
        if g["id"] == gap_id:
            return g
    return None


def _week_of(dstr):
    d = db.parse_date(dstr)
    monday = d - timedelta(days=d.weekday())
    return monday.isoformat(), (monday + timedelta(days=6)).isoformat()


def _weekly_night_count(person_id, month_rows, dstr, category):
    night_states = rules.NIGHT_STATES.get(category, set())
    mon, sun = _week_of(dstr)
    cnt = 0
    for r in month_rows:
        if r["person_id"] == person_id and mon <= r["work_date"] <= sun and r["shift"] in night_states:
            cnt += 1
    return cnt


def recommend_substitutes(gap, cfg=None):
    """推荐口径：当日已排休 + 同类别 + 层级/职称达标（默认 N2 及以上）+ 本周夜班未超上限（默认 3）。"""
    if (gap.get("scope") or "月度") == "双周" and not _smart_gap_key(gap):
        return biweek.recommend_substitutes(gap, cfg)
    if cfg is None:
        cfg = rules.get_config()
    persons = db.get_persons()
    p_by_id = {p["id"]: p for p in persons}
    orig = p_by_id.get(gap["person_id"])
    if orig is None:
        return []
    rows = sch.get_month_rows(gap["month"])
    lk = sch.rows_lookup(rows)
    limit = int(cfg.get("substitute_weekly_night_limit", 3))
    mode = cfg.get("substitute_level_mode", "N2+")
    is_night_gap = gap["shift"] in ("N", "一线", "二线", "夜班", "急诊")
    _smart_avail = None
    try:
        import smart_schedule as _ss_mod2
        _sk = _smart_gap_key(gap)
        if _sk:
            _smart_avail = _ss_mod2.availability_map(_sk)
    except Exception:
        _smart_avail = None
    recommended = []
    for p in persons:
        if p["id"] == gap["person_id"] or p["status"] != "在岗":
            continue
        if p["category"] != orig["category"]:
            continue
        if _smart_avail is not None and (p["id"], gap["gap_date"]) in _smart_avail:
            continue
        r = lk.get((p["id"], gap["gap_date"]))
        cur = r["shift"] if r else None
        if cur != "休":
            continue
        level_ok = True
        level_desc = ""
        if p["category"] == "护士":
            if mode == "N2+":
                level_ok = rules.level_rank(p.get("nurse_level")) >= 2
                level_desc = "%s（≥N2）" % (p.get("nurse_level") or "")
            else:
                level_ok = rules.level_rank(p.get("nurse_level")) >= rules.level_rank(orig.get("nurse_level"))
                level_desc = "%s（≥%s）" % (p.get("nurse_level") or "", orig.get("nurse_level") or "")
        elif p["category"] == "医生":
            if gap["shift"] in ("一线", "二线", "夜班", "急诊"):
                level_ok = rules.title_rank(p.get("title")) >= 2
                level_desc = "%s（主治及以上）" % p.get("title")
            else:
                level_desc = p.get("title") or ""
            if gap["shift"] in ("一线", "夜班", "急诊") and p.get("needs_backup"):
                level_ok = False
        if not level_ok:
            continue
        wn = _weekly_night_count(p["id"], rows, gap["gap_date"], p["category"])
        if is_night_gap:
            if wn + 1 > limit:
                continue
            night_desc = "本周夜班 %d 个，替班后 %d 个（≤%d）" % (wn, wn + 1, limit)
        else:
            if wn > limit:
                continue
            night_desc = "本周夜班 %d 个（≤%d）" % (wn, limit)
        reason = "当日已排休；%s；%s" % (level_desc, night_desc)
        recommended.append({"person": p, "reason": reason, "weekly_nights": wn, "current_shift": cur})
    return recommended


def candidates_for_gap(gap):
    """全部可手动指定人员（同类别、在岗、非请假本人），并标注是否在推荐名单及当日原班次。"""
    if (gap.get("scope") or "月度") == "双周" and not _smart_gap_key(gap):
        return biweek.candidates_for_gap(gap)
    persons = db.get_persons()
    orig = db.get_person(gap["person_id"])
    rows = sch.get_month_rows(gap["month"])
    lk = sch.rows_lookup(rows)
    rec_ids = set(x["person"]["id"] for x in recommend_substitutes(gap))
    res = []
    if orig is None:
        return res
    for p in persons:
        if p["id"] == gap["person_id"] or p["status"] != "在岗" or p["category"] != orig["category"]:
            continue
        r = lk.get((p["id"], gap["gap_date"]))
        res.append({"person": p, "shift": r["shift"] if r else "休", "group_name": r["group_name"] if r else "",
                    "recommended": p["id"] in rec_ids})
    return res


def preview_substitution(gap_id, recipient_id):
    gap = get_gap(gap_id)
    if gap is None:
        return {"ok": False, "msg": "替班缺口不存在。"}
    _sk3 = _smart_gap_key(gap)
    if _sk3:
        try:
            import smart_schedule as _ss_mod3
            return _ss_mod3.preview_substitution(gap, recipient_id)
        except Exception as e:
            return {"ok": False, "msg": "智能双周替班预演失败：%s" % e}
    if (gap.get("scope") or "月度") == "双周":
        try:
            return biweek.preview_substitution(gap, recipient_id)
        except Exception as e:
            return {"ok": False, "msg": "双周替班预演失败：%s" % e}
    if gap["status"] != "待替班":
        return {"ok": False, "msg": "该缺口已补齐。"}
    rec = db.get_person(recipient_id)
    orig = db.get_person(gap["person_id"])
    if rec is None or orig is None:
        return {"ok": False, "msg": "人员不存在。"}
    if rec["id"] == orig["id"]:
        return {"ok": False, "msg": "不能指定请假本人替班。"}
    if rec["category"] != orig["category"]:
        return {"ok": False, "msg": "仅支持同类别人员替班。"}
    if rec["status"] != "在岗":
        return {"ok": False, "msg": "%s 当前状态为「%s」，不能替班。" % (rec["name"], rec["status"])}
    month = gap["month"]
    before_rows = sch.get_month_rows(month)
    persons = db.get_persons()
    cfg = rules.get_config()
    lk = sch.rows_lookup(before_rows)
    orig_row = lk.get((orig["id"], gap["gap_date"]))
    rec_row = lk.get((rec["id"], gap["gap_date"]))
    old_orig = orig_row["shift"] if orig_row else "休"
    old_orig_group = orig_row["group_name"] if orig_row else gap["group_name"]
    old_rec = rec_row["shift"] if rec_row else "休"
    old_rec_group = rec_row["group_name"] if rec_row else (rec.get("group_name") or "")
    before = rules.validate_schedule(month, before_rows, persons, cfg)
    after_rows = sch.build_edited_rows(month, [
        (orig["id"], gap["gap_date"], "休", old_orig_group),
        (rec["id"], gap["gap_date"], gap["shift"], gap["group_name"]),
    ])
    after = rules.validate_schedule(month, after_rows, persons, cfg)
    relevant = rules.diff_violations(before, after, [(orig["id"], gap["gap_date"]), (rec["id"], gap["gap_date"])])
    return {
        "ok": True, "gap": gap, "orig": orig, "rec": rec,
        "orig_old": old_orig, "orig_old_group": old_orig_group,
        "rec_old": old_rec, "rec_old_group": old_rec_group,
        "new_shift": gap["shift"], "new_group": gap["group_name"],
        "relevant": relevant, "before_count": len(before), "after_count": len(after),
        "schedule_status": sch.get_month_status(month),
    }


def confirm_substitution(gap_id, recipient_id, mode, reason, forced, operator):
    g0 = get_gap(gap_id)
    if g0 is None:
        return {"ok": False, "msg": "替班缺口不存在。"}
    _sk4 = _smart_gap_key(g0)
    if _sk4:
        try:
            import smart_schedule as _ss_mod4
            return _ss_mod4.confirm_substitution(gap_id, recipient_id, mode, reason, forced, operator)
        except Exception as e:
            return {"ok": False, "msg": "智能双周替班确认失败：%s" % e}
    if (g0.get("scope") or "月度") == "双周":
        try:
            return biweek.confirm_substitution(gap_id, recipient_id, mode, reason, forced, operator)
        except Exception as e:
            return {"ok": False, "msg": "双周替班确认失败：%s" % e}
    # 月度路径：审核角色校验（护士→护士长；医生/医助→科主任）
    orig0 = db.get_person(g0["person_id"])
    required_role = "护士长" if (orig0 is not None and orig0["category"] == "护士") else "科主任"
    if operator != required_role:
        return {"ok": False, "msg": "须由%s审核确认" % required_role}
    reason = (reason or "").strip()
    pv = preview_substitution(gap_id, recipient_id)
    if not pv.get("ok"):
        return pv
    relevant = pv["relevant"]
    need_force = len(relevant) > 0
    if need_force and not forced:
        return {"ok": False, "msg": "预演校验存在违规，必须填写理由后强制确认。"}
    if need_force and not reason:
        return {"ok": False, "msg": "强制替班必须填写理由。"}
    forced_actual = need_force
    gap = pv["gap"]
    orig = pv["orig"]
    rec = pv["rec"]
    month = gap["month"]
    sched_status = pv["schedule_status"]
    now = db.now_str()
    try:
        with db.db() as conn:
            g2 = conn.execute("SELECT * FROM substitution_gaps WHERE id=?", (gap_id,)).fetchone()
            if g2 is None or g2["status"] != "待替班":
                return {"ok": False, "msg": "该缺口已补齐或不存在。"}
            orig_row = conn.execute("SELECT * FROM schedule_rows WHERE month=? AND person_id=? AND work_date=?",
                                    (month, orig["id"], gap["gap_date"])).fetchone()
            rec_row = conn.execute("SELECT * FROM schedule_rows WHERE month=? AND person_id=? AND work_date=?",
                                   (month, rec["id"], gap["gap_date"])).fetchone()
            if orig_row is not None:
                sch.commit_row_change(conn, month, dict(orig_row), "休", orig_row["group_name"], operator, "替班",
                                      forced=forced_actual, reason=reason, relevant=relevant)
            if rec_row is not None:
                sch.commit_row_change(conn, month, dict(rec_row), gap["shift"], gap["group_name"], operator, "替班",
                                      forced=forced_actual, reason=reason, relevant=relevant)
            else:
                conn.execute("INSERT INTO schedule_rows (month, person_id, work_date, shift, group_name) VALUES (?,?,?,?,?)",
                             (month, rec["id"], gap["gap_date"], gap["shift"], gap["group_name"]))
                sigs = json.dumps([v["signature"] for v in relevant], ensure_ascii=False)
                conn.execute(
                    "INSERT INTO schedule_changes (month, person_id, work_date, old_shift, new_shift, old_group, new_group, forced, reason, violation_summary, forced_rules, operator, source, created_at) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (month, rec["id"], gap["gap_date"], "无", gap["shift"], "", gap["group_name"], 1 if forced_actual else 0,
                     reason, "；".join(v["message"] for v in relevant), sigs, operator, "替班", now))
            conn.execute(
                "UPDATE substitution_gaps SET status='已补齐', filled_by=?, filled_time=?, fill_mode=?, fill_reason=?, fill_forced=?, operator=? WHERE id=?",
                (rec["id"], now, mode, reason, 1 if forced_actual else 0, operator, gap_id))
            vsum = "；".join(v["message"] for v in relevant)
            detail = ("违规：" + vsum) if relevant else "校验通过，无新增违规"
            if sched_status == "published":
                detail += "；该月排班已发布，替班结果同步生效"
            db.add_log(operator, "替班", "替班确认（强制）" if forced_actual else "替班确认",
                       target="%s %s %s 班（%s）" % (gap["gap_date"], gap["group_name"], gap["shift"], rules.fmt_md(gap["gap_date"])),
                       old_value="%s：%s（%s）；%s：原 %s（%s）" % (orig["name"], pv["orig_old"], pv["orig_old_group"], rec["name"], pv["rec_old"], pv["rec_old_group"]),
                       new_value="%s：休；%s：%s（%s，替班方式：%s）" % (orig["name"], rec["name"], gap["shift"], gap["group_name"], mode),
                       forced=forced_actual, reason=reason, detail=detail, conn=conn)
    except Exception as e:
        try:
            db.add_log(operator, "替班", "月度替班确认失败", target="%s %s" % (gap["gap_date"], gap.get("group_name") or ""),
                       new_value="写回失败（已回滚）", detail=str(e))
        except Exception:
            pass
        return {"ok": False, "msg": "月度替班写回失败，排班未变更：%s" % e, "relevant": relevant}
    # v0.58：替班确认后显式重判请假人与替班人双方考勤（按最新正式排班）；失败明确报错并留痕
    try:
        import attendance as att_mod
        att_res = att_mod.rejudge_substitution(gap["gap_date"], [orig["id"], rec["id"]], operator)
    except Exception as e:
        att_res = {"ok": False, "msg": "替班考勤重判失败：%s" % e}
    if not att_res.get("ok"):
        try:
            db.add_log(operator, "考勤", "替班考勤重判失败", target="%s %s / %s" % (gap["gap_date"], orig["name"], rec["name"]),
                       new_value="排班与替班日志已写入，考勤重判失败", detail=att_res.get("msg") or "")
        except Exception:
            pass
        return {"ok": False, "msg": "替班排班已写回并留痕，但考勤重判失败：%s（请在考勤页重新判定）" % (att_res.get("msg") or ""),
                "forced": forced_actual, "relevant": relevant, "partial": True}
    return {"ok": True, "forced": forced_actual, "relevant": relevant, "attendance": att_res.get("results")}


def pending_gap_map(month):
    res = {}
    for g in list_gaps(status="待替班", month=month):
        if (g.get("scope") or "月度") == "双周":
            continue
        res[(g["person_id"], g["gap_date"])] = g
    return res
