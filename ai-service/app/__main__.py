import uvicorn

from app.config import Settings


if __name__ == "__main__":
    uvicorn.run("app.main:app", host="0.0.0.0", port=Settings().ai_service_port)
