from flask import Blueprint, render_template, current_app, json
import os
import pandas as pd

recruit_bp = Blueprint('recruit', __name__, url_prefix='/recruit')

@recruit_bp.route('/schedule')
def show_schedule():
    """
    엑셀(data.xlsx) 파일을 읽어, 
    - '모집구분', 'title', 'start', 'end', 'backgroundColor', 'borderColor' 열 데이터를 이용해 이벤트를 생성하고,
    - 모집구분별 색상(범례)도 추출하여
    calendar.html 템플릿에 전달합니다.
    """
    file_path = os.path.join(current_app.root_path, 'data/모집일정.xlsx')
    
    try:
        df = pd.read_excel(file_path)
    except Exception as e:
        return f"엑셀 파일을 읽는 중 오류 발생: {str(e)}", 500

    # 필요한 열이 있는지 확인 (없으면 에러 반환)
    required_columns = ['모집구분', 'title', 'start', 'end', 'backgroundColor', 'borderColor']
    if not set(required_columns).issubset(df.columns):
        return "Excel 파일에 필요한 열이 없습니다.", 400

    # 날짜 열이 DateTime 형식일 경우, FullCalendar가 인식할 수 있게 문자열('YYYY-MM-DD')로 변환
    df['start'] = pd.to_datetime(df['start']).dt.strftime('%Y-%m-%d')
    df['end'] = pd.to_datetime(df['end']).dt.strftime('%Y-%m-%d')

    # 이벤트 리스트 생성: 각 행이 이벤트 하나가 됨.
    events = df.to_dict('records')

    # 모집구분 별 색상 범례 데이터 생성 (중복 제거)
    legend_df = df[['모집구분', 'backgroundColor', 'borderColor']].drop_duplicates()
    legend = legend_df.to_dict('records')

    return render_template('calendar.html',
                           events=json.dumps(events, ensure_ascii=False),
                           legend=legend)
