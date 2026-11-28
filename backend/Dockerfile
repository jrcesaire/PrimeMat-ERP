# Debian 12 (bookworm) : Playwright 1.49 connaît ses noms de paquets. Sur
# l'image « slim » par défaut (Debian 13/trixie), `playwright install-deps`
# échoue (ttf-unifont/ttf-ubuntu-font-family retirés).
FROM python:3.12-slim-bookworm

# System dependencies for PDF rendering (Chromium/Playwright) + Postgres client
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    gcc \
    git \
    curl \
    libnss3 \
    libnspr4 \
    libatk1.0-0 \
    libatk-bridge2.0-0 \
    libcups2 \
    libdrm2 \
    libxkbcommon0 \
    libxcomposite1 \
    libxdamage1 \
    libxfixes3 \
    libxrandr2 \
    libgbm1 \
    libpango-1.0-0 \
    libcairo2 \
    libasound2 \
    && rm -rf /var/lib/apt/lists/*

# Set working directory
WORKDIR /app

# Navigateurs Playwright dans un chemin partagé : installés en root pendant le
# build, ils doivent rester lisibles par l'utilisateur applicatif (UID 1000).
# Sans cette variable, Chromium est cherché dans /home/appuser/.cache et le
# rendu PDF échoue (« Executable doesn't exist »).
ENV PLAYWRIGHT_BROWSERS_PATH=/ms-playwright

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && playwright install --with-deps chromium

# Copy application code
COPY . .

# Create non-root user
RUN useradd -m -u 1000 appuser
USER appuser

# Run — applique les migrations puis démarre l'API
EXPOSE 8000
CMD ["sh", "-c", "python -m alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000"]