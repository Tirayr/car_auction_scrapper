# Use Playwright's official image which already has all system dependencies and browsers installed
FROM mcr.microsoft.com/playwright/python:v1.42.0-jammy

WORKDIR /app

# Copy requirement and install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy our scraper application
COPY main.py .

# Run the python script directly. Cloud Run Jobs run the container and then exit when complete.
CMD ["python", "main.py"]
