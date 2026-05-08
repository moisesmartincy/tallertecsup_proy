import uuid
from datetime import datetime
from app import db, login_manager
from flask_login import UserMixin
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.sql import text
from flask import current_app
from itsdangerous import URLSafeTimedSerializer as Serializer

# -----------------------------------------------------------
# HELPERS PARA FLASK-LOGIN
# -----------------------------------------------------------
@login_manager.user_loader
def load_user(user_id):
    # Intentamos buscar primero en usuarios internos (Empresa/Admin)
    user = Usuario.query.get(user_id)
    if user:
        return user
    # Si no, buscamos en clientes finales
    return ClienteFinal.query.get(user_id)

# -----------------------------------------------------------
# MODELOS DE SUSCRIPCIÓN Y EMPRESA
# -----------------------------------------------------------

class Plan(db.Model):
    __tablename__ = 'planes'
    
    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(50), unique=True, nullable=False)
    precio_mensual = db.Column(db.Numeric(12, 2), default=0.00)
    limite_usuarios = db.Column(db.Integer, default=1)
    limite_productos = db.Column(db.Integer, nullable=True) # Null = Sin límite
    permite_reportes_avanzados = db.Column(db.Boolean, default=False)
    tiene_predicciones = db.Column(db.Boolean, default=False)
    comision_porcentaje = db.Column(db.Numeric(5, 2), default=5.00)
    
    # Relación: Un plan tiene muchas empresas
    empresas = db.relationship('Empresa', backref='plan', lazy=True)

    def __repr__(self):
        return f'<Plan {self.nombre}>'

class Empresa(db.Model):
    __tablename__ = 'empresas'

    # Usamos UUID nativo de Postgres
    id = db.Column(UUID(as_uuid=True), primary_key=True, server_default=text("uuid_generate_v4()"), default=uuid.uuid4)
    plan_id = db.Column(db.Integer, db.ForeignKey('planes.id'))
    
    subdominio_o_slug = db.Column(db.String(100), unique=True, nullable=False)
    nombre_comercial = db.Column(db.String(150), nullable=False)
    razon_social = db.Column(db.String(150))
    identificador_fiscal = db.Column(db.String(50), unique=True)
    logo_url = db.Column(db.Text)
    moneda_pref = db.Column(db.String(10), default='USD')
    porcentaje_impuesto = db.Column(db.Numeric(5, 2), default=0.00)
    horarios_atencion = db.Column(JSONB)
    
    # Configuración de Ventas
    qr_cobro_url = db.Column(db.Text)
    costo_delivery_estandar = db.Column(db.Numeric(10, 2), default=10.00)
    
    # Estados de registro: 'Activo', 'Pendiente_Pago', 'En_Revision', 'Rechazado'
    # Estados de registro: 'Activo', 'Pendiente_Pago', 'En_Revision', 'Rechazado'
    estado_registro = db.Column(db.String(20), default='Activo')
    comprobante_pago_url = db.Column(db.Text)
    
    # Presentación
    descripcion = db.Column(db.Text)
    
    esta_activa = db.Column(db.Boolean, default=True)
    
    esta_activa = db.Column(db.Boolean, default=True)
    fecha_creacion = db.Column(db.DateTime, default=datetime.utcnow)

    # Relaciones
    usuarios = db.relationship('Usuario', backref='empresa', lazy=True, cascade="all, delete-orphan")
    categorias = db.relationship('Categoria', backref='empresa', lazy=True)
    productos = db.relationship('Producto', backref='empresa', lazy=True)

    def __repr__(self):
        return f'<Empresa {self.nombre_comercial}>'

