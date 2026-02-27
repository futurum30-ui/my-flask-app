import re
import folium
import json
import sqlite3
import pandas as pd
import random
import plotly.express as px
import branca.colormap as cm
from folium.plugins import Search, TimestampedGeoJson
from folium import CircleMarker
from folium import FeatureGroup, DivIcon, Element
from datetime import datetime, timedelta

DB_PATH = "data/dashboard.db"

def add_region_layer(map_obj, geojson_data, new_color_dict, data_values, fixed_counts, status_df, civil_week_df, academy_week_df):

    # ----------------------
    # 날짜 계산 (오늘·내일)
    # ----------------------
    weekday_map = {0: "월", 1: "화", 2: "수", 3: "목", 4: "금", 5: "토", 6: "일"}
    today = datetime.now()
    tomorrow = today + timedelta(days=1)
    today_str = f"{today.month}.{today.day}.({weekday_map[today.weekday()]})"
    tomorrow_str = f"{tomorrow.month}.{tomorrow.day}.({weekday_map[tomorrow.weekday()]})"
    
    new_min_val = min(data_values.values())
    new_max_val = max(data_values.values())
    colormap = cm.linear.YlOrRd_09.scale(new_min_val, new_max_val)  # 연속형 색상 스케일

    def style_function(feature):
        region = feature['properties']['SIG_KOR_NM']
        return {
            'fillColor': new_color_dict.get(region, 'gray'),
            'color': 'black',
            'weight': 2,
            'fillOpacity': 0.6,
            'dashArray': '0'
        }

    # 각 권역에 대한 팝업 콘텐츠를 생성합니다.
    for feature in geojson_data["features"]:
        region = feature["properties"]["SIG_KOR_NM"]
        # status_df에서 해당 권역 데이터 조회 (컬럼 "권역명" 기준)
        status_row = status_df[status_df["권역명"] == region]
        if not status_row.empty:
            row = status_row.iloc[0]
            m_pop = row.get("모집홍보관", "정보 없음")
            hs_support = row.get("학사 지원자현황", "정보 없음")
            civil_support = row.get("민간부사관 지원자현황", "정보 없음")
            actual = row.get("실시사항", "정보 없음")
            schedule_text = row.get("예정사항", "정보 없음")
            # '고등학교 수'와 '대학교 수' 값 추가
            high_school_count = row.get("고등학교수", "정보 없음")
            university_count = row.get("대학교수", "정보 없음")
        else:
            m_pop = hs_support = civil_support = actual = schedule_text = "정보 없음"
            high_school_count = university_count = "정보 없음"

        # ────────────────────────────────────────────────────────────
        # 민간부사관 차트: "오늘 주차" 제외, 과거 8개 주차만
        # ────────────────────────────────────────────────────────────
        conn = sqlite3.connect("data/dashboard.db")
        # 현재 ISO 주차
        current_week = datetime.now().isocalendar()[1]
        df_temp = pd.read_sql_query("""
            SELECT week_number, applicant_count
              FROM Region_civil_week_long
             WHERE region_name = ?
               AND week_number < ?
             ORDER BY week_number DESC
             LIMIT 8
        """, conn, params=(region, current_week))
        conn.close()

        if not df_temp.empty:
            # 오름차순으로 뒤집어서
            df_temp = df_temp.sort_values("week_number")
            # "12주차"처럼 정수 주차 라벨 붙이기
            df_temp["주차"] = df_temp["week_number"].astype(int).astype(str) + "주차"
            df_week_civil = df_temp[["주차", "applicant_count"]].rename(columns={"applicant_count": "지원자수"})

            fig_civil = px.line(
                df_week_civil,
                x="주차",
                y="지원자수",
                markers=True,
                title="주차별 지원자 추이(민간부사관)"
            )
            fig_civil.update_layout(
                margin=dict(l=10, r=10, t=30, b=10),
                width=300,
                height=200,
                xaxis_title=""
            )
            fig_civil.update_traces(line=dict(color="red"))
            civil_chart_html = fig_civil.to_html(full_html=False, include_plotlyjs='cdn').replace('"', '&quot;')
            iframe_civil = (
                f'<iframe srcdoc="{civil_chart_html}" '
                f'width="100%" height="220" frameborder="0"></iframe>'
            )
        else:
            iframe_civil = "<div>주차별 데이터 없음</div>"


        # ────────────────────────────────────────────────────────────
        # 학사장교 차트: "오늘 주차" 제외, 과거 8개 주차만 (동일 로직)
        # ────────────────────────────────────────────────────────────
        conn = sqlite3.connect(DB_PATH)
        df_temp_ac = pd.read_sql_query("""
            SELECT week_number, applicant_count
            FROM Region_academy_week_long
            WHERE region_name = ?
            AND week_number < ?
            ORDER BY week_number DESC
            LIMIT 8
        """, conn, params=(region, current_week))
        conn.close()

        if not df_temp_ac.empty:
            df_temp_ac = df_temp_ac.sort_values("week_number")
            df_temp_ac["주차"] = df_temp_ac["week_number"].astype(int).astype(str) + "주차"
            df_week_academy = df_temp_ac[["주차", "applicant_count"]].rename(columns={"applicant_count": "지원자수"})

            fig_academy = px.line(
                df_week_academy,
                x="주차",
                y="지원자수",
                markers=True,
                title="주차별 지원자 추이(학사장교)"
            )
            fig_academy.update_layout(
                margin=dict(l=10, r=10, t=30, b=10),
                width=300,
                height=200,
                xaxis_title=""
            )
            academy_chart_html = fig_academy.to_html(full_html=False, include_plotlyjs='cdn').replace('"', '&quot;')
            iframe_academy = (
                f'<iframe srcdoc="{academy_chart_html}" '
                f'width="100%" height="220" frameborder="0"></iframe>'
            )
        else:
            iframe_academy = "<div>주차별 데이터 없음</div>"
        # 여기서는 전역의 .popup-content 대신 .region-popup-content 클래스를 사용합니다.
        popup_content = (
            f'<div class="region-popup-content">'
            f'<span class="popup-title">{region} (고등학교 수 : {high_school_count}, 대학교 수 : {university_count})</span><br>'
            f'<div class="popup-section">모집홍보관 : {m_pop}</div>'
            f'<div class="popup-section"><u class="popup-section-title">지원자현황</u><br>학사 : {hs_support}명, 민간 부사관 : {civil_support}명</div>'
            # ↓ 여기부터 수정
            f'<div class="popup-section"><u class="popup-section-title">{today_str} 실시사항</u><br>{actual}</div>'
            f'<div class="popup-section"><u class="popup-section-title">{tomorrow_str} 예정사항</u><br>{schedule_text}</div>'
            # ↑ 여기까지
            f'<hr>'
            f'<div class="popup-chart">{iframe_civil}</div>'
            f'<div class="popup-chart">{iframe_academy}</div>'
            f'</div>'
        )
        feature["properties"]["popup_html"] = popup_content

    region_layer = folium.FeatureGroup(name="RegionLayer", show=True)
    folium.GeoJson(
        geojson_data,
        name="RegionGeo",
        style_function=style_function,
        popup=folium.GeoJsonPopup(fields=["popup_html"], labels=False, parse_html=True)
    ).add_to(region_layer)
    region_layer.add_to(map_obj)

    # 전역이 아닌 해당 팝업에만 적용할 전용 CSS를 추가합니다.
    popup_style = """
    <style>
        .region-popup-content {
            background: rgba(255,255,255,0.8);
            padding: 8px;
            border: 1px solid black;
            width: 90vw;
            max-width: 350px;
            font-size: 12px;
        }
        .popup-title {
            font-size: 18px;
            font-weight: bold;
        }
        .popup-section {
            margin-top: 8px;
        }
        .popup-section-title {
            text-decoration: underline;
            font-weight: bold;
        }
        /* 차트를 감싸는 컨테이너의 위, 아래 마진 제거 */
        .popup-chart {
            margin-top: 1px;
            margin-bottom: 0;
        }
        /* iframe 기본 마진/패딩 제거 */
        .region-popup-content iframe {
            display: block;
            margin: 0;
            padding: 0;
            width: 100%;
            border: none;
        }
        /* <hr> 태그의 마진, 패딩 제거 */
        .region-popup-content hr {
            margin: 0;
            padding: 0;
        }
        @media (max-width: 767px) {
            .region-popup-content {
                padding: 16px;
                width: auto;
                max-width: 400px;
                max-height: 400px;
                overflow-y: auto;
            }
        }
    </style>
    """
    map_obj.get_root().html.add_child(folium.Element(popup_style))

    return map_obj

