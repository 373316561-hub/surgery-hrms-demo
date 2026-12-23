# -*- coding: utf-8 -*-
"""培训带教与晋升管理：继教学分台账（补录留痕）、护士层级晋级培训清单、晋升条件核对与确认。"""
import csv
import io
from datetime import date, datetime

import db
import support

ANNUAL_REQUIRED_CREDITS = 25
CREDIT_TYPES = ["线上继教课程", "院内专题讲座", "学术会议", "自学与考核", "省级继续教育项目",
                "市级继教项目", "院内培训", "岗前培训", "其他"]

PHYSICIAN_TRAINING_LISTS = [
    ("住院医师 → 主治医师", ["完成住院医师规范化培训并考核合格", "取得执业医师资格并完成注册",
                         "独立管理床位与病历质控考核合格", "年度继续教育学分 ≥ 25 分（不少于 90 学时）",
                         "近 3 年年度考核均合格以上"]),
    ("主治医师 → 副主任医师", ["任主治医师满 5 年（任职年限）", "累计一年以上基层 / 对口支援经历（援外、援藏、援疆、援青优先）",
                          "年度继续教育学分 ≥ 25 分（不少于 90 学时）", "主持或参与院级及以上科研课题 / 发表专业论文",
                          "承担住院医师带教与科室业务培训", "近 3 年年度考核均合格以上，无投诉 / 差错 / 处分影响期"]),
    ("副主任医师 → 主任医师", ["任副主任医师满 5 年", "累计一年以上基层 / 对口支援经历",
                          "年度继续教育学分 ≥ 25 分（不少于 90 学时）", "主持科研项目或发表高水平专业论文",
                          "指导下级医师并承担教学查房", "近 3 年年度考核均合格以上"]),
]

LEVEL_TRAINING_LISTS = [
    ("N0 → N1", ["完成岗前培训并考核合格", "基础护理操作 20 项考核通过", "心肺复苏（CPR）培训合格",
                 "护理文书书写规范培训", "跟班带教满 1 个月并考核合格"]),
    ("N1 → N2", ["专科护理理论培训 ≥ 40 学时", "常用抢救流程演练考核通过", "独立值班考核合格",
                 "参加护理查房 ≥ 4 次", "年度继续教育学分 ≥ 20 分"]),
    ("N2 → N3", ["任 N2 满 3 年（任职年限）", "年度继续教育学分 ≥ 25 分（继教学分）",
                 "专科护理培训 ≥ 60 学时（专科培训学时）", "带教 N0/N1 护士 ≥ 1 名（带教记录）",
                 "主持护理查房 ≥ 2 次", "发表护理论文或参与院内课题 1 项"]),
    ("N3 → N4", ["任 N3 满 3 年", "省级及以上专科护士培训合格", "年度继续教育学分 ≥ 30 分",
                 "主持护理质量改进项目 1 项", "带教 N1/N2 护士 ≥ 2 名"]),
]


def list_credits(year=None, person_id=None):
    year = year or date.today().year
    sql = ("SELECT c.*, p.name AS person_name, p.nurse_level, p.group_name FROM training_credits c "
           "JOIN persons p ON p.id=c.person_id WHERE c.year=?")
    args = [year]
    if person_id:
        sql += " AND c.person_id=?"
        args.append(person_id)
    sql += " ORDER BY c.id DESC"
    with db.db() as conn:
        return db.rows_to_dicts(conn.execute(sql, args).fetchall())


def total_credits(person_id, year=None):
    year = year or date.today().year
    with db.db() as conn:
        r = conn.execute("SELECT COALESCE(SUM(points), 0) FROM training_credits WHERE person_id=? AND year=?",
                         (person_id, year)).fetchone()
        return round(float(r[0] or 0), 1)


def exemption_status(person_id, year=None):
    """学分视同最终口径：支援模块自动判定 + credit_exempt_overrides 人工调整（启用/停用）。"""
    year = int(year or date.today().year)
    try:
        base = support.credit_exemption(person_id, year)
    except Exception:
        base = {"exempt": False, "months": 0, "task_name": "", "reason": ""}
    out = dict(base)
    out.setdefault("months", 0)
    out.setdefault("task_name", "")
    out["override"] = False
    out["override_reason"] = ""
    out["override_operator"] = ""
    out["override_at"] = ""
    try:
        with db.db() as conn:
            r = conn.execute("SELECT * FROM credit_exempt_overrides WHERE person_id=? AND year=?", (person_id, year)).fetchone()
    except Exception:
        r = None
    if r is not None:
        ov = dict(r)
        out["override"] = True
        out["override_reason"] = ov.get("reason") or ""
        out["override_operator"] = ov.get("operator") or ""
        out["override_at"] = ov.get("updated_at") or ov.get("created_at") or ""
        if int(ov.get("enabled") or 0) == 1:
            merged = "人工调整启用：%s" % (ov.get("reason") or "")
            if base.get("reason"):
                merged += "；" + base.get("reason")
            out["exempt"] = True
            out["reason"] = merged
        else:
            out["exempt"] = False
            out["reason"] = "人工调整停用：%s" % (ov.get("reason") or "")
    return out


