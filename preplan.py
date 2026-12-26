# -*- coding: utf-8 -*-
"""排班前人员情况（事前登记）+ 排班智能体（内置规则引擎，离线运行）。

- 事前登记：排班前登记不可排班事项（休假 / 外出开会 / 外出学习 / 支教 / 其他不可排班事项），支持撤销与留痕。
- 排班智能体：生成双周/月度草稿时，先按事前登记将对应人员日期置休（锁定/待确认行同步取消），
  再重算未登记医助跟随；双周还执行自动重排（补 N2+ 每日覆盖、补孙晓萌一线二线搭班、补 N0 夜班 N2+ 带教）。
"""
from datetime import date, timedelta

import db
import rules

REASON_TYPES = ["休假", "外出开会", "外出学习", "支教", "其他不可排班事项"]


# ---------------------------------------------------------------------------
# 登记台账
# ---------------------------------------------------------------------------
def list_conditions(status=None):
    sql = ("SELECT c.*, p.name AS person_name_live, p.category, p.title, p.group_name, p.nurse_level, p.account "
           "FROM preplan_conditions c LEFT JOIN persons p ON p.id = c.person_id WHERE 1=1")
    args = []
    if status:
        sql += " AND c.status=?"
        args.append(status)
    sql += " ORDER BY CASE WHEN c.status='有效' THEN 0 ELSE 1 END, c.start_date, c.id"
    with db.db() as conn:
        rows = db.rows_to_dicts(conn.execute(sql, args).fetchall())
    for r in rows:
        snap = r.get("person_name")
        live = r.get("person_name_live")
        r["person_name_snapshot"] = snap
        r["person_name"] = live or snap
    return rows


def get_condition(cid):
    for c in list_conditions():
        if c["id"] == cid:
            return c
    return None


def add_condition(person_id, reason_type, start, end, detail, operator, proxy_reason=""):
    detail = (detail or "").strip()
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
        return {"ok": False, "msg": "起止日期格式无效，请使用 YYYY-MM-DD 或日期控件选择。"}
    if person is None or person.get("status") != "在岗":
        return {"ok": False, "msg": "仅可为在岗人员登记排班前事项。"}
    if reason_type not in REASON_TYPES:
        return {"ok": False, "msg": "事由类别无效。"}
    if end < start:
        return {"ok": False, "msg": "结束日期不能早于开始日期。"}
    days = (end - start).days + 1
    if days > 60:
        return {"ok": False, "msg": "单次登记天数不能超过 60 天。"}
    if not detail:
        return {"ok": False, "msg": "请填写具体事由（如会议/进修名称、地点或说明）。"}
    with db.db() as conn:
        ov = conn.execute(
            "SELECT id, reason_type, start_date, end_date FROM preplan_conditions WHERE person_id=? AND status='有效' "
            "AND NOT (end_date < ? OR start_date > ?) ORDER BY id LIMIT 1",
            (person_id, start.isoformat(), end.isoformat())).fetchone()
    if ov is not None:
        return {"ok": False, "msg": "该人员在所选时段已有有效登记（#%d %s %s 至 %s），请勿重复登记。" % (
            ov["id"], ov["reason_type"], rules.fmt_md(ov["start_date"]), rules.fmt_md(ov["end_date"]))}
    now = db.now_str()
    actor_label = db.actor_display(actor)
    proxy_txt = ""
    if is_proxy:
        proxy_txt = "；代办人：%s（ID=%s，账号=%s，角色=%s），代办理由：%s，代办时间：%s" % (
            actor.get("name"), actor.get("person_id"), actor.get("account"), actor.get("role"), proxy_reason, now)
    with db.db() as conn:
        cur = conn.execute(
            "INSERT INTO preplan_conditions (person_id, person_name, reason_type, start_date, end_date, days, detail, status, created_by, created_at, "
            "is_proxy, proxy_by_id, proxy_by_name, proxy_by_account, proxy_by_role, proxy_reason, proxy_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (person_id, person["name"], reason_type, start.isoformat(), end.isoformat(), days, detail, "有效", actor_label, now,
             is_proxy, actor["person_id"] if is_proxy else 0, actor.get("name") if is_proxy else "",
             actor.get("account") if is_proxy else "", actor.get("role") if is_proxy else "",
             proxy_reason if is_proxy else "", now if is_proxy else ""))
        cid = cur.lastrowid
        db.add_log(actor_label, "排班前情况", "新增事前登记（代办）" if is_proxy else "新增事前登记",
                   target="%s · %s · %s 至 %s（%d 天）" % (person["name"], reason_type, rules.fmt_md(start.isoformat()),
                                                     rules.fmt_md(end.isoformat()), days),
                   new_value="有效", detail="具体事由：%s；申请人：%s（ID=%s，账号=%s，类别=%s）；是否代办：%s%s" % (
                       detail, person["name"], person["id"], person.get("account") or "", person.get("category") or "",
                       "是" if is_proxy else "否", proxy_txt), conn=conn)
    return {"ok": True, "id": cid, "is_proxy": bool(is_proxy)}


