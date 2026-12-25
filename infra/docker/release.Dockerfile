# 자동 배포용 묶음 이미지. 실행하지 않고, 서버가 안의 파일만 꺼내 쓴다 (scripts/ci/deploy_on_server.sh).
# 화면 파일과 설정을 이미지로 옮기면 서버의 SSH 포트를 GitHub에 열지 않아도 된다.
# 비밀값(.env)은 넣지 않는다. 서버에 있는 ~/project/.env를 그대로 쓴다.
FROM scratch
COPY frontend/dist /release/frontend
COPY infra/nginx/prod_https.conf /release/nginx.conf
COPY infra/docker/docker-compose.prod.yml /release/docker-compose.yml
COPY scripts/ci/deploy_on_server.sh /release/deploy.sh
COPY scripts/ci/check_db_schema.py /release/check_db_schema.py
