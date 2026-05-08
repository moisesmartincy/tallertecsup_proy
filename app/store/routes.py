from flask import render_template, request, flash, redirect, url_for, current_app, jsonify
from flask_login import login_required, current_user
from app.store import store_bp
from app import db
from app.models import Producto, Categoria, Empresa, Sucursal, PedidoGlobal, VentaEmpresa, DetalleVenta, ClienteFinal, Inventario, Carrito, CarritoItem
import os
from werkzeug.utils import secure_filename

# --- RUTAS DE CARRITO ---

@store_bp.context_processor
def inject_cart_count():
    if current_user.is_authenticated:
        # Esto podría optimizarse, pero para MVP está bien.
        # Buscamos carrito activo
        # Importante: modelos ya importados arriba
        carrito = Carrito.query.filter_by(cliente_id=current_user.id, activo=True).first()
        if carrito and carrito.items:
            count = sum(item.cantidad for item in carrito.items) # Suma cantidades
            # O count = len(carrito.items) # Suma items únicos
            # Tiendas suelen mostrar items únicos o cantidad total. "Contador" suele ser cantidad total.
            # Pero Numeric puede ser decimal. Integramos a int.
            return {'cart_item_count': int(count)}
    return {'cart_item_count': 0}

@store_bp.route('/carrito/add/<uuid:producto_id>', methods=['POST'])
@login_required
def add_to_cart(producto_id):
    producto = Producto.query.get_or_404(producto_id)
    cantidad = int(request.form.get('cantidad', 1))
    talla = request.form.get('talla')

    if producto.tallas_disponibles and not talla:
        flash('Debes seleccionar una talla.', 'warning')
        return redirect(request.referrer or url_for('store.home'))

    # Obtener o crear carrito activo
    carrito = Carrito.query.filter_by(cliente_id=current_user.id, activo=True).first()
    if not carrito:
        carrito = Carrito(cliente_id=current_user.id)
        db.session.add(carrito)
        db.session.commit()
    
    # Verificar si ya existe item en carrito (Mismo producto y talla)
    item = CarritoItem.query.filter_by(carrito_id=carrito.id, producto_id=producto_id, talla=talla).first()
    
    if item:
        item.cantidad += cantidad
    else:
        item = CarritoItem(
            carrito_id=carrito.id, 
            producto_id=producto_id, 
            empresa_id=producto.empresa_id, 
            cantidad=cantidad, 
            talla=talla,
            precio_referencial=producto.precio_venta
        )
        db.session.add(item)
    
    db.session.commit()
    flash('Producto añadido al carrito.', 'success')
    return redirect(request.referrer or url_for('store.home'))

@store_bp.route('/carrito')
@login_required
def carrito_view():
    carrito = Carrito.query.filter_by(cliente_id=current_user.id, activo=True).first()
    if not carrito or not carrito.items:
        return render_template('store/carrito.html', carrito=None, grouped_items={})
        
    # Agrupar items por Empresa (Para checkout separado o visualización)
    grouped_items = {}
    total_global = 0
    
    for item in carrito.items:
        empresa = item.producto.empresa
        if empresa not in grouped_items:
            grouped_items[empresa] = {'lista_items': [], 'subtotal': 0, 'sucursales': []}
            # Cargar sucursales de esa empresa para el select de entrega
            grouped_items[empresa]['sucursales'] = Sucursal.query.filter_by(empresa_id=empresa.id).order_by(Sucursal.es_matriz.desc()).all()
            
        subtotal_item = item.producto.precio_venta * item.cantidad
        grouped_items[empresa]['lista_items'].append({
            'obj': item,
            'subtotal': subtotal_item
        })
        grouped_items[empresa]['subtotal'] += subtotal_item
        total_global += subtotal_item
        
    return render_template('store/carrito.html', carrito=carrito, grouped_items=grouped_items, total_global=total_global)

@store_bp.route('/carrito/remove/<int:item_id>', methods=['POST'])
@login_required
def remove_from_cart(item_id):
    item = CarritoItem.query.get_or_404(item_id)
    if item.carrito.cliente_id != current_user.id:
        return redirect(url_for('store.carrito_view'))
        
    db.session.delete(item)
    db.session.delete(item)
    db.session.commit()
    flash('Producto eliminado del carrito.', 'info')
    return redirect(url_for('store.carrito_view'))

