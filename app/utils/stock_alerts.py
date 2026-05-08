from flask_mail import Message
from flask import render_template_string, current_app
from app import mail
from app.models import Usuario

def check_and_alert_stock(inventario, context_app=None):
    """
    Verifica si el stock de un inventario requiere alerta.
    Se llama después de descontar stock.
    """
    try:
        if not inventario.producto:
             return

        stock = float(inventario.stock_actual)
        minimo = float(inventario.stock_minimo_alerta or 5)
        
        # Obtener email del dueño (Empresa -> Usuarios activos?)
        # Asumiremos el usuario actual si es quien ejecuta, pero mejor buscar el dueño.
        # Simplificación: Enviar al email configurado como ADMIN_EMAIL o al usuario actual si es tenant.
        # Mejor: Buscar el usuario dueño de la empresa.
        
        empresa = inventario.sucursal.empresa
        
        # Buscamos usuarios activos de esta empresa para notificar
        usuarios = Usuario.query.filter_by(empresa_id=empresa.id, activo=True).all()
        recipients = [u.email for u in usuarios if u.email]
        
        if not recipients:
            return

        subject = None
        body_html = None
        
        # Caso 1: Stock Cero (Crítico)
        if stock <= 0:
            subject = f"🚨 ALERTA CRÍTICA: Stock Agotado - {inventario.producto.nombre}"
            body_html = f"""
            <h3>Stock Agotado</h3>
            <p>El producto <strong>{inventario.producto.nombre}</strong> se ha quedado sin stock en la sucursal <strong>{inventario.sucursal.nombre}</strong>.</p>
            <p><strong>Stock Actual:</strong> {stock}</p>
            <p>Por favor, reponer inventario inmediatamente.</p>
            """
        
        # Caso 2: Stock Bajo (Advertencia)
        elif stock <= minimo:
            subject = f"⚠️ Alerta de Stock Bajo - {inventario.producto.nombre}"
            body_html = f"""
            <h3>Stock Bajo</h3>
            <p>El producto <strong>{inventario.producto.nombre}</strong> tiene stock bajo en la sucursal <strong>{inventario.sucursal.nombre}</strong>.</p>
            <p><strong>Stock Actual:</strong> {stock}</p>
            <p><strong>Mínimo Alerta:</strong> {minimo}</p>
            <p>Considere realizar un pedido a proveedores.</p>
            """
            
        if subject and body_html:
            msg = Message(subject, recipients=recipients)
            msg.html = body_html
            # Importante: mail.send debe ejecutarse dentro de contexto de aplicación si se usa thread, 
            # pero aquí lo llamamos desde la ruta que ya tiene contexto.
            mail.send(msg)
            print(f"Alerta de stock enviada a {recipients}")
            
    except Exception as e:
        print(f"Error enviando alerta stock: {str(e)}")
