# -*- coding: utf-8 -*-
"""三甲医院普外科科室人力资源管理系统（演示版）—— Streamlit 单入口。
启动：streamlit run app.py
"""
import base64
import os
from datetime import date, timedelta

import pandas as pd
import streamlit as st

import db
import rules
import scheduler as sch
import leave
import attendance
import performance
import training
import support
import dashboard
import profile
import biweek
import approval
import preplan
import deepseek_ai
import promotion
import twolayer as tl
import smart_schedule as ssm

st.set_page_config(page_title="临床科室人力资源智能管理平台", layout="wide", initial_sidebar_state="expanded")

GLOBAL_CSS = """<style>
:root {
  --bg: #0b0813;
  --bg-deep: #07050d;
  --panel: #15101f;
  --panel-2: #1d1629;
  --panel-3: #110d1a;
  --line: rgba(210,180,255,.14);
  --line-strong: #4a3a63;
  --divider: rgba(210,180,255,.10);
  --text: #f4effa;
  --text-2: #cfc5de;
  --muted: #978ca9;
  --disabled: #5f5675;
  --primary: #ff9a45;
  --primary-bright: #ffc46b;
  --primary-deep: #ff7a2f;
  --primary-ink: #231006;
  --ok: #7fe3c0;
  --ok-strong: #bdf6e6;
  --info: #b8a1ff;
  --info-soft: #ddd0ff;
  --amber: #ffb35c;
  --amber-strong: #ffc98a;
  --coral: #ff7a6b;
  --pink: #ff6b8b;
  --danger-strong: #ffa3b6;
  --grad-primary: linear-gradient(135deg,#ffc96f 0%,#ff9a45 52%,#ff7a2f 100%);
  --grad-warm: linear-gradient(135deg,#ffb35c,#ff7a86);
  --grad-viol: linear-gradient(135deg,#ff9a5a,#ff6b8b);
  --bg-photo: __BG_PHOTO__;
}
.stApp {background-color: var(--bg) !important; background-image: linear-gradient(180deg, rgba(11,8,19,.86) 0%, rgba(11,8,19,.92) 40%, rgba(11,8,19,.96) 100%), radial-gradient(820px 480px at 92% -6%, rgba(210,160,255,.10), transparent 62%), radial-gradient(760px 460px at 4% 0%, rgba(255,154,69,.08), transparent 60%), var(--bg-photo) !important; background-size: cover, auto, auto, cover !important; background-position: center top, center, center, center top !important; background-repeat: no-repeat !important; background-attachment: fixed !important; color: var(--text);}
[data-testid="stHeader"] {background: transparent !important; height: 2.1rem !important; min-height: 2.1rem !important;}
[data-testid="stToolbar"], [data-testid="stAppDeployButton"], [data-testid="stMainMenu"] {display: none !important;}
/* v0.33：侧边栏常驻展开，隐藏折叠按钮，避免误折叠后（工具栏被隐藏）找不到展开入口 */
[data-testid="stSidebarHeader"] button, [data-testid="stSidebarCollapseButton"] {display: none !important;}
/* v0.34：窄屏（手机宽度/缩放窗口）与浏览器已保存折叠状态下仍强制显示侧边栏；窄屏保留桌面最小宽度并允许整页横向滚动 */
[data-testid="stSidebar"] {transform: none !important; width: 256px !important; min-width: 256px !important; visibility: visible !important;}
[data-testid="stSidebar"] > div {width: 256px !important; min-width: 256px !important;}
@media (max-width: 767px) {
  body {overflow-x: auto !important;}
  .stApp:has([data-testid="stSidebar"]) {min-width: 1100px !important;}
  .stApp:has([data-testid="stSidebar"]) [data-testid="stMain"] {left: 256px !important; width: calc(1100px - 256px) !important;}
  .stApp:has([data-testid="stSidebar"]) [data-testid="stHeader"] {width: 1100px !important;}
}
.block-container {padding-top: 0.8rem; padding-bottom: 2.6rem; max-width: 1700px;}
h1 {font-size: 1.72rem !important; color: var(--text) !important; padding-bottom: 0.1rem; letter-spacing: .3px;}
h2 {font-size: 1.32rem !important; color: var(--text) !important;}
h3 {font-size: 1.08rem !important; color: var(--text) !important;}
[data-testid="stMarkdownContainer"] {color: var(--text-2);}
[data-testid="stCaptionContainer"], .stCaption {color: var(--muted) !important;}
[data-testid="stCaptionContainer"] p {color: var(--muted) !important;}
hr {border-color: var(--divider) !important;}
div[data-testid="stDivider"] {border-color: var(--divider) !important;}

/* ---------- 侧边栏 ---------- */
[data-testid="stSidebar"] {background: linear-gradient(180deg, #181222 0%, #0e0a17 100%) !important; border-right: 1px solid var(--line);}
[data-testid="stSidebar"] > div {background: transparent !important;}
[data-testid="stSidebar"] div[role="radiogroup"] {gap: 4px;}
[data-testid="stSidebar"] div[role="radiogroup"] label {background: rgba(29,22,41,.58) !important; border: 1px solid rgba(210,180,255,.12) !important; border-radius: 10px !important; padding: 5px 10px !important; margin: 0 0 3px 0 !important; transition: all .15s ease; cursor: pointer;}
[data-testid="stSidebar"] div[role="radiogroup"] label:hover {border-color: rgba(255,154,69,.5) !important; background: rgba(29,22,41,.95) !important;}
[data-testid="stSidebar"] div[role="radiogroup"] label:has(input:checked) {background: linear-gradient(135deg, rgba(255,154,69,.26), rgba(255,122,47,.08)) !important; border-color: rgba(255,154,69,.85) !important; box-shadow: 0 0 0 1px rgba(255,154,69,.22), 0 0 16px rgba(255,154,69,.18);}
[data-testid="stSidebar"] div[role="radiogroup"] label:has(input:checked) p, [data-testid="stSidebar"] div[role="radiogroup"] label:has(input:checked) span, [data-testid="stSidebar"] div[role="radiogroup"] label:has(input:checked) div {color: var(--primary-bright) !important; font-weight: 700;}
[data-testid="stSidebar"] div[role="radiogroup"] label p {color: var(--text-2) !important; font-size: 0.93rem;}
[data-testid="stSidebar"] .stButton > button {border-radius: 10px !important;}
[data-testid="stSidebar"] [data-testid="stCaptionContainer"], [data-testid="stSidebar"] [data-testid="stCaptionContainer"] p {font-size: 12px !important; white-space: nowrap;}
.st-key-role_radio div[role="radiogroup"] {display: flex !important; flex-wrap: nowrap !important; gap: 3px !important;}
.st-key-role_radio div[role="radiogroup"] label {padding: 3px 5px !important; margin: 0 !important; gap: 2px !important; white-space: nowrap; flex: 1 1 0 !important; min-width: 0 !important; justify-content: center;}
.st-key-role_radio div[role="radiogroup"] label p {font-size: 0.82rem !important; line-height: 1.2 !important;}
.st-key-role_radio div[role="radiogroup"] label div[data-baseweb="radio"] {margin-right: 0 !important;}
.st-key-role_radio div[role="radiogroup"] label > div:first-child {margin-right: 0 !important;}
[data-testid="stSidebar"] div[role="radiogroup"][style*="row"] {flex-wrap: nowrap !important; gap: 3px !important;}
[data-testid="stSidebar"] div[role="radiogroup"][style*="row"] label {padding: 3px 5px !important; margin: 0 !important; gap: 2px !important; white-space: nowrap; flex: 1 1 0 !important; min-width: 0 !important; justify-content: center;}
[data-testid="stSidebar"] div[role="radiogroup"][style*="row"] label p {font-size: 0.82rem !important; line-height: 1.2 !important;}
.login-ident-pill {display:inline-block; font-size:11.5px; color: var(--info-soft); background: rgba(184,161,255,.10); border: 1px solid rgba(184,161,255,.30); border-radius: 999px; padding: 2px 10px; margin: 2px 0 8px 0; white-space:nowrap;}
/* ---------- 顶部工具栏（v0.21：登录后主内容区右上角） ---------- */
.st-key-top_toolbar {margin: 0 0 6px 0 !important;}
.st-key-top_toolbar [data-testid="stHorizontalBlock"] {gap: 6px !important; align-items: center !important; justify-content: flex-end !important; flex-wrap: nowrap !important;}
.st-key-top_toolbar [data-testid="stColumn"] {display: flex; justify-content: flex-end; align-items: center;}
.st-key-top_toolbar .stButton {margin: 0 !important; width: 100%;}
.st-key-top_toolbar .stButton > button {min-height: 36px !important; height: 36px !important; padding: 0.15rem 0.7rem !important; border-radius: 10px !important; font-size: 13px !important; line-height: 1.1 !important; white-space: nowrap !important;}
.st-key-top_toolbar .stButton > button p {font-size: 13px !important; font-weight: 600 !important;}
.st-key-btn_help_top button, .st-key-btn_reset_open button {background: rgba(21,16,31,.78) !important; border: 1px solid rgba(184,161,255,.34) !important; color: var(--text) !important; backdrop-filter: blur(6px);}
.st-key-btn_help_top button p, .st-key-btn_reset_open button p {color: var(--text) !important;}
.st-key-btn_help_top button:hover, .st-key-btn_reset_open button:hover {border-color: var(--info) !important; background: rgba(45,33,66,.82) !important; box-shadow: 0 0 14px rgba(184,161,255,.18) !important;}
.st-key-btn_logout button {background: rgba(255,154,69,.10) !important; border: 1px solid rgba(255,154,69,.62) !important; color: var(--primary-bright) !important; backdrop-filter: blur(6px);}
.st-key-btn_logout button p {color: var(--primary-bright) !important;}
.st-key-btn_logout button:hover {background: rgba(255,154,69,.20) !important; border-color: var(--primary) !important; box-shadow: 0 0 14px rgba(255,154,69,.22) !important;}

/* ---------- 表单控件 ---------- */
.stTextInput label p, .stNumberInput label p, .stSelectbox label p, .stMultiSelect label p, .stDateInput label p, .stTextArea label p, .stRadio label p, .stCheckbox label p {color: var(--text-2) !important;}
div[data-baseweb="input"], div[data-baseweb="base-input"], div[data-baseweb="textarea"] {background-color: #110d1a !important; border-color: rgba(210,180,255,.22) !important; border-radius: 10px !important; color: var(--text) !important;}
div[data-baseweb="input"]:focus-within, div[data-baseweb="base-input"]:focus-within, div[data-baseweb="textarea"]:focus-within {border-color: var(--primary) !important; box-shadow: 0 0 0 2px rgba(255,154,69,.20) !important;}
div[data-baseweb="select"] > div {background-color: #110d1a !important; border-color: rgba(210,180,255,.22) !important; border-radius: 10px !important; color: var(--text) !important;}
div[data-baseweb="select"] > div:focus-within {border-color: var(--primary) !important; box-shadow: 0 0 0 2px rgba(255,154,69,.20) !important;}
div[data-baseweb="select"] span, div[data-baseweb="select"] div {color: var(--text) !important;}
div[data-baseweb="popover"], div[data-baseweb="popover"] ul, div[data-baseweb="menu"] {background-color: #1a1428 !important; color: var(--text) !important; border: 1px solid var(--line) !important;}
div[data-baseweb="popover"] li, div[data-baseweb="popover"] li div {color: var(--text) !important;}
div[data-baseweb="popover"] li:hover {background-color: rgba(255,154,69,.14) !important;}
input, textarea {color: var(--text) !important; caret-color: var(--primary) !important;}
input:disabled {color: var(--text-2) !important; -webkit-text-fill-color: var(--text-2) !important; opacity: 1 !important;}
input::placeholder, textarea::placeholder {color: var(--muted) !important;}
[data-baseweb="tag"] {background-color: rgba(184,161,255,.18) !important;}
[data-testid="stForm"] {background: rgba(21,16,31,.82); border: 1px solid var(--line); border-radius: 14px; padding: 14px 16px;}
[data-testid="stExpander"] {background: rgba(21,16,31,.72); border: 1px solid var(--line) !important; border-radius: 14px !important; overflow: hidden;}
[data-testid="stExpander"] summary {color: var(--text) !important; font-weight: 700;}
[data-testid="stExpander"] summary p {color: var(--text) !important; font-weight: 700;}
[data-testid="stExpander"] summary:hover, [data-testid="stExpander"] summary:hover p {color: var(--primary-bright) !important;}
.stDataFrame, [data-testid="stDataFrame"] {border: 1px solid var(--line) !important; border-radius: 12px !important; overflow: hidden;}

/* ---------- 按钮 ---------- */
.stButton > button, .stDownloadButton > button, .stFormSubmitButton > button {border-radius: 10px !important; font-weight: 600; transition: all .15s ease;}
button[kind="primary"], button[data-testid="stBaseButton-primary"], button[data-testid="stBaseButton-primaryFormSubmit"] {background: var(--grad-primary) !important; color: var(--primary-ink) !important; border: 1px solid rgba(255,201,111,.75) !important; box-shadow: 0 4px 20px rgba(255,138,60,.30) !important; font-weight: 700 !important;}
button[kind="primary"]:hover, button[data-testid="stBaseButton-primary"]:hover, button[data-testid="stBaseButton-primaryFormSubmit"]:hover {filter: brightness(1.06); transform: translateY(-1px); box-shadow: 0 6px 26px rgba(255,138,60,.42) !important;}
button[kind="primary"] p, button[data-testid="stBaseButton-primary"] p, button[data-testid="stBaseButton-primaryFormSubmit"] p {color: var(--primary-ink) !important; font-weight: 700 !important;}
button[kind="secondary"], button[data-testid="stBaseButton-secondary"], button[data-testid="stBaseButton-secondaryFormSubmit"] {background: rgba(29,22,41,.78) !important; color: var(--text) !important; border: 1px solid rgba(184,161,255,.30) !important;}
button[kind="secondary"]:hover, button[data-testid="stBaseButton-secondary"]:hover, button[data-testid="stBaseButton-secondaryFormSubmit"]:hover {border-color: var(--info) !important; background: rgba(45,33,66,.75) !important; box-shadow: 0 0 14px rgba(184,161,255,.16);}
button[kind="secondary"] p, button[data-testid="stBaseButton-secondary"] p, button[data-testid="stBaseButton-secondaryFormSubmit"] p {color: var(--text) !important;}
button:disabled, button[disabled] {opacity: .55 !important; filter: saturate(.55);}
.stDownloadButton button {background: rgba(29,22,41,.78) !important; border: 1px solid rgba(255,154,69,.5) !important;}
.stDownloadButton button p {color: var(--primary-bright) !important;}
.stDownloadButton button:hover {border-color: var(--primary) !important; box-shadow: 0 0 16px rgba(255,154,69,.20);}

/* ---------- 原生提示 ---------- */
[data-testid="stAlert"] {border-radius: 12px !important; border: 1px solid var(--line) !important; background: rgba(21,16,31,.92) !important;}
[data-testid="stAlertContainer"] {background: transparent !important; border: none !important; box-shadow: none !important; color: inherit !important;}
[data-testid="stAlert"] [data-testid="stMarkdownContainer"], [data-testid="stAlert"] [data-testid="stMarkdownContainer"] p {color: inherit !important;}
[data-testid="stAlertContentSuccess"] {color: var(--ok-strong) !important;}
[data-testid="stAlertContentInfo"] {color: var(--info-soft) !important;}
[data-testid="stAlertContentWarning"] {color: var(--amber-strong) !important;}
[data-testid="stAlertContentError"] {color: var(--danger-strong) !important;}
[data-testid="stAlertContentSuccess"] svg {fill: var(--ok-strong) !important; color: var(--ok-strong) !important;}
[data-testid="stAlertContentInfo"] svg {fill: var(--info-soft) !important; color: var(--info-soft) !important;}
[data-testid="stAlertContentWarning"] svg {fill: var(--amber-strong) !important; color: var(--amber-strong) !important;}
[data-testid="stAlertContentError"] svg {fill: var(--danger-strong) !important; color: var(--danger-strong) !important;}
[data-testid="stAlert"]:has([data-testid="stAlertContentSuccess"]) {background: rgba(127,227,192,.08) !important; border-color: rgba(127,227,192,.36) !important; border-left: 4px solid var(--ok) !important;}
[data-testid="stAlert"]:has([data-testid="stAlertContentInfo"]) {background: rgba(184,161,255,.10) !important; border-color: rgba(184,161,255,.38) !important; border-left: 4px solid var(--info) !important;}
[data-testid="stAlert"]:has([data-testid="stAlertContentWarning"]) {background: rgba(255,179,92,.10) !important; border-color: rgba(255,179,92,.44) !important; border-left: 4px solid var(--amber) !important;}
[data-testid="stAlert"]:has([data-testid="stAlertContentError"]) {background: rgba(255,107,139,.11) !important; border-color: rgba(255,107,139,.48) !important; border-left: 4px solid var(--pink) !important;}

/* ---------- 卡片 / 指标 ---------- */
.card {background: rgba(21,16,31,.86); border: 1px solid var(--line); border-radius: 16px; padding: 14px 16px; box-shadow: 0 2px 12px rgba(0,0,0,.32); margin-bottom: 10px; color: var(--text-2);}
.card-danger {border-left: 5px solid var(--pink); background: linear-gradient(90deg, rgba(255,107,139,.15), rgba(21,16,31,.9) 58%); box-shadow: 0 0 16px rgba(255,107,139,.10), 0 2px 12px rgba(0,0,0,.30);}
.card-warn {border-left: 5px solid var(--amber); background: linear-gradient(90deg, rgba(255,179,92,.13), rgba(21,16,31,.9) 58%);}
.card-ok {border-left: 5px solid var(--ok); background: linear-gradient(90deg, rgba(127,227,192,.10), rgba(21,16,31,.9) 58%);}
.card-info {border-left: 5px solid var(--info); background: linear-gradient(90deg, rgba(184,161,255,.12), rgba(21,16,31,.9) 58%);}
.metric-grid {display:flex; gap:12px; flex-wrap:wrap; margin-bottom:10px;}
.metric-card {flex:1 1 210px; background: linear-gradient(160deg, rgba(29,22,41,.92), rgba(17,13,26,.94)); border: 1px solid var(--line); border-radius: 16px; padding: 14px 16px; box-shadow: inset 0 1px 0 rgba(255,201,111,.06), 0 2px 12px rgba(0,0,0,.30); position: relative; overflow: hidden; transition: all .15s ease;}
.metric-card::before {content:""; position:absolute; left:0; top:0; right:0; height:3px; background: var(--grad-primary); opacity:.9;}
.metric-card:hover {border-color: rgba(255,154,69,.45); transform: translateY(-1px);}
.metric-label {color: var(--muted); font-size:0.86rem; margin-bottom:4px;}
.metric-value {color: var(--text); font-size:1.72rem; font-weight:700; line-height:1.2;}
.metric-sub {color: var(--text-2); font-size:0.82rem; margin-top:5px;}
.metric-card.tone-amber {border-color: rgba(255,179,92,.36);}
.metric-card.tone-amber::before {background: var(--grad-warm);}
.metric-card.tone-amber .metric-value {color: #ffd0a0;}
.metric-card.tone-pink {border-color: rgba(255,107,139,.42); box-shadow: 0 0 18px rgba(255,107,139,.10), inset 0 1px 0 rgba(255,154,180,.08);}
.metric-card.tone-pink::before {background: var(--grad-warm);}
.metric-card.tone-pink .metric-value {color: #ffb3c4;}
.metric-card.tone-violet {border-color: rgba(184,161,255,.34);}
.metric-card.tone-violet::before {background: linear-gradient(135deg,#b8a1ff,#ddd0ff);}
.metric-card.tone-violet .metric-value {color: #e3d6ff;}

/* ---------- 徽标 / 提示块 ---------- */
.badge {display:inline-block; padding:2px 9px; border-radius:999px; font-size:0.78rem; font-weight:600; margin-right:4px; white-space:nowrap; border:1px solid transparent;}
.badge-red {background: rgba(255,107,139,.16); color: #ffa3b6; border-color: rgba(255,107,139,.5);}
.badge-yellow {background: rgba(255,179,92,.15); color: #ffc98a; border-color: rgba(255,179,92,.5);}
.badge-green {background: rgba(127,227,192,.13); color: var(--ok-strong); border-color: rgba(127,227,192,.45);}
.badge-blue {background: rgba(184,161,255,.14); color: var(--info-soft); border-color: rgba(184,161,255,.42);}
.badge-grey {background: rgba(151,140,169,.16); color: var(--text-2); border-color: rgba(151,140,169,.38);}
.viol-card {border-radius:12px; padding:10px 12px; margin-bottom:8px; font-size:14px; line-height:1.55;}
.viol-unforced {background: rgba(255,107,139,.12); border:1px solid rgba(255,107,139,.45); border-left:5px solid var(--pink); color:#ffc0cd; box-shadow: 0 0 14px rgba(255,107,139,.08);}
.viol-forced {background: rgba(255,179,92,.11); border:1px solid rgba(255,179,92,.42); border-left:5px solid var(--amber); color:#ffd6a6;}
.warn-box {background: rgba(255,179,92,.10); border:1px solid rgba(255,179,92,.42); border-left:5px solid var(--amber); color:#ffd2a0; border-radius:12px; padding:10px 14px; margin:8px 0; font-size:14px; line-height:1.7;}
.ok-box {background: rgba(127,227,192,.08); border:1px solid rgba(127,227,192,.36); border-left:5px solid var(--ok); color:#c9f7e7; border-radius:12px; padding:10px 14px; margin:8px 0; font-size:14px; line-height:1.7;}
.err-box {background: rgba(255,107,139,.11); border:1px solid rgba(255,107,139,.48); border-left:5px solid var(--pink); color:#ffb4c3; border-radius:12px; padding:10px 14px; margin:8px 0; font-size:14px; line-height:1.7; box-shadow: 0 0 16px rgba(255,107,139,.08);}
.info-box {background: rgba(184,161,255,.09); border:1px solid rgba(184,161,255,.34); border-left:5px solid var(--info); color:#dcd0ff; border-radius:12px; padding:10px 14px; margin:8px 0; font-size:14px; line-height:1.7;}
.progress {background: rgba(210,180,255,.12); border-radius:999px; height:12px; overflow:hidden; margin-top:4px;}
.progress > div {background: var(--grad-primary); height:12px; border-radius:999px;}
.progress-red > div {background: var(--grad-warm);}
.progress-green > div {background: linear-gradient(135deg,#bdf6e6,#7fe3c0);}
.alert-big {background: linear-gradient(135deg, rgba(255,107,139,.16), rgba(255,138,107,.08) 60%, rgba(21,16,31,.92)); border:1px solid rgba(255,138,107,.65); border-radius:14px; padding:16px 18px; margin:10px 0; color:#ffc9d2; box-shadow: 0 0 22px rgba(255,107,139,.16), inset 0 1px 0 rgba(255,180,190,.10);}
.alert-big .t {font-size:19px; font-weight:800; margin-bottom:4px; color:#ffd9a8;}
.alert-big .s {font-size:14px; line-height:1.7; color:#ffd0d8;}
.small-note {font-size:12.5px; color: var(--muted); line-height:1.7;}
.legend {display:flex; flex-wrap:wrap; gap:12px; font-size:12px; color: var(--text-2); margin:6px 0 10px 0;}
.legend span.box {display:inline-block; width:12px; height:12px; border-radius:3px; vertical-align:middle; margin-right:4px; border:1px solid rgba(210,180,255,.35);}

/* ---------- 排班表 ---------- */
.sched-wrap {overflow-x:auto; border:1px solid var(--line); border-radius:12px; background:#0f0b18; box-shadow: 0 2px 12px rgba(0,0,0,.30);}
table.sched {border-collapse:separate; border-spacing:0; width:max-content; font-size:12px; color: var(--text); background:#0f0b18;}
table.sched th, table.sched td {border-right:1px solid rgba(210,180,255,.08); border-bottom:1px solid rgba(210,180,255,.08); padding:3px 4px; text-align:center; white-space:nowrap; vertical-align:middle;}
table.sched th {background:#1b1429; color: var(--text-2); font-weight:600; position:sticky; top:0; z-index:2;}
table.sched th.namecol, table.sched td.namecol {position:sticky; left:0; background:#1b1429; color: var(--text); z-index:3; text-align:left; min-width:170px; padding-left:8px;}
table.sched tr:hover td.cell {filter: brightness(1.12);}
table.sched td.cell {min-width:36px; font-weight:600;}
.cell-rest {color: var(--muted); background:#0b0813;}
.cell-work {color: var(--text); background:#0f0b18;}
.cell-A {background:#2a2140; color:#d6c6ff;}
.cell-P {background:#3a2a18; color:#ffc078;}
.cell-night {background: linear-gradient(135deg,#ffc46b,#ff8a3d); color:#231006;}
.cell-night2 {background:#8f2f55; color:#ffd0de;}
.cell-surgery {background:#3a2716; color:#ffc98a;}
.cell-clinic {background:#2e2547; color:#d9c6ff;}
.cell-teaching {background:#1f3340; color:#8fdcff; box-shadow: inset 0 0 0 1px rgba(143,220,255,.28);}
.cell-wardday {background:#1d3a34; color:#8fe3c8; box-shadow: inset 0 0 0 1px rgba(143,227,200,.25);}
.cell-wardnight {background: linear-gradient(135deg,#ffc46b,#ff8a3d); color:#231006;}
.cell-ernight {background:#8f2f55; color:#ffd0de;}
.cell-firstline {background:#1d3a34; color:#8fe3c8; box-shadow: inset 0 0 0 1px rgba(143,227,200,.25); font-weight:700;}
.cell-secondline {background:#3a2a18; color:#ffc078; box-shadow: inset 0 0 0 1px rgba(255,192,120,.25); font-weight:700;}
.cell-conflict {background: linear-gradient(135deg,#ffb35c,#ff6b8b); color:#230d16;}
.cell-grey {background:#0b0813; color: var(--muted);}
.cell-viol {background: rgba(255,107,139,.22) !important; color:#ffb3c4 !important; box-shadow: inset 0 0 0 2px #ff6b8b !important;}
.cell-forced {background: rgba(255,179,92,.18) !important; color:#ffd08f !important; box-shadow: inset 0 0 0 2px #ffb35c !important;}
.cell-gap {outline: 2px dashed #ffb35c; outline-offset: -3px;}
.forced-tag {display:block; font-size:9px; color:#ffd08f; font-weight:700; line-height:1.1;}
.viol-tag {display:block; font-size:9px; color:#ff9db4; font-weight:700; line-height:1.1;}
.gap-tag {display:block; font-size:9px; color:#ffc078; font-weight:700; line-height:1.1;}
.cell-tent {outline: 2px dashed var(--amber); outline-offset: -3px;}
.tent-tag {display:block; font-size:9px; color: var(--amber-strong); font-weight:700; line-height:1.1;}
.group-tag {display:block; font-size:9px; color: var(--primary-bright); font-weight:600; line-height:1.1;}

/* ---------- 热力图 ---------- */
.heat-wrap {overflow-x:auto; border:1px solid var(--line); border-radius:12px; padding:6px; background:#0f0b18; box-shadow: 0 2px 12px rgba(0,0,0,.30);}
table.heat {border-collapse:collapse; font-size:11px; color: var(--text-2);}
table.heat th, table.heat td {border:1px solid rgba(210,180,255,.08); padding:2px 3px; text-align:center; min-width:21px;}
table.heat th {background:#1b1429; color: var(--text-2);}
table.heat th.namecol, table.heat td.namecol {position:sticky; left:0; background:#1b1429; color: var(--text); text-align:left; min-width:118px; z-index:2; padding-left:6px;}
.heat-night {background: linear-gradient(135deg,#ffc46b,#ff8a7a); color:#231006; font-weight:700;}
.heat-second {background:#c2477a; color:#fff0f5; font-weight:700;}
.heat-day {background:#0f0b18; color:#3a3150;}
.heat-rest {background:#0a0712; color:#221b33;}

/* ---------- 简单表格 ---------- */
table.simple {width:100%; border-collapse:collapse; font-size:13.5px; background: rgba(15,11,24,.92); border:1px solid var(--line); border-radius:12px; color: var(--text-2);}
table.simple th, table.simple td {border-bottom:1px solid rgba(210,180,255,.10); padding:6px 8px; text-align:left; vertical-align:top;}
table.simple th {background:#1b1429; color: var(--text-2); font-weight:600;}
table.simple tr.row-danger td {background: rgba(255,107,139,.12); color:#ffb3c4; font-weight:700;}

/* ---------- 品牌 / 登录页 ---------- */
.brand-block {display:flex; align-items:center; gap:10px; margin-bottom:4px;}
.brand-block .logo {width:38px; height:38px; border-radius:10px; display:flex; align-items:center; justify-content:center; font-weight:800; font-size:17px; color: var(--primary-ink); background: var(--grad-primary); box-shadow: 0 0 20px rgba(255,138,60,.35); flex: 0 0 38px;}
.brand-name {font-size:13.5px; font-weight:800; color: var(--text); line-height:1.25; white-space:nowrap;}
.brand-sub {font-size:9px; letter-spacing:0.9px; color: var(--muted); margin-top:2px; white-space:nowrap;}
.brand-tag {font-size:11.5px; color: var(--muted); margin: 0 0 8px 0;}
.login-hero .brand-block {gap:12px;}
.login-hero .brand-block .logo {width:42px; height:42px; font-size:19px; flex: 0 0 42px; border-radius:12px;}
.login-hero .brand-name {font-size:15px;}
.login-hero .brand-sub {font-size:10px; letter-spacing:1.5px; text-shadow: 0 1px 8px rgba(7,5,13,.55);}
.login-hero {padding: 6px 10px 6px 2px;}
.login-kicker {display:inline-flex; align-items:center; gap:10px; font-size:13px; letter-spacing:2px; color: var(--primary-bright); font-weight:700;}
.login-title {font-size: 56px; font-weight: 800; line-height: 1.15; color: #ffffff; margin: 34px 0 16px 0; letter-spacing: .5px; text-shadow: 0 2px 24px rgba(0,0,0,.45);}
.login-title .accent {background: var(--grad-primary); -webkit-background-clip: text; background-clip: text; color: transparent; text-shadow: none;}
.login-desc {font-size: 15px; line-height: 1.9; color: var(--text-2); max-width: 580px; text-shadow: 0 1px 10px rgba(7,5,13,.65), 0 1px 2px rgba(7,5,13,.55);}
.chip-row {display:flex; flex-wrap:wrap; gap:10px; margin-top:24px;}
.chip {display:inline-flex; align-items:center; gap:8px; padding:8px 14px; border-radius:999px; background: rgba(21,16,31,.78); border:1px solid rgba(210,180,255,.22); color: var(--text-2); font-size:13px; box-shadow: inset 0 1px 0 rgba(255,201,111,.06);}
.chip-dot {width:8px; height:8px; border-radius:50%; background: var(--grad-primary); box-shadow: 0 0 10px rgba(255,154,69,.65); display:inline-block;}
.login-card-head {display:flex; align-items:center; gap:14px; margin-bottom:6px;}
.login-lock {width:52px; height:52px; border-radius:14px; display:flex; align-items:center; justify-content:center; background: rgba(255,154,69,.10); border:1px solid rgba(255,154,69,.42); box-shadow: inset 0 1px 0 rgba(255,201,111,.14), 0 0 18px rgba(255,154,69,.12); flex: 0 0 52px;}
.login-lock svg {width:26px; height:26px; stroke: var(--primary-bright); fill: none; color: var(--primary-bright);}
.login-card-kicker {font-size:11px; letter-spacing:2.4px; color: var(--primary-bright); font-weight:700; margin-bottom:2px;}
.login-card-title {font-size: 29px; font-weight: 800; color: #ffffff; margin: 0; line-height: 1.2; letter-spacing: .5px;}
.login-card-desc {font-size: 13.5px; color: var(--text-2); margin: 8px 0 12px 0; line-height: 1.75;}
.pw-hint {display:flex; align-items:center; justify-content:center; gap:8px; font-size:13.5px; color: var(--text-2); margin-top: 12px;}
.pw-hint b {color: var(--primary-bright); font-weight:800; letter-spacing:.4px;}
.pw-hint svg {width:15px; height:15px; stroke: var(--muted); fill: none; color: var(--muted);}
.login-divider {height:1px; background: linear-gradient(90deg, transparent, rgba(210,180,255,.22), transparent); margin: 16px 0 10px 0;}
.login-disclaimer {font-size:11.5px; color: var(--muted); line-height:1.7; text-align:center;}
.login-card-foot {font-size: 12px; color: var(--muted); margin-top: 10px; line-height: 1.7;}
.st-key-login_card {background: linear-gradient(160deg, rgba(24,18,36,.94), rgba(13,10,22,.94)) !important; border: 1px solid rgba(210,180,255,.24) !important; border-radius: 22px !important; padding: 28px 30px 22px 30px !important; box-shadow: 0 26px 64px rgba(0,0,0,.55), inset 0 1px 0 rgba(255,201,111,.08) !important;}
.st-key-login_card label p {color: var(--text) !important; font-weight: 700 !important;}
.st-key-login_card .stButton > button {padding: 0.78rem 1rem !important; font-size: 16px !important;}
.st-key-login_card .stButton {margin-bottom: 2px;}
.st-key-login_card [data-testid="stCaptionContainer"] {font-size: 12px;}
.stApp:has(.st-key-login_page) {background-color: var(--bg) !important; background-image: linear-gradient(100deg, rgba(11,8,19,.54) 0%, rgba(11,8,19,.64) 36%, rgba(11,8,19,.86) 64%, rgba(11,8,19,.95) 100%), radial-gradient(720px 500px at 88% 6%, rgba(210,160,255,.10), transparent 62%), radial-gradient(600px 440px at 6% 94%, rgba(255,154,69,.08), transparent 62%), var(--bg-photo) !important; background-size: cover !important; background-position: center 35% !important; background-repeat: no-repeat !important; background-attachment: fixed !important;}
.stApp:has(.st-key-login_page) .block-container {padding-top: 1.0rem !important; padding-bottom: 0.6rem !important;}
.st-key-login_page [data-testid="stHorizontalBlock"] {min-height: calc(100vh - 140px); align-items: center !important;}
.st-key-login_page [data-testid="stColumn"] {display: flex; flex-direction: column; justify-content: center;}

/* ---------- 智能排班步骤流程链（v0.21） ---------- */
.flow-chain {display:flex; flex-wrap:wrap; align-items:stretch; gap:6px; margin: 2px 0 10px 0; padding: 10px 12px; background: rgba(16,31,41,.85); border: 1px solid rgba(184,161,255,.22); border-radius: 14px;}
.flow-head {display:flex; align-items:center; padding: 0 6px 0 2px; color: var(--primary-bright); font-size:12.5px; font-weight:700; letter-spacing:.4px; white-space:nowrap;}
.flow-step {flex:1 1 118px; min-width: 118px; display:flex; align-items:flex-start; gap:7px; padding: 7px 9px; background: rgba(21,16,31,.78); border: 1px solid rgba(210,180,255,.16); border-radius: 12px;}
.flow-num {flex:0 0 auto; width:22px; height:22px; border-radius:999px; background: var(--grad-primary); color: var(--primary-ink); font-size:12px; font-weight:800; display:flex; align-items:center; justify-content:center; box-shadow: 0 2px 10px rgba(255,138,60,.28); margin-top:1px;}
.flow-title {color: var(--text); font-size:13.5px; font-weight:700; line-height:1.3;}
.flow-desc {color: var(--muted); font-size:11.5px; line-height:1.45; margin-top:2px;}
.flow-arrow {flex:0 0 auto; display:flex; align-items:center; color: var(--primary); font-size:15px; font-weight:700; opacity:.85;}
@media (max-width: 1280px) {.flow-chain {gap:5px; padding:8px 9px;} .flow-step {flex:1 1 110px; min-width:110px; padding:6px 7px; gap:6px;} .flow-head {font-size:11.5px; padding-right:2px;} .flow-title {font-size:12.5px;} .flow-desc {font-size:11px;} .flow-num {width:20px; height:20px; font-size:11px;} .flow-arrow {font-size:13px;}}
@media (max-width: 980px) {.flow-arrow {display:none;} .flow-step {flex:1 1 180px;}}

/* ---------- 使用说明弹窗（v0.21） ---------- */
.help-lead {color: var(--text-2); font-size: 13.5px; line-height: 1.7; margin: 0 0 10px 0;}
.help-card {background: rgba(21,16,31,.86); border: 1px solid rgba(210,180,255,.16); border-left: 4px solid var(--info); border-radius: 12px; padding: 11px 14px; margin-bottom: 9px;}
.help-card-ai {border-left-color: var(--primary);}
.help-h {color: var(--primary-bright); font-size: 14px; font-weight: 700; margin-bottom: 5px; letter-spacing: .3px;}
.help-sub {color: var(--text-2); font-size: 12.5px; margin-bottom: 4px;}
.help-code {display:inline-block; padding: 1px 7px; border-radius: 6px; background: rgba(255,154,69,.14); border: 1px solid rgba(255,154,69,.42); color: var(--primary-bright); font-weight: 700; font-family: ui-monospace, Menlo, Consolas, monospace;}
.help-list {margin: 0; padding-left: 18px; color: var(--text-2); font-size: 12.8px; line-height: 1.75;}
.help-list li {margin-bottom: 3px;}
.help-list b {color: var(--text);}

/* ---------- 派遣支援 / 晋升管理（v0.24） ---------- */
.rule-list {margin: 6px 0 4px 18px; padding: 0; font-size: 13px; color: var(--text-2); line-height: 1.85;}
.rule-list li {margin-bottom: 2px;}
.precheck-row {background: rgba(21,16,31,.78); border: 1px solid rgba(210,180,255,.14); border-radius: 12px; padding: 9px 12px; margin-bottom: 7px; color: var(--text-2); font-size: 13px; line-height: 1.7;}
.precheck-row .pr-head {font-size: 13.5px; color: var(--text); font-weight: 700;}
.precheck-row .pr-sug {color: #ffd2a0; font-size: 12.5px; margin-top: 3px;}
.supp-card {background: rgba(21,16,31,.86); border: 1px solid var(--line); border-left: 5px solid var(--info); border-radius: 14px; padding: 12px 15px; margin-bottom: 9px; color: var(--text-2); font-size: 13.5px; line-height: 1.8;}
.supp-card .supp-title {color: var(--text); font-weight: 700; font-size: 15px;}
.progress-track {background: rgba(210,180,255,.12); border-radius:999px; height:10px; overflow:hidden; margin:4px 0 6px 0;}
.progress-fill {background: var(--grad-primary); height:10px; border-radius:999px;}
.progress-fill.ok {background: linear-gradient(135deg,#bdf6e6,#7fe3c0);}

/* ---------- 排班前人员情况：可点击指标卡与明细面板（v0.32，原生按钮覆盖整卡，保持登录会话） ---------- */
.metric-link {display:block; text-decoration:none !important; color:inherit !important; cursor:pointer; transition:transform .15s, border-color .15s, box-shadow .15s;}
.metric-link:hover {transform:translateY(-2px); border-color:rgba(255,154,69,.65) !important; box-shadow:0 6px 22px rgba(255,138,60,.18), inset 0 1px 0 rgba(255,201,111,.08);}
.metric-link.active {border-color:var(--primary) !important; box-shadow:0 0 0 1px rgba(255,154,69,.45), 0 0 22px rgba(255,154,69,.28), inset 0 1px 0 rgba(255,201,111,.10);}
.metric-link .metric-hint {font-size:11.5px; color:#ffb37a; margin-top:6px; font-weight:600;}
.metric-link.active .metric-hint {color:var(--primary-bright);}
.st-key-pp_cards_grid .metric-card, .st-key-dash_cards_grid .metric-card {height:172px !important; min-height:172px !important; max-height:172px !important; display:flex !important; flex-direction:column !important; box-sizing:border-box !important; overflow:hidden !important;}
.st-key-pp_cards_grid .metric-card .metric-sub, .st-key-dash_cards_grid .metric-card .metric-sub {line-height:1.45; max-height:2.9em; overflow:hidden;}
.st-key-pp_cards_grid .metric-card .metric-hint, .st-key-dash_cards_grid .metric-card .metric-hint {margin-top:auto; padding-top:6px; line-height:1.2; white-space:nowrap;}
.st-key-pp_cards_grid [data-testid="stHorizontalBlock"] {gap:14px !important; align-items:stretch !important;}
.st-key-pp_cards_grid [data-testid="column"] {padding:0 2px !important;}
.st-key-pp_cards_grid .metric-card {height:100%;}
.st-key-pp_card_wrap_valid, .st-key-pp_card_wrap_persons, .st-key-pp_card_wrap_days, .st-key-pp_card_wrap_risks {position:relative; height:100%;}
.st-key-pp_card_valid, .st-key-pp_card_persons, .st-key-pp_card_days, .st-key-pp_card_risks {position:absolute !important; inset:0 !important; z-index:8; margin:0 !important;}
.st-key-pp_card_valid button, .st-key-pp_card_persons button, .st-key-pp_card_days button, .st-key-pp_card_risks button {width:100% !important; height:100% !important; opacity:0 !important; cursor:pointer !important; border:none !important; min-height:0 !important;}
.st-key-pp_card_wrap_valid:has(.st-key-pp_card_valid button:hover) .metric-card,
.st-key-pp_card_wrap_persons:has(.st-key-pp_card_persons button:hover) .metric-card,
.st-key-pp_card_wrap_days:has(.st-key-pp_card_days button:hover) .metric-card,
.st-key-pp_card_wrap_risks:has(.st-key-pp_card_risks button:hover) .metric-card,
.st-key-pp_card_wrap_valid:focus-within .metric-card,
.st-key-pp_card_wrap_persons:focus-within .metric-card,
.st-key-pp_card_wrap_days:focus-within .metric-card,
.st-key-pp_card_wrap_risks:focus-within .metric-card {transform:translateY(-2px); border-color:rgba(255,154,69,.65) !important; box-shadow:0 6px 22px rgba(255,138,60,.18) !important;}
/* ---------- 科室看板指标卡可点击明细（v0.47，原生按钮覆盖整卡，保持登录会话） ---------- */
.st-key-dash_cards_grid [data-testid="stHorizontalBlock"] {gap:14px !important; align-items:stretch !important;}
.st-key-dash_cards_grid [data-testid="column"] {padding:0 2px !important;}
.st-key-dash_cards_grid .metric-card {height:100%;}
.st-key-dash_card_wrap_total, .st-key-dash_card_wrap_today, .st-key-dash_card_wrap_gaps, .st-key-dash_card_wrap_surgery {position:relative; height:100%;}
.st-key-dash_card_total, .st-key-dash_card_today, .st-key-dash_card_gaps, .st-key-dash_card_surgery {position:absolute !important; inset:0 !important; z-index:8; margin:0 !important;}
.st-key-dash_card_total button, .st-key-dash_card_today button, .st-key-dash_card_gaps button, .st-key-dash_card_surgery button {width:100% !important; height:100% !important; opacity:0 !important; cursor:pointer !important; border:none !important; min-height:0 !important;}
.st-key-dash_card_wrap_total:has(.st-key-dash_card_total button:hover) .metric-card,
.st-key-dash_card_wrap_today:has(.st-key-dash_card_today button:hover) .metric-card,
.st-key-dash_card_wrap_gaps:has(.st-key-dash_card_gaps button:hover) .metric-card,
.st-key-dash_card_wrap_surgery:has(.st-key-dash_card_surgery button:hover) .metric-card,
.st-key-dash_card_wrap_total:focus-within .metric-card,
.st-key-dash_card_wrap_today:focus-within .metric-card,
.st-key-dash_card_wrap_gaps:focus-within .metric-card,
.st-key-dash_card_wrap_surgery:focus-within .metric-card {transform:translateY(-2px); border-color:rgba(255,154,69,.65) !important; box-shadow:0 6px 22px rgba(255,138,60,.18) !important;}

/* ---------- v0.49 智能排班全彩色网格（HTML/CSS，不使用 st.dataframe） ---------- */
.ss-grid-wrap {overflow-x:auto; border:1px solid var(--line); border-radius:12px; background:#0f0b18; padding:4px; box-shadow:0 2px 12px rgba(0,0,0,.30);}
table.ss-grid {border-collapse:separate; border-spacing:0; width:max-content; min-width:100%; font-size:12px; color:var(--text); background:#0f0b18;}
table.ss-grid th {position:sticky; top:0; z-index:2; background:#1b1429; color:var(--text-2); font-weight:600; padding:4px 3px; border:1px solid rgba(210,180,255,.08); min-width:50px; text-align:center; font-size:11px;}
table.ss-grid th.ss-namecol {position:sticky; left:0; z-index:3; min-width:112px; max-width:124px; text-align:left; padding:4px 7px; background:#1b1429; color:var(--text); border:1px solid rgba(210,180,255,.08);}
table.ss-grid td.ss-namecol {position:sticky; left:0; z-index:2; background:#1b1429; color:var(--text); font-weight:700; padding:4px 7px; border:1px solid rgba(210,180,255,.08); min-width:112px; max-width:124px; font-size:11.5px; white-space:nowrap;}
table.ss-grid td {border:1px solid rgba(210,180,255,.08); padding:2px; height:48px; width:50px; min-width:50px; max-width:50px; text-align:center; vertical-align:middle; position:relative; overflow:visible; background:#0f0b18;}
table.ss-grid tr:hover td {filter:brightness(1.12);}
.ss-cellbox {position:relative; width:100%; height:44px; display:flex; flex-direction:column; overflow:hidden; border-radius:4px;}
.ss-band {flex:1 1 0; display:flex; align-items:center; justify-content:center; font-weight:700; font-size:11px; line-height:1.05; white-space:nowrap; overflow:hidden; border-radius:3px;}
.ss-band.ss-half {min-height:21px;}
.ss-band.ss-nightband {flex:0 0 18px; min-height:18px; font-size:10px;}
.ss-c-default {background:#0f0b18; color:var(--text);}
.ss-c-rest {background:#0b0813; color:var(--muted);}
.ss-c-clinic {background:#2e2547; color:#d9c6ff;}
.ss-c-first {background:#1d3a34; color:#8fe3c8; box-shadow:inset 0 0 0 1px rgba(143,227,200,.25);}
.ss-c-night {background:linear-gradient(135deg,#ffc46b,#ff8a3d); color:#231006;}
.ss-c-emerg {background:#8f2f55; color:#ffd0de;}
.ss-c-teach {background:#1f3340; color:#8fdcff; box-shadow:inset 0 0 0 1px rgba(143,220,255,.28);}
.ss-c-morning {background:#2a2140; color:#d6c6ff;}
.ss-c-evening {background:#3a2a18; color:#ffc078;}
.ss-c-bignight {background:linear-gradient(135deg,#ffc46b,#ff8a3d); color:#231006;}
.ss-c-treatment {background:#1f3a34; color:#a9efdc; box-shadow:inset 0 0 0 1px rgba(143,227,200,.25);}
.ss-c-follows, .ss-c-followc, .ss-c-assistt {background:#3a2716; color:#ffc98a;}
.ss-c-leave {background:#3a3320; color:#ffe08a;}
.ss-c-outing {background:#1f3340; color:#8fdcff;}
.ss-c-support {background:#3a2f16; color:#ffd98a;}
.ss-c-second {background:#3a2a18; color:#ffc078; font-weight:700; font-size:11px;}
.ss-c-secondname {background:#3a2a18; color:#ffc078; font-weight:700; font-size:11.5px; height:40px; display:flex; align-items:center; justify-content:center; border-radius:3px;}
.ss-c-backup {background:#26332d; color:#d7f0e3; font-weight:700; font-size:11px;}
.ss-c-backupname {background:#26332d; color:#d7f0e3; font-weight:700; font-size:11px; height:40px; display:flex; align-items:center; justify-content:center; padding:0 2px; text-align:center; border-radius:3px;}
.ss-nurse-backup-row td {background:#1c2822 !important;}
.ss-pink-row td {background:#241a12 !important;}
.ssc-total-seg {box-shadow: inset 0 0 0 2px #8fe3c8;}
.ss-cellbox.ssc-sel::before {content:""; position:absolute; inset:0; border:3px solid #ffd166; z-index:5; pointer-events:none; border-radius:3px;}
.ss-cellbox.ssc-viol::after {content:""; position:absolute; inset:0; border:3px solid #ff6b8b; z-index:6; pointer-events:none; border-radius:3px;}
.ss-cellbox.ssc-forced::after {border:3px dashed #ffb347;}
.ssc-viol {outline:2px solid #ff6b8b !important; outline-offset:-3px; box-shadow: inset 0 0 0 2px rgba(255,107,139,.85), 0 0 10px rgba(255,107,139,.35) !important; z-index:2;}
.ssc-forced {outline:2px dashed #ffb347 !important; outline-offset:-3px; box-shadow: inset 0 0 0 2px rgba(255,179,71,.75) !important; z-index:2;}
.ssc-sel {outline:3px solid #ffd166; outline-offset:-3px; z-index:4;}
.ss-cell-hover {position:absolute; inset:0; display:flex; flex-direction:column; cursor:default;}
.ss-cell-hover:hover::after {content:attr(data-tip); position:absolute; left:0; top:46px; min-width:190px; max-width:300px; background:#0f0b18; color:#f4effa; border:1px solid #5a4a78; border-radius:8px; padding:7px 9px; font-size:11.5px; line-height:1.5; white-space:pre-line; text-align:left; z-index:99; box-shadow:0 8px 24px rgba(0,0,0,.55); pointer-events:none;}
.ss-legend-title {font-size:13px; color:var(--text-2); margin:6px 0 4px 0;}
table.ss-support-strip {border-collapse:collapse; width:max-content; min-width:100%; font-size:11px; margin-bottom:8px;}
table.ss-support-strip td {background:#3a2f16; color:#ffd98a; font-weight:700; border:1px solid rgba(255,217,138,.25); padding:4px 2px; text-align:center; min-width:50px; height:30px;}
table.ss-support-strip td.ss-namecol {min-width:112px; max-width:124px; text-align:left; padding:4px 7px; background:#2b2312;}
.ss-unavail-grey {background:#2b2635; color:#a8a2b4; border-left:3px solid #777; border-radius:8px; padding:8px 12px; font-size:13px; line-height:1.8; margin:6px 0 8px 0;}
.ss-step-head {display:flex; align-items:center; gap:8px; margin:6px 0 4px 0;}
.ss-step-dot {display:inline-flex; width:26px; height:26px; border-radius:50%; align-items:center; justify-content:center; background:var(--grad-primary); color:#241006; font-weight:800; font-size:13px;}
[class*="st-key-ss_leg_"] button {font-size:11.5px !important; padding:2px 4px !important; min-height:30px !important;}
.ss-setting-box {background:rgba(21,16,31,.72); border:1px solid var(--line); border-radius:10px; padding:8px 12px; margin:4px 0 8px 0;}
</style>"""


def _bg_photo_css():
    """读取离线院区背景图并转为 base64 data URI；文件缺失时优雅降级为 none（纯色背景），不崩溃。"""
    try:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "hospital_bg.jpg")
        with open(path, "rb") as f:
            b64 = base64.b64encode(f.read()).decode("ascii")
        return 'url("data:image/jpeg;base64,%s")' % b64
    except Exception:
        return "none"


GLOBAL_CSS = GLOBAL_CSS.replace("__BG_PHOTO__", _bg_photo_css())

html = lambda s: st.markdown(s, unsafe_allow_html=True)  # noqa: E731

WD_CN = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]


def esc(s):
    return (str(s) if s is not None else "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def badge(text, kind="grey"):
    return '<span class="badge badge-%s">%s</span>' % (kind, esc(text))


def metric_card(label, value, sub="", tone=""):
    tone_cls = (" tone-%s" % tone) if tone else ""
    return '<div class="metric-card%s"><div class="metric-label">%s</div><div class="metric-value">%s</div><div class="metric-sub">%s</div></div>' % (
        tone_cls, esc(label), value, esc(sub))


def metric_card_link(label, value, sub, card_key, active_key="", tone=""):
    """可点击指标卡（非链接，无 href）：保留 metric-card 外观；由同容器内透明原生按钮覆盖整卡触发 rerun，
    不跳转 URL、不丢登录会话。active 当 card_key == 当前展开的 ss['pp_card_active']。"""
    tone_cls = (" tone-%s" % tone) if tone else ""
    act = " active" if card_key == active_key else ""
    hint = "已展开 · 点击收起" if act else "点击查看明细 ›"
    return ('<div class="metric-card metric-link%s%s" title="点击查看%s明细">'
            '<div class="metric-label">%s</div><div class="metric-value">%s</div><div class="metric-sub">%s</div>'
            '<div class="metric-hint">%s</div></div>') % (
        tone_cls, act, esc(label), esc(label), value, esc(sub), hint)


def set_flash(kind, msg):
    st.session_state["flash"] = (kind, msg)


def _df_to_csv_bytes(df):
    try:
        return df.to_csv(index=False).encode("utf-8-sig")
    except Exception:
        return b""


def export_button(df, filename, key, label="导出明细 CSV（Excel 可打开）"):
    """统一明细台账导出按钮：DataFrame -> UTF-8-SIG CSV；空表不渲染。"""
    try:
        if df is None or len(df) == 0:
            return
    except Exception:
        pass
    try:
        st.download_button(label, data=_df_to_csv_bytes(df), file_name=filename,
                           mime="text/csv", key=key)
    except Exception:
        pass


def clear_widget_state(*keys):
    """登记需要在下一轮运行最顶部（任何控件实例化之前）清理的控件 key，避免在控件实例化后修改其状态。"""
    pending = st.session_state.get("_pending_clear_keys", [])
    for k in keys:
        if k not in pending:
            pending.append(k)
    st.session_state["_pending_clear_keys"] = pending


def set_widget_state(key, value):
    """登记需要在下一轮运行最顶部（任何控件实例化之前）设置的控件 key 值，避免在控件实例化后修改其状态导致异常。"""
    pending = st.session_state.get("_pending_set_widgets", {})
    pending[key] = value
    st.session_state["_pending_set_widgets"] = pending


def show_flash():
    f = st.session_state.pop("flash", None)
    if not f:
        return
    kind, msg = f
    if kind == "success":
        st.success(msg)
    elif kind == "error":
        st.error(msg)
    elif kind == "warning":
        st.warning(msg)
    else:
        st.info(msg)


def goto(page):
    set_widget_state("nav_radio", page)
    st.rerun()


ss = st.session_state
BOARD_ORDER = ["科室管理", "医生组", "护理组"]
BOARD_PLACEHOLDER = "请选择功能板块"
PERSON_PLACEHOLDER = "请选择账号"
DEMO_PASSWORD = "demo123"
PAGES_ALL = ["科室看板", "审核中心", "人员档案", "排班前人员情况", "智能排班", "请休假", "考勤",
             "绩效分配", "培训带教", "派遣支援", "晋升管理", "操作留痕"]
APPROVER_NAMES = {"科主任": "陈志远", "护士长": "吴雅芳"}
LOCK_SVG = ('<svg viewBox="0 0 24 24" fill="none" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
            '<rect x="4" y="10.5" width="16" height="10" rx="2.5"></rect>'
            '<path d="M8 10.5V7.5a4 4 0 0 1 8 0v3"></path>'
            '<circle cx="12" cy="15.5" r="1.4" fill="currentColor" stroke="none"></circle></svg>')


def board_of(p):
    if int(p.get("is_approver") or 0) == 1:
        return "科室管理"
    # v0.55 医生排到医生里面、护士排到护士里面：按岗位类别进入对应登录板块
    return {"医生": "医生组", "护士": "护理组", "医助": "医生组"}.get(p.get("category"), "医生组")


def account_label(p):
    if p.get("name") == "陈志远":
        return "科主任医师"
    if p.get("name") == "吴雅芳":
        return "护士长"
    return p.get("title") or ""


def account_display(p):
    return "%s · %s（%s）" % (p.get("account") or "", p.get("name") or "", account_label(p))


if "logged_in" not in ss:
    ss["logged_in"] = False
if "nav_radio" not in ss:
    ss["nav_radio"] = "科室看板"
if "login_board" not in ss:
    ss["login_board"] = BOARD_PLACEHOLDER
if "login_person" not in ss:
    ss["login_person"] = PERSON_PLACEHOLDER
if "login_account" not in ss:
    ss["login_account"] = ""
for _k, _d in (("auth_person_id", 0), ("auth_name", ""), ("auth_account", ""), ("auth_title", ""),
               ("auth_label", ""), ("auth_category", ""), ("auth_board", ""), ("auth_role", ""),
               ("auth_is_approver", 0)):
    if _k not in ss:
        ss[_k] = _d
if ss.get("login_board") not in [BOARD_PLACEHOLDER] + BOARD_ORDER:
    ss["login_board"] = BOARD_PLACEHOLDER
if ss.get("_pending_clear_keys"):
    for _k in ss["_pending_clear_keys"]:
        ss.pop(_k, None)
    ss["_pending_clear_keys"] = []
if ss.get("_pending_set_widgets"):
    for _k, _v in ss["_pending_set_widgets"].items():
        ss[_k] = _v
    ss["_pending_set_widgets"] = {}

PAGES = PAGES_ALL


def is_approver():
    return bool(int(st.session_state.get("auth_is_approver") or 0))


def auth_person_obj():
    try:
        return db.get_person(int(st.session_state.get("auth_person_id") or 0))
    except Exception:
        return None


def is_doc_scheduler():
    """医生/医助排班人：在岗副主任医师（如郑凯文）。"""
    return biweek.is_doc_scheduler_person(auth_person_obj())


def is_nurse_scheduler():
    """护理排班人：在岗 N3 护士（如郑丽华）。"""
    return biweek.is_nurse_scheduler_person(auth_person_obj())


def is_doc_approver():
    return (st.session_state.get("auth_role") or "") == "科主任"


def is_nurse_approver():
    return (st.session_state.get("auth_role") or "") == "护士长"


def can_schedule_any():
    return is_approver() or is_doc_scheduler() or is_nurse_scheduler()


def can_upload_surgery_plan():
    return is_doc_scheduler() or is_doc_approver()


def op():
    r = st.session_state.get("auth_role") or ""
    if r in ("科主任", "护士长"):
        return r
    return st.session_state.get("auth_name") or r or "系统"


def viol_cards_html(violations):
    if not violations:
        return ""
    out = []
    for v in violations:
        if v.get("forced"):
            out.append('<div class="viol-card viol-forced"><b>【已强制】</b> %s：%s</div>' % (
                esc(v["rule_name"]), esc(v["message"])))
        else:
            out.append('<div class="viol-card viol-unforced"><b>【违规】</b> %s：%s</div>' % (
                esc(v["rule_name"]), esc(v["message"])))
    return "".join(out)


st.markdown(GLOBAL_CSS, unsafe_allow_html=True)
db.ensure_ready()


# ===========================================================================
# 登录页
# ===========================================================================
def page_login():
    with st.container(key="login_page"):
        left, right = st.columns([1.35, 1], vertical_alignment="center", gap="large")
        with left:
            html('<div class="login-hero">'
                 '<div class="brand-block"><div class="logo">普</div>'
                 '<div><div class="brand-name">三甲医院 · 普外科</div>'
                 '<div class="brand-sub">GENERAL SURGERY · HR COMMAND</div></div></div>'
                 '<div class="login-title">临床科室人力资源<br/><span class="accent">智能管理平台</span></div>'
                 '<div class="login-desc">20 名人员 · 智能排班 · 请休假替班联动 · 考勤绩效闭环 · 培训晋升 · 派遣支援。'
                 '所有自动产出均为「建议」，支持人工修改覆盖、填写理由强制生效并全程留痕。</div>'
                 '<div class="chip-row">'
                 '<span class="chip"><span class="chip-dot"></span>智能排班 · 规则可调</span>'
                 '<span class="chip"><span class="chip-dot"></span>请假替班联动</span>'
                 '<span class="chip"><span class="chip-dot"></span>绩效考勤闭环</span>'
                 '<span class="chip"><span class="chip-dot"></span>派遣支援 · 冗余预警</span>'
                 '</div></div>')
        with right:
            with st.container(key="login_card"):
                html('<div class="login-card-head"><div class="login-lock">' + LOCK_SVG + '</div>'
                     '<div><div class="login-card-kicker">ACCOUNT SIGN IN</div>'
                     '<div class="login-card-title">账号登录</div></div></div>'
                     '<div class="login-card-desc">选择功能板块与本人账号登录；科主任、护士长具备审核权限，其余人员为使用方。</div>')
                board_opts = [BOARD_PLACEHOLDER] + BOARD_ORDER
                if ss.get("login_board") not in board_opts:
                    ss["login_board"] = BOARD_PLACEHOLDER
                board = st.selectbox("功能板块", board_opts, key="login_board")
                persons_all = db.get_persons()
                if board == BOARD_PLACEHOLDER:
                    cands = []
                else:
                    cands = [p for p in persons_all if (p.get("account") or "").strip() and board_of(p) == board]
                cands = sorted(cands, key=lambda x: x["id"])
                person_opts = [PERSON_PLACEHOLDER] + ["%s · %s（%s）" % (p["name"], account_label(p), p.get("account") or "") for p in cands]
                if ss.get("login_person") not in person_opts:
                    ss["login_person"] = PERSON_PLACEHOLDER
                sel_label = st.selectbox("登录账号", person_opts, key="login_person")
                sel_p = None
                if sel_label != PERSON_PLACEHOLDER:
                    try:
                        _idx = person_opts.index(sel_label) - 1
                    except ValueError:
                        _idx = -1
                    if 0 <= _idx < len(cands):
                        sel_p = cands[_idx]
                # 账号随所选账号自动填入且只读（未选时为空并显示占位提示）
                ss["login_account"] = account_display(sel_p) if sel_p is not None else ""
                st.text_input("账号", disabled=True, key="login_account", placeholder="选择账号后自动填入")
                st.text_input("密码", type="password", key="login_password", placeholder="请输入演示密码")
                if st.button("进入工作区 →", type="primary", key="login_submit", use_container_width=True):
                    pwd = ss.get("login_password", "") or ""
                    if board == BOARD_PLACEHOLDER:
                        st.error("请选择功能板块。")
                    elif sel_p is None:
                        st.error("请选择登录账号。")
                    elif not pwd:
                        st.error("请输入演示密码。")
                    elif pwd != DEMO_PASSWORD:
                        st.error("密码错误：本地演示统一密码为 demo123。")
                    else:
                        nm = sel_p["name"]
                        role = "科主任" if nm == "陈志远" else ("护士长" if nm == "吴雅芳" else sel_p.get("category") or "")
                        # 登录态写入独立非控件 session key（登录页控件 key 在登录页不再渲染后会被 Streamlit 清理）
                        ss["logged_in"] = True
                        ss["auth_person_id"] = sel_p["id"]
                        ss["auth_name"] = nm
                        ss["auth_account"] = account_display(sel_p)
                        ss["auth_title"] = sel_p.get("title") or ""
                        ss["auth_label"] = account_label(sel_p)
                        ss["auth_category"] = sel_p.get("category") or ""
                        ss["auth_board"] = board
                        ss["auth_role"] = role
                        ss["auth_is_approver"] = 1 if int(sel_p.get("is_approver") or 0) == 1 else 0
                        set_widget_state("nav_radio", "科室看板")
                        clear_widget_state("login_password")
                        st.rerun()
                html('<div class="pw-hint">' + LOCK_SVG + '本地演示统一密码：<b>demo123</b></div>'
                     '<div class="login-divider"></div>'
                     '<div class="login-disclaimer">账号仅用于本机演示与权限流程展示，未连接医院统一身份认证，不构成生产级安全防护。</div>')


if not ss["logged_in"]:
    db.clear_actor()
    page_login()
    st.stop()
# v0.59：服务端真实登录身份上下文（由 session 中的 person_id 从数据库加载可信档案，业务层不使用可伪造角色字符串）
db.set_actor_by_person_id(int(ss.get("auth_person_id") or 0))


# ===========================================================================
# 侧边栏：身份、权限导航、重置演示数据
# ===========================================================================
def render_sidebar():
    with st.sidebar:
        html('<div class="brand-block"><div class="logo">普</div>'
             '<div><div class="brand-name">普外科人力资源管理系统</div>'
             '<div class="brand-sub">GENERAL SURGERY · HR SYSTEM</div></div></div>'
             '<div class="brand-tag">演示版 · 数据真实写入 SQLite</div>')
        nm = ss.get("auth_name") or ""
        lbl = ss.get("auth_label") or ""
        role = ss.get("auth_role") or ""
        html('<div class="login-ident-pill">%s · %s</div>' % (esc(nm), esc(lbl)))
        if is_approver():
            html('<div class="brand-tag">权限：审核与管理 · %s</div>' % esc(role))
        else:
            html('<div class="brand-tag">权限：使用方 · %s</div>' % esc(role))
        pages = PAGES_ALL if is_approver() else [p for p in PAGES_ALL if p != "审核中心"]
        if ss.get("nav_radio") not in pages:
            ss["nav_radio"] = "科室看板"
        page = st.radio("功能导航", pages, key="nav_radio")
        st.divider()
        st.caption("操作人：%s（%s）" % (nm, role))
        return page


# ===========================================================================
# 1. 科室看板
# ===========================================================================
def page_dashboard():
    st.title("科室看板")
    show_flash()
    _bounds = dashboard.audited_bounds()
    if _bounds.get("has"):
        _min_d = db.parse_date(_bounds["min_date"]); _max_d = db.parse_date(_bounds["max_date"])
        _def_s = db.parse_date(_bounds["default_start"]); _def_e = db.parse_date(_bounds["default_end"])
        _cs = ss.get("dash_audit_start"); _ce = ss.get("dash_audit_end")
        if not isinstance(_cs, date) or _cs < _min_d or _cs > _max_d:
            ss["dash_audit_start"] = _def_s
        if not isinstance(_ce, date) or _ce < _min_d or _ce > _max_d:
            ss["dash_audit_end"] = _def_e
        d = dashboard.dashboard_data(ss["dash_audit_start"].isoformat(), ss["dash_audit_end"].isoformat())
    else:
        ss.pop("dash_audit_start", None); ss.pop("dash_audit_end", None)
        d = dashboard.dashboard_data()

    def _dash_card_cb(ckey):
        ss["dash_card_active"] = ckey if ss.get("dash_card_active") != ckey else ""

    def _dash_close_cb():
        ss["dash_card_active"] = ""

    @st.fragment
    def _dash_cards_fragment():
        card = ss.get("dash_card_active") or ""
        _sf_n = len([p for p in (d.get("persons") or []) if ssm.is_surgery_follow(p)])
        card_defs = [
            ("total", "总人数", "%d 人" % d["total"], "医生 %d · 护士 %d · 手术跟台 %d 人" % (
                d["cat_counts"]["医生"], d["cat_counts"]["护士"], _sf_n), ""),
            ("today", "今日出勤", "%d 人" % d["today_work_count"], "%s 排班口径；其中夜班在岗 %d 人；在岗池 %d 人" % (
                rules.fmt_md(d["today"]), d["today_night"], d["in_pool_count"]), ""),
            ("gaps", "待替班缺口", "%d 个" % d["pending_gap_count"],
             "请假批准后自动生成" + ("；" + "、".join("%s %s" % (g["person_name"], rules.fmt_md(g["gap_date"])) for g in d["pending_gaps"][:3]) if d["pending_gaps"] else ""), "amber"),
            ("surgery", "本月手术台次", "%d 台" % d["month_surgery_total"], "%s 月 · 在岗医生月度工作量汇总（支援中不计）" % d["month"], "violet"),
        ]
        with st.container(key="dash_cards_grid"):
            _dcols = st.columns(4)
            for i, (ckey, clabel, cval, csub, ctone) in enumerate(card_defs):
                with _dcols[i]:
                    with st.container(key="dash_card_wrap_%s" % ckey):
                        html(metric_card_link(clabel, cval, csub, ckey, card, tone=ctone))
                        st.button("查看%s明细" % clabel, key="dash_card_%s" % ckey,
                                  on_click=_dash_card_cb, args=(ckey,))

        if card:
            panel = []
            _exp_df = None; _exp_name = "看板明细"
            if card == "total":
                _persons = d.get("persons") or []
                _n_in = len([p for p in _persons if p.get("status") == "在岗"])
                _n_sup = len([p for p in _persons if p.get("status") == "支援中"])
                _n_other = len(_persons) - _n_in - _n_sup
                panel.append('<b>总人数明细（%d 人）</b><div style="clear:both;"></div>' % len(_persons))
                panel.append('<div class="small-note" style="margin-top:6px;">类别构成：医生 <b>%d</b> 人 / 护士 <b>%d</b> 人；其中手术跟台医师 <b>%d</b> 人；状态：在岗 <b>%d</b> 人、支援中 <b>%d</b> 人%s。</div>' % (
                    d["cat_counts"]["医生"], d["cat_counts"]["护士"], _sf_n, _n_in, _n_sup,
                    ("、其他 %d 人" % _n_other) if _n_other else ""))
                _trows = []
                _ed = []
                for _i, p in enumerate(_persons, 1):
                    _st_kind = "green" if p.get("status") == "在岗" else ("yellow" if p.get("status") == "支援中" else "red")
                    _trows.append('<tr><td>%d</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % (
                        _i, esc(p.get("name") or ""), esc(p.get("category") or ""), esc(p.get("title") or "—"),
                        esc(p.get("group_name") or "—"), esc(p.get("nurse_level") or "—"),
                        badge(p.get("status") or "—", _st_kind), esc(p.get("account") or "—")))
                    _ed.append({"序号": _i, "姓名": p.get("name") or "", "类别": p.get("category") or "", "职称": p.get("title") or "",
                                "组别": p.get("group_name") or "", "护理层级": p.get("nurse_level") or "",
                                "状态": p.get("status") or "", "账号": p.get("account") or ""})
                panel.append('<div style="overflow-x:auto;margin-top:8px;"><table class="simple"><tr><th>序号</th><th>姓名</th><th>类别</th><th>职称</th><th>组别</th><th>护理层级</th><th>状态</th><th>账号</th></tr>%s</table></div>' % "".join(_trows))
                panel.append('<div class="small-note" style="margin-top:6px;">合计：共 %d 人（医生 %d / 护士 %d；手术跟台 %d 人）。</div>' % (
                    len(_persons), d["cat_counts"]["医生"], d["cat_counts"]["护士"], _sf_n))
                _exp_df = pd.DataFrame(_ed); _exp_name = "总人数明细"
            elif card == "today":
                _tws = d.get("today_work_rows") or []
                panel.append('<b>今日出勤明细（%s，%d 人）</b><div style="clear:both;"></div>' % (esc(rules.fmt_md(d["today"])), len(_tws)))
                panel.append('<div class="small-note" style="margin-top:6px;">口径：当日排班为非「休」且在岗人员（按 %s 月排班）；其中夜班在岗 <b>%d</b> 人（N 班 / 病房夜班 / 急诊夜班）；在岗池 <b>%d</b> 人（不含支援中）。</div>' % (
                    esc(d["month"]), int(d.get("today_night") or 0), int(d.get("in_pool_count") or 0)))
                if not _tws:
                    panel.append('<div class="ok-box" style="margin-top:8px;">%s 暂无在岗排班记录。</div>' % esc(rules.fmt_md(d["today"])))
                else:
                    _trows = []; _ed = []
                    for _i, r in enumerate(_tws, 1):
                        _tl = r.get("title") or ""
                        if r.get("nurse_level"):
                            _tl = (_tl + " / " if _tl else "") + r.get("nurse_level")
                        _trows.append('<tr><td>%d</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % (
                            _i, esc(r.get("name") or ""), esc(r.get("category") or ""), esc(_tl or "—"),
                            esc(r.get("group_name") or "—"), esc(r.get("shift") or "—"),
                            badge("夜班", "yellow") if r.get("is_night") else "—"))
                        _ed.append({"序号": _i, "姓名": r.get("name") or "", "类别": r.get("category") or "",
                                    "职称/层级": _tl, "组别": r.get("group_name") or "", "当日班次": r.get("shift") or "",
                                    "夜班标记": "夜班" if r.get("is_night") else ""})
                    panel.append('<div style="overflow-x:auto;margin-top:8px;"><table class="simple"><tr><th>序号</th><th>姓名</th><th>类别</th><th>职称 / 层级</th><th>组别</th><th>当日班次</th><th>夜班标记</th></tr>%s</table></div>' % "".join(_trows))
                    panel.append('<div class="small-note" style="margin-top:6px;">合计：今日出勤 %d 人，其中夜班在岗 %d 人。</div>' % (len(_tws), len([r for r in _tws if r.get("is_night")])))
                    _exp_df = pd.DataFrame(_ed); _exp_name = "今日出勤明细"
            elif card == "gaps":
                _gaps = d.get("pending_gaps") or []
                panel.append('<b>待替班缺口明细（%d 个）</b><div style="clear:both;"></div>' % len(_gaps))
                panel.append('<div class="small-note" style="margin-top:6px;">口径：请假 / 一般申请批准后自动生成待替班缺口（双周排班优先、其次月度排班）；由对应负责人（护士→护士长，医生/手术跟台→科主任）选人确认补齐。</div>')
                if not _gaps:
                    panel.append('<div class="ok-box" style="margin-top:8px;">当前无待替班缺口（请假批准后自动生成）。</div>')
                else:
                    _trows = []; _ed = []
                    for _i, g in enumerate(_gaps, 1):
                        _grp = g.get("home_group") or g.get("group_name") or "—"
                        _scope = g.get("scope") or "月度"
                        _period = g.get("period_key") or g.get("month") or "—"
                        _trows.append('<tr><td>%d</td><td>%s</td><td>%s · %s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % (
                            _i, esc(g.get("person_name") or ""), esc(g.get("category") or ""), esc(_grp),
                            esc(rules.fmt_md(g.get("gap_date") or "")), esc(g.get("shift") or ""),
                            esc(_scope), esc(_period), badge(g.get("status") or "待替班", "yellow")))
                        _ed.append({"序号": _i, "人员": g.get("person_name") or "", "类别": g.get("category") or "",
                                    "组别": _grp, "日期": g.get("gap_date") or "", "班次": g.get("shift") or "",
                                    "范围": _scope, "周期/月份": _period, "状态": g.get("status") or "待替班"})
                    panel.append('<div style="overflow-x:auto;margin-top:8px;"><table class="simple"><tr><th>序号</th><th>人员</th><th>类别 · 组别</th><th>日期</th><th>班次</th><th>范围</th><th>周期 / 月份</th><th>状态</th></tr>%s</table></div>' % "".join(_trows))
                    panel.append('<div class="small-note" style="margin-top:6px;">合计：当前待替班缺口 %d 个。</div>' % len(_gaps))
                    _exp_df = pd.DataFrame(_ed); _exp_name = "待替班缺口明细"
            elif card == "surgery":
                _srows = d.get("surgery_rows") or []
                panel.append('<b>本月手术台次明细（%s，%d 台）</b><div style="clear:both;"></div>' % (esc(str(d["month"])), int(d.get("month_surgery_total") or 0)))
                panel.append('<div class="small-note" style="margin-top:6px;">口径：在岗医生月度工作量汇总（支援中不计）；统计在岗医生 <b>%d</b> 人。</div>' % len(_srows))
                if not _srows:
                    panel.append('<div class="ok-box" style="margin-top:8px;">当前无在岗医生工作量数据。</div>')
                else:
                    _trows = []; _ed = []
                    for _i, r in enumerate(_srows, 1):
                        _trows.append('<tr><td>%d</td><td>%s</td><td>%s</td><td>%s</td><td><b>%d</b></td></tr>' % (
                            _i, esc(r.get("name") or ""), esc(r.get("title") or "—"), esc(r.get("group_name") or "—"),
                            int(r.get("surgery_count") or 0)))
                        _ed.append({"序号": _i, "姓名": r.get("name") or "", "职称": r.get("title") or "",
                                    "组别": r.get("group_name") or "", "本月手术台次": int(r.get("surgery_count") or 0)})
                    _trows.append('<tr><td colspan="4" style="text-align:right;"><b>合计</b></td><td><b>%d</b></td></tr>' % int(d.get("month_surgery_total") or 0))
                    panel.append('<div style="overflow-x:auto;margin-top:8px;"><table class="simple"><tr><th>序号</th><th>姓名</th><th>职称</th><th>组别</th><th>本月手术台次</th></tr>%s</table></div>' % "".join(_trows))
                    panel.append('<div class="small-note" style="margin-top:6px;">合计：%d 台（在岗医生 %d 人，支援中不计）。</div>' % (int(d.get("month_surgery_total") or 0), len(_srows)))
                    _ed.append({"序号": "合计", "姓名": "", "职称": "", "组别": "", "本月手术台次": int(d.get("month_surgery_total") or 0)})
                    _exp_df = pd.DataFrame(_ed); _exp_name = "本月手术台次明细"
            html('<div id="dash_card_detail" class="card" style="margin-top:10px;border-left:3px solid var(--primary);">%s</div>' % "".join(panel))
            _dl1, _dl2 = st.columns([4.6, 1.2])
            _dl1.caption("点击卡片或右侧按钮收起明细。")
            _dl2.button("收起明细 ×", key="btn_dash_card_close", use_container_width=True, on_click=_dash_close_cb)
            if _exp_df is not None and len(_exp_df) > 0:
                export_button(_exp_df, "%s_%s.csv" % (_exp_name, d["today"]), "btn_dash_detail_export")

    _dash_cards_fragment()

    # ---------------- 已审核总排班（按时间段查看） ----------------
    st.subheader("已审核总排班（按时间段查看）")
    _aud = d.get("audited") or {}
    _b = d.get("audit_bounds") or {}
    if not _b.get("has"):
        html('<div class="info-box">暂无已审核发布的排班。请先在「智能排班」生成双周排班并发布。</div>')
    else:
        _min_d = db.parse_date(_b["min_date"]); _max_d = db.parse_date(_b["max_date"])
        _c1, _c2, _c3 = st.columns([1.05, 1.05, 2.4])
        _sel_start = _c1.date_input("开始日期（已审核排班）",
                                    min_value=_min_d, max_value=_max_d, key="dash_audit_start", format="YYYY-MM-DD")
        _sel_end = _c2.date_input("结束日期（已审核排班）",
                                  min_value=_min_d, max_value=_max_d, key="dash_audit_end", format="YYYY-MM-DD")
        _latest = _b.get("latest") or {}
        _c3.markdown('<div class="small-note" style="margin-top:26px;">最新审核排班：<b>%s</b>（发布人 %s · %s）<br/>可选范围：%s ~ %s；仅纳入已发布排班（双周/月度），草稿/待审核不显示。</div>' % (
            esc(_latest.get("label") or "—"), esc(_latest.get("published_by") or "—"), esc(_latest.get("published_at") or "—"),
            esc(_b.get("min_date") or ""), esc(_b.get("max_date") or "")), unsafe_allow_html=True)
        if _sel_start > _sel_end:
            html('<div class="warn-box">开始日期不能晚于结束日期，请调整时间段。</div>')
        elif not _aud.get("ok"):
            html('<div class="info-box">%s</div>' % esc(_aud.get("msg") or "暂无已审核排班"))
        else:
            if _aud.get("sources"):
                _src_parts = []
                for _su in _aud["sources"]:
                    _m = _su.get("meta") or {}
                    _dts = _su.get("dates") or []
                    if _dts:
                        _src_parts.append("%s（%s ~ %s；发布人 %s；%s）" % (
                            _m.get("label") or "", _dts[0], _dts[-1], _m.get("published_by") or "—", _m.get("published_at") or "—"))
                html('<div class="small-note" style="margin:4px 0 8px 0;">当前时间段来源：%s。同一日期若月度与双周均已审核，取发布时间较新者（同时间月度优先）。</div>' % esc("；".join(_src_parts)))
            if not _aud.get("rows"):
                html('<div class="info-box">所选时间段暂无已审核排班记录。</div>')
            else:
                _aud_n = len(set(r["person_id"] for r in _aud["rows"]))
                html('<div class="ok-box" style="margin-top:6px;">已审核总排班：%s 共 <b>%d</b> 天 · 涉及 <b>%d</b> 人 · <b>%d</b> 条班次记录（审核状态：已审核发布）。</div>' % (
                    esc("%s ~ %s" % (_aud["start"], _aud["end"])), len(_aud["dates"]), _aud_n, len(_aud["rows"])))
                html(schedule_table_html(d["month"], d["persons"], _aud["rows"], [], {}, dates=_aud["dates"]))
                _pmap = {p["id"]: p for p in d["persons"]}
                _exp_rows = []
                for _r in sorted(_aud["rows"], key=lambda x: (x["work_date"], _pmap.get(x["person_id"], {}).get("name") or "")):
                    _pp = _pmap.get(_r["person_id"]) or {}
                    _exp_rows.append({
                        "日期": _r["work_date"], "星期": WD_CN[db.parse_date(_r["work_date"]).weekday()],
                        "姓名": _pp.get("name") or "", "类别": _pp.get("category") or "",
                        "职称": _pp.get("title") or "", "组别": _r.get("group_name") or _pp.get("group_name") or "",
                        "班次": _r["shift"], "排班来源": _r.get("source_label") or "",
                        "审核发布人": _r.get("published_by") or "", "审核发布时间": _r.get("published_at") or "",
                    })
                export_button(pd.DataFrame(_exp_rows), "已审核总排班_%s_%s.csv" % (_aud["start"], _aud["end"]), "btn_dash_audit_export")

    st.subheader("夜班分布热力图（%s · 最新审核排班，颜色越深夜班越集中）" % (d.get("heat_label") or d["month"]))
    html('<div class="legend">'
         '<span><span class="box" style="background:linear-gradient(135deg,#ffc46b,#ff8a7a);"></span>N 班 / 一线 / 急诊</span>'
         '<span><span class="box" style="background:#c2477a;"></span>二线（含急诊二线）</span>'
         '<span><span class="box" style="background:#0f0b18;"></span>白班（A/P/手术/门诊/跟台等）</span>'
         '<span><span class="box" style="background:#0a0712;"></span>休</span>'
         '<span>（悬停单元格查看当日班次）</span></div>')
    if d["heat_rows"] and d.get("heat_dates"):
        head = '<tr><th class="namecol">人员</th>' + "".join('<th>%d</th>' % int(ds[-2:]) for ds in d["heat_dates"]) + '<th>夜班合计</th></tr>'
        head2 = '<tr><th class="namecol">星期</th>' + "".join('<th>%s</th>' % WD_CN[db.parse_date(ds).weekday()][1] for ds in d["heat_dates"]) + '<th>—</th></tr>'
        body = []
        for hr in d["heat_rows"]:
            p = hr["person"]
            cells = []
            for c in hr["cells"]:
                kind = c["kind"]
                cls = {"second": "heat-second", "night": "heat-night", "day": "heat-day", "rest": "heat-rest"}.get(kind, "heat-day")
                label = ""
                if kind == "second":
                    label = "二"
                elif kind == "night":
                    label = "N" if c["shift"] == "N" else "一"
                cells.append('<td class="%s" title="%s %s">%s</td>' % (cls, rules.fmt_md(c["date"]), esc(rules.short_shift_name(c["shift"])), label))
            lv = (" " + p["nurse_level"]) if p.get("nurse_level") else ""
            body.append('<tr><td class="namecol">%s <span style="color:var(--muted);">%s%s</span></td>%s<td><b>%d</b></td></tr>' % (
                esc(p["name"]), esc(p.get("group_name") or ""), esc(lv), "".join(cells), hr["night_count"]))
        html('<div class="heat-wrap"><table class="heat">' + head + head2 + "".join(body) + "</table></div>")
    else:
        st.info("暂无已审核排班数据。")

    # v0.56 大夜轮转公平性统计（本周每人 大夜数，超 2 个标红）
    st.subheader("大夜轮转公平性统计（本周%s）" % ("：" + d.get("big_night_week_label") if d.get("big_night_week_label") else ""))
    _bn_stats = d.get("big_night_stats") or []
    if _bn_stats:
        _bn_rows = []
        for _bs in _bn_stats:
            _over = bool(_bs.get("exceed"))
            _style = ' style="background:rgba(255,45,85,.22);color:#ff9aac;font-weight:700;" class="big-night-red"' if _over else ""
            _bn_rows.append('<tr%s><td>%s</td><td>%s</td><td>%s</td><td><b>%d</b></td><td>%s</td></tr>' % (
                _style, esc(_bs.get("name") or ""), esc(_bs.get("group_name") or ""), esc(_bs.get("nurse_level") or ""),
                int(_bs.get("big_night_count") or 0),
                ('<span class="badge badge-red">超 2 个 · 标红</span>' if _over else '<span class="badge badge-green">正常</span>')))
        html('<div class="small-note" style="margin:2px 0 6px 0;">统计口径：已审核排班中本周（周一至周日）每名护士的「大夜（N）」班次数；超过 2 个标红；当前周：%s。</div>' % esc(d.get("big_night_week_label") or "—"))
        html('<div style="overflow-x:auto;"><table class="simple"><tr><th>姓名</th><th>组别</th><th>能级</th><th>本周大夜数</th><th>公平性</th></tr>%s</table></div>' % "".join(_bn_rows))
    else:
        st.caption("暂无已审核排班的大夜统计数据。")

    left, right = st.columns([1.05, 1.0])
    with left:
        st.subheader("请假额度消耗（%s 月口径）" % d["month"])
        usage = d["usage"]
        ucards = []
        for lt in leave.LEAVE_TYPES:
            u = usage[lt]
            pct = int(round(100.0 * u["used"] / u["total"])) if u["total"] > 0 else 0
            pct = max(0, min(100, pct))
            ucards.append(metric_card("%s（已用 / 总额）" % lt, "%s / %s 天" % (u["used"], u["total"]),
                                      "剩余 %s 天（全科 20 人合计）" % u["remaining"]))
        html('<div class="metric-grid">' + "".join(ucards) + "</div>")
        if d["leaves"]:
            st.markdown("**请假申请记录**")
            lrows = []
            for lv in d["leaves"][:8]:
                lrows.append({"人员": lv["person_name"], "假种": lv["leave_type"],
                              "起止": "%s 至 %s" % (rules.fmt_md(lv["start_date"]), rules.fmt_md(lv["end_date"])),
                              "天数": lv["days"], "状态": lv["status"], "基于排班": lv["basis_month"]})
            st.dataframe(pd.DataFrame(lrows), use_container_width=True, hide_index=True)
            export_button(pd.DataFrame(lrows), "看板_请假申请记录.csv", "btn_dash_leave_export")
        else:
            st.caption("暂无请假申请记录。")

    with right:
        st.subheader("晋升待办")
        if d["promotions"]:
            for pr in d["promotions"]:
                unmet = [i["item_name"] for i in pr["items"] if not i["met"]]
                cls = "card-danger" if unmet else "card-ok"
                html('<div class="card %s"><b style="font-size:16px;color:var(--danger-strong);">%s · %s → %s</b> %s'
                     '<div style="font-size:13px;color:var(--text-2);margin-top:4px;">进度 %d%%（%d/%d 项满足）%s</div>'
                     '<div class="progress %s"><div style="width:%d%%;"></div></div></div>' % (
                         cls, esc(pr["person_name"]), esc(pr["from_level"]), esc(pr["to_level"]),
                         badge("待办", "red") if unmet else badge("条件已齐备", "green"),
                         pr["progress"], pr["met_count"], pr["total_count"],
                         ("；未满足：" + esc("、".join(unmet))) if unmet else "",
                         "progress-red" if unmet else "progress-green", pr["progress"]))
            if st.button("前往晋升管理 →", key="dash_goto_promo", type="primary"):
                goto("晋升管理")
        else:
            html('<div class="card card-ok">当前无晋升待办。</div>')

        st.subheader("支援人员状态")
        if d["assignments"]:
            for a in d["assignments"]:
                html('<div class="card card-info"><b style="font-size:15px;">%s</b> %s <span style="color:var(--text-2);">%s · %s</span>'
                     '<div style="font-size:13px;color:var(--text-2);margin-top:4px;">任务：%s</div>'
                     '<div style="font-size:13px;color:var(--text-2);">支援期：%s 至 %s；支援补贴 %.0f 元/月</div>'
                     '<div style="font-size:13px;color:var(--muted);margin-top:2px;">状态：支援中（已退出排班池；绩效保留基本绩效 + 支援补贴）</div></div>' % (
                         esc(a["person_name"]), badge("支援中", "blue"), esc(a.get("title") or ""), esc(a.get("group_name") or ""),
                         esc(a["mission_name"]), esc(a["start_date"]), esc(a["end_date"]), float(a.get("subsidy_per_month") or 0)))
        else:
            st.caption("当前无支援中人员。")

    st.divider()
    c1, c2 = st.columns([1, 4])
    if c1.button("查看操作留痕 →", key="dash_goto_log", use_container_width=True):
        goto("操作留痕")
    c2.caption("关键操作均记录在「操作留痕」页。")


# ===========================================================================
# 2. 人员档案
# ===========================================================================
def page_persons():
    st.title("人员档案")
    show_flash()
    persons = db.get_persons()
    groups = sorted(set((p.get("group_name") or "") for p in persons))
    f1, f2, f3 = st.columns([1.4, 1, 1.2])
    kw = f1.text_input("按姓名搜索", key="pf_kw", placeholder="输入姓名关键字")
    cat = f2.selectbox("按类别筛选", ["全部", "医生", "护士"], key="pf_cat")
    grp = f3.selectbox("按组别筛选", ["全部"] + groups, key="pf_grp")
    flist = []
    for p in persons:
        if kw.strip() and kw.strip() not in p["name"]:
            continue
        if cat != "全部" and p["category"] != cat:
            continue
        if grp != "全部" and (p.get("group_name") or "") != grp:
            continue
        flist.append(p)
    trows = []
    for p in flist:
        trows.append({
            "姓名": p["name"], "类别": p["category"], "职称": p["title"],
            "护士层级": p.get("nurse_level") or "—",
            "所属医疗组/护理组": p.get("group_name") or "—",
            "跟随对象": p.get("follow_target") or "—",
            "入职日期": p["hire_date"], "工龄(年)": db.seniority_years(p["hire_date"]),
            "年假额度(天)": db.annual_leave_base(p["hire_date"]),
            "带教资格": ("具备规培带教资格" if rules.has_teaching_qualification(p) else ("不具备" if p["category"] == "医生" else "—")),
            "状态": p["status"], "备注": p.get("note") or "",
        })
    st.caption("共 %d 人（当前筛选显示 %d 人）。" % (len(persons), len(flist)))
    st.dataframe(pd.DataFrame(trows), use_container_width=True, hide_index=True)
    export_button(pd.DataFrame(trows), "人员档案台账.csv", "btn_persons_export")

    left, right = st.columns([1, 1])
    with left:
        st.subheader("查看详情 / 修改人员")
        names = [p["name"] for p in persons]
        sel_name = st.selectbox("选择人员", names, key="pf_detail_sel")
        p = next(x for x in persons if x["name"] == sel_name)
        html('<div class="card"><b style="font-size:16px;">%s</b> %s %s'
             '<div style="font-size:13.5px;color:var(--text-2);line-height:1.9;margin-top:6px;">'
             '类别：%s　职称：%s　护士层级：%s<br/>所属组别：%s　跟随对象：%s<br/>'
             '带教资格：%s<br/>'
             '入职日期：%s（工龄 %d 年）　年假额度：%d 天<br/>状态：%s<br/>备注：%s</div></div>' % (
                 esc(p["name"]), badge(p["category"], "blue"), badge(p["status"], "green" if p["status"] == "在岗" else ("blue" if p["status"] == "支援中" else "grey")),
                 esc(p["category"]), esc(p["title"]), esc(p.get("nurse_level") or "—"),
                 esc(p.get("group_name") or "—"), esc(p.get("follow_target") or "—"),
                 ("具备规培带教资格（主治及以上）" if rules.has_teaching_qualification(p) else ("不具备规培带教资格" if p["category"] == "医生" else "—")),
                 esc(p["hire_date"]), db.seniority_years(p["hire_date"]), db.annual_leave_base(p["hire_date"]),
                 esc(p["status"]), esc(p.get("note") or "—")))
        if p["status"] == "支援中":
            info = performance.get_support_info(p["id"])
            if info:
                html('<div class="card card-info">当前支援任务：%s（%s 至 %s），补贴 %.0f 元/月。</div>' % (
                    esc(info["mission_name"]), esc(info["start_date"]), esc(info["end_date"]), float(info.get("subsidy_per_month") or 0)))

        if is_approver():
            st.markdown("**修改人员信息**（姓名与类别不可修改；支援中状态由派遣支援流程维护）")
            cat_now = p["category"]
            title_opts = profile.TITLE_OPTIONS[cat_now]
            with st.form("pf_edit_form_%s" % p["id"]):
                e1, e2 = st.columns(2)
                e_title = e1.selectbox("职称", title_opts, index=title_opts.index(p["title"]) if p["title"] in title_opts else 0, key="pf_e_title_%s" % p["id"])
                if cat_now == "护士":
                    e_level = e2.selectbox("护士层级", profile.NURSE_LEVELS, index=profile.NURSE_LEVELS.index(p["nurse_level"]) if p.get("nurse_level") in profile.NURSE_LEVELS else 0, key="pf_e_level_%s" % p["id"])
                else:
                    e_level = ""
                    e2.caption("（仅护士有层级）")
                if cat_now == "医助":
                    fo = profile.FOLLOW_OPTIONS
                    e_follow = e1.selectbox("跟随对象", fo, index=fo.index(p["follow_target"]) if p.get("follow_target") in fo else 0, key="pf_e_follow_%s" % p["id"])
                    e_group = ""
                else:
                    go = profile.GROUP_OPTIONS[cat_now]
                    e_group = e1.selectbox("所属医疗组/护理组", go, index=go.index(p["group_name"]) if p.get("group_name") in go else 0, key="pf_e_group_%s" % p["id"])
                    e_follow = ""
                try:
                    cur_hire = db.parse_date(p["hire_date"])
                except Exception:
                    cur_hire = date.today()
                e_hire = e2.date_input("入职日期", value=cur_hire, max_value=date.today(), key="pf_e_hire_%s" % p["id"])
                if p["status"] == "支援中":
                    status_opts = ["支援中"]
                else:
                    status_opts = ["在岗", "离职"]
                e_status = e1.selectbox("状态", status_opts, index=status_opts.index(p["status"]) if p["status"] in status_opts else 0, key="pf_e_status_%s" % p["id"])
                e_note = e2.text_input("备注", value=p.get("note") or "", key="pf_e_note_%s" % p["id"])
                submitted = st.form_submit_button("保存修改")
                if submitted:
                    res = profile.update_person(p["id"], {
                        "title": e_title, "nurse_level": e_level, "group_name": e_group, "follow_target": e_follow,
                        "hire_date": e_hire, "status": e_status, "note": e_note}, op())
                    if res["ok"]:
                        set_flash("success", "已保存 %s 的档案修改并留痕%s" % (p["name"], res.get("removed_note") or ""))
                    else:
                        set_flash("error", res["msg"])
                    st.rerun()
        else:
            html('<div class="info-box">人员档案新增与修改由审核人办理。</div>')

    if is_approver():
        with right:
            st.subheader("新增人员")
            a_cat = st.selectbox("类别", ["医生", "护士"], key="pf_a_cat")
            with st.form("pf_add_form_%s" % a_cat):
                a_name = st.text_input("姓名（必填，不可重复）", key="pf_a_name")
                a1, a2 = st.columns(2)
                t_opts = profile.TITLE_OPTIONS[a_cat]
                a_title = a1.selectbox("职称", t_opts, key="pf_a_title_%s" % a_cat)
                a_level = ""
                a_group = ""
                a_follow = ""
                if a_cat == "护士":
                    b1, b2 = st.columns(2)
                    a_level = b1.selectbox("护士层级（N0–N4）", profile.NURSE_LEVELS, index=1, key="pf_a_level")
                    a_group = b2.selectbox("所属护理组", profile.GROUP_OPTIONS["护士"], key="pf_a_group")
                elif a_cat == "医生":
                    a_group = a2.selectbox("所属医疗组", profile.GROUP_OPTIONS["医生"], key="pf_a_group")
                else:
                    a_follow = a2.selectbox("跟随对象", profile.FOLLOW_OPTIONS, key="pf_a_follow")
                a_hire = st.date_input("入职日期", value=date.today(), max_value=date.today(), key="pf_a_hire")
                a_note = st.text_input("备注", key="pf_a_note")
                add_sub = st.form_submit_button("新增人员")
                if add_sub:
                    res = profile.add_person({
                        "name": a_name, "category": a_cat, "title": a_title, "nurse_level": a_level,
                        "group_name": a_group, "follow_target": a_follow, "hire_date": a_hire, "note": a_note,
                        "status": "在岗"}, op())
                    if res["ok"]:
                        set_flash("success", "已新增人员「%s」并留痕。" % a_name.strip())
                    else:
                        set_flash("error", res["msg"])
                    st.rerun()


def date_label(ds):
    return "%s（%s）" % (ds, WD_CN[db.parse_date(ds).weekday()])


def _sched_person_order(persons):
    """v0.55 医生排到医生里面、护士排到护士里面：月度/双周表按类别排序（同类别按工号）。"""
    order = {"医生": 0, "护士": 1, "医助": 2}
    return sorted(persons, key=lambda p: (order.get(p.get("category"), 9), p["id"]))


def schedule_table_html(month, persons, rows, vs, gap_map, dates=None):
    dates = list(dates) if dates else [d.isoformat() for d in db.month_dates(month)]
    persons = _sched_person_order(persons)
    lk = sch.rows_lookup(rows)
    viol_cells = {}
    for v in vs:
        if v["person_id"] is not None:
            for ds in v["dates"]:
                viol_cells[(v["person_id"], ds)] = v
    # v0.63：旧版月度/已审核总排班同样展示高年资二线周排班（独立行、听班，不占个人行、不妨碍本人门诊/手术）
    _sl_map = sch.legacy_second_line_map(dates, persons)
    _sl_cells = []
    for ds in dates:
        _slp = _sl_map.get(ds)
        if _slp:
            _d = db.parse_date(ds)
            _t = "%s %s 二线班（高年资轮周·听班）：%s %s（不妨碍本人门诊/手术固定班）" % (
                rules.fmt_md(ds), WD_CN[_d.weekday()], _slp.get("name") or "", _slp.get("title") or "")
            _sl_cells.append('<td class="cell cell-secondline" title="%s">二线<br><span style="font-size:10px;color:var(--muted);">%s</span></td>' % (
                esc(_t), esc(_slp.get("name") or "")))
        else:
            _sl_cells.append('<td class="cell cell-rest">—</td>')
    _sl_row = ('<tr class="legacy-second-line-row"><td class="namecol"><b>二线班</b> <span style="color:var(--muted);">高年资轮周</span>　'
               '<span style="color:var(--muted);font-size:10px;">副主任医师及以上 · 听班 · 不占个人行</span></td>'
               + "".join(_sl_cells) + '</tr>')
    head1 = '<tr><th class="namecol">人员</th>' + "".join('<th>%d</th>' % int(ds[-2:]) for ds in dates) + '</tr>'
    head2 = '<tr><th class="namecol">星期</th>' + "".join('<th>%s</th>' % WD_CN[db.parse_date(ds).weekday()][1] for ds in dates) + '</tr>'
    body = []
    _doc_idx = [i for i, pp in enumerate(persons) if pp.get("category") == "医生"]
    _sl_insert_at = (max(_doc_idx) + 1) if _doc_idx else len(persons)
    for _pi, p in enumerate(persons):
        if _pi == _sl_insert_at:
            body.append(_sl_row)
        lv = (" " + p["nurse_level"]) if p.get("nurse_level") else ""
        home_group = p.get("group_name") or ""
        name_td = ('<td class="namecol"><b>%s</b> <span style="color:var(--muted);">%s</span>　<span style="color:var(--muted);font-size:10px;">%s%s · %s</span></td>' % (
            esc(p["name"]), esc(p["category"]), esc(home_group), esc(lv), esc(p["title"])))
        if p["status"] != "在岗":
            body.append('<tr>' + name_td + '<td class="cell cell-grey" colspan="%d">%s（不参与排班）</td></tr>' % (len(dates), esc(p["status"])))
            continue
        cells = []
        for ds in dates:
            r = lk.get((p["id"], ds))
            sh = r["shift"] if r else "休"
            grp = (r["group_name"] if r else "") or ""
            d = db.parse_date(ds)
            title = "%s %s %s：%s" % (rules.fmt_md(ds), WD_CN[d.weekday()], p["name"], rules.short_shift_name(sh))
            cross_group = bool(grp and grp != home_group)
            if cross_group:
                title += "（实际工作护理组：%s，跨组替班）" % grp
            tag = ""
            if sh == "休":
                cls = "cell-rest"
                text = "休"
            elif sh == "A":
                cls = "cell-A"
                text = "A"
            elif sh == "P":
                cls = "cell-P"
                text = "P"
            elif sh == "N":
                cls = "cell-night"
                text = "N"
            elif sh in ("病房白班·一线", "病房夜班·一线"):
                cls = "cell-firstline"
                text = "一线"
            elif sh in ("病房白班·二线", "病房夜班·二线"):
                cls = "cell-secondline"
                text = "二线"
            elif sh in ("急诊夜班·一线", "急诊夜班·二线"):
                cls = "cell-ernight"
                text = "急诊"
            elif sh == "一线":
                cls = "cell-firstline"
                text = "一线"
            elif sh == "夜班":
                cls = "cell-wardnight"
                text = "夜班"
            elif sh == "急诊":
                cls = "cell-ernight"
                text = "急诊"
            elif sh == "二线":
                cls = "cell-secondline"
                text = "二线"
            elif sh == "手术日":
                cls = "cell-surgery"
                text = "手术"
            elif sh == "门诊日":
                cls = "cell-clinic"
                text = "门诊"
            elif sh == "教学":
                cls = "cell-teaching"
                text = "教学"
            elif sh == rules.CONFLICT_SHIFT:
                cls = "cell-conflict"
                text = "手术+门诊"
            else:
                cls = "cell-work"
                text = esc(sh)
            if cross_group:
                tag += '<span class="group-tag">%s</span>' % esc(grp.replace("护理", ""))
            v = viol_cells.get((p["id"], ds))
            if v is not None:
                if v.get("forced"):
                    cls += " cell-forced"
                    tag += '<span class="forced-tag">已强制</span>'
                    title += "｜已强制保留：" + (v.get("forced_reason") or "")
                else:
                    cls += " cell-viol"
                    tag += '<span class="viol-tag">违规</span>'
                    title += "｜" + v["message"]
            g = gap_map.get((p["id"], ds))
            if g is not None:
                cls += " cell-gap"
                tag += '<span class="gap-tag">待替班</span>'
                title += "｜待替班缺口，需补能级：" + (g.get("required_level") or "")
            cells.append('<td class="cell %s" title="%s">%s%s</td>' % (cls, esc(title), text, tag))
        body.append('<tr>' + name_td + "".join(cells) + '</tr>')
    if _sl_insert_at >= len(persons):
        body.append(_sl_row)
    return '<div class="sched-wrap"><table class="sched">' + head1 + head2 + "".join(body) + '</table></div>'


def page_preplan():
    st.title("排班前人员情况")
    show_flash()
    persons = db.get_persons()
    p_by_id = {p["id"]: p for p in persons}
    conds_all = preplan.list_conditions()
    active = [c for c in conds_all if c["status"] == "有效"]
    revoked = [c for c in conds_all if c["status"] != "有效"]

    # 预检周期选项（与新智能排班双周周期一致）
    _pkeys = set(ssm.list_period_options(2))
    try:
        for _m in sch.list_months():
            if biweek.is_valid_period_key(_m.get("month") or ""):
                _pkeys.add(_m["month"])
        for _g in leave.list_gaps(status="待替班"):
            _gpk = _g.get("period_key") or _g.get("month") or ""
            if biweek.is_valid_period_key(_gpk):
                _pkeys.add(_gpk)
    except Exception:
        pass
    labels = []
    label_to_key = {}
    for _pk in sorted(_pkeys):
        _st = ssm.get_schedule_status(_pk)
        _sl = "已发布" if _st == "published" else ("草稿" if _st == "draft" else "待生成")
        lb = "%s（%s）" % (ssm.period_range(_pk), _sl)
        labels.append(lb)
        label_to_key[lb] = _pk
    _dk = ssm.default_period()
    if ss.get("pp_period_sel") not in labels:
        for lb, k in label_to_key.items():
            if k == _dk:
                ss["pp_period_sel"] = lb
                break
    pc1, pc2 = st.columns([1.6, 1.4])
    if labels:
        sel_pp_label = pc1.selectbox("预检周期（双周）", labels, key="pp_period_sel")
        period_key = label_to_key.get(sel_pp_label, "")
    else:
        sel_pp_label = ""
        period_key = ""
        pc1.caption("暂无可选双周周期。")
    pre = preplan.precheck_period(period_key) if period_key else {
        "conditions": [], "total_conditions": 0, "total_persons": 0, "total_person_days": 0, "risks": [], "info": {}}
    def _pp_card_cb(ckey):
        ss["pp_card_active"] = ckey if ss.get("pp_card_active") != ckey else ""

    def _pp_close_cb():
        ss["pp_card_active"] = ""

    @st.fragment
    def _pp_cards_fragment():
        # 指标卡可点击展开明细：由 session_state["pp_card_active"] 控制（原生按钮点击 rerun，不跳转 URL、保持登录会话）
        card = ss.get("pp_card_active") or ""
        if card not in ("valid", "persons", "days", "risks"):
            card = ""
        total_days = sum(int(c.get("days") or 0) for c in active)
        person_ids = []
        for c in active:
            if c["person_id"] not in person_ids:
                person_ids.append(c["person_id"])
        card_defs = [
            ("valid", "有效登记", "%d 条" % len(active), "全部有效事前登记", ""),
            ("persons", "涉及人员", "%d 人" % len(person_ids), "按人员去重", ""),
            ("days", "累计天数", "%d 天" % total_days, "有效登记天数合计", ""),
            ("risks", "预检风险", "%d 项" % len(pre.get("risks") or []),
             "预检周期 %s ~ %s" % ((pre.get("info") or {}).get("start_date") or "—", (pre.get("info") or {}).get("end_date") or "—"),
             "amber" if pre.get("risks") else ""),
        ]
        with st.container(key="pp_cards_grid"):
            cols_pp = st.columns(4)
            for i, (ckey, clabel, cval, csub, ctone) in enumerate(card_defs):
                with cols_pp[i]:
                    with st.container(key="pp_card_wrap_%s" % ckey):
                        html(metric_card_link(clabel, cval, csub, ckey, card, tone=ctone))
                        st.button("查看%s明细" % clabel, key="pp_card_%s" % ckey,
                                  on_click=_pp_card_cb, args=(ckey,))

        # 点击指标卡后的明细面板（ss["pp_card_active"] = valid|persons|days|risks，由原生按钮切换）
        if card:
            def _pp_person_meta(pid):
                pp = p_by_id.get(pid)
                if not pp:
                    return "—"
                grp = pp.get("group_name") or "—"
                return "%s · %s · %s" % (pp.get("category") or "—", pp.get("title") or "—", grp)

            def _pp_dates_str(s, e):
                try:
                    d = db.parse_date(s)
                    ed = db.parse_date(e)
                except Exception:
                    return "%s ~ %s" % (s, e)
                out = []
                cur = d
                while cur <= ed and len(out) < 31:
                    out.append(cur.isoformat())
                    cur = cur + timedelta(days=1)
                txt = "、".join(out)
                if cur <= ed:
                    txt += "…"
                return txt

            panel = []
            if card == "valid":
                panel.append('<b>有效登记明细（%d 条）</b><div style="clear:both;"></div>' % len(active))
                if not active:
                    panel.append('<div class="ok-box" style="margin-top:8px;">当前无有效事前登记。</div>')
                else:
                    vrows = []
                    for c in active:
                        pp = p_by_id.get(c["person_id"])
                        vrows.append('<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%d</td><td>%s</td><td>%s</td><td>%s</td></tr>' % (
                            esc(c.get("person_name") or ""), esc(_pp_person_meta(c["person_id"])),
                            badge(c.get("reason_type") or "", "blue"),
                            esc(rules.fmt_md(c["start_date"])), esc(rules.fmt_md(c["end_date"])), int(c.get("days") or 0),
                            esc(c.get("detail") or ""), esc(c.get("operator") or c.get("created_by") or ""), esc(c.get("created_at") or "")))
                    panel.append('<div style="overflow-x:auto;margin-top:8px;"><table class="simple"><tr><th>姓名（全称）</th><th>类别 / 职称 · 组别</th><th>事由类别</th><th>开始日期</th><th>结束日期</th><th>天数</th><th>具体事由</th><th>登记人</th><th>登记时间</th></tr>%s</table></div>' % "".join(vrows))
                    panel.append('<div class="small-note" style="margin-top:6px;">合计：共 %d 条 / %d 人 / %d 天。</div>' % (len(active), len(person_ids), total_days))
            elif card == "persons":
                panel.append('<b>涉及人员明细（%d 人）</b><div style="clear:both;"></div>' % len(person_ids))
                if not person_ids:
                    panel.append('<div class="ok-box" style="margin-top:8px;">当前无有效事前登记。</div>')
                else:
                    prows = []
                    for pid in person_ids:
                        items = [c for c in active if c["person_id"] == pid]
                        pname = items[0].get("person_name") or ""
                        segs = []
                        for c in items:
                            segs.append("%s %s 至 %s（%d 天）" % (
                                c.get("reason_type") or "", rules.fmt_md(c["start_date"]), rules.fmt_md(c["end_date"]), int(c.get("days") or 0)))
                        pdays = sum(int(c.get("days") or 0) for c in items)
                        prows.append('<tr><td>%s</td><td>%s</td><td>%d</td><td>%s</td><td>%d</td></tr>' % (
                            esc(pname), esc(_pp_person_meta(pid)), len(items), esc("；".join(segs)), pdays))
                    panel.append('<div style="overflow-x:auto;margin-top:8px;"><table class="simple"><tr><th>姓名（全称）</th><th>类别 / 职称 · 组别</th><th>登记条数</th><th>事由与时段</th><th>合计天数</th></tr>%s</table></div>' % "".join(prows))
                    panel.append('<div class="small-note" style="margin-top:6px;">合计：%d 人 / %d 条 / %d 天。</div>' % (len(person_ids), len(active), total_days))
            elif card == "days":
                panel.append('<b>累计天数明细（%d 天）</b><div style="clear:both;"></div>' % total_days)
                if not active:
                    panel.append('<div class="ok-box" style="margin-top:8px;">当前无有效事前登记。</div>')
                else:
                    drows = []
                    for i, c in enumerate(active, 1):
                        drows.append('<tr><td>%d</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%d</td><td>%s</td></tr>' % (
                            i, esc(c.get("person_name") or ""), badge(c.get("reason_type") or "", "blue"),
                            esc(rules.fmt_md(c["start_date"])), esc(rules.fmt_md(c["end_date"])), int(c.get("days") or 0),
                            esc(_pp_dates_str(c["start_date"], c["end_date"]))))
                    panel.append('<div style="overflow-x:auto;margin-top:8px;"><table class="simple"><tr><th>序号</th><th>姓名</th><th>事由类别</th><th>开始</th><th>结束</th><th>天数</th><th>具体日期</th></tr>%s</table></div>' % "".join(drows))
                    panel.append('<div class="small-note" style="margin-top:6px;">合计：共 %d 天（%d 条登记）。</div>' % (total_days, len(active)))
            elif card == "risks":
                risks = pre.get("risks") or []
                pinfo = pre.get("info") or {}
                p_start = pinfo.get("start_date") or "—"
                p_end = pinfo.get("end_date") or "—"
                panel.append('<b>预检风险明细（%d 项）</b><div style="clear:both;"></div>' % len(risks))
                panel.append('<div class="small-note" style="margin-top:6px;">预检周期：<b>%s ~ %s</b>；覆盖本周期有效登记 <b>%d</b> 条 / 涉及 <b>%d</b> 人 / 预计规避 <b>%d</b> 人天。</div>' % (
                    esc(str(p_start)), esc(str(p_end)), int(pre.get("total_conditions") or 0), int(pre.get("total_persons") or 0), int(pre.get("total_person_days") or 0)))
                if not risks:
                    panel.append('<div class="ok-box" style="margin-top:8px;">预检周期 %s ~ %s：未发现结构性风险（N2+ 人力缺口 0 项、二线搭班缺口 0 项）。</div>' % (esc(str(p_start)), esc(str(p_end))))
                else:
                    rrows = []
                    for rk in risks:
                        rtype = rk.get("type") or "风险"
                        if "N2" in rtype:
                            adv = "调整事前登记 / 协调同组 N2+ 护士；规则引擎生成草稿时将尝试自动重排补位"
                        elif "二线" in rtype:
                            adv = "协调副主任医师及以上医生二线听班 / 调整登记；规则引擎生成草稿时将尝试自动重排补位"
                        else:
                            adv = "调整事前登记 / 协调人员"
                        rrows.append('<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % (
                            badge(rtype, "yellow"), esc(str(rk.get("date") or "")), esc(rk.get("message") or ""), esc(adv)))
                    panel.append('<div style="overflow-x:auto;margin-top:8px;"><table class="simple"><tr><th>风险类型</th><th>日期</th><th>说明</th><th>处理建议</th></tr>%s</table></div>' % "".join(rrows))
                    panel.append('<div class="small-note" style="margin-top:6px;">共 %d 项风险。</div>' % len(risks))
            html('<div id="pp_card_detail" class="card" style="margin-top:10px;border-left:3px solid var(--primary);">%s</div>' % "".join(panel))
            _cl1, _cl2 = st.columns([4.6, 1.2])
            _cl1.caption("点击卡片或右侧按钮收起明细。")
            _cl2.button("收起明细 ×", key="btn_pp_card_close", use_container_width=True, on_click=_pp_close_cb)

        if card:
            # 明细区导出按钮
            try:
                if card == "valid":
                    _edf = pd.DataFrame([{"姓名": c.get("person_name") or "", "类别/职称/组别": _pp_person_meta(c["person_id"]),
                                          "事由类别": c.get("reason_type") or "", "开始日期": c.get("start_date") or "",
                                          "结束日期": c.get("end_date") or "", "天数": c.get("days") or 0,
                                          "具体事由": c.get("detail") or "", "登记人": c.get("operator") or c.get("created_by") or "",
                                          "登记时间": c.get("created_at") or ""} for c in active])
                    export_button(_edf, "排班前有效登记明细.csv", "btn_pp_detail_export")
                elif card == "risks":
                    _edf = pd.DataFrame([{"风险类型": rk.get("type") or "", "日期": rk.get("date") or "",
                                          "说明": rk.get("message") or ""} for rk in (pre.get("risks") or [])])
                    export_button(_edf, "排班前预检风险明细.csv", "btn_pp_detail_export")
            except Exception:
                pass

    _pp_cards_fragment()

    st.subheader("一、新增事前登记")
    in_pool = [p for p in persons if p["status"] == "在岗"]
    _pp_actor = db.get_current_actor() or {}
    _pp_can_proxy = bool(_pp_actor.get("is_approver")) and (_pp_actor.get("role") in ("科主任", "护士长"))
    if _pp_can_proxy:
        pool_names = [p["name"] for p in in_pool]
    else:
        _self_name = _pp_actor.get("name") or ""
        pool_names = [_self_name] if _self_name in [p["name"] for p in in_pool] else [p["name"] for p in in_pool][:1]
    if ss.get("pp_person") not in pool_names:
        ss["pp_person"] = _pp_actor.get("name") if _pp_actor.get("name") in pool_names else (pool_names[0] if pool_names else "")
    if ss.get("pp_type") not in preplan.REASON_TYPES:
        ss["pp_type"] = preplan.REASON_TYPES[0]
    dflt = date.today() + timedelta(days=7)
    if "pp_start" not in ss or not isinstance(ss.get("pp_start"), date):
        ss["pp_start"] = dflt
    if "pp_end" not in ss or not isinstance(ss.get("pp_end"), date):
        ss["pp_end"] = dflt
    a1, a2, a3, a4 = st.columns([1.3, 1.1, 1, 1])
    pp_person = a1.selectbox("姓名（全称）", pool_names, key="pp_person")
    pp_type = a2.selectbox("事由类别", preplan.REASON_TYPES, key="pp_type")
    pp_start = a3.date_input("开始日期", key="pp_start")
    pp_end = a4.date_input("结束日期", key="pp_end")
    pp_note = st.text_input("具体事由（必填）", key="pp_note", placeholder="例如：参加省级普外科学术年会 / 赴XX医院进修")
    _pp_proxy_reason = ""
    if _pp_can_proxy and pp_person != (_pp_actor.get("name") or ""):
        _pp_proxy_reason = st.text_input("代办理由（为他人代办必填，将留痕）", key="pp_proxy_reason",
                                         placeholder="例如：本人无法操作，由科主任 / 护士长代办登记")
    pp_p = next((x for x in in_pool if x["name"] == pp_person), None)
    if pp_p is not None:
        if pp_end < pp_start:
            html('<div class="err-box">结束日期不能早于开始日期。</div>')
        else:
            dnum = (pp_end - pp_start).days + 1
            ov_list = [c for c in active if c["person_id"] == pp_p["id"] and not (
                c["end_date"] < pp_start.isoformat() or c["start_date"] > pp_end.isoformat())]
            if ov_list:
                c0 = ov_list[0]
                html('<div class="warn-box">共 %d 天；与 %s 已有有效登记重叠（#%d %s %s 至 %s），请调整日期后再提交。</div>' % (
                    dnum, esc(pp_person), c0["id"], esc(c0["reason_type"]),
                    rules.fmt_md(c0["start_date"]), rules.fmt_md(c0["end_date"])))
            else:
                html('<div class="small-note">共 <b>%d</b> 天；与本人已有有效登记无重叠。</div>' % dnum)
    if st.button("提交登记", type="primary", key="btn_pp_add"):
        res = preplan.add_condition(pp_p["id"] if pp_p else 0, pp_type, pp_start, pp_end, pp_note, op(), proxy_reason=_pp_proxy_reason)
        if res["ok"]:
            set_flash("success", "已登记：%s · %s · %s 至 %s（%d 天）；排班智能体生成草稿时将自动规避。" % (
                pp_person, pp_type, rules.fmt_md(pp_start.isoformat()), rules.fmt_md(pp_end.isoformat()),
                (pp_end - pp_start).days + 1))
            clear_widget_state("pp_note")
        else:
            set_flash("error", res["msg"])
        st.rerun()

    st.markdown("**AI 智能登记解析（DeepSeek）**")
    if not deepseek_ai.is_configured():
        st.caption("未配置 DeepSeek API Key（环境变量 DEEPSEEK_API_KEY 或 .streamlit/secrets.toml）；仍可使用手动登记与规则引擎。")
    else:
        html('<div class="small-note">已连接 DeepSeek（deepseek-chat）。</div>')
        ai_text = st.text_area("自然语言描述（如：李婷1月5日休年假回老家；刘思思1月3日外出学习）", key="ai_pp_text", height=80)
        if st.button("AI 解析（DeepSeek）", type="primary", key="btn_ai_parse"):
            with st.spinner("DeepSeek 正在解析…"):
                ares = deepseek_ai.parse_preplan_text(ai_text, db.get_persons())
            if ares.get("ok"):
                ss["ai_pp_result"] = {
                    "items": ares.get("items") or [],
                    "model": ares.get("model") or "deepseek-chat",
                    "elapsed": ares.get("elapsed"),
                    "text": (ai_text or "").strip()[:200],
                    "ts": db.now_str(),
                }
            else:
                set_flash("error", "DeepSeek 调用失败：%s；可继续使用手动登记。" % (ares.get("error") or "未知错误"))
            st.rerun()
        ares_show = ss.get("ai_pp_result")
        if ares_show:
            ai_items = ares_show.get("items") or []
            ai_rows = []
            for it in ai_items:
                ai_rows.append({
                    "姓名全称": str(it.get("person_name") or ""),
                    "事由类别": str(it.get("reason_type") or ""),
                    "开始": str(it.get("start_date") or ""),
                    "结束": str(it.get("end_date") or ""),
                    "天数": (str(it.get("days")) if it.get("days") is not None else ""),
                    "具体事由": str(it.get("detail") or ""),
                    "校验结果": "可登记" if it.get("valid") else ("不可登记：" + str(it.get("error") or "")),
                })
            html('<div class="card card-info"><b>DeepSeek 解析结果预览</b> '
                 '<span class="small-note">（模型 %s · 耗时 %s 秒 · %s）</span>'
                 '<div class="small-note">解析结果仅为建议，需点击「确认写入登记」后写入。</div></div>' % (
                     esc(ares_show.get("model") or "deepseek-chat"),
                     esc(str(ares_show.get("elapsed")) if ares_show.get("elapsed") is not None else "—"),
                     esc(ares_show.get("ts") or "")))
            if ai_rows:
                st.dataframe(pd.DataFrame(ai_rows), use_container_width=True, hide_index=True)
            else:
                html('<div class="info-box">未从模型返回中解析到登记条目，请换一种描述重试或使用手动登记。</div>')
            ai_valid = [it for it in ai_items if it.get("valid")]
            ac1, ac2 = st.columns([1.7, 1.1])
            if ai_valid:
                if ac1.button("确认写入登记（%d 条）" % len(ai_valid), type="primary", key="btn_ai_apply"):
                    ok_n = 0
                    fail_msgs = []
                    ok_desc = []
                    for it in ai_valid:
                        if (not _pp_can_proxy) and int(it.get("person_id") or 0) != int(_pp_actor.get("person_id") or 0):
                            fail_msgs.append("%s：普通员工只能为本人登记（禁止代办他人）" % it.get("person_name"))
                            continue
                        res = preplan.add_condition(it.get("person_id"), it["reason_type"], it["start_date"], it["end_date"], it["detail"], op(),
                                                    proxy_reason=("AI 解析批量登记（审核人代办）" if _pp_can_proxy and int(it.get("person_id") or 0) != int(_pp_actor.get("person_id") or 0) else ""))
                        if res.get("ok"):
                            ok_n += 1
                            ok_desc.append("%s %s %s 至 %s" % (it["person_name"], it["reason_type"], it["start_date"], it["end_date"]))
                        else:
                            fail_msgs.append("%s：%s" % (it.get("person_name"), res.get("msg") or "写入失败"))
                    fail_n = len(ai_valid) - ok_n
                    db.add_log(op(), "排班前情况", "AI解析写入登记", target="DeepSeek 解析登记",
                               new_value="成功 %d 条 / 失败 %d 条" % (ok_n, fail_n),
                               detail=("模型：%s；" % (ares_show.get("model") or "deepseek-chat")) + "；".join(ok_desc + fail_msgs))
                    if ok_n and not fail_n:
                        set_flash("success", "已通过 AI 解析写入 %d 条事前登记（逐条校验并留痕），可在下方台账查看。" % ok_n)
                    elif ok_n and fail_n:
                        set_flash("warning", "AI 解析登记部分写入：成功 %d 条，失败 %d 条（%s）。" % (ok_n, fail_n, "；".join(fail_msgs)))
                    else:
                        set_flash("error", "AI 解析登记写入失败：%s" % ("；".join(fail_msgs) or "无有效条目"))
                    clear_widget_state("ai_pp_text")
                    ss.pop("ai_pp_result", None)
                    st.rerun()
            if ac2.button("清除解析结果", key="btn_ai_parse_clear"):
                ss.pop("ai_pp_result", None)
                st.rerun()

    st.divider()
    st.subheader("二、排班前登记台账（有效登记 %d 条）" % len(active))
    if active:
        _pp_ledger = pd.DataFrame([{"姓名": c.get("person_name") or "", "事由类别": c.get("reason_type") or "",
                                    "开始日期": c.get("start_date") or "", "结束日期": c.get("end_date") or "",
                                    "天数": c.get("days") or 0, "具体事由": c.get("detail") or "",
                                    "登记人": c.get("created_by") or "", "登记时间": c.get("created_at") or ""} for c in active])
        export_button(_pp_ledger, "排班前登记台账_有效.csv", "btn_pp_ledger_export")
    if not active:
        html('<div class="ok-box">当前无有效事前登记。</div>')
    for c in active:
        p = p_by_id.get(c["person_id"])
        subtitle = ("%s · %s" % (p.get("title") or "", p.get("group_name") or "")) if p else ""
        html('<div class="card card-warn"><b>%s（%s）</b> %s %s 至 %s（%d 天）'
             '<div style="font-size:13.5px;color:var(--text-2);margin-top:4px;line-height:1.8;">具体事由：%s<br/>登记人：%s · %s</div></div>' % (
                 esc(c["person_name"]), esc(subtitle), badge(c["reason_type"], "blue"),
                 rules.fmt_md(c["start_date"]), rules.fmt_md(c["end_date"]), int(c["days"]),
                 esc(c.get("detail") or ""), esc(c.get("created_by") or ""), esc(c.get("created_at") or "")))
        cc1, cc2 = st.columns([3.4, 1.2])
        rn = cc1.text_input("撤销说明（必填）", key="pp_revoke_note_%d" % c["id"], placeholder="例如：会议取消 / 日期调整")
        if cc2.button("撤销登记", key="btn_pp_revoke_%d" % c["id"], use_container_width=True):
            res = preplan.revoke_condition(c["id"], rn, op())
            if res["ok"]:
                set_flash("warning", "已撤销 %s 的事前登记（%s），留痕完成。" % (c["person_name"], c["reason_type"]))
            else:
                set_flash("error", res["msg"])
            st.rerun()
    if revoked:
        with st.expander("已撤销登记记录（%d 条）" % len(revoked), expanded=False):
            rrows = [{"编号": r["id"], "姓名": r["person_name"], "事由类别": r["reason_type"],
                      "开始": r["start_date"], "结束": r["end_date"], "天数": "%d" % int(r["days"]),
                      "具体事由": r.get("detail") or "", "撤销人": r.get("revoked_by") or "",
                      "撤销时间": r.get("revoked_at") or "", "撤销说明": r.get("revoke_reason") or ""} for r in revoked]
            st.dataframe(pd.DataFrame(rrows), use_container_width=True, hide_index=True)
            export_button(pd.DataFrame(rrows), "排班前登记台账_已撤销.csv", "btn_pp_revoked_export")

    st.divider()
    st.subheader("三、AI 排班智能体预检（内置规则引擎 · 离线运行）")
    html('<div class="info-box">预检周期：<b>%s ~ %s</b>。本周期事前登记 <b>%d</b> 条 · 涉及 <b>%d</b> 人 · 预计规避 <b>%d</b> 人天。</div>' % (
             (pre.get("info") or {}).get("start_date") or "—", (pre.get("info") or {}).get("end_date") or "—",
             pre.get("total_conditions", 0), pre.get("total_persons", 0), pre.get("total_person_days", 0)))
    pcs = pre.get("conditions") or []
    if pcs:
        rows_txt = "<br/>".join("· <b>%s</b> · %s · 重叠 %s（%d 天）" % (
            esc(c["person_name"]), esc(c["reason_type"]),
            esc("、".join(rules.fmt_md(d) for d in (c.get("overlap_dates") or []))), int(c.get("overlap_days") or 0)) for c in pcs)
        html('<div class="card"><b>本周期重叠的事前登记（%d 条）</b><div style="font-size:13.5px;color:var(--text-2);margin-top:4px;line-height:1.8;">%s</div></div>' % (
            len(pcs), rows_txt))
    risks = pre.get("risks") or []
    if risks:
        for rk in risks[:30]:
            html('<div class="warn-box"><b>%s</b>（%s）：%s</div>' % (
                esc(rk.get("type") or "风险"), esc(rk.get("date") or ""), esc(rk.get("message") or "")))
    else:
        html('<div class="ok-box">未发现结构性人力冲突，智能体可自动规避并生成合规草稿。</div>')
    _pst = ssm.get_schedule_status(period_key) if period_key else None
    if period_key:
        if _pst == "published":
            html('<div class="info-box">该周期已发布：如需变更请按替班流程处理。</div>')
        else:
            if _pst == "draft":
                html('<div class="info-box">该周期已有草稿：在智能排班重新生成草稿后应用最新登记。</div>')
            if st.button("前往智能排班", key="btn_pp_goto_bw", type="primary"):
                set_widget_state("ss_month_sel", period_key)
                goto("智能排班")

    st.divider()
    st.markdown("**DeepSeek 智能分析（建议，不直接修改排班）**")
    if not deepseek_ai.is_configured():
        st.caption("未配置 DeepSeek API Key（环境变量 DEEPSEEK_API_KEY 或 .streamlit/secrets.toml）；仍可使用内置规则引擎预检与手动登记。")
    elif not period_key:
        st.caption("暂无可分析的周期。")
    else:
        html('<div class="small-note">由 DeepSeek 生成本周期人力风险与协调建议（仅供人工参考）。</div>')
        if st.button("DeepSeek 智能分析（本周期）", key="btn_ai_analyze"):
            with st.spinner("DeepSeek 正在分析…"):
                an = deepseek_ai.analyze_period(period_key)
            if an.get("ok"):
                ss["ai_analysis_" + period_key] = {
                    "ok": True, "content": an.get("content") or "",
                    "model": an.get("model") or "deepseek-chat", "ts": db.now_str(),
                    "elapsed": an.get("elapsed"),
                }
                db.add_log(op(), "排班前情况", "DeepSeek排班分析", target="双周周期 %s" % period_key,
                           new_value="生成建议 %d 字（%s）" % (len(an.get("content") or ""), an.get("model") or "deepseek-chat"),
                           detail="AI 建议仅供参考，不直接修改排班")
            else:
                ss["ai_analysis_" + period_key] = {"ok": False, "error": an.get("error") or "调用失败", "ts": db.now_str()}
                set_flash("error", "DeepSeek 分析失败：%s" % (an.get("error") or "未知错误"))
            st.rerun()
        an_show = ss.get("ai_analysis_" + period_key)
        if an_show:
            if an_show.get("ok"):
                html('<div class="card card-info"><b>DeepSeek 分析建议</b> '
                     '<span class="small-note">（模型 %s · 时间 %s）</span>'
                     '<div style="color:var(--text-2);white-space:pre-wrap;line-height:1.8;margin-top:6px;font-size:14px;">%s</div>'
                     '<div class="small-note" style="margin-top:6px;">以上为 AI 建议；不会直接修改排班或登记。</div></div>' % (
                         esc(an_show.get("model") or "deepseek-chat"), esc(an_show.get("ts") or ""),
                         esc(an_show.get("content") or "")))
            else:
                html('<div class="err-box">DeepSeek 分析失败：%s</div>' % esc(an_show.get("error") or "调用失败"))


# ===========================================================================
# v0.49 智能排班：全彩色网格 + 5 步流程（替换原双周/两层月度版本）
# ===========================================================================
_SS_LEGEND = [
    ("default", "默认·管床/手术"), ("clinic", "门诊"), ("teach", "教学"), ("first", "一线"),
    ("night", "夜班"), ("emerg", "急诊"), ("second", "二线"), ("morning", "早班"),
    ("evening", "小夜"), ("bignight", "大夜"), ("treatment", "治疗班"), ("assist", "手术跟台"), ("rest", "休息"),
    ("leave", "年假/育儿"), ("outing", "外出"), ("support", "支援"), ("backup", "备班"),
]


def _ss_code_class(code):
    if code in (ssm.C_DEFAULT, ssm.C_SURGERY, "", None):
        return "ss-c-default"
    if code == ssm.C_REST:
        return "ss-c-rest"
    if code == ssm.C_CLINIC:
        return "ss-c-clinic"
    if code == ssm.C_FIRST:
        return "ss-c-first"
    if code == ssm.C_NIGHT:
        return "ss-c-night"
    if code == ssm.C_EMERG:
        return "ss-c-emerg"
    if code == ssm.C_TEACH:
        return "ss-c-teach"
    if code == ssm.C_MORNING:
        return "ss-c-morning"
    if code == ssm.C_TREATMENT:
        return "ss-c-treatment"
    if code == ssm.C_EVENING:
        return "ss-c-evening"
    if code == ssm.C_BIG_NIGHT:
        return "ss-c-bignight"
    if code in (ssm.C_FOLLOW_S, ssm.C_FOLLOW_C, ssm.C_ASSIST_T, ssm.C_SURGERY_FOLLOW):
        return "ss-c-follows"
    if code == ssm.C_OUT:
        return "ss-c-outing"
    if code == ssm.C_SUPPORT:
        return "ss-c-support"
    if code in ssm.LEAVE_SHORT.values():
        return "ss-c-leave"
    return "ss-c-default"


def _ss_code_cat(code):
    if code in (ssm.C_DEFAULT, ssm.C_SURGERY, "", None):
        return "default"
    if code == ssm.C_REST:
        return "rest"
    if code == ssm.C_CLINIC:
        return "clinic"
    if code == ssm.C_TEACH:
        return "teach"
    if code == ssm.C_FIRST:
        return "first"
    if code == ssm.C_NIGHT:
        return "night"
    if code == ssm.C_EMERG:
        return "emerg"
    if code in (ssm.C_MORNING,):
        return "morning"
    if code in (ssm.C_EVENING,):
        return "evening"
    if code in (ssm.C_BIG_NIGHT,):
        return "bignight"
    if code in (ssm.C_TREATMENT,):
        return "treatment"
    if code in (ssm.C_FOLLOW_S, ssm.C_FOLLOW_C, ssm.C_ASSIST_T, ssm.C_SURGERY_FOLLOW):
        return "assist"
    if code == ssm.C_OUT:
        return "outing"
    if code == ssm.C_SUPPORT:
        return "support"
    if code in ssm.LEAVE_SHORT.values():
        return "leave"
    return "default"


def _ss_band_text(code):
    if code in (ssm.C_DEFAULT, ssm.C_SURGERY, "", None):
        return ""
    return code


def _ss_cell_bands(cell):
    """返回 [(code, cat), ...]：上/下午分区与夜间条；全彩色，必有颜色。"""
    if cell.get("unavailable"):
        code = cell.get("entry", {}).get("label") or cell.get("am") or "休假"
        return [(code, _ss_code_cat(code))]
    am, pm, night = cell.get("am") or "", cell.get("pm") or "", cell.get("night") or ""
    if night in (ssm.C_NIGHT, ssm.C_EMERG) and am in ("", ssm.C_DEFAULT, ssm.C_REST) and pm in ("", ssm.C_DEFAULT, ssm.C_REST):
        return [(night, _ss_code_cat(night))]
    bands = []
    if am == pm:
        bands.append((am or ssm.C_DEFAULT, _ss_code_cat(am or ssm.C_DEFAULT)))
    else:
        bands.append((am or ssm.C_DEFAULT, _ss_code_cat(am or ssm.C_DEFAULT)))
        bands.append((pm or ssm.C_DEFAULT, _ss_code_cat(pm or ssm.C_DEFAULT)))
    if night in (ssm.C_NIGHT, ssm.C_EMERG):
        bands.append((night, _ss_code_cat(night)))
    return bands


def _ss_render_grid(data, highlight="", selected=None):
    month = data["month"]
    dates = data["dates"]
    persons = data["in_pool"]
    p_by_id = {p["id"]: p for p in data["persons"]}
    eff = data["effective"]
    violations = data.get("violations") or []
    vmap = {}
    for v in violations:
        for k in (v.get("cell_keys") or []):
            try:
                kk = (int(k[0]), k[1])
            except Exception:
                continue
            vmap[kk] = v
    # 列头
    h1 = '<tr><th class="ss-namecol">人员 / 日期</th>'
    for ds in dates:
        d = db.parse_date(ds)
        h1 += '<th>%s<br><span style="font-weight:400;font-size:9px;opacity:.75;">%s</span></th>' % (ds[5:], ssm.WD_CN[d.weekday()][1])
    h1 += '</tr>'
    rows_html = []

    def _person_meta(p):
        lv = ("·" + (p.get("nurse_level") or "")) if p.get("nurse_level") else ""
        sf = "·手术跟台" if ssm.is_surgery_follow(p) else ""
        return "%s<br><span style=\"font-weight:400;font-size:9.5px;color:#b9aecb;\">%s·%s%s%s</span>" % (
            esc(p["name"]), esc(p.get("category") or ""), esc(p.get("title") or ""), esc(lv), esc(sf))

    def _cell_html(p, ds):
        key = (p["id"], ds)
        cell = eff.get(key) or {"am": ssm.C_DEFAULT, "pm": ssm.C_DEFAULT, "night": ""}
        bands = _ss_cell_bands(cell)
        cats = set(c for _, c in bands)
        # tooltip
        if cell.get("unavailable"):
            e = cell.get("entry") or {}
            tip = "%s｜%s｜%s（%s，%s~%s）" % (p["name"], e.get("label") or "休假", e.get("reason") or "", e.get("source") or "", e.get("start_date") or "", e.get("end_date") or "")
            status_txt = "不可排班：%s" % (e.get("reason") or e.get("label") or "")
        else:
            am, pm, night = cell.get("am") or "", cell.get("pm") or "", cell.get("night") or ""
            if am == ssm.C_SURGERY_FOLLOW or pm == ssm.C_SURGERY_FOLLOW:
                tip = "%s｜班种：手术跟台（跟班）｜时段：按当日手术安排" % p["name"]
            elif am == ssm.C_TREATMENT or pm == ssm.C_TREATMENT:
                tip = "%s｜班种：治疗班（白班性质·上午集中输液/换药/拔管等治疗性操作，不顶 APN 班）｜时段：按治疗班执行" % p["name"]
            else:
                tip = "%s｜班种：上午 %s / 下午 %s / 夜间 %s｜时段：%s" % (
                    p["name"], am or "回病房/管床", pm or "回病房/管床", night or "无",
                    ("08:00–16:00" if (am == ssm.C_CLINIC or pm == ssm.C_CLINIC or am == ssm.C_FIRST or pm == ssm.C_FIRST) else "按班种执行"))
            status_txt = "规则校验正常"
        v = vmap.get(key)
        cls_extra = ""
        style_extra = ""
        if v is not None:
            cls_extra += " ssc-viol"
            if v.get("forced"):
                cls_extra += " ssc-forced"
                status_txt = "已强制保留：%s（%s）" % (v.get("forced_reason") or "", v.get("message") or "")
            else:
                status_txt = "违规：%s" % (v.get("message") or "")
        if selected is not None and tuple(selected) == key:
            cls_extra += " ssc-sel"
        if p.get("name") == ssm.TOTAL_RESIDENT_NAME and any(c in cats for c in ("first", "night")) and not cell.get("unavailable"):
            cls_extra += " ssc-total-seg"
        if highlight:
            if highlight not in cats:
                style_extra += "opacity:.22;"
            else:
                style_extra += "box-shadow: inset 0 0 0 2px #ffffff;"
        tip_full = tip + "｜规则校验：" + status_txt
        bands_html = ""
        for code, cat in bands:
            bcls = _ss_code_class(code)
            if len(bands) > 1 and code == bands[-1][0] and cat in ("night", "emerg") and cell.get("night") == code:
                bcls += " ss-nightband"
            bands_html += '<div class="ss-band %s" style="font-size:%dpx;">%s</div>' % (
                bcls, (12 if len(bands) == 1 else 10), esc(_ss_band_text(code)))
        return '<td><div class="ss-cellbox%s" style="%s"><div class="ss-cell-hover" data-tip="%s" title="%s">%s</div></div></td>' % (
            cls_extra, style_extra, esc(tip_full), esc(tip_full), bands_html), cats

    def _row_cell_style(cat):
        if not highlight:
            return ""
        return "box-shadow: inset 0 0 0 2px #ffffff;" if highlight == cat else "opacity:.22;"

    def _sl_row_html():
        sl_cells = ""
        for ds in dates:
            sl = (data.get("second_line") or {}).get(ds)
            nm = (sl or {}).get("name") or "—"
            tip = "备呼二线（副主任医师及以上·连续一周·24小时值班/听班）：%s %s" % (nm, (sl or {}).get("title") or "")
            sl_cells += '<td class="ss-c-second"><div class="ss-c-secondname" title="%s" style="%s">%s</div></td>' % (esc(tip), _row_cell_style("second"), esc(nm))
        return '<tr class="ss-pink-row"><td class="ss-namecol" style="background:#3a2a18;color:#ffc078;">备呼二线</td>%s</tr>' % sl_cells

    def _nb_row_html():
        nb_cells = ""
        for ds in dates:
            lst = (data.get("nurse_backup") or {}).get(ds) or []
            names = [x.get("name") or "—" for x in lst] or ["—"]
            nm = "、".join(names)
            metas = []
            for x in lst:
                m = " ".join(y for y in [(x.get("title") or ""), (x.get("nurse_level") or "")] if y)
                metas.append(("%s %s" % (x.get("name") or "", m)).strip())
            tip = "护理备班听班（每日 1 人，在家待命，突发呼叫返岗；不占个人行，不得与 APN 同日）：%s" % ("；".join(metas) if metas else "—")
            nb_cells += '<td class="ss-c-backup"><div class="ss-c-backupname" title="%s" style="%s">%s</div></td>' % (esc(tip), _row_cell_style("backup"), esc(nm))
        return '<tr class="ss-nurse-backup-row"><td class="ss-namecol" style="background:#26332d;color:#d7f0e3;">备班</td>%s</tr>' % nb_cells

    doctor_done = False
    for p in persons:
        if not ssm.is_surgery_follow(p) and p.get("category") != "医生" and not doctor_done:
            # 插入备呼二线独立行（粉底，显示当日二线姓名）与护理备班独立行（浅青，显示当日备班护士姓名）
            doctor_done = True
            rows_html.append(_sl_row_html())
            rows_html.append(_nb_row_html())
        tds = ""
        for ds in dates:
            cell_html, _cats = _cell_html(p, ds)
            tds += cell_html
        rows_html.append('<tr><td class="ss-namecol">%s</td>%s</tr>' % (_person_meta(p), tds))
    if not doctor_done:
        rows_html.insert(0, _sl_row_html())
        rows_html.insert(1, _nb_row_html())

    support_html = ""
    supports = data.get("support_persons") or []
    if supports:
        sp_cells = "".join('<td>支援</td>' for _ in dates)
        for sp in supports:
            support_html += '<table class="ss-support-strip"><tr><td class="ss-namecol">支援中（不参与排班）：%s</td>%s</tr></table>' % (esc(sp["name"]), sp_cells)

    return support_html + '<div class="ss-grid-wrap"><table class="ss-grid">' + h1 + "".join(rows_html) + '</table></div>'


def _ss_flow_chain(flow, status):
    steps = [("可用性确认", bool(flow.get("availability_confirmed"))), ("固定班套入", bool(flow.get("fixed_applied"))),
             ("轮班生成", bool(flow.get("duty_generated"))), ("人工调整", bool(flow.get("duty_generated"))),
             ("发布确认", status == "published")]
    parts = []
    for i, (nm, done) in enumerate(steps, 1):
        cls = "flow-step" + (" ss-step-done" if done else "")
        parts.append('<div class="flow-step"><div class="flow-num">%d</div><div><div class="flow-title">%s</div><div class="flow-desc">%s</div></div></div>' % (
            i, esc(nm), "已完成" if done else "待完成"))
    return '<div class="flow-chain">' + '<div class="flow-arrow">→</div>'.join(parts) + '</div>'


def _ss_locate_cb(name, ds, pid_):
    ss["ss_edit_person"] = name
    ss["ss_edit_date"] = ds
    ss["ss_edit_slot"] = "全天"
    ss["ss_selected"] = (int(pid_ or 0), ds)
    ss["ss_highlight"] = ""


def _ss_leg_cb(cat):
    ss["ss_highlight"] = "" if ss.get("ss_highlight") == cat else cat


def _ss_card_cb(ckey):
    ss["ss_edit_person"] = ckey


def page_schedule():
    st.title("智能排班")
    show_flash()
    # 周期选择（双周 14 天，周一至周日；包含所有待处理缺口所在周期：历史/当前/未来）
    _periods_set = set(ssm.list_period_options(2))
    try:
        for _g in leave.list_gaps(status="待替班"):
            _gpk = _g.get("period_key") or _g.get("month") or ""
            if biweek.is_valid_period_key(_gpk):
                _periods_set.add(_gpk)
    except Exception:
        pass
    if biweek.is_valid_period_key(ss.get("ss_gap_focus_period") or ""):
        _periods_set.add(ss["ss_gap_focus_period"])
    _periods = sorted(_periods_set)
    if ss.get("ss_month_sel") not in _periods:
        ss["ss_month_sel"] = ssm.default_period()
    mc1, mc2, mc3 = st.columns([1.7, 2.1, 1.0])
    month = mc1.selectbox("排班周期（两周一排 · 14 天）", _periods, key="ss_month_sel",
                          format_func=lambda k: ssm.period_range(k))
    if ss.get("ss_gap_focus") and ss.get("ss_gap_focus_period") != month:
        ss["ss_gap_focus"] = None
        ss["ss_gap_focus_period"] = None
    data = ssm.get_grid(month)
    flow = data.get("flow") or ssm.get_flow_state(month)
    status = data.get("status")
    with mc2:
        html('<div style="margin-top:26px;">%s %s　%s</div>' % (
            badge(ssm.period_label(month), "blue"),
            badge("已发布" if status == "published" else ("草稿" if status == "draft" else "待生成"), "green" if status == "published" else "yellow"),
            badge("智能排班 · 双周 14 天 · 5 步流程", "blue")))
    with mc3:
        st.write("")
        if data["cells"]:
            export_button(pd.DataFrame(ssm.export_rows(month)), "智能排班表_双周_%s.csv" % month, "btn_ss_export_top")
    html(_ss_flow_chain(flow, status))
    # v0.61：审核中心携带 period_key + 缺口 ID 直达 → 自动进入对应周期并定位缺口卡片
    _focus_gid = ss.get("ss_gap_focus")
    if _focus_gid:
        _fg = leave.get_gap(_focus_gid)
        if _fg and _fg.get("status") == "待替班" and ((_fg.get("period_key") or "") == month or (_fg.get("month") or "") == month):
            _fgpk = _fg.get("period_key") or month
            html('<div class="warn-box" id="ss-gap-focus"><b>已定位待替班缺口 #%d：</b>%s · %s %s（%s，双周周期 %s；当前周期 %s）</div>' % (
                _fg["id"], esc(_fg.get("person_name") or ""), rules.fmt_md(_fg.get("gap_date") or ""),
                esc(rules.shift_label(_fg.get("shift"))), esc(_fg.get("group_name") or ""),
                esc(ssm.period_range(_fgpk)), esc(ssm.period_range(month))))
            if st.button("取消缺口定位", key="btn_ss_gap_focus_clear"):
                ss["ss_gap_focus"] = None
                ss["ss_gap_focus_period"] = None
                st.rerun()
            _render_gap_card(_fg, rules.get_config(), prefix="bw")
        else:
            ss["ss_gap_focus"] = None
            ss["ss_gap_focus_period"] = None
    _can_manage = is_approver() or can_schedule_any()
    _is_appr = is_approver()

    # ---- 排班设置 / 规则配置 ----
    with st.expander("固定班设置（门诊 / 手术日 / 教学）", expanded=False):
        if not _is_appr:
            html('<div class="info-box">排班设置由审核人（科主任 / 护士长）维护；当前为只读展示。</div>')
        _tabs = st.tabs(["固定门诊（半天）", "手术日（医疗组）", "教学活动"])
        with _tabs[0]:
            _cl = ssm.list_clinics()
            if _cl:
                _rows = "".join("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
                    esc(c["person_name"]), esc(c["weekday_label"]), esc(c["half_day"]), esc(c.get("group_name") or ""),
                    (('<span class="small-note">%s</span>' % ("") ))) for c in _cl)
                _del_btns = []
                for c in _cl:
                    if _is_appr:
                        if st.button("删除：%s %s %s" % (c["person_name"], c["weekday_label"], c["half_day"]),
                                     key="btn_ss_clinic_del_%d" % c["id"]):
                            _r = ssm.delete_clinic(c["id"], op())
                            set_flash("success" if _r.get("ok") else "error", "已删除固定门诊并留痕。" if _r.get("ok") else (_r.get("msg") or "失败"))
                            st.rerun()
                html('<table class="simple"><tr><th>医生</th><th>星期</th><th>时段</th><th>组别</th></tr>%s</table>' % _rows)
            else:
                st.caption("暂无固定门诊。")
            if _is_appr:
                rc1, rc2, rc3, rc4 = st.columns([1.3, 1.0, 1.0, 1.0])
                _doc_names = [p["name"] for p in db.get_persons() if p.get("category") == "医生" and p.get("status") == "在岗"]
                _rp = rc1.selectbox("医生", _doc_names, key="ss_clinic_person")
                _rw = rc2.selectbox("星期", list(range(7)), format_func=lambda x: ssm.WD_CN[x], key="ss_clinic_wd")
                _rh = rc3.selectbox("时段", ["上午", "下午", "全天"], key="ss_clinic_half")
                rc4.write(""); rc4.write("")
                if rc4.button("新增固定门诊", key="btn_ss_clinic_add", use_container_width=True):
                    _pp = db.get_person_by_name(_rp)
                    _r = ssm.add_clinic(_pp["id"] if _pp else 0, _rw, _rh, op())
                    set_flash("success" if _r.get("ok") else "error", "已新增固定门诊并留痕。" if _r.get("ok") else (_r.get("msg") or "失败"))
                    st.rerun()
        with _tabs[1]:
            _sg = ssm.list_surgeries()
            if _sg:
                _rows = "".join("<tr><td>%s</td><td>%s</td></tr>" % (esc(s["group_name"]), esc(s["weekday_label"])) for s in _sg)
                html('<table class="simple"><tr><th>医疗组</th><th>手术日</th></tr>%s</table>' % _rows)
                if _is_appr:
                    for s in _sg:
                        if st.button("删除：%s %s" % (s["group_name"], s["weekday_label"]), key="btn_ss_surgery_del_%d" % s["id"]):
                            _r = ssm.delete_surgery(s["id"], op())
                            set_flash("success" if _r.get("ok") else "error", "已删除手术日模板并留痕。" if _r.get("ok") else (_r.get("msg") or "失败"))
                            st.rerun()
            else:
                st.caption("暂无手术日模板。")
            if _is_appr:
                sc1, sc2, sc3 = st.columns([1.2, 1.2, 1.0])
                _sgp = sc1.selectbox("医疗组", ["医疗一组", "医疗二组"], key="ss_surgery_group")
                _swd = sc2.selectbox("星期", list(range(7)), format_func=lambda x: ssm.WD_CN[x], key="ss_surgery_wd")
                sc3.write(""); sc3.write("")
                if sc3.button("新增手术日模板", key="btn_ss_surgery_add", use_container_width=True):
                    _r = ssm.add_surgery(_sgp, _swd, op())
                    set_flash("success" if _r.get("ok") else "error", "已新增手术日模板并留痕。" if _r.get("ok") else (_r.get("msg") or "失败"))
                    st.rerun()
        with _tabs[2]:
            _teach = ssm.list_teaching_activities()
            if _teach:
                _rows = "".join("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%.1f</td></tr>" % (
                    esc(t.get("name") or ""), esc(ssm.WD_CN[int(t.get("weekday") or 0)]), esc(t.get("half_day") or ""),
                    esc(t.get("time_label") or ""), esc(t.get("host_name") or ""), esc(t.get("participants") or ""), float(t.get("hours") or 0)) for t in _teach)
                html('<table class="simple"><tr><th>教学活动</th><th>星期</th><th>时段</th><th>时间</th><th>主持/主讲</th><th>参加人员</th><th>课时</th></tr>%s</table>' % _rows)
                if _is_appr:
                    for t in _teach:
                        if st.button("删除教学活动：%s %s %s" % (t.get("name") or "", ssm.WD_CN[int(t.get("weekday") or 0)], t.get("half_day") or ""),
                                     key="btn_ss_teach_del_%d" % t["id"]):
                            _r = ssm.delete_teaching_activity(t["id"], op())
                            set_flash("success" if _r.get("ok") else "error", "已删除教学活动模板并留痕。" if _r.get("ok") else (_r.get("msg") or "失败"))
                            st.rerun()
            else:
                st.caption("暂无教学活动模板。")
            if _is_appr:
                tc1, tc2, tc3, tc4 = st.columns([1.3, 1.0, 1.0, 1.2])
                _tname = tc1.text_input("教学活动名称", key="ss_teach_name", placeholder="例如：疑难病例讨论")
                _twd = tc2.selectbox("星期", list(range(7)), format_func=lambda x: ssm.WD_CN[x], key="ss_teach_wd")
                _thalf = tc3.selectbox("时段", ["上午", "下午", "全天"], key="ss_teach_half")
                _thost = tc4.text_input("主持/主讲", key="ss_teach_host", placeholder="例如：陈志远 / 轮流主讲")
                tc5, tc6, tc7, tc8 = st.columns([1.6, 1.1, 1.6, 1.1])
                _ttime = tc5.text_input("时间说明", key="ss_teach_time", placeholder="例如：16:00 / 晨会 15 分钟")
                _thours = tc6.number_input("课时", min_value=0.5, max_value=8.0, value=1.0, step=0.5, format="%.1f", key="ss_teach_hours")
                _tpart = tc7.text_input("参加人员", key="ss_teach_part", placeholder="例如：全体住院医")
                tc8.write(""); tc8.write("")
                if tc8.button("新增教学活动", key="btn_ss_teach_add", use_container_width=True):
                    _r = ssm.add_teaching_activity({"name": _tname, "weekday": _twd, "half_day": _thalf, "time_label": _ttime,
                                                    "host_name": _thost, "participants": _tpart, "hours": _thours}, op())
                    set_flash("success" if _r.get("ok") else "error", "已新增教学活动模板并留痕。" if _r.get("ok") else (_r.get("msg") or "失败"))
                    st.rerun()

    with st.expander("规则配置（保存后重新生成生效）", expanded=False):
        _cfg = ssm.get_config()
        with st.form("ss_rule_form"):
            q1, q2, q3 = st.columns(3)
            f_streak = q1.number_input("连续夜班上限（个，默认 2）", min_value=1, max_value=7, value=int(_cfg.get("max_night_streak", 2)), step=1, key="rc_streak")
            f_hours = q2.number_input("周工时上限（小时，默认 50）", min_value=24, max_value=84, value=int(_cfg.get("weekly_hours_limit", 50)), step=1, key="rc_hours")
            f_sl = q3.number_input("二线轮值间隔（周，默认每人间隔 ≥2 周再轮）", min_value=1, max_value=8, value=int(_cfg.get("second_line_interval_weeks", 2)), step=1, key="ss_rule_sl")
            q4, q5, q6 = st.columns(3)
            f_crd = q4.number_input("总住院连续在院天数（默认 5 天）", min_value=1, max_value=7, value=int(_cfg.get("chief_resident_days", 5)), step=1, key="ss_rule_cr_days")
            f_crr = q5.selectbox("总住院休息日（默认周六）", list(range(7)), index=int(_cfg.get("chief_resident_rest_weekday", 5)) % 7,
                                 format_func=lambda x: ssm.WD_CN[x], key="ss_rule_cr_rest")
            f_rest = q6.checkbox("夜班后强制休 24 小时", value=bool(_cfg.get("rest_after_night", True)), key="rc_rest")
            q7, q8, q9 = st.columns(3)
            f_sun = q7.checkbox("孙晓萌不单独值夜班/急诊一线，须有二线听班", value=bool(_cfg.get("sun_needs_second_line", True)), key="rc_sun")
            f_n2 = q8.checkbox("护理每组每班至少 1 名 N2 及以上在岗（每日 A/P/N/T 合计每组≥1 名 N2+）", value=bool(_cfg.get("n2_daily_coverage", True)), key="rc_n2")
            f_n0 = q9.checkbox("徐丽丽（N0）大夜须同组 N2 以上带教", value=bool(_cfg.get("n0_night_needs_n2", True)), key="rc_n0")
            q10, q11, q12 = st.columns(3)
            f_mutex = q10.checkbox("门诊 / 手术 / 教学互斥校验", value=bool(_cfg.get("surgery_clinic_mutex", True)), key="rc_mutex")
            f_att_late = q11.number_input("上班迟到阈值（分钟，默认 15）", min_value=1, max_value=60, value=int(_cfg.get("att_late_threshold", 15)), step=1, key="rc_att_late")
            f_att_early = q12.number_input("下班早退阈值（分钟，默认 15）", min_value=1, max_value=60, value=int(_cfg.get("att_early_threshold", 15)), step=1, key="rc_att_early")
            q13, q14, q15 = st.columns(3)
            f_marriage = q13.number_input("婚假天数（一次性，默认 15 天，可按属地政策调整）", min_value=0, max_value=60, value=int(_cfg.get("leave_marriage_days", 15)), step=1, key="rc_marriage_days")
            f_parental = q14.number_input("育儿假每孩每年天数（默认 10 天，参数可调）", min_value=0, max_value=60, value=int(_cfg.get("leave_parental_days_per_child", 10)), step=1, key="rc_parental_days")
            f_parental_age = q15.number_input("育儿假子女年龄上限（周岁，默认 3）", min_value=1, max_value=18, value=int(_cfg.get("leave_parental_child_age_max", 3)), step=1, key="rc_parental_age")
            q16, q17, q18 = st.columns(3)
            f_treat = q16.number_input("每日治疗班人数（1–2 人，白班性质治疗操作）", min_value=1, max_value=2, value=int(_cfg.get("nurse_treatment_daily_count", 1)), step=1, key="ss_rule_treat")
            f_nb = q17.number_input("每日备班人数（默认 1 人，在家待命呼叫返岗）", min_value=1, max_value=3, value=int(_cfg.get("nurse_backup_daily_count", 1)), step=1, key="ss_rule_nb")
            _saved = st.form_submit_button("保存规则配置")
            if _saved:
                _res = ssm.update_config({
                    "max_night_streak": f_streak, "weekly_hours_limit": f_hours, "second_line_interval_weeks": f_sl,
                    "chief_resident_days": f_crd, "chief_resident_rest_weekday": f_crr,
                    "rest_after_night": f_rest, "sun_needs_second_line": f_sun,
                    "n2_daily_coverage": f_n2, "n0_night_needs_n2": f_n0, "surgery_clinic_mutex": f_mutex,
                    "att_late_threshold": f_att_late, "att_early_threshold": f_att_early,
                    "leave_marriage_days": f_marriage, "leave_parental_days_per_child": f_parental,
                    "leave_parental_child_age_max": f_parental_age,
                    "nurse_treatment_daily_count": f_treat, "nurse_backup_daily_count": f_nb,
                }, op())
                if _res.get("ok"):
                    _msg = "规则配置已保存并留痕（变更 %d 项）；请回到第 3 步重新生成草稿使排班新规则生效。" % len(_res.get("changes") or [])
                    if int(f_att_late) != int(_cfg.get("att_late_threshold", 15)) or int(f_att_early) != int(_cfg.get("att_early_threshold", 15)):
                        try:
                            attendance.rejudge_month(db.current_month(), op(), log=True)
                            _msg += "已按新阈值重算当月考勤判定。"
                        except Exception:
                            pass
                    set_flash("success", _msg)
                else:
                    set_flash("error", _res.get("msg") or "保存失败")
                st.rerun()

    # ---- 第 1 步：可用性确认 ----
    st.divider()
    st.markdown("### 第 1 步 可用性确认")
    _ents = data.get("availability") or ssm.availability_entries(month)
    _cnt_y = len(_ents)
    html('<div class="info-box">排班周期：<b>%s ~ %s</b>。不可用/不排班清单共 <b>%d</b> 条（读取请休假已批准假期、公务外出登记、派遣支援派出/支援中状态）。</div>' % (
        data["dates"][0] if data["dates"] else month, data["dates"][-1] if data["dates"] else month, _cnt_y))
    if _ents:
        _arows = "".join('<tr><td>%s</td><td>%s · %s</td><td>%s</td><td>%s</td><td>%s ~ %s（%d 天）</td><td>%s</td></tr>' % (
            esc(e["person_name"]), esc(e.get("category") or ""), esc(e.get("group_name") or ""),
            badge(e.get("label") or "休假", "yellow" if e.get("label") in ("年假", "育儿") else ("blue" if e.get("label") == "外出" else "grey")),
            esc(e.get("reason") or ""), esc(e.get("start_date") or ""), esc(e.get("end_date") or ""), int(e.get("days") or 0),
            esc(e.get("source") or "")) for e in _ents)
        html('<table class="simple"><tr><th>姓名</th><th>类别 · 组别</th><th>类型</th><th>原因</th><th>不可排班时段</th><th>来源</th></tr>%s</table>' % _arows)
        _labels = [e.get("label") for e in _ents]
        for _lab, _need in (("年假", "年假"), ("外出", "外出"), ("育儿", "育儿"), ("支援", "支援")):
            if _need not in _labels:
                html('<div class="warn-box">提示：预置「%s」类可用性未出现在本周期清单中，请检查请假/外出/支援登记。</div>' % esc(_lab))
    else:
        html('<div class="ok-box">本周期没有不可用人员登记。</div>')
    _a1, _a2 = st.columns([1.5, 2.5])
    if int(flow.get("availability_confirmed") or 0):
        with _a1:
            html('<div class="ok-box">已确认可用性（%s · %s），可进入第 2 步。</div>' % (esc(flow.get("availability_confirmed_by") or "—"), esc(flow.get("availability_confirmed_at") or "—")))
    elif _can_manage:
        if _a1.button("确认人员可用性并进入第 2 步", type="primary", key="btn_ss_avail_confirm", use_container_width=True):
            _res = ssm.confirm_availability(month, op())
            set_flash("success", "已确认人员可用性：不可排班 %d 条；进入第 2 步固定班套入。" % _res.get("count", 0))
            st.rerun()
    else:
        _a1.caption("可用性确认由排班负责人（科主任 / 护士长 / 授权排班人）办理。")
    with st.expander("临时调整：新增公务外出 / 长期状态登记（未确认前可调整，已发布后可触发调班）", expanded=False):
        if _is_appr:
            _opts_p = [p["name"] for p in db.get_persons() if p.get("status") == "在岗"]
            ac1, ac2, ac3, ac4 = st.columns([1.2, 1.1, 1.1, 1.1])
            _ao_p = ac1.selectbox("人员", _opts_p, key="ss_avail_out_person")
            _ao_t = ac2.selectbox("外出类型", ["外出开会", "外出学习", "公务出差", "其他公务外出"], key="ss_avail_out_type")
            _mdates = [db.parse_date(x) for x in data["dates"]]
            _ao_s = ac3.date_input("开始日期", value=_mdates[0] if _mdates else date.today(), key="ss_avail_out_start")
            _ao_e = ac4.date_input("结束日期", value=_mdates[0] if _mdates else date.today(), key="ss_avail_out_end")
            _ao_d = st.text_input("外出说明（可选）", key="ss_avail_out_detail")
            if st.button("登记公务外出", key="btn_ss_avail_out_add"):
                _pp = db.get_person_by_name(_ao_p)
                _or = ssm.add_outing_record(_pp["id"] if _pp else 0, _ao_t, _ao_s, _ao_e, _ao_d, op())
                if _or.get("ok"):
                    set_flash("success", "已登记公务外出：%s %s~%s；冲突 %d 处，生成待替班缺口 %d 个。" % (
                        _ao_p, _ao_s.isoformat(), _ao_e.isoformat(), len(_or.get("conflicts") or []), int(_or.get("gaps") or 0)))
                    if not status == "published":
                        ssm._set_flow(month, availability_confirmed=0, fixed_applied=0, duty_generated=0, step=1)
                    st.rerun()
                else:
                    set_flash("error", _or.get("msg") or "登记失败")
                    st.rerun()
        else:
            html('<div class="info-box">公务外出登记由审核人办理。</div>')

    # ---- 第 2 步：固定班套入 ----
    st.divider()
    st.markdown("### 第 2 步 固定班套入")
    _fs = data.get("fixed_summary") or {}
    _cl0 = ssm.list_clinics(); _sg0 = ssm.list_surgeries(); _tg0 = ssm.list_teaching_activities()
    html('<div class="small-note">固定班：门诊 %d · 手术日 %d · 教学 %d（可在上方「固定班设置」维护）</div>' % (
        len(_cl0), len(_sg0), len(_tg0)))
    _fprep = ssm._prepare_fixed(month) if _cl0 or _sg0 or _tg0 else {"fixed_summary": {"clinics": [], "surgeries": [], "teachings": []}, "notices": []}
    _fsum = _fprep["fixed_summary"]
    _f1, _f2 = st.columns(2)
    with _f1:
        _c_txt = "；".join("%s %s%s" % (c["person_name"], c["weekday_label"], c["half_day"]) for c in _fsum.get("clinics") or []) or "无"
        _s_txt = "；".join("%s %s" % (s["group_name"], s["weekday_label"]) for s in _fsum.get("surgeries") or []) or "无"
        html('<div class="ss-setting-box"><b>固定门诊（半天）</b><div class="small-note">%s</div><b>手术日（按医疗组）</b><div class="small-note">%s</div></div>' % (esc(_c_txt), esc(_s_txt)))
    with _f2:
        _t_txt = "；".join("%s %s%s%s" % (t.get("name") or "", t["weekday_label"], ("·" + t.get("time_label") or "") if t.get("time_label") else "", " " + t.get("half_day") or "") for t in _fsum.get("teachings") or []) or "无"
        html('<div class="ss-setting-box"><b>教学活动</b><div class="small-note">%s</div></div>' % esc(_t_txt))
    if not int(flow.get("availability_confirmed") or 0):
        html('<div class="info-box">请先完成第 1 步：可用性确认，再套入固定班。</div>')
    elif status == "published":
        html('<div class="info-box">本周期排班已发布：固定班已套入，不可重新套入（如需改班请用第 4 步人工调整/调班申请并留痕）。</div>')
    elif _can_manage:
        if st.button("套入固定班模板（门诊 / 手术日 / 教学 / 总住院固定段）", type="primary", key="btn_ss_fixed_apply"):
            _rf = ssm.apply_fixed_layer(month, op())
            if _rf.get("ok"):
                _fsm = _rf.get("fixed_summary") or {}
                set_flash("success", "已套入固定班：门诊班 %d 条、手术日 %d 条、教学活动 %d 条；已生成固定班底稿，请进入第 3 步生成轮班草稿。" % (
                    len(_fsm.get("clinics") or []), len(_fsm.get("surgeries") or []), len(_fsm.get("teachings") or [])))
            else:
                set_flash("error", _rf.get("msg") or "套入失败")
            st.rerun()
    if int(flow.get("fixed_applied") or 0):
        html('<div class="ok-box">固定班已套入（%s · %s）。总住院（赵子豪）固定段已按规则生成：周一至周五「一线」+ 周日至周四「夜班」、周六强制休息（深色边框高亮）。</div>' % (
            esc(flow.get("fixed_by") or "—"), esc(flow.get("fixed_at") or "—")))
    for n in _fprep.get("notices") or []:
        html('<div class="warn-box"><b>教学互斥提示：</b>%s</div>' % esc(n.get("message") or ""))

    # ---- 第 3 步：轮班生成 ----
    st.divider()
    st.markdown("### 第 3 步 轮班生成")
    if not int(flow.get("fixed_applied") or 0):
        html('<div class="info-box">请先完成第 2 步：固定班套入。</div>')
    elif status == "published":
        html('<div class="info-box">本周期排班已发布，不可重新生成草稿。</div>')
    elif _can_manage:
        if st.button("生成轮班草稿（含 3 处预设违规演示）", type="primary", key="btn_ss_rotate_generate"):
            _rg = ssm.generate_rotation(month, op())
            if _rg.get("ok"):
                set_flash("success", "已生成轮班草稿：违规 %d 处（含 3 处预设演示点：①杨柳连续大夜 ②徐丽丽单独大夜无带教 ③郑凯文手术日与门诊冲突）。" % len(_rg.get("violations") or []))
            else:
                set_flash("error", _rg.get("msg") or "生成失败")
            st.rerun()
    _val = ssm.validate_month(month) if data["cells"] else {"violations": [], "notices": []}
    _vs = _val.get("violations") or []
    _ns = _val.get("notices") or []
    if data["cells"]:
        _unf = [v for v in _vs if not v.get("forced")]
        _frc = [v for v in _vs if v.get("forced")]
        html('<div style="margin:6px 0 4px 0;font-size:14px;">当前校验：违规 <b style="color:#ff7b8b;">%d</b> 处（未处理 %d / 已强制 %d）；教学互斥提示 %d 项。</div>' % (
            len(_vs), len(_unf), len(_frc), len(_ns)))
        for i, v in enumerate(_vs):
            _cls = "card" + (" card-ok" if v.get("forced") else " card-danger")
            _tag = badge("已强制", "yellow") if v.get("forced") else badge("未处理", "red")
            _vclass = v.get("class") or rules.rule_class(v.get("rule"))
            _class_badge = badge("硬约束" if _vclass == rules.RULE_CLASS_HARD else _vclass, "red" if _vclass == rules.RULE_CLASS_HARD else "yellow")
            _extra = ('<div class="small-note">强制理由：%s（%s）</div>' % (esc(v.get("forced_reason") or ""), esc(v.get("forced_by") or ""))) if v.get("forced") else ""
            _cc1, _cc2 = st.columns([5.0, 1.35])
            with _cc1:
                html('<div class="%s" style="border-left:4px solid %s;"><b>%s %s %s</b>　%s　%s<br/><span style="font-size:13px;">%s</span>%s</div>' % (
                    _cls, ("#ffb347" if v.get("forced") else "#ff4d5e"), _class_badge, _tag, esc(v.get("rule_name") or ""), esc(v.get("person_name") or ""),
                    esc("、".join(rules.fmt_md(x) for x in (v.get("dates") or []))), esc(v.get("message") or ""), _extra))
            with _cc2:
                _pid_v = v.get("person_id")
                _ds_v = v.get("date") or ((v.get("dates") or [""])[0])
                if _pid_v is not None:
                    st.button("点击定位", key="btn_ss_viol_loc_%d" % i, on_click=_ss_locate_cb,
                              args=(v.get("person_name") or "", _ds_v, _pid_v), use_container_width=True)
        _softs = _val.get("soft_violations") or []
        if _softs:
            _soft_html = "<br/>".join("· %s" % esc(x.get("message") or "") for x in _softs[:8])
            html('<div class="info-box"><b>软约束提醒 %d 项（不阻断发布，仅作提醒）：</b><br/>%s</div>' % (len(_softs), _soft_html))
        for j, n in enumerate(_ns):
            html('<div class="warn-box"><b>提示项（不阻断发布）· 教学冲突提示：</b>%s</div>' % esc(n.get("message") or ""))
    else:
        html('<div class="info-box">完成第 1~3 步后生成轮班草稿；校验将自动标红 3 处预设违规并支持点击定位。</div>')

    # ---- 第 4 步：人工调整 ----
    st.divider()
    st.markdown("### 第 4 步 人工调整")
    if not data["cells"]:
        html('<div class="info-box">生成轮班草稿后可在此人工调整排班。</div>')
    else:
        _av_entries = data.get("availability") or []
        if _av_entries:
            _grey_txt = "；".join("%s %s（%s %s~%s）" % (e["person_name"], e.get("label") or "休假", e.get("reason") or "",
                                                       (e.get("start_date") or "")[5:], (e.get("end_date") or "")[5:]) for e in _av_entries)
            html('<div class="ss-unavail-grey"><b>已休假 / 外出 / 支援人员（灰显，不可排班，已注明原因）：</b>%s</div>' % esc(_grey_txt))
        _in_names = [p["name"] for p in data["in_pool"]]
        _fdates = data["dates"]
        if ss.get("ss_edit_person") not in _in_names:
            ss["ss_edit_person"] = _in_names[0] if _in_names else ""
        if ss.get("ss_edit_date") not in _fdates:
            ss["ss_edit_date"] = _fdates[0] if _fdates else ""
        _slots = ["上午", "下午", "夜间", "全天"]
        if ss.get("ss_edit_slot") not in _slots:
            ss["ss_edit_slot"] = "全天"
        _sel_p = next((p for p in data["in_pool"] if p["name"] == ss.get("ss_edit_person")), data["in_pool"][0] if data["in_pool"] else None)
        _shift_opts = ssm.edit_shift_options(_sel_p["category"] if _sel_p else "医生", _sel_p).get(ss.get("ss_edit_slot"), ["默认"])
        if ss.get("ss_edit_shift") not in _shift_opts:
            ss["ss_edit_shift"] = _shift_opts[0]
        e1, e2, e3, e4 = st.columns([1.25, 1.15, 0.95, 1.25])
        _ep = e1.selectbox("人员", _in_names, key="ss_edit_person")
        _ed = e2.selectbox("日期", _fdates, key="ss_edit_date", format_func=lambda x: "%s（%s）" % (rules.fmt_md(x), ssm.WD_CN[db.parse_date(x).weekday()]))
        _es = e3.selectbox("时段（半天粒度）", _slots, key="ss_edit_slot")
        _psel = next((p for p in data["in_pool"] if p["name"] == _ep), None)
        _new_opts = ssm.edit_shift_options(_psel["category"] if _psel else "医生", _psel).get(_es, ["默认"])
        if ss.get("ss_edit_shift") not in _new_opts:
            ss["ss_edit_shift"] = _new_opts[0]
        _en = e4.selectbox("新班次", _new_opts, key="ss_edit_shift")
        # 可用性灰显提示
        _sel_av = next((e for e in _av_entries if e["person_id"] == (_psel["id"] if _psel else 0) and _ed in (e.get("overlap_dates") or [])), None)
        if _sel_av is not None:
            html('<div class="ss-unavail-grey"><b>灰显不可排班：</b>%s %s 当日为「%s」（%s，%s），已注明原因；请先调整/撤销登记后再排班。</div>' % (
                esc(_ep), esc(rules.fmt_md(_ed)), esc(_sel_av.get("label") or "休假"), esc(_sel_av.get("reason") or ""), esc(_sel_av.get("source") or "")))
        else:
            _pv = ssm.preview_edit(month, _psel["id"] if _psel else 0, _ed, _es, _en) if _psel else {"ok": False, "msg": "无人员"}
            if not _pv.get("ok"):
                html('<div class="info-box">%s</div>' % esc(_pv.get("msg") or "无法预览"))
            elif not _pv.get("relevant"):
                html('<div class="ok-box">实时校验通过：%s %s %s：%s → %s；无新增违规。</div>' % (
                    esc(_ep), esc(rules.fmt_md(_ed)), esc(_es), esc(_pv.get("old") or "—"), esc(_en)))
                if st.button("保存修改（校验通过）", type="primary", key="btn_ss_edit_save"):
                    _er = ssm.apply_edit(month, _psel["id"], _ed, _es, _en, op(), forced=False)
                    if _er.get("ok"):
                        set_flash("success", "已保存人工调整：%s %s %s %s → %s（已留痕）。" % (_ep, rules.fmt_md(_ed), _es, _er.get("old"), _en))
                    else:
                        set_flash("error", _er.get("msg") or "保存失败")
                    st.rerun()
            else:
                _vmsg = "；".join(v.get("message") or "" for v in _pv["relevant"][:5])
                html('<div class="warn-box"><b>实时校验（黄字警告）：</b>修改后将新增/涉及 %d 处违规：%s</div>' % (
                    len(_pv["relevant"]), esc(_vmsg)))
                _frz = st.text_input("强制排班理由（必填，将留痕）", key="ss_force_reason", placeholder="例如：科室研究决定，周末应急调整")
                if st.button("强制排班（填写理由后生效并留痕）", type="primary", key="btn_ss_edit_force"):
                    if not (_frz or "").strip():
                        set_flash("error", "强制排班必须填写理由。")
                    else:
                        _er = ssm.apply_edit(month, _psel["id"], _ed, _es, _en, op(), forced=True, reason=_frz.strip())
                        if _er.get("ok"):
                            set_flash("success", "已强制排班并留痕：%s %s %s %s → %s（理由：%s）。" % (
                                _ep, rules.fmt_md(_ed), _es, _er.get("old"), _en, _frz.strip()))
                            clear_widget_state("ss_force_reason")
                        else:
                            set_flash("error", _er.get("msg") or "强制排班失败")
                    st.rerun()
        if ss.get("ss_selected"):
            _spid, _sds = ss.get("ss_selected")
            _spn = next((p["name"] for p in data["persons"] if p["id"] == _spid), "—")
            html('<div class="small-note">已定位格子：<b>%s</b> %s（可在上方调整控件直接改班；网格中该格高亮显示）。</div>' % (esc(_spn), esc(rules.fmt_md(_sds))))
        # 人工调整留痕
        st.markdown("#### 人工调整留痕（谁 / 何时 / 原值→新值 / 理由）")
        _all_logs = db.get_logs(module="排班")
        _mod_logs = [l for l in _all_logs if (l.get("action") or "") in ("排班人工调整", "排班人工调整（强制）", "调班申请（双人互换）", "调班申请（双人互换·强制）")
                     and month in (l.get("target") or "")]
        if not _mod_logs:
            st.caption("本周期暂无人工调整 / 调班留痕。")
        else:
            for _l in _mod_logs[:12]:
                html('<div class="card" style="padding:7px 11px;margin-bottom:5px;"><b>%s</b> %s　%s　%s → <b>%s</b>　<span class="small-note">%s</span>%s<div class="small-note">%s</div></div>' % (
                    esc(_l.get("ts") or ""), badge("强制" if int(_l.get("forced") or 0) == 1 else "人工调整", "yellow" if int(_l.get("forced") or 0) == 1 else "green"),
                    esc(_l.get("operator") or ""), esc(_l.get("old_value") or ""), esc(_l.get("new_value") or ""),
                    esc(_l.get("target") or ""), ("　理由：" + esc(_l.get("reason") or "")) if _l.get("reason") else "",
                    esc(_l.get("detail") or "")))

    # ---- 第 5 步：发布与确认 ----
    st.divider()
    st.markdown("### 第 5 步 发布与确认")
    if not int(flow.get("duty_generated") or 0):
        html('<div class="info-box">请先完成第 3 步生成轮班草稿。</div>')
    elif status != "published":
        if _is_appr:
            _pub_val = ssm.validate_month(month)
            _pub_hard_unforced = [v for v in (_pub_val.get("violations") or []) if rules.is_hard_rule(v.get("rule")) and not v.get("forced")]
            _pub_hard_forced = [v for v in (_pub_val.get("violations") or []) if rules.is_hard_rule(v.get("rule")) and v.get("forced")]
            _pub_soft = _pub_val.get("soft_violations") or []
            html('<div class="small-note">规则分类：<b>硬约束</b>（夜班后休息、连续夜班上限、周工时、N2+ 覆盖、N0 带教、手术/门诊互斥等）未处理不得直接发布；确需强制发布须逐项填写理由、记录操作人/时间/违规明细并二次确认；<b>软约束</b>与<b>提示项</b>不阻断正常发布。</div>')
            if _pub_soft:
                html('<div class="info-box"><b>软约束提醒 %d 项（不阻断发布）：</b>%s</div>' % (
                    len(_pub_soft), "；".join(esc(x.get("message") or "") for x in _pub_soft[:6])))
            if _pub_hard_unforced:
                html('<div class="warn-box"><b>存在未处理硬违规 %d 项（禁止直接发布）：</b>请先在「第 4 步 人工调整」中逐项修正；如确需强制发布，必须逐项填写理由并二次确认（记录操作人、时间、违规明细）。<br/>%s</div>' % (
                    len(_pub_hard_unforced),
                    "<br/>".join("· [硬约束] %s %s：%s" % (
                        esc(v.get("rule_name") or v.get("rule") or ""), esc(v.get("person_name") or ""), esc(v.get("message") or "")) for v in _pub_hard_unforced[:12])))
                _pub_reasons = []
                for _i, _v in enumerate(_pub_hard_unforced):
                    _rv = st.text_input("第 %d 项硬违规强制发布理由（必填）：%s %s" % (
                        _i + 1, _v.get("rule_name") or _v.get("rule") or "", _v.get("person_name") or ""),
                        key="ss_pub_reason_%d" % _i,
                        placeholder="请填写该项违规的强制发布理由（将逐项留痕：操作人/时间/违规明细/理由）")
                    _pub_reasons.append(_rv)
                _pub_confirm = st.checkbox("二次确认：我已逐项核对上述硬违规明细并填写理由，确认强制发布（记录操作人、时间、违规明细与逐项理由）",
                                           key="ss_pub_confirm_force")
                if st.button("强制发布正式排班（逐项理由 + 二次确认）", type="primary", key="btn_ss_publish_force"):
                    _pr = ssm.force_publish_month(month, op(), _pub_reasons, confirm=bool(_pub_confirm))
                    if _pr.get("ok"):
                        set_flash("success", "已强制发布 %s 正式排班：硬违规 %d 项已逐项留痕理由并记录操作人/时间/违规明细；已推送 %d 人确认；软约束提醒 %d 项。" % (
                            month, _pr.get("forced", 0), _pr.get("persons", 0), _pr.get("soft_count", 0)))
                        clear_widget_state("ss_pub_confirm_force")
                        for _i in range(len(_pub_hard_unforced)):
                            clear_widget_state("ss_pub_reason_%d" % _i)
                    else:
                        set_flash("error", _pr.get("msg") or "强制发布失败")
                    st.rerun()
            elif _pub_hard_forced:
                _fdet = "<br/>".join("· [硬约束·已强制] %s %s：%s（理由：%s；%s）" % (
                    esc(v.get("rule_name") or ""), esc(v.get("person_name") or ""), esc(v.get("message") or ""),
                    esc(v.get("forced_reason") or ""), esc(v.get("forced_by") or "")) for v in _pub_hard_forced[:12])
                html('<div class="info-box"><b>已逐项强制留痕硬违规 %d 项：</b><br/>%s</div>' % (len(_pub_hard_forced), _fdet))
                _conf_existing = st.checkbox("二次确认：我已核对上述已强制硬违规明细与理由，确认发布", key="ss_pub_confirm_forced")
                if st.button("发布正式排班（锁定并推送全员确认）", type="primary", key="btn_ss_publish"):
                    _pr = ssm.publish_month(month, op(), confirm_forced=bool(_conf_existing))
                    if _pr.get("ok"):
                        set_flash("success", "已发布 %s 正式排班：已推送 %d 人确认；未处理硬违规 0 处、已强制 %d 处；软约束提醒 %d 项。" % (
                            month, _pr.get("persons", 0), _pr.get("forced", 0), _pr.get("soft_count", 0)))
                        clear_widget_state("ss_pub_confirm_forced")
                    else:
                        set_flash("error", _pr.get("msg") or "发布失败")
                    st.rerun()
            else:
                if st.button("发布正式排班（锁定并推送全员确认）", type="primary", key="btn_ss_publish"):
                    _pr = ssm.publish_month(month, op())
                    if _pr.get("ok"):
                        set_flash("success", "已发布 %s 正式排班：已推送 %d 人确认；未处理硬违规 0 处、已强制 %d 处；软约束提醒 %d 项。" % (
                            month, _pr.get("persons", 0), _pr.get("forced", 0), _pr.get("soft_count", 0)))
                    else:
                        set_flash("error", _pr.get("msg") or "发布失败")
                    st.rerun()
        else:
            html('<div class="info-box">正式排班发布由科主任 / 护士长办理。</div>')
    else:
        _cs = ssm.confirm_summary(month)
        html('<div class="info-box">%s 排班已发布：已确认 <b>%d</b> 人 · 未确认 <b>%d</b> 人（共 %d 人）。发布人：%s。</div>' % (
            esc(month), len(_cs["confirmed"]), len(_cs["pending"]), _cs["total"],
            esc((sch.get_month_meta(month) or {}).get("published_by") or "—")))
        _crows = "".join('<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % (
            esc(c["name"]), esc(c["category"]), esc(c.get("group_name") or ""),
            badge(c["status"], "green" if c["status"] == "已确认" else "yellow"), esc(c.get("updated_at") or "—")) for c in _cs["confs"])
        html('<table class="simple"><tr><th>姓名</th><th>类别</th><th>组别</th><th>状态</th><th>确认时间</th></tr>%s</table>' % _crows)
        _my_pid = int(ss.get("auth_person_id") or 0)
        _my_name = ss.get("auth_name") or ""
        _my_conf = next((c for c in _cs["confs"] if int(c["person_id"]) == _my_pid), None)
        if _my_conf is not None and _my_conf.get("status") != "已确认":
            if st.button("本人确认排班（%s）" % _my_name, type="primary", key="btn_ss_my_confirm"):
                ssm.confirm_own(month, _my_pid, op())
                set_flash("success", "已确认 %s 排班（%s）。" % (month, _my_name))
                st.rerun()
        if _is_appr:
            if st.button("一键提醒未确认人员", key="btn_ss_remind"):
                _rr = ssm.remind_unconfirmed(month, op())
                if _rr.get("count", 0) > 0:
                    set_flash("warning", "已一键提醒 %d 名未确认人员：%s（已留痕）" % (_rr.get("count", 0), "、".join(_rr.get("pending") or [])))
                else:
                    set_flash("success", "全部人员均已确认，无需提醒。")
                st.rerun()
        else:
            st.caption("一键提醒未确认人员由审核人办理。")
        if data["cells"]:
            export_button(pd.DataFrame(ssm.export_rows(month)), "智能排班表_%s.csv" % month, "btn_ss_export")

        # ---- 发布后联动（请假/替班、临时公务外出、调班申请、支援） ----
        st.markdown("#### 发布后闭环：请假/替班 · 临时公务外出 · 调班申请（双人互换） · 支援派出")
        _pgaps = [g for g in leave.list_gaps(status="待替班", month=month) if (g.get("scope") or "月度") in ("月度", "双周")]
        if _pgaps:
            _grows = "".join('<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % (
                esc(g.get("person_name") or ""), esc(rules.fmt_md(g.get("gap_date") or "")), esc(g.get("shift") or ""),
                esc(g.get("group_name") or ""), badge(g.get("status") or "待替班", "yellow")) for g in _pgaps[:20])
            html('<div class="warn-box"><b>发布后请假/外出冲突已生成待替班缺口（%d 个）：</b>由对应负责人确认替班后自动更新排班并重新校验规则（在当前页第4步/请休假页办理）。</div>' % len(_pgaps))
            html('<table class="simple"><tr><th>请假/外出人员</th><th>日期</th><th>班次</th><th>组别</th><th>状态</th></tr>%s</table>' % _grows)
        else:
            html('<div class="small-note">当前周期无待替班缺口；发布后请假/临时公务外出审批通过会自动检测冲突并生成缺口。</div>')
        if st.button("前往「请休假」办理请假审核 / 替班确认 →", key="btn_ss_goto_leave"):
            goto("请休假")

        with st.expander("临时公务外出登记（发布后登记 → 自动检测已排班次 → 冲突提醒 → 触发调班流程）", expanded=False):
            if _is_appr:
                _pnames = [p["name"] for p in data["in_pool"]]
                _mdates = [db.parse_date(x) for x in data["dates"]]
                u1, u2, u3, u4 = st.columns([1.2, 1.2, 1.1, 1.1])
                _up = u1.selectbox("人员", _pnames, key="ss_out_person")
                _ut = u2.selectbox("外出类型", ["外出开会", "外出学习", "公务出差", "其他公务外出"], key="ss_out_type")
                _us = u3.date_input("开始日期", value=_mdates[0] if _mdates else date.today(), key="ss_out_start")
                _ue = u4.date_input("结束日期", value=_mdates[0] if _mdates else date.today(), key="ss_out_end")
                _ud = st.text_input("外出说明（可选）", key="ss_out_detail")
                if st.button("登记临时公务外出（检测冲突）", key="btn_ss_outing_add"):
                    _upp = db.get_person_by_name(_up)
                    _or = ssm.add_outing_record(_upp["id"] if _upp else 0, _ut, _us, _ue, _ud, op())
                    if _or.get("ok"):
                        set_flash("success", "已登记临时公务外出：%s；检测到已排班冲突 %d 处，生成待替班缺口 %d 个，已触发调班流程。" % (
                            _up, len(_or.get("conflicts") or []), int(_or.get("gaps") or 0)))
                    else:
                        set_flash("error", _or.get("msg") or "登记失败")
                    st.rerun()
            else:
                html('<div class="info-box">临时公务外出登记由审核人办理。</div>')

        st.markdown("**调班申请（双人互换 + 自动合规校验；校验不过可强制并填理由留痕）**")
        if _is_appr:
            sw1, sw2, sw3 = st.columns([1.2, 1.2, 1.2])
            _pnames = [p["name"] for p in data["in_pool"]]
            if ss.get("ss_swap_a") not in _pnames:
                ss["ss_swap_a"] = _pnames[0] if _pnames else ""
            if ss.get("ss_swap_b") not in _pnames:
                ss["ss_swap_b"] = _pnames[1] if len(_pnames) > 1 else (_pnames[0] if _pnames else "")
            if ss.get("ss_swap_date") not in data["dates"]:
                ss["ss_swap_date"] = data["dates"][0] if data["dates"] else ""
            _sa = sw1.selectbox("甲方人员", _pnames, key="ss_swap_a")
            _sb = sw2.selectbox("乙方人员", _pnames, key="ss_swap_b")
            _sd = sw3.selectbox("互换日期", data["dates"], key="ss_swap_date", format_func=lambda x: "%s（%s）" % (rules.fmt_md(x), ssm.WD_CN[db.parse_date(x).weekday()]))
            _pa = next((p for p in data["in_pool"] if p["name"] == _sa), None)
            _pb = next((p for p in data["in_pool"] if p["name"] == _sb), None)
            _spv = ssm.preview_swap(month, _pa["id"] if _pa else 0, _pb["id"] if _pb else 0, _sd) if _pa and _pb else {"ok": False, "msg": "请选择人员"}
            if not _spv.get("ok"):
                html('<div class="info-box">%s</div>' % esc(_spv.get("msg") or "无法预览"))
            else:
                html('<div class="small-note">互换预览：%s 当日（%s/%s/%s） ⇄ %s 当日（%s/%s/%s）</div>' % (
                    esc(_sa), esc((_spv.get("old_a") or {}).get("am") or ""), esc((_spv.get("old_a") or {}).get("pm") or ""), esc((_spv.get("old_a") or {}).get("night") or "—"),
                    esc(_sb), esc((_spv.get("old_b") or {}).get("am") or ""), esc((_spv.get("old_b") or {}).get("pm") or ""), esc((_spv.get("old_b") or {}).get("night") or "—")))
                if not _spv.get("relevant"):
                    html('<div class="ok-box">自动合规校验通过：互换无新增违规。</div>')
                    if st.button("保存调班（校验通过）", type="primary", key="btn_ss_swap_save"):
                        _sr = ssm.apply_swap(month, _pa["id"], _pb["id"], _sd, op(), forced=False)
                        set_flash("success" if _sr.get("ok") else "error", ("已保存双人调班并留痕。" if _sr.get("ok") else (_sr.get("msg") or "调班失败")))
                        st.rerun()
                else:
                    html('<div class="warn-box"><b>自动合规校验警告：</b>互换后涉及 %d 处违规：%s</div>' % (
                        len(_spv["relevant"]), esc("；".join(v.get("message") or "" for v in _spv["relevant"][:5]))))
                    _swr = st.text_input("强制调班理由（必填，将留痕）", key="ss_swap_reason", placeholder="例如：应急调整，双方同意互换")
                    if st.button("强制调班（填写理由后生效并留痕）", type="primary", key="btn_ss_swap_force"):
                        if not (_swr or "").strip():
                            set_flash("error", "强制调班必须填写理由。")
                        else:
                            _sr = ssm.apply_swap(month, _pa["id"], _pb["id"], _sd, op(), forced=True, reason=_swr.strip())
                            if _sr.get("ok"):
                                set_flash("success", "已强制双人调班并留痕（理由：%s）。" % _swr.strip())
                                clear_widget_state("ss_swap_reason")
                            else:
                                set_flash("error", _sr.get("msg") or "调班失败")
                        st.rerun()
        else:
            html('<div class="info-box">调班申请审核确认由科主任 / 护士长办理。</div>')
        if data.get("support_persons"):
            html('<div class="small-note">支援中人员（%s）已自动退出排班池；派出/期满与人力不足预警请到「派遣支援」页办理。</div>' % esc("、".join(p["name"] for p in data["support_persons"])))

    # ---- 全彩色排班网格（HTML/CSS，图例在上方可点击高亮） ----
    st.divider()
    st.markdown("### 排班表（双周 14 天 · 两字简称）")
    if not data["cells"]:
        html('<div class="info-box">完成第 1~3 步后生成全彩色排班网格。</div>')
    else:
        st.markdown('<div class="ss-legend-title">图例（点击高亮对应类型格子；再次点击取消）：</div>', unsafe_allow_html=True)
        _hl = ss.get("ss_highlight") or ""
        with st.container(key="ss_legend_bar"):
            for _st in range(0, len(_SS_LEGEND), 6):
                _lrow = st.columns(6)
                for _idx, (_cat, _lab) in enumerate(_SS_LEGEND[_st:_st + 6]):
                    _lrow[_idx].button(_lab, key="ss_leg_%s" % _cat, on_click=_ss_leg_cb, args=(_cat,),
                                       type="primary" if _hl == _cat else "secondary", use_container_width=True)
        _g = ssm.get_grid(month) if not data.get("violations") and not data.get("effective") else data
        if not _g.get("effective"):
            _g = ssm.get_grid(month)
        _sel = ss.get("ss_selected")
        html(_ss_render_grid(_g, highlight=_hl, selected=_sel))


def _render_old_monthly_ui():
    months = sch.list_months()
    nm = db.next_month()
    label_map = {}
    month_labels = []
    for m in months:
        lb = "%s（%s）" % (m["month"], "已发布" if m["status"] == "published" else "草稿")
        label_map[m["month"]] = lb
        month_labels.append(lb)
    if not month_labels:
        st.info("暂无排班月份，请点击下方按钮生成。")
        if can_schedule_any() and st.button("一键生成下月草稿（%s）" % nm, type="primary", key="btn_gen_next_empty"):
            res = sch.generate_draft(nm, op())
            set_flash("success" if res["ok"] else "error", ("已生成 %s 排班草稿" % nm) if res["ok"] else res["msg"])
            st.rerun()
        return
    if ss.get("sched_month_sel") not in month_labels:
        if nm in label_map:
            ss["sched_month_sel"] = label_map[nm]
        elif db.current_month() in label_map:
            ss["sched_month_sel"] = label_map[db.current_month()]
        else:
            ss["sched_month_sel"] = month_labels[-1]
    c0, c1, c2 = st.columns([1.1, 1.7, 1.4])
    sel_label = c0.selectbox("排班月份", month_labels, key="sched_month_sel")
    month = sel_label.split("（")[0]
    meta = sch.get_month_meta(month)
    nm_status = sch.get_month_status(nm)
    with c1:
        if nm_status == "published":
            st.button("下月（%s）排班已发布，不可覆盖" % nm, disabled=True, key="btn_gen_next_dis", use_container_width=True)
        else:
            gen_label = ("重新生成下月草稿（%s）" if nm_status == "draft" else "一键生成下月草稿（%s）") % nm
            if not can_schedule_any():
                st.caption("普通人员无排班生成权限，仅可查看、确认本人排班与申请改班。")
            elif st.button(gen_label, type="primary", key="btn_gen_next", use_container_width=True):
                res = sch.generate_draft(nm, op())
                if res["ok"]:
                    info = res.get("preplan") or {}
                    preset_n = info.get("preset_effective", 3)
                    msg = "已%s %s 排班草稿（%d 条排班）；预设违规演示点生效 %d 处" % (
                        "替换" if res["replaced"] else "生成", nm, res["row_count"], preset_n)
                    if info.get("applied_count") or info.get("repairs_count"):
                        msg += "；排班智能体按事前登记规避 %d 人天，自动重排 %d 处，剩余违规 %d 处" % (
                            info.get("person_days", 0), info.get("repairs_count", 0), info.get("residual_violations", 0))
                    if int(info.get("preset_overridden") or 0) > 0:
                        msg += "（%d 个预设演示点已由事前登记优先置休）" % int(info["preset_overridden"])
                    set_flash("success", msg)
                    new_status = sch.get_month_status(nm)
                    set_widget_state("sched_month_sel", "%s（%s）" % (nm, "已发布" if new_status == "published" else "草稿"))
                    clear_widget_state("edit_person", "edit_date")
                    ss.pop("sched_anchor_note", None)
                else:
                    set_flash("error", res["msg"])
                st.rerun()
    with c2:
        if meta["status"] == "draft":
            if st.button("发布排班（草稿 → 已发布）", key="btn_publish_top", use_container_width=True):
                res = sch.publish_month(month, op())
                if res["ok"]:
                    set_flash("success", "%s 排班已发布：发布人 %s；仍有未处理违规 %d 处、已强制保留 %d 处；已推送 %d 人确认。" % (
                        month, op(), res["unresolved"], res["forced"], res["persons"]))
                else:
                    set_flash("error", res["msg"])
                st.rerun()
        else:
            st.caption("已发布 · 发布人 %s · %s" % (meta.get("published_by") or "—", meta.get("published_at") or "—"))

    vs = sch.get_violations(month)
    unforced = [v for v in vs if not v["forced"]]
    forced_vs = [v for v in vs if v["forced"]]
    month_status = meta["status"]
    html('<div style="margin:6px 0 4px 0;font-size:14.5px;">%s 当前月份 <b>%s</b>　%s　未处理违规 <b style="color:var(--danger-strong);">%d</b> 处　已强制 <b style="color:var(--amber-strong);">%d</b> 处</div>' % (
        badge("已发布", "green") if month_status == "published" else badge("草稿", "yellow"), month,
        badge("校验规则随规则配置实时生效", "blue"), len(unforced), len(forced_vs)))

    st.subheader("违规清单")
    if not vs:
        html('<div class="ok-box">校验通过：按当前规则配置，%s 排班无违规。</div>' % month)
    else:
        for i, v in enumerate(vs):
            cls = "viol-card viol-forced" if v["forced"] else "viol-card viol-unforced"
            tag = badge("已强制", "yellow") if v["forced"] else badge("未处理", "red")
            extra = ""
            if v["forced"]:
                extra = '<div style="font-size:12.5px;margin-top:4px;">强制理由：%s（%s，%s）</div>' % (
                    esc(v["forced_reason"]), esc(v["forced_by"]), esc(v["forced_at"]))
            cc = st.columns([8.6, 1.4])
            with cc[0]:
                who = esc(v["person_name"]) if v["person_id"] is not None else "护理组整体"
                html('<div class="%s">%s %s　<b>%s</b> · %s<br/><span style="font-size:13.5px;">%s</span>%s</div>' % (
                    cls, tag, badge(v["rule_name"], "yellow" if v["forced"] else "red"), who,
                    rules.fmt_md(v["date"]), esc(v["message"]), extra))
            with cc[1]:
                if st.button("定位修改", key="btn_locate_%d" % i, use_container_width=True):
                    if v["person_id"] is not None:
                        ss["edit_person"] = v["person_name"]
                    ss["edit_date"] = date_label(v["date"])
                    ss["sched_anchor_note"] = "已定位：%s · %s" % (
                        v["person_name"] if v["person_id"] is not None else "护理组整体", date_label(v["date"]))
                    st.rerun()

    st.subheader("手动改班（实时校验）")
    in_pool = [p for p in db.get_persons() if p["status"] == "在岗"]
    p_names = [p["name"] for p in in_pool]
    date_labels = [date_label(d.isoformat()) for d in db.month_dates(month)]
    if not p_names:
        st.info("当前没有在岗人员。")
    else:
        if ss.get("edit_person") not in p_names:
            ss["edit_person"] = p_names[0]
        if ss.get("edit_date") not in date_labels:
            ss["edit_date"] = date_labels[0]
        if ss.get("sched_anchor_note"):
            html('<div class="info-box">%s —— 已在下方编辑区默认选中对应人员与日期。</div>' % esc(ss["sched_anchor_note"]))
        e1, e2, e3 = st.columns(3)
        sel_pname = e1.selectbox("人员", p_names, key="edit_person")
        sel_dlabel = e2.selectbox("日期", date_labels, key="edit_date")
        wd = sel_dlabel.split("（")[0]
        p_edit = next(x for x in in_pool if x["name"] == sel_pname)
        rows_now = sch.get_month_rows(month)
        cur_row = sch.rows_lookup(rows_now).get((p_edit["id"], wd))
        cur_shift = cur_row["shift"] if cur_row else "休"
        cur_group = (cur_row["group_name"] if cur_row else "") or "—"
        if p_edit["category"] == "医生":
            allowed = rules.DOCTOR_SHIFTS
        elif p_edit["category"] == "护士":
            allowed = rules.NURSE_SHIFTS
        else:
            allowed = rules.ASSISTANT_SHIFTS
        new_shift = e3.selectbox("新班次", allowed, key="edit_new_shift_%s_%s" % (p_edit["id"], wd))
        html('<div class="small-note">当前：<b>%s</b>　班次 <b>%s</b>（%s，%s）　→　新班次：<b>%s</b></div>' % (
            esc(p_edit["name"]), esc(cur_shift), esc(cur_group), WD_CN[db.parse_date(wd).weekday()], esc(new_shift)))
        if new_shift == cur_shift:
            st.caption("请选择与当前班次不同的新班次以触发实时校验。")
        else:
            pv = sch.preview_edit(month, p_edit["id"], wd, new_shift)
            if pv["resolved"]:
                html('<div class="ok-box">本次修改将消除 %d 处原有违规：%s</div>' % (
                    len(pv["resolved"]), esc("；".join(v["message"] for v in pv["resolved"]))))
            if not pv["relevant"]:
                html('<div class="ok-box">实时校验通过：预演改后全表校验，无新增/相关违规，可直接确认。</div>')
                if st.button("确认修改", type="primary", key="btn_edit_confirm"):
                    res = sch.apply_manual_edit(month, p_edit["id"], wd, new_shift, op(), forced=False, reason="", relevant=[])
                    if res["ok"]:
                        set_flash("success", "已改班并留痕：%s %s %s：%s → %s" % (
                            p_edit["name"], month, rules.fmt_md(wd), res["old"], res["new"]))
                        ss.pop("sched_anchor_note", None)
                        clear_widget_state("edit_new_shift_%s_%s" % (p_edit["id"], wd),
                                           "edit_force_reason_%s_%s" % (p_edit["id"], wd))
                    else:
                        set_flash("error", res["msg"])
                    st.rerun()
            else:
                html('<div class="warn-box"><b>实时校验（黄字警告）：修改后将新增/涉及以下 %d 处违规</b><br/>%s</div>' % (
                    len(pv["relevant"]), "<br/>".join("· " + esc(v["message"]) for v in pv["relevant"])))
                reason = st.text_input("强制排班理由（必填，将留痕）", key="edit_force_reason_%s_%s" % (p_edit["id"], wd))
                if st.button("强制排班（填写理由后生效）", key="btn_edit_force"):
                    if not reason.strip():
                        set_flash("error", "强制排班必须填写理由。")
                    else:
                        res = sch.apply_manual_edit(month, p_edit["id"], wd, new_shift, op(), forced=True, reason=reason, relevant=pv["relevant"])
                        if res["ok"]:
                            set_flash("success", "已强制排班并留痕：%s %s %s：%s → %s（理由：%s）" % (
                                p_edit["name"], month, rules.fmt_md(wd), res["old"], res["new"], reason.strip()))
                            ss.pop("sched_anchor_note", None)
                            clear_widget_state("edit_new_shift_%s_%s" % (p_edit["id"], wd),
                                               "edit_force_reason_%s_%s" % (p_edit["id"], wd))
                        else:
                            set_flash("error", res["msg"])
                    st.rerun()

    st.subheader("月视图排班表（%s）" % month)
    html('<div class="legend">'
         '<span><span class="box" style="background:rgba(255,107,139,.25);border-color:#ff6b8b;"></span>红框 = 未处理违规</span>'
         '<span><span class="box" style="background:rgba(255,179,92,.22);border-color:#ffb35c;"></span>橙框「已强制」= 强制保留违规（悬停看理由）</span>'
         '<span><span class="box" style="background:#0f0b18;border:2px dashed #ffb35c;"></span>虚线「待替班」= 待补缺口</span>'
         '<span><span class="box" style="background:linear-gradient(135deg,#ffc46b,#ff8a3d);"></span>N / 夜班一线</span>'
         '<span><span class="box" style="background:#8f2f55;"></span>夜班二线</span>'
         '<span><span class="box" style="background:#1d3a34;"></span>病房白班</span>'
         '<span><span class="box" style="background:#8f2f55;"></span>急诊夜班</span>'
         '<span><span class="box" style="background:#2a2140;"></span>A 班</span>'
         '<span><span class="box" style="background:#3a2a18;"></span>P 班</span>'
         '<span><span class="box" style="background:#3a2716;"></span>手术</span>'
         '<span><span class="box" style="background:#2e2547;"></span>门诊</span>'
         '</div>')
    persons_all = db.get_persons()
    rows_all = sch.get_month_rows(month)
    gap_map = leave.pending_gap_map(month)
    html(schedule_table_html(month, persons_all, rows_all, vs, gap_map))
    try:
        _pm_m = {p["id"]: p for p in persons_all}
        _mexp = [{"日期": r["work_date"], "姓名": _pm_m.get(r["person_id"], {}).get("name") or "",
                  "类别": _pm_m.get(r["person_id"], {}).get("category") or "",
                  "组别": r.get("group_name") or _pm_m.get(r["person_id"], {}).get("group_name") or "",
                  "班次": r["shift"]} for r in sorted(rows_all, key=lambda x: (x["work_date"], x["person_id"]))]
        export_button(pd.DataFrame(_mexp), "月度排班表_%s.csv" % month, "btn_month_export")
    except Exception:
        pass
    html('<div class="small-note">医生显示 手术日/门诊日/教学/一线/二线/急诊/休（病房白班/夜班一线统一显示「一线」；二线班不分白班夜班，为24小时值班，统一显示「二线」；急诊夜班一/二线显示「急诊」）；护士显示 A/P/N/休（吴雅芳机动，少量 N）；医助显示 跟台/跟诊/休。'
         '若人员当日在其他护理组替班，单元格下方标注实际工作护理组。表格可横向滚动，左侧人员列固定。</div>')

    with st.expander("调班申请（双人互换班次 + 自动合规校验）", expanded=False):
        s1, s2, s3 = st.columns(3)
        if ss.get("swap_date") not in date_labels:
            ss["swap_date"] = date_labels[0]
        if ss.get("swap_a") not in p_names:
            ss["swap_a"] = p_names[0]
        default_b = p_names[1] if len(p_names) > 1 else p_names[0]
        if ss.get("swap_b") not in p_names:
            ss["swap_b"] = default_b
        s_dlabel = s1.selectbox("调班日期", date_labels, key="swap_date")
        s_wd = s_dlabel.split("（")[0]
        s_a = s2.selectbox("人员 A", p_names, key="swap_a")
        s_b = s3.selectbox("人员 B", p_names, index=1 if len(p_names) > 1 else 0, key="swap_b")
        pa = next(x for x in in_pool if x["name"] == s_a)
        pb = next(x for x in in_pool if x["name"] == s_b)
        if pa["id"] == pb["id"]:
            st.info("请选择两名不同的人员。")
        else:
            pv = sch.preview_swap(month, pa["id"], pb["id"], s_wd)
            if not pv.get("ok"):
                st.info(pv.get("msg", "无法调班。"))
            else:
                html('<div class="info-box">调班预览（%s）：<b>%s</b>：%s（%s）→ <b>%s</b>（%s）；<b>%s</b>：%s（%s）→ <b>%s</b>（%s）</div>' % (
                    rules.fmt_md(s_wd), esc(pa["name"]), esc(pv["a_old"]), esc(pv["a_old_group"]), esc(pv["b_old"]), esc(pv["b_old_group"]),
                    esc(pb["name"]), esc(pv["b_old"]), esc(pv["b_old_group"]), esc(pv["a_old"]), esc(pv["a_old_group"])))
                if not pv["relevant"]:
                    html('<div class="ok-box">自动合规校验通过：互换后无新增/相关违规，可直接确认。</div>')
                    if st.button("确认调班", type="primary", key="btn_swap_confirm"):
                        res = sch.apply_swap(month, pa["id"], pb["id"], s_wd, op(), forced=False, reason="", relevant=[])
                        if res["ok"]:
                            set_flash("success", "调班成功并留痕：%s ⇄ %s（%s）" % (pa["name"], pb["name"], rules.fmt_md(s_wd)))
                        else:
                            set_flash("error", res["msg"])
                        st.rerun()
                else:
                    html('<div class="warn-box"><b>自动合规校验：互换后将新增/涉及以下 %d 处违规</b><br/>%s</div>' % (
                        len(pv["relevant"]), "<br/>".join("· " + esc(v["message"]) for v in pv["relevant"])))
                    s_reason = st.text_input("强制调班理由（必填，将留痕）", key="swap_force_reason")
                    if st.button("强制调班（填写理由后生效）", key="btn_swap_force"):
                        if not s_reason.strip():
                            set_flash("error", "强制调班必须填写理由。")
                        else:
                            res = sch.apply_swap(month, pa["id"], pb["id"], s_wd, op(), forced=True, reason=s_reason, relevant=pv["relevant"])
                            if res["ok"]:
                                set_flash("success", "已强制调班并留痕：%s ⇄ %s（%s），理由：%s" % (pa["name"], pb["name"], rules.fmt_md(s_wd), s_reason.strip()))
                            else:
                                set_flash("error", res["msg"])
                        st.rerun()

    st.subheader("发布后全员确认状态")
    if meta["status"] == "draft":
        html('<div class="info-box">当前为草稿。点击上方「发布排班（草稿 → 已发布）」后进入全员确认流程。</div>')
    else:
        confs = sch.get_confirmations(month)
        n_ok = len([c for c in confs if c["status"] == "已确认"])
        n_wait = len([c for c in confs if c["status"] == "待确认"])
        n_obj = len([c for c in confs if c["status"] == "有异议"])
        html('<div style="margin:6px 0 10px 0;font-size:14px;">%s 已确认 %d 人　%s 待确认 %d 人　%s 有异议 %d 人　（共 %d 人）</div>' % (
            badge("已确认", "green"), n_ok, badge("待确认", "yellow"), n_wait, badge("有异议", "red"), n_obj, len(confs)))
        if st.button("一键全员确认（演示）", key="btn_confirm_all", type="primary"):
            res = sch.confirm_all(month, op())
            set_flash("success", "一键全员确认完成：共 %d 人已确认（演示）。" % res["count"])
            st.rerun()
        for c in confs:
            kind = "green" if c["status"] == "已确认" else ("red" if c["status"] == "有异议" else "yellow")
            cc = st.columns([2.0, 1.1, 2.0, 1.0, 1.2])
            cc[0].markdown("**%s** <span style='color:var(--muted);font-size:12px;'>%s · %s</span>" % (
                esc(c["name"]), esc(c["category"]), esc(c["group_name"] or "")), unsafe_allow_html=True)
            cc[1].markdown(badge(c["status"], kind), unsafe_allow_html=True)
            cc[2].caption(c.get("updated_at") or "—")
            if c["status"] != "已确认":
                if cc[3].button("确认", key="btn_cf_%s" % c["person_id"], use_container_width=True):
                    sch.set_confirmation(month, c["person_id"], "已确认", op())
                    set_flash("success", "%s 已确认 %s 排班。" % (c["name"], month))
                    st.rerun()
            if c["status"] != "有异议":
                if cc[4].button("标记有异议", key="btn_obj_%s" % c["person_id"], use_container_width=True):
                    sch.set_confirmation(month, c["person_id"], "有异议", op())
                    set_flash("warning", "%s 已标记对 %s 排班有异议（已留痕）。" % (c["name"], month))
                    st.rerun()

    with st.expander("规则配置（可视化可调 · 保存即留痕 · 校验即时生效 / 重新生成草稿按新参数排班）", expanded=False):
        cfg = rules.get_config()
        if is_approver():
            with st.form("rule_cfg_form"):
                r1, r2, r3 = st.columns(3)
                f_streak = r1.number_input("连续夜班上限（个，默认 2）", min_value=1, max_value=7, value=int(cfg["max_night_streak"]), step=1, key="rc_streak")
                f_hours = r2.number_input("周工时上限（小时，默认 50，周一至周日每班 8h）", min_value=24, max_value=84, value=int(cfg["weekly_hours_limit"]), step=1, key="rc_hours")
                f_red = r3.number_input("每组医生冗余线（人，默认 3）", min_value=1, max_value=10, value=int(cfg["redundancy_line"]), step=1, key="rc_red")
                t1, t2, t3 = st.columns(3)
                f_rest = t1.checkbox("夜班后强制休息（次日休）", value=bool(cfg["rest_after_night"]), key="rc_rest")
                f_n2 = t2.checkbox("N2+ 每日覆盖（每组每天至少 1 名 N2+ 在岗）", value=bool(cfg["n2_daily_coverage"]), key="rc_n2")
                f_n0 = t3.checkbox("N0 夜班需同组 N2+ 带教", value=bool(cfg["n0_night_needs_n2"]), key="rc_n0")
                t4, t5, t6 = st.columns(3)
                f_sun = t4.checkbox("孙晓萌不单独值夜班/急诊一线（须有二线听班）", value=bool(cfg["sun_needs_second_line"]), key="rc_sun")
                f_mutex = t5.checkbox("手术日/门诊日互斥", value=bool(cfg["surgery_clinic_mutex"]), key="rc_mutex")
                f_asst = t6.checkbox("医助跟随规则（组内主治及以上手术/门诊）", value=bool(cfg["assistant_follow"]), key="rc_asst")
                t7, t8, t9 = st.columns(3)
                f_sup = t7.checkbox("支援中不排班", value=bool(cfg["support_excluded"]), key="rc_sup")
                f_sn = t8.number_input("替班推荐周夜班上限（个，默认 3）", min_value=1, max_value=7, value=int(cfg["substitute_weekly_night_limit"]), step=1, key="rc_subnight")
                mode_opts = ["N2+", "同层级+"]
                f_mode = t9.selectbox("替班推荐纳入层级（N2+ = 默认 ≥N2；同层级+ = 同类别同层级或更高）",
                                      mode_opts, index=mode_opts.index(cfg["substitute_level_mode"]) if cfg["substitute_level_mode"] in mode_opts else 0, key="rc_mode")
                u1, u2, u3 = st.columns(3)
                f_att_late = u1.number_input("上班迟到阈值（分钟，默认 15）", min_value=1, max_value=60,
                                             value=int(cfg.get("att_late_threshold", 15)), step=1, key="rc_att_late")
                f_att_early = u2.number_input("下班早退阈值（分钟，默认 15）", min_value=1, max_value=60,
                                              value=int(cfg.get("att_early_threshold", 15)), step=1, key="rc_att_early")
                f_bal = u3.checkbox("每人每周夜班数尽量均衡（软约束，默认开启）", value=bool(cfg.get("night_balance_enabled", True)), key="rc_balance")
                v1, v2, v3 = st.columns(3)
                f_marriage = v1.number_input("婚假天数（一次性，默认 15 天，可按属地政策调整）", min_value=0, max_value=60,
                                             value=int(cfg.get("leave_marriage_days", 15)), step=1, key="rc_marriage_days")
                f_parental = v2.number_input("育儿假每孩每年天数（默认 10 天，参数可调）", min_value=0, max_value=60,
                                             value=int(cfg.get("leave_parental_days_per_child", 10)), step=1, key="rc_parental_days")
                f_parental_age = v3.number_input("育儿假子女年龄上限（周岁，默认 3）", min_value=1, max_value=18,
                                                 value=int(cfg.get("leave_parental_child_age_max", 3)), step=1, key="rc_parental_age")
                saved = st.form_submit_button("保存规则配置")
                if saved:
                    changes = rules.update_config({
                        "max_night_streak": f_streak, "weekly_hours_limit": f_hours, "redundancy_line": f_red,
                        "rest_after_night": f_rest, "n2_daily_coverage": f_n2, "n0_night_needs_n2": f_n0,
                        "sun_needs_second_line": f_sun, "surgery_clinic_mutex": f_mutex, "assistant_follow": f_asst,
                        "support_excluded": f_sup, "substitute_weekly_night_limit": f_sn, "substitute_level_mode": f_mode,
                        "att_late_threshold": f_att_late, "att_early_threshold": f_att_early,
                        "night_balance_enabled": f_bal,
                        "leave_marriage_days": f_marriage, "leave_parental_days_per_child": f_parental,
                        "leave_parental_child_age_max": f_parental_age}, op())
                    if changes:
                        msg = "规则配置已保存并留痕：" + "；".join("%s %s→%s" % (a, b, c) for a, b, c in changes)
                        try:
                            rj = attendance.rejudge_month(db.current_month(), op(), log=True)
                            msg += "；已按新阈值重算当月考勤判定（判定 %d 条，待处理异常 %d 条）" % (rj.get("total", 0), rj.get("exceptions", 0))
                        except Exception:
                            pass
                        set_flash("success", msg)
                    else:
                        set_flash("info", "规则配置未发生变化。")
                    st.rerun()
        else:
            html('<div class="info-box">规则配置由审核人调整。</div>')


# ===========================================================================
# 3B. 双周排班（主排班，14 天滚动周期）与共享替班卡片
# ===========================================================================
def _bw_status_label(meta):
    if meta is None:
        return "待生成"
    return {"草稿": "草稿", "待审核": "待审核", "已发布": "已发布", "已驳回": "已驳回"}.get(meta["status"], meta["status"])


def bw_table_html(period_key, persons, rows, gap_map):
    persons = _sched_person_order(persons)
    dates = biweek.period_dates(period_key)
    lk = biweek.rows_lookup(rows)
    wd_char = ["一", "二", "三", "四", "五", "六", "日"]
    head1 = '<tr><th class="namecol">人员</th>' + "".join('<th>%s</th>' % ds[5:] for ds in dates) + '</tr>'
    head2 = '<tr><th class="namecol">星期</th>' + "".join('<th>%s</th>' % wd_char[db.parse_date(ds).weekday()] for ds in dates) + '</tr>'
    body = []
    for p in persons:
        lv = (" " + p["nurse_level"]) if p.get("nurse_level") else ""
        home_group = p.get("group_name") or ""
        name_td = ('<td class="namecol"><b>%s</b> <span style="color:var(--muted);">%s</span>　<span style="color:var(--muted);font-size:10px;">%s%s · %s</span></td>' % (
            esc(p["name"]), esc(p["category"]), esc(home_group), esc(lv), esc(p["title"])))
        if p["status"] != "在岗":
            body.append('<tr>' + name_td + '<td class="cell cell-grey" colspan="%d">%s（不参与排班）</td></tr>' % (len(dates), esc(p["status"])))
            continue
        cells = []
        for ds in dates:
            r = lk.get((p["id"], ds))
            sh = r["shift"] if r else "休"
            grp = (r["group_name"] if r else "") or ""
            tent = bool(r is not None and int(r.get("tentative") or 0) == 1)
            d = db.parse_date(ds)
            title = "%s %s %s：%s" % (ds, WD_CN[d.weekday()], p["name"], rules.short_shift_name(sh))
            cross_group = bool(grp and grp != home_group)
            if cross_group:
                title += "（实际工作护理组：%s，跨组替班）" % grp
            tag = ""
            if sh == "休":
                cls = "cell-rest"
                text = "休"
            elif sh == "A":
                cls = "cell-A"
                text = "A"
            elif sh == "P":
                cls = "cell-P"
                text = "P"
            elif sh == "N":
                cls = "cell-night"
                text = "N"
            elif sh in ("病房白班·一线", "病房夜班·一线"):
                cls = "cell-firstline"
                text = "一线"
            elif sh in ("病房白班·二线", "病房夜班·二线"):
                cls = "cell-secondline"
                text = "二线"
            elif sh in ("急诊夜班·一线", "急诊夜班·二线"):
                cls = "cell-ernight"
                text = "急诊"
            elif sh == "一线":
                cls = "cell-firstline"
                text = "一线"
            elif sh == "夜班":
                cls = "cell-wardnight"
                text = "夜班"
            elif sh == "急诊":
                cls = "cell-ernight"
                text = "急诊"
            elif sh == "二线":
                cls = "cell-secondline"
                text = "二线"
            elif sh == "手术日":
                cls = "cell-surgery"
                text = "手术"
            elif sh == "门诊日":
                cls = "cell-clinic"
                text = "门诊"
            elif sh == "教学":
                cls = "cell-teaching"
                text = "教学"
            elif sh == rules.CONFLICT_SHIFT:
                cls = "cell-conflict"
                text = "手术+门诊"
            else:
                cls = "cell-work"
                text = esc(sh)
            if cross_group:
                tag += '<span class="group-tag">%s</span>' % esc(grp.replace("护理", ""))
            if tent:
                cls += " cell-tent"
                tag += '<span class="tent-tag">待确认</span>'
                title += "｜手术/跟台待确认（待科主任按周确认）"
            g = gap_map.get((p["id"], ds))
            if g is not None:
                cls += " cell-gap"
                tag += '<span class="gap-tag">待替班</span>'
                title += "｜待替班缺口，需补能级：" + (g.get("required_level") or "")
            cells.append('<td class="cell %s" title="%s">%s%s</td>' % (cls, esc(title), text, tag))
        body.append('<tr>' + name_td + "".join(cells) + '</tr>')
    return '<div class="sched-wrap"><table class="sched">' + head1 + head2 + "".join(body) + '</table></div>'


def _gap_src_text(gap):
    lt = gap.get("leave_type")
    if lt:
        st_ = gap.get("leave_start")
        en_ = gap.get("leave_end")
        return "%s申请（%s 至 %s）" % (esc(lt), rules.fmt_md(st_) if st_ else "—", rules.fmt_md(en_) if en_ else "—")
    return "审核中心申请（外出开会 / 支教 / 学习等）"


def _render_gap_card(gap, cfg, prefix="sub"):
    """渲染单个待替班缺口卡片：推荐/手动指定、预演、按对应负责人角色确认替班（双周/月度自动委托）。"""
    gid = gap["id"]
    scope = gap.get("scope") or "月度"
    if prefix == "bw":
        k_mode, k_pick, k_ok, k_reason, k_force = "bw_mode_%d" % gid, "bw_pick_%d" % gid, "btn_bw_sub_ok_%d" % gid, "bw_sub_reason_%d" % gid, "btn_bw_sub_force_%d" % gid
    else:
        k_mode, k_pick, k_ok, k_reason, k_force = "sub_mode_%d" % gid, "sub_pick_%d" % gid, "btn_sub_ok_%d" % gid, "sub_reason_%d" % gid, "btn_sub_force_%d" % gid
    title_prefix = "双周待替班缺口" if scope == "双周" else "待替班缺口"
    scope_txt = ("双周周期 %s" % ssm.period_range(gap.get("period_key") or "—")) if scope == "双周" else ("月度 %s" % (gap.get("month") or "—"))
    html('<div class="card card-warn"><b style="font-size:15.5px;">%s #%d：%s · %s（%s）· %s · %s</b> %s'
         '<div style="font-size:13.5px;color:var(--text-2);margin-top:4px;">需补能级：%s；来源：%s；所属范围：%s</div></div>' % (
             title_prefix, gid, esc(gap["person_name"]), rules.fmt_md(gap["gap_date"]),
             WD_CN[db.parse_date(gap["gap_date"]).weekday()],
             esc(rules.shift_label(gap["shift"])), esc(gap["group_name"]), badge("待替班", "yellow"),
             esc(gap["required_level"]), _gap_src_text(gap), esc(scope_txt)))
    _detail = leave.get_substitute_recommendation(gap, cfg)
    recs = _detail.get("recommended") or []
    _excluded = _detail.get("excluded") or []
    cands = leave.candidates_for_gap(gap, detail=_detail)
    if recs:
        rec_html = "<br/>".join("· <b>%s</b>（%s，推荐分 %.1f）：%s" % (
            esc(x["person"]["name"]), esc(x["person"].get("nurse_level") or x["person"]["title"]),
            float(x.get("score") or 0), esc(x["reason"])) for x in recs)
        html('<div class="ok-box"><b>系统推荐替班人选（%d 人，均为建议）：</b><br/>%s</div>' % (len(recs), rec_html))
    else:
        html('<div class="warn-box"><b>无合规推荐人选：</b>%s</div>' % esc(_detail.get("message") or "暂无同时满足推荐条件的人员，请使用「忽略推荐，手动指定」从全部同类别在岗人员中选择。"))
    if _excluded:
        _exc_html = "<br/>".join("· <b>%s</b>：%s" % (
            esc(x["person"]["name"]), esc(x.get("reason") or "；".join(x.get("reasons") or []))) for x in _excluded[:12])
        html('<div class="info-box"><b>未列入优先推荐（排除原因，%d 人）：</b><br/>%s%s</div>' % (
            len(_excluded), _exc_html, ("<br/>· 其余 %d 人略（同上硬约束/资质/可用性排除）" % (len(_excluded) - 12)) if len(_excluded) > 12 else ""))
    mode_opts = ["采纳推荐", "忽略推荐，手动指定"] if recs else ["忽略推荐，手动指定"]
    if ss.get(k_mode) not in mode_opts:
        ss[k_mode] = mode_opts[0]
    mcol, pcol = st.columns([1.2, 1.3])
    mode = mcol.radio("替班方式", mode_opts, key=k_mode, horizontal=False)
    if mode == "采纳推荐":
        pick_names = [x["person"]["name"] for x in recs]
    else:
        pick_names = ["%s（%s%s，当日原班次：%s）" % (
            c["person"]["name"], c["person"].get("nurse_level") or c["person"]["title"],
            "，推荐" if c["recommended"] else "", rules.shift_label(c["shift"])) for c in cands]
    if not pick_names:
        pcol.info("暂无可指定人员。")
        return
    if ss.get(k_pick) not in pick_names:
        ss[k_pick] = pick_names[0]
    pick_label = pcol.selectbox("采纳推荐人选" if mode == "采纳推荐" else "手动指定替班人（全部同类别在岗人员）", pick_names, key=k_pick)
    pick_name = pick_label.split("（")[0]
    rec_person = db.get_person_by_name(pick_name)
    if rec_person is None:
        return
    pv = leave.preview_substitution(gid, rec_person["id"])
    if not pv.get("ok"):
        html('<div class="err-box">%s</div>' % esc(pv.get("msg", "无法预演。")))
        return
    html('<div class="info-box"><b>替班预演（%s）：</b>%s 原班次 <b>%s</b>（%s）→ <b>休</b>；新班次：<b>%s</b>（%s，%s）。<br/>%s 原班次 <b>%s</b> → <b>休</b>。</div>' % (
        esc(scope_txt), esc(pv["rec"]["name"]), esc(rules.shift_label(pv["rec_old"])), esc(pv["rec_old_group"] or "—"),
        esc(rules.shift_label(pv["new_shift"])), esc(pv["new_group"]), rules.fmt_md(gap["gap_date"]),
        esc(pv["orig"]["name"]), esc(rules.shift_label(pv["orig_old"]))))
    required_role = "护士长" if gap.get("category") == "护士" else "科主任"
    if op() != required_role:
        html('<div class="warn-box">该替班须由 <b>%s</b>（%s）审核确认；当前操作人：%s，暂无确认权限。</div>' % (
            required_role, esc(APPROVER_NAMES.get(required_role, "")), esc(ss.get("auth_name") or op())))
        return
    fill_mode = "采纳推荐" if mode == "采纳推荐" else "手动指定"
    if not pv["relevant"]:
        html('<div class="ok-box">全表校验通过：替班后无新增/相关违规，无双班冲突，可直接确认。</div>')
        if st.button("确认替班（%s 审核）" % required_role, type="primary", key=k_ok):
            res = leave.confirm_substitution(gid, rec_person["id"], fill_mode, "", False, op())
            if res["ok"]:
                set_flash("success", "替班已确认并留痕：%s 原班次 %s → 休；%s 赴 %s 顶 %s（%s）；缺口 #%d 已补齐，排班表已同步更新。" % (
                    pv["orig"]["name"], rules.shift_label(pv["orig_old"]), pv["rec"]["name"], pv["new_group"], rules.shift_label(pv["new_shift"]), scope_txt, gid))
            else:
                set_flash("error", res["msg"])
            st.rerun()
    else:
        html('<div class="warn-box"><b>全表校验（黄字警告）：替班后将新增/涉及以下 %d 处违规，必须填写理由并强制确认</b><br/>%s</div>' % (
            len(pv["relevant"]), "<br/>".join("· " + esc(v["message"]) for v in pv["relevant"])))
        sreason = st.text_input("强制替班理由（必填，将留痕）", key=k_reason)
        if st.button("强制确认替班（填写理由后生效）", key=k_force):
            if not sreason.strip():
                set_flash("error", "强制替班必须填写理由。")
            else:
                res = leave.confirm_substitution(gid, rec_person["id"], fill_mode, sreason, True, op())
                if res["ok"]:
                    set_flash("warning", "已强制确认替班并留痕：%s 原班次 %s → 休；%s 赴 %s 顶 %s（%s，理由：%s）。" % (
                        pv["orig"]["name"], rules.shift_label(pv["orig_old"]), pv["rec"]["name"], pv["new_group"], rules.shift_label(pv["new_shift"]), scope_txt, sreason.strip()))
                else:
                    set_flash("error", res["msg"])
                st.rerun()


def _tl_date_label(ds):
    try:
        d = db.parse_date(ds)
        return "%s（%s）" % (rules.fmt_md(ds), WD_CN[d.weekday()])
    except Exception:
        return str(ds)


def render_monthly_section():
    render_two_layer_section()
    with st.expander("旧版月度排班入口（下月草稿快捷生成 / 手动改班 / 发布 / 规则配置 · 兼容保留）", expanded=False):
        _render_old_monthly_ui()


def render_two_layer_section():
    st.subheader("两层周期排班（固定班层 + 周期排班层 · 五步流程）")
    tl_opts = [tl.demo_month()]
    if db.next_month() not in tl_opts:
        tl_opts.append(db.next_month())
    if ss.get("tl_month") not in tl_opts:
        ss.pop("tl_month", None)
    tl_month = st.selectbox("周期排班月份（默认 2 月演示月）", tl_opts, key="tl_month")
    month = tl_month
    st.caption("当前演示目标月：%s（2 月）。" % month)
    st_state = tl.get_flow_state(month)
    published = (sch.get_month_status(month) == "published")
    steps = [("① 可用性确认", bool(st_state.get("availability_confirmed"))),
             ("② 固定班套入", bool(st_state.get("fixed_applied"))),
             ("③ 值班生成", bool(st_state.get("duty_generated"))),
             ("④ 人工调整", published or bool(st_state.get("duty_generated"))),
             ("⑤ 发布确认", published)]
    chain = []
    cur_idx = next((k for k, (_, dn) in enumerate(steps) if not dn), -1)
    for i, (lab, done) in enumerate(steps):
        if i > 0:
            chain.append('<div class="flow-arrow">→</div>')
        cls = "flow-step"
        style = ""
        if done:
            style = "border-color:rgba(127,227,192,.55);"
        elif i == cur_idx:
            style = "border-color:rgba(255,154,69,.85);box-shadow:0 0 14px rgba(255,154,69,.22);"
        desc = "已完成" if done else ("进行中" if i == cur_idx else "待完成")
        chain.append('<div class="%s" style="%s"><div class="flow-num">%d</div><div><div class="flow-title">%s</div>'
                     '<div class="flow-desc">%s</div></div></div>' % (cls, style, i + 1, esc(lab), desc))
    chain.append('<div class="flow-arrow">→</div><div class="flow-head" style="font-size:11.5px;">当前状态：%s</div>' % (
        "已发布" if published else ("草稿" if sch.get_month_status(month) == "draft" else "未生成")))
    html('<div class="flow-chain">%s</div>' % "".join(chain))

    # ================= 第 1 步：可用性确认 =================
    st.markdown("### 第1步 可用性确认：本月不可排班人员清单")
    avs = tl.month_availability(month)
    if avs:
        rows_html = []
        src_kind = {"已批准休假": "green", "公务外出": "yellow", "长期状态": "red", "支援中": "blue", "离职": "grey", "排班前登记": "blue"}
        for e in avs:
            rows_html.append('<tr><td><b>%s</b>（%s · %s）</td><td>%s</td><td>%s</td><td>%s（%s 至 %s，%d 天）</td><td>%s%s</td></tr>' % (
                esc(e["person_name"]), esc(e.get("category") or ""), esc(e.get("group_name") or ""),
                badge(e["source"], src_kind.get(e["source"], "grey")), esc(e["reason"]),
                esc(tl.month_availability_label(e)), esc(e["start_date"]), esc(e["end_date"]), int(e.get("days") or 0),
                esc(e.get("detail") or ""), ("　登记人：%s" % esc(e.get("registered_by") or "")) if e.get("registered_by") else ""))
        html('<div style="overflow-x:auto;"><table class="simple"><tr><th>人员（类别 · 组别）</th><th>来源</th><th>原因</th><th>不可排班时段</th><th>详情 / 登记人</th></tr>%s</table></div>' % "".join(rows_html))
    else:
        html('<div class="ok-box">本月无不可排班人员。</div>')

    # 可用性日历
    p_all = db.get_persons()
    dates_all = tl.month_dates(month)
    marker = {"已批准休假": "假", "公务外出": "外", "长期状态": "长", "支援中": "援", "离职": "离", "排班前登记": "登"}
    prio = {"已批准休假": 0, "公务外出": 1, "长期状态": 1, "支援中": 2, "离职": 3, "排班前登记": 4}
    cmap = {}
    for e in sorted(avs, key=lambda x: prio.get(x["source"], 9)):
        for ds in e.get("dates") or []:
            key = (e["person_id"], ds)
            if key not in cmap:
                cmap[key] = (marker.get(e["source"], "不"), e["source"] + "：" + e["reason"])
    color_map = {"假": "#ff7a6b", "外": "#ffb35c", "长": "#ff6b8b", "援": "#6fb6ff", "离": "#8b8299", "登": "#b8a1ff"}
    cal = ['<div style="overflow-x:auto;"><table class="simple avail-cal" style="font-size:11.5px;text-align:center;"><tr><th>人员</th>%s</tr>' % "".join("<th>%d</th>" % db.parse_date(ds).day for ds in dates_all)]
    for p in p_all:
        cells = []
        for ds in dates_all:
            mk = cmap.get((p["id"], ds))
            if mk:
                ch, tip = mk
                cells.append('<td style="color:%s;font-weight:700;" title="%s %s">%s</td>' % (color_map.get(ch, "#cfc5de"), esc(tip), ds, esc(ch)))
            else:
                cells.append('<td style="color:var(--muted);">可</td>')
        cal.append('<tr><td style="white-space:nowrap;">%s</td>%s</tr>' % (esc(p["name"]), "".join(cells)))
    cal.append("</table></div>")
    html("".join(cal))
    html('<div class="small-note">图例：可=可排班；假=已批准休假；外=公务外出；长=长期状态；援=支援中；登=排班前登记；离=离职（鼠标悬停查看原因）。</div>')

    if is_approver():
        with st.expander("公务外出 / 长期状态登记（人工补登记，留痕）", expanded=False):
            in_names = [p["name"] for p in p_all if p["status"] == "在岗"]
            if ss.get("tl_out_person") not in in_names:
                ss.pop("tl_out_person", None)
            if ss.get("tl_out_kind") not in tl.OUTING_KINDS:
                ss.pop("tl_out_kind", None)
            o1, o2, o3, o4 = st.columns([1.2, 1.1, 1.1, 1.1])
            out_name = o1.selectbox("人员（在岗）", in_names, key="tl_out_person")
            out_kind = o2.selectbox("类别", tl.OUTING_KINDS, key="tl_out_kind")
            type_opts = tl.OUTING_TYPES.get(out_kind, [])
            if ss.get("tl_out_type") not in type_opts:
                ss.pop("tl_out_type", None)
            out_type = o3.selectbox("类型", type_opts, key="tl_out_type")
            month_first_d = db.parse_date("%s-01" % month) if len(str(month)) == 7 else db.parse_date(month)
            if not isinstance(ss.get("tl_out_start"), date):
                ss["tl_out_start"] = month_first_d
            if not isinstance(ss.get("tl_out_end"), date):
                ss["tl_out_end"] = month_first_d
            out_start = o4.date_input("开始日期", key="tl_out_start")
            e1, e2, e3 = st.columns([1.1, 2.2, 1.2])
            out_end = e1.date_input("结束日期", key="tl_out_end")
            out_detail = e2.text_input("说明（可选）", key="tl_out_detail", placeholder="例如：外出开会 / 产假")
            e3.write("")
            e3.write("")
            if e3.button("登记并重算可用性", type="primary", key="btn_tl_out_add", use_container_width=True):
                pobj = db.get_person_by_name(out_name)
                res = tl.add_outing(pobj["id"] if pobj else 0, out_kind, out_type, out_start, out_end, out_detail, op())
                if res.get("ok"):
                    if res.get("conflicts"):
                        cf = res["conflicts"]
                        ss["tl_out_conflicts"] = cf
                        cf_txt = "、".join("%s %s 班" % (_tl_date_label(c["gap_date"]), c["shift"]) for c in cf[:8])
                        set_flash("warning", "已登记：%s %s（%s 至 %s）；检测到与已排班次冲突 %d 处：%s，已自动生成待替班缺口并触发调班流程，请到请休假页面确认替班。" % (
                            out_name, out_type, out_start.isoformat(), out_end.isoformat(), len(cf), cf_txt))
                    else:
                        ss.pop("tl_out_conflicts", None)
                        set_flash("success", "已登记 %s：%s · %s（%s 至 %s），该时段不可排班并已留痕。" % (
                            out_kind, out_name, out_type, out_start.isoformat(), out_end.isoformat()))
                    clear_widget_state("tl_out_detail")
                else:
                    set_flash("error", res.get("msg") or "登记失败")
                st.rerun()
        tl_cf = ss.pop("tl_out_conflicts", None)
        if tl_cf:
            for c in tl_cf[:12]:
                html('<div class="warn-box">冲突：%s %s 班（%s）已生成待替班缺口</div>' % (
                    _tl_date_label(c["gap_date"]), esc(c["shift"]), esc(c.get("group_name") or "")))
    outing_rows = tl.list_outings(month=month, active_only=True)
    if outing_rows:
        st.markdown("**已登记的外出 / 长期状态（%s）**" % month)
        for o in outing_rows:
            html('<div class="supp-card" style="border-left-color: var(--amber);"><div class="supp-title">%s · %s · %s %s</div>'
                 '<div>时段：%s 至 %s ｜ 登记人：%s ｜ 说明：%s</div></div>' % (
                     esc(o.get("person_name") or ""), esc(o.get("kind") or ""), badge(o.get("outing_type") or "", "yellow"),
                     badge("有效", "green"), esc(o.get("start_date") or ""), esc(o.get("end_date") or ""),
                     esc(o.get("registered_by") or ""), esc(o.get("detail") or "—")))
            if is_approver():
                ra, rb = st.columns([3.0, 1.3])
                rn = ra.text_input("撤销说明（必填）", key="tl_out_revoke_note_%d" % o["id"], placeholder="例如：会议取消 / 日期调整")
                if rb.button("撤销登记", key="btn_tl_out_revoke_%d" % o["id"], use_container_width=True):
                    res = tl.revoke_outing(o["id"], rn, op())
                    set_flash("warning" if res.get("ok") else "error", ("已撤销 %s 的%s登记并留痕。" % (o.get("person_name") or "", o.get("outing_type") or "")) if res.get("ok") else (res.get("msg") or "撤销失败"))
                    st.rerun()
    if published:
        html('<div class="info-box">该月排班已发布：仍可登记临时公务外出 / 长期状态；其余可用性变更请通过请休假 / 替班流程办理。</div>')
    elif st_state.get("availability_confirmed"):
        html('<div class="ok-box">已确认人员可用性（%s · %s）：不可排班 %d 条；如需变更登记，请重新登记后再次确认。</div>' % (
            esc(st_state.get("availability_confirmed_by") or ""), esc(st_state.get("availability_confirmed_at") or ""), len(avs)))
    else:
        if st.button("确认人员可用性（进入下一步）", type="primary", key="btn_tl_confirm_avail"):
            res = tl.confirm_availability(month, op())
            set_flash("success", "已确认人员可用性：不可排班 %d 条；进入第2步固定班套入。" % res.get("count", len(avs)))
            st.rerun()

    # ================= 第 2 步：固定班套入 =================
    st.divider()
    st.markdown("### 第2步 固定班套入：门诊班 / 手术日 / 教学活动模板")
    tmpls = tl.list_fixed_templates(active_only=True)
    if tmpls:
        trows = "".join('<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % (
            esc(t.get("kind") or ""), esc(t.get("target_type") or ""), esc(t.get("target_label") or ""),
            tl.weekday_label(t.get("weekday")), esc(t.get("half_day") or ""), esc(t.get("note") or "")) for t in tmpls)
        html('<table class="simple"><tr><th>类型</th><th>对象类型</th><th>对象</th><th>星期</th><th>时段</th><th>备注</th></tr>%s</table>' % trows)
    else:
        st.caption("暂无固定班模板。")
    if is_approver():
        for t in tmpls:
            tc1, tc2 = st.columns([5.2, 1.2])
            tc1.caption("%s · %s · %s %s（#%d）" % (t.get("kind") or "", t.get("target_label") or "", tl.weekday_label(t.get("weekday")), t.get("half_day") or "", t["id"]))
            if tc2.button("删除模板", key="btn_tl_ft_del_%d" % t["id"], use_container_width=True):
                res = tl.delete_fixed_template(t["id"], op())
                set_flash("success" if res.get("ok") else "error", "已删除固定班模板并留痕。" if res.get("ok") else (res.get("msg") or "删除失败"))
                st.rerun()
        with st.expander("排班设置 · 新增固定班模板（可视化调整，留痕）", expanded=False):
            in_names2 = [p["name"] for p in p_all if p["status"] == "在岗"]
            f1, f2, f3, f4 = st.columns([1.1, 1.1, 1.3, 1.0])
            ft_kind = f1.selectbox("类型", ["门诊班", "手术日"], key="tl_ft_kind")
            ft_ttype = f2.selectbox("目标类型", ["人员", "医疗组"], key="tl_ft_target_type")
            if ss.get("tl_ft_person") not in in_names2:
                ss.pop("tl_ft_person", None)
            ft_person = f3.selectbox("人员（目标=人员）", in_names2, key="tl_ft_person") if ft_ttype == "人员" else None
            if ft_ttype == "医疗组":
                if ss.get("tl_ft_group") not in ("医疗一组", "医疗二组"):
                    ss.pop("tl_ft_group", None)
                ft_group = f3.selectbox("医疗组（目标=医疗组）", ["医疗一组", "医疗二组"], key="tl_ft_group")
            else:
                ft_group = ""
            wd_opts = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
            if ss.get("tl_ft_weekday") not in wd_opts:
                ss.pop("tl_ft_weekday", None)
            ft_wd = f4.selectbox("星期", wd_opts, key="tl_ft_weekday")
            g1, g2, g3 = st.columns([1.0, 2.2, 1.1])
            ft_half = g1.selectbox("时段", ["上午", "下午", "全天"], key="tl_ft_half")
            ft_note = g2.text_input("备注", key="tl_ft_note", placeholder="例如：长期固定门诊")
            g3.write("")
            g3.write("")
            if g3.button("新增固定班模板", type="primary", key="btn_tl_ft_add", use_container_width=True):
                pobj = db.get_person_by_name(ft_person) if ft_person else None
                res = tl.add_fixed_template({"kind": ft_kind, "target_type": ft_ttype, "person_id": pobj["id"] if (pobj and ft_ttype == "人员") else 0,
                                             "group_name": ft_group if ft_ttype == "医疗组" else "", "weekday": wd_opts.index(ft_wd),
                                             "half_day": ft_half, "note": ft_note}, op())
                set_flash("success" if res.get("ok") else "error", "已新增固定班模板并留痕。" if res.get("ok") else (res.get("msg") or "新增失败"))
                st.rerun()

    st.markdown("**固定班层 · 教学活动模板（一次设定长期生效）**")
    _teach_acts = tl.list_teaching_activities(active_only=True)
    if _teach_acts:
        _ta_rows = "".join('<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%.1f</td><td>%s</td></tr>' % (
            esc(a.get("name") or ""), tl.weekday_label(a.get("weekday")), esc(a.get("half_day") or ""),
            esc(a.get("time_label") or ""), esc(a.get("host_name") or ""), esc(a.get("participants") or ""),
            float(a.get("hours") or 0), esc(a.get("note") or "")) for a in _teach_acts)
        html('<table class="simple"><tr><th>教学活动</th><th>星期</th><th>时段</th><th>时间</th><th>主持/主讲</th><th>参加人员</th><th>课时</th><th>备注</th></tr>%s</table>' % _ta_rows)
        if is_approver():
            for _a in _teach_acts:
                _ac1, _ac2 = st.columns([5.2, 1.2])
                _ac1.caption("%s · %s %s %s · 主持：%s · 参加：%s · %.1f 课时（#%d）" % (
                    _a.get("name") or "", tl.weekday_label(_a.get("weekday")), _a.get("half_day") or "",
                    _a.get("time_label") or "", _a.get("host_name") or "—", _a.get("participants") or "—",
                    float(_a.get("hours") or 0), _a["id"]))
                if _ac2.button("删除教学活动", key="btn_tl_teach_del_%d" % _a["id"], use_container_width=True):
                    _res = tl.delete_teaching_activity(_a["id"], op())
                    set_flash("success" if _res.get("ok") else "error", "已删除教学活动模板并留痕。" if _res.get("ok") else (_res.get("msg") or "删除失败"))
                    st.rerun()
    else:
        st.caption("暂无教学活动模板。")
    if is_approver():
        with st.expander("排班设置 · 新增教学活动模板（长期生效，留痕）", expanded=False):
            _wd_opts_t = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
            if ss.get("tl_teach_weekday") not in _wd_opts_t:
                ss.pop("tl_teach_weekday", None)
            q1, q2, q3, q4 = st.columns([1.5, 1.0, 1.0, 1.3])
            _t_name = q1.text_input("教学活动名称", key="tl_teach_name", placeholder="例如：教学查房 / 小讲课")
            _t_wd = q2.selectbox("星期", _wd_opts_t, key="tl_teach_weekday")
            _t_half = q3.selectbox("时段", ["上午", "下午", "全天"], key="tl_teach_half")
            _t_time = q4.text_input("时间说明", key="tl_teach_time", placeholder="例如：16:00 / 晨会 15 分钟")
            r1, r2, r3, r4 = st.columns([1.5, 1.7, 1.0, 1.5])
            _t_host = r1.text_input("主持 / 主讲", key="tl_teach_host", placeholder="例如：陈志远 / 轮流主讲")
            _t_part = r2.text_input("参加人员", key="tl_teach_part", placeholder="例如：全体住院医 / 轮流主讲")
            _t_hours = r3.number_input("每次课时", min_value=0.5, max_value=8.0, value=1.0, step=0.5, key="tl_teach_hours")
            _t_note = r4.text_input("备注", key="tl_teach_note", placeholder="可选")
            if st.button("新增教学活动模板", type="primary", key="btn_tl_teach_add"):
                _res = tl.add_teaching_activity({
                    "name": _t_name, "weekday": _wd_opts_t.index(_t_wd), "half_day": _t_half,
                    "time_label": _t_time, "host_name": _t_host, "participants": _t_part,
                    "hours": _t_hours, "note": _t_note}, op())
                set_flash("success" if _res.get("ok") else "error", "已新增教学活动模板并留痕。" if _res.get("ok") else (_res.get("msg") or "新增失败"))
                st.rerun()

    def _tl_summary_tables(summary):
        for kind in ("门诊班", "手术日", "教学"):
            lst = summary.get(kind) or []
            if not lst:
                continue
            rws = "".join('<tr><td>%s</td><td>%s</td><td>%s</td></tr>' % (
                esc(x.get("desc") or ""), esc("、".join(x.get("persons") or [])),
                esc("、".join(x.get("dates") or []))) for x in lst)
            html('<div class="small-note" style="margin-top:6px;"><b>%s</b>（%d 个模板）</div><table class="simple"><tr><th>模板</th><th>执行人员</th><th>当月日期</th></tr>%s</table>' % (
                kind, len(lst), rws))

    if st_state.get("fixed_applied"):
        html('<div class="ok-box">已套入固定班模板（%s · %s）%s</div>' % (
            esc(st_state.get("fixed_by") or ""), esc(st_state.get("fixed_at") or ""),
            "；请进入第3步生成值班草稿。" if not st_state.get("duty_generated") else "；已生成值班草稿。"))
        pv = tl.preview_fixed_layer(month)
        _tl_summary_tables(pv.get("fixed_cells") or {})
        for _tc in (pv.get("teaching_conflicts") or [])[:16]:
            html('<div class="warn-box">%s</div>' % esc(_tc.get("message") or ""))
    else:
        pv = tl.preview_fixed_layer(month)
        st.markdown("**固定班套入预览（尚未套入）**")
        _tl_summary_tables(pv.get("fixed_cells") or {})
        if pv.get("conflict_hint"):
            html('<div class="warn-box">%s</div>' % esc(pv["conflict_hint"]))
        for _tc in (pv.get("teaching_conflicts") or [])[:16]:
            html('<div class="warn-box">%s</div>' % esc(_tc.get("message") or ""))
    if not published:
        btn_lb = "重新套入固定班模板（覆盖当前草稿并重置值班生成）" if st_state.get("fixed_applied") else "套入固定班模板并确认"
        if st.button(btn_lb, type="primary" if not st_state.get("fixed_applied") else "secondary", key="btn_tl_apply_fixed"):
            res = tl.apply_fixed_layer(month, op())
            if res.get("ok"):
                fs = res.get("fixed_summary") or {}
                set_flash("success", "已套入固定班模板：生成 %d 条草稿（门诊班 %d 模板 / 手术日 %d 模板）；请进入第3步生成值班草稿。" % (
                    res.get("row_count", 0), len(fs.get("门诊班") or []), len(fs.get("手术日") or [])))
            else:
                set_flash("error", res.get("msg") or "套入失败")
            st.rerun()

    slots = tl.get_surgery_slots(month)
    if slots:
        st.markdown("**手术日空档 · 预约手术台数（简单计数，属手术预约信息，不改变排班）**")
        if is_approver():
            scols = st.columns(3)
            book_counts = {}
            for i, sl in enumerate(slots):
                k = "tl_book_%s_%s" % (sl["work_date"], sl["group_name"])
                if k not in ss:
                    ss[k] = int(sl.get("count") or 0)
                book_counts[(sl["work_date"], sl["group_name"])] = scols[i % 3].number_input(
                    "%s %s（%s）预约台数" % (sl["work_date"], sl["group_name"], sl["weekday_label"]),
                    min_value=0, max_value=99, step=1, key=k)
            if st.button("保存预约手术台数", key="btn_tl_save_bookings"):
                res = tl.save_surgery_bookings(month, book_counts, op())
                if res.get("ok"):
                    set_flash("success", "已登记预约手术台数：共 %d 个手术日空档，合计 %d 台（不改变排班并留痕）。" % (
                        res.get("slot_n", 0), res.get("total", 0)))
                else:
                    set_flash("error", res.get("msg") or "保存失败")
                st.rerun()
        else:
            srows = "".join('<tr><td>%s</td><td>%s</td><td>%s</td><td>%d</td></tr>' % (
                esc(s["work_date"]), esc(s["group_name"]), esc(s["weekday_label"]), int(s.get("count") or 0)) for s in slots)
            html('<table class="simple"><tr><th>日期</th><th>医疗组</th><th>星期</th><th>预约台数</th></tr>%s</table>' % srows)
            st.caption("预约手术台数登记由审核人办理；仅作预约信息，不改变排班。")

    # ================= 第 3 步：值班生成 =================
    st.divider()
    st.markdown("### 第3步 值班生成：一键生成医生班种值班草稿（病房白班 / 病房夜班 / 急诊夜班）")
    cfg_tl = rules.get_config()
    st.caption("当前规则：连续夜班上限 %s 个；周工时上限 %s 小时；每周夜班均衡：%s。" % (
        cfg_tl.get("max_night_streak", 2), cfg_tl.get("weekly_hours_limit", 50),
        "开启" if cfg_tl.get("night_balance_enabled", True) else "关闭"))
    if not published:
        if not can_schedule_any():
            html('<div class="info-box">普通人员无排班生成权限，仅可查看、确认本人排班与申请改班。</div>')
        elif st.button("一键生成值班草稿（两层排班）", type="primary", key="btn_tl_generate_duty"):
            res = tl.generate_duty_draft(month, op())
            if res.get("ok"):
                set_flash("success", "已生成两层排班草稿：共 %d 条；故意保留 3 处违规演示点：护士连续夜班 3 个超限、N0 单独夜班无带教、副主任医师手术日与门诊日冲突（标红可点击定位）。" % res.get("row_count", 0))
            else:
                set_flash("error", res.get("msg") or "生成失败")
            st.rerun()
    if st_state.get("duty_generated") or sch.get_month_status(month) == "draft" or published:
        vs = sch.get_violations(month)
        if vs:
            st.markdown("**当前违规清单（%d 处；演示预设违规可点击定位后在第4步改班）**" % len(vs))
            for i, v in enumerate(vs):
                html('<div class="viol-card viol-unforced"><b>%s</b> %s　%s　%s<div style="margin-top:4px;font-size:13px;">%s</div></div>' % (
                    badge("违规", "red"), esc(v.get("rule_name") or ""), esc(v.get("person_name") or ""),
                    esc(_tl_date_label(v.get("date") or "")), esc(v.get("message") or "")))
                if not published:
                    if st.button("点击定位：%s · %s" % (v.get("person_name") or "", _tl_date_label(v.get("date") or "")),
                                 key="btn_tl_locate_%d" % i):
                        ss["tl_edit_person"] = v.get("person_name") or ""
                        ss["tl_edit_date"] = _tl_date_label(v.get("date") or "")
                        ss["tl_anchor_note"] = "已定位：%s · %s" % (v.get("person_name") or "", _tl_date_label(v.get("date") or ""))
                        st.rerun()
        else:
            html('<div class="ok-box">当前校验 0 违规。</div>' if not (st_state.get("duty_generated")) else '<div class="ok-box">当前校验 0 违规。</div>')

    # ================= 第 4 步：人工调整 =================
    st.divider()
    st.markdown("### 第4步 人工调整：选择格子改班（实时校验 · 强制留痕）")
    if published:
        html('<div class="info-box">该月排班已发布，人员调整请通过请休假/替班流程办理。</div>')
    elif not st_state.get("duty_generated"):
        html('<div class="info-box">请先完成第3步生成值班草稿。</div>')
    elif not can_schedule_any():
        html('<div class="info-box">普通人员无排班修改权限，仅可查看、确认本人排班与申请改班。</div>')
    else:
        if ss.get("tl_anchor_note"):
            html('<div class="info-box">%s</div>' % esc(ss.get("tl_anchor_note") or ""))
        # 可点击月视图格子（行=全部人员，列=当日；不可用格灰显并注明原因）
        st.caption("点选格子可选中人员与日期改班（灰显格不可用）；也可用下拉选择或违规『点击定位』。")
        p_order = db.get_persons()
        pname_by_id = {p["id"]: p["name"] for p in p_order}
        pid_by_name = {p["name"]: p["id"] for p in p_order}
        col_dates = dates_all
        col_labels = [ds[5:] for ds in col_dates]
        col_to_ds = {ds[5:]: ds for ds in col_dates}
        grid_rows_now = sch.get_month_rows(month)
        gmap = {(r["person_id"], r["work_date"]): (r["shift"] or "休") for r in grid_rows_now}
        prio_g = {"已批准休假": 0, "公务外出": 1, "长期状态": 1, "支援中": 2, "离职": 3, "排班前登记": 4}
        short_g = {"已批准休假": "假", "公务外出": "外", "长期状态": "长", "支援中": "援", "离职": "离", "排班前登记": "登"}
        cmap_full = {}
        avail_entry_map = {}
        for e in sorted(tl.month_availability(month), key=lambda x: prio_g.get(x["source"], 9)):
            for ds in e.get("dates") or []:
                k = (e["person_id"], ds)
                if k not in cmap_full:
                    cmap_full[k] = "%s(%s)" % (short_g.get(e["source"], "不"), e["reason"])
                    avail_entry_map[k] = e
        grid_data = []
        grid_styles = []
        for p in p_order:
            row_vals = []
            row_css = []
            for ds in col_dates:
                k = (p["id"], ds)
                if k in cmap_full:
                    row_vals.append(cmap_full[k])
                    row_css.append("color:#9c93ad;background-color:rgba(120,110,140,.12);font-weight:600;")
                else:
                    _gv = gmap.get(k, "休")
                    row_vals.append(_gv)
                    if _gv == "教学":
                        row_css.append("background-color:#1f3340;color:#8fdcff;font-weight:700;")
                    elif _gv in ("病房白班·一线", "病房白班·二线"):
                        row_css.append("background-color:#1d3a34;color:#8fe3c8;font-weight:700;")
                    elif _gv in ("病房夜班·一线", "病房夜班·二线"):
                        row_css.append("background-color:#3a2716;color:#ffc98a;font-weight:700;")
                    elif _gv in ("急诊夜班·一线", "急诊夜班·二线"):
                        row_css.append("background-color:#8f2f55;color:#ffd0de;font-weight:700;")
                    else:
                        row_css.append("")
            grid_data.append(row_vals)
            grid_styles.append(row_css)
        grid_df = pd.DataFrame(grid_data, index=[p["name"] for p in p_order], columns=col_labels)
        style_df = pd.DataFrame(grid_styles, index=grid_df.index, columns=grid_df.columns)
        try:
            export_button(grid_df.reset_index().rename(columns={"index": "人员"}), "月度排班表_%s.csv" % month, "btn_tl_grid_export")
        except Exception:
            pass
        try:
            styled_grid = grid_df.style.apply(lambda _: style_df, axis=None)
            ev = st.dataframe(styled_grid, key="tl_cell_grid", on_select="rerun", selection_mode="single-cell",
                              use_container_width=True, height=440)
        except Exception:
            ev = st.dataframe(grid_df, key="tl_cell_grid", on_select="rerun", selection_mode="single-cell",
                              use_container_width=True, height=440)
        try:
            sel = getattr(ev, "selection", None)
            if sel is None and isinstance(ev, dict):
                sel = ev.get("selection")
            cells_sel = []
            if sel is not None:
                cells_sel = sel.get("cells", []) if isinstance(sel, dict) else list(getattr(sel, "cells", []) or [])
            if cells_sel:
                c0 = cells_sel[0]
                if isinstance(c0, dict):
                    row_i, col_j = c0.get("row"), c0.get("column")
                elif isinstance(c0, (tuple, list)):
                    row_i, col_j = c0[0], c0[1]
                else:
                    row_i, col_j = getattr(c0, "row", None), getattr(c0, "column", None)
                sel_key = (row_i, col_j)
                if row_i is not None and col_j is not None and ss.get("_tl_grid_last") != sel_key:
                    ss["_tl_grid_last"] = sel_key
                    if isinstance(row_i, str) and row_i in pid_by_name:
                        g_pid, g_name = pid_by_name[row_i], row_i
                    else:
                        g_name = grid_df.index[int(row_i)]
                        g_pid = pid_by_name.get(g_name)
                    if isinstance(col_j, str) and col_j in col_to_ds:
                        g_ds = col_to_ds[col_j]
                    else:
                        g_ds = col_dates[int(col_j)]
                    if (g_pid, g_ds) in avail_entry_map:
                        ee = avail_entry_map[(g_pid, g_ds)]
                        ss["tl_anchor_note"] = "该时段 %s 不可用：%s · %s，不可排班" % (
                            g_name, ee.get("source") or "", ee.get("reason") or "")
                    else:
                        ss["tl_edit_person"] = g_name
                        ss["tl_edit_date"] = _tl_date_label(g_ds)
                        ss["tl_anchor_note"] = "已点选格子：%s · %s" % (g_name, _tl_date_label(g_ds))
                    st.rerun()
        except Exception:
            pass
        date_labels = [_tl_date_label(ds) for ds in dates_all]
        if ss.get("tl_edit_date") not in date_labels:
            ss.pop("tl_edit_date", None)
        ed1, ed2, ed3 = st.columns([1.3, 1.3, 1.3])
        sel_date_lb = ed1.selectbox("日期", date_labels, key="tl_edit_date")
        sel_date_lb = sel_date_lb or date_labels[0]
        wd = next((ds for ds in dates_all if _tl_date_label(ds) == sel_date_lb), dates_all[0])
        avail_ps = tl.available_persons_for_date(month, wd)
        avail_names = [p["name"] for p in avail_ps]
        if ss.get("tl_edit_person") not in avail_names:
            ss["tl_edit_person"] = avail_names[0] if avail_names else ""
        sel_person_name = ed2.selectbox("人员（仅当日可用人员）", avail_names, key="tl_edit_person")
        edit_p = next((p for p in avail_ps if p["name"] == sel_person_name), None)
        rows_now = sch.get_month_rows(month)
        cur_row = next((r for r in rows_now if edit_p is not None and r["person_id"] == edit_p["id"] and r["work_date"] == wd), None)
        cur_shift = cur_row["shift"] if cur_row else "休"
        if edit_p is not None:
            if edit_p["category"] == "医生":
                s_opts = list(rules.DOCTOR_SHIFTS)
            elif edit_p["category"] == "护士":
                s_opts = list(rules.NURSE_SHIFTS)
            else:
                s_opts = list(rules.ASSISTANT_SHIFTS)
            if cur_shift not in s_opts:
                s_opts.append(cur_shift)
            skey = "tl_edit_shift_%d_%s" % (edit_p["id"], wd)
            if ss.get(skey) not in s_opts:
                ss.pop(skey, None)
            new_shift = ed3.selectbox("班次（当前：%s）" % cur_shift, s_opts, index=s_opts.index(cur_shift), key=skey)
            ed1.caption("当前班次：%s ｜ 组别：%s" % (cur_shift, (cur_row or {}).get("group_name") or ""))
        else:
            new_shift = cur_shift
            skey = ""
        unav = tl.unavailable_persons_for_date(month, wd)
        if unav:
            parts = []
            for u in unav:
                up = u["person"]
                entries = u.get("entries") or []
                rs = "；".join("%s · %s · %s" % (e["source"], e["reason"], tl.month_availability_label(e)) for e in entries[:3])
                parts.append("%s（%s）" % (up["name"], rs))
            html('<div class="small-note" style="color:var(--muted);">当日不可用人员（灰显不可选，已注明原因）：%s</div>' % esc("；".join(parts)))
        else:
            st.caption("当日无不可用人员，全部在岗人员可选。")
        if edit_p is not None and new_shift != cur_shift and not published:
            pv = sch.preview_edit(month, edit_p["id"], wd, new_shift)
            relevant = pv.get("relevant") or []
            resolved = pv.get("resolved") or []
            if resolved:
                html('<div class="ok-box">改班后预计消除 %d 处违规：%s</div>' % (
                    len(resolved), esc("；".join(v.get("message") or "" for v in resolved[:4]))))
            if not relevant:
                html('<div class="ok-box">实时校验通过：%s → %s（%s）不新增/不涉及违规。</div>' % (
                    esc(edit_p["name"]), esc(cur_shift), esc(new_shift)))
                if st.button("确认修改", type="primary", key="btn_tl_edit_confirm"):
                    res = sch.apply_manual_edit(month, edit_p["id"], wd, new_shift, op(), forced=False, reason="", relevant=[])
                    set_flash("success" if res.get("ok") else "error", ("已改班并留痕：%s %s %s → %s。" % (
                        edit_p["name"], rules.fmt_md(wd), cur_shift, new_shift)) if res.get("ok") else (res.get("msg") or "改班失败"))
                    st.rerun()
            else:
                html('<div class="warn-box"><b>实时校验（黄字警告）：</b>修改后将新增/涉及 %d 处违规：%s</div>' % (
                    len(relevant), esc("；".join(v.get("message") or "" for v in relevant[:5]))))
                freason = st.text_input("强制排班理由（必填，将留痕）", key="tl_force_reason", placeholder="例如：科室研究决定，周末应急调整")
                if st.button("强制排班（填写理由后生效）", type="primary", key="btn_tl_edit_force"):
                    if not (freason or "").strip():
                        set_flash("error", "强制排班必须填写理由。")
                    else:
                        res = sch.apply_manual_edit(month, edit_p["id"], wd, new_shift, op(), forced=True, reason=freason.strip(), relevant=relevant)
                        if res.get("ok"):
                            set_flash("success", "已强制排班并留痕：%s %s %s → %s（理由：%s）。" % (
                                edit_p["name"], rules.fmt_md(wd), cur_shift, new_shift, freason.strip()))
                            clear_widget_state("tl_force_reason")
                        else:
                            set_flash("error", res.get("msg") or "强制排班失败")
                    st.rerun()
        elif edit_p is not None:
            st.caption("请选择与当前班次不同的班次以触发实时校验。")

    # ================= 第 5 步：发布与确认 =================
    st.divider()
    st.markdown("### 第5步 发布：正式排班与全员确认追踪")
    status_now = sch.get_month_status(month)
    if status_now is None:
        html('<div class="info-box">请先完成第3步生成值班草稿。</div>')
    elif status_now == "draft":
        if st.button("发布正式排班", type="primary", key="btn_tl_publish"):
            res = sch.publish_month(month, op())
            if res.get("ok"):
                set_flash("success", "已发布 %s 正式排班：已推送 %d 人确认；未处理违规 %d 处、已强制 %d 处（演示预设违规不阻断发布）。" % (
                    month, res.get("persons", 0), res.get("unresolved", 0), res.get("forced", 0)))
            else:
                set_flash("error", res.get("msg") or "发布失败")
            st.rerun()
    else:
        cs = tl.get_confirm_summary(month)
        confs = sch.get_confirmations(month)
        total_c = len(confs)
        html('<div class="info-box">%s 排班已发布：已确认 %d 人 · 未确认 %d 人 · 有异议 %d 人（共 %d 人）</div>' % (
            month, len(cs.get("confirmed") or []), len(cs.get("pending") or []), len(cs.get("objected") or []), total_c))
        crows = []
        for c in confs:
            st_raw = c.get("status") or "待确认"
            if st_raw == "已确认":
                sb = badge("已确认", "green")
            elif st_raw in ("有异议", "已提出异议", "异议"):
                sb = badge("有异议", "red")
            else:
                sb = badge("未确认", "yellow")
            crows.append('<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % (
                esc(c.get("name") or ""), esc(c.get("category") or ""), esc(c.get("group_name") or ""), sb, esc(c.get("updated_at") or "")))
        html('<table class="simple"><tr><th>姓名</th><th>类别</th><th>组别</th><th>状态</th><th>更新时间</th></tr>%s</table>' % "".join(crows))
        my_pid = int(ss.get("auth_person_id") or 0)
        my_conf = next((c for c in confs if int(c.get("person_id") or 0) == my_pid), None)
        if my_conf is not None and my_conf.get("status") != "已确认":
            if st.button("本人确认排班", type="primary", key="btn_tl_my_confirm"):
                sch.set_confirmation(month, my_pid, "已确认", op())
                set_flash("success", "已确认 %s 排班（%s）。" % (month, ss.get("auth_name") or ""))
                st.rerun()
        if is_approver():
            if st.button("一键提醒未确认人员", key="btn_tl_remind"):
                rres = tl.remind_unconfirmed(month, op())
                if rres.get("count", 0) > 0:
                    set_flash("warning", "已一键提醒 %d 名未确认人员：%s（已留痕）" % (rres.get("count", 0), "、".join(rres.get("pending") or [])))
                else:
                    set_flash("success", "全部人员均已确认，无需提醒。")
                st.rerun()
        else:
            st.caption("一键提醒未确认人员由审核人办理")


def render_biweek_section():
    overview = biweek.list_period_overview()
    if not overview:
        st.info("暂无可选双周周期。")
        return
    labels = []
    label_to_key = {}
    for ov in overview:
        lb = "%s ~ %s（%s）" % (ov["start_date"], ov["end_date"], _bw_status_label(ov.get("meta")))
        labels.append(lb)
        label_to_key[lb] = ov["period_key"]
    if ss.get("bw_period_sel") not in labels:
        cur_key = biweek.period_key_for(date.today())
        nxt_key = (biweek.period_start_for(date.today()) + timedelta(days=14)).isoformat()
        default_key = None
        for ov in overview:
            if ov["period_key"] == cur_key and ov.get("meta") is not None:
                default_key = ov["period_key"]
        if default_key is None:
            default_key = nxt_key if any(o["period_key"] == nxt_key for o in overview) else overview[0]["period_key"]
        for lb, k in label_to_key.items():
            if k == default_key:
                ss["bw_period_sel"] = lb
                break
    sel_label = st.selectbox("双周周期（当前 / 下1 / 下2）", labels, key="bw_period_sel")
    period_key = label_to_key.get(sel_label) or sel_label[:10]
    info = biweek.period_info(period_key)
    meta = biweek.get_period(period_key)
    status = meta["status"] if meta else None
    today_s = date.today().isoformat()

    st_b = badge(status or "待生成", "green" if status == "已发布" else ("yellow" if status in ("草稿", "待审核", "已驳回") else "grey"))
    if meta:
        def _sign_txt(by, at, opinion, approved):
            if int(approved or 0) != 1:
                return "待签"
            txt = "已签（%s · %s）" % (esc(by or ""), esc(at or ""))
            opn = (opinion or "").strip()
            if opn and opn != "初始化自动确认":
                txt += "　意见：" + esc(opn)
            return txt
        doc_txt = _sign_txt(meta.get("doc_by"), meta.get("doc_at"), meta.get("doc_opinion"), meta.get("doc_approved"))
        nurse_txt = _sign_txt(meta.get("nurse_by"), meta.get("nurse_at"), meta.get("nurse_opinion"), meta.get("nurse_approved"))
        html('<div class="card"><b>%s</b>　%s　<span style="font-size:13.5px;color:var(--text-2);">%s ~ %s（14 天/期）</span>'
             '<div style="font-size:13.5px;color:var(--text-2);margin-top:4px;line-height:1.7;">科主任：%s　｜　护士长：%s</div></div>' % (
                 badge("双周排班", "blue"), st_b, info["start_date"], info["end_date"], doc_txt, nurse_txt))
    else:
        html('<div class="card"><b>%s</b>　%s　<span style="font-size:13.5px;color:var(--text-2);">%s ~ %s（14 天/期）· 该周期尚未生成草稿。</span></div>' % (
            badge("双周排班", "blue"), st_b, info["start_date"], info["end_date"]))

    if meta:
        if status == "已发布":
            html('<div class="ok-box"><b>正式排班表已生成</b>（双签通过 · 发布时间：%s）</div>' % esc(meta.get("published_at") or ""))
        elif status == "待审核":
            html('<div class="info-box">已提交审核（%s）· 待双签确认。</div>' % esc(meta.get("submitted_by") or ""))
        elif status == "已驳回":
            html('<div class="err-box">已驳回（%s）：%s。可重新生成草稿后再提交。</div>' % (esc(meta.get("reject_by") or ""), esc(meta.get("reject_reason") or "")))
        else:
            html('<div class="info-box">尚未生成正式排班表（当前草稿）。</div>')

    c1, c2, c3 = st.columns([1.5, 1.5, 1.9])
    with c1:
        if not can_schedule_any():
            st.caption("普通人员无排班生成权限，仅可查看、确认本人排班与申请改班。")
        elif status is None:
            if st.button("生成双周排班草稿（%s ~ %s）" % (info["start_date"], info["end_date"]), type="primary", key="btn_bw_gen", use_container_width=True):
                res = biweek.generate_draft(period_key, op())
                if res["ok"]:
                    _ppi = res.get("preplan") or {}
                    set_flash("success", "已生成双周排班草稿（%s ~ %s）：%d 条排班；门诊整期锁定，手术/跟台待确认；排班智能体按事前登记规避 %d 人天，自动重排 %d 处，剩余违规 %d 处。" % (
                        info["start_date"], info["end_date"], res["row_count"], int(_ppi.get("person_days") or 0),
                        int(_ppi.get("repairs_count") or 0), len(_ppi.get("residual_violations") or [])))
                    set_widget_state("bw_period_sel", "%s ~ %s（草稿）" % (info["start_date"], info["end_date"]))
                else:
                    set_flash("error", res["msg"])
                st.rerun()
        elif status in ("草稿", "已驳回"):
            if st.button("重新生成双周草稿", key="btn_bw_gen", use_container_width=True):
                res = biweek.generate_draft(period_key, op())
                if res["ok"]:
                    _ppi = res.get("preplan") or {}
                    set_flash("success", "已重新生成双周排班草稿（%s ~ %s）：%d 条排班；手术/跟台待确认；排班智能体按事前登记规避 %d 人天，自动重排 %d 处，剩余违规 %d 处。" % (
                        info["start_date"], info["end_date"], res["row_count"], int(_ppi.get("person_days") or 0),
                        int(_ppi.get("repairs_count") or 0), len(_ppi.get("residual_violations") or [])))
                    set_widget_state("bw_period_sel", "%s ~ %s（草稿）" % (info["start_date"], info["end_date"]))
                else:
                    set_flash("error", res["msg"])
                st.rerun()
        else:
            st.button("双周排班已提交/发布，不可重新生成", disabled=True, key="btn_bw_gen_dis", use_container_width=True)
    with c2:
        if status in ("草稿", "已驳回") and is_approver():
            if st.button("提交科主任、护士长审核", type="primary", key="btn_bw_submit_review", use_container_width=True):
                res = biweek.submit_review(period_key, op())
                if res["ok"]:
                    set_flash("success", "已提交双周排班审核（%s ~ %s）：待科主任与护士长双签确认。" % (info["start_date"], info["end_date"]))
                    set_widget_state("bw_period_sel", "%s ~ %s（待审核）" % (info["start_date"], info["end_date"]))
                else:
                    set_flash("error", res["msg"])
                st.rerun()
    with c3:
        st.caption("第1周 %s ~ %s　｜　第2周 %s ~ %s" % (
            info["wk1_start"], info["wk1_end"], info["wk2_start"], info["wk2_end"]))

    # ---- 双签区（待审核） ----
    if meta is not None and status == "待审核":
        st.markdown("#### 双签确认（科主任确认医生排班、护士长确认护理排班）")
        if not is_approver():
            html('<div class="info-box">待科主任（陈志远）与护士长（吴雅芳）审核确认。</div>')
        doc_done = int(meta.get("doc_approved") or 0) == 1
        nurse_done = int(meta.get("nurse_approved") or 0) == 1
        _sub_doc = (meta.get("doc_submitted_by") or "").strip()
        _sub_nurse = (meta.get("nurse_submitted_by") or "").strip()
        _legacy_sub = (not _sub_doc and not _sub_nurse)
        dc1, dc2 = st.columns(2)
        with dc1:
            if not doc_done and not (_sub_doc or _legacy_sub):
                st.caption("待副主任医师提交医生/医助排班审核。")
            elif doc_done:
                html('<div class="ok-box">科主任已确认医生排班：%s（%s）%s</div>' % (
                    esc(meta.get("doc_by") or ""), esc(meta.get("doc_at") or ""),
                    ("　意见：" + esc(meta.get("doc_opinion") or "")) if (meta.get("doc_opinion") or "").strip() else ""))
            elif op() == "科主任":
                op_doc = st.text_input("审核意见（通过可留空；驳回必填）", key="bw_doc_opinion")
                b1, b2 = st.columns([1.35, 0.8])
                if b1.button("确认医生排班（科主任）", type="primary", key="btn_bw_doc_ok", use_container_width=True):
                    res = biweek.sign_period(period_key, "科主任", True, op_doc, op())
                    if res["ok"]:
                        set_flash("success", "科主任已确认医生排班%s" % ("；双签完成，已生成正式双周排班表！" if res.get("published") else "，等待护士长确认护理排班。"))
                        set_widget_state("bw_period_sel", "%s ~ %s（%s）" % (info["start_date"], info["end_date"], "已发布" if res.get("published") else "待审核"))
                    else:
                        set_flash("error", res["msg"])
                    st.rerun()
                if b2.button("驳回", key="btn_bw_doc_no", use_container_width=True):
                    res = biweek.sign_period(period_key, "科主任", False, op_doc, op())
                    if res["ok"]:
                        set_flash("warning", "科主任已驳回双周排班（%s ~ %s）并留痕。" % (info["start_date"], info["end_date"]))
                        set_widget_state("bw_period_sel", "%s ~ %s（已驳回）" % (info["start_date"], info["end_date"]))
                    else:
                        set_flash("error", res["msg"])
                    st.rerun()
            else:
                st.caption("待科主任（陈志远）审核确认。")
        with dc2:
            if not nurse_done and not (_sub_nurse or _legacy_sub):
                st.caption("待 N3 提交护理排班审核。")
            elif nurse_done:
                html('<div class="ok-box">护士长已确认护理排班：%s（%s）%s</div>' % (
                    esc(meta.get("nurse_by") or ""), esc(meta.get("nurse_at") or ""),
                    ("　意见：" + esc(meta.get("nurse_opinion") or "")) if (meta.get("nurse_opinion") or "").strip() else ""))
            elif op() == "护士长":
                op_nurse = st.text_input("审核意见（通过可留空；驳回必填）", key="bw_nurse_opinion")
                n1, n2 = st.columns([1.35, 0.8])
                if n1.button("确认护理排班（护士长）", type="primary", key="btn_bw_nurse_ok", use_container_width=True):
                    res = biweek.sign_period(period_key, "护士长", True, op_nurse, op())
                    if res["ok"]:
                        set_flash("success", "护士长已确认护理排班%s" % ("；双签完成，已生成正式双周排班表！" if res.get("published") else "，等待科主任确认医生排班。"))
                        set_widget_state("bw_period_sel", "%s ~ %s（%s）" % (info["start_date"], info["end_date"], "已发布" if res.get("published") else "待审核"))
                    else:
                        set_flash("error", res["msg"])
                    st.rerun()
                if n2.button("驳回", key="btn_bw_nurse_no", use_container_width=True):
                    res = biweek.sign_period(period_key, "护士长", False, op_nurse, op())
                    if res["ok"]:
                        set_flash("warning", "护士长已驳回双周排班（%s ~ %s）并留痕。" % (info["start_date"], info["end_date"]))
                        set_widget_state("bw_period_sel", "%s ~ %s（已驳回）" % (info["start_date"], info["end_date"]))
                    else:
                        set_flash("error", res["msg"])
                    st.rerun()
            else:
                st.caption("待护士长（吴雅芳）审核确认。")

    # ---- 手术 / 跟台分周确认（科主任） ----
    if meta is not None and status in ("草稿", "待审核", "已发布"):
        st.markdown("#### 手术 / 跟台分周确认")
        w1c, w2c = st.columns(2)
        week_rows = [
            (1, w1c, info["wk1_start"], info["wk1_end"], info["wk1_confirm_from"], int(meta.get("wk1_surgery_confirmed") or 0), "wk1_confirmed_by", "wk1_confirmed_at", "btn_bw_wk1"),
            (2, w2c, info["wk2_start"], info["wk2_end"], info["wk2_confirm_from"], int(meta.get("wk2_surgery_confirmed") or 0), "wk2_confirmed_by", "wk2_confirmed_at", "btn_bw_wk2"),
        ]
        for wno, col, wk_start, wk_end, confirm_from, flag, by_key, at_key, btn_key in week_rows:
            with col:
                if flag == 1:
                    html('<div class="card card-ok"><b>第%d周手术日程：已确认</b>（%s · %s）<div style="font-size:13px;color:var(--text-2);">%s ~ %s ｜ 可确认起始日 %s</div></div>' % (
                        wno, esc(meta.get(by_key) or ""), esc(meta.get(at_key) or ""), wk_start, wk_end, confirm_from))
                elif op() == "科主任" and today_s >= confirm_from:
                    html('<div class="card card-warn"><b>第%d周手术日程：待确认</b><div style="font-size:13px;color:var(--text-2);">%s ~ %s ｜ 可确认起始日 %s</div></div>' % (
                        wno, wk_start, wk_end, confirm_from))
                    if st.button("确认第%d周手术日程" % wno, key=btn_key, use_container_width=True):
                        res = biweek.confirm_week_surgery(period_key, wno, op())
                        if res["ok"]:
                            set_flash("success", "已确认第%d周手术日程：%d 条手术/跟台由「待确认」转为已确认。" % (wno, res["confirmed_rows"]))
                        else:
                            set_flash("error", res["msg"])
                        st.rerun()
                elif op() == "科主任":
                    html('<div class="card"><b>第%d周手术日程：待确认</b><div style="font-size:13px;color:var(--text-2);">%s ~ %s ｜ 可确认起始日 %s</div></div>' % (
                        wno, wk_start, wk_end, confirm_from))
                    st.button("确认第%d周手术日程（须 %s 起）" % (wno, confirm_from), disabled=True, key=btn_key, use_container_width=True)
                    st.caption("须 %s 起可确认。" % confirm_from)
                else:
                    html('<div class="card"><b>第%d周手术日程：待确认</b><div style="font-size:13px;color:var(--text-2);">%s ~ %s ｜ 可确认起始日 %s</div></div>' % (
                        wno, wk_start, wk_end, confirm_from))
                    st.caption("由科主任确认。")

    # ---- 排班表与校验 ----
    if meta is not None:
        rows = biweek.get_period_rows(period_key)
        persons_all = db.get_persons()
        cfg = rules.get_config()
        pp_conds = preplan.conditions_in_range(info["start_date"], info["end_date"], active_only=True)
        if pp_conds:
            html('<div class="small-note">事前登记：%d 条</div>' % len(pp_conds))
        vs = biweek.validate_period(period_key, rows, persons_all, cfg)
        html('<div class="small-note">当前校验：<b>%d</b> 处规则违规。%s</div>' % (
            len(vs), ("<br/>" + "<br/>".join("· " + esc(v["message"]) for v in vs[:5])) if vs else ""))
        if status != "已发布":
            html('<div class="info-box">草稿 / 待审核预览</div>')
        bw_gap_map = {}
        for g in leave.list_gaps(status="待替班"):
            if (g.get("scope") or "月度") == "双周" and g.get("period_key") == period_key:
                bw_gap_map[(g["person_id"], g["gap_date"])] = g
        html(bw_table_html(period_key, persons_all, rows, bw_gap_map))
        try:
            _pm_b = {p["id"]: p for p in persons_all}
            _bexp = [{"日期": r["work_date"], "姓名": _pm_b.get(r["person_id"], {}).get("name") or "",
                      "类别": _pm_b.get(r["person_id"], {}).get("category") or "",
                      "组别": r.get("group_name") or _pm_b.get(r["person_id"], {}).get("group_name") or "",
                      "班次": r["shift"], "待确认": "是" if int(r.get("tentative") or 0) == 1 else "否"} for r in sorted(rows, key=lambda x: (x["work_date"], x["person_id"]))]
            export_button(pd.DataFrame(_bexp), "双周排班表_%s_%s.csv" % (info["start_date"], info["end_date"]), "btn_bw_export")
        except Exception:
            pass

    # ---- 个人确认 / 分管提交 / 申请改班 / 改班申请审核（v0.42） ----
    if meta is not None:
        _auth_p = auth_person_obj()
        _me_name = (ss.get("auth_name") or (_auth_p or {}).get("name") or "")
        _dc = biweek.side_confirm_status(period_key, "doc")
        _nc = biweek.side_confirm_status(period_key, "nurse")
        _doc_sub = (meta.get("doc_submitted_by") or "").strip()
        _nurse_sub = (meta.get("nurse_submitted_by") or "").strip()
        html('<div class="small-note">确认进度：医生/医助 <b>%d/%d</b> ｜ 护士 <b>%d/%d</b>　·　医生/医助提交：%s ｜ 护理提交：%s</div>' % (
            _dc["confirmed"], _dc["total"], _nc["confirmed"], _nc["total"],
            esc(_doc_sub or "待提交"), esc(_nurse_sub or "待提交")))
        st.markdown("#### 我的排班确认")
        _my_rows = [r for r in biweek.get_period_rows(period_key) if _auth_p and r["person_id"] == _auth_p["id"]]
        if _auth_p is None:
            st.caption("未获取当前登录人员信息。")
        elif not _my_rows:
            st.caption("您在本周期无排班（支援中 / 不在岗）。")
        else:
            _my_sum = "、".join("%s %s" % (r["work_date"][5:], r["shift"]) for r in _my_rows)
            html('<div class="small-note">我的排班：%s</div>' % esc(_my_sum))
            _confs_map = {c["person_id"]: c for c in biweek.get_confirmations(period_key)}
            _my_conf = _confs_map.get(_auth_p["id"]) or {}
            if _my_conf.get("status") == "已确认":
                html('<div class="ok-box">已确认本人排班 · %s</div>' % esc(_my_conf.get("updated_at") or ""))
            elif st.button("确认我的排班（确认无误）", type="primary", key="btn_bw_my_confirm"):
                _cres = biweek.confirm_own_schedule(period_key, _auth_p["id"], _me_name)
                set_flash("success" if _cres.get("ok") else "error",
                          ("已确认本人 %s ~ %s 排班。" % (info["start_date"], info["end_date"])) if _cres.get("ok") else (_cres.get("msg") or "确认失败"))
                st.rerun()
        if biweek.is_doc_scheduler_person(_auth_p) and not _doc_sub and status != "已发布":
            st.markdown("#### 医生/医助排班提交")
            st.caption("全部医师/医助确认后方可提交科主任审核：%d/%d 已确认%s" % (
                _dc["confirmed"], _dc["total"], ("；未确认：" + "、".join(_dc["pending_names"][:10])) if _dc["pending_names"] else ""))
            if st.button("提交医生/医助排班审核（科主任审核）", type="primary", key="btn_bw_submit_doc", disabled=not _dc["all_confirmed"]):
                _sres = biweek.submit_side(period_key, "doc", _me_name)
                set_flash("success" if _sres.get("ok") else "error",
                          ("医生/医助排班已提交科主任审核（%d/%d 已确认）。" % (_dc["confirmed"], _dc["total"])) if _sres.get("ok") else (_sres.get("msg") or "提交失败"))
                st.rerun()
        if biweek.is_nurse_scheduler_person(_auth_p) and not _nurse_sub and status != "已发布":
            st.markdown("#### 护理排班提交")
            st.caption("全部护士确认后方可提交护士长审核：%d/%d 已确认%s" % (
                _nc["confirmed"], _nc["total"], ("；未确认：" + "、".join(_nc["pending_names"][:10])) if _nc["pending_names"] else ""))
            if st.button("提交护理排班审核（护士长审核）", type="primary", key="btn_bw_submit_nurse", disabled=not _nc["all_confirmed"]):
                _sres = biweek.submit_side(period_key, "nurse", _me_name)
                set_flash("success" if _sres.get("ok") else "error",
                          ("护理排班已提交护士长审核（%d/%d 已确认）。" % (_nc["confirmed"], _nc["total"])) if _sres.get("ok") else (_sres.get("msg") or "提交失败"))
                st.rerun()
        if _my_rows:
            with st.expander("申请改班（本人）", expanded=False):
                _cdates = {_tl_date_label(r["work_date"]): r for r in _my_rows}
                _cd_labels = list(_cdates.keys())
                if ss.get("bw_change_date") not in _cd_labels:
                    ss["bw_change_date"] = _cd_labels[0]
                _cdate_lb = st.selectbox("改班日期", _cd_labels, key="bw_change_date")
                _crow = _cdates[_cdate_lb]
                _cdate_ds = _crow["work_date"]
                _copts = biweek._person_allowed_shifts(_auth_p)
                if ss.get("bw_change_shift") not in _copts:
                    ss["bw_change_shift"] = _copts[0]
                _cnew = st.selectbox("申请新班次", _copts, key="bw_change_shift")
                st.caption("当前班次：%s → 申请班次：%s" % (_crow["shift"], _cnew))
                _creason = st.text_input("改班理由（必填）", key="bw_change_reason", placeholder="例如：家中有事，申请与同组调整")
                if st.button("提交改班申请", type="primary", key="btn_bw_change_submit"):
                    _cr = biweek.create_change_request(period_key, _auth_p["id"], _cdate_ds, _cnew, _creason, _me_name)
                    set_flash("success" if _cr.get("ok") else "error",
                              ("改班申请已提交，待%s审核。" % ("科主任" if _auth_p["category"] in ("医生", "医助") else "护士长")) if _cr.get("ok") else (_cr.get("msg") or "提交失败"))
                    if _cr.get("ok"):
                        clear_widget_state("bw_change_reason")
                    st.rerun()
            _my_reqs = [r for r in biweek.list_change_requests(period_key=period_key) if _auth_p and r["person_id"] == _auth_p["id"]]
            if _my_reqs:
                _lines = "；".join("#%d %s %s→%s（%s）" % (
                    r["id"], rules.fmt_md(r["work_date"]), r["current_shift"], r["requested_shift"], r["status"]) for r in _my_reqs[:5])
                html('<div class="small-note">我的改班申请：%s</div>' % esc(_lines))
        if is_approver():
            _role = ss.get("auth_role") or ""
            _scope_txt = "医生/医助" if _role == "科主任" else "护理"
            st.markdown("#### 改班申请审核（%s负责%s）" % (_role, _scope_txt))
            _reqs = biweek.list_change_requests(period_key=period_key, status="待审核", approver_role=_role)
            if not _reqs:
                st.caption("暂无待审核改班申请。")
            for _rq in _reqs:
                html('<div class="card card-warn"><b>#%d %s</b>　%s　%s → <b>%s</b><div class="small-note">理由：%s</div></div>' % (
                    _rq["id"], esc(_rq["person_name"]), rules.fmt_md(_rq["work_date"]),
                    esc(_rq["current_shift"]), esc(_rq["requested_shift"]), esc(_rq["reason"])))
                _r_opinion = st.text_input("审核意见（驳回必填；批准违规改班时作为强制理由）", key="bw_chg_opinion_%d" % _rq["id"])
                _rc1, _rc2 = st.columns(2)
                if _rc1.button("通过改班", type="primary", key="btn_bw_chg_ok_%d" % _rq["id"]):
                    _rr = biweek.review_change_request(_rq["id"], True, _r_opinion, _role)
                    set_flash("success" if _rr.get("ok") else "error",
                              ("已通过 %s 的改班申请：%s %s → %s%s。" % (_rq["person_name"], rules.fmt_md(_rq["work_date"]), _rq["current_shift"], _rq["requested_shift"], "（强制，理由已留痕）" if _rr.get("forced") else "（已留痕）")) if _rr.get("ok") else (_rr.get("msg") or "审核失败"))
                    st.rerun()
                if _rc2.button("驳回改班", key="btn_bw_chg_no_%d" % _rq["id"]):
                    _rr = biweek.review_change_request(_rq["id"], False, _r_opinion, _role)
                    set_flash("success" if _rr.get("ok") else "error",
                              ("已驳回 %s 的改班申请并留痕。" % _rq["person_name"]) if _rr.get("ok") else (_rr.get("msg") or "审核失败"))
                    st.rerun()
            _done_reqs = [r for r in biweek.list_change_requests(period_key=period_key, approver_role=_role) if r["status"] != "待审核"][:5]
            if _done_reqs:
                _dlines = "；".join("#%d %s %s %s→%s（%s）" % (
                    r["id"], r["person_name"], rules.fmt_md(r["work_date"]), r["current_shift"], r["requested_shift"], r["status"]) for r in _done_reqs)
                html('<div class="small-note">已处理改班申请：%s</div>' % esc(_dlines))

    # ---- 人工修改排班（仅科主任 / 护士长） ----
    if meta is not None:
        st.markdown("#### 人工修改排班")
        _edit_all = is_approver()
        _edit_doc = is_doc_scheduler()
        _edit_nurse = is_nurse_scheduler()
        if not (_edit_all or _edit_doc or _edit_nurse):
            st.caption("普通人员仅可查看排班、确认本人排班与申请改班；人工修改排班仅科主任 / 护士长可操作（另开放副主任医师 / N3 各自板块排班修改）。")
        else:
            _erows = biweek.get_period_rows(period_key)
            _pmap_all = {p["id"]: p for p in db.get_persons()}
            _allowed_cats = None if _edit_all else (("医生", "医助") if _edit_doc else ("护士",))
            _pnames = []
            for _r in _erows:
                _p = _pmap_all.get(_r["person_id"])
                if (_p is not None and _p.get("status") == "在岗"
                        and (_allowed_cats is None or _p.get("category") in _allowed_cats)
                        and _p["name"] not in _pnames):
                    _pnames.append(_p["name"])
            if not _pnames:
                st.caption("当前周期暂无可修改排班。")
            else:
                _grid_rows = biweek.get_period_rows(period_key)
                _grid_persons = [_pmap_all[next(pid for pid in _pmap_all if _pmap_all[pid]["name"] == nm)] for nm in _pnames]
                _grid_lk = biweek.rows_lookup(_grid_rows)
                _gdates = biweek.period_dates(period_key)
                _col_labels = [_tl_date_label(d) for d in _gdates]
                _col_to_ds = dict(zip(_col_labels, _gdates))
                _grid_data = []
                _grid_styles = []
                for _gp in _grid_persons:
                    _rv = []
                    _rs = []
                    for _gd in _gdates:
                        _gr = _grid_lk.get((_gp["id"], _gd)) or {}
                        _gv = _gr.get("shift") or "休"
                        _rv.append(_gv + ("·待确认" if int(_gr.get("tentative") or 0) == 1 else ""))
                        _rs.append("background-color:rgba(255,179,92,.16);color:#ffcf9a;" if int(_gr.get("tentative") or 0) == 1 else "")
                    _grid_data.append(_rv)
                    _grid_styles.append(_rs)
                _grid_df = pd.DataFrame(_grid_data, index=[p["name"] for p in _grid_persons], columns=_col_labels)
                _style_df = pd.DataFrame(_grid_styles, index=_grid_df.index, columns=_grid_df.columns)
                st.caption("点击下方排班表格子可快速定位该人员与日期进行修改：")
                try:
                    _ev = st.dataframe(_grid_df.style.apply(lambda _: _style_df, axis=None), key="bw_click_grid",
                                       on_select="rerun", selection_mode="single-cell", use_container_width=True, height=360)
                except Exception:
                    _ev = st.dataframe(_grid_df, key="bw_click_grid", on_select="rerun", selection_mode="single-cell",
                                       use_container_width=True, height=360)
                try:
                    _sel = getattr(_ev, "selection", None)
                    if _sel is None and isinstance(_ev, dict):
                        _sel = _ev.get("selection")
                    _cells = []
                    if _sel is not None:
                        _cells = _sel.get("cells", []) if isinstance(_sel, dict) else list(getattr(_sel, "cells", []) or [])
                    if _cells:
                        _c0 = _cells[0]
                        if isinstance(_c0, dict):
                            _ri, _cj = _c0.get("row"), _c0.get("column")
                        elif isinstance(_c0, (tuple, list)):
                            _ri, _cj = _c0[0], _c0[1]
                        else:
                            _ri, _cj = getattr(_c0, "row", None), getattr(_c0, "column", None)
                        if _ri is not None and _cj is not None and ss.get("_bw_grid_last") != (_ri, _cj):
                            ss["_bw_grid_last"] = (_ri, _cj)
                            if isinstance(_ri, str) and _ri in _grid_df.index:
                                _gn = _ri
                            else:
                                _gn = _grid_df.index[int(_ri)]
                            if isinstance(_cj, str) and _cj in _col_to_ds:
                                _gds = _col_to_ds[_cj]
                            else:
                                _gds = _gdates[int(_cj)]
                            _gpid = next((p["id"] for p in _grid_persons if p["name"] == _gn), 0)
                            _grow = _grid_lk.get((_gpid, _gds)) or {}
                            ss["bw_edit_person"] = _gn
                            ss["bw_edit_date"] = _tl_date_label(_gds)
                            ss["bw_edit_shift"] = _grow.get("shift") or "休"
                            ss["bw_edit_anchor"] = "已定位：%s · %s · 当前班次 %s，请选择新班次后保存修改。" % (
                                _gn, _tl_date_label(_gds), _grow.get("shift") or "休")
                            st.rerun()
                except Exception:
                    pass
                if ss.get("bw_edit_anchor"):
                    html('<div class="small-note">%s</div>' % esc(str(ss.get("bw_edit_anchor"))))
                if ss.get("bw_edit_person") not in _pnames:
                    ss["bw_edit_person"] = _pnames[0]
                _dlist = biweek.period_dates(period_key)
                _dmap = {_tl_date_label(d): d for d in _dlist}
                _dlabel_opts = list(_dmap.keys())
                if ss.get("bw_edit_date") not in _dlabel_opts:
                    ss["bw_edit_date"] = _dlabel_opts[0]
                e1, e2, e3 = st.columns([1.25, 1.25, 1.15])
                sel_pn = e1.selectbox("人员", _pnames, key="bw_edit_person")
                sel_dl = e2.selectbox("日期", _dlabel_opts, key="bw_edit_date")
                sel_wd = _dmap[sel_dl]
                _p = _pmap_all.get(next((pid for pid in _pmap_all if _pmap_all[pid]["name"] == sel_pn), 0))
                _row = biweek.rows_lookup(_erows).get((_p["id"], sel_wd)) if _p else None
                _opts = biweek._person_allowed_shifts(_p)
                _cur_shift = (_row or {}).get("shift") or ""
                if ss.get("bw_edit_shift") not in _opts:
                    ss["bw_edit_shift"] = _cur_shift if _cur_shift in _opts else _opts[0]
                new_shift = e3.selectbox("新班次", _opts, key="bw_edit_shift")
                st.caption("当前：%s（%s）｜ 新班次：%s" % (
                    _cur_shift or "—", (_row or {}).get("group_name") or "—", new_shift))
                if _p is None or _row is None:
                    st.caption("请选择有效人员与日期。")
                else:
                    pv = biweek.preview_manual_edit(period_key, _p["id"], sel_wd, new_shift)
                    if not pv.get("ok"):
                        st.caption(pv.get("msg") or "请选择与当前班次不同的新班次。")
                    else:
                        if pv["relevant"]:
                            html('<div class="warn-box">校验提示：本次修改涉及 %d 条违规：%s<br/>如确认修改，请填写理由后点击「强制保存修改」。</div>' % (
                                len(pv["relevant"]), esc("；".join(v["message"] for v in pv["relevant"]))))
                        else:
                            html('<div class="ok-box">校验通过：修改后不新增相关违规（当前违规 %d → %d 处）。</div>' % (
                                pv["before_count"], pv["after_count"]))
                        if pv["resolved"]:
                            html('<div class="small-note">可消除 %d 条违规：%s</div>' % (
                                len(pv["resolved"]), esc("；".join(v["message"] for v in pv["resolved"]))))
                        reason = ""
                        if pv["relevant"]:
                            reason = st.text_input("强制修改理由（必填）", key="bw_edit_reason",
                                                   placeholder="例如：科室临时调整，已协调人员")
                        _btn_label = "强制保存修改" if pv["relevant"] else "保存修改"
                        if st.button(_btn_label, type="primary", key="btn_bw_edit_save"):
                            res = biweek.apply_manual_edit(period_key, _p["id"], sel_wd, new_shift, op(),
                                                           forced=bool(pv["relevant"]), reason=reason)
                            if res.get("ok"):
                                set_flash("success", "已修改双周排班：%s %s %s → %s%s。" % (
                                    _p["name"], _tl_date_label(sel_wd), pv["old_shift"], new_shift,
                                    "（强制，理由已留痕）" if res.get("forced") else "（已留痕）"))
                            else:
                                set_flash("error", res.get("msg") or "修改失败")
                            st.rerun()

    # ---- 人工修改留痕（本周期逐条列出） ----
    if meta is not None:
        st.markdown("#### 人工修改留痕")
        _plog = "双周周期 %s ~ %s" % (info["start_date"], info["end_date"])
        _mods = [l for l in db.get_logs(module="排班")
                 if l.get("action") in ("双周排班人工修改", "双周排班人工修改（强制）")
                 and _plog in (l.get("target") or "")]
        if not _mods:
            st.caption("本周期暂无人工修改记录。")
        else:
            _modexp = pd.DataFrame([{"时间": _l.get("ts") or "", "操作人": _l.get("operator") or "",
                                     "人员/对象": ((_l.get("target") or "").replace(_plog, "").strip(" ·") or "—"),
                                     "操作": _l.get("action") or "", "原班次": _l.get("old_value") or "",
                                     "新班次": _l.get("new_value") or "", "是否强制": "是" if int(_l.get("forced") or 0) == 1 else "否",
                                     "理由": _l.get("reason") or "", "校验明细": _l.get("detail") or ""} for _l in _mods])
            export_button(_modexp, "双周人工修改留痕_%s.csv" % info["start_date"], "btn_bw_audit_export")
            for _l in _mods[:50]:
                _forced = int(_l.get("forced") or 0) == 1
                _who = (_l.get("target") or "").replace(_plog, "").strip(" ·")
                html('<div class="card" style="padding:8px 12px;margin-bottom:6px;"><b>%s</b> %s　%s　%s → <b>%s</b>'
                     '<div class="small-note">操作人：%s%s%s</div></div>' % (
                         esc(_l.get("ts") or ""), badge("人工修改 · 强制" if _forced else "人工修改", "yellow" if _forced else "green"),
                         esc(_who or "—"), esc(_l.get("old_value") or ""), esc(_l.get("new_value") or ""),
                         esc(_l.get("operator") or ""),
                         ("　理由：" + esc(_l.get("reason") or "")) if _forced else "",
                         ("　" + esc(_l.get("detail") or "")) if _l.get("detail") else ""))

    # ---- 双周待替班缺口 ----
    st.markdown("#### 本周期双周待替班缺口")
    gaps = []
    if meta is not None:
        gaps = [g for g in leave.list_gaps(status="待替班") if (g.get("scope") or "月度") == "双周" and g.get("period_key") == period_key]
    if not gaps:
        st.caption("本周期暂无待替班缺口。")
    for gap in gaps:
        _render_gap_card(gap, rules.get_config(), prefix="bw")


# ===========================================================================
# 4. 请休假（含替班联动）
# ===========================================================================
def page_leave():
    st.title("请休假")
    show_flash()
    cfg = rules.get_config()
    persons = db.get_persons()
    p_by_id = {p["id"]: p for p in persons}

    st.subheader("一、假种额度")
    quotas = leave.get_all_quotas()
    qrows = []
    for q in quotas:
        p = q["person"]
        a = q["quotas"]["年假"]
        b = q["quotas"]["调休"]
        c = q["quotas"]["病假"]
        d = q["quotas"]["事假"]
        e = q["quotas"]["婚假"]
        f = q["quotas"]["产假/陪产假"]
        g = q["quotas"]["育儿假"]
        h = q["quotas"]["学习假"]
        qrows.append({
            "姓名": p["name"], "类别": p["category"], "职称": p["title"], "状态": p["status"],
            "年假总额": a["total"], "年假已用": a["used"], "年假余额": a["remaining"],
            "调休总额": b["total"], "调休已用": b["used"], "调休余额": b["remaining"],
            "病假余额": c["remaining"], "事假余额": d["remaining"],
            "婚假余额": e["remaining"], "产假/陪产假余额": f["remaining"],
            "育儿假余额": g["remaining"], "学习假余额": h["remaining"],
        })
    st.dataframe(pd.DataFrame(qrows), use_container_width=True, hide_index=True)
    export_button(pd.DataFrame(qrows), "请休假额度台账_%s.csv" % db.current_month(), "btn_leave_quota_export")
    st.caption("婚假/育儿假额度参数可在「智能排班 · 规则配置」调整；额度人工修正由审核人办理并留痕。")
    if is_approver():
        with st.expander("额度人工调整（必填理由，全程留痕）", expanded=False):
            in_pool = [p for p in persons if p["status"] == "在岗"]
            in_pool_names = [p["name"] for p in in_pool]
            qa1, qa2, qa3 = st.columns([1.2, 1, 1.6])
            if ss.get("qa_person") not in in_pool_names:
                ss["qa_person"] = in_pool_names[0] if in_pool_names else ""
            qa_person = qa1.selectbox("人员", in_pool_names, key="qa_person")
            qa_type = qa2.selectbox("假种", leave.QUOTA_TYPES, key="qa_type")
            qa_delta = qa3.number_input("调整天数（正数增加 / 负数减少）", min_value=-30.0, max_value=30.0, value=0.0, step=0.5, format="%.1f", key="qa_delta")
            qa_reason = st.text_input("调整理由（必填）", key="qa_reason", placeholder="例如：补录院龄年假 / 调休折算人工修正")
            if st.button("确认调整额度", key="btn_qa_submit"):
                pid = next(x for x in in_pool if x["name"] == qa_person)["id"]
                res = leave.add_quota_adjustment(pid, qa_type, qa_delta, qa_reason, op())
                if res["ok"]:
                    set_flash("success", "已调整 %s 的%s额度 %+.1f 天并留痕。" % (qa_person, qa_type, qa_delta))
                else:
                    set_flash("error", res["msg"])
                st.rerun()
    else:
        html('<div class="info-box">额度人工调整由审核人（科主任 / 护士长）办理。</div>')

    st.divider()
    st.subheader("二、发起请假申请")
    st.caption("规则说明：提前期、单级审核、演示推荐请假与替班联动详见右上角「ⓘ 使用说明」。")
    demo_date = leave.recommended_leave_date()
    in_pool = [p for p in persons if p["status"] == "在岗"]
    in_pool_names = [p["name"] for p in in_pool]
    _lv_actor = db.get_current_actor() or {}
    _lv_can_proxy = bool(_lv_actor.get("is_approver")) and (_lv_actor.get("role") in ("科主任", "护士长"))
    if _lv_can_proxy:
        _lv_person_opts = in_pool_names
    else:
        _lv_self = _lv_actor.get("name") or ""
        _lv_person_opts = [_lv_self] if _lv_self in in_pool_names else (["李婷"] if "李婷" in in_pool_names else in_pool_names[:1])
    if ss.get("lv_person") not in _lv_person_opts:
        ss["lv_person"] = _lv_actor.get("name") if _lv_actor.get("name") in _lv_person_opts else (_lv_person_opts[0] if _lv_person_opts else "")
    if "lv_start" not in ss or not isinstance(ss.get("lv_start"), date):
        ss["lv_start"] = demo_date
    if "lv_end" not in ss or not isinstance(ss.get("lv_end"), date):
        ss["lv_end"] = demo_date
    if "lv_type" not in ss:
        ss["lv_type"] = "年假"
    l1, l2, l3, l4 = st.columns([1.2, 1, 1, 1])
    lv_person_name = l1.selectbox("请假人员", _lv_person_opts, key="lv_person")
    lv_type = l2.selectbox("假种", leave.LEAVE_TYPES, key="lv_type")
    lv_start = l3.date_input("开始日期", key="lv_start")
    lv_end = l4.date_input("结束日期", key="lv_end")
    lv_reason = st.text_input("请假事由（必填）", key="lv_reason", placeholder="例如：年假回乡探亲 / 家中有事")
    _lv_proxy_reason = ""
    if _lv_can_proxy and lv_person_name != (_lv_actor.get("name") or ""):
        _lv_proxy_reason = st.text_input("代办理由（为他人代办必填，将留痕）", key="lv_proxy_reason",
                                         placeholder="例如：本人无法操作，由科主任 / 护士长代办申请")
    lv_p = next(x for x in in_pool if x["name"] == lv_person_name)
    if lv_end < lv_start:
        html('<div class="err-box">结束日期不能早于开始日期。</div>')
    elif lv_start.strftime("%Y-%m") != lv_end.strftime("%Y-%m"):
        html('<div class="err-box">请假起止日期须在同一个自然月内（便于按当月排班计算涉及班次与替班缺口）。</div>')
    else:
        days = (lv_end - lv_start).days + 1
        has_bw, has_month = leave._has_schedule_source(lv_start, lv_end)
        notice_days = (lv_start - date.today()).days
        required_role = "护士长" if lv_p["category"] == "护士" else "科主任"
        adv_b = badge("提前期 %d 天·满足 ≥7 天" % notice_days, "green") if notice_days >= 7 else badge("不足提前期 %d 天·需特批" % notice_days, "yellow")
        if not has_bw and not has_month:
            html('<div class="err-box">暂无排班，无法计算涉及班次，暂不能提交。请先在「智能排班」生成双周排班草稿，或改选已有排班的日期。</div>')
        else:
            inv = leave.compute_involved_shifts(lv_p["id"], lv_start, lv_end)
            q = leave.get_quota(lv_p["id"], lv_type)
            inv_text = "、".join("%s %s（%s，%s）" % (rules.fmt_md(x["work_date"]), rules.shift_label(x["shift"]), x["group_name"], x.get("scope") or "月度") for x in inv) or "无（请假期间无排班班次）"
            quota_txt = "剩余额度 %.1f 天，本次申请 %d 天%s" % (q["remaining"], days, "（额度不足，请先人工调整额度）" if q["remaining"] < days else "")
            html('<div class="%s">排班来源：<b>%s</b>；涉及班次 <b>%d</b> 个 —— %s。<br/>%s额度：%s。<br/>提前期：%s；单级审核：<b>%s</b>（%s → %s）</div>' % (
                "info-box" if (q["remaining"] >= days and notice_days >= 7) else "warn-box",
                "双周优先 / 月度兜底", len(inv), esc(inv_text), esc(lv_type), esc(quota_txt), adv_b,
                required_role, lv_p["category"], required_role))
    if st.button("提交请假申请（提交单级审核）", type="primary", key="btn_lv_submit"):
        res = leave.submit_leave(lv_p["id"], lv_type, lv_start, lv_end, lv_reason, op(), proxy_reason=_lv_proxy_reason)
        if res["ok"]:
            _ok_msg = "已提交请假申请：%s · %s · %s 至 %s（%d 天），待 %s 审核；涉及班次 %d 个；提前期 %d 天%s。" % (
                lv_person_name, lv_type, rules.fmt_md(lv_start.isoformat()), rules.fmt_md(lv_end.isoformat()),
                (lv_end - lv_start).days + 1, res.get("required_role", ""), len(res["involved"]), res.get("notice_days", 0),
                "" if res.get("advance_ok", 1) else "（不足 7 天，通过须特批说明）")
            ss["lv_feedback"] = ("success", _ok_msg + " 下一步：点击右上角「退出登录」→ 选择审核人账号（护士长 吴雅芳 / 科主任 陈志远）登录 → 左侧「审核中心」或「请休假」即可看到该申请并审核。")
            set_flash("success", _ok_msg)
            clear_widget_state("lv_reason")
        else:
            ss["lv_feedback"] = ("error", res["msg"])
            set_flash("error", res["msg"])
        st.rerun()
    _lv_fb = ss.pop("lv_feedback", None)
    if isinstance(_lv_fb, (list, tuple)) and len(_lv_fb) == 2:
        html('<div class="%s" id="lv_submit_feedback">%s</div>' % (
            "ok-box" if _lv_fb[0] == "success" else "err-box", esc(_lv_fb[1])))

    st.divider()
    _lvh, _lvr = st.columns([5, 1.25])
    _lvh.subheader("三、审核（单级：护士→护士长；医生/医助→科主任，可驳回并填写意见）")
    _lvr.button("刷新申请列表", key="btn_lv_refresh", use_container_width=True)
    st.caption("如在其他浏览器窗口刚提交/审核申请，点击「刷新申请列表」即可看到最新数据。")
    leaves = leave.list_leaves()
    if not leaves:
        st.caption("暂无请假申请。")
    for lv in leaves:
        st_kind = {"待审核": "yellow", "已批准": "green", "已驳回": "red", "待护士长初审": "yellow", "待科主任终审": "yellow"}.get(lv["status"], "grey")
        required = lv.get("required_role") or ("护士长" if lv["category"] == "护士" else "科主任")
        adv_ok = int(lv.get("advance_ok", 1) or 0) == 1
        notice = int(lv.get("notice_days") or 0)
        adv_b = badge("提前期 %d 天·合规" % notice, "green") if adv_ok else badge("不足提前期 %d 天·需特批" % notice, "yellow")
        inv = lv["involved"]
        inv_text = "、".join("%s %s（%s，%s）" % (rules.fmt_md(x["work_date"]), rules.shift_label(x["shift"]), x["group_name"], x.get("scope") or "月度") for x in inv) or "无"
        trail = []
        if lv.get("reviewed_at"):
            trail.append("%s 审核：%s（%s）%s" % (
                lv.get("reviewer") or required, lv.get("reviewer") or required, lv.get("reviewed_at") or "",
                ("；意见：" + (lv.get("review_opinion") or "")) if lv.get("review_opinion") else ""))
        if lv.get("first_time"):
            trail.append("历史两级审批·护士长初审：%s（%s）%s" % (
                lv.get("first_reviewer") or "", lv.get("first_time") or "",
                ("意见：" + (lv.get("first_opinion") or "")) if lv.get("first_opinion") else ""))
        if lv.get("second_time"):
            trail.append("历史两级审批·科主任终审：%s（%s）%s" % (
                lv.get("second_reviewer") or "", lv.get("second_time") or "",
                ("意见：" + (lv.get("second_opinion") or "")) if lv.get("second_opinion") else ""))
        html('<div class="card"><b>#%d %s</b> %s %s %s · %s 至 %s（%d 天）　<span style="color:var(--text-2);">审核人：%s</span>'
             '<div style="font-size:13.5px;color:var(--text-2);line-height:1.8;margin-top:4px;">事由：%s<br/>'
             '涉及班次 %d 个（双周优先/月度兜底）：%s<br/>审批轨迹：%s</div></div>' % (
                 lv["id"], esc(lv["person_name"]), badge(lv["status"], st_kind), badge(lv["leave_type"], "blue"), adv_b,
                 rules.fmt_md(lv["start_date"]), rules.fmt_md(lv["end_date"]), lv["days"], esc(required),
                 esc(lv["reason"]), len(inv), esc(inv_text),
                 esc("；".join(trail) if trail else "尚未审核")))
        if lv["status"] == "待审核":
            if op() != required:
                st.caption("该申请须由 %s（%s）审核。" % (required, APPROVER_NAMES.get(required, "")))
            else:
                a1, a2, a3 = st.columns([3.2, 1.2, 0.9])
                opinion = a1.text_input("审核意见（通过可留空；不足提前 7 天特批通过或驳回必填）", key="lv_opinion_%d" % lv["id"])
                if a2.button("审核通过（%s）" % required, type="primary", key="btn_lv_ok_%d" % lv["id"], use_container_width=True):
                    res = leave.review_leave(lv["id"], True, opinion, op())
                    if res["ok"]:
                        set_flash("success", "%s 审核通过（%s）：已批准并自动生成替班缺口 %d 个（状态：待替班）。" % (lv["person_name"], required, res.get("gaps", 0)))
                    else:
                        set_flash("error", res["msg"])
                    st.rerun()
                if a3.button("驳回", key="btn_lv_no_%d" % lv["id"], use_container_width=True):
                    res = leave.review_leave(lv["id"], False, opinion, op())
                    if res["ok"]:
                        set_flash("warning", "%s 的请假申请已被驳回（%s），意见已留痕。" % (lv["person_name"], required))
                    else:
                        set_flash("error", res["msg"])
                    st.rerun()

    st.divider()
    st.subheader("四、替班缺口与推荐（双周 / 月度；由对应负责人确认）")
    pending = leave.list_gaps(status="待替班")
    if not pending:
        html('<div class="ok-box">当前没有待替班缺口。</div>')
    for gap in pending:
        _render_gap_card(gap, cfg, prefix="sub")

    done = leave.list_gaps(status="已补齐")
    if done:
        with st.expander("已补齐的替班记录（%d 条）" % len(done), expanded=False):
            drows = []
            for g in done:
                scope = g.get("scope") or "月度"
                drows.append({
                    "缺口编号": g["id"], "范围": scope,
                    "周期/月份": ssm.period_range(g.get("period_key") or "") if scope == "双周" else (g["month"] or ""),
                    "日期": g["gap_date"], "请假人": g["person_name"],
                    "原班次": rules.shift_label(g["shift"]), "组别": g["group_name"], "替班人": g.get("filled_by_name") or "—",
                    "方式": g.get("fill_mode") or "", "是否强制": "是" if g.get("fill_forced") else "否",
                    "理由": g.get("fill_reason") or "", "操作人": g.get("operator") or "", "补齐时间": g.get("filled_time") or "",
                })
            st.dataframe(pd.DataFrame(drows), use_container_width=True, hide_index=True)
            export_button(pd.DataFrame(drows), "已补齐替班记录.csv", "btn_leave_done_export")


# ===========================================================================
# 5. 考勤
# ===========================================================================
def _page_attendance_v027_legacy():
    st.title("考勤")
    show_flash()
    cm = db.current_month()
    st.subheader("本月考勤异常（%s，按排班表比对签到，预置 3 条：迟到 2 次 + 漏打卡 1 次）" % cm)
    html('<div class="small-note">扣分口径：%s</div>' % esc(attendance.PENALTY_RULE_TEXT))
    if not is_approver():
        html('<div class="info-box">考勤异常核销、补卡审批与调休额度调整由审核人（科主任 / 护士长）办理。</div>')
    excs = attendance.list_exceptions(cm)
    if not excs:
        html('<div class="ok-box">本月暂无考勤异常记录。</div>')
    for e in excs:
        kind_b = badge(e["exc_type"], "red" if e["exc_type"] == "迟到" else "yellow")
        st_b = badge(e["status"], "red" if e["status"] == "待处理" else ("green" if e["status"] in ("已核销", "已补卡通过") else "grey"))
        handled_text = ""
        if e.get("handled_at"):
            handled_text = "<br/>处理：%s（%s）意见：%s" % (esc(e.get("handler") or ""), esc(e.get("handled_at") or ""), esc(e.get("opinion") or ""))
        html('<div class="card %s"><b>#%d %s</b> %s　%s　%s　<span style="color:var(--text-2);">%s</span>　扣分：原 %d 分 → 当前 <b>%d 分</b>'
             '<div style="font-size:13px;color:var(--text-2);margin-top:4px;">说明：%s%s</div></div>' % (
                 "card-danger" if e["status"] == "待处理" else "card-ok", e["id"], esc(e["person_name"]), kind_b, st_b,
                 rules.fmt_md(e["work_date"]), WD_CN[db.parse_date(e["work_date"]).weekday()],
                 int(e.get("penalty") or 0), int(e.get("effective_penalty") or 0), esc(e.get("detail") or ""), handled_text))
        if e["status"] == "待处理" and is_approver():
            if e["exc_type"] == "迟到":
                c1, c2 = st.columns([3.4, 1.2])
                opinion = c1.text_input("核销备注/理由（必填，将留痕）", key="att_op_%d" % e["id"], placeholder="例如：因抢救病人交接导致迟到，科室已核实")
                if c2.button("人工核销", type="primary", key="btn_att_late_%d" % e["id"], use_container_width=True):
                    res = attendance.handle_late(e["id"], opinion, op())
                    if res["ok"]:
                        set_flash("success", "已人工核销 %s %s 迟到异常：扣分取消并留痕。" % (e["person_name"], rules.fmt_md(e["work_date"])))
                    else:
                        set_flash("error", res["msg"])
                    st.rerun()
            else:
                c1, c2, c3 = st.columns([3.2, 1.1, 1.1])
                opinion = c1.text_input("补卡审批意见（必填，将留痕）", key="att_op_%d" % e["id"], placeholder="例如：经核实当日正常出勤，同意补卡")
                if c2.button("通过补卡", type="primary", key="btn_att_pass_%d" % e["id"], use_container_width=True):
                    res = attendance.handle_missing_punch(e["id"], True, opinion, op())
                    if res["ok"]:
                        set_flash("success", "已通过 %s %s 补卡审批：扣分取消并留痕。" % (e["person_name"], rules.fmt_md(e["work_date"])))
                    else:
                        set_flash("error", res["msg"])
                    st.rerun()
                if c3.button("驳回补卡", key="btn_att_rej_%d" % e["id"], use_container_width=True):
                    res = attendance.handle_missing_punch(e["id"], False, opinion, op())
                    if res["ok"]:
                        set_flash("warning", "已驳回 %s %s 补卡申请：维持原扣分并留痕。" % (e["person_name"], rules.fmt_md(e["work_date"])))
                    else:
                        set_flash("error", res["msg"])
                    st.rerun()

    st.divider()
    st.subheader("本月考勤自动统计（%s 排班口径）" % cm)
    stats = attendance.get_attendance_stats(cm)
    # 展示层统一为字符串列（所有列均为 str dtype，Arrow 序列化安全）；缺失/不适用单元格为空串，避免显示 None/NaN 字样
    rows = []
    for s in stats:
        if s["status"] != "在岗":
            rows.append({"姓名": str(s["name"]), "类别": str(s["category"]), "状态": str(s["status"]), "出勤班次": "", "夜班数": "",
                         "夜班工时(h)": "", "总工时(h)": "", "加班工时(h)": "", "调休换算(天)": "",
                         "本月异常数": "", "异常扣分": ""})
        else:
            rows.append({"姓名": str(s["name"]), "类别": str(s["category"]), "状态": str(s["status"]), "出勤班次": "%d" % int(s["shifts"]),
                         "夜班数": "%d" % int(s["night_shifts"]), "夜班工时(h)": "%d" % int(s["night_hours"]),
                         "总工时(h)": "%d" % int(s["total_hours"]), "加班工时(h)": "%d" % int(s["overtime_hours"]),
                         "调休换算(天)": "%.1f" % float(s["comp_days"]), "本月异常数": "%d" % int(s["exc_count"]),
                         "异常扣分": "%d" % int(s["penalty_points"])})
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
    html('<div class="small-note">口径：出勤班次 = 本月排班非休班次数；夜班工时 = 护士 N 班、医生病房夜班/急诊夜班（一线/二线）× 8h；'
         '加班工时 = 按周一至周日统计，每人每周工时超过 40h 的部分累计（每班 8h）；调休额度 = 加班工时 ÷ 8 换算为天（再加人工调整）。'
         '支援中人员显示「支援中」，不参与签到异常统计。吴雅芳（机动）每周 6 班 = 48h（≤周工时上限 50h），用于展示加班 → 调休换算。</div>')
    wy = next((s for s in stats if s["name"] == "吴雅芳"), None)
    if wy is not None and wy["status"] == "在岗":
        html('<div class="info-box">示例：%s 本月出勤 %d 班、总工时 %dh、加班工时 %dh → 调休换算 %.1f 天（另加人工调整）。</div>' % (
            wy["name"], wy["shifts"], wy["total_hours"], wy["overtime_hours"], wy["comp_days"]))

    if is_approver():
        st.markdown("**调休额度人工调整（必填理由，留痕）**")
        in_pool = [p for p in db.get_persons() if p["status"] == "在岗"]
        in_pool_names = [p["name"] for p in in_pool]
        if "att_adj_person" not in ss or ss.get("att_adj_person") not in in_pool_names:
            ss["att_adj_person"] = "吴雅芳" if "吴雅芳" in in_pool_names else in_pool_names[0]
        a1, a2, a3 = st.columns([1.2, 1, 1.6])
        adj_name = a1.selectbox("人员", in_pool_names, key="att_adj_person")
        adj_delta = a2.number_input("调休调整天数（正/负）", min_value=-20.0, max_value=20.0, value=0.0, step=0.5, format="%.1f", key="att_adj_delta")
        adj_reason = a3.text_input("调整理由（必填）", key="att_adj_reason", placeholder="例如：上月加班补折算调休 1 天")
        adj_p = next(x for x in in_pool if x["name"] == adj_name)
        cur_q = leave.get_quota(adj_p["id"], "调休")
        html('<div class="small-note">%s 当前调休：本月加班换算 %.1f 天 + 人工调整 %+.1f 天 = 总额 %.1f 天，已用 %.1f 天，余额 %.1f 天。</div>' % (
            esc(adj_name), cur_q["base"], cur_q["adjust"], cur_q["total"], cur_q["used"], cur_q["remaining"]))
        if st.button("确认调整调休额度", key="btn_att_adj"):
            res = leave.add_quota_adjustment(adj_p["id"], "调休", adj_delta, adj_reason, op())
            if res["ok"]:
                set_flash("success", "已调整 %s 调休额度 %+.1f 天并留痕。" % (adj_name, adj_delta))
            else:
                set_flash("error", res["msg"])
            st.rerun()


def page_attendance():
    st.title("考勤")
    show_flash()
    cm = db.current_month()
    cfg = rules.get_config()
    html('<div class="card card-info"><b>考勤口径</b>：上班迟到阈值 <b>%s</b> 分钟、下班早退阈值 <b>%s</b> 分钟（可在「智能排班 · 规则配置」调整）。</div>' % (
        esc(str(cfg.get("att_late_threshold", 15))), esc(str(cfg.get("att_early_threshold", 15)))))

    # ---------------- 一、模拟打卡 ----------------
    st.subheader("一、模拟打卡（现场演示）")
    if is_approver():
        st.caption("模拟写入一条打卡记录并即时判定；留空一项可模拟漏打卡。")
        all_names = [p["name"] for p in db.get_persons()]
        if ss.get("att_sim_person") not in all_names:
            ss["att_sim_person"] = "徐丽丽" if "徐丽丽" in all_names else (all_names[0] if all_names else "")
        month_first = date(int(cm[:4]), int(cm[5:7]), 1)
        month_last = date(int(cm[:4]), int(cm[5:7]), db.month_days(cm))
        today_d = date.today()
        dflt_d = today_d if month_first <= today_d <= month_last else month_last
        if not isinstance(ss.get("att_sim_date"), date) or not (month_first <= ss.get("att_sim_date") <= month_last):
            ss["att_sim_date"] = dflt_d
        s1, s2, s3, s4 = st.columns([1.2, 1.1, 1.2, 1.2])
        sim_name = s1.selectbox("模拟打卡人员", all_names, key="att_sim_person")
        sim_date = s2.date_input("打卡日期", min_value=month_first, max_value=month_last, key="att_sim_date")
        sim_in = s3.text_input("上班打卡 HH:MM", key="att_sim_in", placeholder="HH:MM，如 08:00；N / 夜班填 23:50")
        sim_out = s4.text_input("下班打卡 HH:MM", key="att_sim_out", placeholder="HH:MM，如 16:05；留空=未打下班卡")
        if st.button("写入打卡记录（模拟）", type="primary", key="btn_att_sim_punch"):
            sim_p = db.get_person_by_name(sim_name)
            res = attendance.simulate_punch(sim_p["id"] if sim_p else 0, sim_date, sim_in, sim_out, op())
            if res.get("ok"):
                set_flash("success", "模拟打卡已写入：%s %s · 判定结果：%s（%s）" % (
                    sim_name, sim_date.isoformat(), res.get("status"), res.get("note") or ""))
                clear_widget_state("att_sim_in")
                clear_widget_state("att_sim_out")
            else:
                set_flash("error", res.get("msg") or "模拟打卡失败")
            st.rerun()
        st.markdown("**打卡台账上传导入（Word / Excel / PDF）**")
        st.caption("表头需含：姓名、日期（YYYY-MM-DD）、上班打卡、下班打卡（HH:MM，可留空模拟漏打卡）。")
        _att_up = st.file_uploader("上传打卡台账文件（.docx / .xlsx / .pdf）", type=["docx", "xlsx", "pdf"], key="att_upload_file")
        if _att_up is not None:
            st.caption("已选择：%s（%d 字节）" % (_att_up.name, len(_att_up.getvalue())))
        if st.button("导入打卡台账", key="btn_att_upload_import"):
            if _att_up is None:
                set_flash("error", "请先选择要上传的打卡台账文件。")
            else:
                _att_res = attendance.import_punch_ledger(_att_up.name, _att_up.getvalue(), op())
                ss["att_upload_result"] = _att_res
                if _att_res.get("ok"):
                    set_flash("success", "打卡台账已导入：%s；有效导入 %d 条，跳过 %d 条。" % (
                        _att_res.get("file_type") or "", int(_att_res.get("imported") or 0), len(_att_res.get("errors") or [])))
                else:
                    set_flash("error", _att_res.get("msg") or "导入失败")
            st.rerun()
        _att_up_res = ss.pop("att_upload_result", None)
        if isinstance(_att_up_res, dict):
            if _att_up_res.get("ok"):
                html('<div class="ok-box">台账导入完成（%s）：有效导入 <b>%d</b> 条，跳过 <b>%d</b> 条。</div>' % (
                    esc(_att_up_res.get("file_type") or ""), int(_att_up_res.get("imported") or 0), len(_att_up_res.get("errors") or [])))
            else:
                html('<div class="err-box">%s</div>' % esc(_att_up_res.get("msg") or "导入失败"))
            for _er in (_att_up_res.get("errors") or [])[:20]:
                html('<div class="warn-box">第 %s 行 %s：%s</div>' % (
                    esc(str(_er.get("row") or "")), esc(_er.get("name") or ""), esc(_er.get("reason") or "")))
    else:
        html('<div class="info-box">模拟打卡与打卡台账上传由审核人（科主任 / 护士长）办理。</div>')

    # ---------------- 二、补卡申请（员工本人发起 · 负责人审批） ----------------
    st.divider()
    st.subheader("二、补卡申请（员工本人发起 · 负责人审批）")
    _att_actor = db.get_current_actor() or {}
    _att_actor_id = int(_att_actor.get("person_id") or 0)
    _att_actor_name = _att_actor.get("name") or ""
    _att_role = _att_actor.get("role") or ""
    _att_is_appr = bool(_att_actor.get("is_approver")) and _att_role in ("科主任", "护士长")
    in_pool_all = [p for p in db.get_persons() if p["status"] == "在岗"]
    pool_all_names = [p["name"] for p in in_pool_all]
    if _att_is_appr:
        if ss.get("mk_person") not in pool_all_names:
            ss["mk_person"] = _att_actor_name if _att_actor_name in pool_all_names else (pool_all_names[0] if pool_all_names else "")
        mk_person_name = st.selectbox("申请人（本人或授权负责人代办对象）", pool_all_names, key="mk_person")
        mk_person = next((p for p in in_pool_all if p["name"] == mk_person_name), None)
        _mk_is_proxy = bool(mk_person is not None and int(mk_person["id"]) != _att_actor_id)
        if _mk_is_proxy:
            html('<div class="small-note">当前为授权代办：%s 代办对象为 %s（普通员工仅可为本人提交；代办将记录申请人、代申请人、理由与时间）。</div>' % (
                esc(_att_actor_name), esc(mk_person_name)))
    else:
        mk_person = next((p for p in in_pool_all if int(p["id"]) == _att_actor_id), None)
        mk_person_name = mk_person["name"] if mk_person else ""
        _mk_is_proxy = False
        if mk_person is not None:
            html('<div class="info-box">当前申请人：<b>%s（本人）</b>；普通员工只能为本人提交补卡申请，不能替他人申请，也不能直接审批。</div>' % esc(mk_person_name))
    if mk_person is not None:
        _mk_excs = []
        with db.db() as conn:
            _mk_excs = db.rows_to_dicts(conn.execute(
                "SELECT e.* FROM attendance_exceptions e WHERE e.person_id=? AND e.exc_type='漏打卡' AND e.status='待处理' "
                "AND NOT EXISTS (SELECT 1 FROM attendance_makeup_requests m WHERE m.exception_id=e.id AND m.status='待审核') "
                "ORDER BY e.work_date DESC, e.id DESC", (mk_person["id"],)).fetchall())
        if not _mk_excs:
            html('<div class="info-box">%s 当前暂无「漏打卡·待处理」异常可提交补卡申请。</div>' % esc(mk_person_name))
        else:
            _mk_opts = ["#%d · %s · 漏打卡（%s）" % (e["id"], e["work_date"], (e.get("detail") or "")[:32]) for e in _mk_excs]
            if ss.get("mk_exc") not in _mk_opts:
                ss["mk_exc"] = _mk_opts[0]
            _mk_sel_label = st.selectbox("选择本人待补卡异常（仅本人漏打卡待处理）", _mk_opts, key="mk_exc")
            _mk_sel_idx = _mk_opts.index(_mk_sel_label) if _mk_sel_label in _mk_opts else 0
            _mk_sel = _mk_excs[_mk_sel_idx]
            _mk_sel_date = db.parse_date(_mk_sel["work_date"])
            if (not isinstance(ss.get("mk_date"), date)) or ss.get("_mk_sel_exc_id") != _mk_sel["id"]:
                ss["mk_date"] = _mk_sel_date
                ss["_mk_sel_exc_id"] = _mk_sel["id"]
            mk1, mk2 = st.columns([1.1, 1.2])
            mk_date = mk1.date_input("补卡日期（须与异常日期一致）", key="mk_date")
            mk_time = mk2.text_input("补卡时间 HH:MM（填写漏打的上班/下班时间）", key="mk_time",
                                     placeholder="例如：08:00 或 16:05")
            mk_reason = st.text_input("补卡原因（必填）", key="mk_reason",
                                      placeholder="例如：当班抢救病人未及时打卡 / 交接班延误漏打下班卡")
            mk_proof = st.text_input("证明材料信息（必填）", key="mk_proof",
                                     placeholder="例如：交接班记录 12/25 第 3 页；科室证明编号 2026-12-08")
            _mk_proxy_reason = ""
            if _att_is_appr and _mk_is_proxy:
                _mk_proxy_reason = st.text_input("代办理由（为他人代办必填，将留痕）", key="mk_proxy_reason",
                                                 placeholder="例如：员工本人无法操作，由护士长 / 科主任代办补卡申请")
            if st.button("提交补卡申请（提交负责人审批）", type="primary", key="btn_mk_submit"):
                _mkres = attendance.submit_makeup_request(
                    _mk_sel["id"], mk_date, mk_time, mk_reason, mk_proof, op(),
                    person_id=mk_person["id"], proxy_reason=_mk_proxy_reason)
                if _mkres.get("ok"):
                    set_flash("success", "已提交补卡申请 #%d：%s %s 漏打卡，待 %s 审核；审批结果与意见将在下方「我的补卡申请」显示。" % (
                        _mkres["id"], mk_person_name, rules.fmt_md(_mk_sel["work_date"]), _mkres.get("required_role") or ""))
                    clear_widget_state("mk_time", "mk_reason", "mk_proof", "mk_proxy_reason")
                else:
                    set_flash("error", _mkres.get("msg") or "补卡申请提交失败")
                st.rerun()

    _my_mk = attendance.list_makeup_requests(person_id=_att_actor_id) if _att_actor_id else []
    st.markdown("**我的补卡申请（状态与审批意见）**")
    if _my_mk:
        _mk_rows_html = []
        for r in _my_mk:
            _st_kind = "yellow" if r["status"] == "待审核" else ("green" if r["status"] == "已通过" else "red")
            _proxy_txt = ("代办：%s（%s）｜理由：%s｜%s" % (r.get("proxy_by_name") or "", r.get("proxy_by_role") or "", r.get("proxy_reason") or "", r.get("proxy_at") or "")) if int(r.get("is_proxy") or 0) == 1 else "本人申请"
            _mk_rows_html.append('<tr><td>#%d</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % (
                r["id"], esc(r["work_date"]), esc(r.get("punch_time") or ""), esc(r.get("reason") or ""), esc(r.get("proof_info") or ""),
                badge(r["status"], _st_kind), esc(r.get("required_role") or ""), esc(r.get("reviewer_name") or r.get("reviewer_role") or "—"),
                esc(r.get("review_opinion") or ""), esc(r.get("reviewed_at") or "—"), esc(r.get("created_at") or ""), esc(_proxy_txt)))
        html('<div style="overflow-x:auto;"><table class="simple"><tr><th>编号</th><th>补卡日期</th><th>补卡时间</th><th>原因</th><th>证明材料</th><th>状态</th><th>审核人</th><th>审批人</th><th>审批意见</th><th>审批时间</th><th>提交时间</th><th>申请/代办</th></tr>%s</table></div>' % "".join(_mk_rows_html))
    else:
        st.caption("暂无本人补卡申请。")

    if _att_is_appr:
        st.markdown("**补卡申请审批（按归口：护士 → 护士长；医生 / 医助 → 科主任）**")
        _mk_todo = attendance.list_makeup_requests(status="待审核", required_role=_att_role)
        if not _mk_todo:
            html('<div class="info-box">当前无待您审批的补卡申请（%s）。</div>' % esc(_att_role))
        for r in _mk_todo:
            _proxy_txt = ("<br/>代办信息：%s（%s，账号 %s）｜理由：%s｜时间：%s" % (
                esc(r.get("proxy_by_name") or ""), esc(r.get("proxy_by_role") or ""), esc(r.get("proxy_by_account") or ""),
                esc(r.get("proxy_reason") or ""), esc(r.get("proxy_at") or ""))) if int(r.get("is_proxy") or 0) == 1 else ""
            html('<div class="card card-warn"><b>补卡申请 #%d · %s</b> %s %s %s　%s'
                 '<div style="font-size:13.5px;color:var(--text-2);line-height:1.8;margin-top:4px;">补卡日期：%s；补卡时间：%s；原因：%s<br/>证明材料：%s；申请人：%s（%s，账号 %s）；审核归口：%s%s</div></div>' % (
                     r["id"], esc(r["person_name"]), badge(r["status"], "yellow"), badge(r["category"], "blue"),
                     rules.fmt_md(r["work_date"]), badge("待审核", "yellow"),
                     esc(r["work_date"]), esc(r.get("punch_time") or ""), esc(r.get("reason") or ""), esc(r.get("proof_info") or ""),
                     esc(r["person_name"]), esc(r.get("category") or ""), esc(r.get("applicant_account") or ""),
                     esc(r.get("required_role") or ""), _proxy_txt))
            c1, c2, c3 = st.columns([3.2, 1.1, 1.1])
            _mk_op = c1.text_input("补卡审批意见（通过/驳回均必填，将留痕）", key="mk_opinion_%d" % r["id"],
                                   placeholder="通过：经核实当班在岗，同意补卡；驳回：证明材料不足，维持扣分")
            if c2.button("通过补卡（员工申请）", type="primary", key="btn_mk_ok_%d" % r["id"], use_container_width=True):
                _res = attendance.review_makeup_request(r["id"], True, _mk_op, op())
                if _res.get("ok"):
                    set_flash("success", "已通过 %s 的补卡申请 #%d：异常扣分取消并刷新绩效，结果已反馈员工。" % (r["person_name"], r["id"]))
                else:
                    set_flash("error", _res.get("msg") or "审批失败")
                st.rerun()
            if c3.button("驳回补卡（员工申请）", key="btn_mk_no_%d" % r["id"], use_container_width=True):
                _res = attendance.review_makeup_request(r["id"], False, _mk_op, op())
                if _res.get("ok"):
                    set_flash("warning", "已驳回 %s 的补卡申请 #%d：维持原扣分并留痕，审批意见已反馈员工。" % (r["person_name"], r["id"]))
                else:
                    set_flash("error", _res.get("msg") or "审批失败")
                st.rerun()
        _mk_done = [r for r in attendance.list_makeup_requests(required_role=_att_role) if r["status"] != "待审核"]
        if _mk_done:
            st.markdown("**本归口已处理补卡申请（最近 50 条）**")
            _done_html = []
            for r in _mk_done[:50]:
                _st_kind = "green" if r["status"] == "已通过" else "red"
                _proxy_txt = ("%s｜%s" % (r.get("proxy_by_name") or "", r.get("proxy_reason") or "")) if int(r.get("is_proxy") or 0) == 1 else "本人"
                _done_html.append('<tr><td>#%d</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % (
                    r["id"], esc(r["person_name"]), esc(r["work_date"]), esc(r.get("punch_time") or ""),
                    badge(r["status"], _st_kind), esc(r.get("reviewer_name") or r.get("reviewer_role") or ""),
                    esc(r.get("review_opinion") or ""), esc(r.get("reviewed_at") or ""), esc(_proxy_txt)))
            html('<div style="overflow-x:auto;"><table class="simple"><tr><th>编号</th><th>申请人</th><th>补卡日期</th><th>补卡时间</th><th>状态</th><th>审批人</th><th>审批意见</th><th>审批时间</th><th>申请/代办</th></tr>%s</table></div>' % "".join(_done_html))

    # ---------------- 三、本月考勤异常（审核人直接处理，与员工补卡申请流程区分） ----------------
    st.divider()
    st.subheader("三、本月考勤异常（%s）· 审核人直接处理入口（不经过员工补卡申请）" % cm)
    html('<div class="small-note">流程区分：员工补卡申请请走上方「二、补卡申请」流程（申请状态：待审核/已通过/已驳回，审批通过写入异常状态「已补卡通过」）；本区为审核人直接处理入口（不产生员工申请记录，仅在异常台账标记已补卡通过/已驳回）。若异常已有待审核补卡申请，直接处理按钮将停用并提示改走员工申请审批。</div>')
    if not is_approver():
        html('<div class="info-box">考勤异常核销、补卡审批与调休额度调整由审核人（科主任 / 护士长）办理。</div>')
    excs = attendance.list_exceptions(cm)
    _pending_mk_map = {r["exception_id"]: r for r in attendance.list_makeup_requests(status="待审核")}
    if not excs:
        html('<div class="ok-box">本月暂无考勤异常记录。</div>')
    for e in excs:
        kind_b = badge(e["exc_type"], "red" if e["exc_type"] == "漏打卡" else "yellow")
        st_b = badge(e["status"], "red" if e["status"] == "待处理" else ("green" if e["status"] in ("已核销", "已补卡通过") else "grey"))
        handled_text = ""
        if e.get("handled_at"):
            handled_text = "<br/>处理：%s（%s）意见：%s" % (esc(e.get("handler") or ""), esc(e.get("handled_at") or ""), esc(e.get("opinion") or ""))
        html('<div class="card %s"><b>#%d %s</b> %s　%s　%s　<span style="color:var(--text-2);">%s</span>　扣分：原 %d 分 → 当前 <b>%d 分</b>'
             '<div style="font-size:13px;color:var(--text-2);margin-top:4px;">说明：%s%s</div></div>' % (
                 "card-danger" if e["status"] == "待处理" else "card-ok", e["id"], esc(e["person_name"]), kind_b, st_b,
                 rules.fmt_md(e["work_date"]), WD_CN[db.parse_date(e["work_date"]).weekday()],
                 int(e.get("penalty") or 0), int(e.get("effective_penalty") or 0), esc(e.get("detail") or ""), handled_text))
        if e["status"] == "待处理" and is_approver():
            _req_role_e = attendance.required_role_for_person({"category": e.get("category") or ""})
            _pend_mk = _pending_mk_map.get(e["id"])
            if _att_role != _req_role_e:
                html('<div class="warn-box">归口提示：%s（%s）的考勤异常须由 <b>%s</b> 处理；当前操作人 %s（%s）不得跨归口处理。</div>' % (
                    esc(e["person_name"]), esc(e.get("category") or ""), esc(_req_role_e), esc(_att_actor_name), esc(_att_role)))
            elif _pend_mk is not None:
                html('<div class="info-box">该异常已有员工补卡申请 <b>#%d</b>（申请人：%s，状态：待审核），请在上方「补卡申请审批」区处理；本直接处理入口已停用，避免与员工申请流程混淆。</div>' % (
                    _pend_mk["id"], esc(_pend_mk.get("applicant_name") or "")))
            elif e["exc_type"] in ("迟到", "早退"):
                c1, c2 = st.columns([3.4, 1.2])
                opinion = c1.text_input("核销备注/理由（必填，将留痕）", key="att_op_%d" % e["id"], placeholder="例如：因抢救病人交接导致迟到，科室已核实")
                if c2.button("人工核销（审核人直接处理）", type="primary", key="btn_att_late_%d" % e["id"], use_container_width=True):
                    res = attendance.handle_late(e["id"], opinion, op())
                    if res["ok"]:
                        set_flash("success", "已人工核销 %s %s %s异常：扣分取消并留痕。" % (e["person_name"], rules.fmt_md(e["work_date"]), e["exc_type"]))
                    else:
                        set_flash("error", res["msg"])
                    st.rerun()
            elif e["exc_type"] == "漏打卡":
                c1, c2, c3 = st.columns([3.2, 1.1, 1.1])
                opinion = c1.text_input("补卡审批意见（必填，将留痕）", key="att_op_%d" % e["id"], placeholder="例如：经核实当日正常出勤，同意补卡")
                if c2.button("直接通过补卡（不经过员工申请）", type="primary", key="btn_att_pass_%d" % e["id"], use_container_width=True):
                    res = attendance.handle_missing_punch(e["id"], True, opinion, op())
                    if res["ok"]:
                        set_flash("success", "已通过 %s %s 补卡审批（审核人直接处理）：扣分取消并留痕。" % (e["person_name"], rules.fmt_md(e["work_date"])))
                    else:
                        set_flash("error", res["msg"])
                    st.rerun()
                if c3.button("直接驳回补卡（不经过员工申请）", key="btn_att_rej_%d" % e["id"], use_container_width=True):
                    res = attendance.handle_missing_punch(e["id"], False, opinion, op())
                    if res["ok"]:
                        set_flash("warning", "已驳回 %s %s 补卡审批（审核人直接处理）：维持原扣分并留痕。" % (e["person_name"], rules.fmt_md(e["work_date"])))
                    else:
                        set_flash("error", res["msg"])
                    st.rerun()

    if excs:
        _exc_exp = pd.DataFrame([{"编号": e.get("id"), "姓名": e.get("person_name") or "", "日期": e.get("work_date") or "",
                                  "异常类型": e.get("exc_type") or "", "状态": e.get("status") or "",
                                  "原扣分": int(e.get("penalty") or 0), "当前扣分": int(e.get("effective_penalty") or 0),
                                  "说明": e.get("detail") or "", "处理人": e.get("handler") or "",
                                  "处理时间": e.get("handled_at") or "", "处理意见": e.get("opinion") or ""} for e in excs])
        export_button(_exc_exp, "考勤异常台账_%s.csv" % cm, "btn_att_exc_export")

    # ---------------- 四、本月考勤判定表（按日） ----------------
    st.divider()
    st.subheader("四、本月考勤判定表（按日）")
    filt_opts = ["全部记录", "仅异常", "仅无需打卡/非排班", "今日"]
    if ss.get("att_daily_filter") not in filt_opts:
        ss.pop("att_daily_filter", None)
    filt = st.selectbox("筛选", filt_opts, key="att_daily_filter")
    recs = attendance.get_daily_records(cm)
    today_s = date.today().isoformat()

    def _match_day(r):
        stt = r.get("status") or ""
        if filt == "仅异常":
            return ("迟到" in stt or "早退" in stt or "漏打卡" in stt)
        if filt == "仅无需打卡/非排班":
            return stt in ("无需打卡", "非排班不计")
        if filt == "今日":
            return r.get("work_date") == today_s
        return True

    recs = [r for r in recs if _match_day(r)]

    def _cell_clock(val, wd):
        dt = attendance._parse_dt(val)
        if dt is None:
            return '<span style="color:var(--muted);">未打卡</span>'
        if dt.date() > db.parse_date(wd):
            return "次日 " + dt.strftime("%H:%M")
        return dt.strftime("%H:%M")

    def _st_badge(r):
        stt = r.get("status") or ""
        if stt == "正常":
            return badge("正常", "green")
        if stt == "漏打卡":
            return badge("漏打卡", "red")
        if stt in ("迟到", "早退", "迟到、早退"):
            return badge(stt, "yellow")
        if stt == "无需打卡":
            return badge("无需打卡", "blue")
        if stt == "未到":
            return badge("未到", "grey")
        return '<span style="color:var(--muted);">%s</span>' % esc(stt or "—")

    if recs:
        d_rows = []
        for r in recs:
            stt = r.get("status") or ""
            grey = stt in ("无需打卡", "非排班不计")
            tr_style = ' style="color:var(--muted);"' if grey else ""
            period = ("%s–%s" % (r.get("shift_start") or "", r.get("shift_end") or "")) if (r.get("shift_start") or r.get("shift_end")) else "—"
            d_rows.append('<tr%s><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%d</td><td>%d</td><td>%s</td></tr>' % (
                tr_style, esc((r.get("work_date") or "")[5:]), esc(r.get("person_name") or ""), esc(r.get("category") or ""),
                esc(r.get("group_name") or "—"),
                esc(rules.shift_label(r.get("shift")) if r.get("shift") else "—"), esc(period), _cell_clock(r.get("clock_in"), r.get("work_date") or ""),
                _cell_clock(r.get("clock_out"), r.get("work_date") or ""), _st_badge(r),
                int(r.get("late_minutes") or 0), int(r.get("early_minutes") or 0), esc(r.get("note") or "")))
        html('<div style="overflow-x:auto;"><table class="simple"><tr><th>日期</th><th>姓名</th><th>类别</th><th>组别</th><th>排班班次</th><th>应上时段</th>'
             '<th>上班打卡</th><th>下班打卡</th><th>判定结果</th><th>迟到(分)</th><th>早退(分)</th><th>说明</th></tr>%s</table></div>' % "".join(d_rows))
    else:
        html('<div class="info-box">暂无符合条件的考勤判定记录。</div>')
    html('<div class="small-note">灰色记录为「非排班不计」或「无需打卡」，不计入异常与扣分。当前显示 %d 条（%s）。</div>' % (len(recs), esc(filt)))
    if recs:
        _daily_exp = pd.DataFrame([{"日期": r.get("work_date") or "", "姓名": r.get("person_name") or "",
                                    "类别": r.get("category") or "", "组别": r.get("group_name") or "",
                                    "排班班次": rules.shift_label(r.get("shift")) if r.get("shift") else "",
                                    "应上时段": ((r.get("shift_start") or "") + "–" + (r.get("shift_end") or "")) if (r.get("shift_start") or r.get("shift_end")) else "",
                                    "上班打卡": r.get("clock_in") or "", "下班打卡": r.get("clock_out") or "",
                                    "判定结果": r.get("status") or "", "迟到(分)": int(r.get("late_minutes") or 0),
                                    "早退(分)": int(r.get("early_minutes") or 0), "说明": r.get("note") or ""} for r in recs])
        export_button(_daily_exp, "考勤判定表_%s.csv" % cm, "btn_att_daily_export")

    # ---------------- 五、本月考勤自动统计 ----------------
    st.divider()
    st.subheader("五、本月考勤自动统计（%s 排班口径）" % cm)
    stats = attendance.get_attendance_stats(cm)
    rows = []
    for s in stats:
        if s["status"] != "在岗":
            rows.append({"姓名": str(s["name"]), "类别": str(s["category"]), "状态": str(s["status"]), "出勤班次": "", "夜班数": "",
                         "夜班工时(h)": "", "总工时(h)": "", "加班工时(h)": "", "调休换算(天)": "",
                         "本月异常数": "", "异常扣分": ""})
        else:
            rows.append({"姓名": str(s["name"]), "类别": str(s["category"]), "状态": str(s["status"]), "出勤班次": "%d" % int(s["shifts"]),
                         "夜班数": "%d" % int(s["night_shifts"]), "夜班工时(h)": "%d" % int(s["night_hours"]),
                         "总工时(h)": "%d" % int(s["total_hours"]), "加班工时(h)": "%d" % int(s["overtime_hours"]),
                         "调休换算(天)": "%.1f" % float(s["comp_days"]), "本月异常数": "%d" % int(s["exc_count"]),
                         "异常扣分": "%d" % int(s["penalty_points"])})
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
    export_button(pd.DataFrame(rows), "考勤统计明细_%s.csv" % cm, "btn_att_stats_export")

    if is_approver():
        st.markdown("**调休额度人工调整（必填理由，留痕）**")
        in_pool = [p for p in db.get_persons() if p["status"] == "在岗"]
        in_pool_names = [p["name"] for p in in_pool]
        if "att_adj_person" not in ss or ss.get("att_adj_person") not in in_pool_names:
            ss["att_adj_person"] = "吴雅芳" if "吴雅芳" in in_pool_names else in_pool_names[0]
        a1, a2, a3 = st.columns([1.2, 1, 1.6])
        adj_name = a1.selectbox("人员", in_pool_names, key="att_adj_person")
        adj_delta = a2.number_input("调休调整天数（正/负）", min_value=-20.0, max_value=20.0, value=0.0, step=0.5, format="%.1f", key="att_adj_delta")
        adj_reason = a3.text_input("调整理由（必填）", key="att_adj_reason", placeholder="例如：上月加班补折算调休 1 天")
        adj_p = next(x for x in in_pool if x["name"] == adj_name)
        cur_q = leave.get_quota(adj_p["id"], "调休")
        html('<div class="small-note">%s 当前调休：本月加班换算 %.1f 天 + 人工调整 %+.1f 天 = 总额 %.1f 天，已用 %.1f 天，余额 %.1f 天。</div>' % (
            esc(adj_name), cur_q["base"], cur_q["adjust"], cur_q["total"], cur_q["used"], cur_q["remaining"]))
        if st.button("确认调整调休额度", key="btn_att_adj"):
            res = leave.add_quota_adjustment(adj_p["id"], "调休", adj_delta, adj_reason, op())
            if res["ok"]:
                set_flash("success", "已调整 %s 调休额度 %+.1f 天并留痕。" % (adj_name, adj_delta))
            else:
                set_flash("error", res["msg"])
            st.rerun()


# ===========================================================================
# 6. 绩效分配
# ===========================================================================
def page_performance():
    st.title("绩效分配")
    show_flash()
    months = sch.list_months()
    def _perf_label(k):
        if biweek.is_valid_period_key(k):
            return "%s（双周排班）" % ssm.period_range(k)
        return "%s（月度排班）" % k
    label_by_month = {}
    for m in months:
        label_by_month[m["month"]] = "%s（%s）" % (_perf_label(m["month"]), "已发布" if m["status"] == "published" else "草稿")
    month_labels = [label_by_month[m["month"]] for m in months]
    key_by_label = {v: k for k, v in label_by_month.items()}
    cm = db.current_month()
    if ss.get("perf_month") not in month_labels:
        default_label = None
        # 1) 当前月已生成绩效汇总 → 默认当前月
        if cm in label_by_month and performance.get_performance(cm)["status"] is not None:
            default_label = label_by_month[cm]
        # 2) 否则按 month 倒序找最近一个已生成绩效汇总的排班月份（种子后即上一自然月演示数据）
        if default_label is None:
            for _mm in sorted([m["month"] for m in months], reverse=True):
                if performance.get_performance(_mm)["status"] is not None:
                    default_label = label_by_month[_mm]
                    break
        # 3) 都没有 → 当前月 label 或 month_labels[0]
        if default_label is None:
            default_label = label_by_month.get(cm) or (month_labels[0] if month_labels else "")
        ss["perf_month"] = default_label
    c1, c2, c3 = st.columns([1.5, 1.6, 1.2])
    sel_label = c1.selectbox("绩效月份（可切换已发布排班月份）", month_labels, key="perf_month") if month_labels else ""
    # v0.58：下拉标签 → 实际周期/月份 key 反查（双周排班标签含「起始日~结束日（双周排班）」，不能按「（」截断）
    month = key_by_label.get(sel_label, cm) if sel_label else cm
    data = performance.get_performance(month)
    pst = data["status"]["status"] if data["status"] else "未生成"
    if is_approver():
        if pst == "未生成":
            if c2.button("生成/汇总绩效（%s）" % month, type="primary", key="btn_perf_gen", use_container_width=True):
                res = performance.generate_performance(month, op())
                if res["ok"]:
                    set_flash("success", "%s 绩效已汇总：%d 人自动系数草稿（按岗位工作量 + 考勤扣分 + 质量加减分）。" % (month, res["count"]))
                else:
                    set_flash("error", res["msg"])
                st.rerun()
        else:
            if c2.button("重新生成/汇总绩效（覆盖该月草稿）", key="btn_perf_regen", use_container_width=True):
                res = performance.generate_performance(month, op())
                if res["ok"]:
                    set_flash("success", "%s 绩效已重新汇总：%d 人自动系数草稿（人工调整与公示状态已重置，原记录留痕）。" % (month, res["count"]))
                else:
                    set_flash("error", res["msg"])
                st.rerun()
    else:
        html('<div class="info-box">绩效汇总、系数调整、公示与申诉处理由科主任（陈志远）办理；员工可提交申诉。绩效指标与系数人工调整由审核人（科主任 陈志远 / 护士长 吴雅芳）审核更改并留痕；其他人员仅可对本人绩效提交申诉。</div>')
    if data["status"] is not None:
        pst_time = data["status"].get("published_at") or ""
        pst_by = data["status"].get("published_by") or ""
        html('<div style="margin:4px 0 8px 0;font-size:14px;">%s %s 绩效　状态 %s %s</div>' % (
            badge(month, "blue"), "全员", badge("已公示" if pst == "已公示" else "草稿", "green" if pst == "已公示" else "yellow"),
            ("· 公示人 %s · %s" % (esc(pst_by), esc(pst_time))) if pst == "已公示" else "· 可人工调整系数，公示后员工可提交申诉"))

    def _render_consult_section():
        st.subheader("普通会诊登记（白班时段 · 计入工作量）")
        if is_approver():
            _c1, _c2, _c3, _c4 = st.columns([1.1, 1.0, 1.4, 1.4])
            _consult_date = _c1.date_input("会诊日期", value=date.today(), key="consult_date")
            _consult_time = _c2.text_input("会诊时间 HH:MM（白班 08:00–16:00）", value="10:00", key="consult_time")
            _consult_dept = _c3.text_input("发起科室（必填）", key="consult_dept", placeholder="例如：心内科 / 急诊科")
            _consult_patient = _c4.text_input("患者 / 床位（可选）", key="consult_patient")
            _consult_note = st.text_input("备注（可选）", key="consult_note")
            if st.button("登记普通会诊", type="primary", key="btn_consult_add"):
                _cres = performance.register_consult(_consult_date, _consult_time, _consult_dept, _consult_patient, _consult_note, op())
                if _cres.get("ok"):
                    set_flash("success", "已登记普通会诊：%s %s 发起 → 归属当日「一线」%s，计入工作量（生成/重新汇总绩效时计入会诊分）。" % (
                        _consult_date.isoformat(), _consult_dept, _cres.get("doctor_name")))
                    clear_widget_state("consult_dept", "consult_patient", "consult_note")
                else:
                    set_flash("error", _cres.get("msg") or "登记失败")
                st.rerun()
        else:
            html('<div class="info-box">普通会诊登记由审核人（科主任 / 护士长）办理。</div>')
        _cons_list = performance.list_consults(limit=20)
        if _cons_list:
            _cons_rows = [{"日期": c["work_date"], "时间": c["consult_time"], "发起科室": c["requesting_dept"],
                           "患者/床位": c["patient_name"], "类型": c["consult_type"],
                           "归属医生（一线）": c["doctor_name"], "备注": c["note"],
                           "登记人": c["operator"], "登记时间": c["created_at"]} for c in _cons_list]
            st.dataframe(pd.DataFrame(_cons_rows), use_container_width=True, hide_index=True)
            export_button(pd.DataFrame(_cons_rows), "普通会诊登记台账.csv", "btn_consult_export")
        else:
            st.caption("暂无普通会诊登记。")

    _render_consult_section()

    if data["status"] is not None:
        trows = []
        for r in data["records"]:
            m = r.get("metrics") or {}
            note = r.get("note") or ""
            if r.get("manual_adjusted"):
                note = (note + "；" if note else "") + "人工调整理由：" + (r.get("adjust_reason") or "")
            if int(r.get("metric_adjusted") or 0) == 1:
                note = (note + "；" if note else "") + "指标人工调整：" + (r.get("metric_adjust_reason") or "")
            # 展示层统一为字符串列（Arrow 序列化安全）；本岗位不适用/支援中/离职的指标单元格为空串，避免显示 None
            active = (r["status"] == "在岗")

            def _m_int(key, _m=m):
                v = _m.get(key)
                return "%d" % int(v) if v is not None else ""

            trows.append({
                "姓名": str(r["name"]), "类别": str(r["category"]), "职称": str(r["title"]), "状态": str(r["status"]),
                "手术台次": _m_int("surgery_count"), "门诊量(人次)": _m_int("clinic_visits"),
                "管床数": _m_int("managed_beds"), "病历数": _m_int("medical_records"),
                "护理工时(h)": _m_int("nursing_hours"), "夜班数": _m_int("night_count"), "质控分": _m_int("quality_score"),
                "跟台次数": _m_int("follow_surgery"), "跟诊次数": _m_int("follow_clinic"),
                "带教资格": ("具备规培带教资格" if m.get("teaching_qualified") else ("不具备" if r["category"] == "医生" else "")),
                "带教规培学员数": _m_int("teaching_trainees"),
                "授课课时": ("%.1f" % float(m.get("teaching_hours"))) if m.get("teaching_hours") is not None else "",
                "教学分": ("%.2f" % float(m.get("teaching_score"))) if m.get("teaching_score") is not None else "",
                "普通会诊次数": _m_int("consult_count"),
                "会诊分": ("%.2f" % float(m.get("consult_score"))) if m.get("consult_score") is not None else "",
                "工作量分": ("%.2f" % float(r["workload_score"] or 0)) if active else "",
                "岗位均值": ("%.2f" % float(r["role_mean"] or 0)) if active else "",
                "质量加减分": ("%.1f" % float(r["quality_score"] or 0)) if active else "",
                "考勤扣分": ("%.0f" % float(r["attendance_deduction"] or 0)) if active else "",
                "自动系数": "%.3f" % float(r["auto_coef"]), "最终系数": "%.3f" % float(r["final_coef"]),
                "已人工调整": "是" if r["manual_adjusted"] else "否",
                "指标人工调整": "是" if int(r.get("metric_adjusted") or 0) == 1 else "否",
                "支援补贴(元/月)": ("%.0f" % float(r.get("subsidy") or 0)) if float(r.get("subsidy") or 0) > 0 else "",
                "说明": str(note or ""),
            })
        st.dataframe(pd.DataFrame(trows), use_container_width=True, hide_index=True)
        rec_names = [r["name"] for r in data["records"]]
        rec_by_name = {r["name"]: r for r in data["records"]}

        if is_approver():
            st.subheader("审核人（科主任 / 护士长）人工调整绩效指标（原值 → 新值，必填理由，留痕）")
            html('<div class="small-note" style="margin-bottom:6px;">可人工调整手术台次、门诊量、管床数、病历数、护理工时、夜班数、质控分、跟台/跟诊次数、带教规培学员数、授课课时、普通会诊次数、质量加减分；保存后按新指标自动重算工作量分、岗位均值与自动系数（已人工调整最终系数的保留最终系数）。其他人员仅可对本人的绩效提交申诉，由科主任 / 护士长审核后在此更改并留痕。</div>')
            _editable_names = [r["name"] for r in data["records"] if r["status"] == "在岗"]
            if not _editable_names:
                _editable_names = rec_names[:]
            if ss.get("perf_metric_person") not in _editable_names:
                ss["perf_metric_person"] = _editable_names[0] if _editable_names else ""
            mm1, mm2, mm3 = st.columns([1.3, 1.4, 1.3])
            _pm_name = mm1.selectbox("调整人员", _editable_names, key="perf_metric_person")
            _pm_rec = rec_by_name.get(_pm_name) or {}
            _fopts = performance.metric_field_options(_pm_rec.get("category") or "")
            _fmap = dict(_fopts)
            _fkeys = [x[0] for x in _fopts]
            if ss.get("perf_metric_field") not in _fkeys:
                ss["perf_metric_field"] = _fkeys[0] if _fkeys else ""
            _mfield = mm2.selectbox("调整指标", _fkeys, format_func=lambda k: _fmap.get(k, k), key="perf_metric_field") if _fkeys else ""
            _mcur = performance.get_metric_value(_pm_rec, _mfield) if _mfield else 0.0
            _mstep = 0.1 if _mfield in ("quality_adjust", "teaching_hours", "quality_score") else 1.0
            _mmin = -20.0 if _mfield == "quality_adjust" else 0.0
            _mmax = 20.0 if _mfield == "quality_adjust" else (100.0 if _mfield == "quality_score" else 100000.0)
            _mval_key = "perf_metric_val_%s_%s_%s" % (month, _pm_rec.get("person_id"), _mfield)
            _mnew = mm3.number_input("新值（当前 %g）" % _mcur, min_value=_mmin, max_value=_mmax, value=float(_mcur),
                                     step=_mstep, format="%.1f" if _mstep < 1 else "%.0f", key=_mval_key) if _mfield else 0.0
            _mr1, _mr2 = st.columns([3.6, 1.4])
            _mreason = _mr1.text_input("指标调整理由（必填，留痕）", key="perf_metric_reason",
                                       placeholder="例如：核对手术排台后补录 2 台手术 / 夜班实际 9 个")
            _mr2.write(""); _mr2.write("")
            if _mr2.button("保存指标调整", type="primary", key="btn_perf_metric_adj", use_container_width=True):
                _mres = performance.adjust_metric(month, _pm_rec.get("person_id") or 0, _mfield, _mnew, _mreason, op())
                if _mres.get("ok"):
                    set_flash("success", "已人工调整 %s 绩效指标「%s」：%g → %g（理由：%s）；工作量分 %g → %g，自动系数 %.3f → %.3f，最终系数 %.3f → %.3f，已留痕。" % (
                        _pm_name, _mres.get("label"), _mres.get("old"), _mres.get("new"), _mreason.strip(),
                        _mres.get("workload_old"), _mres.get("workload_new"), _mres.get("auto_old"), _mres.get("auto_new"),
                        _mres.get("final_old"), _mres.get("final_new")))
                    clear_widget_state("perf_metric_reason")
                else:
                    set_flash("error", _mres.get("msg") or "指标调整失败")
                st.rerun()
            _mhist = performance.list_metric_adjustments(month, limit=50)
            if _mhist:
                st.markdown("**绩效指标人工调整留痕**")
                _mh_rows = [{"时间": x.get("created_at") or "", "人员": x.get("person_name") or "",
                             "指标": x.get("field_label") or x.get("field") or "",
                             "原值": "%g" % float(x.get("old_value") or 0), "新值": "%g" % float(x.get("new_value") or 0),
                             "调整人": x.get("operator") or "", "理由": x.get("reason") or ""} for x in _mhist]
                st.dataframe(pd.DataFrame(_mh_rows), use_container_width=True, hide_index=True)
                export_button(pd.DataFrame(_mh_rows), "绩效指标人工调整留痕_%s.csv" % month, "btn_perf_metric_hist_export")

            st.subheader("审核人（科主任 / 护士长）人工调整最终系数（原系数 → 新系数，必填理由，留痕）")
            if "perf_adj_person" not in ss or ss.get("perf_adj_person") not in rec_names:
                ss["perf_adj_person"] = rec_names[0] if rec_names else ""
            p1, p2, p3, p4 = st.columns([1.2, 1.1, 2.2, 1.1])
            adj_name = p1.selectbox("人员（任意人员可调）", rec_names, key="perf_adj_person")
            adj_rec = rec_by_name[adj_name]
            val_key = "perf_adj_val_%s_%s" % (month, adj_rec["person_id"])
            new_coef = p2.number_input("新系数（0.500–1.500，保留 3 位小数）", min_value=0.5, max_value=1.5,
                                       value=float(adj_rec["final_coef"]), step=0.005, format="%.3f", key=val_key)
            adj_reason = p3.text_input("调整理由（必填）", key="perf_adj_reason_%s_%s" % (month, adj_rec["person_id"]),
                                       placeholder="例如：本月承担额外质控任务，系数上浮 0.05")
            p4.caption("当前：%.3f\n\n自动：%.3f\n\n署名：%s" % (float(adj_rec["final_coef"]), float(adj_rec["auto_coef"]), op()))
            p4.write("")
            if p4.button("保存调整", type="primary", key="btn_perf_adj"):
                res = performance.adjust_coefficient(month, adj_rec["person_id"], new_coef, adj_reason, op())
                if res["ok"]:
                    set_flash("success", "已调整 %s 绩效系数：%.3f → %.3f（理由：%s），标记「已人工调整」并留痕。" % (
                        adj_name, float(adj_rec["final_coef"]), round(float(new_coef), 3), adj_reason.strip()))
                    clear_widget_state("perf_adj_reason_%s_%s" % (month, adj_rec["person_id"]))
                else:
                    set_flash("error", res["msg"])
                st.rerun()

            st.subheader("公示与导出")
            d1, d2, d3 = st.columns([1.2, 1.5, 1.4])
            if pst != "已公示":
                if d1.button("公示绩效（草稿 → 已公示）", type="primary", key="btn_perf_publish", use_container_width=True):
                    res = performance.publish_performance(month, op())
                    if res["ok"]:
                        set_flash("success", "%s 绩效已公示：员工可提交申诉。" % month)
                    else:
                        set_flash("error", res["msg"])
                    st.rerun()
            else:
                d1.success("已公示")
            d2.download_button("导出 CSV（utf-8-sig，Excel 可直接打开）", data=performance.export_csv(month),
                               file_name="绩效分配_%s.csv" % month, mime="text/csv", key="btn_perf_csv", use_container_width=True)

        st.subheader("员工申诉")
        if pst != "已公示":
            html('<div class="info-box">该月绩效尚未公示；点击上方「公示绩效」后即可提交申诉。</div>')
        a1, a2, a3 = st.columns([1.2, 2.6, 1.1])
        _my_name = ss.get("auth_name") or ""
        if is_approver():
            _ap_opts = rec_names
            _ap_label = "申诉人员"
        else:
            _ap_opts = [_my_name] if _my_name in rec_names else rec_names[:1]
            _ap_label = "申诉人员（仅本人）"
            html('<div class="small-note">其他人员仅可对本人绩效提交申诉，由科主任 / 护士长审核后更改指标或系数并留痕。</div>')
        if "perf_appeal_person" not in ss or ss.get("perf_appeal_person") not in _ap_opts:
            ss["perf_appeal_person"] = _ap_opts[0] if _ap_opts else ""
        ap_name = a1.selectbox(_ap_label, _ap_opts, key="perf_appeal_person")
        ap_reason = a2.text_input("申诉理由（必填）", key="perf_appeal_reason", placeholder="例如：本月夜班数与实际不符，申请复核")
        if a3.button("提交申诉", key="btn_perf_appeal", use_container_width=True):
            ap_p = db.get_person_by_name(ap_name)
            res = performance.submit_appeal(month, ap_p["id"] if ap_p else 0, ap_reason, op())
            if res["ok"]:
                set_flash("success", "已提交 %s 的绩效申诉（状态：待处理）。" % ap_name)
                clear_widget_state("perf_appeal_reason")
            else:
                set_flash("error", res["msg"])
            st.rerun()
        appeals = performance.list_appeals(month)
        if not appeals:
            st.caption("暂无申诉记录。")
        for ap in appeals:
            st_b = badge(ap["status"], "yellow" if ap["status"] == "待处理" else "green")
            reply_text = ""
            if ap["status"] == "已处理":
                reply_text = '<div style="font-size:13px;margin-top:4px;color:var(--ok-strong);">处理意见（%s，%s）：%s</div>' % (
                    esc(ap.get("handler") or ""), esc(ap.get("handled_at") or ""), esc(ap.get("reply") or ""))
            html('<div class="card %s"><b>#%d %s</b> %s　<span style="color:var(--muted);font-size:12px;">%s</span>'
                 '<div style="font-size:13.5px;margin-top:4px;">申诉理由：%s</div>%s</div>' % (
                     "card-warn" if ap["status"] == "待处理" else "card-ok", ap["id"], esc(ap["person_name"]), st_b,
                     esc(ap.get("created_at") or ""), esc(ap.get("reason") or ""), reply_text))
            if ap["status"] == "待处理" and is_approver():
                r1, r2 = st.columns([3.4, 1.2])
                reply = r1.text_input("处理意见（必填，对员工可见，留痕）", key="appeal_reply_%d" % ap["id"])
                if r2.button("标记已处理", type="primary", key="btn_appeal_done_%d" % ap["id"], use_container_width=True):
                    res = performance.handle_appeal(ap["id"], reply, op())
                    if res["ok"]:
                        set_flash("success", "申诉 #%d 已标记为已处理，处理意见对员工可见并已留痕。" % ap["id"])
                    else:
                        set_flash("error", res["msg"])
                    st.rerun()
    else:
        html('<div class="info-box">%s 尚未生成绩效汇总，点击上方「生成/汇总绩效」生成。</div>' % month)


# ===========================================================================
# 7. 培训带教
# ===========================================================================
def _page_training_v028_legacy():
    st.title("培训带教")
    show_flash()
    yr = date.today().year
    ex_cards = training.credit_exemption_cards(yr)
    if ex_cards:
        for card in ex_cards:
            cp = card["person"]
            cex = card["exemption"]
            html('<div class="ok-box"><b>政策视同（指令性任务）：%s</b> 指令性任务满 3 个月，当年学分已达标。<br/>'
                 '卫健委指令性帮扶任务当年累计满 3 个月（%s 个月），考核合格，视同完成 %d 年度 25 学分（不少于 90 学时）。</div>' % (
                     esc(cp["name"]), esc(_num_s(cex.get("months") or 0)), yr))
    html('<div class="small-note">全员（含医师/手术跟台）继续医学教育年度要求 25 学分、不少于 90 学时；政府指令性任务当年累计满 3 个月且考核合格，视同完成当年 25 学分。</div>')
    st.subheader("一、继教学分台账（%d 年度，年度要求 %d 分）" % (yr, training.ANNUAL_REQUIRED_CREDITS))
    summary = training.credit_summary(yr)
    rows_html = []
    for s in summary:
        p = s["person"]
        danger = (not s["met"])
        if danger:
            status = badge("差 %.1f 分（标红）" % s["gap"], "red")
            cls = "row-danger"
        else:
            status = badge("已达标（视同）" if s.get("exempt") else "已达标", "green")
            cls = ""
        rows_html.append('<tr class="%s"><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td><b>%.1f</b></td><td>%d</td><td>%s</td><td>%s</td></tr>' % (
            cls, esc(p["name"]), esc(p.get("nurse_level") or ""), esc(p.get("group_name") or ""),
            esc(p["title"]), s["total"], s["required"], ("%.1f" % s["gap"]) if not s["met"] else "0", status))
    html('<table class="simple"><tr><th>姓名</th><th>层级</th><th>护理组</th><th>职称</th><th>已获学分</th><th>要求学分</th><th>差额</th><th>状态</th></tr>%s</table>' % "".join(rows_html))
    html('<div class="small-note">李婷已获 22 分 / 要求 25 分，差 3 分标红；补录学分后自动同步「晋升管理」中的继教学分条件项。</div>')

    if is_approver():
        st.markdown("**按人补录继教学分（类型、分值、说明，留痕）**")
        nurses = [p for p in db.get_persons() if p["category"] == "护士"]
        nurse_names = [p["name"] for p in nurses]
        if "tr_person" not in ss or ss.get("tr_person") not in nurse_names:
            ss["tr_person"] = "李婷" if "李婷" in nurse_names else nurse_names[0]
        t1, t2, t3, t4 = st.columns([1.1, 1.2, 0.9, 2.0])
        tr_name = t1.selectbox("人员（护士）", nurse_names, key="tr_person")
        tr_type = t2.selectbox("学分类型", training.CREDIT_TYPES, index=training.CREDIT_TYPES.index("院内培训"), key="tr_type")
        tr_points = t3.number_input("分值", min_value=0.5, max_value=50.0, value=3.0, step=0.5, format="%.1f", key="tr_points")
        tr_note = t4.text_input("说明（依据，必填）", key="tr_note", placeholder="例如：补录线下继教项目 3 分（护理部备案）")
        if st.button("补录学分", type="primary", key="btn_tr_add"):
            tr_p = next(x for x in nurses if x["name"] == tr_name)
            res = training.add_credit(tr_p["id"], yr, tr_type, tr_points, tr_note, op())
            if res["ok"]:
                set_flash("success", "已为 %s 补录继教学分 %.1f 分（%s），累计 %.1f 分，并同步晋升条件。" % (
                    tr_name, tr_points, tr_type, res["total"]))
                clear_widget_state("tr_note")
            else:
                set_flash("error", res["msg"])
            st.rerun()
    else:
        html('<div class="info-box">继教学分补录由审核人办理。</div>')

    st.markdown("**%d 年度学分明细台账**" % yr)
    credits = training.list_credits(yr)
    if credits:
        crows = [{"时间": c["created_at"], "姓名": c["person_name"], "类型": c["credit_type"], "分值": c["points"],
                  "说明": c["note"], "记录人": c["operator"]} for c in credits]
        st.dataframe(pd.DataFrame(crows), use_container_width=True, hide_index=True)
    else:
        st.caption("暂无学分记录。")

    st.divider()
    st.subheader("二、护士层级晋级培训清单（N0 → N4）")
    cols = st.columns(2)
    for i, (stage, items) in enumerate(training.LEVEL_TRAINING_LISTS):
        with cols[i % 2]:
            html('<div class="card"><b style="font-size:15px;">%s</b><ul style="margin:6px 0 0 18px;padding:0;font-size:13.5px;color:var(--text-2);line-height:1.9;">%s</ul></div>' % (
                esc(stage), "".join("<li>%s</li>" % esc(x) for x in items)))
    html('<div class="small-note">注：李婷 N2→N3 在「晋升管理」走个人申报 + 系统预审（学分补录后自动满足）；继教学分补录在本页完成后会自动刷新「晋升管理」预审状态。</div>')
    if st.button("前往晋升管理 →", key="tr_goto_promo"):
        goto("晋升管理")


def page_training():
    st.title("培训带教")
    show_flash()
    yr = date.today().year
    years = [yr - 2, yr - 1, yr]

    # 政策视同卡（自动 / 人工调整）
    ex_cards = training.credit_exemption_cards(yr)
    for card in ex_cards:
        cp = card["person"]
        cex = card["exemption"]
        stt_c = card.get("status") or {}
        html('<div class="ok-box"><b>政策视同（指令性任务）：%s</b> 指令性任务满 3 个月，当年学分已达标。<br/>'
             '卫健委指令性帮扶任务当年累计满 3 个月（%s 个月），考核合格，视同完成 %d 年度 25 学分（不少于 90 学时）。%s</div>' % (
                 esc(cp["name"]), esc(_num_s(cex.get("months") or 0)), yr,
                 ("（人工调整启用：%s；操作人 %s）" % (esc(stt_c.get("override_reason") or ""), esc(stt_c.get("override_operator") or ""))) if stt_c.get("override") else ""))
    ovs = training.list_exempt_overrides(yr)
    exempt_ids = set(c["person"]["id"] for c in ex_cards)
    for ov in ovs:
        if int(ov.get("enabled") or 0) == 0:
            op_p = db.get_person(ov.get("person_id"))
            if op_p is not None and op_p["id"] not in exempt_ids:
                reg = training.total_credits(op_p["id"], yr)
                html('<div class="warn-box">%s 指令性任务学分视同标记当前为人工停用（理由：%s；操作人：%s），当年按常规学分 %s/25 %s</div>' % (
                    esc(op_p["name"]), esc(ov.get("reason") or ""), esc(ov.get("operator") or ""), esc(_num_s(reg)),
                    "未达标" if reg < training.ANNUAL_REQUIRED_CREDITS else "已达标（常规学分）"))

    # 一、全员逐年台账矩阵（可折叠）
    st.subheader("一、全员继续教育学分台账（逐年 · 达标线 25 分）")
    mat = training.ledger_matrix(years)
    with st.expander("点击展开 / 收起：全员继续教育学分台账（逐年 · 达标线 25 分）", expanded=False):
        hrows = []
        _mat_export = []
        for row in mat:
            p = row["person"]
            cur = row["years"].get(yr) or {}
            cur_ok = bool(cur.get("met"))
            cls = "" if cur_ok else ' class="row-danger"'
            cells = []
            _exrow = {"姓名": p["name"], "类别": p["category"],
                      "职称/层级": (p.get("title") or "") + (("·" + p["nurse_level"]) if p.get("nurse_level") else "")}
            for y in years:
                stt = row["years"].get(y) or {}
                reg = float(stt.get("regular") or 0)
                if stt.get("exempt"):
                    if y == yr:
                        cells.append('指令性任务满 3 个月，当年学分已达标（视同 25 分） ' + badge("✓ 达标（视同）", "green"))
                        _exrow["%d 年" % y] = "达标（视同 25 分）"
                    else:
                        cells.append("%s 分 %s" % (_num_s(stt.get("total_display") or 0), badge("✓ 达标（视同）", "green")))
                        _exrow["%d 年" % y] = "%s 分（视同达标）" % _num_s(stt.get("total_display") or 0)
                elif stt.get("met"):
                    cells.append("%s 分 %s" % (_num_s(reg), badge("✓ 达标", "green")))
                    _exrow["%d 年" % y] = "%s 分（达标）" % _num_s(reg)
                else:
                    gap = float(stt.get("gap") or 0)
                    extra = "（人工停用）" if (y == yr and stt.get("override")) else ""
                    cells.append('<span style="color:#ffb3c4;font-weight:700;">%s 分 · ✗ 差 %.1f 分（标红）%s</span>' % (_num_s(reg), gap, extra))
                    _exrow["%d 年" % y] = "%s 分（差 %.1f 分）%s" % (_num_s(reg), gap, extra)
            _exrow["状态"] = "已达标" if cur_ok else "未达标"
            _mat_export.append(_exrow)
            hrows.append('<tr%s><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % (
                cls, esc(p["name"]), esc(p["category"]), esc((p.get("title") or "") + (("·" + p["nurse_level"]) if p.get("nurse_level") else "")),
                cells[0], cells[1], cells[2], badge("已达标", "green") if cur_ok else badge("未达标", "red")))
        html('<div style="overflow-x:auto;"><table class="simple"><tr><th>姓名</th><th>类别</th><th>职称/层级</th><th>%d 年</th><th>%d 年</th><th>%d 年（当年）</th><th>状态</th></tr>%s</table></div>' % (
            years[0], years[1], yr, "".join(hrows)))
        export_button(pd.DataFrame(_mat_export), "全员继续教育学分台账_%d.csv" % yr, "btn_tr_matrix_export")

    # 二、明细台账
    st.divider()
    st.subheader("二、%d 年度学分明细台账" % yr)
    year_opts = [yr, yr - 1, yr - 2]
    if ss.get("tr_year_sel") not in year_opts:
        ss.pop("tr_year_sel", None)
    all_names = [p["name"] for p in db.get_persons()]
    name_opts = ["全部人员"] + all_names
    if ss.get("tr_name_sel") not in name_opts:
        ss.pop("tr_name_sel", None)
    q1, q2 = st.columns([1.2, 1.6])
    sel_year = q1.selectbox("查看年度", year_opts, key="tr_year_sel")
    sel_name = q2.selectbox("查看人员", name_opts, key="tr_name_sel")
    sel_pid = None
    if sel_name != "全部人员":
        sp = db.get_person_by_name(sel_name)
        sel_pid = sp["id"] if sp else None
    credits = training.list_credits(sel_year, sel_pid)
    if credits:
        crows = [{"获得日期": c.get("obtained_date") or "", "姓名": c.get("person_name") or "", "项目名称": c.get("project_name") or "",
                  "类别": c.get("credit_type") or "", "学分": "%.1f" % float(c.get("points") or 0),
                  "依据说明": c.get("note") or "", "记录人": c.get("operator") or "", "记录时间": c.get("created_at") or ""} for c in credits]
        st.dataframe(pd.DataFrame(crows), use_container_width=True, hide_index=True)
        export_button(pd.DataFrame(crows), "继教学分明细台账_%s_%s.csv" % (sel_year, sel_name), "btn_tr_ledger_export")
    else:
        st.caption("该年度暂无学分记录。")

    # 三 / 四 手工录入与 CSV 导入 / 视同标记人工调整
    st.divider()
    if is_approver():
        st.subheader("三、手工录入学分")
        if ss.get("tr_person") not in all_names:
            ss["tr_person"] = "李婷" if "李婷" in all_names else (all_names[0] if all_names else "")
        t1, t2, t3 = st.columns([1.2, 1.8, 1.2])
        tr_name = t1.selectbox("人员", all_names, key="tr_person")
        tr_project = t2.text_input("项目名称（必填）", key="tr_project", placeholder="例如：普外科护理新进展培训班")
        tr_type = t3.selectbox("学分类型", training.CREDIT_TYPES, index=training.CREDIT_TYPES.index("院内培训"), key="tr_type")
        t4, t5, t6 = st.columns([0.9, 1.1, 2.4])
        tr_points = t4.number_input("分值", min_value=0.5, max_value=50.0, value=3.0, step=0.5, format="%.1f", key="tr_points")
        if not isinstance(ss.get("tr_date"), date):
            ss["tr_date"] = date.today()
        tr_date = t5.date_input("获得日期", key="tr_date")
        tr_note = t6.text_input("依据说明（必填）", key="tr_note", placeholder="如：2026-05 省级继教项目（护理部备案）")
        if st.button("录入/补录学分", type="primary", key="btn_tr_add"):
            tr_p = db.get_person_by_name(tr_name)
            if not (tr_project or "").strip():
                set_flash("error", "请填写项目名称。")
            else:
                res = training.add_credit(tr_p["id"] if tr_p else 0, tr_date.year, tr_type, tr_points, tr_note, op(),
                                          project_name=tr_project, obtained_date=tr_date.isoformat())
                if res["ok"]:
                    set_flash("success", "已为 %s 补录继教学分 %.1f 分（%s，项目：%s，获得日期：%s），%d 年度累计 %.1f 分，并同步晋升条件。" % (
                        tr_name, float(tr_points), tr_type, tr_project.strip(), tr_date.isoformat(), tr_date.year, res["total"]))
                    clear_widget_state("tr_note")
                    clear_widget_state("tr_project")
                else:
                    set_flash("error", res["msg"])
            st.rerun()

        st.subheader("四、CSV 批量导入（模拟从省级继教平台导出台账导入）")
        up = st.file_uploader("上传学分台账 CSV", type=["csv"], key="tr_csv_file")
        if st.button("导入 CSV 台账", type="primary", key="btn_tr_csv_import"):
            if up is None:
                set_flash("error", "请先选择 CSV 文件。")
            else:
                res = training.import_credits_csv(up, op(), filename=getattr(up, "name", "") or "")
                ss["tr_csv_errors"] = res.get("errors") or []
                if res.get("ok"):
                    set_flash("success", "CSV 导入完成：成功导入 %d 条，跳过 %d 条。" % (res.get("imported", 0), res.get("skipped", 0)))
                else:
                    set_flash("error", res.get("msg") or "CSV 导入失败")
            st.rerun()
        csv_errs = ss.get("tr_csv_errors") or []
        if csv_errs:
            for e in csv_errs[:20]:
                html('<div class="warn-box">第 %s 行 %s：%s</div>' % (esc(str(e.get("row"))), esc(e.get("name") or ""), esc(e.get("reason") or "")))

        st.subheader("五、学分视同标记人工调整（必填理由，留痕）")
        with st.expander("学分视同标记人工调整", expanded=True):
            e1, e2, e3 = st.columns([1.2, 1.6, 1.1])
            if ss.get("tr_ex_person") not in all_names:
                ss["tr_ex_person"] = "王建国" if "王建国" in all_names else (all_names[0] if all_names else "")
            ex_name = e1.selectbox("人员", all_names, key="tr_ex_person")
            ex_year = e2.selectbox("年度", [yr], key="tr_ex_year")
            ex_opt = e3.selectbox("调整方式", ["停用视同标记（按常规学分判定）", "恢复/启用视同标记"], key="tr_ex_enable")
            ex_reason = st.text_input("人工调整理由（必填）", key="tr_ex_reason", placeholder="例如：支援记录经核实调整 / 恢复视同")
            if st.button("保存视同标记调整", key="btn_tr_exempt_override"):
                ex_p = db.get_person_by_name(ex_name)
                enable = ("恢复" in (ex_opt or ""))
                res = training.set_exemption_override(ex_p["id"] if ex_p else 0, ex_year, enable, ex_reason, op())
                if res.get("ok"):
                    set_flash("success", "已%s %s %d 年度指令性任务学分视同标记并留痕。" % ("启用" if enable else "停用", ex_name, ex_year))
                    clear_widget_state("tr_ex_reason")
                else:
                    set_flash("error", res.get("msg") or "保存失败")
                st.rerun()
            if ovs:
                for ov in ovs:
                    html('<div class="small-note">人工调整记录：%s · %s 年 · %s · 理由：%s · 操作人：%s · %s</div>' % (
                        esc(ov.get("person_name") or ""), esc(str(ov.get("year"))),
                        "启用" if int(ov.get("enabled") or 0) == 1 else "停用",
                        esc(ov.get("reason") or ""), esc(ov.get("operator") or ""), esc(ov.get("updated_at") or "")))
    else:
        html('<div class="info-box">继教学分补录由审核人办理。</div>')

    st.divider()
    st.caption("医师职称晋级与护士层级晋级培训清单详见右上角「ⓘ 使用说明」第十三节。")
    if st.button("前往晋升管理 →", key="tr_goto_promo"):
        goto("晋升管理")


# ===========================================================================
# 8. 派遣支援
# ===========================================================================
def _page_support_v023_legacy():
    st.title("派遣支援")
    show_flash()
    cfg = rules.get_config()

    warnings = support.list_warnings()
    pending_w = [w for w in warnings if w["status"] == "待处理"]
    if pending_w:
        st.subheader("人力不足预警（待处理）")
        for w in pending_w:
            html('<div class="alert-big"><div class="t">%s人力不足预警（仅剩 %d 人，无替班冗余）</div>'
                 '<div class="s">%s<br/>处理建议：向医务处申请调配。请选择「确认已知悉」或「忽略」（均留痕并记录状态）。</div></div>' % (
                     esc(w["group_name"]), int(w["remaining_count"]), esc(w["message"])))
            if is_approver():
                w1, w2, w3 = st.columns([1.2, 1.0, 2.6])
                wnote = w3.text_input("处理备注（可选）", key="warn_note_%d" % w["id"])
                if w1.button("确认已知悉", type="primary", key="btn_warn_ok_%d" % w["id"], use_container_width=True):
                    res = support.handle_warning(w["id"], "确认", wnote, op())
                    if res["ok"]:
                        set_flash("success", "已确认 %s 人力不足预警并留痕（已向医务处申请调配）。" % w["group_name"])
                    else:
                        set_flash("error", res["msg"])
                    st.rerun()
                if w2.button("忽略", key="btn_warn_ignore_%d" % w["id"], use_container_width=True):
                    res = support.handle_warning(w["id"], "忽略", wnote, op())
                    if res["ok"]:
                        set_flash("warning", "已忽略 %s 人力不足预警并留痕。" % w["group_name"])
                    else:
                        set_flash("error", res["msg"])
                    st.rerun()
    handled_w = [w for w in warnings if w["status"] != "待处理"]
    if handled_w:
        with st.expander("预警记录（已处理/预置 %d 条）" % len(handled_w), expanded=False):
            hrows = [{"组别": w["group_name"], "剩余在岗可值班医生": w["remaining_count"], "冗余线": w["line"],
                      "状态": w["status"], "处理人": w.get("handled_by") or "", "处理时间": w.get("handled_at") or "",
                      "备注": w.get("note") or "", "预警内容": w["message"]} for w in handled_w]
            st.dataframe(pd.DataFrame(hrows), use_container_width=True, hide_index=True)

    dr = ss.get("dispatch_result")
    if dr:
        mline = "、".join("%s：移除 %d 条（出勤班次 %d 个）%s" % (
            r["month"], r["removed_rows"], r["removed_work"], ("；重算：" + "；".join(r["changes"])) if r["changes"] else "")
            for r in dr["months"]) or "该人当前无进行中的排班月份"
        html('<div class="alert-big"><div class="t">最近一次派遣结果：%s → %s（已生效）</div>'
             '<div class="s">支援期：%s 至 %s；补贴 %.0f 元/月；绩效记录同步：%d 个月。<br/>'
             '排班自动重算：%s<br/>%s</div></div>' % (
                 esc(dr["person"]["name"]), esc(dr["mission"]["name"]), esc(dr["mission"]["start"]), esc(dr["mission"]["end"]),
                 float(dr["mission"]["subsidy"]), int(dr.get("perf_updated") or 0), esc(mline),
                 ("新生成预警：" + "；".join("%s人力不足预警（仅剩 %d 人，无替班冗余）" % (w["group_name"], w["remaining_count"]) for w in dr["warnings"]) + "。请在上方预警面板确认已知悉或忽略。")
                 if dr.get("warnings") else "本次派遣未新增人力不足预警。"))
        if st.button("收起派遣结果", key="btn_close_dr"):
            ss.pop("dispatch_result", None)
            st.rerun()

    st.divider()
    if is_approver():
        st.subheader("新建支援任务（筛选条件实时重算；可采纳系统推荐或手动指定）")
        html('<div class="info-box"><b>演示口径：</b>默认条件「最低职称 主治医师及以上 + 要求医疗组组长经历 + 排除科主任 + 排除支援中」下，仅 <b>刘慧敏</b>（医疗二组组长、主治医师）符合：'
             '陈志远（科主任）排除；王建国（支援中）排除；郑凯文（一组代理负责人，非组长）不满足组长经历；宋佳音（非组长）不满足；赵子豪、孙晓萌职称及组长经历均不满足。'
             '调整条件（如取消「要求组长经历」或改最低职称）可实时看到候选变化。科主任编入全科、不计入医疗组冗余；冗余线为派遣后预警阈值（默认 3 人，含组长）。</div>')
        doctors = [p for p in db.get_persons() if p["category"] == "医生"]
        doc_names = [p["name"] for p in doctors]
        min_idx = default = 0

        default_name = "援藏医疗支援 1 年" if "sup_name" not in ss else None
        if default_name:
            ss["sup_name"] = default_name
        if "sup_loc" not in ss:
            ss["sup_loc"] = "西藏某县人民医院"
        if "sup_dur" not in ss:
            ss["sup_dur"] = 12
        if "sup_title" not in ss:
            ss["sup_title"] = "主治医师"
        if "sup_sub" not in ss:
            ss["sup_sub"] = 5000.0
        if "sup_leader" not in ss:
            ss["sup_leader"] = True
        if "sup_director" not in ss:
            ss["sup_director"] = True
        if "sup_supporting" not in ss:
            ss["sup_supporting"] = True
        if "sup_excl" not in ss:
            ss["sup_excl"] = []
        if "sup_red" not in ss:
            ss["sup_red"] = int(cfg["redundancy_line"])

        f1, f2, f3, f4 = st.columns([1.5, 1.3, 0.8, 0.8])
        m_name = f1.text_input("任务名称", key="sup_name", placeholder="例如：援藏医疗支援 1 年")
        m_loc = f2.text_input("支援地点", key="sup_loc")
        m_dur = f3.number_input("时长（月）", min_value=1, max_value=60, step=1, key="sup_dur")
        m_sub = f4.number_input("支援补贴（元/月）", min_value=0.0, max_value=100000.0, step=500.0, key="sup_sub")
        g1, g2, g3, g4, g5 = st.columns([1.1, 1.2, 1.2, 1.2, 1.5])
        title_opts = support.MIN_TITLE_OPTIONS
        m_title = g1.selectbox("最低职称", title_opts, key="sup_title")
        m_leader = g2.checkbox("要求医疗组组长经历", key="sup_leader")
        m_director = g3.checkbox("排除科主任", key="sup_director")
        m_supporting = g4.checkbox("排除支援中", key="sup_supporting")
        m_red = g5.number_input("派遣后冗余线（人，默认 3）", min_value=1, max_value=10, step=1, key="sup_red")
        m_excl = st.multiselect("排除名单（多选，手动调整）", doc_names, key="sup_excl", placeholder="可多选需要排除的医生")
        params = {
            "name": m_name, "location": m_loc, "duration_months": int(m_dur), "min_title": m_title,
            "subsidy_per_month": float(m_sub), "require_leader": bool(m_leader), "exclude_director": bool(m_director),
            "exclude_supporting": bool(m_supporting), "redundancy_line": int(m_red), "exclude_names": list(m_excl),
        }
        cands = support.evaluate_candidates(params)
        eligible = [c for c in cands if c["eligible"]]
        trows_html = []
        for c in cands:
            p = c["person"]
            if c["eligible"]:
                res_txt = badge("符合条件", "green")
                cls = ""
            else:
                res_txt = badge("排除", "red")
                cls = "row-danger"
            trows_html.append('<tr class="%s"><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % (
                cls, esc(p["name"]), esc(p["title"]), esc(p.get("group_name") or ""),
                "是" if p.get("is_leader") else "否", esc(p["status"]), res_txt,
                esc("；".join(c["reasons"]) if c["reasons"] else "—")))
        html('<table class="simple"><tr><th>医生</th><th>职称</th><th>医疗组</th><th>组长经历</th><th>状态</th><th>筛选结果</th><th>符合 / 排除原因</th></tr>%s</table>' % "".join(trows_html))
        if len(eligible) == 1:
            html('<div class="ok-box">系统推荐：<b>%s</b>（当前条件下 <b>唯一</b> 符合者）。可直接采纳推荐，也可手动指定其他人选并填写理由。</div>' % esc(eligible[0]["person"]["name"]))
        elif len(eligible) > 1:
            html('<div class="info-box">当前条件下符合者 %d 人：%s。请选择拟派遣人选（均为筛选合格人选）。</div>' % (
                len(eligible), esc("、".join(c["person"]["name"] for c in eligible))))
        else:
            html('<div class="warn-box">当前条件下无符合者。可调整筛选条件，或在下方手动指定人选并填写理由。</div>')

        pick_opts = []
        pick_default = 0
        for i, c in enumerate(cands):
            p = c["person"]
            lb = "%s（%s，%s）%s" % (p["name"], p["title"], p.get("group_name") or "—", "" if c["eligible"] else " — 不符合：" + "、".join(c["reasons"]))
            pick_opts.append(lb)
            if eligible and p["id"] == eligible[0]["person"]["id"] and pick_default == 0:
                pick_default = i
        if "sup_person" not in ss or ss.get("sup_person") not in pick_opts:
            ss["sup_person"] = pick_opts[pick_default] if pick_opts else ""
        s1, s2 = st.columns([2.4, 2.2])
        pick = s1.selectbox("拟派遣人选（全部医生；采纳推荐或手动指定）", pick_opts, key="sup_person")
        sel_name = pick.split("（")[0]
        sel_cand = next((c for c in cands if c["person"]["name"] == sel_name), None)
        if sel_cand is None:
            st.info("请选择拟派遣医生。")
        else:
            sel_eligible = sel_cand["eligible"]
            if sel_eligible:
                source_mode = "采纳系统推荐" if len(eligible) == 1 else "筛选合格人选"
                reason_txt = s2.text_input("备注/理由（可选）", key="sup_reason", placeholder="采纳系统推荐可留空")
            else:
                source_mode = "手动指定"
                reason_txt = s2.text_input("手动指定理由（必填，所选人员不符合筛选条件）", key="sup_reason",
                                            placeholder="例如：经科室核心小组讨论，指定该同志执行本次任务")
            html('<div class="small-note">拟派遣：<b>%s</b>（%s）· %s　｜　人选来源：%s</div>' % (
                esc(sel_cand["person"]["name"]), esc(sel_cand["person"]["title"]), esc(sel_cand["person"]["status"]), esc(source_mode)))
            if st.button("确认派遣（进入二次确认）", type="primary", key="btn_sup_next"):
                if not (m_name or "").strip() or not (m_loc or "").strip():
                    set_flash("error", "请填写任务名称与支援地点。")
                    st.rerun()
                if not sel_eligible and not (reason_txt or "").strip():
                    set_flash("error", "所选人员 %s 不符合当前筛选条件，手动指定必须填写理由。" % sel_cand["person"]["name"])
                    st.rerun()
                ss["pending_dispatch"] = {"params": params, "person_id": sel_cand["person"]["id"], "source_mode": source_mode, "reason": reason_txt}
                st.rerun()
            pdisp = ss.get("pending_dispatch")
            if pdisp:
                pname = db.get_person(pdisp["person_id"])["name"]
                html('<div class="alert-big"><div class="t">二次确认：确认派遣 %s 执行「%s」？</div>'
                     '<div class="s"><b>该人将退出排班</b>：状态更新为「支援中」，从本月及以后所有已有排班（本月已发布、下月草稿/已发布）中移除其全部班次并自动重算'
                     '（如孙晓萌夜班一线的二线听班自动补位、护士治疗班/备班重排）；已有绩效记录同步为「支援中 + 保留基本绩效 1.000 + 支援补贴 %.0f 元/月」；'
                     '若医疗组在岗可值班医生低于冗余线 %d 人，将生成人力不足预警。<br/>'
                     '任务：%s ｜ 地点：%s ｜ 时长：%d 个月 ｜ 补贴：%.0f 元/月 ｜ 人选来源：%s%s</div></div>' % (
                         esc(pname), esc(pdisp["params"]["name"]), float(pdisp["params"]["subsidy_per_month"]),
                         int(pdisp["params"]["redundancy_line"]), esc(pdisp["params"]["name"]), esc(pdisp["params"]["location"]),
                         int(pdisp["params"]["duration_months"]), float(pdisp["params"]["subsidy_per_month"]),
                         esc(pdisp["source_mode"]), ("（理由：" + esc(pdisp["reason"])) + "）" if (pdisp.get("reason") or "").strip() else ""))
                c1, c2 = st.columns([1.4, 1.2])
                if c1.button("确认派遣（该人将退出排班）", type="primary", key="btn_sup_confirm"):
                    res = support.dispatch_support(pdisp["params"], pdisp["person_id"], op(), pdisp["source_mode"], pdisp.get("reason") or "")
                    ss.pop("pending_dispatch", None)
                    if res["ok"]:
                        ss["dispatch_result"] = res
                        set_flash("success", "已派遣 %s 执行「%s」：人员状态=支援中，已退出排班并自动重算 %d 个排班月份%s。" % (
                            res["person"]["name"], res["mission"]["name"], len(res["months"]),
                            ("，生成预警：" + "；".join(w["group_name"] + "仅剩 %d 人" % w["remaining_count"] for w in res["warnings"])) if res["warnings"] else ""))
                    else:
                        set_flash("error", res["msg"])
                    st.rerun()
                if c2.button("取消", key="btn_sup_cancel"):
                    ss.pop("pending_dispatch", None)
                    st.rerun()
    else:
        st.subheader("候选人筛选结果（只读）")
        html('<div class="info-box">派遣确认与人力不足预警处理由审核人（科主任 / 护士长）办理。</div>')
        params_ro = {"name": "", "location": "", "duration_months": 12, "min_title": "主治医师", "subsidy_per_month": 0.0,
                     "require_leader": True, "exclude_director": True, "exclude_supporting": True,
                     "redundancy_line": int(cfg["redundancy_line"]), "exclude_names": []}
        cands_ro = support.evaluate_candidates(params_ro)
        trows_ro = []
        for c in cands_ro:
            p = c["person"]
            res_txt = badge("符合条件", "green") if c["eligible"] else badge("排除", "red")
            cls = "" if c["eligible"] else "row-danger"
            trows_ro.append('<tr class="%s"><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % (
                cls, esc(p["name"]), esc(p["title"]), esc(p.get("group_name") or ""),
                "是" if p.get("is_leader") else "否", esc(p["status"]), res_txt,
                esc("；".join(c["reasons"]) if c["reasons"] else "—")))
        html('<table class="simple"><tr><th>医生</th><th>职称</th><th>医疗组</th><th>组长经历</th><th>状态</th><th>筛选结果</th><th>符合 / 排除原因</th></tr>%s</table>' % "".join(trows_ro))
        elig_ro = [c["person"]["name"] for c in cands_ro if c["eligible"]]
        html('<div class="small-note">默认口径（主治医师及以上 + 要求组长经历 + 排除科主任 + 排除支援中）下符合者：%s。</div>' % esc("、".join(elig_ro) if elig_ro else "无"))

    st.divider()
    st.subheader("任务台账")
    missions = support.list_missions()
    if missions:
        mrows = []
        for m in missions:
            conds = "最低%s；%s组长经历；%s科主任；%s支援中；冗余线%s；排除名单[%s]" % (
                m["min_title"], "要求" if m["require_leader"] else "不要求",
                "排除" if m["exclude_director"] else "不限", "排除" if m["exclude_supporting"] else "不限",
                m["redundancy_line"], m.get("exclude_names") or "无")
            mrows.append({"任务名称": m["name"], "地点": m["location"], "时长(月)": m["duration_months"],
                          "补贴(元/月)": m["subsidy_per_month"], "派遣人员": m.get("selected_name") or "—",
                          "状态": m["status"], "筛选条件": conds, "创建人": m.get("created_by") or "",
                          "创建时间": m.get("created_at") or "", "排班重算摘要": m.get("changes_summary") or ""})
        st.dataframe(pd.DataFrame(mrows), use_container_width=True, hide_index=True)
    else:
        st.caption("暂无支援任务。")
    assigns = support.list_assignments()
    if assigns:
        with st.expander("支援执行中/历史记录（%d 条）" % len(assigns), expanded=False):
            arows = [{"人员": a["person_name"], "支援任务": a["mission_name"], "地点": a["location"],
                      "开始": a["start_date"], "结束": a["end_date"], "补贴(元/月)": a["subsidy_per_month"],
                      "状态": a["status"], "重算摘要": a.get("changes_summary") or ""} for a in assigns]
            st.dataframe(pd.DataFrame(arows), use_container_width=True, hide_index=True)


# ===========================================================================
# 9. 晋升管理
# ===========================================================================
def _page_promotion_v023_legacy():
    st.title("晋升管理")
    show_flash()
    if not is_approver():
        html('<div class="info-box">晋升条件修正、学分补录与确认由审核人办理。</div>')
    promos = training.get_promotions()
    if not promos:
        html('<div class="info-box">当前没有晋升流程。</div>')
        return
    yr = date.today().year
    for pr in promos:
        done = pr["status"] == "已完成"
        html('<div class="card %s"><b style="font-size:16.5px;">%s · %s → %s</b>　%s　<span style="color:var(--text-2);font-size:13px;">当前层级：%s（%s）</span>'
             '<div style="font-size:13.5px;color:var(--text-2);margin-top:5px;">条件进度：%d%%（%d/%d 项满足）%s</div>'
             '<div class="progress %s"><div style="width:%d%%;"></div></div></div>' % (
                 "card-ok" if done else "card-danger", esc(pr["person_name"]), esc(pr["from_level"]), esc(pr["to_level"]),
                 badge("已完成", "green") if done else badge("进行中 · 待办", "red"), esc(pr.get("current_level") or ""),
                 esc(pr.get("group_name") or ""), pr["progress"], pr["met_count"], pr["total_count"],
                 ("；完成时间：%s（%s）" % (esc(pr.get("completed_at") or ""), esc(pr.get("operator") or ""))) if done else "",
                 "progress-green" if pr["progress"] >= 100 else "progress-red", pr["progress"]))
        if done:
            continue
        html('<div class="small-note">逐项核对表（✓ 满足 / × 未满足）；非自动项可人工修正并必填说明留痕；继教学分项由学分台账自动判定，补录后同步。</div>')
        for it in pr["items"]:
            cc = st.columns([1.5, 0.8, 2.4, 2.3])
            cc[0].markdown("**%s**" % esc(it["item_name"]))
            cc[1].markdown(badge("✓ 满足", "green") if it["met"] else badge("× 未满足", "red"), unsafe_allow_html=True)
            cc[2].caption(it.get("note") or "")
            if it["auto"]:
                cc[3].caption("由继教学分台账自动判定（下方可补录线下学分并同步）")
            elif is_approver():
                with cc[3]:
                    with st.form("promo_item_%d" % it["id"]):
                        note_in = st.text_input("人工修正说明（必填）", key="pi_note_%d" % it["id"])
                        target_met = not bool(it["met"])
                        sub = st.form_submit_button("修正为「%s」" % ("满足" if target_met else "未满足"))
                        if sub:
                            res = training.toggle_promotion_item(it["id"], target_met, note_in, op())
                            if res["ok"]:
                                set_flash("success", "已人工修正「%s」为「%s」并留痕。" % (it["item_name"], "满足" if target_met else "未满足"))
                            else:
                                set_flash("error", res["msg"])
                            st.rerun()
        auto_item = next((i for i in pr["items"] if i["auto"]), None)
        if auto_item is not None and not auto_item["met"]:
            html('<div class="warn-box"><b>继教学分未达标（走学分台账补录并自动同步）：</b>%s</div>' % esc(auto_item.get("note") or ""))
            if is_approver():
                remaining = training.ANNUAL_REQUIRED_CREDITS - training.total_credits(pr["person_id"], yr)
                cc1, cc2, cc3, cc4 = st.columns([1.2, 0.9, 2.2, 1.1])
                cr_type = cc1.selectbox("补录类型", training.CREDIT_TYPES, index=training.CREDIT_TYPES.index("院内培训"), key="promo_cr_type_%d" % pr["id"])
                cr_pts = cc2.number_input("分值（默认补足差额）", min_value=0.5, max_value=50.0, value=float(max(0.5, round(remaining, 1))), step=0.5, format="%.1f", key="promo_cr_pts_%d" % pr["id"])
                cr_note = cc3.text_input("说明（依据，必填）", key="promo_cr_note_%d" % pr["id"], placeholder="例如：补录线下继教项目学分（护理部备案）")
                cc4.write("")
                cc4.write("")
                if cc4.button("补录并同步学分", type="primary", key="btn_promo_cr_%d" % pr["id"]):
                    res = training.add_credit(pr["person_id"], yr, cr_type, cr_pts, cr_note, op())
                    if res["ok"]:
                        set_flash("success", "已为 %s 补录继教学分 %.1f 分，累计 %.1f 分，晋升核对表已同步。" % (
                            pr["person_name"], float(cr_pts), res["total"]))
                        clear_widget_state("promo_cr_note_%d" % pr["id"])
                    else:
                        set_flash("error", res["msg"])
                    st.rerun()
        if is_approver():
            st.write("")
            if pr["all_met"]:
                if st.button("确认晋升（%s → %s）" % (pr["from_level"], pr["to_level"]), type="primary", key="btn_promo_confirm_%d" % pr["id"]):
                    res = training.confirm_promotion(pr["id"], op())
                    if res["ok"]:
                        set_flash("success", "确认晋升完成：%s 层级已由 %s 更新为 %s，晋升状态已完成，看板待办已消除，留痕完成。" % (
                            pr["person_name"], pr["from_level"], pr["to_level"]))
                    else:
                        set_flash("error", res["msg"])
                    st.rerun()
            else:
                unmet_cnt = pr["total_count"] - pr["met_count"]
                st.button("确认晋升（尚有 %d 项未满足，暂不可用）" % unmet_cnt, disabled=True, key="btn_promo_confirm_dis_%d" % pr["id"])


def _split_names(s):
    s = (s or "").replace("，", "、").replace(",", "、").replace("；", "、").replace(";", "、").replace(" ", "、")
    return [x.strip() for x in s.split("、") if x.strip()]


def _num_s(v):
    try:
        f = float(v)
        return str(int(f)) if abs(f - int(f)) < 1e-9 else ("%.1f" % f)
    except Exception:
        return str(v)


def page_support():
    st.title("派遣支援")
    show_flash()
    # ---------------- 一、在援人员与期满管理 ----------------
    st.subheader("一、在援人员与期满管理")
    assigns = support.list_assignments(include_archived=True)
    if assigns:
        export_button(pd.DataFrame([{"人员": a.get("person_name") or "", "支援任务": a.get("mission_name") or a.get("title") or "",
                                     "受援单位": a.get("location") or "", "开始日期": a.get("start_date") or "",
                                     "结束日期": a.get("end_date") or "", "时长(月)": a.get("duration_months") or "",
                                     "状态": a.get("status") or "", "基层工作津贴(元/天)": a.get("daily_allowance") or "",
                                     "交通生活补助(元/天)": a.get("transport_allowance") or "",
                                     "期满考核": a.get("evaluation") or "", "考核意见": a.get("evaluation_comment") or "",
                                     "考核时间": a.get("evaluated_at") or ""} for a in assigns]),
                     "支援人员台账.csv", "btn_sup_assign_export")
    active = [a for a in assigns if a["status"] == "执行中"]
    returned = [a for a in assigns if a["status"] == "已返岗"]
    archived = [a for a in assigns if a["status"] == "已归档"]
    cur_year = date.today().year
    for a in support.expiring_assignments(15):
        html('<div class="warn-box">期满提醒（到期前 15 天）：<b>%s</b>（%s）剩余 <b>%s</b> 天（到期日 %s），请做好返岗与考核鉴定准备。</div>' % (
            esc(a.get("person_name") or ""), esc(a.get("task_name") or ""), a.get("days_left"), esc(a.get("end_date") or "")))
    if not active:
        html('<div class="info-box">当前无在援人员。</div>')
    for a in active:
        aid = a["id"]
        try:
            gm = support.grassroot_months(a["person_id"])
            ex = support.credit_exemption(a["person_id"], cur_year)
        except Exception:
            gm, ex = 0.0, {"exempt": False, "months": 0}
        el = a.get("elapsed_months") or 0
        dur = a.get("duration_months") or 6
        pct = min(100, int(round(100.0 * el / dur))) if dur else 0
        gpct = min(100, int(round(100.0 * float(gm) / 12.0)))
        credit_html = badge("学分已达标（指令性任务满 3 个月，视同完成当年 25 学分）", "green") if a.get("credit_exempt") else \
            '<span class="small-note">当年指令性任务累计 %s 个月</span>' % esc(str(ex.get("months", 0)))
        html('<div class="supp-card"><div class="supp-title">%s · %s · %s %s</div>'
             '<div>任务：<b>%s</b> ｜ 来源：%s ｜ 受援单位：%s ｜ %s 至 %s</div>'
             '<div>已派出 %s 个月 / 期限 %s 个月</div><div class="progress-track"><div class="progress-fill" style="width:%d%%;"></div></div>'
             '<div>基层服务累计 %s / 12 个月</div><div class="progress-track"><div class="progress-fill ok" style="width:%d%%;"></div></div>'
             '<div>%s</div><div>待遇：保留原绩效（系数 1.000）+ 基层工作津贴 %.0f 元/天 + 交通生活补助 %.0f 元/天</div></div>' % (
                 esc(a.get("person_name") or ""), esc(a.get("person_title") or a.get("title") or ""), esc(a.get("group_name") or ""),
                 badge("执行中", "blue"), esc(a.get("task_name") or ""), esc(a.get("source") or ""), esc(a.get("location") or ""),
                 esc(a.get("start_date") or ""), esc(a.get("end_date") or ""), esc(str(el)), esc(str(dur)), pct,
                 esc(_num_s(gm)), gpct, credit_html, float(a.get("daily_allowance") or 0), float(a.get("transport_allowance") or 0)))
        if is_approver():
            n1, n2 = st.columns([3.0, 1.3])
            rn = n1.text_input("返岗说明（可选）", key="sup_return_note_%d" % aid)
            if n2.button("办理期满返岗", key="btn_sup_return_%d" % aid, use_container_width=True):
                res = support.process_return(aid, op(), rn)
                set_flash("success" if res.get("ok") else "error", res.get("msg") or "操作失败")
                if res.get("ok"):
                    clear_widget_state("sup_return_note_%d" % aid)
                st.rerun()

    if returned:
        st.markdown("**已返岗 · 待期满考核鉴定（%d 条）**" % len(returned))
    for a in returned:
        aid = a["id"]
        html('<div class="supp-card" style="border-left-color: var(--amber);"><div class="supp-title">%s · %s %s</div>'
             '<div>任务：%s ｜ 来源：%s ｜ %s 至 %s ｜ 已派出 %s 个月 ｜ 返岗日期：%s</div></div>' % (
                 esc(a.get("person_name") or ""), esc(a.get("person_title") or a.get("title") or ""), badge("已返岗", "yellow"),
                 esc(a.get("task_name") or ""), esc(a.get("source") or ""), esc(a.get("start_date") or ""), esc(a.get("end_date") or ""),
                 esc(str(a.get("duration_months") or 6)), esc(a.get("returned_at") or "")))
        if is_approver():
            e1, e2, e3, e4 = st.columns([1.1, 2.3, 1.2, 1.1])
            ev_opts = ["优", "良", "合格"]
            ev_key = "sup_eval_%d" % aid
            if ss.get(ev_key) not in ev_opts:
                ss.pop(ev_key, None)
            ev = e1.selectbox("受援单位期满考核评价", ev_opts, key=ev_key)
            ev_cm = e2.text_input("考核鉴定意见", key="sup_eval_note_%d" % aid)
            e3.write("")
            e3.write("")
            if e4.button("期满考核鉴定并归档", type="primary", key="btn_sup_archive_%d" % aid, use_container_width=True):
                res = support.record_evaluation(aid, ev, ev_cm, op())
                set_flash("success" if res.get("ok") else "error", res.get("msg") or "操作失败")
                if res.get("ok"):
                    clear_widget_state("sup_eval_note_%d" % aid)
                st.rerun()
    if (active or returned) and not is_approver():
        html('<div class="info-box">期满返岗与考核鉴定由审核人（科主任 / 护士长）办理。</div>')

    if archived:
        st.markdown("**已归档支援记录（%d 条）**" % len(archived))
        for a in archived:
            ex_badge = badge("考核：%s" % (a.get("evaluation") or "—"), "green" if a.get("evaluation") == "优" else "blue")
            html('<div class="supp-card" style="border-left-color: var(--ok);"><div class="supp-title">%s · %s %s</div>'
                 '<div>任务：%s ｜ 来源：%s ｜ 受援单位：%s ｜ %s 至 %s ｜ 已派出 %s 个月</div>'
                 '<div>评价：%s ｜ 鉴定意见：%s ｜ 归档时间：%s</div></div>' % (
                     esc(a.get("person_name") or ""), esc(a.get("person_title") or a.get("title") or ""), badge("已归档", "green"),
                     esc(a.get("task_name") or ""), esc(a.get("source") or ""), esc(a.get("location") or ""),
                     esc(a.get("start_date") or ""), esc(a.get("end_date") or ""), esc(str(a.get("duration_months") or 6)),
                     ex_badge, esc(a.get("evaluation_comment") or "—"), esc(a.get("evaluated_at") or "")))

    # ---------------- 二、在招任务台账 ----------------
    st.divider()
    st.subheader("二、在招任务台账")
    tasks = support.list_tasks()
    if tasks:
        trows = "".join(
            '<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%d</td><td>%d</td><td>%s</td><td>%.0f</td><td>%.0f</td></tr>' % (
                esc(t.get("title") or ""), esc(t.get("source") or ""), esc(t.get("location") or ""), esc(t.get("specialty") or ""),
                esc(t.get("category") or ""), esc(t.get("min_title") or ""), int(t.get("duration_months") or 6), int(t.get("headcount") or 1),
                esc(t.get("status") or ""), float(t.get("daily_allowance") or 0), float(t.get("transport_allowance") or 0)) for t in tasks)
        html('<table class="simple"><tr><th>标题</th><th>来源</th><th>受援单位</th><th>专业要求</th><th>类别</th><th>职称要求</th>'
             '<th>期限(月)</th><th>名额</th><th>状态</th><th>基层工作津贴(元/天)</th><th>交通生活补助(元/天)</th></tr>%s</table>' % trows)
        export_button(pd.DataFrame([{"标题": t.get("title") or "", "来源": t.get("source") or "", "受援单位": t.get("location") or "",
                                     "专业要求": t.get("specialty") or "", "类别": t.get("category") or "",
                                     "职称要求": t.get("min_title") or "", "期限(月)": int(t.get("duration_months") or 6),
                                     "名额": int(t.get("headcount") or 1), "状态": t.get("status") or "",
                                     "基层工作津贴(元/天)": float(t.get("daily_allowance") or 0),
                                     "交通生活补助(元/天)": float(t.get("transport_allowance") or 0)} for t in tasks]),
                     "支援任务台账.csv", "btn_sup_tasks_export")
    else:
        st.caption("暂无支援任务。")
    if is_approver():
        with st.expander("新建 / 接收支援任务", expanded=False):
            title_opts = ["主治医师及以上", "副主任医师及以上", "主任医师及以上", "护师及以上", "主管护师及以上", "副主任护师及以上"]
            f1, f2, f3, f4 = st.columns([1.6, 1.2, 1.1, 1.1])
            nt_title = f1.text_input("任务名称", key="sup_t_title", placeholder="例如：对口支援某县人民医院（卫健委指令性任务）")
            if ss.get("sup_t_source") not in support.TASK_SOURCES:
                ss.pop("sup_t_source", None)
            nt_source = f2.selectbox("任务来源", support.TASK_SOURCES, key="sup_t_source")
            nt_loc = f3.text_input("受援单位", key="sup_t_loc", placeholder="某县人民医院")
            nt_spec = f4.text_input("专业要求", key="sup_t_spec", value="普外科")
            g1, g2, g3, g4 = st.columns([1.1, 1.1, 1.1, 1.6])
            nt_cat = g1.selectbox("类别", ["医生", "护士"], key="sup_t_cat")
            if ss.get("sup_t_mintitle") not in title_opts:
                ss.pop("sup_t_mintitle", None)
            nt_min = g2.selectbox("职称要求", title_opts, key="sup_t_mintitle")
            nt_months = g3.number_input("期限（月）", min_value=6, max_value=60, value=6, step=1, key="sup_t_months")
            nt_hc = g4.number_input("名额（人）", min_value=1, max_value=20, value=1, step=1, key="sup_t_hc")
            h1, h2, h3 = st.columns([1.0, 1.0, 3.0])
            nt_daily = h1.number_input("基层工作津贴（元/天）", min_value=0.0, max_value=2000.0, value=120.0, step=10.0, key="sup_t_daily")
            nt_trans = h2.number_input("交通生活补助（元/天）", min_value=0.0, max_value=2000.0, value=40.0, step=10.0, key="sup_t_trans")
            nt_desc = h3.text_input("说明", key="sup_t_desc", placeholder="例如：要求主治医师及以上，期限 6 个月，名额 1 人")
            if st.button("新建支援任务", type="primary", key="btn_sup_task_add"):
                res = support.create_task({"title": nt_title, "source": nt_source, "location": nt_loc, "specialty": nt_spec,
                                           "category": nt_cat, "min_title": nt_min, "duration_months": int(nt_months),
                                           "headcount": int(nt_hc), "description": nt_desc, "daily_allowance": float(nt_daily),
                                           "transport_allowance": float(nt_trans)}, op())
                set_flash("success" if res.get("ok") else "error", ("已新建支援任务：%s（在招）。" % nt_title) if res.get("ok") else (res.get("msg") or "新建失败"))
                st.rerun()

    open_tasks = [t for t in tasks if t.get("status") == "在招"]
    me = db.get_person(ss.get("auth_person_id") or 0)
    cur_login = (me or {}).get("name") or ss.get("auth_name") or ""
    if not open_tasks:
        html('<div class="info-box">当前暂无在招任务。</div>')
    for t in open_tasks:
        tid = t["id"]
        html('<div class="card"><b style="font-size:15px;">%s</b> %s '
             '<span class="small-note">%s ｜ %s ｜ 类别 %s ｜ %s ｜ 期限 %d 个月 ｜ 名额 %d ｜ 津贴 %.0f 元/天 + 交通生活补助 %.0f 元/天</span>'
             '<div class="small-note">%s</div></div>' % (
                 esc(t.get("title") or ""), badge("在招", "green"), esc(t.get("source") or ""), esc(t.get("location") or ""),
                 esc(t.get("category") or ""), esc(t.get("min_title") or ""), int(t.get("duration_months") or 6),
                 int(t.get("headcount") or 1), float(t.get("daily_allowance") or 0), float(t.get("transport_allowance") or 0),
                 esc(t.get("description") or "")))

        st.markdown("**通道一 · 组织选派（智能筛选）**")
        title_choices = ["主治医师及以上", "副主任医师及以上", "主任医师及以上", "护师及以上", "主管护师及以上", "副主任护师及以上"]
        if is_approver():
            mt_key = "sup_org_mintitle_%d" % tid
            dflt = t.get("min_title") if t.get("min_title") in title_choices else title_choices[0]
            if ss.get(mt_key) not in title_choices:
                ss[mt_key] = dflt
            o1, o2, o3 = st.columns([1.3, 2.2, 1.3])
            mt = o1.selectbox("最低职称要求（可人工调整）", title_choices, key=mt_key)
            excl_txt = o2.text_input("人工排除名单（顿号或逗号分隔）", key="sup_org_excl_%d" % tid)
            excl_rec = o3.checkbox("排除近 2 年有投诉/差错记录", value=True, key="sup_org_norec_%d" % tid)
            cond = {"min_title": mt, "exclude_names": _split_names(excl_txt), "exclude_records": bool(excl_rec)}
            cands = support.evaluate_candidates(tid, cond)
            if st.button("应用筛选条件（留痕）", key="btn_sup_org_screen_%d" % tid):
                db.add_log(op(), "派遣支援", "调整筛选条件", target=t.get("title") or "", new_value="组织选派筛选",
                           detail="最低职称=%s；排除近2年投诉/差错=%s；排除名单=[%s]" % (mt, "是" if excl_rec else "否", "、".join(cond["exclude_names"]) or "无"))
                set_flash("success", "已应用组织选派筛选条件并留痕。")
                st.rerun()
        else:
            cands = support.evaluate_candidates(tid, None)
            html('<div class="small-note">筛选条件由审核人调整；当前为默认口径只读展示候选结果。</div>')
        for c in cands:
            p = c["person"]
            reasons_txt = "；".join(c.get("reasons") or [])
            notes_txt = "；".join(c.get("notes") or [])
            body = ("排除原因：" + esc(reasons_txt)) if reasons_txt else "无排除原因"
            if notes_txt:
                _nt = notes_txt[3:] if notes_txt.startswith("提示：") else notes_txt
                body += '<div style="color:#ffd0a0;">提示：%s</div>' % esc(_nt)
            html('<div class="precheck-row"><div class="pr-head">%s · %s · %s · 状态 %s　%s</div><div>%s</div></div>' % (
                esc(p["name"]), esc(p.get("title") or ""), esc(p.get("group_name") or ""), esc(p.get("status") or ""),
                badge("符合", "green") if c["eligible"] else badge("排除", "red"), body))
        if is_approver():
            org_reason = st.text_input("组织选派理由（可选）", key="sup_org_reason_%d" % tid)
            elig = [c for c in cands if c["eligible"]]
            if elig:
                bcols = st.columns(min(3, len(elig)))
                for i, c in enumerate(elig):
                    p = c["person"]
                    if bcols[i % len(bcols)].button("提名（组织选派）：%s" % p["name"], key="btn_sup_org_nominate_%d_%d" % (tid, p["id"]), use_container_width=True):
                        res = support.create_application(tid, p["id"], support.ORG_CHANNEL, org_reason, op())
                        set_flash("success" if res.get("ok") else "error",
                                  ("已发起组织选派：%s → %s，状态：%s" % (p["name"], t.get("title"), res.get("status") or "")) if res.get("ok") else (res.get("msg") or "发起失败"))
                        st.rerun()
            else:
                st.caption("当前条件下无符合人选；可调整筛选条件。")

        st.markdown("**通道二 · 个人申请**")
        st.caption("当前登录人：%s。" % cur_login)
        if me is None:
            html('<div class="info-box">未获取当前登录人信息，无法提交个人申请。</div>')
        elif me.get("status") != "在岗":
            html('<div class="info-box">当前账号状态为「%s」，暂不能提交个人申请。</div>' % esc(me.get("status") or ""))
        else:
            ar = st.text_area("个人意愿说明（必填）", key="sup_app_reason_%d" % tid, height=80)
            if st.button("提交报名（个人申请）", key="btn_sup_apply_%d" % tid):
                res = support.create_application(tid, me["id"], support.PERSONAL_CHANNEL, ar, op())
                if res.get("ok"):
                    set_flash("success", "已提交个人申请：%s → %s，状态：%s" % (me["name"], t.get("title"), res.get("status") or ""))
                    clear_widget_state("sup_app_reason_%d" % tid)
                else:
                    set_flash("error", res.get("msg") or "提交失败")
                st.rerun()
        st.divider()

    # ---------------- 三、申请与审批台账 ----------------
    st.subheader("三、申请与审批台账（双通道）")
    apps = support.list_applications()
    if not apps:
        html('<div class="info-box">暂无申请记录。</div>')
    if apps:
        export_button(pd.DataFrame([{"编号": a.get("id"), "申请人": a.get("person_name") or "", "类别": a.get("person_category") or "",
                                     "通道": a.get("channel") or "", "任务": a.get("task_title") or "",
                                     "状态": a.get("status") or "", "申请说明": a.get("apply_reason") or "",
                                     "护士长审批人": a.get("nurse_approver") or "", "护士长审批时间": a.get("nurse_at") or "",
                                     "护士长意见": a.get("nurse_opinion") or "", "科主任审批人": a.get("director_approver") or "",
                                     "科主任审批时间": a.get("director_at") or "", "科主任意见": a.get("director_opinion") or "",
                                     "驳回原因": a.get("reject_reason") or "", "上报备案人": a.get("filed_by") or "",
                                     "确认派出人": a.get("dispatched_by") or ""} for a in apps]),
                     "派遣支援申请与审批台账.csv", "btn_sup_apps_export")
    st_map = {"待护士长审批": "yellow", "待科主任审批": "yellow", "待上报": "blue", "已上报人事处备案": "blue",
              "已派出": "green", "已驳回": "red", "资格审查退回": "red"}
    for ap in apps:
        aid = ap["id"]
        extra = []
        if ap.get("nurse_approver"):
            extra.append("护士长审批：%s（%s）%s" % (ap.get("nurse_approver") or "", ap.get("nurse_at") or "", ap.get("nurse_opinion") or ""))
        if ap.get("director_approver"):
            extra.append("科主任审批：%s（%s）%s" % (ap.get("director_approver") or "", ap.get("director_at") or "", ap.get("director_opinion") or ""))
        if ap.get("filed_by"):
            extra.append("上报备案：%s（%s）" % (ap.get("filed_by") or "", ap.get("filed_at") or ""))
        if ap.get("dispatched_by"):
            extra.append("确认派出：%s（%s）" % (ap.get("dispatched_by") or "", ap.get("dispatched_at") or ""))
        stt = ap.get("status") or ""
        html('<div class="supp-card"><div class="supp-title">#%d %s · %s %s <span class="small-note">%s</span></div>'
             '<div>申请人：%s（%s · %s） ｜ 任务：%s ｜ 通道：<b>%s</b></div>'
             '<div>状态：%s%s</div>'
             '<div>申请说明：%s</div>%s</div>' % (
                 aid, esc(ap.get("person_name") or ""), esc(ap.get("person_title") or ""), badge(ap.get("channel") or "", "blue"),
                 esc(ap.get("task_source") or ""), esc(ap.get("person_name") or ""), esc(ap.get("person_category") or ""),
                 esc(ap.get("group_name") or ""), esc(ap.get("task_title") or ""), esc(ap.get("channel") or ""),
                 badge(stt, st_map.get(stt, "blue")), (" ｜ " + esc("；".join(extra))) if extra else "",
                 esc(ap.get("apply_reason") or "—"),
                 ('<div style="color:#ffb3c4;">退回/驳回原因：%s</div>' % esc(ap.get("reject_reason") or "")) if ap.get("reject_reason") else ""))
        if stt == "待护士长审批":
            if is_approver() and op() == "护士长":
                opn = st.text_input("护士长审批意见", key="sup_nurse_op_%d" % aid)
                b1, b2 = st.columns(2)
                if b1.button("审批通过（护士长）", type="primary", key="btn_sup_nurse_ok_%d" % aid, use_container_width=True):
                    res = support.approve_application(aid, "护士长", True, opn, op())
                    set_flash("success" if res.get("ok") else "error", ("护士长审批通过，状态：%s" % res.get("status")) if res.get("ok") else (res.get("msg") or "操作失败"))
                    st.rerun()
                if b2.button("驳回", key="btn_sup_nurse_no_%d" % aid, use_container_width=True):
                    res = support.approve_application(aid, "护士长", False, opn, op())
                    set_flash("warning" if res.get("ok") else "error", ("护士长已驳回，状态：%s" % res.get("status")) if res.get("ok") else (res.get("msg") or "操作失败"))
                    st.rerun()
            elif is_approver():
                st.caption("待护士长（吴雅芳）审批。")
            else:
                st.caption("待护士长审批。")
        elif stt == "待科主任审批":
            if is_approver() and op() == "科主任":
                opn = st.text_input("科主任审批意见", key="sup_dir_op_%d" % aid)
                b1, b2 = st.columns(2)
                if b1.button("审批通过（科主任）", type="primary", key="btn_sup_dir_ok_%d" % aid, use_container_width=True):
                    res = support.approve_application(aid, "科主任", True, opn, op())
                    set_flash("success" if res.get("ok") else "error", ("科主任审批通过，状态：%s" % res.get("status")) if res.get("ok") else (res.get("msg") or "操作失败"))
                    st.rerun()
                if b2.button("驳回", key="btn_sup_dir_no_%d" % aid, use_container_width=True):
                    res = support.approve_application(aid, "科主任", False, opn, op())
                    set_flash("warning" if res.get("ok") else "error", ("科主任已驳回，状态：%s" % res.get("status")) if res.get("ok") else (res.get("msg") or "操作失败"))
                    st.rerun()
            elif is_approver():
                st.caption("待科主任（陈志远）审批。")
            else:
                st.caption("待科主任审批。")
        elif stt == "待上报":
            if is_approver():
                if st.button("上报医院人事处备案", type="primary", key="btn_sup_file_%d" % aid):
                    res = support.file_to_hr(aid, op())
                    set_flash("success" if res.get("ok") else "error", "已上报医院人事处备案（状态：已上报人事处备案）。" if res.get("ok") else (res.get("msg") or "操作失败"))
                    st.rerun()
            else:
                st.caption("待上报医院人事处备案。")
        elif stt == "已上报人事处备案":
            if is_approver():
                dn = st.text_input("派出说明（可选）", key="sup_dispatch_note_%d" % aid)
                if st.button("确认派出（生效五处联动）", type="primary", key="btn_sup_dispatch_%d" % aid):
                    res = support.dispatch_application(aid, op(), dn)
                    if res.get("ok"):
                        set_flash("success", "已确认派出：%s；排班/考勤/绩效/学分/晋升联动已生效；新预警 %d 条。" % (
                            (res.get("person") or {}).get("name") or "", len(res.get("warnings") or [])))
                    else:
                        set_flash("error", res.get("msg") or "确认派出失败")
                    st.rerun()
            else:
                st.caption("待审核人确认派出（生效五处联动）。")

    # ---------------- 四、人力不足预警 ----------------
    st.divider()
    st.subheader("四、人力不足预警")
    warnings = support.list_warnings()
    pending_w = [w for w in warnings if w["status"] == "待处理"]
    handled_w = [w for w in warnings if w["status"] != "待处理"]
    if not pending_w:
        html('<div class="ok-box">当前无待处理的人力不足预警。</div>')
    for w in pending_w:
        html('<div class="alert-big"><div class="t">%s人力不足预警（仅剩 %d 人，无替班冗余）</div>'
             '<div class="s">%s<br/>处理建议：向医务处申请调配。请选择「确认已知悉」或「忽略」（均留痕并记录状态）。</div></div>' % (
                 esc(w["group_name"]), int(w["remaining_count"]), esc(w["message"])))
        if is_approver():
            w1, w2, w3 = st.columns([1.2, 1.0, 2.6])
            wnote = w3.text_input("处理备注（可选）", key="warn_note_%d" % w["id"])
            if w1.button("确认已知悉", type="primary", key="btn_warn_ok_%d" % w["id"], use_container_width=True):
                res = support.handle_warning(w["id"], "确认", wnote, op())
                set_flash("success" if res.get("ok") else "error", ("已确认 %s 人力不足预警并留痕（已向医务处申请调配）。" % w["group_name"]) if res.get("ok") else (res.get("msg") or "操作失败"))
                st.rerun()
            if w2.button("忽略（演示）", key="btn_warn_ignore_%d" % w["id"], use_container_width=True):
                res = support.handle_warning(w["id"], "忽略", wnote, op())
                set_flash("warning" if res.get("ok") else "error", ("已忽略 %s 人力不足预警并留痕。" % w["group_name"]) if res.get("ok") else (res.get("msg") or "操作失败"))
                st.rerun()
        else:
            st.caption("预警处理由审核人（科主任 / 护士长）办理。")
    if handled_w:
        with st.expander("已处理预警记录（%d 条）" % len(handled_w), expanded=False):
            hrows = [{"组别": w["group_name"], "剩余在岗可值班医生": w["remaining_count"], "冗余线": w["line"],
                      "状态": w["status"], "处理人": w.get("handled_by") or "", "处理时间": w.get("handled_at") or "",
                      "备注": w.get("note") or "", "预警内容": w["message"]} for w in handled_w]
            st.dataframe(pd.DataFrame(hrows), use_container_width=True, hide_index=True)
            export_button(pd.DataFrame(hrows), "人力不足预警处理记录.csv", "btn_sup_warn_export")


def page_promotion():
    st.title("晋升管理")
    show_flash()
    st_map = {"预审未通过": "red", "待提交": "yellow", "待民主测评": "blue", "待科主任推荐": "blue", "待上报": "blue",
              "已上报院人事处/医务处": "blue", "已通过（已回写）": "green", "未通过": "red", "已驳回": "red"}
    decls = promotion.list_declarations()
    # ---------------- 顶部流程顺序 + 概览 ----------------
    html('<div class="info-box" style="line-height:1.9;"><b>晋升办理顺序：</b>'
         '① 发起申报 → ② 系统预审（补齐条件 / 人工修正） → ③ 科室民主测评 → ④ 科主任推荐 → ⑤ 上报院人事处 / 医务处 → ⑥ 结果回写（回写后同步排班规则联动）<br/>'
         '<span class="small-note">双通道：职称晋升 / 院内能级晋升；逐条记录在下方「申报记录与系统预审」中按步骤办理，展开卡片查看明细。</span></div>')
    _cnt_total = len(decls)
    _cnt_pre = len([x for x in decls if (x.get("status") or "") in ("预审未通过", "待提交")])
    _cnt_mid = len([x for x in decls if (x.get("status") or "") in ("待民主测评", "待科主任推荐", "待上报", "已上报院人事处/医务处")])
    _cnt_done = len([x for x in decls if (x.get("status") or "") in ("已通过（已回写）", "未通过", "已驳回")])
    html('<div class="metric-grid">' + "".join([
        metric_card("申报总数", "%d 条" % _cnt_total, "全部晋升申报记录"),
        metric_card("预审 / 待提交", "%d 条" % _cnt_pre, "需补足条件或提交申报", tone="amber"),
        metric_card("流程办理中", "%d 条" % _cnt_mid, "民主测评 / 推荐 / 上报 / 待回写"),
        metric_card("已完成", "%d 条" % _cnt_done, "已回写 / 未通过 / 已驳回", tone="violet"),
    ]) + '</div>')

    # ---------------- 一、发起申报 ----------------
    st.subheader("一、发起申报（双通道）")
    all_p = db.get_persons()
    in_pool = [p for p in all_p if p.get("status") == "在岗"]
    names = [p["name"] for p in in_pool]
    cur_name = ss.get("auth_name") or ""
    if ss.get("promo_person") not in names:
        ss["promo_person"] = cur_name if cur_name in names else (names[0] if names else "")
    with st.container(key="promo_create_box"):
        c1, c2, c3 = st.columns([1.3, 1.3, 1.4])
        pp_name = c1.selectbox("申报人（在岗人员）", names, key="promo_person")
        if ss.get("promo_channel") not in promotion.CHANNELS:
            ss.pop("promo_channel", None)
        chan = c2.selectbox("申报通道", promotion.CHANNELS, key="promo_channel")
        person = next((p for p in in_pool if p["name"] == pp_name), None)
        targets = []
        if person is not None:
            if chan == "院内能级晋升":
                nxt = promotion.LEVEL_NEXT.get(person.get("nurse_level") or "")
                targets = [nxt] if nxt else []
            else:
                targets = promotion.title_targets_for(person)
        if targets:
            if ss.get("promo_target") not in targets:
                ss.pop("promo_target", None)
            target = c3.selectbox("申报目标", targets, key="promo_target")
        else:
            target = ""
            c3.caption("当前职称/能级无可申报目标")
            html('<div class="info-box">%s 在当前通道「%s」下无可申报目标。</div>' % (esc(pp_name), esc(chan)))
        pnote = st.text_input("申报说明（可选）", key="promo_note", placeholder="例如：拟申报副主任护师，基层服务补足后提交")
        if st.button("发起申报（系统预审）", type="primary", key="btn_promo_create", disabled=(person is None or not target)):
            res = promotion.create_declaration(person["id"], chan, target, pnote, op())
            if res.get("ok"):
                pre = res.get("precheck") or {}
                if pre.get("all_met"):
                    pr_txt = "全部满足，可提交"
                else:
                    pr_txt = "未满足项：" + "、".join([i["name"] for i in (pre.get("items") or []) if not i["met"]])
                set_flash("success", "已发起申报：%s · %s → %s；系统预审结果：%s" % (person["name"], chan, target, pr_txt))
                clear_widget_state("promo_note")
            else:
                set_flash("error", res.get("msg") or "发起申报失败")
            st.rerun()

    # ---------------- 二、申报记录与系统预审 ----------------
    st.divider()
    st.subheader("二、申报记录与系统预审")
    if not decls:
        html('<div class="info-box">暂无晋升申报记录。</div>')
    else:
        # 申报记录总览台账（先看全貌，再逐条办理）
        _sum_rows = []
        _pre_cache = {}
        for x in decls:
            _xid = x["id"]
            _is_lv = x.get("channel") == "院内能级晋升"
            _pre = x.get("precheck") or promotion.precheck_declaration(_xid) or {"items": [], "all_met": False, "progress": 0}
            _pre_cache[_xid] = _pre
            _fl = (x.get("from_level") if _is_lv else x.get("from_title")) or ""
            _tl = (x.get("to_level") if _is_lv else x.get("to_title")) or ""
            _items = _pre.get("items") or []
            _met_n = _pre.get("met_count") if _pre.get("met_count") is not None else len([i for i in _items if i["met"]])
            _sum_rows.append({
                "编号": "#%d" % _xid, "申报人": x.get("person_name") or "", "通道": x.get("channel") or "",
                "当前": "%s → %s" % (_fl, _tl), "当前状态": x.get("status") or "",
                "预审进度": "%d%%（%d/%d）" % (int(_pre.get("progress") or 0), int(_met_n), len(_items)),
                "申报说明": x.get("note") or "", "创建时间": x.get("created_at") or "",
            })
        st.dataframe(pd.DataFrame(_sum_rows), use_container_width=True, hide_index=True)
        export_button(pd.DataFrame(_sum_rows), "晋升申报记录总览.csv", "btn_promo_decl_export")
        st.caption("按编号顺序办理：展开对应记录 → 查看预审明细 → 按「当前环节办理」操作；审核人可在预审明细下方做人工修正。")

        for _idx, d in enumerate(decls):
            did = d["id"]
            is_level = d.get("channel") == "院内能级晋升"
            pre = _pre_cache.get(did) or d.get("precheck") or promotion.precheck_declaration(did) or {"items": [], "all_met": False, "progress": 0}
            items = pre.get("items") or []
            stt = d.get("status") or ""
            frm_lbl = (d.get("from_level") if is_level else d.get("from_title")) or ""
            to_lbl = (d.get("to_level") if is_level else d.get("to_title")) or ""
            pct = pre.get("progress") or 0
            met_n = pre.get("met_count") if pre.get("met_count") is not None else len([i for i in items if i["met"]])
            _is_open = (stt not in promotion.TERMINAL_STATUSES) and (_idx == 0 or (_idx > 0 and (decls[_idx - 1].get("status") or "") in promotion.TERMINAL_STATUSES))
            _exp_title = "#%d %s · %s · %s → %s ｜ %s ｜ 预审 %d%%（%d/%d）" % (
                did, d.get("person_name") or "", d.get("channel") or "", frm_lbl, to_lbl, stt, int(pct), int(met_n), len(items))
            with st.expander(_exp_title, expanded=_is_open):
                # 0) 申报记录抬头（姓名 · 通道 · 目标 · 当前状态）
                html('<div style="font-size:15px;font-weight:700;margin:2px 0 6px 0;">#%d %s · %s · %s → %s　%s '
                     '<span class="small-note">当前：%s（%s）</span></div>' % (
                         did, esc(d.get("person_name") or ""), esc(d.get("channel") or ""), esc(frm_lbl), esc(to_lbl),
                         badge(stt, st_map.get(stt, "blue")), esc(d.get("current_title") or ""), esc(d.get("current_level") or "")))
                # 1) 摘要与进度
                html('<div class="supp-card" style="border-left-color: var(--primary); margin-bottom:8px;"><div class="supp-title">当前环节：%s '
                     '<span class="small-note">当前：%s（%s）</span></div>'
                     '<div>预审进度：%d%%（%d/%d 项满足）</div><div class="progress-track"><div class="progress-fill%s" style="width:%d%%;"></div></div>%s</div>' % (
                         badge(stt, st_map.get(stt, "blue")), esc(d.get("current_title") or ""), esc(d.get("current_level") or ""),
                         int(pct), int(met_n), len(items), " ok" if pre.get("all_met") else "", int(pct),
                         ('<div>申报说明：%s</div>' % esc(d.get("note") or "")) if d.get("note") else ""))
                # 2) 预审明细（紧凑表格）
                html('<div style="margin:4px 0 8px 0;"><b>预审明细（%d 项）</b></div>' % len(items))
                _prows = []
                _p_export = []
                for it in items:
                    left = badge("✓ 满足", "green") if it.get("met") else badge("✗ 未满足", "red")
                    extras = ""
                    if it.get("overridden"):
                        extras += " " + badge("人工修正", "yellow") + "（%s）" % esc(it.get("override_note") or "")
                    if it.get("veto") and not it.get("met"):
                        extras += " " + badge("一票否决", "red")
                    sug = ('<div class="pr-sug">补救建议：%s</div>' % esc(it.get("suggestion") or "")) if (not it.get("met") and it.get("suggestion")) else "—"
                    _prows.append('<tr><td><b>%s</b></td><td>%s%s</td><td>%s<div class="small-note">%s</div></td><td>%s</td></tr>' % (
                        esc(it.get("name") or it.get("key") or ""), left, extras, esc(it.get("text") or ""), esc(it.get("detail") or ""), sug))
                    _p_export.append({"核对项": it.get("name") or it.get("key") or "", "结果": "满足" if it.get("met") else "未满足",
                                      "人工修正": "是" if it.get("overridden") else "否", "说明": it.get("text") or "",
                                      "依据": it.get("detail") or "", "补救建议": it.get("suggestion") or ""})
                html('<div style="overflow-x:auto;"><table class="simple"><tr><th style="width:16%%;">核对项</th><th style="width:15%%;">结果</th><th>说明 / 依据</th><th style="width:26%%;">补救建议</th></tr>%s</table></div>' % "".join(_prows))
                export_button(pd.DataFrame(_p_export), "晋升预审明细_%s_%s.csv" % (d.get("person_name") or did, did), "btn_promo_precheck_export_%d" % did)

                # 3) 人工修正（审核人）
                if is_approver() and stt not in promotion.TERMINAL_STATUSES:
                    ov_items = [it for it in items if not it.get("veto") and not it.get("hard")]
                    if ov_items:
                        html('<div style="margin:8px 0 4px 0;"><b>人工修正预审项</b> <span class="small-note">（仅可修正非刚性项，必填理由并留痕）</span></div>')
                        labels = ["%s｜%s" % (it["key"], it["name"]) for it in ov_items]
                        ok_key = "promo_ov_item_%d" % did
                        if ss.get(ok_key) not in labels:
                            ss.pop(ok_key, None)
                        mk = "promo_ov_met_%d" % did
                        if ss.get(mk) not in ("满足", "未满足"):
                            ss.pop(mk, None)
                        o1, o2, o3, o4 = st.columns([1.8, 0.9, 1.8, 1.1])
                        sel_ov = o1.selectbox("选择需人工修正的核对项", labels, key=ok_key)
                        sel_met = o2.selectbox("修正为", ["满足", "未满足"], key=mk)
                        ov_note = o3.text_input("人工修正说明（必填）", key="promo_ov_note_%d" % did)
                        o4.write(""); o4.write("")
                        if o4.button("保存人工修正并留痕", key="btn_promo_override_%d" % did, use_container_width=True):
                            item_key = sel_ov.split("｜")[0]
                            res = promotion.override_precheck(did, item_key, sel_met == "满足", ov_note, op())
                            if res.get("ok"):
                                set_flash("success", "已人工修正预审项并留痕；当前状态：%s" % res.get("status"))
                                clear_widget_state("promo_ov_note_%d" % did)
                            else:
                                set_flash("error", res.get("msg") or "人工修正失败")
                            st.rerun()
                        st.caption("当年学分不足与违规记录影响期为刚性条件，不可人工修正。")

                # 4) 当前环节办理
                html('<div style="margin:10px 0 2px 0;"><b>当前环节办理</b></div>')
                if stt in ("预审未通过", "待提交"):
                    if pre.get("all_met"):
                        if st.button("提交申报（进入科室民主测评）", type="primary", key="btn_promo_submit_%d" % did):
                            res = promotion.submit_declaration(did, op())
                            set_flash("success" if res.get("ok") else "error", "已提交申报，状态：待民主测评" if res.get("ok") else (res.get("msg") or "提交失败"))
                            st.rerun()
                    else:
                        unmet = [i["name"] for i in items if not i["met"]]
                        html('<div class="info-box">预审未通过：%s。请按补救建议补足后再提交申报。</div>' % esc("、".join(unmet)))
                elif stt == "待民主测评":
                    if is_approver():
                        evs = promotion.get_evaluators(did)
                        scores = {}
                        if evs:
                            ecols = st.columns(3)
                            for idx, ep in enumerate(evs):
                                nm = ep["name"] if isinstance(ep, dict) else str(ep)
                                scores[nm] = ecols[idx % 3].number_input(nm, min_value=0, max_value=100, value=90, step=1, key="promo_eval_%d_%d" % (did, idx))
                        if st.button("提交民主测评", type="primary", key="btn_promo_eval_%d" % did):
                            res = promotion.submit_evaluation(did, scores, op())
                            if res.get("ok") and res.get("passed"):
                                set_flash("success", "科室民主测评通过：平均分 %.2f（参评 %s/%s）；状态：待科主任推荐。" % (res.get("avg") or 0, res.get("votes"), res.get("total")))
                            elif res.get("ok"):
                                set_flash("error", "科室民主测评未通过：平均分 %.2f（需≥80，参评 %s/%s），可重新组织测评。" % (res.get("avg") or 0, res.get("votes"), res.get("total")))
                            else:
                                set_flash("error", res.get("msg") or "提交失败")
                            st.rerun()
                    else:
                        html('<div class="info-box">科室民主测评由科室统一组织（审核人录入）。</div>')
                elif stt == "待科主任推荐":
                    if op() == "科主任":
                        rec_op = st.text_area("科室推荐意见（必填）", key="promo_rec_opinion_%d" % did, height=70)
                        if st.button("签署科室推荐意见", type="primary", key="btn_promo_recommend_%d" % did):
                            res = promotion.sign_recommendation(did, rec_op, op())
                            if res.get("ok"):
                                set_flash("success", "已签署科室推荐意见，状态：待上报")
                                clear_widget_state("promo_rec_opinion_%d" % did)
                            else:
                                set_flash("error", res.get("msg") or "签署失败")
                            st.rerun()
                    else:
                        st.caption("待科主任（陈志远）签署科室推荐意见。")
                elif stt == "待上报":
                    if is_approver():
                        if st.button("上报院人事处/医务处", type="primary", key="btn_promo_report_%d" % did):
                            res = promotion.report_to_hr(did, op())
                            set_flash("success" if res.get("ok") else "error", "已上报院人事处/医务处（科室环节不含公示；院内统一公示由人事处组织）。" if res.get("ok") else (res.get("msg") or "上报失败"))
                            st.rerun()
                    else:
                        st.caption("待审核人上报院人事处/医务处。")
                elif stt == "已上报院人事处/医务处":
                    if is_approver():
                        rk = "promo_result_%d" % did
                        if ss.get(rk) not in ("通过", "不通过"):
                            ss.pop(rk, None)
                        f1, f2, f3 = st.columns([1.0, 2.2, 1.2])
                        rsel = f1.selectbox("院人事处/医务处结果", ["通过", "不通过"], key=rk)
                        rnote = f2.text_input("结果说明", key="promo_result_note_%d" % did)
                        f3.write(""); f3.write("")
                        if f3.button("录入结果并回写", type="primary", key="btn_promo_finalize_%d" % did, use_container_width=True):
                            res = promotion.finalize_promotion(did, rsel == "通过", rnote, op())
                            if res.get("ok"):
                                eff = res.get("effects") or []
                                if rsel == "通过":
                                    set_flash("success", "晋升结果已回写：%s %s → %s；排班规则联动生效：%s" % (
                                        d.get("person_name"), frm_lbl, to_lbl, "；".join(eff) or "无"))
                                else:
                                    set_flash("success", "晋升结果已回写：%s 未通过（维持 %s）" % (d.get("person_name"), frm_lbl))
                            else:
                                set_flash("error", res.get("msg") or "回写失败")
                            st.rerun()
                    else:
                        st.caption("待院人事处/医务处结果回写。")
                elif stt == "已通过（已回写）":
                    eff = promotion.scheduling_effects(db.get_person(d["person_id"]) or {})
                    html('<div class="ok-box">晋升通过并已回写：%s · %s → %s；排班规则联动生效：%s%s</div>' % (
                        esc(d.get("person_name") or ""), esc(frm_lbl), esc(to_lbl), esc("；".join(eff) or "无"),
                        ("；科室推荐意见：%s" % esc(d.get("recommendation") or "")) if d.get("recommendation") else ""))
                elif stt in ("未通过", "已驳回"):
                    html('<div class="err-box">%s：%s%s</div>' % (
                        esc(stt), esc(d.get("result_note") or d.get("note") or "—"),
                        ("（回写人：%s，%s）" % (esc(d.get("result_by") or ""), esc(d.get("result_at") or ""))) if d.get("result_by") else ""))
    st.divider()


def page_logs():
    st.title("操作留痕")
    show_flash()
    with db.db() as conn:
        modules = [r[0] for r in conn.execute("SELECT DISTINCT module FROM audit_logs ORDER BY module").fetchall() if r[0]]
        operators = [r[0] for r in conn.execute("SELECT DISTINCT operator FROM audit_logs ORDER BY operator").fetchall() if r[0]]
    f1, f2, f3, f4 = st.columns([1.1, 1.3, 1.0, 2.0])
    module = f1.selectbox("按模块筛选", ["全部"] + modules, key="log_module")
    operator = f2.selectbox("按操作人筛选", ["全部"] + operators, key="log_operator")
    forced = f3.selectbox("是否强制", ["全部", "仅强制", "非强制"], key="log_forced")
    kw = f4.text_input("关键字搜索（动作/对象/原值/新值/理由/详情）", key="log_kw")
    logs = db.get_logs(module, operator, forced, kw)
    st.caption("共 %d 条日志（最新在前）。" % len(logs))
    if logs:
        rows = []
        for l in logs:
            ov = l.get("old_value") or ""
            nv = l.get("new_value") or ""
            rows.append({
                "时间": l["ts"], "操作人": l["operator"], "模块": l["module"], "动作": l["action"],
                "操作账号ID": int(l.get("actor_person_id") or 0) or "",
                "操作账号": l.get("actor_account") or "",
                "操作人姓名": l.get("actor_name") or "",
                "操作人角色": l.get("actor_role") or "",
                "对象": l["target"], "原值 → 新值": ("%s → %s" % (ov, nv)) if (ov or nv) else "",
                "是否强制": "是" if l["forced"] else "否", "理由": l["reason"] or "", "详情/说明": l["detail"] or "",
            })
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
        export_button(pd.DataFrame(rows), "操作留痕台账.csv", "btn_logs_export")
        forced_logs = [l for l in logs if l["forced"]]
        if forced_logs:
            with st.expander("强制操作理由清晰视图（%d 条）" % len(forced_logs), expanded=(forced == "仅强制")):
                for l in forced_logs:
                    html('<div class="card card-warn"><b>%s</b>　%s　%s · %s　<span style="color:var(--muted);font-size:12px;">%s</span>'
                         '<div style="font-size:13.5px;margin-top:4px;">对象：%s　｜　原值 → 新值：%s → %s</div>'
                         '<div style="font-size:13.5px;color:var(--amber-strong);margin-top:3px;"><b>强制理由：</b>%s</div>'
                         '<div style="font-size:12.5px;color:var(--text-2);margin-top:2px;">详情：%s</div></div>' % (
                             badge("强制", "yellow"), esc(l["ts"]), esc(l["operator"]), esc(l["module"]), esc(l["action"]),
                             esc(l["target"]), esc(l.get("old_value") or "—"), esc(l.get("new_value") or "—"),
                             esc(l.get("reason") or ""), esc(l.get("detail") or "—")))
    else:
        html('<div class="info-box">没有符合筛选条件的日志记录。</div>')


# ===========================================================================
# 11. 审核中心（单级审核：请假 + 外出开会/支教/学习/其他 + 双周排班双签）
# ===========================================================================
def page_approval():
    _aph, _apr = st.columns([5, 1.25])
    _aph.title("审核中心")
    _apr.button("刷新待办", key="btn_ap_refresh", use_container_width=True)
    show_flash()
    st.caption("如在其他浏览器窗口刚提交/审核申请，点击「刷新待办」即可看到最新待办数据。")
    role = op()
    my_name = ss.get("auth_name") or ""
    st.caption("规则说明：单级审核与协调规则（审核分工、提前期、双人双签、替班缺口确认）详见右上角「ⓘ 使用说明」第七条。")
    st.subheader("A. 待我审核（%s · %s）" % (role, my_name))
    any_todo = False

    # 1) 请假申请（待审核 + 对应审核人）
    leaves = [lv for lv in leave.list_leaves()
              if lv["status"] == "待审核" and (lv.get("required_role") or ("护士长" if lv["category"] == "护士" else "科主任")) == role]
    for lv in leaves:
        any_todo = True
        adv_ok = int(lv.get("advance_ok", 1) or 0) == 1
        notice = int(lv.get("notice_days") or 0)
        adv_b = badge("提前期 %d 天·合规" % notice, "green") if adv_ok else badge("不足提前期 %d 天·需特批" % notice, "yellow")
        inv = lv["involved"]
        inv_text = "、".join("%s %s（%s，%s）" % (rules.fmt_md(x["work_date"]), rules.shift_label(x["shift"]), x["group_name"], x.get("scope") or "月度") for x in inv) or "无"
        html('<div class="card card-warn"><b>请假 #%d · %s</b> %s %s %s · %s 至 %s（%d 天）'
             '<div style="font-size:13.5px;color:var(--text-2);margin-top:4px;line-height:1.8;">类别：%s；单级审核人：%s；提前期：%s<br/>事由：%s<br/>涉及班次 %d 个（双周优先/月度兜底）：%s</div></div>' % (
                 lv["id"], esc(lv["person_name"]), badge(lv["leave_type"], "blue"), adv_b,
                 badge("待审核", "yellow"), rules.fmt_md(lv["start_date"]), rules.fmt_md(lv["end_date"]), lv["days"],
                 esc(lv["category"]), esc(role), "%d 天（%s）" % (notice, "满足 ≥7 天" if adv_ok else "不足 7 天，通过须特批说明"),
                 esc(lv["reason"]), len(inv), esc(inv_text)))
        c1, c2, c3 = st.columns([3.2, 1.15, 0.85])
        opinion = c1.text_input("审核意见（通过可留空；不足提前 7 天特批通过或驳回必填）", key="ap_lv_opinion_%d" % lv["id"])
        if c2.button("审核通过", type="primary", key="btn_ap_lv_ok_%d" % lv["id"], use_container_width=True):
            res = leave.review_leave(lv["id"], True, opinion, op())
            if res["ok"]:
                set_flash("success", "已审核通过 %s 的请假申请（%s），生成替班缺口 %d 个（待替班）。" % (lv["person_name"], role, res.get("gaps", 0)))
            else:
                set_flash("error", res["msg"])
            st.rerun()
        if c3.button("驳回", key="btn_ap_lv_no_%d" % lv["id"], use_container_width=True):
            res = leave.review_leave(lv["id"], False, opinion, op())
            if res["ok"]:
                set_flash("warning", "已驳回 %s 的请假申请（%s）并留痕。" % (lv["person_name"], role))
            else:
                set_flash("error", res["msg"])
            st.rerun()

    # 2) 一般申请（外出开会 / 支教 / 学习 / 其他）
    reqs = approval.pending_for_role(role)
    for rq in reqs:
        any_todo = True
        adv_ok = int(rq.get("advance_ok", 1) or 0) == 1
        notice = int(rq.get("notice_days") or 0)
        adv_b = badge("提前期 %d 天·合规" % notice, "green") if adv_ok else badge("不足提前期 %d 天·需特批" % notice, "yellow")
        html('<div class="card card-warn"><b>%s #%d · %s</b> %s %s · %s 至 %s（%d 天）'
             '<div style="font-size:13.5px;color:var(--text-2);margin-top:4px;line-height:1.8;">类别：%s；单级审核人：%s；提前期：%s<br/>事由：%s</div></div>' % (
                 esc(rq["req_type"]), rq["id"], esc(rq["person_name"]), adv_b, badge("待审核", "yellow"),
                 rules.fmt_md(rq["start_date"]), rules.fmt_md(rq["end_date"]), rq["days"],
                 esc(rq["category"]), esc(role), "%d 天（%s）" % (notice, "满足 ≥7 天" if adv_ok else "不足 7 天，通过须特批说明"),
                 esc(rq["reason"])))
        c1, c2, c3 = st.columns([3.2, 1.15, 0.85])
        opinion = c1.text_input("审核意见（通过可留空；不足提前 7 天特批通过或驳回必填）", key="ap_req_opinion_%d" % rq["id"])
        if c2.button("审核通过", type="primary", key="btn_ap_req_ok_%d" % rq["id"], use_container_width=True):
            res = approval.review_request(rq["id"], True, opinion, op())
            if res["ok"]:
                set_flash("success", "已审核通过 %s 的%s申请（%s），生成替班缺口 %d 个（待替班）。" % (rq["person_name"], rq["req_type"], role, res.get("gaps", 0)))
            else:
                set_flash("error", res["msg"])
            st.rerun()
        if c3.button("驳回", key="btn_ap_req_no_%d" % rq["id"], use_container_width=True):
            res = approval.review_request(rq["id"], False, opinion, op())
            if res["ok"]:
                set_flash("warning", "已驳回 %s 的%s申请（%s）并留痕。" % (rq["person_name"], rq["req_type"], role))
            else:
                set_flash("error", res["msg"])
            st.rerun()

    # 3) 双周排班双签（待审核且当前角色未签）
    for ov in biweek.list_period_overview():
        meta = ov.get("meta")
        if not meta or meta["status"] != "待审核":
            continue
        pk = ov["period_key"]
        _sub_doc = (meta.get("doc_submitted_by") or "").strip()
        _sub_nurse = (meta.get("nurse_submitted_by") or "").strip()
        _legacy = (not _sub_doc and not _sub_nurse)
        if role == "科主任":
            _side_ready = bool(_sub_doc or _legacy)
            need = int(meta.get("doc_approved") or 0) == 0 and _side_ready
        else:
            _side_ready = bool(_sub_nurse or _legacy)
            need = int(meta.get("nurse_approved") or 0) == 0 and _side_ready
        if not need:
            continue
        any_todo = True
        doc_s = ("已签（%s）" % esc(meta.get("doc_by") or "")) if int(meta.get("doc_approved") or 0) == 1 else "待签"
        nurse_s = ("已签（%s）" % esc(meta.get("nurse_by") or "")) if int(meta.get("nurse_approved") or 0) == 1 else "待签"
        w1_s = "已确认" if int(meta.get("wk1_surgery_confirmed") or 0) == 1 else "待确认"
        w2_s = "已确认" if int(meta.get("wk2_surgery_confirmed") or 0) == 1 else "待确认"
        _dc_ap = biweek.side_confirm_status(pk, "doc")
        _nc_ap = biweek.side_confirm_status(pk, "nurse")
        html('<div class="card card-warn"><b>双周排班双签 · %s ~ %s</b> %s'
             '<div style="font-size:13.5px;color:var(--text-2);margin-top:4px;line-height:1.8;">科主任（医生排班）：%s　｜　护士长（护理排班）：%s<br/>手术确认：第1周 %s ｜ 第2周 %s'
             '<br/>医生/医助提交：%s（个人确认 %d/%d）　｜　护理提交：%s（个人确认 %d/%d）</div></div>' % (
                 ov["start_date"], ov["end_date"], badge("待审核", "yellow"), doc_s, nurse_s, w1_s, w2_s,
                 esc(_sub_doc or "待提交"), _dc_ap["confirmed"], _dc_ap["total"],
                 esc(_sub_nurse or "待提交"), _nc_ap["confirmed"], _nc_ap["total"]))
        _ap_rows = biweek.get_period_rows(pk)
        _ap_persons = db.get_persons()
        _ap_gap_map = {}
        for _g in leave.list_gaps(status="待替班"):
            if (_g.get("scope") or "月度") == "双周" and _g.get("period_key") == pk:
                _ap_gap_map[(_g["person_id"], _g["gap_date"])] = _g
        _ap_vs = biweek.validate_period(pk, _ap_rows, _ap_persons, rules.get_config())
        with st.expander("查看生成的智能排班表（%s ~ %s）· 共 %d 条排班 · 当前校验 %d 处规则违规" % (
                ov["start_date"], ov["end_date"], len(_ap_rows), len(_ap_vs)), expanded=True):
            html(bw_table_html(pk, _ap_persons, _ap_rows, _ap_gap_map))
            if _ap_vs:
                html('<div class="small-note">规则违规：%s</div>' % esc("；".join(v["message"] for v in _ap_vs[:5])))
        label = "确认医生排班" if role == "科主任" else "确认护理排班"
        c1, c2, c3 = st.columns([3.2, 1.3, 0.85])
        opinion = c1.text_input("审核意见（通过可留空；驳回必填）", key="ap_bw_opinion_%s" % pk)
        if c2.button(label, type="primary", key="btn_ap_bw_ok_%s" % pk, use_container_width=True):
            res = biweek.sign_period(pk, role, True, opinion, op())
            if res["ok"]:
                ss["bw_period_sel"] = "%s ~ %s（%s）" % (ov["start_date"], ov["end_date"], _bw_status_label(biweek.get_period(pk)))
                if res.get("published"):
                    set_flash("success", "双签完成：已生成正式双周排班表（%s ~ %s）。" % (ov["start_date"], ov["end_date"]))
                else:
                    set_flash("success", "%s已确认%s排班，等待另一方签署后生成正式排班表。" % (role, "医生" if role == "科主任" else "护理"))
            else:
                set_flash("error", res["msg"])
            st.rerun()
        if c3.button("驳回", key="btn_ap_bw_no_%s" % pk, use_container_width=True):
            res = biweek.sign_period(pk, role, False, opinion, op())
            if res["ok"]:
                ss["bw_period_sel"] = "%s ~ %s（%s）" % (ov["start_date"], ov["end_date"], _bw_status_label(biweek.get_period(pk)))
                set_flash("warning", "已驳回双周排班（%s ~ %s）并留痕。" % (ov["start_date"], ov["end_date"]))
            else:
                set_flash("error", res["msg"])
            st.rerun()

    # 3b) 改班申请审核（科主任负责医生/医助；护士长负责护理）
    _ap_reqs = biweek.list_change_requests(status="待审核", approver_role=role)
    for _ar in _ap_reqs:
        any_todo = True
        html('<div class="card card-warn"><b>改班申请 #%d · %s</b>　%s　%s → <b>%s</b>'
             '<div style="font-size:13.5px;color:var(--text-2);margin-top:4px;line-height:1.8;">类别：%s；审核人：%s<br/>申请理由：%s</div></div>' % (
                 _ar["id"], esc(_ar["person_name"]), rules.fmt_md(_ar["work_date"]),
                 esc(_ar["current_shift"]), esc(_ar["requested_shift"]), esc(_ar["category"]), esc(role), esc(_ar["reason"])))
        _ac1, _ac2, _ac3 = st.columns([3.2, 1.15, 0.85])
        _aop = _ac1.text_input("审核意见（驳回必填；批准违规改班时作为强制理由）", key="ap_bwchg_opinion_%d" % _ar["id"])
        if _ac2.button("通过改班", type="primary", key="btn_ap_bwchg_ok_%d" % _ar["id"], use_container_width=True):
            _ares = biweek.review_change_request(_ar["id"], True, _aop, role)
            if _ares.get("ok"):
                set_flash("success", "已通过 %s 的改班申请：%s → %s%s。" % (
                    _ar["person_name"], _ar["current_shift"], _ar["requested_shift"],
                    "（强制，理由已留痕）" if _ares.get("forced") else "（已留痕）"))
            else:
                set_flash("error", _ares.get("msg") or "审核失败")
            st.rerun()
        if _ac3.button("驳回改班", key="btn_ap_bwchg_no_%d" % _ar["id"], use_container_width=True):
            _ares = biweek.review_change_request(_ar["id"], False, _aop, role)
            if _ares.get("ok"):
                set_flash("warning", "已驳回 %s 的改班申请并留痕。" % _ar["person_name"])
            else:
                set_flash("error", _ares.get("msg") or "审核失败")
            st.rerun()

    # 4) 待处理双周替班缺口（v0.61：每个缺口携带 period_key + 缺口 ID 直达智能排班并定位）
    bw_gaps = [g for g in leave.list_gaps(status="待替班") if (g.get("scope") or "月度") == "双周"]
    if bw_gaps:
        any_todo = True
        def _gap_period_key(g):
            pk = g.get("period_key") or g.get("month") or ""
            return pk if biweek.is_valid_period_key(pk) else pk
        brief = "<br/>".join("· 缺口 #%d：%s · %s %s（%s，双周周期 %s）" % (
            g["id"], esc(g["person_name"]), rules.fmt_md(g["gap_date"]), esc(rules.shift_label(g["shift"])), esc(g["group_name"]),
            esc(ssm.period_range(_gap_period_key(g)))) for g in bw_gaps[:8])
        html('<div class="card card-warn"><b>待处理双周替班缺口（%d 个）</b><div style="font-size:13.5px;color:var(--text-2);margin-top:4px;line-height:1.8;">%s</div></div>' % (
            len(bw_gaps), brief))
        for _g in bw_gaps[:20]:
            _gpk = _gap_period_key(_g)
            _gc1, _gc2 = st.columns([4.5, 1.5])
            with _gc1:
                html('<div class="small-note">缺口 #%d：%s · %s %s（%s，双周周期 %s）</div>' % (
                    _g["id"], esc(_g["person_name"]), rules.fmt_md(_g["gap_date"]),
                    esc(rules.shift_label(_g["shift"])), esc(_g["group_name"]), esc(ssm.period_range(_gpk))))
            with _gc2:
                if st.button("前往智能排班处理 #%d" % _g["id"], key="btn_ap_goto_bw_%d" % _g["id"], use_container_width=True):
                    ss["ss_gap_focus"] = _g["id"]
                    ss["ss_gap_focus_period"] = _gpk
                    set_widget_state("ss_month_sel", _gpk)
                    goto("智能排班")
        _fg0 = bw_gaps[0]; _fgpk0 = _gap_period_key(_fg0)
        if st.button("前往智能排班·双周排班处理", key="btn_ap_goto_bw", type="primary"):
            ss["ss_gap_focus"] = _fg0["id"]
            ss["ss_gap_focus_period"] = _fgpk0
            set_widget_state("ss_month_sel", _fgpk0)
            goto("智能排班")

    if not any_todo:
        html('<div class="ok-box">当前暂无待审核事项。</div>')

    st.divider()
    st.subheader("B. 发起申请（外出开会 / 支教 / 学习 / 其他；请假请在「请休假」页发起，审批同样汇总到本页）")
    persons = db.get_persons()
    in_pool = [p for p in persons if p["status"] == "在岗"]
    in_pool_names = [p["name"] for p in in_pool]
    if ss.get("ap_person") not in in_pool_names:
        ss["ap_person"] = "李婷" if "李婷" in in_pool_names else (in_pool_names[0] if in_pool_names else "")
    if ss.get("ap_type") not in approval.REQUEST_TYPES:
        ss["ap_type"] = approval.REQUEST_TYPES[0]
    default_start = date.today() + timedelta(days=8)
    if "ap_start" not in ss or not isinstance(ss.get("ap_start"), date):
        ss["ap_start"] = default_start
    if "ap_end" not in ss or not isinstance(ss.get("ap_end"), date):
        ss["ap_end"] = default_start
    f1, f2, f3, f4 = st.columns([1.2, 1.1, 1, 1])
    ap_person = f1.selectbox("申请人", in_pool_names, key="ap_person")
    ap_type = f2.selectbox("申请类型", approval.REQUEST_TYPES, key="ap_type")
    ap_start = f3.date_input("开始日期", key="ap_start")
    ap_end = f4.date_input("结束日期", key="ap_end")
    ap_reason = st.text_input("申请事由（必填）", key="ap_reason", placeholder="例如：参加省级普外科学术年会 / 赴基层医院支教")
    _ap_actor = db.get_current_actor() or {}
    _ap_can_proxy = bool(_ap_actor.get("is_approver")) and (_ap_actor.get("role") in ("科主任", "护士长"))
    _ap_proxy_reason = ""
    if _ap_can_proxy and ap_person != (_ap_actor.get("name") or ""):
        _ap_proxy_reason = st.text_input("代办理由（为他人代办必填，将留痕）", key="ap_proxy_reason",
                                         placeholder="例如：本人无法操作，由科主任 / 护士长代办申请")
    ap_p = next((x for x in in_pool if x["name"] == ap_person), None)
    if ap_p is not None:
        nd = (ap_start - date.today()).days
        adv_b = badge("提前期 %d 天·满足 ≥7 天" % nd, "green") if nd >= 7 else badge("提前期 %d 天·不足 7 天（审核通过须特批说明）" % nd, "yellow")
        req_role = approval.required_reviewer(ap_p["category"])
        if ap_end < ap_start:
            html('<div class="err-box">结束日期不能早于开始日期。</div>')
        else:
            html('<div class="%s">提前期：%s；单级审核人：<b>%s</b>（%s → %s）；天数：%d 天。审批通过后，申请期间已排班次冲突将自动生成替班缺口（双周优先，其次月度）。</div>' % (
                "info-box" if nd >= 7 else "warn-box", adv_b, req_role, ap_p["category"], req_role,
                (ap_end - ap_start).days + 1))
    if st.button("提交申请", type="primary", key="btn_ap_submit"):
        res = approval.submit_request(ap_p["id"] if ap_p else 0, ap_type, ap_start, ap_end, ap_reason, op(), proxy_reason=_ap_proxy_reason)
        if res["ok"]:
            set_flash("success", "已提交申请（%s），待 %s 审核；提前期 %d 天%s。" % (
                ap_type, res["required_role"], res["notice_days"], "" if res["advance_ok"] else "（不足 7 天，通过须特批说明）"))
            clear_widget_state("ap_reason")
        else:
            set_flash("error", res["msg"])
        st.rerun()

    st.divider()
    st.subheader("C. 申请记录（请假 + 一般申请）")
    recs = []
    for lv in leave.list_leaves():
        recs.append({
            "编号": "假#%d" % lv["id"], "申请类型": "请假·" + lv["leave_type"], "申请人": lv["person_name"], "类别": lv["category"],
            "开始日期": lv["start_date"], "结束日期": lv["end_date"], "天数": "%d" % int(lv["days"]),
            "提前期(天)": "%d" % int(lv.get("notice_days") or 0),
            "提前期状态": "合规" if int(lv.get("advance_ok", 1) or 0) else "不足需特批",
            "状态": lv["status"],
            "审核人": lv.get("reviewer") or ("（历史两级审批）" if lv["status"] in ("已批准", "已驳回") else (lv.get("required_role") or "")),
            "审核意见": lv.get("review_opinion") or "",
            "申请时间": lv.get("created_at") or "",
        })
    for rq in approval.list_requests():
        recs.append({
            "编号": "申#%d" % rq["id"], "申请类型": rq["req_type"], "申请人": rq["person_name"], "类别": rq["category"],
            "开始日期": rq["start_date"], "结束日期": rq["end_date"], "天数": "%d" % int(rq["days"]),
            "提前期(天)": "%d" % int(rq.get("notice_days") or 0),
            "提前期状态": "合规" if int(rq.get("advance_ok", 1) or 0) else "不足需特批",
            "状态": rq["status"], "审核人": rq.get("reviewer") or (rq.get("required_role") or ""),
            "审核意见": rq.get("review_opinion") or "",
            "申请时间": rq.get("created_at") or "",
        })
    recs.sort(key=lambda x: x["申请时间"], reverse=True)
    if recs:
        st.dataframe(pd.DataFrame(recs), use_container_width=True, hide_index=True)
        export_button(pd.DataFrame(recs), "申请记录台账.csv", "btn_ap_records_export")
    else:
        st.caption("暂无申请记录。")


# ===========================================================================
# 全局右上角工具栏、重置确认与「使用说明」弹窗（v0.21）
# ===========================================================================
def render_top_toolbar():
    """登录后所有页面主内容区最顶部工具栏：ⓘ 使用说明 / ↻ 重置演示数据 / 退出登录（全局只渲染一次）。"""
    with st.container(key="top_toolbar"):
        tc1, tc2, tc3, tc4 = st.columns([8.0, 1.55, 0.72, 1.35], vertical_alignment="center")
        if tc2.button("ⓘ 使用说明", key="btn_help_top", use_container_width=True):
            ss["show_help"] = True
            st.rerun()
        if tc3.button("↻", key="btn_reset_open", help="重置演示数据", use_container_width=True):
            ss["confirm_reset"] = True
        if tc4.button("退出登录", key="btn_logout", use_container_width=True):
            ss["logged_in"] = False
            ss["auth_person_id"] = 0
            ss["auth_is_approver"] = 0
            for _k in ("auth_name", "auth_account", "auth_title", "auth_label", "auth_category", "auth_board", "auth_role"):
                ss[_k] = ""
            ss["login_board"] = BOARD_PLACEHOLDER
            ss["login_person"] = PERSON_PLACEHOLDER
            ss["login_account"] = ""
            ss["confirm_reset"] = False
            ss["show_help"] = False
            set_widget_state("nav_radio", "科室看板")
            clear_widget_state("login_password")
            st.rerun()


def render_reset_confirm():
    """重置演示数据二次确认（主内容区工具栏下方，不再放在侧栏）。"""
    st.warning("将清空全部业务数据并恢复初始 20 人预置状态（本月排班、考勤异常、支援任务、学分与晋升待办等），不可撤销。")
    r1, r2, r3 = st.columns([1.2, 1.0, 6.8])
    if r1.button("确认重置", type="primary", key="btn_reset_confirm", use_container_width=True):
        db.reset_demo_data()
        ss.clear()
        st.rerun()
    if r2.button("取消", key="btn_reset_cancel", use_container_width=True):
        ss["confirm_reset"] = False
        st.rerun()


def _on_help_dismiss():
    ss["show_help"] = False


@st.dialog("使用说明", width="large", on_dismiss=_on_help_dismiss)
def show_help_dialog():
    html('<div class="help-lead">要点速览：智能排班「两周一排」（14 天/周期），样式与科室看板统一；排班、请假替班、考勤、绩效、看板全链条联动。</div>')
    html('<div class="help-card"><div class="help-h">一、排班周期与流程</div><ul class="help-list">'
         '<li><b>两周一排</b>：每个排班周期为 <b>14 天（周一至周日，两整周）</b>，智能排班按周期选择、生成、调整和发布，不是一个月一排。</li>'
         '<li><b>5 步流程</b>：① 可用性确认（读取已批准休假、公务外出、支援中；如李婷年假 2/10–12、陈静育儿假 2/1–10 自动不可排）→ ② 固定班套入（半天门诊、按医疗组手术日、教学活动）→ ③ 轮班生成（内置规则引擎）→ ④ 人工调整（实时校验，违规需填理由强制并留痕）→ ⑤ 发布与确认（推送全员确认、一键提醒）。</li>'
         '<li><b>发布后闭环</b>：请假批准 / 临时公务外出自动检测已排班次并生成待替班缺口 → 推荐或指定替班人 → 预演校验确认后自动更新排班；支持双人调班互换；支援派出自动退出排班池。</li>'
         '</ul></div>')
    html('<div class="help-card"><div class="help-h">二、班种与排班规则</div><ul class="help-list">'
         '<li><b>医生</b>：医生组每天均有一线、二线、急诊班；总住院固定段（周一至五「一线」+ 周日至四「夜班」、周六休）；其余医生轮值一线/夜班/急诊（周六、周日及总住院不可用日期自动补一名轮值一线）；<b>二线</b>由副主任医师及以上按周连续值班（每周 1 人、24 小时听班，独立行显示姓名）；二线班一般为听班，不妨碍本人门诊和手术班（本人门诊/手术固定班照常显示）；旧版月度/双周排班同样每天安排一线、急诊班，并展示高年资二线班独立行（按周轮值同一人）；<b>手术跟台</b>仅医师马晓东（有手术日「跟班」，出门诊日保留门诊不排跟台）；病房护士不排手术班（配台属手术室护理单元）。</li>'
         '<li><b>护士 5 个班种</b>：早班（A 08:00–16:00）、小夜（P 16:00–24:00）、大夜（N 24:00–次日 08:00）、<b>治疗班</b>（白班性质：上午集中完成输液、换药、拔管等治疗性操作，<b>不顶 APN 班</b>；在个人行排，每日 1–2 人可调）、<b>备班</b>（听班，仅护士、不叫二线班：在家待命，科室突发人力不足时呼叫返岗；独立灰绿行「备班」每格显示姓名，不占个人行，每日 1–3 人可调、默认 1 人）。</li>'
         '<li><b>硬规则</b>：治疗班不与早班/小夜/大夜同日；备班人员当日不得同时排 APN 三班；每护理组每日 A/P/N/T 合计至少 1 名 N2 及以上在岗；徐丽丽（N0）大夜须同组 N2+ 同班带教（未修正时标红且不可发布）；大小夜班后强制休 24 小时；连续大夜上限 2 个；周工时上限 50 小时。</li>'
         '<li><b>预设演示违规（3 处）</b>：杨柳 17–19 日连续大夜 3 个；徐丽丽（N0）9 日单独大夜；郑凯文手术日与固定门诊冲突。可在第 4 步修正或填写理由强制保留。</li>'
         '<li><b>规则配置</b>：连续夜班上限、周工时上限、二线轮值间隔、总住院天数/休息日、夜班后强制休、孙晓萌听班、N2+ 覆盖、N0 带教、门诊/手术/教学互斥、每日治疗班人数、每日备班人数均可视化调整；保存后回到第 3 步重新生成生效。</li>'
         '<li><b>配色（看板同款深色样式）</b>：门诊紫、手术暖橙、一线青绿、夜班橙、急诊玫红、跟班浅棕、二线琥珀；护士早班紫、小夜琥珀、大夜橙、治疗青绿、休息暗色；备班灰绿独立行；违规红框/强制橙框，hover 显示格子详情。</li>'
         '</ul></div>')
    html('<div class="help-card"><div class="help-h">三、账号、权限与审核</div><ul class="help-list">'
         '<li><b>20 个账号分 3 个板块</b>（统一演示密码 demo123）：科室管理 2 人（陈志远·科主任、吴雅芳·护士长，具备审核/规则配置/发布权限）；医生组 7 人（含转岗医师马晓东）；护理组 11 人（含高翔、林小满）。普通使用方可查看排班、确认本人排班、提交请假/外出/绩效申诉，不显示管理操作。</li>'
         '<li><b>单级审核</b>：医生/手术跟台 → 科主任；护士 → 护士长。请假/外出须提前 ≥7 天告知，不足 7 天标橙，批准须填写特批说明。</li>'
         '<li><b>排班设置与规则配置</b>：由审核人（科主任 / 护士长）维护并留痕；导出、操作留痕、审核中心同步联动。</li>'
         '</ul></div>')
    html('<div class="help-card"><div class="help-h">四、考勤、绩效与看板联动</div><ul class="help-list">'
         '<li><b>考勤基准</b>：排班发布后同步为考勤比对基准（早班 08:00–16:00、小夜 16:00–24:00、大夜 24:00–08:00、治疗班 08:00–16:00）；迟到/早退超阈值扣 2 分、漏打卡扣 3 分，人工核销/补卡通过取消扣分；已批准休假/支援中无需打卡。备班呼叫返岗写入考勤日表与返岗打卡，并生成「备班返岗」异常项供人工核销。</li>'
         '<li><b>绩效口径</b>：医生按手术台次、门诊量、管床数、病历数、带教、普通会诊等；护士按护理工时（含大夜与治疗班，非休班次×8h）、夜班数、质控分；医助按跟台/跟诊；考核加减分与考勤扣分联动。审核人可人工调整指标/系数（必填理由留痕），其他人员仅可对本人绩效申诉。</li>'
         '<li><b>科室看板</b>：总人数/今日出勤/待替班缺口/本月手术台次卡片可点击展开明细；已审核总排班按时间段查看（取已发布双周周期排班）；夜班热力图取最新审核排班；<b>大夜轮转公平性统计</b>展示每名护士本周大夜数，超 2 个标红。</li>'
         '</ul></div>')
    html('<div class="help-card"><div class="help-h">五、其他要点</div><ul class="help-list">'
         '<li><b>排班前登记</b>：可在「排班前人员情况」登记不可排事项，生成时自动规避并重排；DeepSeek 智能分析仅提供建议，不直接修改排班或登记。</li>'
         '<li><b>全链条留痕</b>：人工调整、强制排班、替班确认、调班、发布、请假审核、支援派出等均写入「操作留痕」，可按模块/操作人/关键字查询。</li>'
         '<li><b>人员档案/培训/晋升/支援</b>：相关口径与流程在各功能板块页面查看；支援期间退出排班池并保留基本绩效 1.000 与支援补贴；职称/能级晋升通过后自动更新排班资格（如副主任医师及以上可值二线）。</li>'
         '</ul></div>')
    _hc1, hc2 = st.columns([4.6, 1.2])
    if hc2.button("关闭", key="btn_help_close", type="primary", use_container_width=True):
        ss["show_help"] = False
        st.rerun()


# ===========================================================================
# 主路由
# ===========================================================================
page = render_sidebar()
render_top_toolbar()
if ss.get("confirm_reset"):
    render_reset_confirm()
if ss.get("show_help"):
    show_help_dialog()
if page == "审核中心" and not is_approver():
    page = "科室看板"
if page == "科室看板":
    page_dashboard()
elif page == "审核中心":
    page_approval()
elif page == "人员档案":
    page_persons()
elif page == "排班前人员情况":
    page_preplan()
elif page == "智能排班":
    page_schedule()
elif page == "请休假":
    page_leave()
elif page == "考勤":
    page_attendance()
elif page == "绩效分配":
    page_performance()
elif page == "培训带教":
    page_training()
elif page == "派遣支援":
    page_support()
elif page == "晋升管理":
    page_promotion()
elif page == "操作留痕":
    page_logs()

