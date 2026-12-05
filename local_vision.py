"""Local CPU inference; no image is transmitted to an AI API."""
import base64, os, threading, urllib.request, tempfile
from pathlib import Path
from collections import Counter
import cv2
import numpy as np
from PIL import Image
from io import BytesIO
LABELS="background aeroplane bicycle bird boat bottle bus car cat chair cow diningtable dog horse motorbike person pottedplant sheep sofa train tvmonitor".split()
LOCK=threading.Lock()
NET=None
def model():
    global NET
    if NET is None:
        root=Path(os.getenv("GL_MODEL_DIR","/tmp/geolens-model"));root.mkdir(parents=True,exist_ok=True)
        for name in ("deploy.prototxt","mobilenet_iter_73000.caffemodel"):
            dest=root/name
            if not dest.exists():
                url="https://raw.githubusercontent.com/chuanqi305/MobileNet-SSD/master/"+name
                with urllib.request.urlopen(url,timeout=40) as response:
                    data=response.read(32*1024*1024+1)
                if len(data)>32*1024*1024:raise ValueError("Model too large")
                tmp=dest.with_suffix(".tmp");tmp.write_bytes(data);tmp.replace(dest)
        NET=cv2.dnn.readNetFromCaffe(str(root/"deploy.prototxt"),str(root/"mobilenet_iter_73000.caffemodel"))
    return NET
def color(crop):
    im=Image.fromarray(cv2.cvtColor(crop,cv2.COLOR_BGR2RGB));im.thumbnail((80,80))
    q=im.quantize(colors=3).convert("RGB")
    return ["#%02x%02x%02x"%tuple(rgb) for count,rgb in sorted(q.getcolors(256),reverse=True)]
def detect_faces(im):
    root=Path(os.getenv("GL_MODEL_DIR","/tmp/geolens-model"));root.mkdir(parents=True,exist_ok=True)
    dest=root/"face_detection_yunet_2023mar.onnx"
    with LOCK:
        if not dest.exists():
            with urllib.request.urlopen("https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx",timeout=20) as response:
                data=response.read(2*1024*1024)
            tmp=dest.with_suffix(".tmp");tmp.write_bytes(data);tmp.replace(dest)
        h,w=im.shape[:2];scale=min(1,640/max(h,w));small=cv2.resize(im,(max(1,int(w*scale)),max(1,int(h*scale))))
        detector=cv2.FaceDetectorYN.create(str(dest),"",(small.shape[1],small.shape[0]),0.85,0.3,5000)
        _,faces=detector.detect(small)
        return 0 if faces is None else len(faces)

def analyze(image,has_gps):
    raw=base64.b64decode(image.split(",",1)[1]);im=cv2.imdecode(np.frombuffer(raw,np.uint8),cv2.IMREAD_COLOR)
    if im is None:raise ValueError("Invalid image")
    cv2.setNumThreads(1)
    h,w=im.shape[:2]
    with LOCK:
        net=model();net.setInput(cv2.dnn.blobFromImage(cv2.resize(im,(300,300)),0.007843,(300,300),127.5));out=net.forward()
    groups={}; detections=[]
    for det in out[0,0]:
        score=float(det[2]);idx=int(det[1])
        if score<0.55 or not 0<idx<len(LABELS):continue
        x1,y1,x2,y2=(det[3:7]*np.array([w,h,w,h])).astype(int)
        x1,x2=max(0,x1),min(w,x2);y1,y2=max(0,y1),min(h,y2)
        if x2<=x1 or y2<=y1:continue
        label=LABELS[idx];detections.append({"label":label,"score":round(score,3),"box":[round(x1/w,4),round(y1/h,4),round(x2/w,4),round(y2/h,4)]});g=groups.setdefault(label,{"label":label,"count":0,"colors":[]});g["count"]+=1;g["confidence"]=max(g.get("confidence",0),round(score*100,2))
        g["colors"]=list(dict.fromkeys(g["colors"]+color(im[y1:y2,x1:x2])))[:6]
    gray=cv2.cvtColor(im,cv2.COLOR_BGR2GRAY)
    face=cv2.CascadeClassifier(cv2.data.haarcascades+"haarcascade_frontalface_default.xml")
    faces=face.detectMultiScale(gray,scaleFactor=1.1,minNeighbors=8,minSize=(40,40))
    # Suppress overlapping face candidates, retaining the larger region.
    unique=[]
    for x,y,fw,fh in sorted(faces,key=lambda b:int(b[2])*int(b[3]),reverse=True):
        if any(max(0,min(x+fw,a+aw)-max(x,a))*max(0,min(y+fh,b+ah)-max(y,b)) > 0.45*min(fw*fh,aw*ah) for a,b,aw,ah in unique):continue
        unique.append((x,y,fw,fh))
    faces=unique
    face_note="Approximate frontal-face count (Haar fallback)."
    try:
        face_count=detect_faces(im);face_note="YuNet neural face detection, confidence threshold 85%."
    except Exception:
        face_count=len(faces)
    description=", ".join(str(g["count"])+" "+g["label"] for g in groups.values()) or "No supported object detected above the model threshold."
    return {"detections":detections,"objects":list(groups.values()),"ocr":[],"face_count":face_count,"face_notes":face_note,"scene":"Image analysis: "+description+". Dominant image colors: "+", ".join(color(im))+". Full scene classification is not available in this model.","landmarks":[],"locations":[],"provider":"Local MobileNet SSD","confidence_type":"Limited to 20 trained object classes; OCR and visual landmark geolocation are not supported."}
