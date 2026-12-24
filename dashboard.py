# -*- coding: utf-8 -*-
"""科室看板数据汇总。"""
import db
import rules
import scheduler as sch
import leave
import attendance
import performance
import training
import support


def dashboard_data():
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

    # 今日出勤（按本月排班）
    today_work = [r for r in rows if r["work_date"] == today and r["shift"] != "休"]
    today_work = [r for r in today_work if p_by_id.get(r["person_id"], {}).get("status") == "在岗"]
    today_night = len([r for r in today_work if r["shift"] in ({"N"} | set(rules.NIGHT_STATES.get("医生") or set()) | {"一线", "二线"})])

    pending_gaps = leave.list_gaps(status="待替班")

    # 夜班热力图（本月，按人员 × 日）
    y, m = [int(x) for x in cm.split("-")]
    ndays = db.month_days(cm)
    dates = ["%s-%02d" % (cm, d) for d in range(1, ndays + 1)]
    lk = sch.rows_lookup(rows)
    heat_rows = []
    for p in persons:
        if p["status"] != "在岗":
            continue
        cells = []
        night_count = 0
        for ds in dates:
            r = lk.get((p["id"], ds))
            sh = r["shift"] if r else "休"
            if sh in ("病房夜班·二线", "急诊夜班·二线", "二线"):
                kind = "second"
                night_count += 1
            elif sh in ("病房夜班·一线", "急诊夜班·一线", "一线", "N"):
                kind = "night"
                night_count += 1
            elif sh == "休":
                kind = "rest"
            else:
                kind = "day"
            cells.append({"date": ds, "shift": sh, "kind": kind})
        heat_rows.append({"person": p, "cells": cells, "night_count": night_count})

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
        "pending_gaps": pending_gaps, "pending_gap_count": len(pending_gaps),
        "month_surgery_total": performance.month_surgery_total(cm),
        "heat_rows": heat_rows, "heat_dates": dates,
        "usage": usage, "leaves": leaves,
        "promotions": promos, "assignments": assignments,
        "support_persons": [p for p in persons if p["status"] == "支援中"],
    }
