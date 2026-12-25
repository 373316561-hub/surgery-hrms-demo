# -*- coding: utf-8 -*-
"""派遣支援（v0.3，v0.24 重写）：支援任务台账、双通道申请（组织选派 / 个人申请）、两级审批
（护士：护士长→科主任；医师/医助：科主任直接审核）、人事处备案、确认派出、五处联动（月度排班 / 双周排班 / 绩效 / 考勤 / 学分）、
期满返岗与考核鉴定归档、基层服务累计、学分视同、冗余预警。"""
import json
from datetime import date, timedelta

import db
import rules
import scheduler as sch

# ---------------------------------------------------------------------------
# 常量与制度依据
# ---------------------------------------------------------------------------
TASK_SOURCES = ["卫健委指令性帮扶任务", "医联体协议任务", "应急支援"]
ORG_CHANNEL = "组织选派"
PERSONAL_CHANNEL = "个人申请"
MIN_SUPPORT_MONTHS = 6
DEFAULT_DAILY = 120
DEFAULT_TRANSPORT = 40
SUBTITLE_RANKS = ["副主任医师", "主任医师", "副主任护师", "主任护师"]

RULES_TEXT = [
    "1. 支援任务来源：卫健委指令性帮扶任务、医联体协议任务、应急支援；其中卫健委指令性帮扶任务、医联体协议任务期限不少于 6 个月。",
    "2. 双通道选派：组织选派（科室按条件评估候选人）与个人申请（本人报名，资格审查通过后进入审批）。",
    "3. 两级审批与备案：护士长审批 → 科主任审批 → 上报医院人事处备案 → 确认派出。",
    "4. 待遇与联动：支援期间保留原绩效（基本绩效系数 1.000），按自然天数计发基层工作津贴与交通生活补助；退出当月及以后月度排班并联动双周排班、考勤（支援中不计缺勤）；卫健委指令性任务当年累计满 3 个月且考核合格视同完成当年 25 学分；基层服务时长累计用于副高及以上职称申报（需满 12 个月）。",
    "5. 期满管理：期满办理返岗（恢复在岗），进行期满考核鉴定（优/良/合格）并归档，归档经历计入基层服务时长与学分视同校验。",
]
MIN_TITLE_OPTIONS = ["主治医师", "副主任医师", "主任医师"]


# ---------------------------------------------------------------------------
# 日期与月数工具
# ---------------------------------------------------------------------------
def _pdate(s):
    if isinstance(s, date):
        return s
    return db.parse_date(str(s)[:10])


def months_between(start, end):
    """整月差：(ey-sy)*12+(em-sm)-(1 if end.day < start.day else 0)。"""
    s = _pdate(start)
    e = _pdate(end)
    return (e.year - s.year) * 12 + (e.month - s.month) - (1 if e.day < s.day else 0)


def _fmt_months(m):
    try:
        f = float(m)
        return str(int(f)) if abs(f - int(f)) < 1e-9 else ("%.1f" % f)
    except Exception:
        return str(m)


def assignment_elapsed_months(a, as_of=None):
    """已执行月数：start→min(as_of, end)；已归档/已考核鉴定则取 duration_months；夹在 0..duration。"""
    dur = int(a.get("duration_months") or 6)
    if int(a.get("archived") or 0) == 1 or (a.get("evaluation") or ""):
        return dur
    s = _pdate(a.get("start_date"))
    e = _pdate(a.get("end_date"))
    ref = as_of if as_of is not None else date.today()
    if isinstance(ref, str):
        ref = _pdate(ref)
    cut = min(ref, e)
    if cut <= s:
        return 0
    m = months_between(s, cut)
    return max(0, min(dur, m))


def _is_archive_sync_exp(h):
    """record_evaluation 自动写入 service_experience 的归档同步行（note 以「期满考核鉴定：」开头）；
    该经历由 archived assignment 本身计入，遍历历史基层服务时跳过以免重复计算。"""
    return (h.get("note") or "").startswith("期满考核鉴定：")


def grassroot_months(person_id, as_of=None):
    """基层服务月数 = service_experience 合计（跳过自动归档同步行，避免与 archived 支援记录重复） + 各支援记录（执行中/已返岗按 elapsed，已归档按 duration）。"""
    ref = as_of or date.today()
    if isinstance(ref, str):
        ref = _pdate(ref)
    total = 0.0
    for h in list_service_experience(person_id):
        if _is_archive_sync_exp(h):
            continue
        total += float(h.get("months") or 0)
    for a in _raw_assignments(person_id):
        if int(a.get("archived") or 0) == 1 or (a.get("evaluation") or ""):
            total += float(int(a.get("duration_months") or 6))
        else:
            total += float(assignment_elapsed_months(a, ref))
    return round(total, 1)


def grassroot_history(person_id):
    """基层服务经历列表：历史基层服务（跳过自动归档同步行） + 支援记录（含评价）。"""
    out = []
    for h in list_service_experience(person_id):
        if _is_archive_sync_exp(h):
            continue
        out.append({"kind": "历史基层服务", "id": h["id"], "months": float(h.get("months") or 0),
                    "start_date": h.get("start_date") or "", "end_date": h.get("end_date") or "",
                    "source": h.get("source") or "", "location": h.get("location") or "",
                    "evaluation": h.get("evaluation") or "", "note": h.get("note") or ""})
    for a in _raw_assignments(person_id):
        archived = int(a.get("archived") or 0) == 1 or bool(a.get("evaluation") or "")
        m = float(int(a.get("duration_months") or 6)) if archived else float(assignment_elapsed_months(a))
        out.append({"kind": "支援任务", "id": a["id"], "months": m,
                    "start_date": a.get("start_date") or "", "end_date": a.get("end_date") or "",
                    "source": a.get("source") or a.get("mission_name") or "",
                    "location": a.get("location") or "",
                    "evaluation": a.get("evaluation") or "", "note": a.get("mission_name") or "",
                    "status": a.get("status") or ""})
    out.sort(key=lambda x: (x.get("start_date") or "", x["id"]), reverse=True)
    return out


# ---------------------------------------------------------------------------
# 基础查询
# ---------------------------------------------------------------------------
def list_service_experience(person_id=None):
    sql = ("SELECT s.*, p.name AS person_name FROM service_experience s LEFT JOIN persons p ON p.id=s.person_id WHERE 1=1")
    args = []
    if person_id:
        sql += " AND s.person_id=?"
        args.append(person_id)
    sql += " ORDER BY s.start_date DESC, s.id DESC"
    with db.db() as conn:
        return db.rows_to_dicts(conn.execute(sql, args).fetchall())


def list_discipline(person_id=None, active_only=False):
    sql = ("SELECT d.*, p.name AS person_name FROM discipline_records d LEFT JOIN persons p ON p.id=d.person_id WHERE 1=1")
    args = []
    if person_id:
        sql += " AND d.person_id=?"
        args.append(person_id)
    if active_only:
        sql += " AND d.impact_until >= ?"
        args.append(date.today().isoformat())
    sql += " ORDER BY d.record_date DESC, d.id DESC"
    with db.db() as conn:
        return db.rows_to_dicts(conn.execute(sql, args).fetchall())


def _raw_assignments(person_id=None):
    sql = "SELECT * FROM support_assignments WHERE 1=1"
    args = []
    if person_id is not None:
        sql += " AND person_id=?"
        args.append(person_id)
    sql += " ORDER BY id DESC"
    with db.db() as conn:
        return db.rows_to_dicts(conn.execute(sql, args).fetchall())