class Sucursal(db.Model):
    __tablename__ = 'sucursales'
    
    id = db.Column(UUID(as_uuid=True), primary_key=True, server_default=text("uuid_generate_v4()"), default=uuid.uuid4)
    empresa_id = db.Column(UUID(as_uuid=True), db.ForeignKey('empresas.id', ondelete='CASCADE'))
    
    nombre = db.Column(db.String(100), nullable=False) # ej. "Casa Matriz", "Sucursal Norte"
    direccion = db.Column(db.String(255), nullable=False)
    departamento = db.Column(db.String(50)) # La Paz, Santa Cruz, etc.
    telefono = db.Column(db.String(50))
    es_matriz = db.Column(db.Boolean, default=False)
    
    # Relación inversa
    empresa = db.relationship('Empresa', backref=db.backref('sucursales', lazy=True, cascade="all, delete-orphan"))

    def __repr__(self):
        return f'<Sucursal {self.nombre}>'

# -----------------------------------------------------------
# MODELOS DE USUARIOS INTERNOS (ADMIN / EMPLEADOS)
# -----------------------------------------------------------

class Rol(db.Model):
    __tablename__ = 'roles'
    
    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(50), unique=True, nullable=False)
    
    usuarios = db.relationship('Usuario', backref='rol', lazy=True)

    def __repr__(self):
        return f'<Rol {self.nombre}>'

class Usuario(db.Model, UserMixin):
    __tablename__ = 'usuarios'

    id = db.Column(UUID(as_uuid=True), primary_key=True, server_default=text("uuid_generate_v4()"), default=uuid.uuid4)
    empresa_id = db.Column(UUID(as_uuid=True), db.ForeignKey('empresas.id', ondelete='CASCADE'))
    rol_id = db.Column(db.Integer, db.ForeignKey('roles.id'))
    
    nombre_completo = db.Column(db.String(200), nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False)
    password_hash = db.Column(db.Text, nullable=False)
    activo = db.Column(db.Boolean, default=True)
    configuracion_notificaciones = db.Column(JSONB, default={"email": True, "push": True})
    creado_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # UserMixin necesita get_id en string (UUID es objeto)
    def get_id(self):
        return str(self.id)
    
    # Sobreescribimos is_active para Flask-Login
    @property
    def is_active(self):
        # Primero verificamos si el usuario individual está activo
        if not self.activo:
            return False
            
        # Si pertenece a una empresa
        if self.empresa:
            # Si la empresa está activa, todo bien
            if self.empresa.esta_activa:
                return True
            
            # Si NO está activa, revisamos por qué
            # Si es porque falta pagar o está en revisión, PERMITIMOS entrar
            # (El dashboard se encargará de restringir funciones)
            if self.empresa.estado_registro in ['Pendiente_Pago', 'En_Revision']:
                return True
                
            # En cualquier otro caso (Suspendida manual, Rechazada, etc.), BLOQUEAMOS
            return False
            
        return True
    
    # Propiedad para diferenciar usuarios internos de clientes
    @property
    def tipo_usuario(self):
        return 'interno'

    def __repr__(self):
        return f'<Usuario {self.email}>'

    def get_reset_token(self, expires_sec=1800):
        s = Serializer(current_app.config['SECRET_KEY'])
        return s.dumps({'user_id': str(self.id)}).encode('utf-8').decode('utf-8')

    @staticmethod
    def verify_reset_token(token):
        s = Serializer(current_app.config['SECRET_KEY'])
        try:
            user_id = s.loads(token, max_age=1800)['user_id']
        except:
            return None
        return Usuario.query.get(user_id)

# -----------------------------------------------------------
# MODELO CLIENTE FINAL (TIENDA)
# -----------------------------------------------------------

