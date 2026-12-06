"""接收阅读页面心跳，供桌面启动器判断站点何时可以自动停止。"""

from fastapi import APIRouter, Header, HTTPException, Response

from app.core.presence import touch

router = APIRouter()


@router.post("/system/presence", status_code=204, include_in_schema=False)
def reader_present(x_reader_page: str = Header(default="")):
    if x_reader_page != "1":
        raise HTTPException(400, "缺少阅读页面标识")
    touch()
    return Response(status_code=204)
