import sqlite3
import hashlib
import os

# 数据库文件路径
DB_FILE = 'users.db'

def init_db():
    """初始化数据库，创建用户表并添加默认管理员"""
    # 检查数据库文件是否存在
    db_exists = os.path.exists(DB_FILE)
    
    # 连接数据库
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    
    # 创建用户表
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT NOT NULL UNIQUE,
        password TEXT NOT NULL,
        nickname TEXT NOT NULL,
        is_admin INTEGER DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    ''')
    
    # 如果是新创建的数据库，添加默认管理员
    if not db_exists:
        admin_username = 'admin'
        admin_password = hash_password('admin888')
        admin_nickname = '管理员'
        
        cursor.execute(
            'INSERT INTO users (username, password, nickname, is_admin) VALUES (?, ?, ?, ?)',
            (admin_username, admin_password, admin_nickname, 1)
        )
        print("默认管理员用户已创建: admin/admin888")
    
    # 提交并关闭连接
    conn.commit()
    conn.close()

def hash_password(password):
    """对密码进行哈希处理"""
    # 使用MD5进行密码哈希（简单实现，生产环境建议使用更安全的方式）
    return hashlib.md5(password.encode()).hexdigest()

def register_user(username, password, nickname):
    """注册新用户"""
    try:
        conn = sqlite3.connect(DB_FILE)
        cursor = conn.cursor()
        
        # 检查用户名是否已存在
        cursor.execute('SELECT * FROM users WHERE username = ?', (username,))
        if cursor.fetchone():
            return False, "用户名已存在"
        
        # 检查昵称是否已存在
        cursor.execute('SELECT * FROM users WHERE nickname = ?', (nickname,))
        if cursor.fetchone():
            return False, "昵称已存在"
        
        # 插入新用户
        hashed_password = hash_password(password)
        cursor.execute(
            'INSERT INTO users (username, password, nickname) VALUES (?, ?, ?)',
            (username, hashed_password, nickname)
        )
        
        conn.commit()
        conn.close()
        return True, "注册成功"
    except Exception as e:
        print(f"注册用户时出错: {e}")
        return False, f"注册失败: {str(e)}"

def verify_user(username, password):
    """验证用户登录"""
    try:
        conn = sqlite3.connect(DB_FILE)
        cursor = conn.cursor()
        
        # 查询用户
        cursor.execute('SELECT * FROM users WHERE username = ?', (username,))
        user = cursor.fetchone()
        
        conn.close()
        
        # 检查用户是否存在且密码正确
        if user and user[2] == hash_password(password):
            return True, {
                'id': user[0],
                'username': user[1],
                'nickname': user[3],
                'is_admin': user[4] == 1
            }
        else:
            return False, "用户名或密码错误"
    except Exception as e:
        print(f"验证用户时出错: {e}")
        return False, f"登录失败: {str(e)}"

def get_user_by_username(username):
    """根据用户名获取用户信息"""
    try:
        conn = sqlite3.connect(DB_FILE)
        cursor = conn.cursor()
        
        cursor.execute('SELECT * FROM users WHERE username = ?', (username,))
        user = cursor.fetchone()
        
        conn.close()
        
        if user:
            return {
                'id': user[0],
                'username': user[1],
                'nickname': user[3],
                'is_admin': user[4] == 1
            }
        else:
            return None
    except Exception as e:
        print(f"获取用户信息时出错: {e}")
        return None

def get_user_by_nickname(nickname):
    """根据昵称获取用户信息（用于检查昵称是否被使用）"""
    try:
        conn = sqlite3.connect(DB_FILE)
        cursor = conn.cursor()
        
        cursor.execute('SELECT * FROM users WHERE nickname = ?', (nickname,))
        user = cursor.fetchone()
        
        conn.close()
        
        if user:
            return {
                'id': user[0],
                'username': user[1],
                'nickname': user[3],
                'is_admin': user[4] == 1
            }
        else:
            return None
    except Exception as e:
        print(f"获取用户信息时出错: {e}")
        return None

# 初始化数据库
if __name__ == '__main__':
    init_db()