from app import create_app, db
from sqlalchemy import text, inspect

app = create_app()

def actualizar_db():
    with app.app_context():
        inspector = inspect(db.engine)
        columns = [col['name'] for col in inspector.get_columns('productos')]
        
        if 'eliminado' not in columns:
            print("Agregando columna 'eliminado' a tabla 'productos'...")
            with db.engine.connect() as conn:
                conn.execute(text("ALTER TABLE productos ADD COLUMN eliminado BOOLEAN DEFAULT FALSE"))
                conn.commit()
            print("¡Columna agregada con éxito!")
        else:
            print("La columna 'eliminado' ya existe.")

if __name__ == "__main__":
    actualizar_db()