def get_active_assignment(person_id):
    """返回该人执行中的最新支援记录（含任务名/地点/津贴标准等）；无则 None。"""
    with db.db() as conn:
        r = conn.execute(
            "SELECT a.*, t.title AS task_title, t.source AS task_source, t.specialty AS task_specialty, "
            "t.daily_allowance AS task_daily, t.transport_allowance AS task_transport "
            "FROM support_assignments a LEFT JOIN support_tasks t ON t.id=a.task_id "
            "WHERE a.person_id=? AND a.status='执行中' ORDER BY a.id DESC LIMIT 1", (person_id,)).fetchone()
    if r is None:
        return None
    a = dict(r)
    daily = a.get("daily_allowance")
    if daily is None or float(daily or 0) <= 0 and not a.get("task_daily"):
        daily = a.get("task_daily") if a.get("task_daily") is not None else DEFAULT_DAILY
    transport = a.get("transport_allowance")
    if transport is None or float(transport or 0) <= 0 and not a.get("task_transport"):
        transport = a.get("task_transport") if a.get("task_transport") is not None else DEFAULT_TRANSPORT
    a["daily_allowance"] = float(daily or 0)
    a["transport_allowance"] = float(transport or 0)
    a["task_name"] = a.get("task_title") or a.get("mission_name") or ""
    a["source"] = a.get("source") or a.get("task_source") or ""
    a["specialty"] = a.get("specialty") or a.get("task_specialty") or ""
    return a


def _enrich_assignment(a, persons_by_id=None):
    a = dict(a)
    a["task_name"] = a.get("task_title") or a.get("mission_name") or ""
    a["duration_months"] = int(a.get("duration_months") or 6)
    elapsed = assignment_elapsed_months(a)
    a["elapsed_months"] = elapsed
    a["progress_pct"] = max(0, min(100, int(round(100.0 * elapsed / a["duration_months"])))) if a["duration_months"] else 0
    try:
        ex = credit_exemption(a["person_id"], date.today().year)
        a["credit_exempt"] = bool(ex.get("exempt"))
    except Exception:
        a["credit_exempt"] = False
    return a


def get_assignment(assignment_id):
    with db.db() as conn:
        r = conn.execute(
            "SELECT a.*, p.name AS person_name, p.title AS person_title, p.group_name, p.category AS person_category, "
            "t.title AS task_title, t.source AS task_source, t.specialty AS task_specialty, "
            "t.daily_allowance AS task_daily, t.transport_allowance AS task_transport "
            "FROM support_assignments a LEFT JOIN persons p ON p.id=a.person_id "
            "LEFT JOIN support_tasks t ON t.id=a.task_id WHERE a.id=?", (assignment_id,)).fetchone()
    if r is None:
        return None
    return _enrich_assignment(dict(r))


def list_assignments(active_only=False, include_archived=True):
    sql = ("SELECT a.*, p.name AS person_name, p.title AS person_title, p.group_name, p.category AS person_category, "
           "t.title AS task_title, t.source AS task_source, t.specialty AS task_specialty, "
           "t.daily_allowance AS task_daily, t.transport_allowance AS task_transport "
           "FROM support_assignments a LEFT JOIN persons p ON p.id=a.person_id "
           "LEFT JOIN support_tasks t ON t.id=a.task_id WHERE 1=1")
    if active_only:
        sql += " AND a.status='执行中'"
    if not include_archived:
        sql += " AND COALESCE(a.archived, 0)=0"
    sql += " ORDER BY a.id DESC"
    with db.db() as conn:
        rows = db.rows_to_dicts(conn.execute(sql).fetchall())
    return [_enrich_assignment(r) for r in rows]


def expiring_assignments(days=15):
    today = date.today()
    limit = today + timedelta(days=days)
    res = []
    for a in list_assignments(active_only=True, include_archived=False):
        try:
            e = _pdate(a.get("end_date"))
        except Exception:
            continue
        if e <= limit:
            a["days_left"] = (e - today).days
            res.append(a)
    res.sort(key=lambda x: x.get("end_date") or "")
    return res


# ---------------------------------------------------------------------------
# 期满返岗 / 考核鉴定归档
# ---------------------------------------------------------------------------
def process_return(assignment_id, operator, note=""):
    note = (note or "").strip()
    a = get_assignment(assignment_id)
    if a is None:
        return {"ok": False, "msg": "支援记录不存在。"}
    if a["status"] != "执行中":
        return {"ok": False, "msg": "该支援记录当前状态为「%s」，仅执行中记录可办理期满返岗。" % a["status"]}
    now = db.now_str()
    today_s = date.today().isoformat()
    with db.db() as conn:
        conn.execute("UPDATE support_assignments SET status='已返岗', returned_at=?, changes_summary=? WHERE id=?",
                     (today_s, (a.get("changes_summary") or "") + " ｜ %s 期满返岗" % today_s, assignment_id))
        other = conn.execute("SELECT COUNT(*) FROM support_assignments WHERE person_id=? AND status='执行中' AND id<>?",
                             (a["person_id"], assignment_id)).fetchone()[0]
        if other == 0:
            conn.execute("UPDATE persons SET status='在岗' WHERE id=?", (a["person_id"],))
        db.add_log(operator, "派遣支援", "支援期满返岗",
                   target="%s · %s" % (a.get("person_name") or "", a.get("task_name") or ""),
                   old_value="执行中（支援中）", new_value="已返岗（%s）" % ("恢复在岗" if other == 0 else "仍有其他在执行支援"),
                   reason=note or "期满返岗",
                   detail="支援期：%s 至 %s；返岗日期：%s；请在期满考核鉴定中填写评价（优/良/合格）并归档" % (
                       a.get("start_date") or "", a.get("end_date") or "", today_s), conn=conn)
    return {"ok": True, "msg": "%s 已办理期满返岗%s。" % (a.get("person_name") or "", "，状态恢复为在岗" if other == 0 else "")}


def record_evaluation(assignment_id, evaluation, comment, operator):
    allowed = ["优", "良", "合格"]
    if evaluation not in allowed:
        return {"ok": False, "msg": "期满考核评价须为：优 / 良 / 合格。"}
    a = get_assignment(assignment_id)
    if a is None:
        return {"ok": False, "msg": "支援记录不存在。"}
    if int(a.get("archived") or 0) == 1 or a["status"] == "已归档":
        return {"ok": False, "msg": "该支援记录已考核鉴定归档，不能重复评价。"}
    if a["status"] != "已返岗":
        return {"ok": False, "msg": "请先办理期满返岗，再进行期满考核鉴定归档（当前状态：%s）。" % a["status"]}
    comment = (comment or "").strip()
    now = db.now_str()
    dur = float(int(a.get("duration_months") or 6))
    note = "期满考核鉴定：%s；%s" % (evaluation, comment)
    with db.db() as conn:
        conn.execute("UPDATE support_assignments SET evaluation=?, evaluation_comment=?, evaluated_at=?, archived=1, status='已归档' WHERE id=?",
                     (evaluation, comment, now, assignment_id))
        conn.execute(
            "INSERT INTO service_experience (person_id, months, start_date, end_date, source, location, evaluation, note, created_by, created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?)",
            (a["person_id"], dur, a.get("start_date") or "", a.get("end_date") or "", a.get("source") or "",
             a.get("location") or "", evaluation, note, operator, now))
        db.add_log(operator, "派遣支援", "期满考核鉴定归档",
                   target="%s · %s" % (a.get("person_name") or "", a.get("task_name") or ""),
                   old_value="已返岗", new_value="已归档（考核：%s）" % evaluation,
                   reason=("期满考核鉴定：%s；%s" % (evaluation, comment)),
                   detail="评价：%s；意见：%s；本次支援 %s 个月已计入基层服务时长并写入 service_experience" % (
                       evaluation, comment or "无", _fmt_months(dur)), conn=conn)
    return {"ok": True, "msg": "%s 期满考核鉴定已归档（%s）。" % (a.get("person_name") or "", evaluation)}


