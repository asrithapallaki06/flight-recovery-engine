# Backend image: Python + the API. Data and the model are built inside the image.
FROM python:3.13-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY tests ./tests
COPY datasets ./datasets
# Use the committed real-data model if it's there. Otherwise build sample data
# and train at build time, so the API still starts instantly.
RUN if [ ! -f datasets/delay_model.json ]; then \
      python -m app.data.generate && python -m app.predictor.train; fi

EXPOSE 8000
# Render and other hosts pass the port in $PORT.
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
