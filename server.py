import os, sqlite3, secrets, hashlib, hmac, time
from pathlib import Path
from typing import Optional
import httpx
from fastapi import FastAPI, Request, HTTPException, UploadFile, File, Form
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pypdf import PdfReader
from io import BytesIO

ROOT = Path(__file__).parent
DB_PATH = os.getenv("DATABASE_PATH", str(ROOT / "cosmora.db"))
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
MAX_MESSAGE_CHARS = int(os.getenv("MAX_MESSAGE_CHARS", "12000"))
RATE_LIMIT_PER_MINUTE = int(os.getenv("RATE_LIMIT_PER_MINUTE", "20"))
app = FastAPI(title="COSMORA AI")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

def db():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con

def init_db():
    with db() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS chats (
            id TEXT PRIMARY KEY, title TEXT NOT NULL, messages TEXT NOT NULL,
            created REAL NOT NULL, updated REAL NOT NULL)""")
        con.execute("""CREATE TABLE IF NOT EXISTS limits (
            ip TEXT NOT NULL, minute INTEGER NOT NULL, count INTEGER NOT NULL,
            PRIMARY KEY(ip, minute))""")
init_db()

def rate_check(ip):
    minute = int(time.time() // 60)
    with db() as con:
        row = con.execute("SELECT count FROM limits WHERE ip=? AND minute=?", (ip, minute)).fetchone()
        count = row["count"] if row else 0
        if count >= RATE_LIMIT_PER_MINUTE:
            raise HTTPException(429, "Çok fazla istek. Bir dakika sonra tekrar dene.")
        con.execute("INSERT INTO limits(ip,minute,count) VALUES(?,?,1) ON CONFLICT(ip,minute) DO UPDATE SET count=count+1",
                    (ip, minute))

@app.get("/", response_class=HTMLResponse)
async def home():
    return (ROOT / "static" / "index.html").read_text(encoding="utf-8")

@app.get("/api/config")
async def config():
    return {"model": GROQ_MODEL, "provider": "Groq", "image_enabled": bool(os.getenv("IMAGE_API_URL") and os.getenv("IMAGE_API_KEY"))}

@app.get("/api/chats")
async def list_chats():
    with db() as con:
        rows = con.execute("SELECT id,title,created,updated FROM chats ORDER BY updated DESC LIMIT 100").fetchall()
    return [dict(r) for r in rows]

@app.get("/api/chats/{chat_id}")
async def get_chat(chat_id: str):
    import json
    with db() as con:
        row = con.execute("SELECT * FROM chats WHERE id=?", (chat_id,)).fetchone()
    if not row: raise HTTPException(404, "Sohbet bulunamadı")
    return {"id": row["id"], "title": row["title"], "messages": json.loads(row["messages"])}

@app.delete("/api/chats/{chat_id}")
async def delete_chat(chat_id: str):
    with db() as con: con.execute("DELETE FROM chats WHERE id=?", (chat_id,))
    return {"ok": True}

@app.post("/api/chat")
async def chat(request: Request):
    import json
    if not GROQ_API_KEY:
        raise HTTPException(503, "Sunucu yöneticisi henüz GROQ_API_KEY eklememiş.")
    ip = request.client.host if request.client else "unknown"
    rate_check(ip)
    data = await request.json()
    message = str(data.get("message", "")).strip()
    history = data.get("history", [])
    chat_id = str(data.get("chat_id") or secrets.token_urlsafe(10))
    if not message: raise HTTPException(400, "Mesaj boş olamaz.")
    if len(message) > MAX_MESSAGE_CHARS: raise HTTPException(413, "Mesaj çok uzun.")
    safe_history = []
    for item in history[-16:]:
        role = item.get("role")
        content = item.get("content")
        if role in ("user", "assistant") and isinstance(content, str):
            safe_history.append({"role": role, "content": content[:MAX_MESSAGE_CHARS]})
    messages = [{"role":"system","content":"Sen COSMORA AI adlı yardımcı bir asistansın. Türkçe yanıt verebilirsin. Açık, doğru ve yararlı ol. Bilmediğin şeyi uydurma."}]
    messages.extend(safe_history)
    messages.append({"role":"user","content":message})
    try:
        async with httpx.AsyncClient(timeout=90) as client:
            resp = await client.post("https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {GROQ_API_KEY}", "Content-Type":"application/json"},
                json={"model": GROQ_MODEL, "messages": messages, "temperature":0.7})
        if resp.status_code >= 400:
            detail = "Groq API isteği başarısız."
            try: detail = resp.json().get("error",{}).get("message",detail)
            except Exception: pass
            raise HTTPException(resp.status_code if resp.status_code < 500 else 502, detail[:500])
        answer = resp.json()["choices"][0]["message"]["content"]
    except httpx.TimeoutException:
        raise HTTPException(504, "AI yanıtı zaman aşımına uğradı.")
    except httpx.HTTPError:
        raise HTTPException(502, "AI servisine bağlanılamadı.")
    messages_out = safe_history + [{"role":"user","content":message},{"role":"assistant","content":answer}]
    title = message[:48] + ("…" if len(message)>48 else "")
    with db() as con:
        con.execute("""INSERT INTO chats(id,title,messages,created,updated) VALUES(?,?,?,?,?)
          ON CONFLICT(id) DO UPDATE SET messages=excluded.messages, updated=excluded.updated""",
          (chat_id,title,json.dumps(messages_out,ensure_ascii=False),time.time(),time.time()))
    return {"answer":answer,"chat_id":chat_id,"model":GROQ_MODEL}

@app.post("/api/upload")
async def upload(file: UploadFile = File(...)):
    name = (file.filename or "dosya").lower()
    raw = await file.read()
    if len(raw) > 8 * 1024 * 1024: raise HTTPException(413, "Dosya en fazla 8 MB olabilir.")
    if name.endswith(".txt"):
        try: text = raw.decode("utf-8")
        except UnicodeDecodeError: raise HTTPException(400, "TXT dosyası UTF-8 olmalı.")
    elif name.endswith(".pdf"):
        try: text = "\n".join(p.extract_text() or "" for p in PdfReader(BytesIO(raw)).pages)
        except Exception: raise HTTPException(400, "PDF okunamadı.")
    else:
        raise HTTPException(415, "Şimdilik yalnızca PDF ve TXT destekleniyor.")
    return {"filename":file.filename,"text":text[:20000]}

@app.post("/api/image")
async def image(request: Request):
    # Optional OpenAI-compatible image provider. Configure URL and key in hosting environment.
    url, key = os.getenv("IMAGE_API_URL"), os.getenv("IMAGE_API_KEY")
    if not url or not key:
        raise HTTPException(503, "Görsel üretim servisi yapılandırılmamış. IMAGE_API_URL ve IMAGE_API_KEY gerekli.")
    data = await request.json()
    prompt = str(data.get("prompt","")).strip()
    if not prompt or len(prompt)>1500: raise HTTPException(400,"Geçerli bir görsel açıklaması yaz.")
    async with httpx.AsyncClient(timeout=120) as client:
        r = await client.post(url, headers={"Authorization":f"Bearer {key}","Content-Type":"application/json"},
                              json={"prompt":prompt})
    if r.status_code >= 400: raise HTTPException(502,"Görsel servisi isteği başarısız.")
    payload = r.json()
    return {"url": payload.get("data",[{}])[0].get("url") or payload.get("url")}

app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")
