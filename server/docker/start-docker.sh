#!/bin/sh
export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
mkdir -p /var/run
if ! pgrep -x dockerd >/dev/null 2>&1; then
  nohup /usr/bin/dockerd --host=unix:///var/run/docker.sock --userland-proxy-path=/usr/bin/docker-proxy >/var/log/dockerd.log 2>&1 &
fi
for i in $(seq 1 30); do
  docker info >/dev/null 2>&1 && break
  sleep 1
done
if docker ps -a --format '{{.Names}}' | grep -qx dex-redis; then
  docker start dex-redis >/dev/null 2>&1 || true
fi