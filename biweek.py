# -*- coding: utf-8 -*-
"""双周排班（主排班）：14 天滚动周期（周一至周日）。

规则要点：
- 周期以 2024-01-01（周一）为对齐起点，每 14 天一期；period_key = 周期开始日 ISO（周一）。
- 草稿生成干净基线（复用月度护理 7 日循环 / 医生星期模板 / 医助跟随，不注入 3 处预设违规）。
- 门诊整期随草稿锁定；医生「手术日」与医助「跟台」行在草稿中 tentative=1（待确认），
  第 1 周手术可在第 1 周开始前 7 天起由科主任确认，第 2 周手术可在第 2 周开始前 7 天（即周期开始日）起确认。
- 双签：草稿提交审核后，须科主任（医生排班）与护士长（护理排班）双方签认才生成正式排班表（已发布）。
- 双周替班：基于 substitution_gaps（scope='双周', period_key），由对应负责人确认；预演与校验基于 14 天周期。
"""
import json
from datetime import date, timedelta

import db
import rules
import scheduler as sch

EPOCH = date(2024, 1, 1)   # 周一
PERIOD_DAYS = 14
INVALID_PERIOD_MSG = "周期起始日无效：须为 14 天周期的开始日（周一，且与周期日历对齐）。"


def parse_period_key(period_key):
    """解析并校验周期起始日：仅接受 YYYY-MM-DD 且为 14 天周期开始日（周一且与 EPOCH 对齐）。合法返回 date，否则 None。"""
    if not isinstance(period_key, str) or len(period_key) != 10:
        return None
    try:
        d = date.fromisoformat(period_key)
    except Exception:
        return None
    if d.isoformat() != period_key:
        return None
    if d.weekday() != 0:
        return None
    if (d - EPOCH).days % PERIOD_DAYS != 0:
        return None
    return d


def is_valid_period_key(period_key):
    return parse_period_key(period_key) is not None


