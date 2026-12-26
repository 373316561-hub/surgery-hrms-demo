# -*- coding: utf-8 -*-
"""智能排班：确定性基线排班生成、3 处预设违规注入、草稿/发布/确认、改班/调班落库、支援退出自动重算。"""
import calendar
import json
from datetime import date, timedelta

import db
import rules

# 护理人员 7 日循环（索引 c = (日 - 1) % 7，只依赖当月第几天，与月份天数、起始星期无关）
CYCLE_PATTERNS = {
    "郑丽华": ["A", "A", "N", "休", "休", "A", "P"],
    "李婷":   ["休", "休", "P", "A", "P", "N", "N"],
    "王芳":   ["N", "N", "休", "P", "A", "P", "休"],
    "杨柳":   ["P", "P", "A", "N", "N", "休", "休"],
    "徐丽丽": ["休", "A", "休", "A", "P", "休", "A"],   # 第 9 日（c=1）基线 A；第 10 日（c=2）基线休，供预设 N0 单独夜班演示
    "张倩":   ["A", "P", "休", "A", "N", "休", "P"],
    "刘思思": ["休", "休", "P", "P", "P", "N", "N"],
    "陈静":   ["N", "N", "休", "A", "A", "A", "休"],
    "赵雪":   ["P", "A", "N", "N", "休", "P", "休"],
    "吴雅芳": ["A", "P", "N", "休", "A", "P", "P"],   # 机动：每周 6 班（48h）展示加班/调休换算
    # v0.56 原医助转岗护士（高翔/林小满）：排到护士序列、按护理班（不再排手术跟台）；大小夜后次日休
    "高翔":   ["A", "P", "休", "A", "N", "休", "A"],
    "林小满": ["A", "P", "休", "A", "N", "休", "A"],
}

# 医生按星期（周一..周日）固定模板
# v0.63：医生组每天均有一线、急诊班；高年资二线（独立周排班行，见 legacy_second_line_for_date）。
# 每日覆盖：周一 赵子豪一线/马晓东急诊；周二 赵子豪一线/刘慧敏急诊/陈志远二线；周三 孙晓萌一线/赵子豪急诊；
# 周四 孙晓萌一线/宋佳音急诊/陈志远夜班二线；周五 马晓东一线/郑凯文急诊；周六 赵子豪一线/陈志远急诊+刘慧敏/宋佳音/孙晓萌手术；
# 周日 马晓东一线/孙晓萌+宋佳音急诊+郑凯文/赵子豪手术。所有夜班次日休、周工时≤48h、夜班连续≤2。
DOCTOR_PATTERNS = {
    # v0.48：周六/周日医护正常上班值班并安排手术（医疗一组周一/三/五/日手术，医疗二组周二/四/六手术）
    # v0.63：每日覆盖校验见 v63 测试；所有夜班次日休、连续夜班≤1、周工时≤48h
    "陈志远": ["门诊日", "病房白班·二线", "门诊日", "病房夜班·二线", "休", "急诊夜班·二线", "休"],
    "郑凯文": ["手术日", "门诊日", "急诊夜班·二线", "休", "急诊夜班·二线", "休", "手术日"],
    "赵子豪": ["病房白班·一线", "病房白班·一线", "手术日", "休", "病房白班·一线", "病房白班·一线", "手术日"],
    "刘慧敏": ["急诊夜班·二线", "休", "休", "手术日", "门诊日", "手术日", "休"],
    "宋佳音": ["休", "急诊夜班·二线", "休", "急诊夜班·二线", "休", "手术日", "急诊夜班·二线"],
    "孙晓萌": ["休", "手术日", "病房白班·一线", "病房夜班·一线", "休", "手术日", "急诊夜班·一线"],
    # v0.55 原医助组长转岗医师：排在医生序列；周一门诊、周二至周五手术跟台、周六休、周日补一线（周工时 48h）
    "马晓东": ["门诊日", "跟台", "跟台", "跟台", "跟台", "休", "病房白班·一线"],
}

# v0.63：旧版月度/双周排班的二线听班周排班（高年资医生：副主任医师及以上，一人一周，周一至周日同一人，24h 听班）
# 独立于个人行展示，不妨碍本人门诊/手术固定班；日期轮转与智能排班一致按自然周切换。
LEGACY_SECOND_LINE_MIN_RANK = 3


def legacy_second_line_people(persons=None):
    """高年资二线医生：在岗、医生、职称为副主任医师及以上，副主任医师优先，同职称按工号。"""
    persons = persons if persons is not None else db.get_persons()
    elig = [p for p in persons if p.get("category") == "医生" and p.get("status") == "在岗"
            and rules.title_rank(p.get("title") or "") >= LEGACY_SECOND_LINE_MIN_RANK]
    return sorted(elig, key=lambda p: (abs(rules.title_rank(p.get("title") or "") - LEGACY_SECOND_LINE_MIN_RANK), p["id"]))


def legacy_second_line_for_date(ds, persons=None):
    """返回某日高年资二线值班医生（按自然周轮换：一人一周，周一至周日同一人；独立听班，不占个人行）。"""
    people = legacy_second_line_people(persons)
    if not people:
        return None
    d = db.parse_date(ds)
    monday = d - timedelta(days=d.weekday())
    idx = (monday - date(2024, 1, 1)).days // 7
    return people[idx % len(people)]


def legacy_second_line_map(dates, persons=None):
    """日期 -> 高年资二线值班医生（dict），用于旧版月度/已审核总排班独立二线行展示。"""
    persons = persons if persons is not None else db.get_persons()
    out = {}
    for ds in dates:
        p = legacy_second_line_for_date(ds, persons)
        if p is not None:
            out[ds] = p
    return out

# 3 处预设违规的固定注入位置（独立于月份长度和起始星期）
PRESET_YANGLIU_DAYS = (17, 18, 19)     # 杨柳连续 N 班 3 个（第 17 日基线为 A，改为 N；第 20 日基线为休）
PRESET_XULILI_DAY = 9                  # 徐丽丽（N0）第 9 日单独 N 班（基线为 A；第 10 日基线为休）
DOCTOR_SURGERY_WEEKDAYS = (0, 2, 4)    # 一组手术日：周一、周三、周五


