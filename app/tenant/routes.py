from flask import Blueprint, render_template, redirect, url_for, flash, request, abort
from flask_login import login_required, current_user
from app.tenant import tenant_bp
from app import db
from app.models import Producto, Categoria, Inventario, Sucursal, Empresa, Plan, VentaEmpresa, ClienteFinal
from sqlalchemy import func

@tenant_bp.route('/dashboard')
@login_required
def dashboard():
    # Estadísticas
    # Estadísticas
    total_productos = Producto.query.filter_by(empresa_id=current_user.empresa_id).count()
    sucursales = Sucursal.query.filter_by(empresa_id=current_user.empresa_id).order_by(Sucursal.es_matriz.desc(), Sucursal.nombre).all()
    total_sucursales = len(sucursales)

    # Pre-calcular categorías por sucursal
    for suc in sucursales:
        cats = set()
        for inv in suc.inventarios:
            if inv.producto and inv.producto.categoria:
                cats.add(inv.producto.categoria)
        
        # Ordenar por nombre y adjuntar al objeto (temporalmente para la vista)
        suc.categorias_list = sorted(list(cats), key=lambda x: x.nombre)
    
    return render_template('tenant/dashboard.html', total_productos=total_productos, total_sucursales=total_sucursales, sucursales=sucursales)

@tenant_bp.route('/ajustes/sucursal/editar/<uuid:sucursal_id>', methods=['POST'])
@login_required
def update_branch(sucursal_id):
    sucursal = Sucursal.query.get_or_404(sucursal_id)
    
    # Seguridad
    if sucursal.empresa_id != current_user.empresa_id:
        flash('No tienes permiso para editar esta sucursal.', 'danger')
        return redirect(url_for('tenant.dashboard'))
        
    sucursal.nombre = request.form.get('nombre')
    sucursal.direccion = request.form.get('direccion')
    sucursal.departamento = request.form.get('departamento')
    sucursal.telefono = request.form.get('telefono')
    
    db.session.commit()
    flash('Sucursal actualizada correctamente.', 'success')
    
    # Redirigir al referrer (Dashboard o Ajustes)
    return redirect(request.referrer)

@tenant_bp.route('/planes')
@login_required
def planes():
    planes_disponibles = Plan.query.order_by(Plan.precio_mensual).all()
    return render_template('tenant/planes.html', planes=planes_disponibles)

@tenant_bp.route('/planes/cambiar/<int:plan_id>', methods=['POST'])
@login_required
def cambiar_plan(plan_id):
    nuevo_plan = Plan.query.get_or_404(plan_id)
    empresa = current_user.empresa
    
    if empresa.plan_id == nuevo_plan.id:
        flash('Ya tienes este plan activo.', 'info')
        return redirect(url_for('tenant.planes'))
        
    # Lógica de cambio
    empresa.plan_id = nuevo_plan.id
    
    if nuevo_plan.precio_mensual > 0:
        empresa.estado_registro = 'Pendiente_Pago'
        empresa.comprobante_pago_url = None # Resetear comprobante anterior
        db.session.commit()
        flash(f'Has cambiado al plan {nuevo_plan.nombre}. Por favor realiza el pago para activarlo.', 'warning')
        return redirect(url_for('auth.confirmar_pago'))
    else:
        # Si cambia a gratis (downgrade o inicial)
        empresa.estado_registro = 'Verificado' # Asumimos verificado si es gratis
        db.session.commit()
        flash(f'Has cambiado al plan {nuevo_plan.nombre}.', 'success')
        return redirect(url_for('tenant.dashboard'))

from flask import render_template, request, flash, redirect, url_for
from flask_login import login_required, current_user, logout_user
from app import db, bcrypt
from app.tenant import tenant_bp
from app.models import Empresa, Usuario, Sucursal, Producto, Categoria, Inventario, Plan # Asegúrate de importar tus modelos

# Ruta principal para ver la página de ajustes
@tenant_bp.route('/ajustes')
@login_required
def settings():
    # Obtener sucursales ordenadas (Matriz primero)
    sucursales = Sucursal.query.filter_by(empresa_id=current_user.empresa_id).order_by(Sucursal.es_matriz.desc(), Sucursal.nombre.asc()).all()
    return render_template('tenant/settings.html', sucursales=sucursales)

# -----------------------------------------------------------
# GESTIÓN DE VENTAS Y CLIENTES
# -----------------------------------------------------------

