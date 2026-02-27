from cx_Freeze import setup, Executable
import sys
import os
sys.setrecursionlimit(5000)

# 필요한 경우 리소스 파일이나 기타 파일을 포함하려면 아래 리스트에 추가합니다.
# 예: include_files = [("path/to/resource.png", "resource.png")]
include_files = []

# build_exe 옵션: 사용한 패키지들과 포함할 추가 파일들을 지정합니다.
build_exe_options = {
    "packages": ["tkinter", "sqlite3", "json", "pandas", "openpyxl"],
    "include_files": include_files,
    # "excludes": []  # 필요 없는 패키지가 있다면 제외할 수 있습니다.
}

# Windows GUI 애플리케이션인 경우 base를 "Win32GUI"로 설정합니다.
base = None
if sys.platform == "win32":
    base = "Win32GUI"

# Executable 객체에 실행할 스크립트 이름과 아이콘(선택 사항)을 지정합니다.
executables = [
    Executable("survey_program.py", base=base, target_name="SurveyProgram.exe", icon=None)
]

setup(
    name="Survey Program",
    version="1.0",
    description="설문 작성, 응답 및 응답 관리 프로그램",
    options={"build_exe": build_exe_options},
    executables=executables
)
