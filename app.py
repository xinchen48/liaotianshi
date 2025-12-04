from flask import Flask, render_template, request, jsonify, session, redirect, url_for
from flask_socketio import SocketIO, emit, join_room, leave_room
import json
import requests
import re
import os
from datetime import datetime
# 导入数据库模块
from db import init_db, register_user, verify_user, get_user_by_nickname

app = Flask(__name__)
app.config['SECRET_KEY'] = 'daiplivechat2024'
socketio = SocketIO(app, cors_allowed_origins="*")

# 初始化数据库
init_db()

# 存储当前在线用户
online_users = {}
# 存储房间信息
room_users = {}

# 加载配置
def load_config():
    try:
        with open('config.json', 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception as e:
        print(f"加载配置文件失败: {e}")
        return {"servers": [{"name": "本地服务器", "url": "http://localhost:5000"}]}

config = load_config()

# AI助手配置
AI_API_KEY = "sk-anwzgzzwbzvytmavmpsrtymhfbbokppahocqmkoslhtvfiyn"
AI_MODEL_NAME = "Qwen/Qwen2.5-7B-Instruct"
AI_API_URL = "https://api.siliconflow.cn/v1/chat/completions"

@app.route('/')
def index():
    # 如果用户已登录，直接跳转到聊天页面
    if 'user' in session:
        return redirect(url_for('chat'))
    return render_template('login.html', servers=config['servers'])


@app.route('/chat')
def chat():
    # 检查用户是否登录
    if 'user' not in session:
        return redirect(url_for('index', error='请先登录'))
    
    user = session['user']
    server = request.args.get('server', config['servers'][0]['url'])
    return render_template('chat.html', nickname=user['nickname'], server=server)

@app.route('/api/check_nickname', methods=['POST'])
def check_nickname():
    nickname = request.json.get('nickname')
    # 检查是否在在线用户中
    if nickname in online_users.values():
        return jsonify({'available': False})
    # 检查是否在数据库中已存在
    if get_user_by_nickname(nickname):
        return jsonify({'available': False})
    return jsonify({'available': True})

@app.route('/api/get_servers')
def get_servers():
    return jsonify(config['servers'])

@socketio.on('connect')
def handle_connect():
    print(f"客户端连接: {request.sid}")

# 用户管理
def manage_user(nickname, action):
    room = 'main_room'  # 默认房间
    
    if action == 'join':
        if room not in room_users:
            room_users[room] = []
        room_users[room].append(nickname)
        
        # 通知其他用户
        users = list(room_users[room])
        emit('user_joined', {
            'nickname': nickname,
            'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'online_count': len(users),
            'online_users': users
        }, room=room)
        
        print(f"用户加入: {nickname}")
        return users
    
    elif action == 'leave':
        if room in room_users and nickname in room_users[room]:
            room_users[room].remove(nickname)
            users = list(room_users[room])
            # 广播用户离开消息，包含更新后的在线用户列表
            emit('user_left', {
                'nickname': nickname,
                'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                'online_count': len(users),
                'online_users': users
            }, room=room)
            # 如果房间为空，删除房间
            if not room_users[room]:
                del room_users[room]
        print(f"用户离开: {nickname}")
        return []

@socketio.on('disconnect')
def handle_disconnect():
    if request.sid in online_users:
        nickname = online_users[request.sid]
        del online_users[request.sid]
        # 从房间中移除用户并广播离开消息
        manage_user(nickname, 'leave')
        # 如果session中还有用户信息，不清除session，允许重新连接

@socketio.on('join_room')
def handle_join_room(data):
    # 从session中获取用户信息
    if 'user' not in session:
        emit('join_error', {'message': '请先登录'})
        return
    
    user = session['user']
    nickname = user['nickname']
    room = 'main_room'  # 默认主房间
    
    # 检查昵称是否已存在
    if request.sid not in online_users and nickname in online_users.values():
        emit('join_error', {'message': '昵称已被使用'})
        return
    
    # 记录用户信息
    online_users[request.sid] = nickname
    
    # 加入房间
    join_room(room)
    
    # 使用用户管理函数处理加入逻辑
    users = manage_user(nickname, 'join')
    
    # 发送成功加入消息
    emit('join_success', {
        'nickname': nickname,
        'online_users': users,
        'online_count': len(users),
        'user_info': user
    })
    
    print(f"用户加入: {nickname}, 房间: {room}")

@socketio.on('send_message')
def handle_message(data):
    nickname = data['nickname']
    message = data['message']
    room = 'main_room'
    
    # 检查@命令
    if message.startswith('@电影'):
        # 电影播放命令处理
        movie_url = message[3:].strip()
        # 使用解析地址对URL进行解析
        parsed_url = f"https://jx.m3u8.tv/jiexi/?url={movie_url}"
        emit('new_message', {
            'type': 'movie',
            'nickname': nickname,
            'message': parsed_url,
            'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        }, room=room)
    elif message.startswith('@川小农'):
        # AI聊天命令处理
        ai_query = message[4:].strip()
        if ai_query:
            # 显示用户提问
            emit('new_message', {
                'type': 'text',
                'nickname': nickname,
                'message': message,
                'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            }, room=room)
            
            # 调用AI接口获取回复
            ai_response = get_ai_response(ai_query)
            
            # 显示AI回复
            emit('new_message', {
                'type': 'ai',
                'nickname': '川小农',
                'message': ai_response,
                'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            }, room=room)
    elif message.startswith('@天气'):
        # 天气查询命令处理
        city = message[3:].strip()
        if city:
            # 显示用户查询
            emit('new_message', {
                'type': 'text',
                'nickname': nickname,
                'message': message,
                'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            }, room=room)
            
            # 调用天气API获取天气信息
            weather_info = get_weather_info(city)
            
            # 发送天气系统消息
            emit('new_message', {
                'type': 'weather',
                'nickname': '系统',
                'message': weather_info['message'],
                'weather_type': weather_info['weather_type'],
                'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            }, room=room)
    
    # 音乐搜索
    elif message.startswith('@听音乐'):
        music_name = message[4:].strip()
        if music_name:
            # 显示用户查询
            emit('new_message', {
                'type': 'text',
                'nickname': nickname,
                'message': message,
                'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            }, room=room)
            
            # 调用音乐API获取音乐信息
            music_result = get_music_info(music_name)
            
            if music_result['success']:
                # 发送音乐消息
                emit('new_message', {
                    'type': 'music',
                    'nickname': '系统',
                    'song': music_result['song'],
                    'singer': music_result['singer'],
                    'image': music_result['image'],
                    'url': music_result['url'],
                    'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                }, room=room)
            else:
                # 发送错误消息
                emit('new_message', {
                    'type': 'text',
                    'nickname': '系统',
                    'message': music_result['message'],
                    'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                }, room=room)
        else:
            # 提示用户输入音乐名
            emit('new_message', {
                'type': 'text',
                'nickname': '系统',
                'message': '请使用@听音乐+音乐名的格式搜索音乐，例如：@听音乐我用什么把你留住',
                'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            }, room=room)
    # 新闻查询
    elif message.startswith('@查新闻'):
        # 显示用户查询
        emit('new_message', {
            'type': 'text',
            'nickname': nickname,
            'message': message,
            'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        }, room=room)
        
        # 调用新闻API获取新闻信息
        news_result = get_news_info()
        
        if news_result['success']:
            # 发送新闻消息
            emit('new_message', {
                'type': 'news',
                'nickname': '系统',
                'news': news_result['news'],
                'video_url': news_result['video_url'],
                'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            }, room=room)
        else:
            # 发送错误消息
            emit('new_message', {
                'type': 'text',
                'nickname': '系统',
                'message': news_result['message'],
                'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            }, room=room)
    else:
        # 普通消息
        emit('new_message', {
            'type': 'text',
            'nickname': nickname,
            'message': message,
            'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        }, room=room)

def get_ai_response(query):
    try:
        headers = {
            'Content-Type': 'application/json',
            'Authorization': f'Bearer {AI_API_KEY}'
        }
        data = {
            'model': AI_MODEL_NAME,
            'messages': [{'role': 'user', 'content': query}]
        }
        response = requests.post(AI_API_URL, headers=headers, json=data, timeout=30)
        response_data = response.json()
        return response_data['choices'][0]['message']['content']
    except Exception as e:
        print(f"AI请求失败: {e}")
        return f"抱歉，AI服务暂时不可用，请稍后再试。错误：{str(e)}"

def get_music_info(music_name):
    try:
        url = "https://v2.xxapi.cn/api/kugousearch"
        params = {
            'music': music_name
        }
        headers = {
            'User-Agent': 'xiaoxiaoapi/1.0.0'
        }
        response = requests.get(url, params=params, headers=headers, timeout=10)
        response_data = response.json()
        
        if response_data['code'] == 200 and len(response_data['data']) > 0:
            # 返回第一首歌曲的信息
            music_data = response_data['data'][0]
            return {
                'success': True,
                'song': music_data.get('song', ''),
                'singer': music_data.get('singer', ''),
                'image': music_data.get('image', ''),
                'url': music_data.get('url', '')
            }
        else:
            return {
                'success': False,
                'message': f"未找到音乐'{music_name}'，错误原因：{response_data.get('msg', '未知错误')}"
            }
    except Exception as e:
        print(f"音乐查询失败: {e}")
        return {
            'success': False,
            'message': f"音乐搜索服务暂时不可用，请稍后再试。错误：{str(e)}"
        }

def get_news_info():
    try:
        url = "https://v2.xxapi.cn/api/weibohot"
        headers = {
            'User-Agent': 'xiaoxiaoapi/1.0.0'
        }
        response = requests.get(url, headers=headers, timeout=10)
        response_data = response.json()
        
        if response_data['code'] == 200 and 'data' in response_data and response_data['data']:
            # 处理返回的新闻数据
            news_list = []
            for item in response_data['data'][:10]:  # 只取前10条
                news_item = {
                    'title': item.get('title', ''),
                    'hot': item.get('hot', ''),
                    'url': item.get('url', ''),
                    'image': item.get('image', '')  # 如果有图片URL
                }
                # 生成随机图片URL作为备用
                if not news_item['image']:
                    # 使用随机图片作为备用
                    news_item['image'] = f"https://picsum.photos/200/120?random={hash(news_item['title']) % 1000}"
                news_list.append(news_item)
            
            return {
                'success': True,
                'news': news_list,
                'video_url': f"https://v2.xxapi.cn/api/60snews?random={datetime.now().timestamp()}"  # 60秒新闻视频URL
            }
        else:
            return {
                'success': False,
                'message': f"新闻获取失败，错误原因：{response_data.get('msg', '未知错误')}"
            }
    except Exception as e:
        print(f"新闻查询失败: {e}")
        # 生成模拟数据作为备用
        mock_news = [
            {"title": "国务院发布重要通知，涉及民生保障", "hot": "240.5万", "image": "https://picsum.photos/200/120?random=1"},
            {"title": "新科技突破：国产芯片取得重大进展", "hot": "189.2万", "image": "https://picsum.photos/200/120?random=2"},
            {"title": "国际体育赛事即将开幕，中国队蓄势待发", "hot": "156.8万", "image": "https://picsum.photos/200/120?random=3"},
            {"title": "医疗新发现：研究人员找到治疗新思路", "hot": "134.5万", "image": "https://picsum.photos/200/120?random=4"},
            {"title": "教育改革新政策出台，学生负担将减轻", "hot": "123.9万", "image": "https://picsum.photos/200/120?random=5"},
            {"title": "环保行动：多地开展植树造林活动", "hot": "110.3万", "image": "https://picsum.photos/200/120?random=6"},
            {"title": "经济数据公布，第三季度增长超预期", "hot": "105.6万", "image": "https://picsum.photos/200/120?random=7"},
            {"title": "文化节开幕，展示传统文化魅力", "hot": "98.7万", "image": "https://picsum.photos/200/120?random=8"},
            {"title": "交通出行新规定实施，影响出行方式", "hot": "92.4万", "image": "https://picsum.photos/200/120?random=9"},
            {"title": "旅游旺季到来，热门景点迎来客流高峰", "hot": "87.1万", "image": "https://picsum.photos/200/120?random=10"}
        ]
        return {
            'success': True,
            'news': mock_news,
            'video_url': "https://v2.xxapi.cn/api/60snews"  # 模拟视频URL
        }

# 用户登录路由
@app.route('/login', methods=['POST'])
def login():
    username = request.form.get('username')
    password = request.form.get('password')
    server = request.form.get('server')
    
    # 验证用户
    success, result = verify_user(username, password)
    
    if success:
        # 登录成功，保存用户信息到session
        session['user'] = result
        # 跳转到聊天页面
        return redirect(url_for('chat', server=server))
    else:
        # 登录失败，返回错误信息
        return render_template('login.html', servers=config['servers'], error=result)

# 用户注册路由
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'GET':
        return render_template('register.html', servers=config['servers'])
    
    # 处理注册表单提交
    username = request.form.get('username')
    password = request.form.get('password')
    confirm_password = request.form.get('confirm_password')
    nickname = request.form.get('nickname')
    
    # 验证输入
    if not all([username, password, confirm_password, nickname]):
        return render_template('register.html', servers=config['servers'], error='请填写所有字段')
    
    if password != confirm_password:
        return render_template('register.html', servers=config['servers'], error='两次输入的密码不一致')
    
    # 注册用户
    success, result = register_user(username, password, nickname)
    
    if success:
        # 注册成功，重定向到登录页面
        return redirect(url_for('index', message='注册成功，请登录'))
    else:
        # 注册失败，返回错误信息
        return render_template('register.html', servers=config['servers'], error=result)

# 用户登出路由
@app.route('/logout')
def logout():
    # 清除session
    session.pop('user', None)
    # 重定向到登录页面
    return redirect(url_for('index'))

def get_weather_info(city):
    try:
        url = f"https://v2.xxapi.cn/api/weather"
        params = {
            'city': city,
            'key': '65f3df07d8d84953'
        }
        headers = {
            'User-Agent': 'xiaoxiaoapi/1.0.0'
        }
        response = requests.get(url, params=params, headers=headers, timeout=10)
        response_data = response.json()
        
        if response_data['code'] == 200:
            # 获取今日天气信息
            today_weather = response_data['data']['data'][0]
            city_name = response_data['data']['city']
            weather_type = today_weather['weather']
            temperature = today_weather['temperature']
            wind = today_weather['wind']
            air_quality = today_weather['air_quality']
            
            # 构建天气消息
            weather_message = f"系统通知：{city_name}今日天气 {weather_type}，温度 {temperature}，{wind}，空气质量 {air_quality}"
            
            # 分析天气类型，根据关键词确定天气类别
            analyzed_weather_type = 'normal'
            weather_type_lower = weather_type.lower()
            
            if '晴' in weather_type:
                analyzed_weather_type = '晴'
            elif '雨' in weather_type:
                analyzed_weather_type = '雨'
            elif '多云' in weather_type:
                analyzed_weather_type = '多云'
            elif '雪' in weather_type:
                analyzed_weather_type = '雪'
            elif '阴' in weather_type:
                analyzed_weather_type = '阴'
            
            # 返回消息和分析后的天气类型
            return {
                'message': weather_message,
                'weather_type': analyzed_weather_type
            }
        else:
            return {
                'message': f"系统通知：未查询到{city}的天气信息，错误原因：{response_data.get('msg', '未知错误')}",
                'weather_type': 'normal'
            }
    except Exception as e:
        print(f"天气查询失败: {e}")
        # 模拟天气数据作为备用
        return {
            'message': f"系统通知：{city}今日天气晴，温度 15-25℃，微风，空气质量良（API调用失败，显示模拟数据）",
            'weather_type': '晴'
        }

if __name__ == '__main__':
    socketio.run(app, host='0.0.0.0', port=5000, debug=True)