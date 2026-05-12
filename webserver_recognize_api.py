# -*- coding: UTF-8 -*-
"""
完整的 Flask 后端服务
功能：
1. 用户注册/登录/登出 (Flask-Login)
2. 单个验证码识别 (上传图片)
3. 批量识别 (上传 .docx 文档，提取图片按顺序识别)
4. 历史记录 (每个用户独立保存最近20条)
5. CORS 支持，便于前端跨域
"""
import json
import os
import time
import sqlite3
from io import BytesIO
from datetime import datetime

from flask import Flask, request, jsonify, render_template, redirect, url_for, send_file, make_response
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from flask_cors import CORS
from werkzeug.security import check_password_hash
from PIL import Image
from werkzeug.utils import secure_filename

# 引入自定义模块
from cnnlib.recognition_object import Recognizer
from user import User
from history import add_history, get_history
from batch import batch_recognize

from functools import wraps
from flask import abort
import urllib.parse

# TensorFlow 兼容模式
import tensorflow.compat.v1 as tf

tf.disable_v2_behavior()

# 初始化 Flask 应用
app = Flask(__name__, template_folder='UI')
app.secret_key = 'your-secret-key-change-in-production'  # 生产环境请修改
CORS(app)  # 允许跨域

# Flask-Login 初始化
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login_page'  # 未登录时跳转的路由

os.chdir(os.path.dirname(os.path.abspath(__file__)))

# 加载配置文件
with open("conf/sample_config.json", "r") as f:
    sample_conf = json.load(f)

# 配置参数
image_height = sample_conf["image_height"]
image_width = sample_conf["image_width"]
max_captcha = sample_conf["max_captcha"]
api_image_dir = sample_conf["api_image_dir"]
model_save_dir = sample_conf["model_save_dir"]
image_suffix = sample_conf["image_suffix"]
use_labels_json_file = sample_conf['use_labels_json_file']

if use_labels_json_file:
    with open("tools/labels.json", "r") as f:
        char_set = f.read().strip()
else:
    char_set = sample_conf["char_set"]

# 确保保存图片的目录存在
os.makedirs(api_image_dir, exist_ok=True)

# 创建识别对象（加载最优模型）
# 注意：这里使用最佳模型路径 best_model.ckpt
best_model_path = os.path.join(model_save_dir, "best_model.ckpt")
if not os.path.exists(best_model_path + ".index"):
    # 如果没有最佳模型，则使用默认模型
    best_model_path = model_save_dir
    print("未找到 best_model.ckpt，将尝试加载默认模型")
R = Recognizer(image_height, image_width, max_captcha, char_set,  "model")


# ------------------- 用户认证相关 -------------------
@login_manager.user_loader
def load_user(user_id):
    return User.get(user_id)

def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_admin:
            abort(403)  # 禁止访问
        return f(*args, **kwargs)
    return decorated_function


@app.route('/admin/user/delete/<int:user_id>', methods=['POST'])
@login_required
@admin_required
def admin_delete_user(user_id):
    if user_id == current_user.id:
        return jsonify({'success': False, 'message': '不能删除自己'})
    if User.delete(user_id):
        return jsonify({'success': True})
    return jsonify({'success': False, 'message': '删除失败'})

@app.route('/admin/user/reset_password/<int:user_id>', methods=['POST'])
@login_required
@admin_required
def admin_reset_password(user_id):
    data = request.get_json()
    new_password = data.get('new_password', '123456')
    User.reset_password(user_id, new_password)
    return jsonify({'success': True, 'message': f'密码已重置为 {new_password}'})

@app.route('/admin/user/history/<int:user_id>')
@login_required
@admin_required
def admin_user_history(user_id):
    """查看指定用户的历史记录"""
    from history import get_history
    records = get_history(user_id)
    return jsonify(records)

@app.route('/admin/users')
@login_required
@admin_required
def admin_users_page():
    # 只返回 HTML 页面，不传递 users 数据，由前端通过 AJAX 加载
    return render_template('admin_users.html')

@app.route('/admin/stats')
@login_required
@admin_required
def admin_stats():
    """系统统计信息"""
    import sqlite3
    conn = sqlite3.connect('database.db')
    cursor = conn.cursor()
    cursor.execute('SELECT COUNT(*) FROM user')
    total_users = cursor.fetchone()[0]
    cursor.execute('SELECT COUNT(*) FROM history')
    total_recognitions = cursor.fetchone()[0]
    conn.close()
    return jsonify({'total_users': total_users, 'total_recognitions': total_recognitions})