##여기까지 공부함
def add_high_school_layer(map_obj, high_school_df):
    """고등학교 위치 레이어 추가 (레이어 이름을 '고등학교'로 지정)"""
    high_school_layer = folium.FeatureGroup(name="고등학교", show=False)
    for idx, row in high_school_df.iterrows():
        popup_text = (
            '<style>'
            '  .highschool-popup-content {'
            '    height: 400px !important;'
            '    overflow: hidden;'
            '  }'
            '</style>'
            f'<div class="highschool-popup-content">'
            f"<b>{row['학교명']}</b><br><hr>"
            f"주소: {row['소재지도로명주소']}<br>"
            f"대표번호: {row['학교 대표번호']}<br><hr>"
            f"최근 5개년 지원자 및 선발자 수<br>"
            f"21년 데이터 : {row['21년 지원자수']}<br>"
            f"22년 데이터 : {row['22년 지원자수']}<br>"
            f"23년 데이터 : {row['23년 지원자수']}<br>"
            f"24년 데이터 : {row['24년 지원자수']}<br>"
            f"<u><b>25년 데이터 : {row['25년 지원자수']}</b></u><br>"
            "</div>"
        )
        iframe = folium.IFrame(popup_text, width=350, height=400)
        popup = folium.Popup(iframe, max_width=350, height=150)
        marker_color = "blue"
        folium.CircleMarker(
            location=[row['위도'], row['경도']],
            radius=3,
            popup=popup,
            color=marker_color,
            fill=True,
            fill_color=marker_color
        ).add_to(high_school_layer)
    high_school_layer.add_to(map_obj)
    return map_obj

