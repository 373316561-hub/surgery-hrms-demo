# -*- coding: utf-8 -*-
"""人员档案：新增与修改（含入离职/状态等字段校验），年假额度随工龄更新，全部留痕。"""
from datetime import date

import db
import scheduler as sch

TITLE_OPTIONS = {
    "医生": ["主任医师", "副主任医师", "主治医师", "住院医师"],
    "护士": ["主任护师", "副主任护师", "主管护师", "护师", "护士"],
    "医助": ["医助组长", "医助"],
}
GROUP_OPTIONS = {
    "医生": ["医疗一组", "医疗二组", "全科", "手术跟班"],
    "护士": ["护理一组", "护理二组", "机动", "手术跟班"],
    "医助": ["全科", "医疗一组", "医疗二组"],
}
NURSE_LEVELS = ["N0", "N1", "N2", "N3", "N4"]
FOLLOW_OPTIONS = ["陈志远", "医疗一组", "医疗二组"]


def _check_common(data):
    if not (data.get("title") or "").strip():
        return "请选择职称。"
    hire = data.get("hire_date")
    if isinstance(hire, str):
        try:
            hire = db.parse_date(hire)
        except Exception:
            return "入职日期格式无效。"
    if hire is None:
        return "请选择入职日期。"
    if hire > date.today():
        return "入职日期不能晚于今天。"
    return ""


def _note_added_leadership(person, note):
    return note


