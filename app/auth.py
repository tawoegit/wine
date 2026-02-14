from fastapi import Depends, HTTPException, Request, status


def require_admin(request: Request) -> None:
    if not request.session.get("is_admin"):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Admin login required")


def require_microsoft_connected(request: Request) -> None:
    if not request.session.get("ms_connected"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Microsoft account is not connected")


def admin_and_ms(
    _: None = Depends(require_admin),
    __: None = Depends(require_microsoft_connected),
) -> None:
    return None