@tenant_bp.route('/ventas')
@login_required
def ventas_lista():
    # Obtener ventas de la empresa
    ventas = VentaEmpresa.query.filter_by(empresa_id=current_user.empresa_id).order_by(VentaEmpresa.fecha_venta.desc()).all()
    return render_template('tenant/ventas/lista.html', ventas=ventas)

@tenant_bp.route('/ventas/<uuid:venta_id>', methods=['GET', 'POST'])
@login_required
def venta_detalle(venta_id):
    venta = VentaEmpresa.query.get_or_404(venta_id)
    
    # Seguridad: solo ver ventas de mi empresa
    if venta.empresa_id != current_user.empresa_id:
        abort(403)
        
    if request.method == 'POST':
        accion = request.form.get('accion')
        
        if accion == 'confirmar_pago':
            venta.estado_pago = 'Verificado'
            venta.usuario_validador_id = current_user.id
            
            # --- LOGICA DE DESCUENTO DE STOCK ---
            try:
                # 1. Determinar sucursal de origen
                origen = None
                
                # A) Si el cliente eligió tienda (sucursal_id)
                if venta.sucursal_id:
                     origen = Sucursal.query.get(venta.sucursal_id)
                
                # B) Si es Delivery o no eligió (Fallback a Matriz)
                if not origen:
                    origen = Sucursal.query.filter_by(empresa_id=current_user.empresa_id, es_matriz=True).first()
                
                # C) Fallback final (cualquera)
                if not origen:
                    origen = Sucursal.query.filter_by(empresa_id=current_user.empresa_id).first()
                
                if origen:
                    from app.models import InventarioDetalle # Importación local
                    
                    for det in venta.detalles:
                        inv = Inventario.query.filter_by(sucursal_id=origen.id, producto_id=det.producto_id).first()
                        if inv:
                            # Descontar Stock General
                            inv.stock_actual = float(inv.stock_actual or 0) - float(det.cantidad)
                            
                            # Alerta de Stock
                            try:
                                from app.utils.stock_alerts import check_and_alert_stock
                                check_and_alert_stock(inv)
                            except Exception as e:
                                print(f"Error alerta: {e}")
                            
                            # Descontar Talla Específica
                            if det.talla:
                                size_det = InventarioDetalle.query.filter_by(inventario_id=inv.id, talla=det.talla).first()
                                if size_det:
                                    size_det.cantidad = float(size_det.cantidad or 0) - float(det.cantidad)
                                else:
                                    # Si no existe detalle de talla (raro si se seleccionó), quizás crearlo en negativo?
                                    # O simplemente ignorar y solo afectar el global.
                                    pass
                    
                    flash('Pago verificado y stock descontado de inventario.', 'success')
                else:
                     flash('Pago verificado. No se pudo descontar stock (Sin sucursales).', 'warning')

            except Exception as e:
                db.session.rollback()
                flash(f'Error al descontar stock: {str(e)}', 'danger')
                return redirect(url_for('tenant.venta_detalle', venta_id=venta.id))
            
        elif accion == 'marcar_enviado':
            venta.estado_entrega = 'Enviado'
            flash('Pedido marcado como Enviado.', 'info')
            
        elif accion == 'marcar_entregado':
            venta.estado_entrega = 'Entregado'
            flash('Pedido marcado como Entregado. ¡Venta finalizada!', 'success')
            
        db.session.commit()
        return redirect(url_for('tenant.venta_detalle', venta_id=venta.id))
        
    return render_template('tenant/ventas/detalle.html', venta=venta)

@tenant_bp.route('/clientes')
@login_required
def clientes_lista():
    # Agrupar ventas por cliente para obtener totales
    # (Esto es una consulta simplificada, en producción sería más robusta)
    clientes_stats = db.session.query(
        ClienteFinal,
        func.count(VentaEmpresa.id).label('total_pedidos'),
        func.sum(VentaEmpresa.total_empresa).label('total_gastado'),
        func.max(VentaEmpresa.fecha_venta).label('ultima_compra')
    ).join(VentaEmpresa, VentaEmpresa.cliente_id == ClienteFinal.id)\
     .filter(VentaEmpresa.empresa_id == current_user.empresa_id)\
     .filter(ClienteFinal.activo == True)\
     .group_by(ClienteFinal.id).all()
     
    return render_template('tenant/clientes/lista.html', clientes=clientes_stats)

# --- CONFIGURACIÓN EMPRESA ---
import os
from werkzeug.utils import secure_filename
from flask import current_app

