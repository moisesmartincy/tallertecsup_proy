from functools import wraps
from flask import render_template, redirect, url_for, flash, abort, request
from flask_login import login_required, current_user
from app import db
from app.superadmin import superadmin_bp
from app.models import Empresa, Usuario, ClienteFinal, Plan, VentaEmpresa, DetalleVenta, Producto, Categoria, Inventario, Sucursal
from sqlalchemy import func

# --- DECORADOR DE SEGURIDAD PERSONALIZADO ---
def superadmin_required(f):
    @wraps(f)
    @login_required
    def decorated_function(*args, **kwargs):
        # Si es cliente o si su rol no es Superusuario, prohibir entrada
        if getattr(current_user, 'tipo_usuario', '') == 'cliente' or \
           current_user.rol.nombre != 'Superusuario':
            abort(403) # Error 403: Prohibido
        return f(*args, **kwargs)
    return decorated_function

# --- RUTA DASHBOARD PRINCIPAL ---
@superadmin_bp.route('/dashboard')
@superadmin_required
def dashboard():
    # 1. Estadísticas Generales (KPIs)
    total_empresas = Empresa.query.count()
    # Restamos 1 para no contar al superadmin
    total_usuarios_internos = Usuario.query.count() - 1 
    total_clientes = ClienteFinal.query.count()
    
    # 2. Listado de Empresas (Separado por estado)
    q = request.args.get('q', '').strip()
    
    empresas_pendientes = Empresa.query.filter_by(estado_registro='En_Revision').order_by(Empresa.fecha_creacion.asc()).all()
    
    query_activas = Empresa.query.filter(Empresa.estado_registro != 'En_Revision')
    
    if q:
        query_activas = query_activas.filter(
            (Empresa.nombre_comercial.ilike(f'%{q}%')) | 
            (Empresa.subdominio_o_slug.ilike(f'%{q}%'))
        )
        
    empresas_activas = query_activas.order_by(Empresa.fecha_creacion.desc()).all()
    
    return render_template('superadmin/dashboard.html', 
                           empresas_pendientes=empresas_pendientes,
                           empresas=empresas_activas,
                           stats={
                               'empresas': total_empresas,
                               'usuarios': total_usuarios_internos,
                               'clientes': total_clientes
                           })

# --- RUTA PARA CAMBIAR ESTADO (ACTIVO/INACTIVO) ---
@superadmin_bp.route('/empresa/<uuid:empresa_id>/cambiar_estado')
@superadmin_required
def toggle_estado_empresa(empresa_id):
    empresa = Empresa.query.get_or_404(empresa_id)
    
    # Evitar desactivar la propia administración
    if empresa.subdominio_o_slug == 'admin-system':
        flash('No puedes desactivar la empresa del sistema.', 'danger')
        return redirect(url_for('superadmin.dashboard'))
    
    # Invertir estado (Si es True pasa a False, y viceversa)
    empresa.esta_activa = not empresa.esta_activa
    
    # Si la activamos manualmente, aseguramos que el estado registro sea Activo
    if empresa.esta_activa:
        empresa.estado_registro = 'Activo'
    else:
        pass

    db.session.commit()
    
    estado = "activada" if empresa.esta_activa else "desactivada"
    flash(f'La empresa {empresa.nombre_comercial} ha sido {estado}.', 'info')
    
    return redirect(url_for('superadmin.dashboard'))

# --- RUTA PARA VERIFICAR PAGO (APROBAR/RECHAZAR) ---
@superadmin_bp.route('/empresa/<uuid:empresa_id>/verificar/<accion>')
@superadmin_required
def verificar_empresa(empresa_id, accion):
    empresa = Empresa.query.get_or_404(empresa_id)
    
    if accion == 'aprobar':
        empresa.esta_activa = True
        empresa.estado_registro = 'Activo'
        flash(f'Empresa {empresa.nombre_comercial} aprobada y activada.', 'success')
        
        
    elif accion == 'rechazar':
        empresa.esta_activa = False
        empresa.estado_registro = 'Rechazado'
        # Podríamos borrar el comprobante para que suban otro
        empresa.comprobante_pago_url = None 
        flash(f'Solicitud de {empresa.nombre_comercial} rechazada. Deberán subir otro comprobante.', 'warning')
        
    db.session.commit()
    return redirect(url_for('superadmin.dashboard'))

# ----------------------------------------------------
# GESTIÓN AVANZADA DE EMPRESAS ("MODO DIOS")
# ----------------------------------------------------