def generate_baseline(month, persons):
    """生成干净（无违规）的基线排班行列表。支援中/离职人员不进入排班池。"""
    y, m = [int(x) for x in month.split("-")]
    ndays = calendar.monthrange(y, m)[1]
    rows = []
    for d in range(1, ndays + 1):
        dt = date(y, m, d)
        c = (d - 1) % 7
        wd = dt.weekday()
        ds = dt.isoformat()
        day_rows = []
        for p in persons:
            if p.get("status") != "在岗":
                continue
            cat = p["category"]
            if cat == "护士":
                pat = CYCLE_PATTERNS.get(p["name"])
                shift = pat[c] if pat else "休"
                group = p.get("group_name") or "机动"
            elif cat == "医生":
                pat = DOCTOR_PATTERNS.get(p["name"])
                shift = pat[wd] if pat else "休"
                group = p.get("group_name") or "全科"
            else:
                shift = "休"
                group = p.get("group_name") or "全科"
            day_rows.append({"person_id": p["id"], "work_date": ds, "shift": shift, "group_name": group})
        # 医助：按组内主治及以上当日手术日/门诊日推导
        for p in persons:
            if p.get("status") != "在岗" or p["category"] != "医助":
                continue
            ft = p.get("follow_target") or p.get("group_name") or ""
            exp = rules.expected_assistant_shift(ft, ds, day_rows, persons)
            for r in day_rows:
                if r["person_id"] == p["id"]:
                    r["shift"] = exp
        rows.extend(day_rows)
    return rows


def _get_row(rows, person_id, ds):
    for r in rows:
        if r["person_id"] == person_id and r["work_date"] == ds:
            return r
    return None


def inject_preset_violations(month, persons, rows):
    """在干净基线上注入 3 处预设违规，返回注入说明列表。"""
    y, m = [int(x) for x in month.split("-")]
    ndays = calendar.monthrange(y, m)[1]
    by_name = {p["name"]: p for p in persons}
    notes = []

    # ① 杨柳连续 N 班 3 个
    p = by_name.get("杨柳")
    if p and p["status"] == "在岗":
        ok = True
        for day in PRESET_YANGLIU_DAYS:
            if day > ndays:
                ok = False
                break
            r = _get_row(rows, p["id"], date(y, m, day).isoformat())
            if r is None:
                ok = False
                break
        if ok:
            for day in PRESET_YANGLIU_DAYS:
                _get_row(rows, p["id"], date(y, m, day).isoformat())["shift"] = "N"
            notes.append("① 杨柳 %d–%d 日连续 N 班 3 个（超过连续夜班上限 2）" % (PRESET_YANGLIU_DAYS[0], PRESET_YANGLIU_DAYS[-1]))

    # ② 徐丽丽（N0）单独 N 班、同组当晚无 N2+ 带教
    p = by_name.get("徐丽丽")
    if p and p["status"] == "在岗" and PRESET_XULILI_DAY <= ndays:
        r = _get_row(rows, p["id"], date(y, m, PRESET_XULILI_DAY).isoformat())
        if r is not None:
            r["shift"] = "N"
            notes.append("② 徐丽丽（N0）%d 日单独值 N 班（同组当晚无 N2 及以上护士同上 N 班）" % PRESET_XULILI_DAY)

    # ③ 郑凯文 手术日 + 门诊日 冲突（当月第一个一组手术日）
    p = by_name.get("郑凯文")
    if p and p["status"] == "在岗":
        for day in range(1, ndays + 1):
            dt = date(y, m, day)
            if dt.weekday() not in DOCTOR_SURGERY_WEEKDAYS:
                continue
            r = _get_row(rows, p["id"], dt.isoformat())
            # v0.63：仅在实际手术日注入冲突，避免把周五急诊二线改为冲突导致当日急诊空缺
            if r is not None and r["shift"] == "手术日":
                r["shift"] = rules.CONFLICT_SHIFT
                notes.append("③ 郑凯文 %s（一组手术日）同时排手术日与门诊日（违反手术/门诊互斥）" % rules.fmt_md(dt.isoformat()))
                break
    return notes


def generate_rows_with_presets_ex(month, persons):
    """生成月度行（含 3 处预设违规）+ 事前登记优先 + 排班智能体自动重排（月度）。返回 (rows, notes, info)。

    顺序：干净基线 → 注入 3 处预设演示违规（记录 preset_cells）→ 应用事前登记（登记优先，覆盖到的预设单元格置休）
    → 若有事前登记：自动重排（仅针对登记新引入的违规，protected_cells = 仍生效的预设演示单元格不可改动）
    → 最终校验（带事前登记 exempt）。无任何事前登记时与原版完全一致：notes 仍为 3 条预设说明，info 计数为 0。
    """
    rows = generate_baseline(month, persons)
    base_map = {(r["person_id"], r["work_date"]): r["shift"] for r in rows}
    preset_notes = inject_preset_violations(month, persons, rows)
    preset_cells = set((r["person_id"], r["work_date"]) for r in rows
                       if r["shift"] != base_map.get((r["person_id"], r["work_date"])))
    y, m = [int(x) for x in month.split("-")]
    start_s = date(y, m, 1).isoformat()
    end_s = date(y, m, calendar.monthrange(y, m)[1]).isoformat()
    info = {"applied": [], "applied_count": 0, "person_days": 0, "repairs": [], "repairs_count": 0,
            "residual_violations": 0, "preset_overridden": 0,
            "preset_effective": len(preset_notes), "preset_injected": len(preset_notes)}
    applied = []
    repairs = []
    conditioned = set()
    overridden = set()
    exempt = set()
    try:
        import preplan as pp
        rows, applied, conditioned = pp.apply_to_rows(rows, start_s, end_s, persons)
        overridden = preset_cells & conditioned
        protected = preset_cells - conditioned
        if applied:
            rp = pp.repair_month_rows(month, rows, persons, rules.get_config(), conditioned, protected_cells=protected)
            repairs = rp.get("repairs") or []
        exempt = pp.exempt_cells(start_s, end_s)
    except Exception as e:
        info["error"] = str(e)
    try:
        vs = rules.validate_schedule(month, rows, persons, rules.get_config(), exempt=exempt)
    except Exception:
        vs = []
    # 实际仍生效的预设演示点（按 规则 + 预设人员 统计）
    alive = 0
    pid_by_name = {p["name"]: p["id"] for p in persons}
    for rule_key, pname in (("max_night_streak", "杨柳"), ("n0_night_needs_n2", "徐丽丽"), ("surgery_clinic_mutex", "郑凯文")):
        pid = pid_by_name.get(pname)
        if any((v["rule"] == rule_key and v["person_id"] == pid) for v in vs):
            alive += 1
    info.update({
        "applied": applied, "applied_count": len(applied),
        "person_days": sum(int(a.get("overlap_days") or 0) for a in applied),
        "repairs": repairs, "repairs_count": len(repairs),
        "residual_violations": len(vs),
        "preset_overridden": len(overridden),
        "preset_effective": alive,
        "preset_injected": len(preset_notes),
    })
    notes = list(preset_notes)
    if applied:
        if overridden:
            notes.append("其中 %d 个预设演示单元格已由事前登记优先置休（不再注入）" % len(overridden))
        notes.append("排班智能体：按事前登记规避 %d 条 / %d 人天；自动重排 %d 处；剩余违规 %d 处" % (
            info["applied_count"], info["person_days"], info["repairs_count"], info["residual_violations"]))
    return rows, notes, info