def add_university_layer(map_obj, uni_df):
    """대학교 위치 레이어 추가 (레이어 이름을 '대학교'로 지정)"""
    university_layer = folium.FeatureGroup(name="대학교", show=False)
    for idx, row in uni_df.iterrows():
        popup_text = (
            '<style>'
            '  .highschool-popup-content {'
            '    height: 400px !important;'
            '    overflow: hidden;'
            '  }'
            '</style>'
            f'<div class="highschool-popup-content">'
            f"<b>{row['학교명']}</b><br><hr>"
            f"주소: {row['소재지도로명주소']}<br>"
            f"전화번호: {row['학교 대표번호']}<br>"
            f"홈페이지: {row['홈페이지']}<br><hr>"
            f"최근 5개년 지원자 및 선발자 수<br>"
            f"21년 데이터 : {row['21년 지원자수']}<br>"
            f"22년 데이터 : {row['22년 지원자수']}<br>"
            f"23년 데이터 : {row['23년 지원자수']}<br>"
            f"24년 데이터 : {row['24년 지원자수']}<br>"
            f"<u><b>25년 데이터 : {row['25년 지원자수']}</b></u><br>"
            "</div>"
        )
        iframe = folium.IFrame(popup_text, width=350, height=400)
        popup = folium.Popup(iframe, max_width=350, height=150)
        marker_color = "green"
        folium.CircleMarker(
            location=[row['위도'], row['경도']],
            radius=4,
            popup=popup,
            color=marker_color,
            fill=True,
            fill_color='green'
        ).add_to(university_layer)
    university_layer.add_to(map_obj)
    return map_obj

