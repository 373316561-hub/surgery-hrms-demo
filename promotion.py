# -*- coding: utf-8 -*-
"""晋升管理（v0.1，v0.24 新增）：双通道申报（职称晋升 / 院内能级晋升）→ 预审 → 提交 →
科室民主测评 → 科主任签署推荐意见 → 上报院人事处/医务处 → 结果回写与排班规则联动。"""
import math
from datetime import date

import db
import rules
import support
import training

CHANNELS = ["职称晋升", "院内能级晋升"]

TITLE_NEXT = {
    "住院医师": "主治医师", "主治医师": "副主任医师", "副主任医师": "主任医师",
    "护士": "护师", "护师": "主管护师", "主管护师": "副主任护师", "副主任护师": "主任护师",
}
LEVEL_NEXT = {"N0": "N1", "N1": "N2", "N2": "N3", "N3": "N4"}

TARGET_TITLE_REQ_YEARS = {
    "主治医师": 3, "副主任医师": 5, "主任医师": 5,
    "护师": 1, "主管护师": 3, "副主任护师": 5, "主任护师": 5,
}
TARGET_LEVEL_REQ_YEARS = {"N1": 1, "N2": 2, "N3": 3, "N4": 3}
LEVEL_TRAINING_HOURS = {"N1": 20, "N2": 40, "N3": 60, "N4": 80}
LEVEL_TEACHING = {"N1": 0, "N2": 1, "N3": 1, "N4": 2}
SENIOR_TITLE_TARGETS = ("副主任医师", "主任医师", "副主任护师", "主任护师")
GRASSROOT_REQUIRED_MONTHS = 12
CREDIT_MIN_PER_YEAR = 25
TERMINAL_STATUSES = ("已通过（已回写）", "未通过", "已驳回")
APPROVERS = ("科主任", "护士长")


def years_between(start, end):
    s = db.parse_date(start)
    e = end if isinstance(end, date) else db.parse_date(end)
    y = e.year - s.year - ((e.month, e.day) < (s.month, s.day))
    return max(0, y)


def title_targets_for(person):
    """可申报的职称目标：默认下一级；郑丽华（护师，种子特例）可申报 主管护师 / 副主任护师。"""
    cur = person.get("title") or ""
    nxt = TITLE_NEXT.get(cur)
    targets = [nxt] if nxt else []
    if person.get("name") == "郑丽华" and cur == "护师":
        for t in ("主管护师", "副主任护师"):
            if t not in targets:
                targets.append(t)
    return targets


def _fmt_months(m):
    try:
        f = float(m)
        return str(int(f)) if abs(f - int(f)) < 1e-9 else ("%.1f" % f)
    except Exception:
        return str(m)


# ---------------------------------------------------------------------------
# 查询
# ---------------------------------------------------------------------------
def _fetch_decl(decl_id):
    with db.db() as conn:
        r = conn.execute(
            "SELECT d.*, p.name AS person_name, p.category, p.title AS current_title, p.nurse_level AS current_level, "
            "p.title_date, p.group_name, p.status AS person_status, p.hire_date "
            "FROM promotion_declarations d JOIN persons p ON p.id=d.person_id WHERE d.id=?", (decl_id,)).fetchone()
    return dict(r) if r else None


def get_declaration(decl_id):
    d = _fetch_decl(decl_id)
    if d is None:
        return None
    d["precheck"] = precheck_declaration(decl_id)
    d["items"] = d["precheck"]["items"]
    d["all_met"] = d["precheck"]["all_met"]
    d["progress"] = d["precheck"]["progress"]
    return d


def list_declarations(person_id=None):
    sql = ("SELECT d.*, p.name AS person_name, p.category, p.title AS current_title, p.nurse_level AS current_level, "
           "p.title_date, p.group_name, p.status AS person_status, p.hire_date "
           "FROM promotion_declarations d JOIN persons p ON p.id=d.person_id WHERE 1=1")
    args = []
    if person_id:
        sql += " AND d.person_id=?"
        args.append(person_id)
    sql += " ORDER BY d.id DESC"
    with db.db() as conn:
        rows = db.rows_to_dicts(conn.execute(sql, args).fetchall())
    for d in rows:
        pre = precheck_declaration(d["id"])
        d["precheck"] = pre
        d["items"] = pre["items"] if pre else []
        d["all_met"] = pre["all_met"] if pre else False
        d["progress"] = pre["progress"] if pre else 0
        d["met_count"] = len([i for i in d["items"] if i["met"]])
        d["total_count"] = len(d["items"])
    return rows


