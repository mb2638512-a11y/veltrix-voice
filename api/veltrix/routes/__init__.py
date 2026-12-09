"""Master FastAPI router aggregating all VELTRIX AI SaaS routes."""

from fastapi import APIRouter

from api.veltrix.routes.admin_routes import router as admin_router
from api.veltrix.routes.agent_wizard_routes import router as agent_wizard_router
from api.veltrix.routes.billing_routes import router as billing_router
from api.veltrix.routes.crm_and_calls_routes import router as crm_calls_router
from api.veltrix.routes.public_routes import router as public_router
from api.veltrix.routes.workspace_routes import router as workspace_router

veltrix_router = APIRouter()
veltrix_router.include_router(public_router)
veltrix_router.include_router(workspace_router)
veltrix_router.include_router(billing_router)
veltrix_router.include_router(agent_wizard_router)
veltrix_router.include_router(crm_calls_router)
veltrix_router.include_router(admin_router)
