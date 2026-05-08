from app import create_app, db
from app.models import InventarioDetalle
import sqlalchemy

app = create_app()

with app.app_context():
    # Inspection to check if table exists
    inspector = sqlalchemy.inspect(db.engine)
    if not inspector.has_table("inventario_detalle"):
        print("Creando tabla inventario_detalle...")
        InventarioDetalle.__table__.create(db.engine)
        print("Tabla creada exitosamente.")
    else:
        print("La tabla inventario_detalle ya existe.")
