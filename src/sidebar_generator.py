import json
import pandas as pd  # 엑셀 데이터 처리를 위해 추가
import sqlite3

# src/sidebar_generator.py

def get_sidebar_html(page1_html, page2_html, page3_html, page4_html):
    return f"""
    <style>
      :root {{
        --primary-color: #2563eb;
        --secondary-color: #3b82f6;
        --background-color: #ffffff;
        --text-color: #1f2937;
        --border-color: #e5e7eb;
        --hover-color: #f3f4f6;
        --shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.1), 0 2px 4px -1px rgba(0, 0, 0, 0.06);
      }}

      /* 데스크탑 기본 스타일 */
      #sidebar {{
        position: fixed;
        top: 0;
        right: -600px;
        width: 600px;
        height: 100%;
        background-color: var(--background-color);
        border-left: 1px solid var(--border-color);
        overflow-y: auto;
        padding: 20px;
        z-index: 10000;
        transition: right 0.3s cubic-bezier(0.4, 0, 0.2, 1);
        box-shadow: var(--shadow);
      }}

      #map {{
        transition: margin-right 0.3s cubic-bezier(0.4, 0, 0.2, 1);
      }}

      .sidebar-open #sidebar {{
        right: 0;
      }}

      .sidebar-open #map {{
        margin-right: 300px;
      }}

      .nav-tabs {{
        display: flex;
        margin-bottom: 20px;
        border-bottom: 1px solid var(--border-color);
        gap: 4px;
      }}

      .nav-tabs button {{
        flex: 1;
        padding: 12px 16px;
        background-color: var(--background-color);
        border: none;
        cursor: pointer;
        transition: all 0.2s ease;
        font-weight: 500;
        color: var(--text-color);
        border-radius: 8px 8px 0 0;
      }}

      .nav-tabs button:hover {{
        background-color: var(--hover-color);
      }}

      .nav-tabs button.active {{
        background-color: var(--primary-color);
        color: white;
      }}

      .page-content {{
        display: none;
        padding: 20px;
        background-color: var(--background-color);
        border-radius: 8px;
        box-shadow: var(--shadow);
      }}

      .page-content.active {{
        display: block;
        animation: fadeIn 0.3s ease;
      }}

      @keyframes fadeIn {{
        from {{ opacity: 0; transform: translateY(10px); }}
        to {{ opacity: 1; transform: translateY(0); }}
      }}

      .sidebar-close {{
        position: absolute;
        top: 20px;
        right: 20px;
        cursor: pointer;
        padding: 8px 12px;
        background-color: var(--hover-color);
        border-radius: 4px;
        color: var(--text-color);
        transition: background-color 0.2s ease;
      }}

      .sidebar-close:hover {{
        background-color: var(--border-color);
      }}

      /* 스크롤바 스타일링 */
      #sidebar::-webkit-scrollbar {{
        width: 8px;
      }}

      #sidebar::-webkit-scrollbar-track {{
        background: var(--background-color);
      }}

      #sidebar::-webkit-scrollbar-thumb {{
        background-color: var(--border-color);
        border-radius: 4px;
      }}

      #sidebar::-webkit-scrollbar-thumb:hover {{
        background-color: var(--primary-color);
      }}

      /* 모바일 환경: 뷰포트 폭 768px 이하일 때 */
      @media screen and (max-width: 768px) {{
        #sidebar {{
          width: 90% !important;
          right: -90% !important;
        }}
        .sidebar-open #sidebar {{
          right: 0 !important;
        }}
      }}
    </style>
    <div id="sidebar">
      <div class="sidebar-close" onclick="document.body.classList.remove('sidebar-open')">×</div>
      <div class="nav-tabs">
        <button class="tab-link active" onclick="showPage('page1', event)">모집일정</button>
        <button class="tab-link" onclick="showPage('page2', event)">학교별 세부정보</button>
        <button class="tab-link" onclick="showPage('page3', event)">모집홍보 일일결산</button>
        <button class="tab-link" onclick="showPage('page4', event)">진로전담교사 세미나 결과분석</button>
      </div>
      {page1_html}
      {page2_html}
      {page3_html}
      {page4_html}
    </div>
    <script>
      function showPage(pageId, event) {{
        var pages = document.getElementsByClassName("page-content");
        for (var i = 0; i < pages.length; i++) {{
          pages[i].classList.remove("active");
        }}
        var tabs = document.getElementsByClassName("tab-link");
        for (var i = 0; i < tabs.length; i++) {{
          tabs[i].classList.remove("active");
        }}
        document.getElementById(pageId).classList.add("active");
        event.currentTarget.classList.add("active");
        if(pageId === 'page1' || pageId === 'page2') {{
          setTimeout(function() {{
              if(typeof calendar !== 'undefined') {{
                  calendar.render();
              }}
          }}, 500);
        }}
      }}
    </script>
    """


