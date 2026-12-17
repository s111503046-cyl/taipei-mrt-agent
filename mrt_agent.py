import streamlit as st
import requests
import math
import os
from streamlit_js_eval import get_geolocation

# --- 網頁基礎設定 ---
st.set_page_config(
    page_title="台北捷運趕車決策助手",
    page_icon="🚇",
    layout="centered"
)

# --- 自訂 CSS 美化樣式 ---
st.markdown("""
<style>
    .hero-card {
        background: linear-gradient(135deg, #0070BD 0%, #00A19B 100%);
        padding: 1.5rem;
        border-radius: 16px;
        color: white;
        margin-bottom: 1.2rem;
        box-shadow: 0 4px 12px rgba(0, 112, 189, 0.25);
    }
    .hero-card h1 {
        color: white;
        margin: 0;
        font-size: 1.8rem;
    }
    .hero-card p {
        margin: 0.4rem 0 0 0;
        opacity: 0.92;
        font-size: 0.95rem;
    }
    .line-badge {
        display: inline-block;
        padding: 4px 12px;
        border-radius: 20px;
        color: white;
        font-weight: bold;
        font-size: 0.85rem;
        margin-bottom: 0.5rem;
    }
    .result-box {
        padding: 1.4rem;
        border-radius: 14px;
        text-align: center;
        margin-top: 0.8rem;
        font-size: 1.05rem;
    }
    .result-green {
        background-color: #E8F5E9;
        border: 2px solid #4CAF50;
        color: #1B5E20;
    }
    .result-yellow {
        background-color: #FFF8E1;
        border: 2px solid #FFC107;
        color: #E65100;
    }
    .result-red {
        background-color: #FFEBEE;
        border: 2px solid #F44336;
        color: #B71C1C;
    }
</style>
""", unsafe_allow_html=True)

# --- 頂部漂亮標題卡片 ---
st.markdown("""
<div class="hero-card">
    <h1>🚇 台北捷運趕車決策助手</h1>
    <p>結合自動定位、大站緩衝計算與 TDX 即時動態反推，直接告訴你這班車要不要衝！</p>
</div>
""", unsafe_allow_html=True)

# --- 台北捷運路網圖（優先讀取本機圖片，保證不破圖） ---
with st.expander("🗺️ 查看台北捷運路網圖（點開放大）"):
    OFFICIAL_MAP_PAGE = "https://www.metro.taipei/cp.aspx?n=91974F2B13D997F1"
    local_map_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mrt_map.png")
    if os.path.exists(local_map_path):
        st.image(local_map_path, caption="台北捷運路網圖", use_container_width=True)
    else:
        st.info("💡 若要在這裡直接顯示圖片，請到下方官方網頁存一張路網圖，命名為 **`mrt_map.png`** 並放在跟 `mrt_agent.py` 同一個資料夾即可。")
    st.markdown(f"[🔗 開啟台北捷運官方互動路網圖]({OFFICIAL_MAP_PAGE})")

# --- 側邊欄：把不常用的設定收在左邊，主畫面更乾淨 ---
with st.sidebar:
    st.header("⚙️ 系統設定")
    st.subheader("TDX 即時資料金鑰")
    # 優先從 Streamlit Cloud Secrets 自動讀取（上線後別人不用輸入）
    secret_id = st.secrets.get("TDX_ID", "") if hasattr(st, "secrets") else ""
    secret_secret = st.secrets.get("TDX_SECRET", "") if hasattr(st, "secrets") else ""
    tdx_id = secret_id or st.text_input("TDX Client Id", value="")
    tdx_secret = secret_secret or st.text_input("TDX Client Secret", value="", type="password")
    if secret_id and secret_secret:
        st.success("✅ 已自動載入系統 TDX 金鑰，可直接查詢即時班次！")
    else:
        st.caption("💡 若未設定 Secrets，可在此手動貼上金鑰。")

# --- 台北捷運資料庫 ---
LINE_CODES = {
    "文湖線 (BR)": "BR",
    "淡水信義線 (R)": "R",
    "松山新店線 (G)": "G",
    "中和新蘆線 (O)": "O",
    "板南線 (BL)": "BL",
    "環狀線 (Y)": "Y"
}

