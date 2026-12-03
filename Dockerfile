FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
COPY db ./db
COPY static ./static
RUN useradd --create-home pg && chown -R pg /app
USER pg
EXPOSE 8000
# SEED_DEMO=1 → al primo avvio carica i dati di prova; altrimenti crea solo lo schema se manca.
CMD ["sh", "-c", "if [ \"$SEED_DEMO\" = \"1\" ]; then python -m app.cli seed-if-empty; else python -m app.cli ensure-db; fi && exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers ${WEB_WORKERS:-2} --proxy-headers"]