@store_bp.route('/carrito/update/<int:item_id>', methods=['POST'])
@login_required
def update_cart_quantity(item_id):
    data = request.get_json()
    new_qty = int(data.get('cantidad', 1))
    
    if new_qty < 1:
        return jsonify({'error': 'Cantidad inválida'}), 400
        
    item = CarritoItem.query.get_or_404(item_id)
    if item.carrito.cliente_id != current_user.id:
        return jsonify({'error': 'No autorizado'}), 403
        
    item.cantidad = new_qty
    db.session.commit()
    
    # Recalcular totales
    # 1. Total linea
    item_subtotal = item.producto.precio_venta * item.cantidad
    
    # 2. Total Empresa
    cart_items = CarritoItem.query.filter_by(carrito_id=item.carrito_id, empresa_id=item.empresa_id).all()
    company_subtotal = sum(i.producto.precio_venta * i.cantidad for i in cart_items)
    
    # 3. Total Global
    all_items = CarritoItem.query.filter_by(carrito_id=item.carrito_id).all()
    global_total = sum(i.producto.precio_venta * i.cantidad for i in all_items)
    global_count = sum(i.cantidad for i in all_items)
    
    return jsonify({
        'success': True,
        'item_subtotal': float(item_subtotal),
        'company_subtotal': float(company_subtotal),
        'global_total': float(global_total),
        'cart_count': int(global_count)
    })

# --- REFINAMIENTO LOGICA CHECKOUT ---

@store_bp.route('/carrito/checkout', methods=['POST'])
@login_required
def checkout_cart():
    # Procesar compra del carrito completo
    # OJO: La lógica de "Comprobante" y "Método Entrega" se complica con múltiples empresas.
    # Solución simplificada V1: Asumimos que el form envía datos por empresa o globales.
    # Dado el requerimiento "subir comprobante que ira a la empresa", 
    # necesitamos UN Comprobante por EMPRESA si hay multiples.
    # O un comprobante global si es marketplace único (pero es SaaS multi-tenant).
    # Estrategia: Iterar empresas en el carrito.
    
    carrito = Carrito.query.filter_by(cliente_id=current_user.id, activo=True).first()
    if not carrito or not carrito.items:
        return redirect(url_for('store.home'))
        
    # Agrupar items
    items_by_empresa = {}
    for item in carrito.items:
        if item.empresa_id not in items_by_empresa:
            items_by_empresa[item.empresa_id] = []
        items_by_empresa[item.empresa_id].append(item)
        
    # Crear Pedido Global
    from decimal import Decimal
    total_pedido = Decimal(0)
    
    # Calcular el total global PRELIMINAR (para poder guardar el PedidoGlobal)
    # Debemos sumar productos + envíos seleccionados
    for empresa_id, items in items_by_empresa.items():
        empresa_obj = Empresa.query.get(empresa_id)
        sub_emp = sum(i.producto.precio_venta * i.cantidad for i in items)
        
        # Check delivery
        t_entrega = request.form.get(f'tipo_entrega_{empresa_id}')
        costo_env = Decimal(empresa_obj.costo_delivery_estandar or 10) if t_entrega == 'DELIVERY' else Decimal(0)
        
        total_pedido += (sub_emp + costo_env)

    pedido = PedidoGlobal(
        cliente_id=current_user.id, 
        estado='Pendiente',
        total_global=total_pedido
    )
    db.session.add(pedido)
    db.session.flush()
    
    created_ventas = []
    
    # Procesar cada empresa
    for empresa_id, items in items_by_empresa.items():
        empresa = Empresa.query.get(empresa_id)
        
        # Obtener datos del form específicos para est empresa
        # Form naming convention: "tipo_entrega_{empresa_id}", "comprobante_{empresa_id}", etc.
        tipo_entrega = request.form.get(f'tipo_entrega_{empresa_id}')
        direccion = request.form.get(f'direccion_{empresa_id}')
        sucursal_id = request.form.get(f'sucursal_id_{empresa_id}')
        
        subtotal_empresa = sum(i.producto.precio_venta * i.cantidad for i in items)
        costo_envio = Decimal(empresa.costo_delivery_estandar or 10) if tipo_entrega == 'DELIVERY' else Decimal(0)
        total_empresa = subtotal_empresa + costo_envio
        
        venta = VentaEmpresa(
            pedido_global_id=pedido.id,
            empresa_id=empresa_id,
            cliente_id=current_user.id,
            subtotal=subtotal_empresa,
            impuestos=0,
            total_empresa=total_empresa,
            estado_entrega='Pendiente',
            tipo_entrega=tipo_entrega,
            costo_delivery=costo_envio,
            direccion_entrega=direccion if tipo_entrega == 'DELIVERY' else 'Recojo en tienda',
            sucursal_id=sucursal_id if tipo_entrega == 'TIENDA' else None,
            estado_pago='Pendiente' # Pendiente de verificación por la empresa
        )
        db.session.add(venta)
        db.session.flush()
        created_ventas.append(venta)
        
        total_pedido += total_empresa
        
        # Detalles
        for item in items:
            det = DetalleVenta(
                venta_empresa_id=venta.id,
                producto_id=item.producto_id,
                cantidad=item.cantidad,
                talla=item.talla,
                precio_unitario_aplicado=item.producto.precio_venta,
                total_linea=item.producto.precio_venta * item.cantidad
            )
            db.session.add(det)
        
        # Manejo Comprobante
        file_key = f'comprobante_{empresa_id}'
        if file_key in request.files:
            file = request.files[file_key]
            if file and file.filename != '':
                filename = secure_filename(f"venta_{venta.id}_{file.filename}")
                filepath = os.path.join(current_app.config['UPLOAD_FOLDER'], 'comprobantes', filename)
                os.makedirs(os.path.dirname(filepath), exist_ok=True)
                file.save(filepath)
                venta.comprobante_pdf_url = filename
                venta.estado_pago = 'En_Revision'

    pedido.total_global = total_pedido
    
    # Vaciar carrito (Soft delete o hard delete? Hard delete items, keep carrito or delete carrito logic)
    # Mejor: Vaciar items y dejar carrito para re-uso, o marcar activo=False y crear nuevo luego.
    # Optamos por: Borrar items.
    for item in carrito.items:
        db.session.delete(item)
        
    db.session.commit()
    flash('¡Pedido realizado con éxito!', 'success')
    return redirect(url_for('store.historial_compras'))

