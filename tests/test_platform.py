import io, uuid
from fastapi.testclient import TestClient
from PIL import Image
from app import app
import platform_core as core
import pytest
def guest():return TestClient(app,base_url='http://localhost')
def account():
    c=guest();email=uuid.uuid4().hex+'@example.test';pw='test-very-long-password'
    res=c.post('/api/auth/register',json={'name':'Photo Explorer','email':email,'password':pw,'confirm':pw})
    assert res.status_code==200,res.text
    return c,email,pw
def photo(fmt='JPEG'):
    out=io.BytesIO();Image.new('RGB',(320,240),'#7ebdba').save(out,fmt);return out.getvalue()
def submit(c,fmt='JPEG',raw=None,ai=False):
    r=c.post('/api/jobs',files={'file':('photo.'+fmt.lower(),raw if raw is not None else photo(fmt),'application/octet-stream')},data={'ai':str(ai).lower(),'geo':'false'})
    assert r.status_code==202,r.text
    return c.get('/api/jobs/'+r.json()['id']).json()
def test_account_flow():
    c=guest();assert 'Welcome back' in c.get('/').text
    assert c.post('/api/auth/register',json={'name':'Test','email':'invalid','password':'123','confirm':'123'}).status_code==400
    c,email,pw=account();assert c.get('/api/me').json()['email']==email
    assert 'Image intelligence' in c.get('/').text
    assert c.post('/api/auth/register',json={'name':'Same','email':email,'password':pw,'confirm':pw}).status_code==409
    assert c.post('/api/auth/logout').status_code==200
    assert c.get('/api/jobs').status_code==401
    assert c.post('/api/auth/login',json={'email':email,'password':'bad'}).status_code==401
    assert c.post('/api/auth/login',json={'email':email,'password':pw,'remember':True}).status_code==200
    assert c.get('/api/me').json()['name']=='Photo Explorer'
def test_history_isolation_and_deletion():
    c,email,pw=account();other,_,_=account()
    job=submit(c);assert job['status']=='partial' and job['result']['image']['width']==320
    jid=job['id'];assert c.get('/api/jobs').json()[0]['id']==jid
    assert other.get('/api/jobs/'+jid).status_code==404
    assert other.get('/api/jobs/'+jid+'/report/pdf').status_code==404
    assert other.delete('/api/jobs/'+jid).status_code==200
    assert c.get('/api/jobs/'+jid).status_code==200
    assert c.get('/api/jobs/'+jid+'/report/pdf').content.startswith(b'%PDF')
    assert c.get('/api/jobs/'+jid+'/report/json').json()['filename']=='photo.jpeg'
    assert c.get('/api/jobs/'+jid+'/report/csv').status_code==200
    assert c.patch('/api/jobs/'+jid+'/location',json={'city':'Paris','country':'France'}).status_code==200
    assert c.get('/api/jobs/'+jid).json()['result']['method']=='manual'
    assert c.delete('/api/jobs/'+jid).status_code==200
    assert c.get('/api/jobs/'+jid).status_code==404
    assert c.request('DELETE','/api/me',json={'password':pw}).status_code==200
    assert c.post('/api/auth/login',json={'email':email,'password':pw}).status_code==401
@pytest.mark.parametrize('fmt',['JPEG','PNG','WEBP','BMP','TIFF'])
def test_formats(fmt):
    c,_,_=account();job=submit(c,fmt)
    assert job['status']=='partial',job
    assert job['result']['image']['format']==fmt
def test_heic():
    from pillow_heif import from_pillow
    out=io.BytesIO();from_pillow(Image.new('RGB',(96,64),'blue')).save(out)
    c,_,_=account();job=submit(c,'HEIC',raw=out.getvalue());assert job['status']=='partial',job
    assert job['result']['image']['format'] in ('HEIF','HEIC')
def test_corruption_and_profile():
    c,_,_=account();job=submit(c,raw=b'invalid');assert job['status']=='failed'
    assert c.patch('/api/me',json={'name':'New name'}).status_code==200
    assert c.post('/api/me/avatar',files={'file':('avatar.jpg',photo(),'image/jpeg')}).status_code==200
    assert c.get('/api/me').json()['avatar'].startswith('data:image/jpeg;base64,')
def test_ai_mock_and_failure(monkeypatch):
    c,_,_=account();monkeypatch.setenv('OPENAI_API_KEY','mock-only')
    monkeypatch.setattr(core,'run_vision',lambda image,gps:{'objects':[{'label':'vehicle','count':1}],'ocr':['TEST'],'face_count':0,'face_notes':'','scene':'outdoor','landmarks':[],'locations':[]})
    job=submit(c,ai=True);assert job['result']['vision']['objects'][0]['label']=='vehicle'
    def fail(*args):raise RuntimeError('provider error')
    monkeypatch.setattr(core,'run_vision',fail)
    job=submit(c,ai=True);assert job['status']=='partial' and 'vision' not in job['result']
def test_reset_and_verification_mocked(monkeypatch):
    links=[]
    monkeypatch.setenv('SMTP_HOST','mock')
    monkeypatch.setenv('SMTP_FROM','test@example.test')
    monkeypatch.setenv('PUBLIC_BASE_URL','https://example.test')
    monkeypatch.setattr(core,'send_email',lambda to,subject,body:links.append(body) or True)
    c,email,pw=account()
    raw=links[-1].split('token=')[1].splitlines()[0]
    assert c.post('/api/auth/verify',json={'token':raw}).status_code==200
    assert c.get('/api/me').json()['verified']==1
    assert c.post('/api/auth/verify',json={'token':raw}).status_code==400
    assert c.post('/api/auth/forgot',json={'email':email}).status_code==200
    raw=links[-1].split('token=')[1].splitlines()[0]
    assert c.post('/api/auth/reset',json={'token':raw,'password':'new-password-1234','confirm':'new-password-1234'}).status_code==200
    assert c.get('/api/me').status_code==401
    assert c.post('/api/auth/login',json={'email':email,'password':'new-password-1234'}).status_code==200
