import os, tempfile, atexit, shutil
from pathlib import Path
from starlette.testclient import TestClient
import pytest
_tmp=tempfile.mkdtemp(prefix='geolens-test-')
atexit.register(shutil.rmtree,_tmp,ignore_errors=True)
os.environ['DATABASE_URL']='sqlite:///'+str(Path(_tmp)/'test.db')
if os.getenv('GITHUB_ACTIONS')=='true' and os.getenv('GL_CI_POSTGRES_URL')=='postgresql://geolens_ci:ci_test_only@127.0.0.1:5432/geolens_ci':
    os.environ['DATABASE_URL']=os.environ['GL_CI_POSTGRES_URL']
os.environ['GEOLENS_HOSTED']='0'
os.environ.pop('RENDER_EXTERNAL_HOSTNAME',None)
for key in ('OPENAI_API_KEY','GEOCODER_URL','GEOCODER_API_KEY','SMTP_HOST','SMTP_FROM','PUBLIC_BASE_URL'):
    os.environ.pop(key,None)
@pytest.fixture(autouse=True)
def clear_rates():
    import platform_core
    platform_core.rates.clear()
    yield
