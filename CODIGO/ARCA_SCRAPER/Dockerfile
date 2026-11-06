# Usar una imagen base de Python oficial y ligera
FROM python:3.11-slim

# Evitar archivos .pyc y permitir logs en tiempo real
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    WDM_PROGRESS_BAR=0

# Establecer el directorio de trabajo
WORKDIR /app

# Instalar Google Chrome
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ca-certificates \
        gnupg \
        wget \
    && wget -q -O - https://dl-ssl.google.com/linux/linux_signing_key.pub \
        | gpg --dearmor -o /usr/share/keyrings/google-chrome.gpg \
    && echo "deb [arch=amd64 signed-by=/usr/share/keyrings/google-chrome.gpg] http://dl.google.com/linux/chrome/deb/ stable main" \
        > /etc/apt/sources.list.d/google-chrome.list \
    && apt-get update \
    && apt-get install -y --no-install-recommends google-chrome-stable \
    && rm -rf /var/lib/apt/lists/*

# Copiar requirements e instalar dependencias de Python
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && python -c "from webdriver_manager.chrome import ChromeDriverManager; ChromeDriverManager().install()"

# Copiar solo el codigo de la aplicacion
COPY app ./app

# Comando por defecto al ejecutar el contenedor
CMD ["python", "-m", "app.main"]
