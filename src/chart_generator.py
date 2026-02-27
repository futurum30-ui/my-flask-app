# src/chart_generator.py
import plotly.graph_objects as go
import random

def create_region_charts(regions, actual_values):
    """권역별 실제 수치와 목표 수치를 비교하는 3종류의 차트를 생성합니다."""
    target1 = [val + random.randint(100,300) for val in actual_values]
    target2 = [val + random.randint(100,300) for val in actual_values]
    target3 = [val + random.randint(100,300) for val in actual_values]

    # 데이터 정렬
    sorted_data = sorted(zip(regions, actual_values), key=lambda x: x[1], reverse=True)
    sorted_regions = [r for r, _ in sorted_data]
    sorted_values = [v for _, v in sorted_data]
    
    # 색상 설정
    colors = ['#1f77b4', '#ff7f0e', '#2ca02c', '#d62728', '#9467bd', 
              '#8c564b', '#e377c2', '#7f7f7f', '#bcbd22', '#17becf',
              '#1f77b4', '#ff7f0e', '#2ca02c', '#d62728', '#9467bd', '#8c564b']
    
    # 첫 번째 차트: 가로 막대 그래프
    fig1 = go.Figure()
    fig1.add_trace(go.Bar(
        x=sorted_values,
        y=sorted_regions,
        orientation='h',
        marker_color=colors,
        text=sorted_values,
        textposition='auto',
        texttemplate='%{text:,}',
        hovertemplate='%{y}: %{x:,}명<extra></extra>'
    ))
    
    fig1.update_layout(
        title='권역별 현황',
        title_font=dict(size=16),
        xaxis_title='지원자 수',
        yaxis_title='권역',
        height=500,  # 높이 조정
        margin=dict(l=100, r=50, t=50, b=50),  # 여백 조정
        xaxis=dict(
            tickformat=',d',
            title_font=dict(size=12),
            tickfont=dict(size=10)
        ),
        yaxis=dict(
            title_font=dict(size=12),
            tickfont=dict(size=10)
        ),
        plot_bgcolor='white',
        paper_bgcolor='white',
        showlegend=False
    )

    fig2 = go.Figure()
    fig2.add_trace(go.Bar(x=regions, y=actual_values, name='실제 수치'))
    fig2.add_trace(go.Scatter(x=regions, y=target2, name='목표 수치', mode='lines+markers'))
    fig2.update_layout(title='권역별 현역부사관 모집 달성률', barmode='group')

    fig3 = go.Figure()
    fig3.add_trace(go.Bar(x=regions, y=actual_values, name='실제 수치'))
    fig3.add_trace(go.Scatter(x=regions, y=target3, name='목표 수치', mode='lines+markers'))
    fig3.update_layout(title='권역별 학사장교 모집 달성률', barmode='group')

    return fig1, fig2, fig3

def get_combined_chart_html(fig1, fig2, fig3):
    """3개의 차트를 결합하여 HTML 코드로 반환합니다."""
    chart1_html = fig1.to_html(full_html=False, include_plotlyjs='cdn')
    chart2_html = fig2.to_html(full_html=False, include_plotlyjs=False)
    chart3_html = fig3.to_html(full_html=False, include_plotlyjs=False)
    chart4_html = "<div></div>"  # 필요 시 빈 공간 처리

    combined_chart_html = f"""
    <div style="display: flex; flex-wrap: wrap; justify-content: space-around; padding:20px;">
        <div style="width:48%; margin-bottom:20px;">{chart1_html}</div>
        <div style="width:48%; margin-bottom:20px;">{chart2_html}</div>
        <div style="width:48%; margin-bottom:20px;">{chart3_html}</div>
        <div style="width:48%; margin-bottom:20px;">{chart4_html}</div>
    </div>
    """
    return combined_chart_html
