import telebot
from telebot import types
from flask import Flask, render_template_string, request, redirect, url_for
import sqlite3
import threading
import os  # مهم جداً للرفع على الإنترنت

# --- الإعدادات (التوكن والآيدي الخاص بك) ---
API_TOKEN = '8222070726:AAFhpQMVdJfI8oapoZM55eJUbcdWPJ1L_ZM'
ADMIN_ID = 6985307484  
bot = telebot.TeleBot(API_TOKEN)
app = Flask(__name__)

# --- 1. قاعدة البيانات (تم تعديل المسار ليعمل على أي سيرفر) ---
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, 'market.db')

def init_db():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS products 
                 (id INTEGER PRIMARY KEY AUTOINCREMENT, 
                  seller_id INTEGER, seller_name TEXT, phone TEXT, 
                  product_name TEXT, details TEXT, image_url TEXT, 
                  status TEXT, is_promoted INTEGER DEFAULT 0, likes INTEGER DEFAULT 0)''')
    conn.commit()
    conn.close()

# --- 2. واجهة الموقع (نفس التصميم الاحترافي) ---
HTML_TEMPLATE = '''
<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>سوقنا الكبير</title>
    <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css">
    <style>
        body { background-color: #f8f9fa; font-family: sans-serif; }
        .product-card { border-radius: 15px; box-shadow: 0 4px 10px rgba(0,0,0,0.1); margin-bottom: 20px; transition: 0.3s; }
        .product-card:hover { transform: scale(1.02); }
        .promoted { border: 3px solid #ffc107; background: #fffdf2; }
        .img-container img { width: 100%; height: 200px; object-fit: cover; border-radius: 15px 15px 0 0; }
    </style>
</head>
<body>
    <nav class="navbar navbar-dark bg-dark p-3 shadow-sm">
        <div class="container text-center text-white w-100"><h3>🛍️ متجري الإلكتروني</h3></div>
    </nav>
    <div class="container mt-4">
        <div class="row">
            {% for p in products %}
            <div class="col-6 col-md-4">
                <div class="card product-card {{ 'promoted' if p[8] == 1 }}">
                    <div class="img-container"><img src="{{ p[6] }}"></div>
                    <div class="card-body p-2 text-center">
                        <h6 class="fw-bold">{{ p[4] }}</h6>
                        <a href="tel:{{ p[3] }}" class="btn btn-sm btn-success w-100 rounded-pill">📞 اتصال</a>
                    </div>
                </div>
            </div>
            {% endfor %}
        </div>
    </div>
</body>
</html>
'''

@app.route('/')
def home():
    conn = sqlite3.connect(DB_PATH)
    products = conn.execute("SELECT * FROM products WHERE status='approved' ORDER BY is_promoted DESC, id DESC").fetchall()
    conn.close()
    return render_template_string(HTML_TEMPLATE, products=products)

# --- 3. نظام البوت (البائعين والمدير) ---
user_data = {}

@bot.message_handler(commands=['start'])
def start(message):
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    markup.add("➕ إضافة منتج جديد", "📦 إدارة منتجاتي")
    bot.send_message(message.chat.id, "أهلاً بك! اختر ما تريد القيام به:", reply_markup=markup)

@bot.message_handler(func=lambda m: m.text == "➕ إضافة منتج جديد")
def add_product(message):
    bot.send_message(message.chat.id, "أرسل اسم المنتج:")
    user_data[message.chat.id] = {'step': 'p_name'}

@bot.message_handler(func=lambda m: m.chat.id in user_data and user_data[m.chat.id].get('step') != 'photo')
def handle_inputs(message):
    cid = message.chat.id
    step = user_data[cid]['step']
    if step == 'p_name':
        user_data[cid]['p_name'] = message.text
        user_data[cid]['step'] = 'phone'
        bot.send_message(cid, "أرسل رقم الهاتف للتواصل:")
    elif step == 'phone':
        user_data[cid]['phone'] = message.text
        user_data[cid]['step'] = 'photo'
        bot.send_message(cid, "أرسل صورة المنتج:")

@bot.message_handler(content_types=['photo'])
def handle_photo(message):
    cid = message.chat.id
    if cid not in user_data or user_data[cid].get('step') != 'photo': return
    file_id = message.photo[-1].file_id
    file_info = bot.get_file(file_id)
    img_url = f"https://api.telegram.org/file/bot{API_TOKEN}/{file_info.file_path}"
    
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("INSERT INTO products (seller_id, seller_name, phone, product_name, details, image_url, status) VALUES (?,?,?,?,?,?,?)",
              (cid, message.from_user.first_name, user_data[cid]['phone'], user_data[cid]['p_name'], "", img_url, 'pending'))
    p_id = c.lastrow_id
    conn.commit()
    conn.close()

    bot.send_message(cid, "✅ تم إرسال منتجك للمراجعة.")
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("✅ موافقة", callback_data=f"ok_{p_id}"),
               types.InlineKeyboardButton("🔥 ترويج", callback_data=f"pro_{p_id}"),
               types.InlineKeyboardButton("❌ رفض", callback_data=f"del_{p_id}"))
    bot.send_photo(ADMIN_ID, file_id, caption=f"منتج جديد من {message.from_user.first_name}", reply_markup=markup)
    del user_data[cid]

@bot.message_handler(func=lambda m: m.text == "📦 إدارة منتجاتي")
def my_products(message):
    conn = sqlite3.connect(DB_PATH)
    items = conn.execute("SELECT id, product_name, status FROM products WHERE seller_id = ?", (message.chat.id,)).fetchall()
    conn.close()
    if not items:
        bot.send_message(message.chat.id, "ليس لديك منتجات حالياً.")
        return
    for item in items:
        markup = types.InlineKeyboardMarkup()
        markup.add(types.InlineKeyboardButton("🗑️ حذف", callback_data=f"userdel_{item[0]}"),
                   types.InlineKeyboardButton("🚀 طلب ترويج", callback_data=f"userreq_{item[0]}"))
        bot.send_message(message.chat.id, f"المنتج: {item[1]}\nالحالة: {item[2]}", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: True)
def callback_handler(call):
    data = call.data.split('_')
    action, p_id = data[0], data[1]
    conn = sqlite3.connect(DB_PATH)
    if action == 'ok': conn.execute("UPDATE products SET status='approved' WHERE id=?", (p_id,))
    elif action == 'pro': conn.execute("UPDATE products SET status='approved', is_promoted=1 WHERE id=?", (p_id,))
    elif action == 'del' or action == 'userdel': conn.execute("DELETE FROM products WHERE id=?", (p_id,))
    elif action == 'userreq': bot.send_message(ADMIN_ID, f"🔔 طلب ترويج للمنتج رقم: {p_id}")
    conn.commit()
    conn.close()
    bot.answer_callback_query(call.id, "تم تنفيذ الإجراء ✅")

# --- 4. تشغيل الموقع والبوت معاً (تعديل الاستضافة) ---
if __name__ == '__main__':
    init_db()
    
    # تشغيل البوت في خيط (Thread) منفصل
    t = threading.Thread(target=bot.polling, kwargs={'none_stop': True})
    t.daemon = True
    t.start()

    # تشغيل الموقع (سيفهم السيرفر المنفذ تلقائياً)
    port = int(os.environ.get("PORT", 5000))
    app.run(host='0.0.0.0', port=port)