# ---------------------------------------------------------------------------
# 学分视同（卫健委指令性帮扶任务当年累计满 3 个月且考核合格）
# ---------------------------------------------------------------------------
def credit_exemption(person_id, year=None):
    year = int(year or date.today().year)
    y_start = date(year, 1, 1)
    y_end = date(year, 12, 31)
    today = date.today()
    rows = [a for a in _raw_assignments(person_id)
            if (a.get("source") or "") == "卫健委指令性帮扶任务"
            and (a.get("evaluation") or "") in ("", "优", "良", "合格")
            and (a.get("status") or "") in ("执行中", "已返岗", "已归档")]
    best_m = 0
    best = None
    for a in rows:
        try:
            s = _pdate(a.get("start_date"))
            e = _pdate(a.get("end_date"))
        except Exception:
            continue
        if (a.get("status") or "") == "执行中" and e > today:
            e = today
        os_ = max(s, y_start)
        oe = min(e, y_end)
        if oe < os_:
            continue
        om = max(0, months_between(os_, oe))
        if om > best_m:
            best_m = om
            best = a
    if best is not None and best_m >= 3:
        return {"exempt": True, "months": best_m, "assignment_id": best["id"],
                "task_name": best.get("task_name") or best.get("mission_name") or "",
                "reason": "卫健委指令性帮扶任务当年累计满 3 个月（%d 个月），考核合格，视同完成 %d 学分（不少于 90 学时）" % (best_m, year)}
    return {"exempt": False, "months": best_m, "assignment_id": best["id"] if best is not None else None,
            "task_name": (best.get("task_name") or best.get("mission_name") or "") if best is not None else "",
            "reason": "卫健委指令性帮扶任务当年累计 %d 个月，当年满 3 个月且考核合格后视同完成 %d 学分（不少于 90 学时）" % (best_m, year)}


# ---------------------------------------------------------------------------
# 支援任务台账
# ---------------------------------------------------------------------------
def list_tasks(status=None):
    sql = "SELECT * FROM support_tasks WHERE 1=1"
    args = []
    if status:
        sql += " AND status=?"
        args.append(status)
    sql += " ORDER BY id"
    with db.db() as conn:
        return db.rows_to_dicts(conn.execute(sql, args).fetchall())


def get_task(task_id):
    with db.db() as conn:
        r = conn.execute("SELECT * FROM support_tasks WHERE id=?", (task_id,)).fetchone()
        return dict(r) if r else None


def create_task(data, operator):
    data = data or {}
    title = (data.get("title") or "").strip()
    source = (data.get("source") or "").strip()
    location = (data.get("location") or "").strip()
    specialty = (data.get("specialty") or "").strip()
    category = (data.get("category") or "医生").strip()
    min_title = (data.get("min_title") or ("主治医师及以上" if category == "医生" else "护师及以上")).strip()
    description = (data.get("description") or "").strip()
    if source not in TASK_SOURCES:
        return {"ok": False, "msg": "任务来源须为：%s。" % " / ".join(TASK_SOURCES)}
    if not title:
        return {"ok": False, "msg": "请填写支援任务名称。"}
    if not location:
        return {"ok": False, "msg": "请填写支援地点。"}
    if category not in ("医生", "护士"):
        return {"ok": False, "msg": "支援类别须为医生或护士。"}
    try:
        if isinstance(data.get("duration_months"), float) and not float(data.get("duration_months")).is_integer():
            raise ValueError
        duration = int(data.get("duration_months") if data.get("duration_months") not in (None, "") else 6)
    except Exception:
        return {"ok": False, "msg": "支援期限（月）必须是整数。"}
    if duration < 1 or duration > 60:
        return {"ok": False, "msg": "支援期限需在 1–60 个月之间。"}
    if source in ("卫健委指令性帮扶任务", "医联体协议任务") and duration < MIN_SUPPORT_MONTHS:
        return {"ok": False, "msg": "%s期限须不少于 %d 个月。" % (source, MIN_SUPPORT_MONTHS)}
    try:
        if isinstance(data.get("headcount"), float) and not float(data.get("headcount")).is_integer():
            raise ValueError
        headcount = int(data.get("headcount") if data.get("headcount") not in (None, "") else 1)
    except Exception:
        return {"ok": False, "msg": "名额必须是整数。"}
    if headcount < 1 or headcount > 20:
        return {"ok": False, "msg": "名额需在 1–20 人之间。"}
    try:
        daily = float(data.get("daily_allowance") if data.get("daily_allowance") not in (None, "") else DEFAULT_DAILY)
        transport = float(data.get("transport_allowance") if data.get("transport_allowance") not in (None, "") else DEFAULT_TRANSPORT)
    except Exception:
        return {"ok": False, "msg": "津贴标准必须是数字。"}
    if (daily != daily) or (transport != transport) or daily < 0 or transport < 0:
        return {"ok": False, "msg": "津贴标准不能为负数。"}
    now = db.now_str()
    with db.db() as conn:
        cur = conn.execute(
            "INSERT INTO support_tasks (title, source, location, specialty, category, min_title, duration_months, headcount, status, description, "
            "daily_allowance, transport_allowance, created_by, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (title, source, location, specialty, category, min_title, duration, headcount, "在招", description,
             daily, transport, operator, now, now))
        task_id = cur.lastrowid
        db.add_log(operator, "派遣支援", "新建支援任务", target=title, new_value="在招",
                   detail="来源：%s；类别：%s；最低职称：%s；期限：%d 个月；名额：%d；津贴：%.0f 元/天 + 交通生活补助 %.0f 元/天；地点：%s" % (
                       source, category, min_title, duration, headcount, daily, transport, location), conn=conn)
    return {"ok": True, "task_id": task_id, "msg": "已新建支援任务（在招）。"}


# ---------------------------------------------------------------------------
# 候选人评估（组织选派）
# ---------------------------------------------------------------------------
def _group_counts(persons, category):
    """在岗人员按组计人数：医生用 rules.compute_group_staffing（医疗组），护士按护理组统计。"""
    counts = {}
    if category == "医生":
        st = rules.compute_group_staffing(persons)
        for g, names in st.items():
            counts[g] = len(names)
    else:
        for p in persons:
            if p["category"] == "护士" and p["status"] == "在岗" and p.get("group_name") in ("护理一组", "护理二组"):
                counts[p["group_name"]] = counts.get(p["group_name"], 0) + 1
    return counts


def _discipline_reason(p):
    since = (date.today() - timedelta(days=730)).isoformat()
    recs = [d for d in list_discipline(p["id"]) if (d.get("record_date") or "") >= since]
    if not recs:
        return ""
    parts = ["%s %s：%s" % (d.get("record_date") or "", d.get("category") or "", d.get("description") or "") for d in recs]
    return "近 2 年有投诉/差错记录（%s）" % "；".join(parts)


def _title_suffix(p):
    lv = p.get("nurse_level") or ""
    return ("（%s）" % lv) if lv else ""


DOCTOR_TITLES = ("住院医师", "主治医师", "副主任医师", "主任医师")
NURSE_TITLES = ("护士", "护师", "主管护师", "副主任护师", "主任护师")