LINE_COLORS = {
    "文湖線 (BR)": "#C48C31",
    "淡水信義線 (R)": "#E3002C",
    "松山新店線 (G)": "#008659",
    "中和新蘆線 (O)": "#F8B61C",
    "板南線 (BL)": "#0070BD",
    "環狀線 (Y)": "#FFDB00"
}

MRT_DATA = {
    "文湖線 (BR)": {
        "directions": ["往南港展覽館", "往動物園"],
        "stations": [
            "動物園", "木柵", "萬芳社區", "萬芳醫院", "辛亥", "麟光", "六張犁",
            "科技大樓", "大安", "忠孝復興", "南京復興", "中山國中", "松山機場",
            "大直", "劍南路", "西湖", "港墘", "文德", "內湖", "大湖公園",
            "葫洲", "東湖", "南港軟體園區", "南港展覽館"
        ],
        # 相鄰兩站實際行駛秒數（含停站，長度 = 站數 - 1）
        "segment_secs": [
            90, 95, 110, 105, 115, 95, 95, 90, 105, 95, 90, 115,
            210, 120, 110, 95, 100, 110, 105, 125, 115, 100, 95
        ]
    },
    "淡水信義線 (R)": {
        "directions": ["往淡水 / 北投", "往象山 / 大安"],
        "stations": [
            "淡水", "紅樹林", "竹圍", "關渡", "忠義", "復興崗", "北投", "新北投",
            "奇岩", "唭哩岸", "石牌", "明德", "芝山", "士林", "劍潭", "圓山",
            "民權西路", "雙連", "中山", "台北車站", "台大醫院", "中正紀念堂",
            "東門", "大安森林公園", "大安", "信義安和", "台北101/世貿", "象山"
        ],
        "segment_secs": [
            180, 150, 140, 105, 105, 130, 120, 105, 105, 105, 95, 105, 105,
            100, 120, 105, 85, 85, 95, 95, 100, 120, 100, 95, 105, 100, 110
        ]
    },
    "松山新店線 (G)": {
        "directions": ["往松山", "往新店 / 台電大樓"],
        "stations": [
            "新店", "新店區公所", "七張", "小碧潭", "大坪林", "景美", "萬隆",
            "公館", "台電大樓", "古亭", "中正紀念堂", "小南門", "西門", "北門",
            "中山", "松江南京", "南京復興", "台北小巨蛋", "南京三民", "松山"
        ],
        "segment_secs": [
            105, 100, 150, 105, 115, 110, 125, 100, 105, 100, 90, 90, 100,
            95, 110, 105, 105, 110, 120
        ]
    },
    "中和新蘆線 (O)": {
        "directions": ["往迴龍 / 蘆洲", "往南勢角"],
        "stations": [
            "南勢角", "景安", "永安市場", "頂溪", "古亭", "東門", "忠孝新生",
            "松江南京", "行天宮", "中山國小", "民權西路", "大橋頭", "台北橋",
            "菜寮", "三重", "先嗇宮", "頭前庄", "新莊", "輔大", "丹鳳", "迴龍",
            "三重國小", "三和國中", "徐匯中學", "三民高中", "蘆洲"
        ],
        "segment_secs": [
            105, 100, 105, 180, 120, 105, 105, 95, 100, 90, 95, 115, 110,
            105, 130, 120, 110, 125, 115, 125, 120, 110, 105, 105, 110
        ]
    },
    "板南線 (BL)": {
        "directions": ["往南港展覽館", "往頂埔 / 亞東醫院"],
        "stations": [
            "頂埔", "永寧", "土城", "海山", "亞東醫院", "府中", "板橋", "新埔",
            "江子翠", "龍山寺", "西門", "台北車站", "善導寺", "忠孝新生",
            "忠孝復興", "忠孝敦化", "國父紀念館", "市政府", "永春", "後山埤",
            "昆陽", "南港", "南港展覽館"
        ],
        "segment_secs": [
            165, 115, 115, 130, 110, 105, 115, 100, 145, 110, 110, 95,
            100, 105, 95, 95, 95, 100, 100, 115, 115, 110
        ]
    },
    "環狀線 (Y)": {
        "directions": ["往新北產業園區", "往大坪林"],
        "stations": [
            "大坪林", "十四張", "秀朗橋", "景平", "景安", "中和", "橋和",
            "中原", "板新", "板橋", "新埔民生", "頭前庄", "幸福", "新北產業園區"
        ],
        "segment_secs": [
            155, 115, 105, 105, 115, 100, 105, 115, 110, 135, 135, 105, 125
        ]
    }
}

