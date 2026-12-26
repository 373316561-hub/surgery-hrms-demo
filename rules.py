# -*- coding: utf-8 -*-
"""排班规则引擎：规则参数读写 + 全表合规校验。

规则 1 落地口径（README 与规则配置页同步说明）：
    原文「每个护理组每班 A/P/N 都至少 1 名 N2 及以上在岗」在 5 名 N2+ 护士、每周 5 天工作制下
    数学上不可行（两组 × 3 班 × 7 天 = 42 个 N2+ 班次/周，而 N2+ 仅 5 人、最多 25 班次/周）。
    因此采用可落地口径：
      (a) 每个护理组每天（A/P/N 合计）至少 1 名 N2 及以上护士在岗；
      (b) N0 护士值 N 班当晚，必须有同组 N2 及以上护士同上 N 班带教。
"""
import calendar
from datetime import date, timedelta

import db

DEFAULT_RULES = {
    "max_night_streak": 2,
    "weekly_hours_limit": 50,
    "rest_after_night": True,
    "n2_daily_coverage": True,
    "n0_night_needs_n2": True,
    "sun_needs_second_line": True,
    "surgery_clinic_mutex": True,
    "assistant_follow": True,
    "support_excluded": True,
    "redundancy_line": 3,
    "substitute_weekly_night_limit": 3,
    "substitute_level_mode": "N2+",
    "att_late_threshold": 15,
    "att_early_threshold": 15,
    "night_balance_enabled": True,
    "leave_marriage_days": 15,
    "leave_parental_days_per_child": 10,
    "leave_parental_child_age_max": 3,
    # v0.49 智能排班（总住院 / 二线）
    "second_line_interval_weeks": 2,
    "chief_resident_days": 5,
    "chief_resident_rest_weekday": 5,
    # v0.56 护士排班：每日治疗班人数（1–2 人）/ 每日备班人数（默认 1 人，可调）
    "nurse_treatment_daily_count": 1,
    "nurse_backup_daily_count": 1,
}

# ---------------------------------------------------------------------------
# v0.60：统一规则分类（硬约束 / 软约束 / 提示项）——发布门槛与替班推荐共用
# 说明：未列出的规则默认按「硬约束」处理（安全优先，避免新规则绕过发布门槛）。
# ---------------------------------------------------------------------------
RULE_CLASS_HARD = "硬约束"
RULE_CLASS_SOFT = "软约束"
RULE_CLASS_INFO = "提示项"
RULE_CLASSIFICATION = {
    # 硬约束：必须修正后才能发布；强制发布须逐项填写理由、记录操作人/时间/违规明细并二次确认
    "n0_night_needs_n2": RULE_CLASS_HARD,
    "n2_daily_coverage": RULE_CLASS_HARD,
    "max_night_streak": RULE_CLASS_HARD,
    "rest_after_night": RULE_CLASS_HARD,
    "weekly_hours_limit": RULE_CLASS_HARD,
    "surgery_clinic_mutex": RULE_CLASS_HARD,
    "sun_needs_second_line": RULE_CLASS_HARD,
    "doctor_first_line_qualification": RULE_CLASS_HARD,
    "doctor_second_line_qualification": RULE_CLASS_HARD,
    "emergency_night_qualification": RULE_CLASS_HARD,
    "second_line_qualification": RULE_CLASS_HARD,
    "second_line_interval": RULE_CLASS_HARD,
    "emergency_duplicate": RULE_CLASS_HARD,
    "nurse_treatment_mutex": RULE_CLASS_HARD,
    "nurse_backup_qualification": RULE_CLASS_HARD,
    "nurse_backup_apn_mutex": RULE_CLASS_HARD,
    "assistant_follow": RULE_CLASS_HARD,
    "support_excluded": RULE_CLASS_HARD,
    # 软约束：用于公平性/体验提醒，不阻断正常发布（强制替班也不作为硬拒绝）
    "night_balance": RULE_CLASS_SOFT,
    "night_balance_enabled": RULE_CLASS_SOFT,
    # 提示项：仅提示人工确认，不阻断发布
    "teaching_mutex": RULE_CLASS_INFO,
}
RULE_CLASS_NAMES = {
    "n0_night_needs_n2": "N0 夜班需同组 N2+ 带教",
    "n2_daily_coverage": "N2+ 每日覆盖不足",
    "max_night_streak": "连续夜班超限",
    "rest_after_night": "夜班后未休息",
    "weekly_hours_limit": "周工时超限",
    "surgery_clinic_mutex": "手术日/门诊日冲突",
    "sun_needs_second_line": "夜班一线无二线听班",
    "doctor_first_line_qualification": "一线班资格不符",
    "doctor_second_line_qualification": "二线班资格不符",
    "emergency_night_qualification": "急诊夜班二线资格不符",
    "second_line_qualification": "二线值班资格不符",
    "second_line_interval": "二线轮值间隔不足",
    "emergency_duplicate": "急诊与一线/夜班重复",
    "nurse_treatment_mutex": "治疗班与APN/其他班次同日重复",
    "nurse_backup_qualification": "护理备班资格不符",
    "nurse_backup_apn_mutex": "备班与APN班次同日冲突",
    "assistant_follow": "医助跟随不符",
    "support_excluded": "支援中人员被排班",
    "night_balance": "夜班公平性提醒（软约束）",
    "teaching_mutex": "教学与手术日互斥提示",
}


