"""Campus Lost and Found. AI-assisted student MVP; see AI_USAGE.md.
Public reports contain no account email. Only the reporting account may change status.
"""
import hmac
import os
import re
import secrets
from datetime import date, timedelta
from functools import wraps
from pathlib import Path

from flask import Flask, abort, flash, redirect, render_template_string, request, session, url_for
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import or_, select, func
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

db = SQLAlchemy()
CATEGORIES = ('Electronics', 'Clothing', 'Keys', 'Books', 'Bags', 'Other')

# AI-assisted shared validation keeps new reports and owner edits consistent.
def validate_report(values):
    """Return validated report fields, or raise ValueError without changing data."""
    fields = {name: values.get(name, '').strip()
              for name in ('title', 'description', 'location', 'kind', 'category')}
    fields['event_date'] = date.fromisoformat(values.get('event_date', ''))
    if not all(1 <= len(fields[name]) <= limit for name, limit in
               [('title', 80), ('location', 120), ('description', 500)]):
        raise ValueError('Title, location, and description are required. Stay within the displayed lengths.')
    if fields['kind'] not in ('Lost', 'Found') or fields['category'] not in CATEGORIES:
        raise ValueError('Choose a valid report type and category.')
    if fields['event_date'] > date.today():
        raise ValueError('The date cannot be in the future.')
    return fields

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(254), unique=True, nullable=False)
    password_hash = db.Column(db.String(512), nullable=False)

class Item(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False, index=True)
    kind = db.Column(db.String(5), nullable=False)
    title = db.Column(db.String(80), nullable=False)
    category = db.Column(db.String(30), nullable=False)
    location = db.Column(db.String(120), nullable=False)
    description = db.Column(db.String(500), nullable=False)
    event_date = db.Column(db.Date, nullable=False)
    returned = db.Column(db.Boolean, nullable=False, default=False, index=True)


def login_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        if not session.get('user_id'):
            return redirect(url_for('login'))
        return fn(*args, **kwargs)
    return wrapped


