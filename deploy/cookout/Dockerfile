# cookout, pinned. Bump COOKOUT_VERSION deliberately: the project is young and changes daily.
FROM node:22-bookworm-slim
ARG COOKOUT_VERSION=0.13.0
RUN npm install -g @ai-hero/cookout@${COOKOUT_VERSION} && npm cache clean --force
USER node
WORKDIR /data
EXPOSE 3000
CMD ["cookout", "serve"]
