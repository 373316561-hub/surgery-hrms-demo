# -*- coding: utf-8 -*-
"""DeepSeek 大模型客户端与排班 AI 业务函数（可选在线建议层；仅标准库）。

安全约定：
- API Key 仅从环境变量 DEEPSEEK_API_KEY 或本机 .streamlit/secrets.toml 读取；
- 不在日志、界面、异常文案或返回值中输出 API Key / Authorization；
- 所有 AI 产出均为「建议」：解析结果须人工确认后经 preplan.add_condition 写入；
  周期分析只返回文字建议，不修改任何排班数据。规则引擎仍是排班合规与自动重排的执行层。
"""
import json
import os
import re
import time
import urllib.error
import urllib.request
from datetime import date

DEFAULT_MODEL = "deepseek-chat"
DEFAULT_BASE_URL = "https://api.deepseek.com"
_SECRETS_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".streamlit", "secrets.toml")


def _read_secrets_file():
    """Python 3.9 无 tomllib：用简单正则读取 .streamlit/secrets.toml 中 KEY = "value" 行。"""
    out = {}
    try:
        with open(_SECRETS_PATH, "r", encoding="utf-8") as f:
            for line in f:
                s = line.strip()
                if not s or s.startswith("#") or s.startswith("["):
                    continue
                m = re.match(r'^([A-Za-z0-9_]+)\s*=\s*["\'](.+?)["\']\s*(?:#.*)?$', s)
                if m:
                    out[m.group(1)] = m.group(2)
    except Exception:
        pass
    return out


def get_config():
    """读取 DeepSeek 配置（仅供内部使用，不写日志不展示）：环境变量优先，其次 st.secrets，其次 secrets.toml。"""
    api_key = ""
    model = ""
    base_url = ""
    source = ""
    env_key = (os.environ.get("DEEPSEEK_API_KEY") or "").strip()
    if env_key:
        api_key = env_key
        source = "env"
        model = (os.environ.get("DEEPSEEK_MODEL") or "").strip()
        base_url = (os.environ.get("DEEPSEEK_BASE_URL") or "").strip()
    if not api_key:
        try:
            import streamlit as st
            data = {}
            try:
                for k in ("DEEPSEEK_API_KEY", "DEEPSEEK_MODEL", "DEEPSEEK_BASE_URL"):
                    if k in st.secrets:
                        data[k] = st.secrets[k]
            except Exception:
                data = {}
            if data.get("DEEPSEEK_API_KEY"):
                api_key = str(data["DEEPSEEK_API_KEY"]).strip()
                source = "streamlit_secrets"
                model = str(data.get("DEEPSEEK_MODEL") or "").strip()
                base_url = str(data.get("DEEPSEEK_BASE_URL") or "").strip()
        except Exception:
            pass
    if not api_key:
        sec = _read_secrets_file()
        if sec.get("DEEPSEEK_API_KEY"):
            api_key = sec["DEEPSEEK_API_KEY"].strip()
            source = "secrets.toml"
            model = (sec.get("DEEPSEEK_MODEL") or "").strip()
            base_url = (sec.get("DEEPSEEK_BASE_URL") or "").strip()
    return {"api_key": api_key, "model": model or DEFAULT_MODEL, "base_url": (base_url or DEFAULT_BASE_URL).rstrip("/"),
            "source": source}


def is_configured():
    return bool(get_config().get("api_key"))


def chat(messages, temperature=0.2, max_tokens=700, timeout=45, response_format=None):
    """调用 DeepSeek Chat Completions；失败返回简短中文错误（不包含密钥/Authorization）。"""
    cfg = get_config()
    key = cfg.get("api_key")
    if not key:
        return {"ok": False, "error": "未配置 DeepSeek API Key"}
    url = cfg["base_url"] + "/chat/completions"
    body = {"model": cfg["model"], "messages": messages, "temperature": temperature,
            "max_tokens": max_tokens, "stream": False}
    if response_format:
        body["response_format"] = response_format
    data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST", headers={
        "Content-Type": "application/json",
        "Authorization": "Bearer " + key,
        "Accept": "application/json",
    })
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
        elapsed = round(time.time() - t0, 2)
        try:
            obj = json.loads(raw)
        except Exception:
            return {"ok": False, "error": "响应解析失败（非 JSON）"}
        try:
            content = obj["choices"][0]["message"]["content"]
        except Exception:
            return {"ok": False, "error": "响应格式异常（缺少回复内容）"}
        return {"ok": True, "content": content or "", "model": obj.get("model") or cfg["model"], "elapsed": elapsed}
    except urllib.error.HTTPError as e:
        code = getattr(e, "code", None)
        if code == 401:
            reason = "鉴权失败（HTTP 401）"
        elif code == 402:
            reason = "账户余额不足（HTTP 402）"
        elif code == 429:
            reason = "请求过于频繁（HTTP 429）"
        elif code in (400, 404, 422):
            reason = "请求无效（HTTP %s）" % code
        else:
            reason = "服务返回错误（HTTP %s）" % code
        return {"ok": False, "error": reason, "status": code}
    except urllib.error.URLError as e:
        try:
            rsn = str(getattr(e, "reason", "")).lower()
        except Exception:
            rsn = ""
        if "timed out" in rsn or "timeout" in rsn:
            return {"ok": False, "error": "请求超时"}
        return {"ok": False, "error": "网络不可用或无法连接 DeepSeek 服务"}
    except Exception as e:
        if "timed out" in str(e).lower() or "timeout" in str(e).lower():
            return {"ok": False, "error": "请求超时"}
        return {"ok": False, "error": "调用失败（网络或解析异常）"}