# ---------------------------------------------------------------------------
# 周期工具
# ---------------------------------------------------------------------------
def period_start_for(d):
    if isinstance(d, str):
        d = db.parse_date(d)
    diff = (d - EPOCH).days
    return EPOCH + timedelta(days=(diff // PERIOD_DAYS) * PERIOD_DAYS)


def period_key_for(d):
    return period_start_for(d).isoformat()


def period_dates(period_key):
    start = parse_period_key(period_key)
    if start is None:
        return []
    return [(start + timedelta(days=i)).isoformat() for i in range(PERIOD_DAYS)]


def period_info(period_key):
    start = parse_period_key(period_key)
    if start is None:
        # 非法 key 不抛异常：返回空结构（start_date/end_date 为空串）
        return {
            "period_key": "", "start_date": "", "end_date": "",
            "wk1_start": "", "wk1_end": "", "wk2_start": "", "wk2_end": "",
            "wk1_confirm_from": "", "wk2_confirm_from": "",
        }
    end = start + timedelta(days=PERIOD_DAYS - 1)
    wk1_start = start
    wk1_end = start + timedelta(days=6)
    wk2_start = start + timedelta(days=7)
    wk2_end = end
    return {
        "period_key": period_key,
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "wk1_start": wk1_start.isoformat(),
        "wk1_end": wk1_end.isoformat(),
        "wk2_start": wk2_start.isoformat(),
        "wk2_end": wk2_end.isoformat(),
        "wk1_confirm_from": (wk1_start - timedelta(days=7)).isoformat(),
        "wk2_confirm_from": (wk2_start - timedelta(days=7)).isoformat(),
    }


def upcoming_period_keys(n=3):
    cur = period_start_for(date.today())
    return [(cur + timedelta(days=PERIOD_DAYS * i)).isoformat() for i in range(n)]


def list_period_overview():
    keys = list(upcoming_period_keys(3))
    try:
        with db.db() as conn:
            existing = [r["period_key"] for r in conn.execute("SELECT period_key FROM bw_periods ORDER BY period_key").fetchall()]
        for k in existing:
            if k not in keys and is_valid_period_key(k):
                keys.append(k)
    except Exception:
        pass
    keys = sorted(set(keys))
    res = []
    for key in keys:
        info = period_info(key)
        info["meta"] = get_period(key)
        res.append(info)
    return res


# ---------------------------------------------------------------------------
# 读取
# ---------------------------------------------------------------------------
def get_period(period_key):
    if not isinstance(period_key, str):
        return None
    with db.db() as conn:
        r = conn.execute("SELECT * FROM bw_periods WHERE period_key=?", (period_key,)).fetchone()
        return dict(r) if r else None


def get_period_rows(period_key):
    """读取周期排班行；仅返回当前「在岗」人员的行（支援中/离职人员即使留有历史行也不参与排班表与校验）。"""
    if not isinstance(period_key, str):
        return []
    with db.db() as conn:
        rows = db.rows_to_dicts(conn.execute(
            "SELECT * FROM bw_rows WHERE period_key=? ORDER BY work_date, person_id", (period_key,)).fetchall())
        active = set(r[0] for r in conn.execute("SELECT id FROM persons WHERE status='在岗'").fetchall())
    return [r for r in rows if r["person_id"] in active]


def rows_lookup(rows):
    return {(r["person_id"], r["work_date"]): r for r in rows}


# ---------------------------------------------------------------------------
# 基线生成（14 天干净基线，不注入预设违规）
# ---------------------------------------------------------------------------
def generate_baseline_rows(period_key, persons):
    if not is_valid_period_key(period_key):
        return []
    rows = []
    for ds in period_dates(period_key):
        dt = db.parse_date(ds)
        c = (dt.day - 1) % 7
        wd = dt.weekday()
        day_rows = []
        for p in persons:
            if p.get("status") != "在岗":
                continue
            cat = p["category"]
            if cat == "护士":
                pat = sch.CYCLE_PATTERNS.get(p["name"])
                shift = pat[c] if pat else "休"
                group = p.get("group_name") or "机动"
            elif cat == "医生":
                pat = sch.DOCTOR_PATTERNS.get(p["name"])
                shift = pat[wd] if pat else "休"
                group = p.get("group_name") or "全科"
            else:
                shift = "休"
                group = p.get("group_name") or "全科"
            day_rows.append({"person_id": p["id"], "work_date": ds, "shift": shift, "group_name": group, "tentative": 0})
        for p in persons:
            if p.get("status") != "在岗" or p["category"] != "医助":
                continue
            ft = p.get("follow_target") or p.get("group_name") or ""
            exp = rules.expected_assistant_shift(ft, ds, day_rows, persons)
            for r in day_rows:
                if r["person_id"] == p["id"]:
                    r["shift"] = exp
        rows.extend(day_rows)
    p_by_id = {p["id"]: p for p in persons}
    # ---- 跨月边界自动修正（仅当 14 天周期跨月时执行；目的：保持干净基线 0 违规）----
    # 护理 7 日循环按“日序”复位（与月度排班口径一致，保证每月 4/11/18/25 日演示锚点不变），
    # 在月末→月初衔接处可能出现假性「夜班后未休 / 连续夜班超限 / 周工时 56h」，此处按固定规则微调少量单元格。
    dates = period_dates(period_key)
    crosses = any(db.parse_date(ds).day == 1 for ds in dates[1:])
    if crosses:
        try:
            cfg = rules.get_config()
            for _ in range(40):
                vs = validate_period(period_key, rows, persons, cfg)
                if not vs:
                    break
                changed = False
                rowmap = {(r["person_id"], r["work_date"]): r for r in rows}
                for v in vs:
                    pid = v.get("person_id")
                    if pid is None:
                        continue
                    if v["rule"] == "rest_after_night":
                        prev_d = (db.parse_date(v["date"]) - timedelta(days=1)).isoformat()
                        pr = rowmap.get((pid, prev_d))
                        if pr is not None and pr["shift"] == "N":
                            pr["shift"] = "A"   # 夜班改日班：不改变出勤天数与 N2+ 在岗覆盖
                            changed = True
                    elif v["rule"] == "max_night_streak":
                        for ds in v["dates"]:
                            if db.parse_date(ds).day == 1:
                                rr = rowmap.get((pid, ds))
                                if rr is not None and rr["shift"] == "N":
                                    rr["shift"] = "休"
                                    changed = True
                                    break
                    elif v["rule"] == "weekly_hours_limit":
                        da = db.parse_date(v["date"])
                        monday = da - timedelta(days=da.weekday())
                        sun = monday + timedelta(days=6)
                        p = p_by_id.get(pid)
                        cand_dates = sorted([r["work_date"] for r in rows
                                             if r["person_id"] == pid and monday.isoformat() <= r["work_date"] <= sun.isoformat()])
                        for cds in cand_dates:
                            rr = rowmap.get((pid, cds))
                            if rr is None or rr["shift"] in ("休", "N"):
                                continue
                            if p is not None and p["category"] == "护士" and rules.level_rank(p.get("nurse_level")) >= 2 and (rr.get("group_name") or "") in ("护理一组", "护理二组"):
                                g = rr.get("group_name")
                                other = False
                                for r2 in rows:
                                    if r2["work_date"] == cds and r2["shift"] != "休" and (r2.get("group_name") or "") == g and r2["person_id"] != pid:
                                        p2 = p_by_id.get(r2["person_id"])
                                        if p2 is not None and p2["category"] == "护士" and rules.level_rank(p2.get("nurse_level")) >= 2:
                                            other = True
                                            break
                                if not other:
                                    continue
                            rr["shift"] = "休"
                            changed = True
                            break
                if not changed:
                    break
        except Exception:
            pass
    for r in rows:
        p = p_by_id.get(r["person_id"])
        r["tentative"] = 0
        if p is None:
            continue
        if (p["category"] == "医生" and r["shift"] == "手术日") or (p["category"] == "医助" and r["shift"] == "跟台"):
            r["tentative"] = 1
    return rows


def seed_current_period(conn, persons, now):
    """在当前连接内预置「当前双周周期」为已发布正式排班（干净基线，tentative=0）。返回插入行数。"""
    pk = period_key_for(date.today())
    exists = conn.execute("SELECT 1 FROM bw_periods WHERE period_key=?", (pk,)).fetchone()
    if exists is not None:
        return 0
    info = period_info(pk)
    rows = generate_baseline_rows(pk, persons)
    conn.execute(
        "INSERT INTO bw_periods (period_key, start_date, end_date, status, doc_approved, doc_by, doc_at, doc_opinion, "
        "nurse_approved, nurse_by, nurse_at, nurse_opinion, wk1_surgery_confirmed, wk1_confirmed_by, wk1_confirmed_at, "
        "wk2_surgery_confirmed, wk2_confirmed_by, wk2_confirmed_at, created_by, created_at, submitted_by, submitted_at, "
        "published_by, published_at, reject_reason, reject_by, note) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (pk, info["start_date"], info["end_date"], "已发布", 1, "系统初始化", now, "初始化自动确认",
         1, "系统初始化", now, "初始化自动确认", 1, "系统初始化", now,
         1, "系统初始化", now, "系统初始化", now, "系统初始化", now,
         "系统初始化", now, "", "", "初始化预置：当前双周周期正式排班（干净基线）"))
    conn.executemany(
        "INSERT INTO bw_rows (period_key, person_id, work_date, shift, group_name, tentative) VALUES (?,?,?,?,?,?)",
        [(pk, r["person_id"], r["work_date"], r["shift"], r["group_name"], 0) for r in rows])
    return len(rows)


# ---------------------------------------------------------------------------
# 草稿生成 / 提交审核 / 双签 / 手术确认
# ---------------------------------------------------------------------------
def generate_draft(period_key, operator):
    if not is_valid_period_key(period_key):
        return {"ok": False, "msg": INVALID_PERIOD_MSG}
    meta = get_period(period_key)
    if meta is not None and meta["status"] in ("待审核", "已发布"):
        return {"ok": False, "msg": "该周期已处于「%s」状态，不能重新生成（请先驳回或选择其他周期）。" % meta["status"]}
    with db.db() as conn:
        pending = conn.execute("SELECT COUNT(*) FROM substitution_gaps WHERE scope='双周' AND period_key=? AND status='待替班'",
                               (period_key,)).fetchone()[0]
    if pending > 0:
        return {"ok": False, "msg": "该周期存在 %d 个待替班缺口，请先完成替班后再重新生成。" % pending}
    persons = db.get_persons()
    rows = generate_baseline_rows(period_key, persons)
    info = period_info(period_key)
    # ---- 排班智能体：按「排班前人员情况」事前登记规避 + 自动重排（写库前，仅修改内存 rows 副本）----
    preplan_info = {"applied": [], "applied_count": 0, "person_days": 0, "repairs": [],
                    "repairs_count": 0, "residual_violations": []}
    try:
        import preplan as pp
        rows, applied, conditioned = pp.apply_to_rows(rows, info["start_date"], info["end_date"], persons)
        sur_notes, sur_applied = apply_surgery_plan_to_rows(rows, info["start_date"], info["end_date"], persons, conditioned)
        rp = pp.repair_period_rows(period_key, rows, persons, rules.get_config(), conditioned)
        repairs = rp.get("repairs") or []
        residual = rp.get("violations") or []
        preplan_info = {
            "applied": applied, "applied_count": len(applied),
            "person_days": sum(int(a.get("overlap_days") or 0) for a in applied),
            "repairs": repairs, "repairs_count": len(repairs),
            "residual_violations": residual,
            "surgery_applied": sur_applied, "surgery_count": len(sur_applied), "surgery_notes": sur_notes,
        }
    except Exception as e:
        preplan_info["error"] = str(e)
    now = db.now_str()
    replaced = meta is not None
    with db.db() as conn:
        conn.execute("DELETE FROM bw_rows WHERE period_key=?", (period_key,))
        conn.execute("DELETE FROM substitution_gaps WHERE scope='双周' AND period_key=?", (period_key,))
        if meta is None:
            conn.execute(
                "INSERT INTO bw_periods (period_key, start_date, end_date, status, doc_approved, nurse_approved, "
                "wk1_surgery_confirmed, wk2_surgery_confirmed, created_by, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (period_key, info["start_date"], info["end_date"], "草稿", 0, 0, 0, 0, operator, now))
        else:
            conn.execute(
                "UPDATE bw_periods SET status='草稿', doc_approved=0, doc_by='', doc_at='', doc_opinion='', "
                "nurse_approved=0, nurse_by='', nurse_at='', nurse_opinion='', wk1_surgery_confirmed=0, wk1_confirmed_by='', "
                "wk1_confirmed_at='', wk2_surgery_confirmed=0, wk2_confirmed_by='', wk2_confirmed_at='', created_by=?, created_at=?, "
                "submitted_by='', submitted_at='', published_by='', published_at='', reject_reason='', reject_by='', "
                "doc_submitted_by='', doc_submitted_at='', nurse_submitted_by='', nurse_submitted_at='', "
                "start_date=?, end_date=? WHERE period_key=?",
                (operator, now, info["start_date"], info["end_date"], period_key))
        conn.executemany(
            "INSERT INTO bw_rows (period_key, person_id, work_date, shift, group_name, tentative) VALUES (?,?,?,?,?,?)",
            [(period_key, r["person_id"], r["work_date"], r["shift"], r["group_name"], r["tentative"]) for r in rows])
        conn.execute("DELETE FROM bw_confirmations WHERE period_key=?", (period_key,))
        _pids = sorted(set(r["person_id"] for r in rows))
        conn.executemany(
            "INSERT OR REPLACE INTO bw_confirmations (period_key, person_id, status, note, updated_at) VALUES (?,?,?,?,?)",
            [(period_key, _pid, "待确认", "", now) for _pid in _pids])
        tent_n = len([r for r in rows if r["tentative"]])
        pp_prefix = "排班智能体：按事前登记规避 %d 条 / %d 人天；自动重排 %d 处；剩余违规 %d 处；" % (
            preplan_info["applied_count"], preplan_info["person_days"], preplan_info["repairs_count"],
            len(preplan_info["residual_violations"]))
        db.add_log(operator, "排班", "替换双周排班草稿" if replaced else "生成双周排班草稿",
                   target="双周周期 %s ~ %s" % (info["start_date"], info["end_date"]),
                   new_value="共 %d 条排班（手术/跟台 %d 条待确认）" % (len(rows), tent_n),
                   detail=pp_prefix + "门诊整期随草稿锁定；手术/跟台为待确认（第1周开始前7天起、第2周开始前7天即周期开始日起由科主任确认）；不含预设演示违规",
                   conn=conn)
        if preplan_info.get("surgery_count"):
            db.add_log(operator, "排班", "应用手术排台表",
                       target="双周周期 %s ~ %s" % (info["start_date"], info["end_date"]),
                       new_value="应用手术排台 %d 处" % preplan_info.get("surgery_count", 0),
                       detail="；".join(preplan_info.get("surgery_notes") or [])[:2000] or "按上传手术排台表置手术日", conn=conn)
        if preplan_info["applied_count"] or preplan_info["repairs_count"]:
            desc = []
            for a in preplan_info["applied"]:
                desc.append("%s %s %s（%d 天）" % (
                    a["person_name"], a["reason_type"], "、".join(rules.fmt_md(x) for x in a.get("overlap_dates", [])),
                    int(a.get("overlap_days") or 0)))
            desc.extend(preplan_info["repairs"])
            db.add_log(operator, "排班前情况", "排班智能体规避与重排", target="双周周期 %s" % period_key,
                       new_value="规避 %d 条 / %d 人天；自动重排 %d 处；剩余违规 %d 处" % (
                           preplan_info["applied_count"], preplan_info["person_days"], preplan_info["repairs_count"],
                           len(preplan_info["residual_violations"])),
                       detail="；".join(desc)[:2000], conn=conn)
    return {"ok": True, "row_count": len(rows), "replaced": replaced, "msg": "", "preplan": preplan_info}


def submit_review(period_key, operator):
    if not is_valid_period_key(period_key):
        return {"ok": False, "msg": INVALID_PERIOD_MSG}
    meta = get_period(period_key)
    if meta is None:
        return {"ok": False, "msg": "该周期尚未生成双周排班草稿。"}
    if meta["status"] not in ("草稿", "已驳回"):
        return {"ok": False, "msg": "当前状态为「%s」，不能提交审核。" % meta["status"]}
    rows = get_period_rows(period_key)
    if not rows:
        return {"ok": False, "msg": "该周期暂无排班行，无法提交审核。"}
    now = db.now_str()
    target = "双周周期 %s ~ %s" % (meta["start_date"], meta["end_date"])
    with db.db() as conn:
        conn.execute(
            "UPDATE bw_periods SET status='待审核', doc_approved=0, doc_by='', doc_at='', doc_opinion='', "
            "nurse_approved=0, nurse_by='', nurse_at='', nurse_opinion='', submitted_by=?, submitted_at=?, "
            "doc_submitted_by=?, doc_submitted_at=?, nurse_submitted_by=?, nurse_submitted_at=?, "
            "reject_reason='', reject_by='' WHERE period_key=?", (operator, now, operator, now, operator, now, period_key))
        db.add_log(operator, "排班", "提交双周排班审核", target=target, old_value=meta["status"], new_value="待审核",
                   detail="须科主任（医生排班）与护士长（护理排班）双签确认后生成正式排班表", conn=conn)
    return {"ok": True}


def sign_period(period_key, role, approve, opinion, operator):
    opinion = (opinion or "").strip()
    if role not in ("科主任", "护士长"):
        return {"ok": False, "msg": "审核角色无效。"}
    if operator != role:
        return {"ok": False, "msg": "须由%s审核。" % role}
    if not is_valid_period_key(period_key):
        return {"ok": False, "msg": INVALID_PERIOD_MSG}
    meta = get_period(period_key)
    if meta is None:
        return {"ok": False, "msg": "双周周期不存在。"}
    if meta["status"] != "待审核":
        return {"ok": False, "msg": "当前状态为「%s」，不能审核（须为待审核）。" % meta["status"]}
    _sub_doc = (meta.get("doc_submitted_by") or "").strip()
    _sub_nurse = (meta.get("nurse_submitted_by") or "").strip()
    if (_sub_doc or _sub_nurse):
        if role == "科主任" and not _sub_doc:
            return {"ok": False, "msg": "医生/医助排班尚未由副主任医师提交审核。"}
        if role == "护士长" and not _sub_nurse:
            return {"ok": False, "msg": "护理排班尚未由 N3 提交审核。"}
    now = db.now_str()
    target = "双周周期 %s ~ %s" % (meta["start_date"], meta["end_date"])
    with db.db() as conn:
        if not approve:
            if not opinion:
                return {"ok": False, "msg": "驳回必须填写审核意见。"}
            conn.execute(
                "UPDATE bw_periods SET status='已驳回', reject_reason=?, reject_by=?, doc_approved=0, doc_by='', doc_at='', doc_opinion='', "
                "nurse_approved=0, nurse_by='', nurse_at='', nurse_opinion='' WHERE period_key=?", (opinion, role, period_key))
            db.add_log(operator, "排班", "驳回双周排班（%s）" % role, target=target, old_value="待审核", new_value="已驳回",
                       reason=opinion, conn=conn)
            return {"ok": True, "status": "已驳回", "published": False}
        if role == "科主任":
            conn.execute("UPDATE bw_periods SET doc_approved=1, doc_by=?, doc_at=?, doc_opinion=? WHERE period_key=?",
                         (role, now, opinion, period_key))
        else:
            conn.execute("UPDATE bw_periods SET nurse_approved=1, nurse_by=?, nurse_at=?, nurse_opinion=? WHERE period_key=?",
                         (role, now, opinion, period_key))
        m2 = dict(conn.execute("SELECT * FROM bw_periods WHERE period_key=?", (period_key,)).fetchone())
        both = int(m2.get("doc_approved") or 0) == 1 and int(m2.get("nurse_approved") or 0) == 1
        act = "科主任确认医生排班" if role == "科主任" else "护士长确认护理排班"
        db.add_log(operator, "排班", act, target=target, old_value="待审核",
                   new_value=("%s已签（双签完成）" if both else "%s已签（待另一方签署）") % role,
                   reason=opinion, conn=conn)
        if both:
            conn.execute("UPDATE bw_periods SET status='已发布', published_at=?, published_by=? WHERE period_key=?",
                         (now, "科主任、护士长（双签）", period_key))
            db.add_log(operator, "排班", "双签完成，生成正式双周排班表", target=target, old_value="待审核", new_value="已发布",
                       detail="科主任 %s（%s）与护士长 %s（%s）双签通过，正式排班表已生成" % (
                           m2.get("doc_by") or "", m2.get("doc_at") or "", m2.get("nurse_by") or "", m2.get("nurse_at") or ""),
                       conn=conn)
    return {"ok": True, "status": "已发布" if both else "待审核", "published": both}


def confirm_week_surgery(period_key, week_no, operator):
    if operator != "科主任":
        return {"ok": False, "msg": "手术日程须由科主任确认。"}
    if week_no not in (1, 2):
        return {"ok": False, "msg": "周次无效。"}
    if not is_valid_period_key(period_key):
        return {"ok": False, "msg": INVALID_PERIOD_MSG}
    meta = get_period(period_key)
    if meta is None:
        return {"ok": False, "msg": "双周周期不存在。"}
    if meta["status"] == "已驳回":
        return {"ok": False, "msg": "该周期已驳回，不能确认手术日程。"}
    info = period_info(period_key)
    wk_start = info["wk1_start"] if week_no == 1 else info["wk2_start"]
    wk_end = info["wk1_end"] if week_no == 1 else info["wk2_end"]
    confirm_from = info["wk1_confirm_from"] if week_no == 1 else info["wk2_confirm_from"]
    flag = meta.get("wk1_surgery_confirmed") if week_no == 1 else meta.get("wk2_surgery_confirmed")
    if int(flag or 0) == 1:
        return {"ok": False, "msg": "第%d周手术日程已确认。" % week_no}
    if date.today().isoformat() < confirm_from:
        return {"ok": False, "msg": "第%d周手术日程须于 %s 起（提前 1 周）确认。" % (week_no, confirm_from)}
    now = db.now_str()
    target = "双周周期 %s ~ %s · 第%d周（%s ~ %s）" % (info["start_date"], info["end_date"], week_no, wk_start, wk_end)
    with db.db() as conn:
        n = conn.execute("SELECT COUNT(*) FROM bw_rows WHERE period_key=? AND work_date BETWEEN ? AND ? AND tentative=1",
                         (period_key, wk_start, wk_end)).fetchone()[0]
        conn.execute("UPDATE bw_rows SET tentative=0 WHERE period_key=? AND work_date BETWEEN ? AND ? AND tentative=1",
                     (period_key, wk_start, wk_end))
        if week_no == 1:
            conn.execute("UPDATE bw_periods SET wk1_surgery_confirmed=1, wk1_confirmed_by=?, wk1_confirmed_at=? WHERE period_key=?",
                         (operator, now, period_key))
        else:
            conn.execute("UPDATE bw_periods SET wk2_surgery_confirmed=1, wk2_confirmed_by=?, wk2_confirmed_at=? WHERE period_key=?",
                         (operator, now, period_key))
        db.add_log(operator, "排班", "确认双周第%d周手术日程" % week_no, target=target,
                   old_value="待确认", new_value="已确认（%d 条手术/跟台）" % int(n or 0),
                   detail="确认窗口：%s 起（第%d周开始前 7 天）" % (confirm_from, week_no), conn=conn)
    return {"ok": True, "confirmed_rows": int(n or 0)}


# ---------------------------------------------------------------------------
# 双周人工修改（仅科主任 / 护士长；校验 + 强制理由 + 留痕）
# ---------------------------------------------------------------------------
def _person_allowed_shifts(person):
    cat = person.get("category") if person else ""
    if cat == "医生":
        return list(rules.DOCTOR_SHIFTS)
    if cat == "护士":
        return list(rules.NURSE_SHIFTS)
    return list(rules.ASSISTANT_SHIFTS)


def build_edited_rows(period_key, person_id, work_date, new_shift):
    """返回将指定人员/日期班次改为 new_shift（tentative=0）后的行副本。"""
    rows = [dict(r) for r in get_period_rows(period_key)]
    for r in rows:
        if r["person_id"] == person_id and r["work_date"] == work_date:
            r["shift"] = new_shift
            r["tentative"] = 0
            break
    return rows


def preview_manual_edit(period_key, person_id, work_date, new_shift):
    """人工修改预演：校验修改前后违规差异（不写库）。"""
    if not is_valid_period_key(period_key):
        return {"ok": False, "msg": INVALID_PERIOD_MSG}
    meta = get_period(period_key)
    if meta is None:
        return {"ok": False, "msg": "双周周期不存在。"}
    person = db.get_person(person_id)
    if person is None:
        return {"ok": False, "msg": "人员不存在。"}
    if person.get("status") != "在岗":
        return {"ok": False, "msg": "%s 当前状态为「%s」，不参与双周排班。" % (person["name"], person.get("status") or "")}
    if work_date not in period_dates(period_key):
        return {"ok": False, "msg": "日期不在该双周周期内。"}
    if new_shift not in _person_allowed_shifts(person):
        return {"ok": False, "msg": "新班次不适用于该人员类别。"}
    rows = get_period_rows(period_key)
    row = rows_lookup(rows).get((person_id, work_date))
    if row is None:
        return {"ok": False, "msg": "未找到该人员当日排班记录。"}
    old_shift = row["shift"]
    if old_shift == new_shift:
        return {"ok": False, "msg": "新班次与当前班次相同，无需修改。"}
    persons = db.get_persons()
    cfg = rules.get_config()
    before = validate_period(period_key, rows, persons, cfg)
    after_rows = build_edited_rows(period_key, person_id, work_date, new_shift)
    after = validate_period(period_key, after_rows, persons, cfg)
    relevant = rules.diff_violations(before, after, [(person_id, work_date)])
    after_sigs = set(v["signature"] for v in after)
    resolved = [v for v in before if v["signature"] not in after_sigs]
    return {
        "ok": True, "person": person, "work_date": work_date, "old_shift": old_shift,
        "old_group": row.get("group_name") or "", "new_shift": new_shift,
        "relevant": relevant, "resolved": resolved,
        "before_count": len(before), "after_count": len(after), "status": meta["status"],
    }


def apply_manual_edit(period_key, person_id, work_date, new_shift, operator, forced=False, reason=""):
    """人工修改双周排班单元格：仅科主任/护士长；有新增违规须强制并填写理由；写审计日志。"""
    if operator not in ("科主任", "护士长"):
        return {"ok": False, "msg": "仅科主任或护士长可人工修改双周排班。"}
    reason = (reason or "").strip()
    pv = preview_manual_edit(period_key, person_id, work_date, new_shift)
    if not pv.get("ok"):
        return pv
    relevant = pv["relevant"]
    if relevant and not forced:
        return {"ok": False, "msg": "修改后将产生 %d 条违规（%s）；如确认修改须填写理由强制保存。" % (
            len(relevant), relevant[0]["message"])}
    if relevant and not reason:
        return {"ok": False, "msg": "强制修改双周排班必须填写理由。"}
    forced_actual = bool(relevant)
    info = period_info(period_key)
    person = pv["person"]
    vsum = "；".join(v["message"] for v in relevant)
    with db.db() as conn:
        conn.execute("UPDATE bw_rows SET shift=?, tentative=0 WHERE period_key=? AND person_id=? AND work_date=?",
                     (new_shift, period_key, person_id, work_date))
        db.add_log(operator, "排班", "双周排班人工修改（强制）" if forced_actual else "双周排班人工修改",
                   target="%s · 双周周期 %s ~ %s" % (person["name"], info["start_date"], info["end_date"]),
                   old_value=pv["old_shift"], new_value=new_shift, forced=forced_actual, reason=reason,
                   detail="%s %s；%s（周期状态：%s）" % (
                       rules.fmt_md(work_date), vsum if vsum else "校验通过，无新增违规",
                       "强制保存" if forced_actual else "校验通过保存", pv.get("status") or ""), conn=conn)
    return {"ok": True, "old": pv["old_shift"], "new": new_shift, "forced": forced_actual,
            "relevant": relevant, "resolved": pv["resolved"],
            "before_count": pv["before_count"], "after_count": pv["after_count"]}


# ---------------------------------------------------------------------------
# 校验（14 天周期，口径同 rules.validate_schedule）
# ---------------------------------------------------------------------------
def validate_period(period_key, rows, persons, config):
    if not is_valid_period_key(period_key):
        return []
    date_strs = period_dates(period_key)
    last_day = date_strs[-1]
    exempt = set()
    try:
        import preplan as _pp
        exempt = _pp.exempt_cells(date_strs[0], last_day)
    except Exception:
        exempt = set()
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
            "rule": rule, "rule_name": rule_name, "person_id": pid, "person_name": pname,
            "dates": sorted(dlist), "date": anchor, "message": msg, "signature": sig,
            "forced": False, "forced_reason": "", "forced_by": "", "forced_at": "",
        })

    def state_of(pid, ds):
        r = lookup.get((pid, ds))
        return r["shift"] if r is not None else None

    max_streak = int(config.get("max_night_streak", 2))
    rest_after = bool(config.get("rest_after_night", True))
    hours_limit = int(config.get("weekly_hours_limit", 50))

    for p in persons:
        if p["status"] != "在岗":
            continue
        pid = p["id"]
        cat = p["category"]
        if not any(r["person_id"] == pid for r in rows):
            continue
        night_states = rules.NIGHT_STATES.get(cat)
        if night_states:
            run = []

            def close_run(run_dates):
                if not run_dates:
                    return
                if len(run_dates) > max_streak:
                    add("max_night_streak", "连续夜班超限", pid, run_dates, run_dates[-1],
                        "%s %s 连续夜班 %d 个，超过上限 %d 个" % (p["name"], rules.fmt_range(run_dates), len(run_dates), max_streak))
                if rest_after:
                    end_d = db.parse_date(run_dates[-1])
                    next_d = end_d + timedelta(days=1)
                    if next_d.isoformat() <= last_day:
                        ns = state_of(pid, next_d.isoformat())
                        if ns is not None and ns != "休":
                            add("rest_after_night", "夜班后未休息", pid, [next_d.isoformat()], next_d.isoformat(),
                                "%s %s 夜班结束后，次日（%s）未排休（当前：%s）" % (
                                    p["name"], rules.fmt_range(run_dates), rules.fmt_md(next_d.isoformat()), ns))

            for ds in date_strs:
                st = state_of(pid, ds)
                if st in night_states:
                    run.append(ds)
                else:
                    close_run(run)
                    run = []
            close_run(run)

        weeks = {}
        for ds in date_strs:
            st = state_of(pid, ds)
            if st is None or st == "休":
                continue
            d = db.parse_date(ds)
            monday = (d - timedelta(days=d.weekday())).isoformat()
            weeks.setdefault(monday, []).append(ds)
        for monday, wdates in weeks.items():
            hours = len(wdates) * rules.SHIFT_WORK_HOURS
            if hours > hours_limit:
                anchor = max(wdates)
                mon = db.parse_date(monday)
                sun = mon + timedelta(days=6)
                add("weekly_hours_limit", "周工时超限", pid, [anchor], anchor,
                    "%s %s–%s 周工时 %dh（%d 班×8h），超过上限 %dh" % (
                        p["name"], rules.fmt_md(monday), rules.fmt_md(sun.isoformat()), hours, len(wdates), hours_limit))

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
                    if rules.level_rank(p.get("nurse_level")) >= 2:
                        ok = True
                        break
                if not ok:
                    add("n2_daily_coverage", "N2+ 每日覆盖不足", None, [ds], ds,
                        "%s %s 当日无 N2 及以上护士在岗" % (g, rules.fmt_md(ds)),
                        sig="n2_daily_coverage|0|%s|%s" % (ds, g))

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
                if p2 is not None and p2["category"] == "护士" and rules.level_rank(p2.get("nurse_level")) >= 2:
                    has_teacher = True
                    break
            if not has_teacher:
                add("n0_night_needs_n2", "N0 夜班无 N2+ 带教", p["id"], [ds], ds,
                    "%s %s 单独值 N 班，%s 当晚无 N2 及以上护士同上 N 班带教" % (p["name"], rules.fmt_md(ds), g))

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
                    if p2 is not None and p2["category"] == "医生" and p2["status"] == "在岗" and rules.title_rank(p2.get("title")) >= 2:
                        if need_second == "急诊夜班·二线" and not rules.has_emergency_surgery_ability(p2):
                            continue
                        has_second = True
                        break
                if not has_second:
                    add("sun_needs_second_line", "夜班一线无二线听班", p["id"], [ds], ds,
                        "%s %s 排「%s」，当日无「%s」听班（不单独值夜班一线）" % (p["name"], rules.fmt_md(ds), st, need_second))

    # ---- 医生班种层级资格 ----
    for r in rows:
        sh = r.get("shift") or ""
        if sh not in rules.DOCTOR_FIRST_LINE_SHIFTS and sh not in rules.DOCTOR_SECOND_LINE_SHIFTS:
            continue
        p = person_by_id.get(r.get("person_id"))
        if p is None or p.get("category") != "医生" or p.get("status") != "在岗":
            continue
        ds = r["work_date"]
        if sh in rules.DOCTOR_FIRST_LINE_SHIFTS and (p.get("title") or "") != "住院医师":
            add("doctor_first_line_qualification", "一线班资格不符", p["id"], [ds], ds,
                "%s %s 排「%s」：一线班由住院医师执行（现职称 %s）" % (p["name"], rules.fmt_md(ds), sh, p.get("title") or "—"))
        if sh in rules.DOCTOR_SECOND_LINE_SHIFTS and rules.title_rank(p.get("title") or "") < 2:
            add("doctor_second_line_qualification", "二线班资格不符", p["id"], [ds], ds,
                "%s %s 排「%s」：二线班须主治及以上（现职称 %s）" % (p["name"], rules.fmt_md(ds), sh, p.get("title") or "—"))
        if sh == "急诊夜班·二线" and not rules.has_emergency_surgery_ability(p):
            add("emergency_night_qualification", "急诊夜班二线资格不符", p["id"], [ds], ds,
                "%s %s 排「急诊夜班·二线」：须主治及以上且具备急诊手术能力" % (p["name"], rules.fmt_md(ds)))

    if config.get("surgery_clinic_mutex", True):
        for r in rows:
            if r["shift"] != rules.CONFLICT_SHIFT:
                continue
            p = person_by_id.get(r["person_id"])
            if p is None or p["category"] != "医生" or p["status"] != "在岗":
                continue
            ds = r["work_date"]
            add("surgery_clinic_mutex", "手术日/门诊日冲突", p["id"], [ds], ds,
                "%s %s 同时排「手术日」与「门诊日」，违反手术日/门诊日互斥规则" % (p["name"], rules.fmt_md(ds)))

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
                # 事前登记豁免：被有效登记覆盖的 (医助, 日期) 跳过跟随规则校验（登记日由排班智能体置休）
                if (p["id"], ds) in exempt:
                    continue
                expect = rules.expected_assistant_shift(ft, ds, rows, persons)
                if actual != expect:
                    add("assistant_follow", "医助跟随不符", p["id"], [ds], ds,
                        "%s %s 排班为「%s」，按跟随对象「%s」当日手术/门诊情况应排「%s」" % (
                            p["name"], rules.fmt_md(ds), actual, ft, expect))

    if config.get("support_excluded", True):
        for p in persons:
            if p["status"] != "支援中":
                continue
            for r in rows:
                if r["person_id"] == p["id"] and r["shift"] != "休":
                    ds = r["work_date"]
                    add("support_excluded", "支援中人员被排班", p["id"], [ds], ds,
                        "%s 处于支援中状态，不应排班（%s 排「%s」）" % (p["name"], rules.fmt_md(ds), r["shift"]))

    violations.sort(key=lambda v: (v["date"], v["rule"], v["person_id"] if v["person_id"] is not None else 0))
    return violations


