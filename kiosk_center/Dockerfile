ARG BUILD_FROM
FROM ${BUILD_FROM}

# Python z bibliotekami z pakietów Alpine (bez kompilacji) i ffmpeg do konwersji dźwięku
RUN apk add --no-cache python3 py3-aiohttp py3-paho-mqtt ffmpeg

WORKDIR /app
COPY center /app/center
# model RNNoise do odszumiania nagrań (filtr arnndn w ffmpeg), z GregorR/rnnoise-models
COPY rnnoise /usr/share/rnnoise
ENV RNNOISE_MODEL=/usr/share/rnnoise/cb.rnnn

# Bez s6 z obrazu bazowego (/init): program dostaje pełne środowisko kontenera, w tym
# SUPERVISOR_TOKEN (dostęp do HA i danych brokera MQTT); SIGTERM obsługuje sam program.
ENTRYPOINT []
CMD ["python3", "-u", "-m", "center"]
