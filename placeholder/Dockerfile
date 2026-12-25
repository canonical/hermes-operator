FROM ubuntu:26.04@sha256:a8417def3fc37c2d8cf513fe69ef871d415a45a27847779fae461c5047710edd
RUN mkdir -p /run/hermes-operator /var/lib/hermes /opt/hermes-operator \
    && chown 1000:1000 /run/hermes-operator /var/lib/hermes
COPY --chmod=755 gateway /opt/hermes-operator/gateway
USER 1000:1000
ENTRYPOINT ["/opt/hermes-operator/gateway"]