def calc_segment_travel_sec(segment_secs, idx_a, idx_b):
    """加總兩個站 index 之間各段的行駛時間（秒）"""
    low, high = min(idx_a, idx_b), max(idx_a, idx_b)
    return sum(segment_secs[low:high])

BIG_STATIONS = {"台北車站": 90, "板橋": 75, "南港展覽館": 70, "忠孝復興": 65, "西門": 60}

# --- 台北捷運全站 GPS 經緯度座標（共 117 站，含六條主線及支線） ---
STATION_COORDS = {
    # 文湖線 (BR)
    "動物園": (24.9982, 121.5793),
    "木柵": (24.9983, 121.5731),
    "萬芳社區": (24.9986, 121.5681),
    "萬芳醫院": (24.9994, 121.5582),
    "辛亥": (25.0055, 121.5571),
    "麟光": (25.0185, 121.5588),
    "六張犁": (25.0238, 121.5531),
    "科技大樓": (25.0261, 121.5434),
    "大安": (25.0329, 121.5435),
    "忠孝復興": (25.0416, 121.5438),
    "南京復興": (25.0523, 121.5440),
    "中山國中": (25.0609, 121.5442),
    "松山機場": (25.0630, 121.5519),
    "大直": (25.0794, 121.5469),
    "劍南路": (25.0849, 121.5556),
    "西湖": (25.0821, 121.5672),
    "港墘": (25.0800, 121.5751),
    "文德": (25.0785, 121.5848),
    "內湖": (25.0837, 121.5944),
    "大湖公園": (25.0838, 121.6021),
    "葫洲": (25.0727, 121.6072),
    "東湖": (25.0672, 121.6115),
    "南港軟體園區": (25.0599, 121.6160),
    "南港展覽館": (25.0553, 121.6175),

    # 淡水信義線 (R)
    "淡水": (25.1678, 121.4457),
    "紅樹林": (25.1540, 121.4589),
    "竹圍": (25.1369, 121.4594),
    "關渡": (25.1256, 121.4671),
    "忠義": (25.1309, 121.4734),
    "復興崗": (25.1375, 121.4854),
    "北投": (25.1318, 121.4986),
    "新北投": (25.1369, 121.5026),
    "奇岩": (25.1255, 121.5011),
    "唭哩岸": (25.1209, 121.5062),
    "石牌": (25.1145, 121.5156),
    "明德": (25.1097, 121.5188),
    "芝山": (25.1030, 121.5225),
    "士林": (25.0935, 121.5262),
    "劍潭": (25.0849, 121.5250),
    "圓山": (25.0713, 121.5201),
    "民權西路": (25.0629, 121.5193),
    "雙連": (25.0578, 121.5206),
    "中山": (25.0527, 121.5204),
    "台北車站": (25.0478, 121.5170),
    "台大醫院": (25.0413, 121.5161),
    "中正紀念堂": (25.0327, 121.5183),
    "東門": (25.0339, 121.5287),
    "大安森林公園": (25.0333, 121.5356),
    "信義安和": (25.0333, 121.5536),
    "台北101/世貿": (25.0330, 121.5633),
    "象山": (25.0328, 121.5697),

    # 松山新店線 (G)
    "新店": (24.9579, 121.5376),
    "新店區公所": (24.9675, 121.5414),
    "七張": (24.9750, 121.5429),
    "小碧潭": (24.9719, 121.5303),
    "大坪林": (24.9829, 121.5413),
    "景美": (24.9931, 121.5408),
    "萬隆": (25.0018, 121.5391),
    "公館": (25.0149, 121.5342),
    "台電大樓": (25.0207, 121.5282),
    "古亭": (25.0265, 121.5229),
    "小南門": (25.0355, 121.5105),
    "西門": (25.0421, 121.5081),
    "北門": (25.0496, 121.5102),
    "松江南京": (25.0520, 121.5331),
    "台北小巨蛋": (25.0517, 121.5515),
    "南京三民": (25.0516, 121.5646),
    "松山": (25.0500, 121.5777),

    # 中和新蘆線 (O)
    "南勢角": (24.9900, 121.5092),
    "景安": (24.9939, 121.5050),
    "永安市場": (25.0029, 121.5112),
    "頂溪": (25.0138, 121.5155),
    "忠孝新生": (25.0424, 121.5329),
    "行天宮": (25.0598, 121.5332),
    "中山國小": (25.0626, 121.5264),
    "大橋頭": (25.0633, 121.5128),
    "台北橋": (25.0633, 121.5008),
    "菜寮": (25.0602, 121.4919),
    "三重": (25.0558, 121.4847),
    "先嗇宮": (25.0465, 121.4719),
    "頭前庄": (25.0397, 121.4617),
    "新莊": (25.0361, 121.4525),
    "輔大": (25.0327, 121.4355),
    "丹鳳": (25.0289, 121.4227),
    "迴龍": (25.0218, 121.4117),
    "三重國小": (25.0703, 121.4969),
    "三和國中": (25.0768, 121.4864),
    "徐匯中學": (25.0807, 121.4797),
    "三民高中": (25.0856, 121.4733),
    "蘆洲": (25.0915, 121.4644),

    # 板南線 (BL)
    "頂埔": (24.9601, 121.4205),
    "永寧": (24.9667, 121.4361),
    "土城": (24.9731, 121.4444),
    "海山": (24.9853, 121.4488),
    "亞東醫院": (24.9980, 121.4525),
    "府中": (25.0086, 121.4594),
    "板橋": (25.0143, 121.4638),
    "新埔": (25.0235, 121.4683),
    "江子翠": (25.0300, 121.4724),
    "龍山寺": (25.0353, 121.5000),
    "善導寺": (25.0448, 121.5232),
    "忠孝敦化": (25.0415, 121.5511),
    "國父紀念館": (25.0413, 121.5576),
    "市政府": (25.0411, 121.5652),
    "永春": (25.0409, 121.5763),
    "後山埤": (25.0451, 121.5825),
    "昆陽": (25.0505, 121.5933),
    "南港": (25.0521, 121.6067),

    # 環狀線 (Y)
    "十四張": (24.9845, 121.5273),
    "秀朗橋": (24.9906, 121.5245),
    "景平": (24.9922, 121.5159),
    "中和": (25.0018, 121.4959),
    "橋和": (25.0044, 121.4906),
    "中原": (25.0084, 121.4841),
    "板新": (25.0145, 121.4723),
    "新埔民生": (25.0259, 121.4668),
    "幸福": (25.0499, 121.4601),
    "新北產業園區": (25.0616, 121.4599),
}

