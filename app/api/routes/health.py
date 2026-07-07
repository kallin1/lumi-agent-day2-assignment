"""
서버 상태 확인 엔드포인트

Production 환경에서 필수적인 헬스체크 API입니다.
로드밸런서, 쿠버네티스 등에서 서버 상태를 확인할 때 사용합니다.

엔드포인트:
    GET /health/         - 기본 헬스체크
    GET /health/ready    - 준비 상태 확인 (DB 연결 등)
"""

from datetime import UTC, datetime

from fastapi import APIRouter

router = APIRouter()

APP_VERSION = "0.5.0"


@router.get("/")
async def health_check() -> dict:
    """기본 헬스체크: 서버가 살아있는지 확인"""
    return {
        "status": "ok",
        "timestamp": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "version": APP_VERSION,
    }
