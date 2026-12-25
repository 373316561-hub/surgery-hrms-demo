# -*- coding: utf-8 -*-
"""科室看板数据汇总（v0.48：新增已审核总排班查询，夜班热力图改用最新审核排班）。"""
from datetime import timedelta
import db
import rules
import scheduler as sch
import leave
import attendance
import performance
import training
import support
import biweek


# ---------------------------------------------------------------------------
# 已审核总排班（仅纳入：月度排班 schedules_months.status='published'；双周排班 bw_periods.status='已发布'）
# ---------------------------------------------------------------------------
def _published_sources():
    """返回所有已审核发布的排班来源（带行数据）。同一日期多来源时按 published_at 较新者优先，同时间月度优先。"""
    sources = []
    with db.db() as conn:
        months = db.rows_to_dicts(conn.execute(
            "SELECT month, status, published_at, published_by FROM schedules_months WHERE status='published' ORDER BY month").fetchall())
        periods = db.rows_to_dicts(conn.execute(
            "SELECT period_key, start_date, end_date, status, published_at, published_by FROM bw_periods WHERE status='已发布' ORDER BY period_key").fetchall())
        for m in months:
            month = m.get("month") or ""
            if not month:
                continue
            if biweek.is_valid_period_key(month):
                dts = [db.parse_date(x) for x in biweek.period_dates(month)]
                start, end = dts[0].isoformat(), dts[-1].isoformat()
                rows = db.rows_to_dicts(conn.execute(
                    "SELECT person_id, work_date, shift, group_name FROM schedule_rows WHERE month=? ORDER BY work_date, person_id",
                    (month,)).fetchall())
                sources.append({
                    "kind": "双周排班", "key": month,
                    "label": "%s ~ %s 智能双周排班" % (start, end),
                    "start": start, "end": end,
                    "published_at": m.get("published_at") or "",
                    "published_by": m.get("published_by") or "",
                    "rows": rows, "smart": True,
                })
                continue
            dts = db.month_dates(month)
            if not dts:
                continue
            start, end = dts[0].isoformat(), dts[-1].isoformat()
            rows = db.rows_to_dicts(conn.execute(
                "SELECT person_id, work_date, shift, group_name FROM schedule_rows WHERE month=? ORDER BY work_date, person_id",
                (month,)).fetchall())
            sources.append({
                "kind": "月度排班", "key": month,
                "label": "%s 月度排班" % month,
                "start": start, "end": end,
                "published_at": m.get("published_at") or "",
                "published_by": m.get("published_by") or "",
                "rows": rows,
            })
        for p in periods:
            key = p.get("period_key") or ""
            dts = biweek.period_dates(key) if key else []
            if not dts:
                continue
            start = p.get("start_date") or dts[0]
            end = p.get("end_date") or dts[-1]
            rows = db.rows_to_dicts(conn.execute(
                "SELECT person_id, work_date, shift, group_name FROM bw_rows WHERE period_key=? ORDER BY work_date, person_id",
                (key,)).fetchall())
            sources.append({
                "kind": "双周排班", "key": key,
                "label": "%s ~ %s 双周排班" % (start, end),
                "start": start, "end": end,
                "published_at": p.get("published_at") or "",
                "published_by": p.get("published_by") or "",
                "rows": rows,
            })
    return sources


def _source_rank(src):
    # 同一发布时间：月度排班优先于旧双周；新智能双周排班优先；再按起始日期取较新
    kind_pri = 2 if src.get("smart") else (1 if src.get("kind") == "月度排班" else 0)
    return (src.get("published_at") or "", kind_pri, src.get("start") or "")


def _source_meta(src):
    return {k: src.get(k) for k in ("kind", "key", "label", "start", "end", "published_at", "published_by")}