def get_left_sidebars_html(new_data_values):
    # 부사관용 데이터 (기존)
    targets = {
        "서울": 639,
        "인천경기": 427,
        "경기북부": 292,
        "경기동부": 160,
        "경기남부": 139,
        "경기서부": 376,
        "강원동부": 73,
        "강원남부": 59,
        "강원서부": 79,
        "광주전남": 299,
        "대전충남": 359,
        "전북": 177,
        "충북": 130,
        "경남": 271,
        "대구경북": 440,
        "부산울산": 336
    }
    data_with_ratio = []
    for region, current_val in new_data_values.items():
        if region in targets:
            target_val = targets[region]
            ratio = (current_val / target_val) * 100.0
        else:
            target_val = 1  # 예외 처리
            ratio = 0.0
        data_with_ratio.append((region, current_val, target_val, ratio))

    sorted_data = sorted(data_with_ratio, key=lambda x: x[3], reverse=True)

    ranking_html = "<ol style='list-style:none; padding:0; margin:0;'>"
    rank = 1
    for region, current_val, target_val, ratio in sorted_data:
        ranking_html += f"""
        <li style="margin-bottom:3px; display: flex; align-items: center;">
          <span style="width:150px; display:inline-block; text-align:left;">{rank}. {region}</span>
          <span style="width:100px; display:inline-block; text-align:left; font-weight:bold; margin-right:2px;">{current_val}/{target_val}</span>
          <div style="flex:1; background-color:var(--border-color); height:13px; position:relative;">
            <div style="background-color:var(--primary-color); width:{ratio:.0f}%; height:100%;"></div>
            <div style="position:absolute; top:0; left:0; width:100%; text-align:left; font-size:12px; color:white;">{ratio:.0f}%</div>
          </div>
        </li>
        """
        rank += 1
    ranking_html += "</ol>"

    # 학사용 임의 데이터 (예시)
    academy_data = {
        "서울": 142,
        "인천경기": 365,
        "경기북부": 54,
        "경기동부": 3,
        "경기남부": 0,
        "경기서부": 107,
        "강원동부": 12,
        "강원남부": 70,
        "강원서부": 19,
        "광주전남": 119,
        "대전충남": 196,
        "전북": 73,
        "충북": 36,
        "경남": 13,
        "대구경북": 25,
        "부산울산": 226
    }
    academy_targets = {
        "서울": 446,
        "인천경기": 186,
        "경기북부": 148,
        "경기동부": 17,
        "경기남부": 54,
        "경기서부": 129,
        "강원동부": 27,
        "강원남부": 48,
        "강원서부": 35,
        "광주전남": 122,
        "대전충남": 261,
        "전북": 117,
        "충북": 120,
        "경남": 76,
        "대구경북": 161,
        "부산울산": 162
    }
    academy_data_with_ratio = []
    for region, current_val in academy_data.items():
        target_val = academy_targets.get(region, 1)
        ratio = (current_val / target_val) * 100.0
        academy_data_with_ratio.append((region, current_val, target_val, ratio))

    sorted_academy = sorted(academy_data_with_ratio, key=lambda x: x[3], reverse=True)

    academy_ranking_html = "<ol style='list-style:none; padding:0; margin:0;'>"
    rank = 1
    for region, current_val, target_val, ratio in sorted_academy:
        academy_ranking_html += f"""
        <li style="margin-bottom:3px; display: flex; align-items: center;">
          <span style="width:150px; display:inline-block; text-align:left;">{rank}. {region}</span>
          <span style="width:100px; display:inline-block; text-align:left; font-weight:bold; margin-right:2px;">{current_val}/{target_val}</span>
          <div style="flex:1; background-color:var(--border-color); height:13px; position:relative;">
            <div style="background-color:var(--primary-color); width:{ratio:.0f}%; height:100%;"></div>
            <div style="position:absolute; top:0; left:0; width:100%; text-align:left; font-size:12px; color:white;">{ratio:.0f}%</div>
          </div>
        </li>
        """
        rank += 1
    academy_ranking_html += "</ol>"

    # 합산 데이터: 부사관과 학사의 값 합산 (각 권역별)
    combined_data_with_ratio = []
    all_regions = set(new_data_values.keys()) | set(academy_data.keys())
    for region in all_regions:
        current_val = new_data_values.get(region, 0) + academy_data.get(region, 0)
        target_val = targets.get(region, 0) + academy_targets.get(region, 0)
        if target_val != 0:
            ratio = (current_val / target_val) * 100.0
        else:
            ratio = 0.0
        combined_data_with_ratio.append((region, current_val, target_val, ratio))

    sorted_combined = sorted(combined_data_with_ratio, key=lambda x: x[3], reverse=True)

    combined_ranking_html = "<ol style='list-style:none; padding:0; margin:0;'>"
    rank = 1
    for region, current_val, target_val, ratio in sorted_combined:
        combined_ranking_html += f"""
        <li style="margin-bottom:3px; display: flex; align-items: center;">
          <span style="width:150px; display:inline-block; text-align:left;">{rank}. {region}</span>
          <span style="width:100px; display:inline-block; text-align:left; font-weight:bold; margin-right:2px;">{current_val}/{target_val}</span>
          <div style="flex:1; background-color:var(--border-color); height:13px; position:relative;">
            <div style="background-color:var(--primary-color); width:{ratio:.0f}%; height:100%;"></div>
            <div style="position:absolute; top:0; left:0; width:100%; text-align:left; font-size:12px; color:white;">{ratio:.0f}%</div>
          </div>
        </li>
        """
        rank += 1
    combined_ranking_html += "</ol>"

    left_sidebars_html = f"""
    <style>
        /* 사이드바 및 기타 스타일들 */
        .left-sidebar {{
            position: fixed;
            top: 80px;
            left: 20px;
            width: 500px;
            background-color: var(--background-color);
            border-radius: 12px;
            box-shadow: var(--shadow);
            padding: 16px;
            z-index: 10000;
            cursor: move;
            user-select: none;
            resize: both;
            overflow: auto;
            min-width: 400px;
            min-height: 250px;
            max-width: 800px;
            max-height: 80vh;
        }}
        .left-sidebariframe {{
            width: 100%;
            min-height: 400px;
        }}
        .left-sidebar::after {{
            content: '';
            position: absolute;
            bottom: 0;
            right: 0;
            width: 20px;
            height: 20px;
            background: linear-gradient(135deg, transparent 50%, var(--primary-color) 50%);
            cursor: se-resize;
        }}
        .left-sidebar-header {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 16px;
            padding-bottom: 8px;
            border-bottom: 1px solid var(--border-color);
        }}
        .left-sidebar-title {{
            font-size: 16px;
            font-weight: 600;
            color: var(--text-color);
        }}
        .left-sidebar-close {{
            cursor: pointer;
            padding: 4px 8px;
            border-radius: 4px;
            background-color: var(--hover-color);
            transition: background-color 0.2s ease;
            color: var(--text-color);
        }}
        .left-sidebar-close:hover {{
            background-color: var(--border-color);
        }}
        .left-sidebar-content {{
            max-height: calc(100% - 60px);
            overflow-y: auto;
        }}
        .left-sidebar-content::-webkit-scrollbar {{
            width: 6px;
        }}
        .left-sidebar-content::-webkit-scrollbar-track {{
            background: var(--background-color);
        }}
        .left-sidebar-content::-webkit-scrollbar-thumb {{
            background-color: var(--border-color);
            border-radius: 3px;
        }}
        .left-sidebar-content::-webkit-scrollbar-thumb:hover {{
            background-color: var(--primary-color);
        }}
        /* 햄버거 메뉴 스타일 */
        .hamburger-menu {{
            position: fixed;
            top: 20px;
            left: 20px;
            z-index: 10001;
            background-color: var(--primary-color);
            color: white;
            border: none;
            border-radius: 8px;
            padding: 12px;
            cursor: pointer;
            display: flex;
            align-items: center;
            justify-content: center;
            box-shadow: var(--shadow);
        }}
        .hamburger-menu:hover {{
            background-color: var(--secondary-color);
        }}
        .hamburger-icon {{
            width: 24px;
            height: 24px;
            position: relative;
        }}
        .hamburger-icon span {{
            display: block;
            position: absolute;
            height: 2px;
            width: 100%;
            background: white;
            border-radius: 2px;
            opacity: 1;
            left: 0;
            transform: rotate(0deg);
            transition: .25s ease-in-out;
        }}
        .hamburger-icon span:nth-child(1) {{
            top: 0px;
        }}
        .hamburger-icon span:nth-child(2) {{
            top: 8px;
        }}
        .hamburger-icon span:nth-child(3) {{
            top: 16px;
        }}
        .menu-content {{
            position: fixed;
            top: 70px;
            left: 20px;
            background-color: var(--background-color);
            border-radius: 8px;
            box-shadow: var(--shadow);
            padding: 10px;
            z-index: 10000;
            display: none;
            flex-direction: column;
            gap: 8px;
        }}
        .menu-content.show {{
            display: flex;
        }}
        .menu-button {{
            padding: 12px 20px;
            font-size: 14px;
            background-color: var(--primary-color);
            color: white;
            border: none;
            border-radius: 8px;
            cursor: pointer;
            font-weight: 500;
            box-shadow: var(--shadow);
            transition: all 0.2s ease;
            text-align: left;
            white-space: nowrap;
        }}
        .menu-button:hover {{
            background-color: var(--secondary-color);
            transform: translateY(-2px);
        }}
        /* 메모 스타일 */
        .memo-textarea {{
            width: 100%;
            height: 200px;
            margin-top: 10px;
            padding: 8px;
            border: 1px solid var(--border-color);
            border-radius: 4px;
            resize: vertical;
            font-family: inherit;
        }}
        .memo-save-button {{
            margin-top: 8px;
            padding: 8px 16px;
            background-color: var(--primary-color);
            color: white;
            border: none;
            border-radius: 4px;
            cursor: pointer;
            transition: background-color 0.2s ease;
        }}
        .memo-save-button:hover {{
            background-color: var(--secondary-color);
        }}
        /* 모바일 반응형 스타일 */
        @media screen and (max-width: 768px) {{
            .left-sidebar {{
                width: 50%;
                max-width: 50%;
                left: 25%;
                top: 40px;
                padding: 6px;
                min-width: 180px;
                min-height: 120px;
            }}
            .left-sidebar-title {{
                font-size: 10px;
            }}
            .left-sidebar-content {{
                font-size: 9px;
            }}
            .left-sidebar-content h3 {{
                font-size: 9px;
                margin: 3px 0;
            }}
            .hamburger-menu {{
                padding: 4px;
                top: 8px;
                left: 8px;
            }}
            .hamburger-icon {{
                width: 14px;
                height: 14px;
            }}
            .hamburger-icon span {{
                height: 1px;
            }}
            .hamburger-icon span:nth-child(2) {{
                top: 5px;
            }}
            .hamburger-icon span:nth-child(3) {{
                top: 10px;
            }}
            .menu-content {{
                width: auto;
                left: 8px;
                top: 40px;
                padding: 4px;
            }}
            .menu-button {{
                padding: 4px 8px;
                font-size: 9px;
                margin: 1px 0;
                width: fit-content;
                min-width: unset;
            }}
            .memo-textarea {{
                height: 80px;
                font-size: 9px;
                padding: 3px;
                margin-top: 3px;
            }}
            .memo-save-button {{
                padding: 2px 4px;
                font-size: 9px;
                margin-top: 2px;
            }}
            .left-sidebar-content ol li {{
                margin-bottom: 2px;
            }}
            .left-sidebar-content ol li span {{
                width: 70px;
                font-size: 8px;
            }}
            .left-sidebar-content ol li div {{
                height: 10px;
            }}
            .left-sidebar-content ol li div div {{
                font-size: 8px;
            }}
            .left-sidebar-close {{
                padding: 1px 2px;
                font-size: 8px;
            }}
            #sidebar {{
                width: 50%;
                padding: 6px;
            }}
            .nav-tabs button {{
                padding: 4px 6px;
                font-size: 9px;
            }}
            .page-content {{
                padding: 6px;
            }}
            .page-content h3 {{
                font-size: 10px;
                margin: 3px 0;
            }}
            .sidebar-close {{
                padding: 2px 4px;
                font-size: 8px;
            }}
        }}
    </style>

    <button class="hamburger-menu" id="hamburgerMenu">
        <div class="hamburger-icon">
            <span></span>
            <span></span>
            <span></span>
        </div>
    </button>
    <div class="menu-content" id="menuContent">
        <button class="menu-button" onclick="togglePage('map')">지도보기</button>
        <!-- <button class="menu-button" onclick="togglePage('chart')">차트보기</button> --!>
        <button class="menu-button" onclick="document.getElementById('leftSidebar_commander').style.display='block'">관심 및 지시사항</button>
        <!-- <button class="menu-button" onclick="document.getElementById('leftSidebar_rank').style.display='block'">(민간)권역별 순위</button>
        # <button class="menu-button" onclick="document.getElementById('leftSidebar_academy').style.display='block'">(학사)권역별 순위</button>
        # <button class="menu-button" onclick="document.getElementById('leftSidebar_combined').style.display='block'">권역별 순위</button> --!>
        <button class="menu-button" onclick="document.body.classList.add('sidebar-open')">사이드바</button>
        <button class="menu-button" onclick="document.getElementById('leftSidebar_performance').style.display='block'">홍보실적(대학교)</button>
        <button class="menu-button" onclick="document.getElementById('leftSidebar_performance_hs').style.display='block'">홍보실적(고등학교)</button>
        <button class="menu-button" onclick="location.href='/dashboard/refresh'">
          🔄 실시간 반영
        </button>
    </div>

    <!-- 1) 관심 및 지시사항 -->
    <div class="left-sidebar" id="leftSidebar_commander" style="display: none;">
        <div class="left-sidebar-header">
            <div class="left-sidebar-title">관심 및 지시사항</div>
            <div class="left-sidebar-close" onclick="document.getElementById('leftSidebar_commander').style.display='none'">×</div>
        </div>
        <div class="left-sidebar-content">
            <h3>★육군 모집 지원율 150% 달성★</h3>
            <textarea id="commanderMemo" class="memo-textarea" placeholder="메모를 입력하세요..."></textarea>
            <button id="saveMemo" class="memo-save-button">저장</button>
        </div>
    </div>

    <!-- 2) (민간)권역별 순위 -->
    <div class="left-sidebar" id="leftSidebar_rank" style="display: none;">
        <div class="left-sidebar-header">
            <div class="left-sidebar-title">(민간)권역별 목표치 대비 지원율 순위 (지원자 수/목표 지원자 수)</div>
            <div class="left-sidebar-close" onclick="document.getElementById('leftSidebar_rank').style.display='none'">×</div>
        </div>
        <div class="left-sidebar-content">
            {ranking_html}
        </div>
    </div>

    <!-- 3) (학사)권역별 순위 -->
    <div class="left-sidebar" id="leftSidebar_academy" style="display: none;">
        <div class="left-sidebar-header">
            <div class="left-sidebar-title">(학사)권역별 목표치 대비 지원율 순위 (지원자 수/목표 지원자 수)</div>
            <div class="left-sidebar-close" onclick="document.getElementById('leftSidebar_academy').style.display='none'">×</div>
        </div>
        <div class="left-sidebar-content">
            {academy_ranking_html}
        </div>
    </div>

    <!-- 4) (합산)권역별 순위 -->
    <div class="left-sidebar" id="leftSidebar_combined" style="display: none;">
        <div class="left-sidebar-header">
            <div class="left-sidebar-title">(합산)권역별 목표치 대비 지원율 순위 (지원자 수/목표 지원자 수)</div>
            <div class="left-sidebar-close" onclick="document.getElementById('leftSidebar_combined').style.display='none'">×</div>
        </div>
        <div class="left-sidebar-content">
            {combined_ranking_html}
        </div>
    </div>

    <!-- 5) 홍보실적(대학교) -->
    <div class="left-sidebar" id="leftSidebar_performance" style="display: none;">
      <div class="left-sidebar-header">
        <div class="left-sidebar-title">홍보실적(대학교, 홍보학교수/권역내학교수) *집계기간 : 3.1.~5.31.</div>
        <div class="left-sidebar-close" onclick="document.getElementById('leftSidebar_performance').style.display='none'">×</div>
      </div>
      <div class="left-sidebar-content">
        <style>
          /* 전체 가로막대 그래프 컨테이너 스타일 */
          .performance-chart {{
            width: 100%;
          }}
          .performance-row {{
            display: flex;
            align-items: center;
            margin-bottom: 6px;
          }}
          .performance-region {{
            width: 80px;            /* 권역 이름 영역 너비 */
            font-size: 12px;
            color: #1F2937;
          }}
          .performance-counts {{
            width: 60px;            /* 홍보학교수/대학교수 표시 영역 너비 */
            font-size: 11px;
            color: #4B5563;
            text-align: right;
            margin-left: 4px;
          }}
          .performance-bar-container {{
            flex: 1;                /* 그래프 영역 (나머지 공간 차지) */
            background-color: #E5E7EB;
            height: 14px;
            margin-left: 8px;
            position: relative;
            border-radius: 4px;
            overflow: hidden;
          }}
          .performance-bar-fill {{
            height: 100%;
            background-color: #2563EB; /* 주 색상 */
          }}
          .performance-bar-label {{
            position: absolute;
            top: 0;
            left: 50%;
            transform: translateX(-50%);
            font-size: 10px;
            color: black;
            line-height: 14px;
            white-space: nowrap;
          }}
          /* 모바일 (너비 768px 이하)일 때 약간 축소 */
          @media screen and (max-width: 768px) {{
            .performance-region {{
              width: 60px;
              font-size: 10px;
            }}
            .performance-counts {{
              width: 45px;
              font-size: 9px;
              margin-left: 2px;
            }}
            .performance-bar-container {{
              height: 12px;
              margin-left: 6px;
            }}
            .performance-bar-label {{
              font-size: 8px;
              line-height: 12px;
            }}
          }}
        </style>

        <div class="performance-chart">
          <!-- 강원남부 -->
          <div class="performance-row">
            <div class="performance-region">강원남부</div>
            <div class="performance-counts">6 / 7</div>
            <div class="performance-bar-container">
              <div class="performance-bar-fill" style="width: 86%;"></div>
              <div class="performance-bar-label">86%</div>
            </div>
          </div>

          <!-- 강원동부 -->
          <div class="performance-row">
            <div class="performance-region">강원동부</div>
            <div class="performance-counts">6 / 7</div>
            <div class="performance-bar-container">
              <div class="performance-bar-fill" style="width: 86%;"></div>
              <div class="performance-bar-label">86%</div>
            </div>
          </div>

          <!-- 강원서부 -->
          <div class="performance-row">
            <div class="performance-region">강원서부</div>
            <div class="performance-counts">3 / 8</div>
            <div class="performance-bar-container">
              <div class="performance-bar-fill" style="width: 38%;"></div>
              <div class="performance-bar-label">38%</div>
            </div>
          </div>

          <!-- 경기남부 -->
          <div class="performance-row">
            <div class="performance-region">경기남부</div>
            <div class="performance-counts">3 / 16</div>
            <div class="performance-bar-container">
              <div class="performance-bar-fill" style="width: 19%;"></div>
              <div class="performance-bar-label">19%</div>
            </div>
          </div>

          <!-- 경기동부 -->
          <div class="performance-row">
            <div class="performance-region">경기동부</div>
            <div class="performance-counts">6 / 8</div>
            <div class="performance-bar-container">
              <div class="performance-bar-fill" style="width: 75%;"></div>
              <div class="performance-bar-label">75%</div>
            </div>
          </div>

          <!-- 경기북부 -->
          <div class="performance-row">
            <div class="performance-region">경기북부</div>
            <div class="performance-counts">6 / 19</div>
            <div class="performance-bar-container">
              <div class="performance-bar-fill" style="width: 32%;"></div>
              <div class="performance-bar-label">32%</div>
            </div>
          </div>

          <!-- 경기서부 -->
          <div class="performance-row">
            <div class="performance-region">경기서부</div>
            <div class="performance-counts">7 / 38</div>
            <div class="performance-bar-container">
              <div class="performance-bar-fill" style="width: 18%;"></div>
              <div class="performance-bar-label">18%</div>
            </div>
          </div>

          <!-- 경기인천 -->
          <div class="performance-row">
            <div class="performance-region">경기인천</div>
            <div class="performance-counts">15 / 37</div>
            <div class="performance-bar-container">
              <div class="performance-bar-fill" style="width: 41%;"></div>
              <div class="performance-bar-label">41%</div>
            </div>
          </div>

          <!-- 경남 -->
          <div class="performance-row">
            <div class="performance-region">경남</div>
            <div class="performance-counts">6 / 28</div>
            <div class="performance-bar-container">
              <div class="performance-bar-fill" style="width: 21%;"></div>
              <div class="performance-bar-label">21%</div>
            </div>
          </div>

          <!-- 광주 전남 -->
          <div class="performance-row">
            <div class="performance-region">광주 전남</div>
            <div class="performance-counts">14 / 41</div>
            <div class="performance-bar-container">
              <div class="performance-bar-fill" style="width: 34%;"></div>
              <div class="performance-bar-label">34%</div>
            </div>
          </div>

          <!-- 대구경북 -->
          <div class="performance-row">
            <div class="performance-region">대구경북</div>
            <div class="performance-counts">8 / 62</div>
            <div class="performance-bar-container">
              <div class="performance-bar-fill" style="width: 13%;"></div>
              <div class="performance-bar-label">13%</div>
            </div>
          </div>

          <!-- 대전충남 -->
          <div class="performance-row">
            <div class="performance-region">대전충남</div>
            <div class="performance-counts">13 / 64</div>
            <div class="performance-bar-container">
              <div class="performance-bar-fill" style="width: 20%;"></div>
              <div class="performance-bar-label">20%</div>
            </div>
          </div>

          <!-- 부산울산 -->
          <div class="performance-row">
            <div class="performance-region">부산울산</div>
            <div class="performance-counts">8 / 39</div>
            <div class="performance-bar-container">
              <div class="performance-bar-fill" style="width: 21%;"></div>
              <div class="performance-bar-label">21%</div>
            </div>
          </div>

          <!-- 서울 -->
          <div class="performance-row">
            <div class="performance-region">서울</div>
            <div class="performance-counts">9 / 99</div>
            <div class="performance-bar-container">
              <div class="performance-bar-fill" style="width: 9%;"></div>
              <div class="performance-bar-label">9%</div>
            </div>
          </div>

          <!-- 전북 -->
          <div class="performance-row">
            <div class="performance-region">전북</div>
            <div class="performance-counts">6 / 23</div>
            <div class="performance-bar-container">
              <div class="performance-bar-fill" style="width: 26%;"></div>
              <div class="performance-bar-label">26%</div>
            </div>
          </div>

          <!-- 충북 -->
          <div class="performance-row">
            <div class="performance-region">충북</div>
            <div class="performance-counts">9 / 23</div>
            <div class="performance-bar-container">
              <div class="performance-bar-fill" style="width: 39%;"></div>
              <div class="performance-bar-label">39%</div>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- “홍보실적(고등학교)” 사이드바 (고등학교 수 기준) -->
    <div class="left-sidebar" id="leftSidebar_performance_hs" style="display: none;">
      <div class="left-sidebar-header">
        <div class="left-sidebar-title">홍보실적(고등학교, 홍보학교수/권역내학교수) *집계기간 : 3.1.~5.31.</div>
        <div class="left-sidebar-close" onclick="document.getElementById('leftSidebar_performance_hs').style.display='none'">×</div>
      </div>
      <div class="left-sidebar-content">
        <style>
          /* 전체 가로막대 그래프 컨테이너 스타일 */
          .performance-chart-hs {{
            width: 100%;
          }}
          .performance-row-hs {{
            display: flex;
            align-items: center;
            margin-bottom: 6px;
          }}
          .performance-region-hs {{
            width: 80px;            /* 권역 이름 영역 너비 */
            font-size: 12px;
            color: #1F2937;
          }}
          .performance-count-hs {{
            width: 60px;            /* 홍보학교수/고등학교 수 표시 영역 너비 */
            font-size: 11px;
            color: #4B5563;
            text-align: right;
            margin-left: 4px;
          }}
          .performance-bar-container-hs {{
            flex: 1;                /* 그래프 영역 (나머지 공간 차지) */
            background-color: #E5E7EB;
            height: 14px;
            margin-left: 8px;
            position: relative;
            border-radius: 4px;
            overflow: hidden;
          }}
          .performance-bar-fill-hs {{
            height: 100%;
            background-color: #2563EB; /* 주 색상 */
          }}
          .performance-bar-label-hs {{
            position: absolute;
            top: 0;
            left: 50%;
            transform: translateX(-50%);
            font-size: 10px;
            color: black;
            line-height: 14px;
            white-space: nowrap;
          }}
          /* 모바일 (너비 768px 이하)일 때 약간 축소 */
          @media screen and (max-width: 768px) {{
            .performance-region-hs {{
              width: 60px;
              font-size: 10px;
            }}
            .performance-count-hs {{
              width: 45px;
              font-size: 9px;
              margin-left: 2px;
            }}
            .performance-bar-container-hs {{
              height: 12px;
              margin-left: 6px;
            }}
            .performance-bar-label-hs {{
              font-size: 8px;
              line-height: 12px;
            }}
          }}
        </style>

        <div class="performance-chart-hs">
          <!-- 강원남부 -->
          <div class="performance-row-hs">
            <div class="performance-region-hs">강원남부</div>
            <div class="performance-count-hs">12 / 38</div>
            <div class="performance-bar-container-hs">
              <div class="performance-bar-fill-hs" style="width: 32%;"></div>
              <div class="performance-bar-label-hs">32%</div>
            </div>
          </div>

          <!-- 강원동부 -->
          <div class="performance-row-hs">
            <div class="performance-region-hs">강원동부</div>
            <div class="performance-count-hs">12 / 40</div>
            <div class="performance-bar-container-hs">
              <div class="performance-bar-fill-hs" style="width: 30%;"></div>
              <div class="performance-bar-label-hs">30%</div>
            </div>
          </div>

          <!-- 강원서부 -->
          <div class="performance-row-hs">
            <div class="performance-region-hs">강원서부</div>
            <div class="performance-count-hs">6 / 37</div>
            <div class="performance-bar-container-hs">
              <div class="performance-bar-fill-hs" style="width: 16%;"></div>
              <div class="performance-bar-label-hs">16%</div>
            </div>
          </div>

          <!-- 경기남부 -->
          <div class="performance-row-hs">
            <div class="performance-region-hs">경기남부</div>
            <div class="performance-count-hs">17 / 73</div>
            <div class="performance-bar-container-hs">
              <div class="performance-bar-fill-hs" style="width: 23%;"></div>
              <div class="performance-bar-label-hs">23%</div>
            </div>
          </div>

          <!-- 경기동부 -->
          <div class="performance-row-hs">
            <div class="performance-region-hs">경기동부</div>
            <div class="performance-count-hs">6 / 58</div>
            <div class="performance-bar-container-hs">
              <div class="performance-bar-fill-hs" style="width: 10%;"></div>
              <div class="performance-bar-label-hs">10%</div>
            </div>
          </div>

          <!-- 경기북부 -->
          <div class="performance-row-hs">
            <div class="performance-region-hs">경기북부</div>
            <div class="performance-count-hs">10 / 96</div>
            <div class="performance-bar-container-hs">
              <div class="performance-bar-fill-hs" style="width: 10%;"></div>
              <div class="performance-bar-label-hs">10%</div>
            </div>
          </div>

          <!-- 경기서부 -->
          <div class="performance-row-hs">
            <div class="performance-region-hs">경기서부</div>
            <div class="performance-count-hs">17 / 145</div>
            <div class="performance-bar-container-hs">
              <div class="performance-bar-fill-hs" style="width: 12%;"></div>
              <div class="performance-bar-label-hs">12%</div>
            </div>
          </div>

          <!-- 경기인천 -->
          <div class="performance-row-hs">
            <div class="performance-region-hs">경기인천</div>
            <div class="performance-count-hs">22 / 246</div>
            <div class="performance-bar-container-hs">
              <div class="performance-bar-fill-hs" style="width: 9%;"></div>
              <div class="performance-bar-label-hs">9%</div>
            </div>
          </div>

          <!-- 경남 -->
          <div class="performance-row-hs">
            <div class="performance-region-hs">경남</div>
            <div class="performance-count-hs">17 / 192</div>
            <div class="performance-bar-container-hs">
              <div class="performance-bar-fill-hs" style="width: 9%;"></div>
              <div class="performance-bar-label-hs">9%</div>
            </div>
          </div>

          <!-- 광주전남 -->
          <div class="performance-row-hs">
            <div class="performance-region-hs">광주전남</div>
            <div class="performance-count-hs">12 / 211</div>
            <div class="performance-bar-container-hs">
              <div class="performance-bar-fill-hs" style="width: 6%;"></div>
              <div class="performance-bar-label-hs">6%</div>
            </div>
          </div>

          <!-- 대구경북 -->
          <div class="performance-row-hs">
            <div class="performance-region-hs">대구경북</div>
            <div class="performance-count-hs">26 / 281</div>
            <div class="performance-bar-container-hs">
              <div class="performance-bar-fill-hs" style="width: 9%;"></div>
              <div class="performance-bar-label-hs">9%</div>
            </div>
          </div>

          <!-- 대전충남 -->
          <div class="performance-row-hs">
            <div class="performance-region-hs">대전충남</div>
            <div class="performance-count-hs">16 / 202</div>
            <div class="performance-bar-container-hs">
              <div class="performance-bar-fill-hs" style="width: 8%;"></div>
              <div class="performance-bar-label-hs">8%</div>
            </div>
          </div>

          <!-- 부산울산 -->
          <div class="performance-row-hs">
            <div class="performance-region-hs">부산울산</div>
            <div class="performance-count-hs">16 / 199</div>
            <div class="performance-bar-container-hs">
              <div class="performance-bar-fill-hs" style="width: 8%;"></div>
              <div class="performance-bar-label-hs">8%</div>
            </div>
          </div>

          <!-- 서울 -->
          <div class="performance-row-hs">
            <div class="performance-region-hs">서울</div>
            <div class="performance-count-hs">23 / 318</div>
            <div class="performance-bar-container-hs">
              <div class="performance-bar-fill-hs" style="width: 7%;"></div>
              <div class="performance-bar-label-hs">7%</div>
            </div>
          </div>

          <!-- 전북 -->
          <div class="performance-row-hs">
            <div class="performance-region-hs">전북</div>
            <div class="performance-count-hs">7 / 134</div>
            <div class="performance-bar-container-hs">
              <div class="performance-bar-fill-hs" style="width: 5%;"></div>
              <div class="performance-bar-label-hs">5%</div>
            </div>
          </div>

          <!-- 충북 -->
          <div class="performance-row-hs">
            <div class="performance-region-hs">충북</div>
            <div class="performance-count-hs">13 / 85</div>
            <div class="performance-bar-container-hs">
              <div class="performance-bar-fill-hs" style="width: 15%;"></div>
              <div class="performance-bar-label-hs">15%</div>
            </div>
          </div>
        </div>
      </div>
    </div>    

    <script>
        // 햄버거 메뉴 토글
        const hamburgerMenu = document.getElementById('hamburgerMenu');
        const menuContent = document.getElementById('menuContent');

        hamburgerMenu.addEventListener('click', function(){{
            menuContent.classList.toggle('show');
        }});

        // 메뉴 외부 클릭 시 닫기
        document.addEventListener('click', function(event){{
            if (!hamburgerMenu.contains(event.target) && !menuContent.contains(event.target)) {{
                menuContent.classList.remove('show');
            }}
        }});

        // 메모 내용 로드 및 저장 기능
        document.addEventListener("DOMContentLoaded", function(){{
            var memo = localStorage.getItem("commanderMemo");
            if(memo){{
                document.getElementById("commanderMemo").value = memo;
            }}
            document.getElementById("saveMemo").addEventListener("click", function(){{
                var note = document.getElementById("commanderMemo").value;
                localStorage.setItem("commanderMemo", note);
                alert("메모가 저장되었습니다.");
            }});
        }});

        // 드래그로 이동 기능
        const leftSidebars = document.querySelectorAll('.left-sidebar');
        leftSidebars.forEach(leftSidebar => {{
            let isDragging = false;
            let currentX;
            let currentY;
            let initialX;
            let initialY;
            let xOffset = 0;
            let yOffset = 0;

            // 마우스 이벤트
            leftSidebar.addEventListener('mousedown', dragStart);
            document.addEventListener('mousemove', drag);
            document.addEventListener('mouseup', dragEnd);

            // 터치 이벤트
            leftSidebar.addEventListener('touchstart', touchStart, {{ passive: false }});
            document.addEventListener('touchmove', touchMove, {{ passive: false }});
            document.addEventListener('touchend', touchEnd);

            function touchStart(e) {{ 
                if (e.target.classList.contains('left-sidebar-close') || 
                    e.target.classList.contains('left-sidebar-content') ||
                    e.target.closest('.left-sidebar-content')) {{
                    return;
                }}
                
                e.preventDefault();
                const touch = e.touches[0];
                initialX = touch.clientX - xOffset;
                initialY = touch.clientY - yOffset;

                if (e.target === leftSidebar || e.target.closest('.left-sidebar-header')) {{
                    isDragging = true;
                }}
            }}

            function touchMove(e) {{
                if (isDragging) {{
                    e.preventDefault();
                    const touch = e.touches[0];
                    
                    currentX = touch.clientX - initialX;
                    currentY = touch.clientY - initialY;

                    xOffset = currentX;
                    yOffset = currentY;

                    setTranslate(currentX, currentY, leftSidebar);
                }}
            }}

            function touchEnd(e) {{
                initialX = currentX;
                initialY = currentY;
                isDragging = false;
            }}

            function dragStart(e) {{
                if (e.target.classList.contains('left-sidebar-close') || 
                    e.target.classList.contains('left-sidebar-content') ||
                    e.target.closest('.left-sidebar-content')) {{
                    return;
                }}
                
                initialX = e.clientX - xOffset;
                initialY = e.clientY - yOffset;

                if (e.target === leftSidebar || e.target.closest('.left-sidebar-header')) {{
                    isDragging = true;
                }}
            }}

            function drag(e) {{
                if (isDragging) {{
                    e.preventDefault();
                    
                    currentX = e.clientX - initialX;
                    currentY = e.clientY - initialY;

                    xOffset = currentX;
                    yOffset = currentY;

                    setTranslate(currentX, currentY, leftSidebar);
                }}
            }}

            function dragEnd(e) {{
                initialX = currentX;
                initialY = currentY;
                isDragging = false;
            }}

            function setTranslate(xPos, yPos, el) {{
                el.style.transform = `translate3d(${{xPos}}px, ${{yPos}}px, 0)`;
            }}

            // 크기 조절 시 위치 조정
            const resizeObserver = new ResizeObserver(entries => {{
                for (let entry of entries) {{
                    const width = entry.contentRect.width;
                    const height = entry.contentRect.height;
                    const rect = entry.target.getBoundingClientRect();
                    if (rect.right > window.innerWidth) {{
                        entry.target.style.left = (window.innerWidth - width - 20) + "px";
                    }}
                    if (rect.bottom > window.innerHeight) {{
                        entry.target.style.top = (window.innerHeight - height - 20) + "px";
                    }}
                }}
            }});

            resizeObserver.observe(leftSidebar);
        }});
    </script>
    """
    return left_sidebars_html







