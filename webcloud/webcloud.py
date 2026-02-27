# webcloud/webcloud.py
import os, io, shutil, mimetypes, tempfile, zipfile
from datetime import datetime
from typing import List, Dict, Optional

from flask import (
    Blueprint, current_app, render_template, request, redirect,
    url_for, flash, send_file, abort, jsonify
)
from flask_login import login_required, current_user
from werkzeug.utils import secure_filename
from werkzeug.exceptions import BadRequest
import sqlite3
from flask import g, session

# (선택) S3 사용을 위한 boto3
try:
    import boto3
    from botocore.exceptions import ClientError
except Exception:
    boto3 = None

cloud_bp = Blueprint("cloud", __name__, static_folder="static")

@cloud_bp.before_request
def _cloud_gate():
    # 미로그인 → 로그인으로 보냄
    if not current_user.is_authenticated:
        return redirect(url_for("login", next=request.path))
    # 관리자 또는 잠금해제 사용자만 통과, 아니면 감쪽같이 404
    if not (session.get("cloud_unlocked") or getattr(current_user, "is_admin", False)):
        abort(404)

# -------------------------
# DB(태그/인덱스) 보조
# -------------------------
DB_PATH = "survey.db"  # 기존 DB 재사용

def ensure_cloud_tables():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS cloud_tags (
            user_id INTEGER NOT NULL,
            path_rel TEXT NOT NULL, -- 파일 혹은 폴더의 '상대경로'(사용자 루트 기준)
            tags TEXT DEFAULT '',
            PRIMARY KEY (user_id, path_rel)
        )
    """)
    conn.commit()
    conn.close()

ensure_cloud_tables()

def get_tags(user_id: int, path_rel: str) -> str:
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT tags FROM cloud_tags WHERE user_id=? AND path_rel=?", (user_id, path_rel))
    row = cur.fetchone()
    conn.close()
    return row[0] if row else ""

def set_tags(user_id: int, path_rel: str, tags: str):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO cloud_tags (user_id, path_rel, tags)
        VALUES (?, ?, ?)
        ON CONFLICT(user_id, path_rel) DO UPDATE SET tags=excluded.tags
    """, (user_id, path_rel, tags.strip()))
    conn.commit()
    conn.close()

def search_by_tag_or_name(user_id: int, q: str) -> List[Dict]:
    """tags LIKE 또는 파일명/폴더명 포함 검색(로컬에서는 디렉터리 스캔)"""
    results = []

    backend = current_app.config.get("CLOUD_BACKEND", "local")
    if backend == "s3":
        # S3에서는 버킷 내 prefix를 나열하면서 파일명 포함 여부 검사 + 태그 테이블 검색 합산
        results.extend(_s3_search_name(user_id, q))
    else:
        # 로컬 파일명 검색
        base = _user_root_dir(user_id)
        q_lower = q.lower()
        for root, dirs, files in os.walk(base):
            rel_root = os.path.relpath(root, base).replace("\\", "/")
            # 폴더명 매치
            if rel_root != "." and q_lower in os.path.basename(rel_root).lower():
                results.append({"path_rel": rel_root if rel_root != "." else ""})
            # 파일명 매치
            for f in files:
                if q_lower in f.lower():
                    pr = (rel_root + "/" + f).lstrip("./").lstrip("/")
                    results.append({"path_rel": pr})

    # 태그 테이블 검색
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("""
        SELECT path_rel FROM cloud_tags
        WHERE user_id=? AND tags LIKE ?
    """, (user_id, f"%{q}%"))
    for (path_rel,) in cur.fetchall():
        results.append({"path_rel": path_rel})
    conn.close()

    # 중복 제거
    uniq = {}
    for r in results:
        uniq[r["path_rel"]] = r
    return list(uniq.values())