def _min_title_base(min_title):
    s = (min_title or "").strip()
    if s.endswith("及以上"):
        s = s[:-3]
    return s.strip()


def _title_meets(person, min_title):
    """职称是否达标：先按职称系列校验类别（医生/护士职称不跨系列比较），再比等级。"""
    base = _min_title_base(min_title)
    if base in DOCTOR_TITLES and person.get("category") != "医生":
        return False
    if base in NURSE_TITLES and person.get("category") != "护士":
        return False
    return rules.title_rank(person.get("title")) >= rules.title_rank(base)


def evaluate_candidates(task_id, conditions=None):
    """组织选派候选人评估。返回按 person_id 排序的 [{person, eligible, reasons, notes}]。"""
    if isinstance(task_id, dict):
        return _legacy_evaluate_candidates(task_id)
    task = get_task(task_id)
    if task is None:
        return []
    cond = conditions or {}
    persons = db.get_persons()
    category = task.get("category") or "医生"
    min_title = cond.get("min_title") or task.get("min_title") or ("主治医师及以上" if category == "医生" else "护师及以上")
    exclude_names = cond.get("exclude_names") or []
    exclude_records = cond.get("exclude_records", True)
    include_director = cond.get("include_director", False)
    line = cond.get("redundancy_line")
    if line in (None, ""):
        line = rules.get_config().get("redundancy_line", 3)
    line = int(line)
    counts = _group_counts(persons, category)
    tracked = ("医疗一组", "医疗二组") if category == "医生" else ("护理一组", "护理二组")
    result = []
    for p in sorted(persons, key=lambda x: x["id"]):
        if p["category"] != category:
            continue
        reasons = []
        notes = []
        if p["status"] == "离职":
            reasons.append("已离职")
        elif p["status"] == "支援中":
            reasons.append("在援/支援中人员，不得重复选派")
        if p["category"] != category:
            reasons.append("专业不符：要求%s，现为%s" % (category, p["category"]))
        if not _title_meets(p, min_title):
            reasons.append("职称不足（要求%s及以上，现为%s%s）" % (_min_title_base(min_title), p.get("title") or "", _title_suffix(p)))
        if exclude_records:
            dr = _discipline_reason(p)
            if dr:
                reasons.append(dr)
        if p["name"] in exclude_names:
            reasons.append("在人工排除名单中")
        if int(p.get("is_director") or 0) == 1 and not include_director:
            reasons.append("科主任（行政岗位，默认不纳入组织选派）")
        g = p.get("group_name") or ""
        if p["status"] == "在岗" and g in tracked and g in counts:
            cur_n = counts.get(g, 0)
            if cur_n < line:
                reasons.append("所在科室当前人力已低于冗余线（%s %d 人/线 %d 人），不得再派出" % (g, cur_n, line))
        eligible = len(reasons) == 0
        if eligible and g in tracked and g in counts:
            if counts[g] - 1 < line:
                notes.append("提示：派出后%s剩余 %d 人，低于冗余线 %d 人，将触发人力不足预警（可人工确认/忽略）" % (
                    g, counts[g] - 1, line))
        result.append({"person": p, "eligible": eligible, "reasons": reasons, "notes": notes})
    return result


def check_personal_eligibility(task_id, person_id):
    """个人申请资格审查（不做冗余线/科主任排除）。"""
    task = get_task(task_id)
    person = db.get_person(person_id)
    if task is None:
        return {"eligible": False, "reasons": ["支援任务不存在"]}
    if person is None:
        return {"eligible": False, "reasons": ["人员不存在"]}
    reasons = []
    if person["status"] == "离职":
        reasons.append("已离职")
    elif person["status"] == "支援中":
        reasons.append("在援/支援中人员，不得重复选派")
    if person["category"] != task.get("category"):
        reasons.append("专业不符：要求%s，现为%s" % (task.get("category") or "", person["category"]))
    min_title = task.get("min_title") or ("主治医师及以上" if task.get("category") == "医生" else "护师及以上")
    if not _title_meets(person, min_title):
        reasons.append("职称不符：%s方可报名（现为%s）" % (min_title, person.get("title") or ""))
    dr = _discipline_reason(person)
    if dr:
        reasons.append(dr)
    active_status = ("待护士长审批", "待科主任审批", "待上报", "已上报人事处备案", "已派出")
    with db.db() as conn:
        dup = conn.execute(
            "SELECT id FROM support_applications WHERE task_id=? AND person_id=? AND status IN (%s)" % (
                ",".join(["?"] * len(active_status))),
            [task_id, person_id] + list(active_status)).fetchone()
    if dup is not None:
        reasons.append("已存在该任务的进行中申请或已派出记录")
    return {"eligible": len(reasons) == 0, "reasons": reasons}


# ---------------------------------------------------------------------------
# 双通道申请
# ---------------------------------------------------------------------------
def _active_soft_reasons(reasons):
    soft_markers = ("在人工排除名单中", "科主任（行政岗位，默认不纳入组织选派）")
    soft = [r for r in reasons if any(m in r for m in soft_markers)]
    hard = [r for r in reasons if r not in soft]
    return hard, soft


def initial_approval_status(person):
    """审批路由：医师/医助由科主任直接审核（不经护士长）；护士为护士长→科主任两级审批。"""
    if person is not None and (person.get("category") or "") != "护士":
        return "待科主任审批"
    return "待护士长审批"


def needs_nurse_stage(person):
    return person is not None and (person.get("category") or "") == "护士"


