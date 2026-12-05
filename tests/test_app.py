import io, sys, warnings
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PIL import Image, ImageDraw
from PIL.TiffImagePlugin import IFDRational
from fastapi.testclient import TestClient
import app as service

client=TestClient(service.app,base_url="http://localhost")
assert client.post("/api/auth/register",json={"name":"Regression","email":"regression@example.test","password":"test-password-12345","confirm":"test-password-12345"}).status_code==200

def make_photo(gps=None,fmt='JPEG',corrupt=False):
    im=Image.new('RGB',(320,200),'#b6d2de'); d=ImageDraw.Draw(im); d.rectangle((40,85,270,185),fill='#c5aa8c'); d.rectangle((130,30,180,185),fill='#886f52')
    buf=io.BytesIO(); exif=Image.Exif(); exif[271]='Example Camera';exif[272]='Test Model'
    if gps is not None: exif[34853]=gps
    if corrupt: im.save(buf,fmt,exif=b'Exif\x00\x00II\x2a\x00\xff\xff\xff\x7f')
    elif fmt=='JPEG': im.save(buf,fmt,exif=exif)
    else: im.save(buf,fmt)
    return buf.getvalue()

def gps_fields():
    r=IFDRational
    return {1:'S',2:(r(12),r(30),r(0)),3:'W',4:(r(77),r(15),r(30)),5:1,6:r(15),7:(r(10),r(11),r(25,2)),16:'T',17:r(135),29:'2026:12:04'}

def analyze(raw,name='test.jpg'):
    res=client.post('/api/analyze',files={'file':(name,raw,'image/jpeg')}); assert res.status_code==200,res.text; return res.json()

def test_photo_with_gps():
    r=analyze(make_photo(gps_fields())); assert r['method']=='gps'; assert r['gps']['latitude']==-12.5; assert abs(r['gps']['longitude']+77.25833333)<1e-7; assert r['gps']['altitude_m']==-15; assert r['gps']['direction_deg']==135; assert r['gps']['timestamp_utc']=='2026-12-04T10:11:12.5Z'; assert r['camera']['make']=='Example Camera'; assert r['confidence'] is None

def test_photo_without_gps():
    r=analyze(make_photo()); assert r['method']=='none' and r['gps'] is None

def test_landmark_ai_contract_mocked(monkeypatch):
    raw=make_photo(); monkeypatch.setattr(service,'run_ai',lambda _: {'candidates':[{'landmark':'Eiffel Tower','city':'Paris','state':'Île-de-France','country':'France','confidence':96,'explanation':'Iron lattice tower and distinctive silhouette','confidence_reason':'Distinctive landmark'}],'explanation':'Possible public landmark','map_threshold':85,'confidence_type':'subjective'})
    res=client.post('/api/ai?consent=true',files={'file':('landmark.jpg',raw,'image/jpeg')}); assert res.status_code==200; data=res.json(); assert data['candidates'][0]['confidence']==96; assert 'latitude' not in data['candidates'][0]

def test_unknown_building_ai_abstention_mocked(monkeypatch):
    monkeypatch.setattr(service,'run_ai',lambda _: {'candidates':[],'explanation':'Generic building; no reliable geographic evidence','map_threshold':85,'confidence_type':'subjective'})
    res=client.post('/api/ai?consent=true',files={'file':('unknown.jpg',make_photo(),'image/jpeg')}); assert res.status_code==200 and res.json()['candidates']==[]

def test_screenshot():
    r=analyze(make_photo(fmt='PNG'),'screenshot.png'); assert r['image']['format']=='PNG'; assert r['gps'] is None and r['method']=='none'

def test_corrupted_exif():
    r=analyze(make_photo(corrupt=True)); assert r['gps'] is None and r['method']=='none'

def test_invalid_gps():
    g=gps_fields(); g[2]=(IFDRational(91),IFDRational(0),IFDRational(0));r=analyze(make_photo(g));assert r['gps'] is None and r['warnings']

def test_corrupt_file():
    assert client.post('/api/analyze',files={'file':('bad.jpg',b'not an image','image/jpeg')}).status_code==400

def test_consent_and_priority():
    f={'file':('x.jpg',make_photo(),'image/jpeg')}; assert client.post('/api/ai',files=f).status_code==403
    f={'file':('x.jpg',make_photo(gps_fields()),'image/jpeg')}; assert client.post('/api/ai?consent=true',files=f).status_code==409
    assert client.post('/api/reverse',json={'latitude':0,'longitude':0}).status_code==403
    assert client.post('/api/place',json={'city':'Paris','country':'France'}).status_code==403

def test_reverse_geocoding_mocked(monkeypatch):
    monkeypatch.setattr(service,'geocode',lambda *a,**kw:{'display_name':'Paris, France','address':{'city':'Paris','state':'Île-de-France','country':'France'}})
    res=client.post('/api/reverse',json={'latitude':48.8,'longitude':2.3,'consent':True});assert res.status_code==200 and res.json()['location']['city']=='Paris'

def test_place_centroid_and_ambiguity_mocked(monkeypatch):
    rows=[{'name':'Paris','addresstype':'city','lat':'48.85','lon':'2.35','address':{'city':'Paris','country':'France','state':'Île-de-France'}}]
    monkeypatch.setattr(service,'geocode',lambda *a,**kw:rows)
    res=client.post('/api/place',json={'city':'Paris','country':'France','consent':True}); assert res.status_code==200 and 'not image GPS' in res.json()['map_location']['source']
    assert client.post('/api/place',json={'city':'Paris','country':'USA','consent':True}).status_code==404

def test_pdf_export():
    r=analyze(make_photo(gps_fields())); res=client.post('/api/report',json={'record':r});assert res.status_code==200 and res.content.startswith(b'%PDF')

def test_cross_origin_blocked():
    res=client.post('/api/reverse',json={},headers={'Origin':'https://other.example'});assert res.status_code==403

def test_hosted_protection(monkeypatch):
    monkeypatch.setattr(service,'HOSTED',True)
    guest=TestClient(service.app,base_url='http://localhost')
    assert guest.get('/healthz').status_code==200
    assert guest.get('/').status_code==200
    assert 'Welcome back' in guest.get('/').text
    assert guest.get('/api/jobs').status_code==401
    assert client.post('/api/analyze',files={'file':('test.jpg',make_photo(),'image/jpeg')}).status_code==410
