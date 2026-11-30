from fastapi import FastAPI

app = FastAPI(
    title="SmartCampus API",
    description="API de monitoramento de dispositivos universitarios",
    version="1.0.0"
)


@app.get("/", tags=["Sistema"])
def root():
    return {
        "message": "Bem-vindo a SmartCampus API",
        "status": "running"
    }


@app.get("/health", tags=["Sistema"])
def health_check():
    return {
        "status": "ok"
    }