def add_promoted_school_layer(map_obj, high_school_df, uni_df):
    """홍보한 고등학교 및 대학교 강조 레이어 추가 (레이어 이름을 '홍보실시현황'으로 지정)"""
    df_promoted_high = high_school_df[high_school_df["홍보한 학교"] == True]
    df_promoted_uni = uni_df[uni_df["홍보한 학교"] == True]
    pulse_css = """
    <style>
    @keyframes pulsate {
      0% { transform: scale(1); opacity: 1; }
      50% { transform: scale(1.5); opacity: 0.5; }
      100% { transform: scale(1); opacity: 1; }
    }
    .pulse {
      width: 20px;
      height: 20px;
      border: 2px solid red;
      border-radius: 50%;
      background: transparent;
      animation: pulsate 1s ease-out infinite;
    }
    </style>
    """
    map_obj.get_root().html.add_child(folium.Element(pulse_css))
    promoted_layer = folium.FeatureGroup(name="홍보실시현황", show=False)
    
    # 고등학교 데이터 추가
    for idx, row in df_promoted_high.iterrows():
        popup_text = (
            '<style>'
            '  .highschool-popup-content {'
            '    height: 200px !important;'
            '    overflow: hidden;'
            '  }'
            '</style>'
            f'<div class="highschool-popup-content">'
            f"<b>{row['학교명']}</b><br><hr>"
            f"최근 5개년 임관자 및 지원자 수<br>"
            f"21년 지원자수 : {row['21년 지원자수']}<br>"
            f"22년 지원자수 : {row['22년 지원자수']}<br>"
            f"23년 지원자수 : {row['23년 지원자수']}<br>"
            f"24년 지원자수 : {row['24년 지원자수']}<br>"
            f"<u><b>25년 지원자수 : {row['25년 지원자수']}</b></u><br>"
            "</div>"
        )
        iframe = folium.IFrame(popup_text, width=350, height=200)
        popup = folium.Popup(iframe, max_width=350)
        icon = folium.DivIcon(html='<div class="pulse"></div>', icon_size=(20, 20), icon_anchor=(10, 10))
        folium.Marker(
            location=[row['위도'], row['경도']],
            icon=icon,
            popup=popup
        ).add_to(promoted_layer)
        
    # 대학교 데이터 추가
    for idx, row in df_promoted_uni.iterrows():
        popup_text = (
            '<style>'
            '  .highschool-popup-content {'
            '    height: 200px !important;'
            '    overflow: hidden;'
            '  }'
            '</style>'
            f'<div class="highschool-popup-content">'
            f"<b>{row['학교명']}</b><br><hr>"
            f"최근 5개년 임관자 및 지원자 수<br>"
            f"21년 지원자수 : {row['21년 지원자수']}<br>"
            f"22년 지원자수 : {row['22년 지원자수']}<br>"
            f"23년 지원자수 : {row['23년 지원자수']}<br>"
            f"24년 지원자수 : {row['24년 지원자수']}<br>"
            f"<u><b>25년 지원자수 : {row['25년 지원자수']}</b></u><br>"
            "</div>"
        )
        iframe = folium.IFrame(popup_text, width=350, height=200)
        popup = folium.Popup(iframe, max_width=350)
        icon = folium.DivIcon(html='<div class="pulse"></div>', icon_size=(20, 20), icon_anchor=(10, 10))
        folium.Marker(
            location=[row['위도'], row['경도']],
            icon=icon,
            popup=popup
        ).add_to(promoted_layer)
    
    promoted_layer.add_to(map_obj)
    return map_obj

def add_promoted_high_school_24_layer(map_obj, high_school_df):
    """
    24년 홍보 레이어:
      - 고등학교 데이터파일에서 "24년 홍보" 열의 값이 TRUE인 학교들을 노란색 마커로 표시합니다.
      - 팝업창에는 학교명, 주소, 대표번호와 최근 5개년 지원자 정보를 함께 보여줍니다.
    """
    # "24년 홍보" 열이 TRUE인 학교들을 필터링
    promoted_24_df = high_school_df[high_school_df["24년 홍보"] == True]
    layer = folium.FeatureGroup(name="24년 홍보", show=False)
    
    for idx, row in promoted_24_df.iterrows():
        popup_text = (
            '<style>'
            '  .highschool-popup-content {'
            '    height: 200px !important;'
            '    overflow: hidden;'
            '  }'
            '</style>'
            f'<div class="highschool-popup-content">'
            f"<b>{row['학교명']}</b><br><hr>"
            f"주소: {row['소재지도로명주소']}<br>"
            f"대표번호: {row['학교 대표번호']}<br><hr>"
            f"최근 5개년 임관자 및 지원자 수<br>"
            f"21년 지원자수 : {row['21년 지원자수']}<br>"
            f"22년 지원자수 : {row['22년 지원자수']}<br>"
            f"23년 지원자수 : {row['23년 지원자수']}<br>"
            f"24년 지원자수 : {row['24년 지원자수']}<br>"
            f"<u><b>25년 지원자수 : {row['25년 지원자수']}</b></u><br>"
            "</div>"
        )
        iframe = folium.IFrame(popup_text, width=350, height=200)
        popup = folium.Popup(iframe, max_width=350)
        folium.CircleMarker(
            location=[row['위도'], row['경도']],
            radius=3,
            popup=popup,
            color="yellow",
            fill=True,
            fill_color="yellow"
        ).add_to(layer)
    
    layer.add_to(map_obj)
    return map_obj