def create_app(test_config=None):
    app = Flask(__name__)
    production = os.getenv('APP_ENV') == 'production'
    uri = os.getenv('DATABASE_URL', 'sqlite:///lost_found.db')
    if production and (not os.getenv('SECRET_KEY') or not uri.startswith('postgresql')):
        raise RuntimeError('Production requires a random SECRET_KEY and persistent PostgreSQL DATABASE_URL.')
    if uri.startswith('postgresql://'):
        uri = uri.replace('postgresql://', 'postgresql+psycopg://', 1)
    app.config.update(SECRET_KEY=os.getenv('SECRET_KEY') or secrets.token_hex(32),
        SQLALCHEMY_DATABASE_URI=uri, SQLALCHEMY_TRACK_MODIFICATIONS=False,
        SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax',
        SESSION_COOKIE_SECURE=production, PERMANENT_SESSION_LIFETIME=timedelta(hours=4),
        MAX_CONTENT_LENGTH=16384)
    if test_config:
        app.config.update(test_config)
    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    db.init_app(app)
    with app.app_context():
        db.create_all()

    # Each POST carries a random CSRF token belonging to the current session.
    @app.before_request
    def protect_forms():
        session.setdefault('csrf', secrets.token_urlsafe(32))
        if request.method == 'POST' and not hmac.compare_digest(session['csrf'], request.form.get('csrf', '')):
            abort(400, 'Form expired. Reload the page and try again.')

    @app.after_request
    def protect_response(response):
        response.headers.update({'X-Content-Type-Options':'nosniff', 'X-Frame-Options':'DENY',
            'Referrer-Policy':'same-origin', 'Cache-Control':'no-store',
            'Content-Security-Policy':"default-src 'self'; style-src 'self' 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; base-uri 'self'"})
        return response

    def page(content, **context):
        return render_template_string(SHELL.replace('<!-- CONTENT -->', content), categories=CATEGORIES, **context)

    @app.route('/register', methods=['GET', 'POST'])
    def register():
        if request.method == 'POST':
            email = request.form.get('email', '').strip().lower()
            password = request.form.get('password', '')
            if len(email)>254 or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', email) or not 12<=len(password)<=128:
                flash('Use a valid email and a password of 12–128 characters.')
            else:
                user = User(email=email, password_hash=generate_password_hash(password))
                db.session.add(user)
                try:
                    db.session.commit()
                except IntegrityError:
                    db.session.rollback()
                    flash('This email is already registered. Please sign in.')
                else:
                    session.clear()
                    session.update(user_id=user.id, csrf=secrets.token_urlsafe(32))
                    session.permanent = True
                    return redirect(url_for('browse'))
        return page(AUTH, registering=True)

    @app.route('/login', methods=['GET', 'POST'])
    def login():
        if request.method == 'POST':
            user = db.session.scalar(select(User).where(User.email == request.form.get('email','').strip().lower()))
            if user and check_password_hash(user.password_hash, request.form.get('password','')):
                session.clear()
                session.update(user_id=user.id, csrf=secrets.token_urlsafe(32))
                session.permanent=True
                return redirect(url_for('browse'))
            flash('Email or password is incorrect.')
        return page(AUTH, registering=False)

    @app.post('/logout')
    def logout():
        session.clear()
        return redirect(url_for('browse'))

    @app.get('/health')
    def health():
        db.session.execute(select(1))
        return {'status':'ok'}

    # Filters are combined, parameterized, and literal: % and _ are not wildcards.
    @app.get('/')
    def browse():
        q = request.args.get('q','').strip()[:100]
        kind = request.args.get('kind','all')
        status = request.args.get('status','open')
        category = request.args.get('category', 'all')
        mine = request.args.get('mine') == '1'
        if kind not in ('all','Lost','Found') or status not in ('open','returned','all'):
            abort(400, 'Invalid filter.')
        if category not in ('all', *CATEGORIES):
            abort(400, 'Invalid category.')
        if mine and not session.get('user_id'):
            return redirect(url_for('login'))
        query=select(Item)
        if q:
            query=query.where(or_(Item.title.icontains(q, autoescape=True), Item.description.icontains(q, autoescape=True), Item.location.icontains(q, autoescape=True)))
        if kind!='all': query=query.where(Item.kind==kind)
        if category != 'all': query=query.where(Item.category == category)
        if status!='all': query=query.where(Item.returned==(status=='returned'))
        if mine: query=query.where(Item.user_id==session['user_id'])
        items=db.session.scalars(query.order_by(Item.id.desc()).limit(100)).all()
        open_count=db.session.scalar(select(func.count()).select_from(Item).where(Item.returned.is_(False)))
        returned_count=db.session.scalar(select(func.count()).select_from(Item).where(Item.returned.is_(True)))
        return page(BROWSE, items=items, q=q, kind=kind, status=status, mine=mine, category=category,
            open_count=open_count, returned_count=returned_count)

    @app.route('/items/new', methods=['GET','POST'])
    @login_required
    def new_item():
        values=request.form.to_dict() if request.method=='POST' else {}
        if request.method=='POST':
            try:
                db.session.add(Item(user_id=session['user_id'], **validate_report(values)))
                db.session.commit()
                flash('Report posted. Keep any identifying details private until you verify ownership.')
                return redirect(url_for('browse',mine='1'))
            except ValueError as exc:
                flash(str(exc) or 'Choose a valid date.')
        return page(NEW_ITEM, values=values, today=date.today().isoformat())

    # AI-assisted edit flow always scopes lookup to the authenticated owner.
    @app.route('/items/<int:item_id>/edit', methods=['GET', 'POST'])
    @login_required
    def edit_item(item_id):
        """Let owners correct a report without changing ownership or return status."""
        item = db.session.scalar(select(Item).where(
            Item.id == item_id, Item.user_id == session['user_id']))
        if item is None:
            abort(404)
        values = {name: getattr(item, name) for name in
                  ('title', 'description', 'location', 'kind', 'category', 'event_date')}
        if request.method == 'POST':
            values = request.form.to_dict()
            try:
                fields = validate_report(values)
            except ValueError as exc:
                flash(str(exc) or 'Choose a valid date.')
            else:
                for name, value in fields.items():
                    setattr(item, name, value)
                db.session.commit()
                flash('Report updated.')
                return redirect(url_for('browse', mine='1', status='all'))
        return page(NEW_ITEM, values=values, editing=True, today=date.today().isoformat())

    # Query by owner as well as report ID: another user cannot resolve a report.
    @app.post('/items/<int:item_id>/status')
    @login_required
    def update_status(item_id):
        item=db.session.scalar(select(Item).where(Item.id==item_id,Item.user_id==session['user_id']))
        if not item: abort(404)
        status=request.form.get('status')
        if status not in ('open','returned'): abort(400)
        item.returned=status=='returned'
        db.session.commit()
        flash('Report marked returned.' if item.returned else 'Report reopened.')
        return redirect(url_for('browse',mine='1',status='all'))
    return app