class ClienteFinal(db.Model, UserMixin):
    __tablename__ = 'clientes_finales'

    id = db.Column(UUID(as_uuid=True), primary_key=True, server_default=text("uuid_generate_v4()"), default=uuid.uuid4)
    nombre = db.Column(db.String(150), nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False)
    password_hash = db.Column(db.Text, nullable=False)
    
    telefono = db.Column(db.String(20))
    direccion_defecto = db.Column(db.Text)
    
    es_generico = db.Column(db.Boolean, default=False)
    activo = db.Column(db.Boolean, default=True) # Soft Delete
    creado_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # UserMixin
    def get_id(self):
        return str(self.id)
        
    @property
    def is_active(self):
        return self.activo
        
    @property
    def tipo_usuario(self):
        return 'cliente'

    @property
    def nombre_completo(self):
        return self.nombre

    def __repr__(self):
        return f'<Cliente {self.email}>'
    
    def get_reset_token(self, expires_sec=1800):
        s = Serializer(current_app.config['SECRET_KEY'])
        return s.dumps({'user_id': str(self.id)}).encode('utf-8').decode('utf-8')

    @staticmethod
    def verify_reset_token(token):
        s = Serializer(current_app.config['SECRET_KEY'])
        try:
            user_id = s.loads(token, max_age=1800)['user_id']
        except:
            return None
        return ClienteFinal.query.get(user_id)

# -----------------------------------------------------------
# MODELOS DE PRODUCTOS Y CATEGORÍAS (BÁSICOS PARA EMPEZAR)
# -----------------------------------------------------------

class Categoria(db.Model):
    __tablename__ = 'categorias'
    
    id = db.Column(db.Integer, primary_key=True)
    empresa_id = db.Column(UUID(as_uuid=True), db.ForeignKey('empresas.id', ondelete='CASCADE'))
    nombre = db.Column(db.String(100), nullable=False)
    activo = db.Column(db.Boolean, default=True)

class Producto(db.Model):
    __tablename__ = 'productos'

    id = db.Column(UUID(as_uuid=True), primary_key=True, server_default=text("uuid_generate_v4()"), default=uuid.uuid4)
    empresa_id = db.Column(UUID(as_uuid=True), db.ForeignKey('empresas.id', ondelete='CASCADE'))
    categoria_id = db.Column(db.Integer, db.ForeignKey('categorias.id'))
    
    nombre = db.Column(db.String(255), nullable=False)
    sku = db.Column(db.String(50))
    descripcion = db.Column(db.Text)
    precio_venta = db.Column(db.Numeric(12, 2), nullable=False)
    imagen_principal_url = db.Column(db.Text)
    es_promocion = db.Column(db.Boolean, default=False)
    descuento_porcentaje = db.Column(db.Numeric(5, 2), default=0.00)
    activo = db.Column(db.Boolean, default=True)
    eliminado = db.Column(db.Boolean, default=False) # Soft Delete

    # Relación
    categoria = db.relationship('Categoria', backref=db.backref('productos', lazy=True))

    @property
    def tallas_disponibles(self):
        """Retorna una lista de tallas únicas con stock > 0 en cualquier sucursal."""
        tallas = set()
        if self.inventarios:
            for inv in self.inventarios:
                for detalle in inv.detalles:
                    if detalle.cantidad > 0:
                        tallas.add(detalle.talla)
        # Ordenar tallas (lógica simple, se puede mejorar para S,M,L)
        # Intentamos un orden custom si son tallas standard
        orden = {'XS':1, 'S':2, 'M':3, 'L':4, 'XL':5, 'XXL':6}
        lista = list(tallas)
        lista.sort(key=lambda x: orden.get(x.upper(), 99))
        return lista


# -----------------------------------------------------------
# MODELOS DE PROVEEDORES E INVENTARIO
# -----------------------------------------------------------

class Proveedor(db.Model):
    __tablename__ = 'proveedores'
    
    id = db.Column(UUID(as_uuid=True), primary_key=True, server_default=text("uuid_generate_v4()"), default=uuid.uuid4)
    empresa_id = db.Column(UUID(as_uuid=True), db.ForeignKey('empresas.id'))
    nombre = db.Column(db.String(150), nullable=False)
    telefono = db.Column(db.String(20))
    email = db.Column(db.String(100))
    direccion = db.Column(db.Text)
    activo = db.Column(db.Boolean, default=True)

