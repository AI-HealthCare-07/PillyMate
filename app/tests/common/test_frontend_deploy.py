"""운영 nginx가 프론트 화면과 서비스 워커를 https로 내보내는지.

웹 푸시는 서비스 워커(sw.js)가 앱과 같은 https 주소에서 나와야 동작하고, 프론트는 /api를 같은 주소로 부른다.
nginx가 '/'를 404로 막으면 화면도 알림도 안 된다.
"""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
NGINX = ROOT / "infra" / "nginx"


def _server_blocks(conf: str) -> list[str]:
    return [block for block in re.split(r"\nserver\s*\{", conf)[1:]]


def test_https_serves_frontend_and_service_worker() -> None:
    conf = (NGINX / "prod_https.conf").read_text(encoding="utf-8")
    http_block, https_block = _server_blocks(conf)
    # http는 모두 https로 보낸다 (인증서 갱신 경로만 예외)
    assert "/.well-known/acme-challenge/" in http_block
    assert "return 301 https://$host$request_uri;" in http_block
    # https에서 화면·서비스 워커·manifest·API를 모두 처리한다
    assert "listen 443 ssl;" in https_block
    assert "root /usr/share/nginx/html;" in https_block
    assert "location = /sw.js" in https_block
    assert "location = /manifest.webmanifest" in https_block
    assert "try_files $uri $uri/ /index.html;" in https_block  # /invite, /share/... 같은 화면 주소
    assert "location /api/" in https_block
    assert "return 404;" not in https_block


def test_http_conf_also_serves_frontend() -> None:
    conf = (NGINX / "prod_http.conf").read_text(encoding="utf-8")
    assert "root /usr/share/nginx/html;" in conf
    assert "try_files $uri $uri/ /index.html;" in conf


def test_every_nginx_conf_limits_shared_medication_request_link() -> None:
    """투약의뢰서 공유 링크(로그인 없음)는 IP마다 요청 횟수를 제한한다. 다른 API는 빈 값이라 세지 않는다."""
    for name in ("default.conf", "prod_http.conf", "prod_https.conf"):
        conf = (NGINX / name).read_text(encoding="utf-8")
        assert 'default "";' in conf, name
        assert "~^/api/v1/shared/medication-requests/ $binary_remote_addr;" in conf, name
        assert "limit_req_zone $shared_request_ip zone=shared_medication_request:10m rate=30r/m;" in conf, name
        assert "limit_req zone=shared_medication_request burst=20 nodelay;" in conf, name
        assert "error_page 429 @shared_too_many;" in conf, name


def test_prod_compose_mounts_frontend_and_deploy_script_uploads_it() -> None:
    compose = (ROOT / "infra" / "docker" / "docker-compose.prod.yml").read_text(encoding="utf-8")
    assert "./frontend:/usr/share/nginx/html:ro" in compose
    script = (ROOT / "scripts" / "deployment.sh").read_text(encoding="utf-8")
    assert "npm run build" in script
    assert "frontend/dist/." in script
    assert "--force-recreate nginx" in script


def test_frontend_has_manifest_icons_and_service_worker() -> None:
    public = ROOT / "frontend" / "public"
    manifest = json.loads((public / "manifest.webmanifest").read_text(encoding="utf-8"))
    assert manifest["display"] == "standalone"  # iPhone 홈 화면 앱 = 웹 푸시 조건
    for icon in manifest["icons"]:
        assert (public / icon["src"].lstrip("/")).is_file(), icon["src"]
    assert (public / "icons" / "apple-touch-icon.png").is_file()
    assert (public / "sw.js").is_file()
    index = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    assert 'rel="manifest"' in index and 'rel="apple-touch-icon"' in index
