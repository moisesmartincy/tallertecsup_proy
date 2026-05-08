from app import create_app, db
from sqlalchemy import text

app = create_app()

with app.app_context():
    try:
        with db.engine.connect() as conn:
            conn.execute(text("ALTER TABLE carrito_items ADD COLUMN IF NOT EXISTS talla VARCHAR(50);"))
            # Make precio_referencial nullable or default?
            # It was nullable=False. Let's ensure it has a default if we want, or just rely on code setting it.
            # Only adding talla here.
            conn.commit()
            print("Columna 'talla' añadida a 'carrito_items' exitosamente.")
    except Exception as e:
        print(f"Error actualizando DB: {e}")
