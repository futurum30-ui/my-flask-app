import pandas as pd

# pd.read_excel() 메서드를 사용하여 엑셀 파일 읽기
test1 = pd.read_excel('data/권역데이터.xlsx', sheet_name='현황')
test1_row = test1[test1["권역명"] == "서울"]
print(test1_row)

test2 = pd.read_excel('data/권역데이터.xlsx', sheet_name='주차별 지원자 추이(민간부사관)')
week_series_civil = test2.iloc[0].drop("권역명")
df_week_civil = pd.DataFrame({'주차': week_series_civil.index,'지원자수': week_series_civil.values})
print(df_week_civil)
