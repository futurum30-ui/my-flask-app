import calendar
from datetime import datetime, date
import pandas as pd
import json
import io
import os
from flask import Blueprint, render_template, request, flash, redirect, url_for, send_file, session

# Flask 블루프린트 생성; 템플릿은 templates 폴더 내에 둡니다.
duty_bp = Blueprint('duty_management', __name__, template_folder='templates')

# 전역 변수 (예제에서는 메모리 변수로 처리합니다. 실제 운영에서는 DB 또는 별도 스토리지가 필요합니다.)
roles = ["당직사령", "당직부관", "위병사관"]
current_year = date.today().year
current_month = date.today().month
role_data = {}             # role_data[role] = {'평일근무': [...], '휴일근무': [...]}
schedule_storage = {}      # schedule_storage[role] = 근무표 리스트
global_schedules = {role: [] for role in roles}
deletion_log = []          # 삭제된 인원 로그
month_base_days = {}       # {(연,월): 기준일}

# 근무자 명단 관리 (엑셀 불러오기 등)
worker_list = []           # 각 원소는 dict, 예: {"이름": ..., "계급": ..., ...}
role_next_index = {role: {"평일근무": 0, "휴일근무": 0} for role in roles}

# ------------------------------
# 1. 데이터 로드 및 전처리 함수
# ------------------------------
def load_role_file(file_bytes):
    duty_data = {}
    for sheet in ['평일근무', '휴일근무']:
        try:
            df = pd.read_excel(io.BytesIO(file_bytes), sheet_name=sheet)
        except Exception as e:
            df = pd.DataFrame()
        if df.empty:
            duty_data[sheet] = []
        else:
            # "근무 가능 여부"가 "O"인 행만 선택 (좌우 공백 제거)
            df = df[df["근무 가능 여부"].astype(str).str.strip() == "O"]
            personnel = []
            for idx, row in df.iterrows():
                display = f"{row['계급']} {row['이름']}"
                # 날짜 처리 (없으면 None)
                join_date = pd.to_datetime(row.get("전입일자"), errors='coerce')
                join_date = join_date.date() if pd.notna(join_date) else None
                transfer_date = pd.to_datetime(row.get("전출일자"), errors='coerce')
                transfer_date = transfer_date.date() if pd.notna(transfer_date) else None
                retirement_date = pd.to_datetime(row.get("퇴직일자"), errors='coerce')
                retirement_date = retirement_date.date() if pd.notna(retirement_date) else None
                personnel.append({
                    "display": display,
                    "전입일자": join_date,
                    "전출일자": transfer_date,
                    "퇴직일자": retirement_date,
                    "근무 가능 여부": row.get("근무 가능 여부"),
                    "예외": row.get("예외")
                })
            duty_data[sheet] = personnel
    return duty_data

# ------------------------------
# 2. 근무표 생성 함수
# ------------------------------
def generate_schedule_for_role(role, duty_data_role, year, month, base_day=1):
    num_days = calendar.monthrange(year, month)[1]
    schedule = []
    for day in range(1, num_days + 1):
        date_str = f"{year}-{month:02d}-{day:02d}"
        if day < base_day:
            schedule.append({"날짜": date_str, "근무자": "미배정", "swapped": False, "overridden": False})
            continue
        duty_date = date(year, month, day)
        sheet = "평일근무" if duty_date.weekday() < 5 else "휴일근무"
        personnel_list = duty_data_role.get(sheet, [])
        if personnel_list:
            idx = (day - base_day) % len(personnel_list)
            assigned = personnel_list[idx]["display"]
        else:
            assigned = "미배정"
        schedule.append({"날짜": date_str, "근무자": assigned, "swapped": False, "overridden": False})
    return schedule

def generate_all_schedules(base_day=None):
    global current_year, current_month, schedule_storage, global_schedules
    for role in roles:
        if role in role_data and role_data.get(role):
            schedule = generate_schedule_for_role(role, role_data[role], current_year, current_month, base_day or 1)
        else:
            num_days = calendar.monthrange(current_year, current_month)[1]
            schedule = [{"날짜": f"{current_year}-{current_month:02d}-{d:02d}", "근무자": "미배정", "swapped": False, "overridden": False} for d in range(1, num_days + 1)]
        schedule_storage[role] = schedule
        global_schedules[role] = schedule
    return global_schedules

