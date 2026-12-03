#!/bin/bash
# Dynamically set CODX_JUNIOR_PATH to the parent directory of the script
export CODX_JUNIOR_PATH="$(cd "$(dirname "$0")/.." && pwd)"
echo "CODX_JUNIOR_PATH: $CODX_JUNIOR_PATH"
echo "Starting api USER: ${USER} ($(id -u):$(id -g)) HOME: ${HOME}"

# A packaged image (see codx-junior-installer/demo) already ships the venv and a
# source tree it must not touch: the recursive chown and `uv sync` below are
# installation steps, not start-up steps, and cost tens of seconds per restart.
# Set CODX_JUNIOR_SKIP_INSTALL=1 to skip them.
if [ "$CODX_JUNIOR_SKIP_INSTALL" != "1" ]; then
  echo "Fix permissions"
  # Only root can chown. The packaged image and the non-root identity skip this
  # entirely: the entrypoint already reconciled the folders and the socket group
  # (scripts/fix_permissions.sh does it on the host).
  if [ "$(id -u)" = "0" ]; then
    chown -R "${USER}" "${HOME}" &
  else
    echo "Not root: ownership of ${HOME} is left as it is"
  fi
fi

source ${CODX_JUNIOR_PATH}/set_env.sh

export PYTHONPATH=${CODX_JUNIOR_PATH}/api

cd ${CODX_JUNIOR_PATH}/api


# Run the FastAPI application using uvicorn
echo "Checking venv: '${CODX_JUNIOR_API_VENV}' ..."
if [ ! -d "${CODX_JUNIOR_API_VENV}/bin" ]; then
  echo "!!! venv not found. Installing at: ${CODX_JUNIOR_API_VENV}"
  bash ${CODX_JUNIOR_PATH}/scripts/install_api.sh
else
  echo "venv found!"
fi

source ${CODX_JUNIOR_API_VENV}/bin/activate

if [ "$CODX_JUNIOR_SKIP_INSTALL" != "1" ]; then
  # Sync the environment with pyproject.toml / uv.lock on start (development and
  # source-mounted deployments only: it downloads packages).
  uv sync
fi

echo "codx-junior api BACKGROUND: '${CODX_JUNIOR_API_BACKGROUND}' DEBUG: '${DEBUG}'"

API_PORT=$CODX_JUNIOR_API_PORT
if [ "$CODX_JUNIOR_API_BACKGROUND" != "" ]; then
  API_PORT=$CODX_JUNIOR_API_PORT_BACKGROUND
fi

if [ "$DEBUG" == "" ]; then
  echo "Running PROD api"
  # ONE worker by default: Socket.IO keeps the connected sessions (and the
  # in-memory CancellationTokens of the running turns) inside the process, so
  # with several workers a client reconnects/re-emits against another worker and
  # its chat looks stuck. Scale explicitly with WEB_CONCURRENCY only when a
  # shared Socket.IO message queue is configured.
  uvicorn codx.junior.main:app --workers ${WEB_CONCURRENCY:-1} --host 0.0.0.0 --port $API_PORT
elif [ "$CODX_JUNIOR_API_RELOAD" == "1" ] || [ "$CODX_JUNIOR_API_RELOAD" == "true" ]; then
  # Opt-in source reload for development ONLY. Never enable it when the AI
  # agents edit the project itself: every file change restarts uvicorn and
  # interrupts the in-flight chat turns (the harness would kill its own work).
  echo "Running DEBUG api with source reload"
  uvicorn codx.junior.main:app --reload --reload-exclude ".venv" --host 0.0.0.0 --port $API_PORT
else
  # DEBUG=1 only raises logging/verbosity here: the API is supervised by
  # supervisor/Docker and must not restart itself while a turn is running.
  echo "Running DEBUG api (no source reload; set CODX_JUNIOR_API_RELOAD=1 to enable)"
  uvicorn codx.junior.main:app --workers ${WEB_CONCURRENCY:-1} --host 0.0.0.0 --port $API_PORT
fi