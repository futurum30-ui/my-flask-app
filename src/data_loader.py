# src/data_loader.py
import pandas as pd
import json

def load_geojson(filepath):
    """GeoJSON 파일을 읽어 파이썬 객체로 반환합니다."""
    with open(filepath, 'r', encoding='utf-8') as f:
        return json.load(f)

def load_excel(filepath, **kwargs):
    """Excel 파일을 읽어 DataFrame으로 반환합니다. 추가 인자는 pd.read_excel에 전달합니다."""
    return pd.read_excel(filepath, **kwargs)