def get_page1_html(high_school_df, schedule_df):
    import json
    import pandas as pd

    # schedule_df로부터 이벤트 리스트 생성
    events_list = []
    for idx, row in schedule_df.iterrows():
        title = row["title"]
        start_date = row["start"]
        end_date = row["end"]
        # 날짜 형식이 datetime이면 문자열로 변환
        if hasattr(start_date, "strftime"):
            start_str = start_date.strftime("%Y-%m-%d")
        else:
            start_str = str(start_date)
        if hasattr(end_date, "strftime"):
            end_str = end_date.strftime("%Y-%m-%d")
        else:
            end_str = str(end_date)
        bg_color = row["backgroundColor"] if "backgroundColor" in row and pd.notnull(row["backgroundColor"]) else "purple"
        border_color = row["borderColor"] if "borderColor" in row and pd.notnull(row["borderColor"]) else "purple"
        # 모집구분 열의 내용 추가 (컬럼명이 "모집구분"인 경우)
        recruit_type = row["모집구분"] if "모집구분" in row and pd.notnull(row["모집구분"]) else ""
        event = {
            "title": title,
            "start": start_str,
            "end": end_str,
            "backgroundColor": bg_color,
            "borderColor": border_color,
            "extendedProps": {
                "recruitType": recruit_type
            }
        }
        events_list.append(event)
    events_json = json.dumps(events_list)

    # 범례 HTML 생성
    legend_html = """
    <div style="display: flex; align-items: center; justify-content: flex-start; margin-bottom: 10px;">
        <div style="display: flex; align-items: center; margin-right: 20px;">
            <span style="display:inline-block; width: 15px; height: 15px; background-color: blue; margin-right: 5px;"></span>
            <span>25년 전반기 학사장교</span>
        </div>
        <div style="display: flex; align-items: center;">
            <span style="display:inline-block; width: 15px; height: 15px; background-color: purple; margin-right: 5px;"></span>
            <span>25년 2기 민간부사관</span>
        </div>
    </div>
    """

    return f"""
    <div id="page1" class="page-content active" style="text-align: center;">
      <h3>모집일정</h3>
      {legend_html}
      <div id="calendar" style="max-width: 900px; margin: 0 auto; height: 400px;"></div>
      <div id="monthEvents" style="max-width: 900px; margin: 20px auto; text-align: left; border-top: 1px solid #ccc; padding-top: 10px;"></div>
      <link href="https://cdn.jsdelivr.net/npm/fullcalendar@5.11.3/main.min.css" rel="stylesheet" />
      <script src="https://cdn.jsdelivr.net/npm/fullcalendar@5.11.3/main.min.js"></script>
      <script>
        (function() {{
          var calendarEl = document.getElementById('calendar');
          var calendar;
          var events = {events_json};
          function formatDate(d) {{
            var year = d.getFullYear();
            var month = ("0" + (d.getMonth() + 1)).slice(-2);
            var day = ("0" + d.getDate()).slice(-2);
            return year + "." + month + "." + day;
          }}
          function updateMonthEvents() {{
            var view = calendar.view;
            var start = view.activeStart;
            var end = view.activeEnd;
            var eventsInRange = calendar.getEvents().filter(function(e) {{
              var eEnd = e.end ? e.end : e.start;
              return (e.start < end && eEnd > start);
            }});
            var listHtml = "<ul style='list-style:none; padding:0; margin:0;'>";
            eventsInRange.forEach(function(e) {{
              var startDate = formatDate(e.start);
              var endDate;
              if (e.end) {{
                var adjustedEnd = new Date(e.end.getTime() - 24*60*60*1000);
                endDate = formatDate(adjustedEnd);
              }} else {{
                endDate = startDate;
              }}
              // 모집구분 내용 추가: extendedProps.recruitType 값 사용
              listHtml += "<li>" + e.title + " (" + e.extendedProps.recruitType + ") : " + startDate + " ~ " + endDate + "</li>";
            }});
            listHtml += "</ul>";
            document.getElementById("monthEvents").innerHTML = listHtml;
          }}
          if (calendarEl) {{
            calendar = new FullCalendar.Calendar(calendarEl, {{
              initialView: 'dayGridMonth',
              locale : 'ko',
              headerToolbar: {{
                  left: 'prev,next today',
                  center: 'title',
                  right: ''
              }},
              selectable: true,
              events: events,
              eventContent: function(arg) {{
                if (arg.isStart || arg.isEnd) {{
                  return {{ html: '<div style="font-size:10px; line-height:1;">' + arg.event.title + '</div>' }};
                }} else {{
                  return {{ html: '' }};
                }}
              }},
              eventDidMount: function(info) {{
                info.el.style.padding = '2px';
              }},
              datesSet: function(arg) {{
                updateMonthEvents();
              }},
              eventAdd: function(arg) {{
                updateMonthEvents();
              }},
              dateClick: function(info) {{
                var eventTitle = prompt('일정을 입력하세요:');
                if (eventTitle) {{
                  calendar.addEvent({{
                    title: eventTitle,
                    start: info.dateStr,
                    allDay: true
                  }});
                  updateMonthEvents();
                }}
              }}
            }});
            calendar.render();
            window.calendar = calendar;
            updateMonthEvents();
          }}
        }})();
      </script>
    </div>
    """


