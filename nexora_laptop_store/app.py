import os, sqlite3
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash, g, abort
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "change-this-secret-before-deployment")
DB_PATH = os.path.join(app.instance_path, "nexora.db")
os.makedirs(app.instance_path, exist_ok=True)

def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db

@app.teardown_appcontext
def close_db(exc):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()

def init_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS users(
      id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
      email TEXT UNIQUE NOT NULL, password TEXT NOT NULL, is_admin INTEGER DEFAULT 0
    );
    CREATE TABLE IF NOT EXISTS products(
      id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, brand TEXT NOT NULL,
      category TEXT NOT NULL, price INTEGER NOT NULL, old_price INTEGER DEFAULT 0,
      description TEXT DEFAULT '', specs TEXT DEFAULT '', image TEXT DEFAULT '',
      featured INTEGER DEFAULT 0, stock INTEGER DEFAULT 10
    );
    CREATE TABLE IF NOT EXISTS orders(
      id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
      total INTEGER NOT NULL, status TEXT DEFAULT 'در انتظار بررسی',
      created_at TEXT DEFAULT CURRENT_TIMESTAMP,
      FOREIGN KEY(user_id) REFERENCES users(id)
    );
    CREATE TABLE IF NOT EXISTS order_items(
      id INTEGER PRIMARY KEY AUTOINCREMENT, order_id INTEGER NOT NULL,
      product_id INTEGER NOT NULL, quantity INTEGER NOT NULL, price INTEGER NOT NULL,
      FOREIGN KEY(order_id) REFERENCES orders(id),
      FOREIGN KEY(product_id) REFERENCES products(id)
    );
    """)
    count = conn.execute("SELECT COUNT(*) FROM products").fetchone()[0]
    if count == 0:
        products = [
          ("ROG Zephyrus G16","ASUS","گیمینگ",129900000,139900000,"قدرت پردازشی بالا در بدنه‌ای باریک و خوش‌ساخت.","Core Ultra 9 • RTX 4070 • 32GB • 1TB","https://images.unsplash.com/photo-1593642702821-c8da6771f0c6?w=900",1,5),
          ("MacBook Pro 14","Apple","طراحی و حرفه‌ای",164900000,0,"نمایشگر دقیق و عملکرد سریع برای کارهای حرفه‌ای.","M3 Pro • 18GB • 512GB • Liquid Retina","https://images.unsplash.com/photo-1517336714731-489689fd1ca8?w=900",1,7),
          ("Legion Pro 5","Lenovo","گیمینگ",98900000,104900000,"لپ‌تاپی قدرتمند برای بازی و تولید محتوا.","Ryzen 7 • RTX 4060 • 16GB • 1TB","https://images.unsplash.com/photo-1603302576837-37561b2e2302?w=900",1,8),
          ("Victus 16","HP","دانشجویی",72900000,0,"انتخابی متعادل برای کار، تحصیل و سرگرمی.","Core i7 • RTX 4050 • 16GB • 512GB","https://images.unsplash.com/photo-1588872657578-7efd1f1555ed?w=900",0,12),
          ("ROG Strix G18","ASUS","گیمینگ",149900000,0,"نمایشگر بزرگ و سیستم خنک‌کننده قدرتمند.","Core i9 • RTX 4080 • 32GB • 1TB","https://images.unsplash.com/photo-1593642632823-8f785ba67e45?w=900",1,3),
          ("ThinkPad X1 Carbon","Lenovo","اداری",112900000,0,"سبک، مقاوم و مناسب بهره‌وری در حرکت.","Core Ultra 7 • 32GB • 1TB • OLED","https://images.unsplash.com/photo-1496181133206-80ce9b88a853?w=900",0,6),
        ]
        conn.executemany("""INSERT INTO products(name,brand,category,price,old_price,description,specs,image,featured,stock)
                            VALUES(?,?,?,?,?,?,?,?,?,?)""", products)
    conn.commit()
    conn.close()

def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("user_id"):
            flash("برای ادامه ابتدا وارد حساب کاربری شوید.", "warning")
            return redirect(url_for("login"))
        return fn(*args, **kwargs)
    return wrapper

def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("is_admin"):
            abort(403)
        return fn(*args, **kwargs)
    return wrapper

@app.context_processor
def inject_globals():
    cart = session.get("cart", {})
    return {"cart_count": sum(cart.values()), "current_user": session.get("user_name")}

@app.route("/")
def index():
    products = db().execute("SELECT * FROM products ORDER BY featured DESC, id DESC").fetchall()
    featured = db().execute("SELECT * FROM products WHERE featured=1 LIMIT 4").fetchall()
    return render_template("index.html", products=products, featured=featured)

@app.route("/shop")
def shop():
    q = request.args.get("q", "").strip()
    brand = request.args.get("brand", "").strip()
    category = request.args.get("category", "").strip()
    sql, params = "SELECT * FROM products WHERE 1=1", []
    if q:
        sql += " AND (name LIKE ? OR brand LIKE ? OR specs LIKE ?)"
        params += [f"%{q}%"] * 3
    if brand:
        sql += " AND brand=?"; params.append(brand)
    if category:
        sql += " AND category=?"; params.append(category)
    products = db().execute(sql + " ORDER BY featured DESC, id DESC", params).fetchall()
    return render_template("shop.html", products=products, q=q, brand=brand, category=category)

@app.route("/product/<int:product_id>")
def product(product_id):
    item = db().execute("SELECT * FROM products WHERE id=?", (product_id,)).fetchone()
    if not item: abort(404)
    return render_template("product.html", item=item)

@app.route("/add-to-cart/<int:product_id>", methods=["POST"])
def add_to_cart(product_id):
    item = db().execute("SELECT id,stock FROM products WHERE id=?", (product_id,)).fetchone()
    if not item: abort(404)
    cart = session.get("cart", {})
    key = str(product_id)
    if cart.get(key, 0) < item["stock"]:
        cart[key] = cart.get(key, 0) + 1
        session["cart"] = cart
        flash("محصول به سبد خرید اضافه شد.", "success")
    else:
        flash("موجودی این محصول کافی نیست.", "warning")
    return redirect(request.referrer or url_for("shop"))

@app.route("/cart")
def cart():
    cart_data = []
    total = 0
    for pid, qty in session.get("cart", {}).items():
        item = db().execute("SELECT * FROM products WHERE id=?", (int(pid),)).fetchone()
        if item:
            subtotal = item["price"] * qty
            total += subtotal
            cart_data.append({"item": item, "qty": qty, "subtotal": subtotal})
    return render_template("cart.html", cart_data=cart_data, total=total)

@app.route("/cart/update", methods=["POST"])
def update_cart():
    pid = request.form.get("product_id", "")
    action = request.form.get("action")
    cart = session.get("cart", {})
    if pid in cart:
        if action == "plus":
            cart[pid] += 1
        elif action == "minus":
            cart[pid] -= 1
            if cart[pid] <= 0: cart.pop(pid)
        elif action == "remove":
            cart.pop(pid)
    session["cart"] = cart
    return redirect(url_for("cart"))

@app.route("/checkout", methods=["POST"])
@login_required
def checkout():
    cart = session.get("cart", {})
    if not cart:
        flash("سبد خرید شما خالی است.", "warning")
        return redirect(url_for("shop"))
    total = 0
    valid_items = []
    for pid, qty in cart.items():
        item = db().execute("SELECT * FROM products WHERE id=?", (int(pid),)).fetchone()
        if item and qty <= item["stock"]:
            total += item["price"] * qty
            valid_items.append((item, qty))
    if not valid_items:
        flash("محصول قابل ثبت در سفارش وجود ندارد.", "warning")
        return redirect(url_for("cart"))
    conn = db()
    cur = conn.execute("INSERT INTO orders(user_id,total) VALUES(?,?)", (session["user_id"], total))
    order_id = cur.lastrowid
    for item, qty in valid_items:
        conn.execute("INSERT INTO order_items(order_id,product_id,quantity,price) VALUES(?,?,?,?)",
                     (order_id, item["id"], qty, item["price"]))
        conn.execute("UPDATE products SET stock=stock-? WHERE id=?", (qty, item["id"]))
    conn.commit()
    session["cart"] = {}
    flash(f"سفارش شماره {order_id} ثبت شد. پرداخت آنلاین در این نسخه شبیه‌سازی نشده است.", "success")
    return redirect(url_for("orders"))

@app.route("/orders")
@login_required
def orders():
    rows = db().execute("SELECT * FROM orders WHERE user_id=? ORDER BY id DESC", (session["user_id"],)).fetchall()
    return render_template("orders.html", orders=rows)

@app.route("/register", methods=["GET","POST"])
def register():
    if request.method == "POST":
        name, email = request.form.get("name","").strip(), request.form.get("email","").strip().lower()
        password = request.form.get("password","")
        if len(name) < 2 or "@" not in email or len(password) < 8:
            flash("نام، ایمیل معتبر و رمز حداقل ۸ کاراکتری وارد کنید.", "warning")
        else:
            try:
                is_first = db().execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0
                cur = db().execute("INSERT INTO users(name,email,password,is_admin) VALUES(?,?,?,?)",
                                   (name,email,generate_password_hash(password),int(is_first)))
                db().commit()
                session.update(user_id=cur.lastrowid, user_name=name, is_admin=is_first)
                flash("حساب شما ساخته شد.", "success")
                return redirect(url_for("index"))
            except sqlite3.IntegrityError:
                flash("این ایمیل قبلاً ثبت شده است.", "warning")
    return render_template("auth.html", mode="register")

@app.route("/login", methods=["GET","POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email","").strip().lower()
        user = db().execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        if user and check_password_hash(user["password"], request.form.get("password","")):
            session.update(user_id=user["id"], user_name=user["name"], is_admin=bool(user["is_admin"]))
            flash("خوش برگشتی.", "success")
            return redirect(url_for("index"))
        flash("ایمیل یا رمز عبور اشتباه است.", "warning")
    return render_template("auth.html", mode="login")

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))

@app.route("/admin")
@admin_required
def admin():
    products = db().execute("SELECT * FROM products ORDER BY id DESC").fetchall()
    orders = db().execute("""SELECT orders.*, users.name, users.email FROM orders
                             JOIN users ON users.id=orders.user_id ORDER BY orders.id DESC""").fetchall()
    return render_template("admin.html", products=products, orders=orders)

@app.route("/admin/product", methods=["POST"])
@admin_required
def create_product():
    data = [request.form.get(k,"").strip() for k in
            ("name","brand","category","description","specs","image")]
    try:
        price = int(request.form.get("price","0"))
        stock = int(request.form.get("stock","0"))
        if not data[0] or price <= 0 or stock < 0: raise ValueError()
        db().execute("""INSERT INTO products(name,brand,category,price,description,specs,image,stock)
                        VALUES(?,?,?,?,?,?,?,?)""", (data[0],data[1],data[2],price,data[3],data[4],data[5],stock))
        db().commit()
        flash("محصول اضافه شد.", "success")
    except ValueError:
        flash("اطلاعات محصول معتبر نیست.", "warning")
    return redirect(url_for("admin"))

@app.route("/admin/product/<int:pid>/delete", methods=["POST"])
@admin_required
def delete_product(pid):
    db().execute("DELETE FROM products WHERE id=?", (pid,))
    db().commit()
    flash("محصول حذف شد.", "success")
    return redirect(url_for("admin"))

@app.errorhandler(403)
def forbidden(e):
    return render_template("message.html", title="دسترسی غیرمجاز", message="این بخش فقط برای مدیر فروشگاه است."), 403

if __name__ == "__main__":
    init_db()
    app.run(debug=True)
