from flask import Flask, render_template, request, redirect, url_for, session, flash, send_file, abort, jsonify
import sqlite3, json, os, io, math, pandas as pd, re
from datetime import datetime
from flask_login import LoginManager, login_user, login_required, logout_user, current_user, UserMixin
from flask_session import Session  # Flask-Session 임포트
from functools import wraps
from werkzeug.utils import secure_filename
from recruit_schedule import recruit_bp
from image_compress import image_compress_bp
# from duty_management import duty_bp
from idea_box import idea_bp
from dashboard_main import create_dashboard_html
from tasks import update_weekly
from flask_caching import Cache

app = Flask(__name__)
app.secret_key = 'your_secret_key'

# 파일시스템 캐시로 변경
app.config.update({
    'CACHE_TYPE':            'filesystem',
    'CACHE_DIR':             'flask_cache',
    'CACHE_DEFAULT_TIMEOUT': 3600,
})
cache = Cache(app)

# 서버 사이드 세션 구성
app.config['SESSION_TYPE'] = 'filesystem'
app.config['SESSION_FILE_DIR'] = './flask_session_dir'
app.config['SESSION_PERMANENT'] = False
Session(app)

#####################################
# Flask-Login 초기화
#####################################
login_manager = LoginManager(app)
login_manager.login_view = 'login'

# 블루프린트 등록
app.register_blueprint(recruit_bp)
app.register_blueprint(image_compress_bp)
# app.register_blueprint(duty_bp, url_prefix='/duty_management')
app.register_blueprint(idea_bp, url_prefix='') 

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH  = os.path.join(BASE_DIR, 'data/dashboard.db')

def get_db_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

#####################################
# 버퍼 검색용 Haversine 함수
#####################################
def haversine_distance(lat1, lon1, lat2, lon2):
    """
    두 위경도 사이의 거리를 미터 단위로 계산
    """
    R = 6371000  # 지구 반지름(m)
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)

    a = math.sin(dphi/2)**2 + math.cos(phi1)*math.cos(phi2)*math.sin(dlambda/2)**2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return R * c

#####################################
# 버퍼 검색 엔드포인트
#####################################
@app.route("/buffer_search", methods=["POST"])
@login_required
def buffer_search():
    data = request.get_json()
    if not data:
        return jsonify({"error": "No data provided"}), 400

    center_lat = data.get("lat")
    center_lng = data.get("lng")
    radius_m   = data.get("radius")

    # 디버깅 출력: JS에서 넘어온 중심 좌표/반경
    print(f"[DEBUG] buffer_search 호출됨 → center: ({center_lat:.6f}, {center_lng:.6f}), radius: {radius_m:.1f} m")

    if center_lat is None or center_lng is None or radius_m is None:
        return jsonify({"error": "Missing parameters"}), 400

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    # 고등학교 데이터 조회
    cur.execute("SELECT 학교명, 위도, 경도 FROM HighSchool")
    high_rows = cur.fetchall()
    print(f"[DEBUG] HighSchool 레코드 총 {len(high_rows)}개 조회됨")

    # 대학교 데이터 조회
    cur.execute("SELECT 학교명, 위도, 경도 FROM University")
    uni_rows = cur.fetchall()
    print(f"[DEBUG] University 레코드 총 {len(uni_rows)}개 조회됨")

    conn.close()

    inside_high = []
    for name, lat, lng in high_rows:
        if lat is None or lng is None:
            continue
        try:
            lat_f = float(lat)
            lng_f = float(lng)
        except (ValueError, TypeError):
            # 변환 불가능한 문자열이면 건너뜀
            continue

        dist = haversine_distance(center_lat, center_lng, lat_f, lng_f)
        if dist <= radius_m:
            inside_high.append(name)

    inside_uni = []
    for name, lat, lng in uni_rows:
        if lat is None or lng is None:
            continue
        try:
            lat_f = float(lat)
            lng_f = float(lng)
        except (ValueError, TypeError):
            continue

        dist = haversine_distance(center_lat, center_lng, lat_f, lng_f)
        if dist <= radius_m:
            inside_uni.append(name)

    print(f"[DEBUG] 반경 {radius_m:.1f}m 이내 고등학교 {len(inside_high)}개, 대학교 {len(inside_uni)}개 발견됨")

    return jsonify({
        "high_schools": inside_high,
        "universities": inside_uni
    })
