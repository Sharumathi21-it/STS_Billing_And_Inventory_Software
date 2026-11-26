import os, io, secrets
from datetime import datetime, date, timedelta
from collections import Counter, defaultdict
from dotenv import load_dotenv
from flask import Flask, render_template, request, redirect, url_for, flash, send_file, abort
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from flask_wtf.csrf import CSRFProtect
from werkzeug.security import generate_password_hash, check_password_hash
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
import numpy as np
from sklearn.linear_model import LinearRegression
from sklearn.ensemble import IsolationForest

load_dotenv()
app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.getenv("SECRET_KEY", "development-secret-change-me"),
    SQLALCHEMY_DATABASE_URI=os.getenv("DATABASE_URL", "sqlite:///smartbill.db"),
    SQLALCHEMY_TRACK_MODIFICATIONS=False
)
db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = "login"
CSRFProtect(app)

SHOP_NAME = os.getenv("SHOP_NAME", "SmartBill AI Store")
SHOP_GSTIN = os.getenv("SHOP_GSTIN", "")
SHOP_STATE_CODE = os.getenv("SHOP_STATE_CODE", "33")

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    def set_password(self, value): self.password_hash = generate_password_hash(value)
    def check_password(self, value): return check_password_hash(self.password_hash, value)

class Product(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    sku = db.Column(db.String(40), unique=True, nullable=False)
    name = db.Column(db.String(150), nullable=False)
    category = db.Column(db.String(80), default="General")
    price = db.Column(db.Float, nullable=False)
    gst_rate = db.Column(db.Float, default=18)
    stock = db.Column(db.Integer, default=0)
    reorder_level = db.Column(db.Integer, default=5)

class Customer(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False)
    phone = db.Column(db.String(25))
    email = db.Column(db.String(150))
    state_code = db.Column(db.String(2), default="33")

class Invoice(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    invoice_no = db.Column(db.String(50), unique=True, nullable=False)
    customer_id = db.Column(db.Integer, db.ForeignKey("customer.id"))
    created_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)
    subtotal = db.Column(db.Float, nullable=False)
    cgst = db.Column(db.Float, default=0)
    sgst = db.Column(db.Float, default=0)
    igst = db.Column(db.Float, default=0)
    total = db.Column(db.Float, nullable=False)
    payment_mode = db.Column(db.String(30), default="Cash")
    customer = db.relationship("Customer")
    items = db.relationship("InvoiceItem", backref="invoice", cascade="all, delete-orphan")

class InvoiceItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    invoice_id = db.Column(db.Integer, db.ForeignKey("invoice.id"), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey("product.id"), nullable=False)
    product_name = db.Column(db.String(150), nullable=False)
    quantity = db.Column(db.Integer, nullable=False)
    unit_price = db.Column(db.Float, nullable=False)
    gst_rate = db.Column(db.Float, nullable=False)
    taxable_value = db.Column(db.Float, nullable=False)
    gst_amount = db.Column(db.Float, nullable=False)

@login_manager.user_loader
def load_user(user_id): return db.session.get(User, int(user_id))

@app.context_processor
def globals_for_templates():
    return {"shop_name": SHOP_NAME, "today_label": date.today().strftime("%d %b %Y")}

@app.template_filter("money")
def money(value): return f"₹{(value or 0):,.2f}"

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        u = User.query.filter_by(username=request.form.get("username", "")).first()
        if u and u.check_password(request.form.get("password", "")):
            login_user(u)
            return redirect(url_for("dashboard"))
        flash("Incorrect username or password.", "danger")
    return render_template("login.html")

@app.route("/logout")
@login_required
def logout():
    logout_user()
    return redirect(url_for("login"))

@app.route("/")
@login_required
def dashboard():
    start = datetime.combine(date.today(), datetime.min.time())
    today_invoices = Invoice.query.filter(Invoice.created_at >= start).all()
    revenue = sum(x.total for x in today_invoices)
    low_stock = Product.query.filter(Product.stock <= Product.reorder_level).all()
    recent = Invoice.query.order_by(Invoice.created_at.desc()).limit(7).all()
    total_products = Product.query.count()
    total_customers = Customer.query.count()
    return render_template("dashboard.html", revenue=revenue, bill_count=len(today_invoices),
        low_stock=low_stock, recent=recent, total_products=total_products, total_customers=total_customers)

@app.route("/products", methods=["GET", "POST"])
@login_required
def products():
    if request.method == "POST":
        try:
            p = Product(sku=request.form["sku"].strip(), name=request.form["name"].strip(),
                category=request.form.get("category","General"), price=float(request.form["price"]),
                gst_rate=float(request.form.get("gst_rate",18)), stock=int(request.form["stock"]),
                reorder_level=int(request.form.get("reorder_level",5)))
            if p.price < 0 or p.stock < 0 or not 0 <= p.gst_rate <= 100: raise ValueError("Check price, GST and stock values.")
            db.session.add(p); db.session.commit(); flash("Product created successfully.", "success")
        except Exception as e:
            db.session.rollback(); flash(f"Unable to save product: {e}", "danger")
        return redirect(url_for("products"))
    return render_template("products.html", products=Product.query.order_by(Product.name).all())

@app.route("/customers", methods=["GET", "POST"])
@login_required
def customers():
    if request.method == "POST":
        c = Customer(name=request.form["name"].strip(), phone=request.form.get("phone"),
            email=request.form.get("email"), state_code=request.form.get("state_code","33"))
        db.session.add(c); db.session.commit(); flash("Customer added.", "success")
        return redirect(url_for("customers"))
    return render_template("customers.html", customers=Customer.query.order_by(Customer.name).all())

@app.route("/billing", methods=["GET", "POST"])
@login_required
def billing():
    if request.method == "POST":
        try:
            customer_id = request.form.get("customer_id") or None
            customer = db.session.get(Customer, int(customer_id)) if customer_id else None
            if customer_id and customer is None: raise ValueError("Customer not found.")
            ids, qtys = request.form.getlist("product_id"), request.form.getlist("quantity")
            if not ids: raise ValueError("Add at least one product.")
            interstate = bool(customer and customer.state_code != SHOP_STATE_CODE)
            subtotal = cgst = sgst = igst = 0.0
            prepared = []
            for pid, qtxt in zip(ids, qtys):
                p, q = db.session.get(Product, int(pid)), int(qtxt)
                if not p or q < 1: raise ValueError("Choose a valid product and quantity.")
                if p.stock < q: raise ValueError(f"Only {p.stock} units of {p.name} are available.")
                taxable = round(p.price*q, 2); tax = round(taxable*p.gst_rate/100, 2)
                subtotal += taxable
                if interstate: igst += tax
                else:
                    half = round(tax/2, 2); cgst += half; sgst += tax-half
                prepared.append((p,q,taxable,tax))
            inv = Invoice(invoice_no=f"SB-{datetime.now():%Y%m%d}-{secrets.token_hex(3).upper()}",
                customer=customer, subtotal=round(subtotal,2), cgst=round(cgst,2),
                sgst=round(sgst,2), igst=round(igst,2),
                total=round(subtotal+cgst+sgst+igst,2), payment_mode=request.form.get("payment_mode","Cash"))
            db.session.add(inv); db.session.flush()
            for p,q,taxable,tax in prepared:
                p.stock -= q
                db.session.add(InvoiceItem(invoice_id=inv.id, product_id=p.id, product_name=p.name,
                    quantity=q, unit_price=p.price, gst_rate=p.gst_rate, taxable_value=taxable, gst_amount=tax))
            db.session.commit()
            return redirect(url_for("invoice_detail", invoice_id=inv.id))
        except Exception as e:
            db.session.rollback(); flash(f"Billing could not be completed: {e}", "danger")
    return render_template("billing.html", products=Product.query.order_by(Product.name).all(),
        customers=Customer.query.order_by(Customer.name).all())

@app.route("/invoices")
@login_required
def invoices():
    return render_template("invoices.html", invoices=Invoice.query.order_by(Invoice.created_at.desc()).limit(250).all())

@app.route("/invoice/<int:invoice_id>")
@login_required
def invoice_detail(invoice_id):
    return render_template("invoice.html", invoice=db.get_or_404(Invoice, invoice_id), shop_gstin=SHOP_GSTIN)

@app.route("/invoice/<int:invoice_id>/pdf")
@login_required
def invoice_pdf(invoice_id):
    inv = db.get_or_404(Invoice, invoice_id)
    buf = io.BytesIO(); pdf = canvas.Canvas(buf, pagesize=A4); y = 800
    pdf.setFont("Helvetica-Bold", 18); pdf.drawString(42,y,SHOP_NAME); y -= 25
    pdf.setFont("Helvetica",10)
    pdf.drawString(42,y,f"GSTIN: {SHOP_GSTIN or 'Not configured'}"); y -= 20
    pdf.drawString(42,y,f"Tax Invoice: {inv.invoice_no}"); y -= 17
    pdf.drawString(42,y,f"Date: {inv.created_at.strftime('%d-%m-%Y %H:%M')}"); y -= 17
    pdf.drawString(42,y,f"Customer: {inv.customer.name if inv.customer else 'Walk-in customer'}"); y -= 28
    pdf.drawString(42,y,"Product"); pdf.drawString(300,y,"Qty"); pdf.drawString(350,y,"Taxable"); pdf.drawString(465,y,"GST"); y -= 18
    for item in inv.items:
        pdf.drawString(42,y,item.product_name[:40]); pdf.drawString(300,y,str(item.quantity))
        pdf.drawString(350,y,f"{item.taxable_value:.2f}"); pdf.drawString(465,y,f"{item.gst_amount:.2f}")
        y -= 18
        if y < 100: pdf.showPage(); y = 800
    y -= 12
    for label,value in [("Subtotal",inv.subtotal),("CGST",inv.cgst),("SGST",inv.sgst),("IGST",inv.igst),("TOTAL",inv.total)]:
        pdf.drawRightString(550,y,f"{label}: Rs. {value:.2f}"); y -= 18
    pdf.save(); buf.seek(0)
    return send_file(buf, as_attachment=True, download_name=f"{inv.invoice_no}.pdf", mimetype="application/pdf")

@app.route("/analytics")
@login_required
def analytics():
    daily = db.session.query(db.func.date(Invoice.created_at), db.func.sum(Invoice.total)).group_by(
        db.func.date(Invoice.created_at)).order_by(db.func.date(Invoice.created_at)).all()
    daily = [(str(d),float(v or 0)) for d,v in daily]
    forecast = []
    if len(daily) >= 3:
        x=np.arange(len(daily)).reshape(-1,1); y=np.array([v for _,v in daily])
        model=LinearRegression().fit(x,y)
        forecast=[max(0,round(float(v),2)) for v in model.predict(np.arange(len(daily),len(daily)+7).reshape(-1,1))]
    baskets=defaultdict(set)
    for it in InvoiceItem.query.all(): baskets[it.invoice_id].add(it.product_name)
    pairs=Counter()
    for b in baskets.values():
        for a in b:
            for c in b:
                if a<c: pairs[(a,c)]+=1
    top_pairs=pairs.most_common(8)
    top_customers=db.session.query(Customer.name,db.func.sum(Invoice.total)).join(Invoice).group_by(Customer.id).order_by(db.func.sum(Invoice.total).desc()).limit(8).all()
    cutoff=datetime.utcnow()-timedelta(days=30)
    sold=db.session.query(InvoiceItem.product_id,db.func.sum(InvoiceItem.quantity)).join(Invoice).filter(Invoice.created_at>=cutoff).group_by(InvoiceItem.product_id).all()
    demand={pid:qty for pid,qty in sold}; stock_rows=[]
    for p in Product.query.all():
        projected=round((demand.get(p.id,0) or 0)/30*7,1)
        stock_rows.append((p,projected,max(0,int(np.ceil(projected-p.stock)))))
    flagged=[]
    history=Invoice.query.order_by(Invoice.created_at.asc()).all()
    if len(history)>=10:
        model=IsolationForest(contamination=.08,random_state=42).fit(np.array([[i.total] for i in history]))
        flagged=[i for i,label in zip(history,model.predict(np.array([[i.total] for i in history]))) if label==-1][-8:]
    return render_template("analytics.html",daily=daily[-14:],forecast=forecast,pairs=top_pairs,
        top_customers=top_customers,stock_rows=stock_rows,flagged=flagged)

@app.route("/setup")
def setup():
    # Bootstrap only: remove this route before public deployment.
    if User.query.first(): abort(404)
    u=User(username=os.getenv("ADMIN_USERNAME","admin"))
    u.set_password(os.getenv("ADMIN_PASSWORD","ChangeMe123!"))
    db.session.add(u); db.session.commit()
    return "Admin created. Sign in at /login. Disable /setup before deployment."

@app.cli.command("init-db")
def init_db():
    db.create_all(); print("Database tables created.")

@app.cli.command("seed-demo")
def seed_demo():
    if Product.query.first(): print("Demo data already exists."); return
    db.session.add_all([
        Product(sku="PEN001",name="Blue Pen",category="Stationery",price=10,gst_rate=12,stock=100),
        Product(sku="BOOK001",name="Notebook",category="Stationery",price=60,gst_rate=12,stock=50),
        Product(sku="MOUSE001",name="Wireless Mouse",category="Electronics",price=450,gst_rate=18,stock=30),
        Product(sku="BAG001",name="Laptop Bag",category="Accessories",price=850,gst_rate=18,stock=20)])
    db.session.add(Customer(name="Sample Customer",phone="9000000000",state_code=SHOP_STATE_CODE))
    db.session.commit(); print("Sample products and customer added.")

if __name__ == "__main__":
    with app.app_context(): db.create_all()
    app.run(debug=True)
