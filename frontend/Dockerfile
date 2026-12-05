FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /frontend

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py .
COPY templates ./templates
COPY static ./static
# las pruebas van en la imagen para correrlas dentro del contenedor
COPY tests ./tests

EXPOSE 5000

# un solo proceso porque las sesiones viven en memoria (diccionario sessions);
# varios hilos para atender a varios usuarios a la vez
CMD ["gunicorn", "--bind", "0.0.0.0:5000", "--workers", "1", "--threads", "8", "app:app"]
