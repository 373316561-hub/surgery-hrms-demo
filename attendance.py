# -*- coding: utf-8 -*-
"""考勤（v0.2，v0.28）：打卡数据集与模拟打卡、按可调阈值判定（APN/医生班次）、
考勤日表 attendance_daily 写入、异常自动核销/生成、补卡审批、月统计与调休。"""
import hashlib
import sqlite3
from datetime import date, datetime, timedelta

import db
import rules
import scheduler as sch

PENALTY_RULE_TEXT = "迟到/早退每次扣 2 分（超出阈值方计）；漏打卡每次扣 3 分；人工核销或补卡审批通过后扣分取消；驳回则维持原扣分。"
LEAVE_NO_PUNCH_TEXT = "支援中、已批准休假无需打卡；休息日/无排班「非排班不计」，灰色显示且不计入异常与扣分。"

# 班次窗口：相对 work_date 00:00 的分钟偏移 (start, end)
SHIFT_WINDOWS = {
    "A": (480, 960), "P": (960, 1440), "N": (1440, 1920),
    "手术日": (480, 960), "门诊日": (480, 960), "教学": (480, 960),
    "病房白班·一线": (480, 960), "病房白班·二线": (480, 1920),
    "病房夜班·一线": (960, 1920), "病房夜班·二线": (480, 1920),
    "急诊夜班·一线": (960, 1920), "急诊夜班·二线": (480, 1920),
    # v0.49 智能排班短代码（格内显示代码）
    "一线": (480, 960), "夜班": (960, 1920), "急诊": (960, 1920),
    "早班": (480, 960), "小夜": (960, 1440), "大夜": (1440, 1920),
    "治疗": (480, 960),  # v0.56 治疗班（白班性质）
    "助教": (480, 960),
    # 兼容历史数据
    "二线": (480, 960),
    "跟台": (480, 960), "跟诊": (480, 960),
    "跟班": (480, 960),  # v0.54 手术跟班团队
}
DAY_SHIFTS = ("A", "手术日", "门诊日", "教学", "病房白班·一线", "一线", "早班", "治疗", "跟台", "跟诊", "助教", "跟班")


def shift_window(shift):
    return SHIFT_WINDOWS.get(shift or "")


