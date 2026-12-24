# -*- coding: utf-8 -*-
"""两层智能排班（v0.1，v0.30）：固定班层（门诊班/手术日模板）+ 周期排班层（一线/二线、护理 APN、医助跟随）。

流程：人员可用性确认 → 套入固定班模板 → 手术预约台数登记 → 生成值班草稿（两层）→ 发布后闭环。
"""
import calendar
import re
from datetime import date, timedelta

import db
import rules
import scheduler as sch

WEEKDAY_CS = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
OUTING_KINDS = ["公务外出", "长期状态"]
OUTING_TYPES = {
    "公务外出": ["外出开会", "外出学习", "培训", "体检", "其他"],
    "长期状态": ["产假", "病假", "其他长期状态"],
}
APPROVERS = ("科主任", "护士长")


def demo_month():
    return db.add_months(date.today(), 2).strftime("%Y-%m")


def month_dates(month):
    return [d.isoformat() for d in db.month_dates(month)]


def weekday_label(w):
    try:
        return WEEKDAY_CS[int(w)]
    except Exception:
        return str(w)


def _month_end(month):
    y, m = [int(x) for x in month.split("-")]
    return date(y, m, calendar.monthrange(y, m)[1]).isoformat()


def _iter_months(start_s, end_s):
    cur = db.parse_date(start_s).replace(day=1)
    end = db.parse_date(end_s).replace(day=1)
    out = []
    while cur <= end:
        out.append(cur.strftime("%Y-%m"))
        cur = db.add_months(cur, 1)
    return out


# ===========================================================================
# A. 可用性
# ===========================================================================
def _overlap_dates(s, e, month):
    ms = db.parse_date("%s-01" % month)
    me = db.parse_date(_month_end(month))
    a = max(db.parse_date(s), ms)
    b = min(db.parse_date(e), me)
    if b < a:
        return []
    out = []
    d = a
    while d <= b:
        out.append(d.isoformat())
        d += timedelta(days=1)
    return out


def month_availability(month):
    """该月不可排班条目列表（已批准休假/公务外出/长期状态/支援中/离职/排班前登记）。"""
    persons = db.get_persons()
    p_by_id = {p["id"]: p for p in persons}
    out = []
    with db.db() as conn:
        leaves = db.rows_to_dicts(conn.execute(
            "SELECT * FROM leave_requests WHERE status='已批准' AND start_date<=? AND end_date>=?",
            (_month_end(month), "%s-01" % month)).fetchall())
        outings = db.rows_to_dicts(conn.execute(
            "SELECT * FROM business_outings WHERE status='有效' AND start_date<=? AND end_date>=?",
            (_month_end(month), "%s-01" % month)).fetchall())
        conds = db.rows_to_dicts(conn.execute(
            "SELECT * FROM preplan_conditions WHERE status='有效' AND start_date<=? AND end_date>=?",
            (_month_end(month), "%s-01" % month)).fetchall())
    for lv in leaves:
        p = p_by_id.get(lv["person_id"])
        if p is None:
            continue
        ds = _overlap_dates(lv["start_date"], lv["end_date"], month)
        if not ds:
            continue
        out.append({"person_id": p["id"], "person_name": p["name"], "category": p["category"],
                    "group_name": p.get("group_name") or "", "source": "已批准休假",
                    "reason": "%s已批准" % (lv.get("leave_type") or "休假"), "kind_label": "已批准休假",
                    "start_date": ds[0], "end_date": ds[-1], "dates": ds, "days": len(ds),
                    "detail": "审核人：%s；意见：%s" % (lv.get("reviewer") or "", lv.get("review_opinion") or ""),
                    "record_id": lv["id"], "registered_by": lv.get("operator") or ""})
    for og in outings:
        p = p_by_id.get(og["person_id"])
        if p is None:
            continue
        ds = _overlap_dates(og["start_date"], og["end_date"], month)
        if not ds:
            continue
        kind = og.get("kind") or "公务外出"
        out.append({"person_id": p["id"], "person_name": p["name"], "category": p["category"],
                    "group_name": p.get("group_name") or "", "source": kind,
                    "reason": og.get("outing_type") or kind, "kind_label": kind,
                    "start_date": ds[0], "end_date": ds[-1], "dates": ds, "days": len(ds),
                    "detail": og.get("detail") or "", "record_id": og["id"], "registered_by": og.get("registered_by") or ""})
    all_ds = month_dates(month)
    for p in persons:
        if p["status"] == "支援中":
            out.append({"person_id": p["id"], "person_name": p["name"], "category": p["category"],
                        "group_name": p.get("group_name") or "", "source": "支援中",
                        "reason": "支援中（整月不可排班）", "kind_label": "支援中",
                        "start_date": all_ds[0], "end_date": all_ds[-1], "dates": list(all_ds), "days": len(all_ds),
                        "detail": "支援期间退出排班池", "record_id": 0, "registered_by": "系统"})
        elif p["status"] == "离职":
            out.append({"person_id": p["id"], "person_name": p["name"], "category": p["category"],
                        "group_name": p.get("group_name") or "", "source": "离职",
                        "reason": "离职", "kind_label": "离职",
                        "start_date": all_ds[0], "end_date": all_ds[-1], "dates": list(all_ds), "days": len(all_ds),
                        "detail": "已离职，不参与排班", "record_id": 0, "registered_by": "系统"})
    for c in conds:
        p = by_id = p_by_id.get(c["person_id"])
        if p is None:
            continue
        ds = _overlap_dates(c["start_date"], c["end_date"], month)
        if not ds:
            continue
        out.append({"person_id": p["id"], "person_name": p["name"], "category": p["category"],
                    "group_name": p.get("group_name") or "", "source": "排班前登记",
                    "reason": c.get("reason_type") or "事前登记", "kind_label": "排班前登记",
                    "start_date": ds[0], "end_date": ds[-1], "dates": ds, "days": len(ds),
                    "detail": c.get("detail") or "", "record_id": c["id"], "registered_by": c.get("created_by") or ""})
    out.sort(key=lambda x: (x["start_date"], x["person_id"], x["source"]))
    return out


def availability_cells(month):
    cells = set()
    for e in month_availability(month):
        for ds in e.get("dates") or []:
            cells.add((e["person_id"], ds))
    return cells


def is_available(person_id, date_str, month=None):
    month = month or str(date_str)[:7]
    return (person_id, str(date_str)[:10]) not in availability_cells(month)


def unavailable_persons_for_date(month, date_str):
    persons = db.get_persons()
    p_by_id = {p["id"]: p for p in persons}
    out = []
    merged = {}
    for e in month_availability(month):
        if date_str in (e.get("dates") or []):
            pid = e["person_id"]
            if pid not in merged:
                merged[pid] = {"person": p_by_id.get(pid) or {"id": pid, "name": e["person_name"]}, "reasons": [], "entries": []}
            merged[pid]["entries"].append(e)
            merged[pid]["reasons"].append("%s/%s" % (e["source"], e["reason"]))
    for pid in sorted(merged.keys()):
        out.append(merged[pid])
    return out


def available_persons_for_date(month, date_str):
    cells = availability_cells(month)
    return [p for p in db.get_persons() if p["status"] == "在岗" and (p["id"], date_str) not in cells]


