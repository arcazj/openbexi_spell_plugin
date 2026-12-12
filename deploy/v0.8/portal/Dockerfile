ARG SOURCE_DATE_EPOCH=1796947200
FROM openbexi-v08-local-qualification-runner:20261104-foundation AS builder
USER root
WORKDIR /build
ENV SOURCE_DATE_EPOCH=1796947200
COPY server /build/server
COPY --from=ide pyproject.toml README.md LICENSE NOTICE /build/ide/
COPY --from=ide src /build/ide/src
RUN python -m pip wheel --no-index --no-build-isolation --no-deps --wheel-dir /wheels ./server ./ide

FROM openbexi-qualification-gateway:47e0cb376dac
ARG SPELL_SOURCE
ARG IDE_SOURCE
LABEL org.opencontainers.image.revision=$SPELL_SOURCE org.openbexi.ide.revision=$IDE_SOURCE
USER root
COPY --from=builder /wheels /opt/portal/wheels
RUN python -m pip install --no-index --no-deps --no-compile --force-reinstall /opt/portal/wheels/*.whl
COPY deploy/v0.8/portal/provision.py /opt/portal/provision.py
COPY deploy/v0.8/portal/witness_rpc.py deploy/v0.8/portal/kernel_witness.py /opt/portal/
COPY deploy/v0.8/portal/procedures/ /opt/portal/procedures/
COPY src/dss /opt/portal/dss
USER 10003:10003
