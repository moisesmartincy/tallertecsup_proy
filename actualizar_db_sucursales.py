from app import create_app, db
from sqlalchemy import text

app = create_app()

def actualizar_bd():
    with app.app_context():
        # SQL crudo para crear la tabla de sucursales
        sql_create_table = """
        CREATE TABLE IF NOT EXISTS sucursales (
            id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
            empresa_id UUID REFERENCES empresas(id) ON DELETE CASCADE,
            nombre VARCHAR(100) NOT NULL,
            direccion VARCHAR(255) NOT NULL,
            departamento VARCHAR(50),
            telefono VARCHAR(50),
            es_matriz BOOLEAN DEFAULT FALSE
        );
        """
        try:
            with db.engine.connect() as conn:
                conn.execute(text(sql_create_table))
                conn.commit()
            print("Tabla 'sucursales' creada exitosamente.")
        except Exception as e:
            print(f"Error al actualizar la BD: {e}")

if __name__ == "__main__":
    actualizar_bd()
