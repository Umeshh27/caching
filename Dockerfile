# Use official light-weight Python base image
FROM python:3.11-slim

# Set work directory
WORKDIR /app

# Prevent Python from writing pyc files and buffer stdout/stderr
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# Install requirements (dependencies) directly to keep it simple and clean
RUN pip install --no-cache-dir fastapi uvicorn redis

# Copy application source code
COPY ./src /app/src

# Expose API port
EXPOSE 8080

# Run FastAPI using uvicorn
CMD ["uvicorn", "src.api.app:app", "--host", "0.0.0.0", "--port", "8080"]