def month_availability_label(entry):
    """中文时段串：如 2027-02-10~12 → 「2 月 10–12 日」；单日 → 「2 月 20 日」。"""
    s = entry.get("start_date") or ""
    e = entry.get("end_date") or s
    try:
        sd = db.parse_date(s)
        ed = db.parse_date(e)
    except Exception:
        return s
    if sd == ed:
        return "%d 月 %d 日" % (sd.month, sd.day)
    if sd.month == ed.month:
        return "%d 月 %d–%d 日" % (sd.month, sd.day, ed.day)
    return "%d 月 %d 日–%d 月 %d 日" % (sd.month, sd.day, ed.month, ed.day)


# ===========================================================================
# B. 流程状态与公务外出
# ===========================================================================
def get_flow_state(month):
    with db.db() as conn:
        r = conn.execute("SELECT * FROM month_flow_state WHERE month=?", (month,)).fetchone()
    if r is not None:
        return dict(r)
    return {"month": month, "step": 1, "availability_confirmed": 0, "fixed_applied": 0, "duty_generated": 0,
            "availability_confirmed_by": "", "availability_confirmed_at": "", "fixed_by": "", "fixed_at": "",
            "duty_by": "", "duty_at": "", "updated_at": ""}


def _set_state(month, **fields):
    cur = get_flow_state(month)
    cur.update(fields)
    cur["month"] = month
    cur["updated_at"] = db.now_str()
    cols = ["month", "step", "availability_confirmed", "fixed_applied", "duty_generated",
            "availability_confirmed_by", "availability_confirmed_at", "fixed_by", "fixed_at",
            "duty_by", "duty_at", "updated_at"]
    vals = [cur.get(c) for c in cols]
    with db.db() as conn:
        conn.execute("INSERT OR REPLACE INTO month_flow_state (%s) VALUES (%s)" % (",".join(cols), ",".join(["?"] * len(cols))), vals)
    return cur


def confirm_availability(month, operator):
    entries = month_availability(month)
    summary = "；".join("%s %s（%s）" % (e["person_name"], month_availability_label(e), e["source"]) for e in entries[:8]) or "无"
    cur = get_flow_state(month)
    _set_state(month, availability_confirmed=1, step=max(int(cur.get("step") or 1), 2),
               availability_confirmed_by=operator, availability_confirmed_at=db.now_str())
    db.add_log(operator, "排班", "确认人员可用性", target="%s 排班" % month,
               new_value="不可排班 %d 条：%s" % (len(entries), summary),
               detail="可用性来源：已批准休假 / 公务外出 / 长期状态 / 支援中 / 离职 / 排班前登记")
    return {"ok": True, "count": len(entries), "entries": entries}


def list_outings(month=None, active_only=False):
    sql = ("SELECT o.*, p.name AS person_name, p.category, p.group_name FROM business_outings o "
           "JOIN persons p ON p.id=o.person_id WHERE 1=1")
    args = []
    if active_only:
        sql += " AND o.status='有效'"
    if month:
        sql += " AND o.start_date<=? AND o.end_date>=?"
        args.extend([_month_end(month), "%s-01" % month])
    sql += " ORDER BY o.start_date DESC, o.id DESC"
    with db.db() as conn:
        return db.rows_to_dicts(conn.execute(sql, args).fetchall())


def _reset_flow_flags(months):
    for m in months:
        with db.db() as conn:
            r = conn.execute("SELECT status FROM schedules_months WHERE month=?", (m,)).fetchone()
        if r is not None and r["status"] == "published":
            continue
        st = get_flow_state(m)
        if st.get("availability_confirmed"):
            _set_state(m, availability_confirmed=0)