@app.route('/login', methods=['GET', 'POST'])
def login_page():
    """登录页面 (GET) 和登录处理 (POST)"""
    if request.method == 'GET':
        return render_template('login.html')
    # POST 处理 JSON 或表单数据
    if request.is_json:
        data = request.get_json()
        username = data.get('username')
        password = data.get('password')
    else:
        username = request.form.get('username')
        password = request.form.get('password')
    user = User.find_by_username(username)
    if user and check_password_hash(user.password_hash, password):
        login_user(user)
        return jsonify({'success': True})
    else:
        return jsonify({'success': False, 'message': '用户名或密码错误'})


@app.route('/register', methods=['GET', 'POST'])
def register_page():
    if request.method == 'GET':
        return render_template('register.html')

    # POST 处理
    if request.is_json:
        data = request.get_json()
        username = data.get('username')
        password = data.get('password')
    else:
        username = request.form.get('username')
        password = request.form.get('password')

    if not password or len(password) < 6 or len(password) > 12:
        return jsonify({'success': False, 'message': '密码长度必须在6到12位之间'}), 400

    if User.create(username, password):
        return jsonify({'success': True})
    else:
        return jsonify({'success': False, 'message': '用户名已存在'})


@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login_page'))


@app.route('/')
@login_required
def index():
    print("访问根路由，当前用户:", current_user.username)
    return render_template('index.html', username=current_user.username, is_admin=current_user.is_admin)


# ------------------- 单个识别 -------------------
@app.route('/single_recognize', methods=['POST'])
@login_required
def single_recognize():
    """单个验证码识别，接收图片文件，返回识别结果"""
    if 'image_file' not in request.files:
        return jsonify({'error': '没有上传图片'}), 400
    file = request.files['image_file']
    if file.filename == '':
        return jsonify({'error': '文件名为空'}), 400
    try:
        img = Image.open(file.stream)
        # 识别
        result = R.rec_image(img)
        # 保存历史记录
        add_history(current_user.id, 'single', file.filename, result)
        # 可选：保存图片到 api_image_dir
        timestamp = str(int(time.time() * 1000))
        saved_name = f"{result}_{timestamp}.{image_suffix}"
        saved_path = os.path.join(api_image_dir, saved_name)
        img.save(saved_path)
        return jsonify({'result': result})
    except Exception as e:
        print("识别异常:", str(e))
        return jsonify({'error': '识别失败：' + str(e)}), 500


# ------------------- 批量识别 -------------------
@app.route('/batch_recognize', methods=['POST'])
@login_required
def batch_recognize_route():
    if 'docx_file' not in request.files:
        return jsonify({'error': '没有上传文件'}), 400
    file = request.files['docx_file']
    if file.filename == '':
        return jsonify({'error': '文件名为空'}), 400
    if not file.filename.endswith('.docx'):
        return jsonify({'error': '请上传 .docx 格式文件'}), 400

    temp_dir = "temp"
    os.makedirs(temp_dir, exist_ok=True)
    timestamp = int(time.time())

    # 1. 获取原文件名（不含扩展名）
    original_filename = file.filename
    base_name = os.path.splitext(original_filename)[0]

    # 2. 构建结果文件名：识别结果（原文件名）.txt
    result_filename = f"识别结果（{base_name}）.txt"

    # 3. 使用用户子目录 + 时间戳避免重名
    user_temp_dir = os.path.join(temp_dir, str(current_user.id))
    os.makedirs(user_temp_dir, exist_ok=True)

    # 4. 上传的 .docx 文件也放入用户子目录，避免混乱
    docx_path = os.path.join(user_temp_dir, f"batch_{current_user.id}_{timestamp}.docx")
    file.save(docx_path)

    # 5. 结果文件的完整路径
    output_txt = os.path.join(user_temp_dir, result_filename)

    try:
        output_txt = os.path.join(user_temp_dir, result_filename)
        results = batch_recognize(docx_path, R, output_txt)
        from history import add_history
        add_history(current_user.id, 'batch', original_filename, f"批量识别{len(results)}张图片",
                    result_file=output_txt)
        return jsonify({
            'results': results,
            'download_url': f'/download_result?file={output_txt}'
        })
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({'error': '批量识别失败：' + str(e)}), 500
    finally:
        # 清理上传的临时 docx 文件
        if os.path.exists(docx_path):
            os.remove(docx_path)


@app.route('/download_result')
@login_required
def download_result():
    file_path = request.args.get('file')
    if not file_path or not os.path.exists(file_path):
        return "文件不存在", 404

    # 期望的文件名（可以根据需要动态生成）
    desired_filename = "识别结果（验证码1）.txt"  # 或者使用 os.path.basename(file_path)

    # 方法1：使用 send_file 的 download_name 参数（Flask 2.0+）
    try:
        return send_file(file_path, as_attachment=True, download_name=desired_filename)
    except TypeError:
        return send_file(file_path, as_attachment=True, attachment_filename=desired_filename)


