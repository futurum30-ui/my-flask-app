import io
import base64
import zipfile
import uuid
from datetime import datetime
from PIL import Image
from flask import Blueprint, render_template, request, flash, redirect, url_for, send_file, session
from werkzeug.utils import secure_filename

# 블루프린트 생성 (템플릿 폴더 지정)
image_compress_bp = Blueprint('image_compress', __name__, template_folder='templates')

def compress_image_bytes(image_bytes, filename, quality=85):
    """
    주어진 이미지 바이트 데이터를 압축하여 압축된 바이트 데이터를 반환합니다.
    JPEG 파일은 quality 옵션을, PNG 파일은 optimize 옵션을 사용합니다.
    """
    try:
        with Image.open(io.BytesIO(image_bytes)) as img:
            output = io.BytesIO()
            if filename.lower().endswith(('.jpg', '.jpeg')):
                img.save(output, format="JPEG", quality=quality)
            elif filename.lower().endswith('.png'):
                img.save(output, format="PNG", optimize=True)
            else:
                # 다른 확장자가 들어왔을 경우 기본 PNG 처리
                img.save(output, format="PNG", optimize=True)
            return output.getvalue()
    except Exception as e:
        raise e

@image_compress_bp.route('/image_compress', methods=['GET', 'POST'])
def image_compress():
    # 세션에 업로드된 이미지를 저장할 리스트 초기화 (서버 사이드 세션 사용)
    if 'uploaded_images' not in session:
        session['uploaded_images'] = []
    uploaded_images = session.get('uploaded_images', [])

    if request.method == 'POST':
        action = request.form.get('action')
        
        if action == 'upload':
            # 파일 업로드 처리 (최대 10장 제한)
            files = request.files.getlist("images")
            if len(uploaded_images) + len(files) > 10:
                flash("최대 10장까지 업로드할 수 있습니다.", "warning")
            else:
                allowed_extensions = ('.jpg', '.jpeg', '.png')
                for file in files:
                    if file and file.filename:
                        original_filename = file.filename
                        # 확장자만 추출하여 검사
                        extension = ('.' + original_filename.split('.')[-1]).lower() if '.' in original_filename else ''
                        if extension not in allowed_extensions:
                            flash(f"지원하지 않는 파일 형식입니다: {original_filename}", "warning")
                            continue
                        # 안전한 파일명 생성 (한글의 경우 secure_filename이 빈 문자열이 될 수 있으므로 확인)
                        filename = secure_filename(original_filename)
                        if not filename:
                            # UUID를 이용해 파일명을 생성 (확장자 유지)
                            filename = f"{uuid.uuid4().hex}{extension}"
                        # 파일 내용을 읽어 base64 문자열로 인코딩하여 세션에 저장
                        data = file.read()
                        encoded = base64.b64encode(data).decode('utf-8')
                        uploaded_images.append({'filename': filename, 'data': encoded})
                        flash(f"업로드 완료: {original_filename} → {filename}", "info")
                session['uploaded_images'] = uploaded_images
            return redirect(url_for('image_compress.image_compress'))
        
        elif action == 'delete':
            # 삭제할 파일명을 받아 세션 리스트에서 제거
            filename = request.form.get('filename')
            if filename:
                new_images = [img for img in uploaded_images if img['filename'] != filename]
                if len(new_images) < len(uploaded_images):
                    flash(f"삭제 완료: {filename}", "info")
                else:
                    flash("파일을 찾을 수 없습니다.", "warning")
                session['uploaded_images'] = new_images
            return redirect(url_for('image_compress.image_compress'))
        
        elif action == 'compress':
            # 압축 품질 값 처리 (기본값 80)
            quality = request.form.get('quality', 80)
            try:
                quality = int(quality)
            except ValueError:
                quality = 80
            
            if not uploaded_images:
                flash("압축할 이미지가 업로드되지 않았습니다.", "warning")
                return redirect(url_for('image_compress.image_compress'))
            
            # 메모리 상의 zip 파일 생성
            zip_buffer = io.BytesIO()
            with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zf:
                for img in uploaded_images:
                    filename = img['filename']
                    data = base64.b64decode(img['data'])
                    try:
                        compressed_data = compress_image_bytes(data, filename, quality=quality)
                        # 압축된 이미지를 zip 파일 내에 추가
                        zf.writestr(filename, compressed_data)
                    except Exception as e:
                        flash(f"이미지 {filename} 압축 오류: {str(e)}", "warning")
            zip_buffer.seek(0)
            download_filename = f"compressed_{datetime.now().strftime('%Y%m%d_%H%M%S')}.zip"
            return send_file(zip_buffer, as_attachment=True, download_name=download_filename)
    
    # GET 요청 시 업로드된 이미지 목록을 템플릿에 전달
    return render_template('image_compress.html', title="이미지 용량 축소", uploaded_images=uploaded_images)
