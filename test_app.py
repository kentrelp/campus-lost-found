"""AI-generated tests exercising actual routes and temporary SQLite databases."""
from datetime import date, timedelta
import pytest
from sqlalchemy import select
from app import create_app, db, User, Item

@pytest.fixture
def app(tmp_path):
    app=create_app({'TESTING':True,'SECRET_KEY':'test-only-secret',
        'SQLALCHEMY_DATABASE_URI':'sqlite:///'+str(tmp_path/'test.db')})
    yield app
    with app.app_context():
        db.session.remove();db.drop_all()

@pytest.fixture
def client(app): return app.test_client()

def post(client,path,data=None):
    client.get('/login')
    with client.session_transaction() as session: token=session['csrf']
    return client.post(path,data={**(data or {}),'csrf':token},follow_redirects=True)

def register(client,email='student@example.com'):
    return post(client,'/register',{'email':email,'password':'SamplePassword123!'})

def report(client,**changes):
    return post(client,'/items/new',{'kind':'Found','title':'Blue Bottle','category':'Other',
        'location':'Library','description':'Metal water bottle','event_date':'2026-11-15',**changes})

def test_public_browse_and_post_requires_account(client):
    assert client.get('/').status_code==200
    assert b'No matching reports yet' in client.get('/').data
    assert client.get('/items/new').status_code==302

def test_registration_hash_duplicate_and_validation(client,app):
    assert b'Lost something' in register(client).data
    with app.app_context(): assert db.session.scalar(select(User)).password_hash!='SamplePassword123!'
    post(client,'/logout')
    assert b'already registered' in register(client).data
    post(client,'/register',{'email':'not-email','password':'short'})
    with app.app_context(): assert len(db.session.scalars(select(User)).all())==1

def test_login_logout_and_wrong_password(client):
    register(client);post(client,'/logout')
    assert b'incorrect' in post(client,'/login',{'email':'student@example.com','password':'bad'}).data
    assert b'My reports' in post(client,'/login',{'email':'student@example.com','password':'SamplePassword123!'}).data
    post(client,'/logout')
    assert client.get('/?mine=1').status_code==302

def test_post_and_public_privacy(client):
    register(client);report(client)
    post(client,'/logout')
    data=client.get('/').data
    assert b'Blue Bottle' in data and b'Library' in data
    assert b'student@example.com' not in data and b'SamplePassword' not in data
    assert b'Mark as returned' not in data

def test_combined_case_insensitive_search_filters(client):
    register(client);report(client)
    report(client,kind='Lost',title='Notebook',description='Blue cover',location='Gym')
    assert b'Blue Bottle' in client.get('/?q=LIBRARY&kind=Found').data
    data=client.get('/?q=blue&kind=Lost').data
    assert b'Notebook' in data and b'Blue Bottle' not in data
    assert b'No matching' in client.get('/?q=doesnotexist').data

def test_search_wildcards_are_literal(client):
    register(client);report(client)
    assert b'No matching' in client.get('/?q=%25').data
    assert b'No matching' in client.get('/?q=_').data

def test_returned_status_hides_from_open_and_can_reopen(client,app):
    register(client);report(client)
    with app.app_context(): item_id=db.session.scalar(select(Item.id))
    assert b'Report marked returned' in post(client,f'/items/{item_id}/status',{'status':'returned'}).data
    assert b'Blue Bottle' not in client.get('/').data
    assert b'Blue Bottle' in client.get('/?status=returned').data
    post(client,f'/items/{item_id}/status',{'status':'open'})
    assert b'Blue Bottle' in client.get('/').data

def test_only_owner_can_change_status_and_my_reports(client,app):
    register(client);report(client)
    with app.app_context(): item_id=db.session.scalar(select(Item.id))
    post(client,'/logout');register(client,'other@example.com')
    assert b'Blue Bottle' not in client.get('/?mine=1').data
    assert post(client,f'/items/{item_id}/status',{'status':'returned'}).status_code==404
    with app.app_context(): assert not db.session.get(Item,item_id).returned