def effective_credit_status(person_id, year=None):
    """学分达标口径（含支援学分视同与人工调整）：返回 regular/exempt/exempt_reason/total_display/required/met/gap。"""
    year = int(year or date.today().year)
    regular = total_credits(person_id, year)
    ex = exemption_status(person_id, year)
    exempt = bool(ex.get("exempt"))
    total_display = ANNUAL_REQUIRED_CREDITS if (exempt and regular < ANNUAL_REQUIRED_CREDITS) else regular
    met = (regular >= ANNUAL_REQUIRED_CREDITS) or exempt
    gap = 0.0 if met else round(ANNUAL_REQUIRED_CREDITS - regular, 1)
    return {"regular": regular, "exempt": exempt, "exempt_reason": ex.get("reason") or "",
            "total_display": total_display, "required": ANNUAL_REQUIRED_CREDITS, "met": met, "gap": gap,
            "exemption": ex, "override": bool(ex.get("override")),
            "override_reason": ex.get("override_reason") or "", "override_operator": ex.get("override_operator") or "",
            "override_at": ex.get("override_at") or ""}


def _credit_row(p, year):
    got = total_credits(p["id"], year)
    st = effective_credit_status(p["id"], year)
    return {"person": p, "total": got, "required": ANNUAL_REQUIRED_CREDITS, "gap": st["gap"], "met": st["met"],
            "effective": st["total_display"], "total_display": st["total_display"],
            "exempt": st["exempt"], "exempt_reason": st["exempt_reason"], "status": st,
            "override": st["override"], "override_reason": st["override_reason"],
            "override_operator": st["override_operator"], "override_at": st["override_at"]}


def credit_summary(year=None):
    year = year or date.today().year
    persons = db.get_persons()
    res = []
    for p in persons:
        if p["category"] != "护士":
            continue
        res.append(_credit_row(p, year))
    res.sort(key=lambda x: (x["met"], x["person"]["id"]))
    return res


def all_credit_status(year=None):
    """全员学分达标状态（含支援中人员的学分视同）。"""
    year = year or date.today().year
    return [_credit_row(p, year) for p in db.get_persons()]


def credit_exemption_cards(year=None):
    """当前生效（自动或人工启用）学分视同的人员列表：[{"person": p, "exemption": dict}]。"""
    year = year or date.today().year
    res = []
    for row in all_credit_status(year):
        if row["exempt"]:
            res.append({"person": row["person"], "exemption": row["status"]["exemption"], "status": row["status"]})
    return res


def set_exemption_override(person_id, year, enabled, reason, operator):
    """人工调整学分视同标记（启用/停用）；仅审核人，理由必填并留痕。"""
    reason = (reason or "").strip()
    if not reason:
        return {"ok": False, "msg": "人工调整学分视同标记必须填写理由。"}
    if operator not in ("科主任", "护士长"):
        return {"ok": False, "msg": "仅审核人可人工调整学分视同标记。"}
    person = db.get_person(person_id)
    if person is None:
        return {"ok": False, "msg": "人员不存在。"}
    year = int(year or date.today().year)
    before = exemption_status(person_id, year)
    if before.get("override"):
        if int(before.get("override_enabled", 1 if before.get("exempt") else 0)) == 1 and not before.get("exemption", {}).get("exempt"):
            pass
    # 原生效状态：自动 / 停用 / 人工启用
    if before.get("override") and before.get("override_reason"):
        # 有覆盖记录：判断原覆盖是否启用（exempt True 且 reason 以人工调整启用开头 → 人工启用）
        if before.get("exempt") and (before.get("reason") or "").startswith("人工调整启用"):
            old_state = "人工启用"
        elif before.get("exempt"):
            old_state = "自动"
        else:
            old_state = "停用"
    else:
        old_state = "自动" if before.get("exempt") else "停用"
    new_state = "生效" if enabled else "停用"
    now = db.now_str()
    with db.db() as conn:
        conn.execute(
            "INSERT INTO credit_exempt_overrides (person_id, year, enabled, reason, operator, created_at, updated_at) VALUES (?,?,?,?,?,?,?) "
            "ON CONFLICT(person_id, year) DO UPDATE SET enabled=excluded.enabled, reason=excluded.reason, operator=excluded.operator, updated_at=excluded.updated_at",
            (person_id, year, 1 if enabled else 0, reason, operator, now, now))
        db.add_log(operator, "培训带教", "人工调整学分视同标记",
                   target="%s · %d 年指令性任务学分视同" % (person["name"], year),
                   old_value=old_state, new_value=new_state, reason=reason,
                   detail="指令性任务学分视同标记由支援模块自动写入，不可通过手工学分或 CSV 修改；本次人工调整已留痕", conn=conn)
    return {"ok": True, "enabled": bool(enabled)}


