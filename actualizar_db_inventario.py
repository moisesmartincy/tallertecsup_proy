from app import create_app, db
from sqlalchemy import text

app = create_app()

def actualizar_bd():
    with app.app_context():
        # ADVERTENCIA: Esto borrará la tabla inventario existente y sus datos
        # SQL crudo para recrear la tabla
        sql_drop = "DROP TABLE IF EXISTS inventario;"
        sql_create = """
        CREATE TABLE inventario (
            id SERIAL PRIMARY KEY,
            producto_id UUID REFERENCES productos(id) ON DELETE CASCADE,
            sucursal_id UUID REFERENCES sucursales(id) ON DELETE CASCADE,
            stock_actual NUMERIC(12, 2) DEFAULT 0.00,
            stock_minimo_alerta NUMERIC(12, 2) DEFAULT 5.00,
            ubicacion_en_tienda VARCHAR(100),
            ultima_actualizacion TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            CONSTRAINT uq_producto_sucursal UNIQUE (producto_id, sucursal_id)
        );
        """
        try:
            with db.engine.connect() as conn:
                conn.execute(text(sql_drop))
                conn.execute(text(sql_create))
                conn.commit()
            print("Tabla 'inventario' recreada exitosamente (Datos anteriores eliminados).")
        except Exception as e:
            print(f"Error al actualizar la BD: {e}")

if __name__ == "__main__":
    actualizar_bd()