# ---------------------------------------------------------------------------
# 双周替班（供 leave.py 委托；基于 substitution_gaps scope='双周'）
# ---------------------------------------------------------------------------
def _week_of(dstr):
    d = db.parse_date(dstr)
    monday = d - timedelta(days=d.weekday())
    return monday.isoformat(), (monday + timedelta(days=6)).isoformat()


def _weekly_night_count(person_id, rows, dstr, category):
    night_states = rules.NIGHT_STATES.get(category, set())
    mon, sun = _week_of(dstr)
    cnt = 0
    for r in rows:
        if r["person_id"] == person_id and mon <= r["work_date"] <= sun and r["shift"] in night_states:
            cnt += 1
    return cnt


def _gap_row(gap_id):
    with db.db() as conn:
        r = conn.execute("SELECT * FROM substitution_gaps WHERE id=?", (gap_id,)).fetchone()
        return dict(r) if r else None


def _required_role(orig):
    return "护士长" if orig is not None and orig.get("category") == "护士" else "科主任"


def recommend_substitutes(gap, cfg=None):
    if not is_valid_period_key((gap or {}).get("period_key") or ""):
        return []
    if cfg is None:
        cfg = rules.get_config()
    persons = db.get_persons()
    p_by_id = {p["id"]: p for p in persons}
    orig = p_by_id.get(gap["person_id"])
    if orig is None:
        return []
    rows = get_period_rows(gap["period_key"])
    lk = rows_lookup(rows)
    limit = int(cfg.get("substitute_weekly_night_limit", 3))
    mode = cfg.get("substitute_level_mode", "N2+")
    is_night_gap = gap["shift"] in ({"N"} | set(rules.NIGHT_STATES.get("医生") or set()) | {"一线", "二线"})
    recommended = []
    for p in persons:
        if p["id"] == gap["person_id"] or p["status"] != "在岗":
            continue
        if p["category"] != orig["category"]:
            continue
        r = lk.get((p["id"], gap["gap_date"]))
        cur = r["shift"] if r else None
        if cur != "休":
            continue
        level_ok = True
        level_desc = ""
        if p["category"] == "护士":
            if mode == "N2+":
                level_ok = rules.level_rank(p.get("nurse_level")) >= 2
                level_desc = "%s（≥N2）" % (p.get("nurse_level") or "")
            else:
                level_ok = rules.level_rank(p.get("nurse_level")) >= rules.level_rank(orig.get("nurse_level"))
                level_desc = "%s（≥%s）" % (p.get("nurse_level") or "", orig.get("nurse_level") or "")
        elif p["category"] == "医生":
            if gap["shift"] in rules.DOCTOR_FIRST_LINE_SHIFTS or gap["shift"] == "一线":
                level_ok = (p.get("title") or "") == "住院医师"
                level_desc = "%s（住院医师）" % (p.get("title") or "")
            elif gap["shift"] in rules.DOCTOR_SECOND_LINE_SHIFTS or gap["shift"] == "二线":
                level_ok = rules.title_rank(p.get("title")) >= 2
                if gap["shift"] == "急诊夜班·二线" and not rules.has_emergency_surgery_ability(p):
                    level_ok = False
                level_desc = "%s（主治及以上%s）" % (p.get("title"), "，具备急诊手术能力" if gap["shift"] == "急诊夜班·二线" else "")
            else:
                level_desc = p.get("title") or ""
            if gap["shift"] == "一线" and p.get("needs_backup"):
                level_ok = False
        if not level_ok:
            continue
        wn = _weekly_night_count(p["id"], rows, gap["gap_date"], p["category"])
        if is_night_gap:
            if wn + 1 > limit:
                continue
            night_desc = "本周夜班 %d 个，替班后 %d 个（≤%d）" % (wn, wn + 1, limit)
        else:
            if wn > limit:
                continue
            night_desc = "本周夜班 %d 个（≤%d）" % (wn, limit)
        reason = "当日已排休；%s；%s" % (level_desc, night_desc)
        recommended.append({"person": p, "reason": reason, "weekly_nights": wn, "current_shift": cur})
    return recommended