def rule_class(rule):
    return RULE_CLASSIFICATION.get(rule or "", RULE_CLASS_HARD)


def is_hard_rule(rule):
    return rule_class(rule) == RULE_CLASS_HARD


def is_soft_rule(rule):
    return rule_class(rule) == RULE_CLASS_SOFT


def is_info_rule(rule):
    return rule_class(rule) == RULE_CLASS_INFO


def get_rule_classification():
    """返回统一规则分类表（供界面/测试/文档引用）。"""
    names = RULE_CLASS_NAMES
    rows = []
    for rule, cls in RULE_CLASSIFICATION.items():
        if rule == "night_balance_enabled":
            continue
        rows.append({"rule": rule, "name": names.get(rule, RULE_LABELS.get(rule, rule)),
                     "class": cls, "hard": cls == RULE_CLASS_HARD})
    return rows


RULE_LABELS = {
    "max_night_streak": "连续夜班上限（个）",
    "weekly_hours_limit": "周工时上限（小时）",
    "rest_after_night": "夜班后强制休息（次日休）",
    "n2_daily_coverage": "N2+ 每日覆盖（每组每天至少 1 名 N2+ 在岗）",
    "n0_night_needs_n2": "N0 夜班需同组 N2+ 带教",
    "sun_needs_second_line": "孙晓萌不单独值夜班/急诊一线（须有二线听班）",
    "surgery_clinic_mutex": "手术日/门诊日互斥",
    "assistant_follow": "医助跟随规则（组内主治及以上手术/门诊）",
    "support_excluded": "支援中不排班",
    "redundancy_line": "每组医生冗余线（人）",
    "substitute_weekly_night_limit": "替班推荐周夜班上限（个）",
    "substitute_level_mode": "替班推荐纳入层级",
    "att_late_threshold": "上班迟到阈值（分钟，默认 15）",
    "att_early_threshold": "下班早退阈值（分钟，默认 15）",
    "night_balance_enabled": "每人每周夜班数尽量均衡（软约束）",
    "leave_marriage_days": "婚假天数（一次性，默认 15 天，可按属地政策调整）",
    "leave_parental_days_per_child": "育儿假每孩每年天数（默认 10 天，可调）",
    "leave_parental_child_age_max": "育儿假子女年龄上限（周岁，默认 3）",
    "second_line_interval_weeks": "二线轮值间隔（周，默认每人间隔 ≥2 周再轮）",
    "chief_resident_days": "总住院连续在院天数（默认 5 天）",
    "chief_resident_rest_weekday": "总住院休息日（0=周一…6=周日，默认 5=周六）",
    "nurse_treatment_daily_count": "每日治疗班人数（1–2 人）",
    "nurse_backup_daily_count": "每日备班人数（默认 1 人）",
}

