FROM node:18-bookworm-slim@sha256:f9ab18e354e6855ae56ef2b290dd225c1e51a564f87584b9bd21dd651838830e
WORKDIR /workspace/repository
COPY --chown=node:node source/ ./
RUN npm ci --ignore-scripts --no-audit --no-fund && chown -R node:node node_modules && chown node:node /workspace/repository && chmod 0711 /etc
RUN ln -s /tmp/vitest-cache node_modules/.vitest && ln -s /tmp/vite-cache node_modules/.vite
COPY runner.cjs /opt/reposhift/profile-runner.cjs
USER node
ENV CI=true
ENTRYPOINT ["node", "/opt/reposhift/profile-runner.cjs"]