def generate_rows_with_presets(month, persons):
    """兼容包装：返回 (rows, notes)。"""
    rows, notes, info = generate_rows_with_presets_ex(month, persons)
    return rows, notes


# ---------------------------------------------------------------------------
# 月份与排班表读取
# ---------------------------------------------------------------------------
def get_month_meta(month):
    with db.db() as conn:
        r = conn.execute("SELECT * FROM schedules_months WHERE month=?", (month,)).fetchone()
        return dict(r) if r else None


def get_month_status(month):
    meta = get_month_meta(month)
    return meta["status"] if meta else None


def list_months():
    with db.db() as conn:
        return db.rows_to_dicts(conn.execute("SELECT * FROM schedules_months ORDER BY month").fetchall())


def get_month_rows(month):
    with db.db() as conn:
        return db.rows_to_dicts(conn.execute(
            "SELECT * FROM schedule_rows WHERE month=? ORDER BY work_date, person_id", (month,)).fetchall())


def rows_lookup(rows):
    return {(r["person_id"], r["work_date"]): r for r in rows}


# ---------------------------------------------------------------------------
# v0.58：统一排班读取入口（智能双周 / 历史双周 / 历史月度）
# 优先级：智能双周 ss_rows（含旧智能月） > 历史双周已发布 bw_rows > 历史月度 schedule_rows
# ---------------------------------------------------------------------------
def _is_period_key(key):
    try:
        import biweek
        return biweek.is_valid_period_key(str(key))
    except Exception:
        return False


def _period_key_for_date(ds):
    import biweek
    return biweek.period_key_for(db.parse_date(ds))


def _period_dates_str(pk):
    import biweek
    return biweek.period_dates(pk)


def _smart_rows_for_key(key):
    """按智能排班 ss_rows 上午/下午/夜间有效格子展开为统一排班行（含不可排班覆盖）。"""
    try:
        import smart_schedule as ss
    except Exception:
        return []
    with db.db() as conn:
        raw = db.rows_to_dicts(conn.execute(
            "SELECT * FROM ss_rows WHERE month=? ORDER BY work_date, person_id", (key,)).fetchall())
    if not raw:
        return []
    cells = {}
    for r in raw:
        cells[(r["person_id"], r["work_date"])] = {
            "am": r.get("am_code") or "", "pm": r.get("pm_code") or "",
            "night": r.get("night_code") or "", "main": r.get("main_shift") or "",
            "group_name": r.get("group_name") or "", "month": key,
        }
    try:
        amap = ss.availability_map(key)
    except Exception:
        amap = {}
    dates = []
    try:
        dates = [d.isoformat() if hasattr(d, "isoformat") else str(d) for d in ss.month_dates(key)]
    except Exception:
        dates = sorted(set(r["work_date"] for r in raw))
    rows = []
    for p in db.get_persons():
        if p.get("status") != "在岗":
            continue
        pid = p["id"]
        home_group = p.get("group_name") or ""
        for ds in dates:
            k = (pid, ds)
            c = cells.get(k) or {}
            ae = amap.get(k)
            try:
                shift = ss._main_shift_for(p, c, ae)
            except Exception:
                shift = "休"
            if ae is not None:
                am = pm = night = ""
                group = c.get("group_name") or home_group
                shift = "休"
            else:
                try:
                    eff = ss._effective_cell(cells, amap, pid, ds)
                except Exception:
                    eff = c
                am = eff.get("am") or ""
                pm = eff.get("pm") or ""
                night = eff.get("night") or ""
                group = c.get("group_name") or home_group
            rows.append({"person_id": pid, "work_date": ds, "shift": shift, "group_name": group,
                         "am": am, "pm": pm, "night": night, "source": "智能双周", "key": key})
    return rows


def _legacy_bw_rows_for_key(key, published_only=True):
    """历史双周排班 bw_rows 转统一排班行；周期不存在/未发布返回 None，已发布但无行返回 []。"""
    with db.db() as conn:
        per = conn.execute("SELECT status FROM bw_periods WHERE period_key=?", (key,)).fetchone()
        if per is None:
            return None
        if published_only and per["status"] != "已发布":
            return None
        raw = db.rows_to_dicts(conn.execute(
            "SELECT * FROM bw_rows WHERE period_key=? ORDER BY work_date, person_id", (key,)).fetchall())
    out = []
    for r in raw:
        out.append({"person_id": r["person_id"], "work_date": r["work_date"],
                    "shift": r.get("shift") or "休", "group_name": r.get("group_name") or "",
                    "am": "", "pm": "", "night": "", "source": "双周排班", "key": key})
    return out


def _monthly_rows_for_key(ym):
    out = []
    with db.db() as conn:
        raw = db.rows_to_dicts(conn.execute(
            "SELECT * FROM schedule_rows WHERE month=? ORDER BY work_date, person_id", (ym,)).fetchall())
    for r in raw:
        out.append({"person_id": r["person_id"], "work_date": r["work_date"],
                    "shift": r.get("shift") or "休", "group_name": r.get("group_name") or "",
                    "am": "", "pm": "", "night": "", "source": "月度排班", "key": ym})
    return out


def _apply_availability_rows(rows, key):
    """统一应用不可排班数据（已批准休假/公务外出/排班前登记/支援中/离职）：不错误计入正常出勤。"""
    if not rows:
        return rows
    try:
        import smart_schedule as ss
        amap = ss.availability_map(key)
    except Exception:
        amap = {}
    if not amap:
        return rows
    out = []
    for r in rows:
        if (r["person_id"], r["work_date"]) in amap:
            r = dict(r)
            r["shift"] = "休"
            r["am"] = ""
            r["pm"] = ""
            r["night"] = ""
            r["unavailable"] = True
        out.append(r)
    return out


