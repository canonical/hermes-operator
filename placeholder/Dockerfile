FROM ubuntu:24.04@sha256:541f4bc68ba6724c7bbf055e3f8e9fd1be134f690a5521a22e7904249ed82f09
RUN mkdir -p /run/hermes-operator /var/lib/hermes /opt/hermes-operator \
    && chown 1000:1000 /run/hermes-operator /var/lib/hermes
COPY --chmod=755 gateway /opt/hermes-operator/gateway
USER 1000:1000
ENTRYPOINT ["/opt/hermes-operator/gateway"]
