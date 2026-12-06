from fastapi import FastAPI
import psutil

app = FastAPI(title="ObServer")

@app.get("/")
def root():
    return {"status": "ok"}

@app.get("/api/metrics/current")
def current_metrics():
    mem = psutil.virtual_memory()
    disk = psutil.disk_usage("/")
    return {
        "cpu_percent": psutil.cpu_percent(interval=0.5),
        "ram_percent": mem.percent,
        "disk_percent": disk.percent,
    }