def get_page2_html(high_school_df, uni_df):
    import pandas as pd

    # 표시할 열 목록
    columns = ['학교명', '학교급구분', '소재지도로명주소','설립형태','권역','홍보한 학교', '학교 대표번호']

    # 없는 컬럼을 자동으로 빈 문자열("")로 채워주는 함수
    def ensure_columns(df, cols):
        missing = [c for c in cols if c not in df.columns]  # df에 없는 컬럼 찾기
        for c in missing:
            df[c] = ""  # 없는 컬럼은 빈칸으로 채우기
        return df[cols]  # 순서 맞춰서 리턴

    # 고등학교와 대학교 데이터에서 지정한 열만 선택
    df_high = ensure_columns(high_school_df.copy(), columns)
    df_uni  = ensure_columns(uni_df.copy(), columns)



    # 두 데이터프레임을 결합
    df_details = pd.concat([df_high, df_uni], ignore_index=True)

    # DataFrame을 HTML 테이블로 변환
    df_details_html = df_details.to_html(
        table_id="schoolDetailsTable",
        classes="display",
        index=False,
        border=0
    )

    # footer는 실제 컬럼 수와 동일한 <th> 개수를 생성
    footer_html = "<tfoot><tr>"
    for _ in df_details.columns:
        footer_html += "<th></th>"
    footer_html += "</tr></tfoot>"
    df_details_html = df_details_html.replace("</table>", footer_html + "</table>")

    return f"""
    <div id="page2" class="page-content">
      <h3>학교별 세부정보</h3>
      <style>
        #schoolDetailsTable {{
          table-layout: auto;
          width: max-content;
          min-width: 100%;
        }}
        #schoolDetailsTable th, #schoolDetailsTable td {{
          overflow: hidden;
          text-overflow: ellipsis;
          white-space: nowrap;
        }}
      </style>
      <div style="overflow-x:auto;">
        {df_details_html}
      </div>
      <script src="https://code.jquery.com/jquery-3.5.1.js"></script>
      <link rel="stylesheet" type="text/css"
            href="https://cdn.datatables.net/1.13.4/css/jquery.dataTables.css">
      <script type="text/javascript" charset="utf8"
              src="https://cdn.datatables.net/1.13.4/js/jquery.dataTables.js"></script>
      <script>
      $(document).ready(function() {{
        var table = $('#schoolDetailsTable').DataTable({{
          autoWidth: false,
          columnDefs: [
            {{ width: '150px', targets: 0 }},
            {{ width: '100px', targets: 1 }},
            {{ width: '250px', targets: 2 }},
            {{ width: '150px', targets: 3 }}
          ]
        }});

        // footer의 각 th에 검색창 추가
        $('#schoolDetailsTable tfoot th').each(function() {{
          var title = $(this).text();
          $(this).html('<input type="text" placeholder="Search '+ title +'" style="width:100px;" />');
        }});

        // 컬럼별 검색 기능 연결
        table.columns().every(function() {{
          var that = this;
          $('input', this.footer()).on('keyup change clear', function() {{
            if (that.search() !== this.value) {{
              that.search(this.value).draw();
            }}
          }});
        }});
      }});
      </script>
    </div>
    """