def candidates_for_gap(gap):
    if not is_valid_period_key((gap or {}).get("period_key") or ""):
        return []
    persons = db.get_persons()
    orig = db.get_person(gap["person_id"])
    rows = get_period_rows(gap["period_key"])
    lk = rows_lookup(rows)
    rec_ids = set(x["person"]["id"] for x in recommend_substitutes(gap))
    res = []
    if orig is None:
        return res
    for p in persons:
        if p["id"] == gap["person_id"] or p["status"] != "在岗" or p["category"] != orig["category"]:
            continue
        r = lk.get((p["id"], gap["gap_date"]))
        res.append({"person": p, "shift": r["shift"] if r else "休", "group_name": r["group_name"] if r else "",
                    "recommended": p["id"] in rec_ids})
    return res


def preview_substitution(gap, recipient_id):
    if gap is None:
        return {"ok": False, "msg": "替班缺口不存在。"}
    if not is_valid_period_key(gap.get("period_key") or ""):
        return {"ok": False, "msg": INVALID_PERIOD_MSG}
    if gap.get("status") != "待替班":
        return {"ok": False, "msg": "该缺口已补齐。"}
    rec = db.get_person(recipient_id)
    orig = db.get_person(gap["person_id"])
    if rec is None or orig is None:
        return {"ok": False, "msg": "人员不存在。"}
    if rec["id"] == orig["id"]:
        return {"ok": False, "msg": "不能指定请假本人替班。"}
    if rec["category"] != orig["category"]:
        return {"ok": False, "msg": "仅支持同类别人员替班。"}
    if rec["status"] != "在岗":
        return {"ok": False, "msg": "%s 当前状态为「%s」，不能替班。" % (rec["name"], rec["status"])}
    period_key = gap["period_key"]
    before_rows = get_period_rows(period_key)
    persons = db.get_persons()
    cfg = rules.get_config()
    lk = rows_lookup(before_rows)
    orig_row = lk.get((orig["id"], gap["gap_date"]))
    rec_row = lk.get((rec["id"], gap["gap_date"]))
    old_orig = orig_row["shift"] if orig_row else "休"
    old_orig_group = (orig_row["group_name"] if orig_row else gap["group_name"]) or gap["group_name"]
    old_rec = rec_row["shift"] if rec_row else "休"
    old_rec_group = (rec_row["group_name"] if rec_row else (rec.get("group_name") or "")) or (rec.get("group_name") or "")
    before = validate_period(period_key, before_rows, persons, cfg)
    after_rows = [dict(r) for r in before_rows]

    def _set_row(pid, wd, shift, group):
        for r in after_rows:
            if r["person_id"] == pid and r["work_date"] == wd:
                r["shift"] = shift
                r["group_name"] = group
                r["tentative"] = 0
                return
        after_rows.append({"person_id": pid, "work_date": wd, "shift": shift, "group_name": group, "tentative": 0})

    _set_row(orig["id"], gap["gap_date"], "休", old_orig_group)
    _set_row(rec["id"], gap["gap_date"], gap["shift"], gap["group_name"])
    after = validate_period(period_key, after_rows, persons, cfg)
    relevant = rules.diff_violations(before, after, [(orig["id"], gap["gap_date"]), (rec["id"], gap["gap_date"])])
    meta = get_period(period_key)
    return {
        "ok": True, "gap": gap, "orig": orig, "rec": rec,
        "orig_old": old_orig, "orig_old_group": old_orig_group,
        "rec_old": old_rec, "rec_old_group": old_rec_group,
        "new_shift": gap["shift"], "new_group": gap["group_name"],
        "relevant": relevant, "before_count": len(before), "after_count": len(after),
        "scope": "双周", "period_key": period_key,
        "schedule_status": (meta["status"] if meta else ""),
    }