# -------------------------
# 스토리지 추상화
# -------------------------
def _user_root_dir(user_id: Optional[int] = None) -> str:
    uid = str(user_id if user_id is not None else current_user.id)
    root = current_app.config["CLOUD_STORAGE_ROOT"]
    p = os.path.join(root, uid)
    os.makedirs(p, exist_ok=True)
    return p

def _safe_join(base: str, *paths: str) -> str:
    final = os.path.abspath(os.path.join(base, *paths))
    base_abs = os.path.abspath(base)
    if not (final == base_abs or final.startswith(base_abs + os.sep)):
        raise BadRequest("잘못된 경로 요청입니다.")
    return final

def _allowed_file(filename: str) -> bool:
    allowed = current_app.config.get("CLOUD_ALLOWED_EXTS")
    if not allowed:
        return True
    ext = filename.rsplit(".",1)[-1].lower() if "." in filename else ""
    return ext in allowed

def _format_size(n: Optional[int]) -> str:
    if n is None: return "-"
    units = ["B","KB","MB","GB","TB"]
    i = 0; f = float(n)
    while f >= 1024 and i < len(units)-1:
        f /= 1024.0; i += 1
    return f"{f:.1f} {units[i]}"

def _list_dir_local(path: str) -> List[Dict]:
    items = []
    with os.scandir(path) as it:
        for e in it:
            st = e.stat()
            items.append({
                "name": e.name,
                "is_dir": e.is_dir(),
                "size": None if e.is_dir() else st.st_size,
                "size_h": "-" if e.is_dir() else _format_size(st.st_size),
                "mtime": datetime.fromtimestamp(st.st_mtime),
            })
    items.sort(key=lambda x: (not x["is_dir"], x["name"].lower()))
    return items

def _s3_client():
    if boto3 is None:
        raise RuntimeError("boto3가 설치되지 않았습니다. `pip install boto3`")
    return boto3.client("s3")

def _s3_prefix_for_user(user_id: int, path_rel: str = "") -> str:
    prefix = current_app.config.get("CLOUD_S3_PREFIX", "")
    uid = str(user_id)
    # S3에선 '폴더'가 키 prefix로 표현됨
    key_prefix = f"{prefix}{uid}/"
    if path_rel:
        key_prefix += path_rel.strip("/").rstrip("/") + "/"
    return key_prefix

def _list_dir_s3(user_id: int, path_rel: str) -> List[Dict]:
    """S3에서 현재 경로의 '직접 자식'만 폴더/파일로 묶어 보여주기"""
    s3 = _s3_client()
    bucket = current_app.config["CLOUD_S3_BUCKET"]
    prefix = _s3_prefix_for_user(user_id, path_rel)
    resp = s3.list_objects_v2(Bucket=bucket, Prefix=prefix, Delimiter="/")
    items = []
    # 하위 '폴더'
    for cp in resp.get("CommonPrefixes", []):
        name = cp["Prefix"].rstrip("/").split("/")[-1]
        items.append({
            "name": name, "is_dir": True,
            "size": None, "size_h": "-", "mtime": datetime.now()
        })
    # 현재 경로의 파일
    for c in resp.get("Contents", []):
        if c["Key"].endswith("/"):  # 폴더 키 무시
            continue
        name = c["Key"].split("/")[-1]
        items.append({
            "name": name, "is_dir": False,
            "size": c.get("Size"), "size_h": _format_size(c.get("Size")),
            "mtime": c.get("LastModified", datetime.now())
        })
    items.sort(key=lambda x: (not x["is_dir"], x["name"].lower()))
    return items

def _s3_put_file(user_id: int, path_rel: str, fileobj, filename: str):
    s3 = _s3_client()
    bucket = current_app.config["CLOUD_S3_BUCKET"]
    prefix = _s3_prefix_for_user(user_id, path_rel)
    key = prefix + filename
    s3.upload_fileobj(fileobj, bucket, key)