def parse_json_loose(text):
    """剥离 ```json 代码块并截取首 { 到末 } 后解析 JSON；失败返回 None。"""
    if not text:
        return None
    s = str(text).strip()
    s = re.sub(r"^```(?:json)?\s*", "", s, flags=re.IGNORECASE)
    s = re.sub(r"\s*```$", "", s)
    try:
        return json.loads(s)
    except Exception:
        pass
    i = s.find("{")
    j = s.rfind("}")
    if i >= 0 and j > i:
        try:
            return json.loads(s[i:j + 1])
        except Exception:
            return None
    return None


def parse_preplan_text(text, persons):
    """自然语言 → 排班前登记条目（建议；逐条本地校验，不写库）。

    演示稳定性加固（v0.2）：若模型偶发返回空 items / 无有效条目 / 可重试的调用失败，
    自动重试 1 次（temperature=0.0，提示词强调必须逐条输出、不得返回空数组）；
    鉴权/请求类 4xx 失败不重试；最多 2 次调用，不会无限重试。
    """
    text = (text or "").strip()
    if not text:
        return {"ok": False, "error": "请输入需要解析的登记内容（如：李婷1月5日休年假；刘思思1月3日外出学习）。"}
    cfg = get_config()
    if not cfg.get("api_key"):
        return {"ok": False, "error": "未配置 DeepSeek API Key"}
    import preplan
    active = [p for p in persons if p.get("status") == "在岗"]
    by_name = {p["name"]: p for p in active}
    today_s = date.today().isoformat()
    roster = "、".join("%s（%s·%s）" % (p["name"], p.get("title") or "", p.get("group_name") or "") for p in active)
    sys_prompt = (
        "你是三甲医院普外科排班管理员助手。只输出严格 JSON（json_object），格式："
        '{"items":[{"person_name":"姓名全称","reason_type":"休假|外出开会|外出学习|支教|其他不可排班事项",'
        '"start_date":"YYYY-MM-DD","end_date":"YYYY-MM-DD","detail":"具体事由"}]}。'
        "人员姓名必须与给定在岗人员名单中的姓名全称完全一致，否则不输出该条；"
        "日期基于今天 %s（YYYY-MM-DD），若用户只写月日且该日期早于今天则按下一年处理；"
        "结束日期未说明时等于开始日期；事由类别只能取给定五类，无法归类的用「其他不可排班事项」；"
        "detail 简洁保留原文关键信息。" % today_s)
    base_user = ("今天日期：%s\n在岗人员名单：%s\n事由类别：%s\n用户输入：%s\n请输出 JSON。"
                 % (today_s, roster, "、".join(preplan.REASON_TYPES), text))
    retry_hint = ("\n注意：必须逐条输出所有能识别的登记条目，不得返回空数组；"
                  "信息不全的条目也请按最接近的事由类别输出，由系统校验。")
    total_elapsed = 0.0
    last_model = cfg.get("model")
    final = {"ok": False, "error": "调用失败"}
    for attempt in (0, 1):
        user_prompt = base_user + (retry_hint if attempt == 1 else "")
        messages = [{"role": "system", "content": sys_prompt}, {"role": "user", "content": user_prompt}]
        res = chat(messages, temperature=0.0, max_tokens=900, response_format={"type": "json_object"})
        if (not res.get("ok")) and res.get("status") == 400:
            # 个别兼容性情况下去掉 response_format 重试
            res = chat(messages, temperature=0.0, max_tokens=900)
        if res.get("elapsed"):
            try:
                total_elapsed += float(res.get("elapsed") or 0)
            except Exception:
                pass
        if res.get("ok"):
            last_model = res.get("model") or last_model
        elapsed_out = round(total_elapsed, 2)
        if not res.get("ok"):
            final = {"ok": False, "error": res.get("error") or "调用失败"}
            st_code = res.get("status")
            # 鉴权/余额/请求类 4xx 不重试；网络、超时、限流或服务端错误可重试 1 次
            retryable = (st_code is None) or (st_code == 429) or (isinstance(st_code, int) and st_code >= 500)
            if attempt == 0 and retryable:
                continue
            return final
        obj = parse_json_loose(res.get("content") or "")
        if not isinstance(obj, dict) or not isinstance(obj.get("items"), list):
            final = {"ok": False, "error": "DeepSeek 返回内容无法解析为登记列表，请重试或手动登记。"}
            if attempt == 0:
                continue
            return final
        items = []
        for raw in (obj.get("items") or []):
            if not isinstance(raw, dict):
                continue
            pname = str(raw.get("person_name") or "").strip()
            rtype = str(raw.get("reason_type") or "").strip()
            sd = str(raw.get("start_date") or "").strip()
            ed = str(raw.get("end_date") or "").strip() or sd
            detail = str(raw.get("detail") or "").strip()
            err = ""
            p = by_name.get(pname)
            if p is None:
                err = "人员不在在岗名单或姓名非全称"
            if not err and rtype not in preplan.REASON_TYPES:
                err = "事由类别不合法"
            s_date = None
            e_date = None
            if not err:
                try:
                    s_date = date.fromisoformat(sd)
                    e_date = date.fromisoformat(ed)
                except Exception:
                    err = "日期格式须为 YYYY-MM-DD"
            days = None
            if not err:
                if e_date < s_date:
                    err = "结束日期早于开始日期"
                else:
                    days = (e_date - s_date).days + 1
                    if days > 60:
                        err = "单次登记天数不能超过 60 天"
            if not detail:
                detail = rtype
            items.append({
                "person_name": pname if pname else "—",
                "person_id": p["id"] if p is not None else None,
                "reason_type": rtype, "start_date": sd, "end_date": ed,
                "days": days, "detail": detail,
                "valid": err == "", "error": err,
            })
        final = {"ok": True, "items": items, "model": last_model, "elapsed": elapsed_out}
        if items and any(it.get("valid") for it in items):
            return final
        # 空 items / 无有效条目：首次自动重试 1 次；重试后仍如此则保留最后一次结果返回
        if attempt == 0:
            continue
        return final
    return final


