"""Start the kiosk and its isolated phone receiver."""
import subprocess
import sys
import time

import httpx
import uvicorn

from backend import config


def ensure_receiver():
    """Reuse an existing receiver when reopening the kiosk on Windows."""
    with httpx.Client(trust_env=False, timeout=1) as client:
        def running():
            try:
                reply = client.get("http://127.0.0.1:8003/api/health")
            except (httpx.ConnectError, httpx.ConnectTimeout):
                return False
            if reply.status_code != 200 or reply.json().get("service") != "phone-upload":
                raise RuntimeError("8003 端口已被其他服务使用")
            return True

        if running():
            return None
        log_path = config.DATA_DIR / "phone-service.log"
        with log_path.open("ab") as log:
            proc = subprocess.Popen(
                [sys.executable, "-m", "uvicorn", "backend.phone_upload:app",
                 "--host", "0.0.0.0", "--port", "8003", "--no-proxy-headers", "--no-access-log"],
                cwd=config.BASE_DIR, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        for _ in range(60):
            if proc.poll() is not None:
                break
            if running():
                return proc
            time.sleep(.15)
        raise RuntimeError(f"请查看 {log_path}")


if __name__ == "__main__":
    receiver = None
    try:
        receiver = ensure_receiver()
    except (RuntimeError, ValueError, OSError, httpx.HTTPError) as exc:
        print(f"手机传图未就绪，仍可现场拍照。{exc}")
        if "--start-phone" in sys.argv:
            sys.exit(1)
    if "--start-phone" not in sys.argv:
        try:
            uvicorn.run("backend.main:app", host="127.0.0.1", port=config.PORT)
        finally:
            if receiver is not None:
                receiver.terminate()
                receiver.wait()
