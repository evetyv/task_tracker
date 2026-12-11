FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py server_db.py analytics_api.py ./

# Порт, на котором слушает Flask
EXPOSE 5000

# База и снимки будут в /app/data — наружу монтируется volume
CMD ["python", "app.py"]