def calc_distance_m(lat1, lon1, lat2, lon2):
    R = 6371000
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return int(2 * R * math.atan2(math.sqrt(a), math.sqrt(1 - a)))

def calc_bearing(lat1, lon1, lat2, lon2):
    dlon = math.radians(lon2 - lon1)
    lat1, lat2 = math.radians(lat1), math.radians(lat2)
    x = math.sin(dlon) * math.cos(lat2)
    y = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(dlon)
    deg = (math.degrees(math.atan2(x, y)) + 360) % 360
    dirs = ["北", "東北", "東", "東南", "南", "西南", "西", "西北"]
    return dirs[round(deg / 45) % 8]

def get_real_mrt_time(client_id, client_secret, station_name, line_code, stations_in_line, segment_secs, is_forward, dest_keywords):
    auth_url = "https://tdx.transportdata.tw/auth/realms/TDXConnect/protocol/openid-connect/token"
    auth_data = {
        "grant_type": "client_credentials",
        "client_id": client_id,
        "client_secret": client_secret,
    }
    token_res = requests.post(auth_url, data=auth_data, timeout=10)
    token_res.raise_for_status()
    access_token = token_res.json()["access_token"]

    headers = {"Authorization": f"Bearer {access_token}"}
    api_url = "https://tdx.transportdata.tw/api/basic/v2/Rail/Metro/LiveBoard/TRTC?$format=JSON"
    res = requests.get(api_url, headers=headers, timeout=10)
    res.raise_for_status()
    data = res.json()

    if not data:
        return None, [], None

    line_items = [
        m for m in data
        if m.get("LineID") == line_code and m.get("EstimateTime") is not None
    ]
    line_all_debug = [
        f"{m.get('StationName', {}).get('Zh_tw', '?')}（往 {m.get('DestinationStationName', {}).get('Zh_tw', '?')}，約 {m.get('EstimateTime', '?')} 分）"
        for m in line_items
    ]

    dir_items = [
        m for m in line_items
        if any(k in m.get("DestinationStationName", {}).get("Zh_tw", "").replace("臺", "台") for k in dest_keywords)
    ]

    target = station_name.replace("臺", "台")

    # 1️⃣ 優先找「本站」直接進站的列車
    exact_matches = [
        m for m in dir_items
        if m.get("StationName", {}).get("Zh_tw", "").replace("臺", "台") == target
    ]
    if exact_matches:
        exact_matches.sort(key=lambda x: x["EstimateTime"])
        return exact_matches[0], line_all_debug, None

    # 2️⃣ 本站沒資料時，利用同方向「上游站」來車 + 每站實際行駛秒數表自動反推
    norm_stations = [s.replace("臺", "台") for s in stations_in_line]
    if target not in norm_stations:
        return None, line_all_debug, None
    target_idx = norm_stations.index(target)

    candidates = []
    for m in dir_items:
        s_name = m.get("StationName", {}).get("Zh_tw", "").replace("臺", "台")
        if s_name not in norm_stations:
            continue
        s_idx = norm_stations.index(s_name)
        if is_forward and s_idx < target_idx:
            stops_away = target_idx - s_idx
        elif (not is_forward) and s_idx > target_idx:
            stops_away = s_idx - target_idx
        else:
            continue

        travel_sec = calc_segment_travel_sec(segment_secs, s_idx, target_idx)
        est_sec = int(m.get("EstimateTime", 0) * 60) + travel_sec
        candidates.append((est_sec, travel_sec, stops_away, s_name, m))

    if candidates:
        candidates.sort(key=lambda x: x[0])
        est_sec, travel_sec, stops_away, from_station, best_m = candidates[0]
        estimate_info = {
            "est_sec": est_sec,
            "travel_sec": travel_sec,
            "stops_away": stops_away,
            "from_station": from_station,
            "dest_name": best_m.get("DestinationStationName", {}).get("Zh_tw", "")
        }
        return None, line_all_debug, estimate_info

    return None, line_all_debug, None

