# dashboard_main.py

from src.data_loader import load_geojson, load_excel
from src.map_layers import (
    add_region_layer, add_high_school_layer, add_promoted_school_layer,
    add_promoted_high_school_24_layer, add_promoted_25_layer,
    add_university_layer, add_search_layer, add_value_layer, add_label_layer,
    add_layer_control, add_title, add_promoted_531_layer, add_promoted_uni_531_layer,add_promoted_school_630_layer
)
from src.chart_generator import create_region_charts, get_combined_chart_html
from src.sidebar_generator import (
    get_sidebar_html, get_left_sidebars_html, get_page1_html, get_page2_html, get_page3_html, get_page4_html
)
import folium
from folium.plugins import Draw
from sqlalchemy import create_engine
import os
import pandas as pd

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, 'data', 'dashboard.db')
engine = create_engine(f"sqlite:///{DB_PATH}", echo=False)

def create_dashboard_html():
    # 데이터 로드
    geojson_path = 'data/sido_geo_grouped_simplified.geojson'
    sido_geo_grouped = load_geojson(geojson_path)
    
    # 권역 관련 설정
    new_color_dict = {
        "인천경기": "navy",
        "경기북부": "blue",
        "경기동부": "cyan",
        "경기남부": "teal",
        "경기서부": "royalblue",
        "강원동부": "peachpuff",
        "강원남부": "sandybrown",
        "강원서부": "chocolate",
        "광주전남": "orange",
        "대전충남": "darkred",
        "전북": "purple",
        "충북": "magenta",
        "경남": "brown",
        "대구경북": "olive",
        "부산울산": "gray",
        "서울": "red"
    }
    data_values = {
        "서울": 109,
        "인천경기": 263,
        "경기북부": 26,
        "경기동부": 15,
        "경기남부": 71,
        "경기서부": 123,
        "강원동부": 9,
        "강원남부": 32,
        "강원서부": 4,
        "광주전남": 97,
        "대전충남": 189,
        "전북": 205,
        "충북": 76,
        "경남": 37,
        "대구경북": 176,
        "부산울산": 189
    }
    new_data_values = data_values.copy()
    new_min_val = min(new_data_values.values())
    new_max_val = max(new_data_values.values())
    
    # 기본 지도 생성 및 Draw 플러그인 추가
    m = folium.Map(location=[36.5, 127.5], zoom_start=8.2, control_scale=True)

    # map_name = m.get_name()

    draw = Draw(
        export=False,
        draw_options={
            'polyline': False,
            'rectangle': False,
            'marker': False,
            'circlemarker': False,
            'circle': {
                'shapeOptions': {
                    'color': '#FF0000',
                    'weight': 2,
                    'fillOpacity': 0.1
                }
            },
            'polygon': {
                'allowIntersection': False,
                'showArea': True,
                'shapeOptions': {
                    'color': '#3388ff',
                    'weight': 2,
                    'fillOpacity': 0.1
                }
            }
        },
        edit_options={'edit': False, 'remove': True}
    )
    draw.add_to(m)

    # Folium이 생성한 JS 지도 변수 이름을 가져옴
    map_name = m.get_name()

    # draw:created 이벤트 핸들러 수정: 팝업에 발견 개수 문구 추가
    draw_event_js = f"""
    <script>
    document.addEventListener("DOMContentLoaded", function() {{
        var mapObj = {map_name};

        // 팝업 렌더링 함수
        function renderPopup(center, data, title) {{
            var highCount = data.high_schools.length;
            var uniCount  = data.universities.length;
            var content = '<div style="max-height:300px;overflow-y:auto;">'
                        + '<h4>' + title + '</h4>'
                        + '<p style="font-size:20px;color:blue;">'
                        + '고등학교 ' + highCount + '개, 대학교 ' + uniCount + '개'
                        + '</p>';
            if (highCount > 0) {{
                content += '<b>고등학교 목록:</b><ul style="margin:0;padding-left:20px;">';
                data.high_schools.forEach(function(name) {{
                    content += '<li>' + name + '</li>';
                }});
                content += '</ul>';
            }}
            if (uniCount > 0) {{
                content += '<b>대학교 목록:</b><ul style="margin:0;padding-left:20px;">';
                data.universities.forEach(function(name) {{
                    content += '<li>' + name + '</li>';
                }});
                content += '</ul>';
            }}
            content += '</div>';
            L.popup({{ maxWidth:400 }})
            .setLatLng(center)
            .setContent(content)
            .openOn(mapObj);
        }}

        mapObj.on('draw:created', function(e) {{
            // circle 처리
            if (e.layerType === 'circle') {{
                var center = e.layer.getLatLng();
                var radius = e.layer.getRadius();
                fetch('/buffer_search', {{
                    method: 'POST',
                    headers: {{ 'Content-Type': 'application/json' }},
                    body: JSON.stringify({{ lat: center.lat, lng: center.lng, radius: radius }})
                }})
                .then(res => res.json())
                .then(data => {{
                    var title = '반경 ' + (radius/1000).toFixed(2) + 'km 이내 학교·대학';
                    renderPopup(center, data, title);
                }});
            }}
            // polygon 처리
            else if (e.layerType === 'polygon') {{
                var latlngs = e.layer.getLatLngs()[0];
                var coords  = latlngs.map(function(p) {{ return [p.lat, p.lng]; }});
                var center  = e.layer.getBounds().getCenter();
                fetch('/buffer_search_polygon', {{
                    method: 'POST',
                    headers: {{ 'Content-Type': 'application/json' }},
                    body: JSON.stringify({{ coords: coords }})
                }})
                .then(res => res.json())
                .then(data => {{
                    renderPopup(center, data, '영역 내 학교·대학');
                }});
            }}
        }});
    }});
    </script>
    """
    m.get_root().html.add_child(folium.Element(draw_event_js))

    # 뷰포트 메타 태그
    viewport_meta = '<meta name="viewport" content="width=device-width, initial-scale=1.0">'
    m.get_root().header.add_child(folium.Element(viewport_meta))

    # 커스텀 CSS 추가 (팝업 크기 반응형)
    custom_css = """
    <style>
    .leaflet-popup-content-wrapper {
        min-width: 400px !important;
        min-height: 350px !important;
    }
    @media (max-width: 768px) {
        .leaflet-popup-content-wrapper {
            min-width: 150px !important;
            min-height: auto !important;
        }
    }
    </style>
    """
    m.get_root().html.add_child(folium.Element(custom_css))
    
    # 고정 데이터 및 추가 데이터 로드
    fixed_counts = [1, 2, 3, 0, 0, 4, 2, 1, 0, 2, 3, 2, 0, 2, 3, 2]
    status_df = pd.read_sql_table('Region_total', con=engine)
    civil_week_df = load_excel('data/권역데이터.xlsx', sheet_name='주차별 지원자 추이(민간부사관)')
    academy_week_df = load_excel('data/권역데이터.xlsx', sheet_name='주차별 지원자 추이(학사장교)')
    
    # 각종 레이어 추가
    m = add_region_layer(
        m, sido_geo_grouped, new_color_dict, data_values,
        fixed_counts, status_df, civil_week_df, academy_week_df
    )
    high_school_df = pd.read_sql_table("HighSchool", con=engine)
    uni_df = pd.read_sql_table("University", con=engine)
    schedule_df = pd.read_sql_table("Schedule", con=engine)
    promoted_df = pd.read_sql_table(
        "promoted_school", con=engine, parse_dates=["방문일자"]
    )


        # (기존 add_date_slider_layer 대신) 날짜별 레이어 생성
    m = add_high_school_layer(m, high_school_df)
    m = add_promoted_high_school_24_layer(m, high_school_df)
    m = add_promoted_25_layer(m, high_school_df, uni_df)
    m = add_university_layer(m, uni_df)
    m = add_promoted_school_layer(m, high_school_df, uni_df)
    m = add_promoted_531_layer(m, high_school_df)
    m = add_promoted_uni_531_layer(m, uni_df)
    m = add_search_layer(m, high_school_df, uni_df)

    m = add_label_layer(
        m, sido_geo_grouped,
        fixed_label_coords={
            "인천경기": [37.42, 126.64],
            "경기북부": [37.80, 126.82],
            "경기동부": [38.00, 127.13],
            "경기남부": [37.34, 127.33],
            "경기서부": [37.08, 126.87],
            "강원동부": [37.92, 128.71],
            "강원남부": [37.46, 128.38],
            "강원서부": [37.87, 127.78],
            "광주전남": [35.02, 126.81],
            "대전충남": [36.33, 126.94],
            "전북": [35.73, 127.06],
            "충북": [36.70, 127.55],
            "경남": [35.23, 128.01],
            "대구경북": [36.05, 128.52],
            "부산울산": [35.41, 129.12],
            "서울": [37.65, 126.98]
        },
        offsets_label={
            "경기북부": [0.0, 0.0],
            "경기동부": [0.01, 0.0],
            "경기남부": [0.0, 0.0],
            "경기서부": [0.01, 0.0],
            "강원동부": [0.0, 0.0],
            "강원남부": [0.0, -0.01],
            "강원서부": [0.0, 0.0],
            "광주전남": [0.0, 0.0],
            "대전충남": [0.02, -0.01],
            "전북": [0.0, 0.0],
            "충북": [0.02, 0.0],
            "경남": [0.0, 0.0],
            "대구경북": [0.02, 0.0],
            "부산울산": [0.0, 0.0],
            "서울": [0.0, 0.0]
        }
    )