def schedule_rows_for_key(key):
    """统一绩效/统计排班读取入口：接受双周周期 key 或自然月 YYYY-MM。
    按日期优先级整合：智能双周 ss_rows 有效格子 > 历史双周已发布 bw_rows > 历史月度 schedule_rows。"""
    key = str(key or "")
    if _is_period_key(key):
        with db.db() as conn:
            n_ss = conn.execute("SELECT COUNT(*) FROM ss_rows WHERE month=?", (key,)).fetchone()[0]
        if n_ss:
            return _smart_rows_for_key(key)
        bw_rows = _legacy_bw_rows_for_key(key, published_only=True)
        if bw_rows is not None:
            return _apply_availability_rows(bw_rows, key)
        return _apply_availability_rows(_monthly_rows_for_key(key), key)
    if len(key) < 7:
        return []
    ym = key[:7]
    try:
        dates = [d.isoformat() for d in db.month_dates(ym)]
    except Exception:
        return []
    if not dates:
        return []
    # 历史智能月度排班（ss_rows 以自然月 YYYY-MM 存储）：该自然月有智能排班行时优先读取，
    # 避免与同月双周周期行混用；无自然月智能行时再按日期聚合重叠双周周期。
    try:
        with db.db() as conn:
            n_ss_ym = conn.execute("SELECT COUNT(*) FROM ss_rows WHERE month=?", (ym,)).fetchone()[0]
        if n_ss_ym:
            return _smart_rows_for_key(ym)
    except Exception:
        pass
    try:
        import biweek
    except Exception:
        return _apply_availability_rows(_monthly_rows_for_key(ym), ym)
    start_d = db.parse_date(dates[0]); end_d = db.parse_date(dates[-1])
    pks = []
    d = start_d
    while d <= end_d:
        pk = biweek.period_key_for(d)
        if pk not in pks:
            pks.append(pk)
        d = db.parse_date(pk) + timedelta(days=14)
    date_set = set(dates)
    covered = set()
    rows_out = []
    for pk in pks:
        with db.db() as conn:
            n_ss = conn.execute("SELECT COUNT(*) FROM ss_rows WHERE month=?", (pk,)).fetchone()[0]
        if not n_ss:
            continue
        pdates = set(biweek.period_dates(pk)) & date_set
        if not pdates:
            continue
        for r in _smart_rows_for_key(pk):
            if r["work_date"] in date_set:
                rows_out.append(r)
        covered.update(pdates)
    for pk in pks:
        pdates = set(biweek.period_dates(pk)) & date_set
        rem = pdates - covered
        if not rem:
            continue
        bw_rows = _legacy_bw_rows_for_key(pk, published_only=True)
        if bw_rows is None:
            continue
        for r in bw_rows:
            if r["work_date"] in rem:
                rows_out.append(r)
        covered.update(rem)
    rem_dates = date_set - covered
    if rem_dates:
        for r in _monthly_rows_for_key(ym):
            if r["work_date"] in rem_dates:
                rows_out.append(r)
    return _apply_availability_rows(rows_out, ym)


def unified_schedule_entry(person_id, work_date):
    """单日单人考勤基准读取：返回 {shift, group_name, source, kind, key, am, pm, night}。"""
    ds = db.parse_date(work_date).isoformat()
    pk = _period_key_for_date(ds)
    ym = ds[:7]
    person = db.get_person(person_id) or {}
    home_group = person.get("group_name") or ""

    def _smart_one(key):
        try:
            import smart_schedule as ss
        except Exception:
            return None
        with db.db() as conn:
            row = conn.execute(
                "SELECT * FROM ss_rows WHERE month=? AND person_id=? AND work_date=? LIMIT 1",
                (key, person_id, ds)).fetchone()
            n_key = conn.execute("SELECT COUNT(*) FROM ss_rows WHERE month=?", (key,)).fetchone()[0]
        if not n_key:
            return None
        if row is None:
            return {"shift": "休", "group_name": home_group, "source": "智能双周", "kind": "smart", "key": key,
                    "am": "", "pm": "", "night": ""}
        r = dict(row)
        c = {"am": r.get("am_code") or "", "pm": r.get("pm_code") or "", "night": r.get("night_code") or "",
             "main": r.get("main_shift") or "", "group_name": r.get("group_name") or "", "month": key}
        try:
            amap = ss.availability_map(key)
        except Exception:
            amap = {}
        ae = amap.get((person_id, ds))
        if ae is not None:
            return {"shift": "休", "group_name": c.get("group_name") or home_group, "source": "智能双周",
                    "kind": "smart", "key": key, "am": "", "pm": "", "night": ""}
        try:
            shift = ss._main_shift_for(person, c, None)
        except Exception:
            shift = "休"
        return {"shift": shift, "group_name": c.get("group_name") or home_group, "source": "智能双周",
                "kind": "smart", "key": key, "am": c.get("am") or "", "pm": c.get("pm") or "",
                "night": c.get("night") or ""}

    ent = _smart_one(pk)
    if ent is not None:
        return ent
    if ym != pk:
        ent = _smart_one(ym)
        if ent is not None:
            return ent
    with db.db() as conn:
        per = conn.execute("SELECT status FROM bw_periods WHERE period_key=?", (pk,)).fetchone()
        if per is not None and per["status"] == "已发布":
            r = conn.execute(
                "SELECT shift, group_name FROM bw_rows WHERE period_key=? AND person_id=? AND work_date=? LIMIT 1",
                (pk, person_id, ds)).fetchone()
            if r is not None:
                return {"shift": r["shift"] or "休", "group_name": r["group_name"] or home_group,
                        "source": "双周排班", "kind": "legacy_biweek", "key": pk, "am": "", "pm": "", "night": ""}
            return {"shift": "休", "group_name": home_group, "source": "双周排班", "kind": "legacy_biweek",
                    "key": pk, "am": "", "pm": "", "night": ""}
        r = conn.execute(
            "SELECT shift, group_name FROM schedule_rows WHERE month=? AND person_id=? AND work_date=? ORDER BY id DESC LIMIT 1",
            (ym, person_id, ds)).fetchone()
        if r is not None:
            return {"shift": r["shift"] or "休", "group_name": r["group_name"] or home_group,
                    "source": "月度排班", "kind": "monthly", "key": ym, "am": "", "pm": "", "night": ""}
        r = conn.execute(
            "SELECT shift, group_name FROM schedule_rows WHERE month=? AND person_id=? AND work_date=? ORDER BY id DESC LIMIT 1",
            (pk, person_id, ds)).fetchone()
        if r is not None:
            return {"shift": r["shift"] or "休", "group_name": r["group_name"] or home_group,
                    "source": "双周排班", "kind": "schedule_rows", "key": pk, "am": "", "pm": "", "night": ""}
        r = conn.execute(
            "SELECT shift, group_name FROM schedule_rows WHERE person_id=? AND work_date=? ORDER BY id DESC LIMIT 1",
            (person_id, ds)).fetchone()
        if r is not None:
            return {"shift": r["shift"] or "休", "group_name": r["group_name"] or home_group,
                    "source": "排班", "kind": "schedule_rows", "key": "", "am": "", "pm": "", "night": ""}
    return {"shift": "", "group_name": home_group, "source": "无排班", "kind": "none", "key": "",
            "am": "", "pm": "", "night": ""}


