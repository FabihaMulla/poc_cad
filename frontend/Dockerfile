FROM node:22-alpine AS build
WORKDIR /app
# Docker build talks to the real API through nginx (/api). Use --build-arg VITE_API_MODE=mock for the in-browser mock.
ARG VITE_API_MODE=real
ENV VITE_API_MODE=$VITE_API_MODE
COPY package.json ./
RUN npm install
COPY . .
RUN npm run build

FROM nginx:alpine
COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