# --- 區塊 1：手動選擇你所在的站（也可以切換成 GPS） ---
with st.container(border=True):
    st.subheader("1️⃣ 你目前在哪個捷運站？")

    loc_mode = st.radio(
        "定位方式",
        ["✋ 我自己選現在在哪一站", "📍 用 GPS 自動抓最近站"],
        horizontal=True,
        key="loc_mode"
    )

    if loc_mode == "✋ 我自己選現在在哪一站":
        col1, col2 = st.columns(2)
        with col1:
            line = st.selectbox("1. 選擇你所在的捷運路線", list(MRT_DATA.keys()), key="manual_line")
        with col2:
            station = st.selectbox("2. 選擇你現在所在的站", MRT_DATA[line]["stations"], key="manual_station")
        distance = st.slider("3. 你距離這個站入口多遠？（公尺）", min_value=0, max_value=500, value=220, step=10, key="manual_dist")
    else:
        loc = get_geolocation()
        if loc:
            user_lat = loc["coords"]["latitude"]
            user_lon = loc["coords"]["longitude"]
            nearest = min(
                STATION_COORDS.items(),
                key=lambda kv: calc_distance_m(user_lat, user_lon, kv[1][0], kv[1][1])
            )
            station, (st_lat, st_lon) = nearest
            distance = calc_distance_m(user_lat, user_lon, st_lat, st_lon)
            compass = calc_bearing(user_lat, user_lon, st_lat, st_lon)
            line = next((l for l, d in MRT_DATA.items() if station in d["stations"]), list(MRT_DATA.keys())[0])
            st.success(f"🧭 GPS 已定位！你在 **{station}站**（{line}）附近，往 **{compass}方** 走約 **{distance} 公尺**。")
        else:
            st.info("正在抓取 GPS 位置... 如果抓不到，直接點上面的「✋ 我自己選現在在哪一站」就好。")
            line = list(MRT_DATA.keys())[0]
            station = MRT_DATA[line]["stations"][0]
            distance = 220

    badge_color = LINE_COLORS[line]
    text_color = "#333333" if line == "環狀線 (Y)" else "white"
    st.markdown(
        f'<span class="line-badge" style="background-color:{badge_color}; color:{text_color};">目前起點：{line} · {station}站</span>',
        unsafe_allow_html=True
    )

    is_raining = st.checkbox("🌧️ 外面正在下雨（步行速度會變慢）", key="is_raining")

    # --- 步行速度計算依據說明 ---
    with st.expander("ℹ️ 步行速度是如何計算的？（平均步速依據說明）"):
        st.markdown("""
        本系統採用交通工程與行人通行研究中常見的**成人平均步行速度基準值**，避免手機 GPS 短距離漂移造成誤差：
        - **☀️ 晴天預設步速：`1.25 公尺／秒`**（約 **4.5 公里／小時**，接近一般人正常快步通勤的平均值）
        - **🌧️ 雨天折減步速：`1.00 公尺／秒`**（晴天步速 × **80%**，考量撐傘、閃避積水與人潮減速）
        - **🚪 進站至月台緩衝時間**：一般站預留 **45 秒**；大型轉乘站（台北車站 90 秒、板橋 75 秒、南港展覽館 70 秒、忠孝復興 65 秒、西門 60 秒）依動線長度額外加計。
        """)

