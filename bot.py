#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os, re, json, logging, threading
from http.server import HTTPServer, BaseHTTPRequestHandler
import urllib.request, urllib.parse

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
ADMIN_ID  = os.environ.get("ADMIN_ID", "")
API = f"https://api.telegram.org/bot{BOT_TOKEN}"

with open("quiz_app.html", "r", encoding="utf-8") as f:
    BASE_HTML = f.read()

current_password = "0001"
current_version  = "1.0"
version_counter  = 1
user_state = {}

def bump_version():
    global current_version, version_counter
    version_counter += 1
    current_version = f"1.{version_counter}"

def build_html():
    html = BASE_HTML
    html = re.sub(r'localStorage\.getItem\("quiz_pass"\) \|\| "[^"]*"',
                  f'localStorage.getItem("quiz_pass") || "{current_password}"', html)
    html = re.sub(r'const CURRENT_VERSION = "[^"]*"',
                  f'const CURRENT_VERSION = "{current_version}"', html)
    return html

def send(chat_id, text):
    params = urllib.parse.urlencode({"chat_id": chat_id, "text": text, "parse_mode": "HTML"}).encode()
    try:
        urllib.request.urlopen(urllib.request.Request(f"{API}/sendMessage", data=params), timeout=10)
    except Exception as e:
        logger.error(f"send error: {e}")