#####################################
# 데이터 엔트리 폼 처리
#####################################
@app.route('/data-entry', methods=['POST'])
@login_required
def data_entry():
    region_name    = request.form['region_name']
    date           = request.form['date']
    actual         = request.form.get('실시사항', '')
    planned        = request.form.get('예정사항', '')
    promo_sch_list = request.form.getlist('홍보한학교')
    promo_sch      = ",".join(promo_sch_list)
    promo_uni_list = request.form.getlist('홍보한학교_uni')
    promo_uni      = ",".join(promo_uni_list)

    civil_count   = int(request.form.get('civil_count', 0) or 0)
    civil_date    = request.form['civil_date']
    officer_count = int(request.form.get('officer_count', 0) or 0)
    officer_date  = request.form['officer_date']

    user_id = current_user.id

    conn = get_db_conn()
    cur  = conn.cursor()

    # user_input 테이블 INSERT
    cur.execute("""
        INSERT INTO user_input
          (날짜, 실시사항, 예정사항, 홍보한학교, region_name, user_id,
           civil_count, civil_date, officer_count, officer_date)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        date, actual, planned, promo_sch, region_name, user_id,
        civil_count, civil_date, officer_count, officer_date
    ))

    # 홍보한학교(대학교) 컬럼 업데이트
    if promo_uni_list:
        cur.execute("""
            UPDATE user_input
               SET "홍보한학교(대학교)" = ?
             WHERE rowid = last_insert_rowid()
        """, (promo_uni,))

    # Region_civil_date 반영
    cur.execute("""
      INSERT INTO Region_civil_date (region, date, count)
      VALUES (?, ?, ?)
      ON CONFLICT(region, date) DO UPDATE
        SET count = count + excluded.count
    """, (region_name, civil_date, civil_count))

    # Region_academy_date 반영
    cur.execute("""
      INSERT INTO Region_academy_date (region, date, count)
      VALUES (?, ?, ?)
      ON CONFLICT(region, date) DO UPDATE
        SET count = count + excluded.count
    """, (region_name, officer_date, officer_count))

    # Region_total 업데이트
    cur.execute("""
        UPDATE Region_total
           SET 실시사항 = ?,
               예정사항 = ?
         WHERE 권역명 = ?
    """, (actual, planned, region_name))

    # University 테이블 '홍보한 학교' 업데이트
    if promo_uni_list:
        for uni in promo_uni_list:
            cur.execute("""
                UPDATE University
                   SET "홍보한 학교" = 1
                 WHERE 학교명 = ?
            """, (uni,))

    conn.commit()
    conn.close()

    flash("입력하신 내용이 저장되고 Region_total 및 University 정보가 업데이트 되었습니다.", "success")
    return redirect(url_for('dashboard'))

#####################################
# 데이터베이스 초기화 및 테이블 생성/업데이트
#####################################
def init_db():
    conn = sqlite3.connect("survey.db")
    cur = conn.cursor()

    # users 테이블 생성
    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            gender TEXT,
            birth TEXT,
            phone TEXT,
            username TEXT UNIQUE,
            password TEXT,
            is_admin INTEGER DEFAULT 0
        )
    """)
    cur.execute("PRAGMA table_info(users)")
    columns = cur.fetchall()
    existing_columns = [col[1] for col in columns]

    if "gender" not in existing_columns:
        cur.execute("ALTER TABLE users ADD COLUMN gender TEXT DEFAULT ''")
    if "is_admin" not in existing_columns:
        cur.execute("ALTER TABLE users ADD COLUMN is_admin INTEGER DEFAULT 0")
    if "region_affiliation" not in existing_columns:
        cur.execute("ALTER TABLE users ADD COLUMN region_affiliation TEXT DEFAULT ''")
    if "email_local" not in existing_columns:
        cur.execute("ALTER TABLE users ADD COLUMN email_local TEXT DEFAULT ''")
    if "email_domain" not in existing_columns:
        cur.execute("ALTER TABLE users ADD COLUMN email_domain TEXT DEFAULT ''")
    if "email_domain_custom" not in existing_columns:
        cur.execute("ALTER TABLE users ADD COLUMN email_domain_custom TEXT DEFAULT ''")
    if "marketing_consent" not in existing_columns:
        cur.execute("ALTER TABLE users ADD COLUMN marketing_consent INTEGER DEFAULT 0")

    # responses 테이블 생성
    cur.execute("""
        CREATE TABLE IF NOT EXISTS responses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            survey_name TEXT,
            response TEXT,
            user_id INTEGER,
            submitted_at TIMESTAMP DEFAULT (datetime('now','localtime'))
        )
    """)

    # published_surveys 테이블 생성
    cur.execute("""
        CREATE TABLE IF NOT EXISTS published_surveys (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            survey_json TEXT,
            uploaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    conn.commit()

    # 관리자 계정 생성
    cur.execute("SELECT 1 FROM users WHERE username = ?", ("qnstjrrydbr",))
    admin_exists = cur.fetchone()
    if not admin_exists:
        cur.execute(
            "INSERT INTO users (name, gender, birth, phone, username, password, is_admin) VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("관리자", "남자", "1970-01-01", "01000000000", "qnstjrrydbr", "qnstjr01!!", 1)
        )
        conn.commit()

    conn.close()

# 애플리케이션 시작 시 호출
init_db()

#####################################
# 사용자 모델 (Flask-Login)
#####################################
class User(UserMixin):
    def __init__(self, id, name, gender, birth, phone, username, password, is_admin, region_affiliation):
        self.id = id
        self.name = name
        self.gender = gender
        self.birth = birth
        self.phone = phone
        self.username = username
        self.password = password
        self.is_admin = bool(is_admin)
        self.region_affiliation = region_affiliation

@login_manager.user_loader
def load_user(user_id):
    conn = sqlite3.connect("survey.db")
    cur = conn.cursor()
    cur.execute("""
        SELECT
            id,
            name,
            IFNULL(gender, '') AS gender,
            birth,
            phone,
            username,
            password,
            IFNULL(is_admin, 0) AS is_admin,
            IFNULL(region_affiliation, '') AS region_affiliation
        FROM users
        WHERE id = ?
    """, (user_id,))
    row = cur.fetchone()
    conn.close()
    if row:
        return User(*row)
    return None

#####################################
# 회원가입 (소속 권역·이메일 필드 저장 포함)
#####################################
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name                   = request.form.get('name', '').strip()
        region_affiliation     = request.form.get('region_affiliation', '').strip()
        gender                 = request.form.get('gender', '').strip()
        birth                  = request.form.get('birth', '').strip()
        phone                  = request.form.get('phone', '').strip()
        email_local            = request.form.get('email_local', '').strip()
        email_domain           = request.form.get('email_domain', '').strip()
        email_domain_custom    = request.form.get('email_domain_custom', '').strip()
        username               = request.form.get('username', '').strip()
        password               = request.form.get('password', '').strip()
        confirm                = request.form.get('confirm', '').strip()
        marketing_consent      = 1 if request.form.get('agree_marketing') else 0

        form_data = {
            'name': name,
            'region_affiliation': region_affiliation,
            'gender': gender,
            'birth': birth,
            'phone': phone,
            'email_local': email_local,
            'email_domain': email_domain,
            'email_domain_custom': email_domain_custom,
            'username': username,
            'agree_marketing': marketing_consent
        }

        if not (name and gender and birth and phone and email_local and email_domain and username and password and confirm):
            flash("모든 필드를 입력해주세요.", "warning")
            return render_template('register.html', title="회원가입", form_data=form_data)

        if email_domain == 'direct' and not email_domain_custom:
            flash("직접입력 도메인을 입력해주세요.", "warning")
            return render_template('register.html', title="회원가입", form_data=form_data)

        if password != confirm:
            flash("비밀번호가 일치하지 않습니다.", "warning")
            return render_template('register.html', title="회원가입", form_data=form_data)

        conn = sqlite3.connect("survey.db")
        cur  = conn.cursor()
        cur.execute("SELECT 1 FROM users WHERE username = ?", (username,))
        if cur.fetchone():
            flash("이미 사용 중인 아이디입니다.", "warning")
            conn.close()
            return render_template('register.html', title="회원가입", form_data=form_data)

        cur.execute("""
            INSERT INTO users (
                name, gender, birth, phone,
                region_affiliation,
                email_local, email_domain, email_domain_custom,
                username, password, marketing_consent, is_admin
            ) VALUES (?, ?, ?, ?,
                      ?, ?, ?, ?,
                      ?, ?, ?, 0)
        """, (
            name, gender, birth, phone,
            region_affiliation,
            email_local, email_domain, email_domain_custom,
            username, password,
            marketing_consent
        ))
        conn.commit()
        conn.close()

        flash("회원가입 성공! 로그인 해주세요.", "info")
        return redirect(url_for('login'))

    return render_template('register.html', title="회원가입")

#####################################
# 로그인 및 로그아웃
#####################################
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '').strip()
        conn = sqlite3.connect("survey.db")
        cur = conn.cursor()
        cur.execute("""
            SELECT
                id,
                name,
                IFNULL(gender, '')           AS gender,
                birth,
                phone,
                username,
                password,
                IFNULL(is_admin, 0)          AS is_admin,
                IFNULL(region_affiliation, '') AS region_affiliation
            FROM users
            WHERE username = ? AND password = ?
        """, (username, password))
        row = cur.fetchone()
        conn.close()
        if row:
            user = User(*row)
            login_user(user)
            flash("로그인 성공!", "info")
            next_page = request.args.get('next')
            return redirect(next_page or url_for('index'))
        else:
            flash("아이디 또는 비밀번호가 잘못되었습니다.", "warning")
            return redirect(url_for('login'))
    return render_template('login.html', title="로그인")

@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash("로그아웃 되었습니다.", "info")
    return redirect(url_for('login'))

#####################################
# 홈 화면
#####################################
@app.route('/')
@login_required
def index():
    return render_template('index.html', title="홈")

#####################################
# 설문 작성 프로그램 (Survey Designer)
#####################################
@app.route('/designer', methods=['GET', 'POST'])
@login_required
def designer():
    if not current_user.is_admin:
        flash("권한이 없습니다. 일반 사용자는 설문 응답 기능만 이용 가능합니다.", "warning")
        return redirect(url_for('responder'))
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
            options = []
            if q_type == '객관식':
                options_raw = request.form.get('options', '')
                options = [opt.strip() for opt in options_raw.split(',') if opt.strip()]
                if not options:
                    flash("객관식 문항은 최소 하나 이상의 옵션이 필요합니다.", "warning")
                    return redirect(url_for('designer'))
                allow_multiple_str = request.form.get('allow_multiple', 'true')
                allow_multiple = True if allow_multiple_str.lower() == 'true' else False
            if not question_text:
                flash("문항 내용을 입력하세요.", "warning")
                return redirect(url_for('designer'))
            new_question = {
                'question': question_text,
                'type': q_type,
                'options': options
            }
            if q_type == '객관식':
                new_question['allow_multiple'] = allow_multiple
            survey['questions'].append(new_question)
            session['survey'] = survey
            flash("문항이 추가되었습니다.", "info")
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
                        survey['questions'][idx-1], survey['questions'][idx] = survey['questions'][idx], survey['questions'][idx-1]
                        session['survey'] = survey
                        flash("문항이 위로 이동되었습니다.", "info")
                    elif direction == 'down' and idx < len(survey['questions'])-1:
                        survey['questions'][idx+1], survey['questions'][idx] = survey['questions'][idx], survey['questions'][idx+1]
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
                return redirect(url_for('designer'))
            json_data = json.dumps(survey, ensure_ascii=False, indent=2)
            safe_name = re.sub(r'[^\w\-_.]', '_', survey_name)
            return app.response_class(
                json_data,
                mimetype='application/json',
                headers={'Content-Disposition': f'attachment;filename={safe_name}.json'}
            )
        elif action == 'publish_survey':
            survey_name = survey.get('name', '').strip()
            if not survey_name:
                flash("먼저 설문 이름을 설정하세요.", "warning")
                return redirect(url_for('designer'))
            json_data = json.dumps(survey, ensure_ascii=False, indent=2)
            conn = sqlite3.connect("survey.db")
            cur = conn.cursor()
            cur.execute("INSERT INTO published_surveys (survey_json) VALUES (?)", (json_data,))
            conn.commit()
            conn.close()
            flash("설문이 게시되었습니다. 일반 사용자들은 자동으로 게시된 설문을 보게 됩니다.", "info")
            return redirect(url_for('designer'))
        elif action == 'load_survey':
            if 'survey_file' in request.files:
                f = request.files['survey_file']
                if f and f.filename.endswith('.json'):
                    try:
                        loaded_survey = json.load(f)
                        session['survey'] = loaded_survey
                        flash("설문 파일이 성공적으로 로드되었습니다.", "info")
                    except Exception as e:
                        flash("설문 파일 로드 중 오류가 발생했습니다.", "warning")
                else:
                    flash("유효한 JSON 파일을 업로드하세요.", "warning")
        elif action == 'set_instruction':
            if 'instruction_image' in request.files:
                f = request.files['instruction_image']
                if f and f.filename != "":
                    filename = secure_filename(f.filename)
                    instructions_path = os.path.join('static', 'instructions')
                    os.makedirs(instructions_path, exist_ok=True)
                    save_path = os.path.join(instructions_path, filename)
                    f.save(save_path)
                    survey['instruction_image'] = url_for('static', filename='instructions/' + filename)
                    session['survey'] = survey
                    flash("설문 안내 이미지가 설정되었습니다.", "info")
                else:
                    flash("이미지 파일을 선택해주세요.", "warning")
            else:
                flash("이미지 파일이 업로드되지 않았습니다.", "warning")
        return redirect(url_for('designer'))
    return render_template('designer.html', title="설문 작성", survey=survey)

#####################################
# 설문 응답 (Survey Responder)
#####################################
@app.route('/responder', methods=['GET', 'POST'])
@login_required
def responder():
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
                flash("설문이 로드되었습니다.", "info")
                return redirect(url_for('responder'))
            except Exception:
                flash("유효한 설문 파일이 아닙니다.", "warning")

    conn = sqlite3.connect("survey.db")
    cur  = conn.cursor()
    cur.execute("""
        SELECT id, survey_json
          FROM published_surveys
         ORDER BY uploaded_at DESC
         LIMIT 1
    """)
    row = cur.fetchone()
    conn.close()

    if row:
        latest_id, latest_json = row
        if session.get('last_survey_id') != latest_id:
            session['last_survey_id']   = latest_id
            session['responder_survey'] = json.loads(latest_json)
            session['current_page']     = 0
            session.pop('survey_instructions_shown', None)
            session.pop('collected_responses', None)

    survey = session.get('responder_survey')
    if not survey:
        flash("현재 활성화된 설문이 없습니다.", "warning")
        return render_template(
            'responder.html',
            title="설문 응답",
            survey=None,
            page_questions=[],
            current_page=0,
            total_pages=0,
            start_idx=0
        )

    if not session.get('survey_instructions_shown'):
        return render_template('responder_instructions.html', title="설문 안내", survey=survey)

    current_page       = session.get('current_page', 0)
    questions          = survey.get("questions", [])
    questions_per_page = 10
    total_pages        = math.ceil(len(questions) / questions_per_page) if questions else 1
    start_idx          = current_page * questions_per_page
    end_idx            = start_idx + questions_per_page
    page_questions     = questions[start_idx:end_idx]

    if request.method == 'POST':
        action              = request.form.get('action')
        collected_responses = session.get('collected_responses', {})

        for q in page_questions:
            idx = start_idx + page_questions.index(q)
            key = f"q_{idx}"
            if q.get("type") == "주관식":
                answer = request.form.get(key, "").strip()
            else:
                if q.get("allow_multiple") is not None and not q.get("allow_multiple"):
                    sel   = request.form.get(key, "")
                    other = request.form.get(f"{key}_other", "").strip()
                    answer = [f"기타: {other}"] if sel == "기타" and other else ([sel] if sel else [])
                else:
                    opts  = request.form.getlist(key)
                    other = request.form.get(f"{key}_other", "").strip()
                    if "기타" in opts and other:
                        opts = [o if o != "기타" else f"기타: {other}" for o in opts]
                    answer = opts

            collected_responses[q.get("question")] = answer

        session['collected_responses'] = collected_responses

        if action == "next_page":
            if current_page < total_pages - 1:
                session['current_page'] = current_page + 1
            return redirect(url_for('responder'))
        elif action == "prev_page":
            if current_page > 0:
                session['current_page'] = current_page - 1
            return redirect(url_for('responder'))
        elif action == "submit_response":
            survey_name = survey.get("name", "UnnamedSurvey")
            insert_response(survey_name, collected_responses)
            flash("설문이 제출되었습니다. 감사합니다.", "info")
            for key in ('responder_survey','current_page','survey_instructions_shown','collected_responses','last_survey_id'):
                session.pop(key, None)
            return redirect(url_for('responder'))

    return render_template(
        'responder.html',
        title="설문 응답",
        survey=survey,
        page_questions=page_questions,
        current_page=current_page,
        total_pages=total_pages,
        start_idx=start_idx
    )

@app.route('/responder/start')
@login_required
def responder_start():
    session['survey_instructions_shown'] = True
    return redirect(url_for('responder'))

@app.route('/responder/clear', methods=['POST'])
@login_required
def clear_responder():
    for key in (
        'responder_survey',
        'current_page',
        'survey_instructions_shown',
        'collected_responses',
        'last_survey_id',
    ):
        session.pop(key, None)

    flash("설문이 초기화되었습니다.", "info")
    return redirect(url_for('responder'))

#####################################
# 응답 관리 (Response Manager)
#####################################
@app.route('/manager')
@login_required
def manager():
    if not current_user.is_admin:
        flash("권한이 없습니다.", "warning")
        return redirect(url_for('responder'))
    conn = sqlite3.connect("survey.db")
    cur = conn.cursor()
    cur.execute("""
        SELECT survey_name, COUNT(*), MAX(submitted_at)
        FROM responses
        GROUP BY survey_name
        ORDER BY MAX(submitted_at) DESC
    """)
    rows = cur.fetchall()
    conn.close()
    return render_template('manager.html', title="응답 관리", rows=rows)

@app.route('/manager/export/<string:survey_name>')
@login_required
def export_survey(survey_name):
    result = export_flattened_responses_for_survey(survey_name)
    if not result:
        flash("해당 설문에 대한 응답 데이터가 없습니다.", "warning")
        return redirect(url_for('manager'))
    output, filename = result
    return send_file(output, download_name=filename, as_attachment=True)

@app.route('/manager/delete/<string:survey_name>')
@login_required
def delete_survey(survey_name):
    conn = sqlite3.connect("survey.db")
    cur = conn.cursor()
    cur.execute("DELETE FROM responses WHERE survey_name = ?", (survey_name,))
    conn.commit()
    conn.close()
    flash(f"{survey_name} 설문 응답이 삭제되었습니다.", "info")
    return redirect(url_for('manager'))

def export_flattened_responses_for_survey(survey_name):
    conn = sqlite3.connect("survey.db")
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
        if not username:
            username = "알 수 없음"
        if not name:
            name = "알 수 없음"
        if not gender:
            gender = "알 수 없음"
        if not birth:
            birth = "알 수 없음"
        if not phone:
            phone = "알 수 없음"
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

@app.route('/manager/details/<string:survey_name>')
@login_required
def view_details(survey_name):
    conn = sqlite3.connect("survey.db")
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
        if not username:
            username = "알 수 없음"
        if not name:
            name = "알 수 없음"
        if not gender:
            gender = "알 수 없음"
        if not birth:
            birth = "알 수 없음"
        if not phone:
            phone = "알 수 없음"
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
    return render_template('view_details.html', title="응답 세부 정보", survey_name=survey_name, details=details)

#####################################
# 관리자 전용: 가입자 권한 관리 페이지
#####################################
@app.route('/admin/users')
@login_required
def admin_users():
    if not current_user.is_admin:
        flash("관리자 전용 페이지입니다.", "warning")
        return redirect(url_for('index'))
    conn = sqlite3.connect("survey.db")
    cur = conn.cursor()
    cur.execute("SELECT id, name, IFNULL(gender, '') as gender, birth, phone, username, IFNULL(is_admin, 0) as is_admin FROM users")
    users_data = cur.fetchall()
    conn.close()
    return render_template('admin_users.html', title="가입자 권한 관리", users=users_data)

@app.route('/admin/update_user', methods=['POST'])
@login_required
def update_user():
    if not current_user.is_admin:
        flash("관리자 전용 페이지입니다.", "warning")
        return redirect(url_for('index'))
    user_id = request.form.get('user_id')
    new_role = request.form.get('role')
    if user_id and new_role in ['user', 'admin']:
        is_admin_val = 1 if new_role == 'admin' else 0
        conn = sqlite3.connect("survey.db")
        cur = conn.cursor()
        cur.execute("UPDATE users SET is_admin = ? WHERE id = ?", (is_admin_val, user_id))
        conn.commit()
        conn.close()
        flash("사용자 권한이 업데이트되었습니다.", "info")
    return redirect(url_for('admin_users'))

#####################################
# 인력획득 대시보드
#####################################
@app.route('/dashboard')
@cache.cached(timeout=3600, key_prefix='dashboard')
@login_required
def dashboard():
    return create_dashboard_html()

@app.route('/dashboard/refresh')
@login_required
def refresh_dashboard():
    cache.delete('dashboard')
    flash("지도를 실시간으로 갱신합니다.", "info")
    return redirect(url_for('dashboard'))

#####################################
# 미구현 기능 플레이스홀더
#####################################
@app.route('/privacy')
def privacy():
    return render_template('privacy.html')

@app.route('/qr_generator')
@login_required
def qr_generator():
    return render_template('qr_generator.html', title="QR코드 생성기")

#####################################
# 헬퍼 함수: 응답 데이터 저장
#####################################
def insert_response(survey_name, response_dict):
    conn = sqlite3.connect("survey.db")
    cur = conn.cursor()
    response_json = json.dumps(response_dict, ensure_ascii=False)
    cur.execute("INSERT INTO responses (survey_name, response, user_id) VALUES (?, ?, ?)",
                (survey_name, response_json, current_user.id))
    conn.commit()
    conn.close()

#####################################
# 메인 실행
#####################################
if __name__ == '__main__':
    app.run(debug=True)