def _s3_download_file(user_id: int, path_rel: str) -> bytes:
    s3 = _s3_client()
    bucket = current_app.config["CLOUD_S3_BUCKET"]
    prefix = current_app.config.get("CLOUD_S3_PREFIX", "")
    key = f"{prefix}{user_id}/{path_rel.strip('/')}"
    buf = io.BytesIO()
    s3.download_fileobj(bucket, key, buf)
    buf.seek(0)
    return buf.read()

def _s3_delete_file(user_id: int, path_rel: str):
    s3 = _s3_client()
    bucket = current_app.config["CLOUD_S3_BUCKET"]
    prefix = current_app.config.get("CLOUD_S3_PREFIX", "")
    key = f"{prefix}{user_id}/{path_rel.strip('/')}"
    s3.delete_object(Bucket=bucket, Key=key)

def _s3_rename(user_id: int, old_rel: str, new_rel: str):
    s3 = _s3_client()
    bucket = current_app.config["CLOUD_S3_BUCKET"]
    prefix = current_app.config.get("CLOUD_S3_PREFIX", "")
    old_key = f"{prefix}{user_id}/{old_rel.strip('/')}"
    new_key = f"{prefix}{user_id}/{new_rel.strip('/')}"
    s3.copy_object(Bucket=bucket, CopySource={"Bucket":bucket, "Key":old_key}, Key=new_key)
    s3.delete_object(Bucket=bucket, Key=old_key)

def _s3_search_name(user_id: int, q: str) -> List[Dict]:
    """주의: list_objects_v2는 최대 1,000건 페이지네이션 필요. 여기선 간단 샘플."""
    s3 = _s3_client()
    bucket = current_app.config["CLOUD_S3_BUCKET"]
    prefix = _s3_prefix_for_user(user_id, "")
    q_lower = q.lower()
    results = []
    token = None
    while True:
        kwargs = dict(Bucket=bucket, Prefix=prefix)
        if token:
            kwargs["ContinuationToken"] = token
        resp = s3.list_objects_v2(**kwargs)
        for c in resp.get("Contents", []):
            key = c["Key"]
            if key.endswith("/"):
                continue
            rel = key[len(prefix):]
            if q_lower in os.path.basename(rel).lower():
                results.append({"path_rel": rel})
        if resp.get("IsTruncated"):
            token = resp.get("NextContinuationToken")
        else:
            break
    return results

# -------------------------
# 공통 헬퍼
# -------------------------
def _effective_user_id_from_request() -> int:
    """관리자는 ?user_id= 로 타 사용자 컨텍스트를 열람할 수 있음"""
    if current_user.is_authenticated and getattr(current_user, "is_admin", False):
        user_id = request.args.get("user_id") or request.form.get("user_id")
        if user_id and user_id.isdigit():
            return int(user_id)
    return int(current_user.id)

def _list_dir(user_id: int, path_rel: str) -> List[Dict]:
    backend = current_app.config.get("CLOUD_BACKEND","local")
    if backend == "s3":
        return _list_dir_s3(user_id, path_rel)
    else:
        base = _user_root_dir(user_id)
        curr = _safe_join(base, path_rel)
        if not os.path.exists(curr):
            os.makedirs(curr, exist_ok=True)
        return _list_dir_local(curr)

