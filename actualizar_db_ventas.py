from app import create_app, db
from sqlalchemy import text

app = create_app()

def actualizar_ventas():
    with app.app_context():
        try:
            with db.engine.connect() as conn:
                # Agregar columnas para Delivery
                conn.execute(text("ALTER TABLE ventas_empresa ADD COLUMN IF NOT EXISTS tipo_entrega VARCHAR(20) DEFAULT 'TIENDA';"))
                conn.execute(text("ALTER TABLE ventas_empresa ADD COLUMN IF NOT EXISTS costo_delivery NUMERIC(10, 2) DEFAULT 0.00;"))
                conn.execute(text("ALTER TABLE ventas_empresa ADD COLUMN IF NOT EXISTS direccion_entrega TEXT;"))
                conn.execute(text("ALTER TABLE ventas_empresa ADD COLUMN IF NOT EXISTS estado_pago VARCHAR(20) DEFAULT 'Pendiente';"))
                
                # Relación con Cliente Final (Si no existe directa, la agregamos para facilitar queries)
                conn.execute(text("ALTER TABLE ventas_empresa ADD COLUMN IF NOT EXISTS cliente_id UUID REFERENCES clientes_finales(id);"))
                
                conn.commit()
            print("Tabla 'ventas_empresa' actualizada exitosamente.")
        except Exception as e:
            print(f"Error al actualizar la BD: {e}")

if __name__ == "__main__":
    actualizar_ventas()
