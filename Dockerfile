# Start from a small official image that already has Python 3.14 installed.
FROM python:3.14-slim

# Don't write .pyc files, and print logs immediately instead of buffering them.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# All the following commands run inside this folder in the image.
WORKDIR /app

# Install the packages first, as their own step, so Docker can reuse this layer
# when only your code changes (much faster rebuilds).
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Now copy the code.
COPY app ./app
COPY scripts ./scripts

# Run as a normal user instead of root: if someone ever broke in, they'd have fewer powers.
RUN useradd --create-home gateway
USER gateway

# The gateway listens on port 8000.
EXPOSE 8000

# Start the server. 0.0.0.0 = accept connections from outside the container.
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
