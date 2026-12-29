FROM python:3.11-slim

WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY repopilot ./repopilot

RUN pip install --no-cache-dir .

WORKDIR /repo
ENTRYPOINT ["repopilot"]
CMD ["."]
