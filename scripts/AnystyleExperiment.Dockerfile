FROM ruby:3.4-slim@sha256:65680693964528b522a38d85ec5065538c7ab9e75268802aab9770f39ee56de0
RUN apt-get update \
 && apt-get install -y --no-install-recommends build-essential \
 && gem install anystyle --version 1.6.0 --no-document \
 && apt-get purge -y --auto-remove build-essential \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /probe
