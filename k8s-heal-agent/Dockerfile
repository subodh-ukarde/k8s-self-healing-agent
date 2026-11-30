FROM python:3.12-slim
ARG KUBECTL_VERSION=v1.32.3
RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates \
 && curl -fsSLo /usr/local/bin/kubectl https://dl.k8s.io/release/${KUBECTL_VERSION}/bin/linux/amd64/kubectl \
 && chmod +x /usr/local/bin/kubectl && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY healer healer
COPY skills skills
COPY main.py dashboard.py ./
RUN useradd -u 10001 agent && mkdir /data && chown agent /data
USER agent
ENV DATA_DIR=/data
CMD ["python", "main.py"]