TOGGLE_KEYS = ["rest_after_night", "n2_daily_coverage", "n0_night_needs_n2", "sun_needs_second_line",
               "surgery_clinic_mutex", "assistant_follow", "support_excluded", "night_balance_enabled"]

SHIFT_WORK_HOURS = 8
WEEKLY_OVERTIME_THRESHOLD = 40

CONFLICT_SHIFT = "手术日+门诊日"
# v0.46 医生班种结构：班种（病房白班 / 病房夜班 / 急诊夜班）+ 层级（一线 / 二线），均为在班制（不值 24 小时）
DOCTOR_DAY_DUTY_SHIFTS = ["病房白班·一线", "病房白班·二线"]
DOCTOR_NIGHT_SHIFTS = ["病房夜班·一线", "病房夜班·二线", "急诊夜班·一线", "急诊夜班·二线"]
DOCTOR_DUTY_SHIFTS = DOCTOR_DAY_DUTY_SHIFTS + DOCTOR_NIGHT_SHIFTS
DOCTOR_FIRST_LINE_SHIFTS = ["病房白班·一线", "病房夜班·一线", "急诊夜班·一线"]
DOCTOR_SECOND_LINE_SHIFTS = ["病房白班·二线", "病房夜班·二线", "急诊夜班·二线"]
DOCTOR_SHIFTS = ["手术日", "门诊日", "教学"] + DOCTOR_DUTY_SHIFTS + ["休"]
NURSE_SHIFTS = ["A", "P", "N", "休"]
ASSISTANT_SHIFTS = ["跟台", "跟诊", "休"]
NIGHT_STATES = {"护士": {"N"}, "医生": set(DOCTOR_NIGHT_SHIFTS) | {"夜班", "急诊"}}
# v0.51 医生班种显示简称（简洁明了；二线班不分白班/夜班，统一为 24 小时值班的「二线」）
SHIFT_SHORT_NAMES = {
    "病房白班·一线": "一线", "病房夜班·一线": "一线",
    "急诊夜班·一线": "急诊", "急诊夜班·二线": "急诊",
    "病房白班·二线": "二线", "病房夜班·二线": "二线",
}
SECOND_LINE_24H_SHIFTS = ("病房白班·二线", "病房夜班·二线", "急诊夜班·二线")


def short_shift_name(shift):
    """医生新旧班种统一简称为两字：一线 / 二线 / 急诊（未匹配的原样返回）。"""
    return SHIFT_SHORT_NAMES.get(shift or "", shift or "")


# v0.61：统一界面班次文案（排班/请假/考勤/绩效使用同一套中文班次名，数据库仍存短代码）
SHIFT_DISPLAY_LABELS = {
    "A": "早班（A 班）", "P": "小夜（P 班）", "N": "大夜（N 班）",
    "早班": "早班（A 班）", "小夜": "小夜（P 班）", "大夜": "大夜（N 班）",
    "治疗": "治疗班", "治疗班": "治疗班",
    "一线": "一线", "二线": "二线（24小时值班）", "夜班": "夜班", "急诊": "急诊",
    "手术日": "手术日", "门诊日": "门诊日", "教学": "教学",
    "跟班": "手术跟班（跟班）", "跟台": "手术跟台（跟台）", "跟诊": "跟诊", "助教": "助教",
    "病房白班·一线": "一线（病房白班）", "病房夜班·一线": "一线（病房夜班）",
    "急诊夜班·一线": "一线（急诊夜班）", "病房白班·二线": "二线（病房白班）",
    "病房夜班·二线": "二线（病房夜班）", "急诊夜班·二线": "二线（急诊夜班）",
    "休": "休息", "休息": "休息", "": "—",
}


def shift_label(shift):
    """统一界面班次文案：如 A→早班（A 班）、P→小夜（P 班）、N→大夜（N 班）、治疗→治疗班、休/休息→休息。"""
    sh = shift or ""
    return SHIFT_DISPLAY_LABELS.get(sh, sh or "—")

LEVEL_ORDER = {"N0": 0, "N1": 1, "N2": 2, "N3": 3, "N4": 4}
TITLE_ORDER = {"主任医师": 4, "副主任医师": 3, "主治医师": 2, "住院医师": 1,
               "主任护师": 5, "副主任护师": 4, "主管护师": 3, "护师": 2, "护士": 1}