# -------------------------
# Routes
# -------------------------
@cloud_bp.route("/", methods=["GET"])
@login_required
def index():
    # 사용자의 루트 기준 상대경로
    path_rel = request.args.get("path", "").strip().lstrip("/").replace("\\", "/")

    # 현재 뷰 대상 사용자 ID (관리자는 ?user_id= 로 타 사용자 지정 가능)
    view_uid = _effective_user_id_from_request()

    # (관리자 전용) 사용자 선택 드롭다운에 쓸 목록
    users_list = None
    if getattr(current_user, "is_admin", False):
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        cur.execute("SELECT id, name, username FROM users ORDER BY name")
        users_list = cur.fetchall()  # [(id, name, username), ...]
        conn.close()

    # 빵부스러기
    breadcrumb = []
    if path_rel:
        parts = [p for p in path_rel.split("/") if p]
        for i in range(len(parts)):
            seg_name = parts[i]
            seg_path = "/".join(parts[: i + 1])
            href = url_for("cloud.index", path=seg_path)
            if view_uid != current_user.id and getattr(current_user, "is_admin", False):
                href += f"&user_id={view_uid}"
            breadcrumb.append({"name": seg_name, "href": href})

    # 목록 조회
    items = _list_dir(view_uid, path_rel)

    # (옵션) 태그 맵 구성 — 템플릿에서 쓰려면 넘겨도 됨
    tag_map = {}
    for it in items:
        rel = (path_rel + "/" + it["name"]).lstrip("/")
        tag_map[it["name"]] = get_tags(view_uid, rel)

    return render_template(
        "cloud/index.html",
        title=("내 클라우드" if view_uid == current_user.id else f"사용자 {view_uid} 클라우드(관리자)"),
        items=items,
        path_rel=path_rel,
        breadcrumb=breadcrumb,
        view_user_id=view_uid,
        is_admin_view=(view_uid != current_user.id),
        users_list=users_list,   # ✅ 관리자 드롭다운용 데이터 전달
        tag_map=tag_map,         # (필요시) 템플릿에서 사용 가능
    )


@cloud_bp.route("/upload", methods=["POST"])
@login_required
def upload():
    path_rel = request.form.get("path","").strip().lstrip("/").replace("\\","/")
    view_uid = _effective_user_id_from_request()

    # Drag&Drop fetch가 Content-Type: multipart/form-data 로 들어오므로 동일 처리
    if "files" not in request.files:
        flash("업로드할 파일을 선택하세요.", "warning")
        return _redirect_index(path_rel, view_uid)

    files = request.files.getlist("files")
    saved = 0
    backend = current_app.config.get("CLOUD_BACKEND","local")

    for f in files:
        if not f or f.filename == "":
            continue
        if not _allowed_file(f.filename):
            flash(f"허용되지 않은 확장자: {f.filename}", "warning")
            continue
        filename = secure_filename(f.filename)

        if backend == "s3":
            # 이름 충돌 방지: 단순히 존재 검사 없이 업로드(필요시 버전/타임스탬프 붙이기)
            _s3_put_file(view_uid, path_rel, f.stream, filename)
            saved += 1
        else:
            base = _user_root_dir(view_uid)
            curr = _safe_join(base, path_rel)
            os.makedirs(curr, exist_ok=True)
            dest = _safe_join(curr, filename)
            name, ext = os.path.splitext(filename)
            n = 1
            while os.path.exists(dest):
                dest = _safe_join(curr, f"{name}_{n}{ext}")
                n += 1
            f.save(dest)
            saved += 1

    flash(f"{saved}개 파일 업로드 완료.", "info")
    return _redirect_index(path_rel, view_uid)

def _redirect_index(path_rel: str, view_uid: int):
    if getattr(current_user, "is_admin", False) and view_uid != current_user.id:
        return redirect(url_for("cloud.index", path=path_rel, user_id=view_uid))
    return redirect(url_for("cloud.index", path=path_rel))

@cloud_bp.route("/new-folder", methods=["POST"])
@login_required
def new_folder():
    path_rel = request.form.get("path","").strip().lstrip("/").replace("\\","/")
    folder = request.form.get("folder_name","").strip()
    view_uid = _effective_user_id_from_request()

    if not folder:
        flash("폴더명을 입력하세요.", "warning")
        return _redirect_index(path_rel, view_uid)

    folder = secure_filename(folder)
    backend = current_app.config.get("CLOUD_BACKEND","local")

    if backend == "s3":
        # S3는 '폴더'를 0바이트 오브젝트로 표현하거나 실제 파일 업로드 시 암묵적 생성
        s3 = _s3_client()
        bucket = current_app.config["CLOUD_S3_BUCKET"]
        prefix = _s3_prefix_for_user(view_uid, path_rel)
        key = prefix + folder + "/"
        s3.put_object(Bucket=bucket, Key=key)  # 폴더 마커
    else:
        base = _user_root_dir(view_uid)
        curr = _safe_join(base, path_rel)
        target = _safe_join(curr, folder)
        if os.path.exists(target):
            flash("이미 존재하는 폴더명입니다.", "warning")
            return _redirect_index(path_rel, view_uid)
        os.makedirs(target, exist_ok=True)

    flash("폴더 생성 완료.", "info")
    return _redirect_index(path_rel, view_uid)

