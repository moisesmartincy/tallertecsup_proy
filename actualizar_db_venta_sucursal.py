from app import create_app, db
from sqlalchemy import text, inspect

app = create_app()

def actualizar_db():
    with app.app_context():
        inspector = inspect(db.engine)
        columns = [col['name'] for col in inspector.get_columns('ventas_empresa')]
        
        if 'sucursal_id' not in columns:
            print("Agregando columna 'sucursal_id' a tabla 'ventas_empresa'...")
            with db.engine.connect() as conn:
                conn.execute(text("ALTER TABLE ventas_empresa ADD COLUMN sucursal_id UUID REFERENCES sucursales(id)"))
                conn.commit()
            print("¡Columna agregada con éxito!")
        else:
            print("La columna 'sucursal_id' ya existe.")

if __name__ == "__main__":
    actualizar_db()
