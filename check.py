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
    """将字节转换为易读的格式"""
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
        self.email = self._extract_email_from_cookie()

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
        """获取流量数据（API优先，网页兜底）"""
        traffic_info = {"used": "0 MB", "total": "0 MB", "rest": "0 MB"}
        # 尝试多个常见的用户信息 API 路径
        api_paths = ["/api/v1/user/info", "/api/user/info", "/user/info"]
        
        for path in api_paths:
            try:
                info_url = f"{self.base_url}{path}"
                headers = {'X-Requested-With': 'XMLHttpRequest'}
                resp = self.session.get(info_url, headers=headers, timeout=10)
                
                if resp.status_code == 200:
                    data = resp.json()
                    if "data" in data:
                        user_data = data["data"]
                        used_bytes = user_data.get("upload", 0) + user_data.get("download", 0)
                        total_bytes = user_data.get("transfer_enable", 0)
                        traffic_info["used"] = format_bytes(used_bytes)
                        traffic_info["total"] = format_bytes(total_bytes)
                        return traffic_info # 成功获取到，直接返回
            except Exception:
                continue # 如果失败，尝试下一个路径
                
        # API获取失败，尝试爬取网页（原版逻辑兜底）
        try:
            resp = self.session.get(self.user_url, timeout=15)
            if resp.status_code == 200:
                html = resp.text

                # 1. 匹配“剩余流量”
                patterns_rest = [
                    r'剩余流量[\s\S]*?class=["\']counter["\']>([\d\.]+)\s*([KMGT]?B)',
                    r'剩余流量[\s\S]*?(\d+(?:\.\d+)?\s*[KMGT]?B)',
                    r'(\d+(?:\.\d+)?\s*[KMGT]?B)[\s\S]*?剩余流量'
                ]
                rest_val = ""
                for p in patterns_rest:
                    m = re.search(p, html, re.I)
                    if m:
                        rest_val = "".join(m.groups()).strip()
                        break

                # 2. 匹配“今日已用”或“总流量”
                patterns_today = [
                    r'今日已用[:：\s]*([\d\.]+\s*[KMGT]?B)',
                    r'已用流量[:：\s]*([\d\.]+\s*[KMGT]?B)'
                ]
                used_val = ""
                for p in patterns_today:
                    m = re.search(p, html, re.I)
                    if m:
                        used_val = m.group(1).strip()
                        break

                if rest_val:
                    traffic_info["rest"] = rest_val
                    traffic_info["used"] = used_val if used_val else "未知已用"
                    traffic_info["total"] = rest_val 
        except Exception as e:
            print(f"  ⚠️ 抓取网页流量失败: {e}")
            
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
        # 1. 准备时间
        start_time_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        start_timestamp = time.time()
        
        print(f"[{self.index:02d}] 账号： {self.email} 开始执行（Cookie登录）")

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

        # 3. 获取最新流量
        traffic = self.fetch_user_traffic()
        cost_time = round(time.time() - start_timestamp, 2)
        end_time_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        # 4. 拼装格式化的消息
        if is_success:
            # 如果抓到了真实的 rest，优先显示 rest
            traffic_display = f"剩余 {traffic['rest']}" if traffic['rest'] != "0 MB" else f"已用 {traffic['used']} / 总量 {traffic['total']}"

            detail_msg = (
                f"{start_time_str} 账号： {self.email} 开始执行（Cookie登录）\n\n"
                f"{end_time_str} 账号： {self.email} 个人签到任务: {check_status}\n\n"
                f"{end_time_str} 账号： {self.email} 执行完毕,耗时 {cost_time} 秒\n\n"
                f"{end_time_str} 账号： {self.email} 个人容量： ⬆️ {traffic_display}"
            )
            print(f"  ✅ {check_status} | {traffic_display}")
        else:
            detail_msg = f"{start_time_str} 账号： {self.email} -> ❌ {check_status}"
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

    start_delay_max = int(config.get("start_random_delay_max", 0))
    if start_delay_max > 0:
        delay = random.randint(5, start_delay_max)
        print(f"🎲 启动随机休眠: {delay} 秒...")
        time.sleep(delay)

    success_count = 0
    total_count = len(accounts)
    summary_lines = []
    total_rewards = []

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
        # 智能判断推送标题
        if success_count == 0:
            final_title = "❌ ikuuu 签到失败"
        elif success_count == total_count:
            if total_rewards:
                final_title = f"☁️ 签到成功！{' + '.join(total_rewards)}"
            else:
                final_title = "☁️ 今日已全部签到"
        else:
            final_title = f"⚠️ ikuuu 签到完成 ({success_count}/{total_count})"
            
        notify_user(final_title, summary_content)


if __name__ == "__main__":
    main()