from flask_login import current_user
import sqlite3
from datetime import datetime

from flask_login import current_user
import sqlite3
from datetime import datetime

from flask_login import current_user
import sqlite3
from datetime import datetime

def get_page3_html():
    # 현재 사용자의 권역을 가져옵니다.
    user_region = current_user.region_affiliation  # ex) "경기북부"

    # dashboard.db에서 고등학교 및 대학교 목록을 읽어옵니다.
    db_path = "data/dashboard.db"
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    # 고등학교
    cur.execute("SELECT 학교명 FROM HighSchool ORDER BY 학교명")
    schools = [row[0] for row in cur.fetchall()]
    # 대학교
    cur.execute("SELECT 학교명 FROM University ORDER BY 학교명")
    unis = [row[0] for row in cur.fetchall()]
    conn.close()

    # <datalist> 옵션 문자열 생성
    options_html_hs = "\n".join(f'                <option value=\"{s}\">' for s in schools)
    options_html_uni = "\n".join(f'                <option value=\"{u}\">' for u in unis)

    # 오늘 날짜 (YYYY-MM-DD)
    today = datetime.now().strftime('%Y-%m-%d')

    return f"""
    <div id="page3" class="page-content">
      <h3>권역별 모집홍보 일일결산</h3>
      <form action="/data-entry" method="post">

        <!-- 권역 (가입 시 설정된 값만) -->
        <div class="mb-3">
          <label for="region_name" class="form-label">권역</label>
          <select id="region_name" name="region_name" class="form-select" readonly>
            <option value="{user_region}" selected>{user_region}</option>
          </select>
          <input type="hidden" name="region_name" value="{user_region}">
        </div>

        <!-- 일반 날짜 -->
        <div class="mb-3">
          <label for="date" class="form-label">날짜</label>
          <input type="date" id="date" name="date" class="form-control" value="{today}" required>
        </div>

        <!-- 실시사항/예정사항 -->
        <div class="mb-3">
          <label for="실시사항" class="form-label">실시사항</label>
          <textarea id="실시사항" name="실시사항" class="form-control" rows="2"></textarea>
        </div>
        <div class="mb-3">
          <label for="예정사항" class="form-label">예정사항</label>
          <textarea id="예정사항" name="예정사항" class="form-control" rows="2"></textarea>
        </div>

        <!-- 민간부사관 지원자수 & 날짜 -->
        <div class="row mb-3">
          <div class="col-md-6">
            <label for="civil_count" class="form-label">민간부사관 지원자수</label>
            <input type="number" id="civil_count" name="civil_count" class="form-control" value="0" min="0">
          </div>
          <div class="col-md-6">
            <label for="civil_date" class="form-label">민간부사관 날짜</label>
            <input type="date" id="civil_date" name="civil_date" class="form-control" value="{today}" required>
          </div>
        </div>

        <!-- 학사장교 지원자수 & 날짜 -->
        <div class="row mb-3">
          <div class="col-md-6">
            <label for="officer_count" class="form-label">학사장교 지원자수</label>
            <input type="number" id="officer_count" name="officer_count" class="form-control" value="0" min="0">
          </div>
          <div class="col-md-6">
            <label for="officer_date" class="form-label">학사장교 날짜</label>
            <input type="date" id="officer_date" name="officer_date" class="form-control" value="{today}" required>
          </div>
        </div>

        <!-- 홍보한 학교(고등학교) -->
        <div class="mb-3">
          <label for="school-input" class="form-label">홍보한 학교(고등학교)</label>
          <div class="input-group">
            <input list="school-list" id="school-input" class="form-control" placeholder="고등학교 입력 후 추가" autocomplete="off">
            <button type="button" id="add-school-btn" class="btn btn-outline-secondary">추가</button>
          </div>
          <datalist id="school-list">
{options_html_hs}
          </datalist>
          <div id="selected-schools" class="mt-2"></div>
        </div>

        <!-- 홍보한 학교(대학교) -->
        <div class="mb-3">
          <label for="uni-input" class="form-label">홍보한 학교(대학교)</label>
          <div class="input-group">
            <input list="uni-list" id="uni-input" class="form-control" placeholder="대학교 입력 후 추가" autocomplete="off">
            <button type="button" id="add-uni-btn" class="btn btn-outline-secondary">추가</button>
          </div>
          <datalist id="uni-list">
{options_html_uni}
          </datalist>
          <div id="selected-unis" class="mt-2"></div>
        </div>

        <button type="submit" class="btn btn-primary">저장</button>
      </form>

      <script>
      document.addEventListener('DOMContentLoaded', function() {{
        const form = document.querySelector('#page3 form');

        // 고등학교 추가 로직
        const addHsBtn = document.getElementById('add-school-btn');
        const hsInput  = document.getElementById('school-input');
        const hsContainer = document.getElementById('selected-schools');
        addHsBtn.addEventListener('click', function() {{
          const val = hsInput.value.trim();
          if (!val) return;
          if ([...hsContainer.querySelectorAll('.school-item')].some(el=>el.dataset.name===val)) {{ hsInput.value=''; return; }}
          const tag = document.createElement('span');
          tag.className = 'school-item badge bg-primary text-white me-1';
          tag.dataset.name = val;
          tag.textContent = val;
          const rm = document.createElement('button');
          rm.type='button'; rm.className='btn-close btn-close-white btn-sm ms-1';
          rm.addEventListener('click', ()=> {{
            form.querySelector(`input[name="홍보한학교"][value="${{val}}"]`)?.remove();
            tag.remove();
          }});
          tag.appendChild(rm);
          hsContainer.appendChild(tag);
          const hidden = document.createElement('input');
          hidden.type='hidden'; hidden.name='홍보한학교'; hidden.value=val;
          form.appendChild(hidden);
          hsInput.value='';
        }});

        // 대학교 추가 로직
        const addUniBtn = document.getElementById('add-uni-btn');
        const uniInput  = document.getElementById('uni-input');
        const uniContainer = document.getElementById('selected-unis');
        addUniBtn.addEventListener('click', function() {{
          const val = uniInput.value.trim();
          if (!val) return;
          if ([...uniContainer.querySelectorAll('.uni-item')].some(el=>el.dataset.name===val)) {{ uniInput.value=''; return; }}
          const tag = document.createElement('span');
          tag.className = 'uni-item badge bg-success text-white me-1';
          tag.dataset.name = val;
          tag.textContent = val;
          const rm = document.createElement('button');
          rm.type='button'; rm.className='btn-close btn-close-white btn-sm ms-1';
          rm.addEventListener('click', ()=> {{
            form.querySelector(`input[name="홍보한학교_uni"][value="${{val}}"]`)?.remove();
            tag.remove();
          }});
          tag.appendChild(rm);
          uniContainer.appendChild(tag);
          const hidden = document.createElement('input');
          hidden.type='hidden'; hidden.name='홍보한학교_uni'; hidden.value=val;
          form.appendChild(hidden);
          uniInput.value='';
        }});
      }});
      </script>
    </div>
    """