def list_exempt_overrides(year=None):
    sql = ("SELECT o.*, p.name AS person_name FROM credit_exempt_overrides o LEFT JOIN persons p ON p.id=o.person_id WHERE 1=1")
    args = []
    if year:
        sql += " AND o.year=?"
        args.append(int(year))
    sql += " ORDER BY o.updated_at DESC, o.id DESC"
    with db.db() as conn:
        return db.rows_to_dicts(conn.execute(sql, args).fetchall())


def ledger_matrix(years=None):
    """全员逐年学分矩阵：[{"person": p, "years": {y: status_dict}}]。"""
    yr = date.today().year
    years = years or [yr - 2, yr - 1, yr]
    out = []
    for p in db.get_persons():
        row = {"person": p, "years": {}}
        for y in years:
            row["years"][y] = effective_credit_status(p["id"], y)
        out.append(row)
    return out


def sync_promotion_credits(person_id, year=None, operator=None):
    """把继教学分台账同步到晋升核对表的自动项（继教学分）。返回是否有变化。"""
    year = year or date.today().year
    got = total_credits(person_id, year)
    met = 1 if got >= ANNUAL_REQUIRED_CREDITS else 0
    gap = round(max(0.0, ANNUAL_REQUIRED_CREDITS - got), 1)
    if met:
        note = "年度要求 %d 分，已获 %.1f 分（已达标）" % (ANNUAL_REQUIRED_CREDITS, got)
    else:
        note = "年度要求 %d 分，已获 %.1f 分（差 %.1f 分）" % (ANNUAL_REQUIRED_CREDITS, got, gap)
    changed = False
    now = db.now_str()
    with db.db() as conn:
        promos = conn.execute("SELECT pr.*, p.name AS person_name FROM promotions pr JOIN persons p ON p.id=pr.person_id WHERE pr.person_id=? AND pr.status='进行中'",
                              (person_id,)).fetchall()
        for pr in promos:
            item = conn.execute("SELECT * FROM promotion_items WHERE promotion_id=? AND item_key='credits'", (pr["id"],)).fetchone()
            if item is None:
                continue
            old_met = int(item["met"])
            if old_met != met or (item["note"] or "") != note:
                conn.execute("UPDATE promotion_items SET met=?, note=?, updated_by=?, updated_at=? WHERE id=?",
                             (met, note, operator or "系统", now, item["id"]))
            if old_met != met:
                changed = True
                conn.execute(
                    "INSERT INTO audit_logs (ts, operator, module, action, target, old_value, new_value, forced, reason, detail) VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (now, operator or "系统", "晋升", "继教学分自动同步", "%s %s 继教学分" % (pr["person_name"], pr["from_level"] + "→" + pr["to_level"]),
                     "未满足（%.1f 分）" % (ANNUAL_REQUIRED_CREDITS - gap if not met else got),
                     ("已满足（%.1f 分）" % got) if met else ("未满足（%.1f 分）" % got),
                     0, note, "晋升核对表继教学分项随学分台账自动更新"))
    # v0.24：学分变化后刷新新申报（预审未通过/待提交）的预审状态
    try:
        import promotion as promo_mod
        for d in promo_mod.list_declarations(person_id=person_id):
            if d.get("status") in ("预审未通过", "待提交"):
                promo_mod.refresh_declaration_status(d["id"])
    except Exception:
        pass
    return changed


