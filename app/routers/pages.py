from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.auth import require_admin
from app.database import get_db
from app.models import WorkspaceNode
from app.patterns.composite import build_tree, path_of

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")


def page_context(request: Request, db: Session):
    token_user = None
    token = request.cookies.get("workspace_token")
    if token:
        try:
            from jose import jwt
            from app.config import settings
            payload = jwt.decode(token, settings.SECRET_KEY, algorithms=["HS256"])
            from app.models import User
            token_user = db.get(User, int(payload["sub"]))
        except Exception:
            token_user = None
    return {"request": request, "current_user": token_user}


@router.get("/", response_class=HTMLResponse)
async def landing(request: Request, db: Session = Depends(get_db)):
    return templates.TemplateResponse(request, "landing.html", page_context(request, db))


@router.get("/login", response_class=HTMLResponse)
async def login_page(request: Request, db: Session = Depends(get_db)):
    return templates.TemplateResponse(request, "login.html", page_context(request, db))


@router.get("/register", response_class=HTMLResponse)
async def register_page(request: Request, db: Session = Depends(get_db)):
    return templates.TemplateResponse(request, "register.html", page_context(request, db))


@router.get("/explore", response_class=HTMLResponse)
async def explore(request: Request, db: Session = Depends(get_db)):
    context = page_context(request, db)
    if not context["current_user"]:
        from fastapi.responses import RedirectResponse
        return RedirectResponse(url="/login?error=Please+login+to+explore", status_code=303)
    return templates.TemplateResponse(request, "explore.html", context)


@router.get("/workspaces/{workspace_id}", response_class=HTMLResponse)
async def workspace_detail(workspace_id: int, request: Request, db: Session = Depends(get_db)):
    context = page_context(request, db)
    if not context["current_user"]:
        from fastapi.responses import RedirectResponse
        return RedirectResponse(url="/login?error=Please+login+to+view+this+workspace", status_code=303)

    workspace = db.get(WorkspaceNode, workspace_id)
    if not workspace or not workspace.is_active:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Workspace not found")

    all_nodes = db.query(WorkspaceNode).all()
    by_id = {node.id: node for node in all_nodes}
    tree = build_tree(all_nodes)
    context.update({
        "workspace": workspace,
        "path": path_of(workspace, by_id),
        "tree": tree,
    })
    return templates.TemplateResponse(request, "workspace_detail.html", context)


@router.get("/admin/workspaces", response_class=HTMLResponse)
async def admin_workspaces(request: Request, user=Depends(require_admin), db: Session = Depends(get_db)):
    nodes = db.query(WorkspaceNode).all()
    tree = build_tree(nodes)
    context = page_context(request, db)
    context.update({
        "tree": tree,
        "tree_lines": tree.describe() if tree else [],
    })
    return templates.TemplateResponse(request, "admin/workspaces.html", context)