def add_promoted_25_layer(map_obj, high_school_df, uni_df):
    """
    고등학교와 대학교의 "홍보한 학교" 열이 TRUE인 학교들을
    별도 레이어 ("25년 홍보")로 추가합니다.
    - 고등학교의 경우: '소재지도로명주소', '학교 대표번호' 포함
    - 대학교의 경우: '주소', '전화번호', '홈페이지' 포함
    마커 색상은 노란색으로 표시됩니다.
    """
    promoted_layer = folium.FeatureGroup(name="25년 홍보", show=False)
    
    # 고등학교 데이터: "홍보한 학교" 열이 TRUE인 경우
    promoted_high = high_school_df[high_school_df["홍보한 학교"] == True]
    for idx, row in promoted_high.iterrows():
        popup_text = (
            '<style>'
            '  .highschool-popup-content {'
            '    height: 400px !important;'
            '    overflow: hidden;'
            '  }'
            '</style>'
            f'<div class="highschool-popup-content">'
            f"<b>{row['학교명']}</b><br><hr>"
            f"주소: {row['소재지도로명주소']}<br>"
            f"대표번호: {row['학교 대표번호']}<br><hr>"
            f"최근 5개년 임관자 및 지원자 수<br>"
            f"21년 지원자수 : {row['21년 지원자수']}<br>"
            f"22년 지원자수 : {row['22년 지원자수']}<br>"
            f"23년 지원자수 : {row['23년 지원자수']}<br>"
            f"24년 지원자수 : {row['24년 지원자수']}<br>"
            f"<u><b>25년 지원자수 : {row['25년 지원자수']}</b></u><br>"
            "</div>"
        )
        iframe = folium.IFrame(popup_text, width=350, height=400)
        popup = folium.Popup(iframe, max_width=350)
        folium.CircleMarker(
            location=[row['위도'], row['경도']],
            radius=3,
            popup=popup,
            color="yellow",
            fill=True,
            fill_color="yellow"
        ).add_to(promoted_layer)
    
    # 대학교 데이터: "홍보한 학교" 열이 TRUE인 경우
    promoted_uni = uni_df[uni_df["홍보한 학교"] == True]
    for idx, row in promoted_uni.iterrows():
        popup_text = (
            '<style>'
            '  .highschool-popup-content {'
            '    height: 400px !important;'
            '    overflow: hidden;'
            '  }'
            '</style>'
            f'<div class="highschool-popup-content">'
            f"<b>{row['학교명']}</b><br><hr>"
            f"주소: {row['소재지도로명주소']}<br>"
            f"전화번호: {row['학교 대표번호']}<br>"
            f"홈페이지: {row['홈페이지']}<br><hr>"
            f"최근 5개년 임관자 및 지원자 수<br>"
            f"21년 지원자수 : {row['21년 지원자수']}<br>"
            f"22년 지원자수 : {row['22년 지원자수']}<br>"
            f"23년 지원자수 : {row['23년 지원자수']}<br>"
            f"24년 지원자수 : {row['24년 지원자수']}<br>"
            f"<u><b>25년 지원자수 : {row['25년 지원자수']}</b></u><br>"
            "</div>"
        )
        iframe = folium.IFrame(popup_text, width=350, height=400)
        popup = folium.Popup(iframe, max_width=350)
        folium.CircleMarker(
            location=[row['위도'], row['경도']],
            radius=4,
            popup=popup,
            color="yellow",
            fill=True,
            fill_color="yellow"
        ).add_to(promoted_layer)
    
    promoted_layer.add_to(map_obj)
    return map_obj


from folium.plugins import Search

def add_promoted_531_layer(map_obj, high_school_df):
    """
    레이어 이름: '홍보한 학교(5.31)'
    - HighSchool 테이블의 '홍보한 학교(5.31)' 컬럼이 1인 학교들에 대해
      노란색 점(marker)과 빨간색 원(circle)으로 하이라이트를 추가합니다.
    """
    promoted_531_df = high_school_df[high_school_df["홍보한 학교(5.31)"] == 1]
    layer = folium.FeatureGroup(name="홍보한 학교(5.31)", show=False)

    for _, row in promoted_531_df.iterrows():
        lat = row["위도"]
        lng = row["경도"]
        name = row["학교명"]

        # 1) 노란색 작은 점 (CircleMarker)
        folium.CircleMarker(
            location=[lat, lng],
            radius=5,
            color="yellow",
            fill=True,
            fill_color="yellow",
            fill_opacity=1.0,
            popup=folium.Popup(f"<b>{name}</b>", max_width=200)
        ).add_to(layer)

        # 2) 빨간색 원으로 하이라이트 (반경 500m)
        folium.Circle(
            location=[lat, lng],
            radius=500,
            color="red",
            weight=2,
            fill=False
        ).add_to(layer)

    layer.add_to(map_obj)
    return map_obj

