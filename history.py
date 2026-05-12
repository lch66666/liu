import sqlite3
from datetime import datetime, timedelta

def add_history(user_id, mode, image_path, result, result_file=None):
    conn = sqlite3.connect('database.db')
    cursor = conn.cursor()
    cursor.execute(
        'INSERT INTO history (user_id, mode, image_path, result, result_file) VALUES (?, ?, ?, ?, ?)',
        (user_id, mode, image_path, result, result_file)
    )
    conn.commit()
    conn.close()
    clean_history(user_id)

def clean_history(user_id):
    """删除超出20条的历史记录，保留最新的20条"""
    conn = sqlite3.connect('database.db')
    cursor = conn.cursor()
    cursor.execute('''
        DELETE FROM history 
        WHERE id NOT IN (
            SELECT id FROM history 
            WHERE user_id = ? 
            ORDER BY created_at DESC 
            LIMIT 20
        )
    ''', (user_id,))
    conn.commit()
    conn.close()

def get_history(user_id):
    """获取用户的历史记录（最近20条）"""
    conn = sqlite3.connect('database.db')
    cursor = conn.cursor()
    cursor.execute('''
        SELECT mode, image_path, result, created_at 
        FROM history 
        WHERE user_id = ? 
        ORDER BY created_at DESC 
        LIMIT 20
    ''', (user_id,))
    rows = cursor.fetchall()
    conn.close()
    return rows

def delete_history(history_id, user_id):
    """删除指定ID的历史记录，必须匹配用户ID"""
    conn = sqlite3.connect('database.db')
    cursor = conn.cursor()
    cursor.execute('DELETE FROM history WHERE id = ? AND user_id = ?', (history_id, user_id))
    affected = cursor.rowcount
    conn.commit()
    conn.close()
    return affected > 0

def get_history(user_id):
    conn = sqlite3.connect('database.db')
    cursor = conn.cursor()
    cursor.execute('''
        SELECT id, mode, image_path, result, result_file, created_at 
        FROM history 
        WHERE user_id = ? 
        ORDER BY created_at DESC 
        LIMIT 20
    ''', (user_id,))
    rows = cursor.fetchall()
    conn.close()
    return [{'id': row[0], 'mode': row[1], 'image_path': row[2], 'result': row[3], 'result_file': row[4], 'created_at': row[5]} for row in rows]