def add_credit(person_id, year, credit_type, points, note, operator, project_name="", obtained_date=""):
    """手工录入/补录继教学分（全员可录入；项目名称缺省兼容旧调用；依据说明必填）。"""
    note = (note or "").strip()
    person = db.get_person(person_id)
    if person is None:
        return {"ok": False, "msg": "请选择人员录入继教学分。"}
    if not note:
        return {"ok": False, "msg": "请填写学分说明（依据）。"}
    try:
        points = round(float(points), 1)
    except Exception:
        return {"ok": False, "msg": "分值必须是数字。"}
    if points <= 0 or points > 50:
        return {"ok": False, "msg": "单次补录分值需在 0–50 分之间。"}
    if credit_type not in CREDIT_TYPES:
        credit_type = "其他"
    project_name = (project_name or "").strip() or "继续教育项目"
    year = int(year or date.today().year)
    obtained_date = (obtained_date or "").strip()
    if obtained_date:
        try:
            od = datetime.strptime(obtained_date, "%Y-%m-%d").date()
        except Exception:
            return {"ok": False, "msg": "获得日期格式无效，请使用 YYYY-MM-DD。"}
        obtained_date = od.isoformat()
    else:
        obtained_date = "%04d-01-01" % year
    before = total_credits(person_id, year)
    now = db.now_str()
    with db.db() as conn:
        conn.execute(
            "INSERT INTO training_credits (person_id, year, credit_type, points, note, operator, created_at, project_name, obtained_date) VALUES (?,?,?,?,?,?,?,?,?)",
            (person_id, year, credit_type, points, note, operator, now, project_name, obtained_date))
        after = before + points
        db.add_log(operator, "培训带教", "补录继教学分", target="%s · %d 年度" % (person["name"], year),
                   old_value="已获 %.1f 分" % before, new_value="已获 %.1f 分" % after,
                   reason=note, detail="项目名称：%s；类别：%s；分值：%.1f 分；获得日期：%s；依据说明：%s" % (
                       project_name, credit_type, points, obtained_date, note), conn=conn)
    sync_promotion_credits(person_id, year, operator)
    return {"ok": True, "total": after}


CREDIT_TYPE_ALIASES = {
    "省级继教项目": "省级继续教育项目", "省级继教": "省级继续教育项目",
    "市级继教项目": "市级继教项目", "院级培训": "院内培训", "院内讲座": "院内培训",
    "线上学习": "线上继教课程", "线上课程": "线上继教课程", "学术会议": "学术会议",
    "其他": "其他",
}


def _parse_import_date(s):
    s = (s or "").strip()
    if not s:
        return None
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d"):
        try:
            return datetime.strptime(s, fmt).date()
        except Exception:
            continue
    return None