def audited_bounds():
    """已审核排班的可选日期范围与默认时间段（= 最新审核发布的排班来源覆盖范围）。"""
    sources = _published_sources()
    if not sources:
        return {"has": False, "min_date": "", "max_date": "", "default_start": "", "default_end": "",
                "latest": None, "sources": []}
    min_d = min(s["start"] for s in sources)
    max_d = max(s["end"] for s in sources)
    latest = max(sources, key=_source_rank)
    return {
        "has": True, "min_date": min_d, "max_date": max_d,
        "default_start": latest["start"], "default_end": latest["end"],
        "latest": _source_meta(latest),
        "sources": [_source_meta(s) for s in sources],
    }


def get_audited_schedule(start_date=None, end_date=None):
    """按时间段汇总已审核总排班：合并已发布月度排班与已双签发布双周排班；同一日期取最新审核来源。"""
    sources = _published_sources()
    bounds = audited_bounds()
    if not sources:
        return {"ok": False, "msg": "暂无已审核发布的排班（月度排班发布或双周排班双签发布后显示）。",
                "start": "", "end": "", "dates": [], "rows": [], "sources": [], "bounds": bounds}
    start_s = start_date or bounds.get("default_start")
    end_s = end_date or bounds.get("default_end")
    try:
        sd = db.parse_date(start_s)
        ed = db.parse_date(end_s)
    except Exception:
        return {"ok": False, "msg": "时间段日期格式无效。", "start": "", "end": "", "dates": [], "rows": [],
                "sources": [], "bounds": bounds}
    if sd > ed:
        return {"ok": False, "msg": "开始日期不能晚于结束日期。", "start": start_s, "end": end_s, "dates": [], "rows": [],
                "sources": [], "bounds": bounds}
    if (ed - sd).days > 366:
        return {"ok": False, "msg": "单次查询时间段最长 366 天。", "start": sd.isoformat(), "end": ed.isoformat(),
                "dates": [], "rows": [], "sources": [], "bounds": bounds}
    dates = [(sd + timedelta(days=i)).isoformat() for i in range((ed - sd).days + 1)]
    row_maps = {}
    for s in sources:
        m = {}
        for r in s["rows"]:
            m.setdefault(r["work_date"], []).append(r)
        row_maps[id(s)] = m
    chosen = {}
    used = {}
    for ds in dates:
        cands = [s for s in sources if s["start"] <= ds <= s["end"]]
        if not cands:
            continue
        pick = max(cands, key=_source_rank)
        chosen[ds] = pick
        used.setdefault(id(pick), {"meta": _source_meta(pick), "dates": []})["dates"].append(ds)
    out_rows = []
    for ds in dates:
        s = chosen.get(ds)
        if s is None:
            continue
        meta = _source_meta(s)
        for r in row_maps.get(id(s), {}).get(ds, []):
            out_rows.append({
                "person_id": r["person_id"], "work_date": r["work_date"], "shift": r["shift"],
                "group_name": r.get("group_name") or "",
                "source_kind": meta["kind"], "source_key": meta["key"], "source_label": meta["label"],
                "published_at": meta["published_at"], "published_by": meta["published_by"],
            })
    meta_sources = sorted(used.values(), key=lambda x: x["dates"][0] if x["dates"] else "")
    return {
        "ok": True, "msg": "", "start": sd.isoformat(), "end": ed.isoformat(), "dates": dates,
        "rows": out_rows, "sources": meta_sources, "bounds": bounds,
        "latest": bounds.get("latest"), "days_with_data": len(chosen),
    }


def _night_kind(sh):
    if sh in ("病房夜班·二线", "急诊夜班·二线", "二线"):
        return "second"
    if sh in ("病房夜班·一线", "急诊夜班·一线", "一线", "N"):
        return "night"
    if sh == "休":
        return "rest"
    return "day"


