import os
import uuid
import sqlite3
import asyncio
from typing import List
from fastapi import FastAPI, UploadFile, File, Form
from pydantic import BaseModel
from fastapi.responses import JSONResponse
from langchain_community.document_loaders import TextLoader, PDFPlumberLoader, UnstructuredExcelLoader
from langchain.text_splitter import RecursiveCharacterTextSplitter
from langchain.embeddings import OllamaEmbeddings
from langchain.vectorstores import Chroma
from langchain.chains import RetrievalQA
from langchain_community.llms import Ollama
from sqlalchemy import create_engine, text

# === CONFIGURATION ===
CHROMA_PATH = "chroma_db"
DOCUMENTS_PATH = "./documents"
SQLITE_DB_PATH = "data/chat_history.db"
OLLAMA_MODEL = "mistral:latest"

os.makedirs(DOCUMENTS_PATH, exist_ok=True)

# === INIT VECTOR DB ===
embedding = OllamaEmbeddings(model=OLLAMA_MODEL)
vectordb = Chroma(persist_directory=CHROMA_PATH, embedding_function=embedding)

# === INIT CHAT CHAIN ===
retriever = vectordb.as_retriever()
qa = RetrievalQA.from_chain_type(llm=Ollama(model=OLLAMA_MODEL), retriever=retriever)

# === INIT SQLITE FOR CHAT HISTORY ===
conn = sqlite3.connect(SQLITE_DB_PATH, check_same_thread=False)
c = conn.cursor()
c.execute('''CREATE TABLE IF NOT EXISTS chat_history (
                id TEXT PRIMARY KEY,
                user_id TEXT,
                question TEXT,
                answer TEXT,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
            )''')
conn.commit()

# === FASTAPI INIT ===
app = FastAPI()

class ChatRequest(BaseModel):
    user_id: str
    message: str

@app.post("/chat")
async def chat(request: ChatRequest):
    # Retrieve answer
    answer = qa.run(request.message)

    # Save chat history
    chat_id = str(uuid.uuid4())
    c.execute("INSERT INTO chat_history (id, user_id, question, answer) VALUES (?, ?, ?, ?)",
              (chat_id, request.user_id, request.message, answer))
    conn.commit()

    return {"answer": answer}

@app.post("/upload")
async def upload_file(file: UploadFile = File(...)):
    if os.path.exists(file_path):
        os.remove(file_path)

    file_path = os.path.join(DOCUMENTS_PATH, file.filename)
    with open(file_path, "wb") as f:
        content = await file.read()
        f.write(content)

    documents = []
    if file.filename.endswith(".txt"):
        loader = TextLoader(file_path)
        documents = loader.load()
    elif file.filename.endswith(".pdf"):
        loader = PDFPlumberLoader(file_path)
        documents = loader.load()
    elif file.filename.endswith(".xls") or file.filename.endswith(".xlsx"):
        loader = UnstructuredExcelLoader(file_path)
        documents = loader.load()
    else:
        return JSONResponse(status_code=400, content={"error": "Unsupported file format."})

    # Split and add to vectorstore
    splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=200)
    docs = splitter.split_documents(documents)
    vectordb.add_documents(docs)
    vectordb.persist()

    return {"message": f"{file.filename} processed and added to vector store."}

@app.get("/history/{user_id}")
def get_history(user_id: str):
    c.execute("SELECT question, answer, timestamp FROM chat_history WHERE user_id = ? ORDER BY timestamp DESC", (user_id,))
    rows = c.fetchall()
    return [{"question": row[0], "answer": row[1], "timestamp": row[2]} for row in rows]

@app.on_event("shutdown")
def shutdown():
    conn.close()