# ② add_promoted_school_630_layer 호출
    m = add_promoted_school_630_layer(
        map_obj=m,
        promoted_df=promoted_df,
        date_col="방문일자",
        lat_col="위도",
        lon_col="경도",
        popup_col="학교",
        color="yellow",
        radius=5,
        layer_name="promoted_school(6.30)"
    )
    m = add_layer_control(m)
    m = add_title(m)


    
    # 차트 영역 추가
    regions = list(new_data_values.keys())
    actual_values = [new_data_values[region] for region in regions]
    fig1, fig2, fig3 = create_region_charts(regions, actual_values)
    combined_chart_html = get_combined_chart_html(fig1, fig2, fig3)
    chart_div = f"""
    <div id="chartDiv" style="
        display: none;
        position: fixed;
        top: 0; left: 0;
        width: 100%;
        height: 100%;
        z-index: 10000;
        background-color: white;
        overflow: auto;
    ">
        {combined_chart_html}
    </div>
    """
    m.get_root().html.add_child(folium.Element(chart_div))
    
    # 사이드바 및 탭 내비게이션 생성
    page1_html = get_page1_html(high_school_df, schedule_df)
    page2_html = get_page2_html(high_school_df, uni_df)
    page3_html = get_page3_html()
    page4_html = get_page4_html()
    sidebar_html = get_sidebar_html(page1_html, page2_html, page3_html, page4_html)
    m.get_root().html.add_child(folium.Element(sidebar_html))
    
    left_sidebars_html = get_left_sidebars_html(new_data_values)
    m.get_root().html.add_child(folium.Element(left_sidebars_html))

    # 'r' 키를 눌렀을 때 지도 위치와 배율을 재설정하는 JavaScript 추가
    reset_key_js = f"""
    <script>
    document.addEventListener('keydown', function(e) {{
        if (e.key === 'r' || e.key === 'R') {{
            {map_name}.setView([36.5,127.5], 8.5);
        }}
    }});
    </script>
    """
    m.get_root().html.add_child(folium.Element(reset_key_js))

    # ##gps기능
    #     # — 현재 위치 표시용 스크립트 —
    # current_loc_js = f"""
    # <script>
    # if (navigator.geolocation) {{
    #   navigator.geolocation.watchPosition(function(pos) {{
    #     var lat = pos.coords.latitude;
    #     var lng = pos.coords.longitude;

    #     // 이전에 찍은 마커가 있으면 제거
    #     if (window.currentLocationMarker) {{
    #       {map_name}.removeLayer(window.currentLocationMarker);
    #     }}

    #     // 붉은 원(circleMarker)으로 현재 위치 표시
    #     window.currentLocationMarker = L.circleMarker(
    #       [lat, lng],
    #       {{
    #         color: 'red',
    #         radius: 8,
    #         fillOpacity: 0.8
    #       }}
    #     ).addTo({map_name}).bindPopup("현재 위치");

    #     // 지도 중심을 현재 위치로 이동하고 싶으면 주석 해제
    #     // {map_name}.setView([lat, lng], {map_name}.getZoom());
    #   }}, function(err) {{
    #     console.error("Geolocation 오류:", err);
    #   }}, {{
    #     enableHighAccuracy: true,
    #     maximumAge: 10000,
    #     timeout: 5000
    #   }});
    # }} else {{
    #   console.warn("이 브라우저는 Geolocation API를 지원하지 않습니다.");
    # }}
    # </script>
    # """
    # m.get_root().html.add_child(folium.Element(current_loc_js))
    
    # 최종 HTML 문자열 반환
    return m.get_root().render()

# 단독 실행 시 대시보드 HTML 파일 저장
if __name__ == "__main__":
    html = create_dashboard_html()
    with open("dashboard.html", "w", encoding="utf-8") as f:
        f.write(html)
    print("Dashboard saved as dashboard.html")
