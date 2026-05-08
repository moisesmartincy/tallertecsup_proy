from flask import render_template, redirect, url_for, flash, request
from flask_login import login_user, logout_user, current_user, login_required
from app import db, bcrypt
from app.auth import auth_bp
from app.models import Usuario, ClienteFinal, Empresa, Plan, Rol, Categoria

# --- LOGIN UNIFICADO ---
@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        # Si ya está logueado, redirigir según su tipo
        if getattr(current_user, 'tipo_usuario', '') == 'interno':
            return redirect(url_for('tenant.dashboard'))
        return redirect(url_for('store.home'))

    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        
        # 1. Buscar en Usuarios Internos (Empresas/Admins)
        user = Usuario.query.filter_by(email=email).first()
        
        # 2. Si no es interno, buscar en Clientes Finales
        es_cliente = False
        if not user:
            user = ClienteFinal.query.filter_by(email=email).first()
            es_cliente = True
        
        # 3. Verificar Contraseña
        if user and bcrypt.check_password_hash(user.password_hash, password):
            login_user(user, remember=True)
            
            # Redirección inteligente
            next_page = request.args.get('next')
            if next_page:
                return redirect(next_page)
            
            if es_cliente:
                return redirect(url_for('store.home')) # Va a la tienda
            else:
                # Verificar roles internos
                if user.rol and user.rol.nombre == 'Superusuario':
                    return redirect(url_for('superadmin.dashboard')) # Va al panel Superadmin
                else:
                    return redirect(url_for('tenant.dashboard')) # Va al panel de su Empresa
        else:
            flash('Login fallido. Por favor verifica correo y contraseña', 'danger')

    return render_template('auth/login.html')

# En app/auth/routes.py

@auth_bp.route('/registro-empresa', methods=['GET', 'POST'])
def registro_empresa():
    if current_user.is_authenticated:
        return redirect(url_for('store.home'))

    # 1. Obtenemos los planes ordenados por precio para mostrarlos
    planes_disponibles = Plan.query.order_by(Plan.precio_mensual).all()

    if request.method == 'POST':
        # Datos del formulario
        nombre_empresa = request.form.get('nombre_empresa')
        slug = request.form.get('slug')
        plan_seleccionado_id = request.form.get('plan_id') # <--- AHORA RECIBIMOS ESTO
        
        # Datos del usuario
        nombre_usuario = request.form.get('nombre_usuario')
        email = request.form.get('email')
        password = request.form.get('password')
        
        # Validaciones
        if not plan_seleccionado_id:
            flash('Por favor selecciona un plan de suscripción.', 'warning')
            return render_template('auth/register.html', planes=planes_disponibles)

        if Empresa.query.filter_by(subdominio_o_slug=slug).first():
            flash('Ese nombre de URL (slug) ya está ocupado', 'warning')
            return render_template('auth/register.html', planes=planes_disponibles)
            
        if Usuario.query.filter_by(email=email).first():
            flash('Ese correo ya está registrado', 'warning')
            return render_template('auth/register.html', planes=planes_disponibles)

        # Crear Empresa con el PLAN SELECCIONADO
        nueva_empresa = Empresa(
            nombre_comercial=nombre_empresa, 
            subdominio_o_slug=slug,
            plan_id=int(plan_seleccionado_id) # Usamos el ID que vino del form
        )
        db.session.add(nueva_empresa)
        db.session.commit()
        
        rol_admin = Rol.query.filter_by(nombre='Administrador').first()
        if not rol_admin:
            rol_admin = Rol(nombre='Administrador')
            db.session.add(rol_admin)
            db.session.commit()

        hashed_password = bcrypt.generate_password_hash(password).decode('utf-8')
        nuevo_usuario = Usuario(
            empresa_id=nueva_empresa.id, rol_id=rol_admin.id,
            nombre_completo=nombre_usuario, email=email, password_hash=hashed_password
        )
        db.session.add(nuevo_usuario)
        
        cat_default = Categoria(empresa_id=nueva_empresa.id, nombre="General")
        db.session.add(cat_default)
        
        db.session.commit()
        
        # Verificar si el plan es de pago
        el_plan = Plan.query.get(plan_seleccionado_id)
        if el_plan.precio_mensual > 0:
            nueva_empresa.esta_activa = False
            nueva_empresa.estado_registro = 'Pendiente_Pago'
            db.session.commit()
            
            # Auto-login para que pueda subir el comprobante
            login_user(nuevo_usuario)
            flash('Tu cuenta ha sido creada. Por favor realiza el pago para activarla.', 'info')
            return redirect(url_for('auth.confirmar_pago'))
        else:
            # Plan Gratuito
            nueva_empresa.esta_activa = True
            nueva_empresa.estado_registro = 'Activo'
            db.session.commit()
            
            flash('Tienda creada exitosamente. ¡Bienvenido!', 'success')
            return redirect(url_for('auth.login'))

    # Pasamos la variable 'planes' a la plantilla
    return render_template('auth/register.html', planes=planes_disponibles)


# --- REGISTRO CLIENTE FINAL ---

from app.models import ClienteFinal # Asegúrate de importar esto arriba