class Inventario(db.Model):
    __tablename__ = 'inventario'
    
    id = db.Column(db.Integer, primary_key=True)
    producto_id = db.Column(UUID(as_uuid=True), db.ForeignKey('productos.id', ondelete='CASCADE'))
    
    # Vinculamos a Sucursal en lugar de Empresa directo
    sucursal_id = db.Column(UUID(as_uuid=True), db.ForeignKey('sucursales.id', ondelete='CASCADE'))
    
    stock_actual = db.Column(db.Numeric(12, 2), default=0.00)
    stock_minimo_alerta = db.Column(db.Numeric(12, 2), default=5.00)
    ubicacion_en_tienda = db.Column(db.String(100)) # Estante A, Pasillo 3, etc.
    ultima_actualizacion = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relaciones
    producto = db.relationship('Producto', backref=db.backref('inventarios', lazy=True))
    sucursal = db.relationship('Sucursal', backref='inventarios')

class InventarioDetalle(db.Model):
    __tablename__ = 'inventario_detalle'
    
    id = db.Column(db.Integer, primary_key=True)
    inventario_id = db.Column(db.Integer, db.ForeignKey('inventario.id', ondelete='CASCADE'))
    talla = db.Column(db.String(50), nullable=False) # S, M, L, 40, 42, etc.
    cantidad = db.Column(db.Integer, default=0)
    
    # Relación
    inventario = db.relationship('Inventario', backref=db.backref('detalles', lazy=True, cascade="all, delete-orphan"))


class CompraProveedor(db.Model):
    __tablename__ = 'compras_proveedor'
    
    id = db.Column(UUID(as_uuid=True), primary_key=True, server_default=text("uuid_generate_v4()"), default=uuid.uuid4)
    empresa_id = db.Column(UUID(as_uuid=True), db.ForeignKey('empresas.id'))
    proveedor_id = db.Column(UUID(as_uuid=True), db.ForeignKey('proveedores.id'))
    total_compra = db.Column(db.Numeric(12, 2), nullable=False)
    fecha_compra = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relaciones
    detalles = db.relationship('DetalleCompra', backref='compra', lazy=True)

class DetalleCompra(db.Model):
    __tablename__ = 'detalle_compras_proveedor'
    
    id = db.Column(db.Integer, primary_key=True)
    compra_id = db.Column(UUID(as_uuid=True), db.ForeignKey('compras_proveedor.id', ondelete='CASCADE'))
    producto_id = db.Column(UUID(as_uuid=True), db.ForeignKey('productos.id'))
    cantidad = db.Column(db.Numeric(12, 2), nullable=False)
    costo_unitario = db.Column(db.Numeric(12, 2), nullable=False)

# -----------------------------------------------------------
# MODELOS DE E-COMMERCE (CARRITO Y PEDIDOS)
# -----------------------------------------------------------

class Carrito(db.Model):
    __tablename__ = 'carritos'
    
    id = db.Column(UUID(as_uuid=True), primary_key=True, server_default=text("uuid_generate_v4()"), default=uuid.uuid4)
    cliente_id = db.Column(UUID(as_uuid=True), db.ForeignKey('clientes_finales.id'))
    activo = db.Column(db.Boolean, default=True)
    creado_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    items = db.relationship('CarritoItem', backref='carrito', lazy=True, cascade="all, delete-orphan")

class CarritoItem(db.Model):
    __tablename__ = 'carrito_items'
    
    id = db.Column(db.Integer, primary_key=True)
    carrito_id = db.Column(UUID(as_uuid=True), db.ForeignKey('carritos.id', ondelete='CASCADE'))
    producto_id = db.Column(UUID(as_uuid=True), db.ForeignKey('productos.id'))
    empresa_id = db.Column(UUID(as_uuid=True), db.ForeignKey('empresas.id'))
    cantidad = db.Column(db.Numeric(12, 2), nullable=False)
    precio_referencial = db.Column(db.Numeric(12, 2), default=0) # Cambiamos a default o lo seteamos
    talla = db.Column(db.String(50)) # Nueva columna
    
    producto = db.relationship('Producto')

