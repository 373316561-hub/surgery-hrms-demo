# -*- coding: utf-8 -*-
"""绩效分配：岗位工作量自动汇总 + 考勤扣分 + 质量加减分 → 自动系数草稿；人工调整、公示、申诉、导出。"""
import hashlib
import json

import pandas as pd

import db
import rules
import scheduler as sch
import attendance
import support
import biweek

PERF_STATUS_DRAFT = "草稿"
PERF_STATUS_PUBLIC = "已公示"

FORMULA_TEXT = (
    "医生工作量分 = 手术台次×2.0 + 门诊量(人次)×0.1 + 管床数×1.5 + 病历数×0.5；"
    "护士工作量分 = 护理工时×0.5 + 夜班数×4.0 + 质控分×0.4；"
    "医助工作量分 = 10 + 跟台次数×2.0 + 跟诊次数×2.0。"
    "绩效系数 = 1.00 + 0.30×(个人工作量分 − 岗位均值)÷岗位均值 + 0.02×质量加减分 − 0.01×考勤扣分（保留 3 位小数）。"
    "支援中人员：保留基本绩效（系数 1.00）+ 支援补贴（元/月），不按工作量计算。"
    "手术台次按已发布排班的实际手术日/手术跟班（跟班）日自动汇总；管床数、病历数、质控分为可复现的月度工作量数据（按人员+月份哈希推导，跨月稳定）；"
    "门诊量（门诊日×20 人次）、护理工时（早班/小夜/大夜/治疗班等非休班次×8h）、大夜数、治疗班次数、跟台/跟诊次数由已发布排班有效格子（上午/下午/夜间）自动计算；"
    "休假、外出、支援人员不错误计入正常出勤；考勤扣分来自考勤异常（核销/补卡通过后取消）。"
    "教学分（医生）= 带教规培学员数×2.0 + 授课课时×1.5，计入医生工作量分；"
    "仅主治及以上医师具备规培带教资格（档案中标注，带教规培学员数取档案发展记录，授课课时按当月教学活动主讲/主持场次×每次课时）。"
    "普通会诊分（医生）= 当日「一线」名下登记的普通会诊次数×1.5（白班时段内其他科室发起的普通会诊，计入医生工作量分）。"
    "绩效指标（手术台次、门诊量、管床数、病历数、护理工时、夜班数、质控分、跟台/跟诊次数、带教规培学员数、授课课时、普通会诊次数、质量加减分）支持审核人（科主任 / 护士长）人工调整：必填理由并留痕，系统按新指标重算工作量分、岗位均值与自动系数；其他人员仅可提交申诉，由审核人审核更改。"
)
METRIC_FIELDS = {
    "医生": [("surgery_count", "手术台次"), ("clinic_visits", "门诊量(人次)"), ("managed_beds", "管床数"),
             ("medical_records", "病历数"), ("teaching_trainees", "带教规培学员数"), ("teaching_hours", "授课课时"),
             ("consult_count", "普通会诊次数"), ("quality_adjust", "质量加减分")],
    "护士": [("nursing_hours", "护理工时(h)"), ("night_count", "夜班数"), ("quality_score", "质控分"),
             ("quality_adjust", "质量加减分")],
    "医助": [("follow_surgery", "跟台次数"), ("follow_clinic", "跟诊次数"), ("quality_adjust", "质量加减分")],
}
CATEGORY_ORDER = {"医生": 0, "护士": 1, "医助": 2}


def _stable_hash(text):
    return int(hashlib.md5(text.encode("utf-8")).hexdigest()[:12], 16)