@cloud_bp.route("/download")
@login_required
def download():
    path_rel = request.args.get("path","").strip().lstrip("/").replace("\\","/")
    view_uid = _effective_user_id_from_request()
    backend = current_app.config.get("CLOUD_BACKEND","local")

    if backend == "s3":
        # 파일/폴더 판별: 키가 폴더인지 확인
        s3 = _s3_client()
        bucket = current_app.config["CLOUD_S3_BUCKET"]
        prefix = current_app.config.get("CLOUD_S3_PREFIX","")
        key = f"{prefix}{view_uid}/{path_rel}"
        # 폴더 다운로드 → prefix 하위 모두 zip
        if path_rel.endswith("/") or _s3_is_dir(view_uid, path_rel):
            tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".zip")
            with zipfile.ZipFile(tmp.name, "w", zipfile.ZIP_DEFLATED) as z:
                for k in _s3_iter_keys_under(view_uid, path_rel):
                    if k.endswith("/"): 
                        continue
                    arc = k.split(f"{view_uid}/",1)[-1]
                    buf = io.BytesIO()
                    s3.download_fileobj(bucket, current_app.config.get("CLOUD_S3_PREFIX","")+k.split("/",1)[-1] if False else bucket)
                    # 위 한 줄은 환경에 따라 조정 필요. 간단화를 위해 아래 방식으로 다시 구현:
                # 간단하게는 presigned zip 제공이 없으므로 서버-사이드 zip이 필요합니다(여기선 생략 가능)
            # NOTE: 위 s3 폴더 ZIP 스트리밍은 구현 복잡하므로 실제 운영에선 S3→임시로 파일 스트리밍 후 zip 작성 권장
            abort(501, "S3 폴더 ZIP 다운로드는 환경에 맞게 구현 필요합니다.")
        else:
            # 파일은 presigned URL로 리다이렉트 시키는게 베스트
            if boto3 is None:
                abort(500, "boto3 필요")
            s3c = boto3.client("s3")
            url = s3c.generate_presigned_url(
                "get_object",
                Params={"Bucket": bucket, "Key": key},
                ExpiresIn=60  # 60초 유효
            )
            return redirect(url)
    else:
        base = _user_root_dir(view_uid)
        target = _safe_join(base, path_rel)
        if not os.path.exists(target):
            abort(404)
        if os.path.isdir(target):
            tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".zip")
            with zipfile.ZipFile(tmp.name, 'w', zipfile.ZIP_DEFLATED) as z:
                root_len = len(os.path.dirname(target))
                for root, dirs, files in os.walk(target):
                    for f in files:
                        full = os.path.join(root, f)
                        arc  = full[root_len:].lstrip(os.sep)
                        z.write(full, arc)
            return send_file(tmp.name, as_attachment=True, download_name=os.path.basename(target.rstrip(os.sep)) + ".zip")
        else:
            mime = mimetypes.guess_type(target)[0] or "application/octet-stream"
            return send_file(target, mimetype=mime, as_attachment=True, download_name=os.path.basename(target))

