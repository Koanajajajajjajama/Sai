import os, tempfile, atexit, shutil
from pathlib import Path
from starlette.testclient import TestClient
import pytest
_tmp=tempfile.mkdtemp(prefix='geolens-test-')
atexit.register(shutil.rmtree,_tmp,ignore_errors=True)
os.environ['DATABASE_URL']='sqlite:///'+str(Path(_tmp)/'test.db')
os.environ['GEOLENS_HOSTED']='0'
os.environ.pop('RENDER_EXTERNAL_HOSTNAME',None)
for key in ('OPENAI_API_KEY','GEOCODER_URL','GEOCODER_API_KEY','SMTP_HOST','SMTP_FROM','PUBLIC_BASE_URL'):
    os.environ.pop(key,None)
@pytest.fixture(autouse=True)
def clear_rates():
    import platform_core
    platform_core.rates.clear()
    yield
