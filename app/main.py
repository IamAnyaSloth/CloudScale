from fastapi import FastAPI
import socket, time, hashlib
app = FastAPI()
@app.get('/')
def home():
    return {'status':'ok','equipo':socket.gethostname()}
@app.get('/work')
def work():
    end = time.monotonic() + 0.15
    while time.monotonic() < end:
        hashlib.pbkdf2_hmac('sha256', b'cloudscale', b'demo', 10000)
    return {'equipo':socket.gethostname()}
