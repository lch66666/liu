# init_db.py
import sqlite3

def init_db():
    conn = sqlite3.connect('database.db')
    cursor = conn.cursor()
    # 用户表（增加 is_admin 字段，默认 0 表示普通用户）
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS user (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            is_admin INTEGER DEFAULT 0,
            avatar TEXT DEFAULT NULL
        )
    ''')
    # 历史记录表（不变）
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            mode TEXT NOT NULL,
            image_path TEXT,
            result TEXT NOT NULL,
            result_file TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES user (id)
        )
    ''')
    # 创建默认管理员账户（用户名 admin，密码 admin123）
    from werkzeug.security import generate_password_hash
    admin_pw_hash = generate_password_hash('admin123')
    cursor.execute('SELECT * FROM user WHERE username = ?', ('admin',))
    if not cursor.fetchone():
        cursor.execute('INSERT INTO user (username, password, is_admin) VALUES (?, ?, ?)',
                       ('admin', admin_pw_hash, 1))
    conn.commit()
    conn.close()
    print("数据库初始化完成，默认管理员账号: admin / admin123")

if __name__ == '__main__':
    init_db()