# -*- coding: utf-8 -*-
"""数据库访问层：连接、建表、初始化种子数据、重置、审计日志、日期与假勤通用工具。"""
import os
import sqlite3
import calendar
import contextvars
from datetime import date, datetime, timedelta
from contextlib import contextmanager

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("HRMS_DB_PATH") or os.path.join(BASE_DIR, "hrms_demo.db")

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS persons (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    category TEXT NOT NULL,
    title TEXT NOT NULL,
    nurse_level TEXT DEFAULT '',
    group_name TEXT DEFAULT '',
    follow_target TEXT DEFAULT '',
    hire_date TEXT NOT NULL,
    status TEXT DEFAULT '在岗',
    note TEXT DEFAULT '',
    is_director INTEGER DEFAULT 0,
    is_leader INTEGER DEFAULT 0,
    needs_backup INTEGER DEFAULT 0,
    can_solo_night INTEGER DEFAULT 0,
    created_at TEXT,
    account TEXT DEFAULT '',
    is_approver INTEGER DEFAULT 0,
    title_date TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS preplan_conditions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    person_id INTEGER NOT NULL,
    person_name TEXT NOT NULL,
    reason_type TEXT NOT NULL,
    start_date TEXT NOT NULL,
    end_date TEXT NOT NULL,
    days INTEGER NOT NULL,
    detail TEXT DEFAULT '',
    status TEXT DEFAULT '有效',
    created_by TEXT DEFAULT '',
    created_at TEXT,
    revoked_by TEXT DEFAULT '',
    revoked_at TEXT DEFAULT '',
    revoke_reason TEXT DEFAULT '',
    is_proxy INTEGER DEFAULT 0,
    proxy_by_id INTEGER DEFAULT 0,
    proxy_by_name TEXT DEFAULT '',
    proxy_by_account TEXT DEFAULT '',
    proxy_by_role TEXT DEFAULT '',
    proxy_reason TEXT DEFAULT '',
    proxy_at TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS rule_config (
    cfg_key TEXT PRIMARY KEY,
    cfg_value TEXT,
    updated_at TEXT
);
CREATE TABLE IF NOT EXISTS schedules_months (
    month TEXT PRIMARY KEY,
    status TEXT,
    created_at TEXT,
    created_by TEXT,
    published_at TEXT,
    published_by TEXT
);
CREATE TABLE IF NOT EXISTS schedule_rows (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    month TEXT NOT NULL,
    person_id INTEGER NOT NULL,
    work_date TEXT NOT NULL,
    shift TEXT NOT NULL,
    group_name TEXT DEFAULT '',
    UNIQUE(month, person_id, work_date)
);
CREATE TABLE IF NOT EXISTS schedule_confirmations (
    month TEXT NOT NULL,
    person_id INTEGER NOT NULL,
    status TEXT DEFAULT '待确认',
    note TEXT DEFAULT '',
    updated_at TEXT,
    PRIMARY KEY(month, person_id)
);
CREATE TABLE IF NOT EXISTS schedule_changes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    month TEXT,
    person_id INTEGER,
    work_date TEXT,
    old_shift TEXT,
    new_shift TEXT,
    old_group TEXT DEFAULT '',
    new_group TEXT DEFAULT '',
    forced INTEGER DEFAULT 0,
    reason TEXT DEFAULT '',
    violation_summary TEXT DEFAULT '',
    forced_rules TEXT DEFAULT '[]',
    operator TEXT DEFAULT '',
    source TEXT DEFAULT '',
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS leave_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    person_id INTEGER NOT NULL,
    leave_type TEXT NOT NULL,
    start_date TEXT NOT NULL,
    end_date TEXT NOT NULL,
    days INTEGER NOT NULL,
    reason TEXT DEFAULT '',
    status TEXT DEFAULT '待审核',
    basis_month TEXT,
    created_at TEXT,
    operator TEXT DEFAULT '',
    first_reviewer TEXT DEFAULT '',
    first_opinion TEXT DEFAULT '',
    first_time TEXT DEFAULT '',
    second_reviewer TEXT DEFAULT '',
    second_opinion TEXT DEFAULT '',
    second_time TEXT DEFAULT '',
    notice_days INTEGER DEFAULT 0,
    advance_ok INTEGER DEFAULT 1,
    required_role TEXT DEFAULT '',
    reviewer TEXT DEFAULT '',
    review_opinion TEXT DEFAULT '',
    reviewed_at TEXT DEFAULT '',
    is_proxy INTEGER DEFAULT 0,
    proxy_by_id INTEGER DEFAULT 0,
    proxy_by_name TEXT DEFAULT '',
    proxy_by_account TEXT DEFAULT '',
    proxy_by_role TEXT DEFAULT '',
    proxy_reason TEXT DEFAULT '',
    proxy_at TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS substitution_gaps (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    leave_id INTEGER,
    person_id INTEGER NOT NULL,
    month TEXT NOT NULL,
    gap_date TEXT NOT NULL,
    shift TEXT NOT NULL,
    group_name TEXT DEFAULT '',
    required_level TEXT DEFAULT '',
    status TEXT DEFAULT '待替班',
    filled_by INTEGER,
    filled_time TEXT DEFAULT '',
    fill_mode TEXT DEFAULT '',
    fill_reason TEXT DEFAULT '',
    fill_forced INTEGER DEFAULT 0,
    operator TEXT DEFAULT '',
    created_at TEXT,
    scope TEXT DEFAULT '月度',
    period_key TEXT DEFAULT '',
    outing_id INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS general_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    person_id INTEGER NOT NULL,
    req_type TEXT NOT NULL,
    start_date TEXT NOT NULL,
    end_date TEXT NOT NULL,
    days INTEGER NOT NULL,
    reason TEXT DEFAULT '',
    notice_days INTEGER DEFAULT 0,
    advance_ok INTEGER DEFAULT 1,
    required_role TEXT DEFAULT '',
    status TEXT DEFAULT '待审核',
    reviewer TEXT DEFAULT '',
    review_opinion TEXT DEFAULT '',
    reviewed_at TEXT DEFAULT '',
    created_at TEXT,
    operator TEXT DEFAULT '',
    is_proxy INTEGER DEFAULT 0,
    proxy_by_id INTEGER DEFAULT 0,
    proxy_by_name TEXT DEFAULT '',
    proxy_by_account TEXT DEFAULT '',
    proxy_by_role TEXT DEFAULT '',
    proxy_reason TEXT DEFAULT '',
    proxy_at TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS bw_periods (
    period_key TEXT PRIMARY KEY,
    start_date TEXT,
    end_date TEXT,
    status TEXT DEFAULT '草稿',
    doc_approved INTEGER DEFAULT 0,
    doc_by TEXT DEFAULT '',
    doc_at TEXT DEFAULT '',
    doc_opinion TEXT DEFAULT '',
    nurse_approved INTEGER DEFAULT 0,
    nurse_by TEXT DEFAULT '',
    nurse_at TEXT DEFAULT '',
    nurse_opinion TEXT DEFAULT '',
    wk1_surgery_confirmed INTEGER DEFAULT 0,
    wk1_confirmed_by TEXT DEFAULT '',
    wk1_confirmed_at TEXT DEFAULT '',
    wk2_surgery_confirmed INTEGER DEFAULT 0,
    wk2_confirmed_by TEXT DEFAULT '',
    wk2_confirmed_at TEXT DEFAULT '',
    created_by TEXT DEFAULT '',
    created_at TEXT,
    submitted_by TEXT DEFAULT '',
    submitted_at TEXT DEFAULT '',
    published_by TEXT DEFAULT '',
    published_at TEXT DEFAULT '',
    reject_reason TEXT DEFAULT '',
    reject_by TEXT DEFAULT '',
    note TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS bw_rows (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    period_key TEXT NOT NULL,
    person_id INTEGER NOT NULL,
    work_date TEXT NOT NULL,
    shift TEXT NOT NULL,
    group_name TEXT DEFAULT '',
    tentative INTEGER DEFAULT 0,
    UNIQUE(period_key, person_id, work_date)
);
CREATE TABLE IF NOT EXISTS quota_adjustments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    person_id INTEGER NOT NULL,
    leave_type TEXT NOT NULL,
    delta REAL NOT NULL,
    reason TEXT DEFAULT '',
    operator TEXT DEFAULT '',
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS attendance_exceptions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    person_id INTEGER NOT NULL,
    work_date TEXT NOT NULL,
    exc_type TEXT NOT NULL,
    detail TEXT DEFAULT '',
    status TEXT DEFAULT '待处理',
    penalty INTEGER DEFAULT 0,
    handler TEXT DEFAULT '',
    opinion TEXT DEFAULT '',
    handled_at TEXT DEFAULT '',
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS attendance_makeup_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    exception_id INTEGER NOT NULL,
    person_id INTEGER NOT NULL,
    work_date TEXT NOT NULL,
    exc_type TEXT DEFAULT '漏打卡',
    punch_time TEXT DEFAULT '',
    reason TEXT DEFAULT '',
    proof_info TEXT DEFAULT '',
    required_role TEXT DEFAULT '',
    status TEXT DEFAULT '待审核',
    applicant_id INTEGER DEFAULT 0,
    applicant_name TEXT DEFAULT '',
    applicant_account TEXT DEFAULT '',
    applicant_role TEXT DEFAULT '',
    is_proxy INTEGER DEFAULT 0,
    proxy_by_id INTEGER DEFAULT 0,
    proxy_by_name TEXT DEFAULT '',
    proxy_by_account TEXT DEFAULT '',
    proxy_by_role TEXT DEFAULT '',
    proxy_reason TEXT DEFAULT '',
    proxy_at TEXT DEFAULT '',
    reviewer_id INTEGER DEFAULT 0,
    reviewer_name TEXT DEFAULT '',
    reviewer_account TEXT DEFAULT '',
    reviewer_role TEXT DEFAULT '',
    review_opinion TEXT DEFAULT '',
    reviewed_at TEXT DEFAULT '',
    created_at TEXT,
    updated_at TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_makeup_pending_exc ON attendance_makeup_requests(exception_id) WHERE status='待审核';
CREATE INDEX IF NOT EXISTS idx_makeup_person ON attendance_makeup_requests(person_id);
CREATE TABLE IF NOT EXISTS performance_records (
    month TEXT NOT NULL,
    person_id INTEGER NOT NULL,
    status TEXT DEFAULT '在岗',
    metrics_json TEXT DEFAULT '{}',
    workload_score REAL DEFAULT 0,
    role_mean REAL DEFAULT 0,
    quality_score REAL DEFAULT 0,
    attendance_deduction REAL DEFAULT 0,
    auto_coef REAL DEFAULT 1,
    final_coef REAL DEFAULT 1,
    manual_adjusted INTEGER DEFAULT 0,
    adjust_reason TEXT DEFAULT '',
    subsidy REAL DEFAULT 0,
    note TEXT DEFAULT '',
    generated_at TEXT,
    updated_at TEXT,
    metric_adjusted INTEGER DEFAULT 0,
    metric_adjust_reason TEXT DEFAULT '',
    PRIMARY KEY(month, person_id)
);
CREATE TABLE IF NOT EXISTS performance_metric_adjustments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    month TEXT NOT NULL,
    person_id INTEGER NOT NULL,
    field TEXT NOT NULL,
    field_label TEXT DEFAULT '',
    old_value REAL DEFAULT 0,
    new_value REAL DEFAULT 0,
    reason TEXT DEFAULT '',
    operator TEXT DEFAULT '',
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS performance_status (
    month TEXT PRIMARY KEY,
    status TEXT DEFAULT '草稿',
    published_at TEXT,
    published_by TEXT
);
CREATE TABLE IF NOT EXISTS performance_appeals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    month TEXT,
    person_id INTEGER,
    reason TEXT DEFAULT '',
    status TEXT DEFAULT '待处理',
    handler TEXT DEFAULT '',
    reply TEXT DEFAULT '',
    created_at TEXT,
    handled_at TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS training_credits (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    person_id INTEGER NOT NULL,
    year INTEGER NOT NULL,
    credit_type TEXT DEFAULT '',
    points REAL DEFAULT 0,
    note TEXT DEFAULT '',
    operator TEXT DEFAULT '',
    created_at TEXT,
    project_name TEXT DEFAULT '',
    obtained_date TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS credit_exempt_overrides (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    person_id INTEGER NOT NULL,
    year INTEGER NOT NULL,
    enabled INTEGER DEFAULT 0,
    reason TEXT DEFAULT '',
    operator TEXT DEFAULT '',
    created_at TEXT,
    updated_at TEXT,
    UNIQUE(person_id, year)
);
CREATE TABLE IF NOT EXISTS business_outings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    person_id INTEGER NOT NULL,
    kind TEXT DEFAULT '公务外出',
    outing_type TEXT DEFAULT '外出开会',
    start_date TEXT,
    end_date TEXT,
    detail TEXT DEFAULT '',
    status TEXT DEFAULT '有效',
    registered_by TEXT DEFAULT '',
    created_at TEXT,
    revoked_by TEXT DEFAULT '',
    revoked_at TEXT DEFAULT '',
    revoke_reason TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS fixed_shift_templates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT,
    target_type TEXT DEFAULT '人员',
    person_id INTEGER DEFAULT 0,
    group_name TEXT DEFAULT '',
    weekday INTEGER DEFAULT 0,
    half_day TEXT DEFAULT '全天',
    note TEXT DEFAULT '',
    active INTEGER DEFAULT 1,
    updated_by TEXT DEFAULT '',
    created_at TEXT,
    updated_at TEXT
);
CREATE TABLE IF NOT EXISTS surgery_bookings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    month TEXT,
    work_date TEXT,
    group_name TEXT,
    count INTEGER DEFAULT 0,
    note TEXT DEFAULT '',
    recorded_by TEXT DEFAULT '',
    updated_at TEXT,
    UNIQUE(month, work_date, group_name)
);
CREATE TABLE IF NOT EXISTS month_flow_state (
    month TEXT PRIMARY KEY,
    step INTEGER DEFAULT 1,
    availability_confirmed INTEGER DEFAULT 0,
    fixed_applied INTEGER DEFAULT 0,
    duty_generated INTEGER DEFAULT 0,
    availability_confirmed_by TEXT DEFAULT '',
    availability_confirmed_at TEXT DEFAULT '',
    fixed_by TEXT DEFAULT '',
    fixed_at TEXT DEFAULT '',
    duty_by TEXT DEFAULT '',
    duty_at TEXT DEFAULT '',
    updated_at TEXT
);
CREATE TABLE IF NOT EXISTS promotions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    person_id INTEGER NOT NULL,
    from_level TEXT,
    to_level TEXT,
    status TEXT DEFAULT '进行中',
    created_at TEXT,
    completed_at TEXT DEFAULT '',
    operator TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS promotion_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    promotion_id INTEGER NOT NULL,
    item_key TEXT,
    item_name TEXT,
    met INTEGER DEFAULT 0,
    auto INTEGER DEFAULT 0,
    note TEXT DEFAULT '',
    updated_by TEXT DEFAULT '',
    updated_at TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS support_missions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT,
    location TEXT,
    duration_months INTEGER,
    min_title TEXT,
    subsidy_per_month REAL DEFAULT 0,
    require_leader INTEGER DEFAULT 1,
    exclude_director INTEGER DEFAULT 1,
    exclude_supporting INTEGER DEFAULT 1,
    redundancy_line INTEGER DEFAULT 3,
    exclude_names TEXT DEFAULT '',
    selected_person_id INTEGER,
    status TEXT DEFAULT '执行中',
    created_by TEXT DEFAULT '',
    created_at TEXT,
    changes_summary TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS support_assignments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    mission_id INTEGER,
    person_id INTEGER,
    mission_name TEXT,
    location TEXT,
    start_date TEXT,
    end_date TEXT,
    subsidy_per_month REAL DEFAULT 0,
    status TEXT DEFAULT '执行中',
    created_by TEXT DEFAULT '',
    created_at TEXT,
    changes_summary TEXT DEFAULT '',
    task_id INTEGER DEFAULT 0,
    application_id INTEGER DEFAULT 0,
    source TEXT DEFAULT '',
    title TEXT DEFAULT '',
    specialty TEXT DEFAULT '',
    duration_months INTEGER DEFAULT 6,
    daily_allowance REAL DEFAULT 120,
    transport_allowance REAL DEFAULT 40,
    returned_at TEXT DEFAULT '',
    evaluation TEXT DEFAULT '',
    evaluation_comment TEXT DEFAULT '',
    evaluated_at TEXT DEFAULT '',
    archived INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS support_tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    source TEXT DEFAULT '',
    location TEXT DEFAULT '',
    specialty TEXT DEFAULT '',
    category TEXT DEFAULT '医生',
    min_title TEXT DEFAULT '主治医师及以上',
    duration_months INTEGER DEFAULT 6,
    headcount INTEGER DEFAULT 1,
    status TEXT DEFAULT '在招',
    description TEXT DEFAULT '',
    daily_allowance REAL DEFAULT 120,
    transport_allowance REAL DEFAULT 40,
    created_by TEXT DEFAULT '',
    created_at TEXT,
    updated_at TEXT
);
CREATE TABLE IF NOT EXISTS support_applications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id INTEGER NOT NULL,
    person_id INTEGER NOT NULL,
    channel TEXT DEFAULT '',
    apply_reason TEXT DEFAULT '',
    status TEXT DEFAULT '待护士长审批',
    eligibility_json TEXT DEFAULT '{}',
    reject_reason TEXT DEFAULT '',
    nurse_approver TEXT DEFAULT '',
    nurse_opinion TEXT DEFAULT '',
    nurse_at TEXT DEFAULT '',
    director_approver TEXT DEFAULT '',
    director_opinion TEXT DEFAULT '',
    director_at TEXT DEFAULT '',
    filed_by TEXT DEFAULT '',
    filed_at TEXT DEFAULT '',
    dispatched_by TEXT DEFAULT '',
    dispatched_at TEXT DEFAULT '',
    created_by TEXT DEFAULT '',
    created_at TEXT,
    updated_at TEXT
);
CREATE TABLE IF NOT EXISTS service_experience (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    person_id INTEGER NOT NULL,
    months REAL DEFAULT 0,
    start_date TEXT DEFAULT '',
    end_date TEXT DEFAULT '',
    source TEXT DEFAULT '',
    location TEXT DEFAULT '',
    evaluation TEXT DEFAULT '',
    note TEXT DEFAULT '',
    created_by TEXT DEFAULT '',
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS discipline_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    person_id INTEGER NOT NULL,
    record_date TEXT DEFAULT '',
    category TEXT DEFAULT '',
    description TEXT DEFAULT '',
    impact_until TEXT DEFAULT '',
    created_by TEXT DEFAULT '',
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS annual_assessments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    person_id INTEGER NOT NULL,
    year INTEGER NOT NULL,
    result TEXT DEFAULT '合格',
    note TEXT DEFAULT '',
    UNIQUE(person_id, year)
);
CREATE TABLE IF NOT EXISTS staff_dev_records (
    person_id INTEGER PRIMARY KEY,
    training_hours REAL DEFAULT 0,
    teaching_count INTEGER DEFAULT 0,
    operation_score REAL DEFAULT 0,
    updated_at TEXT
);
CREATE TABLE IF NOT EXISTS promotion_declarations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    person_id INTEGER NOT NULL,
    channel TEXT DEFAULT '',
    from_title TEXT DEFAULT '',
    to_title TEXT DEFAULT '',
    from_level TEXT DEFAULT '',
    to_level TEXT DEFAULT '',
    status TEXT DEFAULT '待提交',
    note TEXT DEFAULT '',
    precheck_json TEXT DEFAULT '{}',
    eval_avg REAL DEFAULT 0,
    eval_votes INTEGER DEFAULT 0,
    eval_total INTEGER DEFAULT 0,
    eval_passed INTEGER DEFAULT 0,
    eval_at TEXT DEFAULT '',
    recommendation TEXT DEFAULT '',
    recommend_by TEXT DEFAULT '',
    recommend_at TEXT DEFAULT '',
    reported_by TEXT DEFAULT '',
    reported_at TEXT DEFAULT '',
    result TEXT DEFAULT '',
    result_note TEXT DEFAULT '',
    result_by TEXT DEFAULT '',
    result_at TEXT DEFAULT '',
    created_by TEXT DEFAULT '',
    created_at TEXT,
    updated_at TEXT
);
CREATE TABLE IF NOT EXISTS promotion_overrides (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    declaration_id INTEGER NOT NULL,
    item_key TEXT DEFAULT '',
    met INTEGER DEFAULT 0,
    note TEXT DEFAULT '',
    operator TEXT DEFAULT '',
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS promotion_evaluations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    declaration_id INTEGER NOT NULL,
    voter_name TEXT DEFAULT '',
    score REAL DEFAULT 0,
    comment TEXT DEFAULT '',
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS attendance_punches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    person_id INTEGER NOT NULL,
    work_date TEXT NOT NULL,
    clock_in TEXT DEFAULT '',
    clock_out TEXT DEFAULT '',
    source TEXT DEFAULT '系统预置',
    remark TEXT DEFAULT '',
    created_by TEXT DEFAULT '',
    created_at TEXT,
    updated_at TEXT,
    UNIQUE(person_id, work_date)
);
CREATE TABLE IF NOT EXISTS attendance_daily (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    month TEXT NOT NULL,
    person_id INTEGER NOT NULL,
    work_date TEXT NOT NULL,
    shift TEXT DEFAULT '',
    group_name TEXT DEFAULT '',
    shift_start TEXT DEFAULT '',
    shift_end TEXT DEFAULT '',
    clock_in TEXT DEFAULT '',
    clock_out TEXT DEFAULT '',
    status TEXT DEFAULT '非排班不计',
    late_minutes INTEGER DEFAULT 0,
    early_minutes INTEGER DEFAULT 0,
    note TEXT DEFAULT '',
    updated_at TEXT,
    UNIQUE(person_id, work_date)
);
CREATE TABLE IF NOT EXISTS staffing_warnings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    group_name TEXT,
    remaining_count INTEGER,
    line INTEGER,
    message TEXT,
    status TEXT DEFAULT '待处理',
    created_at TEXT,
    handled_by TEXT DEFAULT '',
    handled_at TEXT DEFAULT '',
    note TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT,
    operator TEXT,
    module TEXT,
    action TEXT,
    target TEXT DEFAULT '',
    old_value TEXT DEFAULT '',
    new_value TEXT DEFAULT '',
    forced INTEGER DEFAULT 0,
    reason TEXT DEFAULT '',
    detail TEXT DEFAULT '',
    actor_person_id INTEGER DEFAULT 0,
    actor_account TEXT DEFAULT '',
    actor_name TEXT DEFAULT '',
    actor_role TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS bw_confirmations (
    period_key TEXT NOT NULL,
    person_id INTEGER NOT NULL,
    status TEXT DEFAULT '待确认',
    note TEXT DEFAULT '',
    updated_at TEXT,
    PRIMARY KEY(period_key, person_id)
);
CREATE TABLE IF NOT EXISTS bw_change_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    period_key TEXT NOT NULL,
    person_id INTEGER NOT NULL,
    work_date TEXT NOT NULL,
    current_shift TEXT DEFAULT '',
    requested_shift TEXT DEFAULT '',
    reason TEXT DEFAULT '',
    status TEXT DEFAULT '待审核',
    reviewer TEXT DEFAULT '',
    review_opinion TEXT DEFAULT '',
    reviewed_at TEXT DEFAULT '',
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS consult_registrations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    month TEXT NOT NULL,
    work_date TEXT NOT NULL,
    consult_time TEXT DEFAULT '',
    requesting_dept TEXT DEFAULT '',
    patient_name TEXT DEFAULT '',
    consult_type TEXT DEFAULT '普通会诊',
    doctor_id INTEGER NOT NULL,
    doctor_name TEXT DEFAULT '',
    shift_name TEXT DEFAULT '病房白班·一线',
    note TEXT DEFAULT '',
    operator TEXT DEFAULT '',
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS teaching_activities (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    weekday INTEGER DEFAULT 0,
    half_day TEXT DEFAULT '下午',
    time_label TEXT DEFAULT '',
    host_name TEXT DEFAULT '',
    participants TEXT DEFAULT '',
    hours REAL DEFAULT 1.0,
    note TEXT DEFAULT '',
    active INTEGER DEFAULT 1,
    updated_by TEXT DEFAULT '',
    created_at TEXT,
    updated_at TEXT
);
CREATE TABLE IF NOT EXISTS surgery_schedule_rows (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    work_date TEXT NOT NULL,
    group_name TEXT DEFAULT '',
    doctor_name TEXT DEFAULT '',
    slots INTEGER DEFAULT 0,
    note TEXT DEFAULT '',
    source_file TEXT DEFAULT '',
    uploaded_by TEXT DEFAULT '',
    uploaded_at TEXT,
    UNIQUE(work_date, group_name, doctor_name)
);
CREATE TABLE IF NOT EXISTS ss_fixed_clinics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    person_id INTEGER NOT NULL,
    weekday INTEGER NOT NULL,
    half_day TEXT DEFAULT '上午',
    active INTEGER DEFAULT 1,
    updated_by TEXT DEFAULT '',
    created_at TEXT,
    updated_at TEXT,
    UNIQUE(person_id, weekday, half_day)
);
CREATE TABLE IF NOT EXISTS ss_fixed_surgery (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    group_name TEXT NOT NULL,
    weekday INTEGER NOT NULL,
    active INTEGER DEFAULT 1,
    updated_by TEXT DEFAULT '',
    created_at TEXT,
    updated_at TEXT,
    UNIQUE(group_name, weekday)
);
CREATE TABLE IF NOT EXISTS ss_second_line (
    month TEXT NOT NULL,
    week_start TEXT NOT NULL,
    week_end TEXT NOT NULL,
    person_id INTEGER NOT NULL,
    operator TEXT DEFAULT '',
    updated_at TEXT,
    PRIMARY KEY(month, week_start)
);
CREATE TABLE IF NOT EXISTS ss_nurse_backup (
    month TEXT NOT NULL,
    week_start TEXT NOT NULL,
    week_end TEXT NOT NULL,
    person_id INTEGER NOT NULL,
    operator TEXT DEFAULT '',
    updated_at TEXT,
    PRIMARY KEY(month, week_start)
);
CREATE TABLE IF NOT EXISTS ss_nurse_backup_daily (
    month TEXT NOT NULL,
    work_date TEXT NOT NULL,
    slot_index INTEGER DEFAULT 0,
    person_id INTEGER NOT NULL,
    operator TEXT DEFAULT '',
    updated_at TEXT,
    PRIMARY KEY(month, work_date, slot_index)
);
CREATE TABLE IF NOT EXISTS ss_rows (
    month TEXT NOT NULL,
    person_id INTEGER NOT NULL,
    work_date TEXT NOT NULL,
    am_code TEXT DEFAULT '',
    pm_code TEXT DEFAULT '',
    night_code TEXT DEFAULT '',
    main_shift TEXT DEFAULT '休',
    group_name TEXT DEFAULT '',
    updated_by TEXT DEFAULT '',
    updated_at TEXT,
    PRIMARY KEY(month, person_id, work_date)
);
CREATE TABLE IF NOT EXISTS ss_forced_rules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    month TEXT NOT NULL,
    rule TEXT NOT NULL,
    person_id INTEGER DEFAULT 0,
    work_date TEXT DEFAULT '',
    reason TEXT DEFAULT '',
    operator TEXT DEFAULT '',
    created_at TEXT
);
"""


# ---------------------------------------------------------------------------
# 通用工具
# ---------------------------------------------------------------------------
def now_str():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def today():
    return date.today()


def today_str():
    return date.today().isoformat()


def current_month():
    return date.today().strftime("%Y-%m")


def next_month():
    return add_months(date.today(), 1).strftime("%Y-%m")


def add_months(d, n):
    y = d.year + (d.month - 1 + n) // 12
    m = (d.month - 1 + n) % 12 + 1
    day = min(d.day, calendar.monthrange(y, m)[1])
    return date(y, m, day)


def years_ago(n):
    t = date.today()
    try:
        return date(t.year - n, t.month, t.day)
    except ValueError:
        return date(t.year - n, t.month, 28)


def months_ago(n):
    return add_months(date.today(), -n)


def parse_date(s):
    if isinstance(s, date):
        return s
    return date.fromisoformat(str(s)[:10])


def month_days(month):
    y, m = [int(x) for x in month.split("-")]
    return calendar.monthrange(y, m)[1]


def month_dates(month):
    y, m = [int(x) for x in month.split("-")]
    n = calendar.monthrange(y, m)[1]
    return [date(y, m, d) for d in range(1, n + 1)]


def seniority_years(hire_date):
    try:
        h = parse_date(hire_date)
    except Exception:
        return 0
    t = date.today()
    y = t.year - h.year - ((t.month, t.day) < (h.month, h.day))
    return max(0, y)


def annual_leave_base(hire_date):
    """年假额度按工龄：<1 年 0 天；1–10 年 5 天；10–20 年 10 天；≥20 年 15 天。"""
    y = seniority_years(hire_date)
    if y < 1:
        return 0
    if y < 10:
        return 5
    if y < 20:
        return 10
    return 15


@contextmanager
def db():
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def rows_to_dicts(rows):
    return [dict(r) for r in rows]


# ---------------------------------------------------------------------------
# v0.59：服务端真实登录身份上下文（登录时由 app 写入；业务函数不得信任可伪造的角色字符串）
# ---------------------------------------------------------------------------
_ACTOR_CTX = contextvars.ContextVar("hrms_actor", default=None)
AUTHORIZED_PROXY_ROLES = ("科主任", "护士长")


def actor_role_for_person(person):
    if not person:
        return ""
    if int(person.get("is_approver") or 0) == 1:
        if person.get("name") == "陈志远":
            return "科主任"
        if person.get("name") == "吴雅芳":
            return "护士长"
        return "审核人"
    return person.get("category") or ""


def make_actor(person):
    if not person:
        return None
    return {
        "person_id": int(person["id"]),
        "account": person.get("account") or "",
        "name": person.get("name") or "",
        "role": actor_role_for_person(person),
        "category": person.get("category") or "",
        "is_approver": int(person.get("is_approver") or 0) == 1,
        "title": person.get("title") or "",
    }


def set_actor_by_person_id(person_id):
    """由服务端登录态调用：按人员 ID 从数据库加载可信身份写入当前上下文。"""
    try:
        p = get_person(int(person_id or 0))
    except Exception:
        p = None
    actor = make_actor(p) if p else None
    _ACTOR_CTX.set(actor)
    return actor


def set_actor_by_name(name):
    """测试/服务端辅助：按姓名加载可信身份（必须以数据库档案为准，不可任意伪造角色）。"""
    p = get_person_by_name(name)
    actor = make_actor(p) if p else None
    _ACTOR_CTX.set(actor)
    return actor


def get_current_actor():
    return _ACTOR_CTX.get()


def clear_actor():
    _ACTOR_CTX.set(None)


def actor_display(actor=None):
    a = actor if actor is not None else get_current_actor()
    if not a:
        return "系统"
    if a.get("role") in ("科主任", "护士长"):
        return a.get("role")
    return a.get("name") or a.get("role") or "系统"


def require_actor():
    a = get_current_actor()
    if not a or not a.get("person_id"):
        return None, {"ok": False, "msg": "未检测到有效登录身份，请先登录后再操作。"}
    return a, None


def authorize_submission(target_person_id, proxy_reason="", allow_proxy=True):
    """提交类业务（请假 / 外出 / 补卡 / 排班前登记）服务端身份校验：
    普通员工仅可为本人提交；科主任 / 护士长作为明确授权的负责人/代办角色可代办，但必须填写代办理由。"""
    actor, err = require_actor()
    if err:
        return None, None, err
    target = get_person(int(target_person_id or 0))
    if target is None:
        return actor, None, {"ok": False, "msg": "申请人不存在。"}
    if int(actor["person_id"]) == int(target["id"]):
        return actor, target, None
    if (not allow_proxy) or (not actor.get("is_approver")) or (actor.get("role") not in AUTHORIZED_PROXY_ROLES):
        return actor, target, {"ok": False, "msg": "普通员工只能为本人提交申请；代办仅限授权的负责人（科主任 / 护士长）并填写代办理由。"}
    pr = (proxy_reason or "").strip()
    if not pr:
        return actor, target, {"ok": False, "msg": "为他人代办必须填写代办理由。"}
    return actor, target, None


def add_log(operator, module, action, target="", old_value="", new_value="", forced=0, reason="", detail="", conn=None):
    actor = get_current_actor() or {}
    sql = ("INSERT INTO audit_logs (ts, operator, module, action, target, old_value, new_value, forced, reason, detail, "
           "actor_person_id, actor_account, actor_name, actor_role) "
           "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)")
    args = (now_str(), operator or actor.get("name") or "系统", module, action, target or "",
            str(old_value) if old_value is not None else "", str(new_value) if new_value is not None else "",
            1 if forced else 0, reason or "", detail or "",
            int(actor.get("person_id") or 0), actor.get("account") or "", actor.get("name") or "", actor.get("role") or "")
    if conn is not None:
        conn.execute(sql, args)
    else:
        with db() as c:
            c.execute(sql, args)


def get_logs(module="", operator="", forced="", keyword=""):
    sql = "SELECT * FROM audit_logs WHERE 1=1"
    args = []
    if module and module != "全部":
        sql += " AND module=?"
        args.append(module)
    if operator and operator != "全部":
        sql += " AND operator=?"
        args.append(operator)
    if forced == "仅强制":
        sql += " AND forced=1"
    elif forced == "非强制":
        sql += " AND forced=0"
    if keyword:
        kw = "%" + keyword.strip() + "%"
        sql += " AND (action LIKE ? OR target LIKE ? OR old_value LIKE ? OR new_value LIKE ? OR reason LIKE ? OR detail LIKE ?)"
        args.extend([kw] * 6)
    sql += " ORDER BY id DESC"
    with db() as conn:
        return rows_to_dicts(conn.execute(sql, args).fetchall())


def get_persons(status=None):
    sql = "SELECT * FROM persons"
    args = []
    if status is not None:
        sql += " WHERE status=?"
        args.append(status)
    sql += " ORDER BY id"
    with db() as conn:
        return rows_to_dicts(conn.execute(sql, args).fetchall())


def get_person(pid):
    with db() as conn:
        r = conn.execute("SELECT * FROM persons WHERE id=?", (pid,)).fetchone()
        return dict(r) if r else None


def get_person_by_name(name):
    with db() as conn:
        r = conn.execute("SELECT * FROM persons WHERE name=?", (name,)).fetchone()
        return dict(r) if r else None


# ---------------------------------------------------------------------------
# 初始化与种子数据
# ---------------------------------------------------------------------------
def _table_columns(conn, table):
    try:
        return [r[1] for r in conn.execute("PRAGMA table_info(%s)" % table).fetchall()]
    except Exception:
        return []


ACCOUNT_MAP = {
    "陈志远": "chen.zhiyuan", "王建国": "wang.jianguo", "郑凯文": "zheng.kaiwen", "刘慧敏": "liu.huimin",
    "宋佳音": "song.jiayin", "赵子豪": "zhao.zihao", "孙晓萌": "sun.xiaomeng", "吴雅芳": "wu.yafang",
    "郑丽华": "zheng.lihua", "李婷": "li.ting", "王芳": "wang.fang", "杨柳": "yang.liu",
    "徐丽丽": "xu.lili", "张倩": "zhang.qian", "刘思思": "liu.sisi", "陈静": "chen.jing",
    "赵雪": "zhao.xue", "马晓东": "ma.xiaodong", "高翔": "gao.xiang", "林小满": "lin.xiaoman",
}
APPROVER_NAMES = ("陈志远", "吴雅芳")
TITLE_DATE_MAP = {
    "陈志远": "2005-07-01", "王建国": "2012-12-01", "郑凯文": "2015-12-01", "刘慧敏": "2016-12-01",
    "宋佳音": "2019-12-01", "赵子豪": "2024-12-01", "孙晓萌": "2025-12-01", "吴雅芳": "2013-12-01",
    "郑丽华": "2019-12-01", "李婷": "2023-07-01", "王芳": "2022-12-01", "杨柳": "2023-12-01",
    "徐丽丽": "2026-05-01", "张倩": "2017-12-01", "刘思思": "2019-12-01", "陈静": "2022-12-01",
    "赵雪": "2023-12-01", "马晓东": "2021-12-01", "高翔": "2023-12-01", "林小满": "2024-12-01",
}


def _migrate_schema(conn):
    """兼容旧库：对既有表缺失的新列执行 ALTER TABLE 补列（幂等）。"""
    # v0.59：代申请（proxy）字段、补卡申请表、审计日志真实身份字段
    _proxy_cols = [("is_proxy", "INTEGER DEFAULT 0"), ("proxy_by_id", "INTEGER DEFAULT 0"),
                   ("proxy_by_name", "TEXT DEFAULT ''"), ("proxy_by_account", "TEXT DEFAULT ''"),
                   ("proxy_by_role", "TEXT DEFAULT ''"), ("proxy_reason", "TEXT DEFAULT ''"),
                   ("proxy_at", "TEXT DEFAULT ''")]
    for _tbl in ("leave_requests", "general_requests", "preplan_conditions"):
        _cols = _table_columns(conn, _tbl)
        if _cols:
            for col, ddl in _proxy_cols:
                if col not in _cols:
                    conn.execute("ALTER TABLE %s ADD COLUMN %s %s" % (_tbl, col, ddl))
    _cols = _table_columns(conn, "audit_logs")
    if _cols:
        for col, ddl in [("actor_person_id", "INTEGER DEFAULT 0"), ("actor_account", "TEXT DEFAULT ''"),
                         ("actor_name", "TEXT DEFAULT ''"), ("actor_role", "TEXT DEFAULT ''")]:
            if col not in _cols:
                conn.execute("ALTER TABLE audit_logs ADD COLUMN %s %s" % (col, ddl))
    cols = _table_columns(conn, "leave_requests")
    for col, ddl in [("notice_days", "INTEGER DEFAULT 0"), ("advance_ok", "INTEGER DEFAULT 1"),
                     ("required_role", "TEXT DEFAULT ''"), ("reviewer", "TEXT DEFAULT ''"),
                     ("review_opinion", "TEXT DEFAULT ''"), ("reviewed_at", "TEXT DEFAULT ''")]:
        if cols and col not in cols:
            conn.execute("ALTER TABLE leave_requests ADD COLUMN %s %s" % (col, ddl))
    cols = _table_columns(conn, "substitution_gaps")
    for col, ddl in [("scope", "TEXT DEFAULT '月度'"), ("period_key", "TEXT DEFAULT ''"), ("outing_id", "INTEGER DEFAULT 0")]:
        if cols and col not in cols:
            conn.execute("ALTER TABLE substitution_gaps ADD COLUMN %s %s" % (col, ddl))
    # v0.13：persons 全员账号与审核标记
    cols = _table_columns(conn, "persons")
    if cols:
        if "account" not in cols:
            conn.execute("ALTER TABLE persons ADD COLUMN account TEXT DEFAULT ''")
        if "is_approver" not in cols:
            conn.execute("ALTER TABLE persons ADD COLUMN is_approver INTEGER DEFAULT 0")
        for name, acc in ACCOUNT_MAP.items():
            conn.execute("UPDATE persons SET account=? WHERE name=? AND (account IS NULL OR account='')", (acc, name))
            if name in APPROVER_NAMES:
                conn.execute("UPDATE persons SET is_approver=1 WHERE name=?", (name,))
        # v0.24：取得现职称/资格日期
        if "title_date" not in cols:
            conn.execute("ALTER TABLE persons ADD COLUMN title_date TEXT DEFAULT ''")
        for name, td in TITLE_DATE_MAP.items():
            conn.execute("UPDATE persons SET title_date=? WHERE name=? AND (title_date IS NULL OR title_date='')", (td, name))
    # v0.29：training_credits 增加项目名称与获得日期
    cols = _table_columns(conn, "training_credits")
    if cols:
        if "project_name" not in cols:
            conn.execute("ALTER TABLE training_credits ADD COLUMN project_name TEXT DEFAULT ''")
        if "obtained_date" not in cols:
            conn.execute("ALTER TABLE training_credits ADD COLUMN obtained_date TEXT DEFAULT ''")
    # v0.46：旧版医生「一线 / 二线」班次迁移为新班种+层级（病房夜班·一线 / 病房夜班·二线）
    for _tbl in ("schedule_rows", "bw_rows"):
        try:
            if _table_columns(conn, _tbl):
                conn.execute("UPDATE %s SET shift='病房夜班·一线' WHERE shift='一线'" % _tbl)
                conn.execute("UPDATE %s SET shift='病房夜班·二线' WHERE shift='二线'" % _tbl)
        except Exception:
            pass
    # v0.58：考勤日表记录排班基准组别（替班跨组时显示替班人实际组别；已有库幂等加列）
    try:
        cols_ad = _table_columns(conn, "attendance_daily")
        if cols_ad and "group_name" not in cols_ad:
            conn.execute("ALTER TABLE attendance_daily ADD COLUMN group_name TEXT DEFAULT ''")
    except Exception:
        pass
    # v0.50：绩效指标人工调整标记列（已有库幂等加列；新表由 SCHEMA_SQL 创建）
    try:
        cols_pf = _table_columns(conn, "performance_records")
        if cols_pf:
            if "metric_adjusted" not in cols_pf:
                conn.execute("ALTER TABLE performance_records ADD COLUMN metric_adjusted INTEGER DEFAULT 0")
            if "metric_adjust_reason" not in cols_pf:
                conn.execute("ALTER TABLE performance_records ADD COLUMN metric_adjust_reason TEXT DEFAULT ''")
    except Exception:
        pass
    # v0.49：智能排班初始设置与陈静育儿假预置（已有库补齐一次；全新库由 seed_database 写入）
    try:
        if _table_columns(conn, "ss_fixed_clinics") is not None and _table_columns(conn, "persons"):
            _np = conn.execute("SELECT COUNT(*) FROM persons").fetchone()[0]
            if int(_np or 0) > 0:
                _now49 = now_str()
                _seed_ss_initial(conn, _now49)
                _seed_chenjing_parental_leave(conn, _now49)
    except Exception:
        pass
    # v0.48：医师/医助派遣支援申请由科主任直接审核（不经过护士长）：历史待护士长审批的医师/医助申请迁移到待科主任审批
    try:
        if _table_columns(conn, "support_applications") and _table_columns(conn, "persons"):
            conn.execute(
                "UPDATE support_applications SET status='待科主任审批' "
                "WHERE status='待护士长审批' AND person_id IN (SELECT id FROM persons WHERE category!='护士')")
    except Exception:
        pass
    # v0.48：周末手术日固定班模板（医疗二组周六、医疗一组周日；已有库幂等补种一次）
    try:
        if _table_columns(conn, "fixed_shift_templates") is not None and _table_columns(conn, "rule_config") is not None:
            done = conn.execute("SELECT cfg_value FROM rule_config WHERE cfg_key='_v048_weekend_templates'").fetchone()
            if done is None:
                _now_ft = now_str()
                _cnt_ft = conn.execute("SELECT COUNT(*) FROM fixed_shift_templates").fetchone()[0]
                if int(_cnt_ft or 0) > 0:
                    # 已有库：幂等补种周末手术日模板；全新库由 seed_database 一次性写入 11 条，避免重复
                    for _grp, _wd in (("医疗二组", 5), ("医疗一组", 6)):
                        exists = conn.execute(
                            "SELECT id FROM fixed_shift_templates WHERE kind='手术日' AND target_type='医疗组' AND group_name=? AND weekday=? AND active=1",
                            (_grp, _wd)).fetchone()
                        if exists is None:
                            conn.execute(
                                "INSERT INTO fixed_shift_templates (kind, target_type, person_id, group_name, weekday, half_day, note, active, updated_by, created_at, updated_at) "
                                "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                                ("手术日", "医疗组", 0, _grp, _wd, "全天", "系统预置（周末手术日）", 1, "系统初始化", _now_ft, _now_ft))
                conn.execute("INSERT OR REPLACE INTO rule_config (cfg_key, cfg_value, updated_at) VALUES (?,?,?)",
                             ("_v048_weekend_templates", "1", _now_ft))
    except Exception:
        pass
    # v0.44：固定班层教学活动默认模板（一次设定长期生效；已有数据不重复写入）
    try:
        cols_t = _table_columns(conn, "teaching_activities")
        if cols_t is not None:
            _nt = conn.execute("SELECT COUNT(*) FROM teaching_activities").fetchone()[0]
            if int(_nt or 0) == 0:
                _now = now_str()
                conn.executemany(
                    "INSERT INTO teaching_activities (name, weekday, half_day, time_label, host_name, participants, hours, note, active, updated_by, created_at, updated_at) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    [("教学查房", 2, "下午", "16:00", "陈志远", "全体住院医", 1.0, "陈志远主持，全体住院医参加", 1, "系统初始化", _now, _now),
                     ("小讲课", 4, "上午", "晨会 15 分钟", "轮流主讲", "轮流主讲", 0.5, "每周五晨会 15 分钟，轮流主讲", 1, "系统初始化", _now, _now)])
    except Exception:
        pass
    # v0.42：双周排班分管提交字段（医生/医助由副主任医师提交；护理由 N3 提交）
    cols = _table_columns(conn, "bw_periods")
    if cols:
        for col, ddl in [("doc_submitted_by", "TEXT DEFAULT ''"), ("doc_submitted_at", "TEXT DEFAULT ''"),
                         ("nurse_submitted_by", "TEXT DEFAULT ''"), ("nurse_submitted_at", "TEXT DEFAULT ''")]:
            if col not in cols:
                conn.execute("ALTER TABLE bw_periods ADD COLUMN %s %s" % (col, ddl))
    # v0.55：3 名医助转岗为「手术跟台」团队（马晓东→医师·全科、高翔→护士·护理一组、林小满→护士·护理二组）；
    # 同时兼容 v0.54 旧「手术跟班」编组，迁移回各自医生组/护理组（医生排到医生里面、护士排到护士里面）
    try:
        if _table_columns(conn, "persons"):
            _sf_rows = [
                ("马晓东", "医生", "住院医师", "", "全科", "", "原医助组长转岗医师；手术跟台团队（1 医师 + 2 护士），出门诊日不排跟台"),
                ("高翔", "护士", "护士", "N1", "护理一组", "", "原医助转岗护士；手术跟台团队（1 医师 + 2 护士）"),
                ("林小满", "护士", "护士", "N1", "护理二组", "", "原医助转岗护士；手术跟台团队（1 医师 + 2 护士）"),
            ]
            for _nm, _cat, _ttl, _lv, _grp, _fol, _note in _sf_rows:
                conn.execute(
                    "UPDATE persons SET category=?, title=?, nurse_level=?, group_name=?, follow_target=?, note=? "
                    "WHERE name=? AND (category='医助' OR group_name='手术跟班')",
                    (_cat, _ttl, _lv, _grp, _fol, _note, _nm))
    except Exception:
        pass
    # v0.24：support_assignments 扩列（支援任务/双通道/补助/期满鉴定归档）
    cols = _table_columns(conn, "support_assignments")
    if cols:
        for col, ddl in [("task_id", "INTEGER DEFAULT 0"), ("application_id", "INTEGER DEFAULT 0"),
                         ("source", "TEXT DEFAULT ''"), ("title", "TEXT DEFAULT ''"), ("specialty", "TEXT DEFAULT ''"),
                         ("duration_months", "INTEGER DEFAULT 6"), ("daily_allowance", "REAL DEFAULT 120"),
                         ("transport_allowance", "REAL DEFAULT 40"), ("returned_at", "TEXT DEFAULT ''"),
                         ("evaluation", "TEXT DEFAULT ''"), ("evaluation_comment", "TEXT DEFAULT ''"),
                         ("evaluated_at", "TEXT DEFAULT ''"), ("archived", "INTEGER DEFAULT 0")]:
            if col not in cols:
                conn.execute("ALTER TABLE support_assignments ADD COLUMN %s %s" % (col, ddl))


def init_db(log_seed=True):
    with db() as conn:
        conn.executescript(SCHEMA_SQL)
        _migrate_schema(conn)
    with db() as conn:
        n = conn.execute("SELECT COUNT(*) FROM persons").fetchone()[0]
    if n == 0:
        seed_database(log_seed=log_seed)


def reset_demo_data():
    """彻底重建演示数据库，并只写入一条「重置演示数据」日志。"""
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    init_db(log_seed=False)
    add_log("系统", "系统", "重置演示数据", target="演示数据库", old_value="全部业务数据",
            new_value="初始预置状态", detail="清空全部数据表并重新写入 20 人预置档案、本月与上一自然月已发布排班、上一自然月已公示绩效演示数据（含 1 条人工调整与 1 条已处理申诉示例）、当月考勤打卡数据集（含徐丽丽合规 N 班演示与 3 条预埋异常：赵子豪迟到 26 分、王芳迟到 19 分、徐丽丽漏打卡）、派遣支援任务与王建国在援记录（4/6 个月）、郑丽华历史基层服务 9 个月、郑凯文纪律记录、全员年度考核与发展记录、晋升申报演示数据（郑丽华 9/12、李婷 22/25）、李婷学分与晋升待办、预置 2 月可用性（李婷 10–12 日已批准年假、陈志远 20 日外出开会、陈静 1–10 日已批准育儿假、王建国支援中）、固定班模板 9 条、v0.49 智能排班初始固定班（门诊 5 条 / 手术日 5 条）等")


def _seed_ss_initial(conn, now):
    """v0.49 智能排班初始固定班设置（门诊半天 / 手术日按组）。表非空时不重复写入。"""
    try:
        c_n = conn.execute("SELECT COUNT(*) FROM ss_fixed_clinics").fetchone()[0]
        if int(c_n or 0) == 0:
            name_to_id = {r["name"]: r["id"] for r in conn.execute("SELECT id, name FROM persons").fetchall()}
            rows = [("陈志远", 0, "上午"), ("陈志远", 2, "上午"), ("郑凯文", 2, "下午"),
                    ("刘慧敏", 1, "下午"), ("宋佳音", 3, "下午")]
            for nm, wd, hd in rows:
                pid = name_to_id.get(nm)
                if pid:
                    conn.execute("INSERT OR IGNORE INTO ss_fixed_clinics (person_id, weekday, half_day, active, updated_by, created_at, updated_at) VALUES (?,?,?,?,?,?,?)",
                                 (pid, wd, hd, 1, "系统初始化", now, now))
        s_n = conn.execute("SELECT COUNT(*) FROM ss_fixed_surgery").fetchone()[0]
        if int(s_n or 0) == 0:
            for grp, wd in (("医疗一组", 0), ("医疗一组", 2), ("医疗一组", 4), ("医疗二组", 1), ("医疗二组", 3)):
                conn.execute("INSERT OR IGNORE INTO ss_fixed_surgery (group_name, weekday, active, updated_by, created_at, updated_at) VALUES (?,?,?,?,?,?)",
                             (grp, wd, 1, "系统初始化", now, now))
    except Exception:
        pass


def _seed_chenjing_parental_leave(conn, now):
    """v0.49 预置：陈静育儿假中（2027-02-01 ~ 2027-02-10 已批准 10 天）。已有则不重复。"""
    try:
        row = conn.execute("SELECT id FROM persons WHERE name='陈静'").fetchone()
        if row is None:
            return
        pid_cj = row["id"]
        ex = conn.execute("SELECT id FROM leave_requests WHERE person_id=? AND leave_type='育儿假' AND status='已批准'",
                          (pid_cj,)).fetchone()
        if ex is not None:
            return
        conn.execute(
            "INSERT INTO leave_requests (person_id, leave_type, start_date, end_date, days, reason, status, basis_month, created_at, operator, "
            "first_reviewer, first_opinion, first_time, second_reviewer, second_opinion, second_time, notice_days, advance_ok, required_role, reviewer, review_opinion, reviewed_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (pid_cj, "育儿假", "2027-02-01", "2027-02-10", 10, "育儿假（预置演示：已批准）", "已批准", "2027-02", now, "系统初始化",
             "", "", "", "", "", "", 30, 1, "护士长", "吴雅芳", "系统初始化预置：已批准育儿假", now))
    except Exception:
        pass


def seed_database(log_seed=True):
    import rules as rules_mod
    import scheduler as sch

    now = now_str()
    cm = current_month()
    pm = add_months(date(int(cm[:4]), int(cm[5:7]), 1), -1).strftime("%Y-%m")
    with db() as conn:
        # ---------------- 20 名预置人员 ----------------
        persons = [
            # name, category, title, nurse_level, group, follow, hire, status, note, is_director, is_leader, needs_backup, can_solo
            ("陈志远", "医生", "主任医师", "", "全科", "", years_ago(21), "在岗", "科主任；周一、周三固定门诊", 1, 0, 0, 0),
            ("王建国", "医生", "副主任医师", "", "医疗一组", "", years_ago(18), "支援中", "医疗一组组长；对口支援某县人民医院普外科（6 个月），支援期间退出排班", 0, 1, 0, 0),
            ("郑凯文", "医生", "副主任医师", "", "医疗一组", "", years_ago(15), "在岗", "医疗一组（王建国支援期间任一组代理负责人）", 0, 0, 0, 0),
            ("刘慧敏", "医生", "主治医师", "", "医疗二组", "", years_ago(13), "在岗", "医疗二组组长", 0, 1, 0, 0),
            ("宋佳音", "医生", "主治医师", "", "医疗二组", "", years_ago(10), "在岗", "医疗二组", 0, 0, 0, 0),
            ("赵子豪", "医生", "住院医师", "", "医疗一组", "", years_ago(3), "在岗", "住院医师（3 年），可单独值夜班一线", 0, 0, 0, 1),
            ("孙晓萌", "医生", "住院医师", "", "医疗二组", "", years_ago(2), "在岗", "住院医师（2 年），不单独值病房夜班/急诊夜班一线，须有二线听班", 0, 0, 1, 0),
            ("吴雅芳", "护士", "主管护师", "N4", "机动", "", years_ago(17), "在岗", "护士长，不固定分组，机动排班", 0, 0, 0, 0),
            ("郑丽华", "护士", "护师", "N3", "护理一组", "", years_ago(14), "在岗", "护理一组组长", 0, 0, 0, 0),
            ("李婷", "护士", "护师", "N2", "护理一组", "", years_ago(8), "在岗", "护理一组；晋升 N3 条件核对中（继续教育学分差 3 分）", 0, 0, 0, 0),
            ("王芳", "护士", "护士", "N1", "护理一组", "", years_ago(4), "在岗", "护理一组", 0, 0, 0, 0),
            ("杨柳", "护士", "护士", "N1", "护理一组", "", years_ago(3), "在岗", "护理一组", 0, 0, 0, 0),
            ("徐丽丽", "护士", "护士", "N0", "护理一组", "", months_ago(6), "在岗", "护理一组；新入职，不能单独夜班", 0, 0, 0, 0),
            ("张倩", "护士", "护师", "N2", "护理二组", "", years_ago(9), "在岗", "护理二组组长", 0, 0, 0, 0),
            ("刘思思", "护士", "护师", "N2", "护理二组", "", years_ago(7), "在岗", "护理二组", 0, 0, 0, 0),
            ("陈静", "护士", "护士", "N1", "护理二组", "", years_ago(4), "在岗", "护理二组", 0, 0, 0, 0),
            ("赵雪", "护士", "护士", "N1", "护理二组", "", years_ago(3), "在岗", "护理二组", 0, 0, 0, 0),
            # v0.55：原 3 名医助转岗为「手术跟台」团队（1 医师 + 2 护士）：医生排到医生组、护士排到护理组
            ("马晓东", "医生", "住院医师", "", "全科", "", years_ago(5), "在岗", "原医助组长转岗医师；手术跟台团队（1 医师 + 2 护士），出门诊日不排跟台", 0, 0, 0, 0),
            ("高翔", "护士", "护士", "N1", "护理一组", "", years_ago(3), "在岗", "原医助转岗护士；手术跟台团队（1 医师 + 2 护士）", 0, 0, 0, 0),
            ("林小满", "护士", "护士", "N1", "护理二组", "", years_ago(2), "在岗", "原医助转岗护士；手术跟台团队（1 医师 + 2 护士）", 0, 0, 0, 0),
        ]
        for p in persons:
            conn.execute(
                "INSERT INTO persons (name, category, title, nurse_level, group_name, follow_target, hire_date, status, note, "
                "is_director, is_leader, needs_backup, can_solo_night, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (p[0], p[1], p[2], p[3], p[4], p[5], p[6].isoformat() if isinstance(p[6], date) else p[6], p[7], p[8],
                 p[9], p[10], p[11], p[12], now))
        # 全员账号（全小写拼音.名）与审核人标记：仅陈志远（科主任）、吴雅芳（护士长）为审核人
        for name, acc in ACCOUNT_MAP.items():
            conn.execute("UPDATE persons SET account=?, is_approver=? WHERE name=?",
                         (acc, 1 if name in APPROVER_NAMES else 0, name))
        for nm, td in TITLE_DATE_MAP.items():
            conn.execute("UPDATE persons SET title_date=? WHERE name=?", (td, nm))

        # ---------------- 规则默认参数 ----------------
        for k, v in rules_mod.DEFAULT_RULES.items():
            conn.execute("INSERT OR REPLACE INTO rule_config (cfg_key, cfg_value, updated_at) VALUES (?,?,?)",
                         (k, rules_mod.config_to_str(v), now))

        # ---------------- 派遣支援（v0.24）：支援任务、在援记录、历史基层服务、纪律记录、年度考核、发展记录 ----------------
        t1_title = "对口支援某县人民医院普外科（已派出）"
        t2_title = "对口支援某县人民医院（卫健委指令性任务）"
        cur = conn.execute(
            "INSERT INTO support_tasks (title, source, location, specialty, category, min_title, duration_months, headcount, status, description, "
            "daily_allowance, transport_allowance, created_by, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (t1_title, "卫健委指令性帮扶任务", "某县人民医院", "普外科", "医生", "副主任医师及以上", 6, 1, "执行中",
             "已派出王建国（副主任医师），期限 6 个月（已派出 4 个月）", 120, 40, "系统初始化", now, now))
        task1_id = cur.lastrowid
        cur = conn.execute(
            "INSERT INTO support_tasks (title, source, location, specialty, category, min_title, duration_months, headcount, status, description, "
            "daily_allowance, transport_allowance, created_by, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (t2_title, "卫健委指令性帮扶任务", "某县人民医院", "普外科", "医生", "主治医师及以上", 6, 1, "在招",
             "要求主治医师及以上，期限 6 个月，名额 1 人", 120, 40, "系统初始化", now, now))
        task2_id = cur.lastrowid
        a_start = add_months(date.today(), -4)
        a_end = add_months(a_start, 6)
        conn.execute(
            "INSERT INTO support_assignments (task_id, mission_id, application_id, person_id, mission_name, location, start_date, end_date, "
            "subsidy_per_month, status, source, title, specialty, duration_months, daily_allowance, transport_allowance, created_by, created_at, changes_summary) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (task1_id, 0, 0, 2, t1_title, "某县人民医院", a_start.isoformat(), a_end.isoformat(), 4800, "执行中",
             "卫健委指令性帮扶任务", "副主任医师", "普外科", 6, 120, 40, "系统初始化", now,
             "预置：王建国对口支援 6 个月（已派出 4 个月），支援期间退出排班池"))
        # 历史基层服务（郑丽华 9 个月）与纪律记录（郑凯文 门诊投诉，影响期至 2027-02-15）
        conn.execute(
            "INSERT INTO service_experience (person_id, months, start_date, end_date, source, location, evaluation, note, created_by, created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?)",
            (9, 9, "2023-03-01", "2023-11-30", "医联体协议任务", "某县人民医院", "合格",
             "历史基层服务累计 9 个月（计入基层服务时长）", "系统初始化", now))
        conn.execute(
            "INSERT INTO discipline_records (person_id, record_date, category, description, impact_until, created_by, created_at) "
            "VALUES (?,?,?,?,?,?,?)",
            (3, "2026-08-15", "投诉", "门诊沟通态度投诉（核实成立）", "2027-02-15", "系统初始化", now))
        person_id_by_name = {r["name"]: r["id"] for r in conn.execute("SELECT id, name FROM persons").fetchall()}
        # 全员 20 人 × 2023/2024/2025 年度考核（郑丽华 2025、李婷 2025、王建国 2024 为优秀，其余合格）
        for nm, pid in person_id_by_name.items():
            for y in (2023, 2024, 2025):
                res = "合格"
                if (nm == "郑丽华" and y == 2025) or (nm == "李婷" and y == 2025) or (nm == "王建国" and y == 2024):
                    res = "优秀"
                conn.execute("INSERT OR REPLACE INTO annual_assessments (person_id, year, result, note) VALUES (?,?,?,?)",
                             (pid, y, res, "年度考核"))
        # 发展记录：培训学时、带教人数、操作考核成绩
        devs = {
            "吴雅芳": (95, 4, 95), "郑丽华": (80, 3, 95), "李婷": (60, 2, 92), "王芳": (48, 1, 88),
            "杨柳": (46, 1, 87), "徐丽丽": (22, 0, 85), "张倩": (75, 2, 91), "刘思思": (70, 2, 90),
            "陈静": (45, 1, 86), "赵雪": (44, 1, 87), "陈志远": (90, 5, 96), "王建国": (85, 4, 94),
            "郑凯文": (78, 3, 92), "刘慧敏": (72, 2, 90), "宋佳音": (65, 2, 89), "赵子豪": (40, 1, 86),
            "孙晓萌": (35, 1, 86), "马晓东": (30, 0, 85), "高翔": (28, 0, 85), "林小满": (26, 0, 85),
        }
        for nm, (h, tc, op_sc) in devs.items():
            conn.execute("INSERT OR REPLACE INTO staff_dev_records (person_id, training_hours, teaching_count, operation_score, updated_at) VALUES (?,?,?,?,?)",
                         (person_id_by_name[nm], h, tc, op_sc, now))
        # 历史年度继教学分：全员 20 人在 year-2、year-1 各 1 条 26 分（去重判断，重复种子不叠加）
        year_now = date.today().year
        for nm, pid in person_id_by_name.items():
            for hy in (year_now - 2, year_now - 1):
                exists = conn.execute(
                    "SELECT 1 FROM training_credits WHERE person_id=? AND year=? AND credit_type=? AND note=?",
                    (pid, hy, "线上继教课程", "依据：历史年度继续教育学分（系统预置）")).fetchone()
                if exists is None:
                    conn.execute(
                        "INSERT INTO training_credits (person_id, year, credit_type, points, note, operator, created_at, project_name, obtained_date) VALUES (?,?,?,?,?,?,?,?,?)",
                        (pid, hy, "线上继教课程", 26.0, "依据：历史年度继续教育学分（系统预置）", "系统初始化", now,
                         "历史年度继续教育汇总（省级继教平台）", "%d-06-30" % hy))
        # 晋升申报种子：郑丽华 职称晋升（基层 9/12）、李婷 院内能级晋升 N2→N3（学分 22/25）
        conn.execute(
            "INSERT INTO promotion_declarations (person_id, channel, from_title, to_title, from_level, to_level, status, note, precheck_json, created_by, created_at, updated_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (9, "职称晋升", "护师", "副主任护师", "N3", "N3", "预审未通过",
             "基层服务已积累 9 个月 / 需 12 个月，正在申报副主任护师", "{}", "郑丽华", now, now))
        conn.execute(
            "INSERT INTO promotion_declarations (person_id, channel, from_title, to_title, from_level, to_level, status, note, precheck_json, created_by, created_at, updated_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (10, "院内能级晋升", "护师", "护师", "N2", "N3", "预审未通过",
             "今年继教学分 22/25，拟申报 N3 能级晋升", "{}", "李婷", now, now))
        # 预置的医疗一组人力不足提示（已确认，不干扰流程 4 的医疗二组预警）
        conn.execute(
            "INSERT INTO staffing_warnings (group_name, remaining_count, line, message, status, created_at, handled_by, handled_at, note) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            ("医疗一组", 2, 3,
             "医疗一组人力不足预警（仅剩 2 人，无替班冗余）：王建国执行对口支援任务期间，在岗可值班医生仅郑凯文、赵子豪 2 人，已向医务处备案。",
             "已确认", now, "系统初始化", now, "预置事实：已确认知悉"))

        # ---------------- 本月考勤：v0.28 由 with 块结束后的 attendance.seed_month_punches(cm) 生成打卡与 3 条异常 ----------------

        # ---------------- 继教学分台账（v0.29：20 人当年台账；李婷 22 差 3 标红；王建国 0 分由支援视同） ----------------
        yr = date.today().year
        credits = [
            # (pid, year, credit_type, points, note(依据说明), project_name, obtained_date)
            (10, yr, "线上继教课程", 8, "依据：国家级继教平台线上课程 4 门", "护理继续教育线上课程（国家级平台）", "%d-03-15" % yr),
            (10, yr, "院内专题讲座", 6, "依据：普外科护理新进展系列讲座 3 次", "普外科护理新进展系列讲座", "%d-05-20" % yr),
            (10, yr, "学术会议", 5, "依据：市级护理学术年会", "市级护理学术年会", "%d-06-12" % yr),
            (10, yr, "自学与考核", 3, "依据：护理部季度理论考核优秀", "护理部季度理论考核", "%d-09-28" % yr),
            (8, yr, "省级继续教育项目", 30, "依据：护士长管理能力提升培训班", "护士长管理能力提升培训班", "%d-04-18" % yr),
            (9, yr, "省级继续教育项目", 26, "依据：护理质量与安全管理培训", "护理质量与安全管理培训", "%d-04-22" % yr),
            (9, yr, "其他", 6.0, "依据：2023 年医联体协议任务基层服务经历学分认定（历史支援）", "对口支援某县人民医院历史学分认定（医联体协议任务）", "%d-03-15" % yr),
            (14, yr, "市级继教项目", 26, "依据：专科护理能力提升班", "专科护理能力提升班", "%d-04-10" % yr),
            (15, yr, "院内培训", 28, "依据：护理部年度继续教育培训", "护理部年度继续教育培训", "%d-05-08" % yr),
            (11, yr, "院内培训", 25, "依据：病区护理业务学习", "病区护理业务学习", "%d-06-05" % yr),
            (12, yr, "院内培训", 27, "依据：护理安全与文书规范培训", "护理安全与文书规范培训", "%d-06-20" % yr),
            (13, yr, "岗前培训/院内培训", 25, "依据：新入职护士规范化培训及院内继教", "新入职护士规范化培训及院内继教", "%d-07-15" % yr),
            (16, yr, "院内培训", 26, "依据：普外科围手术期护理培训", "普外科围手术期护理培训", "%d-07-22" % yr),
            (17, yr, "院内培训", 25, "依据：护理操作技能培训", "护理操作技能培训", "%d-08-12" % yr),
            (1, yr, "省级继续教育项目", 32, "依据：普外科新技术进展研修班（省级）", "普外科新技术进展研修班", "%d-02-20" % yr),
            (3, yr, "省级继续教育项目", 28, "依据：省级普外科微创技术继续教育项目", "普外科微创技术继续教育项目", "%d-03-10" % yr),
            (4, yr, "省级继续教育项目", 30, "依据：省级普外科质控与围手术期管理培训", "普外科质控与围手术期管理培训", "%d-04-08" % yr),
            (5, yr, "市级继教项目", 27, "依据：市级普外科急危重症救治培训班", "普外科急危重症救治培训班", "%d-05-15" % yr),
            (6, yr, "线上继教课程", 26, "依据：国家级继教平台住院医师规范化培训课程", "住院医师规范化培训线上课程", "%d-06-18" % yr),
            (7, yr, "线上继教课程", 25, "依据：国家级继教平台住院医师通识课程", "住院医师通识课程（线上）", "%d-07-06" % yr),
            (18, yr, "院内培训", 28, "依据：手术室跟台与院感防控院内培训", "手术室跟台与院感防控院内培训", "%d-04-25" % yr),
            (19, yr, "院内培训", 26, "依据：普外科医助跟诊规范院内培训", "普外科医助跟诊规范院内培训", "%d-05-12" % yr),
            (20, yr, "院内培训", 25, "依据：医助岗位基础能力院内培训", "医助岗位基础能力院内培训", "%d-06-09" % yr),
        ]
        for pid, y, ctype, pts, note, pname, odate in credits:
            conn.execute(
                "INSERT INTO training_credits (person_id, year, credit_type, points, note, operator, created_at, project_name, obtained_date) VALUES (?,?,?,?,?,?,?,?,?)",
                (pid, y, ctype, pts, note, "系统初始化", now, pname, odate))

        # ---------------- 晋升待办：李婷 N2→N3 ----------------
        cur = conn.execute(
            "INSERT INTO promotions (person_id, from_level, to_level, status, created_at, completed_at, operator) VALUES (?,?,?,?,?,?,?)",
            (10, "N2", "N3", "进行中", now, "", "系统初始化"))
        promo_id = cur.lastrowid
        items = [
            ("tenure", "任职年限", 1, 0, "任 N2 满 3 年（已满足）"),
            ("credits", "继教学分", 0, 1, "年度要求 25 分，已获 22 分（差 3 分）"),
            ("training_hours", "专科培训学时", 1, 0, "已完成专科护理培训 60 学时"),
            ("teaching", "带教记录", 1, 0, "带教 N1 护士 2 名（2024–2026）"),
        ]
        for key, name, met, auto, note in items:
            conn.execute(
                "INSERT INTO promotion_items (promotion_id, item_key, item_name, met, auto, note, updated_by, updated_at) VALUES (?,?,?,?,?,?,?,?)",
                (promo_id, key, name, met, auto, note, "系统初始化", now))

        # ---------------- v0.30 两层排班：演示月（下下自然月，当前 2027-02）可用性预置 ----------------
        demo_m = add_months(date.today(), 2).strftime("%Y-%m")
        d_start = "%s-10" % demo_m
        d_end = "%s-12" % demo_m
        conn.execute(
            "INSERT INTO leave_requests (person_id, leave_type, start_date, end_date, days, reason, status, basis_month, created_at, operator, "
            "first_reviewer, first_opinion, first_time, second_reviewer, second_opinion, second_time, notice_days, advance_ok, required_role, reviewer, review_opinion, reviewed_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (10, "年假", d_start, d_end, 3, "年假（预置演示：已批准）", "已批准", demo_m, now, "系统初始化",
             "", "", "", "", "", "", 30, 1, "护士长", "吴雅芳", "系统初始化预置：已批准年假", now))
        conn.execute(
            "INSERT INTO business_outings (person_id, kind, outing_type, start_date, end_date, detail, status, registered_by, created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            (1, "公务外出", "外出开会", "%s-20" % demo_m, "%s-20" % demo_m, "外出开会（学术会议，预置演示）", "有效", "系统初始化", now))
        _seed_ss_initial(conn, now)
        _seed_chenjing_parental_leave(conn, now)
        ft_rows = [
            ("门诊班", "人员", 1, "", 0, "上午"),
            ("门诊班", "人员", 1, "", 2, "上午"),
            ("门诊班", "人员", 3, "", 2, "下午"),
            ("门诊班", "人员", 4, "", 1, "下午"),
            ("手术日", "医疗组", 0, "医疗一组", 0, "全天"),
            ("手术日", "医疗组", 0, "医疗一组", 2, "全天"),
            ("手术日", "医疗组", 0, "医疗一组", 4, "全天"),
            ("手术日", "医疗组", 0, "医疗二组", 1, "全天"),
            ("手术日", "医疗组", 0, "医疗二组", 3, "全天"),
            ("手术日", "医疗组", 0, "医疗二组", 5, "全天"),
            ("手术日", "医疗组", 0, "医疗一组", 6, "全天"),
        ]
        for kind, ttype, pid, gname, wd, hd in ft_rows:
            conn.execute(
                "INSERT INTO fixed_shift_templates (kind, target_type, person_id, group_name, weekday, half_day, note, active, updated_by, created_at, updated_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (kind, ttype, pid, gname, wd, hd, "系统预置", 1, "系统初始化", now, now))

        # ---------------- 本月与上一自然月已发布排班（干净基线，无预设违规） ----------------
        all_persons = rows_to_dicts(conn.execute("SELECT * FROM persons ORDER BY id").fetchall())
        base_rows = sch.generate_baseline(cm, all_persons)
        try:
            import attendance as att_mod
            att_mod.prepare_demo_night_shift(cm, base_rows, all_persons)
        except Exception:
            pass
        conn.execute(
            "INSERT INTO schedules_months (month, status, created_at, created_by, published_at, published_by) VALUES (?,?,?,?,?,?)",
            (cm, "published", now, "系统初始化", now, "系统初始化"))
        for r in base_rows:
            conn.execute("INSERT INTO schedule_rows (month, person_id, work_date, shift, group_name) VALUES (?,?,?,?,?)",
                         (cm, r["person_id"], r["work_date"], r["shift"], r["group_name"]))
        for pid in sorted(set(r["person_id"] for r in base_rows)):
            conn.execute("INSERT INTO schedule_confirmations (month, person_id, status, note, updated_at) VALUES (?,?,?,?,?)",
                         (cm, pid, "已确认", "初始化自动确认", now))

        # ---------------- 上一自然月已发布排班（干净基线，用于绩效演示数据） ----------------
        pm_rows = sch.generate_baseline(pm, all_persons)
        conn.execute(
            "INSERT OR REPLACE INTO schedules_months (month, status, created_at, created_by, published_at, published_by) VALUES (?,?,?,?,?,?)",
            (pm, "published", now, "系统初始化", now, "系统初始化"))
        for r in pm_rows:
            conn.execute("INSERT OR REPLACE INTO schedule_rows (month, person_id, work_date, shift, group_name) VALUES (?,?,?,?,?)",
                         (pm, r["person_id"], r["work_date"], r["shift"], r["group_name"]))
        for pid in sorted(set(r["person_id"] for r in pm_rows)):
            conn.execute("INSERT OR REPLACE INTO schedule_confirmations (month, person_id, status, note, updated_at) VALUES (?,?,?,?,?)",
                         (pm, pid, "已确认", "初始化自动确认", now))

        # ---------------- 当前双周周期（含今天的 14 天）已发布正式排班（干净基线） ----------------
        bw_n = 0
        try:
            import biweek as bw_mod
            bw_n = bw_mod.seed_current_period(conn, all_persons, now)
        except Exception:
            bw_n = 0

        if log_seed:
            add_log("系统", "系统", "初始化演示数据", target="演示数据库",
                    new_value="20 名人员、本月（%s）已发布排班 %d 条、上一自然月（%s）已发布排班 %d 条、当前双周周期已发布排班 %d 条" % (
                        cm, len(base_rows), pm, len(pm_rows), bw_n),
                    detail="预置王建国支援中（对口支援 4/6 个月）与 2 项支援任务、医疗一组人力不足提示、当月考勤打卡数据集（含 3 条预埋异常：赵子豪/王芳迟到、徐丽丽漏打卡；含徐丽丽合规 N 班）、李婷继教学分 22/25 与晋升待办、郑丽华历史基层服务 9 个月、郑凯文纪律记录、全员年度考核与发展记录、晋升申报演示数据（郑丽华 基层 9/12；李婷 N2→N3 22/25）、预置 2 月可用性（李婷 10–12 日已批准年假、陈志远 20 日外出开会）与固定班模板 11 条（含周末手术日：医疗二组周六 / 医疗一组周日）、当前双周周期正式排班、上一自然月（%s）已发布排班与已公示绩效演示数据（1 条人工调整、1 条已处理申诉）等" % pm,
                    conn=conn)

    # ---------------- 上一自然月绩效演示数据（静默生成，不产生审计日志；失败不阻塞启动） ----------------
    try:
        import performance as perf_mod
        r = perf_mod.generate_performance(pm, "系统初始化", log=False)
        if r.get("ok"):
            # 幂等：清理上一自然月旧申诉演示记录，避免重复种子叠加
            with db() as conn:
                conn.execute("DELETE FROM performance_appeals WHERE month=?", (pm,))
            # 1 条人工调整示例：李婷（person_id=10）
            recs = {x["person_id"]: x for x in perf_mod.get_performance(pm)["records"]}
            lt = recs.get(10)
            if lt:
                newc = min(1.5, round(float(lt["final_coef"]) + 0.030, 3))
                perf_mod.adjust_coefficient(pm, 10, newc, "11月承担科室护理文书质控专项，绩效系数上浮 0.030", "陈志远", log=False)
            # 1 条已处理申诉示例：王芳（person_id=11）
            perf_mod.publish_performance(pm, "系统初始化", log=False)
            perf_mod.submit_appeal(pm, 11, "11月夜班数核对，申请复核", "护士", log=False)
            aps = [a for a in perf_mod.list_appeals(pm) if a["person_id"] == 11 and a["status"] == "待处理"]
            if aps:
                perf_mod.handle_appeal(aps[-1]["id"], "经核对 11 月夜班记录无误，维持原系数，感谢监督。", "陈志远", log=False)
    except Exception:
        pass

    # ---------------- 当月预置考勤打卡数据集与 3 条异常（静默生成，不新增审计日志；失败不阻塞启动） ----------------
    try:
        import attendance as att_mod
        att_mod.seed_month_punches(cm, "系统初始化", log=False)
    except Exception:
        pass


def ensure_ready():
    """应用启动时调用：首次运行自动建表 + 种子 + 本月排班。"""
    if not os.path.exists(DB_PATH):
        init_db()
        return
    with db() as conn:
        conn.executescript(SCHEMA_SQL)
        _migrate_schema(conn)
    with db() as conn:
        n = conn.execute("SELECT COUNT(*) FROM persons").fetchone()[0]
        m = conn.execute("SELECT COUNT(*) FROM schedules_months").fetchone()[0]
    if n == 0:
        seed_database()
    elif m == 0:
        # 极端情况：有人员但无排班月份，补建本月排班
        import scheduler as sch
        now = now_str()
        cm = current_month()
        with db() as conn:
            persons = rows_to_dicts(conn.execute("SELECT * FROM persons ORDER BY id").fetchall())
            base_rows = sch.generate_baseline(cm, persons)
            conn.execute("INSERT OR REPLACE INTO schedules_months (month, status, created_at, created_by, published_at, published_by) VALUES (?,?,?,?,?,?)",
                         (cm, "published", now, "系统初始化", now, "系统初始化"))
            for r in base_rows:
                conn.execute("INSERT OR REPLACE INTO schedule_rows (month, person_id, work_date, shift, group_name) VALUES (?,?,?,?,?)",
                             (cm, r["person_id"], r["work_date"], r["shift"], r["group_name"]))
            for pid in sorted(set(r["person_id"] for r in base_rows)):
                conn.execute("INSERT OR REPLACE INTO schedule_confirmations (month, person_id, status, note, updated_at) VALUES (?,?,?,?,?)",
                             (cm, pid, "已确认", "初始化自动确认", now))