SHELL='''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Campus Lost and Found</title><style>
:root{font-family:system-ui,sans-serif;color:#20352f;background:#f5f6f1}*{box-sizing:border-box}body{margin:0}a{color:#245d4a}header{padding:18px max(22px,calc((100vw - 1080px)/2));display:flex;align-items:center;justify-content:space-between;gap:16px;border-bottom:1px solid #d6ded4;background:white}header .brand{font-weight:800;text-decoration:none;font-size:18px}nav{display:flex;align-items:center;gap:18px}nav a{font-size:14px}main{max-width:1080px;margin:32px auto;padding:0 22px}.eyebrow{text-transform:uppercase;letter-spacing:1.5px;font-size:12px;color:#5e776b;font-weight:700}h1{font-size:36px;line-height:1.15;margin:10px 0 12px}h2{font-size:21px;margin:0 0 15px}.sub{color:#587067;line-height:1.6}.hero{display:flex;justify-content:space-between;gap:24px;align-items:center;padding:12px 0 24px}.hero p{max-width:600px}.button,button{display:inline-block;background:#245d4a;border:0;border-radius:7px;padding:11px 17px;color:white;text-decoration:none;font:inherit;font-size:14px;font-weight:650;cursor:pointer}.button:hover,button:hover{background:#184533}.secondary{background:#e8eee7;color:#245d4a}.stats{font-size:13px;color:#587067;margin:0 0 20px}.filters{display:grid;grid-template-columns:2fr 1fr 1fr 1fr auto;gap:12px;align-items:end;padding:20px;background:white;border:1px solid #d6ded4;border-radius:10px;margin-bottom:22px}label{display:block;font-size:13px;font-weight:650}input,select,textarea{width:100%;display:block;border:1px solid #9caf9f;background:white;color:#20352f;border-radius:6px;padding:10px;font:inherit;margin-top:7px}textarea{resize:vertical}input:focus-visible,textarea:focus-visible,select:focus-visible,a:focus-visible,button:focus-visible{outline:3px solid #d29a43;outline-offset:3px}.items{display:grid;grid-template-columns:repeat(2,1fr);gap:18px}.card,.panel{background:white;border:1px solid #d6ded4;border-radius:10px;padding:24px}.card h2{margin:15px 0 8px}.card p{line-height:1.6;overflow-wrap:anywhere}.badge{display:inline-block;border-radius:20px;padding:5px 10px;background:#fff0d5;color:#775222;font-size:12px;font-weight:700}.found{background:#e1efe5;color:#245d4a}.returned{background:#e8e9ed;color:#4a5562}.meta{font-size:13px;color:#587067}.owner{border-top:1px solid #e1e6de;padding-top:16px;margin-top:16px}.owner button{width:100%}.empty{text-align:center;background:white;border:1px dashed #a8b9a7;border-radius:10px;padding:40px}.notice{padding:13px 16px;border-left:4px solid #245d4a;background:#e1efe5;margin:16px 0}.auth,.postform{max-width:540px;margin:30px auto}.panel label{margin-bottom:17px}.panel .button{width:100%}.row{display:grid;grid-template-columns:1fr 1fr;gap:16px}footer{font-size:12px;color:#587067;line-height:1.6;margin:28px 0}.fine{font-size:12px;color:#587067}.formlink{border:0;background:none;color:#245d4a;padding:0;font-weight:400}header form{margin:0}@media(max-width:700px){.hero{display:block}h1{font-size:30px}.items,.filters{grid-template-columns:1fr}.row{grid-template-columns:1fr}nav{gap:10px;flex-wrap:wrap}header{align-items:start}}
</style></head><body><header><a class="brand" href="/">Campus Lost &amp; Found</a><nav><a href="/">Browse</a>{% if session.user_id %}<a href="/?mine=1&status=all">My reports</a><form method="post" action="/logout"><input type="hidden" name="csrf" value="{{session.csrf}}"><button class="formlink">Sign out</button></form>{% else %}<a href="/login">Sign in</a>{% endif %}</nav></header><main>{% for message in get_flashed_messages() %}<div class="notice" role="status">{{message}}</div>{% endfor %}<!-- CONTENT --><footer>Student MVP · Use your campus’s existing lost-property process to arrange a return.<br>Keep student IDs, serial numbers, and personal contact details out of public descriptions.</footer></main></body></html>'''
AUTH='''<section class="panel auth"><p class="eyebrow">Post and manage reports</p><h1>{{'Create an account' if registering else 'Welcome back'}}</h1><p class="sub">Your email is used to sign in and is not shown on public reports.</p><form method="post"><input type="hidden" name="csrf" value="{{session.csrf}}"><label>Email<input type="email" name="email" required maxlength="254" autocomplete="email"></label><label>Password<input type="password" name="password" minlength="12" maxlength="128" required autocomplete="{{'new-password' if registering else 'current-password'}}"></label><p class="fine">Use 12–128 characters.</p><button>{{'Create account' if registering else 'Sign in'}}</button></form><p>{{'Already registered?' if registering else 'New here?'}} <a href="{{'/login' if registering else '/register'}}">{{'Sign in' if registering else 'Create an account'}}</a></p></section>'''
BROWSE='''<section class="hero"><div><p class="eyebrow">A simple campus community board</p><h1>{{'Your reports, all in one place.' if mine else 'Lost something? Start here.'}}</h1><p class="sub">Report a missing item or share what you found. A clear description and location can help it find its way home.</p></div><a class="button" href="/items/new">+ Post an item</a></section><p class="stats">{{open_count}} open reports · {{returned_count}} marked returned</p><form class="filters" method="get">{% if mine %}<input type="hidden" name="mine" value="1">{% endif %}<label>Search reports<input type="search" name="q" value="{{q}}" maxlength="100" placeholder="Item, description, or location"></label><label>Report type<select name="kind">{% for value in ['all','Lost','Found'] %}<option value="{{value}}" {{'selected' if kind==value else ''}}>{{'Lost and found' if value=='all' else value}}</option>{% endfor %}</select></label><label>Category<select name="category"><option value="all">All categories</option>{% for cat in categories %}<option value="{{cat}}" {{'selected' if category==cat else ''}}>{{cat}}</option>{% endfor %}</select></label><label>Status<select name="status">{% for value in ['open','returned','all'] %}<option value="{{value}}" {{'selected' if status==value else ''}}>{{value|capitalize}}</option>{% endfor %}</select></label><button>Search</button></form>{% if items %}<section class="items" aria-label="Item reports">{% for item in items %}<article class="card"><span class="badge {{'found' if item.kind=='Found' else ''}}">{{item.kind}}</span>{% if item.returned %} <span class="badge returned">Returned</span>{% endif %}<h2>{{item.title}}</h2><div class="meta">{{item.category}} · {{item.event_date}}<br>{{item.location}} · Report #{{item.id}}</div><p>{{item.description}}</p>{% if item.user_id==session.user_id %}<a class="button secondary" href="/items/{{item.id}}/edit">Edit report</a><form class="owner" method="post" action="/items/{{item.id}}/status"><input type="hidden" name="csrf" value="{{session.csrf}}"><input type="hidden" name="status" value="{{'open' if item.returned else 'returned'}}"><button class="secondary">{{'Reopen report' if item.returned else 'Mark as returned'}}</button></form>{% endif %}</article>{% endfor %}</section><p class="fine">Showing up to 100 matching reports, newest first. Narrow your search if needed.</p>{% else %}<section class="empty"><h2>No matching reports yet</h2><p class="sub">Try another search or post the item you lost or found.</p><a href="/items/new">Post an item</a></section>{% endif %}'''
NEW_ITEM='''<section class="panel postform"><p class="eyebrow">Help an item find its owner</p><h1>{{'Edit your report' if editing else 'Post an item'}}</h1><p class="sub">Share enough to recognize it. Keep unique identifying details private so you can verify ownership later.</p><form method="post"><input type="hidden" name="csrf" value="{{session.csrf}}"><div class="row"><label>Report type<select name="kind">{% for k in ['Lost','Found'] %}<option {{'selected' if values.get('kind')==k else ''}}>{{k}}</option>{% endfor %}</select></label><label>Category<select name="category">{% for cat in categories %}<option {{'selected' if values.get('category')==cat else ''}}>{{cat}}</option>{% endfor %}</select></label></div><label>Item title<input name="title" maxlength="80" required value="{{values.get('title','')}}" placeholder="For example, blue water bottle"></label><label>Location<input name="location" maxlength="120" required value="{{values.get('location','')}}" placeholder="For example, library second floor"></label><label>Date lost or found<input type="date" name="event_date" max="{{today}}" value="{{values.get('event_date',today)}}" required></label><label>Description<textarea name="description" rows="4" maxlength="500" required placeholder="Color, general appearance, and other helpful details">{{values.get('description','')}}</textarea></label><button>{{'Save changes' if editing else 'Post report'}}</button> <a href="/?mine=1&amp;status=all">Cancel</a></form></section>'''
if __name__=='__main__':
    create_app().run(host='0.0.0.0',port=int(os.getenv('PORT','8080')),debug=False)
