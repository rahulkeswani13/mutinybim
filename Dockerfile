FROM ubuntu:24.04
COPY openfoam.deb /tmp/openfoam.deb
RUN echo '42a384ebb4a289a94376ea8644c03d8bb081a147ce67d5847ba8feb1d60c086d  /tmp/openfoam.deb' | sha256sum -c - && apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install --no-install-recommends -y /tmp/openfoam.deb time && rm -rf /var/lib/apt/lists/*
ENV BASH_ENV=/opt/openfoam14/etc/bashrc
WORKDIR /case
ENTRYPOINT ["/bin/bash","-c"]
