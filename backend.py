"""
后端API服务 - 代理Coze API调用
避免在前端暴露API Token
"""

from flask import Flask, request, jsonify
from flask_cors import CORS
import os
import logging

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

app = Flask(__name__)
CORS(app)  # 允许跨域请求

# Coze API配置
COZE_API_URL = 'https://4cc3hsbq6v.coze.site/stream_run'
COZE_API_TOKEN = os.getenv('COZE_API_TOKEN', 'your_coze_api_token')
COZE_PROJECT_ID = '7628543165548527631'

# 访问频率限制（可选）
MAX_REQUESTS_PER_MINUTE = 60
request_count = {}
import time


@app.route('/api/chat', methods=['POST'])
def chat():
    """
    聊天接口
    接收前端消息，调用Coze API，返回回复
    """
    try:
        # 检查请求频率（可选）
        ip = request.remote_addr
        current_time = time.time()

        # 清理过期记录
        if ip in request_count:
            request_count[ip] = [t for t in request_count[ip] if current_time - t < 60]

        # 检查是否超过限制
        if len(request_count.get(ip, [])) >= MAX_REQUESTS_PER_MINUTE:
            logger.warning(f"IP {ip} 超过请求频率限制")
            return jsonify({'error': '请求过于频繁，请稍后再试'}), 429

        # 记录请求时间
        if ip not in request_count:
            request_count[ip] = []
        request_count[ip].append(current_time)

        # 获取前端发送的消息
        data = request.json
        message = data.get('message', '')

        if not message:
            return jsonify({'error': '消息不能为空'}), 400

        logger.info(f"收到消息: {message}")

        # 调用Coze API
        import requests

        headers = {
            'Authorization': f'Bearer {COZE_API_TOKEN}',
            'Content-Type': 'application/json'
        }

        payload = {
            'project_id': COZE_PROJECT_ID,
            'input': {
                'query': message
            }
        }

        response = requests.post(COZE_API_URL, headers=headers, json=payload, stream=True, timeout=60)

        if response.status_code != 200:
            logger.error(f"Coze API 错误: {response.status_code} - {response.text}")
            return jsonify({'error': f'调用失败: {response.status_code}'}), 500

        # 解析流式响应
        full_response = ""
        for line in response.iter_lines():
            if line:
                line = line.decode('utf-8')
                if line.startswith('data:'):
                    try:
                        data = line[5:].strip()
                        if data == '[DONE]':
                            continue
                        json_data = eval(data)
                        event = json_data.get('event', '')
                        if event == 'message.delta':
                            content = json_data.get('data', {}).get('content', '')
                            full_response += content
                    except Exception as e:
                        logger.warning(f"解析响应失败: {e}")
                        continue

        logger.info(f"返回回复: {full_response[:100]}...")
        return jsonify({'reply': full_response})

    except Exception as e:
        logger.error(f"处理请求失败: {e}")
        return jsonify({'error': f'服务错误: {str(e)}'}), 500


@app.route('/health', methods=['GET'])
def health():
    """健康检查接口"""
    return jsonify({'status': 'ok'})


if __name__ == '__main__':
    port = int(os.getenv('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=True)