def annotate_violations(month, violations, rows=None):
    """根据 schedule_changes 中仍生效的强制记录，为违规标注「已强制」及理由。"""
    if not violations:
        return violations
    if rows is None:
        rows = get_month_rows(month)
    lookup = rows_lookup(rows)
    with db.db() as conn:
        forced_changes = db.rows_to_dicts(conn.execute(
            "SELECT * FROM schedule_changes WHERE month=? AND forced=1 ORDER BY id DESC", (month,)).fetchall())
    for v in violations:
        v["forced"] = False
        v["forced_reason"] = ""
        v["forced_by"] = ""
        v["forced_at"] = ""
        for ch in forced_changes:
            try:
                sigs = json.loads(ch.get("forced_rules") or "[]")
            except Exception:
                sigs = []
            if v["signature"] not in sigs:
                continue
            cur = lookup.get((ch["person_id"], ch["work_date"]))
            if cur is not None and cur["shift"] == ch["new_shift"]:
                v["forced"] = True
                v["forced_reason"] = ch.get("reason") or ""
                v["forced_by"] = ch.get("operator") or ""
                v["forced_at"] = ch.get("created_at") or ""
                break
    return violations


def _preplan_exempt(month):
    """当月豁免集合（供校验器仅对 assistant_follow 生效）：「排班前人员情况」有效登记 + 两层排班可用性不可用单元格
    （已批准休假 / 公务外出 / 长期状态 / 支援中 / 离职 / 排班前登记）；异常返回空集/已有部分。"""
    exempt = set()
    try:
        import preplan as pp
        y, m = [int(x) for x in str(month).split("-")]
        start_s = date(y, m, 1).isoformat()
        end_s = date(y, m, calendar.monthrange(y, m)[1]).isoformat()
        exempt |= pp.exempt_cells(start_s, end_s)
    except Exception:
        pass
    try:
        import twolayer as tl
        exempt |= set(tl.availability_cells(month))
    except Exception:
        pass
    return exempt


def get_violations(month, annotate=True):
    rows = get_month_rows(month)
    persons = db.get_persons()
    cfg = rules.get_config()
    vs = rules.validate_schedule(month, rows, persons, cfg, exempt=_preplan_exempt(month))
    if annotate:
        vs = annotate_violations(month, vs, rows)
    return vs


# ---------------------------------------------------------------------------
# 草稿生成、发布、确认
# ---------------------------------------------------------------------------
def generate_draft(month, operator):
    status = get_month_status(month)
    if status == "published":
        return {"ok": False, "msg": "该月排班已发布，不能覆盖已发布排班。如需重排请选择其他月份或重置演示数据。"}
    with db.db() as conn:
        pending = conn.execute("SELECT COUNT(*) FROM substitution_gaps WHERE month=? AND status='待替班'", (month,)).fetchone()[0]
    if pending > 0:
        return {"ok": False, "msg": "该月存在 %d 个待替班缺口，请先完成替班后再重新生成。" % pending}
    persons = db.get_persons()
    in_pool = [p for p in persons if p["status"] == "在岗"]
    if not in_pool:
        return {"ok": False, "msg": "当前没有在岗人员，无法生成排班。"}
    rows, notes, info = generate_rows_with_presets_ex(month, persons)
    now = db.now_str()
    replaced = status == "draft"
    with db.db() as conn:
        conn.execute("DELETE FROM schedule_confirmations WHERE month=?", (month,))
        conn.execute("DELETE FROM schedule_rows WHERE month=?", (month,))
        conn.execute("DELETE FROM substitution_gaps WHERE month=?", (month,))
        if status is None:
            conn.execute("INSERT INTO schedules_months (month, status, created_at, created_by, published_at, published_by) VALUES (?,?,?,?,?,?)",
                         (month, "draft", now, operator, "", ""))
        else:
            conn.execute("UPDATE schedules_months SET status='draft', created_at=?, created_by=?, published_at='', published_by='' WHERE month=?",
                         (now, operator, month))
        conn.executemany("INSERT INTO schedule_rows (month, person_id, work_date, shift, group_name) VALUES (?,?,?,?,?)",
                         [(month, r["person_id"], r["work_date"], r["shift"], r["group_name"]) for r in rows])
        pp_note = ""
        if info.get("applied_count") or info.get("repairs_count"):
            pp_note = "；排班智能体：按事前登记规避 %d 条 / %d 人天；自动重排 %d 处；剩余违规 %d 处" % (
                info["applied_count"], info["person_days"], info["repairs_count"], info["residual_violations"])
        detail_txt = "已注入 %d 处预设违规演示点：%s%s" % (
            info.get("preset_effective", len(notes)), "；".join(notes) if notes else "无", pp_note)
        db.add_log(operator, "排班", "替换排班草稿" if replaced else "生成排班草稿",
                   target="%s 排班草稿" % month, old_value="旧草稿" if replaced else "无",
                   new_value="共 %d 条排班（在岗 %d 人）" % (len(rows), len(in_pool)),
                   detail=detail_txt, conn=conn)
        if info.get("applied_count") or info.get("repairs_count"):
            desc = []
            for a in info.get("applied") or []:
                desc.append("%s %s %s（%d 天）" % (
                    a["person_name"], a["reason_type"], "、".join(rules.fmt_md(x) for x in (a.get("overlap_dates") or [])),
                    int(a.get("overlap_days") or 0)))
            desc.extend(info.get("repairs") or [])
            db.add_log(operator, "排班前情况", "排班智能体规避与重排", target="月度排班 %s" % month,
                       new_value="规避 %d 条 / %d 人天；自动重排 %d 处；剩余违规 %d 处" % (
                           info["applied_count"], info["person_days"], info["repairs_count"], info["residual_violations"]),
                       detail="；".join(desc)[:2000], conn=conn)
    return {"ok": True, "replaced": replaced, "notes": notes, "row_count": len(rows), "preplan": info}


def publish_month(month, operator):
    meta = get_month_meta(month)
    if meta is None:
        return {"ok": False, "msg": "该月尚未生成排班草稿。"}
    if meta["status"] == "published":
        return {"ok": False, "msg": "该月排班已经发布，无需重复发布。"}
    vs = get_violations(month, annotate=True)
    unforced = [v for v in vs if not v["forced"]]
    now = db.now_str()
    with db.db() as conn:
        conn.execute("UPDATE schedules_months SET status='published', published_at=?, published_by=? WHERE month=?",
                     (now, operator, month))
        conn.execute("DELETE FROM schedule_confirmations WHERE month=?", (month,))
        pids = [r[0] for r in conn.execute("SELECT DISTINCT person_id FROM schedule_rows WHERE month=? ORDER BY person_id", (month,)).fetchall()]
        for pid in pids:
            conn.execute("INSERT INTO schedule_confirmations (month, person_id, status, note, updated_at) VALUES (?,?,?,?,?)",
                         (month, pid, "待确认", "", now))
        db.add_log(operator, "排班", "发布排班", target="%s 排班" % month, old_value="草稿", new_value="已发布",
                   detail="发布时未处理违规 %d 处，已强制保留违规 %d 处；已发布给 %d 名人员确认" % (
                       len(unforced), len(vs) - len(unforced), len(pids)), conn=conn)
    return {"ok": True, "unresolved": len(unforced), "forced": len(vs) - len(unforced), "persons": len(pids)}


