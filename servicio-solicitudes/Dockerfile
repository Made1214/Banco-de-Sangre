FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /servicio

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
# las pruebas van en la imagen para correr pytest dentro del contenedor
COPY tests ./tests
COPY pytest.ini .

EXPOSE 8003

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8003"]
