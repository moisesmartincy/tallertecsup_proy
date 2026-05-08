from app import create_app, db
from app.models import Categoria
from sqlalchemy import text

app = create_app()

def inspect_categories():
    with app.app_context():
        print("--- INSPECCIONANDO CATEGORIAS ---")
        cats = Categoria.query.all()
        print(f"Total Categorías encontradas: {len(cats)}")
        
        counts = {}
        by_empresa = {}
        
        for c in cats:
            # Contar duplicados por nombre
            if c.nombre not in counts:
                counts[c.nombre] = 0
            counts[c.nombre] += 1
            
            # Agrupar por empresa
            emp_id = str(c.empresa_id) if c.empresa_id else "GLOBAL (None)"
            if emp_id not in by_empresa:
                by_empresa[emp_id] = []
            by_empresa[emp_id].append(c.nombre)

        print("\n--- DISTRIBUCIÓN POR EMPRESA ---")
        for emp, names in by_empresa.items():
            print(f"Empresa ID: {emp} - Cantidad: {len(names)}")
            print(f"Ejemplos: {names[:5]}")

        print("\n--- DUPLICADOS ---")
        duplicates = {name: count for name, count in counts.items() if count > 1}
        if duplicates:
            for name, count in duplicates.items():
                print(f"'{name}': {count} veces")
        else:
            print("No se encontraron duplicados de nombre exacto.")

if __name__ == "__main__":
    inspect_categories()
