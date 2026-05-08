from app import create_app, db
from sqlalchemy import text

app = create_app()

def actualizar_planes():
    with app.app_context():
        # SQL crudo para agregar columnas si no existen
        try:
            with db.engine.connect() as conn:
                # 1. Agregar columnas nuevas
                conn.execute(text("ALTER TABLE planes ADD COLUMN IF NOT EXISTS comision_porcentaje NUMERIC(5, 2) DEFAULT 5.00;"))
                conn.execute(text("ALTER TABLE planes ADD COLUMN IF NOT EXISTS tiene_predicciones BOOLEAN DEFAULT FALSE;"))
                
                # 2. Modificar límites para permitir NULL (sin límite)
                conn.execute(text("ALTER TABLE planes ALTER COLUMN limite_usuarios DROP NOT NULL;"))
                conn.execute(text("ALTER TABLE planes ALTER COLUMN limite_productos DROP NOT NULL;"))
                
                conn.commit()
            print("Tabla 'planes' actualizada exitosamente.")
        except Exception as e:
            print(f"Error al actualizar la BD: {e}")

if __name__ == "__main__":
    actualizar_planes()