class PedidoGlobal(db.Model):
    __tablename__ = 'pedidos_globales'
    
    id = db.Column(UUID(as_uuid=True), primary_key=True, server_default=text("uuid_generate_v4()"), default=uuid.uuid4)
    cliente_id = db.Column(UUID(as_uuid=True), db.ForeignKey('clientes_finales.id'))
    total_global = db.Column(db.Numeric(12, 2), nullable=False)
    estado = db.Column(db.String(20), default='Pendiente')
    fecha_pedido = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relación a ventas por empresa
    sub_pedidos = db.relationship('VentaEmpresa', backref='pedido_global', lazy=True)
    pagos = db.relationship('Pago', backref='pedido_global', lazy=True)

class Pago(db.Model):
    __tablename__ = 'pagos'
    
    id = db.Column(UUID(as_uuid=True), primary_key=True, server_default=text("uuid_generate_v4()"), default=uuid.uuid4)
    pedido_global_id = db.Column(UUID(as_uuid=True), db.ForeignKey('pedidos_globales.id'))
    monto = db.Column(db.Numeric(12, 2), nullable=False)
    metodo_pago = db.Column(db.String(50))
    estado_pago = db.Column(db.String(20), default='Pendiente')
    referencia_externa = db.Column(db.String(100))
    fecha_pago = db.Column(db.DateTime)

# -----------------------------------------------------------
# MODELOS DE VENTAS (LADO EMPRESA)
# -----------------------------------------------------------

class VentaEmpresa(db.Model):
    __tablename__ = 'ventas_empresa'
    
    id = db.Column(UUID(as_uuid=True), primary_key=True, server_default=text("uuid_generate_v4()"), default=uuid.uuid4)
    pedido_global_id = db.Column(UUID(as_uuid=True), db.ForeignKey('pedidos_globales.id'))
    empresa_id = db.Column(UUID(as_uuid=True), db.ForeignKey('empresas.id'))
    sucursal_id = db.Column(UUID(as_uuid=True), db.ForeignKey('sucursales.id'), nullable=True) # Para retiro en tienda
    subtotal = db.Column(db.Numeric(12, 2), nullable=False)
    impuestos = db.Column(db.Numeric(12, 2), nullable=False)
    total_empresa = db.Column(db.Numeric(12, 2), nullable=False)
    estado_entrega = db.Column(db.String(25), default='Pendiente') # Pendiente, Enviado, Entregado
    estado_pago = db.Column(db.String(25), default='Pendiente')     # Pendiente, Verificado
    tipo_entrega = db.Column(db.String(20), default='TIENDA')       # TIENDA, DELIVERY
    costo_delivery = db.Column(db.Numeric(10, 2), default=0.00)
    direccion_entrega = db.Column(db.Text)
    
    comprobante_pdf_url = db.Column(db.Text) # Usaremos esto para la imagen del comprobante
    usuario_validador_id = db.Column(UUID(as_uuid=True), db.ForeignKey('usuarios.id'))
    cliente_id = db.Column(UUID(as_uuid=True), db.ForeignKey('clientes_finales.id')) # Link directo al cliente
    
    fecha_venta = db.Column(db.DateTime, default=datetime.utcnow)
    
    detalles = db.relationship('DetalleVenta', backref='venta_empresa', lazy=True, cascade="all, delete-orphan")
    cliente = db.relationship('ClienteFinal', backref='compras_realizadas', lazy=True)
    sucursal = db.relationship('Sucursal')
    # Relación que faltaba para acceder a datos de empresa desde la venta
    empresa = db.relationship('Empresa')