# ------------------------------
# 3. 근무교대 기능
# ------------------------------
def swap_duty_in_schedule(role, date1, date2):
    schedule = schedule_storage.get(role, [])
    entry1 = next((e for e in schedule if e["날짜"] == date1), None)
    entry2 = next((e for e in schedule if e["날짜"] == date2), None)
    if not entry1 or not entry2:
        return False, "해당 날짜의 근무 정보를 찾을 수 없습니다."
    orig1 = entry1.get("original", entry1["근무자"])
    orig2 = entry2.get("original", entry2["근무자"])
    entry1["original"] = orig1
    entry2["original"] = orig2
    entry1["근무자"] = f"{orig2} 교대({date1})"
    entry2["근무자"] = f"{orig1} 교대({date2})"
    entry1["swapped"] = True
    entry2["swapped"] = True
    entry1["swap_info"] = f"교대({date1})"
    entry2["swap_info"] = f"교대({date2})"
    return True, "근무 교대가 완료되었습니다."

# ------------------------------
# 4. 근무자 삭제 기능
# ------------------------------
def delete_worker_from_schedule(role, date_str, deletion_reason):
    schedule = schedule_storage.get(role, [])
    entry = next((e for e in schedule if e["날짜"] == date_str), None)
    if not entry:
        return False, "해당 날짜의 근무 정보를 찾을 수 없습니다."
    deletion_log.append({
        "역할": role,
        "날짜": date_str,
        "근무자": entry["근무자"],
        "삭제사유": deletion_reason
    })
    # 간단하게 '미배정'으로 수정
    entry["근무자"] = "미배정"
    entry["swapped"] = False
    entry["overridden"] = False
    return True, f"{date_str}의 근무자가 삭제되었습니다."

# ------------------------------
# 5. 근무표 JSON 저장/불러오기 기능
# ------------------------------
def save_schedule_to_json():
    data = {
        "global_schedules": global_schedules,
        "role_data": role_data,
        "role_next_index": role_next_index,
        "current_year": current_year,
        "current_month": current_month,
        "deletion_log": deletion_log,
        "schedule_storage": schedule_storage,
        "month_base_days": month_base_days
    }
    return json.dumps(data, ensure_ascii=False, indent=2)

def load_schedule_from_json(json_str):
    global global_schedules, role_data, role_next_index, current_year, current_month, deletion_log, schedule_storage, month_base_days
    data = json.loads(json_str)
    global_schedules = data.get("global_schedules", {})
    role_data = data.get("role_data", {})
    role_next_index = data.get("role_next_index", {})
    current_year = data.get("current_year", current_year)
    current_month = data.get("current_month", current_month)
    deletion_log.clear()
    deletion_log.extend(data.get("deletion_log", []))
    schedule_storage.update(data.get("schedule_storage", {}))
    month_base_days.update(data.get("month_base_days", {}))
    return True

# ------------------------------
# 6. 엑셀 내보내기 기능
# ------------------------------
def export_schedule_to_excel(role):
    schedule = schedule_storage.get(role, [])
    if not schedule:
        return None
    df = pd.DataFrame(schedule)
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="xlsxwriter") as writer:
        df.to_excel(writer, index=False, sheet_name=role)
        if deletion_log:
            df_del = pd.DataFrame(deletion_log)
            df_del.to_excel(writer, index=False, sheet_name="삭제인원 로그")
    output.seek(0)
    return output

# ------------------------------
# 7. 근무자 명단 관리 기능
# ------------------------------
def export_worker_list_to_excel():
    if not worker_list:
        return None
    df = pd.DataFrame(worker_list)
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="xlsxwriter") as writer:
        df.to_excel(writer, index=False, sheet_name="근무자 명단")
    output.seek(0)
    return output

# ------------------------------
# 8. Blueprint 엔드포인트
# ------------------------------

# 메인 대시보드 (탭 메뉴)
@duty_bp.route('/', methods=['GET'])
def index():
    return render_template('duty_management_main.html', roles=roles, deletion_log=deletion_log)

