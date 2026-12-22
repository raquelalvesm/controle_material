
from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.responses import HTMLResponse

app = FastAPI(
    title="Controle de Material Permanente - JFPI",
    description="Sistema de gestão de bens permanentes da JFPI",
    version="1.0.0"
)

templates = Jinja2Templates(directory="app/templates")

app.mount(
    "/static",
    StaticFiles(directory="app/static"),
    name="static"
)

@app.get("/", response_class=HTMLResponse)
def inicio(request: Request):
    template = templates.get_template("login.html")

    return HTMLResponse(
        content=template.render({"request": request})
    )