def create_application(task_id, person_id, channel, reason, operator):
    task = get_task(task_id)
    if task is None:
        return {"ok": False, "msg": "支援任务不存在。"}
    if task.get("status") != "在招":
        return {"ok": False, "msg": "该任务不在招（当前状态：%s）。" % (task.get("status") or "")}
    person = db.get_person(person_id)
    if person is None:
        return {"ok": False, "msg": "人员不存在。"}
    if channel not in (ORG_CHANNEL, PERSONAL_CHANNEL):
        return {"ok": False, "msg": "申请通道须为：组织选派 / 个人申请。"}
    reason = (reason or "").strip()
    now = db.now_str()
    target_txt = "%s · %s" % (person["name"], task["title"])
    if channel == PERSONAL_CHANNEL:
        if not reason:
            return {"ok": False, "msg": "请填写个人意愿说明。"}
        elig = check_personal_eligibility(task_id, person_id)
        reasons = elig.get("reasons") or []
        if not elig.get("eligible"):
            with db.db() as conn:
                cur = conn.execute(
                    "INSERT INTO support_applications (task_id, person_id, channel, apply_reason, status, eligibility_json, reject_reason, created_by, created_at, updated_at) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (task_id, person_id, channel, reason, "资格审查退回",
                     json.dumps(elig, ensure_ascii=False), "；".join(reasons), operator, now, now))
                app_id = cur.lastrowid
                db.add_log(operator, "派遣支援", "个人申请资格审查退回", target=target_txt,
                           new_value="资格审查退回", reason=reason, detail="退回原因：" + "；".join(reasons), conn=conn)
            return {"ok": False, "status": "资格审查退回", "reasons": reasons,
                    "msg": "资格审查退回：" + "；".join(reasons), "application_id": app_id}
        _init_st = initial_approval_status(person)
        _next_txt = "下一步：科主任审批（医师/医助由科主任审核，不经过护士长）" if _init_st == "待科主任审批" else "下一步：护士长审批"
        with db.db() as conn:
            cur = conn.execute(
                "INSERT INTO support_applications (task_id, person_id, channel, apply_reason, status, eligibility_json, created_by, created_at, updated_at) "
                "VALUES (?,?,?,?,?,?,?,?,?)",
                (task_id, person_id, channel, reason, _init_st,
                 json.dumps({"eligible": True, "reasons": []}, ensure_ascii=False), operator, now, now))
            app_id = cur.lastrowid
            db.add_log(operator, "派遣支援", "个人申请报名", target=target_txt, new_value=_init_st,
                       reason=reason, detail="个人申请通道；资格审查通过；" + _next_txt, conn=conn)
        return {"ok": True, "application_id": app_id, "status": _init_st}

    # 组织选派
    cands = evaluate_candidates(task_id, None)
    cand = next((c for c in cands if c["person"]["id"] == person_id), None)
    if cand is None:
        msg = "所选人员不符合选派条件：专业不符：要求%s，现为%s" % (task.get("category") or "", person["category"])
        return {"ok": False, "msg": msg}
    reasons = cand.get("reasons") or []
    notes = cand.get("notes") or []
    forced = 0
    if not cand.get("eligible"):
        hard, soft = _active_soft_reasons(reasons)
        if hard:
            return {"ok": False, "msg": "所选人员不符合选派条件：" + "；".join(reasons)}
        if not reason:
            return {"ok": False, "msg": "所选人员不符合选派条件：" + "；".join(reasons) + "（人工强制发起须填写理由）"}
        forced = 1
    apply_reason = reason or ORG_CHANNEL
    elig_json = json.dumps({"eligible": bool(cand.get("eligible")), "reasons": reasons, "notes": notes, "forced": bool(forced)},
                           ensure_ascii=False)
    _init_st = initial_approval_status(person)
    _step_txt = "下一步：科主任审批（医师/医助由科主任审核，不经过护士长）" if _init_st == "待科主任审批" else "下一步：护士长审批"
    with db.db() as conn:
        cur = conn.execute(
            "INSERT INTO support_applications (task_id, person_id, channel, apply_reason, status, eligibility_json, created_by, created_at, updated_at) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            (task_id, person_id, channel, apply_reason, _init_st, elig_json, operator, now, now))
        app_id = cur.lastrowid
        detail = "组织选派通道；候选评估：" + ("符合条件" if cand.get("eligible") else "人工强制发起（%s）" % "；".join(reasons))
        if notes:
            detail += "；" + "；".join(notes)
        detail += "；" + _step_txt
        db.add_log(operator, "派遣支援", "发起组织选派", target=target_txt, new_value=_init_st,
                   forced=forced, reason=apply_reason, detail=detail, conn=conn)
    return {"ok": True, "application_id": app_id, "status": _init_st, "forced": bool(forced)}


def approve_application(app_id, stage, approve, opinion, operator):
    if stage not in ("护士长", "科主任"):
        return {"ok": False, "msg": "审批环节无效。"}
    if operator != stage:
        return {"ok": False, "msg": "当前账号无%s审批权限。" % stage}
    app = get_application(app_id)
    if app is None:
        return {"ok": False, "msg": "申请记录不存在。"}
    _is_nurse = (app.get("person_category") or "") == "护士"
    if not _is_nurse and stage == "护士长":
        return {"ok": False, "msg": "该申请人为医师/医助，由科主任审核，不经过护士长。"}
    expected = "待护士长审批" if (stage == "护士长" and _is_nurse) else "待科主任审批"
    old_status = app["status"]
    if old_status != expected:
        return {"ok": False, "msg": "当前状态为「%s」，不能进行%s审批。" % (old_status, stage)}
    opinion = (opinion or "").strip()
    if not approve and not opinion:
        return {"ok": False, "msg": "驳回必须填写审批意见。"}
    if approve and not opinion:
        opinion = "同意"
    if stage == "护士长":
        new_status = "待科主任审批" if approve else "已驳回"
    else:
        new_status = "待上报" if approve else "已驳回"
    now = db.now_str()
    action = "%s审批%s" % (stage, "通过" if approve else "驳回")
    with db.db() as conn:
        if stage == "护士长":
            conn.execute("UPDATE support_applications SET status=?, nurse_approver=?, nurse_opinion=?, nurse_at=?, updated_at=?, "
                         "reject_reason=CASE WHEN ?=0 THEN ? ELSE reject_reason END WHERE id=?",
                         (new_status, operator, opinion, now, now, 1 if approve else 0, opinion, app_id))
        else:
            conn.execute("UPDATE support_applications SET status=?, director_approver=?, director_opinion=?, director_at=?, updated_at=?, "
                         "reject_reason=CASE WHEN ?=0 THEN ? ELSE reject_reason END WHERE id=?",
                         (new_status, operator, opinion, now, now, 1 if approve else 0, opinion, app_id))
        _route_txt = "医师/医助由科主任审核，不经过护士长" if not _is_nurse else "护理人员：护士长审批→科主任审批"
        db.add_log(operator, "派遣支援", action, target="%s · %s" % (app.get("person_name") or "", app.get("task_title") or ""),
                   old_value=old_status, new_value=new_status, reason=opinion,
                   detail="审批意见：%s；通道：%s；审批路由：%s" % (opinion, app.get("channel") or "", _route_txt), conn=conn)
    return {"ok": True, "status": new_status}


def _task_dispatch_block(task_id):
    """D4：名额/状态校验。返回 (task, err_msg)；不可派出/备案时 task 为 None 并给出原因（不写库）。"""
    task = get_task(task_id)
    if task is None:
        return None, "任务不存在。"
    with db.db() as conn:
        active_n = conn.execute("SELECT COUNT(*) FROM support_assignments WHERE task_id=? AND status='执行中'",
                                (task["id"],)).fetchone()[0]
    headcount = int(task.get("headcount") or 1)
    if task.get("status") != "在招" or active_n >= headcount:
        return None, "任务「%s」已满员（名额 %d 人，已派出 %d 人），不能超额派出/上报备案；请选择其他在招任务。" % (
            task.get("title") or "", headcount, active_n)
    return task, ""


def file_to_hr(app_id, operator):
    if operator not in ("科主任", "护士长"):
        return {"ok": False, "msg": "仅审核人（科主任 / 护士长）可上报人事处备案。"}
    app = get_application(app_id)
    if app is None:
        return {"ok": False, "msg": "申请记录不存在。"}
    _task, _terr = _task_dispatch_block(app.get("task_id"))
    if _task is None:
        return {"ok": False, "msg": _terr}
    if app["status"] != "待上报":
        return {"ok": False, "msg": "当前状态为「%s」，仅待上报记录可上报人事处备案。" % app["status"]}
    now = db.now_str()
    with db.db() as conn:
        conn.execute("UPDATE support_applications SET status='已上报人事处备案', filed_by=?, filed_at=?, updated_at=? WHERE id=?",
                     (operator, now, now, app_id))
        db.add_log(operator, "派遣支援", "上报人事处备案", target="%s · %s" % (app.get("person_name") or "", app.get("task_title") or ""),
                   old_value="待上报", new_value="已上报人事处备案",
                   detail="直接上报医院人事处备案；下一步：确认派出", conn=conn)
    return {"ok": True, "status": "已上报人事处备案"}


def dispatch_application(app_id, operator, note=""):
    if operator not in ("科主任", "护士长"):
        return {"ok": False, "msg": "仅审核人（科主任 / 护士长）可确认派出。"}
    app = get_application(app_id)
    if app is None:
        return {"ok": False, "msg": "申请记录不存在。"}
    task, _terr = _task_dispatch_block(app.get("task_id"))
    if task is None:
        return {"ok": False, "msg": _terr}
    if app["status"] != "已上报人事处备案":
        return {"ok": False, "msg": "当前状态为「%s」，须先完成上报人事处备案后方可确认派出。" % app["status"]}
    person = db.get_person(app["person_id"])
    if person is None:
        return {"ok": False, "msg": "任务或人员不存在。"}
    if person["status"] != "在岗":
        return {"ok": False, "msg": "%s 当前状态为「%s」，不能派出。" % (person["name"], person["status"])}
    return _perform_dispatch(app, task, person, operator, note or "")


def _perform_dispatch(app, task, person, operator, note=""):
    import biweek
    import performance
    today = date.today()
    dur = int(task.get("duration_months") or 6)
    end = db.add_months(today, dur)
    daily = float(task.get("daily_allowance") if task.get("daily_allowance") is not None else DEFAULT_DAILY)
    transport = float(task.get("transport_allowance") if task.get("transport_allowance") is not None else DEFAULT_TRANSPORT)
    subsidy = round((daily + transport) * 30, 2)
    now = db.now_str()
    title = task["title"]
    source = task.get("source") or ""
    location = task.get("location") or ""
    specialty = task.get("specialty") or ""
    with db.db() as conn:
        cur = conn.execute(
            "INSERT INTO support_assignments (task_id, mission_id, application_id, person_id, mission_name, location, start_date, end_date, "
            "subsidy_per_month, status, created_by, created_at, changes_summary, source, title, specialty, duration_months, "
            "daily_allowance, transport_allowance) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (task["id"], 0, app["id"] if app else 0, person["id"], title, location, today.isoformat(), end.isoformat(),
             subsidy, "执行中", operator, now, "待重算", source, person.get("title") or "", specialty, dur, daily, transport))
        assignment_id = cur.lastrowid
        conn.execute("UPDATE persons SET status='支援中' WHERE id=?", (person["id"],))
        if app:
            conn.execute("UPDATE support_applications SET status='已派出', dispatched_by=?, dispatched_at=?, updated_at=? WHERE id=?",
                         (operator, now, now, app["id"]))
        active_n = conn.execute("SELECT COUNT(*) FROM support_assignments WHERE task_id=? AND status='执行中'", (task["id"],)).fetchone()[0]
        headcount = int(task.get("headcount") or 1)
        if active_n >= headcount:
            conn.execute("UPDATE support_tasks SET status='已满员', updated_at=? WHERE id=?", (now, task["id"]))
        db.add_log(operator, "派遣支援", "确认派出",
                   target="%s → %s" % (person["name"], title),
                   old_value="在岗（参与排班）", new_value="支援中（退出排班）",
                   reason=(note or "").strip() or "完成备案后派出",
                   detail="任务：%s；来源：%s；地点：%s；期限 %d 个月（%s 至 %s）；基层工作津贴 %.0f 元/天 + 交通生活补助 %.0f 元/天；申请编号：%s" % (
                       title, source, location, dur, today.isoformat(), end.isoformat(), daily, transport,
                       ("#%d" % app["id"]) if app else "—"), conn=conn)

    # 1) 月度排班：本月及以后移除并自动重算（scheduler 写「排班自动重算」日志）
    months_res = sch.remove_person_from_active_months(person["id"], operator, reason_text="派遣支援：%s" % title)
    summary_parts = []
    for r in months_res:
        part = "%s（%s）：移除 %d 条排班（出勤 %d 个）" % (
            r["month"], "已发布" if r["status"] == "published" else "草稿", r["removed_rows"], r["removed_work"])
        if r.get("changes"):
            part += "；重算：" + "；".join(r["changes"])
        summary_parts.append(part)
    summary = " ｜ ".join(summary_parts) if summary_parts else "该人当前无进行中的排班月份"
    # v0.49：新智能排班（ss_rows）同步自动退出排班池
    try:
        import smart_schedule as _ss_mod
        _ss_mod.on_person_dispatched(person["id"], operator, title)
    except Exception:
        pass

    # 2) 双周排班：end_date>=today 的周期移除该人排班后调用排班智能体重排并写回（D3）
    bw_removed = 0
    bw_repairs_total = 0
    bw_repair_details = []
    bw_violations = []
    bw_parts = []
    today_s = today.isoformat()
    try:
        overview = biweek.list_period_overview()
    except Exception:
        overview = []
    try:
        import preplan as preplan_mod
    except Exception:
        preplan_mod = None
    for ov in overview:
        try:
            pk = ov["period_key"]
            if (ov.get("end_date") or "") < today_s:
                continue
            with db.db() as conn:
                removed = conn.execute("DELETE FROM bw_rows WHERE period_key=? AND person_id=?",
                                       (pk, person["id"])).rowcount
            if removed <= 0:
                continue
            bw_removed += removed
            bw_parts.append("%s 移除 %d 条" % (pk, removed))
            db.add_log(operator, "派遣支援", "双周排班退出排班池",
                       target="%s · %s" % (person["name"], pk),
                       old_value="含 %s 双周排班" % person["name"], new_value="已移除 %d 条" % removed,
                       detail="已从当前/未来双周排班移除 %d 条，随后由排班智能体自动重排" % removed)
            with db.db() as conn:
                rows = db.rows_to_dicts(conn.execute("SELECT * FROM bw_rows WHERE period_key=?", (pk,)).fetchall())
            n_repairs = 0
            repairs = []
            viols = []
            cond_n = 0
            if preplan_mod is not None:
                try:
                    persons_now = db.get_persons()
                    cfg_now = rules.get_config()
                    # D5：双周重排前计算本周期有效事前登记单元格，保护其「休」不被重排覆盖
                    conditioned = set()
                    try:
                        _pds = biweek.period_dates(pk)
                        if _pds:
                            conditioned = preplan_mod.exempt_cells(_pds[0], _pds[-1]) or set()
                    except Exception:
                        conditioned = set()
                    cond_n = len(conditioned)
                    rep = preplan_mod.repair_period_rows(pk, rows, persons_now, cfg_now, conditioned)
                    repairs = rep.get("repairs") or []
                    viols = rep.get("violations") or []
                    n_repairs = len(repairs)
                    with db.db() as conn:
                        for r in rows:
                            u = conn.execute(
                                "UPDATE bw_rows SET shift=?, tentative=?, group_name=? WHERE period_key=? AND person_id=? AND work_date=?",
                                (r.get("shift"), int(r.get("tentative") or 0), r.get("group_name") or "",
                                 pk, r["person_id"], r["work_date"]))
                            if u.rowcount == 0:
                                conn.execute(
                                    "INSERT OR REPLACE INTO bw_rows (period_key, person_id, work_date, shift, group_name, tentative) VALUES (?,?,?,?,?,?)",
                                    (pk, r["person_id"], r["work_date"], r.get("shift"), r.get("group_name") or "",
                                     int(r.get("tentative") or 0)))
                except Exception:
                    viols = []
            bw_repairs_total += n_repairs
            if repairs:
                bw_repair_details.extend(repairs)
            for v in viols:
                bw_violations.append({"period_key": pk, "person_name": v.get("person_name") or "",
                                      "rule": v.get("rule") or "", "message": v.get("message") or "",
                                      "date": v.get("date") or ""})
            db.add_log(operator, "派遣支援", "双周排班自动重算",
                       target="%s · %s" % (person["name"], pk),
                       old_value="已移除 %d 条" % removed, new_value="自动重排 %d 处" % n_repairs,
                       detail="移除 %d 条；自动重排 %d 处（%s）；最终校验剩余违规 %d 处（保护事前登记单元格 %d 个）" % (
                           removed, n_repairs, "；".join(repairs) if repairs else "无", len(viols), cond_n))
        except Exception:
            continue
    if bw_parts:
        summary += " ｜ 双周排班：" + "；".join(bw_parts)
        if bw_repairs_total:
            summary += "；自动重排 %d 处" % bw_repairs_total
        if bw_violations:
            summary += "；剩余违规 %d 处需人工处理" % len(bw_violations)

    # 3) 绩效联动（本月及以后，按自然天数计发津贴）
    perf_n = 0
    try:
        perf_n = performance.apply_support_status_to_records(person["id"], daily, transport, title)
    except Exception:
        perf_n = 0
    if perf_n > 0:
        db.add_log(operator, "绩效", "同步支援中绩效状态", target="%s（%d 个月）" % (person["name"], perf_n),
                   old_value="按工作量计算",
                   new_value="支援中：保留原绩效（基本绩效系数 1.000）+ 基层工作津贴 %.0f 元/天 + 交通生活补助 %.0f 元/天" % (daily, transport),
                   detail="保留原绩效（基本绩效系数 1.000）+ 基层工作津贴 %.0f 元/天 + 交通生活补助 %.0f 元/天，按当月自然天数计发" % (daily, transport))

    # 4) 考勤联动（persons.status=支援中 已使考勤显示支援中、不计缺勤）
    db.add_log(operator, "派遣支援", "考勤状态联动", target=person["name"],
               new_value="支援中（不计缺勤）", detail="人员状态置为支援中；考勤统计显示支援中、不计缺勤，无需改动考勤表")

    # 5) 学分政策联动
    try:
        ex = credit_exemption(person["id"], today.year)
        ex_months = ex.get("months", 0)
        ex_exempt = bool(ex.get("exempt"))
    except Exception:
        ex_months, ex_exempt = 0, False
    if ex_exempt:
        db.add_log(operator, "派遣支援", "学分政策联动", target=person["name"],
                   new_value="视同完成当年 25 学分",
                   detail="指令性任务当年累计满 3 个月，视同完成当年 25 学分")
    else:
        db.add_log(operator, "派遣支援", "学分政策联动", target=person["name"],
                   new_value="当前累计 %s 个月" % _fmt_months(ex_months),
                   detail="当前累计 %s 个月，派出满 3 个月后自动视同完成当年继教学分" % _fmt_months(ex_months))

    # 6) 晋升基层服务时长联动
    try:
        gm = grassroot_months(person["id"])
    except Exception:
        gm = 0.0
    db.add_log(operator, "派遣支援", "基层服务时长联动", target=person["name"],
               new_value="%s 个月" % _fmt_months(gm),
               detail="基层服务已自动累计：%s 个月（用于副高申报 12 个月要求）" % _fmt_months(gm))

    # 7) 冗余预警
    try:
        line = int(rules.get_config().get("redundancy_line", 3))
    except Exception:
        line = 3
    warnings = evaluate_and_create_warnings(line, operator)

    # 8) 回写摘要
    with db.db() as conn:
        conn.execute("UPDATE support_assignments SET changes_summary=? WHERE id=?", (summary, assignment_id))
        conn.execute("UPDATE persons SET note = CASE WHEN note LIKE '%支援中%' THEN note ELSE note || '；当前支援中' END WHERE id=?",
                     (person["id"],))
    # 9) 考勤表联动（v0.28）：支援中人员当月各日状态即时变为「无需打卡」（静默重判，不新增日志）
    try:
        import attendance as att_mod
        att_mod.rejudge_month(today.strftime("%Y-%m"), operator, log=False)
    except Exception:
        pass
    return {"ok": True, "assignment_id": assignment_id, "person": person, "months": months_res,
            "warnings": warnings, "perf_updated": perf_n, "bw_removed": bw_removed,
            "bw_repairs": bw_repairs_total, "bw_repair_details": bw_repair_details,
            "bw_violations": bw_violations, "status": "已派出",
            "task": {"title": title, "location": location, "duration": dur, "start": today_s, "end": end.isoformat(),
                     "daily_allowance": daily, "transport_allowance": transport}}