def get_confirmations(month):
    with db.db() as conn:
        rows = conn.execute(
            "SELECT c.month, c.person_id, c.status, c.note, c.updated_at, p.name, p.category, p.title, p.group_name "
            "FROM schedule_confirmations c JOIN persons p ON p.id = c.person_id WHERE c.month=? ORDER BY p.id", (month,)).fetchall()
        return db.rows_to_dicts(rows)


def set_confirmation(month, person_id, status, operator, note=""):
    person = db.get_person(person_id)
    pname = person["name"] if person else str(person_id)
    now = db.now_str()
    with db.db() as conn:
        old = conn.execute("SELECT status FROM schedule_confirmations WHERE month=? AND person_id=?", (month, person_id)).fetchone()
        old_status = old["status"] if old else "未发布"
        conn.execute("UPDATE schedule_confirmations SET status=?, note=?, updated_at=? WHERE month=? AND person_id=?",
                     (status, note, now, month, person_id))
        db.add_log(operator or pname, "排班", "确认排班" if status == "已确认" else "标记排班异议",
                   target="%s %s" % (pname, month), old_value=old_status, new_value=status, detail=note, conn=conn)
    return {"ok": True}


def confirm_all(month, operator):
    now = db.now_str()
    with db.db() as conn:
        rows = conn.execute("SELECT c.person_id, c.status, p.name FROM schedule_confirmations c JOIN persons p ON p.id=c.person_id WHERE c.month=?", (month,)).fetchall()
        pending_names = [r["name"] for r in rows if r["status"] != "已确认"]
        conn.execute("UPDATE schedule_confirmations SET status='已确认', note='一键全员确认（演示）', updated_at=? WHERE month=?", (now, month))
        db.add_log(operator, "排班", "一键全员确认（演示）", target="%s 排班" % month,
                   old_value="待确认/有异议 %d 人" % len(pending_names), new_value="全员已确认 %d 人" % len(rows),
                   detail="、".join(pending_names) if pending_names else "此前均已确认", conn=conn)
    return {"ok": True, "count": len(rows)}


# ---------------------------------------------------------------------------
# 改班 / 调班 / 落库辅助
# ---------------------------------------------------------------------------
def commit_row_change(conn, month, row, new_shift, new_group, operator, source, forced=False, reason="", relevant=None):
    """把一行排班改为新值并写入 schedule_changes（调用方负责在同一个 conn 内写审计日志）。"""
    old_shift = row["shift"]
    old_group = row.get("group_name") or ""
    if new_group is None:
        new_group = old_group
    conn.execute("UPDATE schedule_rows SET shift=?, group_name=? WHERE month=? AND person_id=? AND work_date=?",
                 (new_shift, new_group, month, row["person_id"], row["work_date"]))
    relevant = relevant or []
    vsum = "；".join(v["message"] for v in relevant)
    sigs = json.dumps([v["signature"] for v in relevant], ensure_ascii=False)
    conn.execute(
        "INSERT INTO schedule_changes (month, person_id, work_date, old_shift, new_shift, old_group, new_group, forced, reason, violation_summary, forced_rules, operator, source, created_at) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (month, row["person_id"], row["work_date"], old_shift, new_shift, old_group, new_group,
         1 if forced else 0, reason or "", vsum, sigs, operator, source, db.now_str()))
    return old_shift, old_group


def apply_manual_edit(month, person_id, work_date, new_shift, operator, forced=False, reason="", relevant=None):
    status = get_month_status(month)
    if status is None:
        return {"ok": False, "msg": "该月暂无排班。"}
    person = db.get_person(person_id)
    if person is None:
        return {"ok": False, "msg": "人员不存在。"}
    if person["status"] == "支援中":
        return {"ok": False, "msg": "%s 处于支援中状态，不参与排班。" % person["name"]}
    if forced and not (reason or "").strip():
        return {"ok": False, "msg": "强制排班必须填写理由。"}
    rows = get_month_rows(month)
    row = rows_lookup(rows).get((person_id, work_date))
    if row is None:
        return {"ok": False, "msg": "未找到该人员当日排班记录。"}
    old_shift = row["shift"]
    if old_shift == new_shift and not relevant:
        return {"ok": False, "msg": "新班次与当前班次相同，无需修改。"}
    with db.db() as conn:
        commit_row_change(conn, month, row, new_shift, row.get("group_name") or "", operator, "手动改班",
                          forced=forced, reason=reason, relevant=relevant)
        vsum = "；".join(v["message"] for v in (relevant or []))
        db.add_log(operator, "排班", "手动改班（强制）" if forced else "手动改班",
                   target="%s %s %s" % (person["name"], month, rules.fmt_md(work_date)),
                   old_value=old_shift, new_value=new_shift, forced=forced, reason=reason or "",
                   detail=vsum if vsum else "校验通过，无违规", conn=conn)
    return {"ok": True, "old": old_shift, "new": new_shift}


def build_edited_rows(month, edits):
    """edits: [(person_id, work_date, new_shift, new_group_or_None)] → 返回修改后的行副本。"""
    rows = [dict(r) for r in get_month_rows(month)]
    for pid, wd, ns, ng in edits:
        for r in rows:
            if r["person_id"] == pid and r["work_date"] == wd:
                r["shift"] = ns
                if ng is not None:
                    r["group_name"] = ng
                break
        else:
            rows.append({"person_id": pid, "work_date": wd, "shift": ns, "group_name": ng or ""})
    return rows


def preview_edit(month, person_id, work_date, new_shift):
    cfg = rules.get_config()
    persons = db.get_persons()
    before_rows = get_month_rows(month)
    exempt = _preplan_exempt(month)
    before = rules.validate_schedule(month, before_rows, persons, cfg, exempt=exempt)
    after_rows = build_edited_rows(month, [(person_id, work_date, new_shift, None)])
    after = rules.validate_schedule(month, after_rows, persons, cfg, exempt=exempt)
    relevant = rules.diff_violations(before, after, [(person_id, work_date)])
    before_sigs = set(v["signature"] for v in before)
    after_sigs = set(v["signature"] for v in after)
    resolved = [v for v in before if v["signature"] not in after_sigs]
    return {"relevant": relevant, "resolved": resolved, "before_count": len(before), "after_count": len(after)}