@tenant_bp.route('/ajustes/empresa', methods=['POST'])
@login_required
def update_company():
    empresa = current_user.empresa
    
    empresa.nombre_comercial = request.form.get('nombre_comercial')
    empresa.razon_social = request.form.get('razon_social')
    empresa.identificador_fiscal = request.form.get('identificador_fiscal')
    empresa.moneda_pref = request.form.get('moneda_pref')
    empresa.descripcion = request.form.get('descripcion')
    
    # Impuestos
    try:
        impuesto = float(request.form.get('porcentaje_impuesto', 0))
        empresa.porcentaje_impuesto = impuesto
    except ValueError:
        pass
        
    # LOGO
    if 'logo' in request.files:
        file = request.files['logo']
        if file and file.filename != '':
            filename = secure_filename(f"logo_{empresa.id}_{file.filename}")
            upload_path = os.path.join(current_app.config['UPLOAD_FOLDER'], 'logos')
            os.makedirs(upload_path, exist_ok=True)
            file.save(os.path.join(upload_path, filename))
            empresa.logo_url = f"uploads/logos/{filename}"
    
    db.session.commit()
    flash('Datos de la empresa actualizados.', 'success')
    return redirect(url_for('tenant.settings'))

# --- SUCURSALES ---
@tenant_bp.route('/ajustes/sucursal/add', methods=['POST'])
@login_required
def add_branch():
    nombre = request.form.get('nombre')
    direccion = request.form.get('direccion')
    departamento = request.form.get('departamento')
    telefono = request.form.get('telefono')
    
    nueva_sucursal = Sucursal(
        empresa_id=current_user.empresa_id,
        nombre=nombre,
        direccion=direccion,
        departamento=departamento,
        telefono=telefono
    )
    
    # Si es la primera, la hacemos Matriz por defecto
    if Sucursal.query.filter_by(empresa_id=current_user.empresa_id).count() == 0:
        nueva_sucursal.es_matriz = True
        
    db.session.add(nueva_sucursal)
    db.session.commit()
    
    flash('Sucursal agregada exitosamente.', 'success')
    return redirect(url_for('tenant.settings'))

@tenant_bp.route('/ajustes/sucursal/delete/<uuid:id>', methods=['POST'])
@login_required
def delete_branch(id):
    sucursal = Sucursal.query.get_or_404(id)
    
    # Seguridad: Solo borrar sucursales de mi empresa
    if sucursal.empresa_id != current_user.empresa_id:
        flash('Acción no autorizada.', 'danger')
        return redirect(url_for('tenant.settings'))
        
    if sucursal.es_matriz:
        flash('No puedes eliminar la Casa Matriz. Edítala o designa otra matriz primero.', 'warning')
        return redirect(url_for('tenant.settings'))
        
    db.session.delete(sucursal)
    db.session.commit()
    flash('Sucursal eliminada.', 'info')
    return redirect(url_for('tenant.settings'))

# 1. ACTUALIZAR PERFIL
@tenant_bp.route('/ajustes/perfil', methods=['POST'])
@login_required
def update_profile():
    nombre = request.form.get('nombre')
    email = request.form.get('email')
    
    # Validar que el email no lo use otro usuario (si lo cambió)
    if email != current_user.email:
        user_exist = Usuario.query.filter_by(email=email).first()
        if user_exist:
            flash('Ese correo ya está en uso por otro usuario.', 'danger')
            return redirect(url_for('tenant.settings'))
    
    current_user.nombre_completo = nombre
    current_user.email = email
    db.session.commit()
    
    flash('Perfil actualizado correctamente.', 'success')
    return redirect(url_for('tenant.settings'))

# 2. CAMBIAR CONTRASEÑA
@tenant_bp.route('/ajustes/password', methods=['POST'])
@login_required
def change_password():
    current_pass = request.form.get('current_password')
    new_pass = request.form.get('new_password')
    
    # Verificar que la contraseña actual sea correcta
    if not bcrypt.check_password_hash(current_user.password_hash, current_pass):
        flash('La contraseña actual es incorrecta.', 'danger')
        return redirect(url_for('tenant.settings'))
    
    # Encriptar y guardar la nueva
    hashed_password = bcrypt.generate_password_hash(new_pass).decode('utf-8')
    current_user.password_hash = hashed_password
    db.session.commit()
    
    flash('Contraseña cambiada con éxito.', 'success')
    return redirect(url_for('tenant.settings'))