# 근무편성 페이지 (Excel 업로드 및 기준일 입력)
@duty_bp.route('/schedule', methods=['GET', 'POST'])
def schedule():
    global current_year, current_month
    if request.method == 'POST':
        role = request.form.get('role')
        base_date_str = request.form.get('base_date')
        file = request.files.get('duty_file')
        if not role or not base_date_str or not file:
            flash("역할, 생성 기준일, 파일 모두 입력하세요.", "warning")
            return redirect(url_for('duty_management.schedule'))
        try:
            base_date = datetime.strptime(base_date_str, "%Y-%m-%d").date()
        except ValueError:
            flash("날짜 형식은 YYYY-MM-DD 여야 합니다.", "warning")
            return redirect(url_for('duty_management.schedule'))
        current_year = base_date.year
        current_month = base_date.month
        file_bytes = file.read()
        role_data[role] = load_role_file(file_bytes)
        schedule = generate_schedule_for_role(role, role_data[role], current_year, current_month, base_day=base_date.day)
        schedule_storage[role] = schedule
        global_schedules[role] = schedule
        flash("근무편성이 완료되었습니다.", "success")
        return render_template('duty_management_schedule.html', role=role, schedule=schedule,
                               year=current_year, month=current_month)
    return render_template('duty_management_schedule.html', roles=roles)

# 근무교대 페이지 (간단한 폼)
@duty_bp.route('/swap', methods=['GET', 'POST'])
def swap():
    if request.method == 'POST':
        role = request.form.get('role')
        existing_date = request.form.get('existing_date')
        new_date = request.form.get('new_date')
        success, msg = swap_duty_in_schedule(role, existing_date, new_date)
        flash(msg, "success" if success else "warning")
        return redirect(url_for('duty_management.swap'))
    return render_template('duty_management_swap.html', roles=roles)

# 근무자 삭제 페이지
@duty_bp.route('/delete', methods=['GET', 'POST'])
def delete_duty():
    if request.method == 'POST':
        role = request.form.get('role')
        date_str = request.form.get('date')
        deletion_reason = request.form.get('reason')
        success, msg = delete_worker_from_schedule(role, date_str, deletion_reason)
        flash(msg, "success" if success else "warning")
        return redirect(url_for('duty_management.delete_duty'))
    return render_template('duty_management_delete.html', roles=roles)

# 엑셀 내보내기
@duty_bp.route('/export/<role>')
def export(role):
    output = export_schedule_to_excel(role)
    if output is None:
        flash("해당 역할의 근무표가 없습니다.", "warning")
        return redirect(url_for('duty_management.index'))
    filename = f"{role}_schedule_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
    return send_file(output, as_attachment=True, download_name=filename,
                     mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')

# 근무표 JSON 저장 보기
@duty_bp.route('/save_schedule', methods=['GET'])
def save_schedule():
    json_str = save_schedule_to_json()
    return render_template('duty_management_save.html', json_str=json_str)

# 근무표 불러오기 (JSON 파일 업로드)
@duty_bp.route('/load_schedule', methods=['GET', 'POST'])
def load_schedule():
    if request.method == 'POST':
        file = request.files.get('json_file')
        if file:
            json_str = file.read().decode('utf-8')
            load_schedule_from_json(json_str)
            flash("근무표를 불러왔습니다.", "success")
            return redirect(url_for('duty_management.index'))
        else:
            flash("파일을 선택하세요.", "warning")
    return render_template('duty_management_load.html')

# 근무자 명단 관리 페이지
@duty_bp.route('/worker_management', methods=['GET', 'POST'])
def worker_management():
    global worker_list
    if request.method == 'POST':
        action = request.form.get('action')
        if action == 'load':
            file = request.files.get('worker_file')
            if file:
                try:
                    df = pd.read_excel(file)
                    worker_list = df.to_dict(orient="records")
                    flash("근무자 명단이 로드되었습니다.", "success")
                except Exception as e:
                    flash("파일 로드 실패: " + str(e), "warning")
            else:
                flash("파일을 선택하세요.", "warning")
        elif action == 'add_row':
            worker_list.append({})  # 빈 행 추가
            flash("행이 추가되었습니다.", "info")
        elif action == 'save':
            output = export_worker_list_to_excel()
            if output:
                filename = f"worker_list_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
                return send_file(output, as_attachment=True, download_name=filename,
                                 mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
            else:
                flash("저장할 데이터가 없습니다.", "warning")
    return render_template('duty_management_worker.html', worker_list=worker_list)

# 삭제 인원 로그 보기
@duty_bp.route('/deletion_log')
def deletion_log_view():
    return render_template('duty_management_deletion.html', deletion_log=deletion_log)
