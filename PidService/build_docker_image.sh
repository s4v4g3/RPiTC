set -e
docker build -t registry-push.savage.zone/pibbq-pidservice --platform linux/arm64 .
docker push registry-push.savage.zone/pibbq-pidservice