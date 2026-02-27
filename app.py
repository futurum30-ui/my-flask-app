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
from shapely.geometry import Polygon, Point
from audio import AUDIO_REACTOR_HTML
from flask import render_template_string
from survey import survey_bp, ensure_survey_tables
from crawler import crawler_bp
from analyzer import analyzer_bp
from webcloud.webcloud import cloud_bp
import tempfile
from tracker_dashboard import tracker_bp



app = Flask(__name__)
app.secret_key = 'your_secret_key'
app.config["TMP_DIR"] = os.path.join(tempfile.gettempdir(), "surbey_app_tmp")

# app.py (전역 설정 예)
app.config["KOREAN_FONT_PATH"] = r"C:/Windows/Fonts/malgun.ttf"  # OS에 맞게 경로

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

# --- WebCloud 기본 저장 위치(로컬) ---
app.config.setdefault("CLOUD_STORAGE_ROOT", os.path.join(app.instance_path, "cloud_storage"))
os.makedirs(app.config["CLOUD_STORAGE_ROOT"], exist_ok=True)

# --- 백엔드 전환(local or s3) ---
app.config.setdefault("CLOUD_BACKEND", "local")  # "local" 또는 "s3"

# --- S3 설정 (CLOUD_BACKEND='s3'일 때 사용) ---
app.config.setdefault("CLOUD_S3_BUCKET", "your-s3-bucket-name")
app.config.setdefault("CLOUD_S3_PREFIX", "cloud/")  # 버킷 내 경로 prefix (선택)
# AWS 자격증명은 환경변수/IAM Role 사용 권장

# 업로드 제한
app.config.setdefault("CLOUD_ALLOWED_EXTS", None)  # 예: {"pdf","png","jpg","xlsx","csv","zip"}
app.config.setdefault("CLOUD_MAX_CONTENT_LENGTH", 1024 * 1024 * 200)  # 200MB
app.config["MAX_CONTENT_LENGTH"] = app.config["CLOUD_MAX_CONTENT_LENGTH"]

app.config["TRACKER_DB_PATH"] = os.path.join(app.instance_path, "tracker.db")
os.makedirs(app.instance_path, exist_ok=True)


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
app.register_blueprint(survey_bp)
app.register_blueprint(crawler_bp)
app.register_blueprint(analyzer_bp)
app.register_blueprint(cloud_bp, url_prefix="/cloud")
app.register_blueprint(tracker_bp, url_prefix="/tracker")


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

    print(f"[DEBUG] buffer_search 호출됨 → center: ({center_lat:.6f}, {center_lng:.6f}), radius: {radius_m:.1f} m")

    if center_lat is None or center_lng is None or radius_m is None:
        return jsonify({"error": "Missing parameters"}), 400

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    cur.execute("SELECT 학교명, 위도, 경도 FROM HighSchool")
    high_rows = cur.fetchall()
    print(f"[DEBUG] HighSchool 레코드 총 {len(high_rows)}개 조회됨")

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

@app.route("/buffer_search_polygon", methods=["POST"])
@login_required
def buffer_search_polygon():
    data = request.get_json()
    coords = data.get("coords")  # [[lat, lng], ...]
    poly = Polygon([(lng, lat) for lat, lng in coords])

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT 학교명, 위도, 경도 FROM HighSchool")
    high_rows = cur.fetchall()
    cur.execute("SELECT 학교명, 위도, 경도 FROM University")
    uni_rows  = cur.fetchall()
    conn.close()

    inside_high = [
        name for name, lat, lng in high_rows
        if lat is not None and lng is not None
        and poly.contains(Point(lng, lat))
    ]
    inside_uni = [
        name for name, lat, lng in uni_rows
        if lat is not None and lng is not None
        and poly.contains(Point(lng, lat))
    ]

    return jsonify({
        "high_schools": inside_high,
        "universities": inside_uni,
        "high_count": len(inside_high),
        "uni_count":  len(inside_uni)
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

    cur.execute("""
        INSERT INTO user_input
          (날짜, 실시사항, 예정사항, 홍보한학교, region_name, user_id,
           civil_count, civil_date, officer_count, officer_date)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        date, actual, planned, promo_sch, region_name, user_id,
        civil_count, civil_date, officer_count, officer_date
    ))

    if promo_uni_list:
        cur.execute("""
            UPDATE user_input
               SET "홍보한학교(대학교)" = ?
             WHERE rowid = last_insert_rowid()
        """, (promo_uni,))

    cur.execute("""
      INSERT INTO Region_civil_date (region, date, count)
      VALUES (?, ?, ?)
      ON CONFLICT(region, date) DO UPDATE
        SET count = count + excluded.count
    """, (region_name, civil_date, civil_count))

    cur.execute("""
      INSERT INTO Region_academy_date (region, date, count)
      VALUES (?, ?, ?)
      ON CONFLICT(region, date) DO UPDATE
        SET count = count + excluded.count
    """, (region_name, officer_date, officer_count))

    cur.execute("""
        UPDATE Region_total
           SET 실시사항 = ?,
               예정사항 = ?
         WHERE 권역명 = ?
    """, (actual, planned, region_name))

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
# 데이터베이스 초기화 (users 테이블만 담당)
# ※ 설문 관련 테이블(responses, published_surveys)은
#   survey/routes.py의 ensure_survey_tables()가 담당합니다.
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
ensure_survey_tables()  # 설문 관련 테이블은 survey 블루프린트에서 관리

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

@app.route("/audio-reactor")
def audio_reactor():
    return render_template_string(AUDIO_REACTOR_HTML)

#####################################
# 메인 실행
#####################################
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000, debug=False)
