import os
from dotenv import load_dotenv

# Cargar variables del archivo .env (que crearemos luego)
load_dotenv()

class Config:

    SECRET_KEY = os.environ.get('SECRET_KEY') or 'clave-super-secreta-temporal-123'
    
    # Conexión a PostgreSQL
    SQLALCHEMY_DATABASE_URI = os.environ.get('DATABASE_URL') or \
        'postgresql://postgres:123@localhost:5432/saas_taller'
    
    # Configuración de Email (Gmail)
    MAIL_SERVER = 'smtp.googlemail.com'
    MAIL_PORT = 587
    MAIL_USE_TLS = True
    MAIL_USERNAME = os.environ.get('EMAIL_USER') or 'kzapana63@gmail.com'
    MAIL_PASSWORD = os.environ.get('EMAIL_PASS') or 'exiy tnrh kdld tnju'
    MAIL_DEFAULT_SENDER = ('SaaS Taller', MAIL_USERNAME)
    
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    
    # Configuraciones de subida de archivos (Logos de empresa, fotos productos)
    UPLOAD_FOLDER = os.path.join(os.getcwd(), 'app/static/uploads')
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # Límite de 16MB por archivohost:5432/saas_taller'