def add_person(data, operator):
    name = (data.get("name") or "").strip()
    category = data.get("category") or ""
    if not name:
        return {"ok": False, "msg": "请输入姓名。"}
    if category not in TITLE_OPTIONS:
        return {"ok": False, "msg": "请选择类别（医生/护士/医助）。"}
    if db.get_person_by_name(name) is not None:
        return {"ok": False, "msg": "姓名「%s」已存在，请勿重复添加。" % name}
    err = _check_common(data)
    if err:
        return {"ok": False, "msg": err}
    title = data.get("title")
    if title not in TITLE_OPTIONS[category]:
        return {"ok": False, "msg": "职称与类别不匹配。"}
    nurse_level = data.get("nurse_level") or ""
    group_name = data.get("group_name") or ""
    follow_target = data.get("follow_target") or ""
    if category == "护士":
        if nurse_level not in NURSE_LEVELS:
            return {"ok": False, "msg": "护士必须选择护士层级（N0–N4）。"}
        if group_name not in GROUP_OPTIONS["护士"]:
            return {"ok": False, "msg": "请选择所属护理组。"}
    elif category == "医生":
        nurse_level = ""
        follow_target = ""
        if group_name not in GROUP_OPTIONS["医生"]:
            return {"ok": False, "msg": "请选择所属医疗组。"}
    else:
        nurse_level = ""
        if follow_target not in FOLLOW_OPTIONS:
            return {"ok": False, "msg": "请选择医助跟随对象。"}
        group_name = "全科" if follow_target == "陈志远" else follow_target
    hire = data.get("hire_date")
    hire_s = hire.isoformat() if isinstance(hire, date) else str(hire)
    note = (data.get("note") or "").strip()
    status = data.get("status") or "在岗"
    if status not in ("在岗", "离职"):
        status = "在岗"
    now = db.now_str()
    with db.db() as conn:
        conn.execute(
            "INSERT INTO persons (name, category, title, nurse_level, group_name, follow_target, hire_date, status, note, "
            "is_director, is_leader, needs_backup, can_solo_night, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (name, category, title, nurse_level, group_name, follow_target, hire_s, status, note, 0, 0, 0, 0, now))
        desc = "类别：%s；职称：%s；层级：%s；组别：%s；跟随对象：%s；入职日期：%s；状态：%s；年假额度（按工龄自动）：%d 天" % (
            category, title, nurse_level or "—", group_name, follow_target or "—", hire_s, status,
            db.annual_leave_base(hire_s))
        db.add_log(operator, "人员档案", "新增人员", target=name, new_value=desc,
                   detail=("备注：" + note) if note else "", conn=conn)
    return {"ok": True}


def update_person(person_id, data, operator):
    person = db.get_person(person_id)
    if person is None:
        return {"ok": False, "msg": "人员不存在。"}
    category = person["category"]
    err = _check_common(data)
    if err:
        return {"ok": False, "msg": err}
    title = data.get("title")
    if title not in TITLE_OPTIONS[category]:
        return {"ok": False, "msg": "职称与类别不匹配。"}
    nurse_level = data.get("nurse_level") or ""
    group_name = data.get("group_name") or ""
    follow_target = data.get("follow_target") or ""
    if category == "护士":
        if nurse_level not in NURSE_LEVELS:
            return {"ok": False, "msg": "护士必须选择护士层级（N0–N4）。"}
        if group_name not in GROUP_OPTIONS["护士"]:
            return {"ok": False, "msg": "请选择所属护理组。"}
        follow_target = ""
    elif category == "医生":
        nurse_level = ""
        follow_target = ""
        if group_name not in GROUP_OPTIONS["医生"]:
            return {"ok": False, "msg": "请选择所属医疗组。"}
    else:
        nurse_level = ""
        if follow_target not in FOLLOW_OPTIONS:
            return {"ok": False, "msg": "请选择医助跟随对象。"}
        group_name = "全科" if follow_target == "陈志远" else follow_target
    hire = data.get("hire_date")
    hire_s = hire.isoformat() if isinstance(hire, date) else str(hire)
    note = (data.get("note") or "").strip()
    status = data.get("status") or person["status"]
    if person["status"] == "支援中":
        status = "支援中"  # 支援中状态由派遣支援流程维护
    elif status not in ("在岗", "离职"):
        status = person["status"]

    old_annual = db.annual_leave_base(person["hire_date"])
    new_annual = db.annual_leave_base(hire_s)
    old_map = {
        "职称": person["title"], "护士层级": person.get("nurse_level") or "", "组别": person.get("group_name") or "",
        "跟随对象": person.get("follow_target") or "", "入职日期": person["hire_date"], "状态": person["status"],
        "备注": person.get("note") or "",
    }
    new_map = {
        "职称": title, "护士层级": nurse_level, "组别": group_name, "跟随对象": follow_target,
        "入职日期": hire_s, "状态": status, "备注": note,
    }
    changed_old = []
    changed_new = []
    for k in ["职称", "护士层级", "组别", "跟随对象", "入职日期", "状态", "备注"]:
        if (old_map[k] or "") != (new_map[k] or ""):
            changed_old.append("%s=%s" % (k, old_map[k] or "—"))
            changed_new.append("%s=%s" % (k, new_map[k] or "—"))
    if not changed_old:
        return {"ok": False, "msg": "未修改任何字段。"}
    now = db.now_str()
    with db.db() as conn:
        conn.execute(
            "UPDATE persons SET title=?, nurse_level=?, group_name=?, follow_target=?, hire_date=?, status=?, note=? WHERE id=?",
            (title, nurse_level, group_name, follow_target, hire_s, status, note, person_id))
        detail_parts = []
        if old_annual != new_annual:
            detail_parts.append("年假额度随工龄更新：原 %d 天 → 新 %d 天（人工调整保留）" % (old_annual, new_annual))
        if status == "离职" and person["status"] != "离职":
            detail_parts.append("状态变更为离职：仅从草稿月份移除排班并自动重算，已发布月份保留历史排班")
        db.add_log(operator, "人员档案", "修改人员信息", target=person["name"],
                   old_value="；".join(changed_old), new_value="；".join(changed_new),
                   detail="；".join(detail_parts), conn=conn)
    removed_note = ""
    if status == "离职" and person["status"] != "离职":
        res = sch.remove_person_from_draft_months(person_id, operator, reason_text="离职退出草稿排班")
        if res:
            removed_note = "；已从草稿月份移除排班：" + "、".join("%s（%d 条）" % (r["month"], r["removed_rows"]) for r in res)
    return {"ok": True, "removed_note": removed_note}