# ---------------------------------------------------------------------------
# 预警（原逻辑保留）
# ---------------------------------------------------------------------------
def evaluate_and_create_warnings(redundancy_line, operator):
    staffing = rules.compute_group_staffing(db.get_persons())
    created = []
    with db.db() as conn:
        for g in ("医疗一组", "医疗二组"):
            names = staffing.get(g, [])
            if len(names) >= redundancy_line:
                continue
            exists = conn.execute("SELECT id FROM staffing_warnings WHERE group_name=? AND status IN ('待处理','已确认')",
                                  (g,)).fetchone()
            if exists is not None:
                continue
            msg = "%s人力不足预警（仅剩 %d 人，无替班冗余）：在岗可值班医生 %s 低于冗余线 %d 人，请向医务处申请调配。" % (
                g, len(names), "、".join(names) if names else "无", redundancy_line)
            cur = conn.execute(
                "INSERT INTO staffing_warnings (group_name, remaining_count, line, message, status, created_at) VALUES (?,?,?,?,?,?)",
                (g, len(names), redundancy_line, msg, "待处理", db.now_str()))
            wid = cur.lastrowid
            db.add_log(operator, "派遣支援", "生成人力不足预警", target=g, new_value=msg,
                       detail="冗余线 %d 人，派遣后在岗可值班医生 %d 人（%s）" % (redundancy_line, len(names), "、".join(names)), conn=conn)
            created.append({"id": wid, "group_name": g, "remaining_count": len(names), "line": redundancy_line,
                            "message": msg, "names": names})
    return created