@superadmin_bp.route('/empresa/<uuid:empresa_id>/detalle')
@superadmin_required
def detalle_empresa(empresa_id):
    empresa = Empresa.query.get_or_404(empresa_id)
    
    # Estadísticas para esta empresa
    total_ventas = VentaEmpresa.query.filter_by(empresa_id=empresa.id).count()
    total_ingresos = db.session.query(func.sum(VentaEmpresa.total_empresa)).filter_by(empresa_id=empresa.id).scalar() or 0
    total_ventas = VentaEmpresa.query.filter_by(empresa_id=empresa.id).count()
    total_ingresos = db.session.query(func.sum(VentaEmpresa.total_empresa)).filter_by(empresa_id=empresa.id).scalar() or 0
    total_clientes = db.session.query(VentaEmpresa.cliente_id).filter_by(empresa_id=empresa.id).distinct().count()
    total_productos = Producto.query.filter_by(empresa_id=empresa.id).count()
    
    return render_template('superadmin/detalle_empresa.html', 
                           empresa=empresa, 
                           stats={
                               'ventas': total_ventas,
                               'ingresos': total_ingresos,
                               'clientes': total_clientes,
                               'productos': total_productos
                           })

@superadmin_bp.route('/empresa/<uuid:empresa_id>/ventas')
@superadmin_required
def empresa_ventas(empresa_id):
    empresa = Empresa.query.get_or_404(empresa_id)
    ventas = VentaEmpresa.query.filter_by(empresa_id=empresa.id).order_by(VentaEmpresa.fecha_venta.desc()).all()
    return render_template('superadmin/ventas_empresa.html', empresa=empresa, ventas=ventas)

@superadmin_bp.route('/ventas/<uuid:venta_id>/eliminar', methods=['POST'])
@superadmin_required
def eliminar_venta(venta_id):
    venta = VentaEmpresa.query.get_or_404(venta_id)
    empresa_id = venta.empresa_id
    
    # Eliminación Física (Cascade borrará detalles)
    db.session.delete(venta)
    db.session.commit()
    
    flash('Venta eliminada permanentemente.', 'info')
    return redirect(url_for('superadmin.empresa_ventas', empresa_id=empresa_id))

@superadmin_bp.route('/empresa/<uuid:empresa_id>/clientes')
@superadmin_required
def empresa_clientes(empresa_id):
    empresa = Empresa.query.get_or_404(empresa_id)
    estado = request.args.get('estado', 'activos') # activos vs eliminados
    
    base_query = db.session.query(ClienteFinal).join(VentaEmpresa, VentaEmpresa.cliente_id == ClienteFinal.id).filter(VentaEmpresa.empresa_id == empresa.id).distinct()
    
    if estado == 'eliminados':
        clientes = base_query.filter(ClienteFinal.activo == False).all()
    else:
        clientes = base_query.filter(ClienteFinal.activo == True).all()
        
    return render_template('superadmin/clientes_empresa.html', empresa=empresa, clientes=clientes, estado=estado)

@superadmin_bp.route('/clientes/<uuid:cliente_id>/eliminar_logico', methods=['POST'])
@superadmin_required
def cliente_soft_delete(cliente_id):
    cliente = ClienteFinal.query.get_or_404(cliente_id)
    cliente.activo = False
    db.session.commit()
    
    flash(f'Cliente {cliente.nombre} desactivado (Soft Delete).', 'warning')
    # Volver al referer
    return redirect(request.referrer)


@superadmin_bp.route('/clientes/<uuid:cliente_id>/restaurar', methods=['POST'])
@superadmin_required
def cliente_restore(cliente_id):
    cliente = ClienteFinal.query.get_or_404(cliente_id)
    cliente.activo = True
    db.session.commit()
    
    flash(f'Cliente {cliente.nombre} restaurado.', 'success')
    return redirect(request.referrer)

# --- PRODUCTOS ---

@superadmin_bp.route('/empresa/<uuid:empresa_id>/productos')
@superadmin_required
def empresa_productos(empresa_id):
    empresa = Empresa.query.get_or_404(empresa_id)
    q = request.args.get('q', '').strip()
    
    query = Producto.query.filter_by(empresa_id=empresa.id)
    
    if q:
        query = query.filter(
            (Producto.nombre.ilike(f'%{q}%')) | 
            (Producto.sku.ilike(f'%{q}%'))
        )
        
    productos = query.order_by(Producto.nombre).all()
    return render_template('superadmin/productos_empresa.html', empresa=empresa, productos=productos)