def test_invalid_reports_are_rejected_and_values_retained(client,app):
    register(client)
    for changes in [{'title':' '},{'description':'x'*501},{'category':'bad'},
                    {'kind':'bad'},{'event_date':'2026-02-30'},
                    {'event_date':(date.today()+timedelta(days=1)).isoformat()}]:
        report(client,**changes)
    with app.app_context(): assert db.session.scalar(select(Item)) is None
    assert b'Blue Bottle' in report(client,location='').data

def test_escape_html_and_invalid_filter(client):
    register(client);report(client,description='<script>alert(1)</script>')
    data=client.get('/').data
    assert b'<script>alert' not in data and b'&lt;script&gt;' in data
    assert client.get('/?status=bad').status_code==400

def test_csrf_and_headers(client):
    client.get('/login')
    assert client.post('/register',data={'email':'a@b.com','password':'SamplePassword123!'}).status_code==400
    r=client.get('/')
    assert r.headers['X-Frame-Options']=='DENY' and 'no-store' in r.headers['Cache-Control']

def test_persistence_across_app_instances(tmp_path):
    config={'TESTING':True,'SECRET_KEY':'test-key','SQLALCHEMY_DATABASE_URI':'sqlite:///'+str(tmp_path/'persist.db')}
    one=create_app(config);c=one.test_client();register(c);report(c)
    two=create_app(config)
    assert b'Blue Bottle' in two.test_client().get('/').data


# AI-assisted Sprint 3 regression tests cover filters and owner-edit boundaries.
def test_category_combines_with_existing_filters(client):
    register(client)
    report(client, title='Library Keys', category='Keys')
    report(client, title='Library Book', category='Books')
    data = client.get('/?category=Keys&q=library&kind=Found&status=open&mine=1').data
    assert b'Library Keys' in data and b'Library Book' not in data
    assert b'value="Keys" selected' in data
    assert client.get('/?category=invalid').status_code == 400


def test_owner_edit_updates_fields_and_preserves_status(client, app):
    register(client)
    report(client)
    with app.app_context():
        item_id = db.session.scalar(select(Item.id))
    post(client, f'/items/{item_id}/status', {'status': 'returned'})
    response = client.get(f'/items/{item_id}/edit')
    assert response.status_code == 200 and b'Blue Bottle' in response.data
    result = post(client, f'/items/{item_id}/edit', {
        'kind': 'Lost', 'title': 'Updated Keys', 'category': 'Keys',
        'location': 'Gym', 'description': 'Silver key ring', 'event_date': '2026-11-15',
        'returned': 'false', 'user_id': '999'})
    assert b'Report updated.' in result.data
    with app.app_context():
        item = db.session.get(Item, item_id)
        assert item.title == 'Updated Keys' and item.category == 'Keys'
        assert item.location == 'Gym' and item.kind == 'Lost'
        assert item.returned and item.user_id != 999


def test_edit_rejects_invalid_data_without_partial_changes(client, app):
    register(client)
    report(client)
    with app.app_context():
        item_id = db.session.scalar(select(Item.id))
    for invalid in [{'category': 'bad'}, {'title': ''}, {'event_date': 'bad'},
                    {'event_date': (date.today()+timedelta(days=1)).isoformat()}]:
        result = post(client, f'/items/{item_id}/edit', {
            'kind': 'Found', 'title': 'Changed title', 'category': 'Other',
            'location': 'Library', 'description': 'Description',
            'event_date': '2026-11-15', **invalid})
        assert b'Save changes' in result.data
        with app.app_context():
            assert db.session.get(Item, item_id).title == 'Blue Bottle'


def test_edit_requires_owner_and_csrf(client, app):
    register(client)
    report(client)
    with app.app_context():
        item_id = db.session.scalar(select(Item.id))
    assert client.post(f'/items/{item_id}/edit', data={}).status_code == 400
    post(client, '/logout')
    assert client.get(f'/items/{item_id}/edit').status_code == 302
    register(client, 'other@example.com')
    assert client.get(f'/items/{item_id}/edit').status_code == 404
    assert post(client, f'/items/{item_id}/edit', {'title': 'Stolen'}).status_code == 404
    with app.app_context():
        assert db.session.get(Item, item_id).title == 'Blue Bottle'