def add_promoted_uni_531_layer(map_obj, uni_df):
    """
    레이어 이름: '홍보한 학교_대학(5.31)'
    - University 테이블의 '홍보한 학교(5.31)' 컬럼이 1인 대학들에 대해
      노란색 점(marker)과 빨간색 원(circle)으로 하이라이트를 추가합니다.
    """
    promoted_uni_531_df = uni_df[uni_df["홍보한 학교(5.31)"] == 1]
    layer = folium.FeatureGroup(name="홍보한 학교_대학(5.31)", show=False)

    for _, row in promoted_uni_531_df.iterrows():
        lat = row["위도"]
        lng = row["경도"]
        name = row["학교명"]

        # 1) 노란색 작은 점 (CircleMarker)
        folium.CircleMarker(
            location=[lat, lng],
            radius=5,
            color="yellow",
            fill=True,
            fill_color="yellow",
            fill_opacity=1.0,
            popup=folium.Popup(f"<b>{name}</b>", max_width=200)
        ).add_to(layer)

        # 2) 빨간색 원으로 하이라이트 (반경 500m)
        folium.Circle(
            location=[lat, lng],
            radius=500,    # 500m 반경
            color="red",
            weight=2,
            fill=False
        ).add_to(layer)

    layer.add_to(map_obj)
    return map_obj

def add_promoted_school_630_layer(
    map_obj,
    promoted_df,
    date_col: str = "방문일자",
    lat_col: str   = "위도",
    lon_col: str   = "경도",
    popup_col: str = "학교",
    color: str     = "yellow",
    radius: int    = 6,
    layer_name: str= "promoted_school(6.30)"
):
    """
    방문일자별로 노란 점 마커를 누적 표시하며
    슬라이더 + 자동재생 기능을 제공합니다.
    """

    # 1) 슬라이더 CSS
    slider_css = """
    <style>
      #slider-container {
        position: fixed;
        bottom: 60px; left: 50px;
        background: white; padding: 8px;
        border-radius: 4px; z-index: 9999;
        font-family: Arial; display: none;
      }
      #slider-container input[type=range] {
        vertical-align: middle; width: 200px;
      }
      #slider-container button {
        margin-left: 8px;
      }
    </style>
    """
    map_obj.get_root().html.add_child(Element(slider_css))

    # 2) 날짜 문자열화 및 고유 날짜 리스트
    df = promoted_df.copy()
    df["date_str"] = df[date_col].dt.strftime("%Y-%m-%d")
    dates = sorted(df["date_str"].unique())

    # 3) 토글용 빈 FeatureGroup
    parent = FeatureGroup(name=layer_name, show=False)
    parent.add_to(map_obj)
    parent_var = parent.get_name()

    # 4) 마커 데이터 JSON으로 직렬화
    data = [
        {"date": row["date_str"], "lat": row[lat_col], "lon": row[lon_col], "popup": row.get(popup_col,"")}
        for _, row in df.iterrows()
    ]

    # 5) 슬라이더 + Play/Pause 버튼 HTML
    slider_html = f"""
    <div id="slider-container">
      <input id="date-slider" type="range"
             min="0" max="{len(dates)-1}" value="0" step="1"/>
      <span id="date-label">{dates[0]}</span>
      <button id="play-btn">Play</button>
    </div>
    """
    map_obj.get_root().html.add_child(Element(slider_html))

    # 6) JS: 누적 표시 로직
    js = f"""
<script>
window.onload = function() {{
    var mapObj      = {map_obj.get_name()};
    var parentLayer = {parent_var};
    var dates       = {json.dumps(dates)};
    var raw         = {json.dumps(data)};
    var markersByDate = {{}};
    var slider      = document.getElementById('date-slider');
    var label       = document.getElementById('date-label');
    var playBtn     = document.getElementById('play-btn');
    var sliderDiv   = document.getElementById('slider-container');
    var timer       = null;

    // 1) 날짜별 빈 배열 초기화
    dates.forEach(function(d) {{ markersByDate[d] = []; }});

    // 2) 모든 CircleMarker 객체 생성
    raw.forEach(function(o) {{
        var m = L.circleMarker([o.lat, o.lon], {{
            radius: {radius},
            color: '{color}',
            fill: true,
            fillOpacity: 1.0
        }}).bindPopup(o.popup);
        markersByDate[o.date].push(m);
    }});

    // 3) 누적 표시 함수: 0~idx 모든 날짜 마커 추가
    function showCumulative(idx) {{
        var current = dates[idx];
        label.innerText = current;
        // 모든 날짜 제거
        dates.forEach(function(d) {{
            markersByDate[d].forEach(function(m) {{
                if (mapObj.hasLayer(m)) mapObj.removeLayer(m);
            }});
        }});
        // 0부터 idx까지 누적 추가
        for (var i = 0; i <= idx; i++) {{
            var d = dates[i];
            if (mapObj.hasLayer(parentLayer)) {{
                markersByDate[d].forEach(function(m) {{
                    mapObj.addLayer(m);
                }});
            }}
        }}
    }}

    // 4) 레이어 토글 시 슬라이더 보이기/숨기기
    mapObj.on('overlayadd overlayremove', function(e) {{
        if (e.name === "{layer_name}") {{
            sliderDiv.style.display = mapObj.hasLayer(parentLayer) ? 'block' : 'none';
            clearInterval(timer);
            playBtn.textContent = 'Play';
            if (mapObj.hasLayer(parentLayer)) showCumulative(slider.value);
        }}
    }});

    // 5) 슬라이더 변경 시 누적 표시
    slider.addEventListener('input', function() {{
        showCumulative(this.value);
    }});

    // 6) Play/Pause 제어
    playBtn.addEventListener('click', function() {{
        if (timer) {{
            clearInterval(timer);
            timer = null;
            this.textContent = 'Play';
        }} else {{
            this.textContent = 'Pause';
            timer = setInterval(function() {{
                var v = (+slider.value + 1) % dates.length;
                slider.value = v;
                showCumulative(v);
            }}, 100);
        }}
    }});
}};
</script>
    """
    map_obj.get_root().html.add_child(Element(js))

    return map_obj