@superadmin_bp.route('/producto/<uuid:producto_id>/editar', methods=['GET', 'POST'])
@superadmin_required
def editar_producto(producto_id):
    producto = Producto.query.get_or_404(producto_id)
    empresa = producto.empresa
    categorias = Categoria.query.filter_by(empresa_id=empresa.id).all()
    
    if request.method == 'POST':
        producto.nombre = request.form.get('nombre')
        producto.precio_venta = request.form.get('precio_venta')
        producto.descripcion = request.form.get('descripcion')
        producto.categoria_id = request.form.get('categoria_id')
        
        # Opcional: Manejar imagen si se quisiera añadir
        
        db.session.commit()
        flash('Producto actualizado correctamente.', 'success')
        return redirect(url_for('superadmin.empresa_productos', empresa_id=empresa.id))
        
    return render_template('superadmin/editar_producto.html', producto=producto, empresa=empresa, categorias=categorias)

@superadmin_bp.route('/producto/<uuid:producto_id>/eliminar', methods=['POST'])
@superadmin_required
def eliminar_producto(producto_id):
    producto = Producto.query.get_or_404(producto_id)
    empresa_id = producto.empresa_id
    
    # Eliminación física porque es superadmin mode y queremos limpiar
    # El cascade borrará el inventario y detalles de venta asociados (cuidado con esto último)
    # IMPORTANTE: Si borras producto, borras historial de ventas. 
    # Tal vez sea mejor SAFE DELETE (activo=False).
    # Revisando modelo Producto... no tiene 'activo' explícito pero sí 'esta_activo' usamos?
    # No, en Models vi "activo = db.Column(db.Boolean, default=True)" en Categoria, pero en Producto?
    # Revisemos models de nuevo.
    # Ah, Producto no tiene campo 'activo'. 
    # Si borro producto se borran los DetalleVenta por el cascade... eso daña los recibos.
    # Uff. Mejor agregamos campo 'activo' a Producto o hacemos restricción.
    # Pero el usuario pidió "borrar".
    # Hagamos borrado físico y advertimos. O (mejor) verificamos si tiene ventas.
    
    # Verificar si tiene ventas
    if DetalleVenta.query.filter_by(producto_id=producto.id).first():
        flash('No se puede eliminar este producto porque tiene ventas asociadas. (Integridad de datos)', 'danger')
    else:
        db.session.delete(producto)
        db.session.commit()
        flash('Producto eliminado permanentemente.', 'success')
        
    return redirect(url_for('superadmin.empresa_productos', empresa_id=empresa_id))

@superadmin_bp.route('/productos/globales')
@superadmin_required
def productos_globales():
    q = request.args.get('q', '').strip()
    
    # Query base: Productos con sus empresas
    query = db.session.query(Producto).join(Empresa)
    
    if q:
        query = query.filter(
            (Producto.nombre.ilike(f'%{q}%')) | 
            (Producto.sku.ilike(f'%{q}%')) |
            (Empresa.nombre_comercial.ilike(f'%{q}%'))
        )
        
    # Ordenar por empresa y luego producto
    productos = query.order_by(Empresa.nombre_comercial, Producto.nombre).all()
    
    return render_template('superadmin/todos_productos.html', productos=productos)

# --- CATEGORÍAS ---

@superadmin_bp.route('/empresa/<uuid:empresa_id>/categorias')
@superadmin_required
def empresa_categorias(empresa_id):
    empresa = Empresa.query.get_or_404(empresa_id)
    categorias = Categoria.query.filter_by(empresa_id=empresa.id).order_by(Categoria.nombre).all()
    return render_template('superadmin/categorias_empresa.html', empresa=empresa, categorias=categorias)

@superadmin_bp.route('/categoria/<int:categoria_id>/eliminar', methods=['POST'])
@superadmin_required
def eliminar_categoria(categoria_id):
    categoria = Categoria.query.get_or_404(categoria_id)
    empresa_id = categoria.empresa_id
    
    # Verificar si tiene productos
    if Producto.query.filter_by(categoria_id=categoria.id).first():
        flash('No se puede eliminar esta categoría porque tiene productos asociados.', 'danger')
    else:
        db.session.delete(categoria)
        db.session.commit()
        flash('Categoría eliminada correctamente.', 'success')
        
    return redirect(request.referrer)

@superadmin_bp.route('/categorias/globales')
@superadmin_required
def categorias_globales():
    q = request.args.get('q', '').strip()
    
    # Query base: Categorias con sus empresas
    query = db.session.query(Categoria, Empresa).join(Empresa, Categoria.empresa_id == Empresa.id)
    
    if q:
        query = query.filter(
            (Categoria.nombre.ilike(f'%{q}%')) | 
            (Empresa.nombre_comercial.ilike(f'%{q}%'))
        )
        
    # Ordenar por empresa y luego categoria
    resultados = query.order_by(Empresa.nombre_comercial, Categoria.nombre).all()
    
    return render_template('superadmin/todas_categorias.html', resultados=resultados)