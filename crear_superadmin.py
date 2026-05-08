from app import create_app, db, bcrypt
from app.models import Usuario, Rol, Empresa

app = create_app()

def crear_admin():
    with app.app_context():
        # 1. Verificar/Crear el Rol de Superusuario
        rol_super = Rol.query.filter_by(nombre='Superusuario').first()
        if not rol_super:
            rol_super = Rol(nombre='Superusuario')
            db.session.add(rol_super)
            db.session.commit()
            print("Rol 'Superusuario' creado.")

        # 2. Verificar si ya existe el usuario
        email = "admin@saas.com" # <--- ESTE SERÁ TU LOGIN
        password = "admin123"    # <--- ESTA SERÁ TU CONTRASEÑA
        
        user = Usuario.query.filter_by(email=email).first()
        if user:
            print(f"El superusuario {email} ya existe.")
            return

        # 3. Crear una 'Empresa Fantasma' para el Superadmin
        # (El sistema requiere que todo usuario pertenezca a una empresa, 
        #  así que creamos la entidad 'Administración Central')
        empresa_admin = Empresa.query.filter_by(subdominio_o_slug='admin-system').first()
        if not empresa_admin:
            empresa_admin = Empresa(
                nombre_comercial="Administración SaaS",
                subdominio_o_slug="admin-system",
                plan_id=None # No necesita plan
            )
            db.session.add(empresa_admin)
            db.session.commit()

        # 4. Crear el Usuario
        hashed_password = bcrypt.generate_password_hash(password).decode('utf-8')
        super_user = Usuario(
            empresa_id=empresa_admin.id,
            rol_id=rol_super.id,
            nombre_completo="Super Administrador",
            email=email,
            password_hash=hashed_password
        )
        db.session.add(super_user)
        db.session.commit()
        
        print(f"¡ÉXITO! Superusuario creado.\nEmail: {email}\nPass: {password}")

if __name__ == "__main__":
    crear_admin()