# ---------------------------------------------------------------------------
# 预审
# ---------------------------------------------------------------------------
def _overrides_map(decl_id):
    with db.db() as conn:
        rows = db.rows_to_dicts(conn.execute(
            "SELECT * FROM promotion_overrides WHERE declaration_id=? ORDER BY id", (decl_id,)).fetchall())
    out = {}
    for r in rows:
        out[r["item_key"]] = r
    return out


def _item(key, name, met, text, detail="", suggestion="", veto=False, hard=False):
    return {"key": key, "name": name, "met": bool(met), "text": text, "detail": detail,
            "suggestion": suggestion, "veto": bool(veto), "hard": bool(hard),
            "overridden": False, "override_note": ""}


def precheck_declaration(decl_id, as_of=None):
    """实时计算预审项（含人工修正覆盖；一票否决项与当年学分不足为刚性条件不可覆盖）。"""
    decl = _fetch_decl(decl_id)
    if decl is None:
        return None
    person = db.get_person(decl["person_id"])
    if person is None:
        return None
    ref = as_of if as_of is not None else date.today()
    if isinstance(ref, str):
        ref = db.parse_date(ref)
    ref_s = ref.isoformat()
    channel = decl.get("channel") or ""
    to_title = decl.get("to_title") or ""
    to_level = decl.get("to_level") or ""
    target = to_level if channel == "院内能级晋升" else to_title
    from_label = (decl.get("from_level") or "") if channel == "院内能级晋升" else (decl.get("from_title") or "")
    items = []

    # 1) 现职称/能级任职年限
    td = person.get("title_date") or person.get("hire_date") or ""
    try:
        td_d = db.parse_date(td)
        elapsed = years_between(td_d, ref)
    except Exception:
        td_d = None
        elapsed = 0
    if channel == "院内能级晋升":
        req = int(TARGET_LEVEL_REQ_YEARS.get(to_level, 1))
    else:
        req = int(TARGET_TITLE_REQ_YEARS.get(to_title, 3))
    met = elapsed >= req
    items.append(_item(
        "tenure", "任职年限", met,
        "已任 %s %d 年（要求 %d 年）" % (from_label or "现岗位", elapsed, req),
        detail="取得现职称/资格日期：%s" % (td or "未登记"),
        suggestion="" if met else "任职年限差 %d 年，继续履职至满足年限后再申报" % max(0, req - elapsed)))

    # 2) 近 3 年继续教育学分（每年 ≥25 分，含支援学分视同；当年不足为刚性条件）
    yr = ref.year
    parts = []
    all_ok = True
    cur_ok = False
    short_years = []
    for y in (yr - 2, yr - 1, yr):
        st = training.effective_credit_status(person["id"], y)
        disp = st["total_display"]
        disp_s = ("%.0f" % disp) if abs(float(disp) - round(float(disp))) < 1e-9 else ("%.1f" % disp)
        mark = "✓" if st["met"] else "✗"
        parts.append("%d %s/25 %s" % (y, disp_s, mark))
        if not st["met"]:
            all_ok = False
            short_years.append((y, st))
        if y == yr:
            cur_ok = st["met"]
    if all_ok:
        sug = ""
    elif not cur_ok:
        cur_st = next((s for (yy, s) in short_years if yy == yr), None)
        gap = cur_st["gap"] if cur_st else 0
        sug = "当年学分差 %s 分，可在培训带教补录院内继教项目学分，或参加政府指令性任务满 3 个月视同完成" % _fmt_months(gap)
    else:
        sy, sst = short_years[0]
        sug = "%d 年学分差 %s 分，请补齐后申报" % (sy, _fmt_months(sst["gap"]))
    items.append(_item(
        "credits", "近 3 年继续教育学分", all_ok,
        "近 3 年继续教育学分（每年 ≥25 分，不少于 90 学时）",
        detail=" · ".join(parts), suggestion=sug, hard=(not cur_ok)))

    # 3) 基层服务时长（仅职称晋升且目标为副高及以上）
    if channel == "职称晋升" and to_title in SENIOR_TITLE_TARGETS:
        gm = support.grassroot_months(person["id"], ref)
        met = gm >= GRASSROOT_REQUIRED_MONTHS
        hist = support.grassroot_history(person["id"])
        hparts = []
        for h in hist:
            if h["kind"] == "支援任务":
                hparts.append("%s %s 个月" % (h.get("source") or "支援任务", _fmt_months(h.get("months") or 0)))
            else:
                hparts.append("历史基层服务 %s 个月（%s）" % (_fmt_months(h.get("months") or 0), h.get("evaluation") or "未评价"))
        detail = ("含：" + "；".join(hparts)) if hparts else "暂无基层服务经历"
        gap = round(max(0.0, GRASSROOT_REQUIRED_MONTHS - gm), 1)
        items.append(_item(
            "grassroot", "基层服务时长", met,
            "基层服务已累计 %s 个月 / 需 %d 个月" % (_fmt_months(gm), GRASSROOT_REQUIRED_MONTHS),
            detail=detail,
            suggestion="" if met else "差 %s 个月，建议参加下期对口支援补足" % _fmt_months(gap)))

    # 4) 近三年年度考核（均合格以上）
    years = (yr - 3, yr - 2, yr - 1)
    with db.db() as conn:
        arows = {r["year"]: r["result"] for r in conn.execute(
            "SELECT year, result FROM annual_assessments WHERE person_id=? AND year IN (?,?,?)",
            (person["id"], years[0], years[1], years[2])).fetchall()}
    apart = []
    bad = []
    for y in years:
        res = arows.get(y)
        ok = res in ("优秀", "合格")
        apart.append("%d %s %s" % (y, res or "未登记", "✓" if ok else "✗"))
        if not ok:
            bad.append((y, res))
    met = len(bad) == 0
    if met:
        asug = ""
    else:
        by, br = bad[0]
        asug = "%d 年度考核为%s，须合格以上；请按年度考核整改后申报" % (by, br or "未登记")
    items.append(_item("assessments", "近三年年度考核", met, "近三年年度考核（均合格以上）",
                       detail=" · ".join(apart), suggestion=asug))

    # 5) 违规记录（一票否决项）
    with db.db() as conn:
        drows = db.rows_to_dicts(conn.execute(
            "SELECT * FROM discipline_records WHERE person_id=? AND impact_until >= ? ORDER BY record_date DESC",
            (person["id"], ref_s)).fetchall())
    if drows:
        d0 = drows[0]
        ddetail = "影响期内：%s %s（%s），影响期至 %s，不得申报晋升" % (
            d0.get("record_date") or "", d0.get("category") or "", d0.get("description") or "", d0.get("impact_until") or "")
        items.append(_item("discipline", "违规记录（一票否决项）", False, "违规记录（一票否决项）",
                           detail=ddetail, suggestion="影响期内不得申报晋升，待影响期结束后再申报", veto=True, hard=True))
    else:
        items.append(_item("discipline", "违规记录（一票否决项）", True, "违规记录（一票否决项）",
                           detail="无影响期内的投诉/差错/处分记录"))

    # 6) 院内能级晋升附加项：培训学时 / 带教记录 / 操作考核
    if channel == "院内能级晋升":
        with db.db() as conn:
            r = conn.execute("SELECT * FROM staff_dev_records WHERE person_id=?", (person["id"],)).fetchone()
        dev = dict(r) if r else {"training_hours": 0, "teaching_count": 0, "operation_score": 0}
        hours = float(dev.get("training_hours") or 0)
        req_h = int(LEVEL_TRAINING_HOURS.get(to_level, 0))
        met = hours >= req_h
        items.append(_item(
            "training_hours", "培训学时", met,
            "已修 %s 学时 / 需 %d 学时" % (_fmt_months(hours), req_h),
            detail="院内专科培训学时（staff_dev_records）",
            suggestion="" if met else "培训学时差 %s 学时，可参加院内专科培训补足" % _fmt_months(max(0, req_h - hours))))
        tc = int(dev.get("teaching_count") or 0)
        req_t = int(LEVEL_TEACHING.get(to_level, 0))
        met = tc >= req_t
        items.append(_item(
            "teaching", "带教记录", met,
            "已带教 %d 名（需≥%d 名）" % (tc, req_t),
            detail="带教 N0/N1 护士人数（staff_dev_records）",
            suggestion="" if met else "带教记录不足，可申请带教 N0/N1 护士并登记"))
        osc = float(dev.get("operation_score") or 0)
        met = osc >= 80
        items.append(_item(
            "operation", "操作考核成绩", met,
            "操作考核 %s 分（需≥80 分）" % _fmt_months(osc),
            detail="护理部操作考核成绩（staff_dev_records）",
            suggestion="" if met else "操作考核未达 80 分，可参加护理部操作复考"))

    # 叠加人工修正（veto 一律不可覆盖；hard 不可覆盖）
    ovs = _overrides_map(decl_id)
    for it in items:
        ov = ovs.get(it["key"])
        if ov is None:
            continue
        if it["veto"] or it["hard"]:
            continue
        it["met"] = bool(int(ov["met"]))
        it["overridden"] = True
        it["override_note"] = ov.get("note") or ""
        it["detail"] = (it["detail"] + "；" if it["detail"] else "") + "人工修正：%s（%s）" % (
            "已满足" if it["met"] else "未满足", it["override_note"])

    met_count = len([i for i in items if i["met"]])
    blocking = [i["key"] for i in items if not i["met"]]
    return {"declaration_id": decl_id, "decl": decl, "person": person, "items": items,
            "all_met": len(items) > 0 and met_count == len(items), "blocking": blocking,
            "progress": int(round(100.0 * met_count / len(items))) if items else 0,
            "met_count": met_count, "total_count": len(items), "target": target}