# 3. ELIMINAR EMPRESA
@tenant_bp.route('/ajustes/eliminar-empresa', methods=['POST'])
@login_required
def delete_company():
    confirmacion = request.form.get('confirmacion')
    
    if confirmacion != 'ELIMINAR':
        flash('Confirmación incorrecta. La empresa no fue eliminada.', 'warning')
        return redirect(url_for('tenant.settings'))
    
    # Obtener la empresa del usuario actual
    empresa = Empresa.query.get(current_user.empresa_id)
    
    if empresa:
        try:
            # Al eliminar la empresa, el "cascade" en la DB debería borrar usuarios y productos
            # Pero para seguridad en SQLAlchemy, borramos el objeto empresa directamente
            db.session.delete(empresa)
            db.session.commit()
            
            # Cerrar sesión forzosamente
            logout_user()
            flash('Tu empresa y todos sus datos han sido eliminados permanentemente.', 'info')
            return redirect(url_for('store.home'))
            
        except Exception as e:
            db.session.rollback()
            flash(f'Error al eliminar la empresa: {str(e)}', 'danger')
            return redirect(url_for('tenant.settings'))
            
            
    return redirect(url_for('store.home'))

# ---------------------------------------------------
# GESTIÓN DE PRODUCTOS E INVENTARIO
# ---------------------------------------------------

@tenant_bp.route('/productos')
@login_required
def productos():
    # Obtener productos de la empresa
    page = request.args.get('page', 1, type=int)
    view_mode = request.args.get('view', 'active') # active, trash
    categoria_filter = request.args.get('categoria_id')
    search_query = request.args.get('q', '').strip()

    query = Producto.query.filter_by(empresa_id=current_user.empresa_id)
    
    if view_mode == 'trash':
        query = query.filter_by(eliminado=True)
    else:
        query = query.filter_by(eliminado=False)
        
    if categoria_filter:
        query = query.filter_by(categoria_id=categoria_filter)
        
    if search_query:
        query = query.filter(
            (Producto.nombre.ilike(f'%{search_query}%')) | 
            (Producto.sku.ilike(f'%{search_query}%'))
        )
        
    productos = query.order_by(Producto.nombre).paginate(page=page, per_page=20)
    
    # Obtener todas las categorías para mostrar en el filtro (opcional) o el nombre de la filtrada
    categoria_actual = None
    if categoria_filter:
        categoria_actual = Categoria.query.get(categoria_filter)

    return render_template('tenant/productos/lista.html', productos=productos, view_mode=view_mode, categoria_actual=categoria_actual)

@tenant_bp.route('/categorias')
@login_required
def categorias():
    search_query = request.args.get('q', '').strip()
    
    query = Categoria.query.filter(
        (Categoria.empresa_id == current_user.empresa_id) | (Categoria.empresa_id == None),
        Categoria.activo == True
    )
    
    if search_query:
        query = query.filter(Categoria.nombre.ilike(f'%{search_query}%'))
    
    categorias = query.order_by(Categoria.nombre).all()
    
    return render_template('tenant/categorias/lista.html', categorias=categorias)

@tenant_bp.route('/categorias/eliminar/<int:id>', methods=['POST'])
@login_required
def categoria_delete(id):
    categoria = Categoria.query.get_or_404(id)
    
    # Verificar propiedad (No se pueden borrar categorías globales desde aquí)
    if categoria.empresa_id != current_user.empresa_id:
        flash('No tienes permiso para eliminar esta categoría.', 'danger')
        return redirect(url_for('tenant.categorias'))
        
    # Mover productos a Categoría General (None)
    productos = Producto.query.filter_by(categoria_id=id).all()
    count = 0
    for p in productos:
        p.categoria_id = None
        count += 1
        
    db.session.delete(categoria)
    db.session.commit()
    
    flash(f'Categoría eliminada. {count} productos movidos a "Sin Categoría".', 'info')
    return redirect(url_for('tenant.categorias'))

