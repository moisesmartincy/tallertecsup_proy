from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from flask_bcrypt import Bcrypt
from flask_mail import Mail
from config import Config

# 1. Inicializamos las extensiones (sin atarlas a la app todavía)
db = SQLAlchemy()
bcrypt = Bcrypt()
login_manager = LoginManager()
mail = Mail()

# Configuración del login
login_manager.login_view = 'auth.login' # A dónde redirigir si no está logueado
login_manager.login_message_category = 'info'

def create_app(config_class=Config):
    # 2. Creamos la instancia de Flask
    app = Flask(__name__)
    app.config.from_object(config_class)

    # 3. Iniciamos las extensiones con la app
    db.init_app(app)
    bcrypt.init_app(app)
    login_manager.init_app(app)
    mail.init_app(app)

    # 4. Importar y Registrar Blueprints (Los módulos de tu sistema)
    
    # Módulo de Autenticación
    from app.auth.routes import auth_bp
    app.register_blueprint(auth_bp, url_prefix='/auth')

    # Módulo de Clientes (Tienda Pública)
    from app.store.routes import store_bp
    app.register_blueprint(store_bp) # Sin prefijo, es la raíz del sitio

    # Módulo de Empresa (Panel Administrativo)
    from app.tenant.routes import tenant_bp
    app.register_blueprint(tenant_bp, url_prefix='/empresa')

    # Módulo de Superusuario (Dueño del SaaS)
    from app.superadmin.routes import superadmin_bp
    app.register_blueprint(superadmin_bp, url_prefix='/admin')

    return app