from app import create_app, db
from sqlalchemy import text

app = create_app()

def actualizar_clientes_soft_delete():
    with app.app_context():
        try:
            with db.engine.connect() as conn:
                # Agregar columna activo
                conn.execute(text("ALTER TABLE clientes_finales ADD COLUMN IF NOT EXISTS activo BOOLEAN DEFAULT TRUE;"))
                
                # Asegurar que los existentes sean True
                conn.execute(text("UPDATE clientes_finales SET activo = TRUE WHERE activo IS NULL;"))
                
                conn.commit()
            print("Tabla 'clientes_finales' actualizada con Soft Delete.")
        except Exception as e:
            print(f"Error al actualizar la BD: {e}")

if __name__ == "__main__":
    actualizar_clientes_soft_delete()
