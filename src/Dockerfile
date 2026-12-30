# One image for the four operations; the container argument is add, sub, mul or div.
# Build: minikube image build -t calculator:0.1.0 src
# python:3.14-slim-trixie, multi-arch index pinned by digest (same as the k8s version).
FROM python:3.14-slim-trixie@sha256:a2b82f3c48559aa0a8446d9af49826b6e2b2016f4cd2afabfe6013ec53729170

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PROMETHEUS_DISABLE_CREATED_SERIES=True

WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir --disable-pip-version-check -r requirements.txt

# The file system is read-only at run time: compile now and make the code readable by any user.
COPY calculator ./calculator
RUN python -m compileall -q calculator && chmod -R a+rX /app

USER 10001:10001
EXPOSE 8080
ENTRYPOINT ["python", "-m", "calculator"]