def revoke_condition(cid, note, operator):
    note = (note or "").strip()
    if not note:
        return {"ok": False, "msg": "撤销登记必须填写撤销说明。"}
    cond = get_condition(cid)
    if cond is None:
        return {"ok": False, "msg": "登记记录不存在。"}
    if cond["status"] != "有效":
        return {"ok": False, "msg": "该登记已撤销。"}
    now = db.now_str()
    with db.db() as conn:
        conn.execute("UPDATE preplan_conditions SET status='已撤销', revoked_by=?, revoked_at=?, revoke_reason=? WHERE id=?",
                     (operator, now, note, cid))
        db.add_log(operator, "排班前情况", "撤销事前登记",
                   target="%s · %s · %s 至 %s（%d 天）" % (cond["person_name"], cond["reason_type"],
                                                    rules.fmt_md(cond["start_date"]), rules.fmt_md(cond["end_date"]), int(cond["days"])),
                   old_value="有效", new_value="已撤销", reason=note, conn=conn)
    return {"ok": True}


def exempt_cells(start_s, end_s):
    """返回 [start_s, end_s] 内所有「有效」事前登记逐日 (person_id, date_str) 集合（不要求当日 row 存在）；非法日期返回空集。"""
    try:
        conds = conditions_in_range(start_s, end_s, active_only=True)
    except Exception:
        return set()
    cells = set()
    for c in conds:
        for ds in (c.get("overlap_dates") or []):
            cells.add((c["person_id"], ds))
    return cells


def conditions_in_range(start_s, end_s, active_only=True):
    sql = ("SELECT c.*, p.name AS person_name_live, p.category, p.title, p.group_name, p.nurse_level, p.account "
           "FROM preplan_conditions c LEFT JOIN persons p ON p.id = c.person_id "
           "WHERE c.start_date <= ? AND c.end_date >= ?")
    args = [str(end_s), str(start_s)]
    if active_only:
        sql += " AND c.status='有效'"
    sql += " ORDER BY c.start_date, c.id"
    with db.db() as conn:
        rows = db.rows_to_dicts(conn.execute(sql, args).fetchall())
    res = []
    s0 = db.parse_date(start_s)
    e0 = db.parse_date(end_s)
    for r in rows:
        cs = db.parse_date(r["start_date"])
        ce = db.parse_date(r["end_date"])
        ov_s = max(s0, cs)
        ov_e = min(e0, ce)
        if ov_e < ov_s:
            continue
        dates = []
        d = ov_s
        while d <= ov_e:
            dates.append(d.isoformat())
            d += timedelta(days=1)
        snap = r.get("person_name")
        live = r.get("person_name_live")
        r["person_name_snapshot"] = snap
        r["person_name"] = live or snap
        r["overlap_start"] = ov_s.isoformat()
        r["overlap_end"] = ov_e.isoformat()
        r["overlap_dates"] = dates
        r["overlap_days"] = len(dates)
        res.append(r)
    return res