def dashboard_data(audit_start=None, audit_end=None):
    persons = db.get_persons()
    cm = db.current_month()
    today = db.today_str()
    rows = sch.get_month_rows(cm)
    p_by_id = {p["id"]: p for p in persons}

    cat_counts = {"医生": 0, "护士": 0, "助": 0}
    for p in persons:
        if p["category"] == "医生":
            cat_counts["医生"] += 1
        elif p["category"] == "护士":
            cat_counts["护士"] += 1
        else:
            cat_counts["助"] += 1
    in_pool = [p for p in persons if p["status"] == "在岗"]

    # 今日出勤（按本月排班；口径保持不变）
    today_work = [r for r in rows if r["work_date"] == today and r["shift"] != "休"]
    today_work = [r for r in today_work if p_by_id.get(r["person_id"], {}).get("status") == "在岗"]
    _night_set = ({"N"} | set(rules.NIGHT_STATES.get("医生") or set()) | {"一线", "二线"})
    today_night = len([r for r in today_work if r["shift"] in _night_set])
    today_work_rows = []
    for r in today_work:
        p = p_by_id.get(r["person_id"]) or {}
        today_work_rows.append({
            "person_id": r["person_id"], "name": p.get("name") or "",
            "category": p.get("category") or "", "title": p.get("title") or "",
            "nurse_level": p.get("nurse_level") or "",
            "group_name": p.get("group_name") or r.get("group_name") or "",
            "shift": r["shift"], "is_night": r["shift"] in _night_set,
        })
    today_work_rows.sort(key=lambda x: ({"医生": 0, "护士": 1, "医助": 2}.get(x["category"], 9), x["name"]))

    pending_gaps = leave.list_gaps(status="待替班")

    # 本月手术台次明细（在岗医生月度工作量汇总；支援中不计）
    surgery_rows = []
    for p in persons:
        if p["category"] == "医生" and p["status"] == "在岗":
            w = performance.workload_seed(p, cm)
            surgery_rows.append({
                "name": p["name"], "title": p.get("title") or "",
                "group_name": p.get("group_name") or "",
                "surgery_count": int(w.get("surgery_count") or 0),
            })
    surgery_rows.sort(key=lambda x: (-x["surgery_count"], x["name"]))

    # 已审核总排班（默认 = 最新审核发布的排班覆盖范围；夜班热力图跟随所选时间段/最新审核排班）
    bounds = audited_bounds()
    a_start = audit_start or bounds.get("default_start")
    a_end = audit_end or bounds.get("default_end")
    audited = get_audited_schedule(a_start, a_end)
    aud_dates = audited.get("dates") or []
    aud_lk = {(r["person_id"], r["work_date"]): r["shift"] for r in (audited.get("rows") or [])}
    heat_rows = []
    for p in persons:
        if p["status"] != "在岗":
            continue
        cells = []
        night_count = 0
        for ds in aud_dates:
            sh = aud_lk.get((p["id"], ds), "休")
            kind = _night_kind(sh)
            if kind in ("night", "second"):
                night_count += 1
            cells.append({"date": ds, "shift": sh, "kind": kind})
        heat_rows.append({"person": p, "cells": cells, "night_count": night_count})
    if audited.get("ok") and aud_dates:
        if aud_dates[0][:7] == aud_dates[-1][:7]:
            heat_label = "%s（%s 月）" % (audited["start"] + " ~ " + audited["end"], aud_dates[0][:7])
        else:
            heat_label = "%s ~ %s" % (audited["start"], audited["end"])
        audit_range_label = "%s ~ %s" % (audited["start"], audited["end"])
    else:
        heat_label = "%s 月" % cm
        audit_range_label = "%s ~ %s" % (a_start or "", a_end or "")

    # v0.56 大夜轮转公平性统计（看板展示每人本周大夜数，超 2 个标红）
    big_night_week_start = ""
    big_night_week_end = ""
    big_night_week_label = ""
    big_night_stats = []
    if audited.get("ok") and aud_dates:
        rows_by_week = {}
        for r in (audited.get("rows") or []):
            ds_r = r.get("work_date") or ""
            if not ds_r:
                continue
            d_r = db.parse_date(ds_r)
            ws_r = (d_r - timedelta(days=d_r.weekday())).isoformat()
            rows_by_week.setdefault(ws_r, []).append(r)
        today_ws = (db.parse_date(today) - timedelta(days=db.parse_date(today).weekday())).isoformat()

        def _week_score(ws_):
            cnt_ = {}
            for rr in rows_by_week[ws_]:
                if rr.get("shift") == "N":
                    cnt_[rr["person_id"]] = cnt_.get(rr["person_id"], 0) + 1
            return (max(cnt_.values()) if cnt_ else 0, ws_)

        if rows_by_week:
            best_ws, best_score = max(((ws_, _week_score(ws_)[0]) for ws_ in rows_by_week.keys()), key=lambda x: (x[1], x[0]))
            # 优先展示今天所在周（若该周即大夜最集中周）；否则展示所选已审核排班中大夜数最高的一周（用于公平性预警）
            if today_ws in rows_by_week and _week_score(today_ws)[0] >= best_score:
                pick_ws = today_ws
            else:
                pick_ws = best_ws
        else:
            pick_ws = ""
        if pick_ws:
            big_night_week_start = pick_ws
            big_night_week_end = (db.parse_date(pick_ws) + timedelta(days=6)).isoformat()
            big_night_week_label = "%s ~ %s" % (big_night_week_start, big_night_week_end)
            night_cnt = {}
            for rr in rows_by_week.get(pick_ws, []):
                if rr.get("shift") == "N":
                    night_cnt[rr["person_id"]] = night_cnt.get(rr["person_id"], 0) + 1
            for p in persons:
                if p.get("category") != "护士":
                    continue
                c_n = int(night_cnt.get(p["id"], 0))
                big_night_stats.append({
                    "person_id": p["id"], "name": p.get("name") or "",
                    "group_name": p.get("group_name") or "", "nurse_level": p.get("nurse_level") or "",
                    "big_night_count": c_n, "exceed": c_n > 2,
                    "status": p.get("status") or "",
                })
            big_night_stats.sort(key=lambda x: (-x["big_night_count"], x["name"]))

    # 请假额度消耗
    quotas = leave.get_all_quotas(cm)
    usage = {}
    for lt in leave.LEAVE_TYPES:
        total = sum(q["quotas"][lt]["total"] for q in quotas)
        used = sum(q["quotas"][lt]["used"] for q in quotas)
        usage[lt] = {"total": round(total, 1), "used": round(used, 1), "remaining": round(total - used, 1)}
    leaves = leave.list_leaves()

    # 晋升待办
    promos = training.pending_promotions()

    # 支援人员状态
    assignments = support.list_assignments(active_only=True)

    return {
        "month": cm, "today": today, "persons": persons,
        "total": len(persons), "cat_counts": cat_counts, "in_pool_count": len(in_pool),
        "today_work_count": len(today_work), "today_night": today_night,
        "today_work_rows": today_work_rows,
        "pending_gaps": pending_gaps, "pending_gap_count": len(pending_gaps),
        "month_surgery_total": sum(x["surgery_count"] for x in surgery_rows),
        "surgery_rows": surgery_rows,
        "audited": audited, "audit_bounds": bounds,
        "audit_start": a_start or "", "audit_end": a_end or "",
        "audit_range_label": audit_range_label,
        "big_night_week_start": big_night_week_start, "big_night_week_end": big_night_week_end,
        "big_night_week_label": big_night_week_label, "big_night_stats": big_night_stats,
        "heat_rows": heat_rows, "heat_dates": aud_dates, "heat_label": heat_label,
        "usage": usage, "leaves": leaves,
        "promotions": promos, "assignments": assignments,
        "support_persons": [p for p in persons if p["status"] == "支援中"],
    }
