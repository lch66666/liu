from werkzeug.security import generate_password_hash, check_password_hash
from flask_login import UserMixin
import sqlite3

class User(UserMixin):
    def __init__(self, id, username, password_hash, is_admin=0, avatar=None):
        self.id = id
        self.username = username
        self.password_hash = password_hash
        self.is_admin = is_admin
        self.avatar = avatar

    @staticmethod
    def get(user_id):
        conn = sqlite3.connect('database.db')
        cursor = conn.cursor()
        cursor.execute('SELECT id, username, password, is_admin, avatar FROM user WHERE id = ?', (user_id,))
        row = cursor.fetchone()
        conn.close()
        if row:
            return User(row[0], row[1], row[2], row[3], row[4])
        return None

    @staticmethod
    def find_by_username(username):
        conn = sqlite3.connect('database.db')
        cursor = conn.cursor()
        cursor.execute('SELECT id, username, password, is_admin, avatar FROM user WHERE username = ?', (username,))
        row = cursor.fetchone()
        conn.close()
        if row:
            return User(row[0], row[1], row[2], row[3], row[4])
        return None

    @staticmethod
    def create(username, password):
        password_hash = generate_password_hash(password)
        conn = sqlite3.connect('database.db')
        cursor = conn.cursor()
        try:
            # 插入时 avatar 默认 NULL
            cursor.execute('INSERT INTO user (username, password, is_admin, avatar) VALUES (?, ?, 0, NULL)', (username, password_hash))
            conn.commit()
            return True
        except sqlite3.IntegrityError:
            return False
        finally:
            conn.close()

    @staticmethod
    def delete(user_id):
        conn = sqlite3.connect('database.db')
        cursor = conn.cursor()
        cursor.execute('DELETE FROM history WHERE user_id = ?', (user_id,))
        cursor.execute('DELETE FROM user WHERE id = ?', (user_id,))
        affected = cursor.rowcount
        conn.commit()
        conn.close()
        return affected > 0

    @staticmethod
    def reset_password(user_id, new_password):
        password_hash = generate_password_hash(new_password)
        conn = sqlite3.connect('database.db')
        cursor = conn.cursor()
        cursor.execute('UPDATE user SET password = ? WHERE id = ?', (password_hash, user_id))
        conn.commit()
        conn.close()

    @staticmethod
    def get_all_users():
        conn = sqlite3.connect('database.db')
        cursor = conn.cursor()
        cursor.execute('SELECT id, username, is_admin FROM user ORDER BY id')
        rows = cursor.fetchall()
        conn.close()
        return [{'id': row[0], 'username': row[1], 'is_admin': row[2]} for row in rows]