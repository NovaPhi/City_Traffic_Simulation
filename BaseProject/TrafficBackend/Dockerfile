FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

ENV FLASK_HOST=0.0.0.0 FLASK_DEBUG=false PYTHONUNBUFFERED=1
EXPOSE 8585
CMD ["python", "city_server.py"]
