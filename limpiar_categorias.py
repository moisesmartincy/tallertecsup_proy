from app import create_app, db
from app.models import Categoria, Producto
from sqlalchemy import func

app = create_app()

def limpiar_categorias():
    with app.app_context():
        print("--- INICIANDO LIMPIEZA DE CATEGORIAS ---")
        
        # 1. Identificar nombres duplicados (agrupando por nombre y empresa)
        # Queremos mantener el ID más alto (el último creado) para cada par (nombre, empresa_id)
        
        # Obtenemos todos los registros
        categorias = Categoria.query.all()
        print(f"Total categorías antes: {len(categorias)}")
        
        # Diccionario para rastrear el ID a mantener: key=(nombre, empresa_id) -> val=max_id
        keep_ids = {}
        
        for c in categorias:
            key = (c.nombre, c.empresa_id)
            if key not in keep_ids:
                keep_ids[key] = c.id
            else:
                # Si encontramos uno con ID mayor, actualizamos el que guardamos
                if c.id > keep_ids[key]:
                    keep_ids[key] = c.id
        
        ids_to_keep = set(keep_ids.values())
        
        # 2. Eliminar los que no estén en la lista de mantener
        deleted_count = 0
        for c in categorias:
            if c.id not in ids_to_keep:
                # Antes de borrar, verificar si hay productos usándola
                # Si hay, moverlos a la categoría que SÍ vamos a mantener (merge)
                target_id = keep_ids[(c.nombre, c.empresa_id)]
                
                prods = Producto.query.filter_by(categoria_id=c.id).all()
                if prods:
                    print(f"Reasignando {len(prods)} productos de cat {c.id} a {target_id}...")
                    for p in prods:
                        p.categoria_id = target_id
                
                db.session.delete(c)
                deleted_count += 1
        
        db.session.commit()
        print(f"Limpieza completada.")
        print(f"Registros eliminados: {deleted_count}")
        print(f"Registros conservados: {len(ids_to_keep)}")

if __name__ == "__main__":
    limpiar_categorias()
