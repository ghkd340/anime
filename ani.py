import base64
import concurrent.futures
from datetime import datetime, timedelta
import hashlib
import hmac
import csv
import html
import io
import re
import json
import math
import random
import threading
import time
import urllib.parse

import extra_streamlit_components as stx
import firebase_admin
from firebase_admin import credentials, firestore
from google.auth.transport.requests import Request as GoogleRequest
from google.oauth2 import id_token
from google_auth_oauthlib.flow import Flow
import requests
from requests.adapters import HTTPAdapter
import streamlit as st

# 1. 사이트 기본 설정
st.set_page_config(page_title="애니 아카이브", page_icon="🎬", layout="wide")

# --- 쿠키 매니저 설정 및 데이터 로드 (최상단 통합) ---
cookie_manager = stx.CookieManager(key="anime_cookie_manager")
all_cookies = cookie_manager.get_all()

# --- 기본 이미지 (외부 placeholder 장애 대비 인라인 SVG) ---
NO_IMG_PORTRAIT = (
    "data:image/svg+xml;utf8,"
    "<svg xmlns='http://www.w3.org/2000/svg' width='150' height='220' viewBox='0 0 150 220'>"
    "<rect width='100%25' height='100%25' fill='%232a2f3a'/>"
    "<text x='50%25' y='50%25' fill='%238c96a8' font-family='sans-serif' font-size='13' "
    "text-anchor='middle' dominant-baseline='middle'>No Image</text></svg>"
)
NO_IMG_SMALL = (
    "data:image/svg+xml;utf8,"
    "<svg xmlns='http://www.w3.org/2000/svg' width='60' height='80' viewBox='0 0 60 80'>"
    "<rect width='100%25' height='100%25' fill='%232a2f3a'/>"
    "<text x='50%25' y='50%25' fill='%238c96a8' font-family='sans-serif' font-size='9' "
    "text-anchor='middle' dominant-baseline='middle'>No Img</text></svg>"
)

# --- UI 레이아웃 및 디자인 고정 CSS ---
st.markdown(
    """
<style>
    .main .block-container { padding-top: 2rem; }
    .anime-poster-wrap {
        position: relative;
        width: 100%;
        height: 500px;
        border-radius: 12px;
        overflow: hidden;
        box-shadow: 0 4px 12px rgba(0,0,0,0.1);
        background-color: #1e232d;
        margin-bottom: 12px;
    }
    .anime-poster-img {
        width: 100% !important;
        height: 100% !important;
        object-fit: cover !important;
        display: block;
        border-radius: 0 !important;
    }
    [data-testid="stSelectbox"] input,
    [data-testid="stMultiSelect"] input {
        caret-color: transparent !important;
        cursor: pointer !important;
    }
    [class*="st-key-anime_grid_row_"] {
        margin-bottom: 24px !important;
    }
    .badge-slot {
        height: 1.6rem;
        margin-bottom: 6px;
        display: flex;
        align-items: center;
    }
    @media (max-width: 640px) {
        [class*="st-key-anime_grid_row_"] > [data-testid="stVerticalBlock"] > [data-testid="stHorizontalBlock"],
        [class*="st-key-anime_grid_row_"] [data-testid="stHorizontalBlock"] {
            display: grid !important;
            grid-template-columns: repeat(1, minmax(0, 1fr)) !important;
            column-gap: 10px !important;
            row-gap: 24px !important;
        }
        [class*="st-key-anime_grid_row_"] [data-testid="stColumn"] {
            width: 100% !important;
            min-width: 0 !important;
            flex: none !important;
        }
        /* 보관 배지 + -/+ 버튼 줄은 기존 가로 flex 배치 유지 */
        [class*="st-key-anime_grid_row_"] [class*="st-key-wish_row_"] [data-testid="stHorizontalBlock"] {
            display: flex !important;
            gap: 2px !important;
        }
        [class*="st-key-anime_grid_row_"] [class*="st-key-wish_row_"] [data-testid="stColumn"] {
            width: auto !important;
            flex: 1 1 0% !important;
        }
        [class*="st-key-anime_grid_row_"] [class*="st-key-wish_row_"] [data-testid="stColumn"]:first-child {
            flex: 3.4 1 0% !important;
        }
        /* 모바일에서도 2열로 유지할 버튼 그룹 (모달 하단 2버튼, 동기화/로그아웃, 이전/다음) */
        [class*="st-key-mobile_2col_"] > [data-testid="stVerticalBlock"] > [data-testid="stHorizontalBlock"],
        [class*="st-key-mobile_2col_"] [data-testid="stHorizontalBlock"] {
            display: grid !important;
            grid-template-columns: repeat(2, minmax(0, 1fr)) !important;
            gap: 8px !important;
        }
        [class*="st-key-mobile_2col_"] [data-testid="stColumn"] {
            width: 100% !important;
            min-width: 0 !important;
            flex: none !important;
        }
    }
    [class*="st-key-wish_row_"],
    [class*="st-key-badge_row_"] {
        max-width: 320px !important;
        width: 100% !important;
        margin: 0 auto !important;
        padding: 0 !important;
        height: 1.75rem !important;
        min-height: 1.75rem !important;
        max-height: 1.75rem !important;
        overflow: hidden !important;
        display: flex !important;
        align-items: center !important;
        box-sizing: border-box !important;
    }
    [class*="st-key-badge_row_"] .badge-slot {
        height: 1.75rem !important;
        min-height: 1.75rem !important;
        max-height: 1.75rem !important;
        margin: 0 !important;
        padding: 0 !important;
        display: flex !important;
        align-items: center !important;
    }
    [class*="st-key-badge_row_"] [data-testid="stVerticalBlock"],
    [class*="st-key-badge_row_"] [data-testid="stElementContainer"],
    [class*="st-key-badge_row_"] .element-container,
    [class*="st-key-badge_row_"] [data-testid="stMarkdownContainer"] {
        margin: 0 !important;
        padding: 0 !important;
        gap: 0 !important;
        line-height: 1.5rem !important;
    }
    [class*="st-key-wish_row_"] [data-testid="stHorizontalBlock"] {
        gap: 4px !important;
        align-items: center !important;
        flex-wrap: nowrap !important;
        width: 100% !important;
        margin: 0 !important;
    }
    [class*="st-key-wish_row_"] [data-testid="stColumn"] {
        min-width: 0 !important;
        padding: 0 !important;
        display: flex !important;
        align-items: center !important;
    }
    [class*="st-key-wish_row_"] [data-testid="stVerticalBlock"],
    [class*="st-key-wish_row_"] [data-testid="stElementContainer"],
    [class*="st-key-wish_row_"] .element-container,
    [class*="st-key-wish_row_"] [data-testid="stMarkdownContainer"] {
        margin: 0 !important;
        padding: 0 !important;
        gap: 0 !important;
        width: 100% !important;
        line-height: 1.5rem !important;
    }
    [class*="st-key-wish_row_"] .wish-badge {
        margin-bottom: 0 !important;
        white-space: nowrap !important;
        max-width: 100% !important;
        overflow: hidden !important;
        text-overflow: ellipsis !important;
        vertical-align: middle !important;
    }
    [class*="st-key-wish_row_"] [data-testid="stButton"] button {
        height: 1.5rem !important;
        min-height: 1.5rem !important;
        max-height: 1.5rem !important;
        padding: 0 2px !important;
        font-size: 0.9rem !important;
        font-weight: 700 !important;
        line-height: 1 !important;
        border-radius: 4px !important;
        display: flex !important;
        align-items: center !important;
        justify-content: center !important;
    }
    .anime-title-box {
        margin-top: 15px !important; height: 3.5rem !important;
        line-height: 1.75rem !important; font-size: 1.1rem;
        font-weight: 700; overflow: hidden; display: -webkit-box;
        -webkit-line-clamp: 2; -webkit-box-orient: vertical;
        color: var(--text-color);
    }
    .anime-info-box {
        font-size: 0.85rem; color: var(--secondary-text-color); margin-top: 4px;
        height: 1.2rem; line-height: 1.2rem;
    }
    .score-box {
        margin-top: 5px !important; margin-bottom: 12px !important;
        font-size: 0.95rem; color: #f39c12; font-weight: 700;
        display: flex; align-items: center; gap: 4px;
        height: 1.5rem;
    }
    .user-comment-box {
        background-color: rgba(128, 128, 128, 0.1); border-left: 3px solid #4CAF50;
        padding: 8px; border-radius: 4px; margin-bottom: 10px;
        font-size: 0.85rem; color: var(--text-color);
        height: 65px; overflow-y: auto;
        box-sizing: border-box;
        white-space: pre-line;
    }
    .empty-comment-box {
        height: 65px; margin-bottom: 10px;
        box-sizing: border-box;
    }
    .anime-card-container {
        max-width: 320px;
        margin: 0 auto;
    }
    .watched-badge {
        background-color: #4CAF50;
        color: white;
        padding: 0 8px;
        border-radius: 4px;
        font-size: 0.85rem;
        font-weight: 600;
        display: inline-block;
        height: 1.5rem;
        line-height: 1.5rem;
        margin-bottom: 4px;
        box-sizing: border-box;
    }
    .wish-badge {
        background-color: #f39c12;
        color: white;
        padding: 0 8px;
        border-radius: 4px;
        font-size: 0.85rem;
        font-weight: 600;
        display: inline-block;
        height: 1.5rem;
        line-height: 1.5rem;
        margin-bottom: 4px;
        box-sizing: border-box;
    }
    .dropped-badge {
        background-color: #ff4b4b;
        color: white;
        padding: 0 8px;
        border-radius: 4px;
        font-size: 0.85rem;
        font-weight: 600;
        display: inline-block;
        height: 1.5rem;
        line-height: 1.5rem;
        margin-bottom: 4px;
        box-sizing: border-box;
    }
    .google-login-btn {
        display: inline-flex;
        align-items: center;
        justify-content: center;
        background-color: white;
        color: rgb(49, 51, 63) !important;
        padding: 0.25rem 0.75rem;
        border-radius: 0.5rem;
        text-decoration: none;
        border: 1px solid rgba(49, 51, 63, 0.2);
        width: 100%;
        height: 38.4px;
        font-size: 1rem;
        transition: border-color 0.2s, color 0.2s;
        margin-top: 10px;
    }
    .google-login-btn:hover {
        border-color: rgb(255, 75, 75);
        color: rgb(255, 75, 75) !important;
    }

    [data-testid="stSidebar"] [data-testid="stMultiSelect"] span[data-baseweb="tag"] {
        background-color: #2e67ff !important;
    }

    [data-testid="stSidebar"] div:has(>[data-testid="stMultiSelect"]) + div:has(>[data-testid="stMultiSelect"]) span[data-baseweb="tag"] {
        background-color: #ff4b4b !important;
    }

    span[data-baseweb="tag"] span, span[data-baseweb="tag"] div {
        color: white !important;
    }
    span[data-baseweb="tag"] div:hover {
        background-color: rgba(255, 255, 255, 0.2) !important;
    }
    .relation-item {
        display: flex; align-items: center; gap: 10px; margin-bottom: 8px;
        padding: 5px; border-radius: 8px; background: rgba(128, 128, 128, 0.05);
        border: 1px solid rgba(128, 128, 128, 0.1);
    }
    .relation-type {
        font-size: 0.7rem; color: #fff; background: #666;
        padding: 2px 6px; border-radius: 4px; min-width: 60px; text-align: center;
    }
    .relation-title {
        font-size: 0.85rem; font-weight: 600; white-space: nowrap;
        overflow: hidden; text-overflow: ellipsis; flex-grow: 1;
    }

    [data-testid="stSidebar"] [data-testid="stExpander"] [data-testid="stExpander"] button {
        background: transparent !important;
        border: none !important;
        padding: 0 !important;
        margin: 0 !important;
        color: #666 !important;
        text-decoration: none !important;
        text-align: left !important;
        font-size: 0.85rem !important;
        font-weight: normal !important;
        display: inline !important;
        width: auto !important;
        height: auto !important;
        min-height: 0 !important;
        box-shadow: none !important;
    }
    [data-testid="stSidebar"] [data-testid="stExpander"] [data-testid="stExpander"] button div p {
        font-size: 0.85rem !important;
        font-weight: normal !important;
        color: inherit !important;
    }
    [data-testid="stSidebar"] [data-testid="stExpander"] [data-testid="stExpander"] button:hover {
        color: #ff4b4b !important;
        text-decoration: none !important;
    }

    [data-testid="stSidebar"] [data-testid="stExpander"] [data-testid="stExpander"] [data-testid="stHorizontalBlock"] {
        display: flex !important;
        flex-direction: row !important;
        flex-wrap: nowrap !important;
        align-items: center !important;
        gap: 8px !important;
        width: 100% !important;
    }
    [data-testid="stSidebar"] [data-testid="stExpander"] [data-testid="stExpander"] [data-testid="column"] {
        padding: 0 !important;
        min-width: fit-content !important;
    }
    .q-stat-text {
        white-space: nowrap !important;
        font-size: 0.8rem !important;
        text-align: right !important;
        display: block !important;
        width: 100% !important;
    }

    /* 상세 팝업 내부 캐릭터-성우 가로형 카드 */
    .char-card {
        display: flex;
        justify-content: space-between;
        align-items: stretch;
        background: rgba(128, 128, 128, 0.08);
        border-radius: 6px;
        overflow: hidden;
        height: 76px;
        box-sizing: border-box;
    }
    .char-side, .va-side {
        display: flex;
        align-items: center;
        width: 50%;
        gap: 8px;
    }
    .va-side {
        justify-content: flex-end;
    }
    .char-img, .va-img {
        width: 54px !important;
        height: 76px !important;
        object-fit: cover !important;
        border-radius: 0 !important;
        box-shadow: none !important;
        flex-shrink: 0;
    }
    .char-meta, .va-meta {
        display: flex;
        flex-direction: column;
        justify-content: space-between;
        padding: 6px 0;
        height: 100%;
        box-sizing: border-box;
        overflow: hidden;
    }
    .va-meta {
        text-align: right;
    }
    .char-name {
        font-size: 0.82rem;
        font-weight: 600;
        color: var(--text-color);
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
    }
    .char-sub, .va-sub {
        font-size: 0.72rem;
        color: var(--secondary-text-color);
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
    }

    /* 성우 검색 시 카드 */
    .va-role-card {
        position: relative;
        width: 100%;
        height: 240px;
        border-radius: 8px;
        overflow: hidden;
        background-color: #1e232d;
        box-shadow: 0 4px 10px rgba(0, 0, 0, 0.25);
        transition: transform 0.2s ease, box-shadow 0.2s ease;
    }
    .va-role-card:hover {
        transform: translateY(-4px);
        box-shadow: 0 8px 16px rgba(0, 0, 0, 0.4);
    }
    .va-char-bg {
        width: 100%;
        height: 100%;
        object-fit: cover;
        display: block;
    }
    .va-media-thumb {
        position: absolute;
        bottom: 8px;
        right: 8px;
        width: 60px !important;
        height: 84px !important;
        object-fit: cover;
        border-radius: 6px;
        border: 2px solid rgba(255, 255, 255, 0.9);
        box-shadow: 0 4px 8px rgba(0, 0, 0, 0.6);
    }
    .va-role-title {
        font-size: 0.82rem;
        font-weight: 700;
        margin-top: 6px;
        overflow: hidden;
        text-overflow: ellipsis;
        white-space: nowrap;
        color: var(--text-color);
        text-align: center;
    }
    .va-char-title {
        font-size: 0.72rem;
        color: var(--secondary-text-color);
        overflow: hidden;
        text-overflow: ellipsis;
        white-space: nowrap;
        text-align: center;
        margin-bottom: 6px;
    }

    .va-section-header {
        display: flex;
        align-items: center;
        gap: 12px;
        padding: 10px 14px;
        background: rgba(128, 128, 128, 0.08);
        border-radius: 8px;
        margin-top: 15px;
        margin-bottom: 12px;
    }
    .va-section-avatar {
        width: 42px;
        height: 42px;
        border-radius: 50%;
        object-fit: cover;
    }
    .va-section-name {
        font-size: 1.1rem;
        font-weight: 700;
    }
    .va-section-sub {
        font-size: 0.8rem;
        color: var(--secondary-text-color);
    }

    div[data-testid="stTabs"] button {
        font-size: 0.95rem !important;
        font-weight: 600 !important;
        padding: 8px 16px !important;
    }

    /* 무한 스크롤 하단 로딩 표시 및 자동 클릭 트리거 버튼 숨김 */
    [class*="st-key-auto_load_trigger_"] {
        height: 1px !important;
        min-height: 1px !important;
        margin: 0 !important;
        padding: 0 !important;
        overflow: hidden !important;
        opacity: 0 !important;
        pointer-events: none !important;
    }
    .auto-load-sentinel {
        display: flex;
        align-items: center;
        justify-content: center;
        gap: 10px;
        padding: 18px 0 12px 0;
        color: #9ca3af;
        font-size: 0.92rem;
    }
    .auto-load-spinner {
        width: 18px;
        height: 18px;
        border: 2.5px solid rgba(156, 163, 175, 0.3);
        border-top-color: #e50914;
        border-radius: 50%;
        animation: autoLoadSpin 0.8s linear infinite;
    }
    
    .taste-reason-badge {
        display: inline-block;
        max-width: 100%;
        padding: 2px 7px;
        border-radius: 6px;
        background: #fff1f2;
        border: 1px solid #fecdd3;
        color: #9f1239;
        font-size: 0.7rem;
        font-weight: 600;
        line-height: 1.25;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
        vertical-align: middle;
    }
@keyframes autoLoadSpin {
        to { transform: rotate(360deg); }
    }
</style>
""",
    unsafe_allow_html=True,
)


# 0. 글로벌 인증 저장소 (TTL 및 크기 제한 포함)
@st.cache_resource
def get_oauth_storage():
    return {}


oauth_storage = get_oauth_storage()
OAUTH_STATE_TTL_SECONDS = 600
OAUTH_MAX_STATES = 500


def store_oauth_verifier(state: str, code_verifier: str):
    now = time.time()
    expired_keys = [
        k
        for k, v in oauth_storage.items()
        if not isinstance(v, tuple) or now - v[1] > OAUTH_STATE_TTL_SECONDS
    ]
    for k in expired_keys:
        oauth_storage.pop(k, None)
    if len(oauth_storage) >= OAUTH_MAX_STATES:
        oldest_key = min(oauth_storage.items(), key=lambda item: item[1][1])[0]
        oauth_storage.pop(oldest_key, None)
    oauth_storage[state] = (code_verifier, now)


def pop_oauth_verifier(state: str):
    entry = oauth_storage.pop(state, None)
    if not entry:
        return None
    if isinstance(entry, tuple):
        verifier, created_at = entry
        if time.time() - created_at > OAUTH_STATE_TTL_SECONDS:
            return None
        return verifier
    return entry


# --- 세션 쿠키 서명/검증 (쿠키 위조 방지) ---
@st.cache_resource
def get_session_secret_key() -> bytes:
    if "session_secret" in st.secrets and st.secrets["session_secret"]:
        return str(st.secrets["session_secret"]).encode("utf-8")
    if "google_oauth" in st.secrets and st.secrets["google_oauth"].get("client_secret"):
        raw = f"anime-archive-cookie::{st.secrets['google_oauth']['client_secret']}".encode("utf-8")
        return hashlib.sha256(raw).digest()
    return hashlib.sha256(str(random.getrandbits(256)).encode("utf-8")).digest()