def refresh_declaration_status(decl_id):
    """按实时预审刷新「预审未通过/待提交」状态并写回 precheck_json；已进入后续流程的状态不改动。"""
    decl = _fetch_decl(decl_id)
    if decl is None:
        return None
    pre = precheck_declaration(decl_id)
    if pre is None:
        return None
    status = decl.get("status") or ""
    new_status = status
    if status in ("预审未通过", "待提交"):
        new_status = "待提交" if pre["all_met"] else "预审未通过"
    import json
    changed = (new_status != status)
    with db.db() as conn:
        conn.execute("UPDATE promotion_declarations SET status=?, precheck_json=?, updated_at=? WHERE id=?",
                     (new_status, json.dumps(_compact_precheck(pre), ensure_ascii=False), db.now_str(), decl_id))
    return {"status": new_status, "changed": changed, "precheck": pre}


def _compact_precheck(pre):
    return {"all_met": pre["all_met"], "progress": pre["progress"], "blocking": pre["blocking"],
            "items": [{"key": i["key"], "met": i["met"], "text": i["text"], "detail": i["detail"],
                       "overridden": i["overridden"]} for i in pre["items"]]}


# ---------------------------------------------------------------------------
# 申报 / 人工修正 / 提交
# ---------------------------------------------------------------------------
def create_declaration(person_id, channel, target, note, operator):
    person = db.get_person(person_id)
    if person is None:
        return {"ok": False, "msg": "人员不存在。"}
    if channel not in CHANNELS:
        return {"ok": False, "msg": "申报通道须为：职称晋升 / 院内能级晋升。"}
    target = (target or "").strip()
    note = (note or "").strip()
    if channel == "院内能级晋升":
        cur_lv = person.get("nurse_level") or ""
        nxt = LEVEL_NEXT.get(cur_lv)
        if not nxt:
            return {"ok": False, "msg": "当前能级（%s）无可申报的下一能级。" % (cur_lv or "未定级")}
        if target != nxt:
            return {"ok": False, "msg": "能级晋升仅可申报下一能级（当前 %s → %s）。" % (cur_lv, nxt)}
        from_title = to_title = person.get("title") or ""
        from_level, to_level = cur_lv, target
    else:
        allowed = title_targets_for(person)
        if target not in allowed:
            return {"ok": False, "msg": "职称晋升目标无效（当前 %s 可申报：%s）。" % (
                person.get("title") or "", "、".join(allowed) or "无")}
        from_title, to_title = person.get("title") or "", target
        from_level = to_level = person.get("nurse_level") or ""
    with db.db() as conn:
        dup = conn.execute(
            "SELECT id FROM promotion_declarations WHERE person_id=? AND channel=? AND (to_title=? OR to_level=?) AND status NOT IN (?,?,?)",
            (person_id, channel, target, target, TERMINAL_STATUSES[0], TERMINAL_STATUSES[1], TERMINAL_STATUSES[2])).fetchone()
        if dup is not None:
            return {"ok": False, "msg": "已存在进行中的申报（编号 #%d），不能重复申报。" % dup["id"]}
        now = db.now_str()
        cur = conn.execute(
            "INSERT INTO promotion_declarations (person_id, channel, from_title, to_title, from_level, to_level, status, note, precheck_json, created_by, created_at, updated_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (person_id, channel, from_title, to_title, from_level, to_level, "预审未通过", note, "{}", operator, now, now))
        decl_id = cur.lastrowid
    res = refresh_declaration_status(decl_id)
    status = res["status"] if res else "预审未通过"
    pre = res["precheck"] if res else precheck_declaration(decl_id)
    target_label = target
    db.add_log(operator, "晋升", "发起晋升申报",
               target="%s · %s · %s" % (person["name"], channel, target_label), new_value=status, reason=note,
               detail="预审进度 %d%%；未满足项：%s" % (
                   pre["progress"], "、".join(i["name"] for i in pre["items"] if not i["met"]) or "无"))
    return {"ok": True, "declaration_id": decl_id, "status": status, "precheck": pre}


def override_precheck(declaration_id, item_key, met, note, operator):
    if operator not in APPROVERS:
        return {"ok": False, "msg": "仅审核人（科主任 / 护士长）可人工修正预审项。"}
    note = (note or "").strip()
    if not note:
        return {"ok": False, "msg": "人工修正预审项必须填写说明。"}
    decl = _fetch_decl(declaration_id)
    if decl is None:
        return {"ok": False, "msg": "申报记录不存在。"}
    if decl.get("status") in TERMINAL_STATUSES:
        return {"ok": False, "msg": "该申报已结束（%s），不能修改预审项。" % decl.get("status")}
    pre = precheck_declaration(declaration_id)
    it = next((x for x in pre["items"] if x["key"] == item_key), None)
    if it is None:
        return {"ok": False, "msg": "预审项不存在。"}
    if it["veto"]:
        return {"ok": False, "msg": "一票否决项为刚性条件，不得人工修正。"}
    if it["hard"]:
        return {"ok": False, "msg": "当年学分不足为刚性条件，不得人工修正。"}
    new_met = 1 if met else 0
    old_met = 1 if it["met"] else 0
    now = db.now_str()
    with db.db() as conn:
        conn.execute("DELETE FROM promotion_overrides WHERE declaration_id=? AND item_key=?", (declaration_id, item_key))
        conn.execute("INSERT INTO promotion_overrides (declaration_id, item_key, met, note, operator, created_at) VALUES (?,?,?,?,?,?)",
                     (declaration_id, item_key, new_met, note, operator, now))
        db.add_log(operator, "晋升", "人工修正预审项",
                   target="%s · %s" % (decl.get("person_name") or "", it["name"]),
                   old_value="已满足" if old_met else "未满足", new_value="已满足" if new_met else "未满足",
                   reason=note, detail="原自动结果：%s" % (it.get("text") or ""), conn=conn)
    res = refresh_declaration_status(declaration_id)
    return {"ok": True, "status": res["status"] if res else decl.get("status"), "precheck": res["precheck"] if res else pre}


def submit_declaration(decl_id, operator):
    decl = _fetch_decl(decl_id)
    if decl is None:
        return {"ok": False, "msg": "申报记录不存在。"}
    if decl.get("status") not in ("预审未通过", "待提交"):
        return {"ok": False, "msg": "当前状态为「%s」，不能提交申报。" % (decl.get("status") or "")}
    pre = precheck_declaration(decl_id)
    if not pre["all_met"]:
        unmet = [i["name"] for i in pre["items"] if not i["met"]]
        refresh_declaration_status(decl_id)
        return {"ok": False, "msg": "预审未通过，不能提交申报：%s" % "、".join(unmet), "precheck": pre}
    import json
    now = db.now_str()
    with db.db() as conn:
        conn.execute("UPDATE promotion_declarations SET status='待民主测评', precheck_json=?, updated_at=? WHERE id=?",
                     (json.dumps(_compact_precheck(pre), ensure_ascii=False), now, decl_id))
        db.add_log(operator, "晋升", "提交晋升申报",
                   target="%s · %s · %s" % (decl.get("person_name") or "", decl.get("channel") or "",
                                            decl.get("to_level") if decl.get("channel") == "院内能级晋升" else decl.get("to_title")),
                   old_value=decl.get("status") or "", new_value="待民主测评",
                   detail="预审全部 %d 项满足，进入科室民主测评" % pre["total_count"], conn=conn)
    return {"ok": True, "status": "待民主测评", "precheck": pre}


# ---------------------------------------------------------------------------
# 科室民主测评
# ---------------------------------------------------------------------------
def get_evaluators(decl_id):
    decl = _fetch_decl(decl_id)
    if decl is None:
        return []
    return [p for p in db.get_persons()
            if p.get("status") == "在岗" and p["category"] == decl.get("category") and p["id"] != decl["person_id"]]


def submit_evaluation(decl_id, scores, operator):
    decl = _fetch_decl(decl_id)
    if decl is None:
        return {"ok": False, "msg": "申报记录不存在。"}
    if decl.get("status") != "待民主测评":
        return {"ok": False, "msg": "当前状态为「%s」，仅待民主测评可提交测评。" % (decl.get("status") or "")}
    evaluators = get_evaluators(decl_id)
    total = len(evaluators)
    if total <= 0:
        return {"ok": False, "msg": "暂无可参评人员。"}
    ev_names = [p["name"] for p in evaluators]
    pairs = []
    if isinstance(scores, dict):
        for k, v in scores.items():
            pairs.append((str(k), v))
    elif isinstance(scores, (list, tuple)):
        for idx, item in enumerate(scores):
            if isinstance(item, dict):
                nm = item.get("voter_name") or item.get("name") or (ev_names[idx] if idx < len(ev_names) else "")
                pairs.append((nm, item.get("score")))
            else:
                pairs.append((ev_names[idx] if idx < len(ev_names) else "", item))
    clean = []
    for nm, v in pairs:
        if nm not in ev_names:
            continue
        try:
            sc = float(v)
        except Exception:
            return {"ok": False, "msg": "评分必须为 0–100 的数字。"}
        if sc < 0 or sc > 100:
            return {"ok": False, "msg": "评分需在 0–100 之间。"}
        clean.append((nm, sc))
    n = len(clean)
    required = int(math.ceil(2.0 * total / 3.0))
    if n < required:
        return {"ok": False, "msg": "有效票数不足：参评 %d 人，需至少 %d 人（不低于 2/3）。" % (n, required)}
    avg = round(sum(sc for _, sc in clean) / n, 2)
    passed = avg >= 80
    now = db.now_str()
    with db.db() as conn:
        conn.execute("DELETE FROM promotion_evaluations WHERE declaration_id=?", (decl_id,))
        for nm, sc in clean:
            conn.execute("INSERT INTO promotion_evaluations (declaration_id, voter_name, score, comment, created_at) VALUES (?,?,?,?,?)",
                         (decl_id, nm, sc, "", now))
        new_status = "待科主任推荐" if passed else "待民主测评"
        conn.execute("UPDATE promotion_declarations SET eval_avg=?, eval_votes=?, eval_total=?, eval_passed=?, eval_at=?, status=?, updated_at=? WHERE id=?",
                     (avg, n, total, 1 if passed else 0, now, new_status, now, decl_id))
        db.add_log(operator, "晋升", "科室民主测评" if passed else "科室民主测评未通过",
                   target="%s · %s" % (decl.get("person_name") or "", decl.get("to_level") if decl.get("channel") == "院内能级晋升" else decl.get("to_title")),
                   new_value="通过（平均分 %.2f）" % avg if passed else "未通过（平均分 %.2f）" % avg,
                   detail="平均分 %.2f；参评 %d/%d；通过线 80 分" % (avg, n, total), conn=conn)
    return {"ok": True, "passed": passed, "avg": avg, "votes": n, "total": total, "status": new_status}


# ---------------------------------------------------------------------------
# 推荐 / 上报 / 结果回写
# ---------------------------------------------------------------------------
def sign_recommendation(decl_id, opinion, operator):
    if operator != "科主任":
        return {"ok": False, "msg": "须由科主任（陈志远）签署科室推荐意见。"}
    opinion = (opinion or "").strip()
    if not opinion:
        return {"ok": False, "msg": "请填写科室推荐意见。"}
    decl = _fetch_decl(decl_id)
    if decl is None:
        return {"ok": False, "msg": "申报记录不存在。"}
    if decl.get("status") != "待科主任推荐":
        return {"ok": False, "msg": "当前状态为「%s」，仅待科主任推荐可签署推荐意见。" % (decl.get("status") or "")}
    now = db.now_str()
    with db.db() as conn:
        conn.execute("UPDATE promotion_declarations SET status='待上报', recommendation=?, recommend_by=?, recommend_at=?, updated_at=? WHERE id=?",
                     (opinion, operator, now, now, decl_id))
        db.add_log(operator, "晋升", "科主任签署科室推荐意见",
                   target="%s · %s" % (decl.get("person_name") or "", decl.get("to_level") if decl.get("channel") == "院内能级晋升" else decl.get("to_title")),
                   old_value="待科主任推荐", new_value="待上报", reason=opinion,
                   detail="科室推荐意见：%s" % opinion, conn=conn)
    return {"ok": True, "status": "待上报"}


def report_to_hr(decl_id, operator):
    if operator not in APPROVERS:
        return {"ok": False, "msg": "仅审核人（科主任 / 护士长）可上报院人事处/医务处。"}
    decl = _fetch_decl(decl_id)
    if decl is None:
        return {"ok": False, "msg": "申报记录不存在。"}
    if decl.get("status") != "待上报":
        return {"ok": False, "msg": "当前状态为「%s」，仅待上报可上报院人事处/医务处。" % (decl.get("status") or "")}
    now = db.now_str()
    with db.db() as conn:
        conn.execute("UPDATE promotion_declarations SET status='已上报院人事处/医务处', reported_by=?, reported_at=?, updated_at=? WHERE id=?",
                     (operator, now, now, decl_id))
        db.add_log(operator, "晋升", "上报院人事处/医务处",
                   target="%s · %s" % (decl.get("person_name") or "", decl.get("to_level") if decl.get("channel") == "院内能级晋升" else decl.get("to_title")),
                   old_value="待上报", new_value="已上报院人事处/医务处",
                   detail="科室环节不含公示；院内统一公示由人事处组织", conn=conn)
    return {"ok": True, "status": "已上报院人事处/医务处"}


def scheduling_effects(person_after):
    """晋升后回写后的排班规则联动说明。"""
    effects = []
    if person_after.get("category") == "医生" and rules.title_rank(person_after.get("title")) >= 2:
        effects.append("主治医师及以上自动获得二线班资格")
    lv = rules.level_rank(person_after.get("nurse_level"))
    if person_after.get("nurse_level"):
        if lv >= 3:
            effects.append("N3 解锁护理组长候选资格")
        if lv >= 2:
            effects.append("满足 N2+ 护理带教/夜班覆盖资格")
    return effects


def finalize_promotion(decl_id, passed, result_note, operator):
    if operator not in APPROVERS:
        return {"ok": False, "msg": "仅审核人（科主任 / 护士长）可回写晋升结果。"}
    decl = _fetch_decl(decl_id)
    if decl is None:
        return {"ok": False, "msg": "申报记录不存在。"}
    if decl.get("status") != "已上报院人事处/医务处":
        return {"ok": False, "msg": "当前状态为「%s」，须已上报院人事处/医务处后方可回写结果。" % (decl.get("status") or "")}
    person = db.get_person(decl["person_id"])
    if person is None:
        return {"ok": False, "msg": "人员不存在。"}
    result_note = (result_note or "").strip()
    now = db.now_str()
    is_level = decl.get("channel") == "院内能级晋升"
    target = decl.get("to_level") if is_level else decl.get("to_title")
    old_label = (person.get("nurse_level") or "") if is_level else (person.get("title") or "")
    field = "nurse_level" if is_level else "title"
    effects = []
    with db.db() as conn:
        if passed:
            conn.execute("UPDATE promotion_declarations SET status='已通过（已回写）', result='通过', result_note=?, result_by=?, result_at=?, updated_at=? WHERE id=?",
                         (result_note, operator, now, now, decl_id))
            conn.execute("UPDATE persons SET %s=? WHERE id=?" % field, (target, person["id"]))
            # 同一事务内尚未提交：用本地字典计算晋升后的排班联动说明，避免另开连接读不到更新
            after = dict(person)
            after[field] = target
            effects = scheduling_effects(after)
            db.add_log(operator, "晋升", "晋升结果回写",
                       target="%s · %s" % (person["name"], target), old_value=old_label, new_value=target,
                       reason=result_note,
                       detail="晋升后回写 persons.%s；排班规则联动生效：%s" % (field, "；".join(effects) or "无"), conn=conn)
        else:
            conn.execute("UPDATE promotion_declarations SET status='未通过', result='不通过', result_note=?, result_by=?, result_at=?, updated_at=? WHERE id=?",
                         (result_note, operator, now, now, decl_id))
            db.add_log(operator, "晋升", "晋升结果回写（未通过）",
                       target="%s · %s" % (person["name"], target), old_value=old_label,
                       new_value="未通过（维持 %s）" % old_label, reason=result_note,
                       detail="院人事处/医务处结果回写：未通过，人员职称/能级不变", conn=conn)
    return {"ok": True, "status": "已通过（已回写）" if passed else "未通过", "effects": effects}


# ---------------------------------------------------------------------------
# 旧结构兼容（供 dashboard / training 旧接口）
# ---------------------------------------------------------------------------
def get_legacy_promotions():
    decls = list_declarations()
    out = []
    for d in decls:
        is_level = d.get("channel") == "院内能级晋升"
        st_raw = d.get("status") or ""
        if st_raw == "已通过（已回写）":
            st = "已完成"
        elif st_raw in ("未通过", "已驳回"):
            st = "未完成"
        else:
            st = "进行中"
        items = []
        for idx, it in enumerate(d.get("items") or []):
            note = it.get("text") or ""
            if it.get("detail"):
                note += "；" + it["detail"]
            if it.get("overridden"):
                note += "；人工修正：%s" % (it.get("override_note") or "")
            items.append({"id": idx + 1, "item_key": it["key"], "item_name": it["name"],
                          "met": 1 if it["met"] else 0, "auto": 0, "note": note})
        met_count = len([i for i in items if i["met"]])
        total_count = len(items)
        out.append({
            "id": d["id"], "person_id": d["person_id"], "person_name": d.get("person_name"),
            "group_name": d.get("group_name"), "current_level": d.get("current_level"),
            "from_level": d.get("from_level") if is_level else d.get("from_title"),
            "to_level": d.get("to_level") if is_level else d.get("to_title"),
            "from_title": d.get("from_title"), "to_title": d.get("to_title"),
            "channel": d.get("channel"), "target": d.get("to_level") if is_level else d.get("to_title"),
            "decl_status": st_raw, "status": st,
            "items": items, "met_count": met_count, "total_count": total_count,
            "progress": int(round(100.0 * met_count / total_count)) if total_count else 0,
            "all_met": total_count > 0 and met_count == total_count,
            "note": d.get("note") or "", "created_at": d.get("created_at") or "",
        })
    return out
