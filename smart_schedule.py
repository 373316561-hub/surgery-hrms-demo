# -*- coding: utf-8 -*-
"""v0.49 智能排班（替换版）：真实三甲医院专科排班表。
核心：固定班（半天门诊 / 按医疗组手术日 / 教学活动）不动；轮排班：一线、夜班、急诊、二线（独立行按周）；
护士 APN 三班；医助跟随医疗组；5 步流程（可用性确认 → 固定班套入 → 轮班生成 → 人工调整 → 发布确认）。
"""
import calendar
import json
from datetime import date, timedelta

import biweek
import db
import rules

# ---- 格子显示代码（格内文字 <=2 字；二线行显示姓名） ----
C_DEFAULT = "默认"
C_REST = "休息"
C_CLINIC = "门诊"
C_SURGERY = "手术"
C_TEACH = "教学"
C_FIRST = "一线"
C_NIGHT = "夜班"
C_EMERG = "急诊"
C_MORNING = "早班"
C_EVENING = "小夜"
C_BIG_NIGHT = "大夜"
C_TREATMENT = "治疗"   # v0.56 治疗班（白班性质：上午集中输液/换药/拔管等治疗性操作，不顶 APN 班）
C_FOLLOW_S = "跟台"
C_FOLLOW_C = "跟诊"
C_ASSIST_T = "助教"
C_SURGERY_FOLLOW = "跟班"   # v0.56 手术跟台仅原医助组长转岗医师马晓东；病房护士不排手术班（配台属手术室护理单元）
SURGERY_FOLLOW_GROUP = "手术跟班"
SURGERY_FOLLOW_NAMES = ("马晓东",)
C_OUT = "外出"
C_SUPPORT = "支援"
C_SECOND = "二线"

LEAVE_SHORT = {"年假": "年假", "病假": "病假", "事假": "事假", "婚假": "婚假",
               "产假/陪产假": "产假", "育儿假": "育儿", "学习假": "学习"}
WORK_DAY_CODES = {C_CLINIC, C_SURGERY, C_TEACH, C_FIRST, C_MORNING, C_EVENING, C_BIG_NIGHT, C_TREATMENT,
                  C_FOLLOW_S, C_FOLLOW_C, C_ASSIST_T, C_SURGERY_FOLLOW}
WORK_NIGHT_CODES = {C_NIGHT, C_EMERG}
NON_WORK_CODES = {"", C_DEFAULT, C_REST, C_OUT, C_SUPPORT} | set(LEAVE_SHORT.values())
WD_CN = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
APPROVERS = ("科主任", "护士长")
TOTAL_RESIDENT_NAME = "赵子豪"

# v0.56 护士排班：病房护士 5 个班种 = 早班(A)/小夜(P)/大夜(N) + 治疗班 + 备班（独立行）
# 6 日循环基础班表：A,A,P,N,R,T（连续早班→小夜→大夜→强制休息→治疗/备班候选；大夜不连续、大小夜后强制休 24h）
NURSE_BASE_CYCLE = ["A", "A", "P", "N", "R", "T"]
NURSE_CYCLE_EPOCH = date(2024, 1, 1)
# 相位偏移（经约束校验：每组每日 A/P/N 覆盖、每组每日 N2+ 在岗、李婷年假期间仍由郑丽华覆盖护理一组 N2+、
# 徐丽丽/杨柳预置演示点前后满足休息、周工时≤50h、每日治疗/备班候选充足）
NURSE_CYCLE_OFFSETS = {
    "郑丽华": 3, "李婷": 0, "王芳": 1, "杨柳": 2, "高翔": 4,
    "张倩": 0, "刘思思": 2, "陈静": 1, "赵雪": 3, "林小满": 4,
    "吴雅芳": 5,
}
# 徐丽丽（N0）基础循环不含大夜（避免单独顶岗）：A,P,R,A,R,T
NURSE_XULILI_CYCLE = ["A", "P", "R", "A", "R", "T"]
NURSE_XULILI_OFFSET = 5

# 护理 APN 周循环（v0.49 旧循环，保留供历史/兼容测试引用；v0.56 起智能排班使用上方 6 日循环）
NURSE_PATTERNS = {
    "郑丽华": ["A", "P", "A", "A", "P", "休", "休"],
    "李婷":   ["休", "休", "P", "A", "P", "N", "N"],
    "王芳":   ["N", "N", "休", "P", "A", "P", "休"],
    "杨柳":   ["P", "P", "A", "N", "N", "休", "休"],
    "徐丽丽": ["休", "A", "休", "A", "P", "休", "A"],
    "张倩":   ["A", "P", "休", "A", "N", "休", "P"],
    "刘思思": ["休", "休", "P", "P", "P", "N", "N"],
    "陈静":   ["N", "N", "休", "A", "A", "A", "休"],
    "赵雪":   ["P", "A", "N", "N", "休", "P", "休"],
    "吴雅芳": ["A", "P", "N", "休", "A", "P", "P"],
}

PRESET_YANGLIU_DAYS = [17, 18, 19]
PRESET_XULILI_DAY = 9


# ---------------------------------------------------------------------------
# 基础工具
# ---------------------------------------------------------------------------
def _is_period_key(key):
    return biweek.is_valid_period_key(str(key or "")) if key else False


def default_period():
    """默认演示双周周期（14 天，周一至周日）：下下自然月月中所在周期（当前 2027-02-08 ~ 2027-02-21）。"""
    try:
        base = db.add_months(date.today().replace(day=1), 2)
        return biweek.period_key_for(base + timedelta(days=14))
    except Exception:
        return "2027-02-08"


def default_month():
    """兼容旧函数名：v0.57 起智能排班按双周（14 天）排班，返回默认周期起始日。"""
    return default_period()


def list_period_options(n=2):
    """周期选择列表：默认周期前后各 n 个双周周期（周一为起始日）。"""
    try:
        base = db.parse_date(default_period())
    except Exception:
        base = date(2027, 2, 8)
    return sorted(((base + timedelta(days=14 * i)).isoformat() for i in range(-n, n + 1)))


def period_label(key):
    if _is_period_key(key):
        end = (db.parse_date(key) + timedelta(days=13)).isoformat()
        return "%s ~ %s（双周·14天）" % (key, end)
    return str(key or "")


def period_range(key):
    """统一周期日期范围文案：双周周期 key 返回「YYYY-MM-DD ~ YYYY-MM-DD」；自然月/其他原样返回。"""
    if _is_period_key(key):
        end = (db.parse_date(key) + timedelta(days=13)).isoformat()
        return "%s ~ %s" % (key, end)
    return str(key or "")


def period_bounds(key):
    if _is_period_key(key):
        start = db.parse_date(key)
        return start, start + timedelta(days=13)
    ds = month_dates(key)
    return ds[0], ds[-1]


def _prev_period_key(key):
    if _is_period_key(key):
        return (db.parse_date(key) - timedelta(days=14)).isoformat()
    return db.add_months(date(int(str(key)[:4]), int(str(key)[5:7]), 1), -1).strftime("%Y-%m")


def month_dates(month):
    """双周周期 key（YYYY-MM-DD，周一，14 天）返回该周期 14 天；兼容旧 YYYY-MM 返回整月。"""
    if _is_period_key(month):
        return [db.parse_date(x) for x in biweek.period_dates(month)]
    y, m = [int(x) for x in str(month).split("-")]
    nd = calendar.monthrange(y, m)[1]
    return [date(y, m, d) for d in range(1, nd + 1)]


def month_grid_dates(month):
    return [d.isoformat() for d in month_dates(month)]


def _week_start(d):
    return d - timedelta(days=d.weekday())


def _abs_week_index(d):
    # 2024-01-01 为周一
    return (d - date(2024, 1, 1)).days // 7


def _week_groups(month):
    groups = {}
    for d in month_dates(month):
        ws = _week_start(d)
        groups.setdefault(ws, []).append(d)
    return groups


def _p_by_id(persons):
    return {p["id"]: p for p in persons}


def _in_pool_persons():
    """在岗且有资格进入排班池的人员（王建国支援中自动排除）。"""
    return [p for p in db.get_persons() if p.get("status") == "在岗"]


def _all_active_doctors():
    return [p for p in db.get_persons() if p.get("status") == "在岗" and p["category"] == "医生" and not is_surgery_follow(p)]


def _is_total_resident(p):
    return p.get("category") == "医生" and p.get("name") == TOTAL_RESIDENT_NAME


def is_surgery_follow(person):
    """v0.56 手术跟台（仅原医助组长转岗医师马晓东）；病房护士不排手术班（配台属手术室护理单元）。"""
    if not person:
        return False
    if person.get("category") != "医生":
        return False
    return (person.get("group_name") or "") == SURGERY_FOLLOW_GROUP or person.get("name") in SURGERY_FOLLOW_NAMES


def surgery_follow_team(persons=None, active_only=True):
    """手术跟台团队（默认在岗；v0.56 仅医生线）：按工号。"""
    persons = persons if persons is not None else db.get_persons()
    team = [p for p in persons if is_surgery_follow(p) and (not active_only or p.get("status") == "在岗")]
    return sorted(team, key=lambda p: p["id"])


# ---------------------------------------------------------------------------
# 固定班设置（门诊半天 / 手术日按组 / 教学）
# ---------------------------------------------------------------------------
def list_clinics(active_only=True):
    sql = ("SELECT c.*, p.name AS person_name, p.category, p.title, p.group_name, p.status "
           "FROM ss_fixed_clinics c JOIN persons p ON p.id=c.person_id WHERE 1=1")
    if active_only:
        sql += " AND c.active=1"
    sql += " ORDER BY c.weekday, CASE c.half_day WHEN '上午' THEN 0 ELSE 1 END, c.id"
    with db.db() as conn:
        rows = db.rows_to_dicts(conn.execute(sql).fetchall())
    for r in rows:
        r["weekday_label"] = WD_CN[int(r["weekday"])]
    return rows


def add_clinic(person_id, weekday, half_day, operator):
    if operator not in APPROVERS:
        return {"ok": False, "msg": "仅审核人（科主任 / 护士长）可维护固定门诊。"}
    try:
        weekday = int(weekday)
    except Exception:
        return {"ok": False, "msg": "星期无效。"}
    if weekday < 0 or weekday > 6:
        return {"ok": False, "msg": "星期须在 0–6。"}
    if half_day not in ("上午", "下午", "全天"):
        return {"ok": False, "msg": "门诊时段须为：上午 / 下午 / 全天。"}
    p = db.get_person(person_id)
    if p is None or p.get("category") != "医生" or p.get("status") != "在岗":
        return {"ok": False, "msg": "请选择在岗医生。"}
    halves = ["上午", "下午"] if half_day == "全天" else [half_day]
    now = db.now_str()
    with db.db() as conn:
        for hd in halves:
            exist = conn.execute("SELECT id, active FROM ss_fixed_clinics WHERE person_id=? AND weekday=? AND half_day=?",
                                 (person_id, weekday, hd)).fetchone()
            if exist is not None:
                conn.execute("UPDATE ss_fixed_clinics SET active=1, updated_by=?, updated_at=? WHERE id=?",
                             (operator, now, exist["id"]))
            else:
                conn.execute("INSERT INTO ss_fixed_clinics (person_id, weekday, half_day, active, updated_by, created_at, updated_at) VALUES (?,?,?,?,?,?,?)",
                             (person_id, weekday, hd, 1, operator, now, now))
        db.add_log(operator, "排班", "调整固定门诊", target="固定门诊",
                   new_value="%s %s %s" % (p["name"], WD_CN[weekday], half_day),
                   detail="排班设置页维护固定门诊（半天粒度）", conn=conn)
    return {"ok": True}


def delete_clinic(clinic_id, operator):
    if operator not in APPROVERS:
        return {"ok": False, "msg": "仅审核人可删除固定门诊。"}
    with db.db() as conn:
        r = conn.execute("SELECT * FROM ss_fixed_clinics WHERE id=?", (clinic_id,)).fetchone()
        if r is None:
            return {"ok": False, "msg": "固定门诊记录不存在。"}
        p = db.get_person(r["person_id"])
        conn.execute("UPDATE ss_fixed_clinics SET active=0, updated_by=?, updated_at=? WHERE id=?",
                     (operator, db.now_str(), clinic_id))
        db.add_log(operator, "排班", "调整固定门诊", target="固定门诊",
                   old_value="%s %s %s" % ((p or {}).get("name") or "", WD_CN[int(r["weekday"])], r["half_day"]),
                   new_value="已停用", detail="排班设置页删除固定门诊", conn=conn)
    return {"ok": True}


def list_surgeries(active_only=True):
    sql = "SELECT * FROM ss_fixed_surgery" + (" WHERE active=1" if active_only else "") + " ORDER BY group_name, weekday"
    with db.db() as conn:
        rows = db.rows_to_dicts(conn.execute(sql).fetchall())
    for r in rows:
        r["weekday_label"] = WD_CN[int(r["weekday"])]
    return rows


def add_surgery(group_name, weekday, operator):
    if operator not in APPROVERS:
        return {"ok": False, "msg": "仅审核人可维护手术日。"}
    if group_name not in ("医疗一组", "医疗二组"):
        return {"ok": False, "msg": "请选择医疗组（医疗一组 / 医疗二组）。"}
    try:
        weekday = int(weekday)
    except Exception:
        return {"ok": False, "msg": "星期无效。"}
    if weekday < 0 or weekday > 6:
        return {"ok": False, "msg": "星期须在 0–6。"}
    now = db.now_str()
    with db.db() as conn:
        exist = conn.execute("SELECT id FROM ss_fixed_surgery WHERE group_name=? AND weekday=?", (group_name, weekday)).fetchone()
        if exist is not None:
            conn.execute("UPDATE ss_fixed_surgery SET active=1, updated_by=?, updated_at=? WHERE id=?",
                         (operator, now, exist["id"]))
        else:
            conn.execute("INSERT INTO ss_fixed_surgery (group_name, weekday, active, updated_by, created_at, updated_at) VALUES (?,?,?,?,?,?)",
                         (group_name, weekday, 1, operator, now, now))
        db.add_log(operator, "排班", "调整手术日模板", target="手术日",
                   new_value="%s %s" % (group_name, WD_CN[weekday]), detail="排班设置页维护医疗组手术日", conn=conn)
    return {"ok": True}


def delete_surgery(surgery_id, operator):
    if operator not in APPROVERS:
        return {"ok": False, "msg": "仅审核人可删除手术日。"}
    with db.db() as conn:
        r = conn.execute("SELECT * FROM ss_fixed_surgery WHERE id=?", (surgery_id,)).fetchone()
        if r is None:
            return {"ok": False, "msg": "手术日模板不存在。"}
        conn.execute("UPDATE ss_fixed_surgery SET active=0, updated_by=?, updated_at=? WHERE id=?",
                     (operator, db.now_str(), surgery_id))
        db.add_log(operator, "排班", "调整手术日模板", target="手术日",
                   old_value="%s %s" % (r["group_name"], WD_CN[int(r["weekday"])]), new_value="已停用",
                   detail="排班设置页删除手术日模板", conn=conn)
    return {"ok": True}


def list_teaching_activities():
    with db.db() as conn:
        rows = db.rows_to_dicts(conn.execute("SELECT * FROM teaching_activities WHERE active=1 ORDER BY weekday, id").fetchall())
    return rows


def add_teaching_activity(data, operator):
    if operator not in APPROVERS:
        return {"ok": False, "msg": "仅审核人可维护教学活动。"}
    data = data or {}
    name = (data.get("name") or "").strip()
    if not name:
        return {"ok": False, "msg": "请填写教学活动名称。"}
    try:
        wd = int(data.get("weekday"))
        hours = float(data.get("hours") if data.get("hours") not in (None, "") else 1.0)
    except Exception:
        return {"ok": False, "msg": "星期或课时无效。"}
    if wd < 0 or wd > 6 or hours <= 0 or hours > 8:
        return {"ok": False, "msg": "星期须在 0–6，课时须在 0–8。"}
    half = data.get("half_day") or "下午"
    if half not in ("上午", "下午", "全天"):
        return {"ok": False, "msg": "时段须为：上午 / 下午 / 全天。"}
    now = db.now_str()
    with db.db() as conn:
        dup = conn.execute("SELECT id FROM teaching_activities WHERE active=1 AND name=? AND weekday=? AND half_day=?",
                           (name, wd, half)).fetchone()
        if dup is not None:
            return {"ok": False, "msg": "相同教学活动模板已存在。"}
        conn.execute(
            "INSERT INTO teaching_activities (name, weekday, half_day, time_label, host_name, participants, hours, note, active, updated_by, created_at, updated_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (name, wd, half, (data.get("time_label") or "").strip(), (data.get("host_name") or "").strip(),
             (data.get("participants") or "").strip(), hours, (data.get("note") or "").strip(), 1, operator, now, now))
        db.add_log(operator, "排班", "调整教学活动模板", target="教学活动模板",
                   new_value="%s %s %s" % (name, WD_CN[wd], half), detail="排班设置页维护教学活动", conn=conn)
    return {"ok": True}


def delete_teaching_activity(activity_id, operator):
    if operator not in APPROVERS:
        return {"ok": False, "msg": "仅审核人可删除教学活动。"}
    with db.db() as conn:
        r = conn.execute("SELECT * FROM teaching_activities WHERE id=?", (activity_id,)).fetchone()
        if r is None:
            return {"ok": False, "msg": "教学活动模板不存在。"}
        conn.execute("UPDATE teaching_activities SET active=0, updated_by=?, updated_at=? WHERE id=?",
                     (operator, db.now_str(), activity_id))
        db.add_log(operator, "排班", "调整教学活动模板", target="教学活动模板",
                   old_value="%s %s %s" % (r["name"], WD_CN[int(r["weekday"])], r["half_day"]), new_value="已停用",
                   detail="排班设置页删除教学活动", conn=conn)
    return {"ok": True}


