from app import create_app, db
from sqlalchemy import text

app = create_app()

def actualizar_bd():
    with app.app_context():
        try:
            with db.engine.connect() as conn:
                conn.execute(text("ALTER TABLE empresas ADD COLUMN IF NOT EXISTS descripcion TEXT;"))
                conn.commit()
            print("Columna 'descripcion' agregada exitosamente.")
        except Exception as e:
            print(f"Error al actualizar la BD: {e}")

if __name__ == "__main__":
    actualizar_bd()