@tenant_bp.route('/productos/nuevo', methods=['GET', 'POST'])
@login_required
def producto_create():
    # Obtener Categorías: Globales (None) + Propias
    from sqlalchemy import or_
    categorias_all = Categoria.query.filter(
        or_(Categoria.empresa_id == current_user.empresa_id, Categoria.empresa_id == None),
        Categoria.activo == True
    ).all()
    
    # Deduplicar por nombre (Prefiriendo la propia si existe duplicado)
    cats_unique = {}
    for c in categorias_all:
        if c.nombre not in cats_unique:
             cats_unique[c.nombre] = c
        else:
             # Si ya existe y la actual es PROPIA (no-none), reemplazamos la global
             if c.empresa_id is not None:
                  cats_unique[c.nombre] = c
                  
    categorias = sorted(cats_unique.values(), key=lambda x: x.nombre)
    
    # Obtener sucursales para el formulario
    sucursales = Sucursal.query.filter_by(empresa_id=current_user.empresa_id).all()

    if request.method == 'POST':
        nombre = request.form.get('nombre')
        precio = request.form.get('precio_venta')
        sku = request.form.get('sku')
        categoria_id = request.form.get('categoria_id')
        descripcion = request.form.get('descripcion')
        
        nuevo_prod = Producto(
            empresa_id=current_user.empresa_id,
            nombre=nombre,
            precio_venta=precio,
            sku=sku,
            categoria_id=categoria_id if categoria_id else None,
            descripcion=descripcion
        )
        
        # Imagen
        if 'imagen' in request.files:
            file = request.files['imagen']
            if file and file.filename != '':
                filename = secure_filename(f"prod_{current_user.empresa_id}_{file.filename}")
                upload_path = os.path.join(current_app.config['UPLOAD_FOLDER'], 'productos')
                os.makedirs(upload_path, exist_ok=True)
                file.save(os.path.join(upload_path, filename))
                nuevo_prod.imagen_principal_url = f"uploads/productos/{filename}"
                
        db.session.add(nuevo_prod)
        db.session.commit() # Commit para tener ID del producto
        
        # --- GESTIÓN DE INVENTARIO INICIAL ---
        from app.models import InventarioDetalle

        # Determinar si existe input por sucursales o general
        if not sucursales:
            # Crear Sucursal Matriz Automática
            nueva_sucursal = Sucursal(
                empresa_id=current_user.empresa_id,
                nombre="Casa Matriz",
                direccion="Dirección Principal",
                es_matriz=True
            )
            db.session.add(nueva_sucursal)
            db.session.commit()
            
            # Usamos esta única sucursal
            target_sucursales = [nueva_sucursal]
            is_general = True
        else:
            target_sucursales = sucursales
            is_general = False
            
        # Procesar Inventario para cada sucursal objetivo
        for suc in target_sucursales:
            inv = Inventario(
                producto_id=nuevo_prod.id,
                sucursal_id=suc.id,
                stock_actual=0, # Se calculará si hay tallas, o se asignará directo
                stock_minimo_alerta=5
            )
            db.session.add(inv)
            db.session.flush() # Para tener inv.id
            
            # A) Verificar si hay tallas enviadas
            if is_general:
                tallas = request.form.getlist('tallas_general[]')
                cantidades = request.form.getlist('cantidades_general[]')
                simple_qty = request.form.get('stock_inicial_general', 0)
            else:
                tallas = request.form.getlist(f'tallas_sucursal_{suc.id}[]')
                cantidades = request.form.getlist(f'cantidades_sucursal_{suc.id}[]')
                simple_qty = request.form.get(f'stock_inicial_{suc.id}', 0)
            
            # Filtramos tallas no vacías
            valid_details = []
            for t, c in zip(tallas, cantidades):
                if t.strip():
                    try:
                        qty = int(c)
                    except ValueError:
                        qty = 0
                    valid_details.append((t.strip(), qty))
            
            if valid_details:
                # TIENE TALLAS: Sumamos cantidades al stock total
                total_stock = 0
                for t, q in valid_details:
                    det = InventarioDetalle(inventario_id=inv.id, talla=t, cantidad=q)
                    db.session.add(det)
                    total_stock += q
                inv.stock_actual = total_stock
            else:
                # NO TIENE TALLAS (o no se llenaron): Usamos el stock simple
                try:
                    inv.stock_actual = float(simple_qty)
                except ValueError:
                    inv.stock_actual = 0
        
        db.session.commit()
        
        flash('Producto creado exitosamente.', 'success')
        return redirect(url_for('tenant.productos'))
        
    return render_template('tenant/productos/formulario.html', categorias=categorias, producto=None, sucursales=sucursales)

