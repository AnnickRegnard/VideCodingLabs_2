# Use Python 3.11 slim as base image for a lightweight container
FROM python:3.11-slim

# Set environment variables to prevent Python from writing .pyc files
# and to ensure output is sent straight to terminal without buffering
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
# Add /app to PYTHONPATH so modules can be imported from anywhere
ENV PYTHONPATH=/app

# Set working directory inside the container
WORKDIR /app

# Install system dependencies if needed (none required for this minimal app)
# RUN apt-get update && apt-get install -y --no-install-recommends \
#     && rm -rf /var/lib/apt/lists/*

# Copy requirements first to leverage Docker cache
COPY requirements.txt .

# Install Python dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Copy the application code, services, and tests
COPY app/ ./app/
COPY services/ ./services/
COPY tests/ ./tests/

# Expose the port the app runs on
EXPOSE 8000

# Start the FastAPI application with Uvicorn
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]