@store_bp.route('/historial')
@login_required
def historial_compras():
    search = request.args.get('q', '').strip()
    
    query = VentaEmpresa.query.filter_by(cliente_id=current_user.id)
    
    if search:
        # Filtrar por nombre de producto en los detalles
        query = query.join(DetalleVenta).join(Producto).filter(Producto.nombre.ilike(f'%{search}%'))
    
    compras = query.order_by(VentaEmpresa.fecha_venta.desc()).all()
    
    return render_template('store/historial.html', compras=compras, search=search)

@store_bp.route('/')
def home():
    query = request.args.get('q', '').strip()
    min_price = request.args.get('min_price', type=float)
    max_price = request.args.get('max_price', type=float)
    selected_cats = request.args.getlist('cats')
    selected_shops = request.args.getlist('shops') # IDs de empresas

    # Base query: Productos de empresas activas, NO eliminados y con STOCK > 0 (en alguna sucursal)
    base_query = Producto.query.join(Empresa).filter(
        Empresa.esta_activa == True, 
        Producto.eliminado == False,
        Producto.inventarios.any(Inventario.stock_actual > 0)
    )
    
    # 1. Filtro Texto Global
    if query:
        base_query = base_query.filter(Producto.nombre.ilike(f'%{query}%'))
    
    # 2. Filtro Precio
    if min_price is not None:
        base_query = base_query.filter(Producto.precio_venta >= min_price)
    if max_price is not None:
        base_query = base_query.filter(Producto.precio_venta <= max_price)
        
    # 3. Filtro Categorías (por Nombre)
    if selected_cats:
        base_query = base_query.join(Categoria).filter(Categoria.nombre.in_(selected_cats))
        
    # 4. Filtro Tiendas (por ID)
    if selected_shops:
        base_query = base_query.filter(Empresa.id.in_(selected_shops))

    productos = base_query.all()
    
    # Obtener categorías de PRODUCTOS de empresas activas
    # Necesitamos pasar la lista al template para mostrar el checkbox
    categorias_db = db.session.query(Categoria.nombre).join(Producto, Producto.categoria_id == Categoria.id).join(Empresa, Producto.empresa_id == Empresa.id).filter(Empresa.esta_activa == True).distinct().all()
    categorias = [{'nombre': c[0]} for c in categorias_db]

    # Obtener Lista de Empresas Activas para Sidebar (Excluyendo al Admin)
    empresas = Empresa.query.filter(
        Empresa.esta_activa == True,
        Empresa.subdominio_o_slug != 'admin-system'
    ).order_by(Empresa.nombre_comercial).all()
    
    return render_template('store/index.html', 
                           productos=productos, 
                           categorias=categorias, 
                           empresas=empresas, 
                           query=query,
                           # Pasamos los filtros seleccionados para mantener el estado en el UI
                           selected_cats=selected_cats,
                           selected_shops=selected_shops,
                           min_price=min_price,
                           max_price=max_price)

from flask import flash, redirect, url_for, current_app
from flask_login import login_required, current_user
from app.models import ClienteFinal, PedidoGlobal, VentaEmpresa, DetalleVenta
from app import bcrypt