def _hm(minutes):
    m = int(minutes) % 1440
    return "%02d:%02d" % (m // 60, m % 60)


def _time_label(minutes):
    m = int(minutes)
    if m == 1440:
        return "24:00"
    if m > 1440:
        return "次日 " + _hm(m)
    return _hm(m)


def _shift_short(shift):
    if shift in rules.SHIFT_SHORT_NAMES:
        return rules.short_shift_name(shift)
    return {"A": "A 班", "P": "P 班", "N": "N 班", "一线": "一线",
            "夜班": "夜班", "急诊": "急诊", "早班": "早班", "小夜": "小夜", "大夜": "大夜", "治疗": "治疗班", "助教": "助教", "跟班": "手术跟班"}.get(shift or "", shift or "排班")


def _shift_desc(shift):
    if shift == "A":
        return "A 班（08:00–16:00）"
    if shift == "P":
        return "P 班（16:00–24:00）"
    if shift == "N":
        return "N 班（24:00–次日 08:00）"
    if shift == "一线":
        return "一线（病房白班 08:00–16:00）"
    if shift in ("夜班", "急诊"):
        return "%s（16:00–次日 08:00）" % shift
    if shift in ("早班",):
        return "早班（08:00–16:00）"
    if shift in ("小夜",):
        return "小夜（16:00–24:00）"
    if shift in ("大夜",):
        return "大夜（24:00–次日 08:00）"
    if shift == "跟班":
        return "手术跟班（08:00–16:00）"
    if shift == "治疗":
        return "治疗班（白班 08:00–16:00）"
    if shift in rules.SECOND_LINE_24H_SHIFTS:
        return "%s（24小时值班 08:00–次日 08:00）" % rules.short_shift_name(shift)
    if shift == "病房白班·一线":
        return "一线（08:00–16:00）"
    if shift in ("病房夜班·一线", "急诊夜班·一线"):
        return "%s（16:00–次日 08:00）" % rules.short_shift_name(shift)
    return "%s（A 班时段 08:00–16:00）" % (shift or "排班")


def window_text(shift):
    w = shift_window(shift)
    if w is None:
        return ""
    return "%s–%s" % (_time_label(w[0]), _time_label(w[1]))


def _parse_hm(s):
    s = (s or "").strip()
    if not s:
        return None
    parts = s.split(":")
    if len(parts) != 2:
        return None
    try:
        h = int(parts[0])
        m = int(parts[1])
    except Exception:
        return None
    if h < 0 or h > 23 or m < 0 or m > 59:
        return None
    return h * 60 + m


def _parse_dt(s):
    if isinstance(s, datetime):
        return s
    if not s:
        return None
    try:
        return datetime.strptime(str(s)[:16], "%Y-%m-%d %H:%M")
    except Exception:
        try:
            return datetime.strptime(str(s)[:16], "%Y-%m-%d %H:%M:%S")
        except Exception:
            return None


def _fmt_dt(dt):
    return dt.strftime("%Y-%m-%d %H:%M") if dt else ""


def _h(text):
    return int(hashlib.md5(text.encode("utf-8")).hexdigest()[:8], 16)


# ---------------------------------------------------------------------------
# 判定
# ---------------------------------------------------------------------------
def judge_shift(shift, clock_in, clock_out, late_threshold=15, early_threshold=15):
    """按班次窗口与阈值判定。返回 {status, late_minutes, early_minutes, note, exc_types}。"""
    win = shift_window(shift)
    if win is None:
        return {"status": "非排班不计", "late_minutes": 0, "early_minutes": 0,
                "note": "休息日或无排班，非排班不计", "exc_types": []}
    start_off, end_off = win
    cin = _parse_dt(clock_in)
    cout = _parse_dt(clock_out)
    start_lbl = _time_label(start_off)
    end_lbl = _time_label(end_off)
    if cin is None and cout is None:
        return {"status": "漏打卡", "late_minutes": 0, "early_minutes": 0,
                "note": "排班日无任何打卡记录", "exc_types": ["漏打卡"]}
    if cout is None:
        return {"status": "漏打卡", "late_minutes": 0, "early_minutes": 0,
                "note": "下班无打卡记录（应下班 %s）" % end_lbl, "exc_types": ["漏打卡"]}
    if cin is None:
        return {"status": "漏打卡", "late_minutes": 0, "early_minutes": 0,
                "note": "上班无打卡记录（应上班 %s）" % start_lbl, "exc_types": ["漏打卡"]}
    # 参考日（班次开始日）
    if end_off == 1440 and cout.hour < 12:
        base = cour_date = cout.date() - timedelta(days=1)
    else:
        base = cout.date()
    cin_day = cin.date()
    if cin_day < base:
        base = cin_day
    if end_off > 1440 and cin_day > base:
        base = cin_day
    mid = datetime(base.year, base.month, base.day)
    in_off = round((cin - mid).total_seconds() / 60.0)
    out_off = round((cout - mid).total_seconds() / 60.0)
    late_min = int(in_off - start_off) if (in_off - start_off) > int(late_threshold) else 0
    early_min = int(end_off - out_off) if (end_off - out_off) > int(early_threshold) else 0
    notes = []
    exc_types = []
    if late_min > 0:
        exc_types.append("迟到")
        notes.append("迟到 %d 分钟（应到 %s，实到 %s）" % (late_min, start_lbl, cin.strftime("%H:%M")))
    if early_min > 0:
        exc_types.append("早退")
        notes.append("早退 %d 分钟（应退 %s，实退 %s）" % (early_min, end_lbl, cout.strftime("%H:%M")))
    if late_min > 0 and early_min > 0:
        status = "迟到、早退"
    elif late_min > 0:
        status = "迟到"
    elif early_min > 0:
        status = "早退"
    else:
        status = "正常"
        notes.append("打卡正常")
    return {"status": status, "late_minutes": late_min, "early_minutes": early_min,
            "note": "；".join(notes), "exc_types": exc_types}


def _exc_types_of(daily):
    st = daily.get("status") or ""
    types = []
    if "迟到" in st:
        types.append("迟到")
    if "早退" in st:
        types.append("早退")
    if "漏打卡" in st:
        types.append("漏打卡")
    return types


def _fmt_in_hm(daily):
    dt = _parse_dt(daily.get("clock_in"))
    return dt.strftime("%H:%M") if dt else "未打卡"


def _exception_detail(daily, etype):
    shift = daily.get("shift") or ""
    start_lbl = _time_label(shift_window(shift)[0]) if shift_window(shift) else ""
    end_lbl = _time_label(shift_window(shift)[1]) if shift_window(shift) else ""
    cin = _parse_dt(daily.get("clock_in"))
    cout = _parse_dt(daily.get("clock_out"))
    if etype == "迟到":
        return "迟到 %d 分钟：%s应到 %s，实际上班打卡 %s" % (
            int(daily.get("late_minutes") or 0), _shift_desc(shift), start_lbl,
            cin.strftime("%H:%M") if cin else "未打卡")
    if etype == "早退":
        return "早退 %d 分钟：%s应退 %s，实际下班打卡 %s%s" % (
            int(daily.get("early_minutes") or 0), _shift_desc(shift), end_lbl,
            ("次日 " if cout and cout.date() > db.parse_date(daily.get("work_date")) else ""),
            cout.strftime("%H:%M") if cout else "未打卡")
    # 漏打卡
    if cin is None and cout is None:
        return "漏打卡：排班日无任何打卡记录（应上班 %s）" % start_lbl
    if cout is None:
        return "漏打卡：%s下班无打卡记录（应下班 %s；上班打卡 %s 正常）" % (
            _shift_short(shift), end_lbl, cin.strftime("%H:%M"))
    return "漏打卡：%s上班无打卡记录（应上班 %s；下班打卡 %s%s 正常）" % (
        _shift_short(shift), start_lbl,
        ("次日 " if cout.date() > db.parse_date(daily.get("work_date")) else ""), cout.strftime("%H:%M"))


# ---------------------------------------------------------------------------
# 异常记录与考勤日表同步
# ---------------------------------------------------------------------------
def _sync_day_exceptions(person_id, work_date, daily, operator="系统", month=None):
    """按当日判定同步待处理异常：类型消失→已重算消除；新类型且无历史处理记录→新建待处理。返回变化摘要。"""
    types = _exc_types_of(daily)
    now = db.now_str()
    added, cleared = [], []
    with db.db() as conn:
        pend = db.rows_to_dicts(conn.execute(
            "SELECT * FROM attendance_exceptions WHERE person_id=? AND work_date=? AND status='待处理'",
            (person_id, work_date)).fetchall())
        for e in pend:
            if e["exc_type"] not in types:
                conn.execute("UPDATE attendance_exceptions SET status='已重算消除', handler=?, opinion=?, handled_at=? WHERE id=?",
                             (operator or "系统", "模拟打卡/重算后异常消除", now, e["id"]))
                cleared.append(e["exc_type"])
        for t in types:
            exists = conn.execute(
                "SELECT id FROM attendance_exceptions WHERE person_id=? AND work_date=? AND exc_type=? AND status IN ('待处理','已核销','已驳回','已补卡通过')",
                (person_id, work_date, t)).fetchone()
            if exists is not None:
                continue
            penalty = 3 if t == "漏打卡" else 2
            conn.execute(
                "INSERT INTO attendance_exceptions (person_id, work_date, exc_type, detail, status, penalty, created_at) VALUES (?,?,?,?,?,?,?)",
                (person_id, work_date, t, _exception_detail(daily, t), "待处理", penalty, now))
            added.append(t)
    return {"added": added, "cleared": cleared}


def _sched_info(conn, month, person_id, work_date):
    """v0.58 统一考勤排班基准：智能双周 ss_rows > 历史双周已发布 bw_rows > 历史月度 schedule_rows。
    返回 {shift, group_name, source, kind, key}；group_name 用于替班跨组时显示替班人实际组别。"""
    try:
        return sch.unified_schedule_entry(person_id, work_date)
    except Exception:
        r = conn.execute("SELECT shift, group_name FROM schedule_rows WHERE person_id=? AND work_date=? ORDER BY id DESC LIMIT 1",
                         (person_id, work_date)).fetchone()
        if r:
            return {"shift": r["shift"] or "", "group_name": r["group_name"] or "", "source": "排班",
                    "kind": "schedule_rows", "key": "", "am": "", "pm": "", "night": ""}
        return {"shift": "", "group_name": "", "source": "无排班", "kind": "none", "key": "", "am": "", "pm": "", "night": ""}


def _sched_shift(conn, month, person_id, work_date):
    """按日期读取排班基准（兼容旧签名；内部走统一排班源优先级）。"""
    return (_sched_info(conn, month, person_id, work_date) or {}).get("shift") or ""


def _approved_leave(conn, person_id, work_date):
    r = conn.execute(
        "SELECT id FROM leave_requests WHERE person_id=? AND status='已批准' AND start_date<=? AND end_date>=? LIMIT 1",
        (person_id, work_date, work_date)).fetchone()
    return r is not None


def judge_day(person_id, work_date, operator="系统"):
    """读取打卡/排班/人员状态/批准休假 → 判定并 upsert attendance_daily，同步异常记录。"""
    wd = db.parse_date(work_date).isoformat()
    month = wd[:7]
    person = db.get_person(person_id)
    if person is None:
        return None
    cfg = rules.get_config()
    late_th = int(cfg.get("att_late_threshold", 15))
    early_th = int(cfg.get("att_early_threshold", 15))
    with db.db() as conn:
        info = _sched_info(conn, month, person_id, wd)
        shift = info.get("shift") or ""
        sched_group = info.get("group_name") or ""
        sched_source = info.get("source") or ""
        pr = conn.execute("SELECT * FROM attendance_punches WHERE person_id=? AND work_date=?", (person_id, wd)).fetchone()
        punch = dict(pr) if pr else {"clock_in": "", "clock_out": ""}
        on_leave = _approved_leave(conn, person_id, wd)
    cin_s = punch.get("clock_in") or ""
    cout_s = punch.get("clock_out") or ""
    win = shift_window(shift)
    if person["status"] == "支援中":
        res = {"status": "无需打卡", "late_minutes": 0, "early_minutes": 0,
               "note": "支援中，无需打卡", "exc_types": []}
    elif person["status"] == "离职":
        res = {"status": "非排班不计", "late_minutes": 0, "early_minutes": 0,
               "note": "已离职，不参与考勤", "exc_types": []}
    elif on_leave:
        res = {"status": "无需打卡", "late_minutes": 0, "early_minutes": 0,
               "note": "已批准休假，无需打卡", "exc_types": []}
    elif win is None:
        res = {"status": "非排班不计", "late_minutes": 0, "early_minutes": 0,
               "note": "休息日或无排班，非排班不计", "exc_types": []}
    else:
        res = judge_shift(shift, cin_s, cout_s, late_th, early_th)
    group_name = sched_group or person.get("group_name") or ""
    daily = {"month": month, "person_id": person_id, "work_date": wd, "shift": shift or "",
             "group_name": group_name, "sched_source": sched_source,
             "shift_start": _time_label(win[0]) if win else "", "shift_end": _time_label(win[1]) if win else "",
             "clock_in": cin_s, "clock_out": cout_s, "status": res["status"],
             "late_minutes": int(res["late_minutes"]), "early_minutes": int(res["early_minutes"]),
             "note": res["note"]}
    now = db.now_str()
    with db.db() as conn:
        conn.execute(
            "INSERT INTO attendance_daily (month, person_id, work_date, shift, group_name, shift_start, shift_end, clock_in, clock_out, status, late_minutes, early_minutes, note, updated_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?) "
            "ON CONFLICT(person_id, work_date) DO UPDATE SET month=excluded.month, shift=excluded.shift, group_name=excluded.group_name, shift_start=excluded.shift_start, "
            "shift_end=excluded.shift_end, clock_in=excluded.clock_in, clock_out=excluded.clock_out, status=excluded.status, "
            "late_minutes=excluded.late_minutes, early_minutes=excluded.early_minutes, note=excluded.note, updated_at=excluded.updated_at",
            (month, person_id, wd, daily["shift"], daily["group_name"], daily["shift_start"], daily["shift_end"], cin_s, cout_s,
             daily["status"], daily["late_minutes"], daily["early_minutes"], daily["note"], now))
    ch = _sync_day_exceptions(person_id, wd, daily, operator=operator, month=month)
    daily["_changes"] = ch
    return daily


def get_daily_records(month, person_id=None, status=None):
    """考勤判定表读取：组别优先取当日排班基准组别（替班跨组时显示替班人实际组别），缺省回落人员档案组别。"""
    sql = ("SELECT d.id, d.month, d.person_id, d.work_date, d.shift, "
           "COALESCE(NULLIF(d.group_name, ''), p.group_name) AS group_name, "
           "d.shift_start, d.shift_end, d.clock_in, d.clock_out, d.status, d.late_minutes, d.early_minutes, "
           "d.note, d.updated_at, p.name AS person_name, p.category, p.title "
           "FROM attendance_daily d JOIN persons p ON p.id=d.person_id WHERE d.month=?")
    args = [month]
    if person_id:
        sql += " AND d.person_id=?"
        args.append(person_id)
    if status:
        sql += " AND d.status=?"
        args.append(status)
    sql += " ORDER BY d.work_date DESC, d.person_id"
    with db.db() as conn:
        return db.rows_to_dicts(conn.execute(sql, args).fetchall())


# ---------------------------------------------------------------------------
# 预置当月打卡数据集
# ---------------------------------------------------------------------------
def prepare_demo_night_shift(month, rows, persons):
    """为演示确保徐丽丽（N0）有一个合规夜班：当月 ≤today 找徐丽丽「休」且次日同月可改休、同护理一组 N2+ 护士当日「N」的日期，
    改为 徐丽丽当日 N、次日休。修改 rows 并返回日期字符串或 None。"""
    today = date.today()
    y, m = [int(x) for x in month.split("-")]
    ndays = db.month_days(month)
    last = ndays if month < today.strftime("%Y-%m") else min(today.day, ndays)
    xu = next((p for p in persons if p["name"] == "徐丽丽"), None)
    if xu is None:
        return None
    n2_names = set(p["name"] for p in persons if p["category"] == "护士" and p["status"] == "在岗"
                   and (p.get("group_name") or "") == "护理一组" and rules.level_rank(p.get("nurse_level")) >= 2)
    n2_ids = set(p["id"] for p in persons if p["name"] in n2_names)
    lk = {(r["person_id"], r["work_date"]): r for r in rows}
    for d in range(last, 0, -1):
        if d + 1 > ndays:
            continue
        ds = date(y, m, d).isoformat()
        ns = date(y, m, d + 1).isoformat()
        row = lk.get((xu["id"], ds))
        nxt = lk.get((xu["id"], ns))
        if row is None or nxt is None:
            continue
        if row["shift"] != "休":
            continue
        if nxt["shift"] == "N":
            continue
        has_n2_n = any(lk.get((pid, ds)) is not None and lk[(pid, ds)]["shift"] == "N" for pid in n2_ids)
        if not has_n2_n:
            continue
        row["shift"] = "N"
        row["group_name"] = row.get("group_name") or xu.get("group_name") or "护理一组"
        nxt["shift"] = "休"
        return ds
    return None


def seed_month_punches(month, operator="系统初始化", log=False):
    """生成当月 1 日至 min(today,月末) 的预置打卡与判定（3 条预埋异常：赵子豪迟到、王芳迟到、徐丽丽漏打卡）；
    幂等：先清理当月 punches/daily/exceptions。log=False 不写审计日志。"""
    today = date.today()
    y, m = [int(x) for x in month.split("-")]
    ndays = db.month_days(month)
    last = ndays if month < today.strftime("%Y-%m") else min(today.day, ndays)
    # 幂等清理当月打卡/日表/异常
    with db.db() as conn:
        conn.execute("DELETE FROM attendance_punches WHERE substr(work_date, 1, 7)=?", (month,))
        conn.execute("DELETE FROM attendance_daily WHERE month=?", (month,))
        conn.execute("DELETE FROM attendance_exceptions WHERE substr(work_date, 1, 7)=?", (month,))
    rows = sch.get_month_rows(month)
    persons = db.get_persons()
    # 确保徐丽丽合规夜班演示
    xu_date = prepare_demo_night_shift(month, rows, persons)
    if xu_date:
        xu = next((p for p in persons if p["name"] == "徐丽丽"), None)
        nxt_s = (db.parse_date(xu_date) + timedelta(days=1)).isoformat()
        with db.db() as conn:
            if xu is not None:
                conn.execute("UPDATE schedule_rows SET shift='N' WHERE month=? AND person_id=? AND work_date=?",
                             (month, xu["id"], xu_date))
                if nxt_s[:7] == month:
                    conn.execute("UPDATE schedule_rows SET shift='休' WHERE month=? AND person_id=? AND work_date=?",
                                 (month, xu["id"], nxt_s))
                # v0.58：与已发布历史双周正式排班保持一致（考勤优先读取双周源）
                try:
                    import biweek as _bw
                    for _ds, _sh, _m in ((xu_date, "N", month), (nxt_s, "休", nxt_s[:7])):
                        _pk = _bw.period_key_for(db.parse_date(_ds))
                        conn.execute("UPDATE bw_rows SET shift=? WHERE period_key=? AND person_id=? AND work_date=?",
                                     (_sh, _pk, xu["id"], _ds))
                except Exception:
                    pass
        rows = sch.get_month_rows(month)
    # v0.58：预置演示数据中已发布历史双周排班与月度基线保持一致（考勤优先读取双周源，避免演示夜班/基线错位）
    try:
        with db.db() as conn:
            for _r in rows:
                conn.execute(
                    "UPDATE bw_rows SET shift=?, group_name=? WHERE person_id=? AND work_date=? "
                    "AND period_key IN (SELECT period_key FROM bw_periods WHERE status='已发布')",
                    (_r["shift"], _r.get("group_name") or "", _r["person_id"], _r["work_date"]))
    except Exception:
        pass
    shift_map = {(r["person_id"], r["work_date"]): r["shift"] for r in rows}
    # 预埋异常日期：首个「手术日」/首个「P」日（≤today）
    p_zh = next((p for p in persons if p["name"] == "赵子豪"), None)
    p_wf = next((p for p in persons if p["name"] == "王芳"), None)
    p_xu = next((p for p in persons if p["name"] == "徐丽丽"), None)
    ds_list = [date(y, m, d).isoformat() for d in range(1, last + 1)]
    zhao_day = next((ds for ds in ds_list if p_zh and shift_map.get((p_zh["id"], ds)) == "手术日"), None)
    wang_day = next((ds for ds in ds_list if p_wf and shift_map.get((p_wf["id"], ds)) == "P"), None)
    # 预置打卡：已批准休假覆盖
    leaves = []
    try:
        import leave as leave_mod
        leaves = [lv for lv in leave_mod.list_leaves() if lv.get("status") == "已批准"]
    except Exception:
        leaves = []
    p_by_id = {p["id"]: p for p in persons}

    def _on_leave(pid, ds):
        for lv in leaves:
            if lv.get("person_id") == pid and (lv.get("start_date") or "") <= ds <= (lv.get("end_date") or ""):
                return True
        return False

    now = db.now_str()
    for ds in ds_list:
        for p in persons:
            pid = p["id"]
            shift = shift_map.get((pid, ds), "")
            win = shift_window(shift)
            no_need = (p["status"] in ("支援中", "离职")) or _on_leave(pid, ds) or win is None
            cin_s = cout_s = ""
            if not no_need:
                if p_zh is not None and pid == p_zh["id"] and ds == zhao_day:
                    cin_s, cout_s = ds + " 08:26", ds + " 16:04"
                elif p_wf is not None and pid == p_wf["id"] and ds == wang_day:
                    nxt = (db.parse_date(ds) + timedelta(days=1)).isoformat()
                    cin_s, cout_s = ds + " 16:19", nxt + " 00:04"
                elif p_xu is not None and pid == p_xu["id"] and ds == xu_date:
                    cin_s, cout_s = ds + " 23:47", ""
                else:
                    start_off, end_off = win
                    lead = 5 + (_h("%s|%s|in" % (pid, ds)) % 11)      # 5–15 分钟前
                    tail = _h("%s|%s|out" % (pid, ds)) % 9            # 0–8 分钟后
                    base = datetime(db.parse_date(ds).year, db.parse_date(ds).month, db.parse_date(ds).day)
                    cin_dt = base + timedelta(minutes=start_off - lead)
                    cout_dt = base + timedelta(minutes=end_off + tail)
                    cin_s, cout_s = _fmt_dt(cin_dt), _fmt_dt(cout_dt)
                with db.db() as conn:
                    conn.execute(
                        "INSERT OR REPLACE INTO attendance_punches (person_id, work_date, clock_in, clock_out, source, remark, created_by, created_at, updated_at) "
                        "VALUES (?,?,?,?,?,?,?,?,?)",
                        (pid, ds, cin_s, cout_s, "系统预置", "", operator, now, now))
            judge_day(pid, ds, operator=operator)
    with db.db() as conn:
        n_daily = conn.execute("SELECT COUNT(*) FROM attendance_daily WHERE month=?", (month,)).fetchone()[0]
        n_punch = conn.execute("SELECT COUNT(*) FROM attendance_punches WHERE substr(work_date,1,7)=?", (month,)).fetchone()[0]
        excs = db.rows_to_dicts(conn.execute(
            "SELECT e.*, p.name AS person_name FROM attendance_exceptions e JOIN persons p ON p.id=e.person_id WHERE substr(e.work_date,1,7)=?", (month,)).fetchall())
    if log:
        db.add_log(operator, "考勤", "预置考勤打卡数据", target="%s 考勤" % month,
                   new_value="打卡 %d 条，判定 %d 条，异常 %d 条" % (n_punch, n_daily, len(excs)),
                   detail="预置打卡（含跨日 N/P 班）；可调阈值：迟到 %s 分钟 / 早退 %s 分钟；预埋异常：%s" % (
                       rules.get_config().get("att_late_threshold", 15), rules.get_config().get("att_early_threshold", 15),
                       "；".join("%s %s %s" % (e["person_name"], e["work_date"], e["exc_type"]) for e in excs) or "无"))
    return {"ok": True, "punches": n_punch, "daily": n_daily,
            "exceptions": [{"id": e["id"], "person_name": e["person_name"], "work_date": e["work_date"],
                            "exc_type": e["exc_type"], "detail": e["detail"]} for e in excs],
            "night_date": xu_date}


# ---------------------------------------------------------------------------
# 模拟打卡 / 重判
# ---------------------------------------------------------------------------
def simulate_punch(person_id, work_date, clock_in_hhmm, clock_out_hhmm, operator, remark="模拟打卡"):
    actor, _err = _require_approver_actor()
    if _err:
        return _err
    operator = db.actor_display(actor)
    person = db.get_person(person_id)
    if person is None:
        return {"ok": False, "msg": "人员不存在。"}
    wd = db.parse_date(work_date).isoformat()
    month = wd[:7]
    cin_raw = (clock_in_hhmm or "").strip()
    cout_raw = (clock_out_hhmm or "").strip()
    if not cin_raw and not cout_raw:
        return {"ok": False, "msg": "请至少填写一项打卡时间（HH:MM）。"}
    in_min = _parse_hm(cin_raw) if cin_raw else None
    out_min = _parse_hm(cout_raw) if cout_raw else None
    if (cin_raw and in_min is None) or (cout_raw and out_min is None):
        return {"ok": False, "msg": "时间格式须为 HH:MM（如 08:00 / 23:50）。"}
    with db.db() as conn:
        shift = _sched_shift(conn, month, person_id, wd)
        old_r = conn.execute("SELECT status FROM attendance_daily WHERE person_id=? AND work_date=?", (person_id, wd)).fetchone()
    old_status = old_r["status"] if old_r is not None else "无记录"
    base = datetime(db.parse_date(wd).year, db.parse_date(wd).month, db.parse_date(wd).day)
    win = shift_window(shift)
    cin_dt = (base + timedelta(minutes=in_min)) if in_min is not None else None
    cout_dt = None
    if out_min is not None:
        if win is not None:
            start_off, end_off = win
            if end_off > 1440:
                next_day = out_min <= (end_off - 1440)
            else:
                next_day = out_min < (start_off % 1440)
        else:
            next_day = out_min < 8 * 60
        cout_dt = base + timedelta(days=1 if next_day else 0, minutes=out_min)
    cin_s = _fmt_dt(cin_dt)
    cout_s = _fmt_dt(cout_dt)
    now = db.now_str()
    with db.db() as conn:
        conn.execute(
            "INSERT INTO attendance_punches (person_id, work_date, clock_in, clock_out, source, remark, created_by, created_at, updated_at) "
            "VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT(person_id, work_date) DO UPDATE SET clock_in=excluded.clock_in, clock_out=excluded.clock_out, "
            "source=excluded.source, remark=excluded.remark, created_by=excluded.created_by, updated_at=excluded.updated_at",
            (person_id, wd, cin_s, cout_s, "模拟打卡", remark or "模拟打卡", operator, now, now))
    daily = judge_day(person_id, wd, operator=operator)
    ch = (daily or {}).get("_changes") or {"added": [], "cleared": []}
    change_parts = []
    if ch.get("added"):
        change_parts.append("新增 " + "、".join(ch["added"]))
    if ch.get("cleared"):
        change_parts.append("消除 " + "、".join(ch["cleared"]))
    change_txt = "；".join(change_parts) if change_parts else "无"
    in_txt = cin_dt.strftime("%H:%M") if cin_dt else "未打卡"
    out_txt = ((("次日 " if cout_dt.date() > db.parse_date(wd) else "") + cout_dt.strftime("%H:%M")) if cout_dt else "未打卡")
    db.add_log(operator, "考勤", "模拟打卡", target="%s · %s" % (person["name"], wd),
               old_value=old_status, new_value=daily["status"], reason=remark or "模拟打卡",
               detail="班次 %s；上班 %s；下班 %s；%s；异常变化：%s" % (
                   shift or "无", in_txt, out_txt, daily.get("note") or "", change_txt))
    return {"ok": True, "status": daily["status"], "late": daily["late_minutes"], "early": daily["early_minutes"],
            "note": daily["note"], "daily": daily}


def rejudge_month(month, operator="系统", log=False):
    """按当前阈值重判周期/月份已有打卡/日表的日期（不新增打卡），同步异常。
    兼容双周周期 key（YYYY-MM-DD）与历史自然月（YYYY-MM）；排班基准统一走 scheduler.schedule_rows_for_key。"""
    today = date.today()
    month = str(month or "")
    dates = set()
    is_period = False
    try:
        import biweek as _bw
        is_period = _bw.is_valid_period_key(month)
    except Exception:
        is_period = False
    with db.db() as conn:
        if is_period:
            pds = _bw.period_dates(month)
            start, end = pds[0], pds[-1]
            for r in conn.execute("SELECT DISTINCT work_date FROM attendance_daily WHERE work_date BETWEEN ? AND ?", (start, end)).fetchall():
                dates.add(r["work_date"])
            for r in conn.execute("SELECT DISTINCT work_date FROM attendance_punches WHERE work_date BETWEEN ? AND ?", (start, end)).fetchall():
                dates.add(r["work_date"])
        else:
            for r in conn.execute("SELECT DISTINCT work_date FROM attendance_daily WHERE month=?", (month,)).fetchall():
                dates.add(r["work_date"])
            for r in conn.execute("SELECT DISTINCT work_date FROM attendance_punches WHERE substr(work_date,1,7)=?", (month,)).fetchall():
                dates.add(r["work_date"])
        ids = [r["id"] for r in conn.execute("SELECT id FROM persons").fetchall()]
    if not dates:
        try:
            rows = sch.schedule_rows_for_key(month)
        except Exception:
            rows = sch.get_month_rows(month)
        dates = set(r["work_date"] for r in rows if r["work_date"] <= today.isoformat())
    for ds in sorted(dates):
        for pid in ids:
            judge_day(pid, ds, operator=operator)
    with db.db() as conn:
        if is_period:
            pds = _bw.period_dates(month)
            total = conn.execute("SELECT COUNT(*) FROM attendance_daily WHERE work_date BETWEEN ? AND ?", (pds[0], pds[-1])).fetchone()[0]
            pend = conn.execute("SELECT COUNT(*) FROM attendance_exceptions WHERE work_date BETWEEN ? AND ? AND status='待处理'", (pds[0], pds[-1])).fetchone()[0]
        else:
            total = conn.execute("SELECT COUNT(*) FROM attendance_daily WHERE month=?", (month,)).fetchone()[0]
            pend = conn.execute("SELECT COUNT(*) FROM attendance_exceptions WHERE substr(work_date,1,7)=? AND status='待处理'", (month,)).fetchone()[0]
    cfg = rules.get_config()
    if log:
        db.add_log(operator, "考勤", "考勤判定重算", target="%s 考勤" % month,
                   new_value="判定 %d 条，待处理异常 %d 条" % (total, pend),
                   detail="按当前阈值重判：上班迟到阈值 %s 分钟；早退阈值 %s 分钟" % (
                       cfg.get("att_late_threshold", 15), cfg.get("att_early_threshold", 15)))
    return {"ok": True, "total": total, "exceptions": pend}


def rejudge_substitution(gap_date, person_ids, operator="系统"):
    """v0.58 替班确认后显式重判请假人与替班人双方考勤：
    - 双方均按最新正式排班基准重新判定班次、组别、应上/下班时段；
    - 同步异常记录（待处理异常按新判定转为已重算消除或新增，不删除历史审计）；
    - 失败时返回明确错误并写入失败日志（由调用方保留可追踪状态）。"""
    wd = db.parse_date(gap_date).isoformat()
    ids = []
    for pid in person_ids or []:
        if pid is not None and pid not in ids:
            ids.append(pid)
    names = {}
    for pid in ids:
        p = db.get_person(pid)
        names[pid] = p["name"] if p else ("#%s" % pid)
    results = {}
    errors = []
    for pid in ids:
        try:
            d = judge_day(pid, wd, operator=operator)
            if d is None:
                errors.append((pid, "人员不存在或判定返回空"))
            else:
                results[pid] = d
                try:
                    import performance as _perf
                    if hasattr(_perf, "refresh_attendance_for_date"):
                        _perf.refresh_attendance_for_date(wd, pid)
                except Exception:
                    pass
        except Exception as e:
            errors.append((pid, str(e)))
    if errors:
        msg = "；".join("%s：%s" % (names.get(pid, pid), err) for pid, err in errors)
        try:
            db.add_log(operator, "考勤", "替班考勤重判失败", target="%s %s" % (wd, "、".join(names.values())),
                       new_value="失败", detail=msg)
        except Exception:
            pass
        return {"ok": False, "msg": "替班考勤重判失败：%s" % msg, "results": results, "errors": errors}
    summary = "；".join("%s：%s（班次 %s / 组别 %s / %s）" % (
        names.get(pid, pid), (results[pid].get("status") or ""), (results[pid].get("shift") or "—"),
        (results[pid].get("group_name") or "—"),
        (("%s–%s" % (results[pid].get("shift_start") or "", results[pid].get("shift_end") or "")) if (results[pid].get("shift_start") or results[pid].get("shift_end")) else "无需打卡/无时段"))
        for pid in ids if pid in results)
    db.add_log(operator, "考勤", "替班考勤重判", target="%s %s" % (wd, "、".join(names.values())),
               new_value="双方考勤已按最新正式排班重判", detail=summary + "；历史异常按规则重算（不删除审计记录）")
    return {"ok": True, "results": results, "msg": summary}


# ---------------------------------------------------------------------------
# 原有：异常列表 / 统计 / 核销与补卡审批（保留 key 兼容）
# ---------------------------------------------------------------------------
def effective_penalty(exc):
    if exc["status"] in ("待处理", "已驳回"):
        return int(exc.get("penalty") or 0)
    return 0


def list_exceptions(month=None, start_date=None, end_date=None):
    sql = ("SELECT e.*, p.name AS person_name, p.category, p.group_name FROM attendance_exceptions e "
           "JOIN persons p ON p.id = e.person_id")
    args = []
    conds = []
    if month:
        conds.append("substr(e.work_date, 1, 7) = ?")
        args.append(month)
    if start_date:
        conds.append("e.work_date >= ?")
        args.append(str(start_date)[:10])
    if end_date:
        conds.append("e.work_date <= ?")
        args.append(str(end_date)[:10])
    if conds:
        sql += " WHERE " + " AND ".join(conds)
    sql += " ORDER BY e.work_date DESC, e.id DESC"
    with db.db() as conn:
        rows = db.rows_to_dicts(conn.execute(sql, args).fetchall())
    for r in rows:
        r["effective_penalty"] = effective_penalty(r)
    return rows


def get_attendance_stats(month):
    """自动统计某月每人：出勤班次、夜班工时、加班工时（按周 >40h）、调休换算（加班小时/8）。"""
    persons = db.get_persons()
    try:
        rows = sch.schedule_rows_for_key(month)
    except Exception:
        rows = sch.get_month_rows(month)
    by_pid = {}
    for r in rows:
        by_pid.setdefault(r["person_id"], []).append(r)
    excs = list_exceptions(month)
    exc_by_pid = {}
    for e in excs:
        exc_by_pid.setdefault(e["person_id"], []).append(e)
    result = []
    for p in persons:
        ex_list = exc_by_pid.get(p["id"], [])
        penalty = sum(effective_penalty(e) for e in ex_list)
        base = {
            "person_id": p["id"], "name": p["name"], "category": p["category"], "title": p["title"],
            "nurse_level": p.get("nurse_level") or "", "group_name": p.get("group_name") or "",
            "status": p["status"], "is_support": p["status"] == "支援中",
            "shifts": 0, "night_shifts": 0, "night_hours": 0, "total_hours": 0, "overtime_hours": 0,
            "comp_days": 0.0, "penalty_points": penalty, "exc_count": len(ex_list), "exceptions": ex_list,
        }
        if p["status"] != "在岗":
            base["status_label"] = p["status"]
            result.append(base)
            continue
        prs = by_pid.get(p["id"], [])
        night_states = rules.NIGHT_STATES.get(p["category"], set())
        work = [r for r in prs if r["shift"] != "休"]
        nights = [r for r in work if r["shift"] in night_states]
        weeks = {}
        for r in work:
            d = db.parse_date(r["work_date"])
            monday = (d - timedelta(days=d.weekday())).isoformat()
            weeks[monday] = weeks.get(monday, 0) + 1
        overtime = sum(max(0, n * rules.SHIFT_WORK_HOURS - rules.WEEKLY_OVERTIME_THRESHOLD) for n in weeks.values())
        base.update({
            "status_label": p["status"],
            "shifts": len(work),
            "night_shifts": len(nights),
            "night_hours": len(nights) * rules.SHIFT_WORK_HOURS,
            "total_hours": len(work) * rules.SHIFT_WORK_HOURS,
            "overtime_hours": overtime,
            "comp_days": round(overtime / 8.0, 2),
            "week_count": len(weeks),
        })
        result.append(base)
    return result


def _refresh_perf(month, person_id):
    try:
        import performance
        performance.refresh_attendance(month, person_id)
    except Exception:
        pass


def _refresh_perf_for_date(work_date, person_id):
    """考勤审批/核销后刷新绩效（兼容自然月与已生成的双周周期记录）。"""
    try:
        import performance
        if hasattr(performance, "refresh_attendance_for_date"):
            performance.refresh_attendance_for_date(work_date, person_id)
        else:
            performance.refresh_attendance(str(work_date)[:7], person_id)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# v0.59：考勤业务层真实身份校验（服务端，不依赖前端隐藏按钮 / 可伪造 operator 字符串）
# ---------------------------------------------------------------------------
ATTENDANCE_APPROVER_ROLES = ("科主任", "护士长")


def required_role_for_person(person):
    """审批归口：护士→护士长；医生/医助→科主任。"""
    if person and person.get("category") == "护士":
        return "护士长"
    return "科主任"


def _require_approver_actor(required_role=None):
    actor, err = db.require_actor()
    if err:
        return None, err
    if (not actor.get("is_approver")) or actor.get("role") not in ATTENDANCE_APPROVER_ROLES:
        return actor, {"ok": False, "msg": "无权限：仅科主任、护士长可办理考勤审批/核销；普通员工（%s）不得处理考勤异常。" % (actor.get("name") or actor.get("role") or "未知")}
    if required_role and actor.get("role") != required_role:
        return actor, {"ok": False, "msg": "跨归口处理被拒绝：该异常/申请须由%s处理，%s无权处理。" % (required_role, actor.get("role"))}
    return actor, None


def _pending_makeup_for_exception(conn, exception_id):
    try:
        r = conn.execute("SELECT * FROM attendance_makeup_requests WHERE exception_id=? AND status='待审核' ORDER BY id DESC LIMIT 1",
                         (exception_id,)).fetchone()
        return dict(r) if r else None
    except Exception:
        return None


def handle_late(exc_id, opinion, operator):
    """迟到 / 早退人工核销（审核人直接处理；服务端校验真实登录身份与归口）。"""
    actor, _err = _require_approver_actor()
    if _err:
        return _err
    opinion = (opinion or "").strip()
    if not opinion:
        return {"ok": False, "msg": "请填写核销备注/理由。"}
    with db.db() as conn:
        r = conn.execute("SELECT e.*, p.name, p.category FROM attendance_exceptions e JOIN persons p ON p.id=e.person_id WHERE e.id=?", (exc_id,)).fetchone()
        if r is None:
            return {"ok": False, "msg": "异常记录不存在。"}
        e = dict(r)
        _scope_err = _require_approver_actor(required_role_for_person(e))[1]
        if _scope_err:
            return _scope_err
        if e["exc_type"] not in ("迟到", "早退"):
            return {"ok": False, "msg": "异常类型不匹配：仅「迟到 / 早退」异常可做人工核销。"}
        if e["status"] != "待处理":
            return {"ok": False, "msg": "重复处理被拒绝：该异常已处理（当前状态：%s）。" % e["status"]}
        handler_label = db.actor_display(actor)
        conn.execute("UPDATE attendance_exceptions SET status='已核销', handler=?, opinion=?, handled_at=? WHERE id=?",
                     (handler_label, opinion, db.now_str(), exc_id))
        db.add_log(handler_label, "考勤", "异常人工核销", target="%s %s %s" % (e["name"], rules.fmt_md(e["work_date"]), e["exc_type"]),
                   old_value="待处理（扣 %d 分）" % e["penalty"], new_value="已核销（扣分取消）",
                   reason=opinion,
                   detail="审核人直接处理（不经过员工补卡申请）；操作账号 ID=%s 账号=%s 姓名=%s 角色=%s" % (
                       actor.get("person_id"), actor.get("account"), actor.get("name"), actor.get("role")),
                   conn=conn)
    _refresh_perf_for_date(e["work_date"], e["person_id"])
    return {"ok": True}


def handle_missing_punch(exc_id, approve, opinion, operator):
    """审核人直接补卡审批（不经过员工补卡申请；与员工申请流程分栏、状态区分）。"""
    actor, _err = _require_approver_actor()
    if _err:
        return _err
    opinion = (opinion or "").strip()
    if not opinion:
        return {"ok": False, "msg": "请填写补卡审批意见。"}
    new_status = "已补卡通过" if approve else "已驳回"
    with db.db() as conn:
        r = conn.execute("SELECT e.*, p.name, p.category FROM attendance_exceptions e JOIN persons p ON p.id=e.person_id WHERE e.id=?", (exc_id,)).fetchone()
        if r is None:
            return {"ok": False, "msg": "异常记录不存在。"}
        e = dict(r)
        _scope_err = _require_approver_actor(required_role_for_person(e))[1]
        if _scope_err:
            return _scope_err
        if e["exc_type"] != "漏打卡":
            return {"ok": False, "msg": "异常类型不匹配：仅「漏打卡」异常可做补卡审批。"}
        if e["status"] != "待处理":
            return {"ok": False, "msg": "重复处理被拒绝：该异常已处理（当前状态：%s）。" % e["status"]}
        _pend = _pending_makeup_for_exception(conn, exc_id)
        if _pend is not None:
            return {"ok": False, "msg": "该异常已有员工补卡申请 #%d 待审核，请到「补卡申请审批」区处理，不能走审核人直接处理入口。" % _pend["id"]}
        handler_label = db.actor_display(actor)
        conn.execute("UPDATE attendance_exceptions SET status=?, handler=?, opinion=?, handled_at=? WHERE id=?",
                     (new_status, handler_label, opinion, db.now_str(), exc_id))
        db.add_log(handler_label, "考勤", "补卡审批（通过）" if approve else "补卡审批（驳回）",
                   target="%s %s 漏打卡" % (e["name"], rules.fmt_md(e["work_date"])),
                   old_value="待处理（扣 %d 分）" % e["penalty"],
                   new_value="已补卡通过（扣分取消）" if approve else "已驳回（维持扣 %d 分）" % e["penalty"],
                   reason=opinion,
                   detail="审核人直接处理（不经过员工补卡申请）；操作账号 ID=%s 账号=%s 姓名=%s 角色=%s" % (
                       actor.get("person_id"), actor.get("account"), actor.get("name"), actor.get("role")),
                   conn=conn)
    _refresh_perf_for_date(e["work_date"], e["person_id"])
    return {"ok": True, "status": new_status}


# ---------------------------------------------------------------------------
# v0.59：员工补卡申请 → 负责人审批闭环（与“审核人直接处理”明确区分）
# ---------------------------------------------------------------------------
def _norm_punch_time(raw):
    s = (raw or "").strip()
    if not s:
        return None
    m = _parse_hm(s)
    if m is None:
        return None
    return "%02d:%02d" % (m // 60, m % 60)


def submit_makeup_request(exception_id, work_date, punch_time, reason, proof_info="", operator="", person_id=None, proxy_reason=""):
    """员工本人（或授权负责人/代办角色）提交补卡申请；普通员工只能对本人异常发起。
    服务端校验真实登录身份、申请人/代办权限、异常归属与类型、重复提交拦截，并完整留痕。"""
    reason = (reason or "").strip()
    proof_info = (proof_info or "").strip()
    proxy_reason = (proxy_reason or "").strip()
    actor0, err0 = db.require_actor()
    if err0:
        return err0
    target_id = int(person_id) if person_id is not None else int(actor0["person_id"])
    actor, target, err = db.authorize_submission(target_id, proxy_reason=proxy_reason, allow_proxy=True)
    if err:
        return err
    is_proxy = 1 if int(actor["person_id"]) != int(target["id"]) else 0
    try:
        wd = db.parse_date(work_date).isoformat()
    except Exception:
        return {"ok": False, "msg": "补卡日期格式无效，请选择 YYYY-MM-DD 日期。"}
    if not reason:
        return {"ok": False, "msg": "请填写补卡原因。"}
    if not proof_info:
        return {"ok": False, "msg": "请填写证明材料信息（如交接班记录、科室证明编号、排班表/监控核实说明）。"}
    pt = _norm_punch_time(punch_time)
    if pt is None:
        return {"ok": False, "msg": "补卡时间格式须为 HH:MM（如 08:00 / 16:05）。"}
    with db.db() as conn:
        r = conn.execute("SELECT e.*, p.name, p.category, p.account FROM attendance_exceptions e JOIN persons p ON p.id=e.person_id WHERE e.id=?",
                         (exception_id,)).fetchone()
        if r is None:
            return {"ok": False, "msg": "异常记录不存在。"}
        exc = dict(r)
        if int(exc["person_id"]) != int(target["id"]):
            return {"ok": False, "msg": "只能对申请人本人的异常提交补卡申请，禁止替他人申请。"}
        if exc["exc_type"] != "漏打卡":
            return {"ok": False, "msg": "仅「漏打卡」异常可提交补卡申请（当前异常类型：%s）。" % exc["exc_type"]}
        if exc["work_date"] != wd:
            return {"ok": False, "msg": "补卡日期须与异常日期一致（%s）。" % exc["work_date"]}
        if exc["status"] != "待处理":
            return {"ok": False, "msg": "该异常已处理（当前状态：%s），不可重复提交补卡申请。" % exc["status"]}
        old_req = conn.execute("SELECT id, status FROM attendance_makeup_requests WHERE exception_id=? AND status='待审核' LIMIT 1",
                               (exception_id,)).fetchone()
        if old_req is not None:
            return {"ok": False, "msg": "重复提交被拒绝：该异常已有待审核补卡申请 #%d。" % old_req["id"]}
        required_role = "护士长" if (target.get("category") == "护士") else "科主任"
        now = db.now_str()
        try:
            cur = conn.execute(
                "INSERT INTO attendance_makeup_requests (exception_id, person_id, work_date, exc_type, punch_time, reason, proof_info, required_role, status, "
                "applicant_id, applicant_name, applicant_account, applicant_role, is_proxy, proxy_by_id, proxy_by_name, proxy_by_account, proxy_by_role, proxy_reason, proxy_at, created_at, updated_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (exception_id, target["id"], wd, "漏打卡", pt, reason, proof_info, required_role, "待审核",
                 target["id"], target["name"], target.get("account") or "", target.get("category") or "",
                 is_proxy, actor["person_id"] if is_proxy else 0, actor.get("name") if is_proxy else "",
                 actor.get("account") if is_proxy else "", actor.get("role") if is_proxy else "",
                 proxy_reason if is_proxy else "", now if is_proxy else "", now, now))
            rid = cur.lastrowid
        except sqlite3.IntegrityError:
            return {"ok": False, "msg": "重复提交被拒绝：该异常已有待审核补卡申请。"}
        proxy_txt = ""
        if is_proxy:
            proxy_txt = "；代办人：%s（ID=%s，账号=%s，角色=%s），代办理由：%s，代办时间：%s" % (
                actor.get("name"), actor.get("person_id"), actor.get("account"), actor.get("role"), proxy_reason, now)
        db.add_log(db.actor_display(actor), "考勤", "提交补卡申请",
                   target="%s %s 漏打卡（申请 #%d）" % (target["name"], rules.fmt_md(wd), rid),
                   new_value="待审核（审核人：%s）" % required_role,
                   reason=reason,
                   detail="补卡时间：%s；证明材料：%s；申请人：%s（ID=%s，账号=%s，类别=%s）；是否代办：%s%s" % (
                       pt, proof_info, target["name"], target["id"], target.get("account") or "", target.get("category") or "",
                       "是" if is_proxy else "否", proxy_txt),
                   conn=conn)
    return {"ok": True, "id": rid, "status": "待审核", "required_role": required_role, "is_proxy": bool(is_proxy)}


def list_makeup_requests(person_id=None, status=None, required_role=None, exception_id=None, month=None):
    sql = ("SELECT m.*, p.name AS person_name, p.category, p.group_name, p.title, p.nurse_level "
           "FROM attendance_makeup_requests m JOIN persons p ON p.id=m.person_id WHERE 1=1")
    args = []
    if person_id:
        sql += " AND m.person_id=?"
        args.append(int(person_id))
    if status:
        sql += " AND m.status=?"
        args.append(status)
    if required_role:
        sql += " AND m.required_role=?"
        args.append(required_role)
    if exception_id:
        sql += " AND m.exception_id=?"
        args.append(int(exception_id))
    if month:
        sql += " AND substr(m.work_date, 1, 7)=?"
        args.append(month)
    sql += " ORDER BY m.id DESC"
    with db.db() as conn:
        return db.rows_to_dicts(conn.execute(sql, args).fetchall())


def review_makeup_request(request_id, approve, opinion, operator=""):
    """负责人审批员工补卡申请：真实登录身份 + 归口 + 重复审批拦截 + 扣分恢复/维持 + 绩效刷新 + 留痕。"""
    actor, _err = _require_approver_actor()
    if _err:
        return _err
    opinion = (opinion or "").strip()
    if not opinion:
        return {"ok": False, "msg": "请填写审批意见（通过或驳回均必填）。"}
    req_new_status = "已通过" if approve else "已驳回"
    exc_new_status = "已补卡通过" if approve else "已驳回"
    with db.db() as conn:
        r = conn.execute("SELECT * FROM attendance_makeup_requests WHERE id=?", (request_id,)).fetchone()
        if r is None:
            return {"ok": False, "msg": "补卡申请不存在。"}
        req = dict(r)
        required_role = req.get("required_role") or "科主任"
        _scope_err = _require_approver_actor(required_role)[1]
        if _scope_err:
            return _scope_err
        if req["status"] != "待审核":
            return {"ok": False, "msg": "重复审批被拒绝：该补卡申请已处理（当前状态：%s）。" % req["status"]}
        er = conn.execute("SELECT e.*, p.name, p.category FROM attendance_exceptions e JOIN persons p ON p.id=e.person_id WHERE e.id=?",
                          (req["exception_id"],)).fetchone()
        if er is None:
            return {"ok": False, "msg": "关联考勤异常不存在。"}
        exc = dict(er)
        if exc["person_id"] != req["person_id"]:
            return {"ok": False, "msg": "申请人与考勤异常归属不一致，禁止审批。"}
        if exc["status"] != "待处理":
            return {"ok": False, "msg": "重复处理被拒绝：关联异常已处理（当前状态：%s）。" % exc["status"]}
        now = db.now_str()
        handler_label = db.actor_display(actor)
        conn.execute(
            "UPDATE attendance_makeup_requests SET status=?, reviewer_id=?, reviewer_name=?, reviewer_account=?, reviewer_role=?, "
            "review_opinion=?, reviewed_at=?, updated_at=? WHERE id=? AND status='待审核'",
            (req_new_status, actor["person_id"], actor.get("name") or "", actor.get("account") or "",
             actor.get("role") or "", opinion, now, now, request_id))
        if conn.execute("SELECT changes()").fetchone()[0] == 0:
            return {"ok": False, "msg": "重复审批被拒绝：该补卡申请已被处理。"}
        conn.execute("UPDATE attendance_exceptions SET status=?, handler=?, opinion=?, handled_at=? WHERE id=? AND status='待处理'",
                     (exc_new_status, handler_label, opinion, now, req["exception_id"]))
        proxy_txt = ""
        if int(req.get("is_proxy") or 0) == 1:
            proxy_txt = "；代办人：%s（ID=%s，账号=%s，角色=%s），代办理由：%s，代办时间：%s" % (
                req.get("proxy_by_name"), req.get("proxy_by_id"), req.get("proxy_by_account"), req.get("proxy_by_role"),
                req.get("proxy_reason"), req.get("proxy_at"))
        db.add_log(handler_label, "考勤", "补卡申请审批（通过）" if approve else "补卡申请审批（驳回）",
                   target="补卡申请 #%d · %s %s 漏打卡" % (request_id, req.get("applicant_name") or exc["name"], rules.fmt_md(req["work_date"])),
                   old_value="待审核（异常扣 %d 分）" % int(exc.get("penalty") or 0),
                   new_value=("已通过 → 已补卡通过（扣分取消）" if approve else "已驳回 → 维持扣 %d 分" % int(exc.get("penalty") or 0)),
                   reason=opinion,
                   detail="申请人：%s（ID=%s，账号=%s，类别=%s）；补卡时间：%s；证明材料：%s；申请人原因：%s；审核人：%s（ID=%s，账号=%s，角色=%s）%s" % (
                       req.get("applicant_name") or exc["name"], req.get("applicant_id"), req.get("applicant_account"),
                       req.get("applicant_role"), req.get("punch_time"), req.get("proof_info"), req.get("reason"),
                       actor.get("name"), actor.get("person_id"), actor.get("account"), actor.get("role"), proxy_txt),
                   conn=conn)
    _refresh_perf_for_date(req["work_date"], req["person_id"])
    return {"ok": True, "status": req_new_status, "exception_status": exc_new_status,
            "request_id": request_id, "opinion": opinion}


# ---------------------------------------------------------------------------
# v0.41：打卡台账上传（Word / Excel / PDF）
# ---------------------------------------------------------------------------
import io as _io
import re as _re

_PUNCH_HEADER_ALIASES = {
    "name": {"姓名", "人员", "员工", "员工姓名", "名字", "name"},
    "date": {"日期", "打卡日期", "考勤日期", "工作日期", "date"},
    "in": {"上班打卡", "上班", "签到", "上班时间", "签到时间", "上班打卡时间", "clockin", "in"},
    "out": {"下班打卡", "下班", "签退", "下班时间", "签退时间", "下班打卡时间", "clockout", "out"},
}


def _cell_text(v):
    if v is None:
        return ""
    if isinstance(v, datetime):
        return v.strftime("%Y-%m-%d %H:%M:%S")
    return str(v).strip()


def _header_map(cells):
    out = {}
    for i, c in enumerate(cells):
        key = _cell_text(c).replace(" ", "").replace("　", "").replace("\n", "").lower()
        if not key:
            continue
        for field, aliases in _PUNCH_HEADER_ALIASES.items():
            if key in {a.lower() for a in aliases}:
                out.setdefault(field, i)
    if "name" in out and "date" in out and ("in" in out or "out" in out):
        return out
    return None


def _parse_date_cell(v):
    if isinstance(v, datetime):
        return v.date().isoformat(), ""
    if isinstance(v, date):
        return v.isoformat(), ""
    s = _cell_text(v).replace(" ", "")
    if not s:
        return None, "日期为空"
    m = _re.match(r"^(\d{4})[-/.年](\d{1,2})[-/.月](\d{1,2})日?$", s) or _re.match(r"^(\d{4})(\d{2})(\d{2})$", s)
    if not m:
        return None, "日期格式无效：%s（需 YYYY-MM-DD）" % _cell_text(v)
    try:
        d = date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        return d.isoformat(), ""
    except Exception:
        return None, "日期无效：%s" % _cell_text(v)


def _parse_time_cell(v):
    if v is None:
        return "", ""
    if isinstance(v, datetime):
        return v.strftime("%H:%M"), ""
    try:
        from datetime import time as _time
        if isinstance(v, _time):
            return v.strftime("%H:%M"), ""
    except Exception:
        pass
    s = _cell_text(v)
    if not s:
        return "", ""
    m = _re.match(r"^(\d{1,2})[:：](\d{2})(?::\d{2})?$", s)
    if not m:
        return None, "时间格式无效：%s（需 HH:MM）" % s
    h, mi = int(m.group(1)), int(m.group(2))
    if h > 23 or mi > 59:
        return None, "时间超出范围：%s" % s
    return "%02d:%02d" % (h, mi), ""


def _raw_from_matrix(rows, source_name):
    raw = []
    hm = None
    for idx, cells in enumerate(rows):
        cells = list(cells or [])
        if hm is None:
            hm = _header_map(cells)
            if hm is not None:
                header_idx = idx
            continue
        if not any(_cell_text(c) for c in cells):
            continue
        def pick(field):
            j = hm.get(field)
            return cells[j] if (j is not None and j < len(cells)) else ""
        raw.append({"row": idx + 1, "name": pick("name"), "date": pick("date"),
                    "in": pick("in"), "out": pick("out")})
    return raw


def _extract_xlsx(data):
    try:
        import openpyxl
    except Exception:
        raise RuntimeError("缺少 openpyxl，无法解析 Excel 文件。")
    wb = openpyxl.load_workbook(_io.BytesIO(data), read_only=True, data_only=True)
    raw = []
    try:
        for ws in wb.worksheets:
            rows = [list(r) for r in ws.iter_rows(values_only=True)]
            raw.extend(_raw_from_matrix(rows, ws.title))
    finally:
        try:
            wb.close()
        except Exception:
            pass
    return raw


def _extract_docx(data):
    try:
        from docx import Document
    except Exception:
        raise RuntimeError("缺少 python-docx，无法解析 Word 文件。")
    doc = Document(_io.BytesIO(data))
    raw = []
    for tbl in doc.tables:
        rows = [[cell.text for cell in row.cells] for row in tbl.rows]
        raw.extend(_raw_from_matrix(rows, "table"))
    if raw:
        return raw
    # 无表格时按段落/制表符/多空格/逗号分列解析
    rows = []
    for para in doc.paragraphs:
        t = (para.text or "").strip()
        if not t:
            continue
        parts = _re.split(r"\t+|\s{2,}|[,，|]+", t)
        rows.append([p.strip() for p in parts if p.strip() != ""])
    return _raw_from_matrix(rows, "paragraph")


def _extract_pdf(data):
    try:
        from pypdf import PdfReader
    except Exception:
        raise RuntimeError("缺少 pypdf，无法解析 PDF 文件。")
    reader = PdfReader(_io.BytesIO(data))
    lines = []
    for page in reader.pages:
        try:
            txt = page.extract_text() or ""
        except Exception:
            txt = ""
        for ln in txt.splitlines():
            if ln.strip():
                lines.append(ln.strip())
    raw = []
    date_re = _re.compile(r"(20\d{2})[-/.年](\d{1,2})[-/.月](\d{1,2})日?")
    time_re = _re.compile(r"(?<!\d)(\d{1,2})[:：](\d{2})(?!\d)")
    for i, ln in enumerate(lines):
        m = date_re.search(ln)
        if not m:
            continue
        before = ln[:m.start()]
        name = _re.sub(r"[\s,，\t|]+", "", before)
        name = _re.sub(r"^\d+[.、]?", "", name)
        after = ln[m.end():]
        times = time_re.findall(after)
        tin = "%s:%s" % (times[0][0], times[0][1]) if len(times) >= 1 else ""
        tout = "%s:%s" % (times[1][0], times[1][1]) if len(times) >= 2 else ""
        raw.append({"row": i + 1, "name": name, "date": m.group(0), "in": tin, "out": tout})
    return raw


def parse_punch_ledger(filename, data):
    """解析上传的打卡台账（docx/xlsx/pdf）：返回有效行、错误行与文件类型（不写库）。"""
    fn = (filename or "").strip()
    ext = fn.lower().rsplit(".", 1)[-1] if "." in fn else ""
    ftype = {"xlsx": "Excel", "docx": "Word", "pdf": "PDF"}.get(ext)
    if ftype is None:
        return {"ok": False, "msg": "仅支持 Word(.docx) / Excel(.xlsx) / PDF(.pdf) 打卡台账表。", "rows": [], "errors": [], "file_type": ""}
    try:
        if ext == "xlsx":
            raw = _extract_xlsx(data)
        elif ext == "docx":
            raw = _extract_docx(data)
        else:
            raw = _extract_pdf(data)
    except Exception as e:
        return {"ok": False, "msg": "文件解析失败：%s" % e, "rows": [], "errors": [], "file_type": ftype}
    if not raw:
        return {"ok": False, "msg": "未在文件 %s 中识别到打卡台账（表头需含：姓名、日期、上班打卡、下班打卡）。" % fn,
                "rows": [], "errors": [], "file_type": ftype}
    persons = {p["name"]: p for p in db.get_persons()}
    valid, errors = [], []
    for r in raw:
        name = _re.sub(r"\s+", "", _cell_text(r.get("name")))
        raw_name = _cell_text(r.get("name"))
        if not name:
            errors.append({"row": r.get("row"), "name": raw_name, "reason": "姓名为空"})
            continue
        p = persons.get(name)
        if p is None:
            errors.append({"row": r.get("row"), "name": name, "reason": "姓名未匹配系统人员全称"})
            continue
        ds, derr = _parse_date_cell(r.get("date"))
        if derr:
            errors.append({"row": r.get("row"), "name": name, "reason": derr})
            continue
        cin, e1 = _parse_time_cell(r.get("in"))
        cout, e2 = _parse_time_cell(r.get("out"))
        if e1 or e2:
            errors.append({"row": r.get("row"), "name": name, "reason": e1 or e2})
            continue
        if not cin and not cout:
            errors.append({"row": r.get("row"), "name": name, "reason": "上班打卡与下班打卡均为空"})
            continue
        valid.append({"row": r.get("row"), "person_id": p["id"], "name": name, "work_date": ds,
                      "clock_in": cin or "", "clock_out": cout or ""})
    return {"ok": True, "rows": valid, "errors": errors, "file_type": ftype, "raw_count": len(raw), "msg": ""}


def import_punch_ledger(filename, data, operator, remark=""):
    """上传并导入 Word/Excel/PDF 打卡台账：逐条校验写入 attendance_punches、即时判定并留痕。"""
    actor, _err = _require_approver_actor()
    if _err:
        return {"ok": False, "msg": "打卡台账上传由审核人（科主任 / 护士长）办理。"}
    operator = db.actor_display(actor)
    pr = parse_punch_ledger(filename, data)
    if not pr.get("ok"):
        return pr
    if not pr["rows"]:
        first = pr["errors"][0]["reason"] if pr.get("errors") else "无有效数据行"
        return {"ok": False, "msg": "未导入任何有效记录：%s" % first, "errors": pr.get("errors") or [], "file_type": pr.get("file_type") or ""}
    now = db.now_str()
    src = "台账上传（%s）" % pr["file_type"]
    remark_txt = remark or ("文件：%s" % filename)
    imported = 0
    for r in pr["rows"]:
        with db.db() as conn:
            conn.execute(
                "INSERT INTO attendance_punches (person_id, work_date, clock_in, clock_out, source, remark, created_by, created_at, updated_at) "
                "VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT(person_id, work_date) DO UPDATE SET clock_in=excluded.clock_in, clock_out=excluded.clock_out, "
                "source=excluded.source, remark=excluded.remark, created_by=excluded.created_by, updated_at=excluded.updated_at",
                (r["person_id"], r["work_date"], r["clock_in"], r["clock_out"], src, remark_txt, operator, now, now))
        try:
            judge_day(r["person_id"], r["work_date"], operator=operator)
        except Exception:
            pass
        imported += 1
    errs = pr.get("errors") or []
    err_txt = ("；跳过：" + "、".join("第%s行 %s（%s）" % (e.get("row"), e.get("name") or "—", e.get("reason") or "") for e in errs[:5])) if errs else ""
    db.add_log(operator, "考勤", "上传打卡台账", target=filename,
               new_value="导入 %d 条 / 跳过 %d 条" % (imported, len(errs)),
               detail="文件类型：%s；来源：上传打卡台账；导入后按当前阈值即时判定%s" % (pr["file_type"], err_txt))
    return {"ok": True, "imported": imported, "errors": errs, "file_type": pr["file_type"],
            "rows": pr["rows"], "msg": ""}


# ---------------------------------------------------------------------------
# v0.56 备班呼叫返岗：到岗记录写入考勤（异常项人工核销）
# ---------------------------------------------------------------------------
def list_backup_callins(month=None):
    sql = ("SELECT e.*, p.name AS person_name, p.category, p.group_name FROM attendance_exceptions e "
           "JOIN persons p ON p.id=e.person_id WHERE e.exc_type='备班返岗'")
    params = []
    if month:
        sql += " AND substr(e.work_date,1,7)=?"
        params.append(month)
    sql += " ORDER BY e.work_date DESC, e.id DESC"
    with db.db() as conn:
        return db.rows_to_dicts(conn.execute(sql, params).fetchall())


def record_backup_callin(person_id, work_date, operator, clock_in="08:00", clock_out="16:00", remark=""):
    """备班被呼叫返岗：核验当日备班名单后写入到岗记录（考勤日表 + 打卡），生成「备班返岗」异常项供人工核销。"""
    actor, _err = _require_approver_actor()
    if _err:
        return _err
    operator = db.actor_display(actor)
    person = db.get_person(person_id)
    if person is None or person.get("category") != "护士":
        return {"ok": False, "msg": "备班返岗仅适用于护士。"}
    wd = db.parse_date(work_date).isoformat()
    month = wd[:7]
    with db.db() as conn:
        bk = conn.execute("SELECT * FROM ss_nurse_backup_daily WHERE work_date=? AND person_id=?",
                          (wd, person_id)).fetchone()
    if bk is None:
        return {"ok": False, "msg": "该护士当日不在备班名单中，不能登记返岗。"}
    cin_raw = (clock_in or "08:00").strip()
    cout_raw = (clock_out or "").strip()
    in_min = _parse_hm(cin_raw)
    out_min = _parse_hm(cout_raw) if cout_raw else None
    if in_min is None or (cout_raw and out_min is None):
        return {"ok": False, "msg": "返岗时间格式须为 HH:MM（如 08:00 / 16:00）。"}
    base = datetime(db.parse_date(wd).year, db.parse_date(wd).month, db.parse_date(wd).day)
    cin_dt = base + timedelta(minutes=in_min)
    cout_dt = (base + timedelta(minutes=out_min)) if out_min is not None else cin_dt + timedelta(hours=8)
    if out_min is not None and out_min < in_min:
        cout_dt = cout_dt + timedelta(days=1)
    cin_s, cout_s = _fmt_dt(cin_dt), _fmt_dt(cout_dt)
    now = db.now_str()
    detail = "备班呼叫返岗：%s 到岗 %s，离岗 %s；%s" % (person["name"], cin_dt.strftime("%H:%M"), cout_dt.strftime("%H:%M"), (remark or "备班返岗").strip())
    with db.db() as conn:
        conn.execute(
            "INSERT INTO attendance_punches (person_id, work_date, clock_in, clock_out, source, remark, created_by, created_at, updated_at) "
            "VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT(person_id, work_date) DO UPDATE SET clock_in=excluded.clock_in, clock_out=excluded.clock_out, "
            "source=excluded.source, remark=excluded.remark, created_by=excluded.created_by, updated_at=excluded.updated_at",
            (person_id, wd, cin_s, cout_s, "备班返岗", remark or "备班呼叫返岗", operator, now, now))
        conn.execute(
            "INSERT INTO attendance_daily (month, person_id, work_date, shift, shift_start, shift_end, clock_in, clock_out, status, late_minutes, early_minutes, note, updated_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(person_id, work_date) DO UPDATE SET month=excluded.month, shift=excluded.shift, "
            "shift_start=excluded.shift_start, shift_end=excluded.shift_end, clock_in=excluded.clock_in, clock_out=excluded.clock_out, "
            "status=excluded.status, late_minutes=excluded.late_minutes, early_minutes=excluded.early_minutes, note=excluded.note, updated_at=excluded.updated_at",
            (month, person_id, wd, "备班", "08:00", "16:00", cin_s, cout_s, "备班返岗", 0, 0, detail, now))
        cur = conn.execute(
            "INSERT INTO attendance_exceptions (person_id, work_date, exc_type, detail, status, penalty, created_at) VALUES (?,?,?,?,?,?,?)",
            (person_id, wd, "备班返岗", detail, "待处理", 0, now))
        exc_id = cur.lastrowid
        db.add_log(operator, "考勤", "备班呼叫返岗登记", target="%s · %s" % (person["name"], wd),
                   new_value="已写入到岗记录（待人工核销）", reason=remark or "备班呼叫返岗", detail=detail, conn=conn)
    return {"ok": True, "exc_id": exc_id, "date": wd, "person_name": person["name"], "clock_in": cin_s, "clock_out": cout_s}


def handle_backup_callin(exc_id, opinion, operator):
    """备班返岗到岗记录人工核销（异常项核销留痕；服务端校验真实身份与归口）。"""
    actor, _err = _require_approver_actor()
    if _err:
        return _err
    opinion = (opinion or "").strip()
    if not opinion:
        return {"ok": False, "msg": "请填写核销备注/理由。"}
    with db.db() as conn:
        r = conn.execute("SELECT e.*, p.name, p.category FROM attendance_exceptions e JOIN persons p ON p.id=e.person_id WHERE e.id=?", (exc_id,)).fetchone()
        if r is None:
            return {"ok": False, "msg": "异常记录不存在。"}
        e = dict(r)
        _scope_err = _require_approver_actor(required_role_for_person(e))[1]
        if _scope_err:
            return _scope_err
        if e["exc_type"] != "备班返岗":
            return {"ok": False, "msg": "异常类型不匹配：仅「备班返岗」异常可做人工核销。"}
        if e["status"] != "待处理":
            return {"ok": False, "msg": "重复处理被拒绝：该记录已处理（当前状态：%s）。" % e["status"]}
        handler_label = db.actor_display(actor)
        conn.execute("UPDATE attendance_exceptions SET status='已核销', handler=?, opinion=?, handled_at=? WHERE id=?",
                     (handler_label, opinion, db.now_str(), exc_id))
        db.add_log(handler_label, "考勤", "备班返岗异常人工核销", target="%s %s 备班返岗" % (e["name"], rules.fmt_md(e["work_date"])),
                   old_value="待处理", new_value="已核销", reason=opinion,
                   detail="操作账号 ID=%s 账号=%s 姓名=%s 角色=%s" % (
                       actor.get("person_id"), actor.get("account"), actor.get("name"), actor.get("role")),
                   conn=conn)
    return {"ok": True}