# ------------------- 历史记录 -------------------
@app.route('/history')
@login_required
def history():
    try:
        records = get_history(current_user.id)
        return jsonify(records)
    except Exception as e:
        print("历史记录加载错误:", str(e))
        return jsonify([])  # 出错时返回空数组

@app.route('/delete_history', methods=['POST'])
@login_required
def delete_history():
    data = request.get_json()
    history_id = data.get('history_id')
    if not history_id:
        return jsonify({'success': False, 'message': '缺少记录ID'}), 400
    from history import delete_history
    if delete_history(history_id, current_user.id):
        return jsonify({'success': True})
    else:
        return jsonify({'success': False, 'message': '删除失败，记录不存在或无权限'}), 404

@app.route('/clear_history', methods=['POST'])
@login_required
def clear_history():
    import sqlite3
    conn = sqlite3.connect('database.db')
    cursor = conn.cursor()
    cursor.execute('DELETE FROM history WHERE user_id = ?', (current_user.id,))
    conn.commit()
    affected = cursor.rowcount
    conn.close()
    return jsonify({'success': True, 'deleted': affected})

@app.route('/admin/api/users')
@login_required
@admin_required
def admin_users_data():
    search = request.args.get('search', '').strip()
    conn = sqlite3.connect('database.db')
    cursor = conn.cursor()
    if search:
        cursor.execute('SELECT id, username, is_admin FROM user WHERE username LIKE ? ORDER BY id', (f'%{search}%',))
    else:
        cursor.execute('SELECT id, username, is_admin FROM user ORDER BY id')
    rows = cursor.fetchall()
    conn.close()
    users = [{'id': row[0], 'username': row[1], 'is_admin': row[2]} for row in rows]
    return jsonify(users)


@app.route('/change_password', methods=['POST'])
@login_required
def change_password():
    data = request.get_json()
    old_pwd = data.get('old_password')
    new_pwd = data.get('new_password')
    if not old_pwd or not new_pwd:
        return jsonify({'success': False, 'message': '缺少参数'}), 400

    # 验证旧密码
    from werkzeug.security import check_password_hash
    user = current_user
    if not check_password_hash(user.password_hash, old_pwd):
        return jsonify({'success': False, 'message': '旧密码错误'}), 400

    # 更新密码
    from werkzeug.security import generate_password_hash
    new_hash = generate_password_hash(new_pwd)
    conn = sqlite3.connect('database.db')
    cursor = conn.cursor()
    cursor.execute('UPDATE user SET password = ? WHERE id = ?', (new_hash, user.id))
    conn.commit()
    conn.close()
    return jsonify({'success': True, 'message': '密码修改成功，请重新登录'})

# 上传头像
# 配置头像上传路径
AVATAR_UPLOAD_FOLDER = 'static/avatars'
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif'}
os.makedirs(AVATAR_UPLOAD_FOLDER, exist_ok=True)

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

@app.route('/upload_avatar', methods=['POST'])
@login_required
def upload_avatar():
    if 'avatar' not in request.files:
        return jsonify({'success': False, 'message': '没有上传文件'}), 400
    file = request.files['avatar']
    if file.filename == '':
        return jsonify({'success': False, 'message': '文件名为空'}), 400
    if not allowed_file(file.filename):
        return jsonify({'success': False, 'message': '不支持的文件格式，请上传 png/jpg/jpeg/gif'}), 400

    # 保存文件：使用用户ID作为文件名（避免中文和特殊字符）
    ext = file.filename.rsplit('.', 1)[1].lower()
    filename = f"user_{current_user.id}.{ext}"
    filepath = os.path.join(AVATAR_UPLOAD_FOLDER, filename)
    file.save(filepath)

    # 更新数据库中的头像路径
    conn = sqlite3.connect('database.db')
    cursor = conn.cursor()
    cursor.execute('UPDATE user SET avatar = ? WHERE id = ?', (f'/static/avatars/{filename}', current_user.id))
    conn.commit()
    conn.close()

    return jsonify({'success': True, 'message': '头像上传成功', 'avatar_url': f'/static/avatars/{filename}'})

@app.before_request
def cleanup_temp_files():
    """每次请求前清理超过1小时的临时文件（简单实现）"""
    temp_dir = "temp"
    if not os.path.exists(temp_dir):
        return
    now = time.time()
    for filename in os.listdir(temp_dir):
        filepath = os.path.join(temp_dir, filename)
        if os.path.isfile(filepath):
            # 删除1小时前的文件
            if now - os.path.getmtime(filepath) > 3600:
                try:
                    os.remove(filepath)
                except:
                    pass


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)