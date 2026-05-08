from app import create_app, db
from app.models import Empresa, Categoria, Producto, Plan
import random

app = create_app()

def sembrar_datos():
    with app.app_context():
        # 1. Asegurar que exista una empresa "Demo"
        empresa = Empresa.query.filter_by(subdominio_o_slug='textilon-demo').first()
        if not empresa:
            print("Creando empresa demo...")
            empresa = Empresa(
                nombre_comercial="Textilón Demo",
                subdominio_o_slug="textilon-demo",
                plan_id=1
            )
            db.session.add(empresa)
            db.session.commit()

        # 2. Categorías (Basado en tu imagen)
        cats = ["Hombre", "Mujer", "Niños", "Joggers", "Sudaderas"]
        db_cats = []
        for c in cats:
            cat = Categoria.query.filter_by(nombre=c, empresa_id=empresa.id).first()
            if not cat:
                cat = Categoria(nombre=c, empresa_id=empresa.id)
                db.session.add(cat)
            db_cats.append(cat)
        db.session.commit()

        # 3. Productos (Simulando la imagen)
        productos_demo = [
            ("Sudadera con Cierre", 499.00, "https://placehold.co/400x500/png?text=Sudadera+Negra"),
            ("Sudadera Medio Cierre", 499.00, "https://placehold.co/400x500/png?text=Medio+Cierre"),
            ("Jogger Recto Azul", 599.00, "https://placehold.co/400x500/png?text=Jogger+Azul"),
            ("Jogger Recto Negro", 599.00, "https://placehold.co/400x500/png?text=Jogger+Negro"),
            ("Camiseta Básica", 150.00, "https://placehold.co/400x500/png?text=Camiseta"),
            ("Bermuda Casual", 299.00, "https://placehold.co/400x500/png?text=Bermuda")
        ]

        print("Creando productos...")
        for nombre, precio, img in productos_demo:
            prod = Producto(
                empresa_id=empresa.id,
                categoria_id=db_cats[0].id, # Asignamos a la primera cat por demo
                nombre=nombre,
                precio_venta=precio,
                imagen_principal_url=img,
                descripcion="Producto de alta calidad, 100% algodón."
            )
            db.session.add(prod)
        
        db.session.commit()
        print("¡Datos cargados! Ya puedes ver la tienda.")

if __name__ == "__main__":
    sembrar_datos()