def send_file(chat_id, html_content, filename, caption):
    boundary = "----Boundary7MA4YW"
    file_data = html_content.encode("utf-8")
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"chat_id\"\r\n\r\n{chat_id}\r\n"
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"caption\"\r\n\r\n{caption}\r\n"
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"document\"; filename=\"{filename}\"\r\nContent-Type: text/html\r\n\r\n"
            ).encode("utf-8") + file_data + f"\r\n--{boundary}--\r\n".encode("utf-8")
    try:
        req = urllib.request.Request(f"{API}/sendDocument", data=body,
              headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
        urllib.request.urlopen(req, timeout=30)
    except Exception as e:
        logger.error(f"send_file error: {e}")
        send(chat_id, "حدث خطأ في إرسال الملف، حاول مجدداً.")

def is_admin(chat_id):
    return str(chat_id) == str(ADMIN_ID)

def get_updates(offset=0):
    try:
        resp = urllib.request.urlopen(f"{API}/getUpdates?timeout=30&offset={offset}", timeout=35)
        return json.loads(resp.read().decode())
    except:
        return {"ok": False, "result": []}

HELP = """🤖 <b>بوت بنك الأسئلة</b>

/getapp - احصل على التطبيق
/changepass - تغيير كلمة المرور
/addq - إضافة سؤال جديد
/status - عرض الحالة
/help - المساعدة"""

def handle(msg):
    global current_password, BASE_HTML
    cid = msg["chat"]["id"]
    text = msg.get("text", "").strip()
    if not text: return

    if text == "/start":
        send(cid, (f"👋 أهلاً يا حمزة!\n{HELP}") if is_admin(cid) else "🔒 هذا البوت خاص بالمشرف.")
        return
    if text == "/help" and is_admin(cid):
        send(cid, HELP); return

    if not is_admin(cid):
        send(cid, "🔒 هذا البوت خاص بالمشرف."); return

    if text == "/status":
        send(cid, f"📊 <b>الحالة:</b>\n🔑 كلمة المرور: <code>{current_password}</code>\n📌 الإصدار: <code>{current_version}</code>")
        return

    if text == "/getapp":
        send(cid, "⏳ جاري تجهيز التطبيق...")
        send_file(cid, build_html(), f"بنك_الاسئلة_v{current_version}.html",
                  f"📚 بنك الأسئلة - الإصدار {current_version}\n🔑 كلمة المرور: {current_password}\n⬇️ حمّل الملف وافتحه من المتصفح")
        return

    if text == "/changepass":
        user_state[cid] = "waiting_pass"
        send(cid, f"🔑 كلمة المرور الحالية: <code>{current_password}</code>\n\nأرسل كلمة المرور الجديدة:")
        return

    if text == "/addq":
        user_state[cid] = "waiting_section"
        send(cid, "➕ اختر القسم:\n1️⃣ البناء الضوئي\n2️⃣ التنفس الخلوي\n3️⃣ من الجين إلى البروتين\n\nأرسل 1 أو 2 أو 3:")
        return

    state = user_state.get(cid)

    if state == "waiting_pass":
        if len(text) < 2:
            send(cid, "❌ كلمة المرور قصيرة جداً!"); return
        old = current_password
        current_password = text
        bump_version()
        user_state.pop(cid, None)
        send(cid, f"✅ تم تغيير كلمة المرور!\nالقديمة: <code>{old}</code>\nالجديدة: <code>{current_password}</code>\nالإصدار: <code>{current_version}</code>\n\nأرسل /getapp للحصول على النسخة الجديدة.")
        return

    if state == "waiting_section":
        secs = {"1":"البناء الضوئي","2":"التنفس الخلوي","3":"من الجين إلى البروتين"}
        if text not in secs:
            send(cid, "❌ أرسل 1 أو 2 أو 3 فقط."); return
        user_state[cid] = {"step":"waiting_question","section":secs[text]}
        send(cid, f"✅ القسم: <b>{secs[text]}</b>\n\nأرسل نص السؤال:")
        return

    if isinstance(state, dict) and state.get("step") == "waiting_question":
        state["question"] = text; state["step"] = "waiting_options"
        user_state[cid] = state
        send(cid, "✅ تم حفظ السؤال.\n\nأرسل الخيارات الأربعة، كل خيار في سطر:\n\nمثال:\nالخيار الأول\nالخيار الثاني\nالخيار الثالث\nالخيار الرابع")
        return

    if isinstance(state, dict) and state.get("step") == "waiting_options":
        opts = [o.strip() for o in text.split("\n") if o.strip()]
        if len(opts) != 4:
            send(cid, f"❌ يجب 4 خيارات، أرسلت {len(opts)}. حاول مجدداً."); return
        state["options"] = opts; state["step"] = "waiting_answer"
        user_state[cid] = state
        send(cid, f"✅ الخيارات:\n1️⃣ {opts[0]}\n2️⃣ {opts[1]}\n3️⃣ {opts[2]}\n4️⃣ {opts[3]}\n\nأرسل رقم الإجابة الصحيحة:")
        return

    if isinstance(state, dict) and state.get("step") == "waiting_answer":
        if text not in ["1","2","3","4"]:
            send(cid, "❌ أرسل 1 أو 2 أو 3 أو 4 فقط."); return
        ans = int(text)-1; state["answer"] = ans; state["step"] = "confirm"
        user_state[cid] = state
        opts = state["options"]; L = ["أ","ب","ج","د"]
        opts_txt = "\n".join([f"{'✅' if i==ans else L[i]}) {opts[i]}" for i in range(4)])
        send(cid, f"📋 <b>مراجعة:</b>\nالقسم: {state['section']}\nالسؤال: {state['question']}\n\n{opts_txt}\n\nأرسل <b>نعم</b> للتأكيد أو <b>لا</b> للإلغاء")
        return

    if isinstance(state, dict) and state.get("step") == "confirm":
        if text.lower() in ["نعم","yes","ايه","آه","اه"]:
            sec = state["section"]; q = state["question"].replace('"','\\"')
            opts = [o.replace('"','\\"') for o in state["options"]]
            ans = state["answer"]
            last_n = len(re.findall(r'\{n:\d+,', BASE_HTML))
            new_n = last_n + 1
            opts_js = '","'.join(opts)
            new_q = f'  {{n:{new_n},s:"{sec}",q:"{q}",o:["{opts_js}"],a:{ans}}},\n'
            BASE_HTML = BASE_HTML.replace('];\nconst S = {}', new_q + '];\nconst S = {}')
            bump_version()
            user_state.pop(cid, None)
            send(cid, f"✅ تمت إضافة السؤال رقم {new_n}!\nالإصدار: <code>{current_version}</code>\n\nأرسل /getapp للحصول على النسخة المحدثة.")
        else:
            user_state.pop(cid, None)
            send(cid, "❌ تم إلغاء إضافة السؤال.")
        return

    send(cid, "❓ أمر غير معروف. أرسل /help")

class Health(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200); self.end_headers(); self.wfile.write(b"OK")
    def log_message(self, *a): pass

def health():
    HTTPServer(("0.0.0.0", int(os.environ.get("PORT",10000))), Health).serve_forever()

if __name__ == "__main__":
    if not BOT_TOKEN or not ADMIN_ID:
        print("❌ BOT_TOKEN و ADMIN_ID مطلوبان!"); exit(1)
    threading.Thread(target=health, daemon=True).start()
    logger.info("البوت يعمل...")
    offset = 0
    while True:
        try:
            data = get_updates(offset)
            if data.get("ok"):
                for u in data["result"]:
                    offset = u["update_id"] + 1
                    if "message" in u:
                        try: handle(u["message"])
                        except Exception as e: logger.error(f"handle error: {e}")
        except Exception as e:
            logger.error(f"loop error: {e}")
