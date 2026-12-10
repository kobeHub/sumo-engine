FROM python:3.12-slim
WORKDIR /srv
# The wheel's binaries are linked against X11/GL even for CLI tools; these are
# the shared libs only (no X server, no display needed).
RUN apt-get update && apt-get install -y --no-install-recommends \
        libx11-6 libxext6 libxrender1 libgl1 libatomic1 libexpat1 \
    && rm -rf /var/lib/apt/lists/*
# Optional: what sumo-gui needs on top of that to actually draw on an X server
# (Mesa GL drivers incl. software rendering, fonts). Enabled by docker-compose.gui.yml.
ARG GUI=0
RUN if [ "$GUI" = "1" ]; then \
        apt-get update && apt-get install -y --no-install-recommends \
            libgl1-mesa-dri libglx-mesa0 libglu1-mesa fontconfig fonts-dejavu-core \
        && rm -rf /var/lib/apt/lists/*; \
    fi
# The environment comes from uv.lock (pyproject.toml): the shared SUMO pins and the group "engine" only.
COPY --from=ghcr.io/astral-sh/uv:0.12.10 /uv /bin/uv
ENV UV_PROJECT_ENVIRONMENT=/opt/venv UV_PYTHON_DOWNLOADS=never UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-default-groups --group engine --no-cache
# The eclipse-sumo wheel ships the binaries + tools; point SUMO_HOME at it.
# PROJ_DATA/PROJ_LIB: the 1.22.0 wheel carries an old PROJ that needs no data folder, and has no
# data/proj; the two variables are kept for the newer wheels, which do.
ENV PATH=/opt/venv/bin:$PATH \
    SUMO_HOME=/opt/venv/lib/python3.12/site-packages/sumo \
    PROJ_DATA=/opt/venv/lib/python3.12/site-packages/sumo/data/proj \
    PROJ_LIB=/opt/venv/lib/python3.12/site-packages/sumo/data/proj \
    PYTHONUNBUFFERED=1
COPY app/ ./app/
EXPOSE 8090
CMD ["uvicorn", "app.server:app", "--host", "0.0.0.0", "--port", "8090", "--workers", "1"]