def level_rank(level):
    return LEVEL_ORDER.get(level or "", -1)


def title_rank(title):
    return TITLE_ORDER.get(title or "", 0)


def has_emergency_surgery_ability(person):
    """急诊夜班二线资格：主治及以上在岗医生（普外科医师），默认具备急诊手术能力。"""
    if not person:
        return False
    if (person.get("category") or "") != "医生" or person.get("status") != "在岗":
        return False
    return title_rank(person.get("title") or "") >= 2


def has_teaching_qualification(person):
    """规培带教资格：默认主治及以上医师具备（档案中标注）。"""
    if not person:
        return False
    if (person.get("category") or "") != "医生":
        return False
    return title_rank(person.get("title") or "") >= 2


def config_to_str(v):
    if isinstance(v, bool):
        return "1" if v else "0"
    return str(v)


def _parse_by_default(key, raw):
    d = DEFAULT_RULES.get(key)
    if isinstance(d, bool):
        return str(raw) in ("1", "True", "true", "是", "on")
    if isinstance(d, int):
        try:
            return int(float(raw))
        except Exception:
            return d
    return str(raw)


def get_config(conn=None):
    cfg = dict(DEFAULT_RULES)
    sql = "SELECT cfg_key, cfg_value FROM rule_config"
    if conn is not None:
        rows = conn.execute(sql).fetchall()
    else:
        with db.db() as c:
            rows = c.execute(sql).fetchall()
    for r in rows:
        k = r["cfg_key"]
        if k in DEFAULT_RULES:
            cfg[k] = _parse_by_default(k, r["cfg_value"])
    return cfg


def update_config(new_values, operator):
    """保存规则参数；有变化的项逐项留痕。返回变更列表。"""
    import db as _db
    old = get_config()
    changes = []
    now = _db.now_str()
    with _db.db() as conn:
        for k, v in new_values.items():
            if k not in DEFAULT_RULES:
                continue
            if isinstance(DEFAULT_RULES[k], bool):
                v = bool(v)
            elif isinstance(DEFAULT_RULES[k], int):
                try:
                    v = int(v)
                except Exception:
                    continue
            else:
                v = str(v)
            if old.get(k) != v:
                conn.execute("INSERT OR REPLACE INTO rule_config (cfg_key, cfg_value, updated_at) VALUES (?,?,?)",
                             (k, config_to_str(v), now))
                label = RULE_LABELS.get(k, k)
                _db.add_log(operator, "规则配置", "修改规则参数", target=label,
                            old_value=_fmt_cfg(old.get(k)), new_value=_fmt_cfg(v), conn=conn)
                changes.append((label, _fmt_cfg(old.get(k)), _fmt_cfg(v)))
    return changes


def _fmt_cfg(v):
    if isinstance(v, bool):
        return "开启" if v else "关闭"
    return str(v)


def fmt_md(dstr):
    """'2027-01-04' -> '1月4日'"""
    d = db.parse_date(dstr)
    return "%d月%d日" % (d.month, d.day)


def fmt_range(date_strs):
    if not date_strs:
        return ""
    ds = sorted(date_strs)
    if len(ds) == 1:
        return fmt_md(ds[0])
    a = db.parse_date(ds[0])
    b = db.parse_date(ds[-1])
    if a.month == b.month and a.year == b.year:
        if a.day == b.day:
            return "%d月%d日" % (a.month, a.day)
        return "%d月%d日–%d日" % (a.month, a.day, b.day)
    return "%d月%d日–%d月%d日" % (a.month, a.day, b.month, b.day)