def confirm_substitution(gap_id, recipient_id, mode, reason, forced, operator):
    reason = (reason or "").strip()
    gap = _gap_row(gap_id)
    if gap is None:
        return {"ok": False, "msg": "替班缺口不存在。"}
    if gap.get("scope") != "双周":
        return {"ok": False, "msg": "该缺口不是双周缺口。"}
    if gap.get("status") != "待替班":
        return {"ok": False, "msg": "该缺口已补齐。"}
    orig = db.get_person(gap["person_id"])
    if orig is None:
        return {"ok": False, "msg": "人员不存在。"}
    required_role = _required_role(orig)
    if operator != required_role:
        return {"ok": False, "msg": "须由%s审核确认" % required_role}
    pv = preview_substitution(gap, recipient_id)
    if not pv.get("ok"):
        return pv
    relevant = pv["relevant"]
    need_force = len(relevant) > 0
    if need_force and not forced:
        return {"ok": False, "msg": "预演校验存在违规，必须填写理由后强制确认。"}
    if need_force and not reason:
        return {"ok": False, "msg": "强制替班必须填写理由。"}
    forced_actual = need_force
    period_key = gap["period_key"]
    now = db.now_str()
    origp = pv["orig"]
    recp = pv["rec"]
    vsum = "；".join(v["message"] for v in relevant)
    sigs = json.dumps([v["signature"] for v in relevant], ensure_ascii=False)
    try:
        with db.db() as conn:
            g2 = conn.execute("SELECT * FROM substitution_gaps WHERE id=?", (gap_id,)).fetchone()
            if g2 is None or g2["status"] != "待替班":
                return {"ok": False, "msg": "该缺口已补齐或不存在。"}
            conn.execute("UPDATE bw_rows SET shift='休', tentative=0 WHERE period_key=? AND person_id=? AND work_date=?",
                         (period_key, origp["id"], gap["gap_date"]))
            cur = conn.execute("UPDATE bw_rows SET shift=?, group_name=?, tentative=0 WHERE period_key=? AND person_id=? AND work_date=?",
                               (gap["shift"], gap["group_name"], period_key, recp["id"], gap["gap_date"]))
            if cur.rowcount == 0:
                conn.execute("INSERT INTO bw_rows (period_key, person_id, work_date, shift, group_name, tentative) VALUES (?,?,?,?,?,0)",
                             (period_key, recp["id"], gap["gap_date"], gap["shift"], gap["group_name"]))
            for pid, old_s, new_s, old_g, new_g in [
                (origp["id"], pv["orig_old"], "休", pv["orig_old_group"], pv["orig_old_group"]),
                (recp["id"], pv["rec_old"], gap["shift"], pv["rec_old_group"], gap["group_name"]),
            ]:
                conn.execute(
                    "INSERT INTO schedule_changes (month, person_id, work_date, old_shift, new_shift, old_group, new_group, forced, reason, violation_summary, forced_rules, operator, source, created_at) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (period_key, pid, gap["gap_date"], old_s, new_s, old_g, new_g, 1 if forced_actual else 0, reason,
                     vsum, sigs, operator, "双周替班", now))
            conn.execute(
                "UPDATE substitution_gaps SET status='已补齐', filled_by=?, filled_time=?, fill_mode=?, fill_reason=?, fill_forced=?, operator=? WHERE id=?",
                (recp["id"], now, mode, reason, 1 if forced_actual else 0, operator, gap_id))
            detail = ("违规：" + vsum) if relevant else "校验通过，无新增违规"
            db.add_log(operator, "替班", "双周替班确认（强制）" if forced_actual else "双周替班确认",
                       target="双周周期 %s · %s %s 班（%s）" % (period_key, gap["gap_date"], gap["group_name"], gap["shift"]),
                       old_value="%s：%s（%s）；%s：原 %s（%s）" % (origp["name"], pv["orig_old"], pv["orig_old_group"], recp["name"], pv["rec_old"], pv["rec_old_group"]),
                       new_value="%s：休；%s：%s（%s，替班方式：%s）" % (origp["name"], recp["name"], gap["shift"], gap["group_name"], mode),
                       forced=forced_actual, reason=reason, detail=detail, conn=conn)
    except Exception as e:
        try:
            db.add_log(operator, "替班", "双周替班确认失败", target="双周周期 %s · %s" % (period_key, gap["gap_date"]),
                       new_value="写回失败（已回滚）", detail=str(e))
        except Exception:
            pass
        return {"ok": False, "msg": "双周替班写回失败，排班未变更：%s" % e, "relevant": relevant}
    # v0.58：替班确认后显式按最新正式排班（历史双周 bw_rows 优先于旧月度）重判双方考勤；失败明确报错并留痕
    try:
        import attendance as att_mod
        att_res = att_mod.rejudge_substitution(gap["gap_date"], [origp["id"], recp["id"]], operator)
    except Exception as e:
        att_res = {"ok": False, "msg": "替班考勤重判失败：%s" % e}
    if not att_res.get("ok"):
        try:
            db.add_log(operator, "考勤", "替班考勤重判失败", target="%s %s / %s" % (gap["gap_date"], origp["name"], recp["name"]),
                       new_value="排班与替班日志已写入，考勤重判失败", detail=att_res.get("msg") or "")
        except Exception:
            pass
        return {"ok": False, "msg": "替班排班已写回并留痕，但考勤重判失败：%s（请在考勤页重新判定）" % (att_res.get("msg") or ""),
                "forced": forced_actual, "relevant": relevant, "partial": True}
    return {"ok": True, "forced": forced_actual, "relevant": relevant, "attendance": att_res.get("results")}


