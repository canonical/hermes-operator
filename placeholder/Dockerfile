FROM ubuntu:24.04@sha256:168a88cc61bdd95c8f871e3903d4e0a525e340c2b28a70dadd6d1503ecc7c391
RUN mkdir -p /run/hermes-operator /var/lib/hermes /opt/hermes-operator \
    && chown 1000:1000 /run/hermes-operator /var/lib/hermes
COPY --chmod=755 gateway /opt/hermes-operator/gateway
USER 1000:1000
ENTRYPOINT ["/opt/hermes-operator/gateway"]