@store_bp.route('/perfil', methods=['GET', 'POST'])
@login_required
def perfil():
    # Verificar que sea cliente
    if current_user.tipo_usuario != 'cliente':
        return redirect(url_for('tenant.dashboard'))

    if request.method == 'POST':
        nombre = request.form.get('nombre')
        email = request.form.get('email')
        direccion = request.form.get('direccion')
        telefono = request.form.get('telefono')
        password = request.form.get('password')
        
        # Validar email único (si lo cambia)
        if email != current_user.email:
            if ClienteFinal.query.filter_by(email=email).first():
                flash('Ese correo ya está en uso.', 'danger')
                return redirect(url_for('store.perfil'))
        
        current_user.nombre = nombre
        current_user.email = email
        current_user.direccion_defecto = direccion
        current_user.telefono = telefono
        
        if password:
            hashed_password = bcrypt.generate_password_hash(password).decode('utf-8')
            current_user.password_hash = hashed_password
            
        db.session.commit()
        flash('Perfil actualizado correctamente.', 'success')
        return redirect(url_for('store.perfil'))
        
    return render_template('store/perfil.html')

from werkzeug.utils import secure_filename
import os

@store_bp.route('/comprar/<uuid:producto_id>', methods=['GET', 'POST'])
@login_required
def comprar(producto_id):
    producto = Producto.query.get_or_404(producto_id)
    empresa = producto.empresa
    
    # Defaults
    costo_delivery = empresa.costo_delivery_estandar or 10.00
    talla_seleccionada = request.args.get('talla')
    sucursales = Sucursal.query.filter_by(empresa_id=empresa.id).order_by(Sucursal.es_matriz.desc()).all()
    
    if request.method == 'POST':
        from decimal import Decimal
        cantidad = Decimal(request.form.get('cantidad', 1))
        tipo_entrega = request.form.get('tipo_entrega') # 'TIENDA' o 'DELIVERY'
        direccion = request.form.get('direccion', '')
        talla = request.form.get('talla') # Obtener del hidden field
        sucursal_id = request.form.get('sucursal_id') # Para retiro en tienda

        # Validaciones simples
        if tipo_entrega == 'DELIVERY' and not direccion:
            flash('Debes ingresar una dirección para el delivery.', 'warning')
            return redirect(url_for('store.comprar', producto_id=producto_id, talla=talla))
        
        # Validación de sucursal
        if tipo_entrega == 'TIENDA' and not sucursal_id and sucursales:
             # Si hay sucursales, debe elegir una
             flash('Debes seleccionar una sucursal para el recojo.', 'warning')
             return redirect(url_for('store.comprar', producto_id=producto_id, talla=talla))
            
        # Validación de talla si el producto tiene tallas
        if producto.tallas_disponibles and not talla:
            flash('Debes seleccionar una talla.', 'warning')
            return redirect(url_for('store.comprar', producto_id=producto_id))

        # Cálculos de Total
        subtotal = producto.precio_venta * cantidad
        costo_envio = Decimal(costo_delivery) if tipo_entrega == 'DELIVERY' else Decimal(0)
        total = subtotal + costo_envio
        
        # Crear Pedido Global (Wrapper)
        pedido = PedidoGlobal(
            cliente_id=current_user.id,
            total_global=total,
            estado='Pendiente'
        )
        db.session.add(pedido)
        db.session.flush() # Obtener ID
        
        # Crear Venta Empresa
        venta = VentaEmpresa(
            pedido_global_id=pedido.id,
            empresa_id=empresa.id,
            cliente_id=current_user.id,
            subtotal=subtotal,
            impuestos=0, # Simplificado por ahora
            total_empresa=total,
            estado_entrega='Pendiente',
            tipo_entrega=tipo_entrega,
            costo_delivery=costo_envio,
            direccion_entrega=direccion if tipo_entrega == 'DELIVERY' else 'Recojo en tienda',
            sucursal_id=sucursal_id if tipo_entrega == 'TIENDA' else None, # Guardar Sucursal
            estado_pago='Pendiente'
        )
        db.session.add(venta)
        db.session.flush()
        
        # Detalle Venta
        detalle = DetalleVenta(
            venta_empresa_id=venta.id,
            producto_id=producto.id,
            cantidad=cantidad,
            talla=talla, # Guardar talla
            precio_unitario_aplicado=producto.precio_venta,
            total_linea=subtotal
        )
        db.session.add(detalle)
        
        # Manejo de Comprobante
        if 'comprobante' in request.files:
            file = request.files['comprobante']
            if file and file.filename != '':
                filename = secure_filename(f"venta_{venta.id}_{file.filename}")
                filepath = os.path.join(current_app.config['UPLOAD_FOLDER'], 'comprobantes', filename)
                os.makedirs(os.path.dirname(filepath), exist_ok=True)
                file.save(filepath)
                venta.comprobante_pdf_url = filename
                venta.estado_pago = 'En_Revision' # Cliente ya subió pago

        db.session.commit()
        flash('¡Pedido realizado con éxito! La tienda verificará tu pago.', 'success')
        # Redirigir a una página de "mis pedidos" o volver al inicio por ahora
        return redirect(url_for('store.home'))
        
    return render_template('store/checkout.html', producto=producto, empresa=empresa, costo_delivery_estandar=costo_delivery, talla=talla_seleccionada, sucursales=sucursales)