def workload_seed(person, month):
    """可复现的月度工作量数据（跨月稳定）。"""
    h = _stable_hash("%s|%s|%s" % (person["id"], person["name"], month))
    title = person.get("title") or ""
    if person["category"] == "医生":
        base = {"主任医师": (14, 6, 18), "副主任医师": (11, 8, 22), "主治医师": (8, 8, 20),
                "住院医师": (4, 6, 14)}.get(title, (5, 6, 15))
        surgery = base[0] + (h % 4)
        beds = base[1] + ((h // 4) % 3)
        records = base[2] + ((h // 12) % 5)
        return {"surgery_count": surgery, "managed_beds": beds, "medical_records": records}
    if person["category"] == "护士":
        return {"quality_score": 88 + (h % 10)}
    return {}


def quality_adjust(person, month):
    h = _stable_hash("q|%s|%s|%s" % (person["id"], person["name"], month))
    return round((((h // 31) % 5) - 1) * 0.5, 1)


def get_support_info(person_id):
    try:
        return support.get_active_assignment(person_id)
    except Exception:
        with db.db() as conn:
            r = conn.execute(
                "SELECT * FROM support_assignments WHERE person_id=? AND status='执行中' ORDER BY id DESC LIMIT 1",
                (person_id,)).fetchone()
            return dict(r) if r else None


def _support_note_and_metrics(days, daily, transport, task_name, location=""):
    """支援中待遇文案与指标：按自然天数计发基层工作津贴 + 交通生活补助。"""
    daily_amt = round(days * daily, 2)
    trans_amt = round(days * transport, 2)
    total = round(daily_amt + trans_amt, 2)
    metrics = {"support_days": days, "daily_rate": daily, "transport_rate": transport,
               "daily_allowance": daily_amt, "transport_subsidy": trans_amt,
               "support_task": task_name or "", "support_location": location or ""}
    if task_name or daily or transport:
        tn = task_name or "支援任务"
        loc = ("/%s" % location) if location else ""
        note = ("支援中：保留原绩效（基本绩效系数 1.000）+ 基层工作津贴 %.0f 元/天×%d 天=%.0f 元 + 交通生活补助 %.0f 元/天×%d 天=%.0f 元（合计 %.0f 元/月；%s%s）"
                % (daily, days, daily_amt, transport, days, trans_amt, total, tn, loc))
    else:
        note = "支援中：保留原绩效（基本绩效系数 1.000）+ 支援补贴 0 元/月（未找到执行中的支援任务）"
    return total, note, metrics


def teaching_metrics(person, month, sessions=None):
    """教学分（仅主治及以上具备规培带教资格医师）：带教规培学员数取 staff_dev_records.teaching_count；
    授课课时=当月教学活动主讲/主持场次 × 每次课时（教学查房/小讲课模板）。"""
    qualified = rules.has_teaching_qualification(person)
    if not qualified:
        return {"teaching_qualified": False, "teaching_trainees": 0, "teaching_sessions": 0,
                "teaching_hours": 0.0, "teaching_score": 0.0}
    with db.db() as conn:
        r = conn.execute("SELECT teaching_count FROM staff_dev_records WHERE person_id=?", (person["id"],)).fetchone()
    trainees = int(r[0] or 0) if r is not None else 0
    if sessions is None:
        try:
            import twolayer as tl
            sessions = tl.teaching_sessions(month, db.get_persons())
        except Exception:
            sessions = []
    my = [s for s in (sessions or []) if any((t or {}).get("id") == person["id"] for t in (s.get("teachers") or []))]
    hours = round(sum(float(s.get("hours") or 0) for s in my), 2)
    score = round(trainees * 2.0 + hours * 1.5, 2)
    return {"teaching_qualified": True, "teaching_trainees": trainees, "teaching_sessions": len(my),
            "teaching_hours": hours, "teaching_score": score}


def white_day_first_line_doctor(work_date):
    """返回某日「一线」排班医生（当日白班时段一线执行者；兼容旧「病房白班·一线」）。"""
    month = str(work_date)[:7]
    try:
        rows = sch.get_month_rows(month)
    except Exception:
        rows = []
    for sh in ("一线", "病房白班·一线"):
        for r in rows:
            if r["work_date"] == work_date and r["shift"] == sh:
                p = db.get_person(r["person_id"])
                if p is not None and p.get("status") == "在岗":
                    return p
    # v0.49 新排班：当日白天可能为半天门诊 + 半天一线/默认，读取 ss_rows 有效格子
    try:
        import smart_schedule as ss
        cells = ss._load_cells(month)
        avail = ss.availability_map(month)
        for (pid, ds), c in cells.items():
            if ds != work_date:
                continue
            eff = ss._effective_cell(cells, avail, pid, ds)
            if ss.C_FIRST in (eff.get("am"), eff.get("pm")):
                p = db.get_person(pid)
                if p is not None and p.get("status") == "在岗":
                    return p
    except Exception:
        pass
    return None


def list_consults(month=None, limit=50):
    sql = "SELECT * FROM consult_registrations WHERE 1=1"
    args = []
    if month:
        sql += " AND month=?"
        args.append(month)
    sql += " ORDER BY id DESC"
    if limit:
        sql += " LIMIT %d" % int(limit)
    with db.db() as conn:
        return db.rows_to_dicts(conn.execute(sql, args).fetchall())


def register_consult(work_date, consult_time, requesting_dept, patient_name, note, operator):
    """登记白班时段内其他科室发起的普通会诊：自动归属当日「病房白班·一线」名下并计入工作量。"""
    if operator not in ("科主任", "护士长"):
        return {"ok": False, "msg": "普通会诊登记由审核人（科主任 / 护士长）办理。"}
    try:
        wd = db.parse_date(work_date).isoformat()
    except Exception:
        return {"ok": False, "msg": "会诊日期格式无效。"}
    t = (consult_time or "").strip()
    m = None
    import re as _re
    mm = _re.match(r"^(\d{1,2})[:：](\d{2})$", t)
    if not mm:
        return {"ok": False, "msg": "会诊时间格式须为 HH:MM（白班时段 08:00–16:00）。"}
    hh, mi = int(mm.group(1)), int(mm.group(2))
    if hh > 23 or mi > 59 or hh * 60 + mi < 480 or hh * 60 + mi > 960:
        return {"ok": False, "msg": "普通会诊须在白班时段内（08:00–16:00）。"}
    t_norm = "%02d:%02d" % (hh, mi)
    dept = (requesting_dept or "").strip()
    if not dept:
        return {"ok": False, "msg": "请填写发起科室。"}
    patient = (patient_name or "").strip()
    note_txt = (note or "").strip()
    doc = white_day_first_line_doctor(wd)
    if doc is None:
        return {"ok": False, "msg": "当日（%s）未排「一线」，无法登记普通会诊。" % wd}
    month = wd[:7]
    _shift_label = "病房白班·一线"
    try:
        import smart_schedule as _ss
        _cells = _ss._load_cells(month)
        _eff = _ss._effective_cell(_cells, _ss.availability_map(month), doc["id"], wd)
        if _ss.C_FIRST in (_eff.get("am"), _eff.get("pm")) and "病房白班·一线" not in [_eff.get("am"), _eff.get("pm")]:
            _shift_label = "一线"
    except Exception:
        pass
    now = db.now_str()
    with db.db() as conn:
        cur = conn.execute(
            "INSERT INTO consult_registrations (month, work_date, consult_time, requesting_dept, patient_name, consult_type, doctor_id, doctor_name, shift_name, note, operator, created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (month, wd, t_norm, dept, patient, "普通会诊", doc["id"], doc["name"], _shift_label, note_txt, operator, now))
        rid = cur.lastrowid
        db.add_log(operator, "绩效", "登记普通会诊",
                   target="%s %s · %s（%s）" % (wd, t_norm, doc["name"], _shift_label),
                   new_value="普通会诊 1 次（归属 %s）" % doc["name"],
                   detail="发起科室：%s；患者/床位：%s；备注：%s；计入工作量（生成/重新汇总绩效时计入会诊分）" % (
                       dept, patient or "—", note_txt or "—"), conn=conn)
    return {"ok": True, "id": rid, "doctor_id": doc["id"], "doctor_name": doc["name"], "work_date": wd, "consult_time": t_norm}


def consult_count_for(doctor_id, month):
    with db.db() as conn:
        r = conn.execute("SELECT COUNT(*) FROM consult_registrations WHERE doctor_id=? AND month=?", (doctor_id, month)).fetchone()
        return int(r[0] or 0) if r is not None else 0


def _row_tokens(r):
    """统一排班行映射出的有效格子标记：主班次 + 上午/下午/夜间代码。"""
    vals = []
    for k in ("shift", "am", "pm", "night"):
        v = (r.get(k) or "").strip()
        if v and v not in vals:
            vals.append(v)
    return vals


def compute_metrics(person, month, rows, ex_list, teaching_sessions=None):
    cat = person["category"]
    pid = person["id"]
    my_rows = [r for r in rows if r["person_id"] == pid]
    # 若同一人同日存在多行（理论上不会，统一读取入口已做优先级去重），按日期保留最后一行
    if len(my_rows) > 1:
        _by_d = {}
        for r in my_rows:
            _by_d[r["work_date"]] = r
        my_rows = list(_by_d.values())
    seed = workload_seed(person, month)
    m = {}
    if cat == "医生":
        surgery_dates = set()
        follow_dates = set()
        clinic_dates = set()
        night_dates = set()
        emerg_dates = set()
        teaching_dates = set()
        first_dates = set()
        for r in my_rows:
            toks = _row_tokens(r)
            sh = r.get("shift") or ""
            am = r.get("am") or ""
            pm = r.get("pm") or ""
            night = r.get("night") or ""
            ds = r["work_date"]
            if sh in ("跟班", "跟台") or any(x in ("跟班", "跟台") for x in (am, pm, sh)):
                follow_dates.add(ds)
            elif "手术日" in sh or "手术日" in (am, pm) or "手术" in (am, pm) or "手术" in sh:
                surgery_dates.add(ds)
            if "门诊日" in sh or "门诊" in (am, pm) or "门诊日" in (am, pm):
                clinic_dates.add(ds)
            if "教学" in (am, pm, sh):
                teaching_dates.add(ds)
            if "一线" in (am, pm, sh):
                first_dates.add(ds)
            if night == "夜班" or sh == "夜班":
                night_dates.add(ds)
            if night == "急诊" or sh == "急诊":
                emerg_dates.add(ds)
        surgery_days = len(surgery_dates)
        follow_days = len(follow_dates)
        clinic_days = len(clinic_dates)
        night_count = len(night_dates | emerg_dates)
        clinic_visits = clinic_days * 20
        # 手术台次按实际发布排班的手术日 + 手术跟班（跟班）日汇总，不再使用哈希推导
        surgery_count = surgery_days + follow_days
        m = {
            "surgery_days": surgery_days, "surgery_follow_days": follow_days,
            "surgery_count": surgery_count,
            "clinic_days": clinic_days, "clinic_visits": clinic_visits,
            "managed_beds": seed.get("managed_beds", 0),
            "medical_records": seed.get("medical_records", 0),
            "night_count": night_count, "emergency_count": len(emerg_dates),
            "teaching_schedule_days": len(teaching_dates), "first_line_days": len(first_dates),
        }
        try:
            tm = teaching_metrics(person, month, teaching_sessions)
        except Exception:
            tm = {"teaching_qualified": rules.has_teaching_qualification(person), "teaching_trainees": 0,
                  "teaching_sessions": 0, "teaching_hours": 0.0, "teaching_score": 0.0}
        m.update(tm)
        try:
            _cc = consult_count_for(pid, month)
        except Exception:
            _cc = 0
        m["consult_count"] = _cc
        m["consult_score"] = round(_cc * 1.5, 2)
        score = (m["surgery_count"] * 2.0 + clinic_visits * 0.1 + m["managed_beds"] * 1.5 + m["medical_records"] * 0.5
                 + float(tm.get("teaching_score") or 0.0) + m["consult_score"])
    elif cat == "护士":
        # 映射：早班(A 班)/小夜(P 班)/大夜(N 班)/治疗班 → 护理工时；大夜 → 夜班数（大夜数）；治疗 → 治疗班次数
        norm_map = {"A": "A", "早班": "A", "P": "P", "小夜": "P", "N": "N", "大夜": "N",
                    "治疗": "治疗", "治疗班": "治疗"}
        def _norm_nurse(r):
            sh = (r.get("shift") or "").strip()
            if sh in norm_map:
                return norm_map[sh]
            vals = set((r.get("am") or "", r.get("pm") or "", r.get("night") or ""))
            if "大夜" in vals:
                return "N"
            if "小夜" in vals:
                return "P"
            if "治疗" in vals or "治疗班" in vals:
                return "治疗"
            if "早班" in vals:
                return "A"
            return "休"
        work_codes = []
        for r in my_rows:
            code = _norm_nurse(r)
            if code != "休":
                work_codes.append(code)
        mornings = work_codes.count("A")
        evenings = work_codes.count("P")
        nights = work_codes.count("N")
        treatments = work_codes.count("治疗")
        hours = len(work_codes) * rules.SHIFT_WORK_HOURS
        quality = seed.get("quality_score", 90)
        m = {"nursing_hours": hours, "shift_count": len(work_codes), "night_count": nights,
             "treatment_count": treatments, "evening_count": evenings, "morning_count": mornings,
             "quality_score": quality}
        score = hours * 0.5 + nights * 4.0 + quality * 0.4
    else:
        follow_surgery = 0
        follow_clinic = 0
        assist_teaching = 0
        for r in my_rows:
            sh = r.get("shift") or ""
            toks = _row_tokens(r)
            if sh in ("跟台", "跟班") or any(x in ("跟台", "跟班") for x in toks):
                follow_surgery += 1
            elif sh == "跟诊" or "跟诊" in toks:
                follow_clinic += 1
            elif sh == "助教" or "助教" in toks:
                assist_teaching += 1
        m = {"follow_surgery": follow_surgery, "follow_clinic": follow_clinic, "assist_teaching": assist_teaching}
        score = 10.0 + follow_surgery * 2.0 + follow_clinic * 2.0
    deduction = sum(attendance.effective_penalty(e) for e in ex_list if e["person_id"] == pid)
    return m, round(score, 2), round(quality_adjust(person, month), 2), deduction


def _perf_note(cat, m):
    m = m or {}
    if cat == "医生":
        return "排班口径：门诊日 %d 天（门诊量 %d 人次）；手术日 %d 天；跟班 %d 天；手术台次=%d" % (
            int(m.get("clinic_days") or 0), int(m.get("clinic_visits") or 0),
            int(m.get("surgery_days") or 0), int(m.get("surgery_follow_days") or 0),
            int(m.get("surgery_count") or 0))
    if cat == "护士":
        return "排班口径：大夜 %d 次；治疗班 %d 次；小夜 %d 次；早班 %d 次；护理工时 %d h" % (
            int(m.get("night_count") or 0), int(m.get("treatment_count") or 0),
            int(m.get("evening_count") or 0), int(m.get("morning_count") or 0),
            int(m.get("nursing_hours") or 0))
    return "排班口径：跟台 %d 次；跟诊 %d 次" % (int(m.get("follow_surgery") or 0), int(m.get("follow_clinic") or 0))


def _key_days(key):
    try:
        if biweek.is_valid_period_key(str(key)):
            return len(biweek.period_dates(str(key)))
    except Exception:
        pass
    return db.month_days(str(key)[:7])


def _exceptions_for_key(key):
    """读取周期/月份对应考勤异常：双周周期按日期区间读取（跨自然月不漏），自然月按月读取。"""
    try:
        if biweek.is_valid_period_key(str(key)):
            dts = biweek.period_dates(str(key))
            return attendance.list_exceptions(start_date=dts[0], end_date=dts[-1])
    except Exception:
        pass
    return attendance.list_exceptions(str(key)[:7])


def _calc_coef(score, role_mean, quality, deduction):
    if role_mean and role_mean > 0:
        c = 1.0 + 0.30 * (score - role_mean) / role_mean + 0.02 * quality - 0.01 * deduction
    else:
        c = 1.0 + 0.02 * quality - 0.01 * deduction
    return round(c, 3)


def _schedule_rows_for_key(key):
    """绩效汇总统一排班读取入口（v0.58）：
    智能双周 ss_rows 有效格子 > 历史双周已发布 bw_rows > 历史月度 schedule_rows；
    接受双周周期 key 与自然月 key。返回 (rows, has_rows)。"""
    try:
        rows = sch.schedule_rows_for_key(key)
    except Exception:
        rows = []
    return rows, len(rows) > 0


def generate_performance(month, operator, log=True):
    rows, _has_rows = _schedule_rows_for_key(month)
    if sch.get_month_status(month) is None and not _has_rows:
        return {"ok": False, "msg": "该周期/月份暂无排班，无法自动汇总工作量。请先生成或发布排班。"}
    persons = db.get_persons()
    _mk = str(month)[:7] if len(str(month)) >= 7 else str(month)
    ex_list = _exceptions_for_key(month)
    try:
        import twolayer as tl
        tsessions = tl.teaching_sessions(_mk, persons)
    except Exception:
        tsessions = []
    _is_period = biweek.is_valid_period_key(month)
    _days_for_support = _key_days(month)
    now = db.now_str()
    calc = []
    for p in persons:
        if p["status"] == "支援中":
            info = get_support_info(p["id"])
            days = _days_for_support
            if info:
                daily = float(info.get("daily_allowance") or 0)
                transport = float(info.get("transport_allowance") or 0)
                tname = info.get("task_name") or info.get("mission_name") or ""
                loc = info.get("location") or ""
            else:
                daily, transport, tname, loc = 0.0, 0.0, "", ""
            subsidy, note, s_metrics = _support_note_and_metrics(days, daily, transport, tname, loc)
            calc.append({"person": p, "status": "支援中", "metrics": s_metrics, "score": 0.0, "quality": 0.0,
                         "deduction": 0.0, "subsidy": subsidy, "note": note, "skip_mean": True})
        elif p["status"] == "离职":
            calc.append({"person": p, "status": "离职", "metrics": {}, "score": 0.0, "quality": 0.0,
                         "deduction": 0.0, "subsidy": 0.0, "note": "已离职，不参与本期绩效分配", "skip_mean": True})
        else:
            m, score, quality, ded = compute_metrics(p, month, rows, ex_list, teaching_sessions=tsessions)
            calc.append({"person": p, "status": "在岗", "metrics": m, "score": score, "quality": quality,
                         "deduction": ded, "subsidy": 0.0, "note": _perf_note(p["category"], m), "skip_mean": False})
    # 岗位均值（按类别，仅统计在岗非支援人员）
    means = {}
    for cat in ("医生", "护士", "医助"):
        scores = [c["score"] for c in calc if c["person"]["category"] == cat and not c["skip_mean"]]
        means[cat] = round(sum(scores) / len(scores), 2) if scores else 0.0
    with db.db() as conn:
        old_n = conn.execute("SELECT COUNT(*) FROM performance_records WHERE month=?", (month,)).fetchone()[0]
        conn.execute("DELETE FROM performance_records WHERE month=?", (month,))
        conn.execute("INSERT OR REPLACE INTO performance_status (month, status, published_at, published_by) VALUES (?,?,?,?)",
                     (month, PERF_STATUS_DRAFT, "", ""))
        for c in calc:
            cat = c["person"]["category"]
            mean = means.get(cat, 0.0)
            if c["skip_mean"]:
                auto_coef = 1.0
                final_coef = 1.0
            else:
                auto_coef = _calc_coef(c["score"], mean, c["quality"], c["deduction"])
                final_coef = auto_coef
            conn.execute(
                "INSERT INTO performance_records (month, person_id, status, metrics_json, workload_score, role_mean, quality_score, "
                "attendance_deduction, auto_coef, final_coef, manual_adjusted, adjust_reason, subsidy, note, generated_at, updated_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (month, c["person"]["id"], c["status"], json.dumps(c["metrics"], ensure_ascii=False), c["score"], mean,
                 c["quality"], c["deduction"], auto_coef, final_coef, 0, "", c["subsidy"], c["note"], now, now))
        if log:
            db.add_log(operator, "绩效", "生成/汇总绩效", target="%s 绩效" % month,
                       old_value="已有汇总记录" if old_n else "无", new_value="自动系数草稿 %d 人" % len(calc),
                       detail="按岗位工作量 + 考勤扣分 + 质量加减分自动生成；支援中人员保留基本绩效 1.000 + 支援补贴；岗位均值：医生 %.2f / 护士 %.2f / 医助 %.2f" % (
                           means.get("医生", 0), means.get("护士", 0), means.get("医助", 0)), conn=conn)
    return {"ok": True, "count": len(calc)}


def refresh_attendance(month, person_id):
    """考勤异常处理后，刷新该月该人员绩效记录中的考勤扣分与系数（未人工调整时）。"""
    with db.db() as conn:
        r = conn.execute("SELECT * FROM performance_records WHERE month=? AND person_id=?", (month, person_id)).fetchone()
        if r is None:
            return
        rec = dict(r)
        if rec["status"] != "在岗":
            return
        ex_list = _exceptions_for_key(month)
        ded = sum(attendance.effective_penalty(e) for e in ex_list if e["person_id"] == person_id)
        auto = _calc_coef(rec["workload_score"] or 0.0, rec["role_mean"] or 0.0, rec["quality_score"] or 0.0, ded)
        final = rec["final_coef"] if rec["manual_adjusted"] else auto
        conn.execute("UPDATE performance_records SET attendance_deduction=?, auto_coef=?, final_coef=?, updated_at=? WHERE month=? AND person_id=?",
                     (ded, auto, final, db.now_str(), month, person_id))


def refresh_attendance_for_date(work_date, person_id):
    """替班/考勤重判后：刷新包含该日期的绩效记录（自然月或双周周期 key）考勤扣分与系数（已人工调整最终系数者保留）。"""
    try:
        wd = db.parse_date(work_date).isoformat()
    except Exception:
        return
    keys = {wd[:7]}
    try:
        keys.add(biweek.period_key_for(wd))
    except Exception:
        pass
    try:
        with db.db() as conn:
            rows = conn.execute("SELECT DISTINCT month FROM performance_records WHERE person_id=?", (person_id,)).fetchall()
        for r in rows:
            k = str(r["month"])
            if k == wd[:7]:
                keys.add(k)
            elif biweek.is_valid_period_key(k) and wd in biweek.period_dates(k):
                keys.add(k)
    except Exception:
        pass
    for k in keys:
        try:
            refresh_attendance(k, person_id)
        except Exception:
            pass


def get_performance(month):
    with db.db() as conn:
        st = conn.execute("SELECT * FROM performance_status WHERE month=?", (month,)).fetchone()
        rows = conn.execute(
            "SELECT r.*, p.name, p.category, p.title, p.nurse_level, p.group_name AS home_group, p.status AS person_status "
            "FROM performance_records r JOIN persons p ON p.id=r.person_id WHERE r.month=?", (month,)).fetchall()
    recs = db.rows_to_dicts(rows)
    for rec in recs:
        try:
            rec["metrics"] = json.loads(rec.get("metrics_json") or "{}")
        except Exception:
            rec["metrics"] = {}
    recs.sort(key=lambda x: (CATEGORY_ORDER.get(x["category"], 9), x["person_id"]))
    return {"status": dict(st) if st else None, "records": recs}


def metric_field_options(category):
    """返回该类别人可人工调整的绩效指标 [(field,label)]。"""
    return list(METRIC_FIELDS.get(category) or [])


def get_metric_value(rec, field):
    """读取记录中某指标当前值（quality_adjust 对应 performance_records.quality_score 质量加减分）。"""
    if field == "quality_adjust":
        return float(rec.get("quality_score") or 0.0)
    m = rec.get("metrics")
    if m is None:
        try:
            m = json.loads(rec.get("metrics_json") or "{}")
        except Exception:
            m = {}
    try:
        return float(m.get(field) if m.get(field) is not None else 0.0)
    except Exception:
        return 0.0


def _calc_score_from_metrics(category, metrics):
    m = metrics or {}
    if category == "医生":
        return round(float(m.get("surgery_count") or 0) * 2.0 + float(m.get("clinic_visits") or 0) * 0.1
                     + float(m.get("managed_beds") or 0) * 1.5 + float(m.get("medical_records") or 0) * 0.5
                     + float(m.get("teaching_score") or 0) + float(m.get("consult_score") or 0), 2)
    if category == "护士":
        return round(float(m.get("nursing_hours") or 0) * 0.5 + float(m.get("night_count") or 0) * 4.0
                     + float(m.get("quality_score") or 0) * 0.4, 2)
    return round(10.0 + float(m.get("follow_surgery") or 0) * 2.0 + float(m.get("follow_clinic") or 0) * 2.0, 2)


def list_metric_adjustments(month=None, limit=100):
    sql = ("SELECT a.*, p.name AS person_name, p.category FROM performance_metric_adjustments a "
           "JOIN persons p ON p.id=a.person_id WHERE 1=1")
    args = []
    if month:
        sql += " AND a.month=?"
        args.append(month)
    sql += " ORDER BY a.id DESC"
    if limit:
        sql += " LIMIT %d" % int(limit)
    with db.db() as conn:
        return db.rows_to_dicts(conn.execute(sql, args).fetchall())


def adjust_metric(month, person_id, field, new_value, reason, operator, log=True):
    """审核人（科主任 / 护士长）人工调整绩效指标：必填理由并留痕；重算工作量分、岗位均值、自动系数/最终系数。"""
    if operator not in ("科主任", "护士长", "陈志远", "吴雅芳"):
        return {"ok": False, "msg": "仅审核人（科主任 / 护士长）可人工调整绩效指标；其他人员请提交申诉。"}
    reason = (reason or "").strip()
    if not reason:
        return {"ok": False, "msg": "人工调整绩效指标必须填写理由。"}
    person = db.get_person(person_id)
    if person is None:
        return {"ok": False, "msg": "人员不存在。"}
    try:
        new_val = float(new_value)
    except Exception:
        return {"ok": False, "msg": "调整值必须是数字。"}
    if new_val != new_val or new_val in (float("inf"), float("-inf")):
        return {"ok": False, "msg": "调整值无效。"}
    category = person.get("category") or ""
    opt_map = dict(metric_field_options(category))
    if field not in opt_map:
        return {"ok": False, "msg": "该类别不支持调整指标「%s」。" % field}
    label = opt_map[field]
    if field == "quality_adjust":
        if new_val < -20 or new_val > 20:
            return {"ok": False, "msg": "质量加减分须在 -20 至 20 之间。"}
        new_val = round(new_val, 1)
    else:
        if new_val < 0:
            return {"ok": False, "msg": "%s 不能为负数。" % label}
        if field in ("teaching_hours",):
            new_val = round(new_val, 1)
        elif field in ("quality_score",):
            new_val = round(new_val, 1)
            if new_val > 100:
                return {"ok": False, "msg": "质控分须在 0–100 之间。"}
        else:
            new_val = int(round(new_val))
    now = db.now_str()
    with db.db() as conn:
        r = conn.execute(
            "SELECT r.*, p.name, p.category, p.title FROM performance_records r JOIN persons p ON p.id=r.person_id WHERE r.month=? AND r.person_id=?",
            (month, person_id)).fetchone()
        if r is None:
            return {"ok": False, "msg": "该月尚未生成绩效汇总，请先生成。"}
        rec = dict(r)
        if rec.get("status") != "在岗":
            return {"ok": False, "msg": "%s 当前状态为「%s」，不参与在岗绩效指标调整。" % (person["name"], rec.get("status"))}
        try:
            metrics = json.loads(rec.get("metrics_json") or "{}")
        except Exception:
            metrics = {}
        old_val = get_metric_value(rec, field)
        if abs(old_val - new_val) < 1e-9:
            return {"ok": False, "msg": "新值与当前值相同，无需调整。"}
        old_score = float(rec.get("workload_score") or 0.0)
        old_auto = float(rec.get("auto_coef") or 1.0)
        old_final = float(rec.get("final_coef") or 1.0)
        old_quality_col = float(rec.get("quality_score") or 0.0)
        if field == "quality_adjust":
            new_quality_col = round(new_val, 1)
        else:
            new_quality_col = old_quality_col
            metrics[field] = new_val
            if field == "teaching_trainees":
                metrics["teaching_score"] = round(float(metrics.get("teaching_trainees") or 0) * 2.0
                                                  + float(metrics.get("teaching_hours") or 0) * 1.5, 2)
            elif field == "teaching_hours":
                metrics["teaching_score"] = round(float(metrics.get("teaching_trainees") or 0) * 2.0
                                                  + float(metrics.get("teaching_hours") or 0) * 1.5, 2)
            elif field == "consult_count":
                metrics["consult_score"] = round(float(metrics.get("consult_count") or 0) * 1.5, 2)
        new_score = _calc_score_from_metrics(category, metrics)
        conn.execute(
            "UPDATE performance_records SET metrics_json=?, workload_score=?, quality_score=?, metric_adjusted=1, metric_adjust_reason=?, updated_at=? "
            "WHERE month=? AND person_id=?",
            (json.dumps(metrics, ensure_ascii=False), new_score, new_quality_col, reason, now, month, person_id))
        # 重算各岗位均值与自动系数（人工调整过最终系数者保留最终系数）
        all_recs = db.rows_to_dicts(conn.execute(
            "SELECT r.*, p.category FROM performance_records r JOIN persons p ON p.id=r.person_id WHERE r.month=?", (month,)).fetchall())
        means = {}
        for cat in ("医生", "护士", "医助"):
            vals = [float(x.get("workload_score") or 0.0) for x in all_recs if x["category"] == cat and x.get("status") == "在岗"]
            means[cat] = round(sum(vals) / len(vals), 2) if vals else 0.0
        new_auto = new_final = old_auto
        for x in all_recs:
            cat = x["category"]
            if x.get("status") != "在岗":
                continue
            mean = means.get(cat, 0.0)
            auto = _calc_coef(float(x.get("workload_score") or 0.0), mean,
                              float(x.get("quality_score") or 0.0), float(x.get("attendance_deduction") or 0.0))
            final = float(x.get("final_coef") or 1.0) if int(x.get("manual_adjusted") or 0) == 1 else auto
            conn.execute("UPDATE performance_records SET role_mean=?, auto_coef=?, final_coef=? WHERE month=? AND person_id=?",
                         (mean, auto, final, month, x["person_id"]))
            if x["person_id"] == person_id:
                new_auto, new_final = auto, final
        conn.execute(
            "INSERT INTO performance_metric_adjustments (month, person_id, field, field_label, old_value, new_value, reason, operator, created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            (month, person_id, field, label, old_val, new_val, reason, operator, now))
        if log:
            db.add_log(operator, "绩效", "人工调整绩效指标", target="%s %s" % (month, person["name"]),
                       old_value="%s：%s" % (label, ("%g" % old_val)), new_value="%s：%s" % (label, ("%g" % new_val)),
                       reason=reason,
                       detail="审核人（%s）人工调整绩效指标并留痕；工作量分 %g→%g；自动系数 %.3f→%.3f；最终系数 %.3f→%.3f%s" % (
                           operator, old_score, new_score, old_auto, new_auto, old_final, new_final,
                           "（已人工调整系数，保留最终系数）" if abs(old_final - new_final) < 1e-9 and abs(old_final - old_auto) > 1e-9 else ""),
                       conn=conn)
    return {"ok": True, "field": field, "label": label, "old": old_val, "new": new_val,
            "workload_old": old_score, "workload_new": new_score, "auto_old": old_auto, "auto_new": new_auto,
            "final_old": old_final, "final_new": new_final}


def adjust_coefficient(month, person_id, new_coef, reason, operator, log=True):
    if operator not in ("科主任", "护士长", "陈志远", "吴雅芳"):
        return {"ok": False, "msg": "仅审核人（科主任 / 护士长）可人工调整绩效系数。"}
    reason = (reason or "").strip()
    if not reason:
        return {"ok": False, "msg": "人工调整系数必须填写理由。"}
    try:
        new_coef = round(float(new_coef), 3)
    except Exception:
        return {"ok": False, "msg": "系数格式无效。"}
    if new_coef < 0.5 or new_coef > 1.5:
        return {"ok": False, "msg": "系数需在 0.500–1.500 之间。"}
    person = db.get_person(person_id)
    if person is None:
        return {"ok": False, "msg": "人员不存在。"}
    with db.db() as conn:
        r = conn.execute("SELECT * FROM performance_records WHERE month=? AND person_id=?", (month, person_id)).fetchone()
        if r is None:
            return {"ok": False, "msg": "该月尚未生成绩效汇总，请先生成。"}
        old = float(r["final_coef"])
        if abs(old - new_coef) < 1e-9:
            return {"ok": False, "msg": "新系数与当前系数相同，无需调整。"}
        conn.execute("UPDATE performance_records SET final_coef=?, manual_adjusted=1, adjust_reason=?, updated_at=? WHERE month=? AND person_id=?",
                     (new_coef, reason, db.now_str(), month, person_id))
        if log:
            db.add_log(operator, "绩效", "人工调整绩效系数", target="%s %s" % (month, person["name"]),
                       old_value="%.3f" % old, new_value="%.3f" % new_coef, reason=reason,
                       detail="调整后标记为「已人工调整」（自动系数 %.3f）" % float(r["auto_coef"]), conn=conn)
    return {"ok": True}


def publish_performance(month, operator, log=True):
    with db.db() as conn:
        n = conn.execute("SELECT COUNT(*) FROM performance_records WHERE month=?", (month,)).fetchone()
        if n is None or n[0] == 0:
            return {"ok": False, "msg": "该月尚未生成绩效汇总，无法公示。"}
        st = conn.execute("SELECT status FROM performance_status WHERE month=?", (month,)).fetchone()
        if st is not None and st["status"] == PERF_STATUS_PUBLIC:
            return {"ok": False, "msg": "该月绩效已经公示。"}
        now = db.now_str()
        conn.execute("INSERT OR REPLACE INTO performance_status (month, status, published_at, published_by) VALUES (?,?,?,?)",
                     (month, PERF_STATUS_PUBLIC, now, operator))
        if log:
            db.add_log(operator, "绩效", "公示绩效", target="%s 绩效" % month, old_value="草稿", new_value="已公示",
                       detail="公示后员工可提交申诉（%d 人）" % n[0], conn=conn)
    return {"ok": True}


def list_appeals(month=None):
    sql = ("SELECT a.*, p.name AS person_name, p.category FROM performance_appeals a JOIN persons p ON p.id=a.person_id WHERE 1=1")
    args = []
    if month:
        sql += " AND a.month=?"
        args.append(month)
    sql += " ORDER BY a.id DESC"
    with db.db() as conn:
        return db.rows_to_dicts(conn.execute(sql, args).fetchall())


def submit_appeal(month, person_id, reason, operator, log=True):
    reason = (reason or "").strip()
    if not reason:
        return {"ok": False, "msg": "请填写申诉理由。"}
    person = db.get_person(person_id)
    if person is None:
        return {"ok": False, "msg": "请选择申诉人员。"}
    with db.db() as conn:
        st = conn.execute("SELECT status FROM performance_status WHERE month=?", (month,)).fetchone()
        if st is None or st["status"] != PERF_STATUS_PUBLIC:
            return {"ok": False, "msg": "该月绩效尚未公示，公示后才能提交申诉。"}
        conn.execute("INSERT INTO performance_appeals (month, person_id, reason, status, created_at) VALUES (?,?,?,?,?)",
                     (month, person_id, reason, "待处理", db.now_str()))
        if log:
            db.add_log("%s（员工）" % person["name"], "绩效", "提交绩效申诉", target="%s %s" % (month, person["name"]),
                       new_value="待处理", reason=reason, detail="提交时视角：%s" % operator, conn=conn)
    return {"ok": True}


def handle_appeal(appeal_id, reply, operator, log=True):
    reply = (reply or "").strip()
    if not reply:
        return {"ok": False, "msg": "请填写处理意见。"}
    with db.db() as conn:
        r = conn.execute("SELECT a.*, p.name AS person_name FROM performance_appeals a JOIN persons p ON p.id=a.person_id WHERE a.id=?",
                         (appeal_id,)).fetchone()
        if r is None:
            return {"ok": False, "msg": "申诉记录不存在。"}
        a = dict(r)
        if a["status"] != "待处理":
            return {"ok": False, "msg": "该申诉已处理。"}
        conn.execute("UPDATE performance_appeals SET status='已处理', handler=?, reply=?, handled_at=? WHERE id=?",
                     (operator, reply, db.now_str(), appeal_id))
        if log:
            db.add_log(operator, "绩效", "处理绩效申诉", target="%s %s" % (a["month"], a["person_name"]),
                       old_value="待处理", new_value="已处理", reason=reply, detail="原申诉理由：%s" % a["reason"], conn=conn)
    return {"ok": True}


def export_csv(month):
    data = get_performance(month)
    recs = data["records"]
    out_rows = []
    for r in recs:
        m = r.get("metrics") or {}
        out_rows.append({
            "月份": month,
            "姓名": r["name"],
            "类别": r["category"],
            "职称": r["title"],
            "护士层级": r.get("nurse_level") or "",
            "状态": r["status"],
            "手术台次": m.get("surgery_count", ""),
            "门诊量(人次)": m.get("clinic_visits", ""),
            "管床数": m.get("managed_beds", ""),
            "病历数": m.get("medical_records", ""),
            "护理工时(h)": m.get("nursing_hours", ""),
            "夜班数": m.get("night_count", ""),
            "质控分": m.get("quality_score", ""),
            "跟台次数": m.get("follow_surgery", ""),
            "跟诊次数": m.get("follow_clinic", ""),
            "带教资格": ("具备规培带教资格" if m.get("teaching_qualified") else ("不具备" if r["category"] == "医生" else "")),
            "带教规培学员数": m.get("teaching_trainees", ""),
            "授课课时": m.get("teaching_hours", ""),
            "教学分": m.get("teaching_score", ""),
            "普通会诊次数": m.get("consult_count", ""),
            "会诊分": m.get("consult_score", ""),
            "工作量分": r["workload_score"],
            "岗位均值": r["role_mean"],
            "质量加减分": r["quality_score"],
            "考勤扣分": r["attendance_deduction"],
            "自动系数": r["auto_coef"],
            "最终系数": r["final_coef"],
            "是否人工调整": "是" if r["manual_adjusted"] else "否",
            "调整理由": r.get("adjust_reason") or "",
            "指标人工调整": "是" if int(r.get("metric_adjusted") or 0) == 1 else "否",
            "指标调整理由": r.get("metric_adjust_reason") or "",
            "支援补贴(元/月)": r.get("subsidy") or 0,
            "说明": r.get("note") or "",
        })
    cols = ["月份", "姓名", "类别", "职称", "护士层级", "状态", "手术台次", "门诊量(人次)", "管床数", "病历数",
            "护理工时(h)", "夜班数", "质控分", "跟台次数", "跟诊次数", "带教资格", "带教规培学员数", "授课课时", "教学分",
            "普通会诊次数", "会诊分", "工作量分", "岗位均值", "质量加减分",
            "考勤扣分", "自动系数", "最终系数", "是否人工调整", "调整理由", "指标人工调整", "指标调整理由", "支援补贴(元/月)", "说明"]
    df = pd.DataFrame(out_rows, columns=cols)
    return df.to_csv(index=False).encode("utf-8-sig")


def month_surgery_total(month):
    persons = db.get_persons()
    total = 0
    for p in persons:
        if p["category"] == "医生" and p["status"] == "在岗":
            total += workload_seed(p, month).get("surgery_count", 0)
    return total


def apply_support_status_to_records(person_id, daily_allowance, transport_allowance, mission_name):
    """派遣后：把该人本月及以后已有各月绩效记录更新为「支援中 + 保留原绩效（基本绩效系数 1.000）+ 基层工作津贴/交通生活补助（按该月自然天数计发）」；历史月份（早于当前月，如已公示的 2026-11 演示月）不改写。返回更新条数。"""
    daily = float(daily_allowance or 0)
    transport = float(transport_allowance or 0)
    now = db.now_str()
    with db.db() as conn:
        rows = conn.execute("SELECT month FROM performance_records WHERE person_id=? AND month >= ?",
                            (person_id, db.current_month())).fetchall()
        for r in rows:
            days = _key_days(r["month"])
            total, note, metrics = _support_note_and_metrics(days, daily, transport, mission_name or "")
            conn.execute(
                "UPDATE performance_records SET status='支援中', metrics_json=?, workload_score=0, role_mean=0, quality_score=0, "
                "attendance_deduction=0, auto_coef=1.0, final_coef=1.0, manual_adjusted=0, adjust_reason='', subsidy=?, note=?, updated_at=? "
                "WHERE month=? AND person_id=?",
                (json.dumps(metrics, ensure_ascii=False), total, note, now, r["month"], person_id))
    return len(rows)