@tenant_bp.route('/productos/editar/<uuid:id>', methods=['GET', 'POST'])
@login_required
def producto_edit(id):
    producto = Producto.query.get_or_404(id)
    if producto.empresa_id != current_user.empresa_id:
        return redirect(url_for('tenant.productos'))
        
    # Obtener Categorías: Globales (None) + Propias
    from sqlalchemy import or_
    categorias_all = Categoria.query.filter(
        or_(Categoria.empresa_id == current_user.empresa_id, Categoria.empresa_id == None),
        Categoria.activo == True
    ).all()
    
    # Deduplicar por nombre (Prefiriendo la propia si existe duplicado)
    cats_unique = {}
    for c in categorias_all:
        if c.nombre not in cats_unique:
             cats_unique[c.nombre] = c
        else:
             if c.empresa_id is not None:
                  cats_unique[c.nombre] = c
                  
    categorias = sorted(cats_unique.values(), key=lambda x: x.nombre)
    
    sucursales = Sucursal.query.filter_by(empresa_id=current_user.empresa_id).all()
    
    # Asegurar que existan registros de inventario (por si se crearon sucursales después)
    for suc in sucursales:
        inv = Inventario.query.filter_by(producto_id=producto.id, sucursal_id=suc.id).first()
        if not inv:
            inv = Inventario(producto_id=producto.id, sucursal_id=suc.id, stock_actual=0)
            db.session.add(inv)
    db.session.commit()

    if request.method == 'POST':
        producto.nombre = request.form.get('nombre')
        producto.precio_venta = request.form.get('precio_venta')
        producto.sku = request.form.get('sku')
        producto.categoria_id = request.form.get('categoria_id') or None
        producto.descripcion = request.form.get('descripcion')
        
        if 'imagen' in request.files:
            file = request.files['imagen']
            if file and file.filename != '':
                filename = secure_filename(f"prod_{producto.id}_{file.filename}")
                upload_path = os.path.join(current_app.config['UPLOAD_FOLDER'], 'productos')
                os.makedirs(upload_path, exist_ok=True)
                file.save(os.path.join(upload_path, filename))
                producto.imagen_principal_url = f"uploads/productos/{filename}"

        # Actualizar Inventario
        for suc in sucursales:
            stock_key = f"stock_{suc.id}"
            min_key = f"min_{suc.id}"
            
            inv = Inventario.query.filter_by(producto_id=producto.id, sucursal_id=suc.id).first()
            if inv:
                try:
                    inv.stock_actual = float(request.form.get(stock_key, 0))
                    inv.stock_minimo_alerta = float(request.form.get(min_key, 5))
                except ValueError:
                    pass

        db.session.commit()
        flash('Producto actualizado.', 'success')
        return redirect(url_for('tenant.productos'))

    # Obtener inventarios para mostrar en el form
    inventarios = {inv.sucursal_id: inv for inv in Inventario.query.filter_by(producto_id=producto.id).all()}
    
    return render_template('tenant/productos/formulario.html', categorias=categorias, producto=producto, sucursales=sucursales, inventarios=inventarios)

@tenant_bp.route('/productos/eliminar/<uuid:id>', methods=['POST'])
@login_required
def producto_delete(id):
    producto = Producto.query.get_or_404(id)
    if producto.empresa_id != current_user.empresa_id:
         flash('No autorizado.', 'danger')
         return redirect(url_for('tenant.productos'))
         
    producto.eliminado = True
    db.session.commit()
    flash('Producto movido a la papelera.', 'info')
    return redirect(url_for('tenant.productos'))

@tenant_bp.route('/productos/restaurar/<uuid:id>', methods=['POST'])
@login_required
def producto_restore(id):
    producto = Producto.query.get_or_404(id)
    if producto.empresa_id != current_user.empresa_id:
         flash('No autorizado.', 'danger')
         return redirect(url_for('tenant.productos'))
         
    producto.eliminado = False
    db.session.commit()
    flash('Producto restaurado exitosamente.', 'success')
    return redirect(url_for('tenant.productos', view='trash'))

@tenant_bp.route('/categorias/crear', methods=['POST'])
@login_required
def categoria_create():
    nombre = request.form.get('nombre_categoria')
    if nombre:
        nueva_cat = Categoria(empresa_id=current_user.empresa_id, nombre=nombre)
        db.session.add(nueva_cat)
        db.session.commit()
        flash('Categoría creada.', 'success')
        
        # Redirigir de vuelta a donde vino (probablemente formulario producto)
        return redirect(request.referrer or url_for('tenant.productos'))
    
    flash('Nombre de categoría vacío.', 'warning')
    return redirect(url_for('tenant.productos'))