# ---------------------------------------------------------------------------
# v0.42：角色分工（副主任医师 / N3）、个人确认、分管提交、改班申请、手术排台表上传
# ---------------------------------------------------------------------------
import io as _bw_io
import re as _bw_re
from datetime import datetime as _bw_datetime


def is_doc_scheduler_person(person):
    """医生/医助排班人：在岗且职称为副主任医师。"""
    return bool(person and person.get("status") == "在岗" and person.get("category") == "医生"
                and (person.get("title") or "") == "副主任医师")


def is_nurse_scheduler_person(person):
    """护理排班人：在岗且护士层级为 N3。"""
    return bool(person and person.get("status") == "在岗" and person.get("category") == "护士"
                and (person.get("nurse_level") or "") == "N3")


def ensure_confirmations(period_key):
    """确保该周期每位有排班行的在岗人员都有个人确认记录（默认待确认）。"""
    if not is_valid_period_key(period_key):
        return
    rows = get_period_rows(period_key)
    now = db.now_str()
    pids = sorted(set(r["person_id"] for r in rows))
    with db.db() as conn:
        for pid in pids:
            conn.execute(
                "INSERT OR IGNORE INTO bw_confirmations (period_key, person_id, status, note, updated_at) VALUES (?,?,?,?,?)",
                (period_key, pid, "待确认", "", now))


def get_confirmations(period_key):
    ensure_confirmations(period_key)
    with db.db() as conn:
        rows = db.rows_to_dicts(conn.execute(
            "SELECT c.*, p.name AS person_name, p.category, p.title, p.nurse_level, p.status AS person_status "
            "FROM bw_confirmations c JOIN persons p ON p.id=c.person_id WHERE c.period_key=? ORDER BY c.person_id",
            (period_key,)).fetchall())
    return rows


def side_confirm_status(period_key, side):
    """side: 'doc' = 医生+医助；'nurse' = 护士。返回 total/confirmed/pending/pending_names。"""
    confs = get_confirmations(period_key)
    staff = [r for r in confs if r.get("person_status") == "在岗"]
    if side == "doc":
        staff = [r for r in staff if r.get("category") in ("医生", "医助")]
    else:
        staff = [r for r in staff if r.get("category") == "护士"]
    confirmed = [r["person_name"] for r in staff if r.get("status") == "已确认"]
    pending = [r["person_name"] for r in staff if r.get("status") != "已确认"]
    return {"side": side, "total": len(staff), "confirmed": len(confirmed), "pending": len(pending),
            "confirmed_names": confirmed, "pending_names": pending, "all_confirmed": len(staff) > 0 and len(pending) == 0}


def confirm_own_schedule(period_key, person_id, actor_name, note=""):
    """个人确认本人排班：只能确认自己的排班。"""
    if not is_valid_period_key(period_key):
        return {"ok": False, "msg": INVALID_PERIOD_MSG}
    meta = get_period(period_key)
    if meta is None:
        return {"ok": False, "msg": "双周周期不存在。"}
    person = db.get_person(person_id)
    if person is None:
        return {"ok": False, "msg": "人员不存在。"}
    actor = db.get_person_by_name((actor_name or "").strip())
    if actor is None or actor["id"] != person["id"]:
        return {"ok": False, "msg": "只能确认本人的排班。"}
    row = rows_lookup(get_period_rows(period_key)).get((person_id, period_info(period_key)["start_date"]))
    # 以周期内任意一行判定是否有排班（支援中人员通常无行）
    any_row = any(r["person_id"] == person_id for r in get_period_rows(period_key))
    if not any_row:
        return {"ok": False, "msg": "%s 当前无排班记录（支援中/不在岗），无需确认。" % person["name"]}
    now = db.now_str()
    note = (note or "").strip()
    with db.db() as conn:
        conn.execute(
            "INSERT INTO bw_confirmations (period_key, person_id, status, note, updated_at) VALUES (?,?,?,?,?) "
            "ON CONFLICT(period_key, person_id) DO UPDATE SET status='已确认', note=excluded.note, updated_at=excluded.updated_at",
            (period_key, person_id, "已确认", note, now))
        info = period_info(period_key)
        db.add_log(person["name"], "排班", "确认个人双周排班",
                   target="%s · 双周周期 %s ~ %s" % (person["name"], info["start_date"], info["end_date"]),
                   old_value="待确认", new_value="已确认", reason=note or "本人确认排班无误", conn=conn)
    return {"ok": True, "status": "已确认", "at": now}


