FROM python:3.11-slim-bookworm@sha256:ef56ae98435cc40d8a27020b0b32a9941515acd5840f0fba34858bb34dd362d1
ARG REPOSHIFT_PROFILE_HASH
LABEL io.reposhift.profile-sha256=$REPOSHIFT_PROFILE_HASH
COPY baseline.lock target.lock /opt/locks/
RUN python -m venv /opt/baseline && python -m venv /opt/target \
 && /opt/baseline/bin/pip install --no-cache-dir --only-binary=:all: --require-hashes -r /opt/locks/baseline.lock \
 && /opt/target/bin/pip install --no-cache-dir --only-binary=:all: --require-hashes -r /opt/locks/target.lock \
 && /opt/baseline/bin/pip check && /opt/target/bin/pip check \
 && useradd --create-home --uid 1000 worker
COPY source/ /opt/reference/
COPY manifest.json expected-tests.json baseline-behavior.json cassette-inventory.json runner.py behavior.py cookie_clock.py cassette_guard.py /opt/reposhift/
USER worker
ENV HOME=/tmp/home PYTHONDONTWRITEBYTECODE=1
ENTRYPOINT ["python", "/opt/reposhift/runner.py"]