def import_credits_csv(file_obj_or_bytes_or_str, operator, filename=""):
    """离线 CSV 批量导入学分台账（模拟从省级继教平台导出台账导入）；姓名须精确匹配系统人员。"""
    raw = None
    if hasattr(file_obj_or_bytes_or_str, "getvalue"):
        try:
            raw = file_obj_or_bytes_or_str.getvalue()
        except Exception:
            raw = None
    elif isinstance(file_obj_or_bytes_or_str, bytes):
        raw = file_obj_or_bytes_or_str
    elif isinstance(file_obj_or_bytes_or_str, str):
        raw = file_obj_or_bytes_or_str.encode("utf-8")
    text = ""
    if isinstance(raw, bytes):
        for enc in ("utf-8-sig", "gbk", "utf-8"):
            try:
                text = raw.decode(enc)
                break
            except Exception:
                continue
        if not text:
            text = raw.decode("utf-8", errors="ignore")
    else:
        text = str(raw or "")
    text = text.replace("﻿", "")
    lines = [ln for ln in text.splitlines() if ln.strip()]
    header_err = {"ok": False, "imported": 0, "skipped": 0, "errors": [],
                  "msg": "CSV 内容为空或缺少表头（姓名,项目,类别,学分,日期）。"}
    if not lines:
        return header_err
    reader = csv.reader(io.StringIO(text))
    try:
        header = [h.strip().replace("﻿", "") for h in next(reader)]
    except Exception:
        return header_err
    need = ["姓名", "项目", "类别", "学分", "日期"]
    idx = {}
    for k in need:
        if k not in header:
            return {"ok": False, "imported": 0, "skipped": 0, "errors": [],
                    "msg": "CSV 缺少必需列：%s（需包含：姓名 / 项目 / 类别 / 学分 / 日期）。" % k}
        idx[k] = header.index(k)
    persons_by_name = {p["name"]: p for p in db.get_persons()}
    imported = 0
    skipped = 0
    errors = []
    affected = set()
    years = set()
    now = db.now_str()
    rows = list(reader)
    with db.db() as conn:
        for i, cols in enumerate(rows):
            rownum = i + 2
            if not any((c or "").strip() for c in cols):
                continue
            def _get(k):
                j = idx[k]
                return (cols[j] if j < len(cols) else "").strip()
            name = _get("姓名")
            project = _get("项目")
            ctype_raw = _get("类别")
            pts_raw = _get("学分")
            date_raw = _get("日期")
            reason = ""
            p = persons_by_name.get(name)
            if p is None:
                reason = "姓名未匹配到系统人员：%s" % name
            elif not project:
                reason = "项目名称为空"
            dt = None
            if not reason:
                dt = _parse_import_date(date_raw)
                if dt is None:
                    reason = "日期无效"
            pts = None
            if not reason:
                try:
                    pts = round(float(pts_raw), 1)
                    if pts <= 0 or pts > 50:
                        raise ValueError
                except Exception:
                    reason = "学分无效"
            if reason:
                skipped += 1
                errors.append({"row": rownum, "name": name, "reason": reason})
                continue
            ctype = ctype_raw if ctype_raw in CREDIT_TYPES else CREDIT_TYPE_ALIASES.get(ctype_raw, "其他")
            if ctype not in CREDIT_TYPES:
                ctype = "其他"
            year = dt.year
            note = "依据：模拟从省级继教平台导出台账导入（%s，第 %d 行）" % (filename or "CSV 台账", rownum)
            conn.execute(
                "INSERT INTO training_credits (person_id, year, credit_type, points, note, operator, created_at, project_name, obtained_date) VALUES (?,?,?,?,?,?,?,?,?)",
                (p["id"], year, ctype, pts, note, operator, now, project, dt.isoformat()))
            imported += 1
            affected.add(p["id"])
            years.add(year)
    if imported <= 0:
        return {"ok": False, "imported": 0, "skipped": skipped, "errors": errors,
                "msg": "未导入任何有效记录：%s" % ("；".join("第 %d 行 %s：%s" % (e["row"], e["name"], e["reason"]) for e in errors[:5]) or "CSV 无数据行")}
    err_txt = "；".join("第 %d 行 %s：%s" % (e["row"], e["name"], e["reason"]) for e in errors[:6]) or "无"
    db.add_log(operator, "培训带教", "CSV 批量导入学分", target=filename or "继教台账 CSV",
               new_value="成功导入 %d 条，跳过 %d 条" % (imported, skipped),
               detail="来源说明：模拟从省级继教平台导出台账导入；涉及年度：%s；跳过原因：%s" % (
                   "、".join(str(y) for y in sorted(years)) or "无", err_txt))
    for pid in affected:
        for y in years:
            try:
                sync_promotion_credits(pid, y, operator)
            except Exception:
                pass
    return {"ok": True, "imported": imported, "skipped": skipped, "errors": errors,
            "msg": "CSV 导入完成：成功导入 %d 条，跳过 %d 条。" % (imported, skipped)}


def _recompute_items(conn, promotion_id):
    promo = conn.execute("SELECT * FROM promotions WHERE id=?", (promotion_id,)).fetchone()
    if promo is None:
        return None, []
    items = db.rows_to_dicts(conn.execute("SELECT * FROM promotion_items WHERE promotion_id=? ORDER BY id", (promotion_id,)).fetchall())
    year = date.today().year
    for it in items:
        if it["auto"]:
            got = total_credits(promo["person_id"], year)
            met = 1 if got >= ANNUAL_REQUIRED_CREDITS else 0
            gap = round(max(0.0, ANNUAL_REQUIRED_CREDITS - got), 1)
            note = ("年度要求 %d 分，已获 %.1f 分（已达标）" % (ANNUAL_REQUIRED_CREDITS, got)) if met else \
                   ("年度要求 %d 分，已获 %.1f 分（差 %.1f 分）" % (ANNUAL_REQUIRED_CREDITS, got, gap))
            if int(it["met"]) != met or (it.get("note") or "") != note:
                conn.execute("UPDATE promotion_items SET met=?, note=? WHERE id=?", (met, note, it["id"]))
                it["met"] = met
                it["note"] = note
    return dict(promo), items


