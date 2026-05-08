from app import create_app, db
from app.models import Plan

app = create_app()

def cargar_planes():
    with app.app_context():
        # Limpiamos planes existentes para evitar duplicados (Opcional)
        # db.session.query(Plan).delete()
        
        planes_data = [
            {
                "id": 1, 
                "nombre": "Emprendedor", 
                "precio": 0.00, 
                "usuarios": None, # Sin límite
                "productos": None, # Sin límite
                "reportes": False,
                "predicciones": False,
                "comision": 5.00
            },
            {
                "id": 2, 
                "nombre": "Pyme Pro", 
                "precio": 19.99, 
                "usuarios": None, 
                "productos": None, 
                "reportes": True,
                "predicciones": True,
                "comision": 5.00
            },
            {
                "id": 3, 
                "nombre": "Corporativo", 
                "precio": 49.99, 
                "usuarios": None, 
                "productos": None, 
                "reportes": True,
                "predicciones": True,
                "comision": 3.00 # Descuento
            }
        ]

        print("Creando planes...")
        for p in planes_data:
            # Verificamos si existe para no dar error
            plan_existente = Plan.query.get(p["id"])
            if not plan_existente:
                nuevo_plan = Plan(
                    id=p["id"],
                    nombre=p["nombre"],
                    precio_mensual=p["precio"],
                    limite_usuarios=p["usuarios"],
                    limite_productos=p["productos"],
                    permite_reportes_avanzados=p["reportes"],
                    tiene_predicciones=p["predicciones"],
                    comision_porcentaje=p["comision"]
                )
                db.session.add(nuevo_plan)
                print(f"Plan creado: {p['nombre']}")
            else:
                # Actualizar existente
                plan_existente.limite_usuarios = p["usuarios"]
                plan_existente.limite_productos = p["productos"]
                plan_existente.permite_reportes_avanzados = p["reportes"]
                plan_existente.tiene_predicciones = p["predicciones"]
                plan_existente.comision_porcentaje = p["comision"]
                plan_existente.precio_mensual = p["precio"]
                print(f"Plan actualizado: {p['nombre']}")

        db.session.commit()
        print("¡Planes cargados exitosamente!")

if __name__ == "__main__":
    cargar_planes()