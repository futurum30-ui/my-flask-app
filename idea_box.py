from flask import Flask, render_template
from flask import Blueprint, render_template
from flask_login import login_required

idea_bp = Blueprint(
    'idea_box',               # blueprint 이름
    __name__,                 # 모듈 이름
    template_folder='templates'  # templates 폴더를 공유
)

@idea_bp.route('/idea_box')
@login_required
def idea_box():
    # templates/idea_box.html 을 렌더링합니다.
    return render_template('idea_box.html')

app = Flask(__name__)

@app.route("/")
def index():
    return render_template("index.html")

if __name__ == "__main__":
    # 개발 모드로 실행 (실서비스 시 debug=False)
    app.run(debug=True)