def expected_assistant_shift(follow_target, date_str, rows, persons):
    """医助跟随规则：组内主治及以上当日有手术日 -> 跟台；否则有门诊日 -> 跟诊；否则休。"""
    doc_ids = []
    for p in persons:
        if p["category"] != "医生":
            continue
        if p["status"] != "在岗":
            continue
        if follow_target and follow_target == p["name"]:
            doc_ids.append(p["id"])
        elif p["group_name"] == follow_target and title_rank(p["title"]) >= 2:
            doc_ids.append(p["id"])
    has_surgery = False
    has_clinic = False
    for r in rows:
        if r["work_date"] != date_str:
            continue
        if r["person_id"] not in doc_ids:
            continue
        sh = r["shift"] or ""
        if "手术日" in sh:
            has_surgery = True
        if "门诊日" in sh:
            has_clinic = True
    if has_surgery:
        return "跟台"
    if has_clinic:
        return "跟诊"
    return "休"


def validate_schedule(month, rows, persons, config, month_str=None, exempt=None):
    """对某月排班全表校验，返回违规列表（dict）。

    rows: [{'person_id', 'work_date', 'shift', 'group_name'}]
    """
    month = month or month_str
    y, m = [int(x) for x in month.split("-")]
    ndays = calendar.monthrange(y, m)[1]
    date_strs = [date(y, m, d).isoformat() for d in range(1, ndays + 1)]
    last_day = date_strs[-1]
    person_by_id = {p["id"]: p for p in persons}
    lookup = {}
    for r in rows:
        lookup[(r["person_id"], r["work_date"])] = r

    violations = []

    def add(rule, rule_name, pid, dlist, anchor, msg, sig=None):
        if sig is None:
            sig = "%s|%s|%s" % (rule, pid if pid is not None else 0, ",".join(sorted(dlist)))
        pname = person_by_id[pid]["name"] if pid in person_by_id else "—"
        violations.append({
            "rule": rule, "rule_name": rule_name, "class": rule_class(rule),
            "person_id": pid, "person_name": pname,
            "dates": sorted(dlist), "date": anchor, "message": msg, "signature": sig,
            "forced": False, "forced_reason": "", "forced_by": "", "forced_at": "",
        })

    def state_of(pid, ds):
        r = lookup.get((pid, ds))
        return r["shift"] if r is not None else None

    max_streak = int(config.get("max_night_streak", 2))
    rest_after = bool(config.get("rest_after_night", True))
    hours_limit = int(config.get("weekly_hours_limit", 50))

    # ---- 逐人：连续夜班上限 / 夜班后强制休息 / 周工时上限 ----
    for p in persons:
        if p["status"] != "在岗":
            continue
        pid = p["id"]
        cat = p["category"]
        if not any(r["person_id"] == pid for r in rows):
            continue
        night_states = NIGHT_STATES.get(cat)
        if night_states:
            run = []

            def close_run(run_dates):
                if not run_dates:
                    return
                if len(run_dates) > max_streak:
                    add("max_night_streak", "连续夜班超限", pid, run_dates, run_dates[-1],
                        "%s %s 连续夜班 %d 个，超过上限 %d 个" % (p["name"], fmt_range(run_dates), len(run_dates), max_streak))
                if rest_after:
                    end_d = db.parse_date(run_dates[-1])
                    next_d = end_d + timedelta(days=1)
                    if next_d.isoformat() <= last_day:
                        ns = state_of(pid, next_d.isoformat())
                        if ns is not None and ns != "休":
                            add("rest_after_night", "夜班后未休息", pid, [next_d.isoformat()], next_d.isoformat(),
                                "%s %s 夜班结束后，次日（%s）未排休（当前：%s）" % (
                                    p["name"], fmt_range(run_dates), fmt_md(next_d.isoformat()), ns))

            for ds in date_strs:
                st = state_of(pid, ds)
                if st in night_states:
                    run.append(ds)
                else:
                    close_run(run)
                    run = []
            close_run(run)

        # 周工时（周一至周日），每班 8h
        weeks = {}
        for ds in date_strs:
            st = state_of(pid, ds)
            if st is None or st == "休":
                continue
            d = db.parse_date(ds)
            monday = (d - timedelta(days=d.weekday())).isoformat()
            weeks.setdefault(monday, []).append(ds)
        for monday, wdates in weeks.items():
            hours = len(wdates) * SHIFT_WORK_HOURS
            if hours > hours_limit:
                anchor = max(wdates)
                mon = db.parse_date(monday)
                sun = mon + timedelta(days=6)
                add("weekly_hours_limit", "周工时超限", pid, [anchor], anchor,
                    "%s %s–%s 周工时 %dh（%d 班×8h），超过上限 %dh" % (
                        p["name"], fmt_md(monday), fmt_md(sun.isoformat()), hours, len(wdates), hours_limit))

    # ---- N2+ 每日覆盖（每个护理组每天至少 1 名 N2+ 在岗，按排班行所属护理组计） ----
    if config.get("n2_daily_coverage", True):
        for g in ("护理一组", "护理二组"):
            for ds in date_strs:
                ok = False
                for r in rows:
                    if r["work_date"] != ds or r["shift"] == "休":
                        continue
                    if (r.get("group_name") or "") != g:
                        continue
                    p = person_by_id.get(r["person_id"])
                    if p is None or p["category"] != "护士" or p["status"] != "在岗":
                        continue
                    if level_rank(p.get("nurse_level")) >= 2:
                        ok = True
                        break
                if not ok:
                    add("n2_daily_coverage", "N2+ 每日覆盖不足", None, [ds], ds,
                        "%s %s 当日无 N2 及以上护士在岗" % (g, fmt_md(ds)),
                        sig="n2_daily_coverage|0|%s|%s" % (ds, g))

    # ---- N0 夜班需同组 N2+ 同上 N 班带教 ----
    if config.get("n0_night_needs_n2", True):
        for r in rows:
            if r["shift"] != "N":
                continue
            p = person_by_id.get(r["person_id"])
            if p is None or p["category"] != "护士" or p["status"] != "在岗":
                continue
            if (p.get("nurse_level") or "") != "N0":
                continue
            g = r.get("group_name") or ""
            ds = r["work_date"]
            has_teacher = False
            for r2 in rows:
                if r2["work_date"] != ds or r2["shift"] != "N" or r2["person_id"] == r["person_id"]:
                    continue
                if (r2.get("group_name") or "") != g:
                    continue
                p2 = person_by_id.get(r2["person_id"])
                if p2 is not None and p2["category"] == "护士" and level_rank(p2.get("nurse_level")) >= 2:
                    has_teacher = True
                    break
            if not has_teacher:
                add("n0_night_needs_n2", "N0 夜班无 N2+ 带教", p["id"], [ds], ds,
                    "%s %s 单独值 N 班，%s 当晚无 N2 及以上护士同上 N 班带教" % (p["name"], fmt_md(ds), g))

    # ---- 孙晓萌不单独值病房夜班/急诊夜班一线，须有二线听班 ----
    if config.get("sun_needs_second_line", True):
        for p in persons:
            if not p.get("needs_backup") or p["status"] != "在岗":
                continue
            for ds in date_strs:
                st = state_of(p["id"], ds)
                if st not in ("病房夜班·一线", "急诊夜班·一线"):
                    continue
                need_second = "病房夜班·二线" if st == "病房夜班·一线" else "急诊夜班·二线"
                has_second = False
                for r in rows:
                    if r["work_date"] != ds or r["shift"] != need_second:
                        continue
                    p2 = person_by_id.get(r["person_id"])
                    if p2 is not None and p2["category"] == "医生" and p2["status"] == "在岗" and title_rank(p2.get("title")) >= 2:
                        has_second = True
                        break
                if not has_second:
                    add("sun_needs_second_line", "夜班一线无二线听班", p["id"], [ds], ds,
                        "%s %s 排「%s」，当日无「%s」听班（不单独值夜班一线）" % (p["name"], fmt_md(ds), st, need_second))

    # ---- 医生班种层级资格（一线住院医执行；二线主治及以上；急诊夜班二线须具备急诊手术能力） ----
    for r in rows:
        sh = r.get("shift") or ""
        if sh not in DOCTOR_FIRST_LINE_SHIFTS and sh not in DOCTOR_SECOND_LINE_SHIFTS:
            continue
        p = person_by_id.get(r.get("person_id"))
        if p is None or p.get("category") != "医生" or p.get("status") != "在岗":
            continue
        ds = r["work_date"]
        if sh in DOCTOR_FIRST_LINE_SHIFTS and (p.get("title") or "") != "住院医师":
            add("doctor_first_line_qualification", "一线班资格不符", p["id"], [ds], ds,
                "%s %s 排「%s」：一线班由住院医师执行（现职称 %s）" % (p["name"], fmt_md(ds), sh, p.get("title") or "—"))
        if sh in DOCTOR_SECOND_LINE_SHIFTS and title_rank(p.get("title") or "") < 2:
            add("doctor_second_line_qualification", "二线班资格不符", p["id"], [ds], ds,
                "%s %s 排「%s」：二线班须主治及以上（现职称 %s）" % (p["name"], fmt_md(ds), sh, p.get("title") or "—"))
        if sh == "急诊夜班·二线" and not has_emergency_surgery_ability(p):
            add("emergency_night_qualification", "急诊夜班二线资格不符", p["id"], [ds], ds,
                "%s %s 排「急诊夜班·二线」：须主治及以上且具备急诊手术能力" % (p["name"], fmt_md(ds)))

    # ---- 手术日/门诊日互斥 ----
    if config.get("surgery_clinic_mutex", True):
        for r in rows:
            if r["shift"] != CONFLICT_SHIFT:
                continue
            p = person_by_id.get(r["person_id"])
            if p is None or p["category"] != "医生" or p["status"] != "在岗":
                continue
            ds = r["work_date"]
            add("surgery_clinic_mutex", "手术日/门诊日冲突", p["id"], [ds], ds,
                "%s %s 同时排「手术日」与「门诊日」，违反手术日/门诊日互斥规则" % (p["name"], fmt_md(ds)))

    # ---- 医助跟随规则 ----
    if config.get("assistant_follow", True):
        for p in persons:
            if p["category"] != "医助" or p["status"] != "在岗":
                continue
            if not any(r["person_id"] == p["id"] for r in rows):
                continue
            ft = p.get("follow_target") or p.get("group_name") or ""
            for ds in date_strs:
                actual = state_of(p["id"], ds)
                if actual is None:
                    continue
                # 事前登记豁免：已被「排班前人员情况」有效登记覆盖的 (医助, 日期) 不参与跟随规则校验（登记日置休为合规）
                if exempt and (p["id"], ds) in exempt:
                    continue
                expect = expected_assistant_shift(ft, ds, rows, persons)
                if actual != expect:
                    add("assistant_follow", "医助跟随不符", p["id"], [ds], ds,
                        "%s %s 排班为「%s」，按跟随对象「%s」当日手术/门诊情况应排「%s」" % (
                            p["name"], fmt_md(ds), actual, ft, expect))

    # ---- 支援中不排班 ----
    if config.get("support_excluded", True):
        for p in persons:
            if p["status"] != "支援中":
                continue
            for r in rows:
                if r["person_id"] == p["id"] and r["shift"] != "休":
                    ds = r["work_date"]
                    add("support_excluded", "支援中人员被排班", p["id"], [ds], ds,
                        "%s 处于支援中状态，不应排班（%s 排「%s」）" % (p["name"], fmt_md(ds), r["shift"]))

    violations.sort(key=lambda v: (v["date"], v["rule"], v["person_id"] if v["person_id"] is not None else 0))
    return violations


def diff_violations(before, after, changed_cells=None):
    """返回与本次改动相关/新增的违规（changed_cells: [(person_id, date_str), ...]）。"""
    before_sigs = set(v["signature"] for v in before)
    changed = set()
    if changed_cells:
        for pid, ds in changed_cells:
            changed.add((pid, ds))
    result = []
    for v in after:
        if v["signature"] not in before_sigs:
            result.append(v)
        elif changed and v["person_id"] is not None:
            for ds in v["dates"]:
                if (v["person_id"], ds) in changed:
                    result.append(v)
                    break
    return result


def compute_group_staffing(persons):
    """医疗组在岗可值班医生（状态为在岗、含组长；科主任编入全科，不计入医疗组冗余）。"""
    res = {"医疗一组": [], "医疗二组": []}
    for p in persons:
        if p["category"] == "医生" and p["status"] == "在岗" and p.get("group_name") in res:
            res[p["group_name"]].append(p["name"])
    return res