def add_search_layer(map_obj, high_school_df, uni_df):
    """
    – 초기에는 보이지 않는 투명 CircleMarker 로만 Point 들을 깔아둡니다.
    – 검색창에 학교명이 뜨고 자동완성.
    – 선택하면 지도 이동 + 빨간 원 하이라이트.
    """

    # 1) GeoJSON FeatureCollection 생성
    features = []
    for _, row in high_school_df.iterrows():
        features.append({
            "type": "Feature",
            "properties": {"name": row["학교명"]},
            "geometry": {
                "type": "Point",
                "coordinates": [row["경도"], row["위도"]]
            }
        })
    for _, row in uni_df.iterrows():
        features.append({
            "type": "Feature",
            "properties": {"name": row["학교명"]},
            "geometry": {
                "type": "Point",
                "coordinates": [row["경도"], row["위도"]]
            }
        })
    school_geojson = {"type": "FeatureCollection", "features": features}

    # 2) GeoJson 레이어를 “투명 CircleMarker” 로 렌더링
    invisible_layer = folium.GeoJson(
        school_geojson,
        name="학교검색",
        show=False,   # LayerControl 상에는 언체크 상태
        marker=CircleMarker(
            radius=0,
            opacity=0,
            fill=False
        )
    ).add_to(map_obj)

    # 3) Search 플러그인 연결 (marker=False, circle=True 로 하이라이트)
    Search(
        layer=invisible_layer,       # 반드시 이 레이어를 넘겨야 Search 내부에서 탐색합니다
        search_label="name",         # properties.name 으로 자동완성
        placeholder="학교명을 검색하세요...",
        collapsed=False,             # 입력창 항상 보이도록
        marker=False,                # 기본 마커 억제
        circle=True,                 # 대신 원으로 하이라이트
        circle_options={             # 빨간 테두리, 투명 채우기
            "color": "red",
            "fill": False,
            "radius": 12
        }
    ).add_to(map_obj)

    return map_obj


def add_value_layer(map_obj, geojson_data, new_data_values, new_min_val, new_max_val):
    colormap = cm.linear.YlOrRd_09.scale(new_min_val, new_max_val)
    def style_function_value(feature):
        region = feature['properties']['SIG_KOR_NM']
        val = new_data_values.get(region, new_min_val)
        return {
            'fillColor': colormap(val),
            'color': 'black',
            'weight': 1,
            'fillOpacity': 0.6
        }
    value_layer = folium.FeatureGroup(name="ValueLayer", show=False)
    folium.GeoJson(geojson_data, name="ValueGeo", style_function=style_function_value).add_to(value_layer)
    value_layer.add_to(map_obj)
    return map_obj