def preview_swap(month, pid_a, pid_b, work_date):
    cfg = rules.get_config()
    persons = db.get_persons()
    p_by_id = {p["id"]: p for p in persons}
    if pid_a == pid_b:
        return {"ok": False, "msg": "请选择两名不同的人员。"}
    pa = p_by_id.get(pid_a)
    pb = p_by_id.get(pid_b)
    if pa is None or pb is None:
        return {"ok": False, "msg": "人员不存在。"}
    if pa["category"] != pb["category"]:
        return {"ok": False, "msg": "仅支持同类别人员之间互换班次。"}
    before_rows = get_month_rows(month)
    lk = rows_lookup(before_rows)
    ra = lk.get((pid_a, work_date))
    rb = lk.get((pid_b, work_date))
    if ra is None or rb is None:
        return {"ok": False, "msg": "所选人员当日无排班记录，无法调班。"}
    if ra["shift"] == rb["shift"] and (ra.get("group_name") or "") == (rb.get("group_name") or ""):
        return {"ok": False, "msg": "两人当日班次完全相同，无需互换。"}
    exempt = _preplan_exempt(month)
    before = rules.validate_schedule(month, before_rows, persons, cfg, exempt=exempt)
    after_rows = build_edited_rows(month, [
        (pid_a, work_date, rb["shift"], rb["group_name"]),
        (pid_b, work_date, ra["shift"], ra["group_name"]),
    ])
    after = rules.validate_schedule(month, after_rows, persons, cfg, exempt=exempt)
    relevant = rules.diff_violations(before, after, [(pid_a, work_date), (pid_b, work_date)])
    return {"ok": True, "a": pa, "b": pb, "a_old": ra["shift"], "a_old_group": ra["group_name"],
            "b_old": rb["shift"], "b_old_group": rb["group_name"], "relevant": relevant,
            "before_count": len(before), "after_count": len(after)}


def apply_swap(month, pid_a, pid_b, work_date, operator, forced=False, reason="", relevant=None):
    status = get_month_status(month)
    if status is None:
        return {"ok": False, "msg": "该月暂无排班。"}
    if forced and not (reason or "").strip():
        return {"ok": False, "msg": "强制调班必须填写理由。"}
    persons = db.get_persons()
    p_by_id = {p["id"]: p for p in persons}
    pa = p_by_id.get(pid_a)
    pb = p_by_id.get(pid_b)
    if pa is None or pb is None or pid_a == pid_b:
        return {"ok": False, "msg": "调班人员无效。"}
    if pa["status"] == "支援中" or pb["status"] == "支援中":
        return {"ok": False, "msg": "支援中人员不参与排班，不能调班。"}
    lk = rows_lookup(get_month_rows(month))
    ra = lk.get((pid_a, work_date))
    rb = lk.get((pid_b, work_date))
    if ra is None or rb is None:
        return {"ok": False, "msg": "所选人员当日无排班记录。"}
    a_old, a_old_g = ra["shift"], ra["group_name"]
    b_old, b_old_g = rb["shift"], rb["group_name"]
    if a_old == b_old and a_old_g == b_old_g:
        return {"ok": False, "msg": "两人当日班次相同，无需互换。"}
    with db.db() as conn:
        commit_row_change(conn, month, ra, b_old, b_old_g, operator, "调班申请", forced=forced, reason=reason, relevant=relevant)
        commit_row_change(conn, month, rb, a_old, a_old_g, operator, "调班申请", forced=forced, reason=reason, relevant=relevant)
        vsum = "；".join(v["message"] for v in (relevant or []))
        db.add_log(operator, "排班", "调班申请（强制）" if forced else "调班申请",
                   target="%s ⇄ %s · %s %s" % (pa["name"], pb["name"], month, rules.fmt_md(work_date)),
                   old_value="%s：%s（%s） / %s：%s（%s）" % (pa["name"], a_old, a_old_g, pb["name"], b_old, b_old_g),
                   new_value="%s：%s（%s） / %s：%s（%s）" % (pa["name"], b_old, b_old_g, pb["name"], a_old, a_old_g),
                   forced=forced, reason=reason or "", detail=vsum if vsum else "校验通过，无违规", conn=conn)
    return {"ok": True}


# ---------------------------------------------------------------------------
# 人员退出排班池后的自动重算（派遣支援 / 离职）
# ---------------------------------------------------------------------------
def recompute_assistants_in_rows(month, rows, persons):
    """就地重算医助排班，返回变更列表。rows 已不包含被移除人员。"""
    changes = []
    for r in rows:
        p = next((x for x in persons if x["id"] == r["person_id"]), None)
        if p is None or p["category"] != "医助" or p["status"] != "在岗":
            continue
        ft = p.get("follow_target") or p.get("group_name") or ""
        exp = rules.expected_assistant_shift(ft, r["work_date"], rows, persons)
        if r["shift"] != exp:
            changes.append({"person_id": p["id"], "name": p["name"], "work_date": r["work_date"], "old": r["shift"], "new": exp})
            r["shift"] = exp
    return changes