# ---------------------------------------------------------------------------
# 排班智能体：按事前登记规避（通用，月度/双周均可用）
# ---------------------------------------------------------------------------
def apply_to_rows(rows, start_s, end_s, persons):
    """将有效事前登记应用到排班行（rows 为 list[dict]，原地修改并返回）。

    返回 (rows, applied, conditioned)：
    - applied: [{condition_id, person_id, person_name, reason_type, start_date, end_date, overlap_dates, overlap_days}]
    - conditioned: set((person_id, work_date))
    """
    conds = conditions_in_range(start_s, end_s, active_only=True)
    conditioned = set()
    applied = []
    if not conds:
        return rows, applied, conditioned
    lk = {(r["person_id"], r["work_date"]): r for r in rows}
    for c in conds:
        matched = []
        d = db.parse_date(c["overlap_start"])
        ov_e = db.parse_date(c["overlap_end"])
        while d <= ov_e:
            ds = d.isoformat()
            r = lk.get((c["person_id"], ds))
            if r is not None:
                r["shift"] = "休"
                r["tentative"] = 0
                conditioned.add((c["person_id"], ds))
                matched.append(ds)
            d += timedelta(days=1)
        if matched:
            applied.append({
                "condition_id": c["id"], "person_id": c["person_id"], "person_name": c["person_name"],
                "reason_type": c["reason_type"], "start_date": c["start_date"], "end_date": c["end_date"],
                "overlap_dates": matched, "overlap_days": len(matched),
            })
    if not applied:
        return rows, applied, conditioned
    # 重算未被登记覆盖的医助行（跟随组内主治及以上当日手术/门诊）
    p_by_id = {p["id"]: p for p in persons}
    for r in rows:
        p = p_by_id.get(r["person_id"])
        if p is None or p["category"] != "医助" or p.get("status") != "在岗":
            continue
        if (p["id"], r["work_date"]) in conditioned:
            continue
        ft = p.get("follow_target") or p.get("group_name") or ""
        exp = rules.expected_assistant_shift(ft, r["work_date"], rows, persons)
        if r["shift"] != exp:
            r["shift"] = exp
        r["tentative"] = 1 if r["shift"] == "跟台" else 0
    return rows, applied, conditioned


# ---------------------------------------------------------------------------
# 排班智能体：预检（结构性人力风险）
# ---------------------------------------------------------------------------
def _empty_precheck(period_key=""):
    return {"period_key": period_key, "info": {}, "conditions": [], "total_conditions": 0,
            "total_persons": 0, "total_person_days": 0, "risks": []}


def precheck_period(period_key):
    import biweek
    if not biweek.is_valid_period_key(period_key):
        return _empty_precheck(period_key if isinstance(period_key, str) else "")
    info = biweek.period_info(period_key)
    dates = biweek.period_dates(period_key)
    conds = conditions_in_range(info["start_date"], info["end_date"], active_only=True)
    conditioned = set()
    for c in conds:
        for ds in c.get("overlap_dates", []):
            conditioned.add((c["person_id"], ds))
    persons = db.get_persons()
    total_persons = len(set(c["person_id"] for c in conds))
    total_days = sum(int(c.get("overlap_days") or 0) for c in conds)
    risks = []
    for ds in dates:
        for g in ("护理一组", "护理二组"):
            cnt = 0
            for p in persons:
                if p["category"] != "护士" or p.get("status") != "在岗":
                    continue
                if (p.get("group_name") or "") != g:
                    continue
                if rules.level_rank(p.get("nurse_level")) < 2:
                    continue
                if (p["id"], ds) in conditioned:
                    continue
                cnt += 1
            if cnt == 0:
                risks.append({"type": "N2+ 人力缺口", "date": ds,
                              "message": "%s %s 无可用 N2 及以上护士（事前登记后），建议协调或调整登记" % (g, rules.fmt_md(ds))})
        sun = None
        for p in persons:
            if p.get("needs_backup") and p.get("status") == "在岗":
                sun = p
                break
        if sun is not None and (sun["id"], ds) not in conditioned:
            cnt2 = 0
            for p in persons:
                if p["category"] != "医生" or p.get("status") != "在岗" or p["id"] == sun["id"]:
                    continue
                if rules.title_rank(p.get("title")) < 2:
                    continue
                if (p["id"], ds) in conditioned:
                    continue
                cnt2 += 1
            if cnt2 == 0:
                risks.append({"type": "二线搭班缺口", "date": ds,
                              "message": "%s 无可用二线听班医生（孙晓萌夜班一线须二线听班，事前登记后），建议协调" % rules.fmt_md(ds)})
    return {"period_key": period_key, "info": info, "conditions": conds,
            "total_conditions": len(conds), "total_persons": total_persons,
            "total_person_days": total_days, "risks": risks}


