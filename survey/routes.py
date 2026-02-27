import io, json, math, re
from datetime import datetime
import sqlite3
import pandas as pd
from flask import make_response

from flask import (
    Blueprint, render_template, request, redirect, url_for,
    session, flash, send_file, jsonify, abort
)
from flask_login import login_required, current_user
import os
from werkzeug.utils import secure_filename
from flask import current_app


# --- 설정 ---
SURVEY_DB_PATH = "survey.db"  # 메인앱과 동일 경로 사용
INSTRUCTION_UPLOAD_SUBDIR = "static/uploads/survey_instructions"

survey_bp = Blueprint("survey", __name__)

# ---------------------------
# 내부 유틸 / DB 보조 함수
# ---------------------------
def _db():
    conn = sqlite3.connect(SURVEY_DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def ensure_survey_tables():
    """메인앱에서 users 테이블을 만들고 호출해주세요.
    설문 관련 테이블만 이쪽에서 보장합니다.
    """
    conn = _db()
    cur = conn.cursor()
    # 설문 응답 저장
    cur.execute("""
        CREATE TABLE IF NOT EXISTS responses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            survey_name TEXT,
            response TEXT,
            user_id INTEGER,
            submitted_at TIMESTAMP DEFAULT (datetime('now','localtime'))
        )
    """)
    # 게시된 설문
    cur.execute("""
        CREATE TABLE IF NOT EXISTS published_surveys (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            survey_json TEXT,
            uploaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    # ---- 여기부터 추가: 컬럼 확장 ----
    cur.execute("PRAGMA table_info(published_surveys)")
    cols = [r[1] for r in cur.fetchall()]

    if "title" not in cols:
        cur.execute("ALTER TABLE published_surveys ADD COLUMN title TEXT DEFAULT ''")
    if "description" not in cols:
        cur.execute("ALTER TABLE published_surveys ADD COLUMN description TEXT DEFAULT ''")
    if "is_active" not in cols:
        cur.execute("ALTER TABLE published_surveys ADD COLUMN is_active INTEGER DEFAULT 1")

    conn.commit()
    conn.close()

def _insert_response(survey_name, response_dict):
    conn = _db()
    cur = conn.cursor()
    response_json = json.dumps(response_dict, ensure_ascii=False)
    user_id = current_user.get_id()  # 익명일 경우 None
    cur.execute("""
        INSERT INTO responses (survey_name, response, user_id)
        VALUES (?, ?, ?)
    """, (survey_name, response_json, user_id))
    conn.commit()
    conn.close()

def _export_flattened_responses_for_survey(survey_name):
    conn = _db()
    cur = conn.cursor()
    cur.execute("""
       SELECT r.response, r.submitted_at, u.username, u.name, IFNULL(u.gender, '') as gender, u.birth, u.phone
       FROM responses r
       LEFT JOIN users u ON r.user_id = u.id
       WHERE r.survey_name = ?
       ORDER BY r.submitted_at
    """, (survey_name,))
    rows = cur.fetchall()
    conn.close()

    export_data = []
    seq = 1
    for row in rows:
        response_str, submitted_at, username, name, gender, birth, phone = row
        username = username or "알 수 없음"
        name     = name     or "알 수 없음"
        gender   = gender   or "알 수 없음"
        birth    = birth    or "알 수 없음"
        phone    = phone    or "알 수 없음"
        try:
            response_dict = json.loads(response_str)
        except Exception:
            continue
        for question, answer in response_dict.items():
            if isinstance(answer, list):
                answer_str = ", ".join(answer)
            else:
                answer_str = answer
            export_data.append([seq, username, name, gender, birth, phone, submitted_at, question, answer_str])
            seq += 1

    if not export_data:
        return None

    df = pd.DataFrame(export_data, columns=["순서", "아이디", "이름", "성별", "생년월일", "연락처", "제출일", "문항", "답변"])
    output = io.BytesIO()
    filename = f"{survey_name}_responses_flat_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
    with pd.ExcelWriter(output, engine="xlsxwriter") as writer:
        df.to_excel(writer, index=False)
    output.seek(0)
    return output, filename

# ---------------------------
# 설문 작성 (Designer)
# ---------------------------
@survey_bp.route('/designer', methods=['GET', 'POST'])
@login_required
def designer():
    if not current_user.is_admin:
        flash("권한이 없습니다. 일반 사용자는 설문 응답 기능만 이용 가능합니다.", "warning")
        return redirect(url_for('survey.responder'))

    if 'survey' not in session:
        session['survey'] = {'name': '', 'questions': [], 'instruction_image': None}
    survey = session['survey']

    if request.method == 'POST':
        action = request.form.get('action')

        if action == 'set_name':
            survey['name'] = request.form.get('survey_name', '').strip()
            session['survey'] = survey
            flash("설문 이름이 설정되었습니다.", "info")

        elif action == 'add_question':
            question_text = request.form.get('question_text', '').strip()
            q_type = request.form.get('question_type', '객관식')

            # ✅ 추가: 문항별 필수응답 여부
            required = (request.form.get('required') == 'on')

            # 1) 홀더 변수
            options = []
            allow_multiple = None
            font_size = None
            font_color = None
            font_weight = False
            table_conf = None
            choice_groups = []

            if not question_text:
                flash("문항 내용을 입력하세요.", "warning")
                return redirect(url_for('survey.designer'))

            # 2) 타입별 수집/검증
            if q_type == '객관식':
                options_raw = request.form.get('options', '')
                options = [opt.strip() for opt in options_raw.split(',') if opt.strip()]
                if not options:
                    flash("객관식 문항은 최소 하나 이상의 옵션이 필요합니다.", "warning")
                    return redirect(url_for('survey.designer'))
                allow_multiple = (request.form.get('allow_multiple', 'true').lower() == 'true')

                # 그룹 제약조건: "1-5:1;6-10:1" 형식
                groups_spec = (request.form.get('choice_groups') or '').strip()
                if groups_spec:
                    tmp_groups = []
                    for chunk in groups_spec.split(';'):
                        chunk = chunk.strip()
                        if not chunk:
                            continue
                        m = re.match(r'^(\d+)\s*-\s*(\d+)\s*:\s*(\d+)$', chunk)
                        if not m:
                            continue
                        start_idx = int(m.group(1))
                        end_idx   = int(m.group(2))
                        req_cnt   = int(m.group(3))
                        if start_idx <= 0 or end_idx <= 0:
                            continue
                        if end_idx < start_idx:
                            start_idx, end_idx = end_idx, start_idx
                        tmp_groups.append({
                            "start": start_idx - 1,  # 0-based
                            "end":   end_idx   - 1,
                            "min":   req_cnt,
                            "max":   req_cnt
                        })
                    if tmp_groups:
                        choice_groups = tmp_groups
                        if allow_multiple is False:
                            allow_multiple = True

            elif q_type == '설명문':
                font_size   = request.form.get('font_size', '14')
                font_color  = request.form.get('font_color', '#000000')
                font_weight = (request.form.get('font_weight') == 'on')

            elif q_type == '표':
                # 기본 라벨/모드
                row_labels = request.form.getlist('table_rows[]')       # ["행1", ...]
                col_labels = request.form.getlist('table_cols[]')       # ["열1", ...]
                table_mode = request.form.get('table_mode', 'single')   # single/multi/text

                # --- 열 그룹 제약 (multi 모드에서만 사용) ---
                table_choice_groups_spec = (request.form.get('table_choice_groups') or '').strip()

                # --- 데이터 영역 메타 ---
                merges_json          = (request.form.get('table_merges') or '').strip()
                cell_text_json       = (request.form.get('table_cell_text') or '').strip()
                borders_global_json  = (request.form.get('table_borders_global') or '').strip()
                borders_cells_json   = (request.form.get('table_borders_cells') or '').strip()

                # --- 상위 그룹헤더 (2단 헤더 전용) ---
                groups_json          = (request.form.get('table_header_groups') or '').strip()

                def _load_or_default(s, default):
                    try:
                        return json.loads(s) if s else default
                    except Exception:
                        return default

                merges          = _load_or_default(merges_json, [])
                cell_text       = _load_or_default(cell_text_json, {})
                borders_global  = _load_or_default(borders_global_json, {})
                borders_cells   = _load_or_default(borders_cells_json, {})
                groups          = _load_or_default(groups_json, [])

                R = max(0, len(row_labels))
                C = max(0, len(col_labels))

                # 데이터 병합 클린업
                safe_merges = []
                for m in merges:
                    try:
                        r = int(m.get('r', 0)); c = int(m.get('c', 0))
                        rs = max(1, int(m.get('rowspan', 1))); cs = max(1, int(m.get('colspan', 1)))
                    except Exception:
                        continue
                    if r < 0 or c < 0:
                        continue
                    if R and r >= R:
                        continue
                    if table_mode in ('single', 'multi'):
                        if C and c >= C:
                            continue
                    safe_merges.append({'r': r, 'c': c, 'rowspan': rs, 'colspan': cs})

                # 그룹헤더 검증
                safe_groups = []
                for g in groups:
                    try:
                        start = int(g.get('start', 0))
                        span  = max(1, int(g.get('span', 1)))
                        label = str(g.get('label', '')).strip()
                    except Exception:
                        continue
                    if start < 0 or span < 1:
                        continue
                    if table_mode in ('single', 'multi'):
                        if C == 0 or start >= C or start + span > C:
                            continue
                    if table_mode == 'text':
                        continue
                    safe_groups.append({'start': start, 'span': span, 'label': label})

                borders_global_norm = {
                    'style': borders_global.get('style', 'solid'),
                    'width': int(borders_global.get('width', 1) or 1),
                    'color': borders_global.get('color', '#999')
                }

                # 열 그룹 제약 파싱
                safe_choice_groups = []
                if table_mode == 'multi' and table_choice_groups_spec and C > 0:
                    for chunk in table_choice_groups_spec.split(';'):
                        chunk = chunk.strip()
                        if not chunk:
                            continue
                        m = re.match(r'^(\d+)\s*-\s*(\d+)\s*:\s*(\d+)$', chunk)
                        if not m:
                            continue
                        start_idx = int(m.group(1))
                        end_idx   = int(m.group(2))
                        req_cnt   = int(m.group(3))
                        if start_idx <= 0 or end_idx <= 0:
                            continue
                        if end_idx < start_idx:
                            start_idx, end_idx = end_idx, start_idx
                        start0 = start_idx - 1
                        end0   = end_idx   - 1
                        if start0 >= C or end0 < 0:
                            continue
                        if end0 >= C:
                            end0 = C - 1
                        if start0 > end0:
                            continue
                        safe_choice_groups.append({
                            'start': start0,
                            'end':   end0,
                            'min':   req_cnt,
                            'max':   req_cnt
                        })

                table_conf = {
                    'rows': row_labels,
                    'cols': col_labels,
                    'mode': table_mode,
                    'merges': safe_merges,
                    'cell_text': cell_text,
                    'borders': {
                        'global': borders_global_norm,
                        'cells': borders_cells
                    },
                    'header': {
                        'groups': safe_groups
                    }
                }

                if safe_choice_groups:
                    table_conf['choice_groups'] = safe_choice_groups

            # 3) 최종 new_question 추가
            new_question = {
                'question': question_text,
                'type': q_type,
                # ✅ 저장: 필수응답 여부
                'required': required
            }

            if q_type == '객관식':
                new_question['options'] = options
                new_question['allow_multiple'] = allow_multiple
                if choice_groups:
                    new_question['choice_groups'] = choice_groups

            elif q_type == '설명문':
                new_question['font_size'] = font_size
                new_question['font_color'] = font_color
                new_question['font_weight'] = font_weight

            elif q_type == '표':
                new_question['table'] = table_conf

            survey.setdefault('questions', []).append(new_question)
            session['survey'] = survey
            flash("문항이 추가되었습니다.", "info")
            return redirect(url_for('survey.designer'))

        elif action == 'delete_question':
            idx = request.form.get('question_idx')
            if idx is not None:
                try:
                    idx = int(idx)
                    if 0 <= idx < len(survey['questions']):
                        del survey['questions'][idx]
                        session['survey'] = survey
                        flash("문항이 삭제되었습니다.", "info")
                    else:
                        flash("잘못된 문항 인덱스입니다.", "warning")
                except:
                    flash("문항 삭제 중 오류가 발생했습니다.", "warning")

        elif action == 'move_question':
            idx = request.form.get('question_idx')
            direction = request.form.get('direction')
            if idx is not None and direction in ['up', 'down']:
                try:
                    idx = int(idx)
                    if direction == 'up' and idx > 0:
                        survey['questions'][idx-1], survey['questions'][idx] = (
                            survey['questions'][idx], survey['questions'][idx-1]
                        )
                        session['survey'] = survey
                        flash("문항이 위로 이동되었습니다.", "info")
                    elif direction == 'down' and idx < len(survey['questions'])-1:
                        survey['questions'][idx+1], survey['questions'][idx] = (
                            survey['questions'][idx], survey['questions'][idx+1]
                        )
                        session['survey'] = survey
                        flash("문항이 아래로 이동되었습니다.", "info")
                    else:
                        flash("더 이상 이동할 수 없습니다.", "warning")
                except:
                    flash("문항 순서 변경 중 오류가 발생했습니다.", "warning")

        elif action == 'save_survey':
            survey_name = survey.get('name', '').strip()
            if not survey_name:
                flash("먼저 설문 이름을 설정하세요.", "warning")
                return redirect(url_for('survey.designer'))
            json_data = json.dumps(survey, ensure_ascii=False, indent=2)
            safe_name = re.sub(r'[^\w\-_.]', '_', survey_name)

            resp = make_response(json_data)
            resp.mimetype = 'application/json'
            resp.headers['Content-Disposition'] = f'attachment; filename={safe_name}.json'
            return resp

        elif action == 'publish_survey':
            survey_name = survey.get('name', '').strip()
            if not survey_name:
                flash("먼저 설문 이름을 설정하세요.", "warning")
                return redirect(url_for('survey.designer'))

            desc = (request.form.get('survey_description') or '').strip()
            json_data = json.dumps(survey, ensure_ascii=False, indent=2)

            conn = _db()
            cur = conn.cursor()
            cur.execute("""
                INSERT INTO published_surveys (survey_json, title, description, is_active)
                VALUES (?, ?, ?, 1)
            """, (json_data, survey_name, desc))
            conn.commit()
            conn.close()

            flash("설문이 게시되었습니다.", "info")
            return redirect(url_for('survey.designer'))

        elif action == 'load_survey':
            if 'survey_file' in request.files:
                f = request.files['survey_file']
                if f and f.filename.endswith('.json'):
                    try:
                        loaded_survey = json.load(f)
                        session['survey'] = loaded_survey
                        flash("설문 파일이 성공적으로 로드되었습니다.", "info")
                    except:
                        flash("설문 파일 로드 중 오류가 발생했습니다.", "warning")
                else:
                    flash("유효한 JSON 파일을 업로드하세요.", "warning")

        elif action == 'set_instruction':
            # 안내 이미지 설정 / 삭제
            if request.form.get('clear_instruction') == '1':
                survey['instruction_image'] = None
                session['survey'] = survey
                flash("안내 이미지가 삭제되었습니다.", "info")
                return redirect(url_for('survey.designer'))

            file = request.files.get('instruction_image')

            if not file or file.filename == '':
                flash("업로드할 안내 이미지 파일을 선택해주세요.", "warning")
                return redirect(url_for('survey.designer'))

            filename = secure_filename(file.filename)
            ext = os.path.splitext(filename)[1].lower()
            if ext not in ['.jpg', '.jpeg', '.png', '.gif', '.webp']:
                flash("이미지 파일(jpg, png, gif, webp)만 업로드할 수 있습니다.", "warning")
                return redirect(url_for('survey.designer'))

            upload_dir = os.path.join(current_app.root_path, INSTRUCTION_UPLOAD_SUBDIR)
            os.makedirs(upload_dir, exist_ok=True)

            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            save_name = f"{ts}_{filename}"
            save_path = os.path.join(upload_dir, save_name)
            file.save(save_path)

            public_path = "/" + os.path.join(INSTRUCTION_UPLOAD_SUBDIR, save_name).replace("\\", "/")

            survey['instruction_image'] = public_path
            session['survey'] = survey

            flash("안내 이미지가 설정되었습니다.", "info")
            return redirect(url_for('survey.designer'))

        return redirect(url_for('survey.designer'))

    return render_template('survey/designer.html', title="설문 작성", survey=survey)

@survey_bp.route('/designer/reorder', methods=['POST'])
@login_required
def designer_reorder():
    if not current_user.is_admin:
        return abort(403)

    if 'survey' not in session:
        session['survey'] = {'name': '', 'questions': [], 'instruction_image': None}

    survey = session['survey']
    questions = survey.get('questions', [])

    data = request.get_json(silent=True) or {}
    order = data.get('order')

    if (not isinstance(order, list) or len(order) != len(questions)
        or any((not isinstance(i, int) or i < 0 or i >= len(questions)) for i in order)):
        return jsonify({"ok": False, "error": "invalid order payload"}), 400

    new_questions = [questions[i] for i in order]
    survey['questions'] = new_questions
    session['survey'] = survey
    session.modified = True

    return jsonify({"ok": True, "new_index_map": list(range(len(new_questions)))}), 200


# ---------------------------
# 설문 응답 (Responder)
# ---------------------------
@survey_bp.route('/responder', methods=['GET', 'POST'])
def responder():
    # 파일 업로드로 임시 설문 로드
    if request.method == 'POST' and 'survey_file' in request.files:
        f = request.files['survey_file']
        if f:
            try:
                survey = json.load(f)
                session['responder_survey'] = survey
                session['current_page'] = 0
                session.pop('survey_instructions_shown', None)
                session.pop('collected_responses', None)
                session.pop('last_survey_id', None)
                session.pop('selected_published_id', None)  # ✅ 업로드 설문은 선택 설문 개념 제거
                flash("설문이 로드되었습니다.", "info")
                return redirect(url_for('survey.responder'))
            except Exception:
                flash("유효한 설문 파일이 아닙니다.", "warning")

    # 세션에 설문이 없으면 목록 페이지로 이동 (자동 로딩 없음)
    survey = session.get('responder_survey')
    if not survey:
        flash("응답할 설문을 선택해주세요.", "info")
        return redirect(url_for('survey.survey_list'))

    # 페이징
    current_page       = session.get('current_page', 0)
    questions          = survey.get("questions", [])
    questions_per_page = 10
    total_pages        = math.ceil(len(questions) / questions_per_page) if questions else 1
    start_idx          = current_page * questions_per_page
    end_idx            = start_idx + questions_per_page
    page_questions     = questions[start_idx:end_idx]

    # 현재까지 수집된 응답 가져오기/초기화
    collected_responses = dict(session.get('collected_responses') or {})

    def _is_blank_text(x: str) -> bool:
        return (x is None) or (str(x).strip() == "")

    if request.method == 'POST':
        action = request.form.get('action')

        # -------------------------
        # ✅ 현재 페이지 질문 응답 수집 + (필수 검증용) 결측 체크
        # -------------------------
        missing_required = []  # [(문항번호, 문항텍스트, 추가설명), ...]

        for local_i, q in enumerate(page_questions):
            idx = start_idx + local_i
            key = f"q_{idx}"

            q_text = q.get("question", "")
            q_type = q.get("type")
            is_required = bool(q.get("required"))

            # ---- 주관식 ----
            if q_type == "주관식":
                ans = request.form.get(key, "").strip()
                answer = ans
                if is_required and _is_blank_text(ans):
                    missing_required.append((idx + 1, q_text, ""))

            # ---- 객관식 ----
            elif q_type == "객관식":
                if q.get("allow_multiple") is not None and not q.get("allow_multiple"):
                    sel   = (request.form.get(key, "") or "").strip()
                    other = (request.form.get(f"{key}_other", "") or "").strip()

                    if sel == "기타":
                        if other:
                            answer = [f"기타: {other}"]
                        else:
                            answer = ["기타"]  # 기타만 선택하고 입력 안 했을 수도
                    else:
                        answer = [sel] if sel else []

                    if is_required:
                        # 단일선택은 sel이 있어야 함. '기타'면 other까지 있으면 더 엄격하지만,
                        # 일단 "선택 자체" 기준으로 필수 처리
                        if not sel:
                            missing_required.append((idx + 1, q_text, ""))

                else:
                    opts  = request.form.getlist(key)
                    opts  = [o.strip() for o in opts if o and o.strip()]
                    other = (request.form.get(f"{key}_other", "") or "").strip()

                    if "기타" in opts and other:
                        opts = [o if o != "기타" else f"기타: {other}" for o in opts]

                    answer = opts

                    if is_required and len(opts) == 0:
                        missing_required.append((idx + 1, q_text, ""))

            # ---- 표(매트릭스) ----
            elif q_type == "표":
                table = q.get("table", {}) or {}
                rows = table.get("rows", []) or []
                mode = table.get("mode", "single")

                row_answers_strings = []
                row_missing = []  # 어떤 행이 비었는지 기록

                for r_i, r_label in enumerate(rows):
                    r_label_str = str(r_label)

                    if mode == "single":
                        sel = (request.form.get(f"{key}_row_{r_i}", "") or "").strip()
                        row_answers_strings.append(f"{r_label_str}: {sel if sel else ''}")
                        if is_required and _is_blank_text(sel):
                            row_missing.append(r_label_str)

                    elif mode == "multi":
                        sels = request.form.getlist(f"{key}_row_{r_i}")
                        sels = [s.strip() for s in sels if s and s.strip()]
                        row_answers_strings.append(f"{r_label_str}: {', '.join(sels) if sels else ''}")
                        if is_required and len(sels) == 0:
                            row_missing.append(r_label_str)

                    else:  # text
                        txt = (request.form.get(f"{key}_row_{r_i}_text", "") or "").strip()
                        row_answers_strings.append(f"{r_label_str}: {txt}")
                        if is_required and _is_blank_text(txt):
                            row_missing.append(r_label_str)

                answer = row_answers_strings

                if is_required and row_missing:
                    # 표는 어느 행이 비었는지 알려주기
                    missing_required.append((idx + 1, q_text, f"(미응답 행: {', '.join(row_missing)})"))

            # ---- 기타/알 수 없는 타입 ----
            else:
                ans = request.form.get(key, "").strip()
                answer = ans
                if is_required and _is_blank_text(ans):
                    missing_required.append((idx + 1, q_text, ""))

            collected_responses[q_text] = answer

        # 저장(미응답이어도 일단 입력값은 보존)
        session['collected_responses'] = collected_responses
        session.modified = True

        # -------------------------
        # ✅ 필수 검증: next_page / submit_response 때만 막기
        # -------------------------
        if action in ("next_page", "submit_response"):
            if missing_required:
                # 보기 좋은 메시지
                lines = []
                for n, qt, extra in missing_required:
                    lines.append(f"{n}. {qt} {extra}".strip())
                flash("필수 문항이 비어 있습니다. 아래 문항을 작성해주세요:\n" + "\n".join(lines), "warning")
                return redirect(url_for('survey.responder'))

        # -------------------------
        # 페이지 이동/제출
        # -------------------------
        if action == "next_page":
            if current_page < total_pages - 1:
                session['current_page'] = current_page + 1
            return redirect(url_for('survey.responder'))

        elif action == "prev_page":
            if current_page > 0:
                session['current_page'] = current_page - 1
            return redirect(url_for('survey.responder'))

        elif action == "submit_response":
            survey_name = survey.get("name", "UnnamedSurvey")
            _insert_response(survey_name, collected_responses)
            flash("설문이 제출되었습니다. 감사합니다.", "info")
            for key in ('responder_survey','current_page','survey_instructions_shown','collected_responses','last_survey_id','selected_published_id'):
                session.pop(key, None)
            return redirect(url_for('survey.responder'))

    # GET 렌더
    return render_template(
        'survey/responder.html',
        title="설문 응답",
        survey=survey,
        page_questions=page_questions,
        current_page=current_page,
        total_pages=total_pages,
        start_idx=start_idx
    )

@survey_bp.route('/responder/start')
def responder_start():
    session['survey_instructions_shown'] = True
    return redirect(url_for('survey.responder'))

@survey_bp.route('/responder/clear', methods=['POST'])
def clear_responder():
    for key in (
        'responder_survey',
        'current_page',
        'survey_instructions_shown',
        'collected_responses',
        'last_survey_id',
        'selected_published_id',  # 선택 설문 고정 키도 함께 초기화
    ):
        session.pop(key, None)
    flash("설문이 초기화되었습니다.", "info")
    return redirect(url_for('survey.responder'))

# ---------------------------
# 응답 관리 (Manager)
# ---------------------------
@survey_bp.route('/manager')
@login_required
def manager():
    if not current_user.is_admin:
        flash("권한이 없습니다.", "warning")
        return redirect(url_for('survey.responder'))
    conn = _db()
    cur = conn.cursor()
    cur.execute("""
        SELECT survey_name, COUNT(*), MAX(submitted_at)
        FROM responses
        GROUP BY survey_name
        ORDER BY MAX(submitted_at) DESC
    """)
    rows = cur.fetchall()
    conn.close()
    return render_template('survey/manager.html', title="응답 관리", rows=rows)

@survey_bp.route('/manager/export/<string:survey_name>')
@login_required
def export_survey(survey_name):
    result = _export_flattened_responses_for_survey(survey_name)
    if not result:
        flash("해당 설문에 대한 응답 데이터가 없습니다.", "warning")
        return redirect(url_for('survey.manager'))
    output, filename = result
    return send_file(output, download_name=filename, as_attachment=True)

@survey_bp.route('/manager/delete/<string:survey_name>')
@login_required
def delete_survey(survey_name):
    conn = _db()
    cur = conn.cursor()
    cur.execute("DELETE FROM responses WHERE survey_name = ?", (survey_name,))
    conn.commit()
    conn.close()
    flash(f"{survey_name} 설문 응답이 삭제되었습니다.", "info")
    return redirect(url_for('survey.manager'))

@survey_bp.route('/manager/details/<string:survey_name>')
@login_required
def view_details(survey_name):
    conn = _db()
    cur = conn.cursor()
    cur.execute("""
       SELECT r.response, r.submitted_at, u.username, u.name, IFNULL(u.gender, '') as gender, u.birth, u.phone
       FROM responses r
       LEFT JOIN users u ON r.user_id = u.id
       WHERE r.survey_name = ?
       ORDER BY r.submitted_at ASC
    """, (survey_name,))
    rows = cur.fetchall()
    conn.close()

    details = ""
    for i, row in enumerate(rows, start=1):
        response_str, submitted_at, username, name, gender, birth, phone = row
        username = username or "알 수 없음"
        name     = name     or "알 수 없음"
        gender   = gender   or "알 수 없음"
        birth    = birth    or "알 수 없음"
        phone    = phone    or "알 수 없음"
        try:
            response_dict = json.loads(response_str)
            details += (
                f"<div class='mb-4'><h5>{i}번째 응답 (제출자: {username} / 이름: {name} / 성별: {gender} / "
                f"생년월일: {birth} / 연락처: {phone}, 제출일: {submitted_at})</h5>"
                f"<pre>{json.dumps(response_dict, ensure_ascii=False, indent=2)}</pre></div>"
            )
        except Exception:
            details += (
                f"<div class='mb-4'><h5>{i}번째 응답 (제출자: {username} / 이름: {name} / 성별: {gender} / "
                f"생년월일: {birth} / 연락처: {phone}, 제출일: {submitted_at})</h5>"
                f"<pre>{response_str}</pre></div>"
            )
    if not details:
        details = "해당 설문에 저장된 응답이 없습니다."
    return render_template('survey/view_details.html', title="응답 세부 정보", survey_name=survey_name, details=details)

@survey_bp.route('/admin/surveys')
@login_required
def admin_surveys():
    if not current_user.is_admin:
        flash("관리자 전용 페이지입니다.", "warning")
        return redirect(url_for('survey.responder'))

    conn = _db()
    cur = conn.cursor()
    cur.execute("""
        SELECT id, title, description, is_active, uploaded_at
        FROM published_surveys
        ORDER BY uploaded_at DESC
    """)
    surveys = cur.fetchall()
    conn.close()
    return render_template('survey/admin_surveys.html', title="설문관리", surveys=surveys)


@survey_bp.route('/admin/surveys/toggle/<int:pub_id>', methods=['POST'])
@login_required
def admin_surveys_toggle(pub_id):
    if not current_user.is_admin:
        abort(403)

    conn = _db()
    cur = conn.cursor()
    cur.execute("""
        UPDATE published_surveys
        SET is_active = CASE WHEN IFNULL(is_active,1)=1 THEN 0 ELSE 1 END
        WHERE id=?
    """, (pub_id,))
    conn.commit()
    conn.close()
    flash("설문 노출 상태가 변경되었습니다.", "info")
    return redirect(url_for('survey.admin_surveys'))


@survey_bp.route('/admin/surveys/delete/<int:pub_id>', methods=['POST'])
@login_required
def admin_surveys_delete(pub_id):
    if not current_user.is_admin:
        abort(403)

    conn = _db()
    cur = conn.cursor()
    cur.execute("DELETE FROM published_surveys WHERE id=?", (pub_id,))
    conn.commit()
    conn.close()
    flash("게시된 설문이 삭제되었습니다.", "info")
    return redirect(url_for('survey.admin_surveys'))

@survey_bp.route('/surveys')
@login_required
def survey_list():
    conn = _db()
    cur = conn.cursor()
    cur.execute("""
        SELECT id, title, description, uploaded_at
        FROM published_surveys
        WHERE IFNULL(is_active,1)=1
        ORDER BY uploaded_at DESC
    """)
    surveys = cur.fetchall()
    conn.close()
    return render_template('survey/survey_list.html', title="설문 목록", surveys=surveys)
@survey_bp.route('/surveys/<int:pub_id>/intro')
@login_required
def survey_intro(pub_id):
    conn = _db()
    cur = conn.cursor()
    cur.execute("""
        SELECT id, survey_json, title, description, is_active
        FROM published_surveys
        WHERE id=?
    """, (pub_id,))
    row = cur.fetchone()
    conn.close()

    if not row or int(row["is_active"] or 1) != 1:
        abort(404)

    survey = json.loads(row["survey_json"])
    # 여기서 안내 템플릿 재사용 가능: responder_instructions.html 사용
    # 단, "시작" 링크만 pub_id 기반 start로 바꾸면 됨.
    return render_template(
        'survey/responder_instructions.html',
        title="설문 안내",
        survey=survey,
        pub_id=pub_id,
        pub_title=row["title"],
        pub_description=row["description"],
    )
@survey_bp.route('/surveys/<int:pub_id>/start')
@login_required
def survey_start(pub_id):
    # 선택 설문을 세션에 고정
    conn = _db()
    cur = conn.cursor()
    cur.execute("SELECT id, survey_json, is_active FROM published_surveys WHERE id=?", (pub_id,))
    row = cur.fetchone()
    conn.close()

    if not row or int(row["is_active"] or 1) != 1:
        abort(404)

    session['selected_published_id'] = pub_id
    session['responder_survey'] = json.loads(row["survey_json"])
    session['current_page'] = 0
    session['survey_instructions_shown'] = True
    session.pop('collected_responses', None)
    session.pop('last_survey_id', None)  # 이제 최신 자동 로직 안 쓸 거라 사실 필요 없음
    return redirect(url_for('survey.responder'))