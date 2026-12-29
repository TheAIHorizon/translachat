FROM node:22-alpine

WORKDIR /app

# leveldown is a native module — alpine needs build tools.
RUN apk add --no-cache python3 make g++ linux-headers

COPY package.json package-lock.json* ./
RUN npm install --omit=dev --no-audit --no-fund

RUN mkdir -p /data

ENV HOST=0.0.0.0
ENV PORT=1234
ENV YPERSISTENCE=/data/leveldb
EXPOSE 1234

CMD ["node", "node_modules/y-websocket/bin/server.cjs"]
