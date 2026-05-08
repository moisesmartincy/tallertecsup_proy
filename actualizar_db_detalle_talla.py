from app import create_app, db
from sqlalchemy import text, inspect

app = create_app()

def actualizar_db():
    with app.app_context():
        inspector = inspect(db.engine)
        columns = [col['name'] for col in inspector.get_columns('detalle_ventas')]
        
        if 'talla' not in columns:
            print("Agregando columna 'talla' a tabla 'detalle_ventas'...")
            with db.engine.connect() as conn:
                conn.execute(text("ALTER TABLE detalle_ventas ADD COLUMN talla VARCHAR(20)"))
                conn.commit()
            print("¡Columna agregada con éxito!")
        else:
            print("La columna 'talla' ya existe.")

if __name__ == "__main__":
    actualizar_db()