# ---------------------------------------------------------------------------
# 排班智能体：自动重排可修复冲突（双周草稿）
# ---------------------------------------------------------------------------
def repair_period_rows(period_key, rows, persons, cfg, conditioned):
    """原地修改 rows，自动重排可修复冲突（N2+ 覆盖、孙晓萌二线搭班、N0 夜班带教、医助跟随）。

    返回 {"repairs": [说明...], "violations": 最终 validate_period 结果}。
    """
    import biweek
    conditioned = conditioned or set()
    repairs = []
    if not biweek.is_valid_period_key(period_key):
        return {"repairs": repairs, "violations": []}
    dates = biweek.period_dates(period_key)
    p_by_id = {p["id"]: p for p in persons}
    lookup = {(r["person_id"], r["work_date"]): r for r in rows}
    limit_hours = int(cfg.get("weekly_hours_limit", 50))
    max_streak = int(cfg.get("max_night_streak", 2))

    def week_shift_count(pid, ds):
        d = db.parse_date(ds)
        mon = (d - timedelta(days=d.weekday())).isoformat()
        sun = (d + timedelta(days=6 - d.weekday())).isoformat()
        return len([r for r in rows if r["person_id"] == pid and mon <= r["work_date"] <= sun and r["shift"] != "休"])

    def recompute_assistants():
        for r in rows:
            p = p_by_id.get(r["person_id"])
            if p is None or p["category"] != "医助" or p.get("status") != "在岗":
                continue
            if (p["id"], r["work_date"]) in conditioned:
                continue
            ft = p.get("follow_target") or p.get("group_name") or ""
            exp = rules.expected_assistant_shift(ft, r["work_date"], rows, persons)
            if r["shift"] != exp:
                r["shift"] = exp
            r["tentative"] = 1 if r["shift"] == "跟台" else 0

    recompute_assistants()
    for _round in range(3):
        before_n = len(repairs)
        # a) N2+ 每日覆盖
        for ds in dates:
            for g in ("护理一组", "护理二组"):
                has = False
                for r in rows:
                    if r["work_date"] != ds or r["shift"] == "休" or (r.get("group_name") or "") != g:
                        continue
                    p = p_by_id.get(r["person_id"])
                    if p is not None and p["category"] == "护士" and p.get("status") == "在岗" and rules.level_rank(p.get("nurse_level")) >= 2 and (p["id"], ds) not in conditioned:
                        has = True
                        break
                if has:
                    continue
                idx = dates.index(ds)
                for p in persons:
                    if p["category"] != "护士" or p.get("status") != "在岗" or (p.get("group_name") or "") != g:
                        continue
                    if rules.level_rank(p.get("nurse_level")) < 2:
                        continue
                    if (p["id"], ds) in conditioned:
                        continue
                    rr = lookup.get((p["id"], ds))
                    if rr is None or rr["shift"] != "休":
                        continue
                    if idx > 0:
                        prev_r = lookup.get((p["id"], dates[idx - 1]))
                        if prev_r is not None and prev_r["shift"] == "N":
                            continue
                    if (week_shift_count(p["id"], ds) + 1) * 8 > limit_hours:
                        continue
                    rr["shift"] = "A"
                    repairs.append("自动重排：%s %s 休→A（补 N2+ 覆盖）" % (p["name"], rules.fmt_md(ds)))
                    break
        # b) 孙晓萌一线班二线搭班
        backup_persons = [p for p in persons if p.get("needs_backup") and p.get("status") == "在岗"]
        for bp in backup_persons:
            for ds in dates:
                if (bp["id"], ds) in conditioned:
                    continue
                brow = lookup.get((bp["id"], ds))
                if brow is None or brow["shift"] not in ("病房夜班·一线", "急诊夜班·一线"):
                    continue
                need_second = "病房夜班·二线" if brow["shift"] == "病房夜班·一线" else "急诊夜班·二线"
                has_second = False
                for r in rows:
                    if r["work_date"] != ds or r["shift"] != need_second:
                        continue
                    p2 = p_by_id.get(r["person_id"])
                    if p2 is not None and p2["category"] == "医生" and p2.get("status") == "在岗" and rules.title_rank(p2.get("title")) >= 2:
                        if need_second == "急诊夜班·二线" and not rules.has_emergency_surgery_ability(p2):
                            continue
                        has_second = True
                        break
                if has_second:
                    continue
                idx = dates.index(ds)
                chosen = None
                for p in persons:
                    if p["category"] != "医生" or p.get("status") != "在岗" or p["id"] == bp["id"]:
                        continue
                    if rules.title_rank(p.get("title")) < 2:
                        continue
                    if need_second == "急诊夜班·二线" and not rules.has_emergency_surgery_ability(p):
                        continue
                    if (p["id"], ds) in conditioned:
                        continue
                    rr = lookup.get((p["id"], ds))
                    if rr is None or rr["shift"] != "休":
                        continue
                    if idx > 0:
                        prev_r = lookup.get((p["id"], dates[idx - 1]))
                        if prev_r is not None and prev_r["shift"] in rules.NIGHT_STATES.get("医生", set()):
                            continue
                    rest_next = False
                    nrow = None
                    if idx + 1 < len(dates):
                        nrow = lookup.get((p["id"], dates[idx + 1]))
                        if nrow is None:
                            continue
                        if nrow["shift"] == "休":
                            rest_next = False
                        elif nrow["shift"] == "门诊日":
                            rest_next = True
                        else:
                            continue
                    if (week_shift_count(p["id"], ds) + 1) * 8 > limit_hours:
                        continue
                    chosen = (p, rr, rest_next, nrow)
                    break
                if chosen is None:
                    continue
                p, rr, rest_next, nrow = chosen
                rr["shift"] = need_second
                repairs.append("自动重排：%s %s 休→%s（补%s%s班二线听班）" % (p["name"], rules.fmt_md(ds), need_second, bp["name"], brow["shift"]))
                if rest_next and nrow is not None:
                    nrow["shift"] = "休"
                    repairs.append("自动重排：%s %s 门诊日→休（夜班后强制休息）" % (p["name"], rules.fmt_md(nrow["work_date"])))
        # c) N0 夜班需同组 N2+ 同上 N 班带教
        for p in persons:
            if p["category"] != "护士" or p.get("status") != "在岗" or (p.get("nurse_level") or "") != "N0":
                continue
            for ds in dates:
                if (p["id"], ds) in conditioned:
                    continue
                rr = lookup.get((p["id"], ds))
                if rr is None or rr["shift"] != "N":
                    continue
                g = rr.get("group_name") or ""
                has_teacher = False
                for r in rows:
                    if r["work_date"] != ds or r["shift"] != "N" or r["person_id"] == p["id"]:
                        continue
                    if (r.get("group_name") or "") != g:
                        continue
                    p2 = p_by_id.get(r["person_id"])
                    if p2 is not None and p2["category"] == "护士" and p2.get("status") == "在岗" and rules.level_rank(p2.get("nurse_level")) >= 2 and (p2["id"], ds) not in conditioned:
                        has_teacher = True
                        break
                if has_teacher:
                    continue
                idx = dates.index(ds)
                chosen_t = None
                for tp in persons:
                    if tp["category"] != "护士" or tp.get("status") != "在岗" or (tp.get("group_name") or "") != g:
                        continue
                    if rules.level_rank(tp.get("nurse_level")) < 2:
                        continue
                    if (tp["id"], ds) in conditioned:
                        continue
                    tr = lookup.get((tp["id"], ds))
                    if tr is None or tr["shift"] != "休":
                        continue
                    if idx + 1 < len(dates):
                        nrow = lookup.get((tp["id"], dates[idx + 1]))
                        if nrow is None or nrow["shift"] != "休":
                            continue
                    run_len = 1
                    j = idx - 1
                    while j >= 0:
                        pr = lookup.get((tp["id"], dates[j]))
                        if pr is not None and pr["shift"] == "N":
                            run_len += 1
                            j -= 1
                        else:
                            break
                    if run_len >= max_streak:
                        continue
                    if (week_shift_count(tp["id"], ds) + 1) * 8 > limit_hours:
                        continue
                    chosen_t = tp
                    break
                if chosen_t is not None:
                    lookup[(chosen_t["id"], ds)]["shift"] = "N"
                    repairs.append("自动重排：%s %s 休→N（补 N0 夜班 N2+ 带教）" % (chosen_t["name"], rules.fmt_md(ds)))
                else:
                    rr["shift"] = "休"
                    repairs.append("自动重排：%s %s N→休（无可用 N2+ 带教）" % (p["name"], rules.fmt_md(ds)))
        recompute_assistants()
        vs = biweek.validate_period(period_key, rows, persons, cfg)
        if not vs:
            break
        if len(repairs) == before_n:
            break
    vs = biweek.validate_period(period_key, rows, persons, cfg)
    return {"repairs": repairs, "violations": vs}


