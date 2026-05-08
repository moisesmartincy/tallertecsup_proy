from app import create_app, db
from sqlalchemy import text

app = create_app()

def actualizar_empresa_config():
    with app.app_context():
        try:
            with db.engine.connect() as conn:
                # Url del QR de cobro de la empresa
                conn.execute(text("ALTER TABLE empresas ADD COLUMN IF NOT EXISTS qr_cobro_url TEXT;"))
                
                # Costo estandar de delivery (para pre-llenar o usar de base)
                conn.execute(text("ALTER TABLE empresas ADD COLUMN IF NOT EXISTS costo_delivery_estandar NUMERIC(10, 2) DEFAULT 10.00;"))
                
                conn.commit()
            print("Tabla 'empresas' actualizada con config de cobro/delivery.")
        except Exception as e:
            print(f"Error al actualizar la BD: {e}")

if __name__ == "__main__":
    actualizar_empresa_config()
