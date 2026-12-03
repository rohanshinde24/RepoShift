FROM maven:3.9.9-eclipse-temurin-8@sha256:e20e4fc05fb5480c884a1f750c362ed0e91aca15cec5736e12796713710ec9b3 AS java8
FROM maven:3.9.9-eclipse-temurin-17@sha256:f58d59b6273e785ac0a4477f6e9b5ba1d7731c75b906c0f7b34076f1851318cc
RUN apt-get update && apt-get install -y --no-install-recommends python3 && rm -rf /var/lib/apt/lists/*
COPY --from=java8 /opt/java/openjdk /opt/java8
COPY source /source
COPY runner.py prepare.py maven-artifacts.lock.json /opt/reposhift/
# Preparation may fetch dependencies, but never mounts host credentials.
RUN python3 /opt/reposhift/prepare.py
RUN useradd --uid 10001 --create-home worker && chmod -R a+rX /opt/m2 /opt/reposhift
ENV MAVEN_CONFIG=/tmp/maven
WORKDIR /tmp
USER 10001:10001
ENTRYPOINT ["python3", "/opt/reposhift/runner.py"]
