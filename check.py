#!/usr/bin/python3
# -*- coding: utf-8 -*-
"""
cron: 0 21 * * *
new Env('ikuuu签到')
"""

import os
import sys
import requests
import json
import re
import random
import time
from urllib.parse import unquote
from datetime import datetime

# ---------------- 统一通知模块加载 ----------------
hadsend = False
send = None
try:
    from notify import send
    hadsend = True
    print("✅ 已加载notify.py通知模块")
except ImportError:
    print("⚠️  未加载通知模块，跳过通知功能")


def notify_user(title, content):
    """统一通知发送"""
    if hadsend:
        try:
            send(title, content)
            print(f"✅ 通知发送完成: {title}")
        except Exception as e:
            print(f"❌ 通知发送失败: {e}")
    else:
        print(f"📢 {title}\n📄 {content}")


def get_base_dir():
    return os.path.dirname(os.path.abspath(__file__))


def load_config():
    """读取全局配置"""
    config_path = os.path.join(get_base_dir(), "config.json")
    default_config = {
        "base_url": os.getenv("IKUUU_BASE_URL", "https://ikuuu.top"),
        "interval_min": 2,
        "interval_max": 5
    }

    if os.path.exists(config_path):
        try:
            with open(config_path, "r", encoding="utf-8") as f:
                file_config = json.load(f)
                if isinstance(file_config, dict):
                    default_config.update(file_config)
            print(f"📁 已加载网站配置: {config_path}")
        except Exception as e:
            print(f"⚠️ 读取 config.json 失败: {e}")

    default_config["base_url"] = default_config["base_url"].rstrip("/")
    return default_config


def load_accounts():
    """读取 accounts.json 或环境变量 IKUUU_ACCOUNTS"""
    accounts_path = os.path.join(get_base_dir(), "accounts.json")
    raw_cookies = []

    if os.path.exists(accounts_path):
        try:
            with open(accounts_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list):
                    raw_cookies = data
                elif isinstance(data, dict) and "accounts" in data:
                    raw_cookies = data["accounts"]
            print(f"📁 已加载账号配置: {accounts_path}")
        except Exception as e:
            print(f"⚠️ 读取 accounts.json 失败: {e}")

    if not raw_cookies and os.getenv("IKUUU_ACCOUNTS"):
        try:
            data = json.loads(os.getenv("IKUUU_ACCOUNTS"))
            if isinstance(data, list):
                raw_cookies = data
            elif isinstance(data, dict) and "accounts" in data:
                raw_cookies = data["accounts"]
            print("🌐 从环境变量 IKUUU_ACCOUNTS 加载账号凭证")
        except Exception as e:
            print(f"⚠️ 解析环境变量 IKUUU_ACCOUNTS 失败: {e}")

    valid_accounts = []
    idx = 1
    for item in raw_cookies:
        cookie_str = ""
        if isinstance(item, str) and item.strip():
            cookie_str = item.strip()
        elif isinstance(item, dict) and item.get("cookie"):
            cookie_str = item["cookie"].strip()

        if cookie_str:
            valid_accounts.append({
                "index": idx,
                "cookie": cookie_str
            })
            idx += 1

    return valid_accounts


def format_bytes(size):
    if not size: return "0 MB"
    power = 1024
    n = 0
    power_labels = {0: 'B', 1: 'KB', 2: 'MB', 3: 'GB', 4: 'TB'}
    while size >= power and n < 4:
        size /= power
        n += 1
    return f"{size:.2f}{power_labels[n]}"