def analyze_period(period_key):
    """基于当前周期数据生成排班智能分析建议（仅文字建议，不修改任何数据）。"""
    cfg = get_config()
    if not cfg.get("api_key"):
        return {"ok": False, "error": "未配置 DeepSeek API Key"}
    import db
    import rules
    import biweek
    import preplan
    if not biweek.is_valid_period_key(period_key):
        return {"ok": False, "error": "周期起始日无效"}
    info = biweek.period_info(period_key)
    meta = biweek.get_period(period_key)
    rows = biweek.get_period_rows(period_key)
    persons = db.get_persons()
    cfg_r = rules.get_config()
    conds = preplan.conditions_in_range(info["start_date"], info["end_date"], active_only=True)
    pre = preplan.precheck_period(period_key)
    status = meta["status"] if meta else "未生成"
    viols = biweek.validate_period(period_key, rows, persons, cfg_r) if rows else []
    staffing = rules.compute_group_staffing(persons)
    cond_txt = "；".join("%s %s %s 至 %s（重叠 %d 天）" % (
        c["person_name"], c["reason_type"], c["start_date"], c["end_date"], int(c.get("overlap_days") or 0)) for c in conds) or "无"
    risk_txt = "；".join("%s %s：%s" % (r.get("date"), r.get("type"), r.get("message")) for r in (pre.get("risks") or [])[:12]) or "无"
    viol_txt = "；".join("%s %s" % (v["person_name"], v["message"]) for v in viols[:8]) or "无"
    lines = [
        "周期：%s ~ %s，状态：%s" % (info["start_date"], info["end_date"], status),
        "已提交的有效事前登记（%d 条）：%s" % (len(conds), cond_txt),
        "规则参数：连续夜班上限 %s，周工时上限 %sh，每组医生冗余线 %s，替班推荐周夜班上限 %s" % (
            cfg_r.get("max_night_streak"), cfg_r.get("weekly_hours_limit"), cfg_r.get("redundancy_line"),
            cfg_r.get("substitute_weekly_night_limit")),
        "医疗组在岗可值班医生：医疗一组 %s；医疗二组 %s" % (
            "、".join(staffing.get("医疗一组") or []) or "无", "、".join(staffing.get("医疗二组") or []) or "无"),
        "结构性人力预检风险（%d 项）：%s" % (len(pre.get("risks") or []), risk_txt),
        "当前排班校验违规（%d 处，前 8 条）：%s" % (len(viols), viol_txt),
        ("已生成排班行 %d 条" % len(rows)) if rows else "该周期尚未生成排班草稿",
    ]
    user_prompt = ("请基于以下双周周期数据，用中文分三点输出（每点 1–3 条短句，总字数不超过 350 字）："
                   "①人力风险 ②协调建议 ③需重点确认事项；不要 markdown 表格。\n" + "\n".join(lines))
    messages = [
        {"role": "system", "content": "你是三甲医院普外科排班与人力资源协调顾问，回答简洁专业、条理清晰，仅基于提供的数据，不虚构；"
                                      "你的输出是建议，需由科主任/护士长人工确认，不能声称已修改排班。"},
        {"role": "user", "content": user_prompt},
    ]
    res = chat(messages, temperature=0.3, max_tokens=700)
    if not res.get("ok"):
        return {"ok": False, "error": res.get("error") or "调用失败", "period_key": period_key}
    return {"ok": True, "content": res.get("content") or "", "model": res.get("model") or cfg.get("model"),
            "elapsed": res.get("elapsed"), "period_key": period_key}