def add_outing(person_id, kind, outing_type, start_date, end_date, detail, operator):
    if operator not in APPROVERS:
        return {"ok": False, "msg": "仅审核人（科主任 / 护士长）可登记公务外出 / 长期状态。"}
    person = db.get_person(person_id)
    if person is None:
        return {"ok": False, "msg": "人员不存在。"}
    if kind not in OUTING_KINDS:
        return {"ok": False, "msg": "类别须为：公务外出 / 长期状态。"}
    if outing_type not in OUTING_TYPES.get(kind, []):
        return {"ok": False, "msg": "%s类型须为：%s。" % (kind, " / ".join(OUTING_TYPES.get(kind, [])))}
    try:
        sd = db.parse_date(start_date)
        ed = db.parse_date(end_date)
    except Exception:
        return {"ok": False, "msg": "日期格式无效。"}
    if ed < sd:
        return {"ok": False, "msg": "结束日期不能早于开始日期。"}
    days = (ed - sd).days + 1
    if days > 60:
        return {"ok": False, "msg": "单次登记天数不能超过 60 天。"}
    detail = (detail or "").strip()
    now = db.now_str()
    with db.db() as conn:
        cur = conn.execute(
            "INSERT INTO business_outings (person_id, kind, outing_type, start_date, end_date, detail, status, registered_by, created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            (person_id, kind, outing_type, sd.isoformat(), ed.isoformat(), detail, "有效", operator, now))
        outing_id = cur.lastrowid
        db.add_log(operator, "排班", "登记公务外出",
                   target="%s · %s · %s~%s" % (person["name"], outing_type, sd.isoformat(), ed.isoformat()),
                   new_value="%s/%s" % (kind, outing_type),
                   detail="登记人：%s；说明：%s；共 %d 天" % (operator, detail or "无", days), conn=conn)
    # 冲突检测与待替班缺口
    req_level = {"医生": "主治及以上", "护士": "N2+", "医助": "医助"}.get(person["category"], "")
    conflicts = []
    gaps_n = 0
    covered = []
    for m in _iter_months(sd.isoformat(), ed.isoformat()):
        with db.db() as conn:
            sm = conn.execute("SELECT status FROM schedules_months WHERE month=?", (m,)).fetchone()
            if sm is None:
                continue
            covered.append(m)
            rows = db.rows_to_dicts(conn.execute(
                "SELECT * FROM schedule_rows WHERE month=? AND person_id=? AND work_date>=? AND work_date<=? AND shift<>'休'",
                (m, person_id, sd.isoformat(), ed.isoformat())).fetchall())
            for r in rows:
                conflicts.append({"month": m, "gap_date": r["work_date"], "shift": r["shift"], "group_name": r.get("group_name") or ""})
                ex = conn.execute(
                    "SELECT id FROM substitution_gaps WHERE person_id=? AND month=? AND gap_date=? AND shift=? AND status='待替班'",
                    (person_id, m, r["work_date"], r["shift"])).fetchone()
                if ex is not None:
                    continue
                conn.execute(
                    "INSERT INTO substitution_gaps (leave_id, person_id, month, gap_date, shift, group_name, required_level, status, created_at, scope, period_key, outing_id) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    (None, person_id, m, r["work_date"], r["shift"], r.get("group_name") or "", req_level, "待替班", now, "月度", "", outing_id))
                gaps_n += 1
    if conflicts:
        dates_txt = "、".join(rules.fmt_md(c["gap_date"]) for c in conflicts[:12])
        shift_txt = "；".join("%s %s %s" % (rules.fmt_md(c["gap_date"]), c["shift"], c["group_name"]) for c in conflicts[:12])
        db.add_log(operator, "排班", "外出冲突检测", target="%s · %s" % (person["name"], dates_txt),
                   new_value="检测到 %d 处已排班冲突，已生成待替班缺口触发调班" % len(conflicts),
                   detail="冲突班次：%s" % shift_txt)
    _reset_flow_flags(covered)
    return {"ok": True, "outing_id": outing_id, "conflicts": conflicts, "gaps": gaps_n}


def revoke_outing(outing_id, reason, operator):
    if operator not in APPROVERS:
        return {"ok": False, "msg": "仅审核人（科主任 / 护士长）可撤销公务外出登记。"}
    reason = (reason or "").strip()
    if not reason:
        return {"ok": False, "msg": "撤销必须填写原因。"}
    with db.db() as conn:
        r = conn.execute("SELECT * FROM business_outings WHERE id=?", (outing_id,)).fetchone()
        if r is None:
            return {"ok": False, "msg": "记录不存在。"}
        o = dict(r)
        if o["status"] != "有效":
            return {"ok": False, "msg": "该记录已撤销。"}
        now = db.now_str()
        conn.execute("UPDATE business_outings SET status='已撤销', revoked_by=?, revoked_at=?, revoke_reason=? WHERE id=?",
                     (operator, now, reason, outing_id))
        # D7：同步取消由该登记生成且仍待替班的缺口（不删除记录；已补齐/已驳回/已取消不处理）
        g_rows = db.rows_to_dicts(conn.execute(
            "SELECT id, gap_date, shift, group_name FROM substitution_gaps WHERE outing_id=? AND status='待替班' ORDER BY gap_date, id",
            (outing_id,)).fetchall())
        cancelled_ids = []
        for g in g_rows:
            conn.execute(
                "UPDATE substitution_gaps SET status='已取消', operator=?, filled_time=?, fill_reason=? WHERE id=?",
                (operator, now, "公务外出/长期状态登记已撤销，关联待替班缺口自动取消", g["id"]))
            cancelled_ids.append(g["id"])
        detail = "原时段：%s 至 %s" % (o.get("start_date") or "", o.get("end_date") or "")
        if cancelled_ids:
            detail += "；同步取消关联待替班缺口 %d 个（缺口 #%s）" % (
                len(cancelled_ids), "、#".join(str(x) for x in cancelled_ids))
        db.add_log(operator, "排班", "撤销公务外出登记", target="#%d %s · %s" % (outing_id, o.get("outing_type") or "", o.get("start_date") or ""),
                   old_value="有效", new_value="已撤销", reason=reason, detail=detail, conn=conn)
        if cancelled_ids:
            gtxt = "；".join("%s %s %s" % (g["gap_date"], g["shift"], g.get("group_name") or "") for g in g_rows)
            pn_row = conn.execute("SELECT name FROM persons WHERE id=?", (o.get("person_id"),)).fetchone()
            pname = pn_row["name"] if pn_row is not None else str(o.get("person_id") or "")
            conn.execute(
                "INSERT INTO audit_logs (ts, operator, module, action, target, old_value, new_value, forced, reason, detail) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (now, operator, "排班", "取消外出关联替班缺口", pname,
                 "待替班", "已取消 %d 个待替班缺口" % len(cancelled_ids), 0, reason,
                 "缺口 #%s：%s" % ("、#".join(str(x) for x in cancelled_ids), gtxt)))
    _reset_flow_flags(_iter_months(o.get("start_date") or db.today_str(), o.get("end_date") or o.get("start_date") or db.today_str()))
    return {"ok": True, "cancelled_gaps": len(cancelled_ids), "cancelled_gap_ids": cancelled_ids}


# ===========================================================================
# C. 固定班模板与手术预约台数
# ===========================================================================
def list_fixed_templates(active_only=True):
    sql = ("SELECT f.*, p.name AS person_name FROM fixed_shift_templates f LEFT JOIN persons p ON p.id=f.person_id WHERE 1=1")
    if active_only:
        sql += " AND f.active=1"
    sql += " ORDER BY f.kind DESC, f.weekday, f.id"
    with db.db() as conn:
        rows = db.rows_to_dicts(conn.execute(sql).fetchall())
    for r in rows:
        r["target_label"] = (r.get("person_name") or "") if r.get("target_type") == "人员" else (r.get("group_name") or "")
    return rows


def add_fixed_template(data, operator):
    if operator not in APPROVERS:
        return {"ok": False, "msg": "仅审核人（科主任 / 护士长）可调整固定班模板。"}
    data = data or {}
    kind = (data.get("kind") or "").strip()
    target_type = (data.get("target_type") or "人员").strip()
    half_day = (data.get("half_day") or "全天").strip()
    note = (data.get("note") or "").strip()
    if kind not in ("门诊班", "手术日"):
        return {"ok": False, "msg": "固定班类型须为：门诊班 / 手术日。"}
    if target_type not in ("人员", "医疗组"):
        return {"ok": False, "msg": "目标类型须为：人员 / 医疗组。"}
    if kind == "手术日" and target_type != "医疗组":
        return {"ok": False, "msg": "手术日模板仅支持医疗组。"}
    if kind == "门诊班" and target_type != "人员":
        return {"ok": False, "msg": "门诊班模板仅支持人员。"}
    if half_day not in ("上午", "下午", "全天"):
        return {"ok": False, "msg": "半日须为：上午 / 下午 / 全天。"}
    try:
        weekday = int(data.get("weekday"))
    except Exception:
        return {"ok": False, "msg": "星期无效。"}
    if weekday < 0 or weekday > 6:
        return {"ok": False, "msg": "星期须在 0–6。"}
    person_id = int(data.get("person_id") or 0)
    group_name = (data.get("group_name") or "").strip()
    persons = db.get_persons()
    if target_type == "人员":
        p = next((x for x in persons if x["id"] == person_id), None)
        if p is None or p["status"] != "在岗":
            return {"ok": False, "msg": "请选择在岗人员。"}
        group_name = ""
    else:
        if group_name not in ("医疗一组", "医疗二组"):
            return {"ok": False, "msg": "请选择医疗组（医疗一组 / 医疗二组）。"}
        person_id = 0
    with db.db() as conn:
        dup = conn.execute(
            "SELECT id FROM fixed_shift_templates WHERE active=1 AND kind=? AND target_type=? AND person_id=? AND group_name=? AND weekday=? AND half_day=?",
            (kind, target_type, person_id, group_name, weekday, half_day)).fetchone()
        if dup is not None:
            return {"ok": False, "msg": "相同固定班模板已存在。"}
        now = db.now_str()
        cur = conn.execute(
            "INSERT INTO fixed_shift_templates (kind, target_type, person_id, group_name, weekday, half_day, note, active, updated_by, created_at, updated_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (kind, target_type, person_id, group_name, weekday, half_day, note, 1, operator, now, now))
        tid = cur.lastrowid
        label = group_name if target_type == "医疗组" else (p["name"] if target_type == "人员" else "")
        db.add_log(operator, "排班", "调整固定班模板", target="固定班模板",
                   new_value="新增：%s %s %s %s" % (kind, label, weekday_label(weekday), half_day),
                   detail="备注：%s" % (note or "无"), conn=conn)
    return {"ok": True, "id": tid}


def delete_fixed_template(template_id, operator):
    if operator not in APPROVERS:
        return {"ok": False, "msg": "仅审核人（科主任 / 护士长）可调整固定班模板。"}
    with db.db() as conn:
        r = conn.execute("SELECT * FROM fixed_shift_templates WHERE id=?", (template_id,)).fetchone()
        if r is None:
            return {"ok": False, "msg": "模板不存在。"}
        t = dict(r)
        if int(t.get("active") or 0) == 0:
            return {"ok": False, "msg": "该模板已停用。"}
        conn.execute("UPDATE fixed_shift_templates SET active=0, updated_by=?, updated_at=? WHERE id=?",
                     (operator, db.now_str(), template_id))
        label = t.get("group_name") if t.get("target_type") == "医疗组" else str(t.get("person_id"))
        if t.get("target_type") == "人员":
            p = db.get_person(t.get("person_id"))
            label = p["name"] if p else label
        db.add_log(operator, "排班", "调整固定班模板", target="固定班模板",
                   new_value="删除：%s %s %s %s" % (t.get("kind") or "", label, weekday_label(t.get("weekday")), t.get("half_day") or ""),
                   detail="模板编号 #%d 已停用" % template_id, conn=conn)
    return {"ok": True}


def _split_teaching_names(text):
    return [x.strip() for x in re.split(r"[、,，/\s]+", text or "") if x.strip()]


def list_teaching_activities(active_only=True):
    sql = "SELECT * FROM teaching_activities"
    if active_only:
        sql += " WHERE active=1"
    sql += " ORDER BY weekday, id"
    with db.db() as conn:
        return db.rows_to_dicts(conn.execute(sql).fetchall())


def add_teaching_activity(data, operator):
    if operator not in APPROVERS:
        return {"ok": False, "msg": "仅审核人（科主任 / 护士长）可调整教学活动模板。"}
    data = data or {}
    name = (data.get("name") or "").strip()
    if not name:
        return {"ok": False, "msg": "请填写教学活动名称。"}
    half_day = (data.get("half_day") or "下午").strip()
    if half_day not in ("上午", "下午", "全天"):
        return {"ok": False, "msg": "时段须为：上午 / 下午 / 全天。"}
    try:
        weekday = int(data.get("weekday"))
        hours = float(data.get("hours") if data.get("hours") not in (None, "") else 1.0)
    except Exception:
        return {"ok": False, "msg": "星期或课时无效。"}
    if weekday < 0 or weekday > 6:
        return {"ok": False, "msg": "星期须在 0–6。"}
    if hours <= 0 or hours > 8:
        return {"ok": False, "msg": "每次课时须在 0–8 之间。"}
    time_label = (data.get("time_label") or "").strip()
    host_name = (data.get("host_name") or "").strip()
    participants = (data.get("participants") or "").strip()
    note = (data.get("note") or "").strip()
    with db.db() as conn:
        dup = conn.execute("SELECT id FROM teaching_activities WHERE active=1 AND name=? AND weekday=? AND half_day=?",
                           (name, weekday, half_day)).fetchone()
        if dup is not None:
            return {"ok": False, "msg": "相同教学活动模板已存在。"}
        now = db.now_str()
        cur = conn.execute(
            "INSERT INTO teaching_activities (name, weekday, half_day, time_label, host_name, participants, hours, note, active, updated_by, created_at, updated_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (name, weekday, half_day, time_label, host_name, participants, hours, note, 1, operator, now, now))
        tid = cur.lastrowid
        db.add_log(operator, "排班", "调整教学活动模板", target="教学活动模板",
                   new_value="新增：%s %s %s %s（主持：%s；参加：%s；%.1f 课时）" % (
                       name, weekday_label(weekday), half_day, time_label, host_name or "—", participants or "—", hours),
                   detail="备注：%s" % (note or "无"), conn=conn)
    return {"ok": True, "id": tid}


def delete_teaching_activity(activity_id, operator):
    if operator not in APPROVERS:
        return {"ok": False, "msg": "仅审核人（科主任 / 护士长）可调整教学活动模板。"}
    with db.db() as conn:
        r = conn.execute("SELECT * FROM teaching_activities WHERE id=?", (activity_id,)).fetchone()
        if r is None:
            return {"ok": False, "msg": "教学活动模板不存在。"}
        t = dict(r)
        if int(t.get("active") or 0) == 0:
            return {"ok": False, "msg": "该教学活动模板已停用。"}
        conn.execute("UPDATE teaching_activities SET active=0, updated_by=?, updated_at=? WHERE id=?",
                     (operator, db.now_str(), activity_id))
        db.add_log(operator, "排班", "调整教学活动模板", target="教学活动模板",
                   new_value="删除：%s %s %s" % (t.get("name") or "", weekday_label(t.get("weekday")), t.get("half_day") or ""),
                   detail="模板编号 #%d 已停用" % activity_id, conn=conn)
    return {"ok": True}


def teaching_sessions(month, persons=None):
    """按月展开教学活动：返回每次活动的日期、主讲/主持教师、参加人员与课时。"""
    persons = persons or db.get_persons()
    dates = month_dates(month)
    active = [p for p in persons if p.get("status") == "在岗"]
    p_by_name = {p["name"]: p for p in active}
    qualified = [p for p in active if rules.has_teaching_qualification(p)]
    acts = list_teaching_activities(active_only=True)
    sessions = []
    for act in acts:
        try:
            wd = int(act.get("weekday") or 0)
        except Exception:
            continue
        occ = [ds for ds in dates if db.parse_date(ds).weekday() == wd]
        for ds in occ:
            host = (act.get("host_name") or "").strip()
            rotating = ("轮流" in host) or (not host and "轮流" in (act.get("participants") or ""))
            if rotating:
                if not qualified:
                    continue
                week_idx = ((db.parse_date(ds) - date(2024, 1, 1)).days // 7)
                teachers = [qualified[week_idx % len(qualified)]]
            else:
                teachers = [p_by_name[n] for n in _split_teaching_names(host) if n in p_by_name]
                if not teachers:
                    continue
            targets = []
            seen = set()
            def _add(p):
                if p is not None and p["id"] not in seen:
                    seen.add(p["id"])
                    targets.append(p)
            for t in teachers:
                _add(t)
            part = (act.get("participants") or "").strip()
            if "全体住院医" in part:
                for p in active:
                    if p.get("category") == "医生" and (p.get("title") or "") == "住院医师":
                        _add(p)
            elif "轮流" in part:
                pass
            elif "全体医师" in part or "全体医生" in part:
                for p in active:
                    if p.get("category") == "医生":
                        _add(p)
            elif part:
                for n in _split_teaching_names(part):
                    _add(p_by_name.get(n))
            sessions.append({"activity": act, "work_date": ds, "teachers": teachers,
                             "persons": targets, "hours": float(act.get("hours") or 1.0)})
    return sessions


def _apply_teaching_to_rows(rows, month, persons, cells, surgery):
    """固定班层套入教学活动：参加/主持人员当日格显示「教学」；与手术日冲突或不可排班时提示冲突。"""
    lk = {(r["person_id"], r["work_date"]): r for r in rows}
    conflicts = []
    sessions = teaching_sessions(month, persons)
    for s in sessions:
        ds = s["work_date"]
        wd = db.parse_date(ds).weekday()
        act = s["activity"]
        for p in s["persons"]:
            row = lk.get((p["id"], ds))
            if row is None:
                continue
            if (p["id"], ds) in cells:
                conflicts.append({
                    "date": ds, "activity": act.get("name") or "", "person_name": p["name"],
                    "group_name": p.get("group_name") or "", "type": "不可排班",
                    "message": "教学冲突：%s（%s %s %s）%s 当日不可排班（休假/外出/登记/长期状态），无法参加教学活动" % (
                        act.get("name") or "", weekday_label(wd), act.get("half_day") or "", act.get("time_label") or "", p["name"]),
                })
                continue
            orig = row.get("shift") or ""
            group = p.get("group_name") or ""
            has_surg = (orig == "手术日") or (p.get("category") == "医生" and wd in surgery.get(group, set()))
            if has_surg:
                conflicts.append({
                    "date": ds, "activity": act.get("name") or "", "person_name": p["name"],
                    "group_name": group, "type": "手术日",
                    "message": "教学冲突：%s（%s %s %s）与 %s %s 手术日安排冲突（%s）；请协调手术排台或教学参加人员" % (
                        act.get("name") or "", weekday_label(wd), act.get("half_day") or "", act.get("time_label") or "",
                        group or "所在医疗组", weekday_label(wd), p["name"]),
                })
            row["shift"] = "教学"
    return conflicts, sessions


def _teaching_summary(month, persons):
    sessions = teaching_sessions(month, persons)
    by_act = {}
    for s in sessions:
        by_act.setdefault(s["activity"]["id"], []).append(s)
    out = []
    for act in list_teaching_activities(active_only=True):
        ss = by_act.get(act["id"], [])
        if not ss:
            continue
        people = []
        dates = []
        for s in ss:
            dates.append(s["work_date"])
            for p in s["persons"]:
                if p["name"] not in people:
                    people.append(p["name"])
        desc = "%s %s %s %s（主持：%s；参加：%s）" % (
            act.get("name") or "", weekday_label(act.get("weekday")), act.get("half_day") or "",
            act.get("time_label") or "", act.get("host_name") or "—", act.get("participants") or "—")
        out.append({"template_id": act["id"], "desc": desc, "persons": people,
                    "dates": [ds[5:].replace("-", "/") for ds in dates]})
    return out


def _fixed_templates_for_doctors():
    tmpls = list_fixed_templates(active_only=True)
    clinic = {}
    surgery = {}
    for t in tmpls:
        if t.get("kind") == "门诊班" and t.get("target_type") == "人员":
            clinic.setdefault(int(t.get("person_id") or 0), set()).add(int(t.get("weekday") or 0))
        elif t.get("kind") == "手术日" and t.get("target_type") == "医疗组":
            surgery.setdefault(t.get("group_name") or "", set()).add(int(t.get("weekday") or 0))
    return tmpls, clinic, surgery


def _doctor_fixed_shift(p, ds, wd, clinic, surgery, state):
    pid = p["id"]
    group = p.get("group_name") or ""
    has_clinic = wd in clinic.get(pid, set())
    has_surg = wd in surgery.get(group, set())
    if has_clinic and has_surg:
        if rules.title_rank(p.get("title")) >= 3 and not state.get("conflict_done", {}).get(pid):
            state.setdefault("conflict_done", {})[pid] = (ds, p["name"])
            return rules.CONFLICT_SHIFT
        return "门诊日"
    if has_clinic:
        return "门诊日"
    if has_surg:
        return "手术日"
    return "休"


def _group_of(p):
    return p.get("group_name") or ("机动" if p["category"] == "护士" else "全科")


def _fixed_rows(month, persons):
    """固定层：所有在岗人员每日初始休；医生套门诊班/手术日；医助按跟随重算；不可用强制休。返回 (rows, state, tmpls)。"""
    dates = month_dates(month)
    cells = availability_cells(month)
    tmpls, clinic, surgery = _fixed_templates_for_doctors()
    pool = [p for p in persons if p["status"] == "在岗"]
    rows_by = {}
    rows = []
    state = {}
    for ds in dates:
        wd = db.parse_date(ds).weekday()
        for p in pool:
            r = {"person_id": p["id"], "work_date": ds, "shift": "休", "group_name": _group_of(p)}
            if p["category"] == "医生":
                if (p["id"], ds) not in cells:
                    r["shift"] = _doctor_fixed_shift(p, ds, wd, clinic, surgery, state)
            rows.append(r)
    # 固定班层 · 教学活动（教学查房 / 小讲课）：格子显示「教学」，与手术日互斥校验提示冲突
    _teach_conflicts, _teach_sessions = _apply_teaching_to_rows(rows, month, pool, cells, surgery)
    state["teaching_conflicts"] = _teach_conflicts
    # 医助跟随重算
    for ds in dates:
        for r in rows:
            if r["work_date"] != ds:
                continue
            p = next(x for x in pool if x["id"] == r["person_id"])
            if p["category"] == "医助":
                if (p["id"], ds) in cells:
                    r["shift"] = "休"
                else:
                    r["shift"] = rules.expected_assistant_shift(p.get("follow_target") or "", ds, rows, persons)
    return rows, state, tmpls


def _fixed_summary(month, persons, tmpls):
    dates = month_dates(month)
    cells = availability_cells(month)
    p_by_id = {p["id"]: p for p in persons}
    out = {"门诊班": [], "手术日": [], "教学": []}
    for t in tmpls:
        wd = int(t.get("weekday") or 0)
        ds_list = [ds for ds in dates if db.parse_date(ds).weekday() == wd]
        if t.get("kind") == "门诊班":
            p = p_by_id.get(int(t.get("person_id") or 0))
            if p is None or p["status"] != "在岗":
                continue
            out["门诊班"].append({"template_id": t["id"], "desc": "%s %s %s" % (p["name"], weekday_label(wd), t.get("half_day") or ""),
                                "person_name": p["name"], "persons": [p["name"]],
                                "dates": [ds[5:].replace("-", "/") for ds in ds_list]})
        else:
            g = t.get("group_name") or ""
            docs = [p["name"] for p in persons if p["category"] == "医生" and p["status"] == "在岗" and (p.get("group_name") or "") == g]
            out["手术日"].append({"template_id": t["id"], "desc": "%s %s %s" % (g, weekday_label(wd), t.get("half_day") or ""),
                                "group_name": g, "persons": docs,
                                "dates": [ds[5:].replace("-", "/") for ds in ds_list]})
    out["教学"] = _teaching_summary(month, persons)
    return out


def preview_fixed_layer(month):
    persons = db.get_persons()
    tmpls = list_fixed_templates(active_only=True)
    summary = _fixed_summary(month, persons, tmpls)
    hint = ""
    rows, state, _ = _fixed_rows(month, persons)
    for r in rows:
        if r["shift"] == rules.CONFLICT_SHIFT:
            p = next((x for x in persons if x["id"] == r["person_id"]), None)
            hint = "%s %s 手术日与门诊日重叠：按副主任医师及以上首次重叠设为「%s」（演示预设冲突），其余重叠日门诊班优先" % (
                p["name"] if p else "", rules.fmt_md(r["work_date"]), rules.CONFLICT_SHIFT)
            break
    return {"fixed_cells": summary, "conflict_hint": hint,
            "teaching_conflicts": state.get("teaching_conflicts") or []}


def _sched_status(month):
    with db.db() as conn:
        r = conn.execute("SELECT status FROM schedules_months WHERE month=?", (month,)).fetchone()
    return r["status"] if r is not None else None


def apply_fixed_layer(month, operator):
    st = get_flow_state(month)
    if not int(st.get("availability_confirmed") or 0):
        return {"ok": False, "msg": "请先完成第 1 步：人员可用性确认。"}
    if _sched_status(month) == "published":
        return {"ok": False, "msg": "该月排班已发布，不能重新套入固定班模板。"}
    persons = db.get_persons()
    rows, state, tmpls = _fixed_rows(month, persons)
    summary = _fixed_summary(month, persons, tmpls)
    now = db.now_str()
    with db.db() as conn:
        conn.execute("INSERT OR REPLACE INTO schedules_months (month, status, created_at, created_by, published_at, published_by) VALUES (?,?,?,?,?,?)",
                     (month, "draft", now, operator, "", ""))
        conn.execute("DELETE FROM schedule_rows WHERE month=?", (month,))
        conn.execute("DELETE FROM schedule_confirmations WHERE month=?", (month,))
        conn.execute("DELETE FROM substitution_gaps WHERE month=?", (month,))
        for r in rows:
            conn.execute("INSERT INTO schedule_rows (month, person_id, work_date, shift, group_name) VALUES (?,?,?,?,?)",
                         (month, r["person_id"], r["work_date"], r["shift"], r["group_name"]))
        for pid in sorted(set(r["person_id"] for r in rows)):
            conn.execute("INSERT INTO schedule_confirmations (month, person_id, status, note, updated_at) VALUES (?,?,?,?,?)",
                         (month, pid, "待确认", "", now))
        db.add_log(operator, "排班", "套入固定班模板", target="%s 排班" % month,
                   new_value="固定班套入：门诊班 %d 人次 / 手术日 %d 人次；模板 %d 条" % (
                       len(summary["门诊班"]), len(summary["手术日"]), len(tmpls)),
                   detail="；".join("%s：%s" % (g, "、".join(x["desc"] + "(" + ",".join(x["dates"]) + ")" for x in lst))
                                   for g, lst in summary.items() if lst) or "无", conn=conn)
    _set_state(month, fixed_applied=1, duty_generated=0, step=max(int(st.get("step") or 1), 3),
               fixed_by=operator, fixed_at=now)
    return {"ok": True, "row_count": len(rows), "fixed_summary": summary, "rows": rows,
            "teaching_conflicts": state.get("teaching_conflicts") or []}


def get_surgery_slots(month):
    tmpls = list_fixed_templates(active_only=True)
    slots = []
    with db.db() as conn:
        bk = {}
        for r in conn.execute("SELECT * FROM surgery_bookings WHERE month=?", (month,)).fetchall():
            bk[(r["work_date"], r["group_name"])] = dict(r)
    for t in tmpls:
        if t.get("kind") != "手术日":
            continue
        wd = int(t.get("weekday") or 0)
        g = t.get("group_name") or ""
        for ds in month_dates(month):
            if db.parse_date(ds).weekday() != wd:
                continue
            b = bk.get((ds, g))
            slots.append({"work_date": ds, "group_name": g, "weekday_label": weekday_label(wd),
                          "count": int(b["count"]) if b else 0, "note": (b.get("note") or "") if b else ""})
    slots.sort(key=lambda x: (x["work_date"], x["group_name"]))
    return slots


def save_surgery_bookings(month, counts, operator, notes=None):
    if operator not in APPROVERS:
        return {"ok": False, "msg": "仅审核人（科主任 / 护士长）可登记预约手术台数。"}
    counts = counts or {}
    notes = notes or {}
    slots = get_surgery_slots(month)
    valid = set((s["work_date"], s["group_name"]) for s in slots)
    now = db.now_str()
    total = 0
    detail_parts = []
    slot_n = 0
    with db.db() as conn:
        for (ds, g), v in counts.items():
            if (ds, g) not in valid:
                continue
            try:
                c = int(v)
            except Exception:
                return {"ok": False, "msg": "预约台数须为 0–99 的整数。"}
            if c < 0 or c > 99:
                return {"ok": False, "msg": "预约台数须为 0–99 的整数。"}
            note = (notes.get((ds, g)) or notes.get("%s|%s" % (ds, g)) or "") if hasattr(notes, "get") else ""
            conn.execute(
                "INSERT INTO surgery_bookings (month, work_date, group_name, count, note, recorded_by, updated_at) VALUES (?,?,?,?,?,?,?) "
                "ON CONFLICT(month, work_date, group_name) DO UPDATE SET count=excluded.count, note=excluded.note, recorded_by=excluded.recorded_by, updated_at=excluded.updated_at",
                (month, ds, g, c, note, operator, now))
            slot_n += 1
            total += c
            detail_parts.append("%s %s：%d 台" % (rules.fmt_md(ds), g, c))
        db.add_log(operator, "排班", "登记预约手术台数", target="%s 手术预约" % month,
                   new_value="共 %d 个手术日空档，登记预约 %d 台" % (slot_n, total),
                   detail="；".join(detail_parts) or "无", conn=conn)
    return {"ok": True, "slot_n": slot_n, "total": total}


# ===========================================================================
# D. 值班草稿生成（固定层 + 周期层）
# ===========================================================================
def _week_no(ds):
    return (db.parse_date(ds).day - 1) // 7 + 1


def _generate_rows_core(month, persons, cfg):
    dates = month_dates(month)
    ndays = len(dates)
    cells = availability_cells(month)
    pool = [p for p in persons if p["status"] == "在岗"]
    p_by_id = {p["id"]: p for p in pool}
    rows, state, tmpls = _fixed_rows(month, persons)
    rmap = {}
    for r in rows:
        rmap[(r["person_id"], r["work_date"])] = r
    notes = []
    repairs = []

    # 周期层：护理 APN 循环
    for p in pool:
        if p["category"] != "护士":
            continue
        pat = sch.CYCLE_PATTERNS.get(p["name"])
        for i, ds in enumerate(dates):
            if pat is None:
                continue
            rmap[(p["id"], ds)]["shift"] = pat[i % 7]

    # 周期层：医生班种结构（病房白班 / 病房夜班 / 急诊夜班 × 一线 / 二线，均为在班制不值24小时）
    def week_shifts(pid, ds):
        d = db.parse_date(ds)
        mon = d - timedelta(days=d.weekday())
        cnt = 0
        for k in range(7):
            x = (mon + timedelta(days=k)).isoformat()
            r = rmap.get((pid, x))
            if r is not None and r["shift"] != "休":
                cnt += 1
        return cnt

    rest_blocked = set()  # 夜班后次日强制休息：该 (person_id, date) 不得再排其他班

    def _assignable(p, ds, need_next_rest=False):
        if p is None or p.get("category") != "医生" or p.get("status") != "在岗":
            return False
        r = rmap.get((p["id"], ds))
        if r is None or r["shift"] != "休":
            return False
        if (p["id"], ds) in cells or (p["id"], ds) in rest_blocked:
            return False
        if week_shifts(p["id"], ds) >= 6:
            return False
        if need_next_rest:
            idx0 = dates.index(ds)
            if idx0 + 1 < ndays:
                nr = rmap.get((p["id"], dates[idx0 + 1]))
                if nr is None or nr["shift"] != "休":
                    return False
        return True

    residents = [p for p in pool if p["category"] == "医生" and (p.get("title") or "") == "住院医师"]
    qualified = [p for p in pool if p["category"] == "医生" and rules.title_rank(p.get("title") or "") >= 2]
    emerg_docs = [p for p in qualified if rules.has_emergency_surgery_ability(p)]
    # 先排夜班（为夜班预留周班次额度），再排病房白班
    for idx, ds in enumerate(dates):
        wd = db.parse_date(ds).weekday()
        # 夜班：周四至周日；周五固定急诊夜班，周日按周次奇偶在急诊夜班/病房夜班间交替（覆盖两类夜班）
        if wd in (3, 4, 5, 6):
            if wd == 6:
                night_kind = "急诊夜班" if (_week_no(ds) % 2 == 0) else "病房夜班"
            else:
                night_kind = "急诊夜班" if wd == 4 else "病房夜班"
            first_cands = [p for p in residents if _assignable(p, ds, True)]
            second_pool = emerg_docs if night_kind == "急诊夜班" else qualified
            second_cands = [p for p in second_pool if _assignable(p, ds, True)]
            if first_cands and second_cands:
                off1 = (idx + _week_no(ds)) % len(first_cands)
                p1 = first_cands[off1]
                off2 = (idx + 2 * _week_no(ds)) % len(second_cands)
                p2 = second_cands[off2]
                rmap[(p1["id"], ds)]["shift"] = night_kind + "·一线"
                rmap[(p2["id"], ds)]["shift"] = night_kind + "·二线"
                if idx + 1 < ndays:
                    rest_blocked.add((p1["id"], dates[idx + 1]))
                    rest_blocked.add((p2["id"], dates[idx + 1]))
    # 病房白班：每日（含周六/周日）尝试一线 + 二线成对排班；固定手术日/教学日不覆盖
    for idx, ds in enumerate(dates):
        first_cands = [p for p in residents if _assignable(p, ds, False)]
        second_cands = [p for p in qualified if _assignable(p, ds, False)]
        if first_cands and second_cands:
            off1 = (idx + _week_no(ds)) % len(first_cands)
            p1 = first_cands[off1]
            off2 = (idx + 2 + _week_no(ds)) % len(second_cands)
            p2 = second_cands[off2]
            rmap[(p1["id"], ds)]["shift"] = "病房白班·一线"
            rmap[(p2["id"], ds)]["shift"] = "病房白班·二线"

    # 套入不可用：强制休（覆盖固定/周期）
    for (pid, ds) in cells:
        r = rmap.get((pid, ds))
        if r is not None:
            r["shift"] = "休"

    # 上传手术排台表：与排班前人员情况（不可用 cells）共同生效
    try:
        import biweek as _bw_surg
        _surg_notes, _surg_applied = _bw_surg.apply_surgery_plan_to_rows(rows, dates[0], dates[-1], persons, cells)
        for _x in (_surg_notes or []):
            notes.append("手术排台：" + _x)
        for _x in (_surg_applied or [])[:10]:
            notes.append("手术排台已应用：" + _x)
    except Exception:
        pass

    # 预设 3 处违规
    preset_cells = set()
    yang = next((p for p in pool if p["name"] == "杨柳"), None)
    if yang is not None:
        ok_days = []
        for d in (17, 18, 19):
            ds = "%s-%02d" % (month, d)
            if ds in dates and (yang["id"], ds) not in cells:
                ok_days.append(ds)
        if len(ok_days) == 3:
            for ds in ok_days:
                rmap[(yang["id"], ds)]["shift"] = "N"
                preset_cells.add((yang["id"], ds))
            d20 = "%s-20" % month
            if d20 in dates and (yang["id"], d20) not in cells:
                rmap[(yang["id"], d20)]["shift"] = "休"
            notes.append("① 杨柳 %d–%d 日连续 N 班 3 个（超出连续夜班上限 %s）：max_night_streak 预设违规" % (
                17, 19, cfg.get("max_night_streak", 2)))
        else:
            notes.append("① 杨柳 17–19 日预设违规因不可用/月天数不足未完整注入")
    else:
        notes.append("① 杨柳不在岗，未注入连续夜班预设违规")
    xu = next((p for p in pool if p["name"] == "徐丽丽"), None)
    xu_ds = "%s-09" % month
    if xu is not None and xu_ds in dates and (xu["id"], xu_ds) not in cells:
        rmap[(xu["id"], xu_ds)]["shift"] = "N"
        preset_cells.add((xu["id"], xu_ds))
        if "%s-10" % month in dates and (xu["id"], "%s-10" % month) not in cells:
            rmap[(xu["id"], "%s-10" % month)]["shift"] = "休"
        notes.append("② 徐丽丽（N0）9 日单独 N 班、同组无 N2+ 同上 N 班带教：n0_night_needs_n2 预设违规")
    else:
        notes.append("② 徐丽丽 9 日预设违规因不可用/月天数不足未注入")
    if state.get("conflict_done"):
        for cpid, (cds, cname) in state["conflict_done"].items():
            rt = rmap.get((cpid, cds))
            if rt is not None and rt["shift"] == rules.CONFLICT_SHIFT:
                preset_cells.add((cpid, cds))
                notes.append("③ %s（副主任医师及以上）%s 手术日与门诊日冲突（%s）：surgery_clinic_mutex 预设违规" % (
                    cname, rules.fmt_md(cds), rules.CONFLICT_SHIFT))
    if len(notes) < 3:
        while len(notes) < 3:
            notes.append("③ 郑凯文手术日与门诊日冲突预设：本月无可用重叠日，未注入")

    # 修复：护理组 N2+ 每日覆盖缺口（保护预设与不可用单元格；必要时压低周班次至 ≤6）
    def group_n2_working(g, ds):
        res = []
        for p in pool:
            if p["category"] != "护士" or (p.get("group_name") or "") != g or rules.level_rank(p.get("nurse_level")) < 2:
                continue
            r = rmap.get((p["id"], ds))
            if r is not None and r["shift"] in ("A", "P", "N"):
                res.append(p)
        return res

    def week_days(ds):
        d = db.parse_date(ds)
        mon = d - timedelta(days=d.weekday())
        return [(mon + timedelta(days=k)).isoformat() for k in range(7)]

    def rest_one_to_fix_hours(p, ds):
        for x in week_days(ds):
            r = rmap.get((p["id"], x))
            if r is None or r["shift"] == "休":
                continue
            if (p["id"], x) in preset_cells or (p["id"], x) in cells:
                continue
            g = p.get("group_name") or ""
            if p["category"] == "护士" and rules.level_rank(p.get("nurse_level")) >= 2:
                # 该日同组须仍有其他 N2+ 在岗
                others = [q for q in group_n2_working(g, x) if q["id"] != p["id"]]
                if not others:
                    continue
            # 若为 N 班，确认不破坏 N0 带教（同组无 N0 单独 N）
            if r["shift"] == "N":
                n0_n = False
                for q in pool:
                    if q["category"] == "护士" and (q.get("group_name") or "") == g and (q.get("nurse_level") or "") == "N0":
                        qr = rmap.get((q["id"], x))
                        if qr is not None and qr["shift"] == "N":
                            n0_n = True
                if n0_n:
                    continue
            old = r["shift"]
            r["shift"] = "休"
            repairs.append("自动重排：%s %s %s→休（周班次超限修正）" % (p["name"], rules.fmt_md(x), old))
            return True
        return False

    for _round in range(3):
        changed_any = False
        for ds in dates:
            for g in ("护理一组", "护理二组"):
                if group_n2_working(g, ds):
                    continue
                cands = [p for p in pool if p["category"] == "护士" and p["status"] == "在岗"
                         and (p.get("group_name") or "") == g and rules.level_rank(p.get("nurse_level")) >= 2]
                # 1) 当日休且前一日非 N → 改 A
                done = False
                for p in cands:
                    r = rmap.get((p["id"], ds))
                    if r is None or r["shift"] != "休" or (p["id"], ds) in cells:
                        continue
                    idx = dates.index(ds)
                    prev = rmap.get((p["id"], dates[idx - 1])) if idx > 0 else None
                    if prev is not None and prev["shift"] == "N":
                        continue
                    r["shift"] = "A"
                    repairs.append("自动重排：%s %s 休→A（%s N2+ 每日覆盖）" % (p["name"], rules.fmt_md(ds), g))
                    while week_shifts(p["id"], ds) > 6:
                        if not rest_one_to_fix_hours(p, ds):
                            break
                    done = True
                    changed_any = True
                    break
                if done:
                    continue
                # 2) 前一日为 N 的：前一日 N→A 且当日改 A（随后若周班次 >6 再休一日）
                for p in cands:
                    r = rmap.get((p["id"], ds))
                    if r is None or r["shift"] != "休" or (p["id"], ds) in cells:
                        continue
                    idx = dates.index(ds)
                    if idx <= 0:
                        continue
                    prev = rmap.get((p["id"], dates[idx - 1]))
                    if prev is None or prev["shift"] != "N":
                        continue
                    if (p["id"], dates[idx - 1]) in preset_cells or (p["id"], dates[idx - 1]) in cells:
                        continue
                    prev["shift"] = "A"
                    r["shift"] = "A"
                    repairs.append("自动重排：%s %s N→A、%s 休→A（%s N2+ 每日覆盖）" % (
                        p["name"], rules.fmt_md(dates[idx - 1]), rules.fmt_md(ds), g))
                    while week_shifts(p["id"], ds) > 6:
                        if not rest_one_to_fix_hours(p, ds):
                            break
                    done = True
                    changed_any = True
                    break
                if done:
                    break
            if changed_any:
                break
        if not changed_any:
            break

    # 医助按最终医生排班重算跟随
    for ds in dates:
        for r in rows:
            if r["work_date"] != ds:
                continue
            p = p_by_id.get(r["person_id"])
            if p is not None and p["category"] == "医助":
                if (p["id"], ds) in cells:
                    r["shift"] = "休"
                else:
                    r["shift"] = rules.expected_assistant_shift(p.get("follow_target") or "", ds, rows, persons)

    fixed_summary = _fixed_summary(month, persons, tmpls)
    info = {"presets": notes, "preset_effective": 3, "fixed_cells": fixed_summary,
            "unavailable_count": len(cells), "repairs": repairs,
            "teaching_conflicts": state.get("teaching_conflicts") or []}
    return rows, notes, info


def generate_two_layer_rows(month, persons=None):
    persons = persons or db.get_persons()
    cfg = rules.get_config()
    return _generate_rows_core(month, persons, cfg)


def generate_duty_draft(month, operator):
    st = get_flow_state(month)
    if not int(st.get("availability_confirmed") or 0):
        return {"ok": False, "msg": "请先完成第 1 步：人员可用性确认。"}
    if not int(st.get("fixed_applied") or 0):
        return {"ok": False, "msg": "请先完成第 2 步：固定班套入。"}
    if _sched_status(month) == "published":
        return {"ok": False, "msg": "该月排班已发布，不能重新生成值班草稿。"}
    persons = db.get_persons()
    cfg = rules.get_config()
    rows, notes, info = _generate_rows_core(month, persons, cfg)
    viols = rules.validate_schedule(month, rows, persons, cfg, exempt=availability_cells(month))
    violations = []
    for v in viols:
        violations.append({"rule": v.get("rule") or "", "rule_name": v.get("rule_name") or "",
                           "person_name": v.get("person_name") or "", "date": v.get("date") or "",
                           "message": v.get("message") or ""})
    now = db.now_str()
    pool_n = len(set(r["person_id"] for r in rows))
    with db.db() as conn:
        conn.execute("INSERT OR REPLACE INTO schedules_months (month, status, created_at, created_by, published_at, published_by) VALUES (?,?,?,?,?,?)",
                     (month, "draft", now, operator, "", ""))
        conn.execute("DELETE FROM schedule_confirmations WHERE month=?", (month,))
        conn.execute("DELETE FROM schedule_rows WHERE month=?", (month,))
        conn.execute("DELETE FROM substitution_gaps WHERE month=?", (month,))
        for r in rows:
            conn.execute("INSERT INTO schedule_rows (month, person_id, work_date, shift, group_name) VALUES (?,?,?,?,?)",
                         (month, r["person_id"], r["work_date"], r["shift"], r["group_name"]))
        for pid in sorted(set(r["person_id"] for r in rows)):
            conn.execute("INSERT INTO schedule_confirmations (month, person_id, status, note, updated_at) VALUES (?,?,?,?,?)",
                         (month, pid, "待确认", "", now))
        db.add_log(operator, "排班", "生成值班草稿（两层排班）", target="%s 排班草稿" % month,
                   new_value="共 %d 条排班（在岗 %d 人）；预设违规 3 处；校验违规 %d 处" % (len(rows), pool_n, len(violations)),
                   detail="；".join(notes) + ("；自动重排 %d 处" % len(info.get("repairs") or []) if info.get("repairs") else ""),
                   conn=conn)
    _set_state(month, duty_generated=1, step=max(int(st.get("step") or 1), 4), duty_by=operator, duty_at=now)
    return {"ok": True, "row_count": len(rows), "violations": violations, "notes": notes, "info": info}


# ===========================================================================
# E. 发布后闭环：确认汇总与提醒
# ===========================================================================
def get_confirm_summary(month):
    with db.db() as conn:
        rows = db.rows_to_dicts(conn.execute(
            "SELECT c.*, p.name AS person_name FROM schedule_confirmations c JOIN persons p ON p.id=c.person_id WHERE c.month=? ORDER BY c.person_id",
            (month,)).fetchall())
    confirmed, pending, objected = [], [], []
    for r in rows:
        st = r.get("status") or "待确认"
        if st == "已确认":
            confirmed.append(r.get("person_name") or "")
        elif st in ("有异议", "已提出异议", "异议"):
            objected.append(r.get("person_name") or "")
        else:
            pending.append(r.get("person_name") or "")
    return {"confirmed": confirmed, "pending": pending, "objected": objected}


def remind_unconfirmed(month, operator):
    s = get_confirm_summary(month)
    names = s["pending"] + s["objected"]
    if not names:
        db.add_log(operator, "排班", "一键提醒未确认人员", target="%s 排班确认" % month,
                   new_value="提醒 0 人：全员已确认")
        return {"ok": True, "count": 0, "pending": []}
    db.add_log(operator, "排班", "一键提醒未确认人员", target="%s 排班确认" % month,
               new_value="提醒 %d 人：%s" % (len(names), "、".join(names)),
               detail="已向未确认/有异议人员发送确认提醒（演示）")
    return {"ok": True, "count": len(names), "pending": names}
