# A Dockerfile is the recipe of an image. Each instruction runs in order, from top to bottom.
# One image serves the four operations: the container argument is add, sub, mul or div.
# Build: minikube image build -t calculator:0.1.0 src

# --- 1. Base -----------------------------------------------------------------
# FROM: the image we start from. It is a small Linux (Debian slim) with Python 3.14.
# The sha256 fixes the exact version, so every build starts from the same base.
FROM python:3.14-slim-trixie@sha256:a2b82f3c48559aa0a8446d9af49826b6e2b2016f4cd2afabfe6013ec53729170

# --- 2. Settings -------------------------------------------------------------
# ENV: environment variables that exist inside the container.
# PYTHONUNBUFFERED: show each log line at once, so "kubectl logs" is not late.
# PYTHONDONTWRITEBYTECODE: do not write .pyc files while the program runs.
# PROMETHEUS_DISABLE_CREATED_SERIES: skip extra metrics that we do not use.
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PROMETHEUS_DISABLE_CREATED_SERIES=True

# --- 3. Libraries ------------------------------------------------------------
# WORKDIR: the folder where the next instructions work. It is created if it is missing.
WORKDIR /app
# COPY: copy a file from src/ into the image.
# The list of libraries goes before the code: if only the code changes, this slow part is reused.
COPY requirements.txt ./
# RUN: run a command while the image is built. Here it installs the libraries.
RUN pip install --no-cache-dir --disable-pip-version-check -r requirements.txt

# --- 4. Our code -------------------------------------------------------------
COPY calculator ./calculator
# The file system is read-only at run time: compile now and let any user read the code.
RUN python -m compileall -q calculator && chmod -R a+rX /app

# --- 5. How it runs ----------------------------------------------------------
# USER: run as this user and group, not as root (safer).
# Why 10001: any number that is not 0 (root) works. Linux uses 0-999 for the system and 1000 and up for people,
# so a number above 10000 should not match a real user of the machine. It is a number and not a name
# because Kubernetes can then check that it is not root (runAsNonRoot).
USER 10001:10001
# EXPOSE: says which port the program uses. It is only information; it does not open the port.
# Why 8080: it is the usual port for web programs that do not run as root, because the ports below 1024 (such as 80)
# were reserved for root. Another free port works too, but the program and the chart must use the same one.
EXPOSE 8080
# ENTRYPOINT: the command that starts with the container. The argument (add, sub...) is added at the end.
ENTRYPOINT ["python", "-m", "calculator"]