# ---------------------------------------------------------------------------
# 可用性（读取请休假已批准假期 / 公务外出 / 支援状态）
# ---------------------------------------------------------------------------
def availability_entries(month):
    dates = month_dates(month)
    if not dates:
        return []
    ms, me = dates[0].isoformat(), dates[-1].isoformat()
    entries = []
    with db.db() as conn:
        leaves = db.rows_to_dicts(conn.execute(
            "SELECT l.*, p.name AS person_name, p.category, p.group_name FROM leave_requests l "
            "JOIN persons p ON p.id=l.person_id WHERE l.status='已批准' AND l.start_date<=? AND l.end_date>=? ORDER BY l.start_date, l.id",
            (me, ms)).fetchall())
        outings = db.rows_to_dicts(conn.execute(
            "SELECT o.*, p.name AS person_name, p.category, p.group_name FROM business_outings o "
            "JOIN persons p ON p.id=o.person_id WHERE o.status='有效' AND o.start_date<=? AND o.end_date>=? ORDER BY o.start_date, o.id",
            (me, ms)).fetchall())
        preplans = db.rows_to_dicts(conn.execute(
            "SELECT c.*, p.name AS person_name_live, p.category, p.group_name FROM preplan_conditions c "
            "LEFT JOIN persons p ON p.id=c.person_id WHERE c.status='有效' AND c.start_date<=? AND c.end_date>=? ORDER BY c.start_date, c.id",
            (me, ms)).fetchall())
        persons_all = db.rows_to_dicts(conn.execute("SELECT * FROM persons ORDER BY id").fetchall())
    for lv in leaves:
        try:
            sd = max(db.parse_date(lv["start_date"]), dates[0])
            ed = min(db.parse_date(lv["end_date"]), dates[-1])
        except Exception:
            continue
        if ed < sd:
            continue
        ov = [(sd + timedelta(days=i)).isoformat() for i in range((ed - sd).days + 1)]
        entries.append({
            "person_id": lv["person_id"], "person_name": lv.get("person_name") or "",
            "category": lv.get("category") or "", "group_name": lv.get("group_name") or "",
            "source": "已批准休假（请休假模块）", "reason": lv.get("leave_type") or "",
            "label": LEAVE_SHORT.get(lv.get("leave_type") or "", "休假"),
            "start_date": sd.isoformat(), "end_date": ed.isoformat(), "overlap_dates": ov,
            "days": len(ov), "note": lv.get("reason") or "",
        })
    for o in outings:
        try:
            sd = max(db.parse_date(o["start_date"]), dates[0])
            ed = min(db.parse_date(o["end_date"]), dates[-1])
        except Exception:
            continue
        if ed < sd:
            continue
        ov = [(sd + timedelta(days=i)).isoformat() for i in range((ed - sd).days + 1)]
        entries.append({
            "person_id": o["person_id"], "person_name": o.get("person_name") or "",
            "category": o.get("category") or "", "group_name": o.get("group_name") or "",
            "source": "公务外出登记", "reason": o.get("outing_type") or o.get("kind") or "公务外出",
            "label": C_OUT, "start_date": sd.isoformat(), "end_date": ed.isoformat(),
            "overlap_dates": ov, "days": len(ov), "note": o.get("detail") or "",
        })
    for c in preplans:
        try:
            sd = max(db.parse_date(c["start_date"]), dates[0])
            ed = min(db.parse_date(c["end_date"]), dates[-1])
        except Exception:
            continue
        if ed < sd:
            continue
        ov = [(sd + timedelta(days=i)).isoformat() for i in range((ed - sd).days + 1)]
        rt = c.get("reason_type") or "其他不可排班事项"
        label = {"休假": "休假", "外出开会": C_OUT, "外出学习": C_OUT, "支教": "支教"}.get(rt, "登记")
        entries.append({
            "person_id": c["person_id"], "person_name": c.get("person_name_live") or c.get("person_name") or "",
            "category": c.get("category") or "", "group_name": c.get("group_name") or "",
            "source": "排班前登记", "reason": rt, "label": label,
            "start_date": sd.isoformat(), "end_date": ed.isoformat(), "overlap_dates": ov,
            "days": len(ov), "note": c.get("detail") or "",
        })
    for p in persons_all:
        if p.get("status") == "在岗":
            continue
        label = C_SUPPORT if p.get("status") == "支援中" else "离岗"
        entries.append({
            "person_id": p["id"], "person_name": p["name"], "category": p.get("category") or "",
            "group_name": p.get("group_name") or "", "source": "人员状态（派遣支援模块）",
            "reason": p.get("status") or "", "label": label,
            "start_date": ms, "end_date": me, "overlap_dates": [d.isoformat() for d in dates],
            "days": len(dates), "note": p.get("note") or "",
        })
    entries.sort(key=lambda x: (x.get("start_date") or "", x.get("person_id") or 0))
    return entries


def availability_map(month):
    """(person_id, date) -> availability entry；优先级：休假 > 外出 > 支援/离岗。"""
    amap = {}
    prio = {"已批准休假（请休假模块）": 5, "排班前登记": 4, "公务外出登记": 3, "人员状态（派遣支援模块）": 1}
    for e in availability_entries(month):
        for ds in e.get("overlap_dates") or []:
            k = (e["person_id"], ds)
            if k not in amap or prio.get(e["source"], 0) > prio.get(amap[k].get("source"), 0):
                amap[k] = e
    return amap


def _unavailable_label(entry):
    return entry.get("label") or "休假"


# ---------------------------------------------------------------------------
# 流状态 / 排班行读写 / 同步
# ---------------------------------------------------------------------------
def get_flow_state(month):
    with db.db() as conn:
        r = conn.execute("SELECT * FROM month_flow_state WHERE month=?", (month,)).fetchone()
    if r is not None:
        return dict(r)
    return {"month": month, "step": 1, "availability_confirmed": 0, "fixed_applied": 0, "duty_generated": 0,
            "availability_confirmed_by": "", "availability_confirmed_at": "", "fixed_by": "", "fixed_at": "",
            "duty_by": "", "duty_at": "", "updated_at": ""}


def _set_flow(month, **fields):
    cur = get_flow_state(month)
    cur.update(fields)
    cur["month"] = month
    cur["updated_at"] = db.now_str()
    cols = ["month", "step", "availability_confirmed", "fixed_applied", "duty_generated",
            "availability_confirmed_by", "availability_confirmed_at", "fixed_by", "fixed_at",
            "duty_by", "duty_at", "updated_at"]
    with db.db() as conn:
        conn.execute("INSERT OR REPLACE INTO month_flow_state (%s) VALUES (%s)" % (",".join(cols), ",".join(["?"] * len(cols))),
                     [cur.get(c) for c in cols])
    return cur


def get_schedule_status(month):
    with db.db() as conn:
        r = conn.execute("SELECT status FROM schedules_months WHERE month=?", (month,)).fetchone()
    return (r["status"] if r else None)


def _load_cells(month):
    with db.db() as conn:
        rows = db.rows_to_dicts(conn.execute("SELECT * FROM ss_rows WHERE month=?", (month,)).fetchall())
    cells = {}
    for r in rows:
        cells[(r["person_id"], r["work_date"])] = {
            "am": r.get("am_code") or "", "pm": r.get("pm_code") or "",
            "night": r.get("night_code") or "", "main": r.get("main_shift") or "",
            "group_name": r.get("group_name") or "", "month": month,
        }
    return cells


# v0.52 二线值班口径：副主任医师及以上在岗医生，按周连续值班（周一至周日同一人），24 小时值班/听班
SECOND_LINE_MIN_RANK = 3


def second_line_eligible(person):
    """二线值班资格：在岗医生且职称为副主任医师及以上（主任医师亦可）。"""
    if not person:
        return False
    return (person.get("category") == "医生" and person.get("status") == "在岗"
            and rules.title_rank(person.get("title") or "") >= SECOND_LINE_MIN_RANK)


def second_line_people(persons=None):
    """具备二线资格的医生：副主任医师优先、主任医师其次，同职称按工号排序。"""
    persons = persons if persons is not None else _in_pool_persons()
    eligible = [p for p in persons if second_line_eligible(p)]
    return sorted(eligible, key=lambda p: (abs(rules.title_rank(p.get("title") or "") - SECOND_LINE_MIN_RANK), p["id"]))