def submit_side(period_key, side, operator_name):
    """分管提交：side='doc' 须在岗副主任医师；side='nurse' 须在岗 N3；需该板块全部人员已确认。"""
    if side not in ("doc", "nurse"):
        return {"ok": False, "msg": "提交板块无效。"}
    if not is_valid_period_key(period_key):
        return {"ok": False, "msg": INVALID_PERIOD_MSG}
    meta = get_period(period_key)
    if meta is None:
        return {"ok": False, "msg": "双周周期不存在。"}
    if meta["status"] == "已发布":
        return {"ok": False, "msg": "该周期已发布，不能再次提交。"}
    if meta["status"] == "已驳回":
        return {"ok": False, "msg": "该周期已驳回，请重新生成草稿后再提交。"}
    p = db.get_person_by_name((operator_name or "").strip())
    if side == "doc":
        if not is_doc_scheduler_person(p):
            return {"ok": False, "msg": "医生/医助排班须由在岗副主任医师提交。"}
        if (meta.get("doc_submitted_by") or "").strip():
            return {"ok": False, "msg": "医生/医助排班已提交审核（%s）。" % meta.get("doc_submitted_by")}
    else:
        if not is_nurse_scheduler_person(p):
            return {"ok": False, "msg": "护理排班须由在岗 N3 护士提交。"}
        if (meta.get("nurse_submitted_by") or "").strip():
            return {"ok": False, "msg": "护理排班已提交审核（%s）。" % meta.get("nurse_submitted_by")}
    cs = side_confirm_status(period_key, side)
    if not cs["all_confirmed"]:
        return {"ok": False, "msg": "%s排班尚有 %d 人未确认（%s），全部确认后方可提交。" % (
            "医生/医助" if side == "doc" else "护理", cs["pending"], "、".join(cs["pending_names"][:8]))}
    now = db.now_str()
    info = period_info(period_key)
    target = "双周周期 %s ~ %s" % (info["start_date"], info["end_date"])
    with db.db() as conn:
        if side == "doc":
            conn.execute("UPDATE bw_periods SET doc_submitted_by=?, doc_submitted_at=?, status='待审核' WHERE period_key=?",
                         (p["name"], now, period_key))
            action = "副主任医师提交医生/医助排班审核"
        else:
            conn.execute("UPDATE bw_periods SET nurse_submitted_by=?, nurse_submitted_at=?, status='待审核' WHERE period_key=?",
                         (p["name"], now, period_key))
            action = "N3提交护理排班审核"
        db.add_log(p["name"], "排班", action, target=target, old_value=meta["status"], new_value="待审核",
                   detail="%s排班个人确认 %d/%d 全部完成" % ("医生/医助" if side == "doc" else "护理", cs["confirmed"], cs["total"]),
                   conn=conn)
    return {"ok": True, "side": side, "submitted_by": p["name"], "confirm": cs}


def list_change_requests(period_key=None, status=None, approver_role=None):
    sql = ("SELECT r.*, p.name AS person_name, p.category, p.group_name FROM bw_change_requests r "
           "JOIN persons p ON p.id=r.person_id WHERE 1=1")
    args = []
    if period_key:
        sql += " AND r.period_key=?"
        args.append(period_key)
    if status:
        sql += " AND r.status=?"
        args.append(status)
    if approver_role == "科主任":
        sql += " AND p.category IN ('医生','医助')"
    elif approver_role == "护士长":
        sql += " AND p.category='护士'"
    sql += " ORDER BY r.id DESC"
    with db.db() as conn:
        return db.rows_to_dicts(conn.execute(sql, args).fetchall())


