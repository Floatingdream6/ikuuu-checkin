import os
import requests

def send_showdoc_notification(title: str, content: str):
    """
    通过 ShowDoc 推送服务发送消息
    :param title: 消息标题
    :param content: 消息正文（支持 Markdown）
    """
    push_key = os.environ.get("SHOWDOC_PUSH_KEY")
    if not push_key:
        print("未设置 SHOWDOC_PUSH_KEY 环境变量，跳过 ShowDoc 推送。")
        return

    push_url = f"https://push.showdoc.com.cn/server/api/push/{push_key}"
    params = {
        "title": title,
        "content": content
    }

    try:
        # ShowDoc 推送支持 GET，使用 GET 请求兼容性更好
        resp = requests.get(push_url, params=params, timeout=15)
        resp.raise_for_status()
        print("ShowDoc 推送成功。")
    except Exception as e:
        print(f"ShowDoc 推送失败: {e}")
# ================= 关键的一行 =================
# 为了适配 check.py 里的 from notify import send
send = send_showdoc_notification 