class IkuuuCookieSigner:
    def __init__(self, cookie: str, base_url: str, index: int = 1):
        self.cookie = cookie.strip()
        self.base_url = base_url
        self.user_url = f"{self.base_url}/user"
        self.check_url = f"{self.base_url}/user/checkin"
        self.index = index
        
        self.session = requests.Session()
        self.session.trust_env = True
        self.session.headers.update({
            'origin': self.base_url,
            'referer': self.user_url,
            'user-agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8',
            'accept-language': 'zh-CN,zh;q=0.9,en;q=0.8',
            'cookie': self.cookie
        })

    def _extract_email_from_cookie(self):
        """从 Cookie 中提取并脱敏邮箱"""
        match = re.search(r'email=([^;]+)', self.cookie)
        if match:
            raw_email = unquote(match.group(1))
            return f"****{raw_email[-8:]}" if len(raw_email) >= 8 else f"****{raw_email[-4:]}"
        return "未知账号"

    def fetch_user_traffic(self):
        """通过 API 精准获取流量数据"""
        traffic_info = {"used": "0 MB", "total": "0 MB"}
        try:
            info_url = f"{self.base_url}/api/v1/user/info"
            resp = self.session.get(info_url, timeout=15)
            if resp.status_code == 200:
                data = resp.json()
                if "data" in data:
                    user_data = data["data"]
                    used_bytes = user_data.get("upload", 0) + user_data.get("download", 0)
                    total_bytes = user_data.get("transfer_enable", 0)
                    traffic_info["used"] = format_bytes(used_bytes)
                    traffic_info["total"] = format_bytes(total_bytes)
        except Exception as e:
            print(f"获取流量信息失败: {e}")
        return traffic_info

    def extract_reward(self, msg):
        patterns = [
            r'获得[了]?\s*(\d+(?:\.\d+)?\s*[KMGT]?B)',
            r'奖励[了]?\s*(\d+(?:\.\d+)?\s*[KMGT]?B)',
            r'增加[了]?\s*(\d+(?:\.\d+)?\s*[KMGT]?B)',
            r'(\d+(?:\.\d+)?\s*[KMGT]?B)',
        ]
        for pattern in patterns:
            match = re.search(pattern, msg, re.I)
            if match:
                return match.group(1).strip()
        return None

    def execute(self):
        # 1. 准备时间与账号信息
        start_time_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        start_timestamp = time.time()
        masked_email = self._extract_email_from_cookie()
        
        print(f"[{self.index:02d}] 账号： {masked_email} 开始执行（Cookie登录）")

        # 2. 签到请求
        post_headers = {
            'x-requested-with': 'XMLHttpRequest',
            'content-type': 'application/x-www-form-urlencoded; charset=UTF-8',
            'accept': 'application/json, text/plain, */*'
        }
        
        check_status = "失败"
        is_success = False
        reward_str = ""
        
        try:
            resp = self.session.post(url=self.check_url, headers=post_headers, timeout=15)
            if resp.status_code == 200:
                try:
                    result = resp.json()
                    msg = result.get('msg', '')
                    
                    if result.get('ret') == 1:
                        reward = self.extract_reward(msg)
                        if reward:
                            check_status = f"成功 (+{reward})"
                            reward_str = f"获得 {reward}"
                        else:
                            check_status = "成功"
                            reward_str = "成功"
                        is_success = True
                    elif "已经签到" in msg or "already" in msg.lower() or result.get('ret') == 0:
                        check_status = "今日已签"
                        reward_str = "今日已签"
                        is_success = True
                    else:
                        check_status = f"失败({msg})"
                except json.JSONDecodeError:
                    check_status = "Cookie失效"
            else:
                check_status = f"HTTP {resp.status_code}"
        except Exception as e:
            check_status = f"连接异常: {e}"

        # 3. 计算耗时并获取最新流量
        cost_time = round(time.time() - start_timestamp, 2)
        end_time_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        traffic = self.fetch_user_traffic()
        
        # 4. 拼装成详细格式
        if is_success:
            detail_msg = (
                f"{start_time_str} 账号： {masked_email} 开始执行（Cookie登录）\n\n"
                f"{end_time_str} 账号： {masked_email} 个人签到任务: {check_status}\n\n"
                f"{end_time_str} 账号： {masked_email} 执行完毕,耗时 {cost_time} 秒\n\n"
                f"{end_time_str} 账号： {masked_email} 个人容量： ⬆️ {traffic['used']}/{traffic['total']}"
            )
            print(f"  ✅ {check_status} | 剩余: {traffic['used']}/{traffic['total']}")
        else:
            detail_msg = f"{start_time_str} 账号： {masked_email} -> ❌ {check_status}"
            print(f"  ❌ {check_status}")

        return is_success, detail_msg, reward_str


def main():
    print(f"==== ikuuu 签到开始 - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} ====")

    config = load_config()
    accounts = load_accounts()

    if not accounts:
        print("❌ 未在 accounts.json 中找到任何有效 Cookie，退出运行")
        return

    base_url = config.get("base_url")
    interval_min = int(config.get("interval_min", 2))
    interval_max = int(config.get("interval_max", 5))

    print(f"🌐 站点地址: {base_url}")
    print(f"👥 共读取到 {len(accounts)} 个有效账号\n")

    # 启动前随机延时
    start_delay_max = int(config.get("start_random_delay_max", 0))
    if start_delay_max > 0:
        delay = random.randint(5, start_delay_max)
        print(f"🎲 启动随机休眠: {delay} 秒...")
        time.sleep(delay)

    success_count = 0
    total_count = len(accounts)
    summary_lines = []
    total_rewards = []

    # 账号遍历与休眠
    for index, acc in enumerate(accounts, start=1):
        if index > 1:
            delay = random.uniform(interval_min, interval_max)
            print(f"⏱️ 休眠 {delay:.1f} 秒处理下一账号...")
            time.sleep(delay)

        signer = IkuuuCookieSigner(
            cookie=acc["cookie"],
            base_url=base_url,
            index=index
        )
        
        # 获取详细结果
        is_success, detail_msg, reward_str = signer.execute()

        if is_success:
            success_count += 1
            if reward_str and reward_str != "今日已签":
                total_rewards.append(reward_str)
                
        summary_lines.append(detail_msg)

    # ================= 统一发送通知 =================
    print(f"\n==== 签到完成：成功 {success_count}/{total_count} ====")
    
    summary_content = "\n\n".join(summary_lines)
    
    if hadsend:
        # 根据获得的奖励动态生成标题
        if success_count == 0:
            final_title = "❌ ikuuu 签到失败"
        elif success_count == total_count:
            if total_rewards:
                # 如果有多个账号获得了不同奖励，合并显示
                reward_text = " + ".join(total_rewards)
                final_title = f"☁️ 签到成功！{reward_text}"
            else:
                final_title = "☁️ 今日已全部签到"
        else:
            final_title = f"⚠️ ikuuu 签到完成 ({success_count}/{total_count})"
            
        notify_user(final_title, summary_content)


if __name__ == "__main__":
    main()