def remove_person_and_repair(conn, month, person_id, operator, reason_text="退出排班池"):
    """在给定连接内：移除某人在该月的全部排班并自动重算（补二线、重算医助）。

    返回 {'person':..., 'removed_rows': n, 'removed_work': n, 'changes': [描述...]}。
    """
    rows = db.rows_to_dicts(conn.execute("SELECT * FROM schedule_rows WHERE month=? ORDER BY work_date, person_id", (month,)).fetchall())
    persons = db.rows_to_dicts(conn.execute("SELECT * FROM persons ORDER BY id").fetchall())
    target = next((p for p in persons if p["id"] == person_id), None)
    if target is None:
        return None
    removed = [r for r in rows if r["person_id"] == person_id]
    rows = [r for r in rows if r["person_id"] != person_id]
    now = db.now_str()
    changes = []
    conn.execute("DELETE FROM schedule_rows WHERE month=? AND person_id=?", (month, person_id))
    conn.execute("DELETE FROM schedule_confirmations WHERE month=? AND person_id=?", (month, person_id))
    for r in removed:
        conn.execute(
            "INSERT INTO schedule_changes (month, person_id, work_date, old_shift, new_shift, old_group, new_group, forced, reason, violation_summary, forced_rules, operator, source, created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (month, person_id, r["work_date"], r["shift"], "已移除", r["group_name"], "", 0, reason_text, "", "[]", operator, "派遣重算", now))

    if target["category"] == "医生":
        dates = [d.isoformat() for d in db.month_dates(month)]
        date_index = {ds: i for i, ds in enumerate(dates)}
        lookup = {(r["person_id"], r["work_date"]): r for r in rows}
        for p in persons:
            if not p.get("needs_backup") or p["status"] != "在岗" or p["id"] == person_id:
                continue
            for ds in dates:
                row = lookup.get((p["id"], ds))
                if row is None or row["shift"] not in ("病房夜班·一线", "急诊夜班·一线"):
                    continue
                need_second = "病房夜班·二线" if row["shift"] == "病房夜班·一线" else "急诊夜班·二线"
                has_second = False
                for r in rows:
                    if r["work_date"] != ds or r["shift"] != need_second:
                        continue
                    p2 = next((x for x in persons if x["id"] == r["person_id"]), None)
                    if p2 is not None and p2["category"] == "医生" and p2["status"] == "在岗" and rules.title_rank(p2["title"]) >= 2:
                        if need_second == "急诊夜班·二线" and not rules.has_emergency_surgery_ability(p2):
                            continue
                        has_second = True
                        break
                if has_second:
                    continue
                chosen = None
                for cand in persons:
                    if cand["category"] != "医生" or cand["status"] != "在岗":
                        continue
                    if cand["id"] in (person_id, p["id"]):
                        continue
                    if rules.title_rank(cand["title"]) < 2:
                        continue
                    if need_second == "急诊夜班·二线" and not rules.has_emergency_surgery_ability(cand):
                        continue
                    crow = lookup.get((cand["id"], ds))
                    if crow is None or crow["shift"] != "休":
                        continue
                    idx = date_index[ds]
                    rest_next = False
                    possible = True
                    if idx + 1 < len(dates):
                        nrow = lookup.get((cand["id"], dates[idx + 1]))
                        if nrow is None:
                            possible = False
                        elif nrow["shift"] == "休":
                            rest_next = False
                        elif nrow["shift"] == "门诊日":
                            rest_next = True
                        else:
                            possible = False
                    if not possible:
                        continue
                    chosen = (cand, crow, rest_next, idx)
                    break
                if chosen is None:
                    changes.append("提示：%s %s %s班未能自动补到二线听班，请人工处理" % (p["name"], rules.fmt_md(ds), row["shift"]))
                    continue
                cand, crow, rest_next, idx = chosen
                crow["shift"] = need_second
                conn.execute("UPDATE schedule_rows SET shift=? WHERE month=? AND person_id=? AND work_date=?", (need_second, month, cand["id"], ds))
                changes.append("%s %s 休→%s（补位 %s %s班的二线听班）" % (cand["name"], rules.fmt_md(ds), need_second, p["name"], row["shift"]))
                if rest_next:
                    nds = dates[idx + 1]
                    nrow = lookup[(cand["id"], nds)]
                    nold = nrow["shift"]
                    nrow["shift"] = "休"
                    conn.execute("UPDATE schedule_rows SET shift='休' WHERE month=? AND person_id=? AND work_date=?", (month, cand["id"], nds))
                    changes.append("%s %s %s→休（夜班后强制休息）" % (cand["name"], rules.fmt_md(nds), nold))
        ach = recompute_assistants_in_rows(month, rows, persons)
        for c in ach:
            conn.execute("UPDATE schedule_rows SET shift=? WHERE month=? AND person_id=? AND work_date=?", (c["new"], month, c["person_id"], c["work_date"]))
            changes.append("%s %s %s→%s（医助跟随重算）" % (c["name"], rules.fmt_md(c["work_date"]), c["old"], c["new"]))
    else:
        # 护士/医助退出：不改变其他人排班，仅移除本人班次
        if target["category"] == "医助":
            ach = recompute_assistants_in_rows(month, rows, persons)
            for c in ach:
                conn.execute("UPDATE schedule_rows SET shift=? WHERE month=? AND person_id=? AND work_date=?", (c["new"], month, c["person_id"], c["work_date"]))
                changes.append("%s %s %s→%s（医助跟随重算）" % (c["name"], rules.fmt_md(c["work_date"]), c["old"], c["new"]))
    return {"person": target, "removed_rows": len(removed), "removed_work": len([r for r in removed if r["shift"] != "休"]), "changes": changes}


def remove_person_from_active_months(person_id, operator, reason_text="派遣支援退出排班"):
    """从本月及以后的所有已有排班月份移除该人并自动重算；逐月写审计日志。返回月度结果列表。"""
    cm = db.current_month()
    months = [m for m in list_months() if m["month"] >= cm]
    results = []
    for meta in months:
        month = meta["month"]
        with db.db() as conn:
            res = remove_person_and_repair(conn, month, person_id, operator, reason_text=reason_text)
            if res is None:
                continue
            detail = "移除 %d 条排班（出勤班次 %d 个）" % (res["removed_rows"], res["removed_work"])
            if res["changes"]:
                detail += "；自动重算：" + "；".join(res["changes"])
            db.add_log(operator, "派遣支援", "排班自动重算", target="%s %s" % (res["person"]["name"], month),
                       old_value="含 %s 排班" % res["person"]["name"], new_value="已移除并重算",
                       detail=detail, conn=conn)
        results.append({"month": month, "status": meta["status"], "removed_rows": res["removed_rows"],
                        "removed_work": res["removed_work"], "changes": res["changes"]})
    return results


def remove_person_from_draft_months(person_id, operator, reason_text="离职退出草稿排班"):
    """仅从草稿月份移除（人员档案修改为离职时使用），不动已发布排班。"""
    results = []
    for meta in list_months():
        if meta["status"] != "draft":
            continue
        month = meta["month"]
        with db.db() as conn:
            res = remove_person_and_repair(conn, month, person_id, operator, reason_text=reason_text)
            if res is None:
                continue
            detail = "移除 %d 条排班（出勤班次 %d 个）" % (res["removed_rows"], res["removed_work"])
            if res["changes"]:
                detail += "；自动重算：" + "；".join(res["changes"])
            db.add_log(operator, "排班", "离职移除草稿排班", target="%s %s" % (res["person"]["name"], month),
                       detail=detail, conn=conn)
        results.append({"month": month, "removed_rows": res["removed_rows"], "changes": res["changes"]})
    return results


def get_schedule_changes(month=None, forced_only=False):
    sql = "SELECT sc.*, p.name AS person_name FROM schedule_changes sc LEFT JOIN persons p ON p.id=sc.person_id WHERE 1=1"
    args = []
    if month:
        sql += " AND sc.month=?"
        args.append(month)
    if forced_only:
        sql += " AND sc.forced=1"
    sql += " ORDER BY sc.id DESC"
    with db.db() as conn:
        return db.rows_to_dicts(conn.execute(sql, args).fetchall())