def list_warnings():
    with db.db() as conn:
        return db.rows_to_dicts(conn.execute("SELECT * FROM staffing_warnings ORDER BY id DESC").fetchall())


def handle_warning(warning_id, action, note, operator):
    """action: '确认' 或 '忽略'。均留痕并记录状态。"""
    note = (note or "").strip()
    new_status = "已确认" if action == "确认" else "已忽略"
    with db.db() as conn:
        r = conn.execute("SELECT * FROM staffing_warnings WHERE id=?", (warning_id,)).fetchone()
        if r is None:
            return {"ok": False, "msg": "预警不存在。"}
        w = dict(r)
        if w["status"] != "待处理":
            return {"ok": False, "msg": "该预警已处理（当前状态：%s）。" % w["status"]}
        now = db.now_str()
        conn.execute("UPDATE staffing_warnings SET status=?, handled_by=?, handled_at=?, note=? WHERE id=?",
                     (new_status, operator, now, note or ("确认已知悉，向医务处申请调配" if action == "确认" else "忽略该预警（演示）"), warning_id))
        db.add_log(operator, "派遣支援", "确认人力不足预警" if action == "确认" else "忽略人力不足预警",
                   target="%s（%s，仅剩 %d 人）" % (w["group_name"], w["message"], w["remaining_count"]),
                   old_value="待处理", new_value=new_status, reason=note or ("确认已知悉，向医务处申请调配" if action == "确认" else "忽略该预警（演示）"),
                   conn=conn)
    return {"ok": True, "status": new_status}