def sign_session_payload(user_info: dict) -> str:
    payload_dict = {
        "email": user_info.get("email"),
        "name": user_info.get("name"),
        "picture": user_info.get("picture"),
        "exp": int((datetime.now() + timedelta(days=30)).timestamp()),
    }
    payload_bytes = json.dumps(payload_dict, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    payload_b64 = base64.urlsafe_b64encode(payload_bytes).decode("ascii").rstrip("=")
    sig = hmac.new(get_session_secret_key(), payload_b64.encode("ascii"), hashlib.sha256).digest()
    sig_b64 = base64.urlsafe_b64encode(sig).decode("ascii").rstrip("=")
    return f"{payload_b64}.{sig_b64}"


def verify_session_payload(token):
    if not token or not isinstance(token, str) or "." not in token:
        return None
    try:
        payload_b64, sig_b64 = token.rsplit(".", 1)
        expected_sig = hmac.new(
            get_session_secret_key(), payload_b64.encode("ascii"), hashlib.sha256
        ).digest()
        expected_b64 = base64.urlsafe_b64encode(expected_sig).decode("ascii").rstrip("=")
        if not hmac.compare_digest(sig_b64, expected_b64):
            return None

        padded = payload_b64 + "=" * (-len(payload_b64) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
        if not isinstance(payload, dict) or not payload.get("email"):
            return None
        if int(payload.get("exp", 0)) < int(datetime.now().timestamp()):
            return None
        return {
            "email": payload["email"],
            "name": payload.get("name", ""),
            "picture": payload.get("picture", ""),
        }
    except Exception:
        return None


# --- 글로벌 상수 ---
KO_GENRE_MAP = {
    "Action": "액션",
    "Adventure": "모험",
    "Comedy": "코미디",
    "Drama": "드라마",
    "Ecchi": "에치",
    "Fantasy": "판타지",
    "Horror": "공포",
    "Mahou Shoujo": "마법소녀",
    "Mecha": "메카",
    "Music": "음악",
    "Mystery": "미스터리",
    "Psychological": "심리",
    "Romance": "로맨스",
    "Sci-Fi": "SF",
    "Slice of Life": "일상",
    "Sports": "스포츠",
    "Supernatural": "초자연",
    "Thriller": "스릴러",
}

GENRE_KO_TO_EN = {v: k for k, v in KO_GENRE_MAP.items()}

DEFAULT_PLATFORMS = {
    "라프텔 (Laftel)": "https://laftel.net/search?keyword={query}",
    "웨이브 (Wavve)": "https://www.wavve.com/search?searchWord={query}",
    "왓챠 (Watcha)": "https://watcha.com/search?query={query}",
    "티빙 (TVING)": "https://www.tving.com/search?keyword={query}",
    "넷플릭스": "https://www.netflix.com/search?q={query}",
    "유튜브 (PV/OST)": "https://www.youtube.com/results?search_query={query}+애니",
    "나무위키": "https://namu.wiki/w/{query}",
    "구글 검색": "https://www.google.com/search?q={query}+애니",
}

SEASON_LABELS = ["전체", "1분기", "2분기", "3분기", "4분기"]
SEASON_VALUES = [None, "WINTER", "SPRING", "SUMMER", "FALL"]
SEASON_MAP = dict(zip(SEASON_LABELS, SEASON_VALUES))
WATCH_OPTIONS = ["전체", "본 작품만", "볼 작품만", "안 본 작품만"]
SEARCH_TYPES = ["제목", "성우", "캐릭터", "제작사"]
TYPE_PARAM_MAP = {"제목": "q", "성우": "va", "캐릭터": "char", "제작사": "studio"}
PLACEHOLDER_MAP = {
    "제목": "영문 또는 일문 제목",
    "성우": "성우 이름 (영문/일문)",
    "캐릭터": "캐릭터 이름 (영문/일문)",
    "제작사": "예: MAPPA, Kyoto Animation",
}


def safe_text(val) -> str:
    return html.escape(str(val or ""))


def is_valid_platform_url(url_template: str) -> bool:
    if not url_template or "{query}" not in url_template:
        return False
    try:
        parsed = urllib.parse.urlparse(url_template.strip())
        return parsed.scheme in ("http", "https") and bool(parsed.netloc)
    except Exception:
        return False


def clamp_rating(val, default=5.0) -> float:
    try:
        num = float(val)
    except (TypeError, ValueError):
        return default
    return round(max(0.0, min(5.0, num)), 1)


def sanitize_count(val, min_val=0, default=1) -> int:
    try:
        num = int(val)
    except (TypeError, ValueError):
        return default
    return max(min_val, num)


def get_watch_at_sort_key(entry: dict) -> datetime:
    val = (entry or {}).get("at")
    if val is None:
        return datetime.min
    if isinstance(val, str):
        try:
            dt = datetime.fromisoformat(val.replace("Z", "+00:00"))
            return dt.replace(tzinfo=None) if dt.tzinfo else dt
        except Exception:
            return datetime.min
    if hasattr(val, "tzinfo") and val.tzinfo is not None:
        return val.replace(tzinfo=None)
    if isinstance(val, datetime):
        return val
    return datetime.min


def parse_watch_dt(val):
    if val is None:
        return None
    if isinstance(val, datetime):
        return val.replace(tzinfo=None) if val.tzinfo else val
    if isinstance(val, str):
        s = val.strip()
        if not s:
            return None
        try:
            dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
            return dt.replace(tzinfo=None) if dt.tzinfo else dt
        except Exception:
            return None
    return None


def format_watch_dt(val):
    dt = parse_watch_dt(val)
    return dt.strftime("%Y-%m-%d %H:%M") if dt else ""


def get_watch_history_list(w_data):
    if not isinstance(w_data, dict):
        return []
    raw_hist = w_data.get("watch_history")
    parsed = []
    if isinstance(raw_hist, list):
        for item in raw_hist:
            dt = parse_watch_dt(item)
            if dt:
                parsed.append(dt)
    if not parsed:
        at_dt = parse_watch_dt(w_data.get("at"))
        if at_dt:
            parsed.append(at_dt)
    parsed.sort()
    return parsed


def normalize_watched_map(raw_map):
    if not isinstance(raw_map, dict):
        return {}
    normalized = {}
    for k, v in raw_map.items():
        if not isinstance(v, dict):
            continue
        try:
            aid = int(k)
        except (TypeError, ValueError):
            continue
        status_val = v.get("status", "watched")
        if status_val not in ("watched", "wish", "dropped"):
            status_val = "watched"
        min_count = 1 if status_val == "watched" else 0
        norm_entry = {
            "id": aid,
            "at": v.get("at"),
            "rating": clamp_rating(v.get("rating", 5.0 if status_val == "watched" else 0.0)),
            "comment": str(v.get("comment", "") or ""),
            "count": sanitize_count(v.get("count", min_count), min_val=min_count, default=min_count),
            "status": status_val,
        }
        if isinstance(v.get("watch_history"), list):
            parsed_hist = [dt for dt in (parse_watch_dt(x) for x in v["watch_history"]) if dt]
            if parsed_hist:
                norm_entry["watch_history"] = sorted(parsed_hist)
        normalized[aid] = norm_entry
    return normalized


# 2. Firebase 초기화
@st.cache_resource
def init_firebase():
    if not firebase_admin._apps:
        try:
            def clean_secrets(obj):
                if hasattr(obj, "to_dict"):
                    return clean_secrets(obj.to_dict())
                if isinstance(obj, dict):
                    return {k: clean_secrets(v) for k, v in obj.items()}
                if isinstance(obj, list):
                    return [clean_secrets(i) for i in obj]
                return obj

            if "firebase_service_account" in st.secrets:
                sec = clean_secrets(st.secrets["firebase_service_account"])

                key_dict = None
                if isinstance(sec, str):
                    key_dict = json.loads(sec, strict=False)
                elif isinstance(sec, dict):
                    inner = sec.get("firebase_service_account")
                    if isinstance(inner, str):
                        key_dict = json.loads(inner, strict=False)
                    elif isinstance(inner, dict):
                        key_dict = inner
                    else:
                        key_dict = sec

                if key_dict:
                    cred = credentials.Certificate(key_dict)
                    firebase_admin.initialize_app(cred)
                else:
                    st.error("Firebase 설정을 파싱할 수 없습니다. 형식을 확인해주세요.")
                    return None
            else:
                st.error("설정 오류: secrets.toml 파일에 [firebase_service_account] 섹션이 없습니다.")
                return None
        except Exception as e:
            st.error(f"Firebase 초기화 실패: {e}")
            return None
    return firestore.client()


db = init_firebase()
app_id = "k-anime-archive-v3"


# --- DB 함수 (경쟁 상태 방지 및 에러 안내 포함) ---
@st.cache_data(ttl=600, show_spinner=False)
def load_user_data_from_db(user_email):
    if not db or not user_email:
        return {}, {}
    try:
        user_ref = db.collection("artifacts").document(app_id).collection("users").document(user_email)
        doc = user_ref.get()

        watched_data = {}
        preferences = {}
        if doc.exists:
            data_dict = doc.to_dict()
            watched_data = data_dict.get("watched", {})
            preferences = data_dict.get("preferences", {})
            if data_dict.get("migrated"):
                return normalize_watched_map(watched_data), preferences

        legacy_ref = user_ref.collection("watched")
        legacy_check = list(legacy_ref.limit(1).stream())

        if legacy_check:
            legacy_docs = list(legacy_ref.stream())
            new_map = {ldoc.id: ldoc.to_dict() for ldoc in legacy_docs}
            user_ref.set({"watched": new_map, "migrated": True}, merge=True)
            for ldoc in legacy_docs:
                ldoc.reference.delete()
            watched_data = new_map
        else:
            user_ref.set({"migrated": True}, merge=True)

        return normalize_watched_map(watched_data), preferences
    except Exception as e:
        err_msg = str(e)
        if "Quota exceeded" in err_msg or "ResourceExhausted" in err_msg or "429" in err_msg:
            st.error(
                "🚨 **데이터베이스 일일 사용 한도를 초과했습니다.**\n\n"
                "Firebase 무료 요금제의 일일 읽기 제한(50,000회)에 도달하여 데이터를 가져올 수 없습니다. "
                "**내일 오후 4~5시경**에 한도가 리셋되면 정상 이용이 가능합니다."
            )
            return {}, {}
        raise e


def sync_user_data_to_session(user_email):
    watched, prefs = load_user_data_from_db(user_email)
    st.session_state.watched_list = normalize_watched_map(watched)
    if prefs:
        if "time_unit" in prefs and prefs["time_unit"] in ["일", "시간", "분", "초"]:
            st.session_state.time_unit = prefs["time_unit"]
        if "selected_platforms" in prefs and isinstance(prefs["selected_platforms"], list):
            st.session_state.selected_platforms = prefs["selected_platforms"]
        if "custom_platforms" in prefs and isinstance(prefs["custom_platforms"], dict):
            st.session_state.custom_platforms = {
                k: v for k, v in prefs["custom_platforms"].items() if is_valid_platform_url(str(v))
            }
        if "show_comments" in prefs and isinstance(prefs["show_comments"], bool):
            st.session_state.show_comments = prefs["show_comments"]
        if "mobile_cols" in prefs and prefs["mobile_cols"] in (1, 2):
            st.session_state.mobile_cols = int(prefs["mobile_cols"])


def update_db(
    anime_id,
    action="add",
    rating=5.0,
    comment="",
    count=1,
    status="watched",
    at_dt=None,
    watch_history=None,
) -> bool:
    if not db or not st.session_state.get("logged_in"):
        return False
    user_email = st.session_state.user_info.get("email")
    user_ref = db.collection("artifacts").document(app_id).collection("users").document(user_email)
    timestamp = at_dt or datetime.now()

    try:
        if action == "add":
            if status not in ("watched", "wish", "dropped"):
                status = "watched"
            user_ref.set(
                {
                    "watched": {
                        str(anime_id): {
                            "id": int(anime_id),
                            "at": timestamp,
                            "rating": clamp_rating(rating),
                            "comment": str(comment or ""),
                            "count": sanitize_count(count, min_val=1 if status == "watched" else 0, default=1),
                            "status": status,
                            **(
                                {"watch_history": watch_history}
                                if watch_history is not None
                                else {}
                            ),
                        }
                    }
                },
                merge=True,
            )
        else:
            user_ref.update({f"watched.{int(anime_id)}": firestore.DELETE_FIELD})
        load_user_data_from_db.clear()
        return True
    except Exception as e:
        st.error(f"데이터베이스 저장 실패: {e}")
        return False


def batch_update_db(data_dict) -> bool:
    if not db or not st.session_state.get("logged_in"):
        return False
    user_email = st.session_state.user_info.get("email")
    user_ref = db.collection("artifacts").document(app_id).collection("users").document(user_email)

    try:
        db_data = {}
        now_dt = datetime.now()
        for aid, info in data_dict.items():
            status_val = info.get("status", "watched")
            if status_val not in ("watched", "wish", "dropped"):
                status_val = "watched"
            raw_at = info.get("at")
            if isinstance(raw_at, str):
                try:
                    raw_at = datetime.fromisoformat(raw_at.replace("Z", "+00:00"))
                except Exception:
                    raw_at = now_dt
            elif raw_at is None:
                raw_at = now_dt

            db_data[str(aid)] = {
                "id": int(aid),
                "at": raw_at,
                "rating": clamp_rating(info.get("rating", 5.0 if status_val == "watched" else 0.0)),
                "comment": str(info.get("comment", "") or ""),
                "count": sanitize_count(
                    info.get("count", 1 if status_val == "watched" else 0),
                    min_val=1 if status_val == "watched" else 0,
                    default=1 if status_val == "watched" else 0,
                ),
                "status": status_val,
            }
        user_ref.set({"watched": db_data}, merge=True)
        load_user_data_from_db.clear()
        return True
    except Exception as e:
        st.error(f"일괄 저장 실패: {e}")
        return False


def update_user_setting(key, value) -> bool:
    if not db or not st.session_state.get("logged_in"):
        return False
    user_email = st.session_state.user_info.get("email")
    user_ref = db.collection("artifacts").document(app_id).collection("users").document(user_email)

    try:
        user_ref.set({"preferences": {key: value}}, merge=True)
        load_user_data_from_db.clear()
        return True
    except Exception as e:
        st.error(f"설정 저장 실패: {e}")
        return False


# --- HTTP Keep-Alive 연결 풀 및 공용 메타데이터 캐시 ---
@st.cache_resource
def get_http_session() -> requests.Session:
    session = requests.Session()
    adapter = HTTPAdapter(pool_connections=10, pool_maxsize=10)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


@st.cache_resource
def get_global_metadata_cache():
    return {"data": {}, "lock": threading.Lock()}


# --- API 공통 요청 함수 ---
def safe_anilist_request(query, variables, max_retries=3):
    url = "https://graphql.anilist.co"
    session = get_http_session()
    for i in range(max_retries):
        try:
            res = session.post(url, json={"query": query, "variables": variables}, timeout=15)
            if res.status_code == 429:
                raw_retry = res.headers.get("Retry-After", "1")
                try:
                    retry_after = max(1, int(raw_retry))
                except ValueError:
                    retry_after = 1
                time.sleep(retry_after + i)
                continue

            if res.status_code == 400:
                try:
                    err_json = res.json()
                    if "errors" in err_json:
                        return None, f"AniList Error: {err_json['errors'][0].get('message')}"
                except Exception:
                    pass

            res.raise_for_status()
            res_json = res.json()
            if "errors" in res_json:
                return None, res_json["errors"]
            return res_json.get("data", {}), None
        except Exception as e:
            if i == max_retries - 1:
                return None, str(e)
            time.sleep(1 * (i + 1))
    return None, "최대 재시도 횟수를 초과했습니다."


# --- 유틸리티 함수 ---
@st.cache_data(ttl=604800, show_spinner=False)
def fetch_metadata_from_api(missing_ids):
    if not missing_ids:
        return {}

    query = """
    query ($ids: [Int]) {
      Page(page: 1, perPage: 50) {
        media(id_in: $ids, type: ANIME) {
          id
          title { native romaji }
          episodes
          duration
          genres
          season
          seasonYear
          format
          studios(isMain: true) {
            nodes {
              id
              name
            }
          }
          relations {
            edges {
              relationType(version: 2)
              node { id type }
            }
          }
        }
      }
    }
    """

    def fetch_chunk(chunk):
        chunk_data = {}
        data, _errors = safe_anilist_request(query, {"ids": list(chunk)})
        if data:
            for m in data.get("Page", {}).get("media", []):
                chunk_data[int(m["id"])] = {
                    "title": m.get("title", {}),
                    "episodes": m.get("episodes") or 0,
                    "duration": m.get("duration") or 0,
                    "genres": m.get("genres", []),
                    "season": m.get("season"),
                    "seasonYear": m.get("seasonYear"),
                    "format": m.get("format"),
                    "studios": m.get("studios", {}).get("nodes", []),
                    "relations": m.get("relations", {}).get("edges", []),
                }
        return chunk_data

    # 50개 이하 단일 청크는 불필요한 중첩 스레드 풀 없이 즉시 호출
    if len(missing_ids) <= 50:
        return fetch_chunk(missing_ids)

    results = {}
    chunks = [missing_ids[i : i + 50] for i in range(0, len(missing_ids), 50)]
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:
        future_to_chunk = {executor.submit(fetch_chunk, chunk): chunk for chunk in chunks}
        for future in concurrent.futures.as_completed(future_to_chunk):
            results.update(future.result())
    return results


def get_watched_metadata(ids, p_bar_container=None):
    if not ids:
        return {}
    if "metadata_storage" not in st.session_state:
        st.session_state.metadata_storage = {}

    global_cache = get_global_metadata_cache()
    global_data = global_cache["data"]
    global_lock = global_cache["lock"]

    # set 대신 sorted()로 ID 순서를 고정해 @st.cache_data 캐시 히트율 유지
    clean_ids = sorted(set(int(x) for x in ids))
    with global_lock:
        for aid in clean_ids:
            if aid not in st.session_state.metadata_storage and aid in global_data:
                st.session_state.metadata_storage[aid] = global_data[aid]

    missing_ids = [
        i
        for i in clean_ids
        if i not in st.session_state.metadata_storage
        or "seasonYear" not in st.session_state.metadata_storage[i]
    ]

    if missing_ids:
        chunks = [missing_ids[i : i + 50] for i in range(0, len(missing_ids), 50)]
        total_chunks = len(chunks)

        # 동시 요청 수를 3으로 제한해 AniList 429(Rate Limit) 대기 지연 방지
        with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:
            future_to_chunk = {
                executor.submit(fetch_metadata_from_api, tuple(chunk)): chunk for chunk in chunks
            }
            completed = 0
            for future in concurrent.futures.as_completed(future_to_chunk):
                try:
                    res = future.result()
                    if res:
                        st.session_state.metadata_storage.update(res)
                        with global_lock:
                            global_data.update(res)
                except Exception:
                    pass
                finally:
                    completed += 1
                    if p_bar_container:
                        progress = completed / total_chunks
                        p_bar_container.progress(progress, f"분석 중... ({completed}/{total_chunks})")

    return {i: st.session_state.metadata_storage[i] for i in clean_ids if i in st.session_state.metadata_storage}


# --- 성우 검색 시 매칭되는 성우들의 전체 출연작 조회 ---
@st.cache_data(ttl=86400, show_spinner=False)
def fetch_va_groups(va_name):
    if not va_name:
        return []

    staff_search_query = """
    query ($va: String) {
      Page (page: 1, perPage: 4) {
        staff (search: $va) {
          id
          name { full native }
          image { large medium }
        }
      }
    }
    """

    data, _errors = safe_anilist_request(staff_search_query, {"va": va_name})
    if not data or not data.get("Page", {}).get("staff"):
        return []

    staff_list = data["Page"]["staff"]

    media_query = """
    query ($id: Int, $page: Int) {
      Staff (id: $id) {
        characterMedia (page: $page, perPage: 50, sort: POPULARITY_DESC) {
          pageInfo {
            hasNextPage
          }
          edges {
            characters {
              id
              name { full native }
              image { large medium }
            }
            node {
              id
              title { native romaji }
              coverImage { large extraLarge }
              season
              seasonYear
              genres
              isAdult
              type
              averageScore
              popularity
              startDate { year month day }
              format
              studios(isMain: true) {
                nodes { id name }
              }
            }
          }
        }
      }
    }
    """

    def fetch_all_roles_for_staff(staff):
        s_id = staff["id"]
        seen_char_ids = set()
        roles = []
        page = 1

        while page <= 10:
            res_data, _res_err = safe_anilist_request(media_query, {"id": s_id, "page": page})
            if not res_data or not res_data.get("Staff"):
                break

            char_media = res_data["Staff"].get("characterMedia", {})
            edges = char_media.get("edges") or []
            if not edges:
                break

            for e in edges:
                if not isinstance(e, dict):
                    continue
                node = e.get("node")
                if not isinstance(node, dict):
                    continue
                chars = [c for c in (e.get("characters") or []) if isinstance(c, dict)]
                media_id = node.get("id")

                if node.get("type") == "ANIME" and node.get("format") != "MUSIC" and media_id and chars:
                    char_info = chars[0]
                    char_id = char_info.get("id")

                    if char_id and char_id not in seen_char_ids:
                        seen_char_ids.add(char_id)
                        roles.append(
                            {
                                "anime_id": media_id,
                                "anime_title": node.get("title", {}).get("native")
                                or node.get("title", {}).get("romaji")
                                or "Unknown",
                                "anime_cover": node.get("coverImage", {}).get("large") or NO_IMG_SMALL,
                                "season": node.get("season"),
                                "seasonYear": node.get("seasonYear"),
                                "genres": node.get("genres") or [],
                                "isAdult": node.get("isAdult", False),
                                "averageScore": node.get("averageScore") or 0,
                                "popularity": node.get("popularity") or 0,
                                "startDate": node.get("startDate") or {},
                                "format": node.get("format"),
                                "studios": node.get("studios", {}).get("nodes", []),
                                "char_id": char_id,
                                "char_name": char_info.get("name", {}).get("native")
                                or char_info.get("name", {}).get("full")
                                or "Unknown",
                                "char_img": char_info.get("image", {}).get("large")
                                or char_info.get("image", {}).get("medium")
                                or NO_IMG_PORTRAIT,
                            }
                        )

            if not char_media.get("pageInfo", {}).get("hasNextPage", False):
                break
            page += 1

        return {
            "staff_id": staff["id"],
            "name_full": staff.get("name", {}).get("full") or "Unknown",
            "name_native": staff.get("name", {}).get("native") or "",
            "staff_image": staff.get("image", {}).get("large") or staff.get("image", {}).get("medium") or "",
            "roles": roles,
        }

    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:
        futures = [executor.submit(fetch_all_roles_for_staff, st_item) for st_item in staff_list]
        for f in futures:
            res = f.result()
            if res and res["roles"]:
                results.append(res)

    return results


@st.cache_data(ttl=86400, show_spinner=False)
def get_character_va_name(character_id, anime_id):
    if not character_id or not anime_id:
        return ""
    query = """
    query ($id: Int, $page: Int) {
      Media (id: $id) {
        characters (page: $page, perPage: 50, sort: [ROLE, FAVOURITES_DESC]) {
          pageInfo { hasNextPage }
          edges {
            node { id }
            voiceActors (language: JAPANESE) {
              name { full native }
            }
          }
        }
      }
    }
    """
    for page in range(1, 5):
        data, _errors = safe_anilist_request(query, {"id": int(anime_id), "page": page})
        if not data:
            return ""
        chars_conn = data.get("Media", {}).get("characters", {})
        edges = chars_conn.get("edges") or []
        for edge in edges:
            node = edge.get("node") or {}
            if node.get("id") == int(character_id):
                vas = edge.get("voiceActors") or []
                if vas:
                    va_info = vas[0].get("name") or {}
                    return va_info.get("full") or va_info.get("native") or ""
                return ""
        if not chars_conn.get("pageInfo", {}).get("hasNextPage", False):
            break
    return ""


# --- 캐릭터 이름 검색 시 해당 캐릭터의 출연 작품을 조회하는 함수 ---
@st.cache_data(ttl=86400, show_spinner=False)
def fetch_character_groups(character_name):
    if not character_name:
        return []

    character_search_query = """
    query ($name: String) {
      Page(page: 1, perPage: 8) {
        characters(search: $name, sort: SEARCH_MATCH) {
          id
          name { full native }
          image { large medium }
        }
      }
    }
    """
    data, _errors = safe_anilist_request(character_search_query, {"name": character_name})
    if not data or not data.get("Page", {}).get("characters"):
        return []

    media_query = """
    query ($id: Int, $page: Int) {
      Character(id: $id) {
        media(page: $page, perPage: 50, sort: POPULARITY_DESC, type: ANIME) {
          pageInfo { hasNextPage }
          nodes {
            id
            title { native romaji }
            coverImage { large extraLarge }
            season
            seasonYear
            genres
            isAdult
            averageScore
            popularity
            startDate { year month day }
            format
            studios(isMain: true) { nodes { id name } }
          }
        }
      }
    }
    """
    def fetch_roles_for_character(character):
        roles = []
        char_img = (
            character.get("image", {}).get("large")
            or character.get("image", {}).get("medium")
            or NO_IMG_PORTRAIT
        )
        char_name = (
            character.get("name", {}).get("native")
            or character.get("name", {}).get("full")
            or "Unknown"
        )
        for page in range(1, 11):
            media_data, _media_errors = safe_anilist_request(
                media_query, {"id": character["id"], "page": page}
            )
            if not media_data or not media_data.get("Character"):
                break
            media_result = media_data["Character"].get("media") or {}
            for anime in media_result.get("nodes") or []:
                if anime.get("format") == "MUSIC":
                    continue
                roles.append(
                    {
                        "anime_id": anime["id"],
                        "anime_title": anime.get("title", {}).get("native")
                        or anime.get("title", {}).get("romaji")
                        or "Unknown",
                        "anime_cover": anime.get("coverImage", {}).get("large")
                        or anime.get("coverImage", {}).get("extraLarge")
                        or NO_IMG_SMALL,
                        "char_img": char_img,
                        "char_name": char_name,
                        "season": anime.get("season"),
                        "seasonYear": anime.get("seasonYear"),
                        "genres": anime.get("genres") or [],
                        "isAdult": anime.get("isAdult", False),
                        "averageScore": anime.get("averageScore") or 0,
                        "popularity": anime.get("popularity") or 0,
                        "startDate": anime.get("startDate") or {},
                        "format": anime.get("format"),
                    }
                )
            if not media_result.get("pageInfo", {}).get("hasNextPage"):
                break
        if not roles:
            return None
        return {
            "character_id": character["id"],
            "name_full": character.get("name", {}).get("full") or "Unknown",
            "name_native": character.get("name", {}).get("native") or "",
            "character_image": character.get("image", {}).get("large")
            or character.get("image", {}).get("medium")
            or "",
            "roles": roles,
        }

    characters = data["Page"]["characters"]
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:
        fetched = list(executor.map(fetch_roles_for_character, characters))
    return [item for item in fetched if item]


# --- 제작사 검색 시 제작사의 모든 작품을 한 번에 가져오는 전용 함수 ---
@st.cache_data(ttl=86400, show_spinner=False)
def fetch_studio_media(studio_name, max_items=250):
    if not studio_name:
        return []

    query = """
    query ($studio: String, $page: Int) {
      Studio (search: $studio) {
        id
        name
        media (page: $page, perPage: 50, sort: POPULARITY_DESC) {
          pageInfo {
            hasNextPage
          }
          nodes {
            id
            title { native romaji }
            coverImage { extraLarge large }
            averageScore
            popularity
            siteUrl
            season
            seasonYear
            trailer { id site }
            startDate { year month day }
            format
            episodes
            genres
            isAdult
            studios(isMain: true) {
              nodes {
                id
                name
              }
            }
          }
        }
      }
    }
    """

    all_media = []
    seen_ids = set()
    current_page = 1

    while current_page <= 6:
        data, _errors = safe_anilist_request(query, {"studio": studio_name, "page": current_page})
        if not data or not data.get("Studio"):
            break

        media_container = data["Studio"].get("media", {})
        nodes = media_container.get("nodes") or []
        if not nodes:
            break

        for m in nodes:
            if m.get("format") != "MUSIC" and m["id"] not in seen_ids:
                seen_ids.add(m["id"])
                all_media.append(m)

        has_next = media_container.get("pageInfo", {}).get("hasNextPage", False)
        if not has_next or len(all_media) >= max_items:
            break

        current_page += 1

    return all_media


# --- 상세 팝업 전용 캐릭터 & 성우 정보 조회 ---
@st.cache_data(ttl=86400, show_spinner=False)
def fetch_anime_characters(anime_id):
    query = """
    query ($id: Int) {
      Media (id: $id) {
        characters (sort: ROLE, perPage: 18) {
          edges {
            role
            node {
              name { full native }
              image { medium }
            }
            voiceActors (language: JAPANESE) {
              name { full native }
              image { medium }
              languageV2
            }
          }
        }
      }
    }
    """
    data, _errors = safe_anilist_request(query, {"id": anime_id})
    if data:
        return data.get("Media", {}).get("characters", {}).get("edges", [])
    return []


# 3. 구글 OAuth 설정 함수
def get_google_auth_flow():
    try:
        if "google_oauth" not in st.secrets:
            st.error("설정 오류: secrets.toml 파일에 [google_oauth] 섹션이 없습니다.")
            return None

        client_config = {
            "web": {
                "client_id": st.secrets["google_oauth"]["client_id"].strip(),
                "client_secret": st.secrets["google_oauth"]["client_secret"].strip(),
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
                "redirect_uris": [st.secrets["google_oauth"]["redirect_uri"].strip()],
            }
        }
        flow = Flow.from_client_config(
            client_config,
            scopes=[
                "openid",
                "https://www.googleapis.com/auth/userinfo.email",
                "https://www.googleapis.com/auth/userinfo.profile",
            ],
        )
        flow.redirect_uri = st.secrets["google_oauth"]["redirect_uri"].strip()
        return flow
    except Exception as e:
        st.error(f"구글 설정 읽기 오류: {e}")
        return None


def get_or_create_google_auth_url():
    flow = get_google_auth_flow()
    if not flow:
        return None
    if "google_auth_url" not in st.session_state or st.session_state.get("code_verifier") is None:
        auth_url, state = flow.authorization_url(prompt="consent", access_type="offline")
        st.session_state.google_auth_url = auth_url
        st.session_state.code_verifier = flow.code_verifier
        store_oauth_verifier(state, flow.code_verifier)
    return st.session_state.google_auth_url


# 4. 세션 상태 초기화
if "logged_in" not in st.session_state:
    st.session_state.logged_in = False
    st.session_state.user_info = None
    st.session_state.watched_list = None
    st.session_state.auth_checked = False
    st.session_state.logout_clicked = False

if "all_media" not in st.session_state:
    st.session_state.all_media = []
if "random_media" not in st.session_state:
    st.session_state.random_media = None
_initial_url_tab = st.query_params.get("tab", "all")
if "is_random_mode" not in st.session_state:
    st.session_state.is_random_mode = (_initial_url_tab == "random")
if "is_taste_mode" not in st.session_state:
    st.session_state.is_taste_mode = (_initial_url_tab == "taste")
if "taste_profile" not in st.session_state:
    st.session_state.taste_profile = None
if "taste_media" not in st.session_state:
    st.session_state.taste_media = []
if "taste_seen_ids" not in st.session_state:
    st.session_state.taste_seen_ids = set()
if "taste_reasons" not in st.session_state:
    st.session_state.taste_reasons = {}
_ANILIST_SEASONS = ["WINTER", "SPRING", "SUMMER", "FALL"]


def _get_next_anime_season(year, season_idx):
    season_idx += 1
    if season_idx >= 4:
        return year + 1, 0
    return year, season_idx


def _get_initial_upcoming_cursor():
    _n = datetime.now()
    return _get_next_anime_season(_n.year, (_n.month - 1) // 3)


if "release_tab" not in st.session_state:
    _url_tab = st.query_params.get("tab", "all")
    st.session_state.release_tab = _url_tab if _url_tab in ("upcoming", "announced") else "all"
if "upcoming_cursor" not in st.session_state:
    st.session_state.upcoming_cursor = _get_initial_upcoming_cursor()
if "upcoming_seasons_done" not in st.session_state:
    st.session_state.upcoming_seasons_done = 0
if "upcoming_empty_streak" not in st.session_state:
    st.session_state.upcoming_empty_streak = 0
if "pending_scroll_top" not in st.session_state:
    st.session_state.pending_scroll_top = False
if "scroll_top_nonce" not in st.session_state:
    st.session_state.scroll_top_nonce = 0
if "page" not in st.session_state:
    st.session_state.page = 1
if "api_page" not in st.session_state:
    st.session_state.api_page = 1
if "has_next" not in st.session_state:
    st.session_state.has_next = True
if "last_filters" not in st.session_state:
    st.session_state.last_filters = {}
if "sort_by" not in st.session_state:
    url_sort = st.query_params.get("sort", "트렌딩순")
    valid_initial_sorts = ["트렌딩순", "인기도순", "평점순", "방영일순", "내 평점순", "시청 순서순"]
    st.session_state.sort_by = url_sort if url_sort in valid_initial_sorts else "트렌딩순"
if "total_pages" not in st.session_state:
    st.session_state.total_pages = 1
if "action_cnt" not in st.session_state:
    st.session_state.action_cnt = 0
if "genre_filter" not in st.session_state:
    st.session_state.genre_filter = [
        g for g in st.query_params.get("genres", "").split(",") if g in GENRE_KO_TO_EN
    ]
if "time_unit" not in st.session_state:
    st.session_state.time_unit = "시간"
if "selected_platforms" not in st.session_state:
    st.session_state.selected_platforms = ["유튜브 (PV/OST)", "구글 검색"]
if "custom_platforms" not in st.session_state:
    st.session_state.custom_platforms = {}
if "show_comments" not in st.session_state:
    st.session_state.show_comments = True
if "mobile_cols" not in st.session_state:
    st.session_state.mobile_cols = 2

if st.session_state.mobile_cols == 2:
    st.markdown(
        """
        <style>
        @media (max-width: 640px) {
            [class*="st-key-anime_grid_row_"] > [data-testid="stVerticalBlock"] > [data-testid="stHorizontalBlock"],
            [class*="st-key-anime_grid_row_"] [data-testid="stHorizontalBlock"] {
                grid-template-columns: repeat(2, minmax(0, 1fr)) !important;
            }
            [class*="st-key-anime_grid_row_"] .anime-poster-wrap {
                height: 240px !important;
                border-radius: 8px !important;
                margin-bottom: 6px !important;
            }
            [class*="st-key-anime_grid_row_"] .anime-title-box {
                margin-top: 8px !important;
                height: 2.8rem !important;
                line-height: 1.4rem !important;
                font-size: 0.92rem !important;
            }
            [class*="st-key-anime_grid_row_"] .anime-info-box {
                font-size: 0.78rem !important;
            }
            [class*="st-key-anime_grid_row_"] .score-box {
                font-size: 0.85rem !important;
                margin-bottom: 6px !important;
            }
            [class*="st-key-anime_grid_row_"] .user-comment-box,
            [class*="st-key-anime_grid_row_"] .empty-comment-box {
                height: 52px !important;
                font-size: 0.78rem !important;
                padding: 5px !important;
            }
            [class*="st-key-anime_grid_row_"] .wish-badge,
            [class*="st-key-anime_grid_row_"] .watched-badge,
            [class*="st-key-anime_grid_row_"] .dropped-badge {
                font-size: 0.72rem !important;
                padding: 0 5px !important;
            }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )
if "pending_title_search" not in st.session_state:
    st.session_state.pending_title_search = None
if "pending_filter_updates" not in st.session_state:
    st.session_state.pending_filter_updates = None
if "nav_history" not in st.session_state:
    st.session_state.nav_history = []
if "nav_index" not in st.session_state:
    st.session_state.nav_index = -1
if "pending_nav_snapshot" not in st.session_state:
    st.session_state.pending_nav_snapshot = None


def run_auth_shield():
    user_key = "anime_user_session"

    if st.query_params.get("logout") == "true":
        redundant_params = ["state", "code", "scope", "authuser", "prompt", "iss"]
        changed = False
        for p in redundant_params:
            if p in st.query_params:
                del st.query_params[p]
                changed = True
        if changed:
            st.rerun()
        return False

    if st.session_state.get("logged_in"):
        if "code" in st.query_params or "state" in st.query_params:
            for p in ["code", "state", "scope", "authuser", "prompt", "iss"]:
                if p in st.query_params:
                    del st.query_params[p]
        return True

    auth_code = st.query_params.get("code")
    auth_state = st.query_params.get("state")

    if auth_code and auth_state:
        code_verifier = pop_oauth_verifier(auth_state)
        if code_verifier:
            try:
                flow = get_google_auth_flow()
                if flow:
                    flow.fetch_token(code=auth_code, code_verifier=code_verifier)
                    creds = flow.credentials
                    id_info = id_token.verify_oauth2_token(
                        creds.id_token, GoogleRequest(), flow.client_config["client_id"]
                    )
                    picture_url = id_info.get("picture")
                    if picture_url and "=s96-c" in picture_url:
                        picture_url = picture_url.replace("=s96-c", "=s500-c")
                    user_info = {
                        "email": id_info.get("email"),
                        "name": id_info.get("name"),
                        "picture": picture_url,
                    }

                    st.session_state.user_info = user_info
                    st.session_state.logged_in = True
                    st.session_state.pop("google_auth_url", None)
                    st.session_state.pop("code_verifier", None)

                    signed_token = sign_session_payload(user_info)
                    expires = datetime.now() + timedelta(days=30)
                    cookie_manager.set(user_key, signed_token, expires_at=expires, key="save_user_cookie")

                    sync_user_data_to_session(user_info["email"])
                    for p in ["code", "state", "scope", "authuser", "prompt", "iss", "logout"]:
                        if p in st.query_params:
                            del st.query_params[p]
                    st.rerun()
            except Exception:
                st.query_params.clear()
        else:
            st.query_params.clear()
            st.rerun()

    if all_cookies is None:
        return False

    cookie_val = all_cookies.get(user_key)
    if cookie_val:
        verified_user = verify_session_payload(cookie_val)
        if verified_user:
            st.session_state.user_info = verified_user
            st.session_state.logged_in = True
            if st.session_state.watched_list is None:
                sync_user_data_to_session(verified_user["email"])
            st.rerun()
        else:
            # 서명 불일치·만료·구버전 비서명 쿠키 제거
            try:
                cookie_manager.delete(user_key)
            except Exception:
                pass
    return False


run_auth_shield()

MAX_SAFE_PAGE = 200


# 6. API 호출 (캐싱)
@st.cache_data(ttl=3600)
def fetch_anime(
    page,
    sort,
    year=None,
    season=None,
    genres=None,
    ex_genres=None,
    search=None,
    ids=None,
    exclude_ids=None,
    include_adult=False,
    per_page=24,
    show_error=True,
    status=None,
):
    if page * per_page > 4800:
        return None

    media_fields = """
    id title { native romaji } coverImage { extraLarge large } averageScore popularity siteUrl season seasonYear trailer { id site } startDate { year month day } format episodes genres
    studios(isMain: true) { nodes { id name } }
    """

    if isinstance(sort, str):
        sort = [sort]

    base_vars = {"p": page, "sort": sort}
    if year:
        base_vars["y"] = year
    if season:
        base_vars["s"] = season
    if genres:
        base_vars["g"] = genres
    if ex_genres:
        base_vars["eg"] = ex_genres
    if search:
        base_vars["q"] = search
    if ids is not None:
        base_vars["ids"] = ids
    if exclude_ids is not None:
        base_vars["ex_ids"] = exclude_ids
    if status is not None:
        base_vars["status"] = status

    # include_adult=True일 때는 isAdult 인자를 생략해 단일 페이지네이션으로 일반+성인물을 정확히 조회
    adult_clause = "" if include_adult else ", isAdult: false"
    query = f"""
    query ($y: Int, $s: MediaSeason, $p: Int, $sort: [MediaSort], $g: [String], $eg: [String], $q: String, $ids: [Int], $ex_ids: [Int], $status: MediaStatus) {{
      Page(page: $p, perPage: {per_page}) {{
        pageInfo {{ lastPage hasNextPage }}
        media(id_in: $ids, id_not_in: $ex_ids, search: $q, season: $s, seasonYear: $y, type: ANIME, format_not: MUSIC, sort: $sort, genre_in: $g, genre_not_in: $eg, status: $status{adult_clause}) {{
          {media_fields}
        }}
      }}
    }}
    """

    try:
        data, errors = safe_anilist_request(query, base_vars)
        if errors:
            if show_error:
                st.error(f"API Error: {errors}")
            return None
        return data.get("Page")
    except Exception as e:
        if show_error:
            st.error(f"Fetch Error: {e}")
        return None


def fetch_random_anime(
    year=None,
    season=None,
    genres=None,
    ex_genres=None,
    search=None,
    ids=None,
    exclude_ids=None,
    include_adult=False,
    exclude_id_set=None,
):
    current_sort = "POPULARITY_DESC"
    per_page = 24

    first_page = fetch_anime(
        1,
        current_sort,
        year,
        season,
        genres,
        ex_genres,
        search,
        ids,
        exclude_ids,
        include_adult,
        per_page=1,
        show_error=False,
    )
    if not first_page or not first_page.get("media"):
        return None

    total_items = max(1, int(first_page["pageInfo"].get("lastPage", 1)))
    total_pages = min(max(1, (total_items + per_page - 1) // per_page), 4800 // per_page)

    for _attempt in range(10):
        random_p = random.randint(1, total_pages)
        result = fetch_anime(
            random_p,
            current_sort,
            year,
            season,
            genres,
            ex_genres,
            search,
            ids,
            exclude_ids,
            include_adult,
            per_page=per_page,
            show_error=False,
        )
        if result and result.get("media"):
            media_list = result["media"]
            if exclude_id_set:
                media_list = [m for m in media_list if m["id"] not in exclude_id_set]
            if media_list:
                random.shuffle(media_list)
                result["media"] = media_list
                return result

    return None


def _extract_media_year(meta):
    if not meta:
        return None
    y = meta.get("seasonYear")
    if not y:
        sd = meta.get("startDate") or {}
        y = sd.get("year") if isinstance(sd, dict) else None
    try:
        yi = int(y)
        return yi if yi >= 1950 else None
    except (TypeError, ValueError):
        return None


def _format_era_label(era_start):
    return f"{era_start}~{era_start + 4}년"


def rating_to_taste_weight(rating, count=1):
    """비선형 평점 가중치: 4점 이상은 점수 상승에 따라 기하급수 가중(+), 3~4점은 미미, 3점 미만은 큰 페널티(-)."""
    r = float(rating or 0.0)
    if r >= 4.0:
        # 4.0 -> +1.5, 4.5 -> +3.0, 5.0 -> +6.0 (+ 정주행 보너스)
        base = 1.5 * (2.0 ** ((r - 4.0) * 2.0))
        rewatch_bonus = 0.3 * min(max(int(count) - 1, 0), 3)
        return base + rewatch_bonus
    elif r >= 3.0:
        # 3.0 -> -0.10, 3.5 -> 0.00, 3.9 -> +0.08 (영향 최소화)
        return (r - 3.5) * 0.2
    else:
        # 2.5 -> -2.12, 2.0 -> -3.0, 1.0 -> -6.0, 0.5 -> -8.49
        return -(1.5 * (2.0 ** (3.0 - r)))


_GENERIC_TASTE_TAGS = {
    "Male Protagonist",
    "Female Protagonist",
    "Primarily Teen Cast",
    "Primarily Adult Cast",
    "Primarily Female Cast",
    "Primarily Male Cast",
    "Primarily Child Cast",
    "Ensemble Cast",
    "School",
    "School Club",
    "Urban",
    "Heterosexual",
    "Shounen",
    "Seinen",
    "Shoujo",
    "Josei",
    "Cute Girls Doing Cute Things",
    "Work",
    "Foreign",
    "Chibi",
    "Achronological Order",
}

_CORE_STAFF_ROLE_WEIGHTS = (
    ("chief director", 1.6),
    ("director", 1.5),
    ("series composition", 1.25),
    ("original creator", 1.15),
    ("script", 0.9),
)


def _staff_role_weight(role):
    rl = (role or "").strip().lower()
    if not rl or "assistant" in rl or "episode" in rl or "animation director" in rl or "sound" in rl or "art" in rl:
        return 0.0
    for kw, w in _CORE_STAFF_ROLE_WEIGHTS:
        if kw in rl:
            return w
    return 0.0


def _base_series_key(meta):
    """시리즈 중복 시드 선정을 막기 위한 기본 제목 정규화 키."""
    title_obj = meta.get("title") or {} if isinstance(meta, dict) else {}
    raw = (title_obj.get("romaji") or title_obj.get("native") or "").strip().lower()
    if not raw:
        return ""
    s = raw
    for sep in [":", "：", " - ", " – ", " — ", " / "]:
        if sep in s:
            left = s.split(sep, 1)[0].strip()
            if len(left) >= 4:
                s = left
                break
    for tok in [
        " 2nd season", " 3rd season", " 4th season", " 5th season",
        " season 2", " season 3", " season 4", " season 5",
        " part 2", " part 3", " cour 2", " final season",
        " ii", " iii", " iv", " v", " 2", " 3", " 4",
        "第2期", "第3期", "第4期", "第２期", "第３期", "第４期",
        "劇場版", "ova", "movie", "special",
    ]:
        if s.endswith(tok):
            s = s[: -len(tok)].strip()
    return "".join(ch for ch in s if ch.isalnum())


def _dedupe_by_series(items, limit):
    seen = set()
    out = []
    for entry in items:
        meta = entry[3]
        skey = _base_series_key(meta)
        if skey and skey in seen:
            continue
        if skey:
            seen.add(skey)
        out.append(entry)
        if len(out) >= limit:
            break
    return out


def _fit_ridge_taste_weights(watched_map, rated_items, neg_candidates, alpha=6.0):
    """내 평점/하차 데이터로 장르·제작사·연대 L2 정규화 Ridge 회귀 가중치 학습."""
    try:
        import numpy as np
    except Exception:
        return {}

    samples = []
    for _aid, rating, count, meta in rated_items:
        samples.append((meta, rating_to_taste_weight(rating, count)))
    for aid, eff_r, _cnt, meta in neg_candidates:
        if (watched_map.get(aid) or {}).get("status") == "dropped":
            samples.append((meta, min(-3.0, rating_to_taste_weight(eff_r, 1))))

    if len(samples) < 20:
        return {}

    # 2회 이상 등장한 피처만 사용해 1편짜리 희소 노이즈 방지
    feat_freq = {}
    sample_feats = []
    targets = []
    for meta, y_val in samples:
        feats = set()
        for g in meta.get("genres") or []:
            if g:
                feats.add(f"g:{g}")
        raw_studios = meta.get("studios") or []
        studio_nodes = raw_studios.get("nodes") or [] if isinstance(raw_studios, dict) else raw_studios
        for st_node in studio_nodes:
            if isinstance(st_node, dict) and st_node.get("name"):
                feats.add(f"s:{st_node['name']}")
        yr = _extract_media_year(meta)
        if yr is not None:
            feats.add(f"e:{(yr // 5) * 5}")
        if not feats:
            continue
        for fkey in feats:
            feat_freq[fkey] = feat_freq.get(fkey, 0) + 1
        sample_feats.append(feats)
        targets.append(float(y_val))

    vocab = sorted(k for k, c in feat_freq.items() if c >= 2)
    if len(vocab) < 3 or len(sample_feats) < 20:
        return {}
    f_idx = {k: i for i, k in enumerate(vocab)}
    n, d = len(sample_feats), len(vocab)
    X = np.zeros((n, d), dtype=np.float64)
    y = np.asarray(targets, dtype=np.float64)
    y = y - float(y.mean())
    for row_i, feats in enumerate(sample_feats):
        for fkey in feats:
            j = f_idx.get(fkey)
            if j is not None:
                X[row_i, j] = 1.0
    try:
        A = X.T @ X + alpha * np.eye(d, dtype=np.float64)
        b = X.T @ y
        w = np.linalg.solve(A, b)
    except Exception:
        return {}
    return {k: float(w[i]) for i, k in enumerate(vocab)}


def _mmr_rerank(scored_items, lambda_val=0.72, top_k=24):
    """MMR(Maximal Marginal Relevance) 리랭킹으로 정확도와 다양성 균형 확보."""
    if len(scored_items) <= 2:
        return scored_items[:top_k]

    def _feat_set(m):
        fs = set()
        for g in m.get("genres") or []:
            fs.add(f"g:{g}")
        for st in ((m.get("studios") or {}).get("nodes") or []):
            if st and st.get("name"):
                fs.add(f"s:{st['name']}")
        for tg in m.get("tags") or []:
            if not tg or tg.get("isMediaSpoiler") or tg.get("isGeneralSpoiler"):
                continue
            tn = tg.get("name")
            tr = int(tg.get("rank") or 0)
            if tn and tn not in _GENERIC_TASTE_TAGS and tr >= 60:
                fs.add(f"t:{tn}")
        yr = _extract_media_year(m)
        if yr is not None:
            fs.add(f"e:{(yr // 5) * 5}")
        return fs

    rels_raw = [float(sc) for sc, _m, _rsn in scored_items]
    r_min, r_max = min(rels_raw), max(rels_raw)
    r_span = (r_max - r_min) if (r_max - r_min) > 1e-6 else 1.0
    rels = [(r - r_min) / r_span for r in rels_raw]
    feats = [_feat_set(m) for _sc, m, _rsn in scored_items]

    remaining = list(range(len(scored_items)))
    selected = []

    # 1순위 작품은 순수 관련성 최고점 유지
    first = max(remaining, key=lambda idx: rels[idx])
    selected.append(first)
    remaining.remove(first)

    while remaining and len(selected) < top_k:
        best_idx = None
        best_mmr = -1e9
        for idx in remaining:
            fi = feats[idx]
            max_sim = 0.0
            if fi:
                for s_idx in selected:
                    fs = feats[s_idx]
                    if not fs:
                        continue
                    inter = len(fi & fs)
                    if inter > 0:
                        sim = inter / len(fi | fs)
                        if sim > max_sim:
                            max_sim = sim
            mmr = lambda_val * rels[idx] - (1.0 - lambda_val) * max_sim
            if mmr > best_mmr:
                best_mmr = mmr
                best_idx = idx
        if best_idx is None:
            break
        selected.append(best_idx)
        remaining.remove(best_idx)

    return [scored_items[idx] for idx in selected]


def compute_taste_profile(watched_map, meta_map):
    rated_items = []
    neg_candidates = []
    for aid, info in (watched_map or {}).items():
        status = info.get("status", "watched")
        meta = meta_map.get(aid)
        if not meta:
            continue
        rating = clamp_rating(info.get("rating", 0.0))
        count = sanitize_count(info.get("count", 1), min_val=1, default=1)
        if status == "watched":
            if rating <= 0:
                continue
            rated_items.append((aid, rating, count, meta))
            if rating < 3.0:
                neg_candidates.append((aid, rating, count, meta))
        elif status == "dropped":
            eff_r = rating if (0 < rating < 3.0) else 2.0
            neg_candidates.append((aid, eff_r, 1, meta))

    if not rated_items:
        return None

    mean_rating = sum(x[1] for x in rated_items) / len(rated_items)
    genre_weights = {}
    studio_weights = {}
    era_weights = {}
    pos_year_sum = 0.0
    pos_weight_sum = 0.0

    for _aid, rating, count, meta in rated_items:
        weight = rating_to_taste_weight(rating, count)
        for g in meta.get("genres") or []:
            genre_weights[g] = genre_weights.get(g, 0.0) + weight
        raw_studios = meta.get("studios") or []
        studio_nodes = raw_studios.get("nodes") or [] if isinstance(raw_studios, dict) else raw_studios
        for st_node in studio_nodes:
            if not isinstance(st_node, dict):
                continue
            st_name = st_node.get("name")
            if st_name:
                studio_weights[st_name] = studio_weights.get(st_name, 0.0) + weight
        yr = _extract_media_year(meta)
        if yr is not None:
            era = (yr // 5) * 5
            era_weights[era] = era_weights.get(era, 0.0) + weight
            if weight > 0:
                pos_year_sum += yr * weight
                pos_weight_sum += weight

    # 하차(dropped) 작품도 장르·제작사·연대 감점에 반영 (3점 미만이면 더 강하게 감점)
    for _aid, eff_r, _cnt, meta in neg_candidates:
        if (watched_map.get(_aid) or {}).get("status") != "dropped":
            continue
        d_weight = min(-3.0, rating_to_taste_weight(eff_r, 1))
        for g in meta.get("genres") or []:
            genre_weights[g] = genre_weights.get(g, 0.0) + d_weight
        raw_studios = meta.get("studios") or []
        studio_nodes = raw_studios.get("nodes") or [] if isinstance(raw_studios, dict) else raw_studios
        for st_node in studio_nodes:
            if not isinstance(st_node, dict):
                continue
            st_name = st_node.get("name")
            if st_name:
                studio_weights[st_name] = studio_weights.get(st_name, 0.0) + d_weight
        yr = _extract_media_year(meta)
        if yr is not None:
            era = (yr // 5) * 5
            era_weights[era] = era_weights.get(era, 0.0) + d_weight

    pref_year = (pos_year_sum / pos_weight_sum) if pos_weight_sum > 0 else None

    # 시드 후보 풀: 시리즈당 최고 평점 1작품씩 중복 제거 후 상위 40개 확대
    rated_items.sort(key=lambda x: (rating_to_taste_weight(x[1], x[2]), x[1], x[2]), reverse=True)
    high_rated = [x for x in rated_items if x[1] >= 4.0]
    base_pool = high_rated if len(high_rated) >= 6 else [x for x in rated_items if x[1] >= 3.0] or rated_items
    seed_pool = _dedupe_by_series(base_pool, 40)

    # 불호·하차 시드 풀: 가장 낮은 평점/하차작 시리즈 중복 제거 상위 6개 (태그·감독 감점용)
    neg_candidates.sort(key=lambda x: (x[1], x[2]))
    neg_seeds = _dedupe_by_series(neg_candidates, 6)

    top_genres = [
        g for g, w in sorted(genre_weights.items(), key=lambda kv: kv[1], reverse=True) if w > 0
    ][:5]
    top_studios = [
        s for s, w in sorted(studio_weights.items(), key=lambda kv: kv[1], reverse=True) if w > 0
    ][:5]
    top_eras = [
        _format_era_label(e)
        for e, w in sorted(era_weights.items(), key=lambda kv: kv[1], reverse=True)
        if w > 0
    ][:3]

    ridge_weights = _fit_ridge_taste_weights(watched_map, rated_items, neg_candidates, alpha=6.0)

    return {
        "mean_rating": round(mean_rating, 2),
        "genre_weights": genre_weights,
        "studio_weights": studio_weights,
        "era_weights": era_weights,
        "ridge_weights": ridge_weights,
        "pref_year": round(pref_year, 1) if pref_year is not None else None,
        "top_genres": top_genres,
        "top_studios": top_studios,
        "top_eras": top_eras,
        "top_tags": [],
        "seed_pool": seed_pool,
        "neg_seeds": neg_seeds,
        "seeds": seed_pool[:6],
    }


_SERIES_EXCLUDE_RELS = {
    "PREQUEL",
    "SEQUEL",
    "PARENT",
    "SIDE_STORY",
    "SPIN_OFF",
    "SUMMARY",
    "COMPILATION",
}
_TASTE_SERIES_FORMATS = {"TV", "ONA"}
_PREQUEL_WALK_FORMATS = {"TV", "ONA", "MOVIE", "OVA", "TV_SHORT"}


def _has_tracked_relation(media, exclude_set):
    """시청/보관/하차 목록과 시리즈로 연결된(속편·전편·외전 등) 작품인지 확인."""
    if not media or not exclude_set:
        return False
    edges = (media.get("relations") or {}).get("edges") or []
    for edge in edges:
        if not isinstance(edge, dict):
            continue
        if edge.get("relationType") not in _SERIES_EXCLUDE_RELS:
            continue
        node = edge.get("node") or {}
        if node.get("type") != "ANIME" or not node.get("id"):
            continue
        try:
            if int(node["id"]) in exclude_set:
                return True
        except (TypeError, ValueError):
            continue
    return False


def _get_prequel_id(media):
    """후보 작품에 ANIME 전편(PREQUEL)이 있으면 TV/ONA 우선으로 ID 반환."""
    edges = (media.get("relations") or {}).get("edges") or []
    tv_ona_ids = []
    other_ids = []
    for edge in edges:
        if not isinstance(edge, dict):
            continue
        if edge.get("relationType") != "PREQUEL":
            continue
        node = edge.get("node") or {}
        if node.get("type") != "ANIME" or not node.get("id"):
            continue
        fmt = node.get("format")
        if fmt not in _PREQUEL_WALK_FORMATS:
            continue
        try:
            nid = int(node["id"])
        except (TypeError, ValueError):
            continue
        if fmt in _TASTE_SERIES_FORMATS:
            tv_ona_ids.append(nid)
        else:
            other_ids.append(nid)
    if tv_ona_ids:
        return tv_ona_ids[0]
    if other_ids:
        return other_ids[0]
    return None


def _is_valid_taste_candidate(media, exclude_set, include_adult):
    if not media or not media.get("id"):
        return False
    if media.get("status") == "NOT_YET_RELEASED":
        return False
    if media.get("format") not in _TASTE_SERIES_FORMATS:
        return False
    if not include_adult and media.get("isAdult"):
        return False
    ep = media.get("episodes")
    if ep is not None:
        try:
            if int(ep) < 2:
                return False
        except (TypeError, ValueError):
            pass
    cid = int(media["id"])
    if cid in exclude_set:
        return False
    if _has_tracked_relation(media, exclude_set):
        return False
    return True


@st.cache_resource
def _get_global_taste_cache():
    """취향 추천용 전역 캐시 (시드 추천·태그·스태프·장르 보강·전편 노드 캐시)."""
    return {
        "lock": threading.Lock(),
        "seeds": {},      # seed_id -> (ts, block_dict)
        "nodes": {},      # media_id -> (ts, media_dict)
        "genres": {},     # (genres_tuple, page, include_adult) -> (ts, media_list)
    }


_TASTE_CACHE_TTL = 3600 * 6  # 6시간


def _fetch_seed_blocks_batched(seed_ids, media_fields, include_recs=True):
    """이미 캐시된 시드는 즉시 반환하고, 없는 시드만 단일 GraphQL alias 쿼리로 조회."""
    cache = _get_global_taste_cache()
    now_ts = time.time()
    result = {}
    missing = []
    with cache["lock"]:
        for sid in seed_ids:
            isi = int(sid)
            entry = cache["seeds"].get(isi)
            if entry and (now_ts - entry[0] < _TASTE_CACHE_TTL):
                blk = entry[1]
                # 스태프/추천 필드가 이미 들어있는 캐시만 재사용
                if "staff" in blk and (not include_recs or "recommendations" in blk):
                    result[isi] = blk
                    continue
            missing.append(isi)

    if missing:
        alias_parts = []
        for idx, sid in enumerate(missing):
            recs_part = (
                f"""
                  recommendations(sort: RATING_DESC, perPage: 12) {{
                    nodes {{
                      rating
                      mediaRecommendation {{
                        {media_fields}
                      }}
                    }}
                  }}
                """
                if include_recs
                else ""
            )
            alias_parts.append(
                f"""
                m{idx}: Media(id: {sid}, type: ANIME) {{
                  tags {{ name rank isMediaSpoiler isGeneralSpoiler }}
                  staff(sort: RELEVANCE, perPage: 8) {{
                    edges {{
                      role
                      node {{ id name {{ full native }} }}
                    }}
                  }}
                  {recs_part}
                }}
                """
            )
        rec_query = "query {" + "\n".join(alias_parts) + "}"
        rec_data, _err = safe_anilist_request(rec_query, {})
        if rec_data:
            with cache["lock"]:
                for idx, sid in enumerate(missing):
                    blk = rec_data.get(f"m{idx}") or {}
                    cache["seeds"][sid] = (now_ts, blk)
                    result[sid] = blk
    return result


def _fetch_genre_fallback_cached(genres_tuple, page, include_adult, media_fields):
    cache = _get_global_taste_cache()
    now_ts = time.time()
    ckey = (tuple(genres_tuple), int(page), bool(include_adult))
    with cache["lock"]:
        entry = cache["genres"].get(ckey)
        if entry and (now_ts - entry[0] < _TASTE_CACHE_TTL):
            return entry[1]

    g_query = f"""
    query ($p: Int, $g: [String]) {{
      Page(page: $p, perPage: 50) {{
        media(type: ANIME, format_in: [TV, ONA], sort: SCORE_DESC, genre_in: $g, status_not: NOT_YET_RELEASED{"" if include_adult else ", isAdult: false"}) {{
          {media_fields}
        }}
      }}
    }}
    """
    g_data, _gerr = safe_anilist_request(g_query, {"p": int(page), "g": list(genres_tuple)})
    items = ((g_data or {}).get("Page") or {}).get("media") or []
    with cache["lock"]:
        cache["genres"][ckey] = (now_ts, items)
    return items


def _fetch_nodes_batched_cached(media_ids, media_fields):
    """전편 체인 조회용 배치 + 전역 캐시."""
    if not media_ids:
        return {}
    cache = _get_global_taste_cache()
    now_ts = time.time()
    result = {}
    missing = []
    with cache["lock"]:
        for mid in sorted(set(int(x) for x in media_ids)):
            entry = cache["nodes"].get(mid)
            if entry and (now_ts - entry[0] < _TASTE_CACHE_TTL):
                result[mid] = entry[1]
            else:
                missing.append(mid)

    if missing:
        for i in range(0, len(missing), 25):
            chunk = missing[i : i + 25]
            parts = [
                f"p{idx}: Media(id: {mid}, type: ANIME) {{ {media_fields} }}"
                for idx, mid in enumerate(chunk)
            ]
            q = "query {" + "\n".join(parts) + "}"
            data, _err = safe_anilist_request(q, {})
            if data:
                with cache["lock"]:
                    for idx, mid in enumerate(chunk):
                        blk = data.get(f"p{idx}")
                        if blk and blk.get("id"):
                            cache["nodes"][mid] = (now_ts, blk)
                            result[mid] = blk
    return result


def _resolve_series_roots(scored_candidates, exclude_set, include_adult, media_fields, max_results):
    """속편이 추천 후보에 올라온 경우 전편(PREQUEL) 체인을 따라가 시리즈 첫 TV/ONA 작품으로 치환하고 중복 제거."""
    if not scored_candidates:
        return []

    working = scored_candidates[: max(max_results * 2, 48)]
    node_cache = {int(m["id"]): m for _sc, m, _rsn in working if m.get("id")}
    current_map = {int(m["id"]): int(m["id"]) for _sc, m, _rsn in working if m.get("id")}
    blocked = set()

    tcache = _get_global_taste_cache()
    now_ts = time.time()
    with tcache["lock"]:
        for mid, mobj in node_cache.items():
            if mid not in tcache["nodes"]:
                tcache["nodes"][mid] = (now_ts, mobj)

    for _hop in range(3):
        need_fetch = []
        for orig_id, cur_id in list(current_map.items()):
            if orig_id in blocked:
                continue
            cur_media = node_cache.get(cur_id)
            if not cur_media:
                blocked.add(orig_id)
                continue
            if cur_id in exclude_set or _has_tracked_relation(cur_media, exclude_set):
                blocked.add(orig_id)
                continue
            pq_id = _get_prequel_id(cur_media)
            if pq_id is None:
                continue
            if pq_id in exclude_set:
                blocked.add(orig_id)
                continue
            if pq_id not in node_cache:
                need_fetch.append(pq_id)
            else:
                current_map[orig_id] = pq_id

        if need_fetch:
            fetched = _fetch_nodes_batched_cached(need_fetch, media_fields)
            node_cache.update(fetched)
            for orig_id, cur_id in list(current_map.items()):
                if orig_id in blocked:
                    continue
                cur_media = node_cache.get(cur_id)
                if not cur_media:
                    blocked.add(orig_id)
                    continue
                pq_id = _get_prequel_id(cur_media)
                if pq_id is not None:
                    if pq_id in exclude_set or pq_id not in node_cache:
                        blocked.add(orig_id)
                    else:
                        current_map[orig_id] = pq_id
        else:
            if all(
                orig_id in blocked or _get_prequel_id(node_cache.get(cur_id)) is None
                for orig_id, cur_id in current_map.items()
            ):
                break

    best_by_root = {}
    for score, orig_m, rsn in working:
        orig_id = int(orig_m["id"])
        if orig_id in blocked:
            continue
        root_id = current_map.get(orig_id, orig_id)
        root_m = node_cache.get(root_id)
        if not root_m:
            continue
        if not _is_valid_taste_candidate(root_m, exclude_set, include_adult):
            continue
        pq_id = _get_prequel_id(root_m)
        if pq_id is not None:
            pq_m = node_cache.get(pq_id)
            if pq_m and pq_m.get("format") in _TASTE_SERIES_FORMATS:
                continue
        prev = best_by_root.get(root_id)
        if prev is None or score > prev[0]:
            best_by_root[root_id] = (score, root_m, rsn)

    resolved = sorted(best_by_root.values(), key=lambda x: x[0], reverse=True)
    return resolved


def _short_title(media_or_meta, max_len=12):
    t_obj = (media_or_meta or {}).get("title") or {}
    t = (t_obj.get("native") or t_obj.get("romaji") or "").strip()
    if len(t) > max_len:
        return t[: max_len - 1] + "…"
    return t


def fetch_taste_recommendations(
    watched_map,
    include_adult=False,
    max_results=24,
    shuffle_seeds=False,
    skip_ids=None,
):
    if not watched_map:
        return None, []
    watched_ids = [
        aid for aid, info in watched_map.items() if info.get("status", "watched") == "watched"
    ]
    dropped_ids = [
        aid for aid, info in watched_map.items() if info.get("status") == "dropped"
    ]
    if len(watched_ids) < 3:
        return None, []

    meta_map = get_watched_metadata(watched_ids + dropped_ids)
    profile = compute_taste_profile(watched_map, meta_map)
    if not profile or not profile["seed_pool"]:
        return None, []

    seed_pool = profile["seed_pool"]
    if shuffle_seeds and len(seed_pool) > 6:
        selected_seeds = random.sample(seed_pool, 6)
    else:
        selected_seeds = seed_pool[:6]
    profile["seeds"] = selected_seeds
    neg_seeds = profile.get("neg_seeds") or []

    exclude_set = set(watched_map.keys())
    skip_set = set(skip_ids or [])
    candidates = {}
    collab_scores = {}
    best_seed_hit = {}  # cid -> (bonus, seed_short_title)
    tag_weights = {}
    tag_doc_freq = {}
    staff_weights = {}
    staff_names = {}

    media_fields = """
    id title { native romaji } coverImage { extraLarge large } averageScore popularity siteUrl season seasonYear trailer { id site } startDate { year month day } format episodes genres isAdult status
    studios(isMain: true) { nodes { id name } }
    tags { name rank isMediaSpoiler isGeneralSpoiler }
    staff(sort: RELEVANCE, perPage: 8) { edges { role node { id name { full native } } } }
    relations { edges { relationType node { id type format status } } }
    """

    pos_blocks = _fetch_seed_blocks_batched(
        [sid for sid, _r, _c, _m in selected_seeds],
        media_fields,
        include_recs=True,
    )
    neg_blocks = (
        _fetch_seed_blocks_batched(
            [sid for sid, _r, _c, _m in neg_seeds],
            media_fields,
            include_recs=False,
        )
        if neg_seeds
        else {}
    )

    total_docs = max(1, len(selected_seeds) + len(neg_seeds))

    # 긍정 시드: 협업 후보 + 태그/스태프 가중치 누적
    for seed_id, seed_rating, seed_cnt, seed_meta in selected_seeds:
        block = pos_blocks.get(int(seed_id)) or {}
        seed_w = max(0.1, rating_to_taste_weight(seed_rating, seed_cnt))
        s_title = _short_title(seed_meta)

        seen_tags_in_doc = set()
        for tg in block.get("tags") or []:
            if not tg or tg.get("isMediaSpoiler") or tg.get("isGeneralSpoiler"):
                continue
            t_name = tg.get("name")
            t_rank = int(tg.get("rank") or 0)
            if t_name and t_name not in _GENERIC_TASTE_TAGS and t_rank >= 55:
                tag_weights[t_name] = tag_weights.get(t_name, 0.0) + seed_w * (t_rank / 100.0)
                if t_name not in seen_tags_in_doc:
                    tag_doc_freq[t_name] = tag_doc_freq.get(t_name, 0) + 1
                    seen_tags_in_doc.add(t_name)

        for edge in ((block.get("staff") or {}).get("edges") or []):
            rw = _staff_role_weight((edge or {}).get("role"))
            if rw <= 0:
                continue
            snode = (edge or {}).get("node") or {}
            sid_staff = snode.get("id")
            if not sid_staff:
                continue
            staff_weights[sid_staff] = staff_weights.get(sid_staff, 0.0) + seed_w * rw
            nm = (snode.get("name") or {}).get("native") or (snode.get("name") or {}).get("full") or ""
            if nm:
                staff_names[sid_staff] = nm

        nodes = (block.get("recommendations") or {}).get("nodes") or []
        for node in nodes:
            m = (node or {}).get("mediaRecommendation")
            if not _is_valid_taste_candidate(m, exclude_set, include_adult):
                continue
            cid = int(m["id"])
            rec_rating = float(node.get("rating") or 0)
            bonus = (seed_w * 0.5) + min(max(rec_rating, 0.0), 100.0) * 0.03
            collab_scores[cid] = collab_scores.get(cid, 0.0) + bonus
            prev_hit = best_seed_hit.get(cid)
            if s_title and (prev_hit is None or bonus > prev_hit[0]):
                best_seed_hit[cid] = (bonus, s_title)
            if cid not in candidates:
                candidates[cid] = m

    # 부정 시드(3점 미만 / 하차): 태그·감독/각본가 가중치 차감
    for seed_id, eff_rating, _cnt, _meta in neg_seeds:
        block = neg_blocks.get(int(seed_id)) or {}
        neg_w = min(-2.0, rating_to_taste_weight(eff_rating, 1))
        seen_tags_in_doc = set()
        for tg in block.get("tags") or []:
            if not tg or tg.get("isMediaSpoiler") or tg.get("isGeneralSpoiler"):
                continue
            t_name = tg.get("name")
            t_rank = int(tg.get("rank") or 0)
            if t_name and t_name not in _GENERIC_TASTE_TAGS and t_rank >= 55:
                tag_weights[t_name] = tag_weights.get(t_name, 0.0) + neg_w * (t_rank / 100.0) * 0.85
                if t_name not in seen_tags_in_doc:
                    tag_doc_freq[t_name] = tag_doc_freq.get(t_name, 0) + 1
                    seen_tags_in_doc.add(t_name)
        for edge in ((block.get("staff") or {}).get("edges") or []):
            rw = _staff_role_weight((edge or {}).get("role"))
            if rw <= 0:
                continue
            snode = (edge or {}).get("node") or {}
            sid_staff = snode.get("id")
            if sid_staff:
                staff_weights[sid_staff] = staff_weights.get(sid_staff, 0.0) + neg_w * rw * 0.7

    # IDF 감쇠 적용: 여러 작품에 흔히 붙는 태그보다 변별력 높은 태그 가중치 강화
    for t_name in list(tag_weights.keys()):
        df = tag_doc_freq.get(t_name, 1)
        idf = math.log((total_docs + 1.0) / (df + 1.0)) + 0.6
        tag_weights[t_name] *= idf

    top_tags = [
        t for t, w in sorted(tag_weights.items(), key=lambda kv: kv[1], reverse=True) if w > 0
    ][:6]
    profile["top_tags"] = top_tags

    # 2) 콘텐츠 기반 보강: 신선한 후보가 부족할 때만 선호 상위 장르 고평점 TV/ONA 시리즈 보강 (캐시 적용)
    fresh_count = sum(1 for cid in candidates if cid not in skip_set)
    if fresh_count < (max_results + 8) and profile["top_genres"]:
        g_page = random.randint(1, 3) if shuffle_seeds else 1
        g_items = _fetch_genre_fallback_cached(
            tuple(profile["top_genres"][:2]),
            g_page,
            include_adult,
            media_fields,
        )
        for m in g_items:
            if not _is_valid_taste_candidate(m, exclude_set, include_adult):
                continue
            cid = int(m["id"])
            if cid not in candidates:
                candidates[cid] = m

    # 3) 종합 점수 계산 (협업 추천 + 장르 + 제작사 + 핵심 스태프 + IDF 세부 태그 + 방영 연도/연대 + 커뮤니티 평점)
    gw = profile["genre_weights"]
    sw = profile["studio_weights"]
    ew = profile.get("era_weights") or {}
    rw_map = profile.get("ridge_weights") or {}
    max_rw = max((abs(v) for v in rw_map.values()), default=1.0) or 1.0
    pref_year = profile.get("pref_year")
    max_gw = max((abs(v) for v in gw.values()), default=1.0) or 1.0
    max_sw = max((abs(v) for v in sw.values()), default=1.0) or 1.0
    max_ew = max((abs(v) for v in ew.values()), default=1.0) or 1.0
    max_tw = max((abs(v) for v in tag_weights.values()), default=1.0) or 1.0
    max_stf = max((abs(v) for v in staff_weights.values()), default=1.0) or 1.0

    scored = []
    for cid, m in candidates.items():
        if not _is_valid_taste_candidate(m, exclude_set, include_adult):
            continue
        g_score = sum(gw.get(g, 0.0) / max_gw for g in (m.get("genres") or []))
        st_names = [s.get("name") for s in ((m.get("studios") or {}).get("nodes") or []) if s.get("name")]
        s_score = sum(1.5 * (sw.get(sn, 0.0) / max_sw) for sn in st_names)

        stf_score = 0.0
        best_staff_name = ""
        best_staff_contrib = 0.0
        for edge in ((m.get("staff") or {}).get("edges") or []):
            rw = _staff_role_weight((edge or {}).get("role"))
            if rw <= 0:
                continue
            snode = (edge or {}).get("node") or {}
            sid_staff = snode.get("id")
            if sid_staff in staff_weights:
                contrib = 1.6 * (staff_weights[sid_staff] / max_stf) * rw
                stf_score += contrib
                if contrib > best_staff_contrib:
                    best_staff_contrib = contrib
                    best_staff_name = (
                        staff_names.get(sid_staff)
                        or (snode.get("name") or {}).get("native")
                        or (snode.get("name") or {}).get("full")
                        or ""
                    )

        t_score = 0.0
        best_tag_name = ""
        best_tag_contrib = 0.0
        for tg in m.get("tags") or []:
            if not tg or tg.get("isMediaSpoiler") or tg.get("isGeneralSpoiler"):
                continue
            t_name = tg.get("name")
            t_rank = int(tg.get("rank") or 0)
            if t_name in tag_weights and t_name not in _GENERIC_TASTE_TAGS and t_rank >= 55:
                contrib = 1.3 * (tag_weights[t_name] / max_tw) * (t_rank / 100.0)
                t_score += contrib
                if contrib > best_tag_contrib:
                    best_tag_contrib = contrib
                    best_tag_name = t_name

        y_score = 0.0
        cand_yr = _extract_media_year(m)
        if cand_yr is not None:
            era = (cand_yr // 5) * 5
            y_score += 0.8 * (ew.get(era, 0.0) / max_ew)
            if pref_year is not None:
                dist = abs(cand_yr - pref_year)
                prox = math.exp(-0.5 * ((dist / 4.5) ** 2))
                y_score += 0.6 * (prox - 0.5)

        # Ridge 회귀 학습 가중치 보정 (장르·제작사·연대 상관관계 및 표본 희소성 보정)
        ridge_score = 0.0
        if rw_map:
            r_sum = 0.0
            for g in m.get("genres") or []:
                r_sum += rw_map.get(f"g:{g}", 0.0)
            for sn in st_names:
                r_sum += rw_map.get(f"s:{sn}", 0.0)
            if cand_yr is not None:
                r_sum += rw_map.get(f"e:{(cand_yr // 5) * 5}", 0.0)
            ridge_score = 1.4 * (r_sum / max_rw)

        avg_s = float(m.get("averageScore") or 70)
        q_score = (avg_s - 70.0) * 0.05

        # 세렌디피티(인기도 편향 완화): 고평점이면서 덜 알려진 숨은 명작에 가점
        pop = float(m.get("popularity") or 50000)
        pop_log = math.log10(max(pop, 100.0))
        quality_factor = max(0.0, min(1.0, (avg_s - 68.0) / 18.0))
        serendipity_score = max(-0.55, min(0.65, quality_factor * (4.8 - pop_log) * 0.45))

        seen_penalty = -5.0 if (skip_set and cid in skip_set) else 0.0
        total_score = (
            collab_scores.get(cid, 0.0)
            + g_score
            + s_score
            + stf_score
            + t_score
            + y_score
            + ridge_score
            + q_score
            + serendipity_score
            + seen_penalty
        )

        # 카드용 한 줄 추천 이유 생성
        seed_hit = best_seed_hit.get(cid)
        if seed_hit and seed_hit[1]:
            reason_txt = f"✨ {seed_hit[1]} 유사"
        elif best_staff_name and best_staff_contrib > 0.25:
            reason_txt = f"🎬 {best_staff_name}"
        elif best_tag_name and best_tag_contrib > 0.2:
            reason_txt = f"🏷️ {best_tag_name}"
        elif st_names and sw.get(st_names[0], 0.0) > 0:
            reason_txt = f"🏢 {st_names[0]}"
        elif m.get("genres"):
            reason_txt = f"🎯 {m['genres'][0]}"
        else:
            reason_txt = ""

        scored.append((total_score, m, reason_txt))

    scored.sort(key=lambda x: x[0], reverse=True)
    # 4) 속편/파생작을 시리즈 첫 TV/ONA 작품으로 치환 + 중복 제거
    resolved = _resolve_series_roots(scored, exclude_set, include_adult, media_fields, max_results)
    if skip_set:
        fresh = [item for item in resolved if int(item[1]["id"]) not in skip_set]
        seen = [item for item in resolved if int(item[1]["id"]) in skip_set]
        # 신선한 후보들 안에서 MMR 다양성 리랭킹 수행
        reranked_fresh = _mmr_rerank(fresh, lambda_val=0.72, top_k=max_results)
        need_more = max(0, max_results - len(reranked_fresh))
        top_triples = reranked_fresh + (_mmr_rerank(seen, lambda_val=0.72, top_k=need_more) if need_more > 0 else [])
    else:
        top_triples = _mmr_rerank(resolved, lambda_val=0.72, top_k=max_results)

    reasons = {int(m["id"]): rsn for _sc, m, rsn in top_triples if m.get("id") and rsn}
    profile["reasons"] = reasons
    return profile, [m for _sc, m, _rsn in top_triples]

def save_watched_entry(a_id, u_score, u_comment, u_count, status, watch_history=None):
    now_dt = datetime.now()
    clean_count = sanitize_count(u_count, min_val=1 if status == "watched" else 0, default=1)
    existing = (st.session_state.watched_list or {}).get(a_id, {})
    prev_status = existing.get("status")
    prev_count = sanitize_count(existing.get("count", 0), min_val=0, default=0)

    if watch_history is not None:
        new_hist = sorted([dt for dt in (parse_watch_dt(x) for x in watch_history) if dt])
    elif status == "watched":
        prev_hist = get_watch_history_list(existing) if prev_status == "watched" else []
        if not prev_hist:
            new_hist = [now_dt]
        elif clean_count > prev_count:
            new_hist = list(prev_hist) + [now_dt] * (clean_count - prev_count)
        else:
            new_hist = list(prev_hist)
    else:
        new_hist = None

    effective_at = new_hist[-1] if new_hist else now_dt
    hist_to_store = new_hist if new_hist is not None else None

    if update_db(
        a_id,
        "add",
        u_score,
        u_comment,
        clean_count,
        status=status,
        at_dt=effective_at,
        watch_history=hist_to_store,
    ):
        if st.session_state.watched_list is None:
            st.session_state.watched_list = {}
        entry = {
            "id": int(a_id),
            "at": effective_at,
            "rating": clamp_rating(u_score),
            "comment": str(u_comment or ""),
            "count": clean_count,
            "status": status,
        }
        if hist_to_store is not None:
            entry["watch_history"] = hist_to_store
        st.session_state.watched_list[a_id] = entry
        st.session_state.action_cnt += 1
        st.rerun()


def delete_watched_entry(a_id):
    if update_db(a_id, "remove"):
        if st.session_state.watched_list is not None:
            st.session_state.watched_list.pop(a_id, None)
        st.session_state.action_cnt += 1
        st.rerun()


def queue_filter_update(**updates):
    st.session_state.pending_filter_updates = updates
    st.rerun()


# --- 통합 모달 팝업 대화상자 ---
@st.dialog("🎬 작품 상세 및 관리", width="large")
def show_anime_modal_dialog(anime):
    a_id = anime["id"]
    title = anime["title"]["native"] or anime["title"]["romaji"]

    tab_record, tab_overview, tab_characters, tab_watch = st.tabs(
        [
            "Record (기록 & 평점)",
            "Overview (개요)",
            "Characters (성우/등장인물)",
            "Watch (시청 플랫폼)",
        ]
    )

    with tab_record:
        if not st.session_state.logged_in:
            st.info("🔒 시청 기록과 평점을 남기려면 구글 로그인이 필요합니다.")
            auth_url = get_or_create_google_auth_url()
            if auth_url:
                st.markdown(
                    f'<a href="{safe_text(auth_url)}" target="_blank" class="google-login-btn">구글 로그인</a>',
                    unsafe_allow_html=True,
                )
        else:
            ac = st.session_state.action_cnt
            current_watched = st.session_state.watched_list or {}
            is_w = a_id in current_watched
            w_data = current_watched.get(a_id, {}) if is_w else {}
            status = w_data.get("status", "watched")

            if is_w and status == "watched":
                st.markdown("##### ✍️ 시청 기록 수정")
                u_score = st.slider(
                    "내 평점",
                    0.0,
                    5.0,
                    clamp_rating(w_data.get("rating", 5.0)),
                    0.1,
                    format="%.1f",
                    key=f"dlg_score_edit_{a_id}_{ac}",
                )
                safe_count = sanitize_count(w_data.get("count", 1), min_val=1, default=1)
                u_count = st.number_input(
                    "시청 횟수",
                    min_value=1,
                    value=safe_count,
                    step=1,
                    key=f"dlg_count_edit_{a_id}_{ac}",
                )
                u_comment = st.text_area(
                    "코멘트",
                    value=w_data.get("comment", ""),
                    placeholder="짧은 감상평을 남겨주세요",
                    key=f"dlg_comm_edit_{a_id}_{ac}",
                )

                with st.container(key=f"mobile_2col_dlg_watch_edit_{a_id}_{ac}"):
                    we1, we2 = st.columns(2)
                    with we1:
                        if st.button("업데이트", key=f"dlg_btn_update_{a_id}_{ac}", use_container_width=True, type="primary"):
                            save_watched_entry(a_id, u_score, u_comment, u_count, "watched")
                    with we2:
                        if st.button("🔄 정주행 +1회", key=f"dlg_btn_rewatch_{a_id}_{ac}", use_container_width=True):
                            curr_hist = get_watch_history_list(w_data)
                            new_hist = list(curr_hist) + [datetime.now()]
                            save_watched_entry(
                                a_id,
                                u_score,
                                u_comment,
                                max(safe_count + 1, len(new_hist)),
                                "watched",
                                watch_history=new_hist,
                            )

                hist_list = get_watch_history_list(w_data)
                with st.expander(f"📅 시청 이력 ({len(hist_list)}건)"):
                    if hist_list:
                        for h_idx, h_dt in enumerate(hist_list):
                            hc1, hc2 = st.columns([4, 1], vertical_alignment="center")
                            with hc1:
                                st.caption(f"{h_idx + 1}회차 · {h_dt.strftime('%Y-%m-%d %H:%M')}")
                            with hc2:
                                if len(hist_list) > 1 and st.button(
                                    "✕",
                                    key=f"dlg_del_hist_{a_id}_{ac}_{h_idx}",
                                    help="이 시청 기록 삭제",
                                ):
                                    trimmed = [x for idx, x in enumerate(hist_list) if idx != h_idx]
                                    save_watched_entry(
                                        a_id,
                                        u_score,
                                        u_comment,
                                        max(1, len(trimmed)),
                                        "watched",
                                        watch_history=trimmed,
                                    )
                    else:
                        st.caption("저장된 시청 시각이 없습니다.")

                st.divider()
                if st.button("시청 기록 삭제", key=f"dlg_btn_delete_{a_id}_{ac}", use_container_width=True):
                    delete_watched_entry(a_id)

            elif is_w and status in ("wish", "dropped"):
                status_kr = "보관(볼 작품)" if status == "wish" else "하차 작품"
                st.markdown(f"##### 📌 현재 상태: {status_kr}")
                init_count = sanitize_count(w_data.get("count", 0), min_val=0, default=0)
                init_score = clamp_rating(w_data.get("rating", 0.0), default=0.0)
                u_score = st.slider(
                    "내 평점",
                    0.0,
                    5.0,
                    init_score,
                    0.1,
                    format="%.1f",
                    key=f"dlg_score_wish_to_w_{a_id}_{ac}",
                )
                u_count = st.number_input(
                    "시청 횟수 / 마지막 화수",
                    min_value=0,
                    value=init_count,
                    step=1,
                    key=f"dlg_count_wish_to_w_{a_id}_{ac}",
                )
                u_comment = st.text_area(
                    "코멘트",
                    value=w_data.get("comment", ""),
                    placeholder="짧은 감상평을 남겨주세요",
                    key=f"dlg_comm_wish_to_w_{a_id}_{ac}",
                )

                if st.button(
                    "시청 완료로 기록",
                    key=f"dlg_btn_wish_to_w_{a_id}_{ac}",
                    use_container_width=True,
                    type="primary",
                ):
                    final_watch_count = max(1, int(u_count))
                    save_watched_entry(a_id, u_score, u_comment, final_watch_count, "watched")

                with st.container(key=f"mobile_2col_dlg_upd_{a_id}_{ac}"):
                    bu1, bu2 = st.columns(2)
                    with bu1:
                        if status == "wish":
                            if st.button("하차로 변경", key=f"dlg_btn_wish_to_drop_{a_id}_{ac}", use_container_width=True):
                                save_watched_entry(a_id, 0.0, u_comment, u_count, "dropped")
                        else:
                            if st.button("보관으로 변경", key=f"dlg_btn_drop_to_wish_{a_id}_{ac}", use_container_width=True):
                                save_watched_entry(a_id, 0.0, u_comment, u_count, "wish")

                    with bu2:
                        if st.button("기록 업데이트", key=f"dlg_btn_comm_update_{a_id}_{ac}", use_container_width=True):
                            save_watched_entry(a_id, w_data.get("rating", 0.0), u_comment, u_count, status)

                st.divider()
                del_label = "보관 취소" if status == "wish" else "하차 취소"
                if st.button(del_label, key=f"dlg_btn_wish_del_{a_id}_{ac}", use_container_width=True):
                    delete_watched_entry(a_id)

            else:
                st.markdown("##### ➕ 새로운 시청 기록 남기기")
                u_score = st.slider(
                    "내 평점",
                    0.0,
                    5.0,
                    5.0,
                    0.1,
                    format="%.1f",
                    key=f"dlg_score_new_{a_id}_{ac}",
                )
                u_count = st.number_input(
                    "시청 횟수 / 마지막 화수",
                    min_value=1,
                    value=1,
                    step=1,
                    key=f"dlg_count_new_{a_id}_{ac}",
                )
                u_comment = st.text_area(
                    "코멘트",
                    placeholder="짧은 감상평을 남겨주세요",
                    key=f"comm_new_{a_id}_{ac}",
                )

                if st.button("시청 완료 저장", key=f"dlg_btn_save_{a_id}_{ac}", use_container_width=True, type="primary"):
                    save_watched_entry(a_id, u_score, u_comment, u_count, "watched")

                with st.container(key=f"mobile_2col_dlg_new_{a_id}_{ac}"):
                    bw1, bw2 = st.columns(2)
                    with bw1:
                        if st.button("보관(볼 작품)", key=f"dlg_btn_wish_{a_id}_{ac}", use_container_width=True):
                            save_watched_entry(a_id, 0.0, u_comment, u_count, "wish")
                    with bw2:
                        if st.button("하차", key=f"dlg_btn_drop_{a_id}_{ac}", use_container_width=True):
                            save_watched_entry(a_id, 0.0, u_comment, u_count, "dropped")

    with tab_overview:
        st.markdown(f"#### {safe_text(title)}")

        studios = anime.get("studios", {}).get("nodes", [])
        if studios:
            st.markdown("**🏢 제작사 (클릭 시 제작사 작품 검색)**")
            st_cols = st.columns(4)
            for idx, st_item in enumerate(studios):
                st_name = st_item.get("name")
                if st_name:
                    with st_cols[idx % 4]:
                        if st.button(
                            f"🏢 {st_name}",
                            key=f"dlg_studio_btn_{a_id}_{st_item.get('id', idx)}",
                            use_container_width=True,
                        ):
                            queue_filter_update(clear_all=True, studio=st_name)
            st.write("")

        genres = [g for g in anime.get("genres", []) if g != "Hentai"]
        if genres:
            st.markdown("**🏷️ 장르 선택 (클릭 시 필터 추가)**")
            g_cols = st.columns(4)
            for idx, g in enumerate(genres):
                ko_g = KO_GENRE_MAP.get(g, g)
                with g_cols[idx % 4]:
                    if st.button(ko_g, key=f"dlg_g_btn_{a_id}_{g}", use_container_width=True):
                        current_g = [x for x in st.query_params.get("genres", "").split(",") if x in GENRE_KO_TO_EN]
                        if ko_g not in current_g:
                            current_g.append(ko_g)
                            queue_filter_update(genres=current_g)
            st.write("")

        c_link1, c_link2 = st.columns(2)
        with c_link1:
            st.link_button("🌐 AniList 페이지 바로가기", anime["siteUrl"], use_container_width=True)
        with c_link2:
            if st.button("🔍 이 작품 제목으로 검색하기", key=f"dlg_btn_search_{a_id}", use_container_width=True, type="primary"):
                st.session_state.pending_title_search = title
                st.rerun()

    with tab_characters:
        with st.spinner("캐릭터 및 성우 정보를 불러오는 중..."):
            char_edges = fetch_anime_characters(a_id)

        if not char_edges:
            st.info("등록된 등장인물 및 성우 정보가 없습니다.")
        else:
            st.caption("💡 성우 버튼을 클릭하면 해당 성우의 다른 출연작들을 검색합니다.")
            for row_start in range(0, len(char_edges), 3):
                row_cols = st.columns(3)
                for col_idx, edge in enumerate(char_edges[row_start : row_start + 3]):
                    idx = row_start + col_idx
                    char_node = edge.get("node", {})
                    char_name = (
                        char_node.get("name", {}).get("native")
                        or char_node.get("name", {}).get("full")
                        or "Unknown"
                    )
                    char_img = char_node.get("image", {}).get("medium") or NO_IMG_SMALL
                    role = edge.get("role", "Main")
                    role_label = "Main" if role == "MAIN" else "Supporting"

                    vas = edge.get("voiceActors", [])
                    va = vas[0] if vas else None
                    va_full_name = va.get("name", {}).get("full", "") if va else ""
                    va_native_name = va.get("name", {}).get("native", "") if va else ""
                    va_img = va.get("image", {}).get("medium") if va else NO_IMG_SMALL
                    va_lang = va.get("languageV2", "Japanese") if va else ""

                    with row_cols[col_idx]:
                        st.markdown(
                            f"""
                        <div class="char-card">
                            <div class="char-side">
                                <img src="{safe_text(char_img)}" class="char-img" />
                                <div class="char-meta">
                                    <div class="char-name" title="{safe_text(char_name)}">{safe_text(char_name)}</div>
                                    <div class="char-sub">{safe_text(role_label)}</div>
                                </div>
                            </div>
                            <div class="va-side">
                                <div class="va-meta">
                                    <div class="char-sub">{safe_text(va_lang)}</div>
                                    <div class="char-sub" style="font-weight:600; color:var(--text-color);" title="{safe_text(va_native_name)}">{safe_text(va_native_name)}</div>
                                </div>
                                <img src="{safe_text(va_img)}" class="va-img" />
                            </div>
                        </div>
                        """,
                            unsafe_allow_html=True,
                        )

                        if va_full_name:
                            if st.button(f"🎙️ {va_full_name}", key=f"btn_filter_va_{a_id}_{idx}", use_container_width=True):
                                queue_filter_update(clear_all=True, va=va_full_name)
                        st.write("")

    with tab_watch:
        st.markdown("**📺 플랫폼 검색 바로가기**")
        encoded_title = urllib.parse.quote(title)
        all_plat_map = dict(DEFAULT_PLATFORMS, **st.session_state.custom_platforms)
        active_plats = [
            p
            for p in st.session_state.selected_platforms
            if p in all_plat_map and is_valid_platform_url(all_plat_map[p])
        ]

        if active_plats:
            p_cols = st.columns(2)
            for idx, p_name in enumerate(active_plats):
                target_template = all_plat_map[p_name]
                target_url = target_template.replace("{query}", encoded_title)
                with p_cols[idx % 2]:
                    st.link_button(f"🌐 {p_name}에서 검색", target_url, use_container_width=True)
        else:
            st.caption("선택된 플랫폼이 없습니다. 사이드바 설정(⚙️)에서 플랫폼을 추가하세요.")


def apply_pending_updates_before_widgets():
    if st.session_state.pending_nav_snapshot is not None:
        snap = st.session_state.pending_nav_snapshot
        st.session_state.pending_nav_snapshot = None

        for key in ["q", "va", "char", "studio", "year", "season", "genres", "ex_genres", "watch", "adult", "sort", "tab"]:
            if key in st.query_params:
                del st.query_params[key]

        if snap.get("va"):
            s_type, s_val = "성우", snap["va"]
            st.query_params["va"] = s_val
        elif snap.get("char"):
            s_type, s_val = "캐릭터", snap["char"]
            st.query_params["char"] = s_val
        elif snap.get("studio"):
            s_type, s_val = "제작사", snap["studio"]
            st.query_params["studio"] = s_val
        else:
            s_type, s_val = "제목", snap.get("q", "")
            if s_val:
                st.query_params["q"] = s_val

        st.session_state.search_type_select = s_type
        st.session_state.unified_search_input = s_val
        st.session_state.prev_unified_search = (s_type, s_val)

        y_val = snap.get("year", "전체")
        st.session_state.year_filter = y_val
        if y_val != "전체":
            st.query_params["year"] = str(y_val)

        season_val = snap.get("season", "전체")
        st.session_state.season_filter = season_val
        if season_val != "전체":
            st.query_params["season"] = season_val

        g_list = list(snap.get("genres", []))
        st.session_state.genre_filter = g_list
        if g_list:
            st.query_params["genres"] = ",".join(g_list)

        eg_list = list(snap.get("ex_genres", []))
        st.session_state.ex_genre_filter = eg_list
        if eg_list:
            st.query_params["ex_genres"] = ",".join(eg_list)

        w_val = snap.get("watch", "전체")
        st.session_state.watch_filter = w_val
        if st.session_state.logged_in and w_val != "전체":
            st.query_params["watch"] = w_val

        adult_val = bool(snap.get("adult", False))
        st.session_state.adult_filter = adult_val
        if adult_val:
            st.query_params["adult"] = "true"

        sort_val = snap.get("sort", "트렌딩순")
        st.session_state.sort_by = sort_val
        st.session_state.sort_selector = sort_val
        if sort_val != "트렌딩순":
            st.query_params["sort"] = sort_val

        tab_val = snap.get("tab", "all")
        mode_val = snap.get("mode", "normal")
        if mode_val == "taste":
            st.session_state.is_taste_mode = True
            st.session_state.is_random_mode = False
            st.session_state.release_tab = "all"
            st.query_params["tab"] = "taste"
        elif mode_val == "random":
            st.session_state.is_random_mode = True
            st.session_state.is_taste_mode = False
            st.session_state.release_tab = "all"
            st.query_params["tab"] = "random"
        else:
            st.session_state.is_random_mode = False
            st.session_state.is_taste_mode = False
            if tab_val in ("upcoming", "announced"):
                st.session_state.release_tab = tab_val
                st.query_params["tab"] = tab_val
            else:
                st.session_state.release_tab = "all"

        st.session_state.all_media = []
        st.session_state.page = 1
        st.session_state.api_page = 1
        st.session_state.has_next = True
        st.session_state.random_media = None
        st.session_state.upcoming_cursor = _get_initial_upcoming_cursor()
        st.session_state.upcoming_seasons_done = 0
        st.session_state.upcoming_empty_streak = 0
        st.session_state.pending_scroll_top = True
        st.session_state.scroll_top_nonce += 1
        st.session_state.last_filters = None
        return

    if st.session_state.pending_title_search is not None:
        picked_title = st.session_state.pending_title_search
        st.session_state.pending_title_search = None
        for p in ["va", "char", "studio", "tab"]:
            if p in st.query_params:
                del st.query_params[p]
        st.session_state.release_tab = "all"
        st.session_state.pending_scroll_top = True
        st.session_state.scroll_top_nonce += 1
        st.query_params["q"] = picked_title
        st.session_state.search_type_select = "제목"
        st.session_state.unified_search_input = picked_title
        st.session_state.prev_unified_search = ("제목", picked_title)
        st.session_state.all_media = []
        st.session_state.page = 1
        st.session_state.api_page = 1
        st.session_state.has_next = True
        st.session_state.is_random_mode = False
        st.session_state.random_media = None
        st.session_state.is_taste_mode = False
        st.session_state.taste_media = []
        st.session_state.taste_profile = None
        st.session_state.taste_reasons = {}
        st.session_state.taste_seen_ids = set()
        st.session_state.pending_scroll_top = True
        st.session_state.scroll_top_nonce += 1

    pending = st.session_state.pending_filter_updates
    if pending:
        st.session_state.pending_filter_updates = None
        if pending.get("clear_all"):
            for key in ["q", "va", "char", "studio", "year", "season", "genres", "ex_genres", "watch"]:
                if key in st.query_params:
                    del st.query_params[key]
            st.session_state.year_filter = "전체"
            st.session_state.season_filter = "전체"
            st.session_state.genre_filter = []
            st.session_state.ex_genre_filter = []
            st.session_state.watch_filter = "전체"
            st.session_state.unified_search_input = ""
            st.session_state.search_type_select = "제목"
            st.session_state.prev_unified_search = ("제목", "")

        if "va" in pending:
            st.query_params["va"] = pending["va"]
            st.session_state.search_type_select = "성우"
            st.session_state.unified_search_input = pending["va"]
            st.session_state.prev_unified_search = ("성우", pending["va"])
        if "studio" in pending:
            st.query_params["studio"] = pending["studio"]
            st.session_state.search_type_select = "제작사"
            st.session_state.unified_search_input = pending["studio"]
            st.session_state.prev_unified_search = ("제작사", pending["studio"])
        if "genres" in pending:
            g_list = [g for g in pending["genres"] if g in GENRE_KO_TO_EN]
            if g_list:
                st.query_params["genres"] = ",".join(g_list)
            elif "genres" in st.query_params:
                del st.query_params["genres"]
            st.session_state.genre_filter = g_list
        if "year" in pending:
            y_val = pending["year"]
            if y_val == "전체":
                if "year" in st.query_params:
                    del st.query_params["year"]
                st.session_state.year_filter = "전체"
            else:
                st.query_params["year"] = str(y_val)
                st.session_state.year_filter = int(y_val)
        if "season" in pending:
            s_val = pending["season"]
            if s_val in SEASON_LABELS:
                if s_val == "전체":
                    if "season" in st.query_params:
                        del st.query_params["season"]
                else:
                    st.query_params["season"] = s_val
                st.session_state.season_filter = s_val
        if "watch" in pending:
            w_val = pending["watch"]
            if w_val in WATCH_OPTIONS:
                if w_val == "전체":
                    if "watch" in st.query_params:
                        del st.query_params["watch"]
                else:
                    st.query_params["watch"] = w_val
                st.session_state.watch_filter = w_val

        st.session_state.all_media = []
        st.session_state.page = 1
        st.session_state.api_page = 1
        st.session_state.has_next = True
        st.session_state.is_random_mode = False
        st.session_state.random_media = None


# 5. 사이드바 UI
with st.sidebar:
    st.header("👤 계정")
    if not st.session_state.logged_in:
        auth_url = get_or_create_google_auth_url()
        if auth_url:
            st.markdown(
                f'<a href="{safe_text(auth_url)}" target="_blank" class="google-login-btn">구글 로그인</a>',
                unsafe_allow_html=True,
            )
    else:
        st.success(f"**{safe_text(st.session_state.user_info.get('name'))}**님")

        current_watched = st.session_state.watched_list or {}
        watched_count = len(current_watched)

        if "stats_cache" not in st.session_state:
            st.session_state.stats_cache = {"hash": None, "data": None}

        current_hash = hash(
            (
                "v4",
                frozenset(
                    (
                        k,
                        v.get("status", "watched"),
                        float(v.get("rating", 0)),
                        int(v.get("count", 1)),
                    )
                    for k, v in current_watched.items()
                ),
            )
        )

        if st.session_state.stats_cache["hash"] != current_hash:
            if watched_count > 0:
                stats_pbar = st.empty()
                with st.spinner("통계 분석 중..."):
                    actually_watched = {
                        k: v for k, v in current_watched.items() if v.get("status", "watched") == "watched"
                    }
                    watched_count_stats = len(actually_watched)

                    if watched_count_stats > 0:
                        avg_score = (
                            sum(v.get("rating", 0) for v in actually_watched.values()) / watched_count_stats
                        )
                        watched_ids = [int(aid) for aid in actually_watched.keys()]
                        meta_map = get_watched_metadata(watched_ids, p_bar_container=stats_pbar)
                        stats_pbar.empty()

                        total_minutes = 0
                        genre_stats = {}

                        parent = {aid: aid for aid in watched_ids}

                        def find(i):
                            if parent[i] == i:
                                return i
                            parent[i] = find(parent[i])
                            return parent[i]

                        def union(i, j):
                            root_i = find(i)
                            root_j = find(j)
                            if root_i != root_j:
                                parent[root_i] = root_j

                        related_to_watched = {}
                        valid_rel_types = ["PREQUEL", "SEQUEL", "PARENT", "SUMMARY"]

                        for aid in watched_ids:
                            meta = meta_map.get(aid)
                            if not meta:
                                continue
                            related_to_watched.setdefault(aid, set()).add(aid)
                            for edge in meta.get("relations", []):
                                rel_id = edge["node"]["id"]
                                if edge["relationType"] in valid_rel_types:
                                    related_to_watched.setdefault(rel_id, set()).add(aid)

                        for _rel_id, aids in related_to_watched.items():
                            aids_list = list(aids)
                            for i in range(len(aids_list) - 1):
                                union(aids_list[i], aids_list[i + 1])

                        series_count = len(set(find(aid) for aid in watched_ids))

                        total_episodes = 0
                        quarterly_stats = {}
                        for aid, info in actually_watched.items():
                            meta = meta_map.get(aid)
                            rating = info.get("rating", 0)
                            if meta:
                                count = info.get("count", 1)
                                eps = meta.get("episodes") or 0
                                total_episodes += eps * count
                                total_minutes += eps * (meta.get("duration") or 0) * count

                                y = meta.get("seasonYear")
                                s = meta.get("season")
                                if y:
                                    q_key = (int(y), s)
                                    if q_key not in quarterly_stats:
                                        quarterly_stats[q_key] = [0.0, 0]
                                    quarterly_stats[q_key][0] += rating
                                    quarterly_stats[q_key][1] += 1

                                for g in meta.get("genres", []):
                                    if g == "Hentai":
                                        continue
                                    ko_g = KO_GENRE_MAP.get(g, g)
                                    if ko_g not in genre_stats:
                                        genre_stats[ko_g] = [0.0, 0]
                                    genre_stats[ko_g][0] += rating
                                    genre_stats[ko_g][1] += 1

                        sorted_genres = sorted(genre_stats.items(), key=lambda x: x[1][1], reverse=True)

                        st.session_state.stats_cache = {
                            "hash": current_hash,
                            "data": {
                                "avg_score": avg_score,
                                "series_count": series_count,
                                "total_episodes": total_episodes,
                                "total_minutes": total_minutes,
                                "sorted_genres": sorted_genres,
                                "watched_count_stats": watched_count_stats,
                                "quarterly_stats": quarterly_stats,
                            },
                        }
                    else:
                        st.session_state.stats_cache = {
                            "hash": current_hash,
                            "data": {
                                "avg_score": 0,
                                "series_count": 0,
                                "total_episodes": 0,
                                "total_minutes": 0,
                                "sorted_genres": [],
                                "watched_count_stats": 0,
                                "quarterly_stats": {},
                            },
                        }
            else:
                st.session_state.stats_cache = {
                    "hash": current_hash,
                    "data": {
                        "avg_score": 0,
                        "series_count": 0,
                        "total_episodes": 0,
                        "total_minutes": 0,
                        "sorted_genres": [],
                        "watched_count_stats": 0,
                        "quarterly_stats": {},
                    },
                }

        stats = st.session_state.stats_cache["data"] or {
            "avg_score": 0,
            "series_count": 0,
            "total_episodes": 0,
            "total_minutes": 0,
            "sorted_genres": [],
            "watched_count_stats": 0,
            "quarterly_stats": {},
        }
        avg_score = stats["avg_score"]
        series_count = stats["series_count"]
        total_episodes = stats.get("total_episodes", 0)
        total_minutes = stats["total_minutes"]
        sorted_genres = stats["sorted_genres"]
        watched_count_display = stats.get("watched_count_stats", 0)
        quarterly_stats = stats.get("quarterly_stats", {})

        st.write("<div style='height: 10px;'></div>", unsafe_allow_html=True)
        col_title, col_opt = st.columns([3, 1])
        with col_title:
            st.markdown(
                '<div style="font-size: 0.9rem; font-weight: bold; margin-top: 5px;">📊 나의 아카이브 현황</div>',
                unsafe_allow_html=True,
            )
        with col_opt:
            with st.popover("⚙️", help="설정"):
                st.markdown("##### ⚙️ 환경 설정")

                st.caption("📱 화면 표시")
                with st.container(key="mobile_2col_opt_grid"):
                    opt_c1, opt_c2 = st.columns([1.15, 1], vertical_alignment="center")
                    with opt_c1:
                        st.markdown('<div style="font-size:0.88rem;">모바일 열 수</div>', unsafe_allow_html=True)
                    with opt_c2:
                        m_cols_label = st.radio(
                            "모바일 열 수",
                            ["1열", "2열"],
                            index=0 if st.session_state.mobile_cols == 1 else 1,
                            horizontal=True,
                            key="mobile_cols_radio",
                            label_visibility="collapsed",
                        )
                        new_m_cols = 1 if m_cols_label == "1열" else 2
                        if new_m_cols != st.session_state.mobile_cols:
                            st.session_state.mobile_cols = new_m_cols
                            update_user_setting("mobile_cols", new_m_cols)
                            st.rerun()

                show_comm = st.toggle(
                    "내 후기 표시",
                    value=st.session_state.show_comments,
                    key="show_comments_toggle",
                )
                if show_comm != st.session_state.show_comments:
                    st.session_state.show_comments = show_comm
                    update_user_setting("show_comments", show_comm)
                    st.rerun()

                st.divider()

                st.caption("⏱️ 통계 표시")
                with st.container(key="mobile_2col_opt_time"):
                    tu_c1, tu_c2 = st.columns([1.15, 1], vertical_alignment="center")
                    with tu_c1:
                        st.markdown('<div style="font-size:0.88rem;">시청 시간 단위</div>', unsafe_allow_html=True)
                    with tu_c2:
                        t_unit = st.selectbox(
                            "시간 단위",
                            ["일", "시간", "분", "초"],
                            index=["일", "시간", "분", "초"].index(st.session_state.time_unit),
                            key="time_unit_selector",
                            label_visibility="collapsed",
                        )
                        if t_unit != st.session_state.time_unit:
                            st.session_state.time_unit = t_unit
                            update_user_setting("time_unit", t_unit)

                st.divider()

                st.caption("📺 시청 플랫폼")
                all_plat_map = dict(DEFAULT_PLATFORMS, **st.session_state.custom_platforms)
                chosen_plats = st.multiselect(
                    "표시할 플랫폼 선택",
                    options=list(all_plat_map.keys()),
                    default=[p for p in st.session_state.selected_platforms if p in all_plat_map],
                    key="platform_multiselect",
                    label_visibility="collapsed",
                )
                if chosen_plats != st.session_state.selected_platforms:
                    st.session_state.selected_platforms = chosen_plats
                    update_user_setting("selected_platforms", chosen_plats)
                    st.rerun()

                with st.expander("➕ 새 플랫폼 직접 추가"):
                    c_name = st.text_input("플랫폼 이름", placeholder="예: 넷플릭스", key="new_plat_name")
                    c_url = st.text_input(
                        "검색 URL ({query} 포함)",
                        placeholder="https://example.com/search?q={query}",
                        key="new_plat_url",
                    )

                    if st.button("플랫폼 추가", use_container_width=True):
                        if c_name.strip() and is_valid_platform_url(c_url):
                            clean_name = c_name.strip()
                            clean_url = c_url.strip()
                            st.session_state.custom_platforms[clean_name] = clean_url
                            if clean_name not in st.session_state.selected_platforms:
                                st.session_state.selected_platforms.append(clean_name)
                            update_user_setting("custom_platforms", st.session_state.custom_platforms)
                            update_user_setting("selected_platforms", st.session_state.selected_platforms)
                            st.toast(f"✅ '{clean_name}' 플랫폼이 추가되었습니다.")
                            st.rerun()
                        else:
                            st.error("이름과 `http://` 또는 `https://`로 시작하며 `{query}`가 포함된 URL을 입력해주세요.")

        if st.session_state.time_unit == "일":
            total_time_str = f"{total_minutes / 1440:.1f}일"
        elif st.session_state.time_unit == "시간":
            total_time_str = f"{total_minutes / 60:.1f}시간"
        elif st.session_state.time_unit == "분":
            total_time_str = f"{total_minutes:,}분"
        elif st.session_state.time_unit == "초":
            total_time_str = f"{total_minutes * 60:,}초"
        else:
            total_time_str = f"{total_minutes / 60:.1f}시간"

        st.markdown(
            f"""
        <div style="background: rgba(76, 175, 80, 0.1); padding: 15px; border-radius: 12px; border: 1px solid rgba(76, 175, 80, 0.2); margin-bottom: 15px;">
            <div style="display: flex; justify-content: space-around; align-items: center; text-align: center; margin-bottom: 15px;">
                <div>
                    <div style="font-size: 1.2rem; font-weight: bold; color: #4CAF50;">{watched_count_display}</div>
                    <div style="font-size: 0.65rem; color: var(--secondary-text-color);">시청 작품</div>
                </div>
                <div style="border-left: 1px solid rgba(76, 175, 80, 0.2); height: 25px;"></div>
                <div>
                    <div style="font-size: 1.2rem; font-weight: bold; color: #2E7D32;">{series_count}</div>
                    <div style="font-size: 0.65rem; color: var(--secondary-text-color);">시리즈</div>
                </div>
                <div style="border-left: 1px solid rgba(76, 175, 80, 0.2); height: 25px;"></div>
                <div>
                    <div style="font-size: 1.2rem; font-weight: bold; color: #2E7D32;">{total_episodes}</div>
                    <div style="font-size: 0.65rem; color: var(--secondary-text-color);">시청 화수</div>
                </div>
            </div>
            <div style="border-top: 1px dashed rgba(76, 175, 80, 0.2); padding-top: 15px; display: flex; justify-content: space-around; align-items: center; text-align: center;">
                <div style="flex: 1;">
                    <div style="font-size: 1.1rem; font-weight: bold; color: #4CAF50;">{safe_text(total_time_str)}</div>
                    <div style="font-size: 0.65rem; color: var(--secondary-text-color);">총 시청 시간</div>
                </div>
                <div style="border-left: 1px solid rgba(76, 175, 80, 0.2); height: 25px;"></div>
                <div style="flex: 1;">
                    <div style="font-size: 1.1rem; font-weight: bold; color: #f39c12;">{avg_score:.2f}</div>
                    <div style="font-size: 0.65rem; color: var(--secondary-text-color);">평균 평점</div>
                </div>
            </div>
        </div>
        """,
            unsafe_allow_html=True,
        )

        with st.expander("📊 장르별 상세 분석"):
            if watched_count > 0:
                for g_name, g_data in sorted_genres:
                    g_avg = g_data[0] / g_data[1]
                    g_count = g_data[1]
                    st.markdown(
                        f"""
                    <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; padding-bottom: 4px; border-bottom: 1px solid #eee;">
                        <span style="font-weight: 600; font-size: 0.9rem;">{safe_text(g_name)}</span>
                        <div style="text-align: right;">
                            <span style="color: #2e7d32; font-size: 0.85rem; font-weight: bold;">{g_count}작품</span>
                            <span style="color: #f39c12; font-size: 0.85rem; margin-left: 8px;">★ {g_avg:.2f}</span>
                        </div>
                    </div>
                    """,
                        unsafe_allow_html=True,
                    )
            else:
                st.caption("데이터가 없습니다.")

        with st.expander("📅 분기별 시청 통계"):
            if quarterly_stats:
                years_sorted = sorted(set(y for y, _s in quarterly_stats.keys()), reverse=True)
                for y in years_sorted:
                    year_total = sum(
                        (d[1] if isinstance(d, (list, tuple)) else d)
                        for (yr, _s), d in quarterly_stats.items()
                        if yr == y
                    )
                    with st.expander(f"{y}년 ({year_total}작품)"):
                        for s_val, s_lab in [
                            ("WINTER", "1분기"),
                            ("SPRING", "2분기"),
                            ("SUMMER", "3분기"),
                            ("FALL", "4분기"),
                        ]:
                            q_data = quarterly_stats.get((y, s_val))
                            if q_data and isinstance(q_data, (list, tuple)):
                                r_sum, count = q_data
                                q_avg = r_sum / count
                                st.markdown(
                                    f"""
                                <div style="display: flex; justify-content: space-between; align-items: center; padding-bottom: 4px; border-bottom: 1px solid #eee;">
                                    <div style="flex: 0 0 auto;">
                                        <span style="font-weight: 600; font-size: 0.9rem;">{safe_text(s_lab)}</span>
                                    </div>
                                    <div class="q-stat-text" style="text-align: right;">
                                        <span style="color: #2e7d32; font-size: 0.85rem; font-weight: bold;">{count}작품</span>
                                        <span style="color: #f39c12; font-size: 0.85rem; margin-left: 8px;">★ {q_avg:.2f}</span>
                                    </div>
                                </div>
                                """,
                                    unsafe_allow_html=True,
                                )

                                if st.button(
                                    f"선택: {s_lab}",
                                    key=f"q_filter_btn_{y}_{s_val}",
                                    use_container_width=True,
                                ):
                                    updates = {"year": y, "season": s_lab}
                                    if st.session_state.logged_in:
                                        updates["watch"] = "본 작품만"
                                    queue_filter_update(**updates)
            else:
                st.caption("시청 완료 데이터가 없습니다.")

        with st.expander("💾 데이터 내보내기/가져오기"):
            if watched_count > 0:
                if st.button("📦 내보낼 데이터 준비하기", use_container_width=True):
                    with st.spinner("작품 정보를 불러오는 중..."):
                        watched_ids = list(current_watched.keys())
                        meta_map = get_watched_metadata(watched_ids)

                        export_dict = {}
                        csv_buf = io.StringIO()
                        csv_writer = csv.writer(csv_buf)
                        csv_writer.writerow(["ID", "제목", "상태", "평점", "횟수/화수", "최근시청일", "전체시청이력", "코멘트"])

                        for aid, info in current_watched.items():
                            meta = meta_map.get(aid, {})
                            t_info = meta.get("title") or {"native": "Unknown", "romaji": "Unknown"}
                            title_str = t_info.get("native") or t_info.get("romaji") or "Unknown"
                            at_val = info.get("at")
                            at_iso = at_val.isoformat() if hasattr(at_val, "isoformat") else (str(at_val) if at_val else None)
                            hist_list = get_watch_history_list(info)
                            hist_isos = [h.isoformat() for h in hist_list]
                            hist_display = " / ".join(h.strftime("%Y-%m-%d %H:%M") for h in hist_list)
                            st_val = info.get("status", "watched")
                            rating_val = clamp_rating(info.get("rating", 5.0))
                            count_val = info.get("count", 1)
                            comment_val = info.get("comment", "")

                            export_dict[str(aid)] = {
                                "title": t_info,
                                "rating": rating_val,
                                "comment": comment_val,
                                "count": count_val,
                                "status": st_val,
                                "at": at_iso,
                                "watch_history": hist_isos,
                            }
                            csv_writer.writerow([
                                aid,
                                title_str,
                                st_val,
                                rating_val,
                                count_val,
                                format_watch_dt(at_val),
                                hist_display,
                                comment_val,
                            ])

                        json_str = json.dumps(export_dict, ensure_ascii=False, indent=2)
                        csv_bytes = csv_buf.getvalue().encode("utf-8-sig")
                        today_tag = datetime.now().strftime("%Y%m%d")
                        st.download_button(
                            label="📥 JSON 다운로드",
                            data=json_str,
                            file_name=f"anime_archive_{today_tag}.json",
                            mime="application/json",
                            use_container_width=True,
                        )
                        st.download_button(
                            label="📊 CSV 다운로드 (엑셀용)",
                            data=csv_bytes,
                            file_name=f"anime_archive_{today_tag}.csv",
                            mime="text/csv",
                            use_container_width=True,
                        )
            else:
                st.caption("내보낼 데이터가 없습니다.")

            st.divider()

            uploaded_file = st.file_uploader(
                "JSON 파일 가져오기",
                type=["json"],
                help="기존에 내보낸 JSON 파일을 업로드하세요.",
            )
            if uploaded_file:
                try:
                    import_data = json.load(uploaded_file)
                    if not isinstance(import_data, dict):
                        st.error("올바른 JSON 객체 형식이 아닙니다.")
                    elif st.button("🚀 데이터 병합 및 업로드", use_container_width=True, type="primary"):
                        existing_map = normalize_watched_map(st.session_state.watched_list)
                        valid_data = {}
                        for k, v in import_data.items():
                            if not isinstance(v, dict):
                                continue
                            try:
                                aid = int(k)
                            except (TypeError, ValueError):
                                continue
                            status_val = v.get("status", "watched")
                            if status_val not in ("watched", "wish", "dropped"):
                                status_val = "watched"
                            min_count = 1 if status_val == "watched" else 0
                            preserved_at = v.get("at") or (existing_map.get(aid) or {}).get("at") or datetime.now()
                            imp_hist = None
                            if isinstance(v.get("watch_history"), list):
                                parsed_hist = [dt for dt in (parse_watch_dt(x) for x in v["watch_history"]) if dt]
                                if parsed_hist:
                                    imp_hist = sorted(parsed_hist)
                            valid_data[aid] = {
                                "id": aid,
                                "at": imp_hist[-1] if imp_hist else preserved_at,
                                "rating": clamp_rating(
                                    v.get("rating", 5.0 if status_val == "watched" else 0.0)
                                ),
                                "comment": str(v.get("comment", "") or ""),
                                "count": sanitize_count(
                                    v.get("count", min_count), min_val=min_count, default=min_count
                                ),
                                "status": status_val,
                                **({"watch_history": imp_hist} if imp_hist else {}),
                            }

                        if valid_data:
                            merged_map = dict(existing_map)
                            merged_map.update(valid_data)
                            if batch_update_db(merged_map):
                                st.session_state.watched_list = normalize_watched_map(merged_map)
                                st.success(f"✅ {len(valid_data)}개의 데이터를 성공적으로 가져왔습니다!")
                                st.rerun()
                        else:
                            st.error("가져올 수 있는 유효한 데이터가 없습니다.")
                except Exception as e:
                    st.error(f"파일 처리 오류: {e}")

        with st.container(key="mobile_2col_sync_logout"):
            sc1, sc2 = st.columns(2)
            with sc1:
                if st.button("🔄 동기화", use_container_width=True, help="서버에서 시청 기록을 다시 불러옵니다."):
                    with st.spinner("불러오는 중..."):
                        try:
                            load_user_data_from_db.clear()
                            user_email = st.session_state.user_info.get("email")
                            sync_user_data_to_session(user_email)
                            st.toast("✅ 동기화 완료!")
                            st.rerun()
                        except Exception as e:
                            st.error(f"동기화 오류: {str(e)}")
            with sc2:
                if st.button("로그아웃", use_container_width=True):
                    st.query_params["logout"] = "true"
                    cookie_name = "anime_user_session"
                    try:
                        cookie_manager.delete(cookie_name)
                    except Exception:
                        pass

                    st.session_state.logged_in = False
                    st.session_state.user_info = None
                    st.session_state.watched_list = {}
                    st.session_state.logout_clicked = True
                    st.session_state.pop("google_auth_url", None)
                    st.session_state.pop("code_verifier", None)

                    st.success("로그아웃 되었습니다.")
                    st.rerun()

    st.divider()
    st.header("🔍 검색 및 필터")

    # 위젯 렌더링 전에 대기 중인 검색/필터 변경 사항을 세션 상태 및 URL에 일괄 반영
    apply_pending_updates_before_widgets()

    def reset_all_filters():
        for key in ["q", "va", "char", "studio", "year", "season", "genres", "ex_genres", "watch", "sort", "tab"]:
            if key in st.query_params:
                del st.query_params[key]

        st.session_state.unified_search_input = ""
        st.session_state.search_type_select = "제목"
        st.session_state.prev_unified_search = ("제목", "")
        st.session_state.year_filter = "전체"
        st.session_state.season_filter = "전체"
        st.session_state.genre_filter = []
        st.session_state.ex_genre_filter = []
        st.session_state.watch_filter = "전체"
        st.session_state.sort_by = "트렌딩순"
        st.session_state.sort_selector = "트렌딩순"
        st.session_state.release_tab = "all"

        st.session_state.all_media = []
        st.session_state.page = 1
        st.session_state.api_page = 1
        st.session_state.has_next = True
        st.session_state.is_random_mode = False
        st.session_state.random_media = None
        st.session_state.is_taste_mode = False
        st.session_state.taste_media = []
        st.session_state.taste_profile = None
        st.session_state.taste_reasons = {}
        st.session_state.taste_seen_ids = set()
        st.session_state.upcoming_cursor = _get_initial_upcoming_cursor()
        st.session_state.upcoming_seasons_done = 0
        st.session_state.upcoming_empty_streak = 0
        st.session_state.pending_scroll_top = True
        st.session_state.scroll_top_nonce += 1

    search_q = st.query_params.get("q", "")
    search_va = st.query_params.get("va", "")
    search_char = st.query_params.get("char", "")
    search_studio = st.query_params.get("studio", "")

    if search_va:
        active_type = "성우"
        active_query = search_va
    elif search_char:
        active_type = "캐릭터"
        active_query = search_char
    elif search_studio:
        active_type = "제작사"
        active_query = search_studio
    else:
        active_type = st.session_state.get("search_type_select", "제목")
        active_query = search_q

    if "prev_unified_search" not in st.session_state:
        # 새로고침 시 URL 쿼리 파라미터(q/va/char/studio)를 입력 위젯에 즉시 복원
        st.session_state.unified_search_input = active_query
        st.session_state.search_type_select = active_type
        st.session_state.prev_unified_search = (active_type, active_query)
    elif (active_type, active_query) != st.session_state.prev_unified_search:
        st.session_state.unified_search_input = active_query
        st.session_state.search_type_select = active_type
        st.session_state.prev_unified_search = (active_type, active_query)

    typed_query = st.text_input(
        "검색",
        placeholder=PLACEHOLDER_MAP.get(active_type, "검색어 입력"),
        key="unified_search_input",
        label_visibility="collapsed",
    )

    if st.session_state.get("search_type_select") not in SEARCH_TYPES:
        st.session_state.search_type_select = active_type if active_type in SEARCH_TYPES else "제목"
    selected_type = st.selectbox(
        "검색 대상",
        SEARCH_TYPES,
        key="search_type_select",
        label_visibility="collapsed",
    )



    if (selected_type, typed_query) != (active_type, active_query):
        for p in ["q", "va", "char", "studio"]:
            if p in st.query_params:
                del st.query_params[p]
        if typed_query:
            st.query_params[TYPE_PARAM_MAP[selected_type]] = typed_query
        st.session_state.prev_unified_search = (selected_type, typed_query)
        st.session_state.all_media = []
        st.session_state.page = 1
        st.session_state.api_page = 1
        st.session_state.has_next = True
        st.session_state.is_random_mode = False
        st.session_state.random_media = None
        st.rerun()

    new_search = typed_query if selected_type == "제목" else ""
    new_va_search = typed_query if selected_type == "성우" else ""
    new_char_search = typed_query if selected_type == "캐릭터" else ""
    new_studio_search = typed_query if selected_type == "제작사" else ""

    st.divider()

    years = ["전체"] + list(range(datetime.now().year, 1989, -1))
    if "year_filter" not in st.session_state:
        url_year = st.query_params.get("year", "전체")
        st.session_state.year_filter = (
            int(url_year) if url_year.isdigit() and int(url_year) in years else "전체"
        )
    s_year_val = st.selectbox("년도", years, key="year_filter")
    s_year = s_year_val if s_year_val != "전체" else None

    if s_year_val != "전체" and st.query_params.get("year") != str(s_year_val):
        st.query_params["year"] = str(s_year_val)
    elif s_year_val == "전체" and "year" in st.query_params:
        del st.query_params["year"]

    if "season_filter" not in st.session_state:
        url_season = st.query_params.get("season", "전체")
        st.session_state.season_filter = url_season if url_season in SEASON_LABELS else "전체"
    s_season_label = st.selectbox("분기", SEASON_LABELS, key="season_filter")
    s_season = SEASON_MAP[s_season_label]

    if s_season_label != "전체" and st.query_params.get("season") != s_season_label:
        st.query_params["season"] = s_season_label
    elif s_season_label == "전체" and "season" in st.query_params:
        del st.query_params["season"]

    if "genre_filter" not in st.session_state:
        st.session_state.genre_filter = [
            g for g in st.query_params.get("genres", "").split(",") if g in GENRE_KO_TO_EN
        ]

    selected_genres = st.multiselect("포함 장르", list(GENRE_KO_TO_EN.keys()), key="genre_filter")
    s_genres = [GENRE_KO_TO_EN[g] for g in selected_genres] if selected_genres else None

    if selected_genres:
        new_g_param = ",".join(selected_genres)
        if st.query_params.get("genres") != new_g_param:
            st.query_params["genres"] = new_g_param
    elif "genres" in st.query_params:
        del st.query_params["genres"]

    if "ex_genre_filter" not in st.session_state:
        st.session_state.ex_genre_filter = [
            g for g in st.query_params.get("ex_genres", "").split(",") if g in GENRE_KO_TO_EN
        ]
    excluded_genres = st.multiselect("제외 장르", list(GENRE_KO_TO_EN.keys()), key="ex_genre_filter")
    s_ex_genres = [GENRE_KO_TO_EN[g] for g in excluded_genres] if excluded_genres else None

    if excluded_genres:
        new_eg_param = ",".join(excluded_genres)
        if st.query_params.get("ex_genres") != new_eg_param:
            st.query_params["ex_genres"] = new_eg_param
    elif "ex_genres" in st.query_params:
        del st.query_params["ex_genres"]

    if "watch_filter" not in st.session_state:
        url_watch = st.query_params.get("watch", "전체")
        st.session_state.watch_filter = url_watch if url_watch in WATCH_OPTIONS else "전체"
    s_watch = st.selectbox("시청 여부", WATCH_OPTIONS, key="watch_filter") if st.session_state.logged_in else "전체"
    only_w = s_watch == "본 작품만"
    only_wish = s_watch == "볼 작품만"
    only_not_w = s_watch == "안 본 작품만"

    if st.session_state.logged_in:
        if s_watch != "전체" and st.query_params.get("watch") != s_watch:
            st.query_params["watch"] = s_watch
        elif s_watch == "전체" and "watch" in st.query_params:
            del st.query_params["watch"]

    # on_click 콜백이 실행되면 Streamlit이 자동으로 rerun하므로 중복 st.rerun() 제거
    st.button("🔄 전체 필터 초기화", use_container_width=True, on_click=reset_all_filters)

    nav_hist = st.session_state.nav_history
    nav_idx = st.session_state.nav_index
    can_back = nav_idx > 0 and nav_idx < len(nav_hist)
    can_fwd = 0 <= nav_idx < len(nav_hist) - 1
    with st.container(key="mobile_2col_nav_history"):
        nav_c1, nav_c2 = st.columns(2)
        with nav_c1:
            if st.button("⬅ 이전", disabled=not can_back, use_container_width=True, key="btn_nav_back"):
                new_idx = nav_idx - 1
                st.session_state.nav_index = new_idx
                st.session_state.pending_nav_snapshot = dict(nav_hist[new_idx])
                st.rerun()
        with nav_c2:
            if st.button("다음 ➡", disabled=not can_fwd, use_container_width=True, key="btn_nav_forward"):
                new_idx = nav_idx + 1
                st.session_state.nav_index = new_idx
                st.session_state.pending_nav_snapshot = dict(nav_hist[new_idx])
                st.rerun()

    if "adult_filter" not in st.session_state:
        st.session_state.adult_filter = st.query_params.get("adult", "false") == "true"
    adult_param = st.query_params.get("adult", "false") == "true"
    s_adult = st.checkbox("성인물 포함", key="adult_filter")

    if s_adult != adult_param:
        st.query_params["adult"] = "true" if s_adult else "false"
        st.session_state.page = 1
        st.rerun()

    s_rating = 0.0

    st.divider()
    with st.container(key="mobile_2col_release_tabs"):
        rt_c1, rt_c2 = st.columns(2)
        with rt_c1:
            if st.button("🗓️ 미방영", use_container_width=True, key="btn_tab_upcoming"):
                for _k in ["q", "va", "char", "studio", "year", "season", "genres", "ex_genres", "sort"]:
                    if _k in st.query_params:
                        del st.query_params[_k]
                st.query_params["tab"] = "upcoming"
                st.session_state.release_tab = "upcoming"
                st.session_state.upcoming_cursor = _get_initial_upcoming_cursor()
                st.session_state.upcoming_seasons_done = 0
                st.session_state.upcoming_empty_streak = 0
                st.session_state.sort_by = "인기도순"
                st.session_state.sort_selector = "인기도순"
                st.session_state.is_random_mode = False
                st.session_state.is_taste_mode = False
                st.session_state.random_media = None
                st.session_state.all_media = []
                st.session_state.page = 1
                st.session_state.api_page = 1
                st.session_state.has_next = True
                st.session_state.pending_scroll_top = True
                st.session_state.scroll_top_nonce += 1
                queue_filter_update(
                    unified_search_input="",
                    search_type_select="제목",
                    year_filter="전체",
                    season_filter="전체",
                    genre_filter=[],
                    ex_genre_filter=[],
                )
        with rt_c2:
            if st.button("📢 제작 결정", use_container_width=True, key="btn_tab_announced"):
                for _k in ["q", "va", "char", "studio", "year", "season", "genres", "ex_genres", "sort"]:
                    if _k in st.query_params:
                        del st.query_params[_k]
                st.query_params["tab"] = "announced"
                st.session_state.release_tab = "announced"
                st.session_state.sort_by = "인기도순"
                st.session_state.sort_selector = "인기도순"
                st.session_state.is_random_mode = False
                st.session_state.is_taste_mode = False
                st.session_state.random_media = None
                st.session_state.all_media = []
                st.session_state.page = 1
                st.session_state.api_page = 1
                st.session_state.has_next = True
                st.session_state.pending_scroll_top = True
                st.session_state.scroll_top_nonce += 1
                queue_filter_update(
                    unified_search_input="",
                    search_type_select="제목",
                    year_filter="전체",
                    season_filter="전체",
                    genre_filter=[],
                    ex_genre_filter=[],
                )

    with st.container(key="mobile_2col_rec_btns"):
        rec_c1, rec_c2 = st.columns(2)
        with rec_c1:
            clicked_taste = st.button("✨ 취향 추천", use_container_width=True, type="primary", key="btn_taste_rec")
        with rec_c2:
            clicked_random = st.button("🎲 랜덤 추천", use_container_width=True, type="primary", key="btn_random_rec")

    if clicked_taste:
        if not st.session_state.logged_in:
            st.warning("취향 추천은 로그인 후 이용할 수 있습니다.")
        else:
            with st.spinner("내 취향 분석 및 작품 추천 중..."):
                t_profile, t_items = fetch_taste_recommendations(
                    st.session_state.watched_list or {},
                    include_adult=s_adult,
                    max_results=24,
                    shuffle_seeds=True,
                    skip_ids=st.session_state.taste_seen_ids,
                )
            if t_profile and t_items:
                st.session_state.taste_profile = t_profile
                st.session_state.taste_media = t_items
                st.session_state.taste_reasons = dict(t_profile.get("reasons") or {})
                new_ids = {int(m["id"]) for m in t_items if m.get("id")}
                if len(st.session_state.taste_seen_ids) > 120:
                    st.session_state.taste_seen_ids = new_ids
                else:
                    st.session_state.taste_seen_ids = set(st.session_state.taste_seen_ids) | new_ids
                st.session_state.is_taste_mode = True
                st.session_state.is_random_mode = False
                st.session_state.release_tab = "all"
                st.query_params["tab"] = "taste"
                st.session_state.pending_scroll_top = True
                st.session_state.scroll_top_nonce += 1
                st.rerun()
            else:
                st.warning("추천에 필요한 시청 기록(평점 등록 3작품 이상)이 부족하거나 결과가 없습니다.")

    if clicked_random:
        with st.spinner("랜덤 작품 찾는 중..."):
            target_ids = None
            exclude_ids = None
            exclude_id_set = None
            current_watched = st.session_state.watched_list or {}

            if only_w:
                target_ids = [
                    aid for aid, info in current_watched.items() if info.get("status", "watched") == "watched"
                ]
                target_ids = target_ids[:500] if target_ids else [0]
            elif only_wish:
                target_ids = [aid for aid, info in current_watched.items() if info.get("status") == "wish"]
                target_ids = target_ids[:500] if target_ids else [0]
            elif only_not_w:
                exclude_id_set = set(current_watched.keys())
                exclude_ids = list(exclude_id_set)[:500] if exclude_id_set else None

            random_data = fetch_random_anime(
                s_year,
                s_season,
                s_genres,
                s_ex_genres,
                new_search if new_search else None,
                ids=target_ids,
                exclude_ids=exclude_ids,
                include_adult=s_adult,
                exclude_id_set=exclude_id_set,
            )

            if random_data:
                st.session_state.all_media = random_data["media"]
                st.session_state.is_taste_mode = False
                st.session_state.is_random_mode = True
                st.session_state.release_tab = "all"
                st.session_state.random_media = None
                st.query_params["tab"] = "random"
                st.session_state.pending_scroll_top = True
                st.session_state.scroll_top_nonce += 1
                st.rerun()
            else:
                st.warning("조건에 맞는 작품이 없습니다.")

# 정렬 옵션 설정
sort_map = {"트렌딩순": "TRENDING_DESC", "인기도순": "POPULARITY_DESC", "평점순": "SCORE_DESC", "방영일순": "START_DATE_DESC"}
if st.session_state.logged_in and only_w:
    sort_map["내 평점순"] = "MY_SCORE_DESC"
    sort_map["시청 순서순"] = "WATCH_AT_DESC"
elif st.session_state.logged_in or st.query_params.get("watch") != "본 작품만":
    if st.session_state.sort_by in ["내 평점순", "시청 순서순"]:
        st.session_state.sort_by = "인기도순"

current_filters = {
    "q": new_search,
    "va": new_va_search,
    "char": new_char_search,
    "studio": new_studio_search,
    "y": s_year,
    "s": s_season,
    "g": str(s_genres),
    "eg": str(s_ex_genres),
    "only_w": only_w,
    "only_wish": only_wish,
    "only_not_w": only_not_w,
    "adult": s_adult,
    "rating": s_rating,
    "sort": st.session_state.sort_by,
    "tab": st.session_state.release_tab,
}

_curr_nav_snapshot = {
    "q": new_search,
    "va": new_va_search,
    "char": new_char_search,
    "studio": new_studio_search,
    "year": s_year_val,
    "season": s_season_label,
    "genres": list(selected_genres),
    "ex_genres": list(excluded_genres),
    "watch": s_watch,
    "adult": bool(s_adult),
    "sort": st.session_state.sort_by,
    "tab": st.session_state.release_tab,
    "mode": (
        "taste"
        if st.session_state.is_taste_mode
        else ("random" if st.session_state.is_random_mode else "normal")
    ),
}
_nh = st.session_state.nav_history
_ni = st.session_state.nav_index
if not _nh:
    _nh.append(_curr_nav_snapshot)
    st.session_state.nav_index = 0
elif 0 <= _ni < len(_nh) and _nh[_ni] != _curr_nav_snapshot:
    _nh = _nh[: _ni + 1]
    _nh.append(_curr_nav_snapshot)
    if len(_nh) > 50:
        _nh = _nh[-50:]
    st.session_state.nav_history = _nh
    st.session_state.nav_index = len(_nh) - 1

if st.session_state.last_filters != current_filters:
    _is_filter_change = st.session_state.last_filters is not None and st.session_state.last_filters != {}
    if _is_filter_change:
        st.session_state.pending_scroll_top = True
        st.session_state.scroll_top_nonce += 1
    st.session_state.all_media = []
    st.session_state.page = 1
    st.session_state.api_page = 1
    st.session_state.upcoming_cursor = _get_initial_upcoming_cursor()
    st.session_state.upcoming_seasons_done = 0
    st.session_state.upcoming_empty_streak = 0
    st.session_state.last_filters = current_filters
    st.session_state.has_next = True
    if _is_filter_change:
        st.session_state.is_random_mode = False
        st.session_state.is_taste_mode = False
        st.session_state.random_media = None
        if st.query_params.get("tab") in ("taste", "random"):
            del st.query_params["tab"]

# F5 새로고침 또는 이전/다음 복원 시 취향·랜덤 모드 자동 데이터 로드
if st.session_state.is_taste_mode and not st.session_state.taste_media:
    if st.session_state.logged_in:
        with st.spinner("내 취향 분석 및 작품 추천 중..."):
            _tp, _ti = fetch_taste_recommendations(
                st.session_state.watched_list or {},
                include_adult=s_adult,
                max_results=24,
                shuffle_seeds=True,
                skip_ids=st.session_state.taste_seen_ids,
            )
        if _tp and _ti:
            st.session_state.taste_profile = _tp
            st.session_state.taste_media = _ti
            st.session_state.taste_reasons = dict(_tp.get("reasons") or {})
            st.session_state.taste_seen_ids = set(st.session_state.taste_seen_ids or set()) | {
                int(m["id"]) for m in _ti if m.get("id")
            }
    else:
        st.session_state.is_taste_mode = False
        if st.query_params.get("tab") == "taste":
            del st.query_params["tab"]

if st.session_state.is_random_mode and not st.session_state.all_media:
    with st.spinner("랜덤 작품 찾는 중..."):
        _target_ids = None
        _exclude_ids = None
        _exclude_id_set = None
        _cw = st.session_state.watched_list or {}
        if only_w:
            _t = [aid for aid, info in _cw.items() if info.get("status", "watched") == "watched"]
            _target_ids = _t[:500] if _t else [0]
        elif only_wish:
            _t = [aid for aid, info in _cw.items() if info.get("status") == "wish"]
            _target_ids = _t[:500] if _t else [0]
        elif only_not_w:
            _exclude_id_set = set(_cw.keys())
            _exclude_ids = list(_exclude_id_set)[:500] if _exclude_id_set else None
        _rd = fetch_random_anime(
            s_year, s_season, s_genres, s_ex_genres,
            new_search if new_search else None,
            ids=_target_ids, exclude_ids=_exclude_ids,
            include_adult=s_adult, exclude_id_set=_exclude_id_set,
        )
        if _rd:
            st.session_state.all_media = _rd["media"]

# 데이터 로드 (일반 애니 목록 조회 시)
if (
    not new_va_search
    and not new_char_search
    and not new_studio_search
    and st.session_state.has_next
    and (not st.session_state.all_media or len(st.session_state.all_media) < st.session_state.page * 24)
):
    target_ids = None
    exclude_ids = None

    current_watched = st.session_state.watched_list or {}
    if only_w:
        target_ids = [
            aid
            for aid, info in current_watched.items()
            if info.get("status", "watched") == "watched" and info.get("rating", 0) >= s_rating
        ]

        if st.session_state.sort_by == "내 평점순":
            target_ids.sort(
                key=lambda aid: (
                    current_watched[aid].get("rating", 0),
                    current_watched[aid].get("count", 1),
                ),
                reverse=True,
            )
        elif st.session_state.sort_by == "시청 순서순":
            target_ids.sort(key=lambda aid: get_watch_at_sort_key(current_watched[aid]), reverse=True)

        if not target_ids:
            target_ids = [0]

    elif only_wish:
        target_ids = [aid for aid, info in current_watched.items() if info.get("status") == "wish"]
        target_ids.sort(key=lambda aid: get_watch_at_sort_key(current_watched[aid]), reverse=True)
        if not target_ids:
            target_ids = [0]

    if only_not_w:
        exclude_ids = list(current_watched.keys())
        if exclude_ids:
            exclude_ids = exclude_ids[:500]

    api_sort = sort_map.get(st.session_state.sort_by, "POPULARITY_DESC")
    is_custom_sort = st.session_state.sort_by in ["내 평점순", "시청 순서순"] and only_w
    has_active_filters = any([new_search, s_year, s_season, s_genres, s_ex_genres, s_rating > 0])

    if is_custom_sort:
        if has_active_filters and not new_search:
            # 이미 캐시된 시청 기록 메타데이터로 필터링해 불필요한 전체 API 스캔 방지
            meta_map = get_watched_metadata(target_ids)
            req_genres = set(s_genres) if s_genres else None
            ex_genres_set = set(s_ex_genres) if s_ex_genres else None
            filtered_ids = []
            for aid in target_ids:
                meta = meta_map.get(aid)
                if not meta:
                    continue
                if s_year is not None and meta.get("seasonYear") != s_year:
                    continue
                if s_season is not None and meta.get("season") != s_season:
                    continue
                if req_genres or ex_genres_set:
                    item_genres = meta.get("genres") or ()
                    if req_genres and not req_genres.issubset(item_genres):
                        continue
                    if ex_genres_set and not ex_genres_set.isdisjoint(item_genres):
                        continue
                filtered_ids.append(aid)

            per_page = 24
            start_idx = (st.session_state.page - 1) * per_page
            end_idx = start_idx + per_page
            paged_ids = filtered_ids[start_idx:end_idx]

            if paged_ids:
                data = fetch_anime(
                    1,
                    "POPULARITY_DESC",
                    None,
                    None,
                    None,
                    None,
                    None,
                    ids=paged_ids,
                    include_adult=s_adult,
                    per_page=24,
                )
                if data and data["media"]:
                    media_dict = {m["id"]: m for m in data["media"]}
                    sorted_new_items = [media_dict[aid] for aid in paged_ids if aid in media_dict]
                    existing_ids = {m["id"] for m in st.session_state.all_media}
                    for item in sorted_new_items:
                        if item["id"] not in existing_ids:
                            st.session_state.all_media.append(item)
                st.session_state.has_next = end_idx < len(filtered_ids)
                st.session_state.total_pages = max(1, (len(filtered_ids) + per_page - 1) // per_page)
            else:
                st.session_state.has_next = False
                st.session_state.total_pages = 1
        elif has_active_filters:
            if not st.session_state.all_media:
                all_fetched = []
                temp_api_page = 1
                with st.spinner("조건에 맞는 시청 기록 찾는 중..."):
                    while True:
                        data = fetch_anime(
                            temp_api_page,
                            "POPULARITY_DESC",
                            s_year,
                            s_season,
                            s_genres,
                            s_ex_genres,
                            new_search,
                            ids=None,
                            exclude_ids=exclude_ids,
                            include_adult=s_adult,
                            per_page=50,
                        )
                        if not data or not data["media"]:
                            break

                        watched_only = [
                            m
                            for m in data["media"]
                            if m["id"] in current_watched
                            and current_watched[m["id"]].get("status", "watched") == "watched"
                            and current_watched[m["id"]].get("rating", 0) >= s_rating
                        ]
                        all_fetched.extend(watched_only)

                        if not data["pageInfo"]["hasNextPage"] or len(all_fetched) >= 500:
                            break
                        temp_api_page += 1

                if st.session_state.sort_by == "내 평점순":
                    all_fetched.sort(
                        key=lambda x: (
                            current_watched.get(x["id"], {}).get("rating", 0),
                            current_watched.get(x["id"], {}).get("count", 1),
                        ),
                        reverse=True,
                    )
                elif st.session_state.sort_by == "시청 순서순":
                    all_fetched.sort(
                        key=lambda x: get_watch_at_sort_key(current_watched.get(x["id"], {})),
                        reverse=True,
                    )

                st.session_state.all_media = all_fetched
                st.session_state.has_next = False
                st.session_state.total_pages = 1
        else:
            per_page = 24
            start_idx = (st.session_state.page - 1) * per_page
            end_idx = start_idx + per_page

            paged_ids = target_ids[start_idx:end_idx]

            if paged_ids:
                data = fetch_anime(
                    1,
                    "POPULARITY_DESC",
                    None,
                    None,
                    None,
                    None,
                    None,
                    ids=paged_ids,
                    include_adult=True,
                    per_page=24,
                )
                if data and data["media"]:
                    media_dict = {m["id"]: m for m in data["media"]}
                    sorted_new_items = [media_dict[aid] for aid in paged_ids if aid in media_dict]

                    existing_ids = {m["id"] for m in st.session_state.all_media}
                    for item in sorted_new_items:
                        if item["id"] not in existing_ids:
                            st.session_state.all_media.append(item)

                    st.session_state.has_next = end_idx < len(target_ids)
                    st.session_state.total_pages = max(1, (len(target_ids) + per_page - 1) // per_page)
                else:
                    st.session_state.has_next = False
            else:
                st.session_state.has_next = False
    else:
        if api_sort == "MY_SCORE_DESC":
            api_sort = "POPULARITY_DESC"

        attempts = 0
        while (
            st.session_state.has_next
            and len(st.session_state.all_media) < st.session_state.page * 24
            and attempts < 5
        ):
            attempts += 1
            curr_rel_tab = st.session_state.release_tab
            api_status = "NOT_YET_RELEASED" if curr_rel_tab in ("upcoming", "announced") else None
            use_season_walk = (curr_rel_tab == "upcoming" and not s_year and not s_season)
            if use_season_walk:
                u_year, u_idx = st.session_state.upcoming_cursor
                req_year = u_year
                req_season = _ANILIST_SEASONS[u_idx]
            else:
                req_year = s_year
                req_season = s_season

            fetch_size = 50 if (only_w or only_not_w or api_status is not None) else 24
            use_local_target_filter = (
                (only_w and has_active_filters)
                or (target_ids is not None and len(target_ids) > 500)
            )
            api_ids = None if use_local_target_filter else target_ids
            target_id_set = set(target_ids) if (use_local_target_filter and target_ids is not None) else None

            data = fetch_anime(
                st.session_state.api_page,
                api_sort,
                req_year,
                req_season,
                s_genres,
                s_ex_genres,
                new_search,
                ids=api_ids,
                exclude_ids=exclude_ids,
                include_adult=s_adult,
                per_page=fetch_size,
                status=api_status,
            )

            if data:
                new_items = data["media"]
                if curr_rel_tab == "announced":
                    new_items = [
                        m for m in new_items
                        if not (m.get("seasonYear") or (m.get("startDate") or {}).get("year"))
                    ]
                if only_w and has_active_filters:
                    new_items = [
                        m
                        for m in new_items
                        if m["id"] in current_watched
                        and current_watched[m["id"]].get("status", "watched") == "watched"
                        and current_watched[m["id"]].get("rating", 0) >= s_rating
                    ]
                elif target_id_set is not None:
                    new_items = [m for m in new_items if m["id"] in target_id_set]
                elif only_not_w:
                    new_items = [m for m in new_items if m["id"] not in current_watched]

                existing_ids = {m["id"] for m in st.session_state.all_media}
                added_count = 0
                for item in new_items:
                    if item["id"] not in existing_ids:
                        st.session_state.all_media.append(item)
                        added_count += 1

                if use_season_walk:
                    if data["pageInfo"]["hasNextPage"]:
                        st.session_state.api_page += 1
                        st.session_state.has_next = True
                        st.session_state.upcoming_empty_streak = 0
                    else:
                        if len(data["media"]) == 0:
                            st.session_state.upcoming_empty_streak += 1
                        else:
                            st.session_state.upcoming_empty_streak = 0
                        next_y, next_i = _get_next_anime_season(u_year, u_idx)
                        st.session_state.upcoming_cursor = (next_y, next_i)
                        st.session_state.api_page = 1
                        st.session_state.upcoming_seasons_done += 1
                        st.session_state.has_next = (
                            st.session_state.upcoming_seasons_done < 12
                            and st.session_state.upcoming_empty_streak < 4
                        )
                else:
                    st.session_state.has_next = data["pageInfo"]["hasNextPage"]
                    st.session_state.api_page += 1

                if added_count == 0 and st.session_state.has_next:
                    continue
                break
            break


def filter_and_sort_media_items(
    items,
    id_key,
    s_adult,
    s_year,
    s_season,
    s_genres,
    s_ex_genres,
    logged_in,
    current_watched,
    only_w,
    only_wish,
    only_not_w,
    sort_choice,
):
    req_genres = set(s_genres) if s_genres else None
    ex_genres_set = set(s_ex_genres) if s_ex_genres else None

    filtered = []
    for item in items:
        if not s_adult and item.get("isAdult"):
            continue
        if s_year is not None and item.get("seasonYear") != s_year:
            continue
        if s_season is not None and item.get("season") != s_season:
            continue
        if req_genres or ex_genres_set:
            item_genres = item.get("genres") or ()
            if req_genres and not req_genres.issubset(item_genres):
                continue
            if ex_genres_set and not ex_genres_set.isdisjoint(item_genres):
                continue
        if logged_in:
            m_id = item[id_key]
            w_entry = current_watched.get(m_id)
            is_w = w_entry is not None
            w_status = w_entry.get("status", "watched") if is_w else None
            if only_w and (not is_w or w_status != "watched"):
                continue
            if only_wish and (not is_w or w_status != "wish"):
                continue
            if only_not_w and is_w:
                continue
        filtered.append(item)

    if not filtered:
        return filtered

    if sort_choice == "인기도순":
        filtered.sort(key=lambda x: x.get("popularity") or 0, reverse=True)
    elif sort_choice == "평점순":
        filtered.sort(key=lambda x: x.get("averageScore") or 0, reverse=True)
    elif sort_choice == "방영일순":
        filtered.sort(
            key=lambda x: (
                (x.get("startDate") or {}).get("year") or 0,
                (x.get("startDate") or {}).get("month") or 0,
                (x.get("startDate") or {}).get("day") or 0,
            ),
            reverse=True,
        )
    elif sort_choice == "내 평점순":
        filtered.sort(
            key=lambda x: (
                current_watched.get(x[id_key], {}).get("rating", 0),
                current_watched.get(x[id_key], {}).get("count", 1),
            ),
            reverse=True,
        )
    elif sort_choice == "시청 순서순":
        filtered.sort(
            key=lambda x: get_watch_at_sort_key(current_watched.get(x[id_key], {})),
            reverse=True,
        )
    return filtered


# --- 성우 검색 결과 처리 ---
filtered_va_groups = []
if new_va_search:
    with st.spinner(f"'{new_va_search}' 성우의 전체 출연작을 불러오는 중..."):
        raw_va_groups = fetch_va_groups(new_va_search)
        current_watched = st.session_state.watched_list or {}
        sort_choice = st.session_state.sort_by

        for group in raw_va_groups:
            group_roles = filter_and_sort_media_items(
                group["roles"],
                "anime_id",
                s_adult,
                s_year,
                s_season,
                s_genres,
                s_ex_genres,
                st.session_state.logged_in,
                current_watched,
                only_w,
                only_wish,
                only_not_w,
                sort_choice,
            )
            if group_roles:
                filtered_va_groups.append(
                    {
                        "staff_id": group["staff_id"],
                        "name_full": group["name_full"],
                        "name_native": group["name_native"],
                        "staff_image": group["staff_image"],
                        "roles": group_roles,
                    }
                )

# --- 캐릭터 검색 결과 처리 ---
filtered_character_groups = []
if new_char_search:
    with st.spinner(f"'{new_char_search}' 캐릭터의 출연 작품을 불러오는 중..."):
        raw_character_groups = fetch_character_groups(new_char_search)
        current_watched = st.session_state.watched_list or {}
        sort_choice = st.session_state.sort_by

        for group in raw_character_groups:
            group_roles = filter_and_sort_media_items(
                group["roles"],
                "anime_id",
                s_adult,
                s_year,
                s_season,
                s_genres,
                s_ex_genres,
                st.session_state.logged_in,
                current_watched,
                only_w,
                only_wish,
                only_not_w,
                sort_choice,
            )
            if group_roles:
                updated_group = dict(group)
                updated_group["roles"] = group_roles
                filtered_character_groups.append(updated_group)

# --- 제작사 전용 일괄 로드, 필터링 및 정렬 로직 ---
filtered_studio_media = []
if new_studio_search:
    with st.spinner(f"'{new_studio_search}' 제작사 작품 일괄 검색 중..."):
        raw_studio_media = fetch_studio_media(new_studio_search)
        current_watched = st.session_state.watched_list or {}
        filtered_studio_media = filter_and_sort_media_items(
            raw_studio_media,
            "id",
            s_adult,
            s_year,
            s_season,
            s_genres,
            s_ex_genres,
            st.session_state.logged_in,
            current_watched,
            only_w,
            only_wish,
            only_not_w,
            st.session_state.sort_by,
        )



# 7. 메인 화면 렌더링
def render_anime_card_grid(items, key_prefix, reason_map=None):
    f_map = {
        "TV": "TV",
        "TV_SHORT": "TV (Short)",
        "MOVIE": "영화",
        "SPECIAL": "특별편",
        "OVA": "OVA",
        "ONA": "ONA",
    }
    s_map = {"WINTER": "1분기", "SPRING": "2분기", "SUMMER": "3분기", "FALL": "4분기"}
    current_watched = st.session_state.watched_list or {}

    for i in range(0, len(items), 4):
        with st.container(key=f"anime_grid_row_{key_prefix}_{i}"):
            cols = st.columns(4)
            chunk = items[i : i + 4]
            for j, anime in enumerate(chunk):
                a_id = anime["id"]
                with cols[j]:
                    is_w = a_id in current_watched
                    w_data = current_watched.get(a_id, {}) if is_w else {}
                    status = w_data.get("status", "watched")

                    if is_w:
                        if status == "wish":
                            wish_ep = w_data.get("count", 0)
                            wish_ep_str = f" ({wish_ep}화)" if wish_ep > 0 else ""
                            badge_inner = f'<div class="wish-badge" style="margin-bottom:0;">✓ 보관{safe_text(wish_ep_str)}</div>'
                        elif status == "dropped":
                            drop_ep = w_data.get("count", 0)
                            ep_str = f" ({drop_ep}화)" if drop_ep > 0 else ""
                            badge_inner = f'<div class="dropped-badge" style="margin-bottom:0;">✖ 하차{safe_text(ep_str)}</div>'
                        else:
                            user_rating = w_data.get("rating", 5.0)
                            user_count = w_data.get("count", 1)
                            count_str = f" ({user_count}회)" if user_count > 1 else ""
                            badge_inner = f'<div class="watched-badge" style="margin-bottom:0;">✓ {user_rating:.1f}점{safe_text(count_str)}</div>'
                    else:
                        _rsn = (reason_map or {}).get(a_id) or (reason_map or {}).get(int(a_id), "")
                        badge_inner = f'<div class="taste-reason-badge" title="{safe_text(_rsn)}">{safe_text(_rsn)}</div>' if _rsn else ""
                    badge_html = f'<div class="badge-slot">{badge_inner}</div>'

                    title = anime["title"]["native"] or anime["title"]["romaji"]
                    a_format = f_map.get(anime.get("format"), anime.get("format") or "Unknown")
                    a_eps = anime.get("episodes")
                    if a_eps:
                        try:
                            _ep_int = int(a_eps)
                            if _ep_int > 0 and not (anime.get("format") == "MOVIE" and _ep_int == 1):
                                a_format = f"{a_format} · {_ep_int}화"
                        except (TypeError, ValueError):
                            pass
                    a_year = anime.get("seasonYear") or "미정"
                    a_season = s_map.get(anime.get("season"), "")

                    raw_score = anime.get("averageScore")
                    if raw_score:
                        score_5 = round(raw_score / 20, 1)
                        stars = "★" * int(score_5) + "☆" * (5 - int(score_5))
                        score_html = f"<div class='score-box'>{stars} {score_5}</div>"
                    else:
                        score_html = "<div class='score-box' style='color:#bbb;'>☆☆☆☆☆ 0.0</div>"

                    user_comment = w_data.get("comment", "")
                    if st.session_state.show_comments:
                        if is_w and user_comment:
                            comment_html = f'<div class="user-comment-box">{safe_text(user_comment)}</div>'
                        else:
                            comment_html = '<div class="empty-comment-box"></div>'
                    else:
                        comment_html = ""

                    cover_img = (
                        anime.get("coverImage", {}).get("extraLarge")
                        or anime.get("coverImage", {}).get("large")
                        or NO_IMG_PORTRAIT
                    )
                    st.markdown(
                        f'<div class="anime-poster-wrap">'
                        f'<img src="{safe_text(cover_img)}" class="anime-poster-img" alt="{safe_text(title)}" />'
                        f'</div>',
                        unsafe_allow_html=True,
                    )

                    if is_w and status == "wish" and st.session_state.logged_in:
                        wish_ep = sanitize_count(w_data.get("count", 0), min_val=0, default=0)
                        wish_ep_str = f" ({wish_ep}화)" if wish_ep > 0 else ""
                        with st.container(key=f"wish_row_{key_prefix}_{a_id}_{i}_{j}"):
                            bc1, bc2, bc3 = st.columns([3.4, 0.9, 0.9], gap="small", vertical_alignment="center")
                            with bc1:
                                st.markdown(
                                    f'<div class="wish-badge" style="margin-bottom:0;">✓ 보관{safe_text(wish_ep_str)}</div>',
                                    unsafe_allow_html=True,
                                )
                            with bc2:
                                if st.button(
                                    "－",
                                    key=f"{key_prefix}_wish_minus_{a_id}_{i}_{j}",
                                    disabled=wish_ep <= 0,
                                    use_container_width=True,
                                    help="시청 화수 1 감소",
                                ):
                                    save_watched_entry(
                                        a_id,
                                        w_data.get("rating", 0.0),
                                        w_data.get("comment", ""),
                                        max(0, wish_ep - 1),
                                        "wish",
                                    )
                            with bc3:
                                if st.button(
                                    "＋",
                                    key=f"{key_prefix}_wish_plus_{a_id}_{i}_{j}",
                                    use_container_width=True,
                                    help="시청 화수 1 증가",
                                ):
                                    save_watched_entry(
                                        a_id,
                                        w_data.get("rating", 0.0),
                                        w_data.get("comment", ""),
                                        wish_ep + 1,
                                        "wish",
                                    )
                    else:
                        with st.container(key=f"badge_row_{key_prefix}_{a_id}_{i}_{j}"):
                            st.markdown(badge_html, unsafe_allow_html=True)

                    st.markdown(
                        f"""
                    <div class="anime-card-container">
                        <div class='anime-title-box'>{safe_text(title)}</div>
                        <div style='font-size: 0.75rem; color: #888; margin-top: -10px; margin-bottom: 5px; height: 1.1rem; line-height: 1.1rem;'>{safe_text(a_format)}</div>
                        <div class='anime-info-box'>📅 {safe_text(a_year)}년 {safe_text(a_season)}</div>
                        {score_html}
                        {comment_html}
                    </div>
                    """,
                        unsafe_allow_html=True,
                    )

                    btn_modal_label = "🎬 상세 정보 & 기록" if st.session_state.logged_in else "🎬 상세 정보"
                    if st.button(btn_modal_label, key=f"{key_prefix}_{a_id}_{i}_{j}", use_container_width=True):
                        show_anime_modal_dialog(anime)


anime_list = st.session_state.all_media
if new_va_search:
    total_loaded = sum(len(g["roles"]) for g in filtered_va_groups)
elif new_char_search:
    total_loaded = sum(len(g["roles"]) for g in filtered_character_groups)
elif new_studio_search:
    total_loaded = len(filtered_studio_media)
else:
    total_loaded = len(anime_list)

h_col1, h_col2 = st.columns([4, 1])
with h_col1:
    if st.session_state.is_taste_mode:
        st.title(f"✨ 내 취향 맞춤 추천 ({len(st.session_state.taste_media)}개)", anchor=False)
    elif st.session_state.is_random_mode:
        st.title(f"🎲 랜덤 추천 결과 ({total_loaded}개)", anchor=False)
    elif new_va_search:
        st.title(
            f"🎙️ 성우 '{new_va_search}' 검색 결과 ({len(filtered_va_groups)}명 / 총 {total_loaded}개)",
            anchor=False,
        )
    elif new_char_search:
        st.title(
            f"👤 캐릭터 '{new_char_search}' 검색 결과 ({len(filtered_character_groups)}명 / 총 {total_loaded}개)",
            anchor=False,
        )
    elif new_studio_search:
        st.title(f"🏢 '{new_studio_search}' 제작 작품 ({total_loaded}개)", anchor=False)
    elif new_search:
        st.title(f"🔍 '{new_search}' 검색 결과 ({total_loaded}개)", anchor=False)
    elif st.session_state.release_tab == "upcoming":
        st.title(f"🗓️ 미방영 애니 ({total_loaded}개)", anchor=False)
    elif st.session_state.release_tab == "announced":
        st.title(f"📢 제작 결정 애니 ({total_loaded}개)", anchor=False)
    else:
        title_parts = []
        if s_year:
            title_parts.append(str(s_year))
        if s_season_label != "전체":
            title_parts.append(s_season_label)
        title_text = " ".join(title_parts) if title_parts else "전체 목록"
        st.title(f"📅 {title_text} Archive ({total_loaded}개)", anchor=False)

with h_col2:
    st.write("<div style='height: 20px;'></div>", unsafe_allow_html=True)
    if not st.session_state.is_random_mode and not st.session_state.is_taste_mode:
        available_sorts = list(sort_map.keys())
        current_sort = st.session_state.sort_by
        if current_sort not in available_sorts:
            current_sort = available_sorts[0]
            if st.session_state.logged_in or st.query_params.get("watch") != "본 작품만":
                st.session_state.sort_by = current_sort
                st.session_state.sort_selector = current_sort

        def on_sort_change():
            chosen = st.session_state.sort_selector
            st.session_state.sort_by = chosen
            if chosen == "트렌딩순":
                if "sort" in st.query_params:
                    del st.query_params["sort"]
            else:
                st.query_params["sort"] = chosen

        if st.session_state.get("sort_selector") not in available_sorts:
            st.session_state.sort_selector = current_sort
        st.selectbox(
            "정렬 방식",
            available_sorts,
            key="sort_selector",
            on_change=on_sort_change,
            label_visibility="collapsed",
        )

st.divider()

# --- 내 취향 맞춤 추천 렌더링 ---
if st.session_state.is_taste_mode:
    if not st.session_state.taste_media:
        st.info("추천할 작품이 없습니다.")
    else:
        render_anime_card_grid(st.session_state.taste_media, key_prefix="btn_taste_open_dlg", reason_map=st.session_state.taste_reasons)

    st.markdown(
        '<div class="auto-load-sentinel"><div class="auto-load-spinner"></div><span>추천 작품 더 불러오는 중...</span></div>',
        unsafe_allow_html=True,
    )
    with st.container(key="auto_load_trigger_taste"):
        _taste_more_clicked = st.button("🔄 다른 추천 보기", use_container_width=True, key="btn_taste_more")
    if _taste_more_clicked:
        existing_ids = {int(m["id"]) for m in (st.session_state.taste_media or []) if m.get("id")}
        skip_all = set(st.session_state.taste_seen_ids or set()) | existing_ids
        t_profile, t_items = fetch_taste_recommendations(
            st.session_state.watched_list or {},
            include_adult=s_adult,
            max_results=24,
            shuffle_seeds=True,
            skip_ids=skip_all,
        )
        if t_profile and t_items:
            appended = [m for m in t_items if m.get("id") and int(m["id"]) not in existing_ids]
            if appended:
                st.session_state.taste_profile = t_profile
                st.session_state.taste_media = list(st.session_state.taste_media or []) + appended
                _mr = dict(st.session_state.taste_reasons or {})
                _mr.update(t_profile.get("reasons") or {})
                st.session_state.taste_reasons = _mr
                new_ids = {int(m["id"]) for m in appended if m.get("id")}
                if len(st.session_state.taste_seen_ids) > 120:
                    st.session_state.taste_seen_ids = existing_ids | new_ids
                else:
                    st.session_state.taste_seen_ids = skip_all | new_ids
                st.rerun()
            else:
                st.warning("더 이상 새로운 추천 작품을 찾지 못했습니다.")
        else:
            st.warning("새로운 추천 작품을 찾지 못했습니다.")

# --- 성우 검색 결과 렌더링 ---
elif new_va_search:
    if not filtered_va_groups:
        st.info("조건에 맞는 성우의 출연 정보가 없습니다.")
    else:
        for g_idx, group in enumerate(filtered_va_groups):
            avatar_html = (
                f'<img src="{safe_text(group["staff_image"])}" class="va-section-avatar" />'
                if group["staff_image"]
                else ""
            )
            native_info = f"({safe_text(group['name_native'])})" if group["name_native"] else ""

            st.markdown(
                f"""
            <div class="va-section-header">
                {avatar_html}
                <div>
                    <div class="va-section-name">🎙️ {safe_text(group['name_full'])} {native_info}</div>
                    <div class="va-section-sub">출연작 {len(group['roles'])}개</div>
                </div>
            </div>
            """,
                unsafe_allow_html=True,
            )

            roles = group["roles"]
            for i in range(0, len(roles), 6):
                cols = st.columns(6)
                chunk = roles[i : i + 6]
                for j, item in enumerate(chunk):
                    with cols[j]:
                        st.markdown(
                            f"""
                        <div class="va-role-card">
                            <img src="{safe_text(item['char_img'])}" class="va-char-bg" />
                            <img src="{safe_text(item['anime_cover'])}" class="va-media-thumb" title="{safe_text(item['anime_title'])}" />
                        </div>
                        <div class="va-role-title" title="{safe_text(item['char_name'])}">{safe_text(item['char_name'])}</div>
                        <div class="va-char-title" title="{safe_text(item['anime_title'])}">{safe_text(item['anime_title'])}</div>
                        """,
                            unsafe_allow_html=True,
                        )

                        if st.button(
                            "작품 검색",
                            key=f"btn_va_media_{g_idx}_{item['anime_id']}_{i}_{j}",
                            use_container_width=True,
                        ):
                            st.session_state.pending_title_search = item["anime_title"]
                            st.rerun()
                st.write("")
            st.divider()

# --- 캐릭터 검색 결과 렌더링 ---
elif new_char_search:
    if not filtered_character_groups:
        st.info("조건에 맞는 캐릭터의 출연 작품 정보가 없습니다.")
    else:
        va_lookup_pairs = [
            (g.get("character_id"), g["roles"][0]["anime_id"] if g.get("roles") else None)
            for g in filtered_character_groups
        ]
        va_name_map = {}
        with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:
            futures = {
                executor.submit(get_character_va_name, cid, aid): (cid, aid)
                for cid, aid in va_lookup_pairs
                if cid and aid
            }
            for future in concurrent.futures.as_completed(futures):
                try:
                    va_name_map[futures[future]] = future.result()
                except Exception:
                    va_name_map[futures[future]] = ""

        for g_idx, group in enumerate(filtered_character_groups):
            avatar_html = (
                f'<img src="{safe_text(group["character_image"])}" class="va-section-avatar" />'
                if group.get("character_image")
                else ""
            )
            native_info = f"({safe_text(group['name_native'])})" if group.get("name_native") else ""
            first_anime_id = group["roles"][0]["anime_id"] if group.get("roles") else None
            va_name = va_name_map.get((group.get("character_id"), first_anime_id), "")

            hdr_col1, hdr_col2 = st.columns([6, 2])
            with hdr_col1:
                st.markdown(
                    f"""
                <div class="va-section-header" style="margin-top: 15px; margin-bottom: 12px;">
                    {avatar_html}
                    <div>
                        <div class="va-section-name">👤 {safe_text(group['name_full'])} {native_info}</div>
                        <div class="va-section-sub">출연작 {len(group['roles'])}개</div>
                    </div>
                </div>
                """,
                    unsafe_allow_html=True,
                )
            with hdr_col2:
                st.write("<div style='height: 22px;'></div>", unsafe_allow_html=True)
                if va_name:
                    if st.button(
                        f"🎙️ 성우 검색 ({va_name})",
                        key=f"btn_char_to_va_{g_idx}_{group.get('character_id', g_idx)}",
                        use_container_width=True,
                    ):
                        queue_filter_update(clear_all=True, va=va_name)
                else:
                    st.button(
                        "🎙️ 성우 정보 없음",
                        key=f"btn_char_no_va_{g_idx}_{group.get('character_id', g_idx)}",
                        disabled=True,
                        use_container_width=True,
                    )

            roles = group["roles"]
            for i in range(0, len(roles), 6):
                cols = st.columns(6)
                for j, item in enumerate(roles[i : i + 6]):
                    with cols[j]:
                        st.markdown(
                            f"""
                        <div class="va-role-card">
                            <img src="{safe_text(item['anime_cover'])}" class="va-char-bg" title="{safe_text(item['anime_title'])}" />
                        </div>
                        <div class="va-role-title" title="{safe_text(item['char_name'])}">{safe_text(item['char_name'])}</div>
                        <div class="va-char-title" title="{safe_text(item['anime_title'])}">{safe_text(item['anime_title'])}</div>
                        """,
                            unsafe_allow_html=True,
                        )
                        if st.button(
                            "작품 검색",
                            key=f"btn_character_media_{g_idx}_{item['anime_id']}_{i}_{j}",
                            use_container_width=True,
                        ):
                            st.session_state.pending_title_search = item["anime_title"]
                            st.rerun()
                st.write("")
            st.divider()

# --- 제작사 검색 결과 렌더링 ---
elif new_studio_search:
    if not filtered_studio_media:
        st.info("조건에 맞는 제작사의 작품 정보가 없습니다.")
    else:
        render_anime_card_grid(filtered_studio_media, key_prefix="btn_st_open_dlg")

# --- 일반 애니 목록 화면 ---
else:
    if not anime_list:
        st.info("데이터가 없습니다.")
    else:
        render_anime_card_grid(anime_list, key_prefix="btn_open_dlg")

        # 하단 네비게이션 로직
        st.divider()
        if st.session_state.is_random_mode:
            st.markdown(
                '<div class="auto-load-sentinel"><div class="auto-load-spinner"></div><span>랜덤 작품 더 불러오는 중...</span></div>',
                unsafe_allow_html=True,
            )
            with st.container(key="auto_load_trigger_random"):
                _rand_more_clicked = st.button("🎲 랜덤 작품 더 보기", use_container_width=True, key="btn_rand_more")
            if _rand_more_clicked:
                if True:
                    target_ids = None
                    exclude_ids = None
                    exclude_id_set = None
                    current_watched = st.session_state.watched_list or {}

                    if only_w:
                        target_ids = [
                            aid
                            for aid, info in current_watched.items()
                            if info.get("status", "watched") == "watched"
                            and info.get("rating", 0) >= s_rating
                        ]
                        target_ids = target_ids[:500] if target_ids else [0]
                    elif only_wish:
                        target_ids = [
                            aid for aid, info in current_watched.items() if info.get("status") == "wish"
                        ]
                        target_ids = target_ids[:500] if target_ids else [0]
                    elif only_not_w:
                        exclude_id_set = set(current_watched.keys())
                        exclude_ids = list(exclude_id_set)[:500] if exclude_id_set else None

                    new_random = fetch_random_anime(
                        s_year,
                        s_season,
                        s_genres,
                        s_ex_genres,
                        new_search if new_search else None,
                        ids=target_ids,
                        exclude_ids=exclude_ids,
                        include_adult=s_adult,
                        exclude_id_set=exclude_id_set,
                    )
                    if new_random:
                        existing_ids = {m["id"] for m in st.session_state.all_media}
                        for item in new_random["media"]:
                            if item["id"] not in existing_ids:
                                st.session_state.all_media.append(item)
                        st.rerun()
                    else:
                        st.warning("추가할 수 있는 작품이 없습니다.")
        else:
            if st.session_state.has_next:
                st.markdown(
                    '<div class="auto-load-sentinel"><div class="auto-load-spinner"></div><span>작품 더 불러오는 중...</span></div>',
                    unsafe_allow_html=True,
                )
                with st.container(key="auto_load_trigger_main"):
                    _main_more_clicked = st.button("작품 더 보기", use_container_width=True, key="btn_main_more")
                if _main_more_clicked:
                    st.session_state.page += 1
                    st.rerun()
            else:
                st.info("모든 작품을 불러왔습니다.")

# --- 모바일 검색 키보드 및 드롭다운 입력 UX ---
st.components.v1.html(
    """
    <script>
        function setupInputs() {
            const doc = window.parent.document;
            const inputs = doc.querySelectorAll('input');
            const searchPlaceholders = ["영문 또는 일문 제목", "성우 이름 (영문/일문)", "캐릭터 이름 (영문/일문)", "예: MAPPA, Kyoto Animation", "검색어 입력"];

            inputs.forEach(input => {
                if (input.dataset.animeBound === "true") return;

                if (searchPlaceholders.includes(input.placeholder)) {
                    input.dataset.animeBound = "true";
                    input.type = "search";
                    input.setAttribute("enterkeyhint", "search");
                    input.addEventListener("keydown", (e) => {
                        if (e.key === "Enter") input.blur();
                    });
                    return;
                }

                const container = input.closest('div[data-testid="stSelectbox"], div[data-testid="stMultiSelect"]');
                if (container) {
                    const label = container.querySelector('label');
                    const labelText = label ? label.textContent.trim() : "";
                    const targetLabels = ["검색 대상", "년도", "분기", "포함 장르", "제외 장르", "시청 여부", "시간 단위", "정렬 방식", "표시할 플랫폼 선택"];

                    if (targetLabels.includes(labelText)) {
                        input.dataset.animeBound = "true";
                        input.setAttribute('inputmode', 'none');
                        input.setAttribute('readonly', 'true');
                        input.style.cursor = 'pointer';
                        input.style.caretColor = 'transparent';
                        input.style.userSelect = 'none';
                    }
                }
            });
        }

        if (!window.parent.__animeInputObserverAttached) {
            window.parent.__animeInputObserverAttached = true;
            setupInputs();
            const observer = new MutationObserver(() => setupInputs());
            observer.observe(window.parent.document.body, { childList: true, subtree: true });
        }

        // 모바일 스와이프 제스처로 사이드바 열기(오른쪽 스와이프) / 닫기(왼쪽 스와이프)
        // Streamlit rerun 시 이전 iframe이 해제되며 리스너가 죽는 현상을 막기 위해 기존 리스너를 제거하고 다시 등록합니다.
        (() => {
            const pWin = window.parent;
            const doc = pWin.document;

            if (pWin.__animeSwipeState) {
                const prev = pWin.__animeSwipeState;
                try {
                    prev.doc.removeEventListener('touchstart', prev.onStart, true);
                    prev.doc.removeEventListener('touchend', prev.onEnd, true);
                    prev.doc.removeEventListener('touchcancel', prev.onCancel, true);
                } catch (_) {}
            }

            let startX = 0;
            let startY = 0;
            let startTime = 0;
            let isTracking = false;
            let activeTouchId = null;

            const isSidebarOpen = () => {
                const sb = doc.querySelector('section[data-testid="stSidebar"]');
                if (!sb) return false;
                const expanded = sb.getAttribute('aria-expanded');
                if (expanded === 'true') return true;
                if (expanded === 'false') return false;
                const rect = sb.getBoundingClientRect();
                return rect.width > 50 && rect.right > 50;
            };

            const openSidebar = () => {
                const btn =
                    doc.querySelector('[data-testid="stExpandSidebarButton"] button') ||
                    doc.querySelector('[data-testid="stExpandSidebarButton"]') ||
                    doc.querySelector('[data-testid="collapsedControl"] button') ||
                    doc.querySelector('[data-testid="collapsedControl"]') ||
                    doc.querySelector('button[aria-label*="sidebar" i]');
                if (btn) btn.click();
            };

            const closeSidebar = () => {
                const btn =
                    doc.querySelector('[data-testid="stSidebarCollapseButton"] button') ||
                    doc.querySelector('[data-testid="stSidebarCollapseButton"]') ||
                    doc.querySelector('section[data-testid="stSidebar"] button[data-testid="baseButton-headerNoPadding"]') ||
                    doc.querySelector('section[data-testid="stSidebar"] button[kind="headerNoPadding"]') ||
                    doc.querySelector('section[data-testid="stSidebar"] button[aria-label*="collapse" i]');
                if (btn) btn.click();
            };

            const resetTouch = () => {
                isTracking = false;
                activeTouchId = null;
            };

            const onStart = (e) => {
                if (!e.touches || e.touches.length !== 1) {
                    resetTouch();
                    return;
                }
                const target = e.target;
                if (target && target.closest && target.closest(
                    'input, textarea, [data-baseweb="slider"], [role="dialog"], [data-testid="stPopoverBody"], .user-comment-box'
                )) {
                    resetTouch();
                    return;
                }
                const t = e.touches[0];
                activeTouchId = t.identifier;
                startX = t.clientX;
                startY = t.clientY;
                startTime = Date.now();
                isTracking = true;
            };

            const onCancel = () => {
                resetTouch();
            };

            const onEnd = (e) => {
                if (!isTracking || !e.changedTouches) {
                    resetTouch();
                    return;
                }
                let t = null;
                for (let i = 0; i < e.changedTouches.length; i++) {
                    if (e.changedTouches[i].identifier === activeTouchId) {
                        t = e.changedTouches[i];
                        break;
                    }
                }
                const elapsed = Date.now() - startTime;
                resetTouch();
                if (!t || elapsed > 1000) return;

                const dx = t.clientX - startX;
                const dy = t.clientY - startY;

                // 세로 스크롤 중 오작동 방지: 수평 이동 70px 이상 & 세로 이동의 1.5배 초과
                if (Math.abs(dx) < 70 || Math.abs(dx) <= Math.abs(dy) * 1.5) return;

                const open = isSidebarOpen();
                if (!open && dx > 0) {
                    openSidebar();
                } else if (open && dx < 0) {
                    closeSidebar();
                }
            };

            doc.addEventListener('touchstart', onStart, { passive: true, capture: true });
            doc.addEventListener('touchend', onEnd, { passive: true, capture: true });
            doc.addEventListener('touchcancel', onCancel, { passive: true, capture: true });

            pWin.__animeSwipeState = { doc, onStart, onEnd, onCancel };
        })();

        // 스크롤 하단 도달 시 "작품 더 보기" / "🎲 랜덤 작품 더 보기" 버튼 자동 클릭 (무한 스크롤)
        (() => {
            const pWin = window.parent;
            const doc = pWin.document;

            if (pWin.__animeInfiniteScrollState) {
                const prev = pWin.__animeInfiniteScrollState;
                try {
                    if (prev.observer) prev.observer.disconnect();
                    if (prev.domObserver) prev.domObserver.disconnect();
                    if (prev.timer) pWin.clearTimeout(prev.timer);
                } catch (_) {}
            }

            const state = {
                observer: null,
                domObserver: null,
                timer: null,
                observedBtn: null,
                lastClickAt: 0,
                lastClickedBtn: null,
            };

            const findLoadMoreBtn = () => {
                const buttons = doc.querySelectorAll('button');
                for (const b of buttons) {
                    if (b.disabled) continue;
                    const txt = (b.textContent || '').trim();
                    if (txt === '작품 더 보기' || txt === '🎲 랜덤 작품 더 보기' || txt === '🔄 다른 추천 보기') {
                        return b;
                    }
                }
                return null;
            };

            const isBusy = () => {
                const status = doc.querySelector('[data-testid="stStatusWidget"]');
                if (!status) return false;
                const txt = (status.textContent || '').toLowerCase();
                return txt.includes('running') || txt.includes('실행');
            };

            const triggerClick = (btn) => {
                const now = Date.now();
                if (!btn || btn.disabled || isBusy()) return;
                if (now - state.lastClickAt < 1500) return;
                if (state.lastClickedBtn === btn && now - state.lastClickAt < 5000) return;
                state.lastClickAt = now;
                state.lastClickedBtn = btn;
                btn.click();
            };

            const observer = new IntersectionObserver((entries) => {
                for (const entry of entries) {
                    if (entry.isIntersecting) {
                        triggerClick(entry.target);
                    }
                }
            }, { rootMargin: '300px 0px', threshold: 0.01 });

            const syncTarget = () => {
                const btn = findLoadMoreBtn();
                if (btn === state.observedBtn) return;
                if (state.observedBtn) {
                    observer.unobserve(state.observedBtn);
                }
                state.observedBtn = btn;
                if (btn) {
                    observer.observe(btn);
                }
            };

            syncTarget();
            const domObserver = new MutationObserver(() => {
                if (state.timer) return;
                state.timer = pWin.setTimeout(() => {
                    state.timer = null;
                    syncTarget();
                }, 200);
            });
            domObserver.observe(doc.body, { childList: true, subtree: true });

            state.observer = observer;
            state.domObserver = domObserver;
            pWin.__animeInfiniteScrollState = state;
        })();
    </script>
""",
    height=0,
)

# --- 필터 변경 시 페이지 맨 위로 스크롤 ---
if st.session_state.get("pending_scroll_top"):
    st.session_state.pending_scroll_top = False
    _nonce = st.session_state.get("scroll_top_nonce", 0)
    st.components.v1.html(
        f"""
        <script>
            // nonce: {_nonce}
            (() => {{
                const pWin = window.parent;
                const doc = pWin.document;
                const scrollTopNow = () => {{
                    try {{ pWin.scrollTo({{ top: 0, behavior: 'smooth' }}); }} catch (_) {{ pWin.scrollTo(0, 0); }}
                    const targets = doc.querySelectorAll(
                        '[data-testid="stAppViewContainer"], section.main, [data-testid="stMain"], .main, html, body'
                    );
                    targets.forEach((el) => {{
                        try {{ el.scrollTo({{ top: 0, behavior: 'smooth' }}); }} catch (_) {{ el.scrollTop = 0; }}
                    }});
                }};
                scrollTopNow();
                pWin.setTimeout(scrollTopNow, 150);
            }})();
        </script>
        """,
        height=0,
    )
