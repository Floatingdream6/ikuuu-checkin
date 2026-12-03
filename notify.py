import os
import requests

def send(title, content):
    # 优先从环境变量读取 SERVER_CHAN_KEY，如果没有，尝试读取 SC_KEY
    sckey = os.environ.get("SERVER_CHAN_KEY") or os.environ.get("SC_KEY")
    
    if not sckey:
        print("⚠️ 未配置 Server酱 的 SendKey，跳过推送。")
        return

    url = f"https://sctapi.ftqq.com/{sckey}.send"
    data = {
        "title": title,
        "desp": content
    }
    
    try:
        res = requests.post(url, data=data, timeout=10)
        if res.status_code == 200 and '"code":0' in res.text:
            print("✅ Server酱 微信推送成功！")
        else:
            print(f"❌ Server酱 推送失败，返回内容: {res.text}")
    except Exception as e:
        print(f"❌ Server酱 推送发生异常: {e}")