@cloud_bp.route("/delete", methods=["POST"])
@login_required
def delete():
    path_rel = request.form.get("path","").strip().lstrip("/").replace("\\","/")
    name = request.form.get("name","").strip()
    view_uid = _effective_user_id_from_request()
    if not name:
        flash("삭제 대상이 없습니다.", "warning")
        return _redirect_index(path_rel, view_uid)
    backend = current_app.config.get("CLOUD_BACKEND","local")

    target_rel = (path_rel + "/" + name).lstrip("/")
    if backend == "s3":
        # 파일/폴더 모두 삭제
        _s3_delete_tree(view_uid, target_rel)
    else:
        base = _user_root_dir(view_uid)
        curr = _safe_join(base, path_rel)
        target = _safe_join(curr, name)
        if os.path.isdir(target):
            shutil.rmtree(target)
        elif os.path.exists(target):
            os.remove(target)
    flash("삭제 완료.", "info")
    return _redirect_index(path_rel, view_uid)

@cloud_bp.route("/rename", methods=["POST"])
@login_required
def rename():
    path_rel = request.form.get("path","").strip().lstrip("/").replace("\\","/")
    old = request.form.get("old_name","").strip()
    new = request.form.get("new_name","").strip()
    view_uid = _effective_user_id_from_request()
    if not old or not new:
        flash("이름 변경을 위해 두 값 모두 필요합니다.", "warning")
        return _redirect_index(path_rel, view_uid)

    old_rel = (path_rel + "/" + old).lstrip("/")
    new_rel = (path_rel + "/" + secure_filename(new)).lstrip("/")

    backend = current_app.config.get("CLOUD_BACKEND","local")
    if backend == "s3":
        _s3_rename(view_uid, old_rel, new_rel)
    else:
        base = _user_root_dir(view_uid)
        curr = _safe_join(base, path_rel)
        src = _safe_join(curr, old)
        dst = _safe_join(curr, secure_filename(new))
        if not os.path.exists(src):
            flash("원본이 없습니다.", "warning")
            return _redirect_index(path_rel, view_uid)
        if os.path.exists(dst):
            flash("같은 이름이 이미 존재합니다.", "warning")
            return _redirect_index(path_rel, view_uid)
        os.rename(src, dst)

    # 태그 row도 경로 변경 반영
    _retag_path(view_uid, old_rel, new_rel)

    flash("이름 변경 완료.", "info")
    return _redirect_index(path_rel, view_uid)

@cloud_bp.route("/move", methods=["POST"])
@login_required
def move():
    path_rel = request.form.get("path","").strip().lstrip("/").replace("\\","/")
    name = request.form.get("name","").strip()
    dest_rel = request.form.get("dest","").strip().lstrip("/").replace("\\","/")
    view_uid = _effective_user_id_from_request()

    if not name:
        flash("이동 대상이 없습니다.", "warning")
        return _redirect_index(path_rel, view_uid)

    src_rel = (path_rel + "/" + name).lstrip("/")
    dst_rel = (dest_rel + "/" + name).lstrip("/") if dest_rel else name

    backend = current_app.config.get("CLOUD_BACKEND","local")
    if backend == "s3":
        _s3_rename(view_uid, src_rel, dst_rel)
    else:
        base = _user_root_dir(view_uid)
        src = _safe_join(base, src_rel)
        dst_dir = _safe_join(base, dest_rel)
        os.makedirs(dst_dir, exist_ok=True)
        dst = _safe_join(dst_dir, os.path.basename(src))
        if not os.path.exists(src):
            flash("원본이 없습니다.", "warning")
            return _redirect_index(path_rel, view_uid)
        if os.path.exists(dst):
            flash("대상 위치에 동일 이름이 존재합니다.", "warning")
            return _redirect_index(path_rel, view_uid)
        shutil.move(src, dst)

    _retag_path(view_uid, src_rel, dst_rel)
    flash("이동 완료.", "info")
    return _redirect_index(dest_rel, view_uid)

