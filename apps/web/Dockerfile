FROM node:22-alpine AS base

WORKDIR /app

RUN apk add --no-cache libc6-compat
RUN npm install -g pnpm@11.0.8

COPY package.json pnpm-lock.yaml* pnpm-workspace.yaml* ./
COPY apps/web/package.json ./apps/web/

WORKDIR /app/apps/web
RUN pnpm install --frozen-lockfile

COPY apps/web/ ./
ARG NEXT_PUBLIC_API_URL
ARG NEXT_PUBLIC_WS_URL
RUN pnpm build

EXPOSE 3000

ENV PORT=3000
ENV HOSTNAME="0.0.0.0"

CMD ["pnpm", "start"]
