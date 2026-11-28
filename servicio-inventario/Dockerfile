# Imagen base: Python 3.12 en su versión "slim" (ligera)
FROM python:3.12-slim

# No generar archivos .pyc y mostrar los print/logs al instante
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Carpeta de trabajo dentro del contenedor
WORKDIR /servicio

# Primero se copian e instalan las dependencias.
# Docker guarda este paso en caché: si solo cambia el código, no reinstala todo.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Luego se copia el código de la aplicación
COPY app ./app
COPY tests ./tests
COPY pytest.ini .

# Puerto interno en el que escucha el servicio
EXPOSE 8002

# Comando que arranca la API
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8002"]
