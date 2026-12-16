FROM ubuntu:24.04@sha256:b70dd3c4c01054b2d52f59986b17a9b070612a0a8eee1bc8a8dde885bd120e18
RUN mkdir -p /run/hermes-operator /var/lib/hermes /opt/hermes-operator \
    && chown 1000:1000 /run/hermes-operator /var/lib/hermes
COPY --chmod=755 gateway /opt/hermes-operator/gateway
USER 1000:1000
ENTRYPOINT ["/opt/hermes-operator/gateway"]