def get_page4_html():
    import pandas as pd
    import json

    # 1) 표 데이터 정의 (월별 학교명 리스트)
    data = {
        "3월": [
            "이천세무고등학교", "로봇고등학교", "대성여자상업고등학교", "대구과학기술고등학교",
            "인천비즈니스고등학교", "세종장영실고등학교", "신정고등하교", "대구보건고등학교",
            "두원공업고등학교"
        ],
        "4월": [
            "조일고등학교", "경기상업고등학교", "로봇고등학교", "가온고등학교",
            "인천비즈니스고등학교", "세종장영실고등학교", "세경고등학교", "한국철도고등학교",
            "경기상업고등학교", "인덕과학기술고등학교", "평촌경영고등학교", "신정고등학교",
            "평택여고등학교", "청주여자상업고등학교", "두원공업고등학교", "미래산업과학고등학교",
            "전남보건고등학교"
        ],
        "5월": [
            "광탄고등학교", "김제덕암고등학교", "부산항공고등학교", "충남인터넷고등학교",
            "충북산업과학고등학교", "성암국제무역고등학교", "청주여자상업고등학교", "대전대성여자고등학교",
            "예일메디텍고등학교", "인천금융고등학교", "서천여자정보고등학교", "대구고등학교",
            "다산고등학교"
        ],
        "6월": [
            "충북산업과학고등학교", "인천금융고등학교", "두원공업고등학교", "금오공업고등학교"
        ],
        "7월": [
            "대진전자통신고등학교", "충남인터넷고등학교", "창의경영고등학교",
            "청주여자상업고등학교", "한봄고등학교", "청송고등학교"
        ],
        "9월": ["당진정보고등학교", "서천여자정보고등학교"],
        "10월": ["청주여자상업고등학교"],
        "11월": ["조일고등학교", "대구과학기술고등학교", "청주여자상업고등학교"],
        "12월": ["상주공업고등학교", "대진전자통신고등학교"]
    }

    # 2) DataFrame 생성: 두 개로 분리
    # 3~7월
    keys1 = ["3월", "4월", "5월", "6월", "7월"]
    max_len1 = max(len(data[k]) for k in keys1)
    padded1 = {month: data[month] + [""] * (max_len1 - len(data[month])) for month in keys1}
    df1 = pd.DataFrame(padded1)

    # 9~12월
    keys2 = ["9월", "10월", "11월", "12월"]
    max_len2 = max(len(data.get(k, [])) for k in keys2)
    padded2 = {month: data.get(month, []) + [""] * (max_len2 - len(data.get(month, []))) for month in keys2}
    df2 = pd.DataFrame(padded2)

    # 3) DataFrame을 HTML 테이블로 변환
    df1_html = df1.to_html(
        table_id="seminarTable1",
        classes="display",
        index=False,
        border=0
    )
    footer1 = "<tfoot><tr>" + "".join("<th></th>" for _ in df1.columns) + "</tr></tfoot>"
    df1_html = df1_html.replace("</table>", footer1 + "</table>")

    df2_html = df2.to_html(
        table_id="seminarTable2",
        classes="display",
        index=False,
        border=0
    )
    footer2 = "<tfoot><tr>" + "".join("<th></th>" for _ in df2.columns) + "</tr></tfoot>"
    df2_html = df2_html.replace("</table>", footer2 + "</table>")

    # 4) 월별 학교 수 집계
    months = ["3월", "4월", "5월", "6월", "7월", "9월", "10월", "11월", "12월"]
    counts = [len([s for s in data[m] if s]) for m in months]
    labels_json = json.dumps(months, ensure_ascii=False)
    data_json = json.dumps(counts)

    return f"""
    <div id="page4" class="page-content">
      <h3>진로전담교사 세미나 결과분석</h3>

      <!-- 4-1) 3~7월 테이블 -->
      <h4>3월~7월 희망 학교</h4>
      <style>
        #seminarTable1 {{
          table-layout: fixed;
          width: 100%;
          font-size: 12px;
        }}
        #seminarTable1 th, #seminarTable1 td {{
          padding: 4px 6px;
          overflow: hidden;
          text-overflow: ellipsis;
          white-space: nowrap;
        }}
      </style>
      <div style="overflow-x:auto; margin-bottom: 20px;">
        {df1_html}
      </div>

      <!-- 4-2) 9~12월 테이블 -->
      <h4>9월~12월 희망 학교</h4>
      <style>
        #seminarTable2 {{
          table-layout: fixed;
          width: 100%;
          font-size: 12px;
        }}
        #seminarTable2 th, #seminarTable2 td {{
          padding: 4px 6px;
          overflow: hidden;
          text-overflow: ellipsis;
          white-space: nowrap;
        }}
      </style>
      <div style="overflow-x:auto; margin-bottom: 30px;">
        {df2_html}
      </div>

      <!-- DataTables 스크립트 -->
      <script src="https://code.jquery.com/jquery-3.5.1.js"></script>
      <link rel="stylesheet" type="text/css"
            href="https://cdn.datatables.net/1.13.4/css/jquery.dataTables.css">
      <script type="text/javascript" charset="utf8"
              src="https://cdn.datatables.net/1.13.4/js/jquery.dataTables.js"></script>
      <script>
      $(document).ready(function() {{
        // 테이블1 초기화 (컬럼 너비 80px)
        var table1 = $('#seminarTable1').DataTable({{
          autoWidth: false,
          columnDefs: [
            {{ width: '80px', targets: 0 }},
            {{ width: '80px', targets: 1 }},
            {{ width: '80px', targets: 2 }},
            {{ width: '80px', targets: 3 }},
            {{ width: '80px', targets: 4 }}
          ]
        }});
        $('#seminarTable1 tfoot th').each(function() {{
          $(this).html('<input type="text" placeholder="Search" style="width:70px;" />');
        }});
        table1.columns().every(function() {{
          var that = this;
          $('input', this.footer()).on('keyup change clear', function() {{
            if (that.search() !== this.value) {{
              that.search(this.value).draw();
            }}
          }});
        }});

        // 테이블2 초기화 (컬럼 너비 80px)
        var table2 = $('#seminarTable2').DataTable({{
          autoWidth: false,
          columnDefs: [
            {{ width: '80px', targets: 0 }},
            {{ width: '80px', targets: 1 }},
            {{ width: '80px', targets: 2 }},
            {{ width: '80px', targets: 3 }}
          ]
        }});
        $('#seminarTable2 tfoot th').each(function() {{
          $(this).html('<input type="text" placeholder="Search" style="width:70px;" />');
        }});
        table2.columns().every(function() {{
          var that = this;
          $('input', this.footer()).on('keyup change clear', function() {{
            if (that.search() !== this.value) {{
              that.search(this.value).draw();
            }}
          }});
        }});
      }});
      </script>

      <!-- 4-3) 월별 학교 수 세로막대그래프 -->
      <div>
        <canvas id="seminarChart" width="800" height="400"></canvas>
      </div>
      <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
      <script>
        var ctx = document.getElementById('seminarChart').getContext('2d');
        new Chart(ctx, {{
          type: 'bar',
          data: {{
            labels: {labels_json},
            datasets: [{{
              label: '방문홍보 적정시기',
              data: {data_json},
              backgroundColor: 'rgba(37, 99, 235, 0.6)',
              borderColor: 'rgba(37, 99, 235, 1)',
              borderWidth: 1
            }}]
          }},
          options: {{
            scales: {{
              y: {{
                beginAtZero: true,
                ticks: {{
                  precision: 0
                }}
              }}
            }}
          }}
        }});
      </script>
    </div>
    """





def get_chart_div(combined_chart_html):
    return f"""
    <style>
        :root {{
            --primary-color: #2563eb;
            --secondary-color: #3b82f6;
            --background-color: #ffffff;
            --text-color: #1f2937;
            --border-color: #e5e7eb;
            --hover-color: #f3f4f6;
            --shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.1), 0 2px 4px -1px rgba(0, 0, 0, 0.06);
        }}
    </style>
    <div id="chartDiv" style="
        display: none;
        position: fixed;
        top: 0;
        left: 0;
        width: 100%;
        height: 100%;
        z-index: 10000;
        background-color: var(--background-color);
        overflow: auto;
        padding: 40px;
        box-sizing: border-box;
    ">
        <div style="
            max-width: 1200px;
            margin: 0 auto;
            background-color: var(--background-color);
            border-radius: 12px;
            box-shadow: var(--shadow);
            padding: 30px;
        ">
            {combined_chart_html}
        </div>
    </div>
    """