# ---------------------------------------------------------------------------
# 排班智能体：月度草稿自动重排（仅针对事前登记新引入的违规；保护仍生效的预设演示单元格）
# ---------------------------------------------------------------------------
def repair_month_rows(month, rows, persons, cfg, conditioned, protected_cells=None):
    """原地修改 rows，自动重排因事前登记新引入的可修复冲突（N2+ 每日覆盖 / 孙晓萌二线搭班 / N0 夜班带教 / 医助跟随）。

    - protected_cells：仍生效的预设演示违规单元格（如杨柳 17 日、徐丽丽 9 日、郑凯文冲突日），不得被修复改动；
    - 候选只能选择未登记、非预设、当日 shift=='休' 的单元格；
    - 无法修复的真实缺口保留到 violations（带 exempt），由调用方作为 residual 计数。
    返回 {"repairs": [...], "violations": 最终 rules.validate_schedule 结果（带 exempt）}。
    """
    import calendar as _cal
    conditioned = conditioned or set()
    protected = set(protected_cells or ())
    repairs = []
    try:
        y, m = [int(x) for x in str(month).split("-")]
    except Exception:
        return {"repairs": repairs, "violations": []}
    ndays = _cal.monthrange(y, m)[1]
    dates = [date(y, m, d).isoformat() for d in range(1, ndays + 1)]
    start_s, end_s = dates[0], dates[-1]
    p_by_id = {p["id"]: p for p in persons}
    lookup = {(r["person_id"], r["work_date"]): r for r in rows}
    limit_hours = int(cfg.get("weekly_hours_limit", 50))
    max_streak = int(cfg.get("max_night_streak", 2))

    def week_shift_count(pid, ds):
        d = db.parse_date(ds)
        mon = (d - timedelta(days=d.weekday())).isoformat()
        sun = (d + timedelta(days=6 - d.weekday())).isoformat()
        return len([r for r in rows if r["person_id"] == pid and mon <= r["work_date"] <= sun and r["shift"] != "休"])

    def recompute_assistants():
        for r in rows:
            p = p_by_id.get(r["person_id"])
            if p is None or p["category"] != "医助" or p.get("status") != "在岗":
                continue
            if (p["id"], r["work_date"]) in conditioned:
                continue
            ft = p.get("follow_target") or p.get("group_name") or ""
            exp = rules.expected_assistant_shift(ft, r["work_date"], rows, persons)
            if r["shift"] != exp:
                r["shift"] = exp

    def can_convert_prev_night(pid, prev_ds, g):
        """候选前一日为 N 时，判断能否把该夜班安全改为日班 A（避免次日夜班后未休）。"""
        if (pid, prev_ds) in protected or (pid, prev_ds) in conditioned:
            return False
        pr = lookup.get((pid, prev_ds))
        if pr is None or pr["shift"] != "N":
            return False
        pidx = dates.index(prev_ds)
        if pidx > 0:
            pp_r = lookup.get((pid, dates[pidx - 1]))
            if pp_r is not None and pp_r["shift"] == "N":
                return False
        group_n0 = [r for r in rows
                    if r["work_date"] == prev_ds and r["shift"] == "N" and (r.get("group_name") or "") == g
                    and (r["person_id"], prev_ds) not in conditioned
                    and ((p_by_id.get(r["person_id"]) or {}).get("nurse_level") or "") == "N0"]
        if group_n0:
            others = [r for r in rows
                      if r["work_date"] == prev_ds and r["shift"] == "N" and r["person_id"] != pid
                      and (r.get("group_name") or "") == g and (r["person_id"], prev_ds) not in conditioned
                      and rules.level_rank((p_by_id.get(r["person_id"]) or {}).get("nurse_level")) >= 2]
            if not others:
                return False
        return True

    def get_exempt():
        try:
            return exempt_cells(start_s, end_s)
        except Exception:
            return set()

    recompute_assistants()
    for _round in range(3):
        before_n = len(repairs)
        # a) N2+ 每日覆盖
        for ds in dates:
            for g in ("护理一组", "护理二组"):
                has = False
                for r in rows:
                    if r["work_date"] != ds or r["shift"] == "休" or (r.get("group_name") or "") != g:
                        continue
                    p = p_by_id.get(r["person_id"])
                    if p is not None and p["category"] == "护士" and p.get("status") == "在岗" and rules.level_rank(p.get("nurse_level")) >= 2 and (p["id"], ds) not in conditioned:
                        has = True
                        break
                if has:
                    continue
                idx = dates.index(ds)
                for p in persons:
                    if p["category"] != "护士" or p.get("status") != "在岗" or (p.get("group_name") or "") != g:
                        continue
                    if rules.level_rank(p.get("nurse_level")) < 2:
                        continue
                    if (p["id"], ds) in conditioned or (p["id"], ds) in protected:
                        continue
                    rr = lookup.get((p["id"], ds))
                    if rr is None or rr["shift"] != "休":
                        continue
                    convert_prev = None
                    if idx > 0:
                        prev_r = lookup.get((p["id"], dates[idx - 1]))
                        if prev_r is not None and prev_r["shift"] == "N":
                            if can_convert_prev_night(p["id"], dates[idx - 1], g):
                                convert_prev = prev_r
                            else:
                                continue
                    if (week_shift_count(p["id"], ds) + 1) * 8 > limit_hours:
                        continue
                    rr["shift"] = "A"
                    repairs.append("自动重排：%s %s 休→A（补 N2+ 覆盖）" % (p["name"], rules.fmt_md(ds)))
                    if convert_prev is not None:
                        convert_prev["shift"] = "A"
                        repairs.append("自动重排：%s %s N→A（避免次日夜班后未休）" % (p["name"], rules.fmt_md(convert_prev["work_date"])))
                    break
        # b) 孙晓萌一线班二线搭班
        backup_persons = [p for p in persons if p.get("needs_backup") and p.get("status") == "在岗"]
        for bp in backup_persons:
            for ds in dates:
                if (bp["id"], ds) in conditioned:
                    continue
                brow = lookup.get((bp["id"], ds))
                if brow is None or brow["shift"] not in ("病房夜班·一线", "急诊夜班·一线"):
                    continue
                need_second = "病房夜班·二线" if brow["shift"] == "病房夜班·一线" else "急诊夜班·二线"
                has_second = False
                for r in rows:
                    if r["work_date"] != ds or r["shift"] != need_second:
                        continue
                    p2 = p_by_id.get(r["person_id"])
                    if p2 is not None and p2["category"] == "医生" and p2.get("status") == "在岗" and rules.title_rank(p2.get("title")) >= 2:
                        if need_second == "急诊夜班·二线" and not rules.has_emergency_surgery_ability(p2):
                            continue
                        has_second = True
                        break
                if has_second:
                    continue
                idx = dates.index(ds)
                chosen = None
                for p in persons:
                    if p["category"] != "医生" or p.get("status") != "在岗" or p["id"] == bp["id"]:
                        continue
                    if rules.title_rank(p.get("title")) < 2:
                        continue
                    if need_second == "急诊夜班·二线" and not rules.has_emergency_surgery_ability(p):
                        continue
                    if (p["id"], ds) in conditioned or (p["id"], ds) in protected:
                        continue
                    rr = lookup.get((p["id"], ds))
                    if rr is None or rr["shift"] != "休":
                        continue
                    if idx > 0:
                        prev_r = lookup.get((p["id"], dates[idx - 1]))
                        if prev_r is not None and prev_r["shift"] in rules.NIGHT_STATES.get("医生", set()):
                            continue
                    rest_next = False
                    nrow = None
                    if idx + 1 < len(dates):
                        nrow = lookup.get((p["id"], dates[idx + 1]))
                        if nrow is None:
                            continue
                        if nrow["shift"] == "休":
                            rest_next = False
                        elif nrow["shift"] == "门诊日":
                            if (p["id"], dates[idx + 1]) in protected or (p["id"], dates[idx + 1]) in conditioned:
                                continue
                            rest_next = True
                        else:
                            continue
                    if (week_shift_count(p["id"], ds) + 1) * 8 > limit_hours:
                        continue
                    chosen = (p, rr, rest_next, nrow)
                    break
                if chosen is None:
                    continue
                p, rr, rest_next, nrow = chosen
                rr["shift"] = need_second
                repairs.append("自动重排：%s %s 休→%s（补%s%s班二线听班）" % (p["name"], rules.fmt_md(ds), need_second, bp["name"], brow["shift"]))
                if rest_next and nrow is not None:
                    nrow["shift"] = "休"
                    repairs.append("自动重排：%s %s 门诊日→休（夜班后强制休息）" % (p["name"], rules.fmt_md(nrow["work_date"])))
        # c) N0 夜班需同组 N2+ 同上 N 班带教（预设演示点如徐丽丽 9 日保持不动）
        for p in persons:
            if p["category"] != "护士" or p.get("status") != "在岗" or (p.get("nurse_level") or "") != "N0":
                continue
            for ds in dates:
                if (p["id"], ds) in conditioned or (p["id"], ds) in protected:
                    continue
                rr = lookup.get((p["id"], ds))
                if rr is None or rr["shift"] != "N":
                    continue
                g = rr.get("group_name") or ""
                has_teacher = False
                for r in rows:
                    if r["work_date"] != ds or r["shift"] != "N" or r["person_id"] == p["id"]:
                        continue
                    if (r.get("group_name") or "") != g:
                        continue
                    p2 = p_by_id.get(r["person_id"])
                    if p2 is not None and p2["category"] == "护士" and p2.get("status") == "在岗" and rules.level_rank(p2.get("nurse_level")) >= 2 and (p2["id"], ds) not in conditioned:
                        has_teacher = True
                        break
                if has_teacher:
                    continue
                idx = dates.index(ds)
                chosen_t = None
                for tp in persons:
                    if tp["category"] != "护士" or tp.get("status") != "在岗" or (tp.get("group_name") or "") != g:
                        continue
                    if rules.level_rank(tp.get("nurse_level")) < 2:
                        continue
                    if (tp["id"], ds) in conditioned or (tp["id"], ds) in protected:
                        continue
                    tr = lookup.get((tp["id"], ds))
                    if tr is None or tr["shift"] != "休":
                        continue
                    if idx + 1 < len(dates):
                        nrow = lookup.get((tp["id"], dates[idx + 1]))
                        if nrow is None or nrow["shift"] != "休":
                            continue
                    run_len = 1
                    j = idx - 1
                    while j >= 0:
                        pr = lookup.get((tp["id"], dates[j]))
                        if pr is not None and pr["shift"] == "N":
                            run_len += 1
                            j -= 1
                        else:
                            break
                    if run_len >= max_streak:
                        continue
                    if (week_shift_count(tp["id"], ds) + 1) * 8 > limit_hours:
                        continue
                    chosen_t = tp
                    break
                if chosen_t is not None:
                    lookup[(chosen_t["id"], ds)]["shift"] = "N"
                    repairs.append("自动重排：%s %s 休→N（补 N0 夜班 N2+ 带教）" % (chosen_t["name"], rules.fmt_md(ds)))
                else:
                    rr["shift"] = "休"
                    repairs.append("自动重排：%s %s N→休（无可用 N2+ 带教）" % (p["name"], rules.fmt_md(ds)))
        recompute_assistants()
        vs = rules.validate_schedule(month, rows, persons, cfg, exempt=get_exempt())
        if not vs:
            break
        if len(repairs) == before_n:
            break
    vs = rules.validate_schedule(month, rows, persons, cfg, exempt=get_exempt())
    return {"repairs": repairs, "violations": vs}
