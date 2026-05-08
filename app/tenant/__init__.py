from flask import Blueprint

tenant_bp = Blueprint('tenant', __name__)

from app.tenant import routes