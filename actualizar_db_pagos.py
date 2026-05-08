from app import create_app, db
from sqlalchemy import text

app = create_app()

def actualizar_bd():
    with app.app_context():
        # Ejecutamos sentencias SQL crudas para agregar las columnas faltantes
        # Esto evita tener que configurar Alembic/Flask-Migrate por ahora
        try:
            with db.engine.connect() as conn:
                conn.execute(text("ALTER TABLE empresas ADD COLUMN IF NOT EXISTS estado_registro VARCHAR(20) DEFAULT 'Activo';"))
                conn.execute(text("ALTER TABLE empresas ADD COLUMN IF NOT EXISTS comprobante_pago_url TEXT;"))
                conn.commit()
            print("Base de datos actualizada correctamente con las nuevas columnas.")
        except Exception as e:
            print(f"Error al actualizar la BD: {e}")

if __name__ == "__main__":
    actualizar_bd()