def add_label_layer(map_obj, geojson_data, fixed_label_coords, offsets_label):
    label_layer = folium.FeatureGroup(name="Region Labels", show=True)
    for feature in geojson_data['features']:
        region = feature["properties"]["SIG_KOR_NM"]
        base_coords = fixed_label_coords.get(region)
        if base_coords is None:
            continue
        offset = offsets_label.get(region, [0, 0])
        final_coords = [base_coords[0] + offset[0], base_coords[1] + offset[1]]
        label_text = f"{region}"
        folium.Marker(
            location=final_coords,
            icon=folium.DivIcon(
                html=f'<div class="region-label" style="font-size: 14px; font-weight: bold; color: black; background: rgba(255,255,255,0.7); padding: 4px 12px; display: block; white-space: nowrap; width: 90px; text-align: center;">{label_text}</div>'
            )
        ).add_to(label_layer)
    label_layer.add_to(map_obj)
    
    # 모바일 환경 미디어 쿼리 추가: 화면 폭 768px 이하일 때 폰트 크기를 10px, 레이블의 width를 50px로 설정
    mobile_style = """
    <style>
      @media screen and (max-width: 768px) {
          .region-label {
              font-size: 10px !important;
              width: 50px !important;
          }
      }
    </style>
    """
    map_obj.get_root().html.add_child(folium.Element(mobile_style))
    
    return map_obj

def add_layer_control(map_obj):
    folium.LayerControl().add_to(map_obj)
    return map_obj

def add_title(map_obj, title_text="25년 권역별 인력획득 현황"):
    title_html = f"""
    <style>
        .dashboard-title {{
            position: fixed;
            top: 20px;
            left: 50%;
            transform: translateX(-50%);
            background: linear-gradient(135deg, var(--primary-color), var(--secondary-color));
            color: white;
            padding: 16px 32px;
            border-radius: 12px;
            font-size: 24px;
            font-weight: 600;
            text-align: center;
            box-shadow: 0 4px 6px rgba(0, 0, 0, 0.1), 0 1px 3px rgba(0, 0, 0, 0.08);
            z-index: 11000;
            letter-spacing: 1px;
            text-shadow: 0 2px 4px rgba(0, 0, 0, 0.1);
            backdrop-filter: blur(8px);
            border: 1px solid rgba(255, 255, 255, 0.2);
            transition: top 0.3s ease;
        }}
        /* 데스크톱 환경: collapsed일 때 상단 위치를 -47px로 지정 */
        .dashboard-title.collapsed {{
            top: -47px;
        }}
        .dashboard-title::after {{
            content: '';
            position: absolute;
            bottom: -2px;
            left: 50%;
            transform: translateX(-50%);
            width: 80%;
            height: 2px;
            background: linear-gradient(90deg, transparent, rgba(255, 255, 255, 0.5), transparent);
        }}
        /* 모바일 환경: 기본 스타일 및 collapsed 상태에서 상단 위치 조정 */
        @media screen and (max-width: 768px) {{
            .dashboard-title {{
                top: 10px;
                padding: 8px 16px;
                font-size: 13px;
                border-radius: 8px;
                letter-spacing: 0.5px;
            }}
            .dashboard-title::after {{
                bottom: -1px;
                height: 1px;
            }}
            .dashboard-title.collapsed {{
                top: -30px;
            }}
        }}
    </style>
    <div class="dashboard-title" id="dashboardTitle">
        {title_text}
    </div>
    <script>
      // DOMContentLoaded 이후 타이틀에 클릭 및 터치 이벤트를 등록합니다.
      document.addEventListener("DOMContentLoaded", function() {{
          var titleElem = document.getElementById("dashboardTitle");
          if (titleElem) {{
              var toggleCollapsed = function(e) {{
                  if(e.type === "touchstart") {{
                      e.preventDefault();
                  }}
                  titleElem.classList.toggle("collapsed");
              }};
              titleElem.addEventListener("click", toggleCollapsed);
              titleElem.addEventListener("touchstart", toggleCollapsed);
          }}
      }});
    </script>
    """
    map_obj.get_root().html.add_child(folium.Element(title_html))
    return map_obj