# --- 區塊 2：列車時間來源 ---
with st.container(border=True):
    st.subheader("2️⃣ 列車到站時間")

    dir_options = MRT_DATA[line]["directions"]
    selected_dir = st.radio(
        "🧭 選擇搭乘方向（二選一）",
        dir_options,
        horizontal=True,
        key="train_dir"
    )

    stations_in_line = MRT_DATA[line]["stations"]
    segment_secs = MRT_DATA[line]["segment_secs"]
    is_forward = (selected_dir == dir_options[0])
    if is_forward:
        dest_keywords = stations_in_line[-3:]
    else:
        dest_keywords = stations_in_line[:3]

    use_real = st.toggle("使用 TDX 真實即時到站時間", value=bool(tdx_id and tdx_secret))

    next_train_sec = None
    real_dest = selected_dir

    if use_real:
        if not (tdx_id and tdx_secret):
            st.warning("請先點開左上角側邊欄「⚙️ 系統設定」，填入 TDX 金鑰。")
        elif st.button(f"🔄 查詢 {station}站「{selected_dir}」真實班次", use_container_width=True):
            with st.spinner(f"正在查詢 {station}站（{selected_dir}）即時列車..."):
                try:
                    train_info, line_all, estimate_info = get_real_mrt_time(
                        tdx_id, tdx_secret, station, LINE_CODES[line],
                        stations_in_line, segment_secs, is_forward, dest_keywords
                    )
                    if train_info:
                        est_min = train_info.get("EstimateTime", 0)
                        dest_name = train_info.get("DestinationStationName", {}).get("Zh_tw", selected_dir)
                        st.session_state["real_sec"] = max(10, int(est_min * 60))
                        st.session_state["real_dest"] = f"往 {dest_name}"
                        label = "列車進站中！（不到 1 分鐘）" if est_min == 0 else f"約 {est_min} 分鐘後進站"
                        st.success(f"✅ {train_info.get('StationName', {}).get('Zh_tw', station)}站（{st.session_state['real_dest']}）：**{label}**")
                    elif estimate_info:
                        est_sec = estimate_info["est_sec"]
                        st.session_state["real_sec"] = est_sec
                        st.session_state["real_dest"] = f"往 {estimate_info['dest_name']}（站間行駛推算）"
                        st.info(
                            f"🧮 **已依各站實際行駛時間反推！**\n\n"
                            f"TDX 目前沒有「{station}站」的直接進站資料，但偵測到往同方向的列車正在 **{estimate_info['from_station']}站** 進站"
                            f"（中間相隔 **{estimate_info['stops_away']} 站**，累計站間行駛時間 **{estimate_info['travel_sec']} 秒**）。\n\n"
                            f"👉 預估約 **{est_sec // 60} 分 {est_sec % 60} 秒（共 {est_sec} 秒）** 後抵達 {station}站！"
                        )
                    else:
                        st.warning(f"目前連「{station}站（{selected_dir}）」的上游也查無進站資料，請切換回模擬模式。")
                        with st.expander("🔍 查看 TDX 當下在這條線回傳的真實資料（除錯用）"):
                            if line_all:
                                st.write(line_all)
                            else:
                                st.caption("TDX 當下沒有回傳這條路線的任何進站資料。")
                except Exception as e:
                    st.error(f"查詢 TDX 失敗：{e}")

        if "real_sec" in st.session_state:
            next_train_sec = st.session_state["real_sec"]
            real_dest = st.session_state["real_dest"]
    else:
        next_train_sec = st.slider("模擬下一班列車多久進站？（秒）", min_value=10, max_value=300, value=120, step=10)