class DetalleVenta(db.Model):
    __tablename__ = 'detalle_ventas'
    
    id = db.Column(db.Integer, primary_key=True)
    venta_empresa_id = db.Column(UUID(as_uuid=True), db.ForeignKey('ventas_empresa.id', ondelete='CASCADE'))
    producto_id = db.Column(UUID(as_uuid=True), db.ForeignKey('productos.id'))
    cantidad = db.Column(db.Numeric(12, 2), nullable=False)
    talla = db.Column(db.String(20)) # S, M, L, etc.
    precio_unitario_aplicado = db.Column(db.Numeric(12, 2), nullable=False)
    total_linea = db.Column(db.Numeric(12, 2), nullable=False)
    
    producto = db.relationship('Producto')

# -----------------------------------------------------------
# MODELOS DE EXTRAS Y ANALÍTICA
# -----------------------------------------------------------

class Notificacion(db.Model):
    __tablename__ = 'notificaciones'
    
    id = db.Column(UUID(as_uuid=True), primary_key=True, server_default=text("uuid_generate_v4()"), default=uuid.uuid4)
    usuario_id = db.Column(UUID(as_uuid=True), db.ForeignKey('usuarios.id'))
    empresa_id = db.Column(UUID(as_uuid=True), db.ForeignKey('empresas.id'))
    titulo = db.Column(db.String(150))
    mensaje = db.Column(db.Text)
    tipo = db.Column(db.String(50))
    leido = db.Column(db.Boolean, default=False)
    fecha_creacion = db.Column(db.DateTime, default=datetime.utcnow)

class EventoCliente(db.Model):
    __tablename__ = 'eventos_cliente'
    
    id = db.Column(UUID(as_uuid=True), primary_key=True, server_default=text("uuid_generate_v4()"), default=uuid.uuid4)
    cliente_id = db.Column(UUID(as_uuid=True), db.ForeignKey('clientes_finales.id'))
    empresa_id = db.Column(UUID(as_uuid=True), db.ForeignKey('empresas.id'))
    tipo_evento = db.Column(db.String(50))
    referencia_id = db.Column(UUID(as_uuid=True))
    texto_busqueda = db.Column(db.Text)
    fecha_evento = db.Column(db.DateTime, default=datetime.utcnow)

class PrediccionVenta(db.Model):
    __tablename__ = 'predicciones_ventas'
    
    id = db.Column(UUID(as_uuid=True), primary_key=True, server_default=text("uuid_generate_v4()"), default=uuid.uuid4)
    empresa_id = db.Column(UUID(as_uuid=True), db.ForeignKey('empresas.id'))
    producto_id = db.Column(UUID(as_uuid=True), db.ForeignKey('productos.id'))
    mes_predicho = db.Column(db.Date)
    cantidad_estimada = db.Column(db.Numeric(12, 2))
    modelo = db.Column(db.String(50))
    fecha_generacion = db.Column(db.DateTime, default=datetime.utcnow)

class RecomendacionCliente(db.Model):
    __tablename__ = 'recomendaciones_cliente'
    
    id = db.Column(UUID(as_uuid=True), primary_key=True, server_default=text("uuid_generate_v4()"), default=uuid.uuid4)
    cliente_id = db.Column(UUID(as_uuid=True), db.ForeignKey('clientes_finales.id'))
    producto_id = db.Column(UUID(as_uuid=True), db.ForeignKey('productos.id'))
    score = db.Column(db.Numeric(6, 4))
    motivo = db.Column(db.String(100))
    fecha_generacion = db.Column(db.DateTime, default=datetime.utcnow)

class ProductoRelacionado(db.Model):
    __tablename__ = 'productos_relacionados'
    
    producto_origen = db.Column(UUID(as_uuid=True), db.ForeignKey('productos.id'), primary_key=True)
    producto_destino = db.Column(UUID(as_uuid=True), db.ForeignKey('productos.id'), primary_key=True)
    probabilidad = db.Column(db.Numeric(5, 4))