@auth_bp.route('/registro-cliente', methods=['GET', 'POST'])
def registro_cliente():
    if current_user.is_authenticated:
        return redirect(url_for('store.home'))

    if request.method == 'POST':
        nombre = request.form.get('nombre')
        email = request.form.get('email')
        password = request.form.get('password')
        
        # Validar si ya existe
        if ClienteFinal.query.filter_by(email=email).first() or Usuario.query.filter_by(email=email).first():
            flash('Este correo ya está registrado', 'warning')
            return redirect(url_for('auth.registro_cliente'))

        # Crear Cliente
        hashed_password = bcrypt.generate_password_hash(password).decode('utf-8')
        nuevo_cliente = ClienteFinal(
            nombre=nombre,
            email=email,
            password_hash=hashed_password,
            es_generico=False
        )
        db.session.add(nuevo_cliente)
        db.session.commit()
        
        flash('Cuenta creada. ¡Bienvenido a nuestro Marketplace!', 'success')
        return redirect(url_for('auth.login'))

    return render_template('auth/register_client.html')

# --- LOGOUT ---
@auth_bp.route('/logout')
def logout():
    logout_user()
    return redirect(url_for('store.home'))

# --- PASSWORD RESET ---
from flask_mail import Message
from app import mail

def send_reset_email(user):
    token = user.get_reset_token()
    msg = Message('Solicitud de Restauración de Contraseña',
                  recipients=[user.email])
    msg.body = f'''Para restaurar tu contraseña, visita el siguiente enlace:
{url_for('auth.reset_token', token=token, _external=True)}

Si tú no hiciste esta solicitud, simplemente ignora este correo y no se hará ningún cambio.
    '''
    mail.send(msg)

@auth_bp.route("/reset_password", methods=['GET', 'POST'])
def reset_request():
    if current_user.is_authenticated:
        return redirect(url_for('store.home'))
    
    if request.method == 'POST':
        email = request.form.get('email')
        
        # Buscar en ambos modelos
        user = Usuario.query.filter_by(email=email).first()
        cliente = ClienteFinal.query.filter_by(email=email).first()
        
        target_user = user or cliente
        
        if target_user:
            send_reset_email(target_user)
            flash('Se ha enviado un email con instrucciones para restaurar tu contraseña.', 'info')
            return redirect(url_for('auth.login'))
        else:
            flash('No encontramos ninguna cuenta con ese correo.', 'warning')
            
    return render_template('auth/reset_request.html')

@auth_bp.route("/reset_password/<token>", methods=['GET', 'POST'])
def reset_token(token):
    if current_user.is_authenticated:
        return redirect(url_for('store.home'))
    
    # Intentar verificar en ambos modelos (primero Usuario, luego Cliente)
    user = Usuario.verify_reset_token(token)
    cliente = None
    if not user:
        cliente = ClienteFinal.verify_reset_token(token)
    
    target_user = user or cliente
    
    if not target_user:
        flash('El token es inválido o ha expirado.', 'warning')
        return redirect(url_for('auth.reset_request'))
    
    if request.method == 'POST':
        password = request.form.get('password')
        confirm_password = request.form.get('confirm_password')
        
        if password != confirm_password:
            flash('Las contraseñas no coinciden.', 'danger')
            return render_template('auth/reset_token.html')
            
        hashed_password = bcrypt.generate_password_hash(password).decode('utf-8')
        target_user.password_hash = hashed_password
        db.session.commit()
        
        flash('Tu contraseña ha sido actualizada. ¡Ahora puedes iniciar sesión!', 'success')
        return redirect(url_for('auth.login'))
        
    return render_template('auth/reset_token.html')

# --- PAGOS Y VERIFICACIÓN ---
import os
from werkzeug.utils import secure_filename
from flask import current_app

@auth_bp.route('/confirmar-pago', methods=['GET', 'POST'])
@login_required
def confirmar_pago():
    # Seguridad: Solo usuarios internos (Empresas)
    if current_user.tipo_usuario != 'interno':
        return redirect(url_for('store.home'))
        
    empresa = current_user.empresa
    
    # Si ya está activo o en revisión, no debería estar aquí
    if empresa.estado_registro == 'Activo':
        return redirect(url_for('tenant.dashboard'))
    
    if request.method == 'POST':
        if 'comprobante' not in request.files:
            flash('No se subió ningún archivo', 'danger')
            return redirect(request.url)
            
        file = request.files['comprobante']
        if file.filename == '':
            flash('No seleccionaste ningún archivo', 'warning')
            return redirect(request.url)
            
        if file:
            filename = secure_filename(f"pago_{empresa.id}_{file.filename}")
            # Asegurar que existe el directorio
            upload_path = os.path.join(current_app.config['UPLOAD_FOLDER'], 'comprobantes')
            os.makedirs(upload_path, exist_ok=True)
            
            file.save(os.path.join(upload_path, filename))
            
            # Actualizar DB
            empresa.comprobante_pago_url = f"uploads/comprobantes/{filename}"
            empresa.estado_registro = 'En_Revision'
            db.session.commit()
            
            flash('Comprobante enviado. Te notificaremos cuando tu cuenta sea activada.', 'success')
            # Aquí podríamos cerrar sesión o mandarlo a una "Sala de espera"
            # Por ahora lo mandamos al dashboard (que debería mostrar un aviso si no está activo)
            return redirect(url_for('tenant.dashboard'))

    # Calcular monto según plan
    monto = 0
    if empresa.plan:
        monto = empresa.plan.precio_mensual

    return render_template('auth/confirmar_pago.html', plan_nombre=empresa.plan.nombre, monto=monto)