def _legacy_old_promotions():
    """旧 promotion_items 表的核对表（兼容保留，不供新页面使用）。"""
    with db.db() as conn:
        promos = db.rows_to_dicts(conn.execute(
            "SELECT pr.*, p.name AS person_name, p.nurse_level AS current_level, p.group_name FROM promotions pr "
            "JOIN persons p ON p.id=pr.person_id ORDER BY pr.id DESC").fetchall())
        result = []
        for pr in promos:
            _, items = _recompute_items(conn, pr["id"])
            met_count = len([i for i in items if i["met"]])
            pr["items"] = items
            pr["met_count"] = met_count
            pr["total_count"] = len(items)
            pr["progress"] = int(round(100.0 * met_count / len(items))) if items else 0
            pr["all_met"] = len(items) > 0 and met_count == len(items)
            result.append(pr)
    return result


def get_promotions():
    """v0.24：返回新申报（promotion_declarations）的旧结构兼容列表（供 dashboard 等）。"""
    try:
        import promotion as promo_mod
        return promo_mod.get_legacy_promotions()
    except Exception:
        return _legacy_old_promotions()


def get_promotion(promotion_id):
    for pr in get_promotions():
        if pr["id"] == promotion_id:
            return pr
    return None


def toggle_promotion_item(item_id, met, note, operator):
    note = (note or "").strip()
    if not note:
        return {"ok": False, "msg": "人工修正条件项必须填写说明。"}
    with db.db() as conn:
        it = conn.execute("SELECT i.*, pr.person_id, pr.from_level, pr.to_level, pr.status AS promo_status, p.name AS person_name "
                          "FROM promotion_items i JOIN promotions pr ON pr.id=i.promotion_id JOIN persons p ON p.id=pr.person_id WHERE i.id=?",
                          (item_id,)).fetchone()
        if it is None:
            return {"ok": False, "msg": "条件项不存在。"}
        it = dict(it)
        if it["auto"]:
            return {"ok": False, "msg": "「%s」由继教学分台账自动判定，请在学分台账中补录学分。" % it["item_name"]}
        if it["promo_status"] != "进行中":
            return {"ok": False, "msg": "该晋升流程已完成，不能再修改条件项。"}
        old_met = int(it["met"])
        new_met = 1 if met else 0
        if old_met == new_met:
            return {"ok": False, "msg": "状态未变化。"}
        conn.execute("UPDATE promotion_items SET met=?, note=?, updated_by=?, updated_at=? WHERE id=?",
                     (new_met, note, operator, db.now_str(), item_id))
        db.add_log(operator, "晋升", "人工修正晋升条件项",
                   target="%s %s→%s · %s" % (it["person_name"], it["from_level"], it["to_level"], it["item_name"]),
                   old_value="已满足" if old_met else "未满足", new_value="已满足" if new_met else "未满足",
                   reason=note, conn=conn)
    return {"ok": True}


def confirm_promotion(promotion_id, operator):
    with db.db() as conn:
        promo, items = _recompute_items(conn, promotion_id)
        if promo is None:
            return {"ok": False, "msg": "晋升记录不存在。"}
        if promo["status"] != "进行中":
            return {"ok": False, "msg": "该晋升流程已完成。"}
        unmet = [i["item_name"] for i in items if not i["met"]]
        if unmet:
            return {"ok": False, "msg": "仍有未满足条件：%s，不能确认晋升。" % "、".join(unmet)}
        person = conn.execute("SELECT * FROM persons WHERE id=?", (promo["person_id"],)).fetchone()
        if person is None:
            return {"ok": False, "msg": "人员不存在。"}
        now = db.now_str()
        conn.execute("UPDATE promotions SET status='已完成', completed_at=?, operator=? WHERE id=?", (now, operator, promotion_id))
        conn.execute("UPDATE persons SET nurse_level=? WHERE id=?", (promo["to_level"], promo["person_id"]))
        db.add_log(operator, "晋升", "确认晋升", target="%s %s→%s" % (person["name"], promo["from_level"], promo["to_level"]),
                   old_value="%s（进行中，进度 %d%%）" % (promo["from_level"], int(round(100.0 * len([i for i in items if i["met"]]) / len(items))) if items else 0),
                   new_value="%s（已完成）" % promo["to_level"],
                   detail="全部 %d 项条件已满足，护士层级更新为 %s，看板晋升待办已消除" % (len(items), promo["to_level"]), conn=conn)
    return {"ok": True}


def pending_promotions():
    return [p for p in get_promotions() if p["status"] == "进行中"]