@cloud_bp.route("/api/list")
@login_required
def api_list():
    path_rel = request.args.get("path","").strip().lstrip("/").replace("\\","/")
    view_uid = _effective_user_id_from_request()
    return jsonify(_list_dir(view_uid, path_rel))

@cloud_bp.route("/api/tags", methods=["POST"])
@login_required
def api_set_tags():
    path_rel = request.form.get("path_rel","").strip().lstrip("/").replace("\\","/")
    tags = request.form.get("tags","")
    view_uid = _effective_user_id_from_request()
    set_tags(view_uid, path_rel, tags)
    return jsonify({"ok": True})

@cloud_bp.route("/search")
@login_required
def search():
    q = request.args.get("q","").strip()
    view_uid = _effective_user_id_from_request()
    if not q:
        return redirect(url_for("cloud.index", user_id=view_uid) if view_uid!=current_user.id else url_for("cloud.index"))
    hits = search_by_tag_or_name(view_uid, q)
    # 간단히 검색 결과를 같은 테이블로 표시(상위 경로의 리스트 대신 '검색결과' 섹션)
    return render_template(
        "cloud/index.html",
        title="검색 결과",
        items=[],  # 기본 리스트 비움
        path_rel="",
        breadcrumb=[],
        view_user_id=view_uid,
        is_admin_view=(view_uid != current_user.id),
        search_hits=hits,
        query=q
    )

# -------------------------
# 태그 경로 변경 반영
# -------------------------
def _retag_path(user_id: int, old_rel: str, new_rel: str):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    # 정확히 해당 경로만 교체 (하위 전체를 옮기는 경우는 실제로는 하위 모두 업데이트가 이상적)
    cur.execute("""
        UPDATE cloud_tags SET path_rel=?
        WHERE user_id=? AND path_rel=?
    """, (new_rel, user_id, old_rel))
    conn.commit()
    conn.close()

# -------------------------
# S3 보조들(삭제/디렉터리 감지/키 반복)
# -------------------------
def _s3_is_dir(user_id: int, path_rel: str) -> bool:
    s3 = _s3_client()
    bucket = current_app.config["CLOUD_S3_BUCKET"]
    prefix = _s3_prefix_for_user(user_id, path_rel)
    resp = s3.list_objects_v2(Bucket=bucket, Prefix=prefix, MaxKeys=1)
    return "Contents" in resp or "CommonPrefixes" in resp

def _s3_iter_keys_under(user_id: int, path_rel: str):
    s3 = _s3_client()
    bucket = current_app.config["CLOUD_S3_BUCKET"]
    prefix = _s3_prefix_for_user(user_id, path_rel)
    token = None
    while True:
        kwargs = dict(Bucket=bucket, Prefix=prefix)
        if token: kwargs["ContinuationToken"] = token
        resp = s3.list_objects_v2(**kwargs)
        for c in resp.get("Contents", []):
            yield c["Key"]
        if not resp.get("IsTruncated"): break
        token = resp.get("NextContinuationToken")

def _s3_delete_tree(user_id: int, path_rel: str):
    s3 = _s3_client()
    bucket = current_app.config["CLOUD_S3_BUCKET"]
    # 파일 단건일 수도, 폴더일 수도 → prefix 기반으로 일괄 삭제
    keys = list(_s3_iter_keys_under(user_id, path_rel))
    # 단일 파일 경로로 정확히 지정된 경우(키가 없으면 빈 목록)
    if not keys:
        # 파일 key를 직접 지워보자
        prefix = current_app.config.get("CLOUD_S3_PREFIX","")
        key = f"{prefix}{user_id}/{path_rel.strip('/')}"
        try:
            s3.delete_object(Bucket=bucket, Key=key)
            return
        except ClientError:
            return
    # 벌크 삭제(최대 1000개 단위)
    for i in range(0, len(keys), 1000):
        chunk = keys[i:i+1000]
        s3.delete_objects(
            Bucket=bucket,
            Delete={"Objects": [{"Key": k} for k in chunk]}
        )
