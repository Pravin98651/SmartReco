"""
app/products/router.py — Product CRUD endpoints + browsing views.

Includes both HTML (Jinja2) and JSON API routes.
"""
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user, get_current_user_optional, require_admin
from app.db.models import Product, User
from app.db.session import get_db
from app.products.schemas import ProductCreate, ProductOut, ProductUpdate
from app.products.service import ProductService

router = APIRouter(tags=["products"])
templates = Jinja2Templates(directory="templates")


# ─── HTML / browsing views ────────────────────────────────────────────────

@router.get("/", response_class=HTMLResponse)
async def index(
    request: Request,
    search: str = Query(default="", alias="q"),
    category: str = Query(default=""),
    page: int = Query(default=1, ge=1),
    current_user: Optional[User] = Depends(get_current_user_optional),
    db: AsyncSession = Depends(get_db),
):
    page_size = 12
    offset = (page - 1) * page_size

    query = select(Product).where(Product.is_deleted == False)
    if search:
        query = query.where(
            or_(
                Product.title.ilike(f"%{search}%"),
                Product.description.ilike(f"%{search}%"),
                Product.category.ilike(f"%{search}%"),
            )
        )
    if category:
        query = query.where(Product.category == category)

    total_result = await db.execute(
        select(func.count()).select_from(query.subquery())
    )
    total = total_result.scalar() or 0

    result = await db.execute(
        query.order_by(Product.enrollment_count.desc()).offset(offset).limit(page_size)
    )
    products = result.scalars().all()

    # Get distinct categories
    cats_result = await db.execute(
        select(Product.category).where(Product.is_deleted == False).distinct()
    )
    categories = sorted([r[0] for r in cats_result.all() if r[0]])

    return templates.TemplateResponse(
        "index.html",
        {
            "request": request,
            "products": products,
            "search": search,
            "category": category,
            "categories": categories,
            "page": page,
            "page_size": page_size,
            "total": total,
            "total_pages": max(1, (total + page_size - 1) // page_size),
            "current_user": current_user,
        },
    )


@router.get("/products/{product_id}", response_class=HTMLResponse)
async def product_detail(
    request: Request,
    product_id: uuid.UUID,
    current_user: Optional[User] = Depends(get_current_user_optional),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Product).where(Product.id == product_id, Product.is_deleted == False)
    )
    product = result.scalars().first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    return templates.TemplateResponse(
        "product.html",
        {"request": request, "product": product, "current_user": current_user},
    )


# ─── Admin CRUD views ────────────────────────────────────────────────────

@router.get("/admin/products", response_class=HTMLResponse)
async def admin_products(
    request: Request,
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Product).where(Product.is_deleted == False).order_by(Product.created_at.desc())
    )
    products = result.scalars().all()
    
    pending_sync_count_result = await db.execute(
        select(func.count()).select_from(Product).where(Product.sync_pending == True, Product.is_deleted == False)
    )
    pending_sync_count = pending_sync_count_result.scalar() or 0
    
    return templates.TemplateResponse(
        "admin/products.html",
        {
            "request": request, 
            "products": products, 
            "current_user": current_user,
            "pending_sync_count": pending_sync_count
        },
    )


@router.post("/admin/products/resync", dependencies=[Depends(require_admin)])
async def force_resync(db: AsyncSession = Depends(get_db)):
    from app.products.vector import get_qdrant_service
    
    result = await db.execute(
        select(Product).where(Product.sync_pending == True, Product.is_deleted == False)
    )
    pending = result.scalars().all()
    
    qdrant_service = await get_qdrant_service()
    results = []
    
    for product in pending:
        try:
            await qdrant_service.upsert_product(product)
            product.sync_pending = False
            results.append({"id": str(product.id), "status": "synced"})
        except Exception as e:
            results.append({"id": str(product.id), "status": "failed", "error": str(e)})
            
    await db.commit()
    return {"resynced": len(results), "details": results}


@router.post("/admin/products/create", response_class=HTMLResponse)
async def admin_create_product(
    request: Request,
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    form = await request.form()
    try:
        data = ProductCreate(
            title=form.get("title", ""),
            description=form.get("description", ""),
            category=form.get("category", ""),
            price=float(form.get("price", 0)),
            instructor=form.get("instructor", ""),
            level=form.get("level", "Beginner"),
            duration_hours=float(form.get("duration_hours", 0)),
            tags=[t.strip() for t in form.get("tags", "").split(",") if t.strip()],
            image_url=form.get("image_url", ""),
            rating=float(form.get("rating", 0)),
            enrollment_count=int(form.get("enrollment_count", 0)),
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

    svc = ProductService(db)
    await svc.create(data)
    return RedirectResponse("/admin/products", status_code=302)


@router.post("/admin/products/{product_id}/edit", response_class=HTMLResponse)
async def admin_edit_product(
    request: Request,
    product_id: uuid.UUID,
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    form = await request.form()
    data = ProductUpdate(
        title=form.get("title") or None,
        description=form.get("description") or None,
        category=form.get("category") or None,
        price=float(form.get("price")) if form.get("price") else None,
        instructor=form.get("instructor") or None,
        level=form.get("level") or None,
        duration_hours=float(form.get("duration_hours")) if form.get("duration_hours") else None,
        tags=[t.strip() for t in form.get("tags", "").split(",") if t.strip()] or None,
        image_url=form.get("image_url") or None,
        rating=float(form.get("rating")) if form.get("rating") else None,
        enrollment_count=int(form.get("enrollment_count")) if form.get("enrollment_count") else None,
    )
    svc = ProductService(db)
    product = await svc.update(product_id, data)
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    return RedirectResponse("/admin/products", status_code=302)


@router.post("/admin/products/{product_id}/delete")
async def admin_delete_product(
    product_id: uuid.UUID,
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    svc = ProductService(db)
    deleted = await svc.delete(product_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Product not found")
    return RedirectResponse("/admin/products", status_code=302)


# ─── JSON API ────────────────────────────────────────────────────────────

@router.get("/api/products", response_model=list[ProductOut])
async def api_list_products(
    search: str = Query(default=""),
    category: str = Query(default=""),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
):
    query = select(Product).where(Product.is_deleted == False)
    if search:
        query = query.where(
            or_(
                Product.title.ilike(f"%{search}%"),
                Product.category.ilike(f"%{search}%"),
            )
        )
    if category:
        query = query.where(Product.category == category)
    result = await db.execute(
        query.order_by(Product.enrollment_count.desc()).offset(offset).limit(limit)
    )
    return result.scalars().all()


@router.post("/api/products", response_model=ProductOut, status_code=201)
async def api_create_product(
    data: ProductCreate,
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    svc = ProductService(db)
    return await svc.create(data)


@router.put("/api/products/{product_id}", response_model=ProductOut)
async def api_update_product(
    product_id: uuid.UUID,
    data: ProductUpdate,
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    svc = ProductService(db)
    product = await svc.update(product_id, data)
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    return product


@router.delete("/api/products/{product_id}", status_code=204)
async def api_delete_product(
    product_id: uuid.UUID,
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    svc = ProductService(db)
    deleted = await svc.delete(product_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Product not found")
