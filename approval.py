# -*- coding: utf-8 -*-
"""审核中心：外出开会 / 支教 / 学习 / 其他 的单级申请与审核。

- 单级审核：医生/医助 → 科主任；护士 → 护士长。
- 提前期：须提前 ≥7 天告知；不足 7 天 advance_ok=0，审核通过须填写特批说明。
- 批准后按 leave.resolve_targets（双周优先，其次月度）自动为已排任务生成替班缺口（待替班）。
"""
from datetime import date

import db
import rules

REQUEST_TYPES = ["外出开会", "支教", "学习", "其他"]


def required_reviewer(category):
    return "护士长" if category == "护士" else "科主任"


def submit_request(person_id, req_type, start, end, reason, operator):
    reason = (reason or "").strip()
    try:
        start = db.parse_date(start)
        end = db.parse_date(end)
    except Exception:
        return {"ok": False, "msg": "起止日期格式无效，请使用 YYYY-MM-DD 或日期控件选择。"}
    person = db.get_person(person_id)
    if person is None:
        return {"ok": False, "msg": "请选择申请人。"}
    if person["status"] != "在岗":
        return {"ok": False, "msg": "%s 当前状态为「%s」，不参与排班，无需申请。" % (person["name"], person["status"])}
    if req_type not in REQUEST_TYPES:
        return {"ok": False, "msg": "申请类型无效。"}
    if end < start:
        return {"ok": False, "msg": "结束日期不能早于开始日期。"}
    days = (end - start).days + 1
    if days > 60:
        return {"ok": False, "msg": "单次申请天数不能超过 60 天。"}
    if not reason:
        return {"ok": False, "msg": "请填写申请事由。"}
    notice_days = (start - date.today()).days
    advance_ok = 1 if notice_days >= 7 else 0
    required_role = required_reviewer(person["category"])
    now = db.now_str()
    with db.db() as conn:
        cur = conn.execute(
            "INSERT INTO general_requests (person_id, req_type, start_date, end_date, days, reason, notice_days, advance_ok, required_role, status, created_at, operator) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (person_id, req_type, start.isoformat(), end.isoformat(), days, reason, notice_days, advance_ok, required_role,
             "待审核", now, operator))
        rid = cur.lastrowid
        db.add_log(operator, "审核中心", "提交申请",
                   target="%s · %s · %s 至 %s（%d 天）" % (person["name"], req_type, rules.fmt_md(start.isoformat()),
                                                     rules.fmt_md(end.isoformat()), days),
                   new_value="待审核（审核人：%s）" % required_role,
                   detail="事由：%s；提前期 %d 天（%s）" % (reason, notice_days, "满足≥7天" if advance_ok else "不足7天需特批"),
                   conn=conn)
    return {"ok": True, "id": rid, "advance_ok": advance_ok, "notice_days": notice_days, "required_role": required_role}


def review_request(req_id, approve, opinion, operator):
    opinion = (opinion or "").strip()
    with db.db() as conn:
        r = conn.execute(
            "SELECT g.*, p.name AS person_name, p.category FROM general_requests g JOIN persons p ON p.id=g.person_id WHERE g.id=?",
            (req_id,)).fetchone()
        if r is None:
            return {"ok": False, "msg": "申请不存在。"}
        req = dict(r)
    required = req.get("required_role") or required_reviewer(req["category"])
    if operator != required:
        return {"ok": False, "msg": "该申请须由%s审核。" % required}
    if req["status"] != "待审核":
        return {"ok": False, "msg": "当前状态为「%s」，不能审核。" % req["status"]}
    now = db.now_str()
    target = "%s · %s · %s 至 %s（%d 天）" % (req["person_name"], req["req_type"], rules.fmt_md(req["start_date"]),
                                           rules.fmt_md(req["end_date"]), req["days"])
    if not approve:
        if not opinion:
            return {"ok": False, "msg": "驳回必须填写审核意见。"}
        with db.db() as conn:
            conn.execute("UPDATE general_requests SET status='已驳回', reviewer=?, review_opinion=?, reviewed_at=? WHERE id=?",
                         (operator, opinion, now, req_id))
            db.add_log(operator, "审核中心", "驳回申请（%s）" % required, target=target, old_value="待审核",
                       new_value="已驳回", reason=opinion, conn=conn)
        return {"ok": True, "status": "已驳回", "gaps": 0}
    if int(req.get("advance_ok", 1) or 0) == 0 and not opinion:
        return {"ok": False, "msg": "不足提前 7 天，特批通过须填写审批说明。"}
    person = db.get_person(req["person_id"])
    cfg = rules.get_config()
    import leave  # 函数内导入，避免循环依赖（leave 不依赖 approval）
    involved = leave.resolve_targets(req["person_id"], req["start_date"], req["end_date"])
    with db.db() as conn:
        conn.execute("UPDATE general_requests SET status='已通过', reviewer=?, review_opinion=?, reviewed_at=? WHERE id=?",
                     (operator, opinion, now, req_id))
        gap_desc = []
        for sh in involved:
            req_level = leave.required_level_text(person, sh["shift"], cfg)
            scope = sh.get("scope") or "月度"
            conn.execute(
                "INSERT INTO substitution_gaps (leave_id, person_id, month, gap_date, shift, group_name, required_level, status, created_at, scope, period_key) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (None, req["person_id"], sh["work_date"][:7], sh["work_date"], sh["shift"], sh["group_name"], req_level,
                 "待替班", now, scope, sh.get("period_key") or ""))
            gap_desc.append("%s %s 班（%s，%s）" % (rules.fmt_md(sh["work_date"]), sh["shift"], sh["group_name"], scope))
        special = ""
        if int(req.get("advance_ok", 1) or 0) == 0:
            special = "；不足提前期 %d 天特批说明：%s" % (int(req.get("notice_days") or 0), opinion)
        db.add_log(operator, "审核中心", "审核通过申请（%s）" % required, target=target, old_value="待审核",
                   new_value="已通过", reason=opinion,
                   detail=(("已排任务冲突自动生成替班缺口 %d 个（待替班）：%s" % (len(involved), "、".join(gap_desc))) if involved else "申请期间无已排任务，不产生替班缺口") + special,
                   conn=conn)
    return {"ok": True, "status": "已通过", "gaps": len(involved)}


def list_requests(status=None):
    sql = ("SELECT g.*, p.name AS person_name, p.category, p.group_name, p.title FROM general_requests g "
           "JOIN persons p ON p.id=g.person_id WHERE 1=1")
    args = []
    if status:
        sql += " AND g.status=?"
        args.append(status)
    sql += " ORDER BY g.id DESC"
    with db.db() as conn:
        return db.rows_to_dicts(conn.execute(sql, args).fetchall())


def pending_for_role(role):
    return [r for r in list_requests(status="待审核")
            if (r.get("required_role") or required_reviewer(r["category"])) == role]