def create_change_request(period_key, person_id, work_date, new_shift, reason, actor_name):
    if not is_valid_period_key(period_key):
        return {"ok": False, "msg": INVALID_PERIOD_MSG}
    meta = get_period(period_key)
    if meta is None:
        return {"ok": False, "msg": "双周周期不存在。"}
    reason = (reason or "").strip()
    if not reason:
        return {"ok": False, "msg": "请填写改班申请理由。"}
    person = db.get_person(person_id)
    if person is None:
        return {"ok": False, "msg": "人员不存在。"}
    actor = db.get_person_by_name((actor_name or "").strip())
    if actor is None or actor["id"] != person["id"]:
        return {"ok": False, "msg": "只能为本人申请改班。"}
    if work_date not in period_dates(period_key):
        return {"ok": False, "msg": "日期不在该双周周期内。"}
    row = rows_lookup(get_period_rows(period_key)).get((person_id, work_date))
    if row is None:
        return {"ok": False, "msg": "未找到本人当日排班记录。"}
    if new_shift not in _person_allowed_shifts(person):
        return {"ok": False, "msg": "申请班次不适用于本人类别。"}
    if new_shift == row["shift"]:
        return {"ok": False, "msg": "申请班次与当前班次相同，无需申请。"}
    now = db.now_str()
    info = period_info(period_key)
    with db.db() as conn:
        cur = conn.execute(
            "INSERT INTO bw_change_requests (period_key, person_id, work_date, current_shift, requested_shift, reason, status, created_at) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (period_key, person_id, work_date, row["shift"], new_shift, reason, "待审核", now))
        rid = cur.lastrowid
        db.add_log(person["name"], "排班", "申请改班",
                   target="%s · 双周周期 %s ~ %s · %s" % (person["name"], info["start_date"], info["end_date"], rules.fmt_md(work_date)),
                   old_value=row["shift"], new_value=new_shift, reason=reason, conn=conn)
    return {"ok": True, "id": rid, "status": "待审核"}


def review_change_request(req_id, approve, opinion, reviewer_role):
    if reviewer_role not in ("科主任", "护士长"):
        return {"ok": False, "msg": "仅科主任 / 护士长可审核改班申请。"}
    opinion = (opinion or "").strip()
    with db.db() as conn:
        req = conn.execute("SELECT * FROM bw_change_requests WHERE id=?", (req_id,)).fetchone()
    if req is None:
        return {"ok": False, "msg": "改班申请不存在。"}
    req = dict(req)
    if req.get("status") != "待审核":
        return {"ok": False, "msg": "该改班申请已处理（%s）。" % req.get("status")}
    person = db.get_person(req["person_id"])
    if person is None:
        return {"ok": False, "msg": "人员不存在。"}
    required_role = "科主任" if person.get("category") in ("医生", "医助") else "护士长"
    if reviewer_role != required_role:
        return {"ok": False, "msg": "该改班申请须由%s审核。" % required_role}
    if not approve and not opinion:
        return {"ok": False, "msg": "驳回改班申请必须填写审核意见。"}
    now = db.now_str()
    if approve:
        pv = preview_manual_edit(req["period_key"], req["person_id"], req["work_date"], req["requested_shift"])
        if not pv.get("ok"):
            return {"ok": False, "msg": pv.get("msg") or "无法批准该改班申请。"}
        relevant = pv.get("relevant") or []
        if relevant and not opinion:
            return {"ok": False, "msg": "批准该改班将产生 %d 条违规，必须填写审核意见作为强制理由。" % len(relevant)}
        res = apply_manual_edit(req["period_key"], req["person_id"], req["work_date"], req["requested_shift"],
                                reviewer_role, forced=bool(relevant), reason=opinion or "")
        if not res.get("ok"):
            return res
        new_status = "已通过"
    else:
        new_status = "已驳回"
    with db.db() as conn:
        conn.execute("UPDATE bw_change_requests SET status=?, reviewer=?, review_opinion=?, reviewed_at=? WHERE id=?",
                     (new_status, reviewer_role, opinion, now, req_id))
        info = period_info(req["period_key"])
        db.add_log(reviewer_role, "排班", "审核改班申请（%s）" % new_status,
                   target="%s · 双周周期 %s ~ %s · %s" % (person["name"], info["start_date"], info["end_date"], rules.fmt_md(req["work_date"])),
                   old_value=req["current_shift"], new_value=req["requested_shift"],
                   forced=bool(approve and (res.get("relevant") if approve else [])),
                   reason=opinion or "", detail="申请理由：%s" % (req.get("reason") or ""), conn=conn)
    return {"ok": True, "status": new_status, "forced": bool(approve and res.get("forced"))}


# ---------------- 手术排台表上传（Word / Excel / PDF） ----------------
_SURG_HEADER_ALIASES = {
    "date": {"日期", "手术日期", "排台日期", "date"},
    "group": {"医疗组", "组别", "医疗组别", "科室", "group"},
    "doctor": {"医生", "主刀医生", "手术医生", "术者", "主刀", "doctor"},
    "slots": {"台数", "台次", "手术台数", "预约台数", "count", "slots"},
    "note": {"备注", "手术名称", "术式", "说明", "note"},
}


def _sg_text(v):
    if v is None:
        return ""
    if isinstance(v, _bw_datetime):
        return v.strftime("%Y-%m-%d %H:%M:%S")
    return str(v).strip()


def _sg_header_map(cells):
    out = {}
    for i, c in enumerate(cells):
        k = _sg_text(c).replace(" ", "").replace("　", "").replace("\n", "").lower()
        if not k:
            continue
        for field, aliases in _SURG_HEADER_ALIASES.items():
            if k in {a.lower() for a in aliases}:
                out.setdefault(field, i)
    if "date" in out and ("doctor" in out or "group" in out):
        return out
    return None


def _sg_matrix(rows):
    raw = []
    hm = None
    for idx, cells in enumerate(rows):
        cells = list(cells or [])
        if hm is None:
            hm = _sg_header_map(cells)
            continue
        if not any(_sg_text(c) for c in cells):
            continue
        def pick(field):
            j = hm.get(field)
            return cells[j] if (j is not None and j < len(cells)) else ""
        raw.append({"row": idx + 1, "date": pick("date"), "group": pick("group"),
                    "doctor": pick("doctor"), "slots": pick("slots"), "note": pick("note")})
    return raw


def _sg_extract(filename, data):
    ext = (filename or "").lower().rsplit(".", 1)[-1] if "." in (filename or "") else ""
    if ext == "xlsx":
        import openpyxl
        wb = openpyxl.load_workbook(_bw_io.BytesIO(data), read_only=True, data_only=True)
        raw = []
        try:
            for ws in wb.worksheets:
                raw.extend(_sg_matrix([list(r) for r in ws.iter_rows(values_only=True)]))
        finally:
            try:
                wb.close()
            except Exception:
                pass
        return raw, "Excel"
    if ext == "docx":
        from docx import Document
        doc = Document(_bw_io.BytesIO(data))
        raw = []
        for tbl in doc.tables:
            raw.extend(_sg_matrix([[c.text for c in row.cells] for row in tbl.rows]))
        if raw:
            return raw, "Word"
        rows = []
        for para in doc.paragraphs:
            t = (para.text or "").strip()
            if not t:
                continue
            parts = _bw_re.split(r"\t+|\s{2,}|[,，|]+", t)
            rows.append([p.strip() for p in parts if p.strip() != ""])
        return _sg_matrix(rows), "Word"
    if ext == "pdf":
        from pypdf import PdfReader
        reader = PdfReader(_bw_io.BytesIO(data))
        lines = []
        for page in reader.pages:
            try:
                txt = page.extract_text() or ""
            except Exception:
                txt = ""
            for ln in txt.splitlines():
                if ln.strip():
                    lines.append(ln.strip())
        persons = db.get_persons()
        doc_names = [p["name"] for p in persons if p["category"] == "医生"]
        raw = []
        date_re = _bw_re.compile(r"(20\d{2})[-/.年](\d{1,2})[-/.月](\d{1,2})日?")
        for i, ln in enumerate(lines):
            m = date_re.search(ln)
            if not m:
                continue
            rest = ln[m.end():].strip()
            gm = _bw_re.search(r"(医疗[一二]组|一组|二组|全科)", rest)
            group = gm.group(1) if gm else ""
            doctor = next((nm for nm in doc_names if nm in rest), "")
            after_tokens = rest
            if gm:
                after_tokens = after_tokens.replace(gm.group(1), " ")
            if doctor:
                after_tokens = after_tokens.replace(doctor, " ")
            sm = _bw_re.search(r"(?<!\d)(\d{1,2})(?!\d)", after_tokens)
            slots = sm.group(1) if sm else ""
            raw.append({"row": i + 1, "date": m.group(0), "group": group, "doctor": doctor,
                        "slots": slots, "note": rest})
        return raw, "PDF"
    return None, ""


def parse_surgery_plan(filename, data):
    fn = (filename or "").strip()
    ext = fn.lower().rsplit(".", 1)[-1] if "." in fn else ""
    ftype_map = {"xlsx": "Excel", "docx": "Word", "pdf": "PDF"}
    if ext not in ftype_map:
        return {"ok": False, "msg": "仅支持 Word(.docx) / Excel(.xlsx) / PDF(.pdf) 手术排台表。", "rows": [], "errors": [], "file_type": ""}
    try:
        raw, ftype = _sg_extract(fn, data)
    except Exception as e:
        return {"ok": False, "msg": "文件解析失败：%s" % e, "rows": [], "errors": [], "file_type": ftype_map[ext]}
    if not raw:
        return {"ok": False, "msg": "未在文件 %s 中识别到手术排台表（表头需含：日期、医疗组或医生）。" % fn,
                "rows": [], "errors": [], "file_type": ftype}
    persons = db.get_persons()
    doc_by_name = {p["name"]: p for p in persons if p.get("category") == "医生"}
    valid_groups = set((p.get("group_name") or "") for p in persons if p.get("category") == "医生" and p.get("status") == "在岗")
    valid_groups.update({"医疗一组", "医疗二组", "全科"})
    valid, errors = [], []
    for r in raw:
        try:
            import attendance as _att
            ds, derr = _att._parse_date_cell(r.get("date"))
        except Exception:
            ds, derr = None, "日期格式无效"
        doctor = _bw_re.sub(r"\s+", "", _sg_text(r.get("doctor")))
        group_raw = _bw_re.sub(r"\s+", "", _sg_text(r.get("group")))
        group = {"一组": "医疗一组", "二组": "医疗二组"}.get(group_raw, group_raw)
        if not ds:
            errors.append({"row": r.get("row"), "name": doctor or group_raw or "—", "reason": derr or "日期无效"})
            continue
        if doctor:
            if doctor not in doc_by_name:
                errors.append({"row": r.get("row"), "name": doctor, "reason": "医生未匹配系统人员"})
                continue
            if not group:
                group = doc_by_name[doctor].get("group_name") or ""
        elif not group or group not in valid_groups:
            errors.append({"row": r.get("row"), "name": group_raw or "—", "reason": "需填写医疗组或医生"})
            continue
        slots_raw = _sg_text(r.get("slots"))
        slots = 0
        if slots_raw:
            m = _bw_re.search(r"\d+", slots_raw)
            if not m:
                errors.append({"row": r.get("row"), "name": doctor or group, "reason": "台数格式无效"})
                continue
            slots = int(m.group(0))
            if slots < 0 or slots > 99:
                errors.append({"row": r.get("row"), "name": doctor or group, "reason": "台数须为 0–99"})
                continue
        valid.append({"row": r.get("row"), "work_date": ds, "group_name": group, "doctor_name": doctor,
                      "slots": slots, "note": _sg_text(r.get("note"))})
    return {"ok": True, "rows": valid, "errors": errors, "file_type": ftype, "raw_count": len(raw), "msg": ""}


def import_surgery_plan(filename, data, operator):
    actor = db.get_person_by_name((operator or "").strip())
    if not (operator == "科主任" or is_doc_scheduler_person(actor)):
        return {"ok": False, "msg": "手术排台表上传由副主任医师或科主任办理。"}
    pr = parse_surgery_plan(filename, data)
    if not pr.get("ok"):
        return pr
    if not pr["rows"]:
        first = pr["errors"][0]["reason"] if pr.get("errors") else "无有效数据行"
        return {"ok": False, "msg": "未导入任何有效手术排台记录：%s" % first, "errors": pr.get("errors") or [], "file_type": pr.get("file_type") or ""}
    now = db.now_str()
    with db.db() as conn:
        for r in pr["rows"]:
            conn.execute(
                "INSERT INTO surgery_schedule_rows (work_date, group_name, doctor_name, slots, note, source_file, uploaded_by, uploaded_at) "
                "VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(work_date, group_name, doctor_name) DO UPDATE SET slots=excluded.slots, "
                "note=excluded.note, source_file=excluded.source_file, uploaded_by=excluded.uploaded_by, uploaded_at=excluded.uploaded_at",
                (r["work_date"], r["group_name"], r["doctor_name"], r["slots"], r["note"], filename, operator, now))
        total_slots = sum(int(x.get("slots") or 0) for x in pr["rows"])
        errs = pr.get("errors") or []
        db.add_log(operator, "排班", "上传手术排台表", target=filename,
                   new_value="导入 %d 条 / 跳过 %d 条 / 合计 %d 台" % (len(pr["rows"]), len(errs), total_slots),
                   detail="文件类型：%s；有效行已写入手术排台表，生成智能排班时与排班前人员情况共同生效%s" % (
                       pr.get("file_type") or "",
                       ("；跳过：" + "、".join("第%s行 %s（%s）" % (e.get("row"), e.get("name"), e.get("reason")) for e in errs[:5])) if errs else ""),
                   conn=conn)
    return {"ok": True, "imported": len(pr["rows"]), "errors": pr.get("errors") or [], "file_type": pr.get("file_type") or "", "rows": pr["rows"], "msg": ""}


def list_surgery_plan(start_date=None, end_date=None):
    sql = "SELECT * FROM surgery_schedule_rows WHERE 1=1"
    args = []
    if start_date:
        sql += " AND work_date>=?"
        args.append(start_date)
    if end_date:
        sql += " AND work_date<=?"
        args.append(end_date)
    sql += " ORDER BY work_date, id"
    with db.db() as conn:
        return db.rows_to_dicts(conn.execute(sql, args).fetchall())


def apply_surgery_plan_to_rows(rows, start_date, end_date, persons, unavailable_cells=None):
    """把上传的手术排台表应用到排班行：指定医生或医疗组在对应日期置手术日，不可用日期保留休并记录提示。"""
    plan = list_surgery_plan(start_date, end_date)
    if not plan:
        return [], []
    unavail = set(unavailable_cells or set())
    active_docs = [p for p in persons if p.get("status") == "在岗" and p.get("category") == "医生"]
    by_name = {p["name"]: p for p in active_docs}
    by_group = {}
    for p in active_docs:
        by_group.setdefault(p.get("group_name") or "", []).append(p)
    lk = rows_lookup(rows)
    applied, notes = [], []
    for it in plan:
        ds = it.get("work_date") or ""
        targets = []
        if it.get("doctor_name"):
            p = by_name.get(it["doctor_name"])
            if p is not None:
                targets = [p]
            else:
                notes.append("手术排台：%s %s 医生「%s」不在岗/未匹配，已跳过" % (rules.fmt_md(ds), it.get("group_name") or "", it.get("doctor_name")))
                continue
        elif it.get("group_name"):
            if it["group_name"] == "全科":
                targets = list(active_docs)
            else:
                targets = list(by_group.get(it["group_name"]) or [])
            if not targets:
                notes.append("手术排台：%s %s 未匹配到在岗医生，已跳过" % (rules.fmt_md(ds), it.get("group_name") or ""))
                continue
        for p in targets:
            row = lk.get((p["id"], ds))
            if row is None:
                continue
            if (p["id"], ds) in unavail:
                notes.append("手术排台：%s %s 不可排班（休假/外出/登记/长期状态），保留休" % (p["name"], rules.fmt_md(ds)))
                continue
            old = row["shift"]
            row["shift"] = "手术日"
            row["tentative"] = 0
            applied.append("%s %s %s→手术日" % (p["name"], rules.fmt_md(ds), old))
    return notes, applied