# ---------------------------------------------------------------------------
# 申请查询
# ---------------------------------------------------------------------------
def list_applications(task_id=None, status=None):
    sql = ("SELECT a.*, p.name AS person_name, p.category AS person_category, p.title AS person_title, p.group_name, "
           "t.title AS task_title, t.source AS task_source, t.location AS task_location "
           "FROM support_applications a LEFT JOIN persons p ON p.id=a.person_id "
           "LEFT JOIN support_tasks t ON t.id=a.task_id WHERE 1=1")
    args = []
    if task_id:
        sql += " AND a.task_id=?"
        args.append(task_id)
    if status:
        sql += " AND a.status=?"
        args.append(status)
    sql += " ORDER BY a.id DESC"
    with db.db() as conn:
        return db.rows_to_dicts(conn.execute(sql, args).fetchall())


def get_application(app_id):
    with db.db() as conn:
        r = conn.execute(
            "SELECT a.*, p.name AS person_name, p.category AS person_category, p.title AS person_title, p.group_name, "
            "t.title AS task_title, t.source AS task_source, t.location AS task_location "
            "FROM support_applications a LEFT JOIN persons p ON p.id=a.person_id "
            "LEFT JOIN support_tasks t ON t.id=a.task_id WHERE a.id=?", (app_id,)).fetchone()
    return dict(r) if r else None


# ---------------------------------------------------------------------------
# 旧版兼容（Phase A 过渡；新 UI 不再使用）
# ---------------------------------------------------------------------------
def list_missions():
    with db.db() as conn:
        rows = conn.execute(
            "SELECT m.*, p.name AS selected_name FROM support_missions m LEFT JOIN persons p ON p.id=m.selected_person_id ORDER BY m.id DESC").fetchall()
        return db.rows_to_dicts(rows)


def describe_params(params):
    parts = [
        "最低职称=%s" % params.get("min_title", "主治医师"),
        "要求医疗组组长经历=%s" % ("是" if params.get("require_leader", True) else "否"),
        "排除科主任=%s" % ("是" if params.get("exclude_director", True) else "否"),
        "排除支援中=%s" % ("是" if params.get("exclude_supporting", True) else "否"),
        "排除名单=[%s]" % ("、".join(params.get("exclude_names") or []) or "无"),
        "冗余线=%s" % params.get("redundancy_line", 3),
    ]
    return "；".join(parts)


def evaluate_doctor(p, params):
    reasons = []
    if p["status"] == "离职":
        reasons.append("已离职")
    if params.get("exclude_supporting", True) and p["status"] == "支援中":
        reasons.append("支援中（已排除）")
    if params.get("exclude_director", True) and p.get("is_director"):
        reasons.append("科主任（默认不纳入）")
    exclude_names = params.get("exclude_names") or []
    if p["name"] in exclude_names:
        reasons.append("在排除名单中")
    min_title = params.get("min_title") or "主治医师"
    if rules.title_rank(p["title"]) < rules.title_rank(min_title):
        reasons.append("职称不足（要求%s及以上，现为%s）" % (min_title, p["title"]))
    if params.get("require_leader", True) and not p.get("is_leader"):
        extra = "（代理负责人不计）" if p["name"] == "郑凯文" else ""
        reasons.append("无医疗组组长经历%s" % extra)
    return reasons


def _legacy_evaluate_candidates(params):
    persons = db.get_persons()
    result = []
    for p in persons:
        if p["category"] != "医生":
            continue
        reasons = evaluate_doctor(p, params)
        result.append({"person": p, "eligible": len(reasons) == 0, "reasons": reasons, "notes": []})
    return result


def dispatch_support(params, person_id, operator, source_mode="采纳系统推荐", reason=""):
    """旧版一键派遣（兼容保留）：按旧 support_missions 表写入并按新口径做联动。"""
    import performance
    reason = (reason or "").strip()
    name = (params.get("name") or "").strip()
    location = (params.get("location") or "").strip()
    try:
        duration = int(params.get("duration_months") if params.get("duration_months") not in (None, "") else 12)
    except Exception:
        return {"ok": False, "msg": "支援时长（月）必须是整数。"}
    if duration < 1 or duration > 60:
        return {"ok": False, "msg": "支援时长需在 1–60 个月之间。"}
    try:
        subsidy = float(params.get("subsidy_per_month") if params.get("subsidy_per_month") not in (None, "") else 0)
    except Exception:
        return {"ok": False, "msg": "支援补贴（元/月）必须是数字。"}
    if subsidy < 0:
        return {"ok": False, "msg": "支援补贴不能为负数（可为 0）。"}
    try:
        redundancy_line = int(params.get("redundancy_line") if params.get("redundancy_line") not in (None, "") else 3)
    except Exception:
        return {"ok": False, "msg": "冗余线必须是整数。"}
    if not name or not location:
        return {"ok": False, "msg": "请填写支援任务名称与支援地点。"}
    person = db.get_person(person_id)
    if person is None or person["category"] != "医生":
        return {"ok": False, "msg": "请选择要派遣的医生。"}
    if person["status"] != "在岗":
        return {"ok": False, "msg": "%s 当前状态为「%s」，不能派遣。" % (person["name"], person["status"])}
    start = date.today()
    end = db.add_months(start, duration)
    now = db.now_str()
    with db.db() as conn:
        cur = conn.execute(
            "INSERT INTO support_missions (name, location, duration_months, min_title, subsidy_per_month, require_leader, "
            "exclude_director, exclude_supporting, redundancy_line, exclude_names, selected_person_id, status, created_by, created_at, changes_summary) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (name, location, duration, params.get("min_title", "主治医师"), subsidy,
             1 if params.get("require_leader", True) else 0, 1 if params.get("exclude_director", True) else 0,
             1 if params.get("exclude_supporting", True) else 0, redundancy_line, "、".join(params.get("exclude_names") or []),
             person["id"], "执行中", operator, now, "待重算"))
        mission_id = cur.lastrowid
        cur2 = conn.execute(
            "INSERT INTO support_assignments (task_id, mission_id, application_id, person_id, mission_name, location, start_date, end_date, "
            "subsidy_per_month, status, created_by, created_at, changes_summary, source, title, specialty, duration_months, daily_allowance, transport_allowance) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (0, mission_id, 0, person["id"], name, location, start.isoformat(), end.isoformat(), subsidy, "执行中", operator, now,
             "待重算", "医联体协议任务", person.get("title") or "", "普外科", duration, 0, 0))
        assignment_id = cur2.lastrowid
        conn.execute("UPDATE persons SET status='支援中' WHERE id=?", (person["id"],))
        db.add_log(operator, "派遣支援", "确认派遣", target="%s → %s" % (person["name"], name),
                   old_value="在岗（参与排班）", new_value="支援中（退出排班）", reason=reason,
                   detail="任务：%s；地点：%s；时长 %d 个月（%s 至 %s）；支援补贴 %.0f 元/月；人选来源：%s；筛选口径：%s" % (
                       name, location, duration, start.isoformat(), end.isoformat(), subsidy, source_mode, describe_params(params)), conn=conn)
    months_res = sch.remove_person_from_active_months(person["id"], operator, reason_text="派遣支援：%s" % name)
    perf_n = performance.apply_support_status_to_records(person["id"], 0, 0, name)
    warnings = evaluate_and_create_warnings(redundancy_line, operator)
    return {"ok": True, "mission_id": mission_id, "assignment_id": assignment_id, "person": person,
            "months": months_res, "warnings": warnings, "perf_updated": perf_n,
            "mission": {"name": name, "location": location, "duration": duration, "subsidy": subsidy,
                        "start": start.isoformat(), "end": end.isoformat(), "redundancy_line": redundancy_line}}