def _solve_second_line_weeks(week_starts, weeks, sl_people, last_week, interval, avail):
    """回溯求解按周二线：同一人连续值一周（周一至周日），本周有不可用日期者排除，同人间隔≥interval 周。"""
    if not week_starts or not sl_people:
        return None
    last = dict(last_week)
    picks = []
    n = len(week_starts)

    def rec(i):
        if i == n:
            return True
        ws = week_starts[i]
        week_ds = {d.isoformat() for d in weeks[ws]}
        start = _abs_week_index(ws) % len(sl_people)
        ordered = sl_people[start:] + sl_people[:start]
        for p in ordered:
            if any((p["id"], ds) in avail for ds in week_ds):
                continue
            lw = last.get(p["id"])
            if lw is not None and ((ws - lw).days // 7) < interval:
                continue
            prev = last.get(p["id"])
            last[p["id"]] = ws
            picks.append(p)
            if rec(i + 1):
                return True
            picks.pop()
            if prev is None:
                last.pop(p["id"], None)
            else:
                last[p["id"]] = prev
        return False

    return picks if rec(0) else None


# v0.56 护理备班：每日 1 人（可调），在家待命、突发呼叫返岗；独立行展示、不占个人行（与医师二线同构）
NURSE_BACKUP_LABEL = "备班"
NURSE_LEVEL_RANK = {"N4": 4, "N3": 3, "N2": 2, "N1": 1, "N0": 0}


def nurse_backup_people(persons=None):
    """具备护理备班资格的护士：在岗护士，能级高者优先，同能级按工号。"""
    persons = persons if persons is not None else _in_pool_persons()
    eligible = [p for p in persons if p.get("category") == "护士" and p.get("status") == "在岗"]
    return sorted(eligible, key=lambda p: (-NURSE_LEVEL_RANK.get(p.get("nurse_level") or "", 0), p["id"]))


def _assign_nurse_backup_weeks(week_starts, weeks, people, avail, prev_last_id=None):
    """护理备班按周轮值：每周 1 名护士连续一周（周一至周日），避开当周不可用者，按能级顺序轮转且尽量不连周。"""
    if not week_starts or not people:
        return []
    ids = [p["id"] for p in people]
    n = len(people)
    if prev_last_id in ids:
        cursor = (ids.index(prev_last_id) + 1) % n
    else:
        cursor = _abs_week_index(week_starts[0]) % n
    picks = []
    last = None
    for ws in week_starts:
        week_ds = {d.isoformat() for d in weeks[ws]}
        pick = None
        pick_i = None
        for step in range(n):
            idx = (cursor + step) % n
            p = people[idx]
            if p["id"] == last:
                continue
            if any((p["id"], ds) in avail for ds in week_ds):
                continue
            pick = p
            pick_i = idx
            break
        if pick is None:
            pool = [p for p in people if not any((p["id"], ds) in avail for ds in week_ds)] or people
            pick = min(pool, key=lambda p: (p["id"] == last, people.index(p)))
            pick_i = people.index(pick)
        picks.append(pick)
        last = pick["id"]
        cursor = (pick_i + 1) % n
    return picks


def _load_nurse_backup(month):
    """v0.56 每日备班（ss_nurse_backup_daily）：返回 {work_date: [row, ...]}（按 slot_index 排序）。"""
    with db.db() as conn:
        rows = db.rows_to_dicts(conn.execute(
            "SELECT * FROM ss_nurse_backup_daily WHERE month=? ORDER BY work_date, slot_index", (month,)).fetchall())
    out = {}
    for r in rows:
        out.setdefault(r["work_date"], []).append(r)
    return out


def _load_second_line(month):
    with db.db() as conn:
        rows = db.rows_to_dicts(conn.execute("SELECT * FROM ss_second_line WHERE month=? ORDER BY week_start", (month,)).fetchall())
    return {r["week_start"]: r for r in rows}


def second_line_for_date(month, ds):
    d = db.parse_date(ds)
    ws = _week_start(d).isoformat()
    with db.db() as conn:
        r = conn.execute("SELECT s.*, p.name AS person_name, p.title FROM ss_second_line s JOIN persons p ON p.id=s.person_id WHERE s.month=? AND s.week_start=?",
                         (month, ws)).fetchone()
    return dict(r) if r else None


def _main_shift_for(p, cell, avail_entry):
    if avail_entry is not None:
        return "休"
    am = (cell or {}).get("am") or ""
    pm = (cell or {}).get("pm") or ""
    night = (cell or {}).get("night") or ""
    cat = p.get("category")
    if is_surgery_follow(p):
        return C_SURGERY_FOLLOW if C_SURGERY_FOLLOW in (am, pm) else "休"
    if cat == "医生":
        if _is_total_resident(p):
            if am == C_FIRST or pm == C_FIRST:
                return C_FIRST
            if night == C_NIGHT:
                return C_NIGHT
            if night == C_EMERG:
                return C_EMERG
            return "休"
        day = [x for x in (am, pm) if x and x not in (C_DEFAULT, C_REST)]
        if C_SURGERY in day and C_CLINIC in day:
            return rules.CONFLICT_SHIFT
        if C_CLINIC in day:
            return "门诊日"
        if C_SURGERY in day:
            return "手术日"
        if C_TEACH in day:
            return "教学"
        if C_FIRST in day:
            return C_FIRST
        if night == C_EMERG:
            return C_EMERG
        if night == C_NIGHT:
            return C_NIGHT
        return "休"
    if cat == "护士":
        vals = {am, pm}
        if C_BIG_NIGHT in vals:
            return "N"
        if C_EVENING in vals:
            return "P"
        if C_TREATMENT in vals:
            return C_TREATMENT
        if C_MORNING in vals:
            return "A"
        return "休"
    vals = {am, pm}
    if C_FOLLOW_S in vals:
        return C_FOLLOW_S
    if C_FOLLOW_C in vals:
        return C_FOLLOW_C
    if C_ASSIST_T in vals:
        return C_ASSIST_T
    return "休"


def _sync_schedule_rows(month, cells, operator="", create_draft=True, conn=None):
    if conn is None:
        with db.db() as _c:
            return _sync_schedule_rows(month, cells, operator=operator, create_draft=create_draft, conn=_c)
    persons = db.get_persons()
    p_by_id = _p_by_id(persons)
    amap = availability_map(month)
    dates = month_grid_dates(month)
    now = db.now_str()
    st = conn.execute("SELECT status FROM schedules_months WHERE month=?", (month,)).fetchone()
    if create_draft and (st is None or st["status"] != "published"):
        if st is None:
            conn.execute("INSERT INTO schedules_months (month, status, created_at, created_by) VALUES (?,?,?,?)",
                         (month, "draft", now, operator or "系统"))
        else:
            conn.execute("UPDATE schedules_months SET status='draft' WHERE month=?", (month,))
    conn.execute("DELETE FROM schedule_rows WHERE month=?", (month,))
    for p in persons:
        if p.get("status") != "在岗":
            continue
        for ds in dates:
            key = (p["id"], ds)
            cell = cells.get(key) or {"am": C_DEFAULT if db.parse_date(ds).weekday() < 5 else C_REST, "pm": C_DEFAULT if db.parse_date(ds).weekday() < 5 else C_REST, "night": ""}
            main = _main_shift_for(p, cell, amap.get(key))
            group = cell.get("group_name") or p.get("group_name") or ""
            conn.execute(
                "INSERT OR REPLACE INTO schedule_rows (month, person_id, work_date, shift, group_name) VALUES (?,?,?,?,?)",
                (month, p["id"], ds, main, group))


def _save_cells(month, cells, operator="", conn=None):
    if conn is None:
        with db.db() as _c:
            return _save_cells(month, cells, operator=operator, conn=_c)
    now = db.now_str()
    persons = _p_by_id(db.get_persons())
    amap = availability_map(month)
    conn.execute("DELETE FROM ss_rows WHERE month=?", (month,))
    for (pid, ds), c in cells.items():
        p = persons.get(pid) or {}
        main = _main_shift_for(p, c, amap.get((pid, ds)))
        group = c.get("group_name") or p.get("group_name") or ""
        conn.execute(
            "INSERT INTO ss_rows (month, person_id, work_date, am_code, pm_code, night_code, main_shift, group_name, updated_by, updated_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?)",
            (month, pid, ds, c.get("am") or "", c.get("pm") or "", c.get("night") or "",
             main, group, operator, now))


# ---------------------------------------------------------------------------
# 规则配置（直接用 rules 模块，新增 3 项 key 在 rules.DEFAULT_RULES）
# ---------------------------------------------------------------------------
def get_config():
    return rules.get_config()


def update_config(values, operator):
    if operator not in APPROVERS:
        return {"ok": False, "msg": "规则配置由审核人（科主任 / 护士长）调整。", "changes": []}
    changes = rules.update_config(values, operator)
    return {"ok": True, "changes": changes}


# ---------------------------------------------------------------------------
# 第 1 步：可用性确认
# ---------------------------------------------------------------------------
def confirm_availability(month, operator):
    entries = availability_entries(month)
    now = db.now_str()
    cur = get_flow_state(month)
    _set_flow(month, availability_confirmed=1, step=max(int(cur.get("step") or 1), 2),
              availability_confirmed_by=operator, availability_confirmed_at=now)
    db.add_log(operator, "排班", "确认人员可用性（智能排班）", target="%s 智能排班" % month,
               new_value="不可排班 %d 条（%d 人）" % (len(entries), len(set(e["person_id"] for e in entries))),
               detail="；".join("%s %s（%s，%s）" % (e["person_name"], e["label"], e["source"], e["start_date"] + "~" + e["end_date"]) for e in entries[:10]))
    return {"ok": True, "count": len(entries), "entries": entries}


# ---------------------------------------------------------------------------
# 固定班解析
# ---------------------------------------------------------------------------
def _chief_resident_flags(d, cfg):
    try:
        R = int(cfg.get("chief_resident_rest_weekday", 5)) % 7
    except Exception:
        R = 5
    try:
        N = int(cfg.get("chief_resident_days", 5))
    except Exception:
        N = 5
    N = max(1, min(7, N))
    wd = d.weekday()
    off = (R - wd) % 7
    if off == 0:
        return False, False, True   # 休息日
    active = 1 <= off <= N          # 一线（连续在院段的日间）
    night = 2 <= off <= N + 1       # 夜班（前一晚开始，覆盖连续在院段夜间）
    return active, night, False


def _prepare_fixed(month, persons=None, cfg=None):
    """生成固定班层（门诊半天 / 手术日 / 教学 / 总住院固定段）。返回 cells / summary / notices / fixed_conflict。"""
    persons = persons or db.get_persons()
    cfg = cfg or get_config()
    dates = month_dates(month)
    avail = availability_map(month)
    clinics = list_clinics(active_only=True)
    surgeries = list_surgeries(active_only=True)
    teachings = list_teaching_activities()
    clinic_keys = {}
    for c in clinics:
        clinic_keys.setdefault((c["person_id"], int(c["weekday"])), set()).add(c["half_day"])
    surgery_keys = set((s["group_name"], int(s["weekday"])) for s in surgeries)
    cells = {}
    p_by_id = _p_by_id(persons)
    for p in persons:
        if p.get("status") != "在岗":
            continue
        cat = p["category"]
        pid = p["id"]
        for d in dates:
            ds = d.isoformat()
            wd = d.weekday()
            if cat == "医生":
                if _is_total_resident(p):
                    active, night, rest = _chief_resident_flags(d, cfg)
                    if rest:
                        am = pm = C_REST
                    elif active:
                        am = pm = C_FIRST
                    else:
                        am = pm = C_REST if wd >= 5 else C_DEFAULT
                    cells[(pid, ds)] = {"am": am, "pm": pm, "night": C_NIGHT if night else "", "group_name": p.get("group_name") or ""}
                    continue
                am = C_DEFAULT if wd < 5 else C_REST
                pm = am
                night = ""
                ck = clinic_keys.get((pid, wd), set())
                has_am_c = "上午" in ck or "全天" in ck
                has_pm_c = "下午" in ck or "全天" in ck
                if has_am_c:
                    am = C_CLINIC
                if has_pm_c:
                    pm = C_CLINIC
                has_surg = (p.get("group_name") or "", wd) in surgery_keys
                if has_surg:
                    if p.get("name") == "郑凯文":
                        # 预设演示冲突③：副主任医师手术日与固定门诊冲突，保留冲突并标红
                        if has_am_c and has_pm_c:
                            am = pm = C_CLINIC
                        elif has_am_c:
                            am = C_CLINIC
                            pm = C_SURGERY
                        elif has_pm_c:
                            am = C_SURGERY
                            pm = C_CLINIC
                        else:
                            am = pm = C_SURGERY
                    else:
                        # 其他医生：半天门诊优先，当日不再排手术，避免额外冲突
                        if not (has_am_c or has_pm_c):
                            am = pm = C_SURGERY
                # 教学活动（先处理后与门诊/手术互斥提示）
                cells[(pid, ds)] = {"am": am, "pm": pm, "night": night, "group_name": p.get("group_name") or ""}
            else:
                am = C_DEFAULT if wd < 5 else C_REST
                cells[(pid, ds)] = {"am": am, "pm": am, "night": "", "group_name": p.get("group_name") or ""}

    # ---- 教学活动套入 ----
    notices = []
    # 先按模板计算并套入每个活动
    for act in teachings:
        try:
            wd = int(act.get("weekday") or 0)
        except Exception:
            continue
        half_raw = act.get("half_day") or "下午"
        halves = ["am", "pm"] if half_raw == "全天" else (["am"] if half_raw == "上午" else ["pm"])
        host = (act.get("host_name") or "").strip()
        participants = (act.get("participants") or "").strip()
        act_name = act.get("name") or "教学"
        # 主持/主讲
        if host and host not in ("轮流主讲", "轮流"):
            host_names = [x.strip() for x in host.replace("，", "、").replace(",", "、").split("、") if x.strip()]
            for hn in host_names:
                hp = next((x for x in persons if x["name"] == hn and x.get("status") == "在岗" and x["category"] == "医生"), None)
                if hp is None:
                    continue
                for d in dates:
                    if d.weekday() != wd:
                        continue
                    ds = d.isoformat()
                    if (hp["id"], ds) in avail:
                        continue
                    c = cells.get((hp["id"], ds))
                    if c is None:
                        continue
                    for h in halves:
                        c[h] = C_TEACH
        elif host in ("轮流主讲", "轮流") or host == "":
            # 周五晨会小讲课：在可主讲主治及以上中按周轮换（避开当日手术的医疗一组）
            pool = [x for x in persons if x.get("status") == "在岗" and x["category"] == "医生"
                    and x["name"] in ("陈志远", "刘慧敏", "宋佳音")]
            for d in dates:
                if d.weekday() != wd:
                    continue
                ds = d.isoformat()
                cand = []
                for x in pool:
                    if (x["id"], ds) in avail:
                        continue
                    c = cells.get((x["id"], ds))
                    if c is None:
                        continue
                    if any(c.get(h) == C_SURGERY for h in halves):
                        continue
                    cand.append(x)
                if not cand:
                    continue
                pick = cand[_abs_week_index(d) % len(cand)]
                c = cells[(pick["id"], ds)]
                for h in halves:
                    c[h] = C_TEACH
        # 参加人员：全体住院医（总住院固定段除外）
        if "全体住院医" in participants or "住院医" in participants:
            for d in dates:
                if d.weekday() != wd:
                    continue
                ds = d.isoformat()
                for p in persons:
                    if p.get("category") != "医生" or p.get("status") != "在岗":
                        continue
                    if p.get("title") != "住院医师" or _is_total_resident(p):
                        continue
                    if (p["id"], ds) in avail:
                        continue
                    c = cells.get((p["id"], ds))
                    if c is None:
                        continue
                    for h in halves:
                        if c.get(h) in (C_CLINIC, C_SURGERY):
                            # 互斥冲突：记录提示，不覆盖固定班（但教学查房仍为全体住院医要求）
                            notices.append({
                                "type": "teaching_mutex", "activity": act_name,
                                "person_id": p["id"], "person_name": p["name"], "group_name": p.get("group_name") or "",
                                "date": ds, "message": "%s %s %s 与「%s」互斥（手术日/门诊冲突）" % (rules.fmt_md(ds), p["name"], c.get(h), act_name),
                            })
                        else:
                            c[h] = C_TEACH

    # 教学查房（周三下午）与手术日互斥提示：有下午教学活动的组自动提示冲突
    for act in teachings:
        try:
            wd = int(act.get("weekday") or 0)
        except Exception:
            continue
        half_raw = act.get("half_day") or "下午"
        if half_raw not in ("下午", "全天"):
            continue
        act_dates = [d for d in dates if d.weekday() == wd]
        if not act_dates:
            continue
        for grp in ("医疗一组", "医疗二组"):
            if (grp, wd) not in surgery_keys:
                continue
            grp_has_surg = False
            for d in act_dates:
                for p in persons:
                    if p.get("category") == "医生" and p.get("status") == "在岗" and (p.get("group_name") or "") == grp:
                        c = cells.get((p["id"], d.isoformat()), {})
                        if c.get("am") == C_SURGERY or c.get("pm") == C_SURGERY:
                            grp_has_surg = True
                            break
                if grp_has_surg:
                    break
            if grp_has_surg:
                notices.append({
                    "type": "teaching_mutex", "activity": act.get("name") or "教学",
                    "person_id": None, "person_name": grp, "group_name": grp,
                    "dates": [d.isoformat() for d in act_dates],
                    "message": "%s %s 下午有手术安排，与「%s」互斥：系统已自动提示冲突，请人工确认（总住院固定一线不排教学）" % (
                        rules.fmt_range([d.isoformat() for d in act_dates]), grp, act.get("name") or "教学"),
                })
    fixed_summary = {
        "clinics": [{"person_name": c["person_name"], "weekday": int(c["weekday"]), "weekday_label": WD_CN[int(c["weekday"])],
                     "half_day": c["half_day"], "group_name": c.get("group_name") or ""} for c in clinics],
        "surgeries": [{"group_name": s["group_name"], "weekday": int(s["weekday"]), "weekday_label": WD_CN[int(s["weekday"])]} for s in surgeries],
        "teachings": [{"name": t.get("name") or "", "weekday": int(t.get("weekday") or 0), "weekday_label": WD_CN[int(t.get("weekday") or 0)],
                       "half_day": t.get("half_day") or "", "time_label": t.get("time_label") or "",
                       "host_name": t.get("host_name") or "", "participants": t.get("participants") or ""} for t in teachings],
    }
    return {"cells": cells, "fixed_summary": fixed_summary, "notices": notices, "availability": avail}


def apply_fixed_layer(month, operator):
    st = get_flow_state(month)
    if not int(st.get("availability_confirmed") or 0):
        return {"ok": False, "msg": "请先完成第 1 步：可用性确认。"}
    if get_schedule_status(month) == "published":
        return {"ok": False, "msg": "该月排班已发布，不能重新套入固定班。"}
    from datetime import date as _date
    res = _prepare_fixed(month)
    cells = res["cells"]
    _save_cells(month, cells, operator)
    _sync_schedule_rows(month, cells, operator, create_draft=True)
    cur = get_flow_state(month)
    _set_flow(month, fixed_applied=1, step=max(int(cur.get("step") or 1), 3), fixed_by=operator, fixed_at=db.now_str())
    fs = res["fixed_summary"]
    db.add_log(operator, "排班", "套入固定班模板（智能排班）", target="%s 智能排班" % month,
               new_value="门诊 %d 条 / 手术日 %d 条 / 教学 %d 条" % (len(fs["clinics"]), len(fs["surgeries"]), len(fs["teachings"])),
               detail="固定班层：门诊半天 %d、按组手术日 %d、教学活动 %d；总住院固定段按规则配置生成" % (
                   len(fs["clinics"]), len(fs["surgeries"]), len(fs["teachings"])))
    return {"ok": True, "fixed_summary": fs, "notices": res["notices"], "row_count": len(cells)}


# ---------------------------------------------------------------------------
# 第 3 步：轮班生成（APN / 总住院 / 其余一线夜班轮值 / 急诊 / 二线 / 医助 / 3 预设违规）
# ---------------------------------------------------------------------------
def _fixed_day_codes_for_date(month, pid, d, persons_by_id, clinic_keys, surgery_keys, cfg):
    """用于夜班/急诊候选判断：次日的固定班/不可用（含总住院固定段、护士班次不参与医生）。返回 set codes。"""
    p = persons_by_id.get(pid)
    if p is None:
        return set()
    if p.get("category") != "医生":
        return set()
    wd = d.weekday()
    codes = set()
    if _is_total_resident(p):
        active, night, rest = _chief_resident_flags(d, cfg)
        if active:
            codes.add(C_FIRST)
        if night:
            codes.add(C_NIGHT)
        return codes
    ck = clinic_keys.get((pid, wd), set())
    if "上午" in ck or "全天" in ck:
        codes.add(C_CLINIC)
    if "下午" in ck or "全天" in ck:
        codes.add(C_CLINIC)
    if (p.get("group_name") or "", wd) in surgery_keys:
        if p.get("name") == "郑凯文" and ck:
            codes.add(C_SURGERY)
        elif not ck:
            codes.add(C_SURGERY)
    return codes


def _doctor_base_codes_for_date(month, pid, d, persons_by_id, clinic_keys, surgery_keys, cfg):
    return _fixed_day_codes_for_date(month, pid, d, persons_by_id, clinic_keys, surgery_keys, cfg)


def _assign_doctors_rotation(month, cells, persons, avail, cfg, clinic_keys, surgery_keys, assignments=None):
    """约束回溯分配：医生组每天均有一线、二线（独立周排班）、急诊班；夜班按现行规则保留。
    - 一线：若当日固定班（总住院周一至周五）或已有人排一线，则不重复；否则追加一名轮值一线
      （覆盖周六、周日，以及总住院休假/不可用导致无固定一线的日期）；
    - 二线：由生成第 1 步写入的按周轮值表提供（每日均有二线，一人一周）；
    - 急诊：每日轮转一名。返回 assignments 或 None（从 assignments 可恢复）。"""
    dates = month_dates(month)
    dateset = {d.isoformat() for d in dates}
    p_by_id = _p_by_id(persons)
    doctors = [p for p in persons if p.get("category") == "医生" and p.get("status") == "在岗"
               and not _is_total_resident(p) and not is_surgery_follow(p)]
    if not doctors:
        return {}
    # 第二线：先计算每周二线，用于孙晓萌听班校验
    sl_map = {}
    with db.db() as conn:
        for r in conn.execute("SELECT * FROM ss_second_line WHERE month=?", (month,)).fetchall():
            sl_map[r["week_start"]] = r["person_id"]
    d_ids = [p["id"] for p in doctors]
    # 固定工时（按周）
    fixed_hours = {}
    for p in doctors:
        for d in dates:
            ws = _week_start(d).isoformat()
            key = (p["id"], ws)
            fixed_hours.setdefault(key, 0)
            if (p["id"], d.isoformat()) in avail:
                continue
            c = cells.get((p["id"], d.isoformat()))
            if not c:
                continue
            day = {c.get("am"), c.get("pm")}
            h = 0
            if C_SURGERY in day:
                h = 8
            elif C_CLINIC in day:
                h = 4 * ((1 if c.get("am") == C_CLINIC else 0) + (1 if c.get("pm") == C_CLINIC else 0))
            if C_TEACH in day:
                h += 2
            if C_FIRST in day:
                h += 8
            fixed_hours[key] += h
    try:
        limit_hours = int(cfg.get("weekly_hours_limit", 50))
    except Exception:
        limit_hours = 50
    try:
        max_streak = int(cfg.get("max_night_streak", 2))
    except Exception:
        max_streak = 2
    enforce_rest = bool(cfg.get("rest_after_night", True))
    sun_needs = bool(cfg.get("sun_needs_second_line", True))
    sun_id = next((p["id"] for p in doctors if p.get("needs_backup")), None)

    # 每天角色列表（v0.62：每天必须有一线、二线、急诊班；二线由 ss_second_line 按周轮值覆盖全天）
    day_roles = []
    for d in dates:
        wd = d.weekday()
        if wd == 5:
            roles = ["一线", "夜班", "急诊"]
        elif wd == 4:
            roles = ["夜班", "急诊"]
        else:
            roles = ["急诊"]
        # 检查当日是否已有可用的一线（总住院固定段或其他固定班/已排班）；没有则增加轮值一线
        ds0 = d.isoformat()
        has_first = False
        for p in persons:
            if p.get("category") != "医生" or p.get("status") != "在岗":
                continue
            if (p["id"], ds0) in avail:
                continue
            c0 = cells.get((p["id"], ds0)) or {}
            if C_FIRST in (c0.get("am"), c0.get("pm")):
                has_first = True
                break
        if (not has_first) and ("一线" not in roles):
            roles = ["一线"] + roles
        day_roles.append((d, roles))

    # 任务排序：按候选少的先？按日期顺序，保证次日休可传递；先周末/周五约束处理可能更好，但顺序回溯可回退
    # 为减小搜索，按日期顺序；同一天角色顺序：一线→夜班→急诊（急诊不能与当日一线/夜班重复）
    state = {
        "rest": {},            # ds -> set(pid)
        "assigned": {},        # (ds, role) -> pid
        "hours": dict(fixed_hours),
        "night_count": {pid: 0 for pid in d_ids},
        "emerg_count": {pid: 0 for pid in d_ids},
        "duty_count": {pid: 0 for pid in d_ids},
        "streak": {},          # pid -> (last_ds, count)
    }
    nodes = [0]

    def _next_day_codes(pid, d):
        nd = d + timedelta(days=1)
        nds = nd.isoformat()
        p = p_by_id[pid]
        if (pid, nds) in avail:
            return {"UNAVAIL"}
        if nds in dateset:
            c = cells.get((pid, nds))
            if c:
                codes = set()
                if c.get("am") and c.get("am") not in (C_DEFAULT, C_REST):
                    codes.add(c["am"])
                if c.get("pm") and c.get("pm") not in (C_DEFAULT, C_REST):
                    codes.add(c["pm"])
                if c.get("night"):
                    codes.add(c["night"])
                return codes
        return _doctor_base_codes_for_date(month, pid, nd, p_by_id, clinic_keys, surgery_keys, cfg)

    def _candidate_ok(pid, d, role, state):
        ds = d.isoformat()
        p = p_by_id[pid]
        if (pid, ds) in avail:
            return False
        if pid in state["rest"].get(ds, set()):
            return False
        today_roles = {k: v for k, v in state["assigned"].items() if k[0] == ds}
        vals = set(today_roles.values())
        if role == "急诊":
            if pid in vals:  # 不与本人当日一线/夜班(或任何已有角色)重复
                return False
        elif role == "夜班":
            if pid in vals and "一线" not in [k[1] for k, v in today_roles.items() if v == pid]:
                return False
            # 同一人同一天只允许「一线+夜班」组合（且非默认首选，靠排序靠后）
        elif role == "一线":
            if pid in vals and "夜班" not in [k[1] for k, v in today_roles.items() if v == pid]:
                return False
        # 孙晓萌夜班/急诊需二线听班
        if pid == sun_id and role in ("夜班", "急诊") and sun_needs:
            ws = _week_start(d).isoformat()
            if not sl_map.get(ws):
                return False
        # 次日强制休：非总住院
        if role in ("夜班", "急诊"):
            nd = d + timedelta(days=1)
            nds = nd.isoformat()
            if enforce_rest:
                nxt = _next_day_codes(pid, d)
                if any(x not in (C_DEFAULT, C_REST, "") for x in nxt):
                    return False
                if "UNAVAIL" in nxt:
                    return False
            # 连续夜班上限（非总住院；若强制休，连续本来为1）
            last = state["streak"].get(pid)
            cnt = 1
            if last and last[0] == (d - timedelta(days=1)).isoformat() and role in ("夜班", "急诊"):
                cnt = last[1] + 1
            if cnt > max_streak:
                return False
        # 周工时
        ws = _week_start(d).isoformat()
        h = state["hours"].get((pid, ws), 0) + 8
        if h > limit_hours:
            return False
        return True

    def _order_candidates(d, role, state):
        cands = []
        for p in doctors:
            pid = p["id"]
            if _candidate_ok(pid, d, role, state):
                # 分散负担：急诊/夜班优先少值者；尽量不安排同日双重角色
                same_day = pid in [v for k, v in state["assigned"].items() if k[0] == d.isoformat()]
                cands.append((1 if same_day else 0, state["emerg_count"][pid] if role == "急诊" else state["night_count"][pid],
                              state["duty_count"][pid], pid))
        cands.sort()
        return [x[3] for x in cands]

    def solve(di, ri):
        nodes[0] += 1
        if nodes[0] > 200000:
            return False
        if di >= len(day_roles):
            return True
        d, roles = day_roles[di]
        if ri >= len(roles):
            return solve(di + 1, 0)
        role = roles[ri]
        ds = d.isoformat()
        for pid in _order_candidates(d, role, state):
            # 应用
            state["assigned"][(ds, role)] = pid
            state["duty_count"][pid] += 1
            if role == "急诊":
                state["emerg_count"][pid] += 1
            if role in ("夜班", "急诊"):
                state["night_count"][pid] += 1
                nd = d + timedelta(days=1)
                nds = nd.isoformat()
                if enforce_rest:
                    state["rest"].setdefault(nds, set()).add(pid)
                last = state["streak"].get(pid)
                cnt = 1
                if last and last[0] == (d - timedelta(days=1)).isoformat():
                    cnt = last[1] + 1
                state["streak"][pid] = (ds, cnt)
            ws = _week_start(d).isoformat()
            old_h = state["hours"].get((pid, ws), 0)
            state["hours"][(pid, ws)] = old_h + 8
            if solve(di, ri + 1):
                return True
            # 回滚
            state["hours"][(pid, ws)] = old_h
            state["duty_count"][pid] -= 1
            if role == "急诊":
                state["emerg_count"][pid] -= 1
            if role in ("夜班", "急诊"):
                state["night_count"][pid] -= 1
                nd = d + timedelta(days=1)
                nds = nd.isoformat()
                if enforce_rest and nds in state["rest"]:
                    state["rest"][nds].discard(pid)
                # 恢复 streak：简化重新计算该人之前状态
                prev_d = (d - timedelta(days=1)).isoformat()
                prev_assigned = state["assigned"].get((prev_d, "夜班")) == pid or state["assigned"].get((prev_d, "急诊")) == pid
                if prev_assigned:
                    state["streak"][pid] = (prev_d, 1)
                else:
                    state["streak"].pop(pid, None)
            state["assigned"].pop((ds, role), None)
        return False

    ok = solve(0, 0)
    if not ok:
        return None
    return dict(state["assigned"])


# 兼容别名
_assign_rotation_backtracking = _assign_doctors_rotation


def _default_fixed_weekdays(month, persons, avail, cfg, clinic_keys, surgery_keys):
    pass


# ---------------------------------------------------------------------------
# v0.56 护士排班：APN 三班 + 治疗班（个人行）+ 备班（独立行，每日 1 人可调）
# ---------------------------------------------------------------------------
def _nurse_cycle_shift(p, d):
    """护士 6 日基础循环：A,A,P,N,R,T；徐丽丽（N0）专用不含大夜循环：A,P,R,A,R,T。"""
    if p.get("name") == "徐丽丽":
        pat, off = NURSE_XULILI_CYCLE, NURSE_XULILI_OFFSET
    else:
        pat = NURSE_BASE_CYCLE
        off = NURSE_CYCLE_OFFSETS.get(p.get("name"), int(p.get("id") or 0) % 6)
    return pat[((d - NURSE_CYCLE_EPOCH).days + off) % 6]


def _nurse_code(raw):
    return {"A": C_MORNING, "P": C_EVENING, "N": C_BIG_NIGHT,
            "T": C_TREATMENT, "R": C_REST}.get(raw, C_REST)


def _set_nurse_base_shifts(month, persons, avail, cells, dates):
    """写入护士基础班表（APN + 治疗候选相位 + 休息）；预置演示日前后基线置休，供随后预置注入。"""
    for p in persons:
        if p.get("category") != "护士" or p.get("status") != "在岗":
            continue
        name = p.get("name") or ""
        for d in dates:
            ds = d.isoformat()
            c = cells.get((p["id"], ds))
            if c is None:
                continue
            if (p["id"], ds) in avail:
                c["am"] = C_REST; c["pm"] = C_REST; c["night"] = ""
                continue
            raw = _nurse_cycle_shift(p, d)
            if name == "徐丽丽" and d.day in (PRESET_XULILI_DAY, PRESET_XULILI_DAY + 1):
                raw = "R"
            if name == "杨柳" and (PRESET_YANGLIU_DAYS[0] - 2) <= d.day <= (PRESET_YANGLIU_DAYS[-1] + 2):
                raw = "R"
            code = _nurse_code(raw)
            c["am"] = code; c["pm"] = code; c["night"] = ""


def _assign_nurse_support(month, persons, avail, cfg, cells, dates, operator=""):
    """在基础班表/预置违规之上分配每日治疗班与备班（备班独立行，不占个人行）。
    规则：治疗班不与 APN 同日；备班人员当日不得同时排 APN 三班；治疗/备班人数取规则配置。"""
    active = [p for p in persons if p.get("category") == "护士" and p.get("status") == "在岗"]
    try:
        tr_count = int(cfg.get("nurse_treatment_daily_count", 1))
    except Exception:
        tr_count = 1
    tr_count = max(1, min(2, tr_count))
    try:
        bk_count = int(cfg.get("nurse_backup_daily_count", 1))
    except Exception:
        bk_count = 1
    bk_count = max(1, min(3, bk_count))
    dateset = {d.isoformat() for d in dates}
    tr_hist = {p["id"]: 0 for p in active}
    bk_hist = {p["id"]: 0 for p in active}

    def get_code(pid, ds):
        c = cells.get((pid, ds))
        return (c or {}).get("am") or C_REST

    def set_code(pid, ds, code):
        c = cells.get((pid, ds))
        if c is None:
            return
        c["am"] = code; c["pm"] = code; c["night"] = ""

    def _is_n2_critical(p, ds):
        """该护士若从在岗改为休息，是否会使其所在护理组当日无 N2+ 在岗（治疗班也算在岗）。"""
        if p.get("category") != "护士" or rules.level_rank(p.get("nurse_level") or "") < 2:
            return False
        grp = p.get("group_name") or ""
        if grp not in ("护理一组", "护理二组"):
            return False
        for q in active:
            if q["id"] == p["id"] or (q.get("group_name") or "") != grp:
                continue
            if (q["id"], ds) in avail:
                continue
            if rules.level_rank(q.get("nurse_level") or "") < 2:
                continue
            if get_code(q["id"], ds) in (C_MORNING, C_EVENING, C_BIG_NIGHT, C_TREATMENT):
                return False
        return True

    backup_rows = []
    for d in dates:
        ds = d.isoformat()
        avail_people = [p for p in active if (p["id"], ds) not in avail]
        # 1) 治疗班：关键 N2+（若转休将导致本组当日无 N2+ 在岗）优先保留在岗；其余按治疗次数公平轮转
        t_cands = [p for p in avail_people if get_code(p["id"], ds) == C_TREATMENT]
        t_cands.sort(key=lambda p: (0 if _is_n2_critical(p, ds) else 1, tr_hist.get(p["id"], 0), p["id"]))
        chosen = t_cands[:tr_count]
        if len(chosen) < tr_count:
            extra = [p for p in avail_people if p not in chosen and get_code(p["id"], ds) == C_MORNING]
            extra.sort(key=lambda p: (tr_hist.get(p["id"], 0), p["id"]))
            for p in extra:
                if len(chosen) >= tr_count:
                    break
                set_code(p["id"], ds, C_TREATMENT)
                chosen.append(p)
        for p in t_cands:
            if p not in chosen:
                # 关键 N2+ 不能转休，改为早班在岗以维持本组 N2+ 覆盖；其余治疗相位未入选者休息
                set_code(p["id"], ds, C_MORNING if _is_n2_critical(p, ds) else C_REST)
        for p in chosen:
            tr_hist[p["id"]] = tr_hist.get(p["id"], 0) + 1
        # 2) 备班：当日不得同时排 APN 三班；可在休息（非夜班后强制休）或治疗班护士中轮值
        cands = [p for p in avail_people if get_code(p["id"], ds) not in (C_MORNING, C_EVENING, C_BIG_NIGHT)]

        def _prev_code(p):
            pd = (d - timedelta(days=1)).isoformat()
            return get_code(p["id"], pd) if pd in dateset else C_REST

        def _rank(p):
            c = get_code(p["id"], ds)
            non_post_rest = (c == C_REST and _prev_code(p) not in (C_EVENING, C_BIG_NIGHT))
            return (0 if non_post_rest else (1 if c == C_REST else 2), bk_hist.get(p["id"], 0), tr_hist.get(p["id"], 0), p["id"])

        cands.sort(key=_rank)
        chosen_bk = cands[:bk_count]
        for idx, p in enumerate(chosen_bk):
            bk_hist[p["id"]] = bk_hist.get(p["id"], 0) + 1
            backup_rows.append((month, ds, idx, p["id"]))
    now = db.now_str()
    with db.db() as conn:
        conn.execute("DELETE FROM ss_nurse_backup_daily WHERE month=?", (month,))
        conn.execute("DELETE FROM ss_nurse_backup WHERE month=?", (month,))
        for mon, ds, slot, pid in backup_rows:
            conn.execute(
                "INSERT OR REPLACE INTO ss_nurse_backup_daily (month, work_date, slot_index, person_id, operator, updated_at) VALUES (?,?,?,?,?,?)",
                (mon, ds, slot, pid, operator, now))
    return {"treatment_count": tr_count, "backup_count": bk_count, "backup_rows": backup_rows}


def _generate_rotation(month, operator, cfg=None):
    persons = db.get_persons()
    p_by_id = _p_by_id(persons)
    cfg = cfg or get_config()
    res = _prepare_fixed(month, persons, cfg)
    cells = res["cells"]
    avail = res["availability"]
    dates = month_dates(month)
    clinics = list_clinics(active_only=True)
    surgeries = list_surgeries(active_only=True)
    clinic_keys = {}
    for c in clinics:
        clinic_keys.setdefault((c["person_id"], int(c["weekday"])), set()).add(c["half_day"])
    surgery_keys = set((s["group_name"], int(s["weekday"])) for s in surgeries)

    # ---- 1) 二线按周轮值（独立行；副主任医师及以上，连续一周、24 小时值班/听班） ----
    sl_people = second_line_people(persons)
    try:
        interval = int(cfg.get("second_line_interval_weeks", 2))
    except Exception:
        interval = 2
    weeks = _week_groups(month)
    # 读取上月最后周次用于跨月间隔（若存在）
    prev_month = _prev_period_key(month)
    last_week = {}
    try:
        with db.db() as conn:
            for r in conn.execute("SELECT * FROM ss_second_line WHERE month=? ORDER BY week_start", (prev_month,)).fetchall():
                last_week[r["person_id"]] = db.parse_date(r["week_start"])
    except Exception:
        pass
    week_starts = sorted(weeks.keys())
    picks = _solve_second_line_weeks(week_starts, weeks, sl_people, last_week, interval, avail) if sl_people else None
    if picks is None and sl_people:
        # 兜底：间隔/可用性无法同时满足时，优先每周可用且最久未值者（校验会提示间隔违规）
        picks = []
        local_last = dict(last_week)
        for ws in week_starts:
            week_ds = {d.isoformat() for d in weeks[ws]}
            avail_people = [p for p in sl_people if not any((p["id"], ds) in avail for ds in week_ds)]
            pool = avail_people or sl_people
            pick = min(pool, key=lambda p: (local_last.get(p["id"], date(2000, 1, 1)), sl_people.index(p)))
            local_last[pick["id"]] = ws
            picks.append(pick)
    sl_rows = []
    # 清理本月旧二线
    with db.db() as conn:
        conn.execute("DELETE FROM ss_second_line WHERE month=?", (month,))
    for ws, pick in zip(week_starts, picks or []):
        wds = weeks[ws]
        sl_rows.append((month, ws.isoformat(), wds[-1].isoformat(), pick["id"]))
    with db.db() as conn:
        for row in sl_rows:
            conn.execute("INSERT OR REPLACE INTO ss_second_line (month, week_start, week_end, person_id, operator, updated_at) VALUES (?,?,?,?,?,?)",
                         (row[0], row[1], row[2], row[3], operator, db.now_str()))

    # ---- 1b) 护理备班按周轮值（独立行；仅护士，护理繁忙时到岗支援，类似医师二线，不叫二线班） ----
    nb_people = nurse_backup_people(persons)
    nb_prev_last = None
    try:
        with db.db() as conn:
            r = conn.execute("SELECT person_id FROM ss_nurse_backup WHERE month=? ORDER BY week_start DESC LIMIT 1", (prev_month,)).fetchone()
            if r is not None:
                nb_prev_last = r["person_id"]
    except Exception:
        pass
    nb_picks = _assign_nurse_backup_weeks(week_starts, weeks, nb_people, avail, nb_prev_last)
    with db.db() as conn:
        conn.execute("DELETE FROM ss_nurse_backup WHERE month=?", (month,))
        for ws, pick in zip(week_starts, nb_picks):
            conn.execute("INSERT OR REPLACE INTO ss_nurse_backup (month, week_start, week_end, person_id, operator, updated_at) VALUES (?,?,?,?,?,?)",
                         (month, ws.isoformat(), weeks[ws][-1].isoformat(), pick["id"], operator, db.now_str()))

    # ---- 2) 医生轮班（其余一线/夜班/急诊） ----
    duties = _assign_doctors_rotation(month, cells, persons, avail, cfg, clinic_keys, surgery_keys)
    if duties is None:
        return {"ok": False, "msg": "医生轮班约束过多，未能生成可行草稿，请检查规则限制/可用性。"}
    for (ds, role), pid in duties.items():
        c = cells.get((pid, ds))
        if c is None:
            continue
        if role == "一线":
            c["am"] = C_FIRST
            c["pm"] = C_FIRST
        elif role == "夜班":
            c["night"] = C_NIGHT
        elif role == "急诊":
            c["night"] = C_EMERG
    # 夜班/急诊后次日强制休（非总住院）
    if bool(cfg.get("rest_after_night", True)):
        for (ds, role), pid in duties.items():
            if role not in ("夜班", "急诊"):
                continue
            nd = (db.parse_date(ds) + timedelta(days=1)).isoformat()
            if nd in {d.isoformat() for d in dates}:
                c = cells.get((pid, nd))
                if c is not None:
                    c["am"] = C_REST
                    c["pm"] = C_REST
                    c["night"] = ""

    # ---- 3) 护士排班（v0.56）：APN 三班 + 治疗班（个人行） + 备班（独立行，每日可调） ----
    _set_nurse_base_shifts(month, persons, avail, cells, dates)
    # 预置违规①②（护士）
    preset_notes = []
    _by_day = {d.day: d for d in dates}
    p_yang = next((p for p in persons if p["name"] == "杨柳" and p.get("status") == "在岗"), None)
    if p_yang is not None and all(dd in _by_day for dd in PRESET_YANGLIU_DAYS) and len({_by_day[dd].month for dd in PRESET_YANGLIU_DAYS}) == 1:
        ok_av = True
        for dd in PRESET_YANGLIU_DAYS:
            ds = _by_day[dd].isoformat()
            if (p_yang["id"], ds) in avail:
                ok_av = False
            else:
                c = cells.get((p_yang["id"], ds))
                if c is None:
                    ok_av = False
        if ok_av:
            for dd in PRESET_YANGLIU_DAYS:
                ds = _by_day[dd].isoformat()
                c = cells[(p_yang["id"], ds)]
                c["am"] = C_BIG_NIGHT; c["pm"] = C_BIG_NIGHT; c["night"] = ""
            preset_notes.append("① 杨柳 %d–%d 日连续大夜 3 个（超过连续夜班上限）" % (PRESET_YANGLIU_DAYS[0], PRESET_YANGLIU_DAYS[-1]))
    p_xu = next((p for p in persons if p["name"] == "徐丽丽" and p.get("status") == "在岗"), None)
    if p_xu is not None and PRESET_XULILI_DAY in _by_day:
        ds = _by_day[PRESET_XULILI_DAY].isoformat()
        if (p_xu["id"], ds) not in avail:
            c = cells.get((p_xu["id"], ds))
            if c is not None:
                c["am"] = C_BIG_NIGHT; c["pm"] = C_BIG_NIGHT; c["night"] = ""
                preset_notes.append("② 徐丽丽（N0）%d 日单独大夜（同组当晚无 N2 及以上护士同班带教）" % PRESET_XULILI_DAY)

    # ---- 3b) 治疗班 + 备班（在预置演示违规确定后分配，确保备班不与 APN 冲突）----
    _nurse_support = _assign_nurse_support(month, persons, avail, cfg, cells, dates, operator)

    # ---- 4) 医助跟随医疗组 ----
    assistants = [p for p in persons if p.get("category") == "医助" and p.get("status") == "在岗"]
    doctors_all = [p for p in persons if p.get("category") == "医生" and p.get("status") == "在岗"]
    for a in assistants:
        target = a.get("follow_target") or a.get("group_name") or ""
        if target in ("医疗一组", "医疗二组"):
            fdocs = [d for d in doctors_all if (d.get("group_name") or "") == target]
        elif target:
            fdocs = [d for d in doctors_all if d["name"] == target]
        else:
            fdocs = doctors_all
        for d in dates:
            ds = d.isoformat()
            c = cells.get((a["id"], ds))
            if c is None:
                continue
            if (a["id"], ds) in avail:
                c["am"] = C_REST; c["pm"] = C_REST; c["night"] = ""
                continue
            has_s = has_c = has_t = False
            for dp in fdocs:
                dc = cells.get((dp["id"], ds)) or {}
                daycodes = [dc.get("am"), dc.get("pm")]
                if C_SURGERY in daycodes:
                    has_s = True
                if C_CLINIC in daycodes:
                    has_c = True
                if C_TEACH in daycodes:
                    has_t = True
            if has_s:
                code = C_FOLLOW_S
            elif has_c:
                code = C_FOLLOW_C
            elif has_t:
                code = C_ASSIST_T
            else:
                code = C_DEFAULT if d.weekday() < 5 else C_REST
            c["am"] = code; c["pm"] = code; c["night"] = ""

    # ---- 4b) 手术跟台团队（v0.55：原医助转岗，1 医师 + 2 护士；医生排医生区、护士排护士区，不排全休）----
    sf_team = surgery_follow_team(persons)
    sf_weekdays = {int(wd) for (_grp, wd) in surgery_keys}
    for p in sf_team:
        is_nurse = p.get("category") == "护士"
        for d in dates:
            ds = d.isoformat()
            c = cells.get((p["id"], ds))
            if c is None:
                continue
            if (p["id"], ds) in avail:
                c["am"] = C_REST; c["pm"] = C_REST; c["night"] = ""
                continue
            # 出门诊的不上手术跟台：当日已有门诊班（固定门诊/手工门诊）则保留门诊
            if c.get("am") == C_CLINIC or c.get("pm") == C_CLINIC:
                c["night"] = ""
                continue
            if d.weekday() in sf_weekdays:
                c["am"] = C_SURGERY_FOLLOW; c["pm"] = C_SURGERY_FOLLOW; c["night"] = ""
            elif is_nurse:
                # 非手术日护士按护理班排（周一至周六早班、周日休息），避免整行休
                code = C_REST if d.weekday() == 6 else C_MORNING
                c["am"] = code; c["pm"] = code; c["night"] = ""
            else:
                # 非手术日医生默认在岗（周日休息）
                code = C_REST if d.weekday() == 6 else C_DEFAULT
                c["am"] = code; c["pm"] = code; c["night"] = ""

    # ---- 保存 ----
    _save_cells(month, cells, operator)
    _sync_schedule_rows(month, cells, operator, create_draft=True)
    cur = get_flow_state(month)
    _set_flow(month, duty_generated=1, step=max(int(cur.get("step") or 1), 4), duty_by=operator, duty_at=db.now_str())
    val = validate_month(month)
    vs = val["violations"]
    preset_notes.append("③ 郑凯文 手术日与固定门诊冲突（周三下午门诊与一组手术日重叠）")
    db.add_log(operator, "排班", "生成轮班草稿（智能排班）", target="%s 智能排班" % month,
               new_value="草稿生成，违规 %d 处（预设 3 处）" % len(vs),
               detail="；".join(preset_notes) + "；校验违规：" + ("；".join(v["message"] for v in vs[:5]) or "无"))
    return {"ok": True, "violations": vs, "notices": val.get("notices") or [], "notes": preset_notes,
            "second_line": sl_rows, "row_count": len(cells)}


def generate_rotation(month, operator):
    if not int(get_flow_state(month).get("fixed_applied") or 0):
        return {"ok": False, "msg": "请先完成第 2 步：固定班套入。"}
    if get_schedule_status(month) == "published":
        return {"ok": False, "msg": "该月排班已发布，不能重新生成轮班草稿。"}
    return _generate_rotation(month, operator)


# ---------------------------------------------------------------------------
# 校验引擎（v0.49）
# ---------------------------------------------------------------------------
def _effective_cell(cells, avail, pid, ds):
    e = avail.get((pid, ds))
    c = cells.get((pid, ds)) or {}
    if e is not None:
        return {"am": e.get("label") or "休假", "pm": e.get("label") or "休假", "night": "", "unavailable": True, "entry": e}
    return {"am": c.get("am") or "", "pm": c.get("pm") or "", "night": c.get("night") or "", "unavailable": False}


def _cell_hours(p, cell):
    if cell.get("unavailable"):
        return 0
    am, pm, night = cell.get("am") or "", cell.get("pm") or "", cell.get("night") or ""
    if is_surgery_follow(p):
        return 8 if C_SURGERY_FOLLOW in (am, pm) else 0
    if p["category"] == "护士":
        return 8 if any(x in (C_MORNING, C_EVENING, C_BIG_NIGHT, C_TREATMENT) for x in (am, pm)) else 0
    if p["category"] == "医生":
        day = {am, pm}
        h = 0
        if C_SURGERY in day:
            h += 8
        elif C_CLINIC in day:
            h += 4 * ((1 if am == C_CLINIC else 0) + (1 if pm == C_CLINIC else 0))
        if C_TEACH in day:
            h += 2
        if C_FIRST in day:
            h += 8
        if night in (C_NIGHT, C_EMERG):
            h += 8
        return h
    vals = {am, pm}
    return 8 if vals & {C_FOLLOW_S, C_FOLLOW_C, C_ASSIST_T} else 0


def _is_night_cell(p, cell):
    if cell.get("unavailable"):
        return False
    am, pm, night = cell.get("am") or "", cell.get("pm") or "", cell.get("night") or ""
    if p["category"] == "护士":
        return C_BIG_NIGHT in (am, pm)
    if p["category"] == "医生":
        return night in (C_NIGHT, C_EMERG)
    return False


def _is_rest_night_cell(p, cell):
    """大小夜班后强制休 24 小时的触发班次：护士=小夜(P)/大夜(N)；医生=夜班/急诊。"""
    if cell.get("unavailable"):
        return False
    if p.get("category") == "护士":
        am, pm = cell.get("am") or "", cell.get("pm") or ""
        return C_EVENING in (am, pm) or C_BIG_NIGHT in (am, pm)
    return _is_night_cell(p, cell)


def _forced_keys(month):
    with db.db() as conn:
        rows = db.rows_to_dicts(conn.execute("SELECT * FROM ss_forced_rules WHERE month=?", (month,)).fetchall())
    return {(r["rule"], int(r.get("person_id") or 0), r.get("work_date") or ""): r for r in rows}


def _violation_forced(v, forced):
    dates = v.get("dates") or []
    pid = int(v.get("person_id") or 0)
    if not dates:
        return False
    return all((v["rule"], pid, ds) in forced or (v["rule"], 0, ds) in forced for ds in dates)


def validate_cells(month, cells, persons=None, avail=None, cfg=None, forced=None):
    persons = persons or db.get_persons()
    p_by_id = _p_by_id(persons)
    cfg = cfg or get_config()
    avail = availability_map(month) if avail is None else avail
    dates = month_grid_dates(month)
    forced = _forced_keys(month) if forced is None else forced
    eff = {}
    for p in persons:
        if p.get("status") != "在岗":
            continue
        for ds in dates:
            eff[(p["id"], ds)] = _effective_cell(cells, avail, p["id"], ds)
    violations = []
    notices = []

    def add(rule, rule_name, pid, name, dates_, message, cell_keys=None):
        v = {"rule": rule, "rule_name": rule_name, "class": rules.rule_class(rule),
             "signature": "%s|%s|%s" % (rule, int(pid or 0), ",".join(sorted(dates_ or []))),
             "person_id": pid, "person_name": name,
             "dates": dates_, "date": dates_[0] if dates_ else "", "message": message,
             "cell_keys": cell_keys or ([(pid, d) for d in dates_] if pid else ())}
        v["forced"] = _violation_forced(v, forced)
        if v["forced"]:
            rs = []
            for d in dates_:
                r = forced.get((rule, int(pid or 0), d)) or forced.get((rule, 0, d))
                if r:
                    rs.append(r)
            v["forced_reason"] = "; ".join([(r.get("reason") or "") for r in rs if r.get("reason")])
            v["forced_by"] = "; ".join([(r.get("operator") or "") for r in rs if r.get("operator")])
        violations.append(v)

    # A. 门诊/手术互斥（郑凯文固定班冲突预设）
    if cfg.get("surgery_clinic_mutex", True):
        conf = {}
        for p in persons:
            if p.get("category") != "医生" or p.get("status") != "在岗":
                continue
            for ds in dates:
                c = eff.get((p["id"], ds))
                if c and not c.get("unavailable") and C_CLINIC in (c.get("am"), c.get("pm")) and C_SURGERY in (c.get("am"), c.get("pm")):
                    conf.setdefault(p["id"], []).append(ds)
        for pid, dts in conf.items():
            p = p_by_id.get(pid)
            add("surgery_clinic_mutex", "门诊/手术互斥", pid, p["name"], dts,
                "%s %s 手术日与固定门诊冲突（违反门诊/手术互斥）" % (p["name"], "、".join(rules.fmt_md(x) for x in dts)))

    # B. 急诊不与本人当日一线/夜班重复
    dup_dates = {}
    for p in persons:
        if p.get("category") != "医生" or p.get("status") != "在岗" or _is_total_resident(p):
            continue
        for ds in dates:
            c = eff.get((p["id"], ds))
            if not c or c.get("unavailable"):
                continue
            if c.get("night") == C_EMERG and (C_FIRST in (c.get("am"), c.get("pm")) or c.get("night") == C_NIGHT):
                dup_dates.setdefault(p["id"], []).append(ds)
    for pid, dts in dup_dates.items():
        p = p_by_id.get(pid)
        add("emergency_duplicate", "急诊与一线/夜班重复", pid, p["name"], dts,
            "%s %s 同一天既排急诊又排一线/夜班" % (p["name"], "、".join(rules.fmt_md(x) for x in dts)))

    # C/D. 连续夜班上限 & 夜班后强制休
    max_streak = int(cfg.get("max_night_streak", 2) or 2)
    for p in persons:
        if p.get("status") != "在岗" or p.get("category") not in ("医生", "护士"):
            continue
        if _is_total_resident(p):
            continue  # 总住院固定连续在院段按规则单独处理
        runs = []
        cur = []
        for ds in dates:
            if _is_night_cell(p, eff.get((p["id"], ds))):
                cur.append(ds)
            else:
                if cur:
                    runs.append(cur); cur = []
        if cur:
            runs.append(cur)
        # 连续夜班超限（合并同一人的超限运行？默认杨柳一个 run；为计数清晰：每人每次 run 一条）
        bad_runs = [r for r in runs if len(r) > max_streak]
        for r in bad_runs:
            add("max_night_streak", "连续夜班超限", p["id"], p["name"], r,
                "%s %s 连续夜班 %d 个，超过上限 %d 个" % (p["name"], rules.fmt_range(r), len(r), max_streak))
        if cfg.get("rest_after_night", True):
            rruns = []
            cur = []
            for ds in dates:
                if _is_rest_night_cell(p, eff.get((p["id"], ds))):
                    cur.append(ds)
                else:
                    if cur:
                        rruns.append(cur); cur = []
            if cur:
                rruns.append(cur)
            for r in rruns:
                last = r[-1]
                nd = (db.parse_date(last) + timedelta(days=1)).isoformat()
                if nd not in dates:
                    continue
                nc = eff.get((p["id"], nd))
                if nc is None:
                    continue
                if nc.get("unavailable"):
                    continue
                is_rest = (nc.get("am") == C_REST and nc.get("pm") == C_REST and not nc.get("night"))
                if not is_rest:
                    label = "大小夜班结束后" if p["category"] == "护士" else "夜班结束后"
                    add("rest_after_night", "夜班后未强制休息", p["id"], p["name"], [nd],
                        "%s %s %s次日（%s）未排休（当前：%s/%s）" % (
                            p["name"], rules.fmt_md(last), label, rules.fmt_md(nd), nc.get("am") or "—", nc.get("pm") or "—"),
                        cell_keys=[(p["id"], last), (p["id"], nd)])

    # E. 周工时上限（总住院固定段豁免）
    limit_hours = int(cfg.get("weekly_hours_limit", 50) or 50)
    for p in persons:
        if p.get("status") != "在岗" or _is_total_resident(p):
            continue
        weeks = {}
        for ds in dates:
            ws = _week_start(db.parse_date(ds)).isoformat()
            weeks[ws] = weeks.get(ws, 0) + _cell_hours(p, eff.get((p["id"], ds)))
        over = [(ws, h) for ws, h in weeks.items() if h > limit_hours]
        if over:
            add("weekly_hours_limit", "周工时超限", p["id"], p["name"], [x[0] for x in over],
                "%s 周工时超限：%s（上限 %d 小时）" % (p["name"], "、".join("%s %dh" % x for x in over), limit_hours))

    # F. 护理每组每天至少 1 名 N2+ 在岗
    if cfg.get("n2_daily_coverage", True):
        for grp in ("护理一组", "护理二组"):
            miss = []
            for ds in dates:
                ok = False
                for p in persons:
                    if p.get("category") != "护士" or p.get("status") != "在岗" or (p.get("group_name") or "") != grp:
                        continue
                    if rules.level_rank(p.get("nurse_level") or "") < 2:
                        continue
                    c = eff.get((p["id"], ds))
                    if c and not c.get("unavailable") and any(x in (C_MORNING, C_EVENING, C_BIG_NIGHT, C_TREATMENT) for x in (c.get("am"), c.get("pm"))):
                        ok = True
                        break
                if not ok:
                    miss.append(ds)
            if miss:
                add("n2_daily_coverage", "N2+ 每日覆盖不足", None, grp, miss,
                    "%s %s 当日无 N2 及以上护士在岗（A/P/N/T 合计）" % (grp, "、".join(rules.fmt_md(x) for x in miss)))

    # G. N0 大夜需同组 N2+ 同班带教
    if cfg.get("n0_night_needs_n2", True):
        for p in persons:
            if p.get("category") != "护士" or p.get("status") != "在岗" or (p.get("nurse_level") or "") != "N0":
                continue
            bad = []
            for ds in dates:
                c = eff.get((p["id"], ds))
                if not c or c.get("unavailable") or C_BIG_NIGHT not in (c.get("am"), c.get("pm")):
                    continue
                ok = False
                for p2 in persons:
                    if p2.get("category") != "护士" or p2.get("status") != "在岗" or p2["id"] == p["id"]:
                        continue
                    if (p2.get("group_name") or "") != (p.get("group_name") or ""):
                        continue
                    if rules.level_rank(p2.get("nurse_level") or "") < 2:
                        continue
                    c2 = eff.get((p2["id"], ds))
                    if c2 and not c2.get("unavailable") and C_BIG_NIGHT in (c2.get("am"), c2.get("pm")):
                        ok = True
                        break
                if not ok:
                    bad.append(ds)
            if bad:
                add("n0_night_needs_n2", "N0 大夜无 N2+ 带教", p["id"], p["name"], bad,
                    "%s %s 单独值大夜，同组当晚无 N2 及以上护士同班带教" % (p["name"], rules.fmt_md(bad[0])))

    # H. 孙晓萌不单独值夜班/急诊一线，须有二线听班
    if cfg.get("sun_needs_second_line", True):
        for p in persons:
            if not p.get("needs_backup") or p.get("status") != "在岗":
                continue
            bad = []
            for ds in dates:
                c = eff.get((p["id"], ds))
                if not c or c.get("unavailable"):
                    continue
                if c.get("night") not in (C_NIGHT, C_EMERG):
                    continue
                sl = second_line_for_date(month, ds)
                if sl is None or rules.title_rank(sl.get("title") or "") < SECOND_LINE_MIN_RANK:
                    bad.append(ds)
            if bad:
                add("sun_needs_second_line", "夜班/急诊一线无二线听班", p["id"], p["name"], bad,
                    "%s %s 排夜班/急诊一线，当周无副主任医师及以上二线听班" % (p["name"], "、".join(rules.fmt_md(x) for x in bad)))

    # H2. 二线值班资格与连续一周值班（v0.52：副主任医师及以上，按周连续、24 小时值班/听班）
    with db.db() as conn:
        sl_rows_val = db.rows_to_dicts(conn.execute(
            "SELECT s.*, p.name AS person_name, p.title, p.category, p.status FROM ss_second_line s "
            "LEFT JOIN persons p ON p.id=s.person_id WHERE s.month=? ORDER BY s.week_start", (month,)).fetchall())
    for r in sl_rows_val:
        op = p_by_id.get(r["person_id"])
        if op is None:
            op = {"id": r["person_id"], "name": r.get("person_name") or "", "title": r.get("title") or "",
                  "category": r.get("category") or "", "status": r.get("status") or ""}
        ws = db.parse_date(r["week_start"])
        we = db.parse_date(r["week_end"])
        week_ds = []
        dd = ws
        while dd <= we:
            if dd.isoformat() in dates:
                week_ds.append(dd.isoformat())
            dd += timedelta(days=1)
        if not week_ds:
            week_ds = [r["week_start"]]
        reasons = []
        if not second_line_eligible(op):
            reasons.append("二线须由副主任医师及以上在岗医师值班（现职称 %s）" % (op.get("title") or "—"))
        if ws.weekday() != 0 or (we - ws).days != 6:
            reasons.append("二线须连续值班一周（周一至周日）")
        if reasons:
            add("second_line_qualification", "二线值班资格不符", r["person_id"], op.get("name") or "", week_ds,
                "%s %s~%s 二线值班：%s" % (op.get("name") or "", rules.fmt_md(r["week_start"]),
                                          rules.fmt_md(r["week_end"]), "；".join(reasons)))

    # G2. 治疗班互斥（当日只排一种，全天白班）与每日备班校验（v0.56）
    for p in persons:
        if p.get("category") != "护士" or p.get("status") != "在岗":
            continue
        bad_t = []
        for ds in dates:
            c = eff.get((p["id"], ds))
            if not c or c.get("unavailable"):
                continue
            am, pm = c.get("am") or "", c.get("pm") or ""
            vals = {am, pm}
            if C_TREATMENT in vals:
                if vals & {C_MORNING, C_EVENING, C_BIG_NIGHT}:
                    bad_t.append(ds)
                elif not (am == C_TREATMENT and pm == C_TREATMENT):
                    bad_t.append(ds)
        if bad_t:
            add("nurse_treatment_mutex", "治疗班与APN/其他班次同日重复", p["id"], p["name"], bad_t,
                "%s 治疗班为全天白班，不得与早班/小夜/大夜同日重复或拆分半天（%s）" % (
                    p["name"], "、".join(rules.fmt_md(x) for x in bad_t)))
    with db.db() as conn:
        nb_rows_val = db.rows_to_dicts(conn.execute(
            "SELECT n.*, p.name AS person_name, p.title, p.category, p.status, p.nurse_level FROM ss_nurse_backup_daily n "
            "LEFT JOIN persons p ON p.id=n.person_id WHERE n.month=? ORDER BY n.work_date, n.slot_index", (month,)).fetchall())
    for r in nb_rows_val:
        ds_b = r.get("work_date") or ""
        if ds_b not in dates:
            continue
        op = p_by_id.get(r["person_id"])
        if op is None:
            op = {"id": r["person_id"], "name": r.get("person_name") or "", "title": r.get("title") or "",
                  "category": r.get("category") or "", "status": r.get("status") or "",
                  "nurse_level": r.get("nurse_level") or ""}
        if not (op.get("category") == "护士" and op.get("status") == "在岗"):
            add("nurse_backup_qualification", "护理备班资格不符", r["person_id"], op.get("name") or "", [ds_b],
                "%s %s 护理备班须由在岗护士担任（现任类别 %s / 状态 %s）" % (
                    op.get("name") or "", rules.fmt_md(ds_b), op.get("category") or "—", op.get("status") or "—"))
            continue
        c = eff.get((op["id"], ds_b))
        if c and not c.get("unavailable") and any(x in (C_MORNING, C_EVENING, C_BIG_NIGHT) for x in (c.get("am"), c.get("pm"))):
            add("nurse_backup_apn_mutex", "备班与APN班次同日冲突", op["id"], op.get("name") or "", [ds_b],
                "%s %s 当日已排「%s」，备班人员不得同时排早班/小夜/大夜 APN 三班" % (
                    op.get("name") or "", rules.fmt_md(ds_b), c.get("am") or c.get("pm") or "—"))

    # I. 二线轮值间隔
    try:
        interval = int(cfg.get("second_line_interval_weeks", 2) or 2)
    except Exception:
        interval = 2
    with db.db() as conn:
        sls = db.rows_to_dicts(conn.execute("SELECT s.*, p.name AS person_name FROM ss_second_line s JOIN persons p ON p.id=s.person_id WHERE s.month=? ORDER BY s.week_start", (month,)).fetchall())
    by_person = {}
    for r in sls:
        by_person.setdefault(r["person_id"], []).append(r)
    for pid, rows_ in by_person.items():
        for a, b in zip(rows_, rows_[1:]):
            gap = (db.parse_date(b["week_start"]) - db.parse_date(a["week_start"])).days // 7
            if gap < interval:
                add("second_line_interval", "二线轮值间隔不足", pid, rows_[0].get("person_name") or "", [b["week_start"]],
                    "%s 二线轮值间隔 %d 周，少于规则要求 %d 周" % (rows_[0].get("person_name") or "", gap, interval))

    # J. 教学与手术日互斥提示（非违规计数，仅提示；周三下午有手术的组）
    teachings = list_teaching_activities()
    surgeries = list_surgeries(active_only=True)
    surgery_keys = set((s["group_name"], int(s["weekday"])) for s in surgeries)
    for act in teachings:
        try:
            wd = int(act.get("weekday") or 0)
        except Exception:
            continue
        half_raw = act.get("half_day") or "下午"
        if half_raw not in ("下午", "全天"):
            continue
        act_dates = [d for d in dates if db.parse_date(d).weekday() == wd]
        if not act_dates:
            continue
        for grp in ("医疗一组", "医疗二组"):
            if (grp, wd) not in surgery_keys:
                continue
            has_surg = False
            for ds in act_dates:
                for p in persons:
                    if p.get("category") == "医生" and p.get("status") == "在岗" and (p.get("group_name") or "") == grp:
                        c = eff.get((p["id"], ds))
                        if c and not c.get("unavailable") and C_SURGERY in (c.get("am"), c.get("pm")):
                            has_surg = True
                            break
                if has_surg:
                    break
            if has_surg:
                notices.append({
                    "type": "teaching_mutex", "activity": act.get("name") or "教学", "group_name": grp,
                    "dates": list(act_dates),
                    "message": "%s %s 下午有手术安排，与「%s」互斥（教学冲突提示，请人工确认）" % (
                        rules.fmt_range(list(act_dates)), grp, act.get("name") or "教学"),
                })
    # K. 软约束：夜班公平性提醒（不阻断发布；仅提示）
    soft_violations = []
    if cfg.get("night_balance_enabled", True):
        for p in persons:
            if p.get("status") != "在岗" or p.get("category") not in ("护士", "医生"):
                continue
            if _is_total_resident(p):
                continue
            wk = {}
            for ds in dates:
                if _is_night_cell(p, eff.get((p["id"], ds))):
                    ws = _week_start(db.parse_date(ds)).isoformat()
                    wk.setdefault(ws, []).append(ds)
            for ws, dlist in sorted(wk.items()):
                if len(dlist) > 2:
                    wend = (db.parse_date(ws) + timedelta(days=6)).isoformat()
                    label = "大夜" if p["category"] == "护士" else "夜班"
                    soft_violations.append({
                        "rule": "night_balance", "rule_name": "夜班公平性提醒（软约束）",
                        "class": rules.RULE_CLASS_SOFT, "person_id": p["id"], "person_name": p["name"],
                        "dates": sorted(dlist), "date": dlist[0],
                        "message": "%s %s–%s 周%s %d 个，高于均衡建议（≤2 个）；软约束提醒，不阻断发布" % (
                            p["name"], rules.fmt_md(ws), rules.fmt_md(wend), label, len(dlist)),
                        "forced": False, "cell_keys": [(p["id"], x) for x in dlist],
                    })
    # 去重提示（合并重复）
    uniq = []
    seen_n = set()
    for n in notices:
        key = (n.get("type"), n.get("activity"), n.get("group_name"), n.get("message"))
        if key not in seen_n:
            seen_n.add(key)
            n = dict(n)
            n["class"] = rules.rule_class(n.get("type")) if n.get("type") == "teaching_mutex" else rules.RULE_CLASS_INFO
            uniq.append(n)
    return {"violations": violations, "soft_violations": soft_violations, "notices": uniq,
            "classification": rules.get_rule_classification()}


def validate_month(month, cells=None, cfg=None):
    if cells is None:
        cells = _load_cells(month)
    return validate_cells(month, cells, cfg=cfg)


def get_violations(month):
    return validate_month(month)["violations"]


def get_teaching_notices(month):
    return validate_month(month).get("notices") or []


def get_soft_violations(month):
    return validate_month(month).get("soft_violations") or []


def get_rule_classification():
    """统一规则分类表（硬约束 / 软约束 / 提示项）。"""
    return rules.get_rule_classification()


def get_hard_violations(month, only_unforced=True):
    vs = validate_month(month)["violations"]
    return [v for v in vs if rules.is_hard_rule(v.get("rule")) and ((not v.get("forced")) if only_unforced else True)]


# ---------------------------------------------------------------------------
# 第 4 步：人工调整（支持半天粒度 / 夜间；实时校验 / 强制留痕）
# ---------------------------------------------------------------------------
def _slot_keys(slot):
    if slot == "上午":
        return ["am"]
    if slot == "下午":
        return ["pm"]
    if slot == "夜间":
        return ["night"]
    return ["am", "pm"]


def edit_shift_options(category, person=None):
    if person is not None and is_surgery_follow(person):
        if category == "医生":
            return {"上午": [C_SURGERY_FOLLOW, C_CLINIC, C_DEFAULT, C_REST],
                    "下午": [C_SURGERY_FOLLOW, C_CLINIC, C_DEFAULT, C_REST],
                    "夜间": ["无"],
                    "全天": [C_SURGERY_FOLLOW, C_CLINIC, C_DEFAULT, C_REST]}
        return {"上午": [C_SURGERY_FOLLOW, C_MORNING, C_EVENING, C_BIG_NIGHT, C_REST],
                "下午": [C_SURGERY_FOLLOW, C_MORNING, C_EVENING, C_BIG_NIGHT, C_REST],
                "夜间": ["无"],
                "全天": [C_SURGERY_FOLLOW, C_MORNING, C_EVENING, C_BIG_NIGHT, C_REST]}
    if category == "医生":
        return {"上午": [C_DEFAULT, C_CLINIC, C_SURGERY, C_TEACH, C_FIRST, C_REST],
                "下午": [C_DEFAULT, C_CLINIC, C_SURGERY, C_TEACH, C_FIRST, C_REST],
                "夜间": ["无", C_NIGHT, C_EMERG],
                "全天": [C_DEFAULT, C_CLINIC, C_SURGERY, C_TEACH, C_FIRST, C_REST]}
    if category == "护士":
        opts = [C_MORNING, C_EVENING, C_BIG_NIGHT, C_TREATMENT, C_REST]
        return {"上午": opts, "下午": opts, "夜间": ["无"], "全天": opts}
    return {"上午": [C_DEFAULT, C_FOLLOW_S, C_FOLLOW_C, C_ASSIST_T, C_REST],
            "下午": [C_DEFAULT, C_FOLLOW_S, C_FOLLOW_C, C_ASSIST_T, C_REST],
            "夜间": ["无"],
            "全天": [C_DEFAULT, C_FOLLOW_S, C_FOLLOW_C, C_ASSIST_T, C_REST]}


def _apply_code_to_cell(cell, slot, new_code):
    keys = _slot_keys(slot)
    if slot == "夜间":
        cell["night"] = "" if new_code in ("无", "") else new_code
    elif slot in ("上午", "下午"):
        cell[keys[0]] = new_code
    else:
        cell["am"] = new_code
        cell["pm"] = new_code
        if new_code in (C_NIGHT, C_EMERG):
            cell["night"] = new_code


def _validate_edit(month, cells, pid, ds, slot, new_code):
    p = db.get_person(pid)
    if p is None or p.get("status") != "在岗":
        return {"ok": False, "msg": "仅可调整在岗人员排班。"}
    avail = availability_map(month)
    if (pid, ds) in avail:
        e = avail[(pid, ds)]
        return {"ok": False, "msg": "%s %s 为「%s」（%s），不可排班；请先撤销/调整%s。" % (
            p["name"], rules.fmt_md(ds), e.get("label"), e.get("reason"), e.get("source"))}
    if ds not in month_grid_dates(month):
        return {"ok": False, "msg": "日期不在本月排班范围内。"}
    before_cells = {k: dict(v) for k, v in cells.items()}
    after_cells = {k: dict(v) for k, v in cells.items()}
    c = after_cells.get((pid, ds))
    if c is None:
        return {"ok": False, "msg": "该人员当日排班记录不存在。"}
    old_val = c.get("pm" if slot == "下午" else ("am" if slot == "上午" else ("night" if slot == "夜间" else "am"))) or "—"
    _apply_code_to_cell(c, slot, new_code)
    # 同步医助跟随（如调整影响医疗组手术/门诊/教学）
    _recompute_assistants_in_cells(month, after_cells)
    before_v = validate_cells(month, before_cells)["violations"]
    after_v = validate_cells(month, after_cells)["violations"]
    old_sigs = set()
    for v in before_v:
        for d in v.get("dates") or []:
            old_sigs.add((v["rule"], int(v.get("person_id") or 0), d))
    relevant = []
    for v in after_v:
        if v.get("forced"):
            continue
        keys = [(v["rule"], int(v.get("person_id") or 0), d) for d in (v.get("dates") or [])]
        if any(k not in old_sigs for k in keys):
            relevant.append(v)
    return {"ok": True, "old": old_val, "new": new_code, "old_cell": before_cells.get((pid, ds)), "cell": c,
            "relevant": relevant, "before_count": len(before_v), "after_count": len(after_v),
            "person": p, "date": ds}


def preview_edit(month, person_id, work_date, slot, new_code):
    cells = _load_cells(month)
    return _validate_edit(month, cells, person_id, work_date, slot, new_code)


def _recompute_assistants_in_cells(month, cells):
    """人工调整后重算医助跟随（手术日跟台 / 门诊日跟诊 / 教学日助教）。"""
    persons = db.get_persons()
    avail = availability_map(month)
    dates = month_dates(month)
    assistants = [p for p in persons if p.get("category") == "医助" and p.get("status") == "在岗"]
    doctors_all = [p for p in persons if p.get("category") == "医生" and p.get("status") == "在岗"]
    for a in assistants:
        target = a.get("follow_target") or a.get("group_name") or ""
        if target in ("医疗一组", "医疗二组"):
            fdocs = [d for d in doctors_all if (d.get("group_name") or "") == target]
        elif target:
            fdocs = [d for d in doctors_all if d["name"] == target]
        else:
            fdocs = doctors_all
        for d in dates:
            ds = d.isoformat()
            c = cells.get((a["id"], ds))
            if c is None:
                continue
            if (a["id"], ds) in avail:
                c["am"] = C_REST; c["pm"] = C_REST; c["night"] = ""
                continue
            has_s = has_c = has_t = False
            for dp in fdocs:
                dc = cells.get((dp["id"], ds)) or {}
                day = [dc.get("am"), dc.get("pm")]
                if C_SURGERY in day:
                    has_s = True
                if C_CLINIC in day:
                    has_c = True
                if C_TEACH in day:
                    has_t = True
            code = C_FOLLOW_S if has_s else (C_FOLLOW_C if has_c else (C_ASSIST_T if has_t else (C_DEFAULT if d.weekday() < 5 else C_REST)))
            c["am"] = code; c["pm"] = code; c["night"] = ""


def apply_edit(month, person_id, work_date, slot, new_code, operator, forced=False, reason=""):
    if operator not in ("科主任", "护士长", "郑凯文", "郑丽华", "吴雅芳"):
        # 保留审核人 + 分管排班人（副主任 / N3）可改；普通人员拒绝
        if not (operator in APPROVERS):
            return {"ok": False, "msg": "仅科主任 / 护士长（或授权排班人）可人工调整排班。"}
    p = db.get_person(person_id)
    if p is None:
        return {"ok": False, "msg": "人员不存在。"}
    cells = _load_cells(month)
    pv = _validate_edit(month, cells, person_id, work_date, slot, new_code)
    if not pv.get("ok"):
        return pv
    relevant = pv.get("relevant") or []
    reason = (reason or "").strip()
    if relevant and not forced:
        return {"ok": False, "msg": "修改后新增/涉及 %d 处违规，请填写理由后选择「强制排班」。" % len(relevant), "relevant": relevant}
    if relevant and forced and not reason:
        return {"ok": False, "msg": "强制排班必须填写理由。", "relevant": relevant}
    # 应用
    after_cells = {k: dict(v) for k, v in cells.items()}
    c = after_cells[(person_id, work_date)]
    _apply_code_to_cell(c, slot, new_code)
    _recompute_assistants_in_cells(month, after_cells)
    _save_cells(month, after_cells, operator)
    _sync_schedule_rows(month, after_cells, operator, create_draft=False)
    forced_actual = bool(relevant and forced)
    if forced_actual:
        now = db.now_str()
        with db.db() as conn:
            for v in relevant:
                for d in (v.get("dates") or []):
                    conn.execute("INSERT INTO ss_forced_rules (month, rule, person_id, work_date, reason, operator, created_at) VALUES (?,?,?,?,?,?,?)",
                                 (month, v["rule"], int(v.get("person_id") or 0), d, reason, operator, now))
            # 该人员确认状态重置为待确认（若已发布）
            if get_schedule_status(month) == "published":
                conn.execute("UPDATE schedule_confirmations SET status='待确认', updated_at=? WHERE month=? AND person_id=?",
                             (now, month, person_id))
        db.add_log(operator, "排班", "排班人工调整（强制）", target="%s 智能排班 · %s %s %s" % (month, p["name"], rules.fmt_md(work_date), slot),
                   old_value=pv["old"], new_value=new_code, forced=True, reason=reason,
                   detail="强制理由：%s；涉及违规：%s" % (reason, "；".join(v["message"] for v in relevant)))
    else:
        db.add_log(operator, "排班", "排班人工调整", target="%s 智能排班 · %s %s %s" % (month, p["name"], rules.fmt_md(work_date), slot),
                   old_value=pv["old"], new_value=new_code,
                   detail="校验通过；半日/夜间粒度人工改班并同步医助跟随")
    if get_schedule_status(month) == "published":
        with db.db() as conn:
            conn.execute("UPDATE schedule_confirmations SET status='待确认', updated_at=? WHERE month=? AND person_id=?",
                         (db.now_str(), month, person_id))
    return {"ok": True, "forced": forced_actual, "relevant": relevant, "old": pv["old"], "new": new_code}


# ---------------------------------------------------------------------------
# 调班申请：双人互换 + 自动合规校验 + 可强制留痕
# ---------------------------------------------------------------------------
def _swap_cells(cells, pa, pb, ds):
    ka = (pa, ds); kb = (pb, ds)
    if ka not in cells or kb not in cells:
        return False
    cells[ka], cells[kb] = cells[kb], cells[ka]
    return True


def preview_swap(month, person_a, person_b, work_date):
    pa = db.get_person(person_a); pb = db.get_person(person_b)
    if pa is None or pb is None:
        return {"ok": False, "msg": "请选择两位人员。"}
    if person_a == person_b:
        return {"ok": False, "msg": "双人互换须选择两位不同人员。"}
    if pa.get("category") != pb.get("category"):
        return {"ok": False, "msg": "仅支持同类别人员双人互换。"}
    if pa.get("status") != "在岗" or pb.get("status") != "在岗":
        return {"ok": False, "msg": "仅支持在岗人员调班。"}
    if work_date not in month_grid_dates(month):
        return {"ok": False, "msg": "日期不在本月排班范围内。"}
    cells = _load_cells(month)
    after = {k: dict(v) for k, v in cells.items()}
    if not _swap_cells(after, person_a, person_b, work_date):
        return {"ok": False, "msg": "当日排班记录不存在。"}
    before_v = validate_cells(month, cells)["violations"]
    after_v = validate_cells(month, after)["violations"]
    old_sigs = set((v["rule"], int(v.get("person_id") or 0), d) for v in before_v for d in (v.get("dates") or []))
    relevant = [v for v in after_v if not v.get("forced") and any((v["rule"], int(v.get("person_id") or 0), d) not in old_sigs for d in (v.get("dates") or []))]
    old_a = cells.get((person_a, work_date)); old_b = cells.get((person_b, work_date))
    return {"ok": True, "person_a": pa, "person_b": pb, "date": work_date, "old_a": old_a, "old_b": old_b,
            "relevant": relevant, "before_count": len(before_v), "after_count": len(after_v),
            "cells": after}


def apply_swap(month, person_a, person_b, work_date, operator, forced=False, reason="", relevant=None):
    if operator not in APPROVERS:
        return {"ok": False, "msg": "调班申请审核确认由科主任 / 护士长办理。"}
    pa = db.get_person(person_a); pb = db.get_person(person_b)
    if pa is None or pb is None:
        return {"ok": False, "msg": "人员不存在。"}
    pv = preview_swap(month, person_a, person_b, work_date)
    if not pv.get("ok"):
        return pv
    relevant = pv["relevant"]
    reason = (reason or "").strip()
    if relevant and not forced:
        return {"ok": False, "msg": "互换后涉及违规，须选择强制调班并填写理由。", "relevant": relevant}
    if relevant and forced and not reason:
        return {"ok": False, "msg": "强制调班必须填写理由。", "relevant": relevant}
    cells = pv["cells"]
    _save_cells(month, cells, operator)
    _sync_schedule_rows(month, cells, operator, create_draft=False)
    forced_actual = bool(relevant and forced)
    now = db.now_str()
    if forced_actual:
        with db.db() as conn:
            for v in relevant:
                for d in (v.get("dates") or []):
                    conn.execute("INSERT INTO ss_forced_rules (month, rule, person_id, work_date, reason, operator, created_at) VALUES (?,?,?,?,?,?,?)",
                                 (month, v["rule"], int(v.get("person_id") or 0), d, reason, operator, now))
    with db.db() as conn:
        if get_schedule_status(month) == "published":
            for pid_ in (person_a, person_b):
                conn.execute("UPDATE schedule_confirmations SET status='待确认', updated_at=? WHERE month=? AND person_id=?",
                             (now, month, pid_))
        db.add_log(operator, "排班", "调班申请（双人互换·强制）" if forced_actual else "调班申请（双人互换）",
                   target="%s 智能排班 · %s %s ⇄ %s %s" % (month, rules.fmt_md(work_date), pa["name"], pb["name"], rules.fmt_md(work_date)),
                   old_value="%s：%s/%s；%s：%s/%s" % (pa["name"], (pv["old_a"] or {}).get("am"), (pv["old_a"] or {}).get("pm"),
                                                       pb["name"], (pv["old_b"] or {}).get("am"), (pv["old_b"] or {}).get("pm")),
                   new_value="已互换整日排班（含上午/下午/夜间）", forced=forced_actual, reason=reason,
                   detail="双人互换自动合规校验：" + ("；".join(v["message"] for v in relevant) if relevant else "校验通过，无新增违规"), conn=conn)
    return {"ok": True, "forced": forced_actual, "relevant": relevant}


# ---------------------------------------------------------------------------
# 请休假替班联动（新排班路径）
# ---------------------------------------------------------------------------
def assignments_for_leave(person_id, ds):
    """返回某人在某日的实际工作班次列表（智能排班双周周期；含白天+夜间双班拆分为多个 target）。"""
    key = managed_key_for_date(ds)
    p = db.get_person(person_id)
    if p is None or p.get("status") != "在岗":
        return []
    cells = _load_cells(key)
    avail = availability_map(key)
    eff = _effective_cell(cells, avail, person_id, ds)
    if eff.get("unavailable"):
        return []
    scope = "双周" if _is_period_key(key) else "月度"
    pkey = key if _is_period_key(key) else ""
    out = []
    group = p.get("group_name") or ""

    def _add(shift):
        out.append({"work_date": ds, "shift": shift, "group_name": group, "scope": scope, "period_key": pkey, "month": key})

    am, pm, night = eff.get("am") or "", eff.get("pm") or "", eff.get("night") or ""
    if p["category"] == "医生":
        if _is_total_resident(p):
            pass
        if am == C_FIRST or pm == C_FIRST:
            _add(C_FIRST)
        if am == C_CLINIC or pm == C_CLINIC:
            if C_FIRST not in [x["shift"] for x in out]:
                _add("门诊日")
        if am == C_SURGERY or pm == C_SURGERY:
            if not any(x["shift"] in (C_FIRST, "门诊日") for x in out):
                _add("手术日")
        if am == C_TEACH or pm == C_TEACH:
            if not any(x["shift"] in (C_FIRST, "门诊日", "手术日") for x in out):
                _add("教学")
        if am == C_SURGERY_FOLLOW or pm == C_SURGERY_FOLLOW:
            if not any(x["shift"] in (C_FIRST, "门诊日", "手术日", "教学") for x in out):
                _add(C_SURGERY_FOLLOW)
        if night in (C_NIGHT, C_EMERG):
            _add(night)
    elif p["category"] == "护士":
        vals = {am, pm}
        if C_MORNING in vals:
            _add("A")
        elif C_EVENING in vals:
            _add("P")
        elif C_BIG_NIGHT in vals:
            _add("N")
        elif C_TREATMENT in vals:
            _add(C_TREATMENT)
    else:
        vals = {am, pm}
        for code in (C_FOLLOW_S, C_FOLLOW_C, C_ASSIST_T):
            if code in vals:
                _add(code)
                break
    # 去重
    seen = set(); uniq = []
    for x in out:
        k = (x["work_date"], x["shift"])
        if k not in seen:
            seen.add(k); uniq.append(x)
    return uniq


def preview_substitution(gap, recipient_id):
    if gap is None:
        return {"ok": False, "msg": "替班缺口不存在。"}
    if gap.get("status") != "待替班":
        return {"ok": False, "msg": "该缺口已补齐。"}
    rec = db.get_person(recipient_id); orig = db.get_person(gap["person_id"])
    if rec is None or orig is None:
        return {"ok": False, "msg": "人员不存在。"}
    if rec["id"] == orig["id"]:
        return {"ok": False, "msg": "不能指定请假本人替班。"}
    if rec["category"] != orig["category"]:
        return {"ok": False, "msg": "仅支持同类别人员替班。"}
    if rec["status"] != "在岗":
        return {"ok": False, "msg": "%s 当前状态为「%s」，不能替班。" % (rec["name"], rec["status"])}
    month = gap["month"]; ds = gap["gap_date"]
    avail = availability_map(month)
    if (rec["id"], ds) in avail:
        e = avail[(rec["id"], ds)]
        return {"ok": False, "msg": "%s 当日为「%s」（%s），不能替班。" % (rec["name"], e.get("label"), e.get("reason"))}
    cells = _load_cells(month)
    after = {k: dict(v) for k, v in cells.items()}
    orig_cell = after.get((orig["id"], ds)); rec_cell = after.get((rec["id"], ds))
    old_orig = (orig_cell or {}).get("am") or (orig_cell or {}).get("pm") or "休"
    old_rec = (rec_cell or {}).get("am") or (rec_cell or {}).get("pm") or "休"
    if orig_cell is not None:
        orig_cell["am"] = C_REST; orig_cell["pm"] = C_REST; orig_cell["night"] = ""
        orig_cell["group_name"] = orig.get("group_name") or orig_cell.get("group_name") or ""
    if rec_cell is None:
        rec_cell = {"am": C_REST, "pm": C_REST, "night": "", "group_name": rec.get("group_name") or ""}
        after[(rec["id"], ds)] = rec_cell
    # 替班：替班人按被替班次所属组别写回（跨组替班时考勤显示替班人实际所在组别）
    rec_cell["group_name"] = gap.get("group_name") or orig.get("group_name") or rec_cell.get("group_name") or rec.get("group_name") or ""
    shift = gap.get("shift") or ""
    if orig["category"] == "护士":
        map_code = {"A": C_MORNING, "P": C_EVENING, "N": C_BIG_NIGHT}.get(shift, shift)
        rec_cell["am"] = map_code; rec_cell["pm"] = map_code; rec_cell["night"] = ""
    elif orig["category"] == "医生":
        if shift in (C_NIGHT, C_EMERG):
            rec_cell["night"] = shift
        elif shift == C_FIRST:
            rec_cell["am"] = C_FIRST; rec_cell["pm"] = C_FIRST
        elif shift == "门诊日":
            rec_cell["am"] = C_CLINIC; rec_cell["pm"] = C_CLINIC
        elif shift == "手术日":
            rec_cell["am"] = C_SURGERY; rec_cell["pm"] = C_SURGERY
        elif shift == "教学":
            rec_cell["am"] = C_TEACH; rec_cell["pm"] = C_TEACH
        elif shift in (C_BIG_NIGHT,):
            rec_cell["am"] = C_BIG_NIGHT; rec_cell["pm"] = C_BIG_NIGHT
        else:
            rec_cell["am"] = shift; rec_cell["pm"] = shift
    else:
        rec_cell["am"] = shift; rec_cell["pm"] = shift; rec_cell["night"] = ""
    _recompute_assistants_in_cells(month, after)
    before_v = validate_cells(month, cells)["violations"]
    after_v = validate_cells(month, after)["violations"]
    old_sigs = set((v["rule"], int(v.get("person_id") or 0), d) for v in before_v for d in (v.get("dates") or []))
    relevant = [v for v in after_v if not v.get("forced") and any((v["rule"], int(v.get("person_id") or 0), d) not in old_sigs for d in (v.get("dates") or []))]
    return {"ok": True, "gap": gap, "orig": orig, "rec": rec, "orig_old": old_orig, "rec_old": old_rec,
            "rec_old_group": rec.get("group_name") or "", "new_shift": shift, "new_group": gap.get("group_name") or "",
            "relevant": relevant, "before_count": len(before_v), "after_count": len(after_v),
            "schedule_status": get_schedule_status(month), "cells": after}


def confirm_substitution(gap_id, recipient_id, mode, reason, forced, operator):
    try:
        import leave as _lv_mod
        gap = _lv_mod.get_gap(gap_id)
    except Exception:
        gap = None
    if gap is None:
        return {"ok": False, "msg": "替班缺口不存在。"}
    orig = db.get_person(gap["person_id"])
    required_role = "护士长" if (orig is not None and orig["category"] == "护士") else "科主任"
    if operator != required_role:
        return {"ok": False, "msg": "须由%s审核确认" % required_role}
    reason = (reason or "").strip()
    pv = preview_substitution(gap, recipient_id)
    if not pv.get("ok"):
        return pv
    relevant = pv["relevant"]
    need_force = len(relevant) > 0
    if need_force and not forced:
        return {"ok": False, "msg": "预演校验存在违规，必须填写理由后强制确认。", "relevant": relevant}
    if need_force and not reason:
        return {"ok": False, "msg": "强制替班必须填写理由。", "relevant": relevant}
    forced_actual = bool(need_force and forced)
    month = gap["month"]; ds = gap["gap_date"]; orig_p = pv["orig"]; rec = pv["rec"]
    after = pv["cells"]
    now = db.now_str()
    # 替班写回（ss_rows + schedule_rows）、缺口状态与替班日志同事务提交；失败整体回滚并明确报错
    try:
        with db.db() as conn:
            _save_cells(month, after, operator, conn=conn)
            _sync_schedule_rows(month, after, operator, create_draft=False, conn=conn)
            if forced_actual:
                for v in relevant:
                    for d in (v.get("dates") or []):
                        conn.execute("INSERT INTO ss_forced_rules (month, rule, person_id, work_date, reason, operator, created_at) VALUES (?,?,?,?,?,?,?)",
                                     (month, v["rule"], int(v.get("person_id") or 0), d, reason, operator, now))
            conn.execute(
                "UPDATE substitution_gaps SET status='已补齐', filled_by=?, filled_time=?, fill_mode=?, fill_reason=?, fill_forced=?, operator=? WHERE id=?",
                (rec["id"], now, mode, reason, 1 if forced_actual else 0, operator, gap_id))
            if get_schedule_status(month) == "published":
                for pid_ in (orig_p["id"], rec["id"]):
                    conn.execute("UPDATE schedule_confirmations SET status='待确认', updated_at=? WHERE month=? AND person_id=?",
                                 (now, month, pid_))
            db.add_log(operator, "替班", "替班确认（强制）" if forced_actual else "替班确认",
                       target="%s %s %s 班（%s）" % (ds, gap.get("group_name") or "", gap["shift"], rules.fmt_md(ds)),
                       old_value="%s：%s；%s：原 %s" % (orig_p["name"], pv["orig_old"], rec["name"], pv["rec_old"]),
                       new_value="%s：休；%s：%s（%s，替班方式：%s）" % (orig_p["name"], rec["name"], gap["shift"], gap.get("group_name") or "", mode),
                       forced=forced_actual, reason=reason,
                       detail=("违规：" + "；".join(v["message"] for v in relevant)) if relevant else "校验通过，无新增违规", conn=conn)
    except Exception as e:
        try:
            db.add_log(operator, "替班", "替班确认失败", target="%s %s %s" % (ds, gap.get("group_name") or "", gap["shift"]),
                       new_value="写回失败（已回滚）", detail=str(e))
        except Exception:
            pass
        return {"ok": False, "msg": "替班写回失败，排班未变更：%s" % e, "relevant": relevant}
    # 替班后显式按最新正式排班重判双方考勤（不再静默吞掉异常）
    try:
        import attendance as att_mod
        att_res = att_mod.rejudge_substitution(ds, [orig_p["id"], rec["id"]], operator)
    except Exception as e:
        att_res = {"ok": False, "msg": "替班考勤重判失败：%s" % e}
    if not att_res.get("ok"):
        try:
            db.add_log(operator, "考勤", "替班考勤重判失败", target="%s %s / %s" % (ds, orig_p["name"], rec["name"]),
                       new_value="排班与替班日志已写入，考勤重判失败", detail=att_res.get("msg") or "")
        except Exception:
            pass
        return {"ok": False, "msg": "替班排班已写回并留痕，但考勤重判失败：%s（请在考勤页重新判定）" % (att_res.get("msg") or ""),
                "forced": forced_actual, "relevant": relevant, "partial": True}
    return {"ok": True, "forced": forced_actual, "relevant": relevant, "attendance": att_res.get("results")}


# ---------------------------------------------------------------------------
# 发布后：临时公务外出登记（冲突检测 → 生成缺口 → 调班流程）
# ---------------------------------------------------------------------------
def add_outing_record(person_id, outing_type, start_date, end_date, detail, operator):
    if operator not in APPROVERS:
        return {"ok": False, "msg": "仅审核人（科主任 / 护士长）可登记公务外出。"}
    p = db.get_person(person_id)
    if p is None:
        return {"ok": False, "msg": "人员不存在。"}
    try:
        sd = db.parse_date(start_date); ed = db.parse_date(end_date)
    except Exception:
        return {"ok": False, "msg": "日期格式无效。"}
    if ed < sd:
        return {"ok": False, "msg": "结束日期不能早于开始日期。"}
    if (ed - sd).days + 1 > 60:
        return {"ok": False, "msg": "单次登记天数不能超过 60 天。"}
    if outing_type not in ("外出开会", "外出学习", "公务出差", "其他公务外出"):
        outing_type = "外出开会"
    detail = (detail or "").strip()
    now = db.now_str()
    # 先检测冲突（在写入外出登记之前，否则可用性会立即覆盖原排班）
    conflicts = []
    d = sd
    while d <= ed:
        ds = d.isoformat(); month = managed_key_for_date(ds)
        if _load_cells(month):
            for sh in assignments_for_leave(person_id, ds):
                conflicts.append({"month": sh.get("month") or month, "gap_date": ds, "shift": sh["shift"], "group_name": sh["group_name"]})
        d += timedelta(days=1)
    with db.db() as conn:
        cur = conn.execute(
            "INSERT INTO business_outings (person_id, kind, outing_type, start_date, end_date, detail, status, registered_by, created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            (person_id, "公务外出", outing_type, sd.isoformat(), ed.isoformat(), detail, "有效", operator, now))
        outing_id = cur.lastrowid
        db.add_log(operator, "排班", "登记公务外出", target="%s · %s · %s~%s" % (p["name"], outing_type, sd.isoformat(), ed.isoformat()),
                   new_value="公务外出/%s" % outing_type, detail="登记人：%s；说明：%s；共 %d 天" % (operator, detail or "无", (ed - sd).days + 1), conn=conn)
    gaps_n = 0
    for c in conflicts:
        month = c["month"]; ds = c["gap_date"]
        with db.db() as conn:
            ex = conn.execute("SELECT id FROM substitution_gaps WHERE person_id=? AND month=? AND gap_date=? AND shift=? AND status='待替班'",
                              (person_id, month, ds, c["shift"])).fetchone()
            if ex is not None:
                continue
            _scope = "双周" if _is_period_key(month) else "月度"
            _pkey = month if _is_period_key(month) else ""
            conn.execute(
                "INSERT INTO substitution_gaps (leave_id, person_id, month, gap_date, shift, group_name, required_level, status, created_at, scope, period_key, outing_id) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (None, person_id, month, ds, c["shift"], c["group_name"], _required_level(p, c["shift"]), "待替班", now, _scope, _pkey, outing_id))
        gaps_n += 1
    if conflicts:
        db.add_log(operator, "排班", "外出冲突检测", target="%s · %s" % (p["name"], "、".join(sorted(set(c["gap_date"] for c in conflicts))[:12])),
                   new_value="检测到 %d 处已排班冲突，已生成待替班缺口触发调班" % len(conflicts),
                   detail="冲突班次：" + "；".join("%s %s %s" % (c["gap_date"], c["shift"], c["group_name"]) for c in conflicts[:12]))
    return {"ok": True, "outing_id": outing_id, "conflicts": conflicts, "gaps": gaps_n}


def _required_level(person, shift):
    if person is None:
        return ""
    if is_surgery_follow(person):
        return "手术跟班团队"
    if person.get("category") == "护士":
        return "N2 及以上护理（同组带教能力）"
    if person.get("category") == "医生":
        if shift in (C_NIGHT, C_EMERG, C_SECOND):
            return "主治医师及以上"
        return "同类别医生"
    return "同类别医助"


# ---------------------------------------------------------------------------
# 第 5 步：发布 / 全体确认追踪 / 一键提醒
# ---------------------------------------------------------------------------
def _violation_brief(v):
    return "%s｜%s｜%s｜%s" % (
        v.get("rule") or "", v.get("rule_name") or "", v.get("person_name") or "—",
        "、".join(rules.fmt_md(x) for x in (v.get("dates") or [])) or (v.get("date") or "—"))


def _publish_msg_for_block(hard_unforced, hard_forced=()):
    n0 = [v for v in hard_unforced if v.get("rule") == "n0_night_needs_n2"]
    lines = ["[%s] %s：%s" % (rules.rule_class(v.get("rule")), v.get("rule_name") or v.get("rule"),
                             v.get("message") or "") for v in hard_unforced]
    if n0:
        names = "、".join(sorted(set(v.get("person_name") or "" for v in n0)))
        bad_dates = sorted(set(d for v in n0 for d in (v.get("dates") or [])))
        head = "存在未修正的护士能级违规：%s 单独大夜无同组 N2+ 带教（%s）；" % (
            names or "N0 护士", "、".join(rules.fmt_md(x) for x in bad_dates[:8]))
    else:
        head = ""
    msg = "%s存在未处理硬违规 %d 项：%s；修正前不可发布。如确需强制发布，必须逐项填写理由、记录操作人/时间/违规明细并二次确认。" % (
        head, len(hard_unforced), "；".join(lines[:8]) + ("…" if len(lines) > 8 else ""))
    return msg


def publish_month(month, operator, confirm_forced=False):
    """发布正式排班（智能双周/月度）：所有硬违规必须修正后才能发布。
    - 存在未处理硬违规：直接拒绝（blocking 返回全部硬违规），不得绕过；
    - 已逐项强制留痕的硬违规（如人工强制排班/调班，已记录理由/操作人/时间）：须 confirm_forced=True 二次确认后发布；
    - 软约束、提示项不阻断正常发布。"""
    if operator not in APPROVERS:
        return {"ok": False, "msg": "发布正式排班由科主任 / 护士长办理。"}
    if not int(get_flow_state(month).get("duty_generated") or 0):
        return {"ok": False, "msg": "请先完成第 3 步：轮班生成。"}
    if get_schedule_status(month) == "published":
        return {"ok": False, "msg": "该月排班已经发布，无需重复发布。"}
    now = db.now_str()
    val = validate_month(month)
    vs = val["violations"]
    soft = val.get("soft_violations") or []
    hard_unforced = [v for v in vs if rules.is_hard_rule(v.get("rule")) and not v.get("forced")]
    hard_forced = [v for v in vs if rules.is_hard_rule(v.get("rule")) and v.get("forced")]
    if hard_unforced:
        return {"ok": False, "blocking": hard_unforced, "hard_unforced": len(hard_unforced),
                "forced": len(hard_forced), "soft_violations": soft,
                "msg": _publish_msg_for_block(hard_unforced, hard_forced)}
    if hard_forced and not confirm_forced:
        return {"ok": False, "blocking": hard_forced, "need_confirm_forced": True,
                "hard_unforced": 0, "forced": len(hard_forced), "soft_violations": soft,
                "msg": "存在已逐项强制留痕的硬违规 %d 项，发布前须二次确认（请核对违规明细与强制理由后确认发布）。" % len(hard_forced)}
    persons = _in_pool_persons()
    forced_detail = "；".join("[%s]%s：%s（理由：%s，操作人：%s，时间：%s）" % (
        v.get("rule"), v.get("rule_name") or "", v.get("message") or "",
        v.get("forced_reason") or "", v.get("forced_by") or "", now) for v in hard_forced)
    with db.db() as conn:
        conn.execute("INSERT OR REPLACE INTO schedules_months (month, status, created_at, created_by, published_at, published_by) VALUES (?,?,?,?,?,?)",
                     (month, "published", now, operator, now, operator))
        conn.execute("DELETE FROM schedule_confirmations WHERE month=?", (month,))
        for p in persons:
            conn.execute("INSERT INTO schedule_confirmations (month, person_id, status, note, updated_at) VALUES (?,?,?,?,?)",
                         (month, p["id"], "待确认", "", now))
        db.add_log(operator, "排班", "发布正式排班（智能排班）", target="%s 智能排班" % month,
                   old_value="草稿", new_value="已发布",
                   detail="发布时未处理硬违规 0 处；已逐项强制留痕硬违规 %d 处；软约束提醒 %d 项（不阻断发布）；已推送 %d 人确认%s" % (
                       len(hard_forced), len(soft), len(persons),
                       ("；强制明细：" + forced_detail) if forced_detail else ""), conn=conn)
    _set_flow(month, step=5)
    return {"ok": True, "persons": len(persons), "unresolved": 0, "forced": len(hard_forced),
            "hard_unforced": 0, "soft_violations": soft,
            "soft_count": len(soft), "classification": rules.get_rule_classification()}


def force_publish_month(month, operator, reasons=None, confirm=False):
    """强制发布正式排班：仅针对未处理硬违规；必须逐项填写理由、二次确认，并记录操作人、时间、违规明细与逐项理由。
    软约束/提示项不进入强制清单，也不阻断发布。"""
    if operator not in APPROVERS:
        return {"ok": False, "msg": "发布正式排班由科主任 / 护士长办理。"}
    if not int(get_flow_state(month).get("duty_generated") or 0):
        return {"ok": False, "msg": "请先完成第 3 步：轮班生成。"}
    if get_schedule_status(month) == "published":
        return {"ok": False, "msg": "该月排班已经发布，无需重复发布。"}
    val = validate_month(month)
    vs = val["violations"]
    soft = val.get("soft_violations") or []
    hard_unforced = [v for v in vs if rules.is_hard_rule(v.get("rule")) and not v.get("forced")]
    if not hard_unforced:
        return {"ok": False, "msg": "当前无未处理硬违规，无需强制发布；请使用普通发布。", "hard_unforced": 0}
    reason_list = []
    if isinstance(reasons, dict):
        for i, v in enumerate(hard_unforced):
            r = reasons.get(v.get("signature"))
            if r is None:
                r = reasons.get(str(i))
            if r is None:
                r = reasons.get(i)
            reason_list.append((r or "").strip())
    elif isinstance(reasons, (list, tuple)):
        for i, v in enumerate(hard_unforced):
            reason_list.append((str(reasons[i]) if i < len(reasons) and reasons[i] is not None else "").strip())
    else:
        reason_list = [""] * len(hard_unforced)
    missing = []
    for i, v in enumerate(hard_unforced):
        if not reason_list[i]:
            missing.append({"index": i + 1, "rule": v.get("rule"), "rule_name": v.get("rule_name"),
                            "person_name": v.get("person_name"), "dates": v.get("dates") or [],
                            "message": v.get("message") or ""})
    if missing:
        return {"ok": False, "blocking": hard_unforced, "missing": missing,
                "msg": "强制发布必须逐项填写理由：共 %d 项未处理硬违规，缺少 %d 项理由（%s）。" % (
                    len(hard_unforced), len(missing),
                    "；".join("第%d项 %s %s" % (m["index"], m["rule_name"] or m["rule"], m["person_name"] or "") for m in missing[:6]))}
    if not confirm:
        return {"ok": False, "blocking": hard_unforced, "need_confirm": True,
                "msg": "强制发布必须二次确认：请核对 %d 项硬违规明细与逐项理由后勾选确认。" % len(hard_unforced)}
    now = db.now_str()
    existing_forced = _forced_keys(month)
    merged = dict(existing_forced)
    new_rows = []
    detail_parts = []
    for i, v in enumerate(hard_unforced):
        rule = v.get("rule") or ""
        pid0 = int(v.get("person_id") or 0)
        dlist = v.get("dates") or ([v.get("date")] if v.get("date") else [""])
        reason_i = reason_list[i]
        detail_parts.append("第%d项 [%s] %s｜%s｜%s｜%s｜违规明细：%s｜理由：%s" % (
            i + 1, rules.rule_class(rule), rule, v.get("rule_name") or "", v.get("person_name") or "—",
            "、".join(rules.fmt_md(x) for x in dlist) if dlist and dlist[0] else "—",
            v.get("message") or "", reason_i))
        for d in dlist:
            key = (rule, pid0, d)
            rec = {"reason": reason_i, "operator": operator, "created_at": now}
            if key not in existing_forced:
                new_rows.append({"rule": rule, "person_id": pid0, "work_date": d, "reason": reason_i,
                                 "operator": operator, "created_at": now})
            merged[key] = rec
    # 发布前校验：将所有逐项强制记录纳入后，必须不存在无强制留痕的未处理硬违规
    cells = _load_cells(month)
    post = validate_cells(month, cells, forced=merged)
    leftover = [v for v in post["violations"] if rules.is_hard_rule(v.get("rule")) and not v.get("forced")]
    if leftover:
        return {"ok": False, "blocking": leftover,
                "msg": "强制发布校验失败：仍有 %d 项硬违规未形成强制留痕，发布已取消。" % len(leftover)}
    persons = _in_pool_persons()
    detail_txt = "强制发布操作人：%s；时间：%s；未处理硬违规 %d 项已逐项填写理由并二次确认；软约束提醒 %d 项（不阻断发布）。" % (
        operator, now, len(hard_unforced), len(soft))
    try:
        with db.db() as conn:
            for row in new_rows:
                conn.execute(
                    "INSERT INTO ss_forced_rules (month, rule, person_id, work_date, reason, operator, created_at) VALUES (?,?,?,?,?,?,?)",
                    (month, row["rule"], row["person_id"], row["work_date"], row["reason"], row["operator"], row["created_at"]))
            conn.execute("INSERT OR REPLACE INTO schedules_months (month, status, created_at, created_by, published_at, published_by) VALUES (?,?,?,?,?,?)",
                         (month, "published", now, operator, now, operator))
            conn.execute("DELETE FROM schedule_confirmations WHERE month=?", (month,))
            for p in persons:
                conn.execute("INSERT INTO schedule_confirmations (month, person_id, status, note, updated_at) VALUES (?,?,?,?,?)",
                             (month, p["id"], "待确认", "", now))
            db.add_log(operator, "排班", "强制发布正式排班（智能排班）", target="%s 智能排班" % month,
                       old_value="草稿（未处理硬违规 %d 项）" % len(hard_unforced), new_value="已发布（强制发布）",
                       forced=1, reason="逐项理由见明细",
                       detail=detail_txt + "\n" + "\n".join(detail_parts), conn=conn)
    except Exception as e:
        try:
            db.add_log(operator, "排班", "强制发布正式排班失败（智能排班）", target="%s 智能排班" % month,
                       new_value="失败（已回滚）", detail=str(e))
        except Exception:
            pass
        return {"ok": False, "msg": "强制发布失败，排班未变更：%s" % e}
    _set_flow(month, step=5)
    # 发布后复核：确认无未强制留痕硬违规
    final = validate_month(month)
    final_unforced = [v for v in final["violations"] if rules.is_hard_rule(v.get("rule")) and not v.get("forced")]
    if final_unforced:
        # 极端保护：回退为草稿，不留未强制硬违规的已发布状态
        with db.db() as conn:
            conn.execute("UPDATE schedules_months SET status='draft', published_at='', published_by='' WHERE month=?", (month,))
            conn.execute("DELETE FROM schedule_confirmations WHERE month=?", (month,))
            db.add_log(operator, "排班", "强制发布后复核失败（回退草稿）", target="%s 智能排班" % month,
                       new_value="已回退为草稿", detail="发布后仍存在未强制留痕硬违规 %d 项" % len(final_unforced), conn=conn)
        return {"ok": False, "blocking": final_unforced, "msg": "发布后复核发现仍有未强制留痕硬违规，已回退为草稿。"}
    return {"ok": True, "persons": len(persons), "unresolved": 0, "forced": len(hard_unforced),
            "forced_rules": len(new_rows), "soft_count": len(soft), "soft_violations": soft,
            "forced_items": [{"index": i + 1, "rule": v.get("rule"), "rule_name": v.get("rule_name"),
                              "person_name": v.get("person_name"), "dates": v.get("dates") or [],
                              "message": v.get("message") or "", "reason": reason_list[i]}
                             for i, v in enumerate(hard_unforced)],
            "operator": operator, "published_at": now,
            "classification": rules.get_rule_classification()}


def get_confirmations(month):
    with db.db() as conn:
        return db.rows_to_dicts(conn.execute(
            "SELECT c.month, c.person_id, c.status, c.note, c.updated_at, p.name, p.category, p.title, p.group_name "
            "FROM schedule_confirmations c JOIN persons p ON p.id=c.person_id WHERE c.month=? ORDER BY p.id", (month,)).fetchall())


def confirm_own(month, person_id, operator):
    now = db.now_str()
    p = db.get_person(person_id)
    with db.db() as conn:
        old = conn.execute("SELECT status FROM schedule_confirmations WHERE month=? AND person_id=?", (month, person_id)).fetchone()
        old_status = old["status"] if old else "未发布"
        conn.execute("UPDATE schedule_confirmations SET status=?, updated_at=? WHERE month=? AND person_id=?",
                     ("已确认", now, month, person_id))
        db.add_log(operator or (p or {}).get("name") or "", "排班", "确认排班（智能排班）",
                   target="%s %s" % ((p or {}).get("name") or "", month), old_value=old_status, new_value="已确认", conn=conn)
    return {"ok": True}


def confirm_summary(month):
    confs = get_confirmations(month)
    return {"confirmed": [c["name"] for c in confs if c["status"] == "已确认"],
            "pending": [c["name"] for c in confs if c["status"] != "已确认"],
            "total": len(confs), "confs": confs}


def remind_unconfirmed(month, operator):
    if operator not in APPROVERS:
        return {"ok": False, "msg": "一键提醒未确认人员由审核人办理。"}
    s = confirm_summary(month)
    pending = s["pending"]
    if pending:
        db.add_log(operator, "排班", "一键提醒未确认人员（智能排班）", target="%s 智能排班" % month,
                   new_value="已提醒 %d 人：%s" % (len(pending), "、".join(pending)),
                   detail="未确认人员名单已推送（演示留痕）")
    return {"ok": True, "count": len(pending), "pending": pending}


# ---------------------------------------------------------------------------
# 支援派出：自动退出排班池
# ---------------------------------------------------------------------------
def on_person_dispatched(person_id, operator="", title=""):
    try:
        cur_m = db.current_month()
        with db.db() as conn:
            conn.execute("DELETE FROM ss_rows WHERE person_id=? AND month>=?", (person_id, cur_m))
            conn.execute("DELETE FROM ss_second_line WHERE person_id=? AND month>=?", (person_id, cur_m))
            conn.execute("DELETE FROM ss_nurse_backup WHERE person_id=? AND month>=?", (person_id, cur_m))
            conn.execute("DELETE FROM ss_nurse_backup_daily WHERE person_id=? AND month>=?", (person_id, cur_m))
            conn.execute("DELETE FROM schedule_confirmations WHERE person_id=? AND month>=?", (person_id, cur_m))
        db.add_log(operator or "系统", "排班", "支援派出退出排班池（智能排班）", target="人员 #%d · %s" % (person_id, title or ""),
                   new_value="已退出智能排班池（本月及以后移除排班）", detail="派遣支援派出自动退出排班池，看板/排班网格不再排入该人员")
    except Exception:
        pass
    return {"ok": True}


# ---------------------------------------------------------------------------
# 网格数据 / 导出 / 定位辅助
# ---------------------------------------------------------------------------
def is_managed_month(month):
    """该周期/月是否由智能排班管理（ss_rows 有记录）。"""
    try:
        with db.db() as conn:
            n = conn.execute("SELECT COUNT(*) FROM ss_rows WHERE month=?", (month,)).fetchone()[0]
        return int(n or 0) > 0
    except Exception:
        return False


def managed_key_for_date(ds):
    """给定日期返回其所属智能排班存储 key：优先双周周期，其次旧自然月；都没有则返回双周周期 key。"""
    try:
        pk = biweek.period_key_for(db.parse_date(ds))
    except Exception:
        pk = str(ds)[:7]
    if is_managed_month(pk):
        return pk
    ym = str(ds)[:7]
    if is_managed_month(ym):
        return ym
    return pk


def get_grid(month):
    """返回网格所需全部数据：persons/dates/cells(有效显示)/second_line/support/availability/violations/notices。"""
    persons = db.get_persons()
    in_pool = [p for p in persons if p.get("status") == "在岗"]
    # v0.55 医生排到医生里面、护士排到护士里面：按类别归位（原医助转岗的手术跟台团队随各自类别）
    def _pool_key(p):
        if p.get("category") == "医生":
            return (0, p["id"])
        if p.get("category") == "护士":
            return (1, p["id"])
        return (2, p["id"])
    in_pool = sorted(in_pool, key=_pool_key)
    support_persons = [p for p in persons if p.get("status") == "支援中"]
    dates = month_grid_dates(month)
    cells = _load_cells(month)
    avail = availability_map(month)
    eff = {}
    for p in in_pool:
        for ds in dates:
            eff[(p["id"], ds)] = _effective_cell(cells, avail, p["id"], ds)
    sl = _load_second_line(month)
    sl_dates = {}
    for d in dates:
        wd = db.parse_date(d)
        ws = _week_start(wd).isoformat()
        row = sl.get(ws)
        if row:
            op = db.get_person(row["person_id"])
            sl_dates[d] = {"person_id": row["person_id"], "name": (op or {}).get("name") or "", "title": (op or {}).get("title") or ""}
    nb = _load_nurse_backup(month)
    nb_dates = {}
    for d in dates:
        rows_ = nb.get(d) or []
        lst = []
        for row in rows_:
            op = db.get_person(row["person_id"])
            lst.append({"person_id": row["person_id"], "name": (op or {}).get("name") or "",
                        "title": (op or {}).get("title") or "", "nurse_level": (op or {}).get("nurse_level") or "",
                        "slot_index": row.get("slot_index", 0)})
        if lst:
            nb_dates[d] = lst
    val = validate_month(month) if cells else {"violations": [], "notices": []}
    return {
        "month": month, "persons": persons, "in_pool": in_pool, "support_persons": support_persons,
        "dates": dates, "cells": cells, "effective": eff, "second_line": sl_dates,
        "nurse_backup": nb_dates,
        "availability": availability_entries(month),
        "violations": val.get("violations") or [], "notices": val.get("notices") or [],
        "flow": get_flow_state(month), "status": get_schedule_status(month),
        "fixed_summary": _prepare_fixed(month)["fixed_summary"] if cells else {"clinics": [], "surgeries": [], "teachings": []},
    }


def export_rows(month):
    persons = db.get_persons()
    p_by_id = _p_by_id(persons)
    avail = availability_map(month)
    cells = _load_cells(month)
    val = validate_month(month) if cells else {"violations": []}
    bad = set()
    for v in val.get("violations") or []:
        for k in v.get("cell_keys") or []:
            bad.add(tuple(k))
    rows = []
    for ds in month_grid_dates(month):
        for p in persons:
            if p.get("status") != "在岗":
                continue
            c = _effective_cell(cells, avail, p["id"], ds)
            st = "违规" if ((p["id"], ds) in bad) else ("休假/外出" if c.get("unavailable") else "正常")
            rows.append({"日期": ds, "星期": WD_CN[db.parse_date(ds).weekday()], "姓名": p["name"], "类别": p["category"],
                         "职称": p.get("title") or "", "组别": p.get("group_name") or "",
                         "上午": c.get("am") or "", "下午": c.get("pm") or "", "夜间": c.get("night") or "",
                         "主班次": _main_shift_for(p, cells.get((p["id"], ds)) or {}, avail.get((p["id"], ds))),
                         "校验状态": st})
    return rows