# --- 區塊 3：決策結果儀表板 ---
if next_train_sec is not None:
    base_speed = 1.25  # 晴天成人平均步行速度 (m/s)
    walk_speed = round(base_speed * 0.8, 2) if is_raining else base_speed
    gate_to_platform_sec = BIG_STATIONS.get(station, 45)
    estimated_time = int(distance / walk_speed) + gate_to_platform_sec
    diff = next_train_sec - estimated_time
    after_train_sec = next_train_sec + 180

    st.subheader("3️⃣ 📊 即時趕車決策")

    if distance > 300:
        st.info(f"📍 目前距離 **{station}站** 還有 **{distance} 公尺**，尚未進入 300 公尺提醒範圍。")
    else:
        m1, m2, m3 = st.columns(3)
        m1.metric(
            "🚶 預估走到月台",
            f"{estimated_time} 秒",
            f"步速 {walk_speed} m/s · 緩衝 {gate_to_platform_sec} 秒"
        )
        m2.metric("🚇 列車剩餘進站", f"{next_train_sec} 秒", real_dest)
        m3.metric("⏱️ 時間差（餘裕）", f"{diff} 秒", "趕得上" if diff >= 0 else "來不及")

        if diff >= 30:
            st.markdown(f"""
            <div class="result-box result-green">
                <h2 style="margin:0;">🟢 慢慢走就好！</h2>
                <p style="margin:0.4rem 0 0 0;">時間很充裕，提早約 <b>{diff} 秒</b> 到月台，完全不用跑。</p>
            </div>
            """, unsafe_allow_html=True)
        elif 0 <= diff < 30:
            st.markdown(f"""
            <div class="result-box result-yellow">
                <h2 style="margin:0;">🟡 建議快走／小跑！</h2>
                <p style="margin:0.4rem 0 0 0;">只剩 <b>{diff} 秒</b> 的餘裕，加快腳步趕得上 <b>{real_dest}</b> 的這班車！</p>
            </div>
            """, unsafe_allow_html=True)
        else:
            st.markdown(f"""
            <div class="result-box result-red">
                <h2 style="margin:0;">🔴 別衝了，會白跑一趟！</h2>
                <p style="margin:0.4rem 0 0 0;">這班車估計來不及（差 <b>{abs(diff)} 秒</b>）。下一班約 <b>{after_train_sec // 60} 分鐘</b> 後到，安心慢慢走吧。</p>
            </div>
            